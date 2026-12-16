# Ask AI trong Spatial Insights · 16/12/2026

**Cập nhật sau thử nghiệm ban đầu.** Xem [phân loại và chọn công cụ](AssistantRouting.md) để thử phiên bản hiện tại. Câu trồng cây có thể được hỏi lại trước khi mở Trees. Bảng cuối trang ghi kết quả trước khi thêm bước phân loại.

## Dùng trên máy yếu

Từ thư mục gốc dự án, chạy trong Terminal với môi trường Python đã cài của dự án.

```bash
cd geospatial-ai
.venv/bin/python -B -m playground.ask_ai
```

Nhập `Which streets have tree gaps near walking routes?` rồi thử hỏi tiếp `What if I wanted to plant 30 trees to improve shade instead?`. Dùng `/clear` để xóa hội thoại trong bộ nhớ và `/quit` để thoát. Chế độ này cần Internet, chỉ chat và hiện tên thao tác đề xuất. Nó không khởi chạy FastAPI, trình duyệt hay bản đồ.

Khi sẵn sàng dùng ứng dụng với dịch vụ FastAPI đã cập nhật, vào **Quick tools → Spatial Insights → Ask AI**. Gõ tiếng Anh, nhấn **Send to AI**, đọc gợi ý rồi chọn nút thao tác nếu phù hợp. **Back to map** trở về công cụ đang dùng. **Clear chat** xóa lượt trao đổi trên máy. Hủy yêu cầu chỉ ngừng chờ phía giao diện, không thu hồi nội dung đã gửi.

- `scan_routes` mở Discover cho toàn QTSC, đặt mục tiêu khoảng trống gần tuyến đi bộ và hai bán kính 10 m. `scan_gaps`, `parking`, `boundary` quét toàn khu và lọc nhóm tương ứng. Quét mới thay vùng và bộ lọc cũ.
- `trees` mở Trees. Nếu câu có đúng một số như “30 trees”, panel điền số lượng để người dùng kiểm tra trước khi so sánh. Cần kiểm tra cả giờ và kịch bản.
- `pole`, `nearby`, `explain_pole` dùng điểm chọn cục bộ. `explain_rank` cần chọn một phát hiện trước. Với `none`, giao diện chỉ hiện câu trả lời.

## Khóa và dữ liệu

Máy chủ và Terminal ưu tiên biến môi trường `OPENROUTER_API_KEY`, sau đó đọc `geospatial-ai/.env.openrouter` gồm một dòng `OPENROUTER_API_KEY=<giá trị>`. Giữ tệp riêng với quyền 600, ngoài kiểm soát phiên bản. Thay khóa đã chia sẻ ở [OpenRouter](https://openrouter.ai/settings/keys). Không đặt khóa trong Angular, HTML, nhật ký hoặc tài liệu.

[Trợ lý](../../src/geospatial_ai/agents/assistant.py) dùng [OpenRouter Free](https://openrouter.ai/openrouter/free), đặt `provider.data_collection=deny` và không tự chuyển sang gói tính phí. Tên model có thể đổi theo lượt. Lỗi xác thực, giới hạn, mất mạng hoặc câu trả lời sai cấu trúc được báo riêng. Các công cụ bản đồ vẫn dùng được khi trợ lý không hoạt động.

Chỉ gửi hướng dẫn hệ thống, câu hỏi và tối đa ba cặp hỏi đáp gần nhất. Không đính kèm lớp GIS, vị trí chọn, kết quả hay mã yêu cầu. Bộ lọc chỉ nhận biết một số mẫu nhạy cảm. Tránh nhập tọa độ, thông tin cá nhân, mã nội bộ và dữ liệu hạn chế. LLM có thể trả lời sai. Kiểm tra phép tính, số đo, dữ liệu mô phỏng và bằng chứng trong công cụ cục bộ.

## Kiểm tra

Mục tiêu là gợi ý đúng công cụ và không tự chạy thao tác GIS. Đối chiếu với chức năng từng công cụ. Python 3.12.3 gọi `POST /assistant` qua `httpx.ASGITransport` trong bộ nhớ, ba câu đầu cùng hội thoại. Câu cuối qua Terminal mới. Kết quả quan sát trùng thao tác mong đợi ở bốn câu.

| Câu hỏi | Thao tác | Model trả lời |
|---|---|---|
| Which streets have tree gaps near walking routes? | `scan_routes` | `recursive/flint-v1.1:free` |
| What if I wanted to plant 30 trees to improve shade instead? | `trees` | `recursive/flint-v1.1:free` |
| Could you find a better spot nearby for my selected utility pole? | `nearby` | `meta/muse-ember-1.1:free` |
| Can you check whether parking areas overlap buildings? | `parking` | `meta/muse-ember-1.1:free` |

Một lần thử ban đầu giới hạn 512 token trả HTTP 200 nhưng không có nội dung. Bản tích hợp yêu cầu JSON, tối đa 2048 token và kiểm tra phản hồi. Không cố định model hoặc seed. Bốn câu chỉ xác nhận các luồng ví dụ, chưa đánh giá độ chính xác tổng quát hoặc tính phù hợp thực địa.

Tái lập phần kiểm thử tự động từ thư mục gốc với các thư viện Node đã cài. Kiểm thử trợ lý thay kết nối OpenRouter bằng phản hồi giả lập.

```bash
node scripts/test-spatial-insights.cjs --local-api
node scripts/check-typescript-syntax.cjs
node scripts/test-core-refactor.cjs
cd geospatial-ai
.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short
```

Máy phát triển dùng `NODE_PATH` trỏ đến `../qtsc_gis_digitaltwin-main/node_modules`. Đạt 711 kiểm thử Python, trong đó 25 cho trợ lý. Đạt kiểm thử lõi, cú pháp 97 tệp TypeScript, biên dịch mẫu Angular nghiêm ngặt với host thử nghiệm và Sass, kiểm thử panel bằng SceneView giả lập và API GIS trong bộ nhớ. Chưa nghiệm thu nút Ask AI trên trình duyệt, B06.9, B04.2 và B05.3.
