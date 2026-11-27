# Giao thông SUMO trên QTSC

Khi bật chế độ giao thông tự động, một tiến trình SUMO sinh chuyến theo khoảng cách thời gian ngẫu nhiên, chọn cổng hoặc lối xe trong bãi làm điểm đầu và cuối, rồi chọn tuyến hợp lệ. Xe tự điều chỉnh khoảng cách, tốc độ và nhường đường tại giao lộ theo mô hình SUMO. Mỗi lần khởi động tiến trình lại dùng seed mới.

## Chạy cùng web

Cài một lần từ thư mục web:

```sh
python3 -m pip install --target simulation/.runtime libsumo==1.28.0
npm start -- --host localhost --port 4200
```

Đăng nhập ArcGIS để mở bản đồ. Cảnh khởi động với lớp đường và bãi xe. Trong **Quick tools → Traffic Simulation**, dùng **Locate a SUMO vehicle** để đến một xe hoặc **Locate next signalized crossing** để lần lượt xem các nút có vạch qua đường. Xe, vạch sơn và đèn dùng chung luồng mô phỏng. Có thể chuyển sang bộ xe chi tiết bằng **Use detailed vehicles**. Mở `/?map=off` để kiểm tra giao diện khi cần bỏ qua cảnh 3D.

Nút **SUMO vehicles** bật/tắt xe cùng đèn và vạch qua đường. Người đi bộ đã được bỏ khỏi mô phỏng (bản sao lưu ở `qtsc-gis/backup_pedestrians_2026-11-25/`).

Mạng mô phỏng dùng `simulation/qtsc-walk.net.xml` (mạng xe có thêm vỉa hè, vạch qua đường và đèn). Máy chủ Node chạy SUMO theo yêu cầu và gửi xe và trạng thái đèn qua `/api/traffic/live`. Nếu chọn Python khác để cài libsumo, đặt biến môi trường `QTSC_PYTHON` thành đường dẫn tới Python đó khi chạy web.

## Kịch bản kẹt xe

Trong panel **Traffic Simulation** (khi bật SUMO vehicles) có mục **Traffic jam scenario**:

- **Add incident**: bấm vào một đoạn đường, xe hai chiều ở đoạn đó chỉ đi được 1 m/s nên hàng xe dồn lại phía sau. **Clear incidents** gỡ hết sự cố.
- **Demand**: tăng lưu lượng 1,5–3 lần (giờ cao điểm).
- **Suggest fastest route**: bấm điểm đi rồi điểm đến. SUMO tìm đường nhanh nhất theo tốc độ hiện tại (đường xanh), so với đường đi thường ngày (nét đứt) và thời gian của đường đó lúc này.
- Đường ùn tắc được tô cam/đỏ/đỏ sẫm theo tốc độ trung bình so với tốc độ cho phép; tím là đoạn có sự cố.

- **Building là điểm đến:** khoảng 60% xe đi từ cổng tới một building (building lớn, nhiều tầng thu hút nhiều chuyến hơn) và dừng ở làn đường trước building. Danh sách nằm trong `simulation/buildings.json`, tạo lại bằng `python3 simulation/build_building_destinations.py` khi lớp building trong QGIS thay đổi. Khi chọn đích của **Suggest fastest route**, bấm vào building sẽ tìm đường tới cửa building đó.
- **Cách chọn đường:** chi phí mỗi đoạn là thời gian đi trung bình trượt theo tốc độ hiện tại (sàn 1 m/s để đoạn tắc vẫn so sánh được), cộng phạt chờ đèn (`--weights.tls-penalty 1`) và nhường đường ở nhánh phụ (`--weights.minor-penalty 4`). Chỉ đổi khỏi đường thường đi khi lợi ít nhất 20 giây hoặc 15%. Thử nghiệm xe dò (cùng seed, chạy riêng từng tuyến) từ trung tâm tới TMA: có sự cố thì đường đề xuất nhanh hơn 80–187 giây ở 6/6 lần; không sự cố thì giữ đường thường đi ở 6/6 lần.
- **Smart rerouting** (mặc định bật): mỗi 15 giây mọi xe tính lại đường theo thời gian đi thực tế trên từng đoạn, nên tự tránh chỗ ùn. Thời gian trung bình của chuyến tới building tính cả xe chưa tới nơi.

- **Đường dẫn trùng lớp street:** đường đề xuất và màu ùn tắc vẽ theo tim đường QGIS (`simulation/route_geometry.json`), không theo làn SUMO vốn lệch sang phải vài mét. Chạy lại `python3 simulation/build_route_geometry.py` sau khi dựng lại mạng.
- **Đường nóng tự kẹt (`simulation/hotspots.json`):** để demo, đoạn thẳng một làn của Đường số 2 (`R022-1-6-f`) hướng về vòng xuyến QTSC1 có thêm luồng xe đều đặn (mỗi ~2 giây, tối đa 30 xe) không dùng chỉ đường nên không đổi tuyến; khoảng 40% dừng 6–12 giây đón trả khách. Đoạn này tự kẹt rồi tự tan theo từng đợt, không cần thao tác; đường gợi ý tính lại mỗi 15 giây nên lúc đi vòng, lúc đi thẳng. Đổi `via`/`from`/`drop_off` để chuyển sang đoạn khác; xoá file để tắt.
- **Đường cấm xe:** `simulation/avoid_roads.json` liệt kê các đường GIS bị vẽ sai (hiện là các đường nội bộ khu TMA). Khi khởi động, SUMO đóng các làn này nên không có xe sinh ra, dừng hay đi xuyên qua; cổng bãi xe và điểm dừng building nằm trên đó tự bị bỏ. Thêm mã đường vào danh sách rồi chạy lại `build_building_destinations.py` nếu phát hiện đoạn sai khác.

Web gửi lệnh qua `POST /api/traffic/command`, máy chủ Node kiểm tra rồi chuyển vào stdin của `live_traffic.py`; phần xử lý nằm trong `simulation/traffic_jam.py`. Kiểm tra bằng `python3 -m unittest discover -s simulation -p 'test_*.py'`.

## Dữ liệu và giả định

- Mạng đường lấy từ layer `roads_snap` của QGIS. Mỗi cạnh giữ mã đoạn nguồn, hướng một chiều và các điểm uốn; junction được tạo tại những đỉnh chung. Mạng hiện tập trung vào đường nội khu và đường phục vụ trên mặt đất.
- Các điểm xuất phát và điểm đến nằm trong `portals.json`. Lưu lượng, tốc độ và hành vi xe là thông số mô phỏng. Các quy tắc ưu tiên dựa trên loại đường trong dữ liệu, chưa hiệu chỉnh từ quan sát thực tế.
- Mạng có 14 vạch sang đường tại 6 nút đèn mô phỏng, mỗi nút chạy chu kỳ 54 giây.
- Mô hình compact dùng chung dữ liệu lưới với `car.glb` sau khi chỉnh trục lên của glTF. SUV dùng mẫu có sẵn trong web.

Để cập nhật mạng đường từ QGIS, cài GDAL và đưa `netconvert` của SUMO vào PATH. Chạy các lệnh dưới đây từ thư mục web. Tác vụ tạo mạng hỗn hợp cần Shapely 2 và dữ liệu QGIS của dự án.

```sh
python3 simulation/build_network.py
python3 simulation/build_pedestrian_network.py
python3 -m unittest discover -s simulation -p test_traffic_signals.py
```

## Kịch bản cháy QTSC1 + xe cứu hỏa (dựng sẵn)

Khi mở **Fire Simulation**, web tự nạp kịch bản dựng sẵn: lửa từ F03 lan lên các tầng trên (khối màu quanh QTSC1), xe cứu hỏa chạy từ cổng phía nam tới cửa QTSC1 trong dòng xe SUMO đã ghi lại, bảng bên phải hiện đếm ngược và danh sách sự kiện. Mọi thứ theo đồng hồ của Fire Simulation (tạm dừng, tua, đổi tốc độ). Bật **SUMO vehicles** để thấy xe; trong lúc mở kịch bản, xe trên bản đồ là bản ghi chứ không phải SUMO trực tiếp, đóng panel thì quay lại SUMO trực tiếp. Thiếu file kịch bản thì Fire Simulation chạy như cũ (chỉ khói FDS).

Tạo lại (chạy từ thư mục web, theo thứ tự):

```sh
python3 simulation/record_fire_scenario.py     # ghi SUMO (seed cố định) -> public/fire-sim/qtsc1-fire-traffic.json, simulation/fire_truck_run.json
python3 simulation/build_fire_scenario.py      # mô hình lửa lan + mốc thời gian -> public/fire-sim/qtsc1-fire-scenario.json
python3 simulation/make_fire_truck_lights.py   # public/models/vehicles/fire-truck-lightbar.glb (thanh đèn sáng, vẽ chồng lên xe để chớp)
python3 -m unittest discover -s simulation -p 'test_*.py'
```

- Mốc thời gian: cháy ở giây 0, đầu báo nhiệt kêu ở giây 60, điều xe ở giây 120, xe tới cổng ở giây 540 (giả định 7 phút từ trạm ngoài bản đồ), xe tới QTSC1 theo SUMO, bắt đầu chữa cháy sau 120 giây (giả định).
- Mô hình lửa lan (`simulation/fire_spread.py`) là quy tắc, mọi con số đều là giả định (tải cháy Eurocode, hệ số tăng trưởng t² NFPA, độ trễ lan tầng) và được liệt kê trong mục "Assumed values" trên web. `build_fire_scenario.py` báo lỗi nếu lúc xe tới không đúng kết quả mong muốn (F03 cháy toàn bộ, F04–F05 đang cháy, giếng trời có khói).
- Xe cứu hỏa là model `blender/fire_truck/Vietnam_Fire_Truck_AAA.glb` (bản copy `public/models/vehicles/fire-truck.glb`), có thiết bị còi đèn SUMO (bluelight) và vẫn tuân `avoid_roads.json`.
- Nếu đường thường đi từ cổng không qua đoạn kẹt Đường số 2 thì không có dòng "đi vòng" (hiện tại: không qua).

## Sơ tán QTSC1 (phần 2)

Khi kịch bản cháy đang chạy, bấm vào tòa QTSC1 (hoặc nút **Evacuation** trong bảng sự kiện) để mở bảng **Evacuation · QTSC1**: số người còn trong tòa / đã ra / đang kẹt, danh sách tầng (màu theo trạng thái cháy, số người, ⚠ tầng trên đám cháy, ⛔ số người kẹt) và mặt bằng tầng đang chọn với người di chuyển về cầu thang, cầu thang xanh (an toàn) hoặc đỏ (có khói). Mọi thứ theo đồng hồ Fire Simulation.

Tạo lại sau khi chạy `build_fire_scenario.py`:

```sh
python3 simulation/build_evacuation.py   # -> public/fire-sim/qtsc1-evacuation.json
```

- Mặt bằng cắt từ model QTSC1 (`floor_plans.py`, cao 1,2 m trên sàn): đường bao, tường, cầu thang tây/đông ở hai góc, thang máy ở giữa, cửa ra tầng 1. Người chỉ được đặt trên mặt sàn của model.
- Mô hình sơ tán (`evacuation.py`) là quy tắc, mọi số là giả định (hiện trong mục "Assumed values"): mật độ văn phòng 10 m²/người (tổng khoảng 1.370 người), báo động giây 60, thời gian phản ứng theo tầng, đi bộ 1,2 m/s, mỗi chiếu nghỉ cầu thang cho qua 1,3 người/giây và chia lượt đều giữa người từ trên xuống và người ở cửa tầng, khói vào cầu thang gần đám cháy 120 s và cầu thang kia 300 s sau khi F03 cháy toàn bộ. Người còn ở tầng khi tầng bắt lửa (riêng F03: khi cháy toàn bộ) là "kẹt"; lính cứu hỏa đưa ra mỗi 20 s từ lúc chữa cháy, phần còn lại tự xuống khi lửa tắt. Không tính thương vong.
