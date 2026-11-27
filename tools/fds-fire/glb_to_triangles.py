"""Dump a building GLB's triangles (building-local metres, Z up) with material + object names.

    blender -b --factory-startup --python glb_to_triangles.py -- in.glb out.npz

The root node's georeference matrix is reset to identity, so the output frame is the GLB's own
building-aligned frame (Blender axes: X = glTF x, Y = -glTF z, Z = up). The root matrix is saved
as `root_matrix` (glTF column-major) to map back to UTM.
"""
import json
import sys

import bpy
import numpy as np
from mathutils import Matrix

glb_path, out_path = sys.argv[sys.argv.index('--') + 1:][:2]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb_path)

# Root = the imported object without a parent that has children (e.g. "B035 | QTSC 1").
roots = [o for o in bpy.context.scene.objects if o.parent is None and o.children]
if len(roots) != 1:
    raise SystemExit(f'Expected one root node, found {[o.name for o in roots]}')
roots[0].matrix_world = Matrix.Identity(4)
bpy.context.view_layer.update()

depsgraph = bpy.context.evaluated_depsgraph_get()
tris, mat_ids, obj_ids = [], [], []
mat_names, obj_names = [], []
for obj in bpy.context.scene.objects:
    if obj.type != 'MESH':
        continue
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    mesh.calc_loop_triangles()
    mw = np.array(evaluated.matrix_world)
    verts = np.array([v.co for v in mesh.vertices], dtype=np.float64)
    verts = verts @ mw[:3, :3].T + mw[:3, 3]
    obj_names.append(obj.name)
    for lt in mesh.loop_triangles:
        material = obj.material_slots[lt.material_index].name if obj.material_slots else ''
        if material not in mat_names:
            mat_names.append(material)
        tris.append(verts[list(lt.vertices)])
        mat_ids.append(mat_names.index(material))
        obj_ids.append(len(obj_names) - 1)
    evaluated.to_mesh_clear()

# Georeference matrix from the GLB itself (Blender may have renamed nothing, but read the source).
with open(glb_path, 'rb') as f:
    header = f.read(20)
    gltf = json.loads(f.read(int.from_bytes(header[12:16], 'little')))
root_matrix = next(n['matrix'] for n in gltf['nodes'] if 'matrix' in n and n.get('children'))

np.savez_compressed(
    out_path,
    tris=np.array(tris, dtype=np.float32),
    mat_ids=np.array(mat_ids, dtype=np.int32),
    obj_ids=np.array(obj_ids, dtype=np.int32),
    mat_names=np.array(mat_names),
    obj_names=np.array(obj_names),
    root_matrix=np.array(root_matrix, dtype=np.float64),
)
print(f'[glb_to_triangles] {len(tris)} triangles, {len(obj_names)} objects -> {out_path}')
