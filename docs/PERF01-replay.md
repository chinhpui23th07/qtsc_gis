# PERF01 · Kiểm tra lại bảng tài nguyên

Chạy từ gốc `qtsc_gis_digitaltwin-feature-update` bằng Python 3.12.3 hoặc tương thích, chỉ dùng thư viện chuẩn. Khối lệnh duyệt từng GLB trong `public/`, đối chiếu với [bảng mô hình](PERF01-assets.csv) và [bảng ảnh](PERF01-images.csv) theo từng byte. Nếu thiếu bảng thì in CSV ra terminal. Không tải dữ liệu Portal, giải nén ảnh, chạy Blender hoặc ghi tệp.

- `path` tính từ `public/`. `config` theo trường `modelPath` trong các tệp `*.config.ts`. Mục trống chỉ cho biết không tìm thấy đường dẫn theo cách này.
- `mesh_defs` đếm mesh lưu trong tệp. `mesh_nodes` đếm node trong cảnh mặc định có gắn mesh. `position_entries` cộng số phần tử POSITION của từng primitive, có thể lặp khi dùng chung accessor. `mesh_triangles` và `scene_triangles` tính theo định nghĩa và số lần dùng trong cảnh. Quy ước tương tự cho primitive.
- `material_defs` đếm vật liệu khai báo. `scene_materials` đếm chỉ số vật liệu khác nhau được primitive trong cảnh tham chiếu. `joints` là tổng theo từng skin. Số clip lưu trong GLB không cho biết số clip đang chạy.
- `textures` đếm mục texture, `images` đếm ảnh nhúng. `texture_refs` đếm số mục texture trỏ đến một ảnh. `stored_levels` lấy từ KTX2, đặt bằng một với PNG và JPEG. `rgba8_base_bytes` là chiều rộng × chiều cao × 4. SHA-256 ở bảng mô hình băm cả tệp, ở bảng ảnh chỉ băm byte ảnh nhúng.
- Mã kiểm tra giả định cấu trúc của đợt này gồm GLB 2.0 một cảnh, tam giác dạng danh sách, ảnh nhúng PNG/JPEG/KTX2, không có EXT_mesh_gpu_instancing. Nếu cấu trúc hoặc dữ liệu đổi, cần xem lại các giả định trước khi so sánh. Không kiểm tra lỗi hình ảnh hay dữ liệu đỉnh nén.

```bash
python3 -B - <<'PY'
import csv, hashlib, io, json, re, struct, sys
from collections import Counter
from pathlib import Path

root = Path("public")
source = Path("src/app/features")
refs = {}
for cfg in sorted(source.rglob("*.config.ts")):
    for name in re.findall(r"""modelPath:\s*['"](models/[^'"]+\.glb)['"]""", cfg.read_text()):
        refs[name] = cfg.stem
assert refs and all((root / key).is_file() for key in refs)

def image_size(data, mime):
    if mime == "image/ktx2":
        assert data[:12] == b"\xabKTX 20\xbb\r\n\x1a\n"
        w,h = struct.unpack_from("<II",data,20)
        return w,h,struct.unpack_from("<I",data,40)[0]
    if mime == "image/png":
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
        return *struct.unpack_from(">II",data,16),1
    assert mime == "image/jpeg" and data[:2] == b"\xff\xd8"
    k = 2
    while k < len(data):
        assert data[k] == 255
        while data[k] == 255:
            k += 1
        code = data[k]
        k += 1
        if code in (192,193,194):
            h,w = struct.unpack_from(">HH",data,k+3)
            return w,h,1
        length = int.from_bytes(data[k:k+2],"big")
        assert length >= 2 and code != 218
        k += length
    raise ValueError("Missing JPEG size")

def digest(b):
    return hashlib.sha256(b).hexdigest()

assets, images = [], []
def measure(file):
    path = file.relative_to(root).as_posix()
    raw = file.read_bytes()
    magic, version, size, n, tag = struct.unpack_from("<4sIII4s",raw)
    assert (magic,version,size,tag) == (b"glTF",2,len(raw),b"JSON")
    g = json.loads(raw[20:20+n])
    length,tag = struct.unpack_from("<I4s",raw,20+n)
    buf = memoryview(raw)[28+n:]
    assert tag == b"BIN\x00" and length == len(buf)
    assert len(g["scenes"]) == 1 and g.get("scene",0) == 0
    assert not any("uri" in b for b in g["buffers"])
    assert "EXT_mesh_gpu_instancing" not in g.get("extensionsUsed",[])
    stack = list(g["scenes"][0]["nodes"])
    seen, uses = set(), Counter()
    while stack:
        k = stack.pop()
        assert k not in seen
        seen.add(k)
        node = g["nodes"][k]
        stack.extend(node.get("children",[]))
        if "mesh" in node:
            uses[node["mesh"]] += 1
    assert all(0 <= k < len(g["meshes"]) for k in uses)
    tri = scene = parts = scene_parts = verts = 0
    mats = set()
    for i, mesh in enumerate(g["meshes"]):
        for p in mesh["primitives"]:
            assert p.get("mode",4) == 4
            pos = p["attributes"]["POSITION"]
            count = g["accessors"][p.get("indices",pos)]["count"]
            assert count % 3 == 0
            verts += g["accessors"][pos]["count"]
            tri += count//3
            scene += count//3 * uses[i]
            parts += 1
            scene_parts += uses[i]
            if uses[i] and "material" in p:
                mats.add(p["material"])
    materials = g.get("materials",[])
    assert all(i < len(materials) for i in mats)
    tx = Counter()
    for t in g.get("textures",[]):
        tx[t["source"] if "source" in t else t["extensions"]["KHR_texture_basisu"]["source"]] += 1
    total = rgba = largest = 0
    for i,img in enumerate(g.get("images",[])):
        v = g["bufferViews"][img["bufferView"]]
        assert v["buffer"] == 0 and "uri" not in img
        offset = v.get("byteOffset",0)
        body = buf[offset:offset+v["byteLength"]]
        assert len(body) == v["byteLength"]
        w,h,levels = image_size(body,img["mimeType"])
        assert min(w,h) > 0
        largest = max(w,h,largest)
        total += len(body)
        rgba += 4*w*h
        images.append(dict(path=path,image=i,mime=img["mimeType"],width=w,height=h,
            stored_levels=levels,texture_refs=tx[i],encoded_bytes=len(body),
            rgba8_base_bytes=4*w*h,sha256=digest(body)))
    assert all(i < len(g.get("images",[])) for i in tx)
    assets.append(dict(path=path,config=refs.get(path,""),file_bytes=size,
        mesh_defs=len(g["meshes"]),mesh_nodes=sum(uses.values()),position_entries=verts,
        mesh_triangles=tri,scene_triangles=scene,mesh_primitives=parts,scene_primitives=scene_parts,
        material_defs=len(materials),scene_materials=len(mats),
        blend_materials=sum(m.get("alphaMode")=="BLEND" for m in materials),
        double_sided_materials=sum(bool(m.get("doubleSided")) for m in materials),
        skins=len(g.get("skins",[])),joints=sum(len(s["joints"]) for s in g.get("skins",[])),
        animations=len(g.get("animations",[])),textures=sum(tx.values()),images=len(g.get("images",[])),
        max_edge_px=largest,encoded_images_bytes=total,rgba8_base_bytes=rgba,
        extensions="|".join(g.get("extensionsUsed",[])),sha256=digest(raw)))

for file in sorted(root.rglob("*.glb")):
    measure(file)
assert set(refs) == {x["path"] for x in assets if x["config"]}
import math
def total(rows, key):
    return sum(x[key] for x in rows)

index = {x["path"]:x for x in assets}
configured = [x for x in assets if x["config"]]
for group in (assets, configured):
    print("files, bytes, triangles, scene triangles, scene primitives, materials, images:",
          len(group),*[total(group,k) for k in ("file_bytes","mesh_triangles","scene_triangles",
              "scene_primitives","material_defs","images")])
for p,a in index.items():
    items = [x for x in images if x["path"] == p]
    assert len(items) == a["images"] and total(items,"texture_refs") == a["textures"]
    assert total(items,"encoded_bytes") == a["encoded_images_bytes"]
    assert total(items,"rgba8_base_bytes") == a["rgba8_base_bytes"]
    with (root/p).open("rb") as f:
        assert a["sha256"] == hashlib.file_digest(f,"sha256").hexdigest()
    assert not a["config"] or a["config"] == refs[p]
print("Identical GLBs:",[k for k,n in Counter(a["sha256"] for a in assets).items() if n>1])
ped = (source/"pedestrians/config/pedestrian-simulation.config.ts").read_text()
paths = re.findall(r"'(pedestrians/routes/[^']+\.geojson)'",ped)
people = re.findall(r"modelPath:\s*'(models/[^']+\.glb)'",ped)
for path in paths:
    f = json.loads((root/path).read_text())["features"]
    assert len(f)==1 and f[0]["geometry"]["type"]=="LineString"
    pts = f[0]["geometry"]["coordinates"]
    assert len(pts)>=2 and all(-180<=pt[0]<=180 and -90<=pt[1]<=90 for pt in pts)
    x,y = pts[0][:2]
    assert any(math.hypot((pt[0]-x)*math.cos(math.radians(y)),pt[1]-y)*110000>1 for pt in pts[1:])
walkers = [index[people[k%len(people)]] for k in range(len(paths))]
print("Walkers:",len(walkers),total(walkers,"scene_triangles"))
traffic = [x for x in configured if x["config"]=="traffic-vehicle.config"]
print("Traffic, one cycle:",len(traffic),total(traffic,"scene_triangles"),total(traffic,"scene_primitives"))
for p in index:
    with (root/p).open("rb") as stream:
        stream.seek(12)
        n = int.from_bytes(stream.read(4),"little")
        stream.seek(20)
        g = json.loads(stream.read(n))
    parts = Counter()
    for node in g["nodes"]:
        if "mesh" in node:
            mi = node["mesh"]
            for prim in g["meshes"][mi]["primitives"]:
                acc = prim["indices"] if "indices" in prim else prim["attributes"]["POSITION"]
                parts[mi] += g["accessors"][acc]["count"] // 3
    assert sum(parts.values())==index[p]["scene_triangles"]
    if p.endswith("fire-truck.glb"):
        print("Truck:",[(i,g["meshes"][i].get("name",""),n) for i,n in parts.most_common(9)])
    if p.endswith("Fire_Smoke.glb"):
        print("Channels:",[(a["name"],len(a["channels"])) for a in g["animations"]])

for key, rows in [("assets",assets),("images",images)]:
    out = io.StringIO()
    writer = csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    csv_file = Path("docs")/f"PERF01-{key}.csv"
    result = out.getvalue().encode()
    print(key,len(rows),digest(result))
    if csv_file.exists():
        assert result == csv_file.read_bytes(), f"Mismatch: {csv_file}"
    else:
        print(out.getvalue())
PY
```
