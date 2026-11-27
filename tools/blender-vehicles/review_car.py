"""Close-up of selected GLBs. Run: blender -b --factory-startup --python review_car.py -- exports review name1 name2 ..."""
import bpy, sys, os, math
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
src, out, names = a[0], a[1], a[2:]
bpy.ops.wm.read_factory_settings(use_empty=True)
x = 0
for n in names:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, n + ".glb"))
    for o in bpy.data.objects:
        if o not in before and o.parent is None:
            o.location.x += x
    x += 2.6
bpy.ops.mesh.primitive_plane_add(size=80)
g = bpy.data.materials.new("g"); g.use_nodes = True
g.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.25, 0.26, 1)
g.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
bpy.context.object.data.materials.append(g)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(-35))); bpy.context.object.data.energy = 3.5
w = bpy.data.worlds.new("w"); bpy.context.scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.7, 0.78, 0.9, 1)
sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 1800, 900
sc.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in sc.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
cx = (x - 2.6) / 2
def shot(name, loc, look, lens=50):
    co.location = loc; cam.lens = lens
    co.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out, name + ".png"); bpy.ops.render.render(write_still=True)
shot("car_34front", (cx + 7, 9, 4), (cx, 0, 0.6), 40)
shot("car_top45", (cx - 6, -8, 10), (cx, 0, 0.5), 40)
