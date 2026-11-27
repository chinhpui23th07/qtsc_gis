"""High-detail (semi-realistic) version of the 16 QTSC pedestrians. Same rig, bone names, animations and
character table as build_pedestrians.py, but with a smooth skinned body, a modelled face, hands with fingers,
shaped shoes, hair volumes and clothing shells that have thickness and folds. Meant for machines with a GPU.

Run: blender --background --factory-startup --python build_pedestrians_hq.py -- [out_dir] [only_name ...]
Frame/units/origin conventions are identical to build_pedestrians.py (Blender +Y front -> glTF -Z).
"""
import bpy, bmesh, math, sys, os, json
from mathutils import Vector, Matrix, Euler, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pedestrians as v1  # animation + character table are shared

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGV[0] if ARGV else os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports_hq")
ONLY = set(ARGV[1:])
D = math.radians
V = lambda *a: Vector(a[0] if len(a) == 1 else a)
TEX = 512  # palette texture size (8x8 cells); the atlas is flat colours so 512 is plenty
BODY_RATIO = .34  # decimate ratio for the subsurfed body (clothing shells are cut from it too)
HU, HV = 36, 26  # head sphere resolution
HU2, HV2 = 64, 44  # finer sphere for hair/hood shells so the hairline is smooth


def sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(h1, h2, t):
    c1 = [int(h1[i:i + 2], 16) for i in (1, 3, 5)]
    c2 = [int(h2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


# ------------------------------------------------------------------ global mesh store
VERTS, FACES, SEG = [], [], {}
OFF = V(0, 0, 0)


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length


def skin_w(p, tau=0.022):
    ds = {b: seg_dist(p, h, t) for b, (h, t) in SEG.items()}
    dm = min(ds.values())
    ws = {b: math.exp(-(d - dm) / tau) for b, d in ds.items() if d - dm < 5 * tau}
    top = sorted(ws.items(), key=lambda kv: -kv[1])[:4]
    tot = sum(w for _, w in top)
    return {b: w / tot for b, w in top}


def dom(p):
    w = skin_w(p)
    return max(w, key=w.get)


def emit(bm, col, wfn, smooth=True):
    bm.verts.index_update(); bm.verts.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    base = len(VERTS)
    for v in bm.verts:
        VERTS.append((v.co.copy(), wfn(v.co) if callable(wfn) else wfn))
    for f in bm.faces:
        FACES.append((tuple(base + v.index for v in f.verts), col(f) if callable(col) else col, smooth))
    bm.free()


# ------------------------------------------------------------------ primitives (each builds its own bmesh)
def ring_pts(c, t, r, k, n, phase=0.0):
    ref = V(0, 1, 0) if abs(t.dot(V(0, 1, 0))) < .9 else V(1, 0, 0)
    u = t.cross(ref).normalized(); w = t.cross(u).normalized()
    return [c + u * math.cos(phase + 2 * math.pi * i / n) * r * k[0] + w * math.sin(phase + 2 * math.pi * i / n) * r * k[1]
            for i in range(n)]


def chain(pts, radii, seg=8, k=(1, 1), caps=True):
    bm = bmesh.new()
    pts = [V(p) for p in pts]
    if not isinstance(radii, (list, tuple)):
        radii = [radii] * len(pts)
    rings = []
    for i, p in enumerate(pts):
        a = pts[max(i - 1, 0)]; b = pts[min(i + 1, len(pts) - 1)]
        rings.append([bm.verts.new(q) for q in ring_pts(p, (b - a).normalized(), radii[i], k, seg)])
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if caps:
        bm.faces.new(rings[0]); bm.faces.new(rings[-1][::-1])
    return bm


def ell_bm(c, r, seg=16, rings=10, rot=None):
    bm = bmesh.new()
    ret = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0)
    R = Euler(rot).to_matrix() if rot else Matrix.Identity(3)
    for v in ret["verts"]:
        v.co = R @ V(v.co.x * r[0], v.co.y * r[1], v.co.z * r[2]) + V(c)
    return bm


def rbox_bm(c, size, r=.01, rot=(0, 0, 0), seg=2):
    bm = bmesh.new()
    ret = bmesh.ops.create_cube(bm, size=1.0)
    E = Euler(rot).to_matrix()
    for v in ret["verts"]:
        v.co = E @ V(v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]) + V(c)
    if r > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, segments=seg, affect="EDGES")
    return bm


def loft_bm(secs, n=14, p=3.0):
    """secs: [(y, half_width, z0, z1)] -> closed superellipse tube along +Y (shoes, bags)."""
    bm = bmesh.new(); rings = []
    for y, hw, z0, z1 in secs:
        zc, hh = (z0 + z1) / 2, (z1 - z0) / 2; ring = []
        for i in range(n):
            a = 2 * math.pi * i / n; c, s = math.cos(a), math.sin(a)
            ring.append(bm.verts.new(V(hw * math.copysign(abs(c) ** (2 / p), c), y, zc + hh * math.copysign(abs(s) ** (2 / p), s))))
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm.faces.new(rings[0][::-1]); bm.faces.new(rings[-1])
    return bm


def torus_bm(c, R, r, major=40, minor=8):
    """Ring in the YZ plane (axle along X)."""
    bm = bmesh.new(); vs = []
    for i in range(major):
        a = 2 * math.pi * i / major; row = []
        for j in range(minor):
            b = 2 * math.pi * j / minor
            rr = R + r * math.cos(b)
            row.append(bm.verts.new(V(c[0] + r * math.sin(b), c[1] + rr * math.cos(a), c[2] + rr * math.sin(a))))
        vs.append(row)
    for i in range(major):
        for j in range(minor):
            bm.faces.new((vs[i][j], vs[(i + 1) % major][j], vs[(i + 1) % major][(j + 1) % minor], vs[i][(j + 1) % minor]))
    return bm


# ------------------------------------------------------------------ rig joints (same layout as build_pedestrians.figure)
def joints(S):
    H = S["H"]; bw = S.get("bw", 1.0)
    off = V(*S.get("off", (0, 0, 0))); seated = S.get("seated", False)
    P = lambda x, y, z: V(x, y, z) + off
    hz, kz, az, shz = .50 * H, .27 * H, .045 * H, .815 * H
    sx = S.get("sw", .125) * H * bw; hx = .056 * H * (.9 + .1 * bw)
    B = {"root": (None, V(0, 0, 0), V(0, 0, .1)), "hips": ("root", P(0, 0, hz), P(0, 0, .56 * H)),
         "spine": ("hips", P(0, 0, .56 * H), P(0, 0, .80 * H)), "head": ("spine", P(0, 0, .835 * H), P(0, 0, H))}
    a1, a2 = S.get("arm", (4, 10)); oe, ow = S.get("arm_out", (.012, .02))
    L1, L2 = .17 * H, .15 * H
    for s, side in ((1, "L"), (-1, "R")):
        sh = P(s * sx, 0, shz)
        el = sh + V(s * oe * H, L1 * math.sin(D(a1)), -L1 * math.cos(D(a1)))
        wr = el + V(s * (ow - oe) * H, L2 * math.sin(D(a2)), -L2 * math.cos(D(a2)))
        hip = P(s * hx, 0, hz)
        if seated:
            kn = hip + V(0, .23 * H, 0); an = kn + V(0, 0, -.225 * H)
        else:
            kn = P(s * hx, 0, kz); an = P(s * hx, 0, az)
        B["arm_" + side] = ("spine", sh, el); B["forearm_" + side] = ("arm_" + side, el, wr)
        B["thigh_" + side] = ("hips", hip, kn); B["shin_" + side] = ("thigh_" + side, kn, an)
        B["foot_" + side] = ("shin_" + side, an, an + V(0, .11 * H, -.025 * H))
    if any(e[0] == "chair" for e in S.get("extras", [])):
        for s, side in ((1, "L"), (-1, "R")):
            B["wheel_" + side] = ("root", V(s * .31, 0, .30), V(s * .31, 0, .40))
    return B, P, hz, shz, sx, hx


# ------------------------------------------------------------------ body (Skin modifier + subsurf)
def body_bm(S, B, P):
    H = S["H"]; bw = S.get("bw", 1.0); bd = S.get("bd", 1.0)
    pts, rad, edges = [], [], []

    def add(p, rx, ry, link=None):
        pts.append(tuple(p)); rad.append((rx * H, ry * H)); i = len(pts) - 1
        if link is not None:
            edges.append((link, i))
        return i
    hz, shz = .50 * H, .815 * H
    pel = add(P(0, 0, hz + .012 * H), .100 * bw, .080 * bd)
    wst = add(P(0, 0, .60 * H), .088 * bw, .068 * bd, pel)
    chs = add(P(0, 0, .705 * H), .106 * bw, .076 * bd, wst)
    upc = add(P(0, 0, .785 * H), .106 * bw, .066 * bd, chs)
    nk = add(P(0, 0, .845 * H), .030, .031, upc)
    add(P(0, 0, .895 * H), .028, .029, nk)
    for s in "LR":
        sh, el, wr = B["arm_" + s][1], B["forearm_" + s][1], B["forearm_" + s][2]
        tz = add(V(sh.x * .55, sh.y, sh.z + .028 * H), .038 * bw, .040, upc)
        a = add(sh, .040 * bw, .042, tz)
        m = add(sh.lerp(el, .45), .036 * bw, .037, a)
        e = add(el, .029 * bw, .030, m)
        f = add(el.lerp(wr, .35), .029 * bw, .029, e)
        add(wr, .017, .016, f)
        hp, kn, an = B["thigh_" + s][1], B["shin_" + s][1], B["foot_" + s][1]
        h = add(hp, .060 * bw, .064, pel)
        t = add(hp.lerp(kn, .35), .061 * bw, .066, h)
        k = add(kn, .041 * bw, .043, t)
        c = add(kn.lerp(an, .30) + V(0, -.008 * H, 0), .042 * bw, .050, k)
        add(an, .026, .029, c)
    me = bpy.data.meshes.new("skel"); me.from_pydata(pts, edges, [])
    ob = bpy.data.objects.new("skel", me); bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.mesh.customdata_skin_add()
    for i, r in enumerate(rad):
        sv = me.skin_vertices[0].data[i]; sv.radius = r; sv.use_root = (i == pel)
    m = ob.modifiers.new("Skin", "SKIN"); m.branch_smoothing = 1.0; m.use_smooth_shade = True
    sub = ob.modifiers.new("Sub", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); me2 = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me2); ev.to_mesh_clear()
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    if BODY_RATIO < 1:
        me3 = bpy.data.meshes.new("body"); bm.to_mesh(me3); bm.free()
        ob3 = bpy.data.objects.new("body", me3); bpy.context.scene.collection.objects.link(ob3)
        d = ob3.modifiers.new("Dec", "DECIMATE"); d.ratio = BODY_RATIO
        bpy.context.view_layer.update()
        ev3 = ob3.evaluated_get(bpy.context.evaluated_depsgraph_get()); m4 = ev3.to_mesh()
        bm = bmesh.new(); bm.from_mesh(m4); ev3.to_mesh_clear()
        bpy.data.objects.remove(ob3); bpy.data.meshes.remove(me3)
        for f in bm.faces:
            f.smooth = True
    return bm


# ------------------------------------------------------------------ head, face, hair
def head_parts(S, hc, hs, H):
    skin = S["skin"]; hr_col = S["hair"]
    rx, ry, rz = .0475 * H * hs, .056 * H * hs, .0615 * H * hs
    bm = bmesh.new()
    ret = bmesh.ops.create_uvsphere(bm, u_segments=HU, v_segments=HV, radius=1.0)

    def g(x, z, cx, cz, sx_, sz_):
        return math.exp(-(((x - cx) / sx_) ** 2 + ((z - cz) / sz_) ** 2))
    for v in ret["verts"]:
        x, y, z = v.co.x, v.co.y, v.co.z
        fr = max(0.0, y) ** 1.5
        x *= 1 - .20 * sstep(.10, -1.0, z) ** 1.2               # rounder jaw
        if z < -.30:
            y *= 1 - .07 * sstep(-.30, -1, z)
        d = .075 * g(x, z, 0, -.08, .10, .35) * fr                # gentle nose bridge (tip and wings are separate meshes)
        d += .05 * g(x, z, 0, -.85, .35, .18) * fr * 1.4           # chin
        d += .06 * g(x, z, 0, .28, .70, .10) * fr                  # brow ridge
        for sg in (-1, 1):
            d -= .03 * g(x, z, sg * .38, .08, .17, .12) * fr         # eye sockets
            d += .05 * g(x, z, sg * .62, -.25, .22, .20) * fr        # cheekbones
            d -= .03 * g(x, z, sg * .24, -.40, .09, .07) * fr        # nasolabial fold
        n = V(x * .35, 1.0 if y > 0 else y, z * .35).normalized() if y > 0 else V(x, y, z).normalized()
        v.co = V(x, y, z) + n * d
        v.co = V(v.co.x * rx, v.co.y * ry, v.co.z * rz) + V(hc)
    bm.normal_update()
    emit(bm, skin, {"head": 1.0})
    Hh = H * hs
    # ears
    for sg in (-1, 1):
        emit(ell_bm(V(hc) + V(sg * rx * .97, -ry * .05, -rz * .02), (.0075 * Hh, .0125 * Hh, .021 * Hh), 8, 6), skin, {"head": 1.0})
    # nose: bridge + tip + wings + nostrils
    yb = lambda zu: ry * math.sqrt(max(.05, 1 - zu * zu))
    emit(ell_bm(V(hc) + V(0, yb(-.15) + .0005 * Hh, -.15 * rz), (.0048 * Hh, .0058 * Hh, .022 * Hh), 12, 8), skin, {"head": 1.0})
    emit(ell_bm(V(hc) + V(0, yb(-.28) + .0030 * Hh, -.30 * rz), (.0070 * Hh, .0072 * Hh, .0058 * Hh), 12, 8), skin, {"head": 1.0})
    for sg in (-1, 1):
        emit(ell_bm(V(hc) + V(sg * .0062 * Hh, yb(-.30) + .0000 * Hh, -.33 * rz), (.0050 * Hh, .0060 * Hh, .0050 * Hh), 10, 7), skin, {"head": 1.0})
        emit(ell_bm(V(hc) + V(sg * .0030 * Hh, yb(-.31) + .0060 * Hh, -.355 * rz), (.0018 * Hh,) * 3, 6, 5), "#4A2E26", {"head": 1.0})
    # lips + mouth line
    lipc = mix(skin, "#A04A44", .45)
    ym = yb(-.55)
    emit(ell_bm(V(hc) + V(0, ym - .0004 * Hh, -.525 * rz), (.0120 * Hh, .0042 * Hh, .0034 * Hh), 14, 8), lipc, {"head": 1.0})
    emit(ell_bm(V(hc) + V(0, ym - .0006 * Hh, -.600 * rz), (.0105 * Hh, .0045 * Hh, .0040 * Hh), 14, 8), lipc, {"head": 1.0})
    emit(chain([V(hc) + V(sx_ * .0130 * Hh, ym + .0030 * Hh - abs(sx_) * .0025 * Hh, -.562 * rz) for sx_ in (-1, -.5, 0, .5, 1)], .0014 * Hh, 5), "#5E2A26", {"head": 1.0})
    # eyes: sclera ball + round iris disc + pupil disc, moderate lids (almond shape); brows
    for sg in (-1, 1):
        ex = sg * rx * .38
        ec = V(hc) + V(ex, ry * .775, rz * .08); er = .0080 * Hh
        emit(ell_bm(ec, (er, er, er), 14, 10), "#EDE8E2", {"head": 1.0})
        emit(ell_bm(ec + V(0, er * .90, 0), (er * .52, er * .20, er * .52), 12, 6), "#3A2216", {"head": 1.0})
        emit(ell_bm(ec + V(0, er * 1.02, 0), (er * .25, er * .10, er * .25), 8, 5), "#0E0908", {"head": 1.0})
        emit(ell_bm(ec + V(0, er * .06, er * .80), (er * 1.14, er * 1.10, er * .42), 14, 8), skin, {"head": 1.0})      # upper lid
        emit(ell_bm(ec + V(0, er * .04, -er * .86), (er * 1.10, er * 1.06, er * .30), 14, 8), skin, {"head": 1.0})     # lower lid
        lash = [V(ec.x + sg * dx * er * 1.05, ec.y + er * math.sqrt(max(.05, 1 - dx * dx - .30)) + er * .10, ec.z + er * .50) for dx in (-1.0, -.5, 0, .5, 1.0)]
        emit(chain(lash, .0013 * Hh, 5), mix(skin, "#1E120D", .78), {"head": 1.0})
        pts = []
        for dx in (.15, .27, .40, .54):
            x = sg * dx * rx; zz = .27 + .07 * (1 - ((dx - .30) / .32) ** 2)
            pts.append(V(hc) + V(x, ry * math.sqrt(max(.06, 1 - (dx) ** 2 - zz ** 2)) + .001 * Hh, zz * rz))
        emit(chain(pts, [.0034 * Hh, .0032 * Hh, .0028 * Hh, .0017 * Hh], 6, (1.5, 1)), hr_col, {"head": 1.0})
    return (rx, ry, rz)


def head_shell(S, hc, rr, pred, off_fn, col, groove=0.0, smooth=True, clamp=None):
    """Duplicate head sphere faces that touch pred(unit dir) and push them out (hair, cap, hood).
    off_fn(u) should fall to ~0 at the boundary so the shell blends into the scalp."""
    H = S["H"]
    rx, ry, rz = rr
    src = bmesh.new()
    bmesh.ops.create_uvsphere(src, u_segments=HU2, v_segments=HV2, radius=1.0)
    nb = bmesh.new(); vm = {}
    for f in src.faces:
        if not any(pred(v.co) for v in f.verts):
            continue
        vs = []
        for v in f.verts:
            if v.index not in vm:
                u = v.co if clamp is None else V(v.co.x, v.co.y, max(v.co.z, clamp(v.co)))
                o = off_fn(u) + groove * math.sin(26 * math.atan2(u.y, u.x) + 5 * u.z) + groove * .6 * noise.noise(V(u.x * 6, u.y * 6, u.z * 6))
                o = max(o, .0012 * H)
                dirv = V(u.x * rx, u.y * ry, u.z * rz).normalized()
                vm[v.index] = nb.verts.new(V(hc) + V(u.x * rx, u.y * ry, u.z * rz) + dirv * o)
            vs.append(vm[v.index])
        nb.faces.new(vs)
    src.free()
    emit(nb, col, {"head": 1.0}, smooth)


def hair(S, hc, rr, H):
    st = S.get("hairstyle", "short"); hs = S.get("hs", 1.0)
    if st == "bald":
        return
    hcol = S["hair"]
    front = .50
    low = -.40 if st == "long" else -.16
    zmin = lambda c: low + (front - low) * sstep(-.75, .62, c.y) - .30 * sstep(.50, .85, abs(c.x)) * sstep(-.5, .1, c.y)
    pred = lambda c: c.z > zmin(c) - .05
    taper = lambda u: sstep(zmin(u) - .05, zmin(u) + .24, u.z)
    head_shell(S, hc, rr, pred, lambda u: (.0075 * H * (1.0 + .45 * sstep(.2, 1, u.z)) + (.004 * H if u.y < -.3 else 0)) * taper(u),
               hcol, groove=.0014 * H, clamp=zmin)
    rx, ry, rz = rr
    if st == "long":
        emit(ell_bm(V(hc) + V(0, -ry * .55, -rz * 1.15), (rx * 1.02, ry * .52, rz * 1.45), 16, 12), hcol, {"head": .6, "spine": .4})
    elif st == "bun":
        emit(ell_bm(V(hc) + V(0, -ry * 1.05, rz * .55), (rx * .48, rx * .48, rx * .44), 14, 10), hcol, {"head": 1.0})
    elif st == "pony":
        pts = [V(hc) + V(0, -ry * (1.0 + .5 * t), rz * (.5 - .9 * t * t)) for t in (0, .3, .6, 1.0)]
        emit(chain(pts, [.020 * H, .020 * H, .016 * H, .008 * H], 8), hcol, {"head": 1.0})


# ------------------------------------------------------------------ hands, shoes
def hand(S, side, B, H):
    s = 1 if side == "L" else -1
    el, wr = B["forearm_" + side][1], B["forearm_" + side][2]
    f = (wr - el).normalized(); n = V(-s, 0, 0)
    lat = n.cross(f).normalized()
    if lat.dot(V(0, 1, 0)) < 0:
        lat = -lat
    k = H / 1.75
    skin = S["skin"]; w = {"forearm_" + side: 1.0}
    M = Matrix(((lat.x, f.x, n.x), (lat.y, f.y, n.y), (lat.z, f.z, n.z)))
    W = lambda a, b, c: wr + lat * a * k + f * b * k + n * c * k   # lateral, along fingers, palm-normal
    # palm: rounded loft from inside the wrist to the knuckles
    secs = [(-.022, .027, -.018, .018), (.012, .035, -.019, .019), (.048, .041, -.017, .017), (.082, .042, -.014, .014), (.094, .038, -.012, .012)]
    bm = loft_bm([(y * k, hw * k, z0 * k, z1 * k) for y, hw, z0, z1 in secs], 10, 2.3)
    for v in bm.verts:
        v.co = wr + M @ v.co
    emit(bm, skin, w)
    # thenar (thumb ball)
    emit(ell_bm(W(.032, .030, .004), (.017 * k, .032 * k, .014 * k), 8, 6, rot=(0, 0, math.radians(-s * 10))), skin, w)
    base = [(.0285, .090, .074), (.0095, .094, .082), (-.0095, .092, .077), (-.027, .088, .062)]
    for i, (xo, yo, ln) in enumerate(base):
        spl = (i - 1.5) * .05
        pts = [W(xo, yo, 0)]; ca = 0
        for sidx, fr in enumerate((.45, .33, .22)):
            ca += D(14 + 16 * sidx + (10 if S.get("grip") else 0))
            d = (f * math.cos(ca) + n * math.sin(ca) + lat * spl).normalized()
            pts.append(pts[-1] + d * ln * k * fr * 1.55)
        r = [.0100 * k, .0092 * k, .0082 * k, .0070 * k]
        emit(chain(pts, r, 6, caps=False), skin, w)
        emit(ell_bm(pts[-1], (r[-1],) * 3, 6, 4), skin, w)
    # thumb: 3 joints pointing forward/inwards
    p0 = W(.036, .024, .004)
    d1 = (f * .60 + lat * .45 + n * .20).normalized(); d2 = (f * .72 + lat * .12 + n * .45).normalized()
    p1 = p0 + d1 * .034 * k; p2 = p1 + d2 * .028 * k; p3 = p2 + d2 * .022 * k
    rt = [.0125 * k, .0112 * k, .0098 * k, .0082 * k]
    emit(chain([p0, p1, p2, p3], rt, 6, caps=False), skin, w)
    emit(ell_bm(p3, (rt[-1],) * 3, 6, 4), skin, w)


def _oriented_box(c, a, b, f, size, r):
    bm = bmesh.new()
    ret = bmesh.ops.create_cube(bm, size=1.0)
    M = Matrix(((a.x, b.x, f.x), (a.y, b.y, f.y), (a.z, b.z, f.z)))
    for v in ret["verts"]:
        v.co = M @ V(v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]) + V(c)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=r, segments=2, affect="EDGES")
    return bm


def shoe(S, side, B, H):
    an = B["foot_" + side][1]; fl = an.z - .045 * H  # floor level under the ankle
    k = H
    secs = [(-.050, .027, .012, .060), (-.040, .030, .004, .082), (-.008, .032, .003, .088), (.030, .032, .003, .062),
            (.065, .033, .003, .042), (.100, .031, .003, .030), (.122, .025, .004, .023), (.132, .014, .007, .016)]
    sec = [(y * k + an.y, hw * k, z0 * k + fl, z1 * k + fl) for y, hw, z0, z1 in secs]
    bm = loft_bm(sec, 14, 3.4)
    for v in bm.verts:
        v.co.x += an.x
    emit(bm, S["shoe"], {"foot_" + side: 1.0})
    sole = [(y * k + an.y, (hw + .002) * k, fl, fl + .014 * k) for y, hw, z0, z1 in secs]
    bm2 = loft_bm(sole, 14, 3.4)
    for v in bm2.verts:
        v.co.x += an.x
    emit(bm2, S.get("sole", "#EDEDED" if S["shoe"] != "#EDEDED" else "#BFBFBF"), {"foot_" + side: 1.0})


# ------------------------------------------------------------------ clothing shells
def shell(bm_body, pred, off, fold, col, smooth=True, cuts=()):
    bm_body = bm_body.copy()
    for z in cuts:  # bisect so hems/cuffs are exactly horizontal instead of following the quad staircase
        bmesh.ops.bisect_plane(bm_body, geom=list(bm_body.verts) + list(bm_body.edges) + list(bm_body.faces),
                               plane_co=(0, 0, z), plane_no=(0, 0, 1))
    bm_body.verts.index_update()
    bm_body.normal_update()
    nb = bmesh.new(); vm = {}
    for f in bm_body.faces:
        c = f.calc_center_median()
        if not pred(c):
            continue
        vs = []
        for v in f.verts:
            if v.index not in vm:
                vm[v.index] = nb.verts.new(v.co + v.normal * (off + fold(v.co)))
            vs.append(vm[v.index])
        nb.faces.new(vs)
    emit(nb, col, skin_w, smooth)
    bm_body.free()


def person(name, S):
    global OFF
    VERTS.clear(); FACES.clear(); SEG.clear()
    OFF = V(*S.get("off", (0, 0, 0)))
    B, P, hz, shz, sx, hx = joints(S)
    H = S["H"]; hs = S.get("hs", 1.0); bw = S.get("bw", 1.0); bd = S.get("bd", 1.0)
    for b, (par, h, t) in B.items():
        if b != "root" and not b.startswith("wheel"):
            SEG[b] = (h, t)
    skin, shirt, pants = S["skin"], S["shirt"], S["pants"]
    body = body_bm(S, B, P)
    emit(body.copy(), skin, skin_w)
    joints_fold = [B["forearm_L"][1], B["forearm_R"][1], B["shin_L"][1], B["shin_R"][1], B["spine"][1]]

    def fold(amp):
        def f(p):
            boost = 1 + 1.6 * max(math.exp(-((p - j).length / (.07 * H / 1.75)) ** 2) for j in joints_fold)
            return amp * H / 1.75 * boost * (noise.noise(V(p.x * 14, p.y * 14, p.z * 14)) * .5 + .15)
        return f
    zc = lambda c: c.z
    long_sl = S.get("sleeve_len", "long") == "long"; long_leg = S.get("legs_len", "long") == "long"
    shz = B["arm_L"][1].z; elz = B["forearm_L"][1].z; wrz = B["forearm_L"][2].z
    cuff = wrz + .018 * H
    anz = B["foot_L"][1].z
    stripes = S.get("torso")

    def shirt_col(f):
        if stripes:
            z = f.calc_center_median().z; i = int(max(0, min(len(stripes) - 1, (z - .56 * H) / (.24 * H) * len(stripes))))
            return stripes[i][0]
        return shirt
    coat = S.get("coat")
    # trousers: pelvis + thighs + shins (+ shorts: only down to the knee)
    kneez = B["shin_L"][1].z

    def pants_pred(c):
        d = dom(c)
        if d.startswith("arm") or d.startswith("forearm") or d == "head":
            return False
        if d.startswith("thigh") or d.startswith("shin"):
            if not long_leg and c.z < kneez + .07 * H and not S.get("seated"):
                return False
            return c.z > anz + .02 * H or S.get("seated")
        return c.z - OFF.z < .60 * H  # pelvis / lower spine: fills the gap up to under the shirt
    if S.get("legs_len", "long") != "none":
        shell(body, pants_pred, .0075 * H / 1.75 * bw ** .3, fold(.0025), S.get("legs", pants),
              cuts=[.60 * H + OFF.z] + ([anz + .02 * H] + ([] if long_leg else [kneez + .07 * H]) if not S.get("seated") else []))
    # shirt / jacket: torso + sleeves
    oz = OFF.z
    hem = (.40 if coat else .56) * H  # a rain coat runs down over the thighs
    def shirt_pred(c):
        d = dom(c)
        if d.startswith("forearm"):
            return long_sl and c.z > cuff
        if d.startswith("arm"):
            return long_sl or c.z > lerp(elz, shz, .30)
        return hem < c.z - oz < .858 * H and abs(c.y - OFF.y) < .13 * H  # straight hem, no dominant-bone jaggies
    shell(body, shirt_pred, (.012 if coat is None else .016) * H / 1.75, fold(.0035), shirt_col,
          cuts=[hem + OFF.z] + ([cuff] if long_sl else [lerp(elz, shz, .30)]) +
          ([(.56 + .24 * i / len(stripes)) * H + OFF.z for i in range(1, len(stripes))] if stripes else []))
    # vest (technician): darker torso layer
    for e in S.get("extras", []):
        if e[0] == "vest":
            shell(body, lambda c: dom(c) == "spine" and .58 * H < c.z - OFF.z < .80 * H, .020 * H / 1.75, fold(.003), e[1], cuts=[.58 * H + OFF.z, .80 * H + OFF.z])
        if e[0] == "belt":
            shell(body, lambda c: dom(c) in ("hips", "spine") and .545 * H < c.z - OFF.z < .575 * H, .018 * H / 1.75, lambda p: 0, e[1], cuts=[.545 * H + OFF.z, .575 * H + OFF.z])
        if e[0] == "band":
            shell(body, lambda c, e=e: dom(c) in ("spine", "hips") and e[2] * H < c.z - OFF.z < (e[2] + e[3]) * H, .022 * H / 1.75, lambda p: 0, e[1], cuts=[e[2] * H + OFF.z, (e[2] + e[3]) * H + OFF.z])
    # collar (ring at the neck)
    shell(body, lambda c: dom(c) in ("spine", "head") and .838 * H < c.z - OFF.z < .858 * H, .014 * H / 1.75, lambda p: 0, shirt,
          cuts=[.838 * H + OFF.z, .858 * H + OFF.z])
    # ---- head
    hc = P(0, 0, .935 * H)
    rr = head_parts(S, hc, hs, H)
    hair(S, hc, rr, H)
    rx, ry, rz = rr
    if S.get("cap"):
        head_shell(S, hc, rr, lambda c: c.z > .22, lambda u: .012 * H, S["cap"], .0008 * H)
        bb = rbox_bm(V(hc) + V(0, ry * 1.12, rz * .30), (.11 * H, .06 * H, .008 * H), .004 * H, rot=(D(-8), 0, 0)); emit(bb, S["cap"], {"head": 1.0})
    if S.get("hood") and S.get("hood_up"):
        head_shell(S, hc, rr, lambda c: not (c.y > .42 and abs(c.x) < .78 and c.z < .62) and c.z > -.80,
                   lambda u: .030 * H, S["hood"], .002 * H)
    elif S.get("hood"):
        emit(ell_bm(P(0, -.036 * H, .835 * H), (.062 * H, .040 * H, .030 * H), 14, 8), S["hood"], {"spine": .7, "head": .3})
    for side in "LR":
        hand(S, side, B, H)
        shoe(S, side, B, H)
    accessories(S, B, P, body, H, bw, bd, sx)
    body.free()
    return B


def _copy_bm(bm):
    n = bm.copy(); return n


def surf_y(body, x, z, sign=1):
    z = z + OFF.z
    best = None
    for v in body.verts:
        if abs(v.co.x - x) < .02 and abs(v.co.z - z) < .02:
            y = v.co.y * sign
            if best is None or y > best:
                best = y
    return ((best * sign) if best is not None else .08 * sign) - OFF.y


def accessories(S, B, P, body, H, bw, bd, sx):
    wr = {s: B["forearm_" + s][2] for s in "LR"}
    for name, *a in S.get("extras", []):
        if name == "backpack":
            col, w, h, d = a
            yb = surf_y(body, 0, .70 * H, -1) - .014
            emit(rbox_bm(P(0, yb - d / 2 - .004, .70 * H), (w, d, h), .03, seg=3), col, {"spine": 1.0})
            emit(rbox_bm(P(0, yb - d - .004, .62 * H), (w * .7, .02, h * .35), .008), mix(col, "#000000", .25), {"spine": 1.0})
            strap_path(S, body, P, H, col, back=yb)
        elif name == "straps":
            strap_path(S, body, P, H, a[0], back=surf_y(body, 0, .76 * H, -1))
        elif name == "bag_hip":
            col, w, h, d = a
            x0 = -sx * .85; x1 = sx * 1.0
            yf = lambda z, x: surf_y(body, x, z, 1) + .02
            pts = [P(-sx * .72, 0, .815 * H + .02), P(-sx * .6, yf(.78 * H, -sx * .6), .78 * H), P(0, yf(.66 * H, 0), .66 * H),
                   P(sx * .85, yf(.55 * H, sx * .85), .55 * H)]
            emit(chain(pts, .012, 6, (1, .45)), mix(col, "#000000", .2), {"spine": 1.0})
            back = [P(-sx * .72, 0, .815 * H + .02), P(-sx * .6, surf_y(body, -sx * .6, .78 * H, -1) - .02, .78 * H),
                    P(0, surf_y(body, 0, .66 * H, -1) - .02, .66 * H), P(sx * .85, surf_y(body, sx * .85, .55 * H, -1) - .02, .55 * H)]
            emit(chain(back, .012, 6, (1, .45)), mix(col, "#000000", .2), {"spine": 1.0})
            emit(rbox_bm(P(sx + .05, 0, .50 * H), (d, w, h), .02, seg=3), col, {"hips": 1.0})
        elif name in ("hand_bag_R", "hand_bag_L"):
            col, w, h, d = a; s = name[-1]
            c = wr[s] + V(0, 0, -h / 2 - .06)
            emit(rbox_bm(c, (d, w, h), .015, seg=3), col, {"forearm_" + s: 1.0})
            arc = [wr[s] + V(0, w * .38 * math.sin(math.pi * t / 6) * 0, .02) + V(0, (w * .36) * (t / 3 - 1), -.06 + .09 * math.sin(math.pi * t / 6)) for t in range(7)]
            emit(chain(arc, .005, 5), mix(col, "#000000", .35), {"forearm_" + s: 1.0})
        elif name == "tool_bag":
            col, w, h, d = a
            emit(rbox_bm(P(sx + .05, 0, .50 * H), (d, w, h), .015, seg=3), col, {"hips": 1.0})
        elif name == "box":
            col, w, h, d = a
            wl = wr["L"]
            emit(rbox_bm(V(0, wl.y + d * .30, wl.z + .02), (w, d, h), .006, seg=2), col, {"spine": 1.0})
            emit(rbox_bm(V(0, wl.y + d * .30, wl.z + .02 + h / 2), (.05, d * .98, .004), .001, seg=1), "#E4D3A8", {"spine": 1.0})
        elif name == "fbox":
            col, x_, z_, w_, h_ = a
            if h_ >= .09 and w_ <= .03:
                continue  # tall thin strips (placket, zip, tie) looked like a stripe down the belly
            y = surf_y(body, x_ * H, z_ * H, 1) + (.030 if S.get("coat") else .020) * H / 1.75
            emit(rbox_bm(P(x_ * H, y, z_ * H), (max(w_ * H, .006), .004, h_ * H), .001, seg=1), col, {"spine" if z_ * H >= .56 * H else "hips": 1.0})
        elif name == "epaulets":
            for sg in (-1, 1):
                emit(rbox_bm(P(sg * sx * .95, 0, .86 * H), (.06, .10, .012), .004), a[0], {"spine": 1.0})
        elif name == "cane":
            w = wr["R"]; col = a[0]
            emit(chain([w + V(0, 0, .04), w + V(0, .006, .0), w + V(0, .02, -.45 * H), V(w.x, w.y + .05, .018)], .0105, 7), col, {"forearm_R": 1.0})
            cc = w + V(0, .045, .045)
            pts = [cc + V(0, .045 * math.cos(math.pi * (1 - i / 10)), .045 * math.sin(math.pi * (1 - i / 10))) for i in range(11)]
            emit(chain(pts, .0125, 7), col, {"forearm_R": 1.0})
            emit(chain([V(w.x, w.y + .05, .02), V(w.x, w.y + .05, 0.0)], .015, 8), "#1B1B1B", {"forearm_R": 1.0})
        elif name == "chair":
            chair(S, a, B)


def strap_path(S, body, P, H, col, back):
    sx = S.get("sw", .125) * H * S.get("bw", 1.0)
    for sg in (-1, 1):
        x = sg * sx * .52
        pts = [P(x, surf_y(body, x, .62 * H, -1) - .022, .62 * H), P(x, surf_y(body, x, .76 * H, -1) - .022, .76 * H),
               P(x, 0, .835 * H), P(x, surf_y(body, x, .78 * H, 1) + .022, .79 * H), P(x, surf_y(body, x, .66 * H, 1) + .022, .66 * H),
               P(x * 1.35, surf_y(body, x * 1.35, .60 * H, 1) + .022, .60 * H)]
        emit(chain(pts, .017, 6, (1, .4)), col, {"spine": 1.0})


def chair(S, a, B):
    fr, tire, spoke, cush = a
    wl = {"wheel_L": 1, "wheel_R": -1}
    R = .30
    for bone, s in wl.items():
        c = V(s * .31, 0, R)
        emit(torus_bm(c, R - .014, .016, 40, 8), tire, {bone: 1.0})
        emit(torus_bm(c + V(s * .035, 0, 0), R - .05, .006, 36, 6), spoke, {bone: 1.0})
        for i in range(18):
            t = 2 * math.pi * i / 18
            emit(chain([c, c + V(s * .02, (R - .05) * math.cos(t), (R - .05) * math.sin(t))], .0022, 4), spoke, {bone: 1.0})
        emit(chain([c + V(-.04, 0, 0), c + V(.04, 0, 0)], .028, 10), spoke, {bone: 1.0})
        for z0 in (0,):
            emit(chain([V(s * .26, -.20, .50), V(s * .26, .26, .50)], .012, 6), fr, {"root": 1.0})
            emit(chain([V(s * .26, -.20, .50), V(s * .26, -.24, .94), V(s * .27, -.34, .98)], .012, 6), fr, {"root": 1.0})
            emit(chain([V(s * .26, .26, .50), V(s * .23, .31, .13)], .012, 6), fr, {"root": 1.0})
            emit(chain([V(s * .26, .26, .50), V(s * .25, .34, .30), V(s * .23, .31, .13)], .010, 6), fr, {"root": 1.0})
            emit(chain([V(s * .24, .12, .60), V(s * .26, -.12, .62)], .016, 6, (1, .6)), "#1E1E20", {"root": 1.0})  # armrest
            emit(chain([V(s * .27, .36, .30), V(s * .27, .36, .065)], .010, 6), fr, {"root": 1.0})
            emit(chain([V(s * .22, .36, .06), V(s * .30, .36, .06)], .055, 10), "#16171A", {"root": 1.0})        # front caster
    emit(rbox_bm(V(0, .02, .52), (.46, .50, .07), .02, seg=3), cush, {"root": 1.0})
    emit(rbox_bm(V(0, -.23, .73), (.44, .06, .38), .02, seg=3), cush, {"root": 1.0})
    emit(rbox_bm(V(0, .28, .07), (.34, .14, .02), .006), fr, {"root": 1.0})


# ------------------------------------------------------------------ finalize mesh + rig + export
def finalize(name, S, B):
    pal = []
    for _, c, _ in FACES:
        if c not in pal:
            pal.append(c)
    assert len(pal) <= 64, (name, len(pal))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v[0]) for v in VERTS], [], [f[0] for f in FACES])
    me.update()
    for p, f in zip(me.polygons, FACES):
        p.use_smooth = f[2]
    uv = me.uv_layers.new(name="UVMap")
    for p, f in zip(me.polygons, FACES):
        i = pal.index(f[1]); u = ((i % 8) + .5) / 8; v = ((i // 8) + .5) / 8
        for li in p.loop_indices:
            uv.data[li].uv = (u, v)
    mesh = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(mesh)
    groups = {}
    for i, (_, w) in enumerate(VERTS):
        for b, ww in w.items():
            groups.setdefault(b, []).append((i, ww))
    for b, lst in groups.items():
        vg = mesh.vertex_groups.new(name=b)
        for i, ww in lst:
            vg.add([i], ww, "REPLACE")
    img = bpy.data.images.new(name + "_palette", TEX, TEX, alpha=False)
    cell = TEX // 8; px = [.5] * (TEX * TEX * 4)
    for n, hx in enumerate(pal):
        rgb = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)] + [1]
        for yy in range((n // 8) * cell, (n // 8) * cell + cell):
            row = (yy * TEX + (n % 8) * cell) * 4
            px[row:row + cell * 4] = rgb * cell
    img.pixels.foreach_set(px); img.update()
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, name + "_palette.png")
    img.filepath_raw = tmp; img.file_format = "PNG"; img.save()
    img = bpy.data.images.load(tmp); img.pack()
    m = bpy.data.materials.new(name + "_mat"); m.use_nodes = True
    nt = m.node_tree; tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Closest"
    bsdf = nt.nodes["Principled BSDF"]; nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .8
    me.materials.append(m)
    # armature (same bone layout/roll as the low-poly set so v1 animations apply unchanged)
    arm_d = bpy.data.armatures.new(name + "_rig"); arm = bpy.data.objects.new(name + "_rig", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, (par, h, t) in B.items():
        eb = arm_d.edit_bones.new(n); eb.head, eb.tail = h, t
        eb.align_roll(V(1, 0, 0).cross((t - h).normalized()))
        if par:
            eb.parent = arm_d.edit_bones[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.parent = arm
    mod = mesh.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    return arm, mesh, tris, tmp


def export(name, S):
    v1.clear()
    B = person(name, S)
    arm, mesh, tris, tmp = finalize(name, S, B)
    bones = list(B)
    v1.animate(arm, "Idle", 72, v1.idle_fn(S, hash(name) % 7 / 3), bones)
    if S.get("roll"):
        v1.animate(arm, "Roll", 36, v1.roll_fn(S), bones); second, n = "Roll", 36
    else:
        n = S["walk"]["n"]; v1.animate(arm, "Walk", n, v1.walk_fn(S), bones); second = "Walk"
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True); mesh.select_set(True); bpy.context.view_layer.objects.active = arm
    bpy.context.scene.render.fps = v1.FPS
    path = os.path.join(OUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                              export_skins=True, export_animations=True, export_animation_mode="NLA_TRACKS",
                              export_force_sampling=True, export_image_format="AUTO")
    os.remove(tmp)
    zs = [v.co.z for v in mesh.data.vertices]; xs = [v.co.x for v in mesh.data.vertices]; ys = [v.co.y for v in mesh.data.vertices]
    r = dict(file=name + ".glb", tris=tris, size_kb=os.path.getsize(path) // 1024, animations=["Idle", second], fps=v1.FPS,
             cycle_seconds=round(n / v1.FPS, 2), bind_size_m=dict(w=round(max(xs) - min(xs), 2), d=round(max(ys) - min(ys), 2),
                                                                  h=round(max(zs) - min(zs), 2)), ground_z=round(min(zs), 3))
    if "walk" in S:
        r["nominal_speed_mps"] = round(4 * .5 * S["H"] * math.sin(D(S["walk"].get("swing", 25))) / (n / v1.FPS), 2)
    return r


if __name__ == "__main__":
    report = [export(n, S) for n, S in v1.CHARS.items() if not ONLY or n in ONLY]
    with open(os.path.join(OUT, "manifest.json"), "w") as fh:
        json.dump(dict(units="m", up="+Y", forward="-Z", origin="between feet / main wheels, on ground", characters=report), fh, indent=1)
    for r in report:
        print("PED", json.dumps(r))
