# Ma trận phát triển v1.2 · T35a.1–T35a.4

[60 tình huống theo mã](scenarios.csv) · [120 câu tiếng Việt](dev.jsonl) · [Quy trình đánh giá](README.md)

## Phân loại

Mỗi tình huống có một mã D, một lĩnh vực nghiệp vụ và một nhóm bao phủ chính. Dùng nhóm để phân bổ số câu khi thiết kế. Người duyệt vẫn có thể gán tác vụ khác hoặc chưa rõ. Ví dụ, D11 vừa là yêu cầu tìm phương án thay thế, vừa cần tối ưu khoảng cách. Chỉ tính vào EP07 một lần. D08 thuộc phạm vi thử tối ưu nhưng mục tiêu “đáng sống hơn” còn mơ hồ.

- **DIS · Discover Insights** tìm vấn đề, quan hệ hoặc biến động của hiện trạng mà không cần một đề xuất cụ thể.
- **EP · Evaluate Proposal** xuất phát từ thay đổi dự kiến hoặc kết quả của một đề xuất. Các mã EP01–EP10 bám theo [kiến trúc](../../../ARCHITECTURE.md#evaluate-proposal). Với EP01 và EP09, T23 chỉ xét cách hiểu yêu cầu. Thao tác thực trên bản đồ thuộc T40.
- **OPT · Spatial Optimization** tìm một phương án hoặc phân bổ nguồn lực theo mục tiêu và giới hạn. Đưa cả tình huống chưa đủ điều kiện tối ưu vào nhóm này.

## Ma trận

| Mã | Phạm vi chính | Nhóm tình huống | Câu |
|---|---|---|---:|
| DIS | Khám phá hiện trạng và biến động | D06, D12, D13, D14, D15, D16, D17, D18, D19, D20, D21, D22, D23, D24, D25 | 30 |
| EP01 | 4.1 Khởi tạo và sửa đề xuất | D26, D27, D28 | 6 |
| EP02 | 4.2 Phát hiện xung đột | D09, D10, D29 | 6 |
| EP03 | 4.3 Quan hệ không gian | D30, D31, D32 | 6 |
| EP04 | 4.4 Đối chiếu điều kiện | D33, D34, D35 | 6 |
| EP05 | 4.5 Tác động | D01, D02, D03 | 6 |
| EP06 | 4.6 Mức phù hợp | D36, D37, D38 | 6 |
| EP07 | 4.7 Phương án thay thế | D11, D39, D40 | 6 |
| EP08 | 4.8 So sánh kịch bản | D41, D42, D43 | 6 |
| EP09 | 4.9 Truy vấn danh sách phát hiện | D44, D45, D46 | 6 |
| EP10 | 4.10 Giải thích quyết định | D04, D47, D48 | 6 |
| OPT | Tối ưu vị trí, tuyến và phân bổ | D05, D07, D08, D49, D50, D51, D52, D53, D54, D55, D56, D57, D58, D59, D60 | 30 |
| Tổng | 3 năng lực | 60 nhóm | 120 |

## Ba cách kiểm tra hành vi

1. **Từng câu.** Kiểm tra ý định, thông tin được nói rõ và phần cần làm rõ. Các giá trị `challenge` mô tả trọng tâm thiết kế. `paraphrase` tập trung vào cách diễn đạt, `ambiguous` có nhiều cách hiểu, `insufficient` thiếu thông tin, `conflict` có ràng buộc xung đột. Một câu vẫn có thể chứa nhiều khó khăn.
2. **Trong cùng nhóm.** Hai câu a và b là hai đầu vào riêng. Kiểm tra sự nhất quán khi thay từ, đảo trật tự, viết tắt, gõ thiếu dấu hoặc chuyển cách viết số. Giữ từ trích dẫn theo đúng từng câu. Không tính hai câu như hai tình huống độc lập.
3. **Giữa hai nhóm.** Khi đổi một chi tiết nghiệp vụ, kiểm tra xem parser có bảo toàn khác biệt ấy. Không gộp các cặp dưới đây vào nhóm đồng nghĩa. Chỉ kết luận đúng sai sau khi có nhãn người duyệt.

| Cặp | Thay đổi cần kiểm tra |
|---|---|
| D06 ↔ D13 | Ngưỡng ngập loại hay gồm đúng hai lần |
| D09 ↔ D11 | Kiểm tra một điểm hay tìm điểm thay thế |
| D30 ↔ D31 | Khoảng cách thẳng hay đường đi theo mạng |
| D49 ↔ D50 | Mục tiêu định tính hay chỉ số đã chọn |
| D51 ↔ D52 | Cố định số trạm hay cố định mức phục vụ |
| D53 ↔ D54 | Giảm giá trị lớn nhất hay giảm tổng |

Các cụm như “vị trí này” giúp phát hiện thiếu tham chiếu trong một lượt. Chúng chưa kiểm chứng việc lưu ngữ cảnh giữa nhiều lượt. Các mã bản đồ, điều kiện, ngưỡng và địa điểm trong câu giả lập là dữ kiện thử, không phải quy định thực địa.
