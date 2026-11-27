"""Make public/models/vehicles/fire-truck-lightbar.glb: only the truck's emergency light bar, glowing.

The web draws it as a second symbol layer on top of fire-truck.glb (a copy of
blender/fire_truck/Vietnam_Fire_Truck_AAA.glb) and switches it on/off to flash the lights, instead of
loading a second 13.7 MB truck. The file carries one zero-area triangle spanning the truck's bounding box,
so ArcGIS scales and anchors it exactly like the truck; the lights are grown 2 % about their centre so they
sit just over the truck's own (unlit) lights.
"""

import json
from pathlib import Path
import struct

import numpy as np

VEHICLES = Path(__file__).resolve().parent.parent / 'public/models/vehicles'
LIGHTS = {'Emergency_Light_Red': ('MAT_Light_Red', [1, 0.05, 0.05]),
          'Emergency_Light_Blue': ('MAT_Light_Blue', [0.1, 0.3, 1])}
STRENGTH = 4
GROW = 1.02
COMPONENTS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
DTYPES = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}


def read_glb(path):
    data = path.read_bytes()
    length = struct.unpack('<I', data[12:16])[0]
    gltf = json.loads(data[20:20 + length])
    rest = data[20 + length:]
    return gltf, rest[8:8 + struct.unpack('<I', rest[:4])[0]]


def accessor(gltf, binary, index):
    acc = gltf['accessors'][index]
    view = gltf['bufferViews'][acc['bufferView']]
    width = COMPONENTS[acc['type']]
    dtype = DTYPES[acc['componentType']]
    start = view.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = view.get('byteStride', 0) or width * np.dtype(dtype).itemsize
    raw = np.frombuffer(binary, np.uint8, count=stride * (acc['count'] - 1) + width * np.dtype(dtype).itemsize,
                        offset=start)
    rows = np.lib.stride_tricks.as_strided(raw, (acc['count'], width * np.dtype(dtype).itemsize), (stride, 1))
    return rows.copy().view(dtype).reshape(acc['count'], width)


def node_matrix(node):
    if 'matrix' in node:
        return np.array(node['matrix'], dtype=float).reshape(4, 4).T
    x, y, z, w = node.get('rotation', [0, 0, 0, 1])
    rotation = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    matrix = np.eye(4)
    matrix[:3, :3] = rotation * np.array(node.get('scale', [1, 1, 1]))
    matrix[:3, 3] = node.get('translation', [0, 0, 0])
    return matrix


def world_nodes(gltf):
    """(node index, world matrix) for every node of the default scene."""
    out = []
    pending = [(i, np.eye(4)) for i in gltf['scenes'][gltf.get('scene', 0)]['nodes']]
    while pending:
        index, parent = pending.pop()
        world = parent @ node_matrix(gltf['nodes'][index])
        out.append((index, world))
        pending += [(child, world) for child in gltf['nodes'][index].get('children', [])]
    return out


def transform(points, matrix):
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def scene_bounds(gltf, binary):
    lows, highs = [], []
    for index, world in world_nodes(gltf):
        node = gltf['nodes'][index]
        for primitive in gltf['meshes'][node['mesh']]['primitives'] if 'mesh' in node else []:
            points = transform(accessor(gltf, binary, primitive['attributes']['POSITION']).astype(float), world)
            lows.append(points.min(0))
            highs.append(points.max(0))
    return np.min(lows, 0).tolist(), np.max(highs, 0).tolist()


def main():
    gltf, binary = read_glb(VEHICLES / 'fire-truck.glb')
    low, high = scene_bounds(gltf, binary)
    blob = bytearray()
    views, accessors, meshes_out = [], [], []

    def add(array, target):
        array = np.ascontiguousarray(array)
        while len(blob) % 4:
            blob.append(0)
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': array.nbytes, 'target': target})
        blob.extend(array.tobytes())
        acc = {'bufferView': len(views) - 1, 'count': len(array),
               'componentType': 5125 if array.dtype == np.uint32 else 5126,
               'type': 'SCALAR' if array.ndim == 1 else f'VEC{array.shape[1]}'}
        if array.dtype == np.float32 and array.ndim == 2 and array.shape[1] == 3:
            acc['min'], acc['max'] = array.min(0).tolist(), array.max(0).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    materials = []
    found = set()
    for index, world in world_nodes(gltf):
        node = gltf['nodes'][index]
        mesh = gltf['meshes'][node['mesh']] if 'mesh' in node else None
        if not mesh or mesh['name'] not in LIGHTS:
            continue
        name, glow = LIGHTS[mesh['name']]
        found.add(mesh['name'])
        materials.append({'name': name, 'emissiveFactor': glow,
                          'pbrMetallicRoughness': {'baseColorFactor': glow + [1], 'metallicFactor': 0, 'roughnessFactor': 0.4},
                          'extensions': {'KHR_materials_emissive_strength': {'emissiveStrength': STRENGTH}}})
        primitives = []
        for primitive in mesh['primitives']:
            points = transform(accessor(gltf, binary, primitive['attributes']['POSITION']).astype(float), world)
            centre = (points.min(0) + points.max(0)) / 2
            points = centre + (points - centre) * GROW
            normals = accessor(gltf, binary, primitive['attributes']['NORMAL']).astype(float) @ world[:3, :3].T
            normals /= np.linalg.norm(normals, axis=1, keepdims=True)
            out = {'attributes': {'POSITION': add(points.astype(np.float32), 34962),
                                  'NORMAL': add(normals.astype(np.float32), 34962)},
                   'material': len(materials) - 1}
            if 'indices' in primitive:
                out['indices'] = add(accessor(gltf, binary, primitive['indices']).ravel().astype(np.uint32), 34963)
            primitives.append(out)
        meshes_out.append({'name': mesh['name'], 'primitives': primitives})
    if found != set(LIGHTS):
        raise ValueError(f'Light meshes missing: {set(LIGHTS) - found}')

    # Zero-area triangle from the truck's lowest to highest corner: invisible, but fixes the bounding box.
    corners = np.array([low, high, high], dtype=np.float32)
    meshes_out.append({'name': 'Truck_Bounds', 'primitives': [{
        'attributes': {'POSITION': add(corners, 34962), 'NORMAL': add(np.tile([0, 1, 0], (3, 1)).astype(np.float32), 34962)},
        'material': 0}]})

    out = {
        'asset': {'version': '2.0', 'generator': 'qtsc make_fire_truck_lights.py'},
        'extensionsUsed': ['KHR_materials_emissive_strength'],
        'scene': 0, 'scenes': [{'nodes': list(range(len(meshes_out)))}],
        'nodes': [{'name': m['name'], 'mesh': i} for i, m in enumerate(meshes_out)],
        'meshes': meshes_out, 'materials': materials, 'accessors': accessors, 'bufferViews': views,
        'buffers': [{'byteLength': len(blob)}],
    }
    chunk = json.dumps(out, separators=(',', ':')).encode()
    chunk += b' ' * (-len(chunk) % 4)
    while len(blob) % 4:
        blob.append(0)
    total = 12 + 8 + len(chunk) + 8 + len(blob)
    data = (struct.pack('<4sII', b'glTF', 2, total) + struct.pack('<I4s', len(chunk), b'JSON') + chunk
            + struct.pack('<I4s', len(blob), b'BIN\0') + bytes(blob))
    (VEHICLES / 'fire-truck-lightbar.glb').write_bytes(data)


if __name__ == '__main__':
    main()
