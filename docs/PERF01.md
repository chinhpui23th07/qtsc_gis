# PERF01 · Kiểm kê tài nguyên 3D cục bộ của QTSC

17/12/2026 · Bản `qtsc_gis_digitaltwin-feature-update` · Đã kiểm kê 21/21 GLB trong `public/`.

[Bảng mô hình](PERF01-assets.csv) · [Ảnh nhúng và kích thước](PERF01-images.csv) · [Lệnh tái lập và kiểm tra chéo](PERF01-replay.md)

**Kết luận cho buổi demo.** Khi bật người đi bộ, chín nhân vật có tổng cộng 251.981 tam giác theo mô hình gốc. Khi xe cứu hỏa xuất hiện, riêng xe có 290.910 tam giác. Hiệu ứng khói lửa có ít tam giác hơn nhiều nhưng dùng đi dùng lại các bề mặt trong suốt. Nếu giật ngay cả khi chưa chạy các mô phỏng, cần đo cảnh nền và lớp công trình riêng trước khi quyết định giảm chi tiết các GLB này.

## Phạm vi và giới hạn

[Angular](../angular.json) lấy tài nguyên tĩnh từ `public/`. Tìm trong bản làm việc này thấy 21 GLB, không thấy tệp dự án Blender, gói SLPK hay mô hình tòa nhà riêng để đo. [ArcGIS](../src/app/core/arcgis/services/arcgis-map.service.ts) tải WebScene theo mục trên Portal. Không kết nối được Blender MCP. Chưa kiểm kê được hình học, vật liệu, texture hay các mức chi tiết của công trình trên Portal. Không dùng số lượng công trình GIS để suy ra số mô hình đang vẽ.

Chỉ đọc tệp và cấu hình cục bộ, không mở ứng dụng, Blender, SceneView hoặc Portal. Chưa đo FPS, VRAM, số lệnh vẽ thực tế, thời gian tạo khung hình hoặc chi phí tương tác. Không thay đổi mô hình, mã sản phẩm hoặc cấu hình.

## Tài nguyên trong bản làm việc

| Phạm vi | Tệp | MiB trên đĩa | Tam giác theo mesh | Tam giác theo cảnh GLB | Vật liệu | Ảnh nhúng |
|---|---:|---:|---:|---:|---:|---:|
| Có đường dẫn modelPath | 17 | 27,37 | 430.434 | 432.786 | 137 | 37 |
| Không thấy modelPath | 4 | 4,27 | 9.768 | 9.768 | 19 | 9 |
| Toàn bộ | 21 | 31,64 | 440.202 | 442.554 | 156 | 46 |

Mỗi hàng cộng theo đường dẫn, tính mỗi tệp một lần. Cột theo mesh đếm mỗi phần hình học được định nghĩa. Cột theo cảnh nhân số tam giác của từng mesh với số node sử dụng mesh đó trong cảnh mặc định. Tổng này chưa nhân theo số nhân vật của ứng dụng và chưa trừ những phần bị khuất, ẩn hoặc co nhỏ khi chạy animation.

Bốn tệp chưa thấy đường dẫn cấu hình gồm `effects/Fire_Smoke1.glb`, `effects/fire.glb`, `vehicles/car.glb` và `vehicles/family-suv.glb`, tính từ `public/models/`. Chúng chiếm dung lượng lưu trữ. Chưa có bằng chứng ứng dụng tải bốn tệp này khi chạy, nên xóa chúng chưa chắc giúp tăng FPS.

## Mô phỏng nào đáng kiểm tra trước

| Khi bật tính năng | Số đối tượng giả định | Tam giác theo cảnh | Phần hình học (primitive) |
|---|---:|---:|---:|
| [Giao thông mặc định](../src/app/features/traffic/config/traffic-vehicle.config.ts) | 10 xe, một vòng mẫu | 25.508 | 81 |
| Giao thông tối đa khi tạo mới | 30 xe, ba vòng mẫu | 76.524 | 243 |
| [Đi bộ](../src/app/features/pedestrians/config/pedestrian-simulation.config.ts) | 9 tuyến hợp lệ, mỗi tuyến một người | 251.981 | 9 |
| [Ngập](../src/app/features/scenarios/flood/config/flood-scenario.config.ts) | 3 vị trí, mỗi vị trí một mô hình nước | 2.112 | 3 |
| [Khói lửa](../src/app/features/scenarios/flood/config/building-fire.config.ts) | 1 hiệu ứng | 3.672 | 516 |
| [Cứu hỏa](../src/app/features/scenarios/fire-truck/config/fire-truck-scenario.config.ts) | 1 xe | 290.910 | 196 |

Đây là từng trường hợp độc lập khi nạp đủ mô hình. [Dịch vụ đi bộ](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts) gán lần lượt bốn mẫu cho từng đường hợp lệ. [Dịch vụ giao thông](../src/app/features/traffic/services/traffic-simulation.service.ts) chọn mẫu theo mã xe chia dư cho mười. Một primitive là một phần hình học trong glTF. Số lệnh vẽ còn phụ thuộc vào việc gộp, ẩn, vật liệu và các lượt render.

### Xe cứu hỏa

Tệp `fire-truck.glb` nặng 13,08 MiB, có 41 mesh và 43 vật liệu. Bốn bánh xe cộng lại 101.632 tam giác. Cụm vòi `Fire_Hoses` có 43.428 tam giác. Hai nhóm này chiếm **49,9%** hình học xe. Ảnh nhúng lớn nhất chỉ có cạnh 512 px. Nếu giật khi xe đến, nên kiểm tra các bánh và vòi ở góc nhìn xa trước khi giảm texture. Giữ chi tiết gốc cho góc cận cảnh.

### Người đi bộ

Mỗi mẫu có 27.997–27.999 tam giác, một bộ xương với 55 khớp và bốn clip. Cấu hình chỉ tham chiếu tệp LOD0. [Mã hiển thị](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts) đã giảm tần suất cập nhật animation theo khoảng cách. Chưa thấy thay mesh nhẹ hơn cho nhân vật ở xa.

`hiker-v1-lod0.glb` và `lod0.glb` giống hệt nhau theo SHA-256 và so sánh từng byte. [Bộ nhớ đệm](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts) dùng đường dẫn làm khóa, nên hai tên có thể tạo hai mẫu riêng. Dùng chung nguồn có thể tránh nạp và giải mã lặp tệp 1.600.832 byte. Vẫn phải giữ từng nhân vật và trạng thái animation riêng. Việc dùng chung tệp không tự giảm số tam giác của chín người.

### Khói lửa

`Fire_Smoke.glb` có 124 mesh, 516 node gắn mesh, tám vật liệu đều pha trong suốt và vẽ hai mặt. Cả bốn clip chứa tổng cộng 1.071 kênh animation. [Mã mô phỏng](../src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts) điều khiển clip theo giai đoạn. Không giả định mọi kênh chạy cùng lúc. Khi khói chiếm nhiều diện tích màn hình, cần kiểm tra chi phí tô lặp các điểm ảnh và xử lý animation, ngay cả khi tổng tam giác nhỏ.

## Texture và bộ nhớ

Trong 17 tệp cấu hình có 118 mục texture tham chiếu 37 ảnh nhúng. Có **34 nội dung ảnh khác nhau** theo SHA-256. Nếu quy đổi mỗi ảnh trong từng tệp một lần sang RGBA8 ở độ phân giải gốc, tổng là 147,96 MiB. Trong đó người đi bộ 84 MiB, giao thông 31 MiB, khói lửa 28 MiB và xe cứu hỏa 4,96 MiB. Đây là quy đổi để so sánh, chưa gồm mipmap. Bộ nhớ thực phụ thuộc kiểu nén, cách chia sẻ và số ảnh được nạp.

- 12 ảnh KTX2 của người đi bộ có sẵn các mức mipmap. Từng mẫu có ba ảnh vuông cạnh 512, 1.024 và 2.048 px. Mô hình đã dùng Meshopt và Basis Universal.
- Ảnh lớn nhất là PNG 3.072 × 2.048 của hiệu ứng cháy, tương đương 24 MiB RGBA8 ở mức gốc. Ảnh thứ hai là 1.024 × 1.024.
- Mười mẫu giao thông có mười ảnh JPEG nhưng 81 mục texture và 81 vật liệu. Khi kiểm tra khả năng gộp vật liệu cần giữ đúng màu, vùng UV và cách trình hiển thị dùng từng ảnh.

## Kết quả và bước tiếp theo

Đã kiểm tra đủ đường dẫn cấu hình, số ảnh, kích thước, mã băm, số lần dùng mesh và số tam giác theo hai cách đếm. [Bảng chi tiết](PERF01-assets.csv) là mốc đối chiếu khi tối ưu sau này. Không có căn cứ kết luận xe, người đi bộ hay lớp công trình là nguyên nhân duy nhất gây giật.

Bước kế tiếp trong kế hoạch là PERF02, đọc vòng lặp cập nhật, thời điểm tạo và hủy renderer, điều kiện yêu cầu vẽ lại. Khi được phép đo trực tiếp về sau, giữ cùng góc nhìn và độ phân giải, so cảnh nền với lớp Blender tắt/bật trước rồi thêm từng mô phỏng. Cần dừng hẳn mô phỏng trước mỗi lượt vì đóng bảng điều khiển có thể để mô phỏng tiếp tục chạy theo [kiến trúc hiện tại](../ARCHITECTURE.md).
