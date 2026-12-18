# PERF03 · Chi phí CPU và bộ nhớ sau khi dừng mô phỏng

17/12/2026 · Kiểm thử ngoại tuyến trên bản `qtsc_gis_digitaltwin-feature-update`. [Số đo CPU](PERF03-cpu.csv) · [Bộ nhớ](PERF03-memory.csv) · [Tái lập và kết quả tải chậm](PERF03-replay.md) · [Tài nguyên](PERF01.md) · [Vòng lặp](PERF02.md)

**Kết luận.** Sau 50 chu kỳ có Stop và Destroy, bộ kiểm thử không giữ lại đối tượng nào trong 400 đối tượng được theo dõi. Khi chưa Stop, ngay cả sau khi dập lửa, hai hiệu ứng vẫn yêu cầu vẽ 1.200 lần trong 600 nhịp. Khi dữ liệu đến trễ, còn bốn tình huống cần xử lý, trong đó một lỗi làm sai độ cao hiển thị. Chưa có bằng chứng về rò rỉ bộ nhớ GPU. Không sửa mã sản phẩm, dữ liệu hoặc mô hình.

## Tổng hợp ưu tiên PERF01–03

Xếp theo ảnh hưởng đến demo và mức độ đã kiểm chứng. Mỗi hàng là một nhóm công việc. Các kết quả lặp lại ở nhiều đợt chỉ tính một lần.

| Ưu tiên | Vấn đề và bằng chứng | Tiêu chí kiểm tra sau khi sửa hoặc tối ưu |
|---|---|---|
| Cao | PERF02-01 và PERF02-03. Ẩn người vẫn gọi kiểm tra che khuất và vẽ định kỳ. Ẩn sớm có thể khiến cả chín mẫu không nạp nhưng vẫn báo thành công. | Khi ẩn vẫn bảo toàn thời gian di chuyển, dừng yêu cầu hiển thị định kỳ. Khi hiện lại, nạp đúng các mẫu còn thiếu và báo đúng số lượng. |
| Cao | PERF02-02. Hai hiệu ứng vẫn cập nhật sau khi kết thúc. Đã kiểm tra lại với các kênh animation thật trong PERF03. | Sau khung cuối, ngừng cập nhật định kỳ. Giữ kết quả sự cố, vị trí xe và camera. |
| Cao | PERF03-01. Độ cao từ phiên cũ làm sai vị trí lửa khi chỉnh kích thước. | Cả hai thứ tự trả kết quả đều dùng độ cao của phiên mới. |
| Trung bình | PERF03-02. Yêu cầu hitTest chưa trả kết quả có thể tích lại khi liên tục đổi lớp. | Giới hạn tổng số tác vụ đang chờ qua các lần chuyển lớp. Luôn bỏ kết quả cũ. |
| Trung bình | PERF03-03 và PERF03-04. Dữ liệu tuyến về muộn sau khi dừng hoặc hủy. | Không khôi phục tuyến vào dịch vụ đã dừng, không mở thêm lượt tải sau khi hủy. |
| Đo trước khi đổi mô hình | PERF01. Chín người có 251.981 tam giác, xe cứu hỏa có 290.910. Hai tệp người đi bộ trùng từng byte. | So sánh cùng camera khi tắt/bật từng lớp. Thử dùng chung mẫu trùng trước, giữ trạng thái nhân vật riêng. Kiểm tra hình ảnh trước khi thay LOD. |
| Theo dõi | PERF03. Tăng từ 10 lên 30 xe làm số lần so sánh hướng tăng khoảng 8 lần. | Đo trên máy demo trước khi thay thuật toán. Giữ nguyên quy tắc nhường đường. |

Nếu giật ngay khi mở bản đồ, ưu tiên người đi bộ và xe tự chạy. Nếu giật sau kịch bản cháy, dùng **Stop & Restore Map** trước khi chuyển phần demo. Khi cảnh nền vẫn giật lúc đã dừng mô phỏng, cần đo WebScene và lớp công trình riêng. PERF01 chưa đo được các tòa nhà trên Portal.

## Bốn phát hiện mới

### PERF03-01 · Độ cao của phiên trước có thể ghi đè phiên đang chạy

Trong [start](../src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts#L165), kết quả chờ địa hình được gán vào `this.terrainZ` trước bước kiểm tra mã phiên. [updatePlacement](../src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts#L113) dùng lại biến này khi chỉ đổi kích thước, không đổi kinh vĩ độ.

1. Bắt đầu A, giữ phản hồi địa hình ở mức 35 m. Dừng A và bắt đầu B ở điểm khác.
2. Trả địa hình B là 5 m. Đặt mái cao 5 m và độ lệch 1 m. Cho A trả kết quả muộn rồi chỉ thay chiều rộng của B.
3. Đầu vào độ cao gửi đến renderer là 41 m thay vì 11 m trong 3/3 lượt. Khi A trả trước B, cả 3/3 lượt đều nhận 11 m.

Các độ cao là dữ liệu tổng hợp. Chênh 30 m thuộc ca thử. Phản hồi cũ làm sai biến dùng chung, chỉ thấy lệch trong phép thử khi cập nhật vị trí hiển thị lần tiếp theo. Đề xuất giữ kết quả trong biến cục bộ và chỉ gán sau khi xác nhận mã phiên. Đối chứng riêng, mô hình lửa đến trễ sau Stop giải phóng đủ ba tài nguyên và không khởi động lại lịch vẽ.

### PERF03-02 · Đổi lớp làm bộ đếm mất dấu yêu cầu đang chờ

[render](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L505) xóa danh sách chờ khi tập lớp che khuất đổi. [Kiểm tra che khuất](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L307) dùng kích thước danh sách này để giới hạn ba tác vụ. Không có lệnh hủy những tác vụ đã gửi tại đây.

Giữ tất cả phản hồi trong ba giây giả lập. Một giây đầu để yên một lớp công trình, có ba lần gọi. Trong hai giây tiếp theo, tắt và bật lớp 10 lần. Tổng cộng 33 lần gọi chưa được trả kết quả trong khi danh sách hiện tại chỉ có ba. Sau Destroy và trả toàn bộ kết quả, số yêu cầu vẽ mới và mục còn chờ đều bằng 0. Đây là thử nghiệm áp lực với phản hồi bị giữ cố ý. Chưa xác nhận SDK thực thi đồng thời từng yêu cầu hoặc có rò rỉ kéo dài. Nên tách giới hạn tác vụ chưa xong khỏi việc loại kết quả hết hiệu lực.

### PERF03-03 · Dữ liệu tuyến quay lại sau khi Stop xe

Gọi [start](../src/app/features/traffic/services/traffic-simulation.service.ts#L128), giữ `loadRoute`, gọi [stop](../src/app/features/traffic/services/traffic-simulation.service.ts#L191) rồi trả dữ liệu. Mảng tuyến giảm về 0 trước khi lại có 7 tuyến mặc dù trạng thái là stopped. Không có xe hay callback mới. Đề xuất kiểm tra mã phiên và cờ hủy ngay sau khi chờ dữ liệu, trước khi dựng và gán tuyến. Mảng có thể bị thay thế ở lượt sau, chưa thấy tích lũy vô hạn.

### PERF03-04 · Vẫn đọc tuyến người đi bộ sau khi dịch vụ bị hủy

Giữ phản hồi của tuyến đầu, gọi Destroy và giải phóng phản hồi. [Vòng đọc](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts#L293) đọc tiếp tám tệp. Khi đối tượng bản đồ giả vẫn còn địa hình, [khởi tạo](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts#L96) còn gửi 32 truy vấn độ cao trước khi kiểm tra cờ hủy. Không tạo nhân vật hoặc lịch mới. Nếu SceneView đã bị gỡ, truy vấn độ cao có thể được bỏ qua. Đề xuất kiểm tra hủy giữa các tệp và trước khi lấy độ cao, dừng cả công việc đang chờ nếu có thể.

## Số đo CPU

Node 22.23.3, TypeScript 5.9.3, Three.js r187, ba tiến trình nối tiếp. Mỗi nhóm đo 600 nhịp cách nhau 1/60 giây trên đồng hồ giả lập, tương ứng 10 giây mô phỏng. Làm nóng một vòng, sau đó năm lượt mỗi nhóm, đảo thứ tự xen kẽ. Không tính nạp dữ liệu ban đầu trong khoảng đo. Số dưới đây tính cho **toàn bộ 600 nhịp**.

| Tình huống | CPU trung vị (ms) | CPU thấp–cao (ms) | Thời gian thực trung vị (ms) |
|---|---:|---:|---:|
| Lịch trống | 0,222 | 0,193–0,230 | 0,218 |
| 10 xe | 4,710 | 4,089–15,762 | 4,134 |
| 30 xe | 23,618 | 20,915–59,103 | 23,826 |
| 9 người hiện | 4,708 | 3,094–5,524 | 3,065 |
| 9 người ẩn | 4,237 | 3,987–10,225 | 3,071 |
| Một đám cháy | 41,035 | 38,842–47,884 | 38,566 |
| Hai đám cháy | 83,457 | 73,849–128,464 | 82,300 |
| Hai đám đã tắt, chưa Stop | 16,237 | 11,253–45,722 | 14,876 |
| Sau Stop hai đám | 0,214 | 0,183–2,246 | 0,202 |

- [Giao thông](../src/app/features/traffic/services/traffic-simulation.service.ts#L355) dùng bảy tuyến cục bộ, tốc độ mặc định. 8.200 và 65.800 lần so sánh góc lần lượt cho 10 và 30 xe. Đó chưa phải số va chạm hay số phép đo khoảng cách.
- Người đi bộ dùng chín tuyến thật. Cả hiện và ẩn đều có 300 yêu cầu vẽ, 180 hitTest với phản hồi giả lập tức thời. Chênh lệch CPU hai nhóm nhỏ so với biến động. Không đo xương, dựng hình hay chi phí hitTest của ArcGIS.
- Lửa dùng AnimationMixer của Three.js và cả bốn clip đọc từ GLB của PERF01, gồm 1.071 kênh trên các node biến đổi. Chỉ chạy clip đúng giai đoạn. Bỏ qua vẽ, hiển thị vật liệu và giải mã texture. Hai đám đã tắt vẫn có ba callback chờ gồm hai vòng lửa và một vòng nút thông tin. Sau Stop cả ba về 0.

CPU là tổng thời gian user và system của tiến trình, có thể gồm công việc V8 ở luồng nền. Đồng hồ giả chạy nhanh hơn thời gian thật. Không quy ra FPS, phần trăm CPU của trình duyệt hoặc mức tiết kiệm GPU. SDK có thể gộp các yêu cầu vẽ.

## Kiểm tra bộ nhớ

Sau sáu chu kỳ làm nóng, đo 50 chu kỳ tạo dịch vụ mới, chạy 10 hoặc 30 xe, chín người và một hiệu ứng cháy, tạm dừng, ẩn, hiện, tiếp tục, Stop và Destroy. Một nửa số lượt Stop giữa clip dập lửa. Sau mỗi mười chu kỳ, yêu cầu V8 thu gom ba lần ở các lượt sự kiện khác nhau và kiểm tra WeakRef.

| Chỉ số | Ban đầu | Sau 50 chu kỳ |
|---|---:|---:|
| Heap đang dùng | 32,97 MiB | 31,38 MiB |
| RAM thường trú của tiến trình | 159,91 MiB | 162,38 MiB |
| ArrayBuffer | 6,34 MiB | 6,34 MiB |
| Callback và lớp bản đồ giả còn giữ | 0 | 0 |

Mỗi chu kỳ theo dõi tám đối tượng gồm hai lớp, một xe, một người, lớp hiển thị người, mô hình lửa, renderer và mixer. Sau thu gom, 0/400 đối tượng còn truy cập được. Đã nhận 150/150 sự kiện dispose trên geometry, vật liệu và texture thử nghiệm của Three.js. RSS cao hơn ban đầu khoảng 2,47 MiB, không tăng đều. Kết quả chỉ áp dụng cho bộ thử, chưa xác minh VRAM, DOM thật, WebGL context, bộ đệm SDK hay RAM ứng dụng chạy dài hạn.

**Bàn giao.** Đã hoàn thành phần ngoại tuyến PERF03. Tiếp theo nên xử lý PERF02-01 và PERF02-03 cùng nhau vì liên quan cùng vòng đời người đi bộ, sau đó đo lại với cùng bộ kiểm tra. Không tự chuyển sang sửa code hoặc thay tài nguyên.
