# PERF02 · Vòng lặp và tài nguyên hiển thị QTSC

17/12/2026 · Đã phân tích ngoại tuyến trong `qtsc_gis_digitaltwin-feature-update`. Ba phát hiện còn mở. [Kiểm kê tài nguyên](PERF01.md) · [Cách tái hiện, kết quả và giới hạn](PERF02-replay.md)

**Khuyến nghị cho buổi demo.** Nếu vừa trình diễn cháy, bấm **Stop & Restore Map** trước khi chuyển sang công cụ khác. Với xe, dùng **Pause** để tạm dừng chuyển động hoặc **Stop** để bỏ xe. Đóng bảng điều khiển không tự dừng mô phỏng. Nếu cần ẩn người đi bộ, nên chờ họ xuất hiện trước. Nút Hide hiện vẫn để một phần xử lý chạy.

## Ba phát hiện

### PERF02-01 · Lớp người đi bộ ẩn vẫn yêu cầu vẽ và kiểm tra che khuất

**Ưu tiên cao cho cảnh thông thường.** [Bản đồ](../src/app/features/map/map-view.component.ts#L309) tự khởi động cả giao thông và người đi bộ khi có dữ liệu. [Nút ẩn](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts#L69) chủ ý giữ người tiếp tục di chuyển. Tuy nhiên, [đường cập nhật](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts#L351) vẫn gọi [render](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L505), duyệt lớp công trình, chạy kiểm tra che khuất và gọi `requestRender()`. [Điều kiện bỏ qua vẽ](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L559) nằm ở bước sau đó.

Trong 60 nhịp giả lập cách nhau 1/60 giây, chín người trong vùng nhìn với một lớp công trình vẫn tạo 30 yêu cầu vẽ và 18 lượt `hitTest` khi ẩn. Tắt lớp công trình đưa số lượt kiểm tra về 0, yêu cầu vẽ vẫn là 30. Khi tab trình duyệt chuyển sang ẩn, hai mô phỏng bỏ qua bước cập nhật. Đây là ba trạng thái khác nhau.

**Đề xuất kiểm tra khi sửa.** Giữ đồng hồ di chuyển. Khi ẩn, bỏ qua chuẩn bị hiển thị, kiểm tra che khuất và yêu cầu vẽ định kỳ. Hủy hiệu lực các phản hồi cũ. Khi hiện lại, tính đúng vị trí theo thời gian đã trôi qua và kiểm tra che khuất mới. Kỳ vọng không có yêu cầu vẽ định kỳ hay hitTest trong lúc ẩn sau khi đã xử lý chuyển trạng thái.

### PERF02-02 · Sau khi dập lửa, hoạt ảnh và yêu cầu vẽ vẫn chạy

**Ưu tiên cao nếu chuyển sang phần demo khác sau kịch bản cháy.** [Luồng dập lửa](../src/app/features/scenarios/flood/services/flood-scenario.service.ts#L665) đặt `fireActive=false` và `phase=completed`. [Hàm kết thúc clip](../src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts#L335) hoàn tất lời hứa và dừng khói. [Vòng lặp hiệu ứng](../src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts#L290) vẫn cập nhật mixer, cường độ và yêu cầu vẽ. Điểm cháy chính còn cập nhật vị trí nút Details.

| Một giây giả lập sau khi hoàn tất | Yêu cầu vẽ | Cập nhật mixer | Chiếu vị trí nút | Callback còn chờ |
|---|---:|---:|---:|---:|
| Một điểm cháy | 60 | 60 | 60 | 2 |
| Hai điểm cháy | 120 | 120 | 60 | 3 |
| Sau Stop & Restore Map | 0 | 0 | 0 | 0 |

Bảng chỉ đếm các vòng lặp liên quan đến lửa. Xe cứu hỏa [dừng cập nhật khi đến đích](../src/app/features/scenarios/fire-truck/services/fire-truck-scenario.service.ts#L427). Việc giữ xe và thông tin sự cố trên bản đồ là một hành vi riêng.

**Đề xuất kiểm tra khi sửa.** Sau khung hình cuối, ngừng cập nhật mixer và vẽ định kỳ cho từng điểm đã tắt. Giữ trạng thái kết quả, camera, xe và thông tin cần xem. Nếu cần giữ nút Details, cập nhật khi đổi camera, kích thước hoặc vị trí. Thử lại một và hai đám cháy, Stop giữa clip, chạy lại và khởi động bản xem trước. Không tự kích hoạt toàn bộ thao tác khôi phục bản đồ khi clip hết.

### PERF02-03 · Có thể báo thành công dù chưa nạp được người đi bộ

**Ưu tiên trung bình, phụ thuộc thời điểm ẩn.** Ẩn lớp trước khi tạo renderer riêng, giữ ẩn qua hết thời gian chờ rồi hiện lại. Khi ẩn, hàm vẽ thoát trước khi tạo renderer. [Hàm thêm người](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L440) chờ tối đa 100 lần, mỗi lần 50 ms, rồi trả `false`. [Hàm khởi tạo](../src/app/features/pedestrians/services/pedestrian-simulation.service.ts#L217) thêm tuần tự và bỏ qua giá trị trả về.

Trong thử nghiệm, chín lượt thêm người tạo 900 yêu cầu thử lại và một yêu cầu khi đổi trạng thái. Tổng khoảng chờ theo bộ hẹn giờ là 45 giây giả lập. Suốt giai đoạn này giao diện không bị chặn 45 giây. Sau đó danh sách GLB rỗng nhưng thông báo vẫn báo đang chạy animation. Bật lại không tự thêm các mẫu bị bỏ qua trong phép thử. Biểu tượng ArcGIS dự phòng vẫn có thể hiện.

**Đề xuất kiểm tra khi sửa.** Hoãn nạp khi ẩn, tiếp tục đúng các mẫu còn thiếu khi hiện lại, báo số mẫu thành công và bảo đảm không tạo bản sao khi bật tắt nhanh.

## Cấu trúc vẽ và lịch cập nhật

| Thành phần | Đường chạy quan sát được trong mã | Khi kết thúc |
|---|---|---|
| [Cảnh ArcGIS](../src/app/core/arcgis/services/arcgis-map.service.ts#L39) | Một SceneView được dịch vụ lưu lại. Chất lượng mặc định medium. | Hủy khi rời component bản đồ. |
| [Bộ đo khung hình](../src/app/app.ts#L75) | Một vòng requestAnimationFrame (RAF) sau khi ứng dụng dựng giao diện, kể cả khi không chọn Auto. Chỉ đo nhịp callback. | Dừng khi hủy ứng dụng. |
| [Xe](../src/app/features/traffic/services/traffic-simulation.service.ts#L281) | Ký hiệu ArcGIS gốc. Có tệp TrafficVehicleOverlay nhưng không thấy lệnh tạo trong luồng hiện tại. Mục tiêu 20 cập nhật/giây. | Pause hủy lịch. Stop còn xóa xe. Destroy gỡ lớp. |
| [Người đi bộ](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L55) | Một RenderNode và một renderer Three.js trên canvas riêng khi tải thành công. Biến activeMode khởi tạo isolated, không thấy chuyển sang native. Mục tiêu 30 cập nhật vị trí/giây. | Hide chỉ đổi hiển thị. Destroy hủy lịch, gỡ canvas và giải phóng tài nguyên. |
| [Camera Tour](../src/app/features/camera-tour/services/camera-tour.service.ts#L402) | Một RAF trong lúc bay. | Dừng khi hết chuyến, lỗi hoặc Stop. |
| [Nước dâng](../src/app/features/scenarios/flood/services/flood-scenario.service.ts#L483) | Một RAF chung cho các vị trí đang dâng. [Cấu hình](../src/app/features/scenarios/flood/config/flood-rise.config.ts) giới hạn dựng lại ký hiệu mỗi 100 ms trong lúc dâng. | Không đặt lịch mới khi hết vị trí đang dâng. |
| [Lửa](../src/app/features/scenarios/flood/services/fire-render-node.ts#L531) | Mỗi điểm có một RenderNode và một RAF animation. Điểm chính có thêm RAF vị trí nút. Dùng canvas riêng khi có lớp chặn, Blender hoặc thiếu depth, trường hợp khác dùng ngữ cảnh ArcGIS. | Có thể lưu lại cả hai renderer sau khi chuyển chế độ. Stop giải phóng cả hai và chỉ yêu cầu mất context của canvas riêng. |
| [Xe cứu hỏa](../src/app/features/scenarios/fire-truck/services/fire-truck-scenario.service.ts#L407) | Một RAF khi di chuyển, dùng ký hiệu ArcGIS. | Đến đích dừng RAF, Stop gỡ tài nguyên xe. |

Xe và người đi bộ dùng chung [FrameScheduler](../src/app/core/simulation/frame-scheduler.ts). Khi cả hai chạy cùng bộ đo, có **hai** callback RAF của ứng dụng đang chờ trong phép thử. Với hai đám cháy và xe cứu hỏa đang đi có thể thêm bốn callback gồm hai animation, nút vị trí và xe. Không tính vòng lặp nội bộ của SDK. Các RAF cuộn đến kết quả trong Spatial Insights chỉ chạy một lần mỗi thao tác. Lịch làm mới thời tiết là bộ hẹn giờ riêng.

Tối đa trong đường chạy đã xét có một canvas riêng cho người đi bộ và hai canvas riêng cho lửa bên cạnh cảnh ArcGIS. Đây là khả năng theo mã khi cả ba cùng dùng chế độ riêng. Số chỗ gọi hàm tạo renderer trong mã không phản ánh số context đang hoạt động. Chưa có cơ sở để gộp renderer hoặc thay ArcGIS. [Kiến trúc](../ARCHITECTURE.md) giữ riêng xử lý che khuất của người và lửa.

## Kiểm chứng và bàn giao

- Bốn bộ kiểm tra sẵn có đều đạt trong lần chạy này, kể cả kiểm tra khởi tạo lửa từng được ghi là lỗi trong [ghi chú Phase 2](../PERFORMANCE_PHASE2.md). Kiểm tra khởi tạo này chủ yếu so khớp mã nguồn.
- Mô phỏng Pause/Resume và gọi khởi động lịch lặp lại không làm tăng số callback. Khi hủy hai dịch vụ còn lại vòng đo của ứng dụng, sau khi dừng bộ đo không còn callback. [Khi rời bản đồ](../src/app/features/map/map-view.component.ts#L97), mã gọi hủy dịch vụ trước khi hủy SceneView. Mẫu người trả dữ liệu muộn sau Destroy vẫn gọi giải phóng mesh, vật liệu và texture giả đúng một lần mỗi loại.
- Chưa có phép đo xác nhận rò rỉ GPU hay tốc độ khung hình. ArcGIS có thể gộp nhiều yêu cầu vẽ. Không suy ra số lần GPU vẽ từ số lần gọi requestRender. Tắt kiểm tra frustum trong [mô hình người](../src/app/features/pedestrians/services/pedestrian-walk-overlay.ts#L472) và [lửa](../src/app/features/scenarios/flood/services/fire-render-node.ts#L108) là điểm cần đo riêng, chưa kết luận lỗi.
- Dừng tại PERF02, chưa sửa mã hoặc tài sản. Bước kế tiếp theo kế hoạch là PERF03, đo lượng công việc CPU và kiểm tra tham chiếu còn giữ qua nhiều chu kỳ bật, tắt, tải chậm và hủy.
