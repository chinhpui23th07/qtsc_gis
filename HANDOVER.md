# Bàn giao QTSC Digital Twin

## Chạy web (máy có GPU / bật hardware acceleration)
1. Cài Node.js (bản Angular 21 hỗ trợ, khuyến nghị 20.19+ hoặc 22) và Python 3.
2. `npm ci`
3. `npm start -- --host localhost --port 4200` rồi mở http://localhost:4200 và đăng nhập ArcGIS.
4. Giao thông SUMO: thư mục `simulation/.runtime` đã có sẵn (build cho **Linux x86_64, Python 3.x của máy gốc**).
   Nếu máy khác (Windows/macOS/Python khác) thì chạy lại:
   `python3 -m pip install --target simulation/.runtime libsumo==1.28.0`
   Dùng Python khác thì đặt biến môi trường `QTSC_PYTHON`.

## Cấu hình ArcGIS
`src/app/core/arcgis/config/arcgis.config.ts` (portalUrl, webSceneId, clientId).
Nếu đổi tài khoản/domain, phải đăng ký Redirect URI mới trong ArcGIS OAuth.

## Xe 3D
- Mặc định là xe nhẹ (`public/models/vehicles/traffic-compact.glb`).
- Bộ 10 xe Blender chi tiết: bật **Quick tools → Traffic Simulation → Use detailed vehicles**.
  Bộ này nặng, cần GPU thật. Chạy bằng CPU/software render sẽ lag hoặc crash tab.
- Dựng lại model: `blender --background --python tools/blender-vehicles/build_vehicles.py -- <out_dir>`, rồi chép GLB vào `public/models/vehicles/qtsc/`.

## Thư mục
- `src/` mã Angular; `public/` GLB, GeoJSON, dữ liệu cháy; `simulation/` SUMO.
- `tools/` script tạo dữ liệu (Blender xe, FDS cháy). Chỉ cần khi tạo lại dữ liệu.
  Dữ liệu FDS gốc (710 MB) không đi kèm; kết quả web đã nằm sẵn trong `public/fire-sim/qtsc1-f03.json`.
  Script FDS cần geopandas/shapely/pyproj và đường dẫn dữ liệu gốc của máy cũ.
- Không đi kèm: `node_modules`, `dist`, `.angular` (tự sinh bằng `npm ci` / build).

Kiểm tra: `npm run typecheck`, `npm run build` (đã chạy pass ở máy gốc).
