"""Convert FDS 3D smoke/flame output into a compact JSON the web app plays back.

    ../.venv/bin/python -I export_web_frames.py qtsc1_f03_fire \
        ../qtsc_gis_digitaltwin-main/public/fire-sim/qtsc1-f03.json

Per frame: smoke blobs `s` and flame blobs `f`, each blob = [x, y, z, size, alpha] in the building
local frame (decimetres / percent, all ints). Positions are local metres x10; the web app maps them
to lon/lat (WGS84) with the `local_to_lonlat_affine` stored in meta, and z is height above ground.
Smokeview display codes (0-254) are used directly; they are not physical densities.
"""
import json
import math
import sys
from pathlib import Path

import fdsreader as fds
import numpy as np
from pyproj import Transformer

case_dir, out_path = Path(sys.argv[1]), Path(sys.argv[2])
domain = json.loads((case_dir / 'domain.json').read_text())

SMOKE_MIN_ALPHA = 0.04   # blobs fainter than this are invisible in Smokeview too
FLAME_MIN_CODE = 3     # HRRPUV display code; low enough to include the flame edges under the ceiling
MAX_SMOKE, MAX_FLAME = 6000, 1500  # per frame; faintest blobs dropped first
SMOKE_POOL = 4           # 0.5 m fine cells -> 2 m smoke blobs, same as the 2 m outdoor meshes
FLAME_POOL = 1           # flames only exist in the fine meshes; keep the full 0.5 m detail


def pool(data: np.ndarray, k: int, reduce) -> np.ndarray:
    """Pool the three spatial axes of [t, x, y, z] by k (edge cells that do not fill a block are dropped)."""
    if k == 1:
        return data
    t, nx, ny, nz = data.shape
    nx, ny, nz = nx // k * k, ny // k * k, nz // k * k
    d = data[:, :nx, :ny, :nz].reshape(t, nx // k, k, ny // k, k, nz // k, k)
    return reduce(d, axis=(2, 4, 6))


def smoke_alpha(code: np.ndarray, k: int) -> np.ndarray:
    """Opacity of a k-cell blob. Smokeview soot codes are per-cell opacity x254
    (1 - exp(-K*rho*dx), K = 8700 m2/kg): average the optical depth, then stretch it over k cells."""
    a = np.clip(code / 254.0, 0, 0.999)
    tau = pool(-np.log1p(-a), k, np.mean)
    return 1 - np.exp(-tau * k)


def blobs(alpha: np.ndarray, origin: np.ndarray, step: float, min_alpha: float):
    """Blobs for one mesh over all frames: list (per frame) of int arrays [n, 5]."""
    out = []
    for frame in alpha:
        ix, iy, iz = np.nonzero(frame >= min_alpha)
        pos = origin + (np.stack([ix, iy, iz], axis=1) + 0.5) * step
        out.append(np.column_stack([pos * 10, np.full(len(ix), step * 10), frame[ix, iy, iz] * 100]).round().astype(np.int32))
    return out


sim = fds.Simulation(str(case_dir / domain['chid']))
times = list(sim.smoke_3d[0].times)
by_name = {s.quantity.name: s for s in sim.smoke_3d}
smoke_q, flame_q = by_name['SOOT DENSITY'], by_name['HRRPUV']

frames = {'s': [[] for _ in times], 'f': [[] for _ in times]}
for mesh in sim.meshes:
    x0, y0, z0 = (mesh.extent.x_start, mesh.extent.y_start, mesh.extent.z_start)
    nodes = mesh.dimension
    dx = (mesh.extent.x_end - x0) / (nodes.x - 1)
    fine = dx < 1
    for key, quantity in (('s', smoke_q), ('f', flame_q)):
        code = np.asarray(quantity[mesh].data, dtype=np.float32)
        if key == 's':
            k = SMOKE_POOL if fine else 1
            alpha, min_alpha = smoke_alpha(code, k), SMOKE_MIN_ALPHA
        else:
            k = FLAME_POOL if fine else 1
            alpha, min_alpha = pool(code, k, np.max) / 254.0, FLAME_MIN_CODE / 254.0
        # Node i sits at x0 + i*dx; a pooled block of k nodes is centred half a block further.
        step = dx * k
        origin = np.array([x0, y0, z0]) + (k - 1) * dx / 2 - step / 2
        for i, b in enumerate(blobs(alpha, origin, step, min_alpha)):
            frames[key][i].append(b)

out_frames = []
for i, t in enumerate(times):
    entry = {'t': round(float(t), 1)}
    for key, cap in (('s', MAX_SMOKE), ('f', MAX_FLAME)):
        merged = np.vstack(frames[key][i]) if frames[key][i] else np.zeros((0, 5), np.int32)
        merged = merged[np.argsort(-merged[:, 4])][:cap]
        entry[key] = merged.reshape(-1).tolist()
    out_frames.append(entry)

# SceneView only draws WGS84 / Web Mercator graphics, so ship local -> lon/lat as an affine fitted
# over the domain (UTM -> geographic is linear to well under a centimetre across 200 m).
(a, b, tx), (c, d, ty) = domain['local_to_utm_affine']
x0, x1, y0, y1 = domain['domain_local_m'][:4]
gx, gy = (g.ravel() for g in np.meshgrid(np.linspace(x0, x1, 9), np.linspace(y0, y1, 9)))
lon, lat = Transformer.from_crs(domain['crs'], 'EPSG:4326', always_xy=True).transform(a * gx + b * gy + tx, c * gx + d * gy + ty)
design = np.column_stack([gx, gy, np.ones_like(gx)])
coef_lon, coef_lat = (np.linalg.lstsq(design, v, rcond=None)[0] for v in (lon, lat))
fit_err_m = max(np.abs(design @ coef_lon - lon).max() * 111_320 * math.cos(math.radians(lat.mean())),
                np.abs(design @ coef_lat - lat).max() * 110_574)
assert fit_err_m < 0.05, f'lon/lat affine too inaccurate: {fit_err_m:.3f} m'

meta = {k: domain[k] for k in ('chid', 'fire_building_id', 'fire_floor', 'burner_local_m', 'wind', 'hrr_peak_kw')}
meta.update(
    local_to_lonlat_affine=[coef_lon.tolist(), coef_lat.tolist()],
    dt_s=float(times[1] - times[0]),
    blob_fields=['x_dm', 'y_dm', 'z_dm', 'size_dm', 'alpha_pct'],
)
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps({'meta': meta, 'frames': out_frames}, separators=(',', ':')))

counts = [(len(f['s']) // 5, len(f['f']) // 5) for f in out_frames]
print(f'{out_path}: {out_path.stat().st_size / 1e6:.1f} MB, {len(out_frames)} frames, lon/lat fit error {fit_err_m * 1000:.2f} mm')
print('blobs (smoke, flame) at t=0/30/60/90/150 s:', [counts[min(range(len(times)), key=lambda j: abs(times[j] - s))] for s in (0, 30, 60, 90, 150)])
