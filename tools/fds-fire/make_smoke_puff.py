"""Write a 1 m "smoke puff" GLB for the web playback: three crossed soft-cloud cards.

    ../.venv/bin/python -I make_smoke_puff.py ../qtsc_gis_digitaltwin-main/public/fire-sim/smoke-puff.glb

Replaces lit spheres (which read as bubbles) with cards whose texture fades to transparent at the
edge, so overlapping puffs blend into a soft cloud from any viewing angle (same trick as
fire_smoke_rebuild/build_wind_smoke.py). The texture is white: ArcGIS tints it with the symbol
color and opacity, so one model serves every smoke density level and the flames.
"""
import json
import struct
import sys
import zlib

import numpy as np

SIZE = 128  # texture pixels
rng = np.random.default_rng(7)


def value_noise(n: int, cells: int) -> np.ndarray:
    g = rng.random((cells + 2, cells + 2))
    t = np.linspace(0, cells, n, endpoint=False)
    yi, xi = t.astype(int)[:, None], t.astype(int)[None, :]
    fy, fx = (t - t.astype(int))[:, None], (t - t.astype(int))[None, :]
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    return ((g[yi, xi] * (1 - fx) + g[yi, xi + 1] * fx) * (1 - fy)
            + (g[yi + 1, xi] * (1 - fx) + g[yi + 1, xi + 1] * fx) * fy)


def puff_texture() -> bytes:
    """RGBA PNG: white, alpha = soft radial falloff broken up by a little noise (no hard circle)."""
    y, x = np.mgrid[0:SIZE, 0:SIZE] / (SIZE - 1) * 2 - 1
    r = np.sqrt(x * x + y * y)
    noise = 0.6 * value_noise(SIZE, 4) + 0.4 * value_noise(SIZE, 9)
    alpha = np.clip(1 - r / (0.75 + 0.25 * noise), 0, 1) ** 1.6
    alpha[r >= 1] = 0
    rgba = np.zeros((SIZE, SIZE, 4), np.uint8)
    rgba[..., :3] = 255
    rgba[..., 3] = (alpha * 255).round().astype(np.uint8)
    raw = b''.join(b'\0' + rgba[row].tobytes() for row in range(SIZE))
    png = b'\x89PNG\r\n\x1a\n'
    for tag, data in ((b'IHDR', struct.pack('>IIBBBBB', SIZE, SIZE, 8, 6, 0, 0, 0)),
                      (b'IDAT', zlib.compress(raw, 9)), (b'IEND', b'')):
        png += struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    return png


def cards() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Three unit squares centred on the origin, one per axis plane (glTF Y up)."""
    h = 0.5
    quads = [
        [(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)],   # XY, faces +Z
        [(0, -h, -h), (0, -h, h), (0, h, h), (0, h, -h)],   # YZ, faces +X
        [(-h, 0, h), (h, 0, h), (h, 0, -h), (-h, 0, -h)],   # XZ (horizontal), faces +Y
    ]
    normals = [(0, 0, 1), (1, 0, 0), (0, 1, 0)]
    pos, nor, uv, idx = [], [], [], []
    for q, n in zip(quads, normals):
        base = len(pos)
        pos += q
        nor += [n] * 4
        uv += [(0, 1), (1, 1), (1, 0), (0, 0)]
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return (np.array(pos, np.float32), np.array(nor, np.float32),
            np.array(uv, np.float32), np.array(idx, np.uint16))


def main() -> None:
    out_path = sys.argv[1]
    pos, nor, uv, idx = cards()
    png = puff_texture()
    chunks = [pos.tobytes(), nor.tobytes(), uv.tobytes(), idx.tobytes(), png]
    views, blob = [], b''
    for data in chunks:
        blob += b'\0' * (-len(blob) % 4)
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data)})
        blob += data
    blob += b'\0' * (-len(blob) % 4)
    gltf = {
        'asset': {'version': '2.0', 'generator': 'qtsc fds_fire/make_smoke_puff.py'},
        'scene': 0,
        'scenes': [{'nodes': [0]}],
        'nodes': [{'mesh': 0, 'name': 'smoke_puff'}],
        'meshes': [{'primitives': [{
            'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2},
            'indices': 3, 'material': 0}]}],
        'materials': [{
            'name': 'puff',
            'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0, 'roughnessFactor': 1},
            'alphaMode': 'BLEND',
            'doubleSided': True,
        }],
        'textures': [{'source': 0, 'sampler': 0}],
        'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}],
        'images': [{'bufferView': 4, 'mimeType': 'image/png'}],
        'accessors': [
            {'bufferView': 0, 'componentType': 5126, 'count': len(pos), 'type': 'VEC3',
             'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()},
            {'bufferView': 1, 'componentType': 5126, 'count': len(nor), 'type': 'VEC3'},
            {'bufferView': 2, 'componentType': 5126, 'count': len(uv), 'type': 'VEC2'},
            {'bufferView': 3, 'componentType': 5123, 'count': len(idx), 'type': 'SCALAR'},
        ],
        'bufferViews': views,
        'buffers': [{'byteLength': len(blob)}],
    }
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * (-len(js) % 4)
    glb = struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(blob))
    glb += struct.pack('<I4s', len(js), b'JSON') + js + struct.pack('<I4s', len(blob), b'BIN\0') + blob
    with open(out_path, 'wb') as f:
        f.write(glb)
    print(f'{out_path}: {len(glb)} bytes, {len(idx) // 3} triangles, {SIZE}px soft texture')


if __name__ == '__main__':
    main()
