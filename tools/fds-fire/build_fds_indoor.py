"""FDS case: office fire on QTSC1 floor F03, smoke spreading indoors (F03-F05) and out of broken windows.

    blender -b --factory-startup --python glb_to_triangles.py -- \
        ../qtsc_github_share/engine_city_2026-11-13_v3/buildings/B035_QTSC1.glb qtsc1_tris.npz
    ../.venv/bin/python build_fds_indoor.py      # -> qtsc1_f03_fire/qtsc1_f03_fire.fds + domain.json
    cd qtsc1_f03_fire && mpiexec -n 4 fds qtsc1_f03_fire.fds

Frame: the GLB's building-aligned local frame (X along the facade, Z up, origin = GLB origin on the
ground), so walls line up with FDS cells. domain.json holds the affine back to UTM 48N.
Fine 0.5 m meshes cover F03-F05 from the GLB interior; 2 m meshes around hold GIS neighbours.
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
TRIS = HERE / 'qtsc1_tris.npz'
CHID = 'qtsc1_f03_fire'
FIRE_BUILDING_ID = 'B035'
FIRE_FLOOR_OBJECT = 'Int_F03_Tower_Offices_RAKUS_Daito'

FINE, COARSE = 0.5, 2.0
# All bounds are multiples of COARSE so the meshes line up.
FINE_BOX = (-32.0, 32.0, -16.0, 24.0, 6.0, 20.0)  # X, Y, Z: building +margin, F02 ceiling .. F06 floor
DOMAIN = (-48.0, 112.0, -60.0, 100.0, 0.0, 60.0)  # stretched downwind (+X in the local frame)
BUILDING_TOP = 36.0  # GIS h_m 35 snapped up to the coarse grid

WIND_SPEED = 3.0
WIND_FROM_TRUE_DEG = 225.0  # south-west monsoon
# Exterior glazing on the fire floor is left out (assumed broken); other floors keep their glass.
BROKEN_GLASS = ('glass', 'cavity', 'blind')
SILL_M, HEAD_M = 0.9, 2.7  # window opening above the fire-floor slab
BROKEN_RADIUS_M = 15.0  # only glazing this close to the fire has failed

# Office fire: a 3 x 3 m burner among the desks of the F03 open office, t-squared
# growth to 5 MW, compressed so the whole scenario (growth, peak, window venting, plume drift)
# fits in T_END: peak at 60 s instead of several minutes for a real fire reaching this size.
# shortcut: accelerated growth and a gas burner with a fixed HRR curve, no flame spread over
# furniture; use real fuel loads (SURF per item / pyrolysis) for a realistic timeline.
HRR_PEAK_KW = 5000.0
T_PEAK_S = 60.0
BURNER_X, BURNER_Y = 3.0, 3.0  # m; 9 x 6 m at 15 MW for a fully involved office
BURNER_TARGET_XY = (0.0, 12.0)  # open office of F03, near the north facade
FURNITURE_MAX_M = 0.0  # desks/chairs below this inside the burner area become the fuel bed (0 = burner needs a clear floor)
T_END = 150.0  # ~1.5-2 h on 4 cores
DT_OUTPUT = 2.0  # 75 frames for a smooth web playback


def voxelize(tris: np.ndarray, origin: np.ndarray, cell: float, shape: tuple[int, int, int]) -> np.ndarray:
    """Solid mask [i, j, k] of cells touched by triangle surfaces (dense barycentric sampling)."""
    mask = np.zeros(shape, dtype=bool)
    step = cell * 0.3
    a, b, c = tris[:, 0].astype(np.float64), tris[:, 1].astype(np.float64), tris[:, 2].astype(np.float64)
    longest = np.max([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)], axis=0)
    counts = np.maximum(1, np.ceil(longest / step)).astype(int)
    for n in np.unique(counts):
        uu, vv = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing='ij')
        keep = uu + vv <= n
        u, v = uu[keep] / n, vv[keep] / n
        idx = np.flatnonzero(counts == n)
        chunk = max(1, 2_000_000 // len(u))
        for s in range(0, len(idx), chunk):
            t = idx[s:s + chunk]
            pts = a[t, None] + u[None, :, None] * (b[t] - a[t])[:, None] + v[None, :, None] * (c[t] - a[t])[:, None]
            ijk = np.floor((pts.reshape(-1, 3) - origin) / cell).astype(int)
            ok = np.all((ijk >= 0) & (ijk < shape), axis=1)
            mask[tuple(ijk[ok].T)] = True
    return mask


def box_runs(mask: np.ndarray) -> list[tuple[int, int, int, int, int]]:
    """Solid cells as boxes (i0, i1, j0, j1, k), exclusive ends: x-runs merged across equal runs in y."""
    boxes = []
    nx, ny, nz = mask.shape
    for k in range(nz):
        open_runs: dict[tuple[int, int], int] = {}  # (i0, i1) -> j0
        for j in range(ny + 1):
            row = mask[:, j, k] if j < ny else np.zeros(nx, dtype=bool)
            runs, i = set(), 0
            while i < nx:
                if row[i]:
                    i0 = i
                    while i < nx and row[i]:
                        i += 1
                    runs.add((i0, i))
                else:
                    i += 1
            for run in list(open_runs):
                if run not in runs:
                    boxes.append((run[0], run[1], open_runs.pop(run), j, k))
            for run in runs:
                open_runs.setdefault(run, j)
    return boxes


def reachable_from_outside(fluid: np.ndarray) -> np.ndarray:
    """Face-connected flood fill (2D or 3D) over fluid cells, seeded from the x/y borders (outdoor air)."""
    seen = np.zeros_like(fluid)
    for axis in (0, 1):
        for edge in (0, -1):
            index = [slice(None)] * fluid.ndim
            index[axis] = edge
            seen[tuple(index)] = fluid[tuple(index)]
    while True:
        grown = seen.copy()
        for axis in range(fluid.ndim):
            lo = [slice(None)] * fluid.ndim
            hi = [slice(None)] * fluid.ndim
            lo[axis], hi[axis] = slice(1, None), slice(None, -1)
            grown[tuple(lo)] |= seen[tuple(hi)]
            grown[tuple(hi)] |= seen[tuple(lo)]
        grown &= fluid
        if (grown == seen).all():
            return seen
        seen = grown


def _self_check() -> None:
    tri = np.array([[[0.1, 0.1, 0.25], [1.9, 0.1, 0.25], [0.1, 0.9, 0.25]]])
    m = voxelize(tri, np.zeros(3), 0.5, (4, 2, 1))
    assert m[:, 0, 0].all() and m[0, 1, 0] and not m[3, 1, 0]
    boxes = box_runs(np.array([[[1], [1]], [[1], [0]]], dtype=bool))  # 2x2 in x,y
    assert sorted(boxes) == [(0, 1, 1, 2, 0), (0, 2, 0, 1, 0)], boxes
    ring = np.ones((5, 5), dtype=bool)
    ring[1:4, 1:4] = False
    ring[2, 2] = True
    assert not reachable_from_outside(ring)[2, 2]
    ring[2, 1] = True
    assert reachable_from_outside(ring)[2, 2]
    box = np.zeros((5, 5, 3), dtype=bool)  # sealed 1-cell cavity in the middle layer
    box[2, 2, 1] = True
    assert not reachable_from_outside(box)[2, 2, 1] and reachable_from_outside(~box)[0, 0, 0]


def fmt(*values: float) -> str:
    return ','.join(f'{v:g}' for v in values)


def main() -> None:
    _self_check()
    data = np.load(TRIS)
    tris, mat_ids, obj_ids = data['tris'], data['mat_ids'], data['obj_ids']
    mat_names, obj_names = [str(s) for s in data['mat_names']], [str(s) for s in data['obj_names']]
    m = data['root_matrix']  # glTF column-major; local (X, Y, Z) = glTF (x, -z, y)
    local_to_utm = [[m[0], -m[8], m[12]], [-m[2], m[10], -m[14]]]

    # Fire floor level: largest horizontal surface near the bottom of the F03 interior object.
    f03 = obj_ids == obj_names.index(FIRE_FLOOR_OBJECT)
    t = tris[f03].astype(np.float64)
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(normal, axis=1) / 2
    flat = np.abs(normal[:, 2]) > 0.99 * np.linalg.norm(normal, axis=1)
    z = np.round(t[:, :, 2].mean(axis=1), 2)
    low = flat & (z < z[flat].min() + 1.0)
    levels, inverse = np.unique(z[low], return_inverse=True)
    floor_z = float(levels[np.argmax(np.bincount(inverse, weights=area[low]))])

    fx0, fx1, fy0, fy1, fz0, fz1 = FINE_BOX
    origin = np.array([fx0, fy0, fz0])
    shape = tuple(int(round((hi - lo) / FINE)) for lo, hi in ((fx0, fx1), (fy0, fy1), (fz0, fz1)))
    lo3, hi3 = tris.min(axis=1), tris.max(axis=1)
    in_box = np.all((hi3 >= origin) & (lo3 <= [fx1, fy1, fz1]), axis=1)
    solid = voxelize(tris[in_box], origin, FINE, shape)

    # Burner: BURNER_X x BURNER_Y fuel bed on the F03 floor. Furniture below FURNITURE_MAX_M is
    # allowed (it becomes the fuel bed); walls are not: the area must be clear from there to 2.5 m.
    k_air = int(math.floor((floor_z - fz0) / FINE)) + 1
    k_furn = k_air + int(round(FURNITURE_MAX_M / FINE))
    nbx, nby = int(BURNER_X / FINE), int(BURNER_Y / FINE)
    clear = ~solid[:, :, k_furn:k_air + 5].any(axis=2) & solid[:, :, k_air - 1]
    tx, ty = ((BURNER_TARGET_XY[0] - fx0) / FINE, (BURNER_TARGET_XY[1] - fy0) / FINE)
    spots = [
        (i, j) for i in range(shape[0] - nbx) for j in range(shape[1] - nby)
        if clear[i:i + nbx, j:j + nby].all()
    ]
    if not spots:
        raise SystemExit('No wall-free area on the fire floor for the burner.')
    bi, bj = min(spots, key=lambda ij: (ij[0] + nbx / 2 - tx) ** 2 + (ij[1] + nby / 2 - ty) ** 2)
    cleared_furniture = int(solid[bi:bi + nbx, bj:bj + nby, k_air:k_furn].sum())
    solid[bi:bi + nbx, bj:bj + nby, k_air:k_furn] = False  # burner OBST written explicitly below
    bc_i, bc_j = bi + nbx // 2, bj + nby // 2  # burner centre cell

    # Broken windows on the fire floor near the fire. The GLB facade is a closed shell (Main_Block)
    # with glass laid over it, so cut through the shell where exterior glazing sits, sill to head.
    lowered = [s.lower() for s in mat_names]
    glass_mat = np.array([any(w in s for w in BROKEN_GLASS) for s in lowered])[mat_ids]
    exterior = ~np.array([s.startswith('Int_') for s in obj_names])[obj_ids]
    sill, head = floor_z + SILL_M, floor_z + HEAD_M
    glass = voxelize(tris[in_box & glass_mat & exterior], origin, FINE, shape)
    k_sill, k_head = int(math.ceil((sill - fz0) / FINE)), int(math.floor((head - fz0) / FINE))
    windows = np.zeros_like(solid)
    windows[:, :, k_sill:k_head] = glass[:, :, k_sill:k_head]
    for axis in (0, 1):  # widen by one cell so the cut passes through the shell behind the glass
        windows |= np.roll(windows, 1, axis) | np.roll(windows, -1, axis)
    ci, cj = np.meshgrid(np.arange(shape[0]), np.arange(shape[1]), indexing='ij')
    near_fire = np.hypot(ci - bc_i, cj - bc_j) * FINE <= BROKEN_RADIUS_M
    windows &= near_fire[:, :, None]
    solid &= ~windows
    broken_cells = int(windows.sum())

    # Smoke must be able to leave the fire floor through the broken windows.
    band = ~solid[:, :, k_air + 2]
    if not reachable_from_outside(band)[bc_i, bc_j]:
        raise SystemExit('Fire room is sealed at window height: no broken-window path to outside.')

    # Air pockets smoke can never reach (wall cavities, ceiling voids, sealed rooms on intact floors)
    # become solid: same result, and FDS no longer solves ~100 separate pressure zones.
    reached = reachable_from_outside(~solid)
    assert reached[bc_i, bc_j, k_air + 1], 'fire must stay connected to outdoor air'
    sealed_cells = int((~solid & ~reached).sum())
    solid |= ~reached

    # GIS buildings -> local frame -> 2 m height grid over the whole domain.
    a, b, tx_, c, d, ty_ = *local_to_utm[0], *local_to_utm[1]
    det = a * d - b * c
    to_local = [d / det, -b / det, -c / det, a / det, -(d * tx_ - b * ty_) / det, -(-c * tx_ + a * ty_) / det]
    gdf = gpd.read_file(BUILDINGS)
    gdf['geometry'] = gdf.geometry.affine_transform(to_local)
    dx0, dx1, dy0, dy1, dz0, dz1 = DOMAIN
    gdf = gdf[gdf.intersects(shapely.box(dx0, dy0, dx1, dy1))]
    cnx, cny = int((dx1 - dx0) / COARSE), int((dy1 - dy0) / COARSE)
    gx, gy = np.meshgrid(dx0 + (np.arange(cnx) + 0.5) * COARSE, dy0 + (np.arange(cny) + 0.5) * COARSE, indexing='ij')
    heights = np.zeros((cnx, cny))
    for geom, bid, h in zip(gdf.geometry, gdf.id, gdf.h_m.fillna(0)):
        h = BUILDING_TOP if bid == FIRE_BUILDING_ID else min(round(h / COARSE) * COARSE, dz1 - 2 * COARSE)
        if h > 0:
            inside = shapely.contains_xy(geom, gx, gy)
            heights[inside] = np.maximum(heights[inside], h)

    # Columns inside the fine box footprint skip the fine Z range (the GLB voxels own it there).
    obst = []
    for i, j in zip(*np.nonzero(heights)):
        x0, y0, h = dx0 + i * COARSE, dy0 + j * COARSE, heights[i, j]
        inside_fine = fx0 <= x0 < fx1 and fy0 <= y0 < fy1
        spans = [(0.0, min(h, fz0)), (fz1, h)] if inside_fine else [(0.0, h)]
        obst += [f'&OBST XB={fmt(x0, x0 + COARSE, y0, y0 + COARSE, z0, z1)} /' for z0, z1 in spans if z1 > z0]
    for i0, i1, j0, j1, k in box_runs(solid):
        obst.append(f'&OBST XB={fmt(fx0 + i0 * FINE, fx0 + i1 * FINE, fy0 + j0 * FINE, fy0 + j1 * FINE, fz0 + k * FINE, fz0 + (k + 1) * FINE)} /')

    # Meshes: two fine meshes + six coarse ones wrapped around them, 4 MPI processes.
    def mesh(name, xb, cell, proc):
        ijk = [int(round((xb[2 * n + 1] - xb[2 * n]) / cell)) for n in range(3)]
        return f"&MESH ID='{name}', IJK={fmt(*ijk)}, XB={fmt(*xb)}, MPI_PROCESS={proc} /"

    fxm = (fx0 + fx1) / 2
    meshes = [
        mesh('FINE_W', (fx0, fxm, fy0, fy1, fz0, fz1), FINE, 0),
        mesh('FINE_E', (fxm, fx1, fy0, fy1, fz0, fz1), FINE, 1),
        mesh('TOP', (dx0, dx1, dy0, dy1, fz1, dz1), COARSE, 2),
        mesh('BOTTOM', (dx0, dx1, dy0, dy1, dz0, fz0), COARSE, 3),
        mesh('WEST', (dx0, fx0, dy0, dy1, fz0, fz1), COARSE, 3),
        mesh('EAST', (fx1, dx1, dy0, dy1, fz0, fz1), COARSE, 3),
        mesh('SOUTH', (fx0, fx1, dy0, fy0, fz0, fz1), COARSE, 3),
        mesh('NORTH', (fx0, fx1, fy1, dy1, fz0, fz1), COARSE, 3),
    ]

    # FDS wind direction is relative to the grid's +Y; the local frame is rotated CCW from north.
    rotation_ccw = math.degrees(math.atan2(local_to_utm[1][0], local_to_utm[0][0]))
    wind_dir = (WIND_FROM_TRUE_DEG + rotation_ccw) % 360
    t_peak = T_PEAK_S
    ramp = [(tt, (tt / t_peak) ** 2) for tt in np.arange(0, t_peak + 1, 10)] + [(T_END, 1.0)]
    bx0, by0, bz0 = fx0 + bi * FINE, fy0 + bj * FINE, fz0 + k_air * FINE
    lines = [
        f"&HEAD CHID='{CHID}', TITLE='QTSC Digital Twin - office fire QTSC1 F03' /",
        f'&TIME T_END={T_END:g} /',
        f'&DUMP DT_SMOKE3D={DT_OUTPUT:g}, DT_SLCF={DT_OUTPUT:g}, DT_HRR={DT_OUTPUT:g}, DT_RESTART=30 /',  # restart files every 30 s: resume after a shutdown
        *meshes,
        f'&WIND SPEED={WIND_SPEED:g}, DIRECTION={wind_dir:.1f}, Z_REF=10 /',
        "&REAC FUEL='PROPANE', SOOT_YIELD=0.10, CO_YIELD=0.02 /",
        *[f"&RAMP ID='FIRE_RAMP', T={tt:.0f}, F={f:.3f} /" for tt, f in ramp],
        f"&SURF ID='BURNER', HRRPUA={HRR_PEAK_KW / (BURNER_X * BURNER_Y):.1f}, RAMP_Q='FIRE_RAMP', COLOR='RED' /",
        "&SURF ID='CONCRETE', RGB=150,150,150, DEFAULT=T /",
        f"&OBST XB={fmt(bx0, bx0 + BURNER_X, by0, by0 + BURNER_Y, bz0, bz0 + FINE)}, SURF_IDS='BURNER','CONCRETE','CONCRETE' /",
        f"&VENT XB={fmt(dx0, dx0, dy0, dy1, dz0, dz1)}, SURF_ID='OPEN' /",
        f"&VENT XB={fmt(dx1, dx1, dy0, dy1, dz0, dz1)}, SURF_ID='OPEN' /",
        f"&VENT XB={fmt(dx0, dx1, dy0, dy0, dz0, dz1)}, SURF_ID='OPEN' /",
        f"&VENT XB={fmt(dx0, dx1, dy1, dy1, dz0, dz1)}, SURF_ID='OPEN' /",
        f"&VENT XB={fmt(dx0, dx1, dy0, dy1, dz1, dz1)}, SURF_ID='OPEN' /",
        # Indoor visibility at head height on F03, a vertical temperature cut through the fire,
        # and outdoor visibility at street level.
        f"&SLCF PBZ={floor_z + 1.8:.2f}, QUANTITY='VISIBILITY' /",
        f"&SLCF PBX={bx0 + BURNER_X / 2:g}, QUANTITY='TEMPERATURE' /",
        "&SLCF PBZ=2, QUANTITY='VISIBILITY' /",
        *obst,
        '&TAIL /',
    ]
    out_dir = HERE / CHID
    out_dir.mkdir(exist_ok=True)
    (out_dir / f'{CHID}.fds').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    to_lonlat = Transformer.from_crs('EPSG:32648', 'EPSG:4326', always_xy=True)
    domain = {
        'chid': CHID,
        'fire_building_id': FIRE_BUILDING_ID,
        'fire_floor': 'F03',
        'frame': 'QTSC1 GLB local (X, Y = -glTF z, Z up), origin on the ground',
        'local_to_utm_affine': local_to_utm,
        'crs': 'EPSG:32648',
        'origin_lonlat': list(to_lonlat.transform(local_to_utm[0][2], local_to_utm[1][2])),
        'rotation_ccw_deg': rotation_ccw,
        'domain_local_m': list(DOMAIN),
        'fine_box_local_m': list(FINE_BOX),
        'floor_z_m': floor_z,
        'burner_local_m': [bx0, by0, bz0, bx0 + BURNER_X, by0 + BURNER_Y, bz0 + FINE],
        'hrr_peak_kw': HRR_PEAK_KW,
        'wind': {'speed_m_s': WIND_SPEED, 'from_true_deg': WIND_FROM_TRUE_DEG, 'fds_direction_deg': wind_dir},
        't_end_s': T_END,
        'dt_output_s': DT_OUTPUT,
    }
    (out_dir / 'domain.json').write_text(json.dumps(domain, indent=2), encoding='utf-8')
    fine_cells = int(np.prod(shape))
    coarse_cells = cnx * cny * int((dz1 - dz0) / COARSE) - int(np.prod([(fx1 - fx0), (fy1 - fy0), (fz1 - fz0)]) / COARSE ** 3)
    print(
        f'{out_dir / (CHID + ".fds")}\n'
        f'  cells: fine {fine_cells:,} ({solid.mean():.0%} solid, {sealed_cells:,} sealed air cells filled) + coarse {coarse_cells:,}; OBST lines {len(obst):,}\n'
        f'  F03 floor z={floor_z:g} m, broken-window cells {broken_cells:,} ({sill:g}-{head:g} m)\n'
        f'  burner {BURNER_X:g}x{BURNER_Y:g} m ({cleared_furniture} furniture cells cleared) at local ({bx0:g}, {by0:g}, {bz0:g}), peak {HRR_PEAK_KW / 1000:g} MW at t={t_peak:.0f} s\n'
        f'  grid rotated {rotation_ccw:.1f} deg CCW, FDS wind direction {wind_dir:.1f} deg'
    )


if __name__ == '__main__':
    main()
