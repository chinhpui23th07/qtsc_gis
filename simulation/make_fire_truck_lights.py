"""Make public/models/vehicles/fire-truck-lights.glb: the fire truck with its emergency light bar glowing.

The web swaps between this and fire-truck.glb (a copy of blender/fire_truck/Vietnam_Fire_Truck_AAA.glb)
to flash the lights. Only the glTF JSON changes; the mesh/texture binary chunk is copied as is.
"""

import json
from pathlib import Path
import struct

VEHICLES = Path(__file__).resolve().parent.parent / 'public/models/vehicles'
GLOW = {'MAT_Light_Red': [1, 0.05, 0.05], 'MAT_Light_Blue': [0.1, 0.3, 1]}
STRENGTH = 4


def main():
    data = (VEHICLES / 'fire-truck.glb').read_bytes()
    magic, version, _ = struct.unpack('<4sII', data[:12])
    length, kind = struct.unpack('<I4s', data[12:20])
    if magic != b'glTF' or kind != b'JSON':
        raise ValueError('fire-truck.glb is not a binary glTF with a JSON first chunk')
    gltf = json.loads(data[20:20 + length])
    found = set()
    for material in gltf['materials']:
        if material.get('name') in GLOW:
            material['emissiveFactor'] = GLOW[material['name']]
            material.setdefault('extensions', {})['KHR_materials_emissive_strength'] = {'emissiveStrength': STRENGTH}
            found.add(material['name'])
    if found != set(GLOW):
        raise ValueError(f'Light materials missing: {set(GLOW) - found}')
    used = gltf.setdefault('extensionsUsed', [])
    if 'KHR_materials_emissive_strength' not in used:
        used.append('KHR_materials_emissive_strength')
    chunk = json.dumps(gltf, separators=(',', ':')).encode()
    chunk += b' ' * (-len(chunk) % 4)
    rest = data[20 + length:]
    out = struct.pack('<4sII', b'glTF', version, 12 + 8 + len(chunk) + len(rest)) + struct.pack('<I4s', len(chunk), b'JSON')
    (VEHICLES / 'fire-truck-lights.glb').write_bytes(out + chunk + rest)


if __name__ == '__main__':
    main()
