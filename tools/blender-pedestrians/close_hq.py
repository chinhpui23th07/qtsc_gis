"""Close-ups of head and hand. Run: blender -b --factory-startup --python close_hq.py -- exports_hq out name"""
import bpy, sys, os, math
from mathutils import Vector
src, out, n = sys.argv[sys.argv.index("--") + 1:][:3]
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
sc = bpy.context.scene
bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -2))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (.75, .78, .85, 1)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(55), 0, math.radians(30))); bpy.context.object.data.energy = 3.5
sc.render.engine = "CYCLES"; sc.cycles.samples = 24; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 1100, 800
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
def shot(tag, loc, look, lens=120):
    co.location = loc; co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); cam.lens = lens
    sc.render.filepath = os.path.join(out, tag + ".png"); bpy.ops.render.render(write_still=True)
H = max((o.matrix_world @ Vector(c)).z for o in bpy.data.objects if o.type == "MESH" for c in o.bound_box)
hz = H - .11
shot("head_front", (0, 1.6, hz), (0, 0, hz))
shot("head_side", (1.6, 0, hz), (0, 0, hz))
shot("head_34", (1.1, 1.2, hz + .05), (0, 0, hz))
# hand (character's left = +X)
wz = H * .485
shot("hand_front", (.23, 1.0, wz), (.23, 0, wz), 120)
shot("hand_side", (1.0, 0, wz), (.23, 0, wz), 120)
shot("hand_34", (.9, .8, wz + .05), (.23, 0, wz), 120)
