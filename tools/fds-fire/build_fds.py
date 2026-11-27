"""Generate an FDS outdoor fire/smoke case for one QTSC building straight from the GIS footprints.

    ../.venv/bin/python build_fds.py            # -> qtsc1_fire/qtsc1_fire.fds + domain.json
    cd qtsc1_fire && mpiexec -n 4 fds qtsc1_fire.fds

Buildings become stacked OBST boxes on a CELL-metre grid (footprints rasterized, heights from h_m).
FDS works in local metres; domain.json stores the UTM 48N origin so results can be placed back on
the ArcGIS scene. Source data (clean/ready/buildings.gpkg) is only read, never modified.
"""
import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import shapely
from pyproj import Transformer

HERE = Path(__file__).resolve().parent
BUILDINGS = HERE.parent / 'clean' / 'ready' / 'buildings.gpkg'

FIRE_BUILDING_ID = 'B035'  # Tòa nhà QTSC1, 10 floors, 35 m
CHID = 'qtsc1_fire'
CELL = 2.0  # m; ~400k cells, under ~30 min on 4 cores
HEIGHT = 80.0  # m, tallest neighbour is 42 m
UPWIND, DOWNWIND = 60.0, 140.0  # m of domain on each side of the fire building
MESHES_X = 4  # one MPI process per mesh (machine has 4 cores)

WIND_SPEED = 3.0  # m/s at 10 m
WIND_FROM_DEG = 225.0  # meteorological: from the south-west (HCMC rainy-season monsoon)
# shortcut: fire is a roof burner, not a room fire venting through windows; fine for an outdoor
# smoke-spread demo, model a fire floor with openings if interior spread matters.
HRR_KW = 10_000.0  # 10 MW, large office fire
BURNER_SIZE = 8.0  # m, square patch on the roof
RAMP_UP_S = 60.0
T_END = 300.0
DT_OUTPUT = 5.0  # s between smoke frames exported for the web


def snap(value: float, cell: float = CELL) -> float:
    return round(value / cell) * cell


def rasterize_heights(gdf: gpd.GeoDataFrame, x0: float, y0: float, nx: int, ny: int) -> np.ndarray:
    """Max building height (m, snapped to the grid) per cell, 0 where open; [j, i] = [y, x]."""
    xs = x0 + (np.arange(nx) + 0.5) * CELL
    ys = y0 + (np.arange(ny) + 0.5) * CELL
    gx, gy = np.meshgrid(xs, ys)
    heights = np.zeros((ny, nx))
    for geom, h in zip(gdf.geometry, gdf.h_m.fillna(0)):
        if h <= 0:
            continue
        inside = shapely.contains_xy(geom, gx, gy)
        heights[inside] = np.maximum(heights[inside], min(snap(h), HEIGHT - 2 * CELL))
    return heights


def obstruction_runs(heights: np.ndarray) -> list[tuple[int, int, int, float]]:
    """Merge equal-height neighbouring cells along x into (j, i_start, i_end_exclusive, h) boxes."""
    runs = []
    for j, row in enumerate(heights):
        i = 0
        while i < len(row):
            if row[i] <= 0:
                i += 1
                continue
            start = i
            while i < len(row) and row[i] == row[start]:
                i += 1
            runs.append((j, start, i, float(row[start])))
    return runs


def _self_check() -> None:
    grid = np.array([[0, 4, 4, 0, 6], [2, 2, 0, 0, 0]], dtype=float)
    assert obstruction_runs(grid) == [(0, 1, 3, 4.0), (0, 4, 5, 6.0), (1, 0, 2, 2.0)]
    assert snap(35.0) == 36.0 and snap(3.0) == 4.0


def main() -> None:
    _self_check()
    gdf = gpd.read_file(BUILDINGS)
    fire = gdf[gdf.id == FIRE_BUILDING_ID]
    if len(fire) != 1:
        raise SystemExit(f'Building {FIRE_BUILDING_ID} not found in {BUILDINGS}')
    fire_geom = fire.geometry.iloc[0]
    fire_h = snap(float(fire.h_m.iloc[0]))

    # Domain shifted downwind (wind blows towards WIND_FROM_DEG + 180).
    cx, cy = fire_geom.centroid.coords[0]
    to_rad = math.radians(WIND_FROM_DEG + 180)
    dx, dy = math.sin(to_rad), math.cos(to_rad)
    half = (UPWIND + DOWNWIND) / 2
    shift = (DOWNWIND - UPWIND) / 2
    x0 = snap(cx + dx * shift - half)
    y0 = snap(cy + dy * shift - half)
    size = snap(2 * half)
    nx = ny = int(size / CELL)
    nz = int(HEIGHT / CELL)
    if nx % MESHES_X:
        raise SystemExit('Domain cells must split evenly into MESHES_X meshes.')

    heights = rasterize_heights(gdf[gdf.intersects(shapely.box(x0, y0, x0 + size, y0 + size))], x0, y0, nx, ny)
    runs = obstruction_runs(heights)

    # Burner: BURNER_SIZE square centred on the roof, shifted to a spot fully on fire-building roof cells.
    bc = int(BURNER_SIZE / CELL)
    fire_mask = rasterize_heights(fire.assign(h_m=10 * CELL), x0, y0, nx, ny) > 0
    ci, cj = int((cx - x0) / CELL), int((cy - y0) / CELL)
    candidates = sorted(
        ((i, j) for j in range(ny - bc) for i in range(nx - bc) if fire_mask[j:j + bc, i:i + bc].all()),
        key=lambda ij: (ij[0] + bc / 2 - ci) ** 2 + (ij[1] + bc / 2 - cj) ** 2,
    )
    if not candidates:
        raise SystemExit('Fire building roof is too small for the burner patch.')
    bi, bj = candidates[0]
    roof_z = float(heights[bj:bj + bc, bi:bi + bc].max())
    assert (heights[bj:bj + bc, bi:bi + bc] == roof_z).all(), 'burner must sit on one flat roof level'

    out_dir = HERE / CHID
    out_dir.mkdir(exist_ok=True)
    lines = [
        f"&HEAD CHID='{CHID}', TITLE='QTSC Digital Twin - outdoor fire at {FIRE_BUILDING_ID}' /",
        f'&TIME T_END={T_END:g} /',
        f'&DUMP DT_SMOKE3D={DT_OUTPUT:g}, DT_SLCF={DT_OUTPUT:g}, DT_HRR={DT_OUTPUT:g} /',
    ]
    mesh_w = nx // MESHES_X
    for m in range(MESHES_X):
        xa, xb = m * mesh_w * CELL, (m + 1) * mesh_w * CELL
        lines.append(f"&MESH ID='M{m + 1}', IJK={mesh_w},{ny},{nz}, XB={xa:g},{xb:g},0,{size:g},0,{HEIGHT:g} /")
    lines += [
        f'&WIND SPEED={WIND_SPEED:g}, DIRECTION={WIND_FROM_DEG:g}, Z_REF=10 /',
        "&REAC FUEL='PROPANE', SOOT_YIELD=0.10, CO_YIELD=0.02 /",
        f"&RAMP ID='FIRE_RAMP', T=0, F=0 /",
        f"&RAMP ID='FIRE_RAMP', T={RAMP_UP_S:g}, F=1 /",
        f"&SURF ID='BURNER', HRRPUA={HRR_KW / BURNER_SIZE ** 2:.1f}, RAMP_Q='FIRE_RAMP', COLOR='RED' /",
        "&SURF ID='CONCRETE', RGB=150,150,150, DEFAULT=T /",
        "&VENT MB='XMIN', SURF_ID='OPEN' /",
        "&VENT MB='XMAX', SURF_ID='OPEN' /",
        "&VENT MB='YMIN', SURF_ID='OPEN' /",
        "&VENT MB='YMAX', SURF_ID='OPEN' /",
        "&VENT MB='ZMAX', SURF_ID='OPEN' /",
        f"&VENT XB={bi * CELL:g},{(bi + bc) * CELL:g},{bj * CELL:g},{(bj + bc) * CELL:g},{roof_z:g},{roof_z:g}, SURF_ID='BURNER' /",
        # Smoke at pedestrian height and a vertical plane through the fire, for Smokeview checks.
        "&SLCF PBZ=2, QUANTITY='VISIBILITY' /",
        f"&SLCF PBX={(bi + bc / 2) * CELL:g}, QUANTITY='TEMPERATURE' /",
        # Total HRR is written to CHID_hrr.csv automatically.
    ]
    lines += [
        f'&OBST XB={i0 * CELL:g},{i1 * CELL:g},{j * CELL:g},{(j + 1) * CELL:g},0,{h:g} /'
        for j, i0, i1, h in runs
    ]
    lines.append('&TAIL /')
    (out_dir / f'{CHID}.fds').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    to_lonlat = Transformer.from_crs('EPSG:32648', 'EPSG:4326', always_xy=True)
    lon0, lat0 = to_lonlat.transform(x0, y0)
    domain = {
        'chid': CHID,
        'fire_building_id': FIRE_BUILDING_ID,
        'crs': 'EPSG:32648',
        'origin_utm': [x0, y0],
        'origin_lonlat': [lon0, lat0],
        'size_m': [size, size, HEIGHT],
        'cell_m': CELL,
        'burner_local_m': [bi * CELL, bj * CELL, (bi + bc) * CELL, (bj + bc) * CELL, roof_z],
        'wind': {'speed_m_s': WIND_SPEED, 'from_deg': WIND_FROM_DEG},
        't_end_s': T_END,
        'dt_output_s': DT_OUTPUT,
    }
    (out_dir / 'domain.json').write_text(json.dumps(domain, indent=2), encoding='utf-8')
    print(f'{out_dir / (CHID + ".fds")}: {nx * ny * nz:,} cells in {MESHES_X} meshes, '
          f'{len(runs)} OBST, fire building roof {fire_h:g} m, burner at roof z={roof_z:g} m')


if __name__ == '__main__':
    main()
