# Kịch bản bảo vệ và câu hỏi phản biện

Bản làm việc, chưa thay video/bằng chứng nghiệm thu. [Trạng thái](../IMPLEMENTATION_STATUS.md) và [ca nghiệm thu ECG–Edge](ACCEPTANCE.md) quyết định phần nào được trình diễn. Dùng DB/broker/file cô lập và dữ liệu giả; thông báo qua sink. Chưa gửi tới người nhận thật. Không đưa token, cookie, mật khẩu hoặc địa chỉ liên hệ vào slide/video.

[Nguồn 15 slide](SLIDES.md) và [PDF bản nháp](SLIDES_DRAFT.pdf) dùng số classifier, matrix benchmark, RAM bổ sung đã đo ở phiên bản nghiên cứu trước; không coi số test cũ là kết quả source mới. Browser/upload đã kiểm; xem trạng thái hiện tại cho bằng chứng mới. Luồng giám sát ECG–Edge chưa nghiệm thu đầy đủ; cập nhật cùng bằng chứng cuối trước bảo vệ.

## Kịch bản 12–15 phút

| Thời gian | Nội dung | Bằng chứng phải mở |
|---|---|---|
| 0–2 phút | Vấn đề mất uplink, mục tiêu RQ1–RQ3, simulator và phạm vi | Sơ đồ kiến trúc, giới hạn dữ liệu/phần cứng |
| 2–4 phút | Chọn người đeo, gắn wearable và mở phiên đo không qua đặt lịch | Portal + request thành công; assignment/session gốc |
| 4–6 phút | ECG nhiều người, sự kiện kỹ thuật khác cảnh báo chuyên môn | Triage, nguồn/model/backend, giờ gốc/giờ nhận, trạng thái snapshot |
| 6–8 phút | Người giám sát mở đoạn ECG, kiểm SQI, ACK/Resolve và đánh giá cảnh báo | Snapshot đúng phiên/người đeo, trạng thái trước/sau và nhật ký xử lý |
| 8–10 phút | Mất uplink, phát hiện local, queue tăng rồi drain | Local diagnostic, số event/ACK/commit trước và sau khôi phục |
| 10–12 phút | Model, OTA và benchmark | Artifact/hash thật, desired/reported, thất bại giữ model cũ; raw run đã nghiệm thu |
| 12–15 phút | Kết quả nghiên cứu, kiểm quyền và giới hạn | Recall từng lớp, inference-only khác toàn luồng; A bị chặn khi đọc B |

Mọi bước chưa có gate Đạt được ghi là phần còn lại, không diễn thay bằng phản hồi mock. Video dự phòng phải ghi cùng phiên bản/cấu hình đã nghiệm thu; nếu chỉ phát lại video thì thông báo rõ. Khi lỗi demo, giữ lỗi và giải thích phạm vi thay vì đổi nhãn trạng thái thành thành công.

## Câu hỏi phản biện

**Vì sao cần Edge?** Edge tách khả năng xử lý cục bộ khỏi uplink Cloud. Đánh đổi là bộ đệm, đồng bộ lại, quản lý artifact và vận hành phức tạp hơn. Lợi ích byte/latency cần kết quả so sánh cùng input/model; kiến trúc riêng không chứng minh lợi ích định lượng.

**Có thực sự dùng thiết bị đeo không?** Đồ án dùng wearable mô phỏng và dữ liệu hồi cứu MIT-BIH. Firmware có trong source không thay bằng chứng phần cứng. Chưa đo pin, điện cực, ADC hoặc latency ESP32 thực.

**95,8% accuracy có tốt không?** Tập test lệch lớp. CNN có macro-F1 khoảng 0,364 và recall S/F/Q bằng 0 trên support 181/4/2. Đây là baseline nghiên cứu thiên về N/V, chưa đủ phát hiện năm lớp lâm sàng. Phải trình bày cả confusion matrix và support.

**Làm sao tránh leakage?** Khóa split theo nhóm người trước fit, giữ record 201/202 cùng người. Fit/weight/calibration chỉ dùng train; chọn checkpoint bằng validation. Test dùng đánh giá cuối, không đổi seed/split vì điểm thấp. Chỉ năm nhóm test và lớp hiếm vẫn hạn chế tổng quát hóa.

**Model có chạy thật hay tên INT8?** Có artifact FP32/INT8 load bằng ONNX Runtime CPU; graph QDQ và tám tensor weight INT8 được kiểm. Artifact 39084/19543 byte, hash trong run manifest. Agreement khoảng 99,9352% không có nghĩa chất lượng lâm sàng tốt.

**Có đạt dưới 2 ms không?** Phép đo hiện có chỉ bao `session.run` với input cấp sẵn trên i5-13500H/WSL2. Không gồm cửa sổ thu 3 giây, lọc, R-peak, SQI, lưu, mạng hoặc browser. Không dùng số đó làm cam kết end-to-end hay trên wearable.

**Pipeline có nhân quả không?** `filtfilt` hai chiều cần đủ cửa sổ. Beat 187 mẫu chứa 124 mẫu sau R, tương đương khoảng 344,44 ms ở 360 Hz. Đây là xử lý theo cửa sổ có look-ahead, chưa phải streaming nhân quả không trễ.

**Vì sao SQI quan trọng?** Nhiễu/lead-off có thể làm sai đỉnh, BPM, HRV và classifier. Gating giảm diễn giải chuyên môn từ tín hiệu kém; vẫn cần cảnh báo kỹ thuật, nhãn thiếu dữ liệu. Hiệu quả cụ thể cần thí nghiệm paired input, không suy ra từ một ví dụ waveform.

**HRV vài giây có chẩn đoán AF không?** Không. Cửa sổ ngắn có ít RR, chịu sai đỉnh và artefact; mỗi mẫu 360 Hz cách khoảng 2,78 ms. Nhãn nghi ngờ là quy tắc sàng lọc thử nghiệm; chưa có xác nhận AF lâm sàng phù hợp.

**Mất mạng có mất dữ liệu không?** Chỉ phát biểu trong biên đã kiểm: Redis Streams, SQLite outbox, sức chứa raw hữu hạn, ACK sau commit và retry event ID ổn định. MQTT QoS0, broker không bền, hỏng đĩa hoặc hết retention có giới hạn khác. Không có bảo đảm không mất trong mọi lỗi.

**Cloud commit nhưng response mất thì sao?** Retry cùng event ID và fingerprint trả lại receipt gốc, không tạo bản ghi mới. Cùng ID khác nội dung báo xung đột. Phép kiểm phải mất response thật sau commit rồi đối soát DB, không chỉ đổi cờ online.

**Đổi wearable cho người khác rồi dữ liệu cũ về thì sao?** Gắn theo assignment/session và thời điểm lấy mẫu gốc, không theo chủ thiết bị hiện tại. Kiểm khoảng hiệu lực và khóa lifecycle thống nhất; không tự gán phiên cho dữ liệu legacy thiếu chứng cứ.

**Admin có tự đọc mọi ECG không?** Role vận hành không tự cấp quyền lâm sàng. Backend kiểm scope tại list/detail/count/export/jobs/stream; admin có grant monitor mới được ACK/Resolve và đổi cấu hình trong scope. Revoke phải có hiệu lực với lần đọc/gửi tiếp theo, kể cả kết quả lưu.

**Backup DB đủ chưa?** Chưa. ECG/artifact là file ngoài DB; cần snapshot nhất quán, manifest integrity và restore cả metadata/file vào target mới. Quan hệ người đeo–thiết bị–phiên đo và byte waveform phải đọc lại được sau restore cô lập.

**Đóng góp chính là gì nếu classifier yếu?** Protocol tái lập giữ kết quả âm tính; pipeline có provenance theo phiên/thời gian; kiểm quyền và lịch sử phiên đo; kiểm độ bền và đo các đánh đổi Edge/Cloud. Không chuyển đóng góp kỹ thuật thành tuyên bố hiệu quả điều trị.

Nguồn số liệu và giới hạn: [báo cáo kỹ thuật](THESIS_REPORT.md), [protocol nghiên cứu](RESEARCH.md), [run classifier cuối](../data/research/mitbih-seed42-cnn12-atomic/REPORT.md), [matrix Edge/Cloud/SQI](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/REPORT.md) và [RAM bổ sung](../data/research/task9-precision-ram-20261224/REPORT.md). Byte body, inference-only và process RAM có biên đo riêng; chưa có latency browser hoặc hiệu quả lâm sàng.
