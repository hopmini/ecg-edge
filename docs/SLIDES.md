# Nền tảng cảnh báo ECG Wearable–Edge–Cloud

Đồ án tốt nghiệp — bản làm việc, chưa phải bản bảo vệ cuối.

Nghiên cứu giải pháp cho hệ thống cảnh báo bất thường qua tín hiệu điện tâm đồ sử dụng thiết bị đeo và mạng điện toán biên.

Thông tin trường, sinh viên và giảng viên bổ sung theo mẫu được cung cấp.

---

# Vấn đề và phạm vi

- Mất uplink có thể làm gián đoạn giám sát tập trung.
- Edge cần xử lý cục bộ, lưu bền và đồng bộ đúng sự kiện khi kết nối trở lại.
- Wearable mô phỏng, MIT-BIH hồi cứu, triển khai WSL2/Linux.
- Hệ thống nghiên cứu hỗ trợ giám sát; chưa phải thiết bị y tế được chứng nhận.

---

# Ba câu hỏi nghiên cứu

- RQ1: Edge thay đổi latency, byte uplink và khả năng hoạt động khi mất Cloud thế nào?
- RQ2: SQI gating thay đổi cảnh báo giả và bỏ sót trên cùng tín hiệu thế nào?
- RQ3: INT8 thay đổi chất lượng, kích thước, latency và RAM so với FP32 thế nào?
- Không đặt trước kết luận Edge hoặc INT8 luôn tốt hơn.

---

# Kiến trúc và ranh giới bền vững

- Wearable mô phỏng phát ECG qua Redis Streams tới Edge.
- Edge xử lý cửa sổ, lưu SQLite outbox trước gửi HTTP.
- Cloud xác thực, kiểm phiên/thời gian và commit PostgreSQL trước ACK.
- WebSocket cho live preview; preview không thay bản ghi lưu bền.
- FastAPI modular monolith; simulator, Edge và scanner là process riêng.

---

# Pipeline tín hiệu và giới hạn thời gian

- ECG 360 Hz, đơn vị mV; bandpass, notch, R-peaks, SQI và beat 187 mẫu.
- Cửa sổ 1080 mẫu tương đương 3 giây thu tín hiệu.
- Beat chứa 124 mẫu sau R, cần khoảng 344,44 ms look-ahead.
- Lọc hai chiều theo cửa sổ không phải streaming nhân quả không trễ.
- HRV ngắn hoặc tín hiệu kém phải ghi thiếu dữ liệu; không chẩn đoán AF.

---

# Dữ liệu và protocol không leakage

- MIT-BIH: 48 record, 47 nhóm người; 201/202 thuộc cùng người.
- Loại 4 record paced: còn 44 record, 43 nhóm.
- Split theo nhóm; train 60216, validation 12312, test 10801 nhịp.
- Test có 5 nhóm, 6 record; lớp hiếm support nhỏ.
- Chọn checkpoint bằng validation; không đổi split sau khi xem test.

---

# Kết quả classifier: accuracy chưa đủ

- FP32: accuracy 95,75965%; macro-F1 0,3639486.
- INT8: accuracy 95,77817%; macro-F1 0,3638209.
- Recall S/F/Q bằng 0 trên support 181/4/2.
- Baseline thiên về N/V, chưa đủ nhận diện năm lớp lâm sàng.
- Không có cảnh báo không đồng nghĩa sức khỏe bình thường.

---

# INT8: phép đo đúng biên

- Artifact FP32 39084 byte; INT8 19543 byte.
- Graph QDQ thật, 8 tensor weight INT8; agreement 99,9352%.
- Batch 1 inference-only p95: FP32 0,03081815 ms; INT8 0,017446 ms.
- i5-13500H, WSL2, ONNX Runtime CPU, 2 thread; 500 lần gọi mỗi backend.
- Không gồm acquisition, preprocessing, network, DB hoặc browser; chưa đo wearable thật.
- RAM post-hoc, 5 process/cell: INT8 VmHWM cao hơn FP32 1,12% batch1, 0,80% batch4.

---

# RQ1: byte và độ trễ đo thật

- 17 cấu hình, 5 lần lặp/mode: 170/170 trial hoàn tất trên cùng WSL2.
- Edge/Cloud process riêng, HTTP ingest thật, PostgreSQL riêng; WAN mô phỏng.
- Giảm HTTP body: 97,063% khi tắt preview; 61,239% khi bật preview; 58,568% với snapshot/retry.
- Baseline source-to-decision p95: Edge 3010,499 ms / Cloud 3153,178 ms, gồm acquisition 3 giây.
- Không đo header/TLS hoặc browser paint; RTT45 không cho p95 tăng đơn điệu trong batch nhỏ.

---

# RQ1: mất uplink không phục hồi tức thời

- Blockade HTTP 30/120 giây; broker và acquisition tiếp tục.
- Edge có 9/39 quyết định measured trong outage; Cloud-only có 0 quyết định cục bộ.
- POST cuối sau restore khoảng 15,2–15,6 / 63,4–63,6 giây do retry/backoff.
- Đối soát không mất/trùng/quarantine trong các trial hữu hạn; không suy thành bảo đảm mọi tải/lỗi.
- 20 snapshot ready, checksum bằng lát cắt gốc, có HTTP503/retry thật.

---

# RQ2: SQI và cách chấm cảnh báo

- 4 cặp bật/tắt gate; 200 so sánh SQI/status theo sequence không đổi.
- Noise/lead-off bật gate: chỉ POOR_SIGNAL; tắt gate có unmatched clinical alerts.
- Mỗi scenario chỉ 75 giây qua 5 trial; không coi rate ngoại suy là xác suất báo giả lâm sàng.
- Tachycardia ghép 5/5 episode synthetic; support nhỏ, chưa phải sensitivity lâm sàng.
- Alert lặp trong episode thật vẫn unmatched; cadence Edge khác Cloud phải công bố.

---

# Tính đúng khi lỗi và thay model

- Retry giữ event ID, fingerprint, thời gian và phiên gốc.
- Redis AOF/broker restart, worker SIGKILL, disk failure và HTTP outage kiểm riêng.
- Model registry kiểm provenance/hash; legacy không biến thành evaluated.
- OTA HTTP kiểm checksum, smoke CPU, commit cục bộ rồi mới báo applied.
- Desired khác actual; candidate lỗi giữ model cũ, rollback dùng artifact đã kiểm.

---

# Hành trình giám sát và quyền

- Người giám sát gắn wearable với người đeo và mở phiên đo.
- ECG/SQI, cảnh báo kèm đoạn tín hiệu, ACK/Resolve và đánh giá.
- Dữ liệu giữ phiên/thời gian gốc; cảnh báo từ pipeline ECG.
- Người thân chỉ đọc theo grant; admin không tự có quyền đọc ECG.
- Tác vụ phân tích riêng tư; một cổng vận hành ECG, không có chatbot.

---

# Bằng chứng hiện có và gate còn lại

- Đã xóa nghiệp vụ phòng khám; kiểm chứng source mới ghi ở IMPLEMENTATION_STATUS.
- Nghiên cứu classifier có split, source hash, artifact hash và raw predictions.
- Matrix 170 trial, audit và đối chứng RAM 20 process đã qua review; kết quả bất lợi giữ nguyên.
- Browser/upload và ba ca live đã smoke; nhịp nhanh còn sai nhãn, chưa nghiệm thu toàn ca.
- Không dùng số test làm thước đo hiệu quả điều trị.

---

# Demo và đóng góp cần chứng minh

- Demo: người đeo, thiết bị, phiên đo, ECG/SQI, cảnh báo, ACK/Resolve.
- Demo lỗi: mất uplink, local tiếp tục, queue tăng, khôi phục và đối soát event.
- Demo quyền: A bị chặn đọc B; revoke có hiệu lực với kết quả/stream.
- Đóng góp: protocol tái lập, provenance theo phiên/thời gian, quản trị model và độ bền dữ liệu.
- Bản cuối chỉ thêm số benchmark/video sau khi có raw evidence và nghiệm thu.
