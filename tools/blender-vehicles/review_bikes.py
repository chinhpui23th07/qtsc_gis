"""Close-up renders of the three bike GLBs. Run: blender -b --factory-startup --python review_bikes.py -- exports review"""
import bpy, sys, os, math
from mathutils import Vector
src, out = sys.argv[sys.argv.index("--") + 1:][:2]
bpy.ops.wm.read_factory_settings(use_empty=True)
for i, n in enumerate(["scooter-rider", "underbone-rider", "electric-scooter-rider"]):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
    for o in bpy.data.objects:
        if o not in before and o.parent is None:
            o.location.x += i * 1.6
bpy.ops.mesh.primitive_plane_add(size=50)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(45), 0, math.radians(-40))); bpy.context.object.data.energy = 4
w = bpy.data.worlds.new("w"); bpy.context.scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.65, 0.72, 0.85, 1)
sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 1800, 900
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
def shot(name, loc, look, lens=50):
    co.location = loc; cam.lens = lens
    co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out, name + ".png"); bpy.ops.render.render(write_still=True)
shot("bikes_34front", (5.2, 4.2, 2.0), (1.6, 0, 0.9), 45)
shot("rider_zoom", (2.6, 1.6, 1.25), (1.6, -0.15, 1.0), 50)
co.data.type = "ORTHO"; cam.ortho_scale = 5.2
shot("bikes_side", (9, 0, 0.9), (0, 0, 0.9))
