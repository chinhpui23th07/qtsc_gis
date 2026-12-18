# 120 câu hỏi phát triển · Spatial Insight Engine v1.2

Mỗi hàng là một tình huống với hai cách hỏi độc lập. Ví dụ, D09a là cách hỏi bên trái của D09. Nhóm theo chức năng để rà soát độ bao phủ. Chỉ chuyển nội dung từng câu từ [dev.jsonl](dev.jsonl) cho parser. Chưa có nhãn chuẩn.

[Ma trận](COVERAGE.md) · [Hướng dẫn gán nhãn](ANNOTATION.md) · [Quy trình đánh giá](README.md)

## Discover Insights

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D06 | Trong quý 1 năm 2026, những đoạn đường nào ở QTSC ngập trên 2 lần? | Liệt kê các đoạn đường thuộc QTSC có hơn hai lần ngập trong ba tháng đầu năm 2026. |
| D12 | Tại QTSC, những trụ điện hiện hữu nào nằm trong hành lang bảo vệ đường ống nước ngầm? | Rà soát toàn QTSC và liệt kê các cột điện đang nằm trong hành lang bảo vệ của tuyến ống nước ngầm. |
| D13 | Trong quý 1 năm 2026, những đoạn đường nào ở QTSC ngập từ 2 lần trở lên? | Liệt kê các đoạn đường thuộc QTSC bị ngập ít nhất hai lần trong ba tháng đầu năm 2026. |
| D14 | Ở QTSC hôm 15/4/2026 lúc 14 giờ, đoạn vỉa hè nào có dưới 20% diện tích được che nắng? | Lúc 2 giờ chiều ngày 15 tháng 4 năm 2026 ở QTSC, tìm những đoạn vỉa hè mà bóng mát phủ chưa tới 20% diện tích. |
| D15 | Tòa nhà nào trong QTSC phải đi bộ hơn 10 phút mới tới được trạm xe buýt gần nhất? | o qtsc, tu toa nha nao di bo den tram xe buyt gan nhat mat hon 10 phut? |
| D16 | Cho tôi số cây xanh trên mỗi km đường của từng tuyến ở QTSC, xếp từ ít đến nhiều. | Ở QTSC, xếp các tuyến đường theo số cây trên một kilômét, tuyến ít cây nhất lên đầu. |
| D17 | Ở khu A có lô đất nào có mật độ xây dựng cao bất thường không? | Lô nào trong khu A xây dày đặc một cách khác thường vậy? |
| D18 | Diện tích bề mặt thấm nước của từng phường thay đổi bao nhiêu mét vuông từ năm 2020 đến năm 2025? | So với 2020, năm 2025 mỗi phường tăng hay giảm bao nhiêu m² bề mặt cho nước thấm qua? |
| D19 | Những bãi xe nào ở khu B tạo thành cụm quá tải trong giờ cao điểm? Chưa có số chỗ của từng bãi. | Tôi chưa có sức chứa từng bãi xe ở khu B. Giờ cao điểm thì những bãi quá tải nào tập trung thành cụm? |
| D20 | Tại khu A ngày 1/6/2026, tỷ lệ che phủ tán cây và nhiệt độ bề mặt lúc 12 giờ tương quan thế nào theo từng ô 100 m × 100 m? | Chia khu A thành ô vuông cạnh 100 m rồi tính tương quan giữa độ phủ tán cây và nhiệt độ bề mặt lúc 12h ngày 01/06/2026. |
| D21 | Từ cổng Nam tới thư viện QTSC, đoạn nào trên lối đi bị đứt quãng đối với người dùng xe lăn? | Người đi xe lăn từ cổng Nam đến thư viện QTSC sẽ gặp những chỗ nào làm gián đoạn lối đi? |
| D22 | Trong khu B, tìm các cặp thửa đất có phần diện tích chồng nhau, bỏ qua trường hợp chỉ chung ranh. | Ở khu B, thửa nào đè lên thửa nào? Chỉ tính khi phần giao có diện tích lớn hơn 0. |
| D23 | Tìm cụm đèn đường hỏng liên tiếp trên đường số 3 theo nhật ký sự cố. Tôi chưa chọn khoảng thời gian. | Chưa chốt xem nhật ký sự cố từ ngày nào đến ngày nào, nhưng trên đường số 3 có những dãy đèn nào hỏng liền nhau? |
| D24 | Ở QTSC, những quán ăn nào gần cổng Bắc? | gan cong Bac QTSC co nhung quan an nao vay? |
| D25 | Liệt kê các tòa nhà ở QTSC chưa có thông tin cao độ nền, kể cả khi đã biết chiều cao tòa nhà. | Ở QTSC, tòa nào còn thiếu cao độ nền? Đã có số liệu chiều cao công trình thì vẫn liệt kê nếu thiếu cao độ nền. |

## 4.1 Khởi tạo đề xuất

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D26 | Tạo đề xuất lắp 1 trụ điện tại P01 ở QTSC, để ở dạng nháp. | Lưu bản nháp đặt một cột điện mới ở điểm P01 trong QTSC. |
| D27 | Vẽ tuyến ống cấp nước dự kiến từ N1 qua N2 đến N3, đường kính 150 mm. | Lập đề xuất ống nước đường kính 150 milimét, đi lần lượt N1 → N2 → N3. |
| D28 | Trong phương án A, nâng mô hình 3D tòa B07 từ 12 m lên 18 m và giữ nguyên diện tích chân đế. | Giữ diện tích đáy như cũ, chỉnh chiều cao mô hình 3D của B07 từ 12 lên 18 mét trong PA A. |

## 4.2 Phát hiện xung đột

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D09 | Ở QTSC, móng trụ điện em định đặt tại điểm P01 có chồng lên tuyến cáp điện ngầm nào trên bản đồ không? | Trên bản đồ QTSC, có đường cáp điện ngầm nào đi qua phần móng cột điện dự kiến ở P01 không? |
| D10 | Ở QTSC, bản đồ chỉ có tuyến cáp ngầm nhìn từ trên xuống, chưa có độ sâu. Có thể kết luận móng trụ điện tại P02 sẽ chạm cáp không? | Tại P02 trong QTSC, biết vị trí cáp điện ngầm trên mặt bằng nhưng chưa biết cáp chôn sâu bao nhiêu thì đã xác định được móng cột điện có va vào cáp chưa? |
| D29 | Khoanh vùng thi công C2 từ 1/6 đến 30/6/2027, xem có công trình nào đang thi công trùng cả diện tích và thời gian không. | Ở vùng C2 dự kiến thi công trong tháng 6/2027, công trường nào chồng diện tích với C2 và có lịch thi công giao nhau? |

## 4.3 Quan hệ không gian

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D30 | Từ vị trí trụ điện dự kiến P03 đến tủ điện T4, khoảng cách đường thẳng là bao nhiêu mét? | Đo theo đường chim bay từ chỗ đặt cột điện P03 tới tủ T4 được mấy mét? |
| D31 | Từ vị trí trụ điện dự kiến P03 đến tủ điện T4, khoảng cách ngắn nhất dọc mạng ống luồn cáp là bao nhiêu mét? | Đi theo ống luồn cáp từ chỗ đặt cột điện P03 tới tủ T4 thì đường ngắn nhất dài mấy mét? |
| D32 | Tuyến mới R7 nối vào đường một chiều R2. Từ R7 có thể đi hợp lệ tới cổng Đông qua R2 không? | Nếu nối đường R7 vào R2 thì xe từ R7 chạy đúng chiều đường R2 có tới cổng Đông được không? |

## 4.4 Kiểm tra điều kiện

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D33 | Đề xuất xây nhà trên lô L5 với hệ số sử dụng đất 3,2 có đạt không? Tôi chưa có quy định áp dụng cho lô này. | Chưa rõ quy định nào áp dụng ở L5, liệu phương án xây nhà có hệ số sử dụng đất 3,2 ở đó có đáp ứng không? |
| D34 | Kiểm tra 8 cây dự kiến dọc đường D1, cây nào có tâm gốc cách tường rào dưới 2 m thì đánh dấu. | Trong tám cây định trồng trên đường D1, chỉ ra các cây có khoảng cách từ tâm gốc đến hàng rào xây nhỏ hơn 2 mét. |
| D35 | Theo điều kiện tôi đặt, công trình không được cao quá 20 m. Đề xuất cao đúng 20 m ở lô L8 có đáp ứng không? | Lô L8 dự kiến xây cao 20 mét, có đạt yêu cầu chiều cao tối đa 20 mét của tôi không? |

## 4.5 Đánh giá tác động

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D01 | Trồng thêm 100 cây sẽ cải thiện độ che phủ và bóng mát tại những khu vực nào? | Những khu vực nào sẽ có thêm bóng mát và độ che phủ nếu trồng 100 cây nữa? |
| D02 | Bổ sung một trạm xe buýt sẽ cải thiện khả năng tiếp cận cho bao nhiêu người? | Bao nhiêu người sẽ tiếp cận xe buýt thuận tiện hơn nếu có thêm một trạm? |
| D03 | Mở rộng đường sẽ tác động đến bao nhiêu cây xanh và diện tích đất? | Nếu nới rộng đường thì bao nhiêu cây và bao nhiêu mét vuông đất bị ảnh hưởng? |

## 4.6 Đánh giá mức phù hợp

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D36 | Chấm mức phù hợp của lô B3 để làm bãi xe theo nhu cầu 60% và khả năng tiếp cận 40%. Loại ngay nếu lô nằm trong vùng ngập. | Lô B3 làm bãi đỗ xe được mấy điểm? Nếu thuộc vùng ngập thì loại, còn lại cho trọng số 0,4 với khả năng tiếp cận và 0,6 với nhu cầu. |
| D37 | Khu đất K2 có ổn để làm công viên không? | Nếu làm công viên thì đất K2 có phù hợp ko? |
| D38 | Chấm điểm mở cửa hàng tại L3 theo đúng hai trọng số 70% cho lượng khách và 50% cho giá thuê. Tổng phải bằng 100%, không được điều chỉnh. | Với mặt bằng L3, chỉ xét giá thuê 50% và lượng khách 70% để chấm điểm mở cửa hàng. Giữ nguyên cả hai tỷ lệ nhưng phải cộng lại đúng 100%. |

## 4.7 Vị trí hoặc hướng tuyến thay thế

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D11 | Nếu P01 vướng cáp ngầm, tìm vị trí đặt trụ điện thay thế gần P01 nhất trên cùng vỉa hè ở QTSC, ngoài hành lang bảo vệ cáp. | Ở QTSC, nếu không đặt được cột điện tại P01 vì vướng cáp ngầm, chỗ nào trên cùng vỉa hè nằm ngoài hành lang bảo vệ cáp và gần P01 nhất? |
| D39 | Tuyến ống cấp nước N1–N3 đi qua hồ. Tìm tuyến thay thế ngắn nhất tránh hồ và giữ nguyên hai đầu. | Đổi đường đi của ống nước đang cắt hồ sao cho không qua hồ, vẫn từ N1 đến N3 và dài ít nhất có thể. |
| D40 | Khu đất K2 quá nhỏ. Tìm khu liền khoảnh khác rộng ít nhất 2 ha, gần K2 nhất theo khoảng cách giữa hai ranh để làm công viên. | Thay K2 bằng khu đất làm công viên rộng từ hai hecta trở lên, không bị chia cắt. Chọn nơi có ranh gần ranh K2 nhất vì K2 thiếu diện tích. |

## 4.8 So sánh kịch bản

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D41 | So sánh diện tích sân trường bị che nắng nếu xây tòa B07 cao 12 m hoặc 18 m lúc 15h ngày 21/12/2026. | Lúc 3 giờ chiều 21/12/2026, bóng tòa B07 phủ bao nhiêu diện tích sân trường ở hai phương án cao 12 và 18 mét? |
| D42 | So sánh chi phí xây dựng và thời gian đi bộ trung bình của nhân viên giữa một bãi xe 300 chỗ và ba bãi mỗi bãi 100 chỗ tại QTSC. | Tại QTSC, xây 1 bãi 300 chỗ hay 3 bãi 100 chỗ mỗi bãi thì chi phí xây và thời gian đi bộ trung bình của nhân viên chênh nhau thế nào? |
| D43 | So sánh độ phủ tán cây dọc vỉa hè QTSC sau 5 năm giữa phương án trồng 50 cây tập trung và 50 cây rải đều. | Sau năm năm, vỉa hè QTSC có độ phủ tán cây khác nhau ra sao nếu cùng 50 cây mà trồng gom một chỗ hoặc phân bố đều? |

## 4.9 Danh sách phát hiện

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D44 | Với đề xuất tuyến cáp C4, chỉ liệt kê xung đột nghiêm trọng kèm lớp dữ liệu làm căn cứ cho từng mục. | Lọc kết quả phương án cáp C4, chỉ giữ các xung đột mức nghiêm trọng và cho biết từng xung đột dựa trên lớp dữ liệu nào. |
| D45 | Nhóm các phát hiện của phương án A theo mã thửa đất, xếp thửa có nhiều vi phạm nhất lên đầu. | Trong PA A, gom kết quả đánh giá theo ID thửa rồi sắp theo số vi phạm giảm dần. |
| D46 | Mở phát hiện này của đề xuất B07 trên bản đồ 3D và tô sáng các công trình liên quan. | Trên bản đồ ba chiều, cho xem vị trí của phát hiện này trong phương án B07 và đánh dấu các tòa nhà liên quan. |

## 4.10 Giải thích và hỗ trợ quyết định

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D04 | Tại sao vị trí này chưa phù hợp? | Lý do nào khiến chỗ này chưa thích hợp? |
| D47 | Vì sao lô B3 bị chấm thấp cho mục đích làm bãi xe? Cho biết tiêu chí kéo điểm xuống nhiều nhất và số liệu đi kèm. | Trong kết quả đánh giá làm bãi đỗ xe ở B3, yếu tố nào làm giảm điểm nhiều nhất? Giải thích bằng số liệu. |
| D48 | Cần khảo sát thêm những gì để biết có thể đặt trụ điện tại P02 khi chưa rõ độ sâu cáp ngầm? | P02 chưa có số liệu độ sâu cáp ngầm. Muốn biết dựng cột điện ở đó được không thì phải đo đạc bổ sung gì? |

## Spatial Optimization

| Mã | Cách hỏi a | Cách hỏi b |
|---|---|---|
| D05 | Tại QTSC, hãy chọn đúng 4 vị trí đặt ghế nghỉ nhưng tổng số vị trí không được vượt quá 3. | Tìm chỗ cho đúng bốn ghế nghỉ ở QTSC, mỗi ghế một chỗ và chỉ được chọn tối đa ba chỗ. |
| D07 | Tìm vị trí cho 2 trạm sạc sao cho tổng chiều dài cáp đấu nối ngắn nhất. | Đặt hai trạm sạc ở đâu để tổng chiều dài cáp đấu nối là nhỏ nhất? |
| D08 | Ở QTSC nên bố trí thêm tiện ích gì để nơi này đáng sống hơn? | Muốn QTSC đáng sống hơn thì cần bổ sung tiện ích nào? |
| D49 | Tìm 50 vị trí trồng cây trong QTSC để người đi bộ thấy dễ chịu hơn. | Ở QTSC nên trồng cây ở 50 chỗ nào để đi bộ thoải mái hơn? |
| D50 | Tìm 50 vị trí trồng cây trong QTSC để tăng nhiều nhất diện tích vỉa hè được che nắng lúc 12 giờ ngày 1/6/2030. | Ở QTSC nên trồng cây ở 50 chỗ nào để phần vỉa hè có thêm bóng mát lớn nhất lúc 12h ngày 01/06/2030? |
| D51 | Tại phường An Bình, chọn 5 trạm xe buýt sao cho nhiều cư dân nhất có thể đi bộ đến ít nhất một trạm trong 10 phút. | Đặt đúng năm trạm xe buýt ở phường An Bình sao cho số dân đi bộ tới trạm gần nhất mất không quá mười phút là lớn nhất. |
| D52 | Phường An Bình cần ít nhất bao nhiêu trạm xe buýt và đặt ở đâu để ít nhất 90% cư dân có thể đi bộ đến trạm trong 10 phút hoặc ít hơn? | Tìm cách bố trí ít trạm xe buýt nhất ở phường An Bình để ít nhất 90% người dân đi bộ đến trạm gần nhất không quá 10 phút. |
| D53 | Chọn 2 vòi nước uống ở QTSC để quãng đường đi bộ xa nhất từ mỗi tòa nhà tới vòi gần nhất là ngắn nhất. | Ở QTSC, đặt hai vòi nước uống sao cho khoảng cách đi bộ từ tòa nhà bất lợi nhất đến vòi gần nó nhất giảm tới mức thấp nhất. |
| D54 | Chọn 2 vòi nước uống ở QTSC để tổng quãng đường đi bộ từ mỗi tòa nhà tới vòi gần nhất là ngắn nhất. | Mỗi tòa nhà ở QTSC tính một lần đi bộ đến vòi nước uống gần nhất. Đặt hai vòi ở đâu để tổng đường đi là ngắn nhất? |
| D55 | Với tối đa 500 triệu đồng, chọn các đoạn vỉa hè ở QTSC để sửa sao cho tổng chiều dài sửa được là lớn nhất. | o QTSC co 500 trieu dong, nen sua nhung doan via he nao de sua duoc dai nhat ma ko vuot ngan sach? |
| D56 | Tìm tuyến cáp quang ngắn nhất từ A1 đến A9, không đào qua đường D5 và chỉ đi trong hành lang kỹ thuật. | Kéo cáp quang từ A1 tới A9 theo hành lang kỹ thuật thì đi đường nào ngắn nhất nếu cấm đào cắt đường D5? |
| D57 | Chọn một chỗ đặt trạm sạc tại khu C. Ưu tiên duy nhất là chi phí thấp nhất, đồng thời ưu tiên duy nhất phải là phục vụ nhiều xe nhất. | Tìm vị trí cho 1 trạm sạc khu C. Chỉ tối đa hóa số xe phục vụ, nhưng cũng chỉ được tối thiểu hóa chi phí. |
| D58 | Tìm các thửa liền nhau ở phường Tân Phú để làm kho, tổng diện tích từ 1,5 ha trở lên và tổng giá mua thấp nhất. | Ở phường Tân Phú, mua nhóm thửa đất tiếp giáp nào làm kho tốn ít nhất mà vẫn có ít nhất 15.000 m² liền khoảnh? |
| D59 | Ở QTSC chọn vị trí bãi xe thế nào để cân bằng giữa chi phí thấp và phục vụ nhiều nhân viên? | Đặt bãi đỗ xe ở đâu trong QTSC để vừa rẻ vừa đáp ứng được nhiều nhân viên một cách cân đối? |
| D60 | Phân công 3 đội bảo trì cho 12 tòa nhà QTSC để giảm tổng quãng đường di chuyển, không vượt năng lực từng đội. Tôi chưa có số liệu năng lực. | Ở QTSC có ba đội bảo trì và mười hai tòa nhà, chia việc sao cho tổng đường đi ngắn nhất mà không đội nào quá tải? Chưa biết sức làm việc của mỗi đội. |
