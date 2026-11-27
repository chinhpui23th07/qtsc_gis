"""Build 10 low-poly vehicles for the QTSC ArcGIS scene and export one GLB each.

Run: blender --background --python build_vehicles.py -- [out_dir] [only_name ...]
Blender frame: metres, Z up, vehicle front = +Y. glTF export (+Y up) maps Blender +Y -> glTF -Z,
so the exported nose faces -Z as required. Origin = ground centre of the bounding box.
"""
import bpy, bmesh, math, sys, os, json
import numpy as np
from mathutils import Vector, Matrix

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGV[0] if ARGV else os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")
ONLY = set(ARGV[1:])

# ---------------------------------------------------------------- materials
MATS = {}

def mat(name, rgb, metal=0.0, rough=0.5, emit=0.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*rgb, 1)
        b.inputs["Emission Strength"].default_value = emit
    m.diffuse_color = (*rgb, 1)
    MATS[name] = m
    return m

def common_mats():
    return dict(
        glass=mat("glass_dark", (0.015, 0.02, 0.025), 0.0, 0.05),
        tire=mat("tire", (0.035, 0.035, 0.035), 0.0, 0.92),
        rim=mat("rim", (0.22, 0.22, 0.23), 0.6, 0.4),
        trim=mat("trim_black", (0.04, 0.04, 0.045), 0.0, 0.6),
        chrome=mat("chrome", (0.75, 0.75, 0.76), 1.0, 0.2),
        head=mat("headlight", (0.95, 0.95, 0.9), 0.0, 0.15, emit=0.6),
        tail=mat("taillight", (0.7, 0.03, 0.03), 0.0, 0.25, emit=0.4),
        amber=mat("indicator", (0.95, 0.5, 0.05), 0.0, 0.3, emit=0.3),
        engine=mat("engine_grey", (0.18, 0.18, 0.19), 0.6, 0.5),
    )

# ---------------------------------------------------------------- mesh helpers
PARTS = []
DECALS = []  # (world matrix of a unit cube, linear rgb, facing axis or None)

def decal(rgb, loc, size, rot=None, facing=None, only=None):
    """Paint every surface texel inside this box with rgb (facing: only faces whose normal points that way)."""
    M = Matrix.Translation(Vector(loc))
    if rot is not None:
        M = M @ (rot.to_matrix().to_4x4() if hasattr(rot, "to_matrix") else rot.to_4x4())
    DECALS.append((M @ Matrix.Diagonal((*size, 1)), rgb, None if facing is None else Vector(facing).normalized(), only))

def obj_from_bm(bm, m, name="part"):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    PARTS.append(o)
    return o

def xform(bm, loc=(0, 0, 0), rot=None, scale=(1, 1, 1)):
    M = Matrix.Translation(Vector(loc))
    if rot is not None:
        M = M @ (rot.to_matrix().to_4x4() if hasattr(rot, "to_matrix") else rot)
    M = M @ Matrix.Diagonal((*scale, 1))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)

def box(m, loc, size, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    xform(bm, loc, rot, size)
    return obj_from_bm(bm, m, "box")

def sphere(m, loc, r, scale=(1, 1, 1), seg=10, rings=7, zmin=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
    if zmin is not None:  # cut the sphere into a dome (helmet)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < zmin - 1e-4], context="VERTS")
    xform(bm, loc, None, scale)
    return obj_from_bm(bm, m, "sphere")

def cyl_between(m, a, b, r1, r2=None, seg=8, cap=True, oval=1.0):
    a, b = Vector(a), Vector(b)
    d = b - a
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, segments=seg, radius1=r1,
                          radius2=r1 if r2 is None else r2, depth=d.length)
    bmesh.ops.scale(bm, vec=(1, oval, 1), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, d.length / 2), verts=bm.verts)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    xform(bm, a, q)
    return obj_from_bm(bm, m, "cyl")

def wheel_x(m_tire, m_rim, x_out, y, r, w, seg=18, rim_frac=0.62, hub=None):
    """Wheel on the side whose outer face is at x_out (sign gives the side)."""
    s = 1 if x_out > 0 else -1
    cyl_between(m_tire, (x_out - s * w, y, r), (x_out, y, r), r, seg=seg)
    cyl_between(m_rim, (x_out - s * 0.01, y, r), (x_out + s * 0.006, y, r), r * rim_frac, seg=seg)
    if hub:
        cyl_between(hub, (x_out, y, r), (x_out + s * 0.012, y, r), r * 0.18, seg=8)

def half_disc_x(m, x, y, zc, r, seg=12, r_in=0.0, thick=0.0):
    """Upper half disc / ring in a YZ plane (wheel well or arch flare), never below the axle."""
    bm = bmesh.new()
    outer = [bm.verts.new((x, y + r * math.cos(math.pi * i / seg), zc + r * math.sin(math.pi * i / seg)))
             for i in range(seg + 1)]
    if r_in <= 0:
        bm.faces.new(outer)
    else:
        inner = [bm.verts.new((x, y + r_in * math.cos(math.pi * i / seg), zc + r_in * math.sin(math.pi * i / seg)))
                 for i in range(seg + 1)]
        for i in range(seg):
            bm.faces.new((outer[i], outer[i + 1], inner[i + 1], inner[i]))
    if thick:
        ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
        bmesh.ops.translate(bm, vec=(-math.copysign(thick, x), 0, 0),
                            verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(bm, m, "arch")

def superellipse_ring(hw, zb, zt, n, p):
    zc, hh = (zb + zt) / 2, (zt - zb) / 2
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        c, s = math.cos(t), math.sin(t)
        pts.append((hw * math.copysign(abs(c) ** (2 / p), c), zc + hh * math.copysign(abs(s) ** (2 / p), s)))
    return pts

def car_ring(hw, zb, zt):
    """Car body section: tucked sill, flat side, crisp shoulder crease, crowned top."""
    zs = zt - min(0.09, 0.3 * (zt - zb))
    R = [(hw - 0.09, zb), (hw - 0.015, zb + 0.045), (hw, zb + 0.45 * (zs - zb)), (hw - 0.004, zs),
         (hw - 0.05, zt - 0.014), (hw - 0.14, zt - 0.003), (hw * 0.45, zt)]
    return [(0, zb)] + R + [(0, zt)] + [(-x, z) for x, z in reversed(R)]

def loft(m, stations, n=20, p=5.0, accent=None, ring=None):
    """Closed body along Y. stations: (y, half_width, z_bottom, z_top). accent=(mat, z_max) recolours low faces."""
    bm = bmesh.new()
    rings = []
    for (y, hw, zb, zt) in stations:
        pts = ring(hw, zb, zt) if ring else superellipse_ring(hw, zb, zt, n, p)
        rings.append([bm.verts.new((x, y, z)) for x, z in pts])
    n = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = obj_from_bm(bm, m, "loft")
    if accent:
        o.data.materials.append(accent[0])
        for f in o.data.polygons:
            if f.center.z < accent[1]:
                f.material_index = 1
    return o

def greenhouse(paint, glass, stations, win_top=0.9, side_glass=(-99, 99), rear_glass=True):
    """Cabin over the belt line. stations: (y, hw_bottom, hw_top, z_bottom, z_top), front first.
    Faces get glass or paint by orientation: roof (up) and the band above win_top stay paint."""
    bm = bmesh.new()
    rings = []
    for (y, hwb, hwt, zb, zt) in stations:
        zw = zb + win_top * (zt - zb)
        hww = hwb + (hwt - hwb) * win_top
        r = min(0.06, (zt - zb) * 0.3)
        prof = [(-hwb, zb), (-hww, zw), (-hwt, zt - r * 0.5), (-hwt + r, zt),
                (hwt - r, zt), (hwt, zt - r * 0.5), (hww, zw), (hwb, zb)]
        rings.append([bm.verts.new((x, y, z)) for x, z in prof])
    k = len(rings[0])
    for a, b in zip(rings, rings[1:]):
        for i in range(k - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    bm.faces.new(rings[0]); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = obj_from_bm(bm, paint, "cabin")
    o.data.materials.append(glass)
    for f in o.data.polygons:
        nx, ny, nz = f.normal
        c = f.center
        if nz > 0.95:
            continue  # flat roof; raked screens (nz ~0.85) stay glass
        if ny > 0.45:
            f.material_index = 1  # windscreen / front
        elif ny < -0.45:
            f.material_index = 1 if rear_glass else 0
        elif abs(nx) > 0.5:
            # side: glass below window top line, only inside the glazed span
            st = stations
            # window top z at this y (linear interpolation)
            for s0, s1 in zip(st, st[1:]):
                if s1[0] <= c.y <= s0[0] or s0[0] <= c.y <= s1[0]:
                    t = 0 if s0[0] == s1[0] else (c.y - s0[0]) / (s1[0] - s0[0])
                    zb = s0[3] + t * (s1[3] - s0[3]); zt = s0[4] + t * (s1[4] - s0[4])
                    break
            else:
                zb, zt = st[0][3], st[0][4]
            zw = zb + win_top * (zt - zb)
            if c.z < zw + 1e-3 and side_glass[0] <= c.y <= side_glass[1]:
                f.material_index = 1
    return o

def pillar(m, y, gh_station, width=0.09, side_out=0.006):
    """Body-coloured window pillar on both sides at y, following the cabin slope."""
    _, hwb, hwt, zb, zt = gh_station
    for s in (-1, 1):
        a = (s * (hwb + side_out), y, zb)
        b = (s * (hwt + side_out), y, zt - 0.02)
        d = Vector(b) - Vector(a)
        rot = Vector((0, 0, 1)).rotation_difference(d.normalized())
        box(m, ((a[0] + b[0]) / 2, y, (a[2] + b[2]) / 2), (0.02, width, d.length), rot)

def cut_wells(o, wells, m):
    """Boolean real wheel wells into the body. wells: (y, zc, radius, x_inner, x_outer)."""
    bm = bmesh.new()
    for (y, zc, r, xi, xo) in wells:
        g = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=r, radius2=r, depth=abs(xo - xi))
        vs = g["verts"]
        bmesh.ops.rotate(bm, verts=vs, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"))
        bmesh.ops.translate(bm, verts=vs, vec=((xi + xo) / 2, y, zc))
    me = bpy.data.meshes.new("cutter"); bm.to_mesh(me); bm.free(); me.materials.append(m)
    cut = bpy.data.objects.new("cutter", me); bpy.context.scene.collection.objects.link(cut)
    mod = o.modifiers.new("wells", "BOOLEAN"); mod.operation = "DIFFERENCE"; mod.object = cut
    mod.solver = "EXACT"; mod.material_mode = "TRANSFER"
    dg = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear(); old = o.data; o.data = new
    bpy.data.meshes.remove(old); bpy.data.objects.remove(cut); bpy.data.meshes.remove(me)

def tyre(m_tire, m_rim, x_out, y, r, w, seg=18):
    """Lathed tyre with rounded shoulders, recessed rim face, plus painted spokes."""
    s = 1 if x_out > 0 else -1
    prof = [(r * 0.66, 0.0), (r * 0.93, 0.0), (r, 0.035), (r, w - 0.035), (r * 0.93, w), (r * 0.66, w)]
    bm = bmesh.new()
    rings = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        rings.append([bm.verts.new((x_out - s * d, y + rr * math.cos(a), r + rr * math.sin(a))) for rr, d in prof])
    for i in range(seg):
        A, B = rings[i], rings[(i + 1) % seg]
        for k in range(len(prof) - 1):
            bm.faces.new((A[k], A[k + 1], B[k + 1], B[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj_from_bm(bm, m_tire, "tyre")
    face = x_out - s * 0.014
    cyl_between(m_rim, (x_out - s * (w - 0.01), y, r), (face, y, r), r * 0.66, seg=seg)
    for k in range(5):  # spokes painted on the dark rim face
        a = 2 * math.pi * k / 5 + 0.3
        rot = Matrix.Rotation(a, 4, "X")
        decal((0.62, 0.63, 0.65), (face, y - math.sin(a) * r * 0.33, r + math.cos(a) * r * 0.33),
              (0.03, 0.055, r * 0.6), rot, facing=(s, 0, 0))
    decal((0.62, 0.63, 0.65), (face, y, r), (0.03, r * 0.3, r * 0.3), facing=(s, 0, 0))
    decal((0.08, 0.08, 0.09), (face, y, r), (0.03, r * 0.1, r * 0.1), facing=(s, 0, 0))

def interp_station(stations, y):
    for s0, s1 in zip(stations, stations[1:]):
        if min(s0[0], s1[0]) <= y <= max(s0[0], s1[0]):
            t = (y - s0[0]) / (s1[0] - s0[0])
            return tuple(a + t * (b - a) for a, b in zip(s0, s1))
    raise ValueError(y)

# ---------------------------------------------------------------- cars
def smooth_stations(st):
    """Insert a Catmull-Rom midpoint between stations: smoother side/plan curves for ~2x rings."""
    out = []
    for i in range(len(st) - 1):
        p0, p1, p2, p3 = st[max(i - 1, 0)], st[i], st[i + 1], st[min(i + 2, len(st) - 1)]
        out.append(p1)
        cr = [-0.0625 * a + 0.5625 * b + 0.5625 * c - 0.0625 * d for a, b, c, d in zip(p0, p1, p2, p3)]
        # y stays linear (uneven spacing overshoots); other fields limited to a small bulge
        mid = [(p1[0] + p2[0]) / 2] + [min(max(v, min(b, c) - 0.02), max(b, c) + 0.02)
                                      for v, b, c in zip(cr[1:], p1[1:], p2[1:])]
        out.append(tuple(mid))
    return out + [st[-1]]

def car(spec):
    c = common_mats()
    paint = mat("paint", spec["color"], spec.get("metal", 0.15), 0.28)
    body_st = spec["body"]
    accent = (mat("accent", spec["accent"][0], 0.15, 0.3), spec["accent"][1]) if "accent" in spec else None
    if spec.get("cladding"):
        accent = (c["trim"], spec["cladding"])
    body = loft(paint, smooth_stations(body_st), accent=accent, ring=car_ring)
    hw = max(s[1] for s in body_st)
    yf, yr = body_st[0][0], body_st[-1][0]
    r, tw = spec["wheel_r"], spec.get("tire_w", 0.22)
    cut_wells(body, [(ya, r + 0.03, r + 0.065, s * (hw - 0.34), s * (hw + 0.3))
                     for ya in spec["axles"] for s in (-1, 1)], c["trim"])
    gh = spec["cabin"]
    greenhouse(paint, c["glass"], gh, spec.get("win_top", 0.9), spec.get("side_glass", (-99, 99)),
               spec.get("rear_glass", True))
    for y in spec.get("pillars", []):
        pillar(c["trim"] if spec.get("black_pillars", True) else paint, y, interp_station(gh, y))
    for ya in spec["axles"]:
        for s in (-1, 1):
            tyre(c["tire"], c["rim"], s * (hw - 0.025), ya, r, tw)
            if spec.get("arch_flare"):
                half_disc_x(c["trim"], s * (hw + 0.03), ya, r + 0.03, r + 0.13, r_in=r + 0.06, thick=0.06)
    for s in (-1, 1):  # mirrors at the windscreen base
        m0 = gh[0]
        sphere(paint, (s * (m0[1] + 0.12), m0[0] - 0.22, m0[3] + 0.1), 1.0, (0.08, 0.045, 0.055), seg=10, rings=6)
        decal((0.03, 0.03, 0.035), (s * (m0[1] + 0.12), m0[0] - 0.29, m0[3] + 0.1), (0.13, 0.06, 0.08), facing=(0, -1, 0))
        box(c["trim"], (s * (m0[1] + 0.04), m0[0] - 0.22, m0[3] + 0.07), (0.07, 0.04, 0.03))

    # ---- painted detail (texture only)
    DARK, GREY, LAMP, CHROME = (0.02, 0.02, 0.022), (0.12, 0.12, 0.13), (0.80, 0.82, 0.85), (0.55, 0.56, 0.58)
    RED, RED2, AMB, PLATE = (0.35, 0.01, 0.01), (0.75, 0.04, 0.03), (0.9, 0.42, 0.04), (0.85, 0.86, 0.84)
    f0 = body_st[0]; r0 = body_st[-1]
    fz, tz = spec["light_z"], spec.get("tail_z", spec["light_z"] + 0.05)
    lw = spec.get("lamp_w", 0.30)
    for s in (-1, 1):
        lx = s * (f0[1] - 0.06 - lw / 2)
        decal(GREY, (lx, yf - 0.05, fz), (lw + 0.02, 0.3, 0.11), facing=(0, 1, 0))
        decal(LAMP, (lx + s * 0.02, yf - 0.05, fz + 0.005), (lw - 0.06, 0.3, 0.075), facing=(0, 1, 0))
        decal(AMB, (s * (f0[1] - 0.07), yf - 0.05, fz), (0.05, 0.3, 0.075), facing=(0, 1, 0))
        tx = s * (r0[1] - 0.12)
        decal(RED, (tx, yr + 0.06, tz), (0.30, 0.3, 0.14))
        decal(RED2, (tx - s * 0.02, yr + 0.06, tz + 0.01), (0.20, 0.3, 0.06))
    gw = f0[1] - lw - 0.12
    decal(DARK, (0, yf - 0.05, fz - 0.02), (2 * gw, 0.3, 0.12), facing=(0, 1, 0))         # grille
    for k in (-1, 0, 1):
        decal(GREY, (0, yf - 0.05, fz - 0.02 + k * 0.035), (2 * gw - 0.04, 0.3, 0.008), facing=(0, 1, 0))
    decal(DARK, (0, yf - 0.05, f0[2] + 0.05), (f0[1] * 1.3, 0.3, 0.06), facing=(0, 1, 0))    # lower intake
    decal(PLATE, (0, yf - 0.05, f0[2] + 0.15), (0.47, 0.3, 0.11), facing=(0, 1, 0))
    decal(DARK, (0, yr + 0.05, r0[2] + 0.1), (r0[1] * 1.7, 0.3, 0.1), facing=(0, -1, 0))    # rear diffuser
    # bumper split lines wrapping the front and rear corners
    decal(DARK, (0, yf - 0.12, fz - 0.1), (hw * 2.2, 0.4, 0.018), only="paint")
    decal(DARK, (0, yr + 0.12, tz - 0.12), (hw * 2.2, 0.4, 0.018), only="paint")
    decal(PLATE, (0, yr + 0.05, spec.get("plate_z", r0[2] + 0.28)), (0.40, 0.3, 0.14), facing=(0, -1, 0))
    belt = gh[0][3]
    for s in (-1, 1):
        # belt moulding and sill
        decal(DARK, (s * gh[1][1], (gh[0][0] + gh[-1][0]) / 2, belt + 0.01),
              (0.25, abs(gh[0][0] - gh[-1][0]), 0.035), facing=(s, 0, 0))
        decal(DARK, (s * hw, (yf + yr) / 2, body_st[2][2] + 0.04), (0.2, abs(yf - yr) * 0.7, 0.05), facing=(s, 0, 0))
        doors = spec.get("doors", [])
        for d in doors:
            st = interp_station(body_st, d)
            decal(DARK, (s * st[1], d, (st[2] + st[3]) / 2 + 0.03), (0.2, 0.014, st[3] - st[2] - 0.08), facing=(s, 0, 0))
        for d0, d1 in zip(doors, doors[1:]):
            st = interp_station(body_st, d1 + 0.15)
            decal(GREY, (s * st[1], d1 + 0.16, st[3] - 0.12), (0.2, 0.13, 0.028), facing=(s, 0, 0))
    for extra in spec.get("extra", []):
        extra(c, paint)

def pickup_bed(c, paint):
    y0, y1, zb, zf, zt, hw = -0.86, -2.58, 0.48, 0.92, 1.20, 0.93
    L = y0 - y1; ym = (y0 + y1) / 2
    box(paint, (0, ym, (zb + zf) / 2), (hw * 2, L, zf - zb))            # bed tub below the floor
    box(c["trim"], (0, ym, zf + 0.005), (hw * 2 - 0.12, L - 0.1, 0.01))  # bed liner
    for s in (-1, 1):
        box(paint, (s * (hw - 0.03), ym, (zf + zt) / 2), (0.06, L, zt - zf))
    box(paint, (0, y0, (zf + zt) / 2), (hw * 2, 0.06, zt - zf))           # front wall
    box(paint, (0, y1 + 0.03, (zf + zt) / 2), (hw * 2, 0.06, zt - zf))   # tailgate
    for s in (-1, 1):
        decal((0.6, 0.03, 0.02), (s * (hw - 0.04), y1, 1.05), (0.09, 0.3, 0.22), facing=(0, -1, 0))

def van_rear_seam(c, paint):
    decal((0.02, 0.02, 0.02), (0, -2.4, 1.25), (0.014, 0.3, 1.85), facing=(0, -1, 0))
    for y in (0.35, -0.6):  # sliding door seams, right side
        decal((0.02, 0.02, 0.02), (0.97, y, 1.2), (0.3, 0.014, 1.85), facing=(1, 0, 0))
    decal((0.12, 0.12, 0.13), (0.97, -0.45, 1.25), (0.3, 0.14, 0.03), facing=(1, 0, 0))

def roof_rails(c, paint):
    for s in (-1, 1):
        box(c["trim"], (s * 0.66, -0.85, 1.75), (0.04, 2.3, 0.04))

def minibus_door(c, paint):
    # passenger door on the right (+X) side, behind the front wheel
    acc = MATS["accent"]
    box(acc, (1.005, 1.05, 0.72), (0.02, 0.85, 0.76))
    box(c["glass"], (1.005, 1.05, 1.75), (0.02, 0.85, 1.25))
    box(c["trim"], (1.008, 1.05, 1.1), (0.02, 0.03, 2.2))         # door split
    box(c["trim"], (0.92, 1.05, 0.32), (0.18, 0.85, 0.05))         # step
    # blue belt stripe under the windows
    for s in (-1, 1):
        box(acc, (s * 1.003, -0.05, 1.05), (0.01, 5.7, 0.08))

CARS = {
    "hatchback": dict(
        doors=(0.85, -0.45, -1.45),
        color=(0.78, 0.55, 0.08), L=3.9, wheel_r=0.29, axles=(1.2, -1.25), light_z=0.72, tail_z=0.98,
        body=[(1.95, .74, .32, .60), (1.86, .83, .26, .72), (1.5, .85, .22, .81), (0.85, .85, .21, .90),
              (-1.0, .85, .22, .95), (-1.75, .84, .24, .97), (-1.91, .80, .28, .95), (-1.95, .74, .36, .90)],
        cabin=[(0.85, .76, .68, .89, .92), (0.12, .76, .64, .90, 1.49), (-1.55, .76, .64, .95, 1.48),
               (-1.84, .76, .68, .96, 1.32)],
        pillars=[-0.45, -1.45]),
    "sedan": dict(
        doors=(0.95, -0.25, -1.3),
        color=(0.36, 0.37, 0.39), metal=0.6, L=4.5, wheel_r=0.31, axles=(1.35, -1.35), light_z=0.70, tail_z=0.88,
        body=[(2.25, .78, .30, .62), (2.15, .87, .25, .74), (1.8, .90, .22, .82), (1.0, .90, .20, .90),
              (0.0, .90, .20, .92), (-1.2, .90, .22, .95), (-1.9, .88, .25, .98), (-2.18, .85, .30, .95),
              (-2.25, .78, .40, .88)],
        cabin=[(0.95, .80, .70, .89, .92), (0.15, .80, .66, .90, 1.43), (-0.75, .80, .66, .92, 1.42),
               (-1.55, .80, .72, .95, .98)],
        pillars=[-0.25]),
    "suv": dict(
        doors=(1.1, -0.45, -1.4),
        color=(0.93, 0.93, 0.92), L=4.7, wheel_r=0.37, tire_w=0.25, axles=(1.45, -1.35), light_z=0.92, tail_z=1.2,
        cladding=0.55, arch_flare=True, extra=[roof_rails],
        body=[(2.35, .85, .45, .85), (2.25, .93, .40, .98), (1.9, .95, .38, 1.05), (1.1, .95, .36, 1.12),
              (-1.2, .95, .36, 1.15), (-2.1, .94, .38, 1.15), (-2.3, .90, .42, 1.12), (-2.35, .85, .50, 1.05)],
        cabin=[(1.1, .86, .78, 1.11, 1.14), (0.35, .86, .74, 1.12, 1.72), (-2.0, .86, .74, 1.15, 1.71),
               (-2.28, .86, .78, 1.15, 1.60)],
        pillars=[-0.45, -1.4]),
    "mpv": dict(
        doors=(1.3, -0.25),
        color=(0.33, 0.42, 0.48), L=4.6, wheel_r=0.32, axles=(1.4, -1.4), light_z=0.80, tail_z=1.05,
        body=[(2.3, .80, .32, .70), (2.2, .88, .28, .82), (1.8, .90, .26, .92), (1.3, .90, .25, 1.0),
              (-1.9, .90, .26, 1.02), (-2.25, .88, .30, 1.0), (-2.3, .84, .38, .95)],
        cabin=[(1.3, .82, .74, .99, 1.02), (0.45, .82, .70, 1.00, 1.68), (-2.05, .82, .70, 1.02, 1.66),
               (-2.27, .82, .74, 1.02, 1.45)],
        pillars=[-0.25, -1.2]),
    "pickup": dict(
        doors=(1.35, -0.02, -0.8),
        color=(0.68, 0.30, 0.12), L=5.2, wheel_r=0.38, tire_w=0.26, axles=(1.65, -1.43), light_z=0.92, tail_z=1.05,
        arch_flare=True, extra=[pickup_bed],
        body=[(2.6, .85, .48, .85), (2.5, .92, .45, 1.00), (2.0, .93, .42, 1.08), (1.35, .93, .42, 1.12),
              (-0.80, .93, .42, 1.12), (-0.86, .90, .46, 1.08)],
        cabin=[(1.35, .85, .77, 1.11, 1.14), (0.6, .85, .73, 1.12, 1.80), (-0.62, .85, .73, 1.12, 1.79),
               (-0.80, .85, .75, 1.12, 1.68)],
        pillars=[-0.02]),
    "delivery-van": dict(
        doors=(1.0, 0.42),
        color=(0.90, 0.84, 0.68), L=4.8, wheel_r=0.33, axles=(1.55, -1.45), light_z=0.85, tail_z=1.0,
        side_glass=(0.45, 99), rear_glass=False, win_top=0.62, extra=[van_rear_seam],
        body=[(2.4, .88, .32, .80), (2.3, .95, .30, .95), (1.9, .97, .28, 1.05), (1.5, .97, .28, 1.12),
              (-2.3, .97, .28, 1.12), (-2.4, .95, .32, 1.10)],
        cabin=[(1.55, .92, .86, 1.11, 1.14), (0.95, .94, .91, 1.11, 2.27), (-2.34, .95, .92, 1.11, 2.29),
               (-2.40, .95, .92, 1.11, 2.22)]),
    "minibus": dict(
        color=(0.95, 0.95, 0.94), accent=((0.06, 0.25, 0.65), 0.62), L=6.0, wheel_r=0.36, tire_w=0.24,
        axles=(1.95, -1.85), light_z=0.85, tail_z=1.05, win_top=0.85, 
        body=[(3.0, .92, .35, .95), (2.9, .98, .32, 1.05), (2.5, 1.0, .30, 1.1), (-2.85, 1.0, .30, 1.12),
              (-3.0, .96, .35, 1.10)],
        cabin=[(2.95, .96, .92, 1.09, 1.12), (2.62, .97, .93, 1.10, 2.45), (2.3, .97, .93, 1.10, 2.58),
               (-2.88, .97, .93, 1.10, 2.58), (-2.97, .96, .92, 1.10, 2.45)],
        rear_glass=False, extra=[minibus_door, lambda c, p: box(c["glass"], (0, -3.0 + 0.012, 1.85), (1.6, 0.02, 0.95))],
        pillars=[2.15, 1.45, 0.6, -0.3, -1.2, -2.1]),
}

# ---------------------------------------------------------------- riders
def ik(a, c, la, lb, pole):
    a, c, pole = Vector(a), Vector(c), Vector(pole)
    d = c - a
    L = d.length
    assert L < la + lb, f"limb cannot reach: {L:.3f} >= {la + lb:.3f}"
    u = d.normalized()
    x = (la * la + L * L - lb * lb) / (2 * L)
    h = math.sqrt(max(la * la - x * x, 0))
    pp = (pole - u * pole.dot(u)).normalized()
    return a + u * x + pp * h

RIDER_MATS = {"skin", "shirt", "pants", "shoe", "helmet"}

def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (a + ab * t - p).length

def rider(hip, shoulder, grips, ankles, shirt, helmet_rgb):
    """One continuous body: skeleton -> Skin modifier -> Subdivision 1, materials by nearest bone."""
    skin = mat("skin", (0.80, 0.60, 0.47), 0.0, 0.55)
    cloth = mat("shirt", shirt, 0.0, 0.75)
    pants = mat("pants", (0.10, 0.11, 0.15), 0.0, 0.8)
    shoe = mat("shoe", (0.07, 0.06, 0.06), 0.0, 0.6)
    helm = mat("helmet", helmet_rgb, 0.05, 0.25)
    hip, shoulder = Vector(hip), Vector(shoulder)
    sp = lambda t: hip + (shoulder - hip) * t
    J = {}  # name -> (position, (rx, ry))
    J["pelvis"] = (hip, (0.155, 0.11))
    J["waist"] = (sp(0.38), (0.13, 0.09))
    J["chest"] = (sp(0.72), (0.16, 0.105))
    J["top"] = (sp(1.0), (0.11, 0.085))
    J["neck"] = (sp(1.0) + Vector((0, 0.01, 0.09)), (0.048, 0.05))
    bones = [("pelvis", "waist", cloth), ("waist", "chest", cloth), ("chest", "top", cloth),
             ("top", "neck", skin)]
    for s, side, grip, ank in ((-1, "L", grips[0], ankles[0]), (1, "R", grips[1], ankles[1])):
        grip, ank = Vector(grip), Vector(ank)
        sh = shoulder + Vector((s * 0.175, -0.01, -0.04))
        wrist = grip + Vector((-s * 0.0, -0.075, 0.02))  # wrist sits behind the bar, palm over it
        el = ik(sh, wrist, 0.29, 0.25, (s * 0.7, -0.3, -1))
        hand = grip + Vector((s * 0.0, 0.03, -0.025))
        J["sh" + side] = (sh, (0.064, 0.064))
        J["el" + side] = (el, (0.048, 0.048))
        J["wr" + side] = (wrist, (0.037, 0.033))
        J["hd" + side] = (hand, (0.042, 0.028))
        hj = hip + Vector((s * 0.088, 0.03, -0.03))
        kn = ik(hj, ank, 0.43, 0.42, (s * 0.2, 1, 0.5))
        J["hp" + side] = (hj, (0.085, 0.085))
        J["kn" + side] = (kn, (0.058, 0.058))
        J["an" + side] = (ank, (0.043, 0.043))
        bones += [("top", "sh" + side, cloth), ("sh" + side, "el" + side, cloth), ("el" + side, "wr" + side, cloth),
                  ("wr" + side, "hd" + side, skin), ("pelvis", "hp" + side, pants),
                  ("hp" + side, "kn" + side, pants), ("kn" + side, "an" + side, pants)]
        # shoe: rounded, sole on the floor/peg, toe forward
        sphere(shoe, ank + Vector((s * 0.005, 0.07, -0.04)), 0.05, (1.0, 2.5, 0.85), seg=12, rings=7)
    names = list(J)
    me = bpy.data.meshes.new("body")
    me.from_pydata([J[n][0] for n in names], [(names.index(a), names.index(b)) for a, b, _ in bones], [])
    o = bpy.data.objects.new("body", me)
    bpy.context.scene.collection.objects.link(o)
    sk = o.modifiers.new("skin", "SKIN")
    sk.branch_smoothing = 0.6
    sv = me.skin_vertices[0].data
    for i, n in enumerate(names):
        sv[i].radius = J[n][1]
    sv[names.index("pelvis")].use_root = True
    sub = o.modifiers.new("sub", "SUBSURF"); sub.levels = 1
    dg = bpy.context.evaluated_depsgraph_get()
    body_me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    bpy.data.objects.remove(o); bpy.data.meshes.remove(me)
    for m in (cloth, skin, pants):
        body_me.materials.append(m)
    segs = [(J[a][0], J[b][0], [cloth, skin, pants].index(m)) for a, b, m in bones]
    for f in body_me.polygons:
        c = f.center
        k = min(range(len(segs)), key=lambda i: seg_dist(c, segs[i][0], segs[i][1]))
        mi = segs[k][2]
        a, b = bones[k][0], bones[k][1]
        if a in ("pelvis", "waist") or a[:2] in ("hp", "kn"):
            mi = 2 if c.z < hip.z + 0.06 else 0  # one straight hem line round the waist
        elif a == "top" and b == "neck":
            mi = 1 if c.z > J["top"][0].z + 0.02 else 0  # straight collar
        f.material_index = mi
        f.use_smooth = True
    ob = bpy.data.objects.new("body", body_me)
    bpy.context.scene.collection.objects.link(ob)
    PARTS.append(ob)
    # head (slightly egg shaped) and a close-fitting half helmet with a curved visor
    head = J["neck"][0] + Vector((0, 0.015, 0.1))
    sphere(skin, head, 0.098, (0.86, 1.0, 1.1), seg=16, rings=10)
    for s in (-1, 1):  # painted eyes, brows, hair at the nape
        decal((0.03, 0.025, 0.02), head + Vector((s * 0.032, 0.09, 0.012)), (0.022, 0.06, 0.012), facing=(0, 1, 0), only="skin")
        decal((0.06, 0.04, 0.03), head + Vector((s * 0.032, 0.09, 0.04)), (0.03, 0.06, 0.007), facing=(0, 1, 0), only="skin")
    decal((0.45, 0.28, 0.22), head + Vector((0, 0.1, -0.045)), (0.035, 0.06, 0.008), facing=(0, 1, 0), only="skin")
    decal((0.04, 0.03, 0.025), head + Vector((0, -0.075, -0.02)), (0.15, 0.09, 0.07), facing=(0, -1, 0), only="skin")
    hc = head + Vector((0, -0.008, 0.012))
    sphere(helm, hc, 0.118, (0.93, 1.06, 1.0), seg=20, rings=12, zmin=-0.012)
    bm = bmesh.new()
    n = 10
    ring = []
    for i in range(n + 1):
        a = math.radians(-65 + 130 * i / n)  # front arc around +Y
        dx, dy = math.sin(a), math.cos(a)
        inner = hc + Vector((dx * 0.118 * 0.93, dy * 0.118 * 1.06, -0.008))
        outer = hc + Vector((dx * 0.118 * 0.93 * (1 + 0.25 * dy), dy * (0.118 * 1.06 + 0.045 * dy), -0.022))
        ring.append((bm.verts.new(inner), bm.verts.new(outer)))
    for (a0, b0), (a1, b1) in zip(ring, ring[1:]):
        bm.faces.new((a0, a1, b1, b0))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
    obj_from_bm(bm, helm, "visor")

# ---------------------------------------------------------------- motorbikes
def scooter(color, helmet, shirt, electric=False):
    c = common_mats()
    paint = mat("paint", color, 0.35, 0.3)
    seat = mat("seat", (0.06, 0.05, 0.05), 0.0, 0.7)
    r, w = (0.24, 0.11) if electric else (0.25, 0.11)
    yf, yr = (0.60, -0.58) if electric else (0.66, -0.62)
    for y in (yf, yr):
        cyl_between(c["tire"], (-w / 2, y, r), (w / 2, y, r), r, seg=18)
        for s in (-1, 1):
            cyl_between(c["rim"] if not electric or y == yf else c["engine"],
                        (s * w / 2, y, r), (s * (w / 2 + 0.006), y, r), r * (0.62 if y == yf or not electric else 0.75),
                        seg=16)
    p = 2.6 if electric else 3.2
    # rear body under the seat
    loft(paint, [(-0.92, .08, .55, .70), (-0.82, .16, .40, .78), (-0.5, .20, .30, .80),
                 (-0.2, .19, .28, .79), (0.04, .15, .28, .72)], n=16, p=p)
    loft(seat, [(-0.70, .11, .76, .81), (-0.45, .15, .76, .85), (-0.02, .15, .76, .84), (0.06, .12, .74, .80)],
         n=14, p=2.6)
    # floorboard
    box(paint, (0, 0.22, 0.32), (0.34, 0.42, 0.08))
    box(c["trim"], (0, 0.22, 0.365), (0.30, 0.38, 0.01))
    # leg shield + front cowl (one loft rising up to the handlebar)
    loft(paint, [(0.38, .20, .28, .95), (0.46, .21, .38, 1.0), (0.56, .17, .52, 0.97), (0.63, .10, .62, 0.90)],
         n=16, p=p)
    loft(paint, [(0.48, .065, .48, .55), (0.66, .07, .52, .58), (0.86, .065, .40, .48)], n=10, p=2.2)  # fender
    for s in (-1, 1):
        cyl_between(c["engine"], (s * 0.06, yf, r), (s * 0.06, 0.52, 0.62), 0.022, seg=6)
    # handlebar & headset cowl
    hy, hz = 0.43, 1.03
    box(paint, (0, hy + 0.02, hz - 0.02), (0.34, 0.16, 0.10))
    cyl_between(c["engine"], (-0.36, hy, hz), (0.36, hy, hz), 0.014, seg=6)
    for s in (-1, 1):
        cyl_between(c["trim"], (s * 0.27, hy, hz), (s * 0.36, hy, hz), 0.02, seg=8)
        cyl_between(c["engine"], (s * 0.22, hy + 0.02, hz), (s * 0.26, hy - 0.02, hz + 0.20), 0.006, seg=4)
        sphere(c["chrome"], (s * 0.265, hy - 0.025, hz + 0.21), 0.04, (1, 0.3, 0.7), seg=8, rings=5)
        box(c["amber"], (s * 0.15, 0.62, 0.86), (0.05, 0.03, 0.03))
    if electric:
        cyl_between(c["head"], (0, 0.60, 0.86), (0, 0.635, 0.86), 0.075, seg=16)  # round lamp
        cyl_between(c["chrome"], (0, 0.595, 0.86), (0, 0.625, 0.86), 0.085, seg=16)
    else:
        box(c["head"], (0, 0.62, 0.80), (0.16, 0.05, 0.08))
        cyl_between(c["chrome"], (0.12, -0.25, 0.26), (0.12, -0.78, 0.33), 0.05, seg=10)  # muffler
        box(c["engine"], (0.07, -0.38, 0.24), (0.12, 0.45, 0.14))
    box(c["tail"], (0, -0.925, 0.64), (0.14, 0.03, 0.05))
    box(c["trim"], (0, -0.2, 0.18), (0.18, 0.5, 0.05))  # centre stand / underside
    rider(hip=(0, -0.10, 0.88), shoulder=(0, -0.03, 1.36),
          grips=[(-0.32, hy, hz), (0.32, hy, hz)],
          ankles=[(-0.14, 0.17, 0.44), (0.14, 0.17, 0.44)], shirt=shirt, helmet_rgb=helmet)

def underbone(color, helmet, shirt):
    c = common_mats()
    paint = mat("paint", color, 0.35, 0.3)
    seat = mat("seat", (0.06, 0.05, 0.05), 0.0, 0.7)
    r, w = 0.30, 0.085
    yf, yr = 0.64, -0.62
    for y in (yf, yr):
        cyl_between(c["tire"], (-w / 2, y, r), (w / 2, y, r), r, seg=20)
        for s in (-1, 1):
            cyl_between(c["rim"], (s * w / 2, y, r), (s * (w / 2 + 0.005), y, r), r * 0.72, seg=16)
    # underbone frame + engine
    cyl_between(paint, (0, 0.47, 0.88), (0, 0.12, 0.45), 0.045, seg=8)
    box(c["engine"], (0, -0.06, 0.33), (0.24, 0.42, 0.26))
    cyl_between(c["engine"], (-0.12, -0.10, 0.32), (0.12, -0.10, 0.32), 0.11, seg=12)  # crankcase
    box(c["trim"], (-0.07, -0.40, 0.33), (0.05, 0.50, 0.08))  # chain cover
    cyl_between(c["chrome"], (0.12, -0.18, 0.24), (0.13, -0.85, 0.38), 0.045, seg=10)  # muffler
    # rear body, long seat, fenders
    loft(paint, [(-0.93, .06, .58, .70), (-0.82, .13, .48, .76), (-0.45, .15, .42, .77), (-0.05, .13, .42, .73)],
         n=14, p=3.0)
    loft(seat, [(-0.80, .10, .75, .79), (-0.5, .13, .75, .83), (0.05, .13, .74, .82), (0.15, .09, .70, .77)],
         n=14, p=2.6)
    loft(paint, [(0.12, .12, .45, .70), (0.30, .17, .55, .86), (0.42, .16, .62, .92), (0.48, .10, .72, .92)],
         n=14, p=3.0)  # small leg shield around the down tube
    loft(paint, [(0.46, .055, .56, .62), (0.64, .055, .63, .67), (0.86, .05, .50, .56)], n=10, p=2.2)
    loft(paint, [(-0.40, .06, .58, .64), (-0.62, .06, .64, .68), (-0.90, .06, .55, .60)], n=10, p=2.2)
    for s in (-1, 1):
        cyl_between(c["chrome"], (s * 0.05, yf, r), (s * 0.05, 0.50, 0.92), 0.02, seg=6)
        cyl_between(c["engine"], (s * 0.09, yr, r), (s * 0.12, -0.42, 0.66), 0.025, seg=6)  # shocks
        cyl_between(c["trim"], (s * 0.10, -0.05, 0.35), (s * 0.24, -0.05, 0.35), 0.014, seg=6)  # footpegs
    hy, hz = 0.42, 1.02
    box(paint, (0, hy + 0.06, hz - 0.03), (0.30, 0.18, 0.12))  # headlight cowl
    box(c["head"], (0, hy + 0.155, hz - 0.05), (0.14, 0.02, 0.07))
    cyl_between(c["engine"], (-0.36, hy, hz), (0.36, hy, hz), 0.013, seg=6)
    for s in (-1, 1):
        cyl_between(c["trim"], (s * 0.27, hy, hz), (s * 0.36, hy, hz), 0.02, seg=8)
        cyl_between(c["engine"], (s * 0.2, hy, hz), (s * 0.25, hy - 0.04, hz + 0.22), 0.006, seg=4)
        sphere(c["chrome"], (s * 0.255, hy - 0.045, hz + 0.23), 0.04, (1, 0.3, 0.7), seg=8, rings=5)
        box(c["amber"], (s * 0.13, hy + 0.12, hz - 0.08), (0.04, 0.03, 0.03))
    box(c["tail"], (0, -0.935, 0.66), (0.12, 0.03, 0.05))
    rider(hip=(0, -0.17, 0.88), shoulder=(0, -0.04, 1.35),
          grips=[(-0.32, hy, hz), (0.32, hy, hz)],
          ankles=[(-0.19, -0.03, 0.40), (0.19, -0.03, 0.40)], shirt=shirt, helmet_rgb=helmet)

BIKES = {
    "scooter-rider": (1.9, lambda: scooter((0.42, 0.03, 0.07), (0.93, 0.87, 0.70), (0.12, 0.18, 0.32))),
    "underbone-rider": (1.9, lambda: underbone((0.04, 0.13, 0.38), (0.95, 0.95, 0.95), (0.30, 0.33, 0.25))),
    "electric-scooter-rider": (1.8, lambda: scooter((0.92, 0.89, 0.80), (0.50, 0.51, 0.53), (0.45, 0.62, 0.78),
                                                    electric=True)),
}

# ---------------------------------------------------------------- finish & export
def reset():
    PARTS.clear(); MATS.clear(); DECALS.clear()
    for im in list(bpy.data.images):
        bpy.data.images.remove(im)
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    for coll in (bpy.data.meshes, bpy.data.materials):
        for d in list(coll):
            coll.remove(d)

def lin2srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)

def bake_texture(o, size, decals):
    """One shared base-colour texture: material colour + painted decals, multiplied by baked AO."""
    me = o.data
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.006, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    # --- AO from Cycles, with a ground plane for contact shadow
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 64
    if not sc.world:
        sc.world = bpy.data.worlds.new("w")
    sc.world.light_settings.distance = 0.6
    pm = bpy.data.meshes.new("ground"); pm.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new("ground", pm); sc.collection.objects.link(ground)
    ao = bpy.data.images.new(o.name + "_ao", size, size, float_buffer=True)
    for m in me.materials:
        n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = ao; m.node_tree.nodes.active = n
    bpy.ops.object.bake(type="AO", margin=8, use_selected_to_active=False)
    aop = np.empty(size * size * 4, np.float32); ao.pixels.foreach_get(aop)
    aop = aop.reshape(size, size, 4)[..., 0]
    for _ in range(2):  # denoise: two separable box blurs (AO is low frequency; the bake margin covers edges)
        for ax in (0, 1):
            aop = sum(np.roll(aop, d, ax) for d in (-2, -1, 0, 1, 2)) / 5
    bpy.data.objects.remove(ground); bpy.data.meshes.remove(pm)
    # --- rasterise base colour + decals in UV space (texel -> 3D position)
    cols = [np.array(m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value[:3]) for m in me.materials]
    img = np.zeros((size, size, 3), np.float32); pos = np.zeros((size, size, 3), np.float32)
    nrm = np.zeros((size, size, 3), np.float32); hit = np.zeros((size, size), bool)
    mid = np.zeros((size, size), np.int16)
    me.calc_loop_triangles()
    uvl = me.uv_layers.active.data
    co = np.array([v.co for v in me.vertices])
    for lt in me.loop_triangles:
        uv = np.array([uvl[l].uv for l in lt.loops]) * size
        V = co[list(lt.vertices)]
        x0, y0 = np.maximum(np.floor(uv.min(0) - 1).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(uv.max(0) + 1).astype(int), size)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = uv
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
        l1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
        l2 = 1 - l0 - l1
        eps = 1.0 / max(abs(den) ** 0.5, 1.0)  # ~1 texel of slack so edges are covered
        inside = (l0 >= -eps) & (l1 >= -eps) & (l2 >= -eps)
        if not inside.any():
            continue
        iy, ix = (gy[inside] - 0.5).astype(int), (gx[inside] - 0.5).astype(int)
        L = np.clip(np.stack([l0[inside], l1[inside], l2[inside]], 1), 0, 1)
        L /= L.sum(1, keepdims=True)
        img[iy, ix] = cols[lt.material_index]
        pos[iy, ix] = L @ V
        nrm[iy, ix] = lt.normal[:]
        mid[iy, ix] = lt.material_index
        hit[iy, ix] = True
    P = pos[hit]; N = nrm[hit]; C = img[hit]; MI = mid[hit]
    names = [m.name for m in me.materials]
    Ph = np.c_[P, np.ones(len(P))]
    for M, rgb, facing, only in decals:
        loc = Ph @ np.array(M.inverted()).T
        m = np.all(np.abs(loc[:, :3]) <= 0.5, 1)
        if facing is not None:
            m &= N @ np.array(facing) > 0.35
        if only is not None:
            m &= MI == (names.index(only) if only in names else -1)
        C[m] = rgb
    img[hit] = C
    img *= (0.28 + 0.72 * aop)[..., None]
    for _ in range(10):  # dilate into the gutters so mip levels do not bleed
        emp = ~hit
        if not emp.any():
            break
        acc = np.zeros_like(img); cnt = np.zeros((size, size), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh = np.roll(hit, (dy, dx), (0, 1)); si = np.roll(img, (dy, dx), (0, 1))
            acc += si * sh[..., None]; cnt += sh
        fill = emp & (cnt > 0)
        img[fill] = acc[fill] / cnt[fill][:, None]; hit |= fill
    out = bpy.data.images.new(o.name + "_basecolor", size, size)
    rgba = np.concatenate([lin2srgb(img), np.ones((size, size, 1))], 2).astype(np.float32)
    out.pixels.foreach_set(rgba.ravel()); out.file_format = "JPEG"; out.pack()
    for m in me.materials:
        nt = m.node_tree
        for n in [n for n in nt.nodes if n.type == "TEX_IMAGE"]:
            nt.nodes.remove(n)
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = out
        nt.links.new(t.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
    bpy.data.images.remove(ao)

def finish(name, length):
    bpy.ops.object.select_all(action="DESELECT")
    for o in PARTS:
        o.select_set(True)
    bpy.context.view_layer.objects.active = PARTS[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    me = o.data
    # merge duplicate material slots created per part
    slots = {}
    remap = []
    for m in me.materials:
        remap.append(slots.setdefault(m.name, (len(slots), m))[0])
    uniq = [m for _, m in sorted(slots.values(), key=lambda t: t[0])]
    idx = [remap[p.material_index] for p in me.polygons]
    me.materials.clear()
    for m in uniq:
        me.materials.append(m)
    for p, i in zip(me.polygons, idx):
        p.material_index = i
    # uniform scale to the exact spec length, then origin = ground centre of the bbox
    xs, ys, zs = zip(*[v.co for v in me.vertices])
    k = length / (max(ys) - min(ys))
    T = Matrix.Translation((-(max(xs) + min(xs)) / 2 * k, -(max(ys) + min(ys)) / 2 * k, -min(zs) * k)) @ \
        Matrix.Diagonal((k, k, k, 1))
    me.transform(T)
    decals = [(T @ M, rgb, f, only) for M, rgb, f, only in DECALS]
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    for f in bm.faces:
        f.smooth = True
    soft = {i for i, m in enumerate(me.materials) if m.name in RIDER_MATS}  # people stay smooth
    for e in bm.edges:
        if all(f.material_index in soft for f in e.link_faces) and len(e.link_faces) == 2:
            continue
        if len(e.link_faces) != 2 or e.calc_face_angle(0) > math.radians(40) or \
                e.link_faces[0].material_index != e.link_faces[1].material_index:
            e.smooth = False
    bm.to_mesh(me); bm.free()
    me.validate()
    bake_texture(o, 1024 if length > 3 else 512, decals)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    xs, ys, zs = zip(*[v.co for v in me.vertices])
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=True, export_image_format="JPEG",
                              export_image_quality=82)
    return dict(file=name + ".glb", tris=tris, materials=[m.name for m in uniq],
                size_m=dict(width=round(max(xs) - min(xs), 3), length=round(max(ys) - min(ys), 3),
                            height=round(max(zs) - min(zs), 3)), scale_fix=round(k, 4))

report = []
for name, (L, fn) in BIKES.items():
    if ONLY and name not in ONLY:
        continue
    reset(); fn(); report.append(finish(name, L))
for name, spec in CARS.items():
    if ONLY and name not in ONLY:
        continue
    reset(); car(spec); report.append(finish(name, spec["L"]))
with open(os.path.join(OUT, "manifest.json"), "w") as fh:
    json.dump(dict(units="m", up="+Y", forward="-Z", origin="ground centre", vehicles=report), fh, indent=1)
for r in report:
    print("VEHICLE", json.dumps(r))
