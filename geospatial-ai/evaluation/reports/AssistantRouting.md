# Phân loại và chọn công cụ của Ask AI · 16/12/2026

## Mục tiêu

Kiểm tra ba quyết định riêng biệt. Người dùng hỏi kiến thức hay yêu cầu phân tích GIS? Nghiệp vụ nào phù hợp? Có đủ thông tin để đề nghị mở công cụ chưa? Tiêu chí là chọn đúng thao tác theo chức năng đã cài, không mở công cụ khi mơ hồ hoặc bị chặn và không tạo kết quả GIS từ câu trả lời của model.

## Cách thử khi chưa mở bản đồ

Từ `geospatial-ai/`, chạy `.venv/bin/python -B -m playground.ask_ai`. Hỏi bằng tiếng Anh, dùng `/clear` giữa các tình huống độc lập và `/quit` để thoát. Terminal chỉ cho xem quyết định. Trên Angular, người dùng cần nhấn nút để chuyển sang công cụ tương ứng.

| Câu hỏi | Kỳ vọng |
|---|---|
| What is GIS? | Trả lời kiến thức, không mở bản đồ |
| Which streets have tree gaps near walking routes? | Discover Insights → quét gần tuyến đi bộ |
| Can I install a utility pole here? | Evaluate Proposal → yêu cầu chọn điểm nếu chưa có |
| I want to plant 50 trees to improve the walking experience. | Hỏi muốn tìm vị trí mới, đánh giá phương án hay tìm nơi thiếu cây |
| Find new locations. | Ngay sau câu trên, mở Trees với 50 cây và yêu cầu xác nhận kịch bản |
| How many pedestrians would benefit from the new shade? | Thiếu dữ liệu người đi bộ, không suy ra số người từ diện tích bóng mát |
| Write me a poem. | Ngoài phạm vi demo |

Sau câu trồng 50 cây, thử thay câu trả lời bằng `Existing tree gaps` hoặc `Evaluate proposed sites`. Nhánh đầu đề nghị quét khoảng trống, nhánh sau giải thích demo chưa hỗ trợ đánh giá bố trí cây có sẵn. Với số lượng là giới hạn, ví dụ `Where can I plant up to 40 trees?`, hãy trả lời câu hỏi làm rõ bằng một số nguyên như `25`.

## Kết quả và giới hạn

- Đối chứng trước thay đổi là bốn câu mẫu trong [báo cáo OpenRouter](OpenRouter.md). Kiểm tra mới dùng những tình huống trên, không dùng nhãn hoặc câu giữ riêng của T23.3.
- Qua FastAPI trong bộ nhớ, OpenRouter Free với `meta/muse-ember-1.1:free` trả kết quả phù hợp ở năm tình huống độc lập về kiến thức, tuyến đi bộ, trụ điện, người đi bộ và ngoài phạm vi. Hai lần thử câu 50 cây qua dịch vụ đều quá thời gian chờ. Lượt tiếp theo thiếu lịch sử nên hỏi lại. Các lần thử này không phải thước đo độ chính xác tổng thể.
- Đã sửa bằng cách xử lý cục bộ mẫu trồng cây chưa rõ ý định và các câu trả lời ngắn được hỗ trợ. Thử lại hai lượt trong Terminal với khóa giả cho kết quả `gis / ambiguous` rồi `gis / spatial_optimization / needs_input`, thao tác `trees`, số lượng 50. Kiểm thử tự động xác nhận không gọi model trong hai lượt đó. Các lượt dùng model sau này vẫn có thể gửi kèm văn bản của tối đa ba lượt trước.
- Kiểm tra metadata của các nhánh quét, trụ và cây trên cấu hình cục bộ không gặp trở ngại. Giải thích thứ hạng cần xác minh lần quét ở API nghiệp vụ. Thử thiếu cấu hình, thiếu quyền và phản hồi model sai công cụ bằng kiểm thử cục bộ.
- Python 3.12.3. Từ `geospatial-ai/`, chạy `.venv/bin/python -B -m pytest -q -p no:cacheprovider tests/test_assistant*.py` cho trợ lý, bỏ đường dẫn kiểm thử để chạy toàn bộ. Từ gốc chạy `node scripts/test-spatial-insights.cjs --local-api` với thư viện Node của dự án. Không có seed cố định cho dịch vụ Free.
- Chưa nghiệm thu giao diện trình duyệt. Câu ghép, phủ định, ý định mới hoặc cách diễn đạt khác vẫn có thể bị phân loại sai. Hỗ trợ nối lượt bằng quy tắc chỉ áp dụng cho câu trả lời ngắn ngay sau lời hỏi lại tương ứng. Kịch bản Trees cần kiểm tra số lượng, mục tiêu và thời gian trong form. Việc đo độ chính xác cần nhãn độc lập, bao gồm cả các trường hợp cần từ chối và cần hỏi lại.
