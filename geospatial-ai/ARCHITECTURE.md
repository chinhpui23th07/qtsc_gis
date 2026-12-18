# Spatial Insight Engine — Kiến trúc

**Phiên bản thiết kế 0.4 · 15/12/2026 · TMA GIS Lab**

Mọi chức năng sản phẩm sử dụng tiếng Anh cho đầu vào, lời hỏi lại, kết quả, giải thích, thông báo lỗi và giao diện. Trao đổi với người phát triển và bàn giao bằng tiếng Việt. [Bộ câu hỏi tiếng Anh](evaluation/benchmarks/intent_en_v1/README.md) áp dụng từ T23.

Tài liệu mô tả kiến trúc mục tiêu. Xem [TASKS.md](TASKS.md) để biết phần đã triển khai và [AGENTS.md](AGENTS.md) để biết cách làm việc.

## 1. Mục tiêu sản phẩm

Người quản lý có thể đi từ câu hỏi hoặc một hình vẽ trên bản đồ tới một quyết định có bằng chứng. Mỗi kết luận phải trả lời được câu hỏi nào đã đặt ra, dùng dữ liệu nào, tính bằng cách nào, ảnh hưởng đến ai và còn điều gì cần xác minh.

| Năng lực | Đầu vào | Đầu ra |
|---|---|---|
| Discover Insights | Vùng nghiên cứu, lớp dữ liệu và thời điểm | Danh sách phát hiện, đối tượng liên quan, mức ưu tiên, giới hạn dữ liệu |
| Evaluate Proposal | Hành động và hình học đề xuất, gồm điểm, tuyến, vùng, đối tượng hiện hữu hoặc mô hình 3D | Xung đột, trạng thái từng quy tắc, tác động so với hiện trạng, mức phù hợp và phương án thay thế |
| Spatial Optimization | Mục tiêu đo được, tập ứng viên, ngân sách và ràng buộc | Phương án khả thi, so sánh với mốc tham chiếu, đánh đổi và độ nhạy |

Ba năng lực dùng chung dữ liệu, công cụ và bằng chứng. Một phát hiện có thể mở đề xuất mới. Đề xuất có thể chuyển thành bài toán tối ưu. Người dùng cũng có thể bắt đầu trực tiếp ở bất kỳ bước nào.

### Thứ tự phát triển

**Hướng B ưu tiên một demo GIS tương tác trên web.** Tận dụng phần hiểu câu hỏi T22–T23a và làm [T08a rồi B01–B07](TASKS.md#12-poc-hướng-b). Mốc đầu tiên là người quản lý chọn một điểm, xem xung đột, dịch điểm và thấy số đo cùng đối tượng liên quan thay đổi. T23.3 và T36a vẫn dùng để đánh giá AI khi đủ điều kiện. Có thể triển khai demo trước hai mốc này.

```mermaid
flowchart LR
    A[Angular và ArcGIS] -->|Câu hỏi và hình học| B[FastAPI]
    B --> C[Lõi Python]
    C --> D[Catalog và quy tắc JSON]
    C --> E[GIS trên GeoJSON và GeoPackage]
    C -->|Bằng chứng và GeoJSON| B
    B -->|Insight và lớp bản đồ| A
```

Trong PoC, catalog, liên kết mục tiêu với lớp và quy tắc là cấu hình cục bộ có phiên bản. Dịch vụ chỉ đọc tập dữ liệu được phép trình diễn. Dùng lại schema và hàm Python hiện có. LLM nếu được cấu hình sẽ chạy qua dịch vụ, nhận ngữ cảnh được phép, trả ý định có kiểm tra hoặc giải thích bằng chứng. Khi thiếu khóa hoặc model lỗi, dùng parser theo quy tắc và mẫu giải thích tiếng Anh trong phạm vi hỗ trợ, hỏi lại khi chưa rõ.

Lớp mẫu được lưu riêng với trạng thái `simulated`. Có thể giới thiệu phạm vi một lần bằng “This demo combines QTSC data with illustrative layers.” Cho phép xem nguồn từng lớp. Mọi khoảng cách, vùng giao và thứ hạng phải tính được từ đầu vào. Chỉ dùng lại kết quả tính trước khi khớp hình học, tham số, thời điểm, CRS, quyền và phiên bản dữ liệu, quy tắc, công cụ. Thiếu chiều sâu hoặc mốc đứng thì chỉ báo quan hệ trên mặt bằng và giữ kiểm tra 3D ở `unknown`.

## 2. Ranh giới hệ thống

Engine là một ứng dụng Python dạng mô-đun trong `geospatial-ai/`. Lõi phân tích chạy được từ kiểm thử, notebook hoặc FastAPI. QTSC là bộ dữ liệu thử nghiệm đầu tiên. Mã đối tượng, tên lớp, đường dẫn và bộ quy tắc riêng của QTSC thuộc cấu hình dự án.

| Thành phần | Trách nhiệm |
|---|---|
| Angular và ArcGIS | Thu nhận câu hỏi, vùng chọn, hình học. Hiển thị lớp kết quả, bằng chứng và so sánh phương án. Xem [kiến trúc frontend](../ARCHITECTURE.md). |
| Backend của team khi tích hợp sản phẩm, dự kiến NestJS | Xác thực, quyền theo dự án, quản lý phiên bản dữ liệu, lưu lịch sử và chuyển tiếp yêu cầu. |
| Spatial Insight Engine | Kiểm tra dữ liệu, hiểu ý định, lập kế hoạch, phân tích GIS, tối ưu, xác minh và trả kết quả có thể truy xuất. |
| Chuyên gia nghiệp vụ | Xác nhận tiêu chí, đơn vị, quy tắc, sai số chấp nhận và trường hợp cần khảo sát. |

Bản feature-update có [panel Spatial Insights](../src/app/features/spatial-insights/spatial-insights.component.ts) gọi `POST /analyze` cho câu hỏi hoặc thao tác đánh giá một điểm. Dịch vụ trả câu hỏi làm rõ, lý do thiếu dữ liệu hoặc kết quả kèm ID lần chạy, số đo, quy tắc, đối tượng và GeoJSON. Các phép tính dùng chung đường thực thi với kiểm thử Python.

PoC chưa cần backend của team, cơ sở dữ liệu, hệ thống đăng nhập hay hạ tầng triển khai riêng. Danh sách nguồn cho phép ở máy chủ chỉ áp dụng cho demo cục bộ. T39–T40 phụ trách tích hợp sản phẩm đầy đủ.

## 3. Hai luồng xử lý

### Khi nhận một phiên bản dữ liệu

```mermaid
flowchart LR
    A[Nguồn GIS hoặc bảng] --> B[Adapter đọc dữ liệu]
    B --> C[Profiler đo đặc tính]
    C --> D[Đề xuất ánh xạ]
    D --> E{Kiểm tra ngữ nghĩa và đơn vị}
    E -->|Chưa rõ| F[Xác nhận ánh xạ]
    F --> D
    E -->|Đạt| G[Dữ liệu chuẩn và catalog]
```

Lưu phiên bản nguồn và ánh xạ đã xác nhận. Khi cấu trúc nguồn thay đổi, kiểm tra lại các ánh xạ bị ảnh hưởng. Ví dụ, trường `h` cần có bằng chứng về đơn vị trước khi ánh xạ sang `height_m`. Mã loại cây cần bảng mã để diễn giải thành loài.

### Khi người dùng yêu cầu phân tích

```mermaid
flowchart TD
    A[Câu hỏi hoặc hình học] --> B[GeoIntent]
    B --> C[Phân rã mục tiêu và liên kết ngữ nghĩa]
    C --> D{Đã rõ chỉ số và phạm vi?}
    D -->|Chưa| E[Hỏi lại] --> B
    D -->|Rồi| F[Đối chiếu catalog và danh mục công cụ]
    F --> G[Kiểm tra khoảng trống dữ liệu và lập kế hoạch]
    G --> H{Chế độ và điều kiện chạy}
    H -->|Chỉ lập kế hoạch| I[Trả kế hoạch và lý do]
    H -->|Thiếu điều kiện| J[Ghi phần bị chặn và cách bổ sung]
    H -->|Bước đủ điều kiện| K[GIS và quy tắc]
    K --> L[Đánh giá hoặc tối ưu]
    L --> M[Kiểm chứng kết quả và lưu bằng chứng]
    M --> N[Insight và giải thích trên bản đồ]
```

### AI liên kết câu hỏi với dữ liệu như thế nào?

1. **Hiểu yêu cầu.** Với “I want to plant 50 trees at QTSC to improve the walking experience.”, giữ nguyên số lượng, hành động và phạm vi. Phân biệt yêu cầu tìm vị trí mới với kiểm tra 50 điểm người dùng đã chọn.
2. **Phân rã mục tiêu (Goal Decomposition).** Đề xuất các cách đo như diện tích lối đi được che nắng hoặc số người-phút được che nắng. Hỏi lại nếu việc chọn chỉ số, thời điểm hoặc ưu tiên làm thay đổi phương án. Lưu riêng giả định và lựa chọn đã xác nhận.
3. **Liên kết ngữ nghĩa (Semantic Linking).** Tìm các khái niệm gần nghĩa, đối chiếu kiểu đối tượng, đơn vị, thời gian và phạm vi. Ontology định nghĩa loại khái niệm và quan hệ. Đồ thị tri thức (Knowledge Graph) lưu các liên kết có nguồn và phiên bản. Một đường liên kết được chấp nhận phải giải thích được tại sao cần từng lớp và phép tính.
4. **Tìm dữ liệu và công cụ.** Tra catalog trong phạm vi được phép và đối chiếu khai báo đầu vào của công cụ. Ví dụ, chỉ số người-phút cần cả bóng đổ trên lối đi theo thời gian và dữ liệu người đi bộ tương ứng. Lớp đường xe chạy chưa đủ để xác định phần dành cho người đi bộ.
5. **Phân tích dữ liệu thiếu (Data Gap Analysis).** Ghi yêu cầu nào thiếu, phạm vi ảnh hưởng, phương án bổ sung và sai lệch dự kiến nếu dùng dữ liệu thay thế. Chuyển sang chỉ số khác cần người dùng xác nhận. Không lấy dữ liệu mô phỏng để xác nhận điều kiện thực địa.

Cùng cơ chế đó, “Place charging stations to serve more people” có thể liên kết tới số người tiếp cận được theo mạng đường và thời gian di chuyển. Điều kiện kết nối điện được kiểm tra riêng. Quy tắc theo loại đề xuất thuộc cấu hình có nguồn.

### Hợp đồng giữa AI và GIS

- `plan_only` dùng catalog và danh mục công cụ mẫu có nhãn, hoặc metadata thật đã được cấp quyền. Kế hoạch có thể tham chiếu công cụ đã khai báo nhưng chưa triển khai. Trả về bước dự kiến, lý do, đầu vào còn thiếu và trạng thái sẵn sàng. Không gọi công cụ hoặc tạo số liệu, tọa độ đề xuất, điểm phù hợp hay kết luận đã đạt.
- `execute` yêu cầu bộ điều phối kiểm tra lại quyền, phiên bản, hợp đồng đầu vào, đơn vị, CRS và sự hiện diện của hàm thực thi. Chặn bước thiếu điều kiện cùng các bước phụ thuộc. Bước độc lập có thể chạy và phải ghi rõ phạm vi kết quả. Quyền thực thi do ứng dụng kiểm soát.
- Hai chế độ dùng chung schema có phiên bản. Catalog mô tả lớp theo ý nghĩa và kiểu, adapter mới biết đường dẫn và tên cột. Công cụ có ID ổn định và trạng thái triển khai do registry quản lý. Thay nguồn mẫu bằng nguồn thật phải chạy lại bộ kiểm thử hợp đồng. Nếu đổi cấu trúc, ghi phiên bản mới, cách chuyển đổi và ca hồi quy.
- Mỗi lượt hỏi tiếp gắn với dự án, đề xuất, kịch bản, phiên bản và lần chạy. Câu hỏi giải thích dùng bằng chứng hiện có. Đổi vị trí, mục tiêu hoặc trọng số tạo phiên bản mới. Chỉ dùng lại kết quả khi đầu vào, quyền, dữ liệu và công cụ còn tương thích.

### Evaluate Proposal

Các hàng sau dẫn tới task con và cách nghiệm thu. Người dùng có thể bắt đầu từ hình học đã chọn hoặc yêu cầu tìm phương án. Chỉ chạy các phép phân tích liên quan đến mục tiêu và loại đề xuất.

| Chức năng | Luồng xử lý và trách nhiệm |
|---|---|
| [4.1 Proposal Creation](TASKS.md#41-proposal-creation) | Frontend gửi điểm, tuyến, vùng, mô hình 3D hoặc tham chiếu đối tượng hiện hữu cùng hành động. `schemas/` kiểm tra kiểu, tham số và phiên bản. `orchestration/` tạo thay đổi trên bản sao kịch bản. |
| [4.2 Spatial Conflict Detection](TASKS.md#42-spatial-conflict-detection) | `spatial/` tìm giao cắt, chồng lấn, vi phạm khoảng cách trong mặt bằng, theo chiều sâu, thể tích và thời gian. Lưu hình học giao, ID và mức độ theo quy tắc. |
| [4.3 Spatial Relationship Analysis](TASKS.md#43-spatial-relationship-analysis) | `spatial/` trả khoảng cách, đường kết nối và chuỗi phụ thuộc giữa nhiều lớp. Ghi loại quan hệ để phân biệt khoảng cách thẳng và mạng. |
| [4.4 Constraint and Rule Validation](TASKS.md#44-constraint-and-rule-validation) | `rules/` chọn bộ quy tắc theo loại đề xuất, địa bàn và ngày hiệu lực. Trả trạng thái, ngưỡng, số đo, căn cứ và hành động cần làm cho từng điều kiện. |
| [4.5 Impact Assessment](TASKS.md#45-impact-assessment) | `spatial/` và công cụ mô phỏng đo thay đổi so với hiện trạng theo bảy nhóm. Tách đối tượng bị tác động trực tiếp, gián tiếp, dây chuyền và giả định của từng mô hình. |
| [4.6 Suitability Analysis](TASKS.md#46-suitability-analysis) | `rules/` lọc điều kiện bắt buộc trước. `optimization/` chuẩn hóa tiêu chí, áp trọng số, trả bản đồ phù hợp, bảng điểm thành phần và độ nhạy. |
| [4.7 Alternative Location Recommendation](TASKS.md#47-alternative-location-recommendation) | `spatial/` sinh điểm, tuyến hoặc vùng ứng viên. `optimization/` chọn các phương án khác biệt, kiểm tra lại ràng buộc, giải thích lợi ích, chi phí và dữ liệu còn thiếu. |
| [4.8 What-if and Scenario Comparison](TASKS.md#48-what-if-and-scenario-comparison) | `orchestration/` quản lý nhánh thay đổi và bước cần tính lại. `optimization/` so sánh các phương án với cùng mốc gốc, trả bảng và lớp chênh lệch. |
| [4.9 Proposal Insight List](TASKS.md#49-proposal-insight-list) | `insights/` xếp hạng phát hiện, liên kết mức quan trọng và độ tin cậy với bằng chứng. Frontend chọn phát hiện để mở geometry và đối tượng liên quan trên bản đồ 2D hoặc 3D. |
| [4.10 AI Explanation and Decision Support](TASKS.md#410-ai-explanation-and-decision-support) | `agents/` giải thích dựa trên bằng chứng của lần chạy được chọn. Khi người dùng đổi giả định, `orchestration/` lập kế hoạch mới, kiểm tra quyền và chạy lại phần bị ảnh hưởng. |

**Bốn trạng thái cho từng quy tắc** gồm `pass` khi đủ bằng chứng đạt, `review` khi có dữ liệu nhưng cần người có chuyên môn xét thêm, `fail` khi có bằng chứng vi phạm và `unknown` khi thiếu căn cứ. Không dùng điểm ưu tiên để bù điều kiện bắt buộc. Chỉ xác nhận phương án khả thi khi tất cả điều kiện bắt buộc áp dụng đều đạt. Vùng cần xác minh xuất hiện riêng trên bản đồ. Ví dụ, giao nhau trên mặt bằng mà thiếu độ sâu chỉ cho phép cảnh báo giao cắt 2D.

## 4. Sơ đồ mã nguồn và chiều phụ thuộc

Các đường dẫn trong bảng dưới đây tính từ `src/geospatial_ai/`.

| Thư mục | Trách nhiệm |
|---|---|
| `schemas/` | Các hợp đồng dữ liệu có phiên bản, kiểu và trạng thái dùng chung. |
| `adapters/` | Đọc GeoPackage, GeoJSON, CSV, API hoặc PostGIS. Tách chi tiết kết nối khỏi phép tính. |
| `ingestion/` | Profiler, schema mapper, kiểm tra chất lượng và chuẩn hóa. |
| `semantic/` | Catalog, ontology, quan hệ mục tiêu – dữ liệu – công cụ và truy xuất ngữ nghĩa. |
| `agents/` | Kết nối LLM, hiểu câu hỏi, làm rõ yêu cầu, đề xuất kế hoạch và diễn giải kết quả. |
| `orchestration/` | Đăng ký công cụ, phân giải dữ liệu, chọn mô hình, kiểm tra và chạy đồ thị phụ thuộc. |
| `spatial/` | Hình học, raster, mạng, thống kê không gian, phân tích 3D và kết nối mô phỏng. |
| `rules/` | Đánh giá quy tắc bắt buộc, tiêu chí ưu tiên và điều kiện chưa xác minh. |
| `optimization/` | Xây dựng bài toán, giải, so sánh phương án, phân tích độ nhạy. |
| `validation/` | Kiểm tra đầu ra từng lần chạy, ràng buộc, đơn vị và bằng chứng. |
| `insights/` | Tạo, nhóm, xếp hạng phát hiện và liên kết bằng chứng với phương án. |
| `api/` | FastAPI nhận yêu cầu, báo tiến độ, trả kết quả và lỗi có cấu trúc. |

**Quy tắc phụ thuộc**

- API và playground gọi cùng lớp điều phối. Mỗi nghiệp vụ có thể chạy bằng yêu cầu có cấu trúc để kiểm thử độc lập với LLM.
- Điều phối gọi công cụ đã đăng ký. Mỗi công cụ khai báo đầu vào, đầu ra, điều kiện, đơn vị và phiên bản. Kiểm tra đủ đầu vào và thứ tự phụ thuộc trước khi chạy.
- Các phép tính nhận dữ liệu chuẩn, không phụ thuộc Angular, FastAPI hoặc nhà cung cấp LLM. `schemas/` đứng độc lập với các mô-đun thực thi.
- LLM đề xuất ý định và kế hoạch. Engine xác định tính khả thi và số liệu. Mọi kết luận định lượng phải trỏ tới kết quả đã kiểm tra.

### Thư mục ngoài mã nguồn

| Đường dẫn | Nội dung |
|---|---|
| `configs/` | Ánh xạ, quy tắc, tham số và cấu hình theo dự án. |
| `tests/` | Kiểm thử đơn vị, tích hợp và hợp đồng. |
| `evaluation/benchmarks/`, `evaluation/baselines/` | Định nghĩa ca đánh giá và các phương pháp đối chứng. |
| `evaluation/ground_truth/`, `evaluation/metrics/`, `evaluation/reports/` | Kết quả tham chiếu độc lập, cách chấm và báo cáo thực nghiệm. |
| `experiments/`, `notebooks/`, `playground/` | Thí nghiệm tái lập, khám phá dữ liệu và trình diễn độc lập. |
| `docs/` | Quyết định kiến trúc và tài liệu chuyên đề khi phát sinh. |

## 5. Hợp đồng dữ liệu

| Hợp đồng | Trường và ý nghĩa bắt buộc về mặt thiết kế |
|---|---|
| CanonicalDataSchema | Định danh nguồn, phiên bản, ID đối tượng, loại thực thể, hình học, CRS, thuộc tính, đơn vị, nguồn gốc và chất lượng. Dữ liệu Z có thêm hệ quy chiếu đứng hoặc trạng thái chưa biết. |
| GeoIntentSchema | Tác vụ, đối tượng, phạm vi, thời gian, mục tiêu đo được, ràng buộc, ưu tiên, tham số còn thiếu. |
| GoalDecomposition | Ý định T22, các chỉ số có thể chọn, đơn vị, hướng tối ưu, yêu cầu thời gian và dữ liệu, chỉ số ưu tiên cùng trích dẫn xác nhận. |
| CapabilitySchema | ID và phiên bản công cụ, kiểu đầu vào và đầu ra, đơn vị, điều kiện thực thi, tham số. |
| RuleSchema | ID, phiên bản, phạm vi áp dụng, điều kiện, mức bắt buộc, nguồn, cách xử lý khi thiếu dữ liệu. |
| SemanticLinkSchema | Cụm từ, khái niệm ứng viên, đường liên kết mục tiêu → chỉ số → dữ liệu → công cụ, nguồn, phiên bản, điểm khớp và phần cần xác nhận. |
| DatasetRequirementSchema | Vai trò lớp, kiểu hình học, trường, đơn vị, độ phủ, thời gian, chất lượng, mức bắt buộc, nguồn phù hợp và khoảng trống. |
| WorkflowSchema | Chế độ, phiên bản kế hoạch, bước, phụ thuộc, dữ liệu, công cụ, tham số, lý do chọn và điều kiện còn thiếu. Trạng thái thực thi do engine ghi. |
| ProposalSchema | ID, phiên bản, hành động, loại, hình học hoặc ID đối tượng gốc, tham số theo loại, thời gian. Mô hình 3D có tham chiếu tài sản, vị trí, hướng, kích thước, đơn vị và mốc cao độ. |
| ScenarioSchema | ID kịch bản, phiên bản gốc, thay đổi đề xuất, cấu hình chỉ số, trọng số, ngân sách, thời gian, phiên bản dữ liệu và quy tắc. |
| EvaluationResultSchema | ID lần chạy và kịch bản, trạng thái từng quy tắc, chỉ số trước và sau, đơn vị, chênh lệch, đối tượng ảnh hưởng, bằng chứng và giới hạn. |
| InsightSchema | Loại phát hiện, mức ưu tiên, đối tượng liên quan, chỉ số kèm đơn vị, ID bằng chứng, giả định, hạn chế và đề xuất. |

Các hợp đồng trên thuộc thiết kế mục tiêu. Đã triển khai CanonicalDataSchema, GeoIntentSchema, GoalDecomposition và DatasetRequirementSchema ở phiên bản 1.0. Phần đề xuất và hình học thể tích dùng hợp đồng riêng để giữ tương thích với dữ liệu vector hiện có.

### CanonicalDataSchema v1.0

[Hợp đồng T03](src/geospatial_ai/schemas/canonical.py) mô tả từng đối tượng vector. Phiên bản đầu hỗ trợ `Point`, `LineString`, `Polygon` và `MultiPolygon` theo thứ tự x, y và Z nếu có. Giữ CRS của tọa độ. Với Z, khai báo `vertical_datum` hoặc ghi rõ `unknown` nếu chưa xác minh.

`status` trên đối tượng mô tả nguồn gốc hình học. Mỗi thuộc tính có trạng thái riêng trong bốn giá trị `measured`, `estimated`, `simulated` và `unknown`. Ví dụ, chiều cao ước lượng độc lập với tình trạng đo đạc của footprint. Số đo thiếu đơn vị giữ nguyên giá trị với `unit=None` và `status=unknown`. Chỉ dùng cho phép tính định lượng sau khi xác nhận đơn vị. Mã phân loại và số đếm có kiểu riêng.

### GeoIntentSchema v1.0

[Hợp đồng T22](src/geospatial_ai/schemas/geo_intent.py) kiểm tra bản ghi có cấu trúc. [T23](src/geospatial_ai/agents/intent.py) tạo bản ghi từ câu hỏi tiếng Anh. Các kiểu kiểm tra chung nằm trong `schemas/_base.py` để AI có thể nạp hợp đồng độc lập với thư viện GIS. Cấu trúc JSON của T03 và T22 giữ nguyên.

| Trường | Cách dùng |
|---|---|
| `utterance` | Câu gốc để đối chiếu thông tin được trích dẫn. |
| `task` | Nhãn phân loại `discover_insights`, `evaluate_proposal` hoặc `spatial_optimization`. Khi chưa phân biệt được, dùng `null` và ghi lý do trong `clarifications`. |
| `stated` | Các đoạn trích về hành động, đối tượng, khu vực, thời gian, mục tiêu, chỉ số, ràng buộc và ưu tiên. Số lượng giữ cả giá trị nguyên dương và cụm từ gốc. Giữ đơn vị trong câu trích. |
| `clarifications` | Mỗi trường cần hỏi có một lý do `missing`, `ambiguous` hoặc `conflict`. Giả định nếu có nằm riêng trong `assumption`. Trường tùy chọn bỏ trống không mặc định là vấn đề cần hỏi. |

Trong [ca trồng 50 cây](tests/fixtures/geo_intent_en.json), số lượng và QTSC đã rõ. Câu gốc chưa xác nhận cần tìm vị trí mới hay đánh giá vị trí có sẵn. Mục tiêu cải thiện đi bộ được giữ nguyên và chỉ số còn trống. Các mẫu kiểm thử hợp đồng chưa có nhãn chuyên gia.

### T23 · Hiểu câu hỏi và hỏi lại

- `parse_intent` dùng [quy tắc tiếng Anh](src/geospatial_ai/agents/english.py) chạy cục bộ. `parse_with_model` là lựa chọn riêng khi ứng dụng cung cấp hàm sinh JSON. Kiểm tra câu gốc, schema và số lượng trước khi nhận kết quả. Không tự gọi dịch vụ bên ngoài.
- `next_question` trả một câu hỏi tiếng Anh cho trường đang mở. `clarify` nhận trạng thái trước, tên trường và câu trả lời. Tạo bản ghi mới, nối các lượt của người dùng bằng dấu xuống dòng trong `utterance` để giữ nguồn trích. Bên gọi quản lý phiên, dự án và lịch sử. Chưa ghép nhiều mục tiêu hoặc tự phân rã mục tiêu ở bước này.
- [Baseline từ khóa](evaluation/baselines/keyword.py) và parser nhận cùng văn bản. [Báo cáo T23](evaluation/reports/T23.md) tách thống kê phát triển khỏi phép đo độ chính xác cần nhãn độc lập.

### T23a · Phân rã mục tiêu

[Mô-đun T23a](src/geospatial_ai/agents/goals.py) nhận GeoIntentSchema và tạo [GoalDecomposition v1.0](src/geospatial_ai/schemas/goal.py). Hợp đồng bọc ngoài giữ nguyên cấu trúc T22 để bộ đánh giá T23 tiếp tục so sánh cùng đầu ra. Lệnh hỏi một câu trong `experiments.intent_dev` trả thêm các lựa chọn, mã chỉ số ưu tiên và trích dẫn quyết định.

- `decompose_goal` đề xuất cách đo cho một số mục tiêu về đi bộ, trạm sạc và bãi xe. Các phương án có đơn vị, hướng tối ưu, thời điểm hoặc khoảng thời gian và yêu cầu dữ liệu ở mức mô tả. T08a kiểm tra metadata cho hai chỉ số đi bộ.
- `goal_question` giữ thứ tự làm rõ tác vụ trước khi chọn cách đo. `answer_goal` nhận trạng thái trước, trường đang mở và câu trả lời. Lưu toàn bộ trạng thái giữa các lượt. Chỉ dùng `primary_metric` khi có trích dẫn, tránh coi chỉ số xuất hiện trong câu hỏi là ưu tiên đã xác nhận.
- Với ví dụ đi bộ, diện tích bóng mát cần một thời điểm. Số người-phút trong bóng mát cần khoảng thời gian và số người hiện diện theo đoạn đường. Xem [cách chạy và giới hạn](evaluation/reports/T23a.md). Kết thúc hỏi đáp chưa xác nhận đủ dữ liệu thực thi.

### T08a · Yêu cầu dữ liệu và catalog cục bộ

- [requirements_for_goal](src/geospatial_ai/agents/datasets.py) chuyển mục tiêu đã làm rõ thành từng [DatasetRequirementSchema](src/geospatial_ai/schemas/dataset.py). Mỗi yêu cầu mô tả một vai trò dữ liệu. Tái sử dụng cách đọc ngày giờ của T23a và thêm múi giờ từ dự án. Ca trụ điện dùng thời điểm của bộ dữ liệu do ứng dụng cung cấp.
- [Catalog.query](src/geospatial_ai/semantic/catalog.py) trả các phiên bản phù hợp hoặc lý do thiếu. Ứng dụng cấp danh sách cặp ID và phiên bản được phép đọc khi khởi tạo catalog. Tạo lại catalog khi quyền thay đổi. Lớp ngoài quyền và lớp không tồn tại cùng trả `unavailable`. Chỉ cho phép dữ liệu mẫu khi ứng dụng bật chế độ demo.
- So khớp chính xác mã vùng, CRS và đơn vị. Độ phủ theo thời gian dựa vào khai báo metadata. Việc kiểm tra hình học, chọn một phiên bản trong nhiều ứng viên và tính GIS thuộc các bước sau. [Ca tái lập T08a](evaluation/reports/T08a.md).

### B01 · Bộ dữ liệu demo QTSC

[Trình tạo bộ demo](experiments/prepare_qtsc_demo.py) đối chiếu mã băm nguồn T02 với [cấu hình](configs/qtsc_demo.json), tạo ba GeoPackage riêng và catalog cục bộ trong `data/demo/qtsc-v1/`. Bộ này tách khỏi fixture T08a và tài sản web. [Adapter B01](src/geospatial_ai/adapters/qtsc_demo.py) nhận kết quả truy vấn catalog đã lọc quyền, xác minh phiên bản tệp và trả đối tượng T03 trong EPSG:32648. Phạm vi adapter chỉ gồm ba lớp của demo. T04 tiếp tục phụ trách nguồn tổng quát.

Ranh giới và công trình giữ tọa độ gốc. Độ chính xác được coi là ước lượng vì chưa xác minh thực địa. Tuyến hạ tầng được tạo từ đường với trạng thái `simulated`. Các tham số tạo hình chỉ dùng để vẽ dữ liệu mẫu. [Kiểm chứng và giới hạn](evaluation/reports/B01.md).

### B02 · Đánh giá điểm đặt trụ trong mặt bằng

[Luồng B02](src/geospatial_ai/orchestration/pole.py) nhận điểm trong CRS phẳng đơn vị mét, thời điểm dữ liệu và [bộ quy tắc demo](configs/pole_demo_rules.json). Yêu cầu có cấu trúc và mục tiêu đã làm rõ dùng chung `pole_requirements`. Ứng dụng cung cấp catalog theo quyền. Chỉ sau khi điểm nằm trong polygon dự án, engine mới đọc hai lớp liên quan qua adapter B01.

[Phép đo](src/geospatial_ai/spatial/proximity.py) trả khoảng cách, vùng đệm để vẽ, đối tượng gần nhất và các đối tượng chạm hoặc nằm trong vùng đệm. [Quy tắc](src/geospatial_ai/rules/pole.py) so ngưỡng với khoảng cách chưa làm tròn, xét độ phủ khi vùng đệm vượt ranh. [PoleAssessment](src/geospatial_ai/schemas/pole.py) giữ riêng kết quả ranh giới, tuyến ngầm, công trình và 3D cùng mã lần chạy, phiên bản và bằng chứng. Thiếu dữ liệu một lớp không cản phép đo độc lập ở lớp khác. [Báo cáo B02](evaluation/reports/B02.md).

### B03 · API đánh giá điểm

[FastAPI](src/geospatial_ai/api/app.py) nhận `question` hoặc `action=evaluate_utility_pole`, điểm GeoJSON và `request_id` tùy chọn. [Bộ nhận diện câu hỏi](src/geospatial_ai/agents/pole_request.py) dùng T23 trong phạm vi đánh giá một trụ điện. Trả `needs_input` nếu cần chọn điểm hoặc xác nhận tác vụ. Trả `unsupported` khi yêu cầu vượt phạm vi. Hai đường nhập dùng chung `evaluate_demo_pole`. Dịch vụ đọc quyền và quy tắc từ tệp cục bộ, không nhận chúng từ trình duyệt.

[Hợp đồng phản hồi](src/geospatial_ai/api/contracts.py) tách `checks` khỏi lớp bản đồ. [Bộ chuyển đổi GeoJSON](src/geospatial_ai/api/geojson.py) giữ số đo bằng mét và đưa hình học về WGS84 theo kinh độ, vĩ độ. Mỗi điều kiện tham chiếu các đối tượng, vùng đệm và đường đo bằng ID. `evaluated` chỉ xác nhận đã chạy, từng điều kiện có trạng thái riêng. [Cách chạy và ví dụ](evaluation/reports/B03.md).

Theo [QA08-02](evaluation/reports/QA08.md), khi nhận một điểm từ bản đồ, dịch vụ kiểm tra thêm tiếp xúc với cạnh thẳng GeoJSON WGS84 của chính ranh được phép đọc. Nội suy trên cạnh này rồi chiếu sang hệ mét có thể lệch khỏi đoạn thẳng nối hai đỉnh trong hệ mét. Nếu điểm nằm trên một trong hai đường biên, trả `review`, chưa đọc tài sản và chặn tìm phương án. Kiểm tra cạnh hiển thị dùng 10⁻¹² độ cho nhiễu số học. Điểm khác và các ứng viên trong lưới vẫn xét theo hệ mét. Không thêm trường vào API.

### B04 · Angular và ArcGIS

Quick tools mở Spatial Insights trên SceneView đang dùng. [Client](../src/app/features/spatial-insights/insight-client.ts) gửi tọa độ WGS84 tới dịch vụ B03 trên máy cục bộ, hủy yêu cầu trước và kiểm tra `request_id`. Hai nút A/B chỉ lưu tọa độ. Mỗi lần chọn đều gọi API để lấy số đo.

[Lớp bằng chứng](../src/app/features/spatial-insights/insight-map.ts) dùng `feature_ids` để lọc đối tượng, đổi chiều vòng polygon từ GeoJSON sang ArcGIS và vẽ lại trên GraphicsLayer tạm. Khi đóng, panel hủy truy vấn và tháo lớp cùng sự kiện click. [Báo cáo B04](evaluation/reports/B04.md) ghi kết quả ngoại tuyến và các bước còn chờ kiểm tra trên trình duyệt.

### Trợ lý hội thoại tùy chọn trong Spatial Insights

[Bộ điều phối](src/geospatial_ai/orchestration/assistant.py) dùng T23, [danh mục công cụ](src/geospatial_ai/orchestration/assistant_tools.py) và [kiểm tra đầu vào cục bộ](src/geospatial_ai/orchestration/assistant_inputs.py). Danh mục cấp tên và mô tả thao tác cho model, gắn mỗi thao tác với nghiệp vụ, loại phép quét hoặc lựa chọn cần có. Máy chủ đối chiếu đề xuất với câu hỏi trước khi tạo nút. Lời giải thích thao tác GIS lấy từ công cụ đã đăng ký. Model chỉ tự soạn nội dung trả lời kiến thức. Một số câu hỏi làm rõ được xử lý trực tiếp bằng quy tắc cục bộ.

[Hợp đồng chat](src/geospatial_ai/schemas/assistant.py) giữ trường cũ, thêm hai cờ tùy chọn `has_point`, `has_finding` có mặc định là `false`. Hai cờ này chỉ giúp hướng dẫn giao diện, không gửi cho model và không thay thế xác thực quyền. Phản hồi thêm `category`, `task`, `status` và `tree_count`. Giao diện mới cần dịch vụ cập nhật. Nhãn `answerable` dành cho trả lời trực tiếp, `ready_for_tool` cho thao tác đang chờ người dùng chọn, `needs_input` cho bước bổ sung thông tin. Các nhãn `ambiguous`, `unsupported`, `data_gap`, `access_denied` chặn thao tác. Kiểm tra metadata trước chỉ đánh giá khả năng mở công cụ. API GIS vẫn xác minh dữ liệu, quyền, tham số, điểm và phiên quét khi chạy. [Ví dụ và bằng chứng](evaluation/reports/AssistantRouting.md).

[Ask AI](../src/app/features/spatial-insights/map-assistant.component.ts) gọi riêng `POST /assistant` khi người dùng gửi câu hỏi. [Trợ lý](src/geospatial_ai/agents/assistant.py) nhận `request_id`, `question` và tối đa ba cặp `question` / `message` trong `history`. Khi gọi OpenRouter Free, máy chủ chỉ gửi hướng dẫn hệ thống và văn bản hội thoại. Khóa chỉ ở máy chủ. Phản hồi gồm `request_id`, `message`, `model` và `action` thuộc danh sách cho phép. Giao diện hiển thị văn bản và yêu cầu người dùng chọn thao tác trước khi gọi các công cụ hiện có. Mọi hình học và bằng chứng do phía cục bộ cung cấp.

Tách luồng này để người dùng chủ động quyết định lúc nào gửi văn bản ra ngoài. Các hợp đồng phân tích cũ, cấu hình phân loại ý định và dữ liệu đã lưu giữ nguyên. [Terminal](playground/ask_ai.py) gọi cùng hàm trợ lý để thử độc lập, không thực thi thao tác bản đồ. [Cách chạy và giới hạn](evaluation/reports/OpenRouter.md).

### B05 · Giải thích và tìm điểm thay thế

[Bộ nhận diện câu hỏi tiếp](src/geospatial_ai/agents/pole_followup.py) liên kết ngôn ngữ tiếng Anh với ba thao tác `explain`, `find_nearby`, `clarify` và các nhóm bằng chứng của B02. LLM tùy chọn chỉ hỗ trợ phân loại một số cách diễn đạt. [Phần giải thích](src/geospatial_ai/insights/pole.py) lấy ID, ngưỡng và số đo từ kết quả GIS. Không có khóa vẫn chạy được hai câu hỏi chính.

Mỗi lần gọi `POST /analyze` đọc quyền hiện tại và kiểm tra lại điểm người dùng gửi. [Tìm kiếm](src/geospatial_ai/optimization/pole.py) dùng dữ liệu chung trong một yêu cầu, xét các điểm trên lưới trong ranh QTSC theo [cấu hình riêng](configs/pole_search.json), xếp hạng theo khoảng dịch chuyển rồi kiểm tra lại bằng B02. Khi thiếu dữ liệu hoặc không tìm thấy ứng viên, API trả lý do riêng. Phản hồi thành công chứa kết quả gốc và `comparison.candidate` với hai mã lần chạy. Panel đổi lớp bằng chứng theo phương án đang chọn. [Cách tái lập và giới hạn](evaluation/reports/B05.md).

### B06.1 · Chọn vùng và kiểm tra đầu vào

[DiscoveryRequest và DiscoveryResult v1.0](src/geospatial_ai/schemas/discovery.py) tách yêu cầu theo vùng khỏi hợp đồng đánh giá điểm B03. Người dùng chọn toàn dự án hoặc một Polygon WGS84 2D. [Bộ chọn vùng](src/geospatial_ai/spatial/discovery.py) trả vùng hiệu lực Polygon hoặc MultiPolygon WGS84 và diện tích đo trong EPSG:32648. Thiếu ranh hoặc chỉ chạm biên thì dừng trước khi đọc các lớp còn lại.

[discover_qtsc](src/geospatial_ai/orchestration/discovery.py) nhận quyền theo phiên bản từ ứng dụng. [Adapter B06](src/geospatial_ai/adapters/qtsc_discovery.py) dùng catalog T08a và [cấu hình riêng](configs/qtsc_discovery.json), đọc lại ranh và công trình qua B01. Không đổi quyền, dữ liệu, schema T08a hoặc luồng trụ điện. Kết quả liệt kê lớp đã xác minh, số ứng viên và lý do chặn từng nhóm phân tích. Trạng thái sẵn sàng chỉ xét dữ liệu. Phép phân tích và API thuộc các bước sau. [Kiểm chứng B06.1](evaluation/reports/B06.1.md).

### B06.2 · Phần giao giữa bãi xe và công trình

[discover_qtsc_conflicts](src/geospatial_ai/orchestration/discovery.py) dùng chung bước chọn vùng và kiểm tra quyền B06.1. Mỗi lượt chỉ đọc ranh, bãi xe và công trình. Tách [ConflictResult v1.0](src/geospatial_ai/schemas/conflict.py) để giữ nguyên đầu ra của B06.1 và luồng trụ điện. Trạng thái phân biệt thiếu điều kiện, vùng không có bãi đủ diện tích và đã thực hiện phép đo.

[parking_overlaps](src/geospatial_ai/spatial/conflict.py) hợp các phần giao diện tích dương theo từng bãi sau khi cắt theo vùng. Mẫu số là diện tích bãi trong vùng. Hình học bằng chứng giữ EPSG:32648, thứ hạng dựa trên m² giao và trạng thái luôn là `review`. [Kiểm chứng B06.2](evaluation/reports/B06.2.md). B06.9 chuyển hình học sang GeoJSON WGS84 ở biên API.

### B06.3 · Khoảng trống theo khoảng cách đến điểm cây

[discover_qtsc_gaps](src/geospatial_ai/orchestration/discovery.py) nhận yêu cầu vùng B06.1, bán kính dương theo mét (mặc định 10 m) và quyền ứng dụng. B06.2 và B06.3 dùng chung bước chuẩn bị theo từng nhóm phân tích, giữ nguyên hợp đồng cũ. Chỉ nạp ranh, đường và cây cho phép đo này. Thiếu dữ liệu chặn phép đo. Đường được phủ hoàn toàn vẫn có bản ghi với khoảng trống bằng 0.

[road_gaps](src/geospatial_ai/spatial/gap.py) trừ hợp vùng đệm cây khỏi phần tim đường trong vùng, kể cả vùng đệm của điểm cây bên ngoài. [GapResult v1.0](src/geospatial_ai/schemas/gap.py) giữ tham số, mẫu số, tổng, tỷ lệ, chiều dài liên tục lớn nhất và các LineString EPSG:32648 theo từng `seg_id`. Kết quả chỉ phản ánh khoảng cách tới cây đã ghi nhận. [Kiểm chứng và giới hạn](evaluation/reports/B06.3.md).

### B06.4 · So sánh khoảng trống theo tuyến đi bộ demo

[discover_qtsc_cross_layer](src/geospatial_ai/orchestration/discovery.py) dùng một vùng hiệu lực, một lần đọc theo quyền và hai bán kính độc lập. [Phép đo](src/geospatial_ai/spatial/cross_layer.py) cắt các phần đường B06.3 bằng hợp vùng đệm tuyến, giữ hình học theo mét và ID từng tuyến liên quan. [So sánh hai mục tiêu](src/geospatial_ai/insights/cross_layer.py) xếp hạng riêng theo tổng khoảng trống và phần gần các tuyến, chỉ xếp hạng độ dài dương.

[CrossLayerResult v1.0](src/geospatial_ai/schemas/cross_layer.py) giữ bản ghi RoadGap của B06.3, bổ sung hai hạng, độ phủ và giải thích. Thiếu tuyến trả kết quả cơ sở với trạng thái `partial`, không ghi 0 m thay dữ liệu thiếu. Khi được phép đo, 0 m chỉ thể hiện không có phần giao chiều dài dương với các hành lang đang xét. [Kiểm chứng và giới hạn](evaluation/reports/B06.4.md).

### B06.5 · Danh sách phát hiện và bằng chứng

[discover_qtsc_insights](src/geospatial_ai/orchestration/discovery.py) dùng một vùng và một lần kiểm tra các nguồn theo quyền. Ba nhóm dùng lại phép đo B06.2–B06.4. [Bộ tổng hợp](src/geospatial_ai/insights/discovery.py) giữ hạng theo từng tiêu chí, tách ưu tiên rà soát khỏi độ tin cậy. Các hợp đồng B06.1–B06.4 vẫn dùng độc lập. Danh sách phụ thuộc dữ liệu của từng nhóm được dùng chung trong `schemas/discovery.py`.

[InsightList và InsightSchema v1.0](src/geospatial_ai/schemas/insight.py) liên kết ID phát hiện ổn định theo đối tượng và mục tiêu với bằng chứng riêng của mỗi lần chạy. Vùng hiệu lực, nguồn, phiên bản và tham số dùng chung trong danh sách. Truy xuất bằng `resolve` kiểm tra lại quyền từng nguồn liên quan. Phải tạo danh sách mới khi quyền hoặc đầu vào thay đổi. Đây là phần Discover Insights của PoC. T27, T28, T32 và EP09 vẫn còn phần việc riêng. [Kiểm chứng và giới hạn](evaluation/reports/B06.5.md).

### B06.6 · Độ nhạy của thứ hạng theo bán kính cây

[discover_qtsc_sensitivity](src/geospatial_ai/orchestration/discovery.py) nhận một mục tiêu cố định, `total_gap` hoặc `corridor_gap`. Mỗi lượt xác minh và đọc dữ liệu một lần. Với mục tiêu gần tuyến, [hợp hành lang](src/geospatial_ai/spatial/cross_layer.py) được dựng một lần rồi dùng lại trong lượt. B06.3 tính lại hình học khoảng trống ở 10, 15 và 20 m. B06.4 xếp hạng ở từng ngưỡng. Thiếu nguồn bắt buộc trả `blocked`, không tự đổi mục tiêu.

[SensitivityResult v1.0](src/geospatial_ai/schemas/sensitivity.py) giữ vùng hiệu lực, phiên bản, tham số, bảng số mét và hạng theo mã đường. [Bộ so sánh](src/geospatial_ai/insights/sensitivity.py) giữ ID phát hiện theo B06.5, so sánh hai cặp bán kính liên tiếp, liệt kê đồng hạng nhất và các đoạn đổi hạng. Chỉ số 0 m không được xếp hạng. [Đối chứng và giới hạn](evaluation/reports/B06.6.md).

### B06.7 · Ưu tiên khảo sát theo mục tiêu

[survey_plan](src/geospatial_ai/insights/opportunity.py) lấy các phát hiện đồng hạng nhất theo đúng mục tiêu đường của B06.5. Phản hồi `POST /discover` v1.0 thêm trường tùy chọn `survey` chứa ID bằng chứng, lý do, nội dung khảo sát và đầu vào cần xác minh cho mỗi đích. Panel cũ vẫn đọc các trường cũ. Panel mới ẩn phần khảo sát nếu không có trường này hoặc giá trị là `null`. Bằng chứng dùng chung hình học với B06.9, không tạo vị trí trồng cây từ tim đường.

[transfer_survey](src/geospatial_ai/orchestration/opportunity.py) kiểm tra quyền hiện tại qua `InsightList.resolve`, đối chiếu đúng mục tiêu và thứ hạng rồi tìm công cụ trồng cây theo đích và mục tiêu trong danh sách ứng dụng cung cấp. [SurveyContext](src/geospatial_ai/schemas/opportunity.py) giữ vùng WGS84, tham số và phát hiện mang hình học EPSG:32648 cùng phiên bản nguồn. Đích nhận phải xác minh đủ đầu vào trước khi mở bản nháp. Hiện hai đích trồng cây chưa có công cụ thật. [Kết quả kiểm thử và giới hạn](evaluation/reports/B06.7.md).

### B06.8 · Công trình cắt ranh dự án

[boundary_crossings](src/geospatial_ai/spatial/anomaly.py) nhận ranh gốc, vùng hiệu lực và lớp công trình trong EPSG:32648. Vùng hiệu lực chọn riêng từng khối nếu có ít nhất một phần giao với diện tích lớn hơn chu vi phần đó nhân 10⁻⁸ m. Quy tắc [lọc nhiễu khi chuyển hệ](src/geospatial_ai/spatial/discovery.py) dùng chung với B06.2 và B08.3. Phép đo luôn so từng khối với ranh gốc. Mỗi phát hiện tham chiếu nguồn ranh, công trình và phiên bản theo B06.5. Bằng chứng là phần ngoài ranh. Xếp giảm dần theo diện tích ngoài, tính tỷ lệ trên toàn bộ diện tích của các khối cắt ranh được chọn trong công trình.

Panel gửi `include_boundary_checks: true` tới `POST /discover` để lấy thêm nhóm `spatial_anomaly`. Khi bỏ cờ, API giữ ba nhóm cũ. Nhóm mới dùng lại hai lớp đã đọc trong lượt quét và hoạt động độc lập với quyền đọc bãi xe. Chỉ báo cần đối chiếu hồ sơ. [Kiểm chứng và giới hạn](evaluation/reports/B06.8.md).

### B06.9 · Quét vùng và chọn bằng chứng trên bản đồ

[POST /discover](src/geospatial_ai/api/discovery.py) nhận ID yêu cầu, vùng toàn khu hoặc đa giác WGS84, mục tiêu, bán kính cây 10/15/20 m, khoảng cách mỗi bên tuyến 5/10/15/20 m và tùy chọn so sánh. Dịch vụ đọc quyền từ `configs/qtsc_discovery_grants.local.json` cho từng yêu cầu. Tệp riêng tại máy demo chỉ chứa các cặp ID và phiên bản đã duyệt. Tệp thiếu hoặc không hợp lệ trả 503. Luồng trụ điện giữ nguyên `POST /analyze` và quyền B01.

[discover_qtsc_scan](src/geospatial_ai/orchestration/discovery.py) dùng chung một lần đọc mỗi lớp giữa danh sách và bảng so sánh. Chỉ tính thêm các bán kính còn lại khi có yêu cầu và đủ dữ liệu. Kết quả giữ riêng ba nhóm, đưa mục tiêu đã chọn lên đầu. Phân biệt thiếu dữ liệu, không có đối tượng và đã đo được giá trị 0. Phản hồi v1.0 chứa ranh vùng, các phần bằng chứng theo `evidence_id` và GeoJSON WGS84. Dịch vụ chuyển hình học bằng chứng từ CRS của lần quét. Hình học vùng đã ở WGS84.

[Panel Angular](../src/app/features/spatial-insights/area-discovery.component.ts) dùng lại [lớp vẽ của SceneView](../src/app/features/spatial-insights/insight-map.ts). Đổi tham số sau khi quét sẽ hủy yêu cầu cũ và tính lại. Sau khi quét hoặc tính lại qua câu hỏi, camera nhắm vào vùng hiệu lực và chừa chỗ cho panel bằng `view.padding`. Khi chọn phát hiện, camera nhắm vào các phần bằng chứng. Fit area trở về vùng quét. Reset, đổi tab và đóng panel khôi phục khoảng trống ban đầu. Mỗi lần chọn chỉ vẽ ranh vùng và các phần có cả ID hình học lẫn ID bằng chứng phù hợp. Reset, đổi chế độ hoặc đóng panel hủy yêu cầu đang chờ. [Kiểm chứng ngoại tuyến và các mục chờ nghiệm thu](evaluation/reports/B06.9.md).

### B06.10 · Hỏi tiếp về lần quét đang xem

[Dịch vụ Discover](src/geospatial_ai/api/discovery_followup.py) giữ tối đa 8 lượt quét trong bộ nhớ mỗi tiến trình demo cục bộ, hết hạn sau 15 phút. `POST /discover/follow-up` nhận ID yêu cầu, ID lượt quét, câu hỏi và ID bằng chứng nếu đã chọn. Dịch vụ kiểm tra lại cấu hình, phiên bản và quyền của các lớp đang hiển thị rồi tra bằng chứng trong đúng lượt. Ngữ cảnh không còn dùng được trả 409, panel xóa kết quả cũ. Khi triển khai nhiều người dùng cần ràng buộc từng lượt với phiên xác thực.

[Bộ nhận diện](src/geospatial_ai/agents/discovery_followup.py) dùng quy tắc tiếng Anh cho các câu mẫu. [Bộ phân loại tùy chọn](src/geospatial_ai/agents/classifier.py) dùng chung với B05, chỉ có thể gợi ý giải thích hoặc hỏi lại trong luồng B06.10. [Bộ giải thích](src/geospatial_ai/insights/discovery_followup.py) trích số đo và hạng theo nhóm từ B06.5. Khi đổi bán kính, máy chủ giữ vùng và mục tiêu, chạy lại GIS rồi trả cả so sánh và lượt quét mới. Panel loại bằng chứng cũ, bỏ qua phản hồi đến trễ. [Báo cáo và giới hạn](evaluation/reports/B06.10.md).

### B07.1 · Xác nhận đầu bài tìm vị trí trồng cây

[POST /trees/plan](src/geospatial_ai/api/tree_plan.py) nhận câu hỏi tiếng Anh và các câu trả lời theo thứ tự. [Bộ điều phối](src/geospatial_ai/orchestration/tree_plan.py) dựng lại mục tiêu bằng T23a, chỉ nhận luồng tìm vị trí trồng cây mới tại QTSC. Xác nhận số lượng, mục tiêu và thời gian địa phương trước khi tra catalog. Số lượng tối đa không tự trở thành số lượng cần trồng.

[TreePlan v1.0](src/geospatial_ai/schemas/tree_plan.py) chỉ dùng chế độ `plan_only`. Trạng thái `needs_input` chỉ rõ câu hỏi kế tiếp. `unsupported` giữ ranh giới tác vụ. Sau khi xác nhận, T08a dùng múi giờ `Asia/Ho_Chi_Minh` và CRS của dự án. API đọc lại quyền demo cục bộ để đối chiếu metadata, không phát sinh quyền mới. `data_gap` và `metadata_matched` chỉ phản ánh việc khớp nguồn cho phép đo bóng mát. Điều kiện trồng và số vị trí khả thi cần được kiểm tra riêng. Chưa gọi công cụ GIS hay bộ tối ưu. [Kiểm chứng và giới hạn](evaluation/reports/B07.1.md).

### B07.2 · Bộ mẫu bóng mát và vùng khảo sát

[Chương trình tạo bộ mẫu](experiments/prepare_qtsc_trees.py) đọc năm lớp QTSC đã cấp quyền, ghép nguồn chiều cao được duyệt theo ID công trình và kiểm tra dữ liệu trước khi lưu vào thư mục riêng. [Cấu hình](configs/qtsc_tree_demo.json) nêu thời gian, đơn vị và giả định. [Lớp mô phỏng](src/geospatial_ai/spatial/tree_demo.py) gồm vỉa hè, dải khảo sát, tán cây hiện có và một mẫu tán để dịch chuyển sau này. [Vị trí mặt trời](src/geospatial_ai/spatial/solar.py) ước tính từng phút tại trọng tâm khu vực. Dải khảo sát chưa xác nhận vị trí đủ điều kiện trồng cây.

[Adapter B07](src/geospatial_ai/adapters/qtsc_trees.py) kiểm tra quyền nguồn B06 và hai mã băm đã duyệt trong `configs/qtsc_tree_grants.local.json` cho nguồn chiều cao và bản kê khai bộ mẫu. Tệp kê khai ghim phiên bản từng tệp kết quả. `POST /trees/plan` dùng catalog này khi có bộ B07. Nếu bộ đã có nhưng mất quyền thì không thay bằng bản khác. Bản demo dùng khoảng giờ địa phương [07:00, 18:00) ngày 01/06/2030. Bảng mặt trời được lọc đúng phút hoặc khoảng yêu cầu khi đọc. Chưa có số người theo đoạn và thời gian. [Đối chiếu nguồn và độ phủ](evaluation/reports/B07.2.md).

### B07.3 · Kiểm tra ứng viên trồng cây

[Luồng sàng lọc](src/geospatial_ai/orchestration/tree_candidates.py) nhận kế hoạch nội bộ đã xác nhận mục tiêu diện tích. Bước này đọc riêng vùng khảo sát B07.2 cùng vỉa hè, tán hiện có và mẫu tán đề xuất. Kiểm tra quyền, phiên bản và thời điểm khi đọc. Lưu mã băm cấu hình và từng lớp với kết quả trong bộ nhớ. Giữ nguyên hợp đồng `POST /trees/plan`.

[Lõi GIS](src/geospatial_ai/spatial/tree_candidates.py) sinh lưới trong vùng khảo sát theo [quy tắc demo](configs/qtsc_tree_screening.json). Mỗi điểm có ID theo lưới, mã đoạn, hình học, khoảng cách tới biên vùng, cây hiện có gần nhất và vỉa hè cùng đoạn, trạng thái và lý do. Các vi phạm đã biết luôn được giữ. Điều kiện thực địa chưa xác minh áp dụng chung cho toàn bộ kết quả.

Tập `eligible_demo` giữ cả những lựa chọn thay thế có thể xung đột nhau. Kiểm tra riêng một nhóm đủ số lượng và khoảng cách giữa mọi cây mới. Khi thử xếp chưa đủ, phân biệt tập ứng viên quá ít với trường hợp chưa tìm được nhóm phù hợp. B07.5 cần gọi lại `validate_layout` khi xét từng phương án hoàn chỉnh. [Kiểm chứng và giới hạn](evaluation/reports/B07.3.md).

### B07.4 · Bóng đổ trên vỉa hè tại một thời điểm

[Luồng đo bóng](src/geospatial_ai/orchestration/tree_shade.py) dùng chung bước đọc của B07.3, bổ sung lớp công trình và đúng một mẫu mặt trời của phút đã chọn. Kiểm tra quyền và phiên bản khi đọc. Mỗi lần chuẩn bị giữ thời điểm, tập ứng viên, mã băm đầu vào, bóng hiện có theo ID và mẫu bóng tán mới tính tương đối so với tâm cây. Khi đo một nhóm, kiểm tra lại số cây, ID, tư cách ứng viên và khoảng cách. Chuyển thời điểm cần chuẩn bị lại.

[Lõi GIS](src/geospatial_ai/spatial/tree_shade.py) chiếu mái và tường của khối nhà, dịch đĩa tán cây trên mặt phẳng ngang. Quy đổi phương vị từ Bắc thật sang Bắc lưới EPSG:32648 tại tâm khu vực. Cắt hợp bóng hiện có và hợp bóng mới theo vùng vỉa hè. Trả hình học trước, bóng đề xuất, sau và phần tăng thêm để đo theo m² và làm bằng chứng. Đường hoặc điểm chỉ chạm biên có diện tích bằng 0. [Kiểm chứng hình học và giới hạn](evaluation/reports/B07.4.md). Chưa thay đổi API lập kế hoạch, chưa xếp hạng phương án.

### B07.5 · Chọn đúng số cây để tăng bóng mát

[Luồng so sánh](src/geospatial_ai/orchestration/tree_optimization.py) nhận một lần đo B07.4. Mọi phương pháp dùng chung thời điểm, phiên bản, hiện trạng và tập điểm đủ điều kiện. [Bước lập bài toán](src/geospatial_ai/optimization/tree_sites.py) đo diện tích bóng của từng điểm trên phần vỉa hè chưa được che và lập danh sách xung đột khoảng cách. Các bóng mới là bản dịch của cùng một đĩa, đường kính không vượt khoảng cách tối thiểu. Vì vậy lợi ích của các điểm tương thích có thể cộng. Nếu đổi mẫu tán làm mất điều kiện này, phải thay mô hình mục tiêu.

[Bộ giải](src/geospatial_ai/optimization/tree_solver.py) so sánh chọn ngẫu nhiên theo seed và Greedy với nhánh cận. Mỗi nhóm điểm xung đột từng đôi chỉ có thể đóng góp nhiều nhất một cây. Dùng điểm tốt nhất của mỗi nhóm để chặn trên lợi ích. Tách nhánh nhận hoặc bỏ một điểm khi các điểm dẫn đầu xung đột. Giới hạn số nút để tránh tìm kiếm kéo dài. Phân biệt tối ưu trên lưới, có nghiệm nhưng chưa chứng minh tối ưu, thiếu ứng viên, vô nghiệm trên lưới và chưa kết luận.

Giữ ID, hình học tăng thêm và thời gian của từng phương án đủ số lượng. Chạy lại kiểm tra B07.3 và phép hợp bóng B07.4 trước khi so sánh. Phương án thiếu cây chỉ có số lượng chẩn đoán. [Kết quả và đối chứng duyệt hết](evaluation/reports/B07.5.md). Giữ nguyên API lập kế hoạch.

### B07.6 · So sánh phương án và chọn cây trên bản đồ

[API cây](src/geospatial_ai/api/tree_optimization.py) giữ nguyên `POST /trees/plan`. Điểm cuối `POST /trees/optimize` nhận `TreeRequest`, dựng lại kế hoạch từ câu hỏi và từng câu trả lời, dừng khi cần hỏi thêm hoặc thiếu dữ liệu. Khi xác nhận chỉ số diện tích, máy chủ chọn nguồn, thời điểm, seed 42 và chạy B07.3–B07.5. Chỉ trả phương án đủ số cây kèm hình học, các phương án thiếu có số lượng chẩn đoán. Giữ số đo theo EPSG:32648 và chuyển hình học sang GeoJSON WGS84. Mỗi vị trí có một ID cục bộ trong lần chạy, dùng chung nếu nhiều phương án chọn cùng điểm. Vùng tăng thêm tham chiếu ID này. Điểm có lợi ích bằng 0 không có đa giác bóng.

Máy chủ đối chiếu lại quyền và phiên bản sáu lớp cùng hai cấu hình trước khi trả kết quả. `POST /trees/verify` kiểm tra lại khi đổi phương án hoặc chọn cây. Mã băm giúp nhận ra thay đổi nguồn. Quyền luôn đọc từ máy chủ. Không lưu phiên GIS trên máy chủ. Việc kiểm tra diễn ra khi tương tác, không theo dõi thu hồi quyền theo thời gian thực.

[Panel Trees](../src/app/features/spatial-insights/tree-planning.component.ts) dùng [client](../src/app/features/spatial-insights/tree-client.ts) và [lớp đồ họa chung](../src/app/features/spatial-insights/insight-map.ts). Chọn cây trong danh sách hoặc nhấp điểm và bóng trên bản đồ. Mỗi lần đổi đầu vào, đặt lại hoặc chuyển tab sẽ hủy yêu cầu và bỏ bằng chứng cũ. Khi đóng, lớp tạm và sự kiện nhấp được gỡ. [Kiểm chứng ngoại tuyến và việc còn lại](evaluation/reports/B07.6.md).

### B07.7 · Nghiệm thu trình duyệt cục bộ

[Khung thử Trees](../scripts/tree-browser/run.cjs) biên dịch riêng panel Angular của sản phẩm, gọi FastAPI qua HTTP và cấp ArcGIS SceneView cục bộ qua `getView`. [Bộ tạo dữ liệu nền](experiments/tree_browser_context.py) đọc các lớp đã ghim phiên bản theo quyền B07.2. Cảnh chất lượng thấp dùng 209 khối nhà và 106 mã đoạn vỉa hè. Phạm vi này chưa bao gồm WebScene riêng trên Portal hay toàn bộ trang chính.

Khi hiển thị phương án, lớp bản đồ dùng `view.padding` để chừa chỗ cho panel và khôi phục giá trị cũ khi gỡ lớp. [Báo cáo B07.7](evaluation/reports/B07.7.md) ghi kết quả chọn cây theo điểm và vùng bóng, đổi kịch bản, đối chiếu tám mã phiên bản và kiểm tra trạng thái thiếu dữ liệu.

### B08.1 · Dữ liệu điện và CO₂ cho Discover Insights

[Bộ tạo bảng](experiments/prepare_qtsc_energy.py) dùng [adapter B08](src/geospatial_ai/adapters/qtsc_energy.py) để lấy mã công trình theo quyền và phiên bản B06. Mỗi mã có một bản ghi ngày với trạng thái `simulated`, lượng điện tổng, tỷ lệ tái tạo, phần điện lưới, hệ số và khối lượng CO₂ từ điện lưới. B137 theo mức nền mô phỏng TMA. [Cấu hình riêng](configs/qtsc_energy_demo.json) xác định các giả định. CSV và manifest lưu cục bộ, không thay đổi hình học, catalog B01, hợp đồng API hoặc Energy Scenario. Khi đọc lại phải kiểm tra quyền, phiên bản và tính toàn vẹn. [Phương pháp và kết quả](evaluation/reports/B08.1.md).

### B08.2 · Xếp hạng và cảnh báo theo ngày

[Bộ điều phối](src/geospatial_ai/orchestration/energy.py) nhận tập mã công trình tùy chọn, kiểm tra lại quyền và phiên bản đầu vào B08.1, đọc [cấu hình ngưỡng](configs/qtsc_energy_thresholds.json) và trả hai bảng độc lập. [Hợp đồng](src/geospatial_ai/schemas/energy.py) giới hạn một ngày và ngưỡng cảnh báo dương, nhỏ hơn ngưỡng cao. [Bộ xếp hạng](src/geospatial_ai/insights/energy.py) tính hạng theo giá trị giảm dần trong vùng, giữ đồng hạng khi lọc và trả mức, ngưỡng, chênh lệch cùng đơn vị. Bằng chứng gắn với dòng gốc, ngày, mã công trình và phiên bản bảng cùng bộ ngưỡng. Không dùng một ngày để đánh giá diễn biến theo thời gian.

Giữ trạng thái nguồn trong metadata nội bộ. B08.3 chỉ hiển thị các trường nghiệp vụ, ngày và đơn vị, không đưa nhãn “Simulated” lên web hoặc gắn chỉ báo dữ liệu trực tiếp. Hợp đồng B06 và dashboard Energy Scenario giữ nguyên. [Thử nghiệm và cách chạy](evaluation/reports/B08.2.md).

### B08.3 · Bản đồ điện và CO₂

[POST /discover/energy](src/geospatial_ai/api/energy.py) nhận `request_id` và `selection` của B06. Tách yêu cầu để các lần quét B06 không cần dữ liệu điện. [Điều phối](src/geospatial_ai/orchestration/energy.py) dùng cùng lần đọc lớp công trình cho việc kiểm tra bảng và lấy hình học. Kiểm tra quyền ranh dự án, cắt vùng theo QTSC rồi chọn các công trình giao vùng với diện tích dương trong EPSG:32648. Trả tổng ngày của toàn công trình và hạng trong vùng cho cả hai chỉ số. GeoJSON WGS84 gồm ranh vùng và đa giác theo mã công trình. Mỗi công trình có thêm một điểm bên trong để chọn trên cảnh 3D. Metadata nguồn được giữ nội bộ.

[Client](../src/app/features/spatial-insights/energy-client.ts) xác nhận ID phản hồi, liên kết đa giác, thứ hạng và ngưỡng. [Panel](../src/app/features/spatial-insights/energy-results.component.ts) lọc kết quả trên máy. [Bộ nối ArcGIS](../src/app/features/spatial-insights/insight-map.ts) tô màu mặt bằng và đặt điểm màu trên lớp tạm. Đổi vùng, reset hoặc đóng sẽ bỏ kết quả cũ, hủy yêu cầu đang chờ và dọn lớp. Không đổi các hợp đồng B06, dashboard Energy Scenario và Ask AI. [Hướng dẫn và phạm vi kiểm tra](evaluation/reports/B08.3.md).

### B08.4 · Tra cứu điện và CO₂ trong Ask AI

Trước khi gọi model, [bộ điều phối Ask AI](src/geospatial_ai/orchestration/assistant.py) chuyển câu hỏi điện và CO₂ tới [nhánh tra cứu cục bộ](src/geospatial_ai/orchestration/energy_assistant.py). Nhánh này kiểm tra quyền, bảng và phiên bản qua `discover_energy_area` toàn QTSC, trả bằng chứng theo ngày và giới hạn câu hỏi theo dữ liệu hiện có. Cho phép mã công trình trong nhánh này. Lượt tra cứu kết thúc ngữ cảnh gửi ra ngoài. Bộ lọc riêng tư của OpenRouter và danh sách chín thao tác model được phép gợi ý giữ nguyên.

[ChatReply](src/geospatial_ai/schemas/assistant.py) thêm `energy_view` mặc định null, chỉ có giá trị khi `action=energy`, `task=discover_insights` và `status=ready_for_tool`. Trường này định nghĩa chỉ số, mức, mã công trình hoặc giới hạn Top. Các yêu cầu cũ vẫn hợp lệ. Cập nhật panel cùng backend để nhận thao tác mới. [Map assistant](../src/app/features/spatial-insights/map-assistant.component.ts) kiểm tra cấu trúc trước khi đưa ra nút xác nhận. Khi bấm, Discover thay vùng cũ bằng toàn khu, đọc lại qua `POST /discover/energy` và áp dụng lựa chọn lên bảng vừa xác minh. Không dùng số liệu hay hình học từ văn bản chat. [Phạm vi và kiểm tra](evaluation/reports/B08.4.md).

### Tích hợp

**Biên tích hợp.** Yêu cầu mang ID dự án, đầu vào ngôn ngữ hoặc cấu trúc, phiên bản dataset, vùng chọn và kịch bản. Trong PoC, dịch vụ giới hạn nguồn theo cấu hình cục bộ. Khi tích hợp sản phẩm, backend cung cấp quyền đã xác thực. Engine kiểm tra phạm vi quyền trước khi đọc dữ liệu. Phản hồi gồm ID lần chạy, trạng thái, insight, các ID đối tượng và hình học dẫn xuất. Khi trả GeoJSON cho web, dùng WGS84 theo thứ tự kinh độ, vĩ độ. Phép đo dùng CRS và đơn vị phù hợp với từng vùng.

## 6. Tính đúng đắn và khả năng tái lập

- Phân biệt dữ liệu đo, ước lượng, mô phỏng và chưa xác minh. Phân biệt lớp trống với lớp thiếu. Điều kiện bắt buộc chưa xác minh có trạng thái `unknown`, không được ghi là đạt.
- Giữ hình học nguồn và ID ổn định. Lưu các phép biến đổi, CRS làm việc, thời điểm dữ liệu, phiên bản quy tắc và phạm vi kịch bản. Các phương án chỉ tạo lớp dẫn xuất.
- Ghi lại yêu cầu đã làm rõ, phiên bản model, công cụ, tham số, seed nếu có, kết quả trung gian và trạng thái solver. Phân biệt lời giải khả thi, tối ưu đã chứng minh, vô nghiệm đã chứng minh và chưa kết luận.
- `validation/` kiểm tra từng lần chạy. `evaluation/` đo hiệu quả trên nhiều ca bằng dữ liệu đối chứng độc lập. Lỗi hiểu ý định, sai dữ liệu, sai hình học, sai tối ưu và sai diễn giải được báo riêng.
- Khi so sánh phương án, giữ chung mục tiêu, phiên bản dữ liệu và ràng buộc. Hiển thị mức cải thiện, giới hạn, độ nhạy và nguồn bằng chứng. Đối chiếu ngoài thực địa trước khi khẳng định hiệu quả vận hành.

## 7. Ca kiểm chứng xuyên suốt đầu tiên

**EXP-001** chọn hai vị trí trong danh sách 31 điểm đến, tối đa hóa số điểm cách ít nhất một vị trí không quá 250 m. Mỗi điểm có trọng số bằng nhau. Điểm đại diện là trọng tâm footprint trong EPSG:32648. Một điểm nằm trong cả hai vùng chỉ được đếm một lần.

Đối chiếu Random có seed, xếp hạng đơn lẻ, Greedy và thuật toán đề xuất với lời giải duyệt độc lập 465 cặp. Kiểm tra số điểm phủ, ràng buộc, chênh lệch tối ưu và thời gian. Lưu các trường hợp đồng hạng. Phép thử này đánh giá mô hình khoảng cách đường thẳng. Việc xác nhận khả năng tiếp cận thực tế cần lối vào, mạng đường và khảo sát.

Nguồn ban đầu dùng đường dẫn cấu hình tương đối với `geospatial-ai/`. Năm GeoPackage nằm ở `../../clean/ready/`, dữ liệu bãi xe ở `../../raw/parking.geojson`. Danh sách điểm đến tham chiếu nằm ở `../../qtsc_gis_digitaltwin-main/public/traffic/building-destinations.json`. Bản feature-update hiện thiếu tệp này. Ghi nguồn, checksum và kiểm tra liên kết ID trước khi dùng cho EXP-001.

## 8. EXP-002 — Từ câu hỏi trồng cây đến phương án

**Câu hỏi thử nghiệm** là “I want to plant 50 trees at QTSC to improve the walking experience.” Đây là ca kiểm chứng dùng chung cho AI và GIS. Dùng thêm ca trạm sạc, tuyến và vùng để kiểm tra khả năng áp dụng ngoài bài toán cây xanh.

- **Giai đoạn AI.** So sánh liên kết theo từ khóa với truy xuất ngữ nghĩa và đồ thị tri thức trên câu hỏi có nhãn do người xác nhận. Đo độ đúng ý định, tỷ lệ tìm đủ lớp bắt buộc, tỷ lệ hỏi lại đúng, kế hoạch hợp lệ và số kết luận thiếu bằng chứng. Lưu cả trường hợp thiếu dữ liệu.
- **Giai đoạn GIS.** Xác nhận chỉ số, ngày giờ, phần lối đi, kích thước tán ở mốc đánh giá và ràng buộc. Đo phần bóng mát tăng thêm so với hiện trạng, hợp nhất vùng chồng lấn trước khi đếm. Chỉ tính người-phút khi có dữ liệu tương ứng. So sánh hiện trạng, phương án người dùng, chọn ngẫu nhiên có seed, Greedy và phương án đề xuất trên cùng tập ứng viên hợp lệ và ngân sách.
- **Đối chứng.** Kiểm tra vùng bóng đổ bằng ca hình học có lời giải độc lập. Duyệt hết tập nhỏ để kiểm tra tối ưu, ghi độ lệch, thời gian và số vi phạm. Tách thiếu dữ liệu khỏi vô nghiệm đã chứng minh. Nếu không thể xác nhận đủ 50 vị trí, báo số lượng đã xác nhận và nguyên nhân, không tự hạ yêu cầu.
- **Giới hạn QTSC.** [Kiểm kê T02](docs/qtsc-inventory.md) chưa xác nhận mạng đi bộ, hình học tán cây, lưu lượng và hạ tầng ngầm. Nhiều chiều cao là ước lượng. Cho phép kiểm chứng thuật toán trên mẫu mô phỏng có nhãn. Cần xác minh dữ liệu và khảo sát trước khi đề xuất triển khai thực địa.
