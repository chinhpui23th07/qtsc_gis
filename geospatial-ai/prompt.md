# Spatial Insight Engine · Khôi phục ngữ cảnh ngày 17/12/2026

Mình phụ trách GIS và AI cho PoC QTSC của một GIS startup. Thư mục làm việc tính từ `qtsc-gis/` là `qtsc_gis_digitaltwin-feature-update/geospatial-ai/`. Các đường dẫn bên dưới tính từ đó. **Trả lời mình bằng tiếng Việt. Mọi chức năng sản phẩm dùng tiếng Anh**, gồm câu hỏi, hội thoại, prompt cho model, UI, lỗi, kết quả, ví dụ, kiểm thử mới và chú thích mã.

## Khi mở chat mới

1. Đọc [AGENTS.md](AGENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md), phần bàn giao mới nhất và [PoC hướng B](TASKS.md#12-poc-hướng-b) trong [TASKS.md](TASKS.md). Đối chiếu tệp thực tế và báo cáo của bước đang làm. Lấy tiến độ mới nhất từ TASKS.md nếu mốc ở đây đã cũ.
2. Nếu mình chỉ yêu cầu khôi phục context hoặc thảo luận, tóm tắt và dừng. Nếu mình nói “tiếp tục”, làm **một task con** theo bàn giao mới nhất. Nếu mình chỉ định một khoảng task, kiểm tra từng bước và dừng đúng mốc.
3. Với các task QA trên máy này, xem [cách chạy lệnh khi sandbox lỗi](#chạy-lệnh-qa-khi-sandbox-lỗi). Giữ phạm vi trong dự án và xin phép trước thao tác rủi ro.
4. Máy mình yếu. Chỉ kiểm thử ngoại tuyến, chạy tuần tự. Không tự mở web, máy chủ, Chromium, SceneView hay Portal. Không gọi LLM, dùng khóa API, cài gói hoặc đẩy code trong đợt QA này.
5. Cập nhật tiến độ, bằng chứng, giới hạn và bước tiếp theo vào TASKS.md. **Chỉ sửa prompt.md khi mình yêu cầu rõ ràng.**

## Chạy lệnh QA khi sandbox lỗi

Máy từng gặp `bwrap: loopback: Failed RTM_NEWADDR: Operation not permitted`. Theo [AGENTS.md](AGENTS.md), thử lệnh đọc nhẹ trong sandbox trước. Nếu gặp lỗi này hoặc thiếu quyền cần thiết, dùng ngay cơ chế xin chạy ngoài sandbox của Codex cho lệnh bị chặn. Khi lỗi đã được xác nhận trong phiên, áp dụng cùng cách cho các lệnh QA cần thiết bị ảnh hưởng, theo quyền phiên hiện tại.

- Trong công cụ chạy lệnh, đặt `sandbox_permissions` thành `require_escalated` và ghi `justification` bằng tiếng Việt, nêu rõ thao tác, phạm vi và lý do. Đây là tham số công cụ. Ví dụ lệnh đọc từ gốc dự án là `cat geospatial-ai/evaluation/reports/QA01.md`.
- Dùng hộp thoại phê duyệt khi Codex yêu cầu. Không hỏi lại qua chat cho cùng lệnh đã được phép. Nếu có tùy chọn ghi nhớ, chỉ đề xuất tiền tố hẹp cho thao tác lặp lại. Không xin quyền chung cho shell hoặc Python.
- Tài liệu này không cấp quyền hệ thống. Không dùng `sudo`, tắt sandbox hay sửa cấu hình bảo mật. Nếu phiên không cho phép chạy ngoài sandbox, tiếp tục phần đọc được và ghi rõ phần bị chặn.

## Hiện trạng demo QTSC

Ưu tiên demo GIS tương tác phục vụ quản lý đô thị. QTSC là địa bàn đầu tiên. Dùng một lõi Python dạng mô-đun, FastAPI cục bộ, Angular và ArcGIS SceneView hiện có. Chưa cần backend của team. Giữ ba năng lực Discover Insights, Evaluate Proposal và Spatial Optimization cùng [10 nhóm đánh giá đề xuất](TASKS.md#4-evaluate-proposal).

- Đã xong T00a–T00c, T01–T03, T22, T35a gồm bộ tiếng Anh, T23.1–T23.2, T23a và [T08a](evaluation/reports/T08a.md). T23.3 chờ nhãn do người duyệt. Bộ tiếng Anh có 120 câu phát triển và 12 câu giữ riêng. Không dùng tập giữ riêng trong prompt hoặc lấy kết quả AI làm đáp án chuẩn.
- [B01](evaluation/reports/B01.md) có bộ demo riêng cho trụ điện. [B02](evaluation/reports/B02.md) đánh giá khoảng cách, vùng đệm và xung đột 2D. [B03](evaluation/reports/B03.md) đã có `POST /analyze`. [B04](evaluation/reports/B04.md) nối panel **Quick tools → Spatial Insights**. [B05](evaluation/reports/B05.md) hỗ trợ “Why this location?” và “Find a better spot nearby.” Hai phần cuối đã triển khai và kiểm tra ngoại tuyến, chưa nghiệm thu trình duyệt.
- **Discover · B06.** Đã làm B06.1–B06.8 và B06.10. [B06.9](evaluation/reports/B06.9.md) đã có API, panel và kiểm thử ngoại tuyến, còn chờ nghiệm thu trình duyệt. Đọc [brainstorm và kế hoạch B06](TASKS.md#b06-discover-insights) cùng [B06.10](evaluation/reports/B06.10.md). Giữ `POST /discover` và `POST /discover/follow-up`. Thử đổi mục tiêu, bán kính 10/15/20 m, kiểm tra thứ hạng, vùng giao và bằng chứng.
- **Trees · B07.** [B07.1](evaluation/reports/B07.1.md) hỏi rõ yêu cầu. [B07.2](evaluation/reports/B07.2.md) tạo bộ mẫu riêng. [B07.3](evaluation/reports/B07.3.md) lọc 8.319 ứng viên trong 29.714 điểm. [B07.4](evaluation/reports/B07.4.md) hợp bóng trên vỉa hè. [B07.5](evaluation/reports/B07.5.md) so sánh Random seed 42, Greedy và nhánh cận. [B07.6](evaluation/reports/B07.6.md) nối [panel Angular](../src/app/features/spatial-insights/) với `POST /trees/plan`, `/trees/optimize` và `/trees/verify`.
- **Energy & Carbon · B08.** Đã triển khai B08.1–B08.5 ngoại tuyến. [Discover](evaluation/reports/B08.3.md) quét toàn khu hoặc vùng vẽ qua `POST /discover/energy`. [Ask AI](evaluation/reports/B08.4.md) tra cứu tại máy trên toàn QTSC, có thể đề nghị mở Discover sau khi người dùng chọn. Nguồn điện và CO₂ có trạng thái `simulated` nội bộ. Giữ quy ước giao diện B08 không hiện chữ “Simulated”. Chưa có IoT, MQTT, dự báo hoặc tối ưu điện và CO₂.
- **Phân loại câu hỏi · AI06.** Có quy tắc cục bộ và tích hợp LLM tùy chọn. [B08.5](evaluation/reports/B08.5.md) ghi kết quả bộ phát triển. [QA01](evaluation/reports/QA01.md) kiểm tra thêm các câu khác với gợi ý có kiểm soát. Không suy ra độ chính xác của LLM thật từ kết quả QA ngoại tuyến.

## Dữ liệu và mốc kiểm tra

- Đọc nguồn ở chế độ chỉ đọc. Lớp mẫu phải tách riêng, lưu nguồn, phiên bản, quyền, CRS, đơn vị và trạng thái. Có thể giới thiệu phạm vi demo một lần bằng tiếng Anh. Mọi số đo và thứ hạng phải được tính từ đầu vào. Thiếu dữ liệu thì nêu giới hạn.
- Dữ liệu dẫn xuất ở `data/demo/qtsc-v1/`, `data/demo/qtsc-trees-v1/` và `data/demo/qtsc-energy-v1/`. B01 giữ quyền riêng. Đã duyệt quyền đọc sáu lớp cho B06 và nguồn chiều cao công trình đã ghim phiên bản cho B07. Không tự chỉnh `configs/qtsc_discovery_grants.local.json` hoặc `configs/qtsc_tree_grants.local.json`. Giữ dữ liệu hạn chế và ảnh thử trên máy.
- Ca chuẩn là 50 cây lúc 12:00 ngày 01/06/2030 giờ QTSC. Hiện trạng che 6.943,57 m². Solver và Greedy cùng tăng 799,67 m², Random tăng 415,01 m². Đổi sang 30 cây, Solver tăng 493,48 m². Đây là lưới demo với vỉa hè và tán cây mô phỏng. Chưa xác minh điều kiện trồng thực tế. Chỉ số người-phút cần số người theo đoạn và thời gian.

## Bàn giao và bước tiếp theo

**B07 đã hoàn thành 7/7 bước trong phạm vi demo cục bộ ngày 16/12.** [Báo cáo B07.7](evaluation/reports/B07.7.md) ghi tám ảnh tại `data/demo/b07-browser-YCNl7k/`. Đã kiểm tra panel Angular, FastAPI và ArcGIS SceneView thật trong Chromium với dữ liệu cục bộ. Chưa mở toàn bộ ứng dụng hoặc kiểm tra cảnh riêng trên Portal.

**Khi mình nói “tiếp tục”, làm QA06 nếu vẫn đang mở trong [bàn giao mới nhất](TASKS.md#bàn-giao-ngày-17122026).** Yêu cầu hiện tại là làm tester, chỉ tổng hợp lỗi và đề xuất thứ tự xử lý trước demo. Không tự sửa mã, thay bộ nhãn, thêm tính năng hoặc mở web. B04.2, B05.3, B06.9 và phần trực quan B08.3 vẫn chờ.

Đã kiểm thử ngoại tuyến năm nhóm ngày 17/12/2026. Các lỗi đã ghi nhận vẫn mở.

| Báo cáo | Bằng chứng và điểm cần theo dõi |
|---|---|
| [QA01 · Phân loại](evaluation/reports/QA01.md) | 43/58 bằng từ khóa, 47/58 với gợi ý đúng hoặc xử lý cục bộ. Có ca chọn ngược bộ lọc. |
| [QA02 · Discover](evaluation/reports/QA02.md) | 257 kiểm thử đạt. Chỉ chạm biên vẫn có thể sinh vùng giao và GeoJSON lỗi. |
| [QA03 · Evaluate Proposal](evaluation/reports/QA03.md) | 104 kiểm thử đạt, khớp 18/18 điểm thay thế. Còn lỗi đỉnh ranh, vùng đệm tiếp xúc và đường đo độ dài 0. |
| [QA04 · Spatial Optimization](evaluation/reports/QA04.md) | 169 kiểm thử đạt, khớp 2.160 bài toán đối chứng. Hai cách ghi khoảng số cây làm hệ thống tự chốt cận trên. |
| [QA05 · Energy & Carbon](evaluation/reports/QA05.md) | 418/418 chỉ số toàn khu khớp. Chọn nhầm 5/12 tòa nhà chỉ chạm mép. 12/40 câu thử đề nghị sai kết quả. |

QA06 ưu tiên đọc báo cáo và bảng đối chứng. Chỉ chạy lại ca cần xác minh, theo lệnh trong từng báo cáo. Lưu bảng tổng hợp tại `evaluation/reports/QA06.md`, cập nhật `TASKS.md` rồi dừng. Nếu có bàn giao mới hơn, theo trạng thái mới nhất trong `TASKS.md`.
