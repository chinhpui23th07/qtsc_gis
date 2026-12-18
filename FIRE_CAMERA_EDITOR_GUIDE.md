# Fire & Camera Editor – Quick Tools

## Sử dụng

1. `npm install` rồi `npm start` trong thư mục project.
2. Quick Tools (góc dưới trái) → biểu tượng 🔥 **Fire & Camera Editor**.
3. **Chọn vị trí trên map** để lấy kinh/vĩ độ, hoặc nhập trực tiếp tọa độ. Độ cao mái + offset quyết định chân lửa; offset âm làm chân lửa chìm vào tòa nhà.
4. Sửa chiều rộng, chiều sâu, chiều cao, góc xoay và hiệu ứng, nhấn **Xem thử lửa**. Preview dùng file gốc `public/models/effects/Fire_Smoke.glb` và giữ animation có sẵn.
5. Di chuyển camera theo ý trên map và nhấn **Lấy camera hiện tại**, hoặc nhập số rồi **Xem góc camera đã nhập**.
6. Nhấn **Lưu**; lần chạy _Rain → Flood → Fire_ tiếp theo sẽ dùng dữ liệu được lưu bằng localStorage. **Copy JSON** nếu cần đưa số vào tài liệu/cấu hình khác. **Reset** xóa dữ liệu tùy chỉnh và trở về giá trị gốc.

## Lưu ý

- Khi đang chạy Flood Scenario, preview độc lập bị chặn để tránh làm gián đoạn ngọn lửa của scenario. Dừng scenario trước khi chỉnh thử.
- Hãy tắt preview trước khi chạy scenario, hoặc đóng editor. Mọi chỉnh sửa trong form chỉ có hiệu lực cho scenario khi bấm **Lưu**.
- Khi chạy kịch bản, camera sẽ bay đến góc đã lưu lúc đến bước cháy.
- Dữ liệu lưu theo từng browser/domain. Muốn chia sẻ cấu hình, dùng **Copy JSON**.
- Cơ chế che khuất vẫn là billboard 2D + hitTest hiện hữu của dự án, không biến thành native 3D depth-rendering.
