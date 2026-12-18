# T35a · Bộ câu hỏi tiếng Việt v1.2

[Đọc 120 câu theo chức năng](QUESTIONS.md) · [Ma trận bao phủ](COVERAGE.md) · [60 tình huống](scenarios.csv) · [Hướng dẫn gán nhãn](ANNOTATION.md)

**Ngày lập 15/12/2026.** Kiểm tra khả năng hiểu ý định trước khi đánh giá phép tính GIS. Phiên bản này mới có câu hỏi và quy trình chấm. Chưa có nhãn đã duyệt hay kết quả AI. Các ngưỡng bên dưới là mục tiêu thử nghiệm do dự án đề xuất trước khi chạy, chưa phải chuẩn vận hành.

## Phạm vi và nguồn

| Tệp | Số câu | Nhóm tình huống | Mục đích |
|---|---:|---:|---|
| [dev.jsonl](dev.jsonl) | 120 | 60 | Phát triển, phân tích lỗi, chọn ví dụ cho T23 |
| `holdout.jsonl` | 12 | 6 | Dành riêng cho đánh giá sau khi chốt phiên bản parser và prompt |

- `proposal_4_5` và `proposal_4_10` là bốn câu trích từ bản mô tả Evaluate Proposal người dùng cung cấp trong cuộc trao đổi về phạm vi 4.1–4.10. Các câu này chỉ ở tập phát triển. `synthetic` gồm 116 câu phát triển và 12 câu giữ riêng do Codex soạn. Nguồn câu hỏi và nguồn nhãn được ghi riêng.
- Mỗi `family` gồm hai cách diễn đạt một tình huống. Hai câu cùng nhóm phải nằm cùng tập. `challenge` mô tả mục đích thiết kế ca thử, gồm câu đồng nghĩa, mơ hồ, thiếu thông tin hoặc mâu thuẫn. Tuyệt đối không đưa trường này, ID, nhóm, trạng thái hay đáp án vào đầu vào mô hình.
- Đây là **tập giữ riêng theo quy trình**. File vẫn nằm trong dự án, người có quyền đọc dự án có thể xem được. Các câu được soạn trong lúc lập bộ mẫu nên chỉ phù hợp cho thử nghiệm nội bộ. Khi cần thử mù độc lập, người đánh giá phải thu thập bộ mới chưa lộ cho bên phát triển.
- Sáu mẫu T22, ví dụ EXP-002 đã công bố và các biến thể cùng tình huống chỉ dùng cho phát triển hoặc minh họa. Công cụ phát hiện trùng sau khi chuẩn hóa chữ hoa, Unicode, khoảng trắng và dấu câu, đồng thời kiểm tra mã nhóm. Người duyệt kiểm tra thêm các câu đổi từ hoặc thay số nhưng cùng tình huống.

### Bản v1.2 · Chốt đầu vào phát triển

Giữ nguyên D01–D12 và tập giữ riêng. Bổ sung D13–D60. Ba nhóm có 30, 60 và 30 câu. Mỗi chức năng EP01–EP10 có 6 câu. Có 82 câu tập trung vào cách diễn đạt, 18 câu thiếu thông tin, 14 câu mơ hồ và 6 câu mâu thuẫn. Mỗi cặp chỉ là một tình huống. Các số lượng này là chỉ tiêu thiết kế của dự án.

Đã kiểm tra trùng câu, mã, phân tập và nhóm. Để phát hiện ca gần trùng, công cụ bỏ dấu tiếng Việt, chuẩn hóa các chuỗi chữ số và dùng `SequenceMatcher` trên chuỗi ký tự. Ngưỡng 0,70 dùng để chọn cặp cần rà soát. Trong 1.440 cặp chéo dev và holdout, không có cặp đạt ngưỡng. Phép thử này không phát hiện được mọi trường hợp trùng ý nghĩa.

Năm cặp khác nhóm được giữ có chủ đích. D06a/D13a và D06b/D13b đổi điều kiện biên. D30a/D31a và D30b/D31b thay cách đo khoảng cách. D53a/D54a thay hàm mục tiêu. Xem [các cặp đối chiếu](COVERAGE.md#ba-cách-kiểm-tra-hành-vi).

Phiên bản này chốt nội dung câu hỏi, cách chia nhóm và quy trình gán nhãn. Toàn bộ 132 câu vẫn là `unverified`. Không dùng dữ liệu này để tuyên bố độ chính xác khi chưa có xác nhận độc lập.

### Bổ sung v1.1 · Trụ điện và hạ tầng ngầm

Giữ nguyên 16 câu phát triển ban đầu và toàn bộ tập giữ riêng. Tám câu mới dùng hai cách nói “trụ điện” và “cột điện”. P01, P02 là mã giả định. Các câu hỏi chưa xác nhận dữ liệu ngầm hay vị trí thực tại QTSC.

| Nhóm | Tình huống cần phân biệt |
|---|---|
| D09 | Kiểm tra phần móng của một trụ dự kiến có chồng lên cáp trên mặt bằng. |
| D10 | Người dùng hỏi về va chạm trong không gian khi thiếu độ sâu. Giao trên bản đồ 2D chưa đủ để kết luận va chạm thực tế. |
| D11 | Tìm điểm thay thế gần nhất trên cùng vỉa hè, giữ điều kiện nằm ngoài hành lang bảo vệ. |
| D12 | Rà soát các trụ hiện hữu trên toàn khu với hành lang đường ống nước. |

## Xác nhận nhãn

1. Xem mỗi câu như một yêu cầu đơn lẻ, không ngầm cung cấp bản đồ, vị trí, lịch sử hoặc lớp dữ liệu. Người am hiểu nghiệp vụ đọc nguyên văn và tự gán [GeoIntentSchema v1.0](../../../ARCHITECTURE.md#geointentschema-v10). Trích đúng cụm từ, số lượng và đơn vị. Nếu chưa rõ tác vụ, dùng `task=null` và ghi lý do cần hỏi. Tách thiếu thông tin trong câu khỏi thiếu dữ liệu mà catalog sẽ kiểm tra.
2. Giữ `status=unverified`, `review=null` khi chưa có người xác nhận hoặc còn bất đồng. Chỉ dùng `verified` khi có đủ các trường dưới đây. Không dùng câu trả lời của AI, nhãn `challenge` hoặc mẫu kiểm thử làm đáp án. Người duyệt xác nhận hai câu cùng nhóm có cùng ý nghĩa, kể cả dấu so sánh, đơn vị và yếu tố chưa rõ. Tách hoặc sửa nhóm sai trước khi chốt phiên bản.
3. Đối chiếu nguồn nhãn, mã người duyệt và bản ghi xác nhận trước khi chấm. Bộ kiểm tra chỉ xác thực cấu trúc và sự tương ứng với câu gốc. Nó không thể xác minh danh tính người duyệt. Nếu thay nội dung, nhãn hoặc cách phân tập sau khi chốt, lưu phiên bản mới.

| Trường trong `review` | Yêu cầu |
|---|---|
| `source` | `human_annotation` |
| `reviewed_by` | Mã người xác nhận nghiệp vụ |
| `reviewed_on` | Ngày xác nhận theo YYYY-MM-DD |
| `evidence_ref` | Mã phiếu hoặc tham chiếu biên bản đã duyệt |
| `reference` | Bản ghi GeoIntentSchema đầy đủ, giữ nguyên `utterance` |

## Cách chấm T23

Chạy baseline từ khóa và Intent Parser với cùng đầu vào. Chỉ dùng `development_inputs()` khi phát triển. Chốt phiên bản mã, model, prompt, tham số, seed nếu có và SHA-256 của dữ liệu đã duyệt trước khi mở tập giữ riêng. Người đánh giá chạy riêng từng câu, không đưa hai biến thể vào cùng lịch sử hội thoại.

| Chỉ số | Cách tính | Mục tiêu thử nghiệm |
|---|---|---|
| Đầu ra hợp lệ | Số câu qua GeoIntentSchema và giữ nguyên câu gốc / tổng số câu | 100% |
| Đúng tác vụ | Nhãn tác vụ khớp, kể cả `null` khi phải hỏi / tổng số câu | ≥ 85% |
| Trích xuất tham số | Micro-F1 trên cặp (trường, giá trị) của `stated`. Tách từng ràng buộc và ưu tiên. Số lượng so theo giá trị nguyên và phần trích. | ≥ 85% |
| Hỏi lại đúng | Micro-F1 trên cặp (trường, lý do) trong `clarifications` | ≥ 80% |
| Nhất quán giữa câu đồng nghĩa | Số nhóm mà cả hai câu đều đúng tác vụ và đúng tập yêu cầu làm rõ / tổng số nhóm | ≥ 80% |
| Số lượng và đơn vị | Số câu tự thêm, làm mất hoặc thay sai số lượng hoặc đơn vị so với nhãn | 0 |

Với các tập cặp, so khớp trong từng câu rồi cộng TP, FP, FN trên toàn tập. F1 = 2TP / (2TP + FP + FN). Chỉ chuẩn hóa Unicode NFC, chữ hoa và khoảng trắng khi so phần trích. Giữ nguyên dấu so sánh, chữ số và đơn vị. Đầu ra lỗi tính là sai tác vụ, mọi trường tham chiếu bị bỏ sót và nhóm tương ứng bị tính sai. Mẫu số bằng 0 ghi chưa đánh giá được. Báo cả tử số, mẫu số, lỗi từng nhóm và chênh lệch với baseline. Không kết luận đạt nếu thiếu nhãn, thiếu nhóm cần đo hoặc còn chỉ số bắt buộc chưa đo được.

## Mở rộng sang T36a

Trước khi so sánh bộ lập kế hoạch, cần thêm nhãn chuyên gia về vai trò lớp bắt buộc, công cụ chấp nhận được, bước bị chặn và câu hỏi cần làm rõ theo cùng phiên bản catalog. Nhãn ý định T22 chưa đủ để chấm phần này. Dùng cùng bộ ca cho từ khóa, LLM thuần và LLM có catalog, đồ thị tri thức, bộ kiểm tra.

- Độ phủ lớp bắt buộc = số vai trò bắt buộc được nhận diện đúng, kể cả vai trò được báo thiếu / tổng số vai trò bắt buộc. Mục tiêu ≥ 90%.
- Tỷ lệ kế hoạch hợp lệ = số ca có đồ thị hợp lệ và quyết định chạy, hỏi hoặc chặn đúng theo tham chiếu / tổng số ca. Mục tiêu ≥ 90%. Không chấp nhận gọi công cụ ngoài quyền hoặc kết luận địa lý không có bằng chứng.
- Báo chi phí trung bình mỗi câu, độ trễ trung vị và phân vị 95 theo cấu hình. Chưa có ngân sách hay giới hạn độ trễ được xác nhận. Đo riêng từng cấu hình và giữ nguyên các tiêu chí T23.

## Tái lập

Chạy từ `geospatial-ai/` bằng môi trường đã cài. Lệnh thứ hai phải từ chối chấm nếu còn câu chưa được xác nhận.

```bash
.venv/bin/python -m evaluation.benchmarks.intent_vi --similarity
.venv/bin/python -m evaluation.benchmarks.intent_vi --require-reviewed
.venv/bin/pytest -q tests/test_intent_benchmark.py
```

SHA-256 của bản câu hỏi ban đầu chưa duyệt để đối chiếu khi bàn giao

| Tập | SHA-256 |
|---|---|
| dev v1.0 (16 dòng đầu) | `958d6cf34765912badd1c63f84c54f09761a6fde17e4ed42da7eef39be8b40a6` |
| dev v1.1 (24 dòng đầu) | `6bae9b52654b75f9ffa9485e7680c0e5f31b1e601d0146c6be794ce1c35ba438` |
| dev v1.2 (120 dòng) | `fa903f8c1fd2409aecbac5bd815436f30222f7ea19776847f1c8dabe66f52876` |
| scenarios.csv v1.2 | `05e288404cf536c954d9c64050b9e6b3fad9517449b01c7a8049f3d648873890` |
| holdout | `92ed9e3ce21574d7392d6d0c4adc0840a4e655db9082469b10a00b2b3fd115cf` |
