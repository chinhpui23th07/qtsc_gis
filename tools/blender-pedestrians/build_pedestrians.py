"""Build 16 low-poly rigged pedestrians for the QTSC ArcGIS scene, one GLB each (Idle + Walk, or Idle + Roll).

Run: blender --background --factory-startup --python build_pedestrians.py -- [out_dir] [only_name ...]
Blender frame: metres, Z up, person faces +Y. glTF export (+Y up) maps Blender +Y -> glTF -Z, so the face
looks along -Z. Origin = on the ground between the feet (or between the main wheels). The `root` bone is never
animated. The bind pose is the pose a static renderer shows, animations are deltas around it.
"""
import bpy, bmesh, math, sys, os, json
from mathutils import Vector, Euler

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = ARGV[0] if ARGV else os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")
ONLY = set(ARGV[1:])
FPS = 24
D = math.radians

# ------------------------------------------------------------------ geometry (one bmesh, parts tagged by bone + colour)
BM = None
PARTS = []  # (bone, [verts], hex)
V = lambda *a: Vector(a)

def reg(bone, col, verts, smooth=True):
    PARTS.append((bone, list(verts), col, smooth))

def tube(bone, col, a, b, r1, r2=None, seg=12, k=(1, 1), cap=True):
    a, b = Vector(a), Vector(b)
    ax = (b - a).normalized()
    u = ax.cross(V(0, 1, 0))
    if u.length < 1e-3:
        u = V(1, 0, 0)
    u.normalize(); v = ax.cross(u)
    rings = []
    for p, r in ((a, r1), (b, r1 if r2 is None else r2)):
        rings.append([BM.verts.new(p + u * math.cos(2 * math.pi * i / seg) * r * k[0]
                                   + v * math.sin(2 * math.pi * i / seg) * r * k[1]) for i in range(seg)])
    for i in range(seg):
        j = (i + 1) % seg
        BM.faces.new((rings[0][i], rings[0][j], rings[1][j], rings[1][i]))
    if cap:
        BM.faces.new(rings[0]); BM.faces.new(rings[1][::-1])
    reg(bone, col, rings[0] + rings[1])

def ell(bone, col, c, r, seg=14, rings=9):
    ret = bmesh.ops.create_uvsphere(BM, u_segments=seg, v_segments=rings, radius=1.0)
    for v in ret["verts"]:
        v.co = V(v.co.x * r[0] + c[0], v.co.y * r[1] + c[1], v.co.z * r[2] + c[2])
    reg(bone, col, ret["verts"])

def box(bone, col, c, size, rot=(0, 0, 0)):
    ret = bmesh.ops.create_cube(BM, size=1.0)
    E = Euler(rot).to_matrix()
    for v in ret["verts"]:
        v.co = E @ V(v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]) + Vector(c)
    reg(bone, col, ret["verts"], smooth=False)

def wheel(bone, tire, spoke, c, R, w, seg=16):
    prof = [(R - 0.035, -w), (R, -w), (R, w), (R - 0.035, w)]
    rows = []
    for i in range(seg):
        t = 2 * math.pi * i / seg
        rows.append([BM.verts.new(V(c[0] + x, c[1] + r * math.cos(t), c[2] + r * math.sin(t))) for r, x in prof])
    for i in range(seg):
        for j in range(4):
            BM.faces.new((rows[i][j], rows[(i + 1) % seg][j], rows[(i + 1) % seg][(j + 1) % 4], rows[i][(j + 1) % 4]))
    reg(bone, tire, [v for r in rows for v in r])
    for n in range(6):
        t = math.pi * n / 3
        tube(bone, spoke, c, V(c[0], c[1] + (R - 0.04) * math.cos(t), c[2] + (R - 0.04) * math.sin(t)), 0.009, seg=4)
    tube(bone, spoke, V(c[0] - 0.04, c[1], c[2]), V(c[0] + 0.04, c[1], c[2]), 0.035)

# ------------------------------------------------------------------ rig + figure
def figure(S):
    """Add all body/clothing/accessory geometry for spec S, return {bone: (parent, head, tail)}."""
    H = S["H"]; bw = S.get("bw", 1.0); bd = S.get("bd", 1.0); hs = S.get("hs", 1.0)
    off = V(*S.get("off", (0, 0, 0)))
    seated = S.get("seated", False)
    P = lambda x, y, z: V(x, y, z) + off
    hz, kz, az, shz = .50 * H, .27 * H, .045 * H, .815 * H
    sx = S.get("sw", .125) * H * bw
    hx = .056 * H * (0.9 + .1 * bw)
    skin, hair, shirt, pants, shoe = S["skin"], S["hair"], S["shirt"], S["pants"], S["shoe"]
    sleeve = S.get("sleeve", shirt); fore = shirt if S.get("sleeve_len", "long") == "long" else skin
    legc = S.get("legs", pants); shinc = pants if S.get("legs_len", "long") == "long" else skin
    B = {"root": (None, V(0, 0, 0), V(0, 0, .1)),
         "hips": ("root", P(0, 0, hz), P(0, 0, .56 * H)),
         "spine": ("hips", P(0, 0, .56 * H), P(0, 0, .80 * H)),
         "head": ("spine", P(0, 0, .835 * H), P(0, 0, H))}
    a1, a2 = S.get("arm", (4, 10))
    out_e, out_w = S.get("arm_out", (.012, .02))
    L1, L2 = .17 * H, .15 * H
    wrist = {}
    for s, side in ((1, "L"), (-1, "R")):
        x = s * hx
        sh = P(s * sx, 0, shz)
        el = sh + V(s * out_e * H, L1 * math.sin(D(a1)), -L1 * math.cos(D(a1)))
        wr = el + V(s * (out_w - out_e) * H, L2 * math.sin(D(a2)), -L2 * math.cos(D(a2)))
        wrist[side] = wr
        hip = P(x, 0, hz)
        if seated:
            kn = hip + V(0, .23 * H, 0); an = kn + V(0, 0, -.225 * H)
        else:
            kn = P(x, 0, kz); an = P(x, 0, az)
        toe = an + V(0, .11 * H, -.025 * H)
        B["arm_" + side] = ("spine", sh, el)
        B["forearm_" + side] = ("arm_" + side, el, wr)
        B["thigh_" + side] = ("hips", hip, kn)
        B["shin_" + side] = ("thigh_" + side, kn, an)
        B["foot_" + side] = ("shin_" + side, an, toe)
        # limbs
        tube("arm_" + side, sleeve, sh, el, .040 * H * bw, .033 * H * bw, k=(1, 1))
        ell("arm_" + side, sleeve, sh, (.041 * H * bw,) * 3, 12, 8)
        ell("arm_" + side, sleeve, el, (.034 * H * bw,) * 3, 10, 6)
        ell("thigh_" + side, legc, kn, (.044 * H * bw,) * 3, 10, 6)
        tube("forearm_" + side, fore, el, wr, .033 * H * bw, .025 * H)
        ell("forearm_" + side, skin, wr + V(0, 0, -.025 * H), (.028 * H,) * 3, 12, 8)
        tube("thigh_" + side, legc, hip, kn, .058 * H * bw, .042 * H * bw)
        tube("shin_" + side, shinc, kn, an, .042 * H * bw, .031 * H)
        box("foot_" + side, shoe, an + V(0, .04 * H, -.0225 * H), (.065 * H, .165 * H, .045 * H))
    # torso (shirt) + pelvis (pants)
    tr = S.get("torso", [(shirt, None)])
    z0, z1 = .56 * H, .80 * H
    for i, (c, _) in enumerate(tr):
        za = z0 + (z1 - z0) * i / len(tr); zb = z0 + (z1 - z0) * (i + 1) / len(tr)
        ra = lambda z: (.092 + .022 * (z - z0) / (z1 - z0)) * H
        tube("spine", c, P(0, 0, za), P(0, 0, zb), ra(za), ra(zb), seg=16, k=(bw * 1.02, bd * .66))
    tube("hips", pants if S.get("coat") is None else S["coat"], P(0, 0, .46 * H), P(0, 0, .565 * H), .098 * H, .094 * H,
         seg=16, k=(bw * 1.02, bd * .68))
    tube("spine", skin, P(0, 0, .80 * H), P(0, 0, .865 * H), .029 * H, .027 * H)
    # head + hair
    hc = P(0, 0, .935 * H)
    ell("head", skin, hc, (.056 * H * hs, .062 * H * hs, .066 * H * hs), 18, 12)
    for sx_ in (-1, 1):
        box("head", "#1B1512", hc + V(sx_ * .021 * H * hs, .0575 * H * hs, .006 * H * hs), (.011 * H * hs, .006 * H * hs, .013 * H * hs))
    box("head", skin, hc + V(0, .0625 * H * hs, -.008 * H * hs), (.012 * H * hs, .01 * H * hs, .016 * H * hs))
    tube("spine", shirt, P(0, 0, .795 * H), P(0, 0, .82 * H), .046 * H * bw, .036 * H * bw, seg=12, k=(1, bd * .9))
    hr = S.get("hairstyle", "short")
    if hr != "bald":
        ell("head", hair, hc + V(0, -.012 * H * hs, .012 * H * hs), (.060 * H * hs, .064 * H * hs, .063 * H * hs), 14, 9)
    if hr == "long":
        ell("head", hair, hc + V(0, -.05 * H, -.05 * H), (.056 * H, .032 * H, .085 * H), 12, 8)
    if hr == "bun":
        ell("head", hair, hc + V(0, -.065 * H * hs, .03 * H), (.03 * H, .03 * H, .03 * H), 12, 8)
    if hr == "pony":
        tube("head", hair, hc + V(0, -.06 * H, .01 * H), hc + V(0, -.11 * H, -.05 * H), .022 * H, .014 * H, seg=6)
    if S.get("cap"):
        ell("head", S["cap"], hc + V(0, -.004 * H, .02 * H), (.063 * H, .067 * H, .056 * H), 14, 8)
        box("head", S["cap"], hc + V(0, .068 * H, .02 * H), (.10 * H, .05 * H, .008 * H))
    if S.get("hood"):
        ell("head", S["hood"], hc + V(0, -.02 * H, -.004 * H), (.07 * H, .072 * H, .07 * H), 14, 9) if S.get("hood_up") else \
            ell("spine", S["hood"], P(0, -.045 * H, .83 * H), (.07 * H, .04 * H, .035 * H), 12, 8)
    if S.get("coat"):  # short rain coat skirt (hips bone) + coat torso
        tube("hips", S["coat"], P(0, 0, .40 * H), P(0, 0, .52 * H), .12 * H, .105 * H, seg=10, k=(bw, bd * .72))
    def fy(z):  # torso front surface (y) at height z, so detail boxes sit on the cloth
        if z >= .56 * H:
            return (.092 + .022 * (z - .56 * H) / (.24 * H)) * H * bd * .66
        return .098 * H * bd * .68
    # accessories
    for name, *a in S.get("extras", []):
        if name == "fbox":      # thin box stuck on the front of the torso: col, x, z, w, h
            col, x_, z_, w_, h_ = a; z_ *= H
            box("spine" if z_ >= .56 * H else "hips", col, P(x_ * H, fy(z_) + .003 * H, z_), (w_ * H, .008 * H, h_ * H))
            continue
        if name == "band":      # ring around torso (reflective strip, belt...): col, z, height
            col, z_, h_ = a; z_ *= H; h_ *= H
            tube("spine", col, P(0, 0, z_), P(0, 0, z_ + h_), (.092 + .022 * (z_ - .56 * H) / (.24 * H)) * H + .003 * H,
                 seg=16, k=(bw * 1.02, bd * .66))
            continue
        if name == "straps":    # backpack straps over both shoulders: col
            for sx_ in (-1, 1):
                x_ = sx_ * .06 * H * bw
                tube("spine", a[0], P(x_, -.07 * H * bd, .80 * H), P(x_, fy(.80 * H) + .004 * H, .80 * H), .012 * H, seg=4)
                tube("spine", a[0], P(x_, fy(.80 * H) + .004 * H, .80 * H), P(x_, fy(.66 * H) + .004 * H, .66 * H), .012 * H, seg=4)
            continue
        if name == "epaulets":
            for sx_ in (-1, 1):
                box("spine", a[0], P(sx_ * sx * .85, 0, shz + .035 * H), (.06 * H, .09 * H, .012 * H))
            continue
        if name == "backpack":
            col, w, h, d = a
            box("spine", col, P(0, -(.062 * H * bd + d / 2), .70 * H), (w, d, h))
        elif name == "bag_hip":      # small bag on the left hip + strap over the right shoulder
            col, w, h, d = a
            box("hips", col, P(sx + .02, 0, .47 * H), (d, w, h))
            tube("spine", col, P(-sx * .7, .0, .79 * H), P(sx * 1.1, 0, .56 * H), .012, seg=4)
        elif name == "hand_bag_R":
            col, w, h, d = a
            wr = wrist["R"]
            box("forearm_R", col, wr + V(0, 0, -h / 2 - .04), (d, w, h))
        elif name == "hand_bag_L":
            col, w, h, d = a
            wr = wrist["L"]
            box("forearm_L", col, wr + V(0, 0, -h / 2 - .05), (d, w, h))
            tube("forearm_L", col, wr, wr + V(0, 0, -.06), .006, seg=4)
        elif name == "tool_bag":
            col, w, h, d = a
            box("hips", col, P(sx + .03, 0, .50 * H), (d, w, h))
        elif name == "belt":
            tube("hips", a[0], P(0, 0, .535 * H), P(0, 0, .56 * H), .099 * H, seg=10, k=(bw * 1.03, bd * .69))
        elif name == "box":
            col, w, h, d = a
            wl = wrist["L"]
            box("spine", col, P(0, wl.y - off.y + d * .35, wl.z - off.z + .01), (w, d, h))
        elif name == "cane":
            wr = wrist["R"]
            tip = wr + V(0, 0, -wr.z)
            tube("forearm_R", a[0], wr + V(0, 0, .02), tip, .011, seg=5)
            cc = wr + V(0, .045, .02)  # J-shaped crook over the hand
            pts = [cc + V(0, .045 * math.cos(math.pi * (1 - i / 6)), .045 * math.sin(math.pi * (1 - i / 6))) for i in range(7)]
            for q0, q1 in zip(pts, pts[1:]):
                tube("forearm_R", a[0], q0, q1, .013, seg=5)
        elif name == "chair":
            c_frame, c_tire, c_spoke, c_cush = a
            R, ay = .30, 0.0
            for s in (1, -1):
                B["wheel_" + ("L" if s > 0 else "R")] = ("root", V(s * .31, ay, R), V(s * .31, ay, R + .1))
                wheel("wheel_" + ("L" if s > 0 else "R"), c_tire, c_spoke, V(s * .31, ay, R), R, .015)
                tube("root", c_frame, V(s * .26, -.20, .50), V(s * .26, .26, .50), .013, seg=5)      # armrest/seat rail
                tube("root", c_frame, V(s * .26, -.20, .50), V(s * .26, -.22, .92), .013, seg=5)     # back post
                tube("root", c_frame, V(s * .26, .26, .50), V(s * .22, .30, .13), .013, seg=5)       # leg rest strut
                tube("root", c_tire, V(s * .22, .36, .06), V(s * .30, .36, .06), .06, seg=8)  # front caster
            box("root", c_cush, V(0, .03, .52), (.46, .50, .06))
            box("root", c_cush, V(0, -.22, .72), (.44, .05, .36))
            box("root", c_frame, V(0, .27, .07), (.34, .13, .015))
    return B

# ------------------------------------------------------------------ armature, mesh, animation
def build_rig(name, S):
    global BM, PARTS
    PARTS = []
    BM = bmesh.new()
    ci = BM.verts.layers.int.new("ci")  # must exist before any vertex is created
    B = figure(S)
    BM.verts.index_update()
    pal = []
    bone_of = {}
    for bone, verts, col, smooth in PARTS:
        if col not in pal:
            pal.append(col)
        for v in verts:
            v[ci] = pal.index(col)
    for bone, verts, col, smooth in PARTS:
        for v in verts:
            bone_of[v.index] = bone
        for v in verts:
            for f in v.link_faces:
                f.smooth = smooth
    BM.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(BM, faces=BM.faces)
    assert len(pal) <= 64, "palette has more than 64 colours"
    uv = BM.loops.layers.uv.new("UVMap")
    for f in BM.faces:
        i = f.verts[0][ci]
        for l in f.loops:
            l[uv].uv = (((i % 8) + .5) / 8, ((i // 8) + .5) / 8)
    me = bpy.data.meshes.new(name)
    BM.to_mesh(me)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    BM.free()
    mesh = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(mesh)
    for b in sorted(set(bone_of.values())):
        mesh.vertex_groups.new(name=b).add([i for i, bb in bone_of.items() if bb == b], 1.0, "REPLACE")
    # palette texture: 8x8 cells of 16 px
    img = bpy.data.images.new(name + "_palette", 128, 128, alpha=False)
    px = [0.5] * (128 * 128 * 4)
    for n, hx in enumerate(pal):
        rgb = [int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        for yy in range((n // 8) * 16, (n // 8) * 16 + 16):
            for xx in range((n % 8) * 16, (n % 8) * 16 + 16):
                px[(yy * 128 + xx) * 4:(yy * 128 + xx) * 4 + 4] = rgb + [1]
    img.pixels.foreach_set(px)
    img.update()
    # generated images export as black, so round-trip through a real PNG file first
    # (do not touch colorspace_settings after filling pixels: it resets the buffer to black)
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, name + "_palette.png")
    img.filepath_raw = tmp; img.file_format = "PNG"; img.save()
    img = bpy.data.images.load(tmp); img.pack()
    m = bpy.data.materials.new(name + "_mat")
    m.use_nodes = True
    nt = m.node_tree
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img; tex.interpolation = "Closest"
    bsdf = nt.nodes["Principled BSDF"]
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .85
    me.materials.append(m)
    # armature
    arm_d = bpy.data.armatures.new(name + "_rig")
    arm = bpy.data.objects.new(name + "_rig", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for n, (par, h, t) in B.items():
        eb = arm_d.edit_bones.new(n)
        eb.head, eb.tail = h, t
        eb.align_roll(V(1, 0, 0).cross((t - h).normalized()))  # bone X axis = world X, so rx swings front/back
        if par:
            eb.parent = arm_d.edit_bones[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh.parent = arm
    mod = mesh.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    return arm, mesh, tris, B

def animate(arm, name, n, fn, bones):
    """fn(phase 0..1) -> {bone: (rx, ry, rz) in degrees, 'hips_loc': (x, y, z)}. Keys frames 1..n+1 (last == first)."""
    ad = arm.animation_data_create()
    act = bpy.data.actions.new(name)
    ad.action = act
    for f in range(n + 1):
        pose = fn((f % n) / n)
        for b in bones:
            if b == "root":
                continue
            pb = arm.pose.bones[b]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = [D(a) for a in pose.get(b, (0, 0, 0))]
            for i in range(3):
                pb.keyframe_insert("rotation_euler", index=i, frame=1 + f)
            if b == "hips":
                pb.location = pose.get("hips_loc", (0, 0, 0))
                for i in range(3):
                    pb.keyframe_insert("location", index=i, frame=1 + f)
    track = ad.nla_tracks.new(); track.name = name
    strip = track.strips.new(name, 1, act)
    if hasattr(strip, "action_slot") and act.slots:
        strip.action_slot = act.slots[0]
    ad.action = None
    for b in bones:
        arm.pose.bones[b].rotation_euler = (0, 0, 0); arm.pose.bones[b].location = (0, 0, 0)

S1 = math.sin
def idle_fn(S, ph0=0.0):
    sh = S.get("idle_shift", 1.0)
    def fn(p):
        t = 2 * math.pi * p; q = t + ph0
        d = {"spine": (-S.get("lean", 0) * .0 + 1.2 * S1(t), 1.5 * sh * S1(q), 0), "head": (-.8 * S1(t), 5 * sh * S1(q + 1.0), 0),
             "hips": (0, -1.5 * sh * S1(q), 0), "hips_loc": (.006 * sh * S1(q), 0.003 * S1(t), 0),
             "arm_L": (S.get("idle_arm", 1.2) * S1(t), 0, 0), "arm_R": (S.get("idle_arm", 1.2) * S1(t + 1), 0, 0)}
        return d
    return fn

def walk_fn(S):
    W = S["walk"]
    sw, kn, asw, e0, e1, bob, lean, twist = (W.get(k, v) for k, v in
        (("swing", 25), ("knee", 40), ("arm", 20), ("elbow", 8), ("elbow_k", 15), ("bob", .015), ("lean", 0), ("twist", 4)))
    cane = S.get("cane_walk")
    def fn(p):
        t = 2 * math.pi * p
        d = {"hips_loc": (0, bob * math.cos(2 * t), 0), "spine": (-lean, twist * S1(t), 0), "hips": (0, -twist * S1(t), 0),
             "head": (lean * .6, -twist * .5 * S1(t), 0)}
        for side, ph in (("L", 0.0), ("R", math.pi)):
            th = sw * S1(t + ph)
            sh = -kn * max(0.0, math.cos(t + ph) + .15) / 1.15
            d["thigh_" + side] = (th, 0, 0)
            d["shin_" + side] = (sh, 0, 0)
            d["foot_" + side] = (-.6 * (th + sh) + 8 * max(0.0, -S1(t + ph)) , 0, 0)
            a = -asw * S1(t + ph)
            d["arm_" + side] = (a, 0, 0)
            d["forearm_" + side] = (e0 + e1 * max(0.0, -a) / max(asw, 1), 0, 0)
        if cane:  # right hand holds the cane, tip touches down at the forward extreme (when the left foot lands)
            d["arm_R"] = (cane * (S1(t) - 1), 0, 0); d["forearm_R"] = (0, 0, 0)
        return d
    return fn

def roll_fn(S):
    def fn(p):
        t = 2 * math.pi * p
        push = 17 * S1(t)
        d = {"wheel_L": (-360 * p, 0, 0), "wheel_R": (-360 * p, 0, 0), "spine": (-3 + 3 * max(0.0, S1(t)), 0, 0),
             "hips_loc": (0, 0, 0), "head": (1.5, 0, 0)}
        for s in "LR":
            d["arm_" + s] = (push, 0, 0)
            d["forearm_" + s] = (-push * .3, 0, 0)
        return d
    return fn

# ------------------------------------------------------------------ the 16 characters
SK = dict(light="#E8C3A0", fair="#E1B692", tan="#D4A075", mid="#C99870", brown="#B98558", dark="#9B6B46")
def walker(**kw):
    return kw

CHARS = {
 "student-backpack": dict(H=1.70, skin=SK["tan"], hair="#1A1512", shirt="#2F6FD0", pants="#34518A", shoe="#ECECEC",
     extras=[("straps", "#D9A81E"), ("backpack", "#F2C230", .30, .38, .15)], walk=dict(n=24, swing=26, arm=22)),
 "student-hoodie": dict(extras=[("fbox", "#9C4425", 0, .52, .20, .07)], H=1.58, bw=.9, sw=.118, skin=SK["fair"], hair="#1D1815", shirt="#B5532E", pants="#2A2A30", shoe="#D8D8DC",
     hairstyle="short", hood="#B5532E", walk=dict(n=24, swing=24, arm=18)),
 "office-woman": dict(H=1.64, bw=.88, sw=.115, skin=SK["light"], hair="#2E1E16", shirt="#EFE3C8", pants="#1E1E22", shoe="#1A1A1C",
     hairstyle="long", extras=[("fbox", "#C9B98F", 0, .70, .02, .10), ("bag_hip", "#6B4A32", .20, .15, .08)], walk=dict(n=26, swing=22, arm=16)),
 "office-man": dict(H=1.74, skin=SK["tan"], hair="#1D1713", shirt="#A9CBEA", pants="#6C6F75", shoe="#2A2420",
     extras=[("fbox", "#7A1F2A", 0, .70, .026, .14), ("hand_bag_R", "#2D3036", .36, .27, .07), ("belt", "#1A1A1A")], walk=dict(n=24, swing=25, arm=18)),
 "office-casual": dict(extras=[("fbox", "#4B6230", 0, .735, .022, .075)], H=1.68, bw=1.28, bd=1.38, sw=.125, skin=SK["mid"], hair="#231C17", shirt="#5F7A3A", pants="#CDB98F", shoe="#5A4632",
     walk=dict(n=28, swing=20, arm=14, bob=.02, twist=5), idle_shift=1.4),
 "technician": dict(H=1.72, skin=SK["brown"], hair="#1F1A16", shirt="#1E3A6B", pants="#3A3F46", shoe="#2B2B2B",
     torso=[("#1E3A6B", 0), ("#8A8D91", 0), ("#8A8D91", 0), ("#8A8D91", 0)],
     extras=[("fbox", "#6F7276", .05, .66, .05, .04), ("fbox", "#6F7276", -.05, .66, .05, .04), ("fbox", "#F2B21C", 0, .70, .012, .20), ("tool_bag", "#7A5A30", .16, .20, .08), ("belt", "#15181C")], walk=dict(n=25, swing=24, arm=16)),
 "delivery-worker": dict(H=1.66, skin=SK["mid"], hair="#1A1512", shirt="#F26A1B", pants="#25282D", shoe="#222222",
     arm=(30, 105), arm_out=(.0, .012), extras=[("band", "#E6E6E6", .66, .02), ("band", "#E6E6E6", .72, .02), ("fbox", "#1F1F22", 0, .66, .01, .26), ("box", "#C69B63", .32, .22, .24)], walk=dict(n=22, swing=22, arm=0, e0=0, e1=0)),
 "security-staff": dict(H=1.78, bw=1.1, bd=1.08, skin=SK["mid"], hair="#14110F", shirt="#1B2A4A", pants="#1B2A4A", shoe="#151515",
     cap="#1B2A4A", extras=[("epaulets", "#0E1830"), ("fbox", "#D9B13A", .05, .74, .025, .03), ("fbox", "#E8E8E8", -.05, .74, .035, .015), ("belt", "#0E0E10")], walk=dict(n=26, swing=22, arm=14, twist=3)),
 "casual-visitor": dict(H=1.68, skin=SK["light"], hair="#3A2A20", shirt="#B7A3DC", pants="#D6C7A1", shoe="#ECECEC",
     extras=[("fbox", "#8E7BB8", 0, .70, .02, .11), ("bag_hip", "#3A3A3A", .22, .17, .09)], walk=dict(n=26, swing=22, arm=17)),
 "jogger": dict(extras=[("fbox", "#F4F4F4", .04, .72, .04, .02)], H=1.72, bw=.95, skin=SK["brown"], hair="#1D1612", shirt="#1FB5A6", pants="#168A80", shoe="#F4F4F4",
     sleeve_len="short", hairstyle="pony", arm=(5, 95),
     walk=dict(n=16, swing=40, knee=70, arm=40, e0=75, e1=0, bob=.035, lean=7, twist=6), idle_arm=2),
 "elderly-woman": dict(H=1.52, skin=SK["fair"], hair="#C9C9CE", shirt="#7A1F3D", pants="#3A3236", shoe="#4A3A32",
     hairstyle="bun", extras=[("fbox", "#5E1730", 0, .69, .015, .14), ("hand_bag_L", "#D9CBA6", .26, .26, .09)], idle_shift=.6,
     walk=dict(n=32, swing=14, knee=24, arm=9, bob=.008, lean=6, twist=2)),
 "elderly-man-cane": dict(H=1.62, skin=SK["mid"], hair="#B8B8BC", shirt="#7B5A3C", pants="#4A4A4F", shoe="#3A2D25",
     arm=(8, 10), extras=[("fbox", "#5C3F27", 0, .68, .01, .22), ("cane", "#5A3A22")], idle_shift=.5, cane_walk=9,
     walk=dict(n=40, swing=13, knee=22, arm=8, bob=.008, lean=5, twist=2)),
 "parent": dict(H=1.62, bw=.92, sw=.118, skin=SK["fair"], hair="#2A1C15", shirt="#F3E3A0", pants="#1F3158", shoe="#ECECEC",
     hairstyle="bun", extras=[("fbox", "#E8D27A", 0, .69, .02, .13), ("bag_hip", "#8A5A3A", .24, .18, .09)], walk=dict(n=26, swing=22, arm=16)),
 "child": dict(H=1.35, hs=1.28, sw=.13, skin=SK["tan"], hair="#17120F", shirt="#FFFFFF", sleeve="#FFFFFF", pants="#2C3A5A", shoe="#ECECEC",
     torso=[("#2E6FD0", 0), ("#FFFFFF", 0), ("#2E6FD0", 0), ("#FFFFFF", 0)],
     extras=[("straps", "#A83A2E"), ("backpack", "#D14A3A", .22, .26, .12)], walk=dict(n=20, swing=28, arm=24, bob=.02)),
 "wheelchair-user": dict(H=1.66, seated=True, off=(0, -.17, -.30), skin=SK["tan"], hair="#261E19", shirt="#2E9BF0", pants="#2F333B", shoe="#1E1E22",
     arm=(8, 12), arm_out=(.03, .056), extras=[("chair", "#2A2D31", "#1B1B1D", "#B8BCC2", "#3A3F46")], roll=True),
 "raincoat-walker": dict(extras=[("fbox", "#1F1F22", 0, .66, .012, .30), ("fbox", "#D9AE00", .06, .47, .07, .045), ("fbox", "#D9AE00", -.06, .47, .07, .045), ("band", "#D9AE00", .60, .015)], H=1.68, skin=SK["tan"], hair="#1A1512", shirt="#F5C400", pants="#2A2B30", shoe="#222226",
     coat="#F5C400", hood="#F5C400", hood_up=True, walk=dict(n=24, swing=26, arm=14, knee=45)),
}

def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.actions, bpy.data.materials, bpy.data.images):
        for x in list(coll):
            coll.remove(x)

def export(name, S):
    clear()
    arm, mesh, tris, B = build_rig(name, S)
    bones = list(B)
    animate(arm, "Idle", 72, idle_fn(S, hash(name) % 7 / 3), bones)
    if S.get("roll"):
        animate(arm, "Roll", 36, roll_fn(S), bones); second, n = "Roll", 36
    else:
        n = S["walk"]["n"]
        animate(arm, "Walk", n, walk_fn(S), bones); second = "Walk"
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True); mesh.select_set(True)
    bpy.context.view_layer.objects.active = arm
    sc = bpy.context.scene; sc.render.fps = FPS
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format="GLB", use_selection=True,
                              export_yup=True, export_apply=False, export_skins=True, export_animations=True,
                              export_animation_mode="NLA_TRACKS", export_force_sampling=True, export_image_format="AUTO")
    os.remove(os.path.join(OUT, name + "_palette.png"))
    zs = [v.co.z for v in mesh.data.vertices]; xs = [v.co.x for v in mesh.data.vertices]
    ys = [v.co.y for v in mesh.data.vertices]
    r = dict(file=name + ".glb", tris=tris, animations=["Idle", second], fps=FPS,
             cycle_seconds=round(n / FPS, 2),
             bind_size_m=dict(w=round(max(xs) - min(xs), 2), d=round(max(ys) - min(ys), 2), h=round(max(zs) - min(zs), 2)),
             ground_z=round(min(zs), 3))
    if "walk" in S:  # speed (m/s) at which the stance foot does not slide for the in-place Walk loop
        leg = .5 * S["H"]
        r["nominal_speed_mps"] = round(4 * leg * math.sin(D(S["walk"].get("swing", 25))) / (n / FPS), 2)
    return r

if __name__ == "__main__":
    report = [export(n, S) for n, S in CHARS.items() if not ONLY or n in ONLY]
    with open(os.path.join(OUT, "manifest.json"), "w") as fh:
        json.dump(dict(units="m", up="+Y", forward="-Z", origin="between feet / main wheels, on ground", characters=report), fh, indent=1)
    for r in report:
        print("PED", json.dumps(r))
