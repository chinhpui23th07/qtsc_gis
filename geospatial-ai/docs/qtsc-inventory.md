# T02 — Kiểm kê nguồn QTSC

Đường dẫn tính từ geospatial-ai/. Tái lập bằng `uv run --locked python experiments/qtsc_inventory.py`.

## boundary

- Nguồn `../../clean/ready/boundary.gpkg`
- SHA-256 `977d16550b9e612bf34801a34fac4af5e6b87fee4332c3408af71ddc14792f6e`
- 1 đối tượng · Polygon · EPSG:32648
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — không có.
- Khóa nội bộ GeoPackage `fid`. Cần quy ước ID ổn định khi nhập.

## buildings

- Nguồn `../../clean/ready/buildings.gpkg`
- SHA-256 `3843be8ffc9bbfa32b5c3a620f2f9190d19a0114b8ee6308b5b72c36dd141668`
- 209 đối tượng · Polygon · EPSG:32648
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — `id` (object, 0 null), `name` (object, 169 null), `floors` (int32, 0 null), `h_m` (float64, 0 null), `src_h` (object, 0 null), `group_id` (object, 184 null), `grp_name` (object, 184 null), `h_basis` (object, 167 null), `h_ref` (object, 192 null), `h_note` (object, 167 null).
- `src_h` — estimate (190), known (19)
- `id` có 209 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.

## roads

- Nguồn `../../clean/ready/roads.gpkg`
- SHA-256 `0fd4056e04ff87a65e38487b18c46d116074c66b949aeeedac1a9f9c45feb658`
- 121 đối tượng · LineString · EPSG:32648
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — `id` (object, 0 null), `seg_id` (object, 0 null), `highway` (object, 0 null), `name` (object, 79 null), `width` (float64, 0 null).
- `id` có 118 giá trị riêng, 0 thiếu, 3 dòng lặp thêm.
- `seg_id` có 121 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.

## trees

- Nguồn `../../clean/ready/trees.gpkg`
- SHA-256 `51c793e5010abc2df5c03257fad937770e7d196758babbf9bd380daa7a85b0fc`
- 697 đối tượng · Point · EPSG:32648
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — `id` (object, 0 null), `kind` (int32, 0 null), `h` (float64, 0 null), `rot` (float64, 0 null), `scale` (float64, 0 null).
- `id` có 697 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.

## landscape

- Nguồn `../../clean/ready/landscape.gpkg`
- SHA-256 `15f46340a98f2d6664963cca3e7830ead42d9b78ead17237bcae9d2052de7512`
- 166 đối tượng · MultiPolygon · EPSG:32648
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — `id` (object, 0 null), `type` (object, 0 null), `status` (object, 0 null), `source` (object, 0 null), `area_m2` (float64, 0 null).
- `status` — draft (161), current (5)
- `id` có 166 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.

## parking

- Nguồn `../../raw/parking.geojson`
- SHA-256 `78dca12f0108a789101a00a40a6dbe49d1d112885cf4c5412da1dfe1617d052d`
- 5 đối tượng · Polygon · EPSG:4326
- Hình học thiếu 0, rỗng 0, không hợp lệ trong số còn lại 0, có Z 0.
- Trường thuộc tính đọc qua GDAL/pyogrio — `id` (object, 0 null), `@id` (object, 0 null), `amenity` (object, 0 null).
- `id` có 5 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.

## Điểm đến tham chiếu từ bản main

- Nguồn `../../qtsc_gis_digitaltwin-main/public/traffic/building-destinations.json`
- SHA-256 `7989fb4c21fcfb6973c0de38d8495412d80431f160c96cc9d8e9dd390f265d26`
- 31 bản ghi JSON, không có hình học và CRS riêng.
- `id` (str, 0 null)
- `name` (str, 0 null)
- `id` có 31 giá trị riêng, 0 thiếu, 0 dòng lặp thêm.
- Ghép chính xác theo ID với buildings — 31 khớp, 0 điểm đến thiếu footprint, 178 footprint ngoài danh sách.
