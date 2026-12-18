# Hướng dẫn gán nhãn ý định v1.2

Dành cho người duyệt bộ câu hỏi. Xem [GeoIntentSchema](../../../src/geospatial_ai/schemas/geo_intent.py) và [quy trình xác nhận](README.md#xác-nhận-nhãn).

## Lượt gán nhãn độc lập

1. Đưa từng câu gốc cho người gán nhãn, xáo thứ tự và ẩn câu còn lại trong cặp. Không hiển thị mã nhóm, chức năng dự kiến, câu trả lời của model hay nhãn thử thách. Giữ ID riêng để ghép lại. Không thêm ngữ cảnh nếu người dùng chỉ nói “ở đây”.
2. Chọn tác vụ từ yêu cầu chính. Rà soát hiện trạng thuộc `discover_insights`. Đánh giá thay đổi hoặc giải thích kết quả đề xuất thuộc `evaluate_proposal`. Tìm cách bố trí theo mục tiêu thuộc `spatial_optimization`. Khi nhiều tác vụ đều hợp lý và chưa rõ ưu tiên, dùng `task=null` và thêm một yêu cầu làm rõ trường `task`. Không suy nhãn từ cột bao phủ.
3. Chép nguyên văn vào `stated`. Giữ nguyên viết tắt, lỗi gõ và câu không dấu. Chọn cụm ngắn nhất giữ đủ nghĩa của trường. Không tự sửa địa danh hoặc chuyển đổi đơn vị trong phần trích.
4. Ghi phần cần hỏi vào `clarifications`. Không điền phỏng đoán vào giá trị đã xác nhận. Mỗi trường cần hỏi xuất hiện một lần.

| Trường | Quy ước khi duyệt |
|---|---|
| `action`, `entity` | Động từ hoặc cụm hành động chính và loại đối tượng, giữ mã định danh nếu cần phân biệt. |
| `quantity` | Số lượng đối tượng, gồm số nguyên dương và trích dẫn nguyên cụm số. Độ dài, ngân sách, trọng số, mức trần và mã như P01 không phải số lượng đối tượng. Đối chiếu thủ công các số viết bằng chữ. |
| `scope`, `time_window` | Chỉ ghi phạm vi và thời gian thực sự nêu. Không tự thêm QTSC, năm hiện tại hoặc một điểm trên bản đồ. |
| `goal`, `metric` | Tách mục tiêu khỏi đại lượng đo. “Đáng sống hơn” chưa xác định thước đo. Giữ từ chỉ hướng tăng, giảm trong mục tiêu. |
| `constraints`, `priorities` | Giữ đủ toán tử, giá trị và đơn vị trong từng đoạn trích. Tách yêu cầu bắt buộc khỏi tiêu chí ưu tiên. Giữ cả hai vế nếu xung đột. |
| `clarifications` | `conflict` nếu yêu cầu không thể đồng thời đúng, `ambiguous` khi có nhiều cách hiểu, `missing` nếu thiếu tham số bắt buộc chưa nêu. Bỏ qua trường tùy chọn không liên quan. |

**Giới hạn của T22.** Nếu câu so sánh nhiều phương án có số lượng khác nhau, không ép cả hai thành một số. Giữ đoạn trích mô tả từng phương án trong các ràng buộc nếu phù hợp. Ghi nhận trường hợp không biểu diễn trung thực được để xem lại hợp đồng trước khi duyệt. Thiếu độ sâu cáp là khoảng trống dữ liệu GIS. Câu hỏi về việc thiếu độ sâu vẫn có thể rõ ý định.

## Đối chiếu và xác nhận

- Người duyệt nghiệp vụ đối chiếu với câu gốc rồi mới mở cặp đồng nghĩa và các [cặp đổi điều kiện](COVERAGE.md#ba-cách-kiểm-tra-hành-vi). Đối chiếu ý nghĩa, phủ định, hướng so sánh, đơn vị và thông tin chưa rõ. Hai biến thể không nhất thiết có trích dẫn giống nhau.
- Nếu còn bất đồng, ghi hai cách hiểu trong phiếu duyệt và để trạng thái `unverified`. Nếu cặp sai nghĩa, tách hoặc sửa nhóm ở bản mới trước khi duyệt. Nếu đầu vào có nhiều cách hiểu hợp lý, có thể xác nhận nhãn cần hỏi lại.
- Khi có xác nhận độc lập, ghi `reviewed_by`, `reviewed_on`, `evidence_ref`, nguồn `human_annotation` và bản ghi `reference` theo README. Không ghi thông tin cá nhân vào mã nguồn. Giữ bản đầu vào đã chốt để truy vết. Bản có nhãn cần mã băm và phiên bản riêng.
- Đối với T24–T26, lập phiếu bổ sung gắn với ID câu và phiên bản catalog. Ghi lớp bắt buộc hoặc tùy chọn, công cụ có thể thay thế, trình tự và phụ thuộc, điều kiện chặn, hành vi dự kiến và bằng chứng. Chấp nhận nhiều quy trình nếu tương đương. Các mục này chưa nằm trong schema T22.

## Kiểm tra trước khi công bố điểm

Chạy kiểm tra cấu trúc và `--require-reviewed` theo [README](README.md#tái-lập). Chỉ báo điểm với nhãn đã được người duyệt nghiệp vụ xác nhận. Không coi tỷ lệ vượt kiểm thử phần mềm là độ chính xác của AI.
