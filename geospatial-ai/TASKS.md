# Spatial Insight Engine — Kế hoạch và bàn giao

[Kiến trúc](ARCHITECTURE.md) · [Phong cách làm việc](AGENTS.md)

**Cập nhật 17/12/2026.** Đã sửa các ca gốc QA01–QA05 trong QA06 và cả hai nhóm lỗi QA07. Đã sửa QA08-01 và QA08-02, kiểm tra lại ngoại tuyến. QA09 tạm bỏ qua theo yêu cầu. Đã đo hiệu năng ngoại tuyến trong QA10. B07 đã đạt 7/7 bước trong phạm vi demo cục bộ. B04.2, B05.3, B06.9 và phần trực quan B08.3 còn chờ nghiệm thu trình duyệt. Giữ mã T của 44 task ban đầu và các mã bổ sung để truy lịch sử. Chỉ đánh dấu `[x]` theo phạm vi đã kiểm chứng.

## Bàn giao ngày 17/12/2026

- [x] **QA06 — Tổng hợp và sửa các ca gốc theo yêu cầu tiếp theo của người dùng.** [Bảng truy vết và cách kiểm tra](evaluation/reports/QA06.md). 18 nhóm gồm cả các lỗi có nhiều biểu hiện. Đã sửa điều hướng, xác nhận số cây, bộ lọc điện và CO₂, xử lý ranh và bằng chứng. 894 kiểm thử Python đạt, baseline 72/72, QA01 đạt 58/58 ở cả hai chế độ và không có nút sai trong 80 gợi ý sai. QA03 đạt 15/15 đỉnh ranh và 16/16 hình học đo hợp lệ. QA05 đạt 40/40 câu, 12/12 tiếp xúc bị loại đúng. Không đổi nhãn, dữ liệu, quyền hoặc prompt.md.
- [x] **QA07 — Đã sửa và kiểm tra lại QA07-01, QA07-02.** [Báo cáo và lệnh](evaluation/reports/QA07.md) · [40 ca giữ nguyên nhãn](evaluation/reports/QA07-cases.csv). Từ 36/40 lên 40/40. N02, N04, N05, N08 hỏi lại, không đưa ra nút ngược yêu cầu. Đối chứng khẳng định vẫn hoạt động. Thêm 12 ca, đạt 906 kiểm thử Python, AI06 baseline 72/72, QA01 đạt 58/58 ở cả hai chế độ, QA05 đạt 40/40. Chỉ kiểm tra ngoại tuyến với gợi ý giả lập. Chưa đo LLM hoặc giao diện thật.
- [x] **QA08 — Đã sửa và kiểm tra lại hai vấn đề GIS.** [Báo cáo](evaluation/reports/QA08.md) · [Tái lập](evaluation/reports/QA08-replay.md) · [Cạnh công trình](evaluation/reports/QA08-edges.csv) · [Trung điểm ranh](evaluation/reports/QA08-midpoints.csv). Chạm cạnh báo thừa từ 4/14 xuống 0/14, cắt vào thật giữ 14/14. Điểm trên ranh hệ mét hoặc cạnh GeoJSON được trả review. Đạt 15/15 trung điểm hiển thị, 17/17 lượt chặn tìm thay thế và 45/45 đối chứng theo mét. Đạt 913 kiểm thử Python. Chưa nghiệm thu thao tác trên SceneView thật.
- [ ] **QA09 — Giao diện và tương tác bản đồ 3D.** Tạm bỏ qua theo yêu cầu. Giữ các mục cần trình duyệt và SceneView thật ở trạng thái chờ.
- [x] **QA10 — Đo hiệu năng ngoại tuyến cho demo.** [Báo cáo](evaluation/reports/QA10.md) · [Tái lập](evaluation/reports/QA10-replay.md) · [55 yêu cầu](evaluation/reports/QA10-session.csv) · [3 lượt theo câu mặc định](evaluation/reports/QA10-panel.csv). Chín lần tối ưu 30–50 cây mất 2,34–2,73 giây, khớp QA04. So sánh ba bán kính tối đa 0,70 giây. RSS đỉnh của tiến trình đo 227,1 MiB. Không sửa mã. Chưa đo toàn ứng dụng, GPU, FPS hoặc LLM. Khi được phép thử 3D, ưu tiên so cùng góc nhìn lúc đóng panel, bật toàn lớp điện và lọc High.

**Cách chạy QA trên máy này.** Làm tuần tự và ngoại tuyến. Không mở web, 3D, Portal, gọi LLM hoặc đẩy code. Theo [hướng dẫn trong prompt.md](prompt.md#chạy-lệnh-qa-khi-sandbox-lỗi), nếu sandbox lỗi `bwrap` hoặc thiếu quyền cần thiết thì yêu cầu chạy lệnh bị chặn ngoài sandbox bằng `sandbox_permissions: require_escalated`, kèm `justification` cụ thể. Dùng phê duyệt của phiên Codex và chỉ xin đúng phạm vi lệnh cần chạy.

### Kết quả đã kiểm tra ngày 17/12 trước khi sửa QA06

- **QA05 đã kiểm thử ngoại tuyến, còn 5 nhóm lỗi.** [Báo cáo](evaluation/reports/QA05.md), [12 vùng](evaluation/reports/QA05-areas.csv), [40 câu Ask AI](evaluation/reports/QA05-questions.csv) và [lệnh tái hiện](evaluation/reports/QA05-replay.md). Đạt 81 kiểm thử B08, khớp 418/418 chỉ số toàn khu và kiểm tra panel giả lập. Khi chỉ chạm cạnh, 5/12 tòa nhà bị lấy nhầm. 12/40 câu thử đề nghị sai kết quả về ngưỡng, phủ định, đơn vị hoặc điện lưới. Có ca tái hiện QA01. Chưa sửa mã, chưa gọi model hay mở web và 3D. Giữ B08.3 chờ nghiệm thu trực quan.

- **QA04 đã kiểm thử ngoại tuyến, còn lỗi QA04-01.** [Báo cáo](evaluation/reports/QA04.md), [9 phương án QTSC](evaluation/reports/QA04-scenarios.csv) và [lệnh tái hiện](evaluation/reports/QA04-replay.md). Đạt 169 kiểm thử có sẵn, 2.160 trường hợp đối chiếu bộ giải và 9/9 phương án có số lượng rõ ràng. Hai cách ghi khoảng `between 5 and 10` và `5–10` khiến API tự chọn 10 cây. Chưa sửa mã, chưa mở web, 3D hay gọi LLM trong đợt QA này. Bước tiếp theo là QA05 cho Energy & Carbon.

- **QA03 đã kiểm thử ngoại tuyến, còn ba lỗi.** [Báo cáo](evaluation/reports/QA03.md), [22 điểm đối chứng](evaluation/reports/QA03-points.csv) và [các bước tái hiện](evaluation/reports/QA03-replay.md). Đạt 104 kiểm thử có sẵn. Khớp 18/18 vị trí thay thế khi duyệt độc lập 9.240 điểm ứng viên. Qua API, 8/15 đỉnh ranh QTSC bị phân loại sai, 5/8 ca vùng đệm vừa chạm ranh tổng hợp bị báo cần xem xét và 10/16 đường đo tại đỉnh tuyến không hợp lệ. Chưa sửa mã, chưa mở web, 3D hay gọi model. B04.2 và B05.3 vẫn chờ nghiệm thu. Tiếp theo là QA04 cho Spatial Optimization.

- **QA02 đã kiểm thử ngoại tuyến, còn lỗi QA02-01.** [Báo cáo](evaluation/reports/QA02.md), [12 tổ hợp bán kính](evaluation/reports/QA02-radii.csv) và [cách tái hiện](evaluation/reports/QA02-replay.md). Đạt 257 kiểm thử B06 có sẵn và 31 yêu cầu đối chiếu trên QTSC. Trong 10 ca hình học tổng hợp, 1 ca chỉ chạm biên vẫn xuất hiện chồng lấn rất nhỏ và đa giác GeoJSON không hợp lệ, tái hiện 3/3 lần. Chỉ ghi nhận, chưa sửa mã. Giữ B06.9 chờ thử trên trình duyệt. Bước kiểm thử tiếp theo là QA03 cho Evaluate Proposal.

- **QA01 đã kiểm tra ngoại tuyến, còn lỗi.** [Báo cáo](evaluation/reports/QA01.md) và [58 tình huống](evaluation/reports/QA01-cases.csv). Khớp 43/58 với bộ từ khóa, 47/58 khi gợi ý đúng hoặc xử lý cục bộ. Chặn 77/80 gợi ý cố tình chọn sai công cụ. Tái hiện cả bốn lỗi trước đó, đáng chú ý là chọn ngược điều kiện dưới ngưỡng. Chỉ ghi nhận kết quả, không sửa mã hay nhãn, không gọi model, mở web hoặc 3D. Bước kiểm thử tiếp theo là QA02 cho Discover Insights.

## Bàn giao ngày 16/12/2026

- **B08.5 đã hoàn thành ngoại tuyến.** [Bảng phân loại, hướng xử lý và kết quả](evaluation/reports/B08.5.md). Giữ 40 câu AI06 và thêm 32 câu điện, CO₂. Đã sửa lỗi đề nghị mở cảnh báo khi người dùng phủ định. Đạt 72/72 trên bộ phát triển, 0/40 thao tác thừa và 857 kiểm thử Python. Phát lại được ba gợi ý cũ, không gọi model mới, không chạy web hoặc 3D. Bước tiếp theo cho AI06.4 là duyệt độc lập phiếu trống `evaluation/local/B08.5-review.csv` và chuẩn bị mẫu chưa dùng chỉnh mã. Giữ các mục nghiệm thu trình duyệt ở trạng thái chờ.

- **B08.4 đã hoàn thành ngoại tuyến.** [Câu hỏi mẫu, kết quả và giới hạn](evaluation/reports/B08.4.md). Ask AI tra cứu điện và CO₂ theo ngày trên toàn QTSC bằng quy tắc cục bộ, mở Discover sau khi người dùng chọn. Kết quả khớp 27 công trình High theo điện và 15 theo CO₂. Đạt 75 kiểm thử B08, 845 kiểm thử Python tổng cộng, 99 tệp TypeScript, Angular, Sass và panel với API trong bộ nhớ. Không gọi OpenRouter, chưa mở web hoặc SceneView thật. Tiếp theo là B08.5, mở rộng bộ đánh giá AI06 và kiểm tra hồi quy.

- **B08.3 đã tích hợp và kiểm tra ngoại tuyến.** [Hướng dẫn và bằng chứng](evaluation/reports/B08.3.md). Discover → Energy & Carbon dùng được toàn khu hoặc vùng tự vẽ. 209 công trình, đổi hai chỉ số, lọc mức, tìm mã, chọn từ danh sách hoặc bản đồ. Đạt 48 kiểm thử B08, 816 kiểm thử Python tổng cộng, 99 tệp TypeScript, Angular, Sass và panel với API trong bộ nhớ. Chưa chạy web hay SceneView thật. Khi được phép mở 3D, kiểm tra điểm màu, độ che khuất và camera. B08.4 cho Ask AI vẫn là bước riêng.

- **B08.2 hoàn thành ngoại tuyến.** [Báo cáo, ngưỡng và cách chạy](evaluation/reports/B08.2.md). Đối chiếu 418 kết quả của 209 tòa nhà. Có 33 công trình mức High theo ít nhất một chỉ số, 9 ở cả hai. Đạt 41 kiểm thử B08 và 809 kiểm thử Python tổng cộng. Bước kế tiếp là B08.3, nối vào Discover Insights và bản đồ. Theo yêu cầu người dùng, giữ trạng thái nguồn nội bộ, không hiện chữ “Simulated” trên web trong luồng B08. Chưa thay giao diện, không chạy web, 3D hoặc LLM.

- **B08.1 hoàn thành ngoại tuyến.** Đã tạo và kiểm tra [bảng điện và CO₂ giả lập](evaluation/reports/B08.1.md) khớp đủ 209 mã công trình, không thiếu hoặc trùng. Mức nền B137 khớp kịch bản TMA. Đạt 16 kiểm thử mới và 784 kiểm thử Python tổng cộng. Bước tiếp theo của B08 là xác định ngưỡng minh họa riêng cho hai đại lượng, kiểm tra xếp hạng và bằng chứng cảnh báo. Không mở web hoặc 3D, không gọi model.

- **AI06 đã có bộ đánh giá phát triển.** [Kết quả, ca sai và cách tái lập](evaluation/reports/AI06.md). Đã chạy 40 ca ngoại tuyến, thử 3 lượt OpenRouter Free và lưu gợi ý để phát lại. Đã sửa nhận diện đoạn đường không có cây và xử lý thiếu điểm đặt trụ. Sau sửa đạt 768 kiểm thử Python. Chưa có nhãn duyệt độc lập. Ưu tiên duyệt phiếu `evaluation/local/AI06-review.csv` và dùng `--replay` trước khi chi thêm lượt. Không mở web hoặc 3D.

- **Phân loại câu hỏi và chọn công cụ.** [Báo cáo và hướng dẫn Terminal](evaluation/reports/AssistantRouting.md). Đã kiểm tra 63 bài thử trợ lý, 749 kiểm thử Python tổng cộng, 97 tệp TypeScript, lõi, Angular, Sass và panel qua API trong bộ nhớ. Khi OpenRouter hết thời gian cho câu trồng 50 cây, đã chuyển mẫu hỏi lại cụ thể sang quy tắc cục bộ và thử lại hai lượt với khóa giả. Giữ nguyên trạng thái nghiệm thu web.
  - [x] AI01–AI03. Chuẩn hóa loại câu, đăng ký chín thao tác thuộc ba nghiệp vụ, nối T23 với gợi ý của model.
  - [x] AI04. Kiểm tra sơ bộ metadata, quyền và đầu vào trong demo. Nghiệp vụ kiểm tra lại trước khi thực thi.
  - [x] AI05. Hỗ trợ tối đa ba lượt trước, làm rõ mục đích trồng cây và số lượng bằng câu trả lời ngắn.
  - [ ] AI06. Đánh giá phân loại câu hỏi và chọn công cụ.
    - [x] AI06.1. [40 ca tiếng Anh](evaluation/benchmarks/routing_v1/README.md), xuất phiếu trống và kiểm tra hồ sơ duyệt.
    - [x] AI06.2. [Bộ chấm](experiments/routing_eval.py) có đối chứng từ khóa, chế độ phát lại, giới hạn lượt và báo cáo từng ca sai.
    - [x] AI06.3. Thử ba nghiệp vụ với ba lượt gọi thật. Đối chiếu trước và sau sửa trong [báo cáo](evaluation/reports/AI06.md).
    - [ ] AI06.4. Duyệt nhãn độc lập và đánh giá trên mẫu chưa dùng chỉnh mã. Còn 32 ca phát triển chưa có gợi ý model. T23.3 và T36a vẫn mở.
  - [x] AI07. Tích hợp Terminal, API và Angular, đã xác nhận bằng kiểm thử ngoại tuyến. Khi được phép mở web, kiểm tra trực tiếp thao tác chuyển panel, trạng thái chọn điểm và giữ số lượng cây.

- **Ask AI với OpenRouter Free.** Đã thêm chat trong Spatial Insights, `POST /assistant` và [chế độ Terminal](playground/ask_ai.py). Từ `geospatial-ai/` chạy `.venv/bin/python -B -m playground.ask_ai` để chat thật khi chưa mở web. [Báo cáo](evaluation/reports/OpenRouter.md) ghi ba câu kiểm tra qua API và một câu trong Terminal đều gợi ý đúng công cụ. Đạt 711 kiểm thử Python, kiểm tra lõi, 97 tệp TypeScript, Angular, Sass và panel với API trong bộ nhớ. Khi được phép mở web, kiểm tra thêm nút Ask AI, chuyển công cụ và xóa hội thoại. Giữ B06.9, B04.2, B05.3 ở trạng thái chờ nghiệm thu.

- **Hướng dẫn tương tác ngoại tuyến.** Mở trực tiếp `geospatial-ai/data/demo/qtsc-guide.html` trên máy đã duyệt. Ba ví dụ độc lập dùng sơ đồ SVG 2D và các kết quả tính trước từ Discover, Evaluate và Trees. Đã kiểm tra 60 trạng thái bằng jsdom, chưa kiểm tra hiển thị trên trình duyệt. Tệp chứa dữ liệu dẫn xuất, chỉ giữ cục bộ. Nếu cần tạo lại, từ `geospatial-ai/` chạy `.venv/bin/python -B -m playground.build_guide` với [trình tạo](playground/build_guide.py) và [mẫu hướng dẫn](playground/guide.template.html). Giữ nguyên trạng thái nghiệm thu B06.9, B04.2 và B05.3.

- **B07.7 đã đạt trên trình duyệt.** [Báo cáo, ảnh và cách tái lập](evaluation/reports/B07.7.md). Đã chạy panel Angular, FastAPI và ArcGIS SceneView trong Chromium với bộ mẫu cục bộ. Đã sửa camera chừa chỗ cho panel, hiển thị nguồn và phân biệt hai điểm số gần nhau. Kiểm tra 50 và 30 cây, hai thời điểm, chọn cây bằng danh sách và nhấp vùng bóng, màn hình hẹp, thiếu dữ liệu người đi bộ, reset, chuyển tab và đóng. Đã tắt bộ thử. Chưa kiểm tra toàn ứng dụng với Portal.
- **Bằng chứng.** Tám ảnh tại `data/demo/b07-browser-YCNl7k/`. Ca 50 cây lúc 12:00 ngày 01/06/2030 tăng 799,67 m², 30 cây tăng 493,48 m². Lúc 15:00, Solver và Greedy tăng lần lượt 655,502 và 655,499 m². Đây là diện tích mô phỏng.
- **B06.9 đã chuẩn bị xong phần ngoại tuyến ngày 16/12.** [Báo cáo B06.9](evaluation/reports/B06.9.md) và [kịch bản riêng cho Discover](../scripts/tree-browser/discover.cjs). Đã căn camera theo vùng quét, chừa chỗ cho panel và kiểm tra bằng SceneView giả lập. Với kiểm tra ranh giới, toàn QTSC ở 10 m có 102 phát hiện, 143 đối tượng GeoJSON. Đã thử vùng cắt ranh, vùng trống, ngoài khu và đổi bán kính. Đạt kiểm thử Spatial Insights với API trong bộ nhớ, kiểm tra lõi, 96 tệp TypeScript, Angular, Sass và 686/686 kiểm thử Python.
- **Bước tiếp theo vẫn là B06.9.** Chỉ chạy kịch bản Chromium cục bộ với `--discover` khi người dùng xác nhận sẵn sàng mở web và bản đồ 3D. Đối chiếu ảnh, vị trí camera và phần bằng chứng có thể bị công trình che. Chưa có ảnh nghiệm thu Discover. Giữ B04.2 và B05.3 mở riêng. Không mở Portal hoặc dựng toàn bộ ứng dụng.

- **Hồi quy ngày 16/12.** Đạt 686/686 kiểm thử Python, các bài thử Spatial Insights với API cục bộ và kiểm tra phần lõi. Kiểm tra cú pháp 96 tệp TypeScript không phát hiện lỗi.

## Lịch sử bàn giao ngày 15/12/2026

- **Đã xong T00a–T00c, T01–T03, T22, T35a, phần triển khai T23 và T23a.** Ngày 15/12 Codex thêm [phân rã mục tiêu](evaluation/reports/T23a.md) cho đi bộ, trạm sạc và bãi xe. Đã kiểm tra 120 câu phát triển tiếng Anh và hội thoại ba lượt. Lệnh `.venv/bin/python -B -m pytest -q -p no:cacheprovider` đạt 117/117 test phần mềm.
- **T23 còn mở phần đo độ chính xác.** [Kết quả chạy cục bộ](evaluation/reports/T23.md) gồm baseline từ khóa và parser theo quy tắc. Chưa gọi LLM thật. Chạy `.venv/bin/python -m experiments.intent_dev` để xem thống kê. Đầu vào chỉ gồm câu hỏi, không kèm ID hoặc nhãn.
- **T08a đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/T08a.md). Đạt 30/30 kiểm thử catalog và 147/147 toàn bộ tại mốc T08a. Đã kiểm tra hai chỉ số bóng mát và ca trụ điện qua metadata mẫu.
- **B01 đã hoàn thành ngày 15/12.** [Bộ demo và cách tái lập](evaluation/reports/B01.md) tại `data/demo/qtsc-v1/`. Có 1 ranh giới, 209 công trình giữ nguyên hình học và 112 đoạn tuyến minh họa. Cả 322 đối tượng đã đọc lại qua catalog và schema T03. Đạt 9/9 kiểm thử B01, 156/156 toàn bộ. Mã băm 3 nguồn khớp T02. Chỉ dùng cục bộ, chưa xác minh quyền phát hành lại.
- **B02 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B02.md). Đạt 35/35 kiểm thử B02 và 191/191 toàn bộ. Hai điểm cách nhau 4 m cho kết quả khoảng cách đến tuyến mẫu lần lượt 0,012475 m và 3,440434 m. Phép chiếu độc lập xác nhận đúng ID và số đo. Ngưỡng 2 m cho tuyến và 1 m cho công trình chỉ dùng minh họa. 3D giữ `unknown`.
- **B03 đã hoàn thành ngày 15/12.** [Hướng dẫn API và kết quả](evaluation/reports/B03.md). Đạt 33/33 kiểm thử API và 224/224 toàn bộ tại mốc B03. Đã thử Uvicorn qua HTTP cục bộ với hai điểm A/B và câu hỏi thiếu điểm, sau đó tắt máy chủ. Bộ nhận diện theo quy tắc hỗ trợ một số mẫu câu tiếng Anh về một trụ điện. Angular được nối ở B04.
- **B04 đang chờ nghiệm thu web.** Đã nối panel Angular với B03, kiểm tra template, kiểu, SCSS và kết quả ngoại tuyến bốn điểm. [Báo cáo và hướng dẫn chạy](evaluation/reports/B04.md). Chưa chạy web theo yêu cầu vì máy yếu. Frontend thiếu node_modules riêng, đã dùng tạm gói cùng phiên bản từ bản main. Audit còn báo một component Energy Carbon cũ ngoài phạm vi B04.
- **B05 đã triển khai theo yêu cầu chuyển bước.** [Báo cáo và hướng dẫn](evaluation/reports/B05.md). 36/36 kiểm thử B05 và 260/260 toàn bộ Python đạt. Kiểm tra Angular và lớp bản đồ giả lập đạt. Từ A xét 440 điểm, chọn điểm cách 2,24 m, khoảng cách tuyến tăng từ 0,012 m lên 2,242 m. Kết luận 3D vẫn `unknown`. LLM tùy chọn chỉ thử bằng phản hồi giả lập.
- **B06.1 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.1.md). Đạt 40/40 kiểm thử riêng, 300/300 toàn bộ. Đã kiểm tra vùng hiệu lực, catalog, quyền và độ phủ. Quyền B01 chỉ dùng được ranh và công trình cho B06. Đã thử sáu lớp bằng ngữ cảnh kiểm thử tạm thời, không lưu thêm quyền.
- **B06.2 đã hoàn thành ngày 15/12.** [Báo cáo và cách tái lập](evaluation/reports/B06.2.md). Đạt 19/19 kiểm thử riêng, 319/319 toàn bộ. Thử trên QTSC bằng quyền tạm thời, 1/5 bãi có phần giao 788,09 m² với 6 công trình (30,83%). Cần xác minh thực địa. Quyền B01 vẫn không bao gồm bãi xe.
- **B06.3 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.3.md). Đạt 31/31 kiểm thử riêng và 350/350 toàn bộ. Dùng quyền tạm thời cho đường và cây, đối chiếu 121/121 đoạn với công thức dây cung. Bán kính 10 m cho 3.570,42 m ngoài vùng đệm (29,38%). Chưa đo bóng mát hoặc lưu lượng đi bộ.
- **B06.4 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.4.md). Đạt 30/30 kiểm thử riêng trong 380/380 toàn bộ. Với hai bán kính 10 m, S0031 dẫn đầu theo tổng khoảng trống, S0098 đứng đầu theo phần gần 9 tuyến demo (55,04 m). Hành lang chỉ phủ 3,47% chiều dài khoảng trống. Quyền đọc mở rộng chỉ dùng tạm thời.
- **B06.5 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.5.md). Đạt 28/28 kiểm thử riêng trong 408/408 toàn bộ. Đã kiểm tra 99 phát hiện theo 3 mục tiêu trên QTSC với quyền tạm thời. Xếp riêng theo nhóm, truy xuất bằng chứng theo lần chạy và quyền hiện tại. T27, T28, T32 và EP09 vẫn mở cho phạm vi đầy đủ.
- **B07.6 đã hoàn thành ngoại tuyến ngày 15/12.** [Báo cáo, kịch bản demo và lệnh tái lập](evaluation/reports/B07.6.md). Đã nối API so sánh và kiểm tra lại quyền với tab Trees của Spatial Insights. Kiểm tra 30 và 50 cây, 9 lần đối chiếu diện tích GeoJSON, chọn cây và bóng, đổi phương án, reset, mất quyền và phản hồi muộn. Đạt 686/686 kiểm thử Python, Node, TypeScript, Sass và Angular `--noEmit`. Chưa chạy web hoặc bản đồ 3D.
- **B07.5 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B07.5.md). Trên 8.319 điểm hợp lệ lúc 12:00 ngày 01/06/2030, nhóm 50 cây tối ưu trên lưới và Greedy cùng tăng 799,67 m² trên 62 đoạn vỉa hè. Ngẫu nhiên seed 42 tăng 415,01 m². Đã thử 30 cây, ba thời điểm, 500 bài toán nhỏ và ca thiếu chỗ. Đạt 678/678 kiểm thử Python và hồi quy Node. Chưa chạy web hoặc bản đồ 3D.
- **B07.4 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B07.4.md). Cùng 50 điểm kiểm tra của B07.3 cho bóng tăng thêm 270,31 m² lúc 09:00, 454,21 m² lúc 12:00 và 181,49 m² lúc 15:00 ngày 01/06/2030. Chỉ 3/106 mã đoạn có thêm bóng ở mỗi lần thử. Đã đối chiếu theo đoạn, đạt 33 ca mới, 650/650 toàn bộ Python và hồi quy Node. Chưa tối ưu, chưa chạy web hoặc bản đồ 3D.
- **B07.3 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B07.3.md). Trong 29.714 điểm lưới có 8.319 điểm đạt riêng lẻ. Kiểm tra được nhóm 50 và nhóm 30 cây đủ khoảng cách theo giả định demo. Giữ yêu cầu khi thiếu vị trí. Đạt 32 ca mới, 617/617 toàn bộ Python và hồi quy Node. Chưa xác minh thực địa, mở web hoặc chạy bản đồ 3D.
- **B07.2 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B07.2.md). Bộ mẫu riêng tại `data/demo/qtsc-trees-v1/` có 106 mã đoạn vỉa hè, 102 mã đoạn khảo sát, 209 công trình có chiều cao, 697 tán cây mô phỏng, một mẫu tán di động và 660 thời điểm mặt trời. Quyền cục bộ B07 được người dùng duyệt riêng. Giữ nguyên B01/B06. Dùng 12:00 ngày 01/06/2030 cho demo diện tích bóng mát. Đạt 26/26 ca riêng, 585/585 toàn bộ và hồi quy Node.
- **B07.1 đã kiểm chứng ngoại tuyến ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B07.1.md). Đạt 42/42 ca riêng, 559/559 toàn bộ Python và hồi quy Node với bản đồ giả lập. `POST /trees/plan` xác nhận yêu cầu trồng cây và tra metadata. Khi thử ngày 01/06/2030, hai mục tiêu đều còn thiếu dữ liệu. Chưa tính bóng đổ hoặc chọn vị trí.
- **B06.10 đã kiểm chứng ngoại tuyến ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.10.md). Đạt 35/35 ca riêng trong 517/517 kiểm thử Python. Đã kiểm tra hội thoại trên QTSC, đổi tham số, thu hồi quyền, bằng chứng của lần quét khác và phản hồi trễ. Giải thích theo quy tắc chạy không cần khóa. LLM chỉ thử giả lập. B06 còn mở vì B06.9 chưa nghiệm thu trên trình duyệt. Khi người dùng sẵn sàng mở web, thử lại chuỗi hỏi đáp ở 10 m → 15 m cùng danh sách B06.9.
- **B06.8 đã kiểm chứng ngoại tuyến ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.8.md). Đạt 24/24 ca riêng và 482/482 toàn bộ. Trong 209 công trình có 3 footprint cắt ranh, xếp theo diện tích bên ngoài là B102, B150, B103. Bộ lọc Boundary crossings dùng lại quyền hiện có. Chưa mở web hoặc cảnh 3D.
- **B06.7 đã kiểm chứng ngoại tuyến ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.7.md). Đạt 9/9 ca riêng, 458/458 toàn bộ và 6/6 kịch bản QTSC. Mục Survey first giữ toàn bộ đoạn đồng hạng nhất của mục tiêu đang chọn. Đã thử chuyển bản nháp qua công cụ nhận giả lập. Hai công cụ trồng cây thật chưa có.
- **B06.9 đã kiểm chứng ngoại tuyến ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.9.md). Đã nối `POST /discover` với panel và lớp vẽ dùng chung. Đạt 449/449 ca Python, kiểm thử Node với SceneView giả lập, Sass và Angular. Người dùng cho phép lưu riêng quyền đọc sáu lớp đã ghim phiên bản trên máy demo, giữ nguyên B01. Bước tiếp theo khi người dùng sẵn sàng là nghiệm thu B06.9 trên trình duyệt theo báo cáo, cùng kiểm tra lại B04.2 và B05.3. Chưa mở web hoặc cảnh 3D.
- **B06.6 đã hoàn thành ngày 15/12.** [Báo cáo và lệnh tái lập](evaluation/reports/B06.6.md). Đạt 28/28 kiểm thử riêng trong 436/436 toàn bộ. Giữ mục tiêu riêng và so sánh 10, 15, 20 m. S0031 dẫn đầu theo tổng ở cả ba ngưỡng. Với hành lang cố định 10 m, S0098 dẫn đầu tại 10 m và S0002 tại 15, 20 m. Đã dùng quyền đọc tạm thời.
- **T23.3 chờ [nhãn đã duyệt](evaluation/benchmarks/intent_en_v1/README.md)** cho 120 câu phát triển và 12 câu giữ riêng. Không đưa câu giữ riêng vào prompt. T23.3 và T36a không chặn demo. T04 vẫn phụ trách adapter tổng quát. Boundary chỉ có `fid` nội bộ, cần ID theo nguồn và phiên bản. Với roads dùng `seg_id`. Giữ CRS và thuộc tính gốc.
- **Nguồn cần lưu ý.** Danh sách 31 điểm đến lấy từ bản main cũ. Bản feature-update thiếu tệp đó. Kiểm tra lại checksum và ID khi chuẩn bị [EXP-001](ARCHITECTURE.md#7-ca-kiểm-chứng-xuyên-suốt-đầu-tiên).

## 0. Nền tảng đã kiểm tra

- [x] T00a — Xác định trách nhiệm AI, backend, frontend và luồng dữ liệu trong ARCHITECTURE.md.
- [x] T00b — Lập danh sách công việc, luồng cập nhật tiến độ và nguyên tắc làm việc.
- [x] T00c — Tạo thư mục theo kiến trúc, đối chiếu tên và liên kết tài liệu.
- [x] T01 — Python 3.12.3, uv 0.13.7, pytest 9.2.0. Đã kiểm tra import từ `src/geospatial_ai/`, lockfile và 20 gói tương thích. Dùng `uv sync --locked --python 3.12` và `uv run --locked pytest -q`. Chờ team chốt quản lý Git trước khi tạo repo lồng.
- [x] T02 — [Kiểm kê bảy tệp](docs/qtsc-inventory.md). SHA-256 khớp với `sha256sum`. SQLite xác nhận số dòng, CRS của 5 GeoPackage và 31/31 điểm đến ghép duy nhất. Dùng `seg_id` cho 121 đoạn đường vì `id` chỉ có 118 giá trị riêng. Nguồn bãi xe ghi OpenStreetMap, ODbL, 28/10/2026. Chất lượng hình học chưa xác nhận độ đầy đủ ngoài thực địa.
- [x] T03 — [CanonicalDataSchema v1.0](src/geospatial_ai/schemas/canonical.py). Đạt 28/28 [ca kiểm thử](tests/test_canonical.py), gồm điểm, tuyến, vùng, Z, CRS và thiếu đơn vị. Kiểm tra thêm trên 6 lớp QTSC bằng cách ghi và đọc lại JSON. Cả 1.199 đối tượng giữ nguyên tọa độ, ID nguồn và CRS. Chưa kiểm chứng ánh xạ thuộc tính nghiệp vụ.

## 1. AI-first

Đã có phần hiểu yêu cầu và hỏi lại tại mục 1.1. Ưu tiên nối phần này với GIS và bản đồ ở mục 1.2. Sau demo, tiếp tục các task còn mở theo phụ thuộc. Các mục 1.3 trở đi mô tả phạm vi đầy đủ của sản phẩm.

### 1.1. Hiểu yêu cầu và chuẩn bị bộ kiểm thử

- [x] T22 — [GeoIntentSchema v1.0](src/geospatial_ai/schemas/geo_intent.py) và [6 mẫu tiếng Việt](tests/fixtures/geo_intent_vi.json) tách thông tin đã nói, giả định và điểm chưa rõ. Giữ 50 cây tại QTSC, để trống chỉ số chưa chọn, có ca trạm sạc, tuyến ống, bãi xe, thiếu khu vực và ưu tiên xung đột. [35/35 ca kiểm thử](tests/test_geo_intent.py) đạt với `uv run --locked --offline pytest -q tests/test_geo_intent.py`, gồm ca hồi quy từ chối trích 5 từ 50.
- [x] T35a — Chuẩn bị [bộ đánh giá v1.2](evaluation/benchmarks/intent_vi_v1/README.md) trước T23. Giữ mã D01–D12 từ v1.1 và 12 câu giữ riêng.
  - [x] T35a.1 — [Phân loại](evaluation/benchmarks/intent_vi_v1/COVERAGE.md) theo ba năng lực, lĩnh vực và bốn dạng thử thách. Phân biệt phạm vi thiết kế với nhãn ý định đã xác nhận.
  - [x] T35a.2 — Ma trận có 30 câu Discover Insights, 60 câu Evaluate Proposal và 30 câu Spatial Optimization. Kiểm tra đủ 6 câu cho mỗi EP01–EP10.
  - [x] T35a.3 — Lập [60 tình huống](evaluation/benchmarks/intent_vi_v1/scenarios.csv) với ID duy nhất từ D01 tới D60.
  - [x] T35a.4 — [120 câu](evaluation/benchmarks/intent_vi_v1/dev.jsonl) có hai biến thể mỗi nhóm. Đã đối chiếu với bản Markdown, giữ nguyên 24 dòng đầu.
  - [x] T35a.5 — [Hướng dẫn gán và duyệt nhãn](evaluation/benchmarks/intent_vi_v1/ANNOTATION.md) nêu cách xử lý câu mơ hồ, thiếu tham số, xung đột và nguồn xác nhận. Chưa có nhãn đã duyệt.
  - [x] T35a.6 — Lệnh `.venv/bin/python -B -m evaluation.benchmarks.intent_vi --similarity` không phát hiện trùng sau chuẩn hóa hoặc lẫn nhóm. Không có cặp chéo đạt ngưỡng 0,70 trong 1.440 so sánh. Giữ 5 cặp gần giống có chủ đích trong tập phát triển.
  - [x] T35a.7 — Chốt mã băm đầu vào v1.2, ma trận và tập giữ riêng. [Kiểm thử T35a](tests/test_intent_benchmark.py) đạt. `--require-reviewed` từ chối đúng với 132/132 câu chưa xác nhận.
- [x] T35a.EN — [Bộ tiếng Anh](evaluation/benchmarks/intent_en_v1/README.md) thay bộ tiếng Việt cho T23 trở đi. 60 tình huống D01–D60 và 12 câu giữ riêng. Đã kiểm tra phân tập, trùng lặp và ma trận 30/60/30.
- [ ] T23 — [Intent Parser](src/geospatial_ai/agents/intent.py) và đánh giá tiếng Anh.
  - [x] T23.1 — [Baseline](evaluation/baselines/keyword.py), parser theo quy tắc, giao diện nhận JSON từ model và [kiểm thử nhiều lượt](tests/test_english_intent.py). Kiểm tra giữ đúng số lượng, phạm vi, mục tiêu và giới hạn.
  - [x] T23.2 — [Chương trình so sánh](experiments/intent_dev.py) và [chỉ số](evaluation/metrics/intent.py). Cả hai phương pháp trả 120/120 bản ghi đúng schema. Kiểm tra phép tính qua ca giả lập riêng.
  - [ ] T23.3 — Khi đủ nhãn do con người xác nhận, chạy `.venv/bin/python -m experiments.intent_dev --score` để đánh giá ý định, tham số, đơn vị, hỏi lại và nhất quán từng cặp. Ghi số liệu và phân tích ca sai.
- [x] T23a — [GoalDecomposition v1.0](src/geospatial_ai/schemas/goal.py) và [luồng hỏi lại](src/geospatial_ai/agents/goals.py). Đề xuất diện tích vỉa hè được che nắng hoặc số người-phút trong bóng mát, nêu dữ liệu và thời gian riêng. [24 ca kiểm thử](tests/test_goal_decomposition.py) đạt, gồm hai mục tiêu cạnh tranh, câu phủ định, trường hợp chưa chọn và khoảng thời gian không hợp lệ. [Lệnh tái lập](evaluation/reports/T23a.md).

### 1.2. PoC hướng B

**Mốc demo đầu tiên sau B04** là chọn điểm A trên bản đồ, xem vùng xung đột và khoảng cách đến đối tượng liên quan, chuyển sang điểm B rồi đối chiếu hai kết quả. Dùng câu hỏi tiếng Anh “Can I install a utility pole here?” hoặc chọn thao tác trực tiếp. Nếu chưa chọn điểm, yêu cầu người dùng chọn trên bản đồ.

- [x] T08a — [DatasetRequirementSchema v1.0](src/geospatial_ai/schemas/dataset.py), [ánh xạ từ mục tiêu](src/geospatial_ai/agents/datasets.py) và [catalog JSON](src/geospatial_ai/semantic/catalog.py). Đạt [30 ca kiểm thử](tests/test_dataset_catalog.py) về vai trò, hình học, trường, đơn vị, CRS, phạm vi, thời gian, chất lượng, nguồn, phiên bản và quyền. Thiếu dữ liệu người đi bộ chỉ chặn chỉ số người-phút. Trụ điện yêu cầu tuyến hạ tầng, ranh giới và công trình. Kết quả truy vấn không tiết lộ lớp ngoài quyền.
- [x] B01 — [Tạo bộ demo QTSC cục bộ](experiments/prepare_qtsc_demo.py) từ các nguồn T02, tách riêng tuyến hạ tầng mẫu theo 101 đoạn đường. [9 kiểm thử](tests/test_qtsc_demo.py) đạt về ID, CRS, hình học, độ phủ, nguồn, phiên bản, trạng thái, quyền và ca trong vùng, ngoài vùng, thiếu dữ liệu. [Báo cáo B01](evaluation/reports/B01.md).
- [x] B02 — [Đánh giá điểm bằng Python](experiments/evaluate_pole.py) với [quy tắc demo](configs/pole_demo_rules.json). Trả khoảng cách theo mét đến tuyến và công trình, vùng đệm, ngưỡng, ID, hình học bằng chứng và trạng thái từng điều kiện. [35 kiểm thử](tests/test_pole.py) đạt, gồm ca tính tay trong, ngoài, đúng ngưỡng và đối chiếu QTSC. 3D trả `unknown`.
- [x] B03 — [FastAPI POST /analyze](src/geospatial_ai/api/app.py) nối T23 và thao tác có cấu trúc với B02. [33 kiểm thử](tests/test_api.py) đạt gồm thiếu điểm, đầu vào sai, mất lớp, quyền, CORS và đối chiếu B02. Đo trong EPSG:32648, trả GeoJSON WGS84 theo kinh độ, vĩ độ. [Báo cáo B03](evaluation/reports/B03.md).
- [ ] B04 — Tích hợp với Angular và ArcGIS trong phạm vi được giao. Chọn hoặc di chuyển điểm, hiển thị vùng đệm, đường đo, đối tượng liên quan và danh sách insight. Chọn insight để làm nổi bật đúng geometry. Thử điểm mới ngoài bộ mẫu, đối chiếu A/B với B02 và kiểm tra phản hồi cũ không ghi đè lựa chọn mới. Lưu bằng chứng chạy trên web.
  - [x] B04.1 — [Panel Angular](../src/app/features/spatial-insights/spatial-insights.component.ts), client B03 và GraphicsLayer tạm. Đạt [kiểm tra ngoại tuyến](../scripts/test-spatial-insights.cjs) với B03 trong bộ nhớ và SceneView giả lập. Đã đối chiếu A/B với B02.
  - [ ] B04.2 — Kiểm tra trên trình duyệt theo [danh sách nghiệm thu](evaluation/reports/B04.md), ghi nhận kết quả và xử lý lỗi thực tế trước khi đóng B04.

**Sau mốc đầu**, dùng lại API, lớp bằng chứng và bản đồ cho ba năng lực. Nêu phạm vi dữ liệu demo một lần, cho xem nguồn khi cần. Có thể tạo dữ liệu đầu vào còn thiếu. Mọi con số và đề xuất phải truy được về phép tính.

- [ ] B05 — Hoàn thiện Evaluate Proposal cho ca điểm. Tìm vị trí thay thế gần điểm gốc trong vùng được phép, kiểm tra lại cùng quy tắc và so sánh trực quan. Thử “Why this location?” và “Find a better spot nearby.” Dùng liên kết ngữ nghĩa và danh sách công cụ giới hạn. LLM tùy chọn qua dịch vụ, giữ luồng theo quy tắc khi không có khóa. Kiểm tra giải thích bám bằng chứng, hỏi lại khi mơ hồ và báo rõ khi không tìm thấy ứng viên.
  - [x] B05.1 — [Phân loại câu hỏi](src/geospatial_ai/agents/pole_followup.py), giải thích theo bằng chứng, [tìm điểm và kiểm tra lại](src/geospatial_ai/optimization/pole.py). Đã đối chiếu duyệt lưới độc lập, ca thiếu dữ liệu, mơ hồ, không có điểm và lỗi model.
  - [x] B05.2 — Nối FastAPI và Angular, so sánh hai vị trí, chuyển điểm đang chọn và thay lớp bằng chứng. [Kiểm tra ngoại tuyến](evaluation/reports/B05.md) đạt.
  - [ ] B05.3 — Nghiệm thu cùng B04.2 trên trình duyệt. Xác nhận hai dấu vị trí, đường nối, thông số trước/sau, thao tác đổi lựa chọn, reset và đóng panel.
- [ ] B06 — [Discover Insights trên vùng người dùng chọn](#b06-discover-insights). Quét lớp bãi xe và công trình, đo phần giao và xếp hạng theo diện tích chồng lấn. Chọn một phát hiện để xem vùng giao và nguồn. Đổi phạm vi để kiểm tra danh sách cập nhật. Đối chiếu ca có giao, chỉ chạm biên, không giao và thiếu lớp. Phần giao là dấu hiệu cần xem xét.
- [x] B07 — Spatial Optimization cho 50 cây. Hỏi rõ mục tiêu và thời gian qua T23a. Với diện tích vỉa hè được che nắng, chuẩn bị lớp mẫu còn thiếu, lọc ứng viên, so sánh phương án với hiện trạng và một cách phân bổ đối chứng. Hiển thị bóng mát tăng thêm trên bản đồ, tránh đếm trùng. Thử đổi số cây, thiếu vị trí và thiếu dữ liệu cho chỉ số người-phút. Ghi rõ giới hạn của kết quả. [Nghiệm thu demo cục bộ B07.7](evaluation/reports/B07.7.md).
  - [x] B07.1 — Xác nhận tìm vị trí mới, số cây, phạm vi, chỉ số và thời gian qua T23a. Tra metadata T08a trong phạm vi quyền đã cấp. [Bằng chứng B07.1](evaluation/reports/B07.1.md) · Đã kiểm tra cả hai nhánh mục tiêu, giới hạn số cây và thiếu dữ liệu người đi bộ.
  - [x] B07.2 — Kiểm kê dữ liệu và chuẩn bị bộ mẫu riêng. Ghi nguồn, phiên bản, trạng thái, quyền và giả định cho vỉa hè, công trình, tán cây hiện có và dự kiến, vị trí mặt trời và vùng có thể khảo sát trồng cây. Kiểm tra CRS, đơn vị, thời gian, ID và độ phủ. Giữ chặn nhánh người-phút nếu thiếu số người theo đoạn và thời gian. [Bằng chứng B07.2](evaluation/reports/B07.2.md) · Khớp 5/5 đầu vào bóng mát và 5/6 đầu vào người-phút. Chưa xác nhận số vị trí trồng.
  - [x] B07.3 — Sinh và lọc vị trí ứng viên. Phân biệt đủ điều kiện trong kịch bản demo, bị loại và chưa xác minh. Ghi lý do và kiểm tra khoảng cách giữa các cây. Thử thiếu 50 vị trí, không tự hạ yêu cầu. [Bằng chứng B07.3](evaluation/reports/B07.3.md) · Đủ 50 điểm theo giả định demo, đã thử thiếu điểm và trường hợp chưa tìm được nhóm phù hợp.
  - [x] B07.4 — Tính bóng đổ theo thời điểm, hợp bóng hiện có và bóng đề xuất trước khi đo phần tăng thêm trên vỉa hè. Đối chiếu ca tính tay, vùng chồng nhau và phần ngoài vỉa hè. [Bằng chứng B07.4](evaluation/reports/B07.4.md) · Đã kiểm tra ba thời điểm và đối chiếu 106 đoạn vỉa hè mô phỏng.
  - [x] B07.5 — Tối ưu trên cùng tập hợp lệ và số cây. So với hiện trạng, phân bổ ngẫu nhiên có seed và Greedy. Đối chiếu duyệt hết tập nhỏ, đồng hạng, đổi số cây và kiểm tra lại điều kiện cả phương án. [Bằng chứng B07.5](evaluation/reports/B07.5.md) · Khớp 500/500 bài toán nhỏ, kiểm tra lại khoảng cách và hợp bóng cho các nhóm đủ số cây.
  - [x] B07.6 — Nối API tính toán và panel Angular với bản đồ. Cho chọn vị trí, xem phần bóng tăng thêm, so sánh kịch bản và thay đổi số cây. Kiểm thử phản hồi trễ, đổi quyền, reset và hồi quy ngoại tuyến. [Bằng chứng B07.6](evaluation/reports/B07.6.md) · Đạt trên FastAPI trong bộ nhớ và bản đồ giả lập.
  - [x] B07.7 — Nghiệm thu trực quan trên trình duyệt khi người dùng sẵn sàng. Đối chiếu lớp bản đồ, chỉ số, nguồn và giới hạn của từng kịch bản. [Đã kiểm tra ngày 16/12 trên Chromium và SceneView cục bộ](evaluation/reports/B07.7.md).

#### B08 Energy & Carbon Discovery

Phạm vi chỉ gồm khám phá và cảnh báo bằng dữ liệu giả lập. Giữ Energy Scenario độc lập. Không tích hợp IoT, MQTT, tối ưu, đề xuất giảm phát thải hay dự báo cháy hoặc ngập trong B08.

- [x] B08.1 — [Tạo bảng theo Building ID](evaluation/reports/B08.1.md), xác minh quyền, đơn vị, phiên bản, liên kết và phép tính.
- [x] B08.2 — [Xếp hạng, lọc và cảnh báo theo ngưỡng điện và CO₂ độc lập](evaluation/reports/B08.2.md). Phân biệt mức cao theo ngưỡng với bất thường theo thời gian.
- [x] B08.3 — [Tích hợp Discover và kiểm tra ngoại tuyến](evaluation/reports/B08.3.md). Hiển thị ngày, mức, số đo, hạng và ngưỡng. Không hiện nhãn “Simulated” trong luồng B08, giữ nguồn trong metadata nội bộ.
  - [ ] Kiểm tra trực quan B08.3 trên SceneView thật khi người dùng sẵn sàng mở web và 3D.
- [x] B08.4 — [Kết nối Ask AI cho tra cứu và phát hiện, xử lý câu hỏi vượt phạm vi](evaluation/reports/B08.4.md). Đã kiểm tra ngoại tuyến.
  - [ ] Khi được phép mở web, kiểm tra nút chuyển từ Ask AI sang Discover, bộ lọc và camera trên SceneView thật.
- [x] B08.5 — [Mở rộng bộ đánh giá AI06 và kiểm tra hồi quy](evaluation/reports/B08.5.md) với `--with-energy`. Điểm trên bộ phát triển, chưa có nhãn độc lập.

#### B06 Discover Insights

**Đã xong B06.1–B06.8 và B06.10 trong phạm vi ngoại tuyến. B06.9 còn chờ nghiệm thu trên trình duyệt.** Mục tiêu demo là giúp người quản lý trả lời “What am I missing in this area?”, “Where should I act first?” và “Why did the ranking change?”. Điểm nhấn đề xuất là kết hợp nhiều lớp và kiểm tra độ nhạy của thứ hạng. Người dùng có thể đổi vùng, mục tiêu hoặc ngưỡng rồi xem lại số đo, hình học và lý do.

**Thứ tự đề xuất** cho bản demo chính (P0) là B06.1 → B06.2 → B06.3 → B06.4 → B06.5 → B06.6 → B06.9. B06.7, B06.8 và B06.10 là phần mở rộng (P1). Giữ mã theo buổi brainstorm. Có thể điều chỉnh ưu tiên theo phản hồi của người dùng. Mỗi lần chỉ xử lý một task con và ghi bằng chứng kiểm thử bên cạnh task.

**Vùng chọn và dữ liệu**

- [x] B06.1 — **Area Selection & Data Discovery · P0.** Trong Python, định nghĩa yêu cầu quét toàn QTSC hoặc polygon WGS84 và đầu ra gồm vùng thực sự phân tích, lớp có thể dùng, phép phân tích khả dụng và lý do bị chặn. Đối chiếu T02 với catalog T08a, kiểm tra nguồn, phiên bản, CRS, trường ID, quyền và độ phủ. Thử toàn khu, vùng con, cắt biên, ngoài khu, polygon lỗi, thiếu lớp và ngoài quyền. Không lộ tên lớp bị hạn chế. Giữ ca trụ điện chạy như cũ. **Dừng sau hợp đồng, truy vấn dữ liệu và kiểm thử.** Để phép giao bãi xe, API và UI cho các bước sau. [Bằng chứng B06.1](evaluation/reports/B06.1.md) · 40/40 ca riêng và 300/300 toàn bộ đạt. Chưa tính giao bãi xe với công trình.

**Phân tích và bằng chứng**

- [x] B06.2 — **Spatial Conflict Discovery · P0.** Cắt bãi xe và công trình theo vùng, tính diện tích bãi xe giao với hợp các footprint để tránh đếm trùng. Trả m², tỷ lệ với mẫu số là phần bãi trong vùng, ID liên quan và hình học giao. Xếp hạng theo diện tích giao. Đối chiếu hình chữ nhật tính tay, chạm biên, giao một phần, footprint chồng nhau, không giao và thiếu lớp. Gắn nhãn cần xác minh. [Bằng chứng B06.2](evaluation/reports/B06.2.md) · 19/19 ca riêng và 319/319 toàn bộ đạt. API và UI còn ở B06.9.
- [x] B06.3 — **Spatial Gap Detection · P0.** Đo phần tim đường trong vùng nằm ngoài hợp các vùng đệm điểm cây. Trả tổng chiều dài, tỷ lệ, đoạn liên tục dài nhất và geometry theo `seg_id`. Phân biệt tổng nhiều đoạn với chiều dài liên tục. Kiểm tra cây ngoài vùng nhưng đủ gần mép, vùng đệm trùng, tuyến ngắn và thiếu dữ liệu cây. [Bằng chứng B06.3](evaluation/reports/B06.3.md) · 31/31 ca riêng và 350/350 toàn bộ đạt. Giữ hình học từng phần để B06.4 tính tiếp.
- [x] B06.4 — **Cross-layer Discovery · P0.** Kết hợp phần đường từ B06.3 với hành lang quanh các tuyến đi bộ demo. So sánh thứ hạng theo tổng chiều dài khoảng trống với thứ hạng theo phần gần tuyến đi bộ. Hợp các hành lang trước khi đo, thử tuyến trùng và thiếu tuyến. Nêu rõ mục tiêu, đơn vị, độ phủ và lý do đổi hạng. [Bằng chứng B06.4](evaluation/reports/B06.4.md) · 30/30 ca riêng và 380/380 toàn bộ đạt. Đã đối chiếu 121 đoạn bằng cách trừ lần lượt từng hành lang.
- [x] B06.5 — **Insight Ranking & Evidence · P0.** Chuẩn hóa phát hiện gồm ID, loại, phạm vi, chỉ số, đơn vị, tiêu chí xếp hạng, mức ưu tiên, nguồn, phiên bản, đối tượng liên quan, hình học bằng chứng, giới hạn và hành động tiếp theo. Tách mức quan trọng khỏi độ tin cậy. Xếp theo mục tiêu trong từng nhóm, xử lý đồng hạng nhất quán. Tránh so sánh trực tiếp m² với mét. Đối chiếu T27, T28, T32 và EP09 để dùng lại hợp đồng phù hợp. [Bằng chứng B06.5](evaluation/reports/B06.5.md) · 28/28 ca riêng và 408/408 toàn bộ đạt. Đã đối chiếu 1 phát hiện giao mặt bằng, 86 khoảng trống theo đoạn đường và 12 phát hiện gần tuyến.
- [x] B06.6 — **Insight Sensitivity · P0.** Giữ nguyên phạm vi, mục tiêu, dữ liệu và hành lang đi bộ. Chạy lại ở các bán kính cây 10, 15 và 20 m. Trả bảng trước/sau, các vị trí đổi hạng và giả định gây thay đổi. Thử thứ hạng ổn định, đảo hạng và đồng hạng. Chỉ kết luận tại các ngưỡng đã thử. [Bằng chứng B06.6](evaluation/reports/B06.6.md) · 28/28 ca riêng và 436/436 toàn bộ đạt. Đã đối chiếu 121 đoạn ở ba bán kính cho từng mục tiêu.

**Trình diễn và mở rộng**

- [ ] B06.9 — **Interactive Insight List & Map · P0.** Nối API quét vùng với panel Angular và SceneView sẵn có. Cho chọn toàn khu hoặc khoanh vùng, bấm “Discover Insights”, lọc theo nhóm, chọn insight để xem đúng phần giao hoặc đoạn đường, đổi mục tiêu và bán kính để tính lại. Kiểm tra GeoJSON WGS84, phản hồi đến trễ, vùng trống và reset. Tách kiểm thử ngoại tuyến khỏi nghiệm thu trình duyệt. Không làm hỏng `POST /analyze` cho trụ điện. [Bằng chứng B06.9](evaluation/reports/B06.9.md) · 13/13 ca API ban đầu. Đã đối chiếu 99 phát hiện và 140 đối tượng GeoJSON theo mặc định của API, 102 và 143 khi bật kiểm tra ranh giới trong panel. Còn chờ kiểm tra hiển thị, camera và tương tác trên SceneView thật.
- [x] B06.7 — **Opportunity Discovery · P1.** Từ khoảng trống có bằng chứng, đề xuất vùng nên khảo sát và dữ liệu còn thiếu. Cho chuyển vùng và mục tiêu sang Evaluate Proposal hoặc Spatial Optimization khi có công cụ tương ứng. Kiểm tra trường hợp thiếu điều kiện bắt buộc. [Bằng chứng B06.7](evaluation/reports/B06.7.md) · Chọn theo đúng vùng, mục tiêu, thứ hạng và bằng chứng. Đã kiểm tra 9 phần hình học ở 6 lượt quét. Chuyển bản nháp mới thử với công cụ giả lập. Giao diện thật chờ nghiệm thu cùng B06.9.
- [x] B06.8 — **Spatial Anomaly Detection · P1.** Bắt đầu với footprint cắt ranh. Đối chiếu ca hoàn toàn trong vùng, cắt biên, chạm biên và ngoài vùng. Nếu mở rộng sang bất thường thống kê, định nghĩa nhóm so sánh và kiểm chứng bằng dữ liệu đối chứng. [Bằng chứng B06.8](evaluation/reports/B06.8.md) · 3/3 mã và diện tích khớp đối chứng. Chỉ kiểm tra bất thường hình học. Đã thử bộ lọc, phần ngoài ranh và đích camera với SceneView giả lập. Chờ xem trực quan cùng B06.9.
- [x] B06.10 — **AI Explanation & Follow-up · P1.** Hỗ trợ “Why is this area ranked first?” và “What changes at 15 meters?”. Câu hỏi giải thích dùng bằng chứng của đúng lần chạy. Thay giả định phải gọi lại GIS. Kiểm tra thiếu bằng chứng, câu mơ hồ và quyền thay đổi. Giữ đường chạy không cần LLM. [Bằng chứng B06.10](evaluation/reports/B06.10.md) · 35 ca riêng đạt. Hỏi lý do giữ đúng lần quét, đổi bán kính tính lại và cập nhật bằng chứng. Đã kiểm tra với panel giả lập. Còn chờ thử trực quan cùng B06.9.

**Nguồn cần đối chiếu trước khi triển khai**

- [Kiểm kê T02](docs/qtsc-inventory.md) ghi nhận `../../clean/ready/` có boundary, 209 footprint, 121 đoạn đường và 697 điểm cây trong EPSG:32648. Dùng `roads.seg_id` vì `roads.id` trùng. `../../raw/parking.geojson` có 5 bãi xe trong EPSG:4326. Đọc dữ liệu web theo kinh độ, vĩ độ và chuyển về CRS mét trước khi tính diện tích hoặc chiều dài.
- Có 9 tệp `../public/pedestrians/routes/route-*.geojson` ở bản feature-update. Chúng nằm ngoài kiểm kê T02. Kiểm tra phiên bản, nguồn, quyền, CRS và độ phủ trước khi dùng. Tuyến demo không đo lưu lượng người đi bộ. Khoảng cách tới điểm cây không đo diện tích bóng mát.
- [Bộ B01](evaluation/reports/B01.md) chỉ có ranh giới, công trình và tuyến ngầm minh họa. [Adapter B01](src/geospatial_ai/adapters/qtsc_demo.py) giới hạn ở ba vai trò này. Dùng [catalog T08a](src/geospatial_ai/semantic/catalog.py) và cấu hình riêng cho lớp B06, không tự cấp quyền hoặc thay tệp đã ghim phiên bản của B01. Giữ dữ liệu gốc ở chế độ chỉ đọc.

**Kết quả khảo sát ngày 15/12/2026**

Các số dưới đây thuộc lần khảo sát trong bộ nhớ trước khi triển khai B06. Dùng để đối chiếu phương pháp. Đáp án chuẩn cho kiểm thử cần phép tính độc lập hoặc ca hình học tính tay. Chưa xác nhận thực địa.

- Bãi `way/1291242136` có khoảng 788,09 m² trên 2.555,88 m² giao với hợp 6 footprint B066, B067, B068, B069, B072 và B073 (30,83%). Đây là dấu hiệu cần đối chiếu hiện trạng và thời điểm dữ liệu. Ba footprint khác B102, B103 và B150 cắt ranh QTSC.
- Với toàn QTSC, cắt tim đường theo ranh, trừ hợp vùng đệm cây rồi lấy phần giao với hợp vùng đệm 10 m quanh 9 tuyến đi bộ demo. Đo tổng chiều dài theo từng `seg_id`. Hai bán kính là hai tham số độc lập. Lần thử dùng `quad_segs=64` cho vùng đệm.

| Bán kính cây | Đứng đầu theo tổng chiều dài ngoài vùng đệm cây | Đứng đầu theo phần gần tuyến đi bộ |
|---|---|---|
| 10 m | S0031 · 282,71 m | S0098 · 55,04 m |
| 15 m | S0031 · 271,73 m | S0002 · 34,65 m |
| 20 m | S0031 · 261,29 m | S0002 · 31,64 m |

Ở ngưỡng 10 m, S0031 (Đường số 16) có tổng khoảng trống lớn nhất nhưng 0 m nằm gần các tuyến demo đang có. Ưu tiên khảo sát thay đổi theo mục tiêu và độ phủ dữ liệu. Chưa có căn cứ kết luận S0031 không có người đi bộ.

Hoàn thành B01–B07 chỉ xác nhận những ca demo đã chạy. Tận dụng lại phần đã kiểm thử khi mở rộng T04–T41 và EP01–EP10. Giữ từng task đầy đủ ở trạng thái riêng đến khi đáp ứng tiêu chí của nó.

### 1.3. Tri thức và nguồn mẫu cho phạm vi đầy đủ

- [ ] T11a — Khai báo tối thiểu CapabilitySchema và RuleSchema cho `plan_only`. Mô tả ID, phiên bản, đầu vào, đầu ra, đơn vị và điều kiện. Kiểm tra phân biệt công cụ dự kiến, công cụ không tồn tại và công cụ đã gắn hàm thực thi.
- [ ] T09a — Xây ontology và đồ thị tri thức có phiên bản từ quan hệ mục tiêu → yếu tố → chỉ số → lớp, thuộc tính → công cụ. Kiểm tra đường liên kết và nguồn từng cạnh cho cây xanh và trạm sạc. Loại liên kết thiếu căn cứ khỏi tập đã xác nhận.
- [ ] T09 — Xây Semantic Linking và SemanticLinkSchema từ cụm từ tới khái niệm và đường liên kết T09a. So sánh tìm kiếm từ khóa với truy xuất ngữ nghĩa trên cùng nhãn. Đo tỷ lệ tìm đúng trong K kết quả đầu, lỗi ghép nhầm và khả năng từ chối khi mơ hồ.

### 1.4. Lập kế hoạch và đánh giá AI độc lập

- [ ] T24a — Từ chỉ số và liên kết đã chọn, lập danh sách dữ liệu, quy tắc, công cụ và mô hình ứng viên kèm lý do. Kiểm tra với catalog mẫu, phân biệt lớp bắt buộc và tùy chọn, loại công cụ không đáp ứng kiểu đầu vào.
- [ ] T24b — Phân tích dữ liệu thiếu, rỗng, lỗi thời, không đủ chi tiết hoặc không được phép dùng. Trả bước bị chặn, cách bổ sung, nguồn thay thế có thể dùng và ảnh hưởng tới chỉ số. Kiểm tra không tự thay lưu lượng người đi bộ bằng lưu lượng xe.
- [ ] T25 — Xây WorkflowSchema và bộ lập kế hoạch `plan_only`. Kiểm tra phụ thuộc, tham số, công cụ ngoài registry, thiếu đầu vào và chu trình bằng bộ kiểm tra độc lập với LLM. Kiểm thử không gọi hàm GIS, không tạo số liệu kết quả hoặc vị trí mới.
- [ ] T36a — Chạy phần AI của [EXP-002](ARCHITECTURE.md#8-exp-002--từ-câu-hỏi-trồng-cây-đến-phương-án) và ca trạm sạc. So sánh từ khóa, LLM thuần và LLM có catalog, đồ thị và bộ kiểm tra. Báo độ đúng ý định, độ phủ lớp bắt buộc, tỷ lệ hỏi lại đúng, tỷ lệ kế hoạch hợp lệ, lỗi thiếu bằng chứng, chi phí và độ trễ. Lưu các ca sai và đối chiếu ngưỡng T35a.

**Mốc bàn giao AI độc lập.** Lưu yêu cầu, phiên bản hợp đồng, kế hoạch có thể đọc bằng máy, bản giải thích cho người dùng và báo cáo T36a. Kiểm tra cả nhánh đủ metadata, nhánh hỏi lại và nhánh bị chặn. Việc đánh giá chất lượng khuyến nghị thực tế thuộc giai đoạn sau. Các task dữ liệu có thể phát triển độc lập theo hợp đồng khi cần.

## 2. Nối dữ liệu và công cụ thật

### 2.1. Nguồn và ánh xạ

- [ ] T04 — Xây adapter đọc GeoPackage và GeoJSON. Kiểm tra ID, CRS, lớp trống, geometry lỗi và tệp nhiều lớp.
- [ ] T05 — Xây Data Profiler. Đối chiếu metadata và thống kê với kết quả kiểm tra độc lập trên dữ liệu mẫu.
- [ ] T06 — Bổ sung adapter bảng CSV/Excel, kiểm tra liên kết ID trùng, thiếu và sai kiểu.
- [ ] T07 — Ánh xạ trường dữ liệu, mã, đơn vị và CRS theo phiên bản. Kiểm tra phát hiện schema nguồn thay đổi.
- [ ] T08 — Xây catalog thật theo dự án, vùng, thời gian, quyền và chất lượng qua giao diện T08a. Chạy lại cùng ca kiểm thử với nguồn thật và nguồn mẫu. Kiểm tra lớp trùng tên khác nghĩa.
- [ ] T10 — Thử AI gợi ý mapping. So sánh với khớp tên trường trên nhãn do người xác nhận, đo riêng lỗi đơn vị và tỷ lệ chấp nhận sai.

### 2.2. Tính toán GIS, quy tắc và thực thi

- [ ] T11 — Hoàn thiện registry theo T11a, gắn hàm thực thi thật và quy tắc có nguồn. Kiểm tra kiểu, phiên bản, đơn vị và từ chối chạy công cụ mới có khai báo.
- [ ] T12 — Triển khai khoảng cách, vùng đệm, giao cắt và chồng lớp. Đối chiếu các ca chạm biên, chồng lấn và khác CRS.
- [ ] T13 — Xây Rule Engine với `pass`, `review`, `fail`, `unknown`. Đối chiếu ca đúng ngưỡng, thiếu dữ liệu và cần chuyên gia. Lưu nguồn, phiên bản và ngày hiệu lực. Tách trạng thái quy tắc khỏi trạng thái thuộc tính T03.
- [ ] T14 — Phân tích mạng và vùng phục vụ. So sánh đường thẳng với khoảng cách theo mạng trên bộ mẫu có vật cản.
- [ ] T15 — Thống kê không gian, điểm nóng, ngoại lệ và tương quan. Kiểm tra với dữ liệu có mẫu hình đã biết và trường hợp đối chứng.
- [ ] T16 — Phân tích raster, 3D và kết nối mô phỏng theo từng ca riêng. Kiểm tra độ phân giải, mốc cao độ và nguồn dữ liệu.
- [ ] T24 — Kết nối T24a–T24b với catalog và registry thật để chọn dataset, quy tắc, công cụ và mô hình. Đo độ phủ dữ liệu bắt buộc, kiểm tra quyền và so sánh kế hoạch trước và sau khi thay nguồn mẫu trên ca tương đương.
- [ ] T26 — Thực thi `execute`, lưu dấu vết và chạy lại. Kiểm tra quyền ngay trước khi đọc, chặn nhánh phụ thuộc khi lỗi, thử lại, hủy và cô lập kịch bản. Đối chiếu cùng kế hoạch T25 giữa hai chế độ. Chỉ chạy công cụ đã tích hợp.

## 3. Tối ưu, phát hiện và bằng chứng dùng chung

- [ ] T17 — Đóng băng dữ liệu EXP-001 sau T02. Xác minh 31 ID, 465 cặp, quy tắc đếm và kết quả duyệt độc lập.
- [ ] T18 — Chạy Random có seed, xếp hạng đơn lẻ và Greedy trên cùng dữ liệu. Lưu điểm phủ, độ phân tán và thời gian.
- [ ] T19 — Giải Maximum Coverage, đối chiếu lời giải, ràng buộc và optimality gap với T17. Lưu trạng thái solver.
- [ ] T20 — Bổ sung P-Median, P-Center và bài toán số điểm phục vụ tối thiểu. Mỗi mô hình có ca kiểm chuẩn riêng.
- [ ] T21 — Phân bổ nguồn lực và ngân sách, đánh giá đa tiêu chí, Pareto và độ nhạy. Báo rõ trường hợp vô nghiệm hoặc thứ hạng đổi khi đổi giả định.
- [ ] T27 — Định nghĩa InsightSchema, liên kết kết quả với dữ liệu, đối tượng bản đồ, quy tắc và bằng chứng.
- [ ] T28 — Discover Insights về xung đột, khoảng trống dịch vụ, phân bố và sử dụng đất. Bắt đầu bằng ca bãi xe giao footprint.
- [ ] T29 — Discover Insights về cụm, ngoại lệ, tương quan, biến động, xu hướng, rủi ro và cơ hội. Kiểm tra cả ca thiếu dữ liệu lịch sử.

## 4. Evaluate Proposal

Mỗi dòng EP mô tả đầu vào, cách xử lý, đầu ra và phép kiểm tra. Các task EP dùng cùng hợp đồng với AI và có thể chạy bằng yêu cầu có cấu trúc. Kiểm thử engine bằng dữ liệu mẫu trước. T39 và T40 xác nhận tích hợp với backend và frontend. T30 nghiệm thu luồng engine sau khi có các phần bên dưới.

### 4.1. Proposal Creation

- [ ] EP01a — Định nghĩa ProposalSchema với tham số theo loại. Từ điểm, tuyến, vùng hoặc mô hình 3D tạo đề xuất có ID và phiên bản. Kiểm tra sai loại hình học, thiếu kích thước, hướng, CRS hoặc mốc cao độ 3D.
- [ ] EP01b — Từ đối tượng hiện hữu và hành động tạo mới, sửa, di dời, mở rộng hoặc tháo dỡ, sinh lớp thay đổi riêng. So sánh trước và sau, kiểm tra ID gốc, xung đột phiên bản và dữ liệu gốc còn nguyên.

### 4.2. Spatial Conflict Detection

- [ ] EP02a — Từ đề xuất và lớp hiện trạng, dùng giao cắt, vùng đệm và chồng lớp để xuất ID, phần giao và mức nghiêm trọng theo quy tắc. Đối chiếu ca chạm biên, nằm trong và giao một phần.
- [ ] EP02b — Từ hình học 3D, độ sâu và khoảng hiệu lực, kiểm tra giao thể tích, hạ tầng ngầm và quy hoạch tương lai. So sánh cùng mặt bằng nhưng khác cao độ, khác thời gian và thiếu mốc đứng. Thiếu Z phải ghi giới hạn 2D.

### 4.3. Spatial Relationship Analysis

- [ ] EP03a — Từ đề xuất và đối tượng xung quanh, tính khoảng cách thẳng, khoảng cách theo mạng và khả năng kết nối. Đối chiếu với mạng nhỏ tính tay có đường một chiều, vật cản và đỉnh bị cô lập.
- [ ] EP03b — Từ quan hệ liên lớp đã xác nhận, truy đường phụ thuộc trực tiếp và gián tiếp giữa tài sản, dịch vụ và nơi sử dụng. Kiểm tra đồ thị có vòng, nhiều đường tới cùng đối tượng và ca gần nhau nhưng không kết nối.

### 4.4. Constraint and Rule Validation

- [ ] EP04a — Từ loại đề xuất, địa bàn và ngày đánh giá, chọn bộ quy tắc có nguồn, phiên bản, hiệu lực, đơn vị và độ bắt buộc. Đối chiếu cùng công trình ở hai vùng hoặc hai thời điểm. Nêu rõ quy tắc xung đột.
- [ ] EP04b — Áp T13 cho chiều cao, mật độ, hệ số sử dụng đất, khoảng cách, hành lang, mục đích sử dụng và địa hình theo cấu hình. Xuất số đo, ngưỡng, căn cứ và bốn trạng thái. Kiểm tra đủ bốn trạng thái và trường hợp ưu tiên cao nhưng vi phạm bắt buộc.

### 4.5. Impact Assessment

- [ ] EP05a — Định nghĩa EvaluationResultSchema. Từ hiện trạng và kịch bản cùng phạm vi, trả chỉ số trước, sau, chênh lệch, đơn vị, hình học ảnh hưởng và nguồn. Đối chiếu kịch bản không đổi cho chênh lệch bằng 0. Thiếu số liệu phải tách khỏi giá trị 0.
- [ ] EP05b — **Hạ tầng và vận hành.** Dùng vùng giao, mạng phụ thuộc và lịch thi công để lập danh sách tài sản, dịch vụ và khoảng gián đoạn trực tiếp hoặc dây chuyền. Kiểm tra đóng một đoạn mạng có và không có đường dự phòng.
- [ ] EP05c — **Môi trường và quy hoạch.** Chồng lớp sử dụng đất, cây xanh, mặt nước và bề mặt thấm. Mô phỏng bóng đổ theo thời gian từ hình học có cao độ. Đối chiếu diện tích chuyển đổi, vùng bóng chồng nhau và ca khối đơn giản có lời giải độc lập.
- [ ] EP05d — **Giao thông và con người.** Từ mạng, lưu lượng và phân bố người theo thời gian, đo thay đổi vùng tiếp cận, thời gian đi, tải và người hưởng lợi hoặc bị ảnh hưởng. Kiểm tra vùng giao không đếm lặp. Thiếu mô hình lưu lượng phải ghi giới hạn dự báo.
- [ ] EP05e — **Kinh tế.** Kết hợp khối lượng, đơn giá và thời gian để tính chi phí, tài nguyên và giá trị khai thác theo giả định. Đối chiếu bảng tính độc lập, thay đơn giá và thử thiếu đơn vị tiền hoặc kỳ tính.

### 4.6. Suitability Analysis

- [ ] EP06a — Từ quy tắc bắt buộc và vùng xét, lập ba lớp vị trí đủ điều kiện, bị loại và chưa xác minh. Kiểm tra diện tích, tính loại trừ và lý do từng vùng. Giữ mọi vi phạm ngay cả khi có điều kiện khác chưa biết.
- [ ] EP06b — Chuẩn hóa tiêu chí tăng hoặc giảm theo cấu hình, tính điểm đa tiêu chí (MCDA) với trọng số người dùng chọn. Xuất bản đồ và bảng đóng góp. So với bảng tính tay và thử đổi trọng số, tiêu chí hằng, giá trị thiếu và tổng trọng số bằng 0.

### 4.7. Alternative Location Recommendation

- [ ] EP07a — Từ vùng tìm kiếm và mặt nạ EP06a, sinh điểm, hướng tuyến và vùng ứng viên theo loại đề xuất. Lưu phương pháp, độ phân giải, seed nếu cần và lý do loại. Kiểm tra biên, tuyến đứt, vùng không đủ diện tích và tập rỗng.
- [ ] EP07b — Từ ứng viên và mục tiêu, tối ưu và xếp hạng tối đa K phương án khác biệt. Kiểm tra lại ràng buộc từng phương án và cả tập, trả lý do, lợi ích, hạn chế và dữ liệu cần xác minh. So với duyệt tập nhỏ, kiểm tra đồng hạng, phương án trùng và thiếu phương án hợp lệ.

### 4.8. What-if and Scenario Comparison

- [ ] EP08a — Tạo ScenarioSchema từ phiên bản gốc và thay đổi vị trí, kích thước, số lượng, chiều cao, hướng tuyến, ngân sách, phạm vi, thời gian hoặc ưu tiên. Kiểm tra hai nhánh độc lập, khôi phục và tái lập cùng phiên bản.
- [ ] EP08b — Tính lại các bước bị ảnh hưởng theo đồ thị phụ thuộc. Xuất lớp chênh lệch và bảng chi phí, hiệu quả, rủi ro, lợi ích so với mốc chung. So với chạy lại toàn bộ và cảnh báo khi dùng chỉ số hoặc phiên bản không tương thích.

### 4.9. Proposal Insight List

- [ ] EP09a — Từ kết quả đã kiểm tra, tạo InsightSchema gồm tên, loại, vị trí, mức quan trọng, phạm vi, độ tin cậy có căn cứ, bằng chứng và hướng xử lý. Kiểm tra mỗi số liệu truy được về đúng đối tượng và lần chạy. Phân biệt mức nghiêm trọng với độ tin cậy.
- [ ] EP09b — Liên kết từng insight với ID, hình học, thuộc tính và đối tượng liên quan cho bản đồ 2D và 3D. Kiểm tra lọc, xếp hạng và chọn lại đúng đối tượng sau khi đổi kịch bản, kể cả đối tượng bị hạn chế quyền.

### 4.10. AI Explanation and Decision Support

- [ ] EP10a — Từ câu hỏi và bằng chứng đã cấp quyền, giải thích yếu tố ảnh hưởng lớn nhất, lý do chưa phù hợp và dữ liệu cần bổ sung. Đối chiếu số liệu với kết quả gốc và kiểm tra trả lời khi thiếu bằng chứng. Phân biệt tương quan với nguyên nhân.
- [ ] EP10b — Từ lượt hỏi tiếp, giữ đúng dự án và phiên bản, phân biệt hỏi lý do với đổi vị trí, ngân sách hoặc mục tiêu. Lập lại kế hoạch khi cần, so sánh phương án mới với cũ. Kiểm tra nhiều lượt, đổi quyền và tránh dùng kết quả cũ cho yêu cầu mới.

## 5. Ghép luồng sản phẩm

- [ ] T31 — Tích hợp Spatial Optimization và What-if từ EP06–EP08. So sánh hiện trạng, phương án người dùng và phương án thay thế trên cùng tiêu chí. Kiểm tra cả yêu cầu chưa có vị trí ban đầu.
- [ ] T32 — Dùng chung Insight List cho Discover Insights và EP09. Kiểm tra phân loại, nhóm, xếp hạng, bộ lọc, trạng thái xử lý và liên kết bản đồ.
- [ ] T33 — Tích hợp EP10 với bộ lập kế hoạch AI và kết quả thật. Kiểm tra mọi số liệu có bằng chứng, xử lý câu hỏi tiếp theo và đề xuất bổ sung dữ liệu khi chưa thể kết luận.
- [ ] T30 — Nghiệm thu Evaluate Proposal trong engine. Đối chiếu đủ 4.1–4.10 với kết quả EP, T31–T33. Chạy từ câu hỏi và từ hình học, bao phủ điểm, tuyến, vùng, 3D và sửa đối tượng hiện hữu. Lưu báo cáo từng ca và các bước bị chặn, không đánh dấu hoàn thành chỉ vì có schema.
- [ ] T34 — Theo dõi thay đổi, phản hồi, lịch sử, cảnh báo, nhiệm vụ khảo sát và xuất báo cáo. Thống nhất chủ sở hữu từng thao tác với backend và frontend.

## 6. Kiểm chứng toàn hệ thống

- [ ] T35 — Tập hợp bộ benchmark theo từng tầng. Tách tập phát triển, đánh giá kín và khu vực địa lý giữ riêng. Kiểm tra rò rỉ giữa các tập.
- [ ] T36 — So sánh LLM thuần, LLM gọi công cụ và các phiên bản thêm schema, catalog, đồ thị tri thức, validator. Đo lỗi, chi phí và độ trễ trên cùng tập.
- [ ] T37a — Chạy [EXP-002](ARCHITECTURE.md#8-exp-002--từ-câu-hỏi-trồng-cây-đến-phương-án) từ câu hỏi trồng 50 cây đã làm rõ tới bản đồ đề xuất và giải thích. Kiểm tra dữ liệu, so sánh với hiện trạng, phương án người dùng, Random có seed và Greedy. Kiểm tra số cây, độ phủ tăng thêm, vi phạm, chênh lệch tối ưu trên tập nhỏ và ca không đủ vị trí. Báo riêng mẫu giả lập và dữ liệu QTSC đã xác minh.
- [ ] T37 — Đánh giá toàn luồng với câu hỏi tiếng Anh, kết quả GIS chuẩn và chuyên gia. Báo rõ giới hạn giữa kết quả mô hình và thực địa.

## 7. Tích hợp và tổng quát hóa

- [ ] T38 — Playground chạy cùng luồng với lõi phân tích. Tái lập EXP-001 và EXP-002 từ yêu cầu có cấu trúc và câu hỏi tự nhiên. Kiểm tra nhãn kế hoạch, mô phỏng và kết quả thật.
- [ ] T39 — Thống nhất API với backend. Kiểm tra FastAPI, quyền, phiên bản, tiến độ, lỗi và kết quả GeoJSON bằng kiểm thử hợp đồng.
- [ ] T40 — Phối hợp frontend tạo và chỉnh sửa đủ năm dạng đề xuất, điều chỉnh trọng số, chọn kịch bản, so sánh bản đồ và mở insight trên 2D/3D. Kiểm tra ID, thuộc tính, nguồn bằng chứng, bốn trạng thái và phần dữ liệu bị giới hạn.
- [ ] T41 — Chạy lại trên một dự án ngoài QTSC. Báo cáo phần dùng chung, cấu hình cần đổi và sai số theo khu vực.

## Mẫu bàn giao cuối ngày

Cập nhật phần bàn giao đầu file. Giữ kết quả kiểm tra quan trọng bên cạnh task tương ứng.

- Ngày làm việc và người thực hiện
- Task đã hoàn thành, đầu ra và bằng chứng kiểm tra
- Task đang mở, điểm dừng và lý do
- Quyết định còn thiếu hoặc phụ thuộc vào team
- Task tiếp theo, bước đầu tiên và điều kiện hoàn thành
