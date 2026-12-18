"""Read the seven QTSC inputs for T02 and print the inventory as Markdown."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import geopandas as gpd
import pyogrio

PROJECT = Path(__file__).resolve().parents[1]
ROOT = Path("../..")
LAYERS = {
    "boundary": None,
    "buildings": "id",
    "roads": "seg_id",
    "trees": "id",
    "landscape": "id",
    "parking": "id",
}
DESTINATIONS = ROOT / "qtsc_gis_digitaltwin-main/public/traffic/building-destinations.json"


def checksum(source: Path) -> str:
    with (PROJECT / source).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def print_source(source: Path) -> None:
    print(f"\n- Nguồn `{source}`")
    print(f"- SHA-256 `{checksum(source)}`")


def check_ids(values: list[str | None], field: str) -> set[str]:
    counts = Counter(value for value in values if isinstance(value, str) and value.strip())
    missing = len(values) - counts.total()
    repeated = counts.total() - len(counts)
    print(f"- `{field}` có {len(counts)} giá trị riêng, {missing} thiếu, {repeated} dòng lặp thêm.")
    return set(counts)


def inspect_layer(name: str, key: str | None) -> set[str]:
    source = ROOT / "raw/parking.geojson" if name == "parking" else ROOT / f"clean/ready/{name}.gpkg"
    file = PROJECT / source
    if pyogrio.list_layers(file)[:, 0].tolist() != [name]:
        raise ValueError(f"Review changed layer list for {source}")
    info = pyogrio.read_info(file, layer=name)
    frame = gpd.read_file(file, layer=name, engine="pyogrio")
    geometry = frame.geometry.dropna()
    nonempty = geometry[~geometry.is_empty]
    fields = ", ".join(
        f"`{field}` ({dtype}, {frame[field].isna().sum()} null)"
        for field, dtype in zip(info["fields"], info["dtypes"], strict=True)
    )
    print(f"\n## {name}")
    print_source(source)
    print(f"- {len(frame)} đối tượng · {info['geometry_type']} · {info['crs']}")
    print(f"- Hình học thiếu {len(frame) - len(geometry)}, rỗng {geometry.is_empty.sum()}, "
          f"không hợp lệ trong số còn lại {(~nonempty.is_valid).sum()}, có Z {geometry.has_z.sum()}.")
    print(f"- Trường thuộc tính đọc qua GDAL/pyogrio — {fields or 'không có'}.")
    if name == "roads":
        check_ids(frame["id"].tolist(), "id")
    for field in ("src_h", "status"):
        if field in frame:
            print(f"- `{field}` — " + ", ".join(
                f"{value} ({count})" for value, count in frame[field].value_counts().items()
            ))
    if key is None:
        print(f"- Khóa nội bộ GeoPackage `{info['fid_column']}`. Cần quy ước ID ổn định khi nhập.")
        return set()
    return check_ids(frame[key].tolist(), key)


def main() -> None:
    print("# T02 — Kiểm kê nguồn QTSC")
    print("\nĐường dẫn tính từ geospatial-ai/. Tái lập bằng `uv run --locked python experiments/qtsc_inventory.py`.")
    ids = {name: inspect_layer(name, key) for name, key in LAYERS.items()}
    records = json.loads((PROJECT / DESTINATIONS).read_text(encoding="utf-8"))
    print("\n## Điểm đến tham chiếu từ bản main")
    print_source(DESTINATIONS)
    print(f"- {len(records)} bản ghi JSON, không có hình học và CRS riêng.")
    for field in sorted(set().union(*(row.keys() for row in records))):
        values = [row.get(field) for row in records]
        types = sorted({type(value).__name__ for value in values if value is not None})
        print(f"- `{field}` ({', '.join(types)}, {values.count(None)} null)")
    destinations = check_ids([row.get("id") for row in records], "id")
    buildings = ids["buildings"]
    print(f"- Ghép chính xác theo ID với buildings — {len(destinations & buildings)} khớp, "
          f"{len(destinations - buildings)} điểm đến thiếu footprint, "
          f"{len(buildings - destinations)} footprint ngoài danh sách.")
    if destinations - buildings:
        print("- ID thiếu footprint — " + ", ".join(sorted(destinations - buildings)))


if __name__ == "__main__":
    main()
