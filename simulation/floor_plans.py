"""2D floor plans of QTSC1 cut from its GLB triangles (../fds_fire/qtsc1_tris.npz, local metres, z up)."""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from build_fire_scenario import SLABS

CUT_ABOVE_SLAB = 1.2
GRID = 0.05
# Ground-floor ways out, from the door objects of the GLB (Side_EntranceDoors, Main_NorthDoors, Entrance_Steps).
F01_EXITS = [{'id': 'stair-W', 'x': -23.0, 'y': -1.0}, {'id': 'stair-E', 'x': 23.0, 'y': -1.0},
             {'id': 'north', 'x': 0.0, 'y': 20.3}, {'id': 'south', 'x': 0.0, 'y': -8.0}]


@dataclass
class Core:
    id: str  # W | E (stairs) | LIFT
    bbox: tuple
    door: tuple


def section(tris, z):
    """Segments (x0, y0, x1, y1) where the plane at height z cuts the triangles."""
    tris = np.asarray(tris, dtype=float)
    d = tris[:, :, 2] - (z + 1e-6)  # nudge so no vertex lies exactly on the plane
    tris = tris[(d.min(1) < 0) & (d.max(1) > 0)]
    d = d[(d.min(1) < 0) & (d.max(1) > 0)]
    points = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        crosses = d[:, a] * d[:, b] < 0
        t = np.where(crosses, d[:, a] / np.where(crosses, d[:, a] - d[:, b], 1), 0)
        p = tris[:, a, :2] + (tris[:, b, :2] - tris[:, a, :2]) * t[:, None]
        points.append((crosses, p))
    out = set()
    for i in range(len(tris)):
        pair = [p[i] for crosses, p in points if crosses[i]]
        if len(pair) != 2:
            continue
        (x0, y0), (x1, y1) = (np.round(q / GRID) * GRID for q in pair)
        if (x0, y0) == (x1, y1):
            continue
        key = tuple(round(v, 2) for v in ((x0, y0, x1, y1) if (x0, y0) < (x1, y1) else (x1, y1, x0, y0)))
        out.add(key)
    return sorted(out)


def simplify(segments, min_len=0.2):
    """Merge touching collinear segments, then drop short ones."""
    segs = {i: s for i, s in enumerate(segments)}
    changed = True
    while changed:
        changed = False
        ends = defaultdict(set)
        for i, (x0, y0, x1, y1) in segs.items():
            ends[(x0, y0)].add(i)
            ends[(x1, y1)].add(i)
        for point, ids in ends.items():
            if len(ids) != 2 or not ids <= segs.keys():
                continue
            a, b = (segs[i] for i in ids)
            others = [q for s in (a, b) for q in ((s[0], s[1]), (s[2], s[3])) if q != point]
            if len(others) != 2:
                continue
            (px, py), (qx, qy) = others
            ux, uy = point[0] - px, point[1] - py
            vx, vy = qx - point[0], qy - point[1]
            if abs(ux * vy - uy * vx) > 1e-6 * max(1.0, np.hypot(ux, uy) * np.hypot(vx, vy)) or ux * vx + uy * vy <= 0:
                continue
            for i in ids:
                del segs[i]
            segs[max(segs, default=-1) + 1 + len(segments)] = (px, py, qx, qy)
            changed = True
            break
    return sorted(s for s in segs.values() if np.hypot(s[2] - s[0], s[3] - s[1]) >= min_len)


def cores_at(segments):
    """Stairs (W/E at the corners) and lift banks (centre) from the core section, grouped on a 1 m grid."""
    cell_of = {}
    for i, (x0, y0, x1, y1) in enumerate(segments):
        steps = max(1, int(np.hypot(x1 - x0, y1 - y0) / 0.5))
        for k in range(steps + 1):
            cell_of.setdefault((round(x0 + (x1 - x0) * k / steps), round(y0 + (y1 - y0) * k / steps)), set()).add(i)
    seen, cores = set(), []
    for start in cell_of:
        if start in seen:
            continue
        stack, members = [start], set()
        seen.add(start)
        while stack:
            cell = stack.pop()
            members |= cell_of[cell]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    near = (cell[0] + dx, cell[1] + dy)
                    if near in cell_of and near not in seen:
                        seen.add(near)
                        stack.append(near)
        xs = [v for i in members for v in (segments[i][0], segments[i][2])]
        ys = [v for i in members for v in (segments[i][1], segments[i][3])]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        if (x1 - x0) * (y1 - y0) < 6:
            continue
        centre = (x0 + x1) / 2
        kind = ('W' if centre < 0 else 'E') if abs(centre) > 15 else 'LIFT' if abs(centre) < 8 else None
        if kind:
            door_x = x1 if centre < 0 else x0  # the side facing the middle of the floor
            cores.append(Core(kind, (x0, y0, x1, y1), (door_x, (y0 + y1) / 2)))
    return cores


def floor_triangles(tris, slab, tolerance=0.6):
    """2D triangles of the walkable floor: near-horizontal faces of the floor's interior mesh at slab height."""
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    flat = np.abs(normal[:, 2]) > 0.95 * np.linalg.norm(normal, axis=1)
    near = np.abs(tris[:, :, 2].mean(1) - slab) < tolerance
    return tris[flat & near][:, :, :2]


def floor_plans(npz):
    names = list(npz['obj_names'])
    tris, ids = npz['tris'], npz['obj_ids']

    def mesh(prefix):
        return tris[ids == next(i for i, n in enumerate(names) if n.startswith(prefix))]

    # Facade: main block plus the curved south front, its side blocks and the podium (lower floors).
    block = np.concatenate([mesh(n) for n in ('Main_Block', 'Front_CurvedGlass', 'Front_SideBlocks', 'Front_CurvedBand',
                                               'Podium', 'Podium_Glass', 'Top_Setback')])
    core = mesh('Int_Cores_Elevators_Stairs')
    plans = {}
    for floor, slab in SLABS.items():
        z = slab + CUT_ABOVE_SLAB
        plans[floor] = {
            # The basement has no facade; it uses the ground-floor outline (same footprint).
            'outline': simplify(section(block, min(max(z, 1.5), 36.0))),
            'walls': simplify(section(mesh(f'Int_{floor}_'), z)),
            'cores': cores_at(simplify(section(core, z), min_len=0)),
            'floor': floor_triangles(mesh(f'Int_{floor}_'), slab),
        }
    return plans
