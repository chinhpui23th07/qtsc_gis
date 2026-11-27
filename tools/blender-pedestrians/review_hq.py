"""Render close-ups of a few exported GLBs. Run: blender -b --factory-startup --python review_hq.py -- exports_hq out name1 name2 ..."""
import bpy, sys, os, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]; src, out, names = a[0], a[1], a[2:]
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; rigs = []
for i, n in enumerate(names):
    b = set(bpy.data.objects); ab = set(bpy.data.actions)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
    arm = next(o for o in bpy.data.objects if o not in b and o.type == "ARMATURE"); arm.location.x = i * 1.0
    rigs.append((arm, {x.name.split(".")[0]: x for x in bpy.data.actions if x not in ab}))
bpy.ops.mesh.primitive_plane_add(size=60, location=(len(names) / 2, 0, -.001))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.7, .75, .85, 1)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(35))); bpy.context.object.data.energy = 3.5
sc.render.engine = "CYCLES"; sc.cycles.samples = 8; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 2400, 760
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
def shot(tag, loc, look, lens=70):
    co.location = loc; co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); cam.lens = lens
    sc.render.filepath = os.path.join(out, tag + ".png"); bpy.ops.render.render(write_still=True)
def pose(name, fr):
    for arm, acts in rigs:
        act = acts.get(name) or acts.get("Roll")
        arm.animation_data_clear(); arm.animation_data_create(); arm.animation_data.action = act
        if hasattr(arm.animation_data, "action_slot") and act.slots: arm.animation_data.action_slot = act.slots[0]
        f0, f1 = act.frame_range; sc.frame_set(int(f0 + (f1 - f0) * fr))
cx = (len(names) - 1) / 2
pose("Idle", 0.1)
shot("front", (cx, 6.0 + 1.5 * len(names), 1.0), (cx, 0, .95), 85)
shot("face", (cx, 2.4, 1.50), (cx, 0, 1.50), 85) if False else None
shot("threeq", (cx + 4.5, 4.5, 1.2), (cx, 0, .9), 80)
pose("Walk", 0.2)
shot("walk_side", (cx + 8, 0, 1.0), (cx, 0, .95), 85)
