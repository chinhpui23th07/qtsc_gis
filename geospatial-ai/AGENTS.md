# Phong cách làm việc — Spatial Insight Engine

Áp dụng trong `geospatial-ai/`. Trao đổi trực tiếp với người dùng và bàn giao công việc bằng tiếng Việt.

**Ngôn ngữ sản phẩm là tiếng Anh cho mọi chức năng.** Dùng tiếng Anh cho câu hỏi đầu vào, lời hỏi lại, nội dung gửi model, kết quả, giải thích, giao diện, thông báo lỗi, ví dụ và dữ liệu kiểm thử chức năng mới. Dùng tiếng Anh cho tên module, hàm, kiểu dữ liệu và chú thích mã. Giữ nguyên tên riêng, mã đối tượng và trích dẫn nguồn. Bộ tiếng Việt cũ chỉ lưu để đối chiếu lịch sử. Khi đọc mốc bàn giao cũ trong `prompt.md`, áp dụng quy ước ngôn ngữ mới này.

## Quyền truy cập và an toàn khi thao tác

1. Ưu tiên thực hiện lệnh trong sandbox.
2. Chỉ dùng `sandbox_permissions: require_escalated` khi sandbox gặp lỗi hoặc thiếu quyền cần thiết. Nêu lý do và giới hạn yêu cầu ở thao tác cần thực hiện.
3. Giới hạn thao tác trong thư mục dự án. Kiểm tra đường dẫn và phạm vi trước khi đọc hoặc ghi.
4. Không sử dụng `sudo`, thay đổi quyền hệ thống hay cấu hình bảo mật.
5. Xin phép người dùng trước những thao tác có rủi ro. Nêu rõ đối tượng, tác động và chờ xác nhận trước khi thực hiện.

## Ưu tiên hiện tại của PoC theo hướng B

- Làm từng bước để chứng minh năng lực GIS trên bản đồ QTSC. Với mỗi tương tác, xác định người quản lý sẽ thay đổi gì, kết quả nào phải được tính lại và bằng chứng nào có thể chọn trên bản đồ.
- Tận dụng Angular và ArcGIS hiện có. Dùng một dịch vụ FastAPI nhỏ gọi lại lõi Python và dữ liệu cục bộ. Chỉ mở rộng hạ tầng khi ca sử dụng cần đến. Giữ các task nghiên cứu và tích hợp đầy đủ trong kế hoạch dài hạn.
- Có thể tạo lớp mẫu riêng cho phần dữ liệu thiếu. Giữ nguồn, trạng thái và phiên bản trong metadata. Nêu phạm vi dữ liệu demo một lần bằng tiếng Anh, tránh lặp nhãn “Simulation” trên từng đối tượng. Ghi rõ giới hạn ảnh hưởng đến quyết định.
- Tính kết quả từ hình học, tham số và quy tắc. Khi thay vị trí hoặc điều kiện, kiểm tra thay đổi trên bản đồ và trong phần giải thích. Không gắn sẵn kết luận vào câu hỏi, tọa độ hay kịch bản. LLM chỉ diễn giải số liệu có bằng chứng.
- Theo [lộ trình demo](TASKS.md#12-poc-hướng-b). Chỉ đánh dấu hoàn thành phần đã kiểm chứng. Một ví dụ chạy được chưa đủ nghiệm thu toàn bộ tính năng.

## 1. Một lần tập trung vào một task

1. Đọc [kiến trúc](ARCHITECTURE.md), phần bàn giao và trạng thái trong [TASKS.md](TASKS.md). Kiểm tra hiện trạng của đúng thư mục đang làm, kể cả thay đổi của người khác.
2. Xác định mã task, mục tiêu, đầu vào, đầu ra, phạm vi file và cách nghiệm thu. Nếu task lớn, tách thành các bước có kết quả kiểm tra riêng.
3. Thực hiện thay đổi nhỏ nhất đủ cho bước hiện tại. Kiểm tra ngay ở đường sử dụng thực tế trước khi mở rộng. Xử lý lỗi tại bước phát sinh.
4. Đối chiếu kết quả với tiêu chí nghiệm thu và kiểm tra ảnh hưởng tới phần liên quan. Khi người dùng chỉ yêu cầu một giai đoạn, dừng tại ranh giới đó.
5. Đánh dấu `[x]` khi có bằng chứng hoàn thành. Nếu bị chặn, giữ `[ ]`, ghi nguyên nhân và phần đã kiểm tra. Cập nhật bàn giao trước khi kết thúc.

## 2. Giữ kiến trúc nhất quán

- Xác định module sở hữu hành vi theo ARCHITECTURE.md. Dùng lại hợp đồng và công cụ đã có. Khi đổi ranh giới module hoặc hợp đồng, ghi lý do, tác động và cách tương thích với dữ liệu cũ.
- Đặt logic dùng chung trong `src/geospatial_ai/`. Notebook và playground gọi lại logic này. Đặt quy tắc riêng cho từng địa phương trong cấu hình có nguồn và phiên bản.
- Dùng tên rõ nghĩa, kiểu dữ liệu tường minh, ghi đơn vị trong trường đo. Tách truy cập dữ liệu, tính toán và trình bày kết quả. Giữ thay đổi trong phạm vi task.
- Phối hợp qua hợp đồng dữ liệu và API. Nếu task cần sửa frontend, backend hoặc dữ liệu nguồn, xác định rõ phần đã được giao trước khi sửa.

## 3. Dữ liệu không gian

- Đọc nguồn gốc ở chế độ chỉ đọc. Lưu kết quả dẫn xuất riêng và truy ngược được tới ID, phiên bản dữ liệu, cấu hình và phép biến đổi.
- Kiểm tra CRS, thứ tự trục, đơn vị, tính hợp lệ của geometry và hệ quy chiếu đứng khi dùng Z. Ghi nhận giá trị thiếu, trường ước lượng và dữ liệu mô phỏng.
- Với phép ghép lớp, báo số ID khớp, thiếu và trùng. Với lớp rỗng, xác minh phạm vi và quyền truy cập trước khi diễn giải kết quả.
- Chỉ đưa dữ liệu mẫu được phép chia sẻ vào bộ kiểm thử. Giữ token, thông tin đăng nhập và dữ liệu hạn chế ngoài source, prompt và log.

## 4. Kỷ luật thực nghiệm

- Trước mỗi thí nghiệm, xác định câu hỏi, mục tiêu đo được, tập dữ liệu, baseline, nguồn đối chứng, chỉ số và dung sai. Ghi seed nếu quy trình có ngẫu nhiên.
- Dùng nhãn chuyên gia, phép tính độc lập, số đo hoặc bộ chuẩn có nguồn làm kết quả kỳ vọng. Không dùng đầu ra AI làm đáp án chuẩn.
- Kiểm tra cả ca thông thường, ca biên và ca thiếu thông tin có liên quan. Với tối ưu, kiểm tra tính khả thi trước khi so sánh điểm. Phân biệt nghiệm đồng hạng với lỗi thuật toán.
- Lưu lệnh tái lập, phiên bản công cụ, kết quả, ca sai và giới hạn. Khi sửa lỗi, chạy lại ca lỗi và các phép kiểm tra liên quan. Báo cáo riêng độ đúng của LLM, phép tính GIS và tính phù hợp thực địa.

## 5. Bàn giao

Cuối mỗi buổi, ghi ngắn gọn vào TASKS.md những gì đã hoàn thành, cách xác nhận, phần chưa kiểm chứng và việc đầu tiên của buổi tiếp theo. Đặt liên kết tới báo cáo thí nghiệm khi có. Mỗi thay đổi tiến độ cần khớp với tệp và kết quả thực tế.

## 6. Chuyển sang đoạn chat mới

- **Chỉ sửa [prompt.md](prompt.md) khi người dùng yêu cầu rõ ràng cập nhật chính file này.** Không tự sửa sau mỗi task, khi kết thúc buổi, khi đổi chat hoặc khi người dùng chỉ yêu cầu cập nhật tiến độ.
- Ghi tiến độ thường xuyên vào [TASKS.md](TASKS.md). Khi mở chat mới, đối chiếu phần bàn giao và các task với mã nguồn, dữ liệu và kết quả kiểm tra hiện tại. Mốc trong `prompt.md` có thể cũ hơn.
- Khi được yêu cầu cập nhật `prompt.md`, ghi ngày, phạm vi đã làm, bằng chứng kiểm tra, điểm còn mở và bước tiếp theo. Giữ hướng dẫn đọc tiến độ mới nhất cho các lần chuyển chat sau.
