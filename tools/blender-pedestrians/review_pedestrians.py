"""Re-import exported GLBs, print animation/axis checks, render lineup at Idle and Walk/Roll mid-cycle.
Run: blender --background --factory-startup --python review_pedestrians.py -- exports review"""
import bpy, sys, os, math, json
from mathutils import Vector
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
man = json.load(open(os.path.join(src, "manifest.json")))["characters"]
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
rigs = []
x = 0.0
for c in man:
    before = set(bpy.data.objects); ab = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, c["file"]))
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    acts = {a.name.split(".")[0]: a for a in bpy.data.actions if a not in ab}
    print("CHECK", c["file"], sorted(acts), "ground_z", c["ground_z"], "tris", c["tris"])
    arm.location.x = x; x += 1.1
    rigs.append((arm, acts, c))
bpy.ops.mesh.primitive_plane_add(size=100, location=(x / 2, 0, -0.001))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (.6, .7, .85, 1)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(40), 0, math.radians(30))); bpy.context.object.data.energy = 3
sc.render.engine = "CYCLES"; sc.cycles.samples = 4; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 2400, 660
for a in [a for a in bpy.data.images][:1]: print("IMG", a.name, a.size[:], list(a.pixels[:4]), list(a.pixels[16*4*3:16*4*3+4]))
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
cam.type = "ORTHO"
def pose(name, frac):
    for arm, acts, c in rigs:
        a = acts[name if name in acts else ("Roll" if "Roll" in acts else "Walk")] if name != "Idle" else acts["Idle"]
        arm.animation_data_clear(); arm.animation_data_create(); arm.animation_data.action = a
        if hasattr(arm.animation_data, "action_slot") and a.slots: arm.animation_data.action_slot = a.slots[0]
        f0, f1 = a.frame_range
        sc.frame_set(int(f0 + (f1 - f0) * frac))
        arm.update_tag()
    bpy.context.view_layer.update()
def shot(n, loc, look, scale):
    co.location = loc; co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.ortho_scale = scale; sc.render.filepath = os.path.join(out, n + ".png"); bpy.ops.render.render(write_still=True)
cx = x / 2
for tag, nm, fr in (("idle", "Idle", 0.25), ("walkA", "Walk", 0.0), ("walkB", "Walk", 0.25)):
    pose(nm, fr)
    # characters face -Z in glTF == +Y in Blender after import? import converts back: face +Y. Side view from +X.
    for i, (arm, acts, c) in enumerate(rigs): arm.location = (0, i * 1.1, 0)
    cy = len(rigs) * 1.1 / 2
    shot(tag + "_side", (40, cy, 1.0), (0, cy, 1.0), len(rigs) * 1.1 + 0.4)
    for i, (arm, acts, c) in enumerate(rigs): arm.location = (i * 1.1, 0, 0)
    shot(tag + "_front", (cx, 40, 1.0), (cx, 0, 1.0), x + 0.4)
    shot(tag + "_top", (cx, 0, 40), (cx, .001, 0), x + 0.4)
