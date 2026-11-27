"""Re-import the exported GLBs into a blank scene, check axes/ground, render lineup views.
Run: blender --background --factory-startup --python review_lineup.py -- exports review [engine]"""
import bpy, sys, os, math, glob
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
src, out = a[0], a[1]
engine = a[2] if len(a) > 2 else "BLENDER_EEVEE"
bpy.ops.wm.read_factory_settings(use_empty=True)
order = ["scooter-rider", "underbone-rider", "electric-scooter-rider", "hatchback", "sedan", "suv", "mpv",
         "pickup", "delivery-van", "minibus"]
x = 0.0
for n in order:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
    objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    bb = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    zmin = min(v.z for v in bb); ymin = min(v.y for v in bb); ymax = max(v.y for v in bb)
    w = max(v.x for v in bb) - min(v.x for v in bb)
    # glTF -Z forward -> Blender +Y forward after import
    print("CHECK", n, "zmin=%.3f" % zmin, "len=%.3f" % (ymax - ymin), "centre_y=%.3f" % ((ymax + ymin) / 2))
    for o in [o for o in bpy.data.objects if o not in before and o.parent is None]:
        o.location.x += x + w / 2
    x += w + 0.8
cx = x / 2
bpy.ops.mesh.primitive_plane_add(size=200, location=(cx, 0, 0))
g = bpy.data.materials.new("ground"); g.diffuse_color = (0.35, 0.36, 0.37, 1); g.use_nodes = True
g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.36, 0.37, 1)
bpy.context.object.data.materials.append(g)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(40), 0, math.radians(30)))
bpy.context.object.data.energy = 4
w = bpy.data.worlds.new("w"); bpy.context.scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.7, 0.85, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
sc = bpy.context.scene
sc.render.engine = engine
if engine == "CYCLES":
    sc.cycles.samples = 24; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 2400, 900
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
def shot(name, loc, look, ortho=None):
    co.location = loc
    co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.type = "ORTHO" if ortho else "PERSP"
    if ortho: cam.ortho_scale = ortho
    else: cam.lens = 50
    sc.render.filepath = os.path.join(out, name + ".png")
    bpy.ops.render.render(write_still=True)
shot("lineup_threequarter", (cx - 4, -16, 10), (cx, 0, 0.8), ortho=x + 2)
shot("lineup_top", (cx, 0, 40), (cx, 0.001, 0), ortho=x + 2)
roots = [o for o in bpy.data.objects if o.parent is None and o.type in {"MESH", "EMPTY"} and o.name != "Plane"]
for o in roots:
    o.rotation_mode = 'XYZ'; o.rotation_euler.z += math.radians(90)
shot("lineup_side", (cx, -40, 1.2), (cx, 0, 1.2), ortho=x + 2)
for o in roots:
    o.rotation_euler.z -= math.radians(90)
# close-up of the three bikes, three-quarter front from the rider's right
shot("bikes_closeup", (1.3, 6.5, 3.2), (1.3, 0, 0.8))
