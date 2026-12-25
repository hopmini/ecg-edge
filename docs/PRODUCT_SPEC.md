# Phạm vi đồ án ECG – thiết bị đeo – điện toán biên

Chốt ngày 24/12/2026 theo yêu cầu thu gọn của người làm đồ án.

**Tên đề tài:** Nghiên cứu giải pháp cho hệ thống cảnh báo bất thường qua tín hiệu điện tâm đồ sử dụng thiết bị đeo và mạng điện toán biên.

## 1. Mục tiêu và câu hỏi nghiên cứu

Nhận chuỗi ECG từ nguồn đeo được tích hợp hoặc nguồn mô phỏng/hồi cứu; kiểm chất lượng và phân tích gần nguồn; lưu và đồng bộ cảnh báo kèm đoạn sóng để người vận hành kiểm tra. Nguồn hiện có là synthetic/MIT-BIH, chưa xác minh thu trên người bằng phần cứng wearable.

Cần trả lời bằng thực nghiệm:

1. Phát hiện đúng/sai thế nào trên dữ liệu có nhãn? Báo confusion matrix, precision/recall/F1 từng lớp và macro-F1; không chỉ accuracy.
2. Edge so với Cloud khác nhau bao nhiêu về độ trễ, dữ liệu truyền, CPU và RAM trên cùng protocol/input?
3. SQI on/off ảnh hưởng cảnh báo sai và lượng tín hiệu bị loại thế nào?
4. Mất uplink và khôi phục có giữ thời gian/phiên gốc, chống mất/trùng trong giới hạn bộ đệm hay không?

Giao diện phục vụ quan sát và tái lập các câu hỏi này. Không mở rộng thành phần mềm quản lý cơ sở y tế.

## 2. Phạm vi chức năng đã chốt

Một cổng điều khiển tại `/dashboard`, năm mục chính:

| Mục | Giữ lại | Điều kiện nghiệm thu |
|---|---|---|
| Giám sát ECG | Sóng, BPM, SQI/HRV, nguồn/model, người đeo/phiên, kịch bản synthetic | Dữ liệu thật qua pipeline; phân biệt mới/cũ, pending/missing, fallback; không vẽ sóng giả làm live |
| Cảnh báo | Nhãn/lý do, đoạn ECG, mức độ, ACK/Resolve, TP/FP, lịch sử, CSV | Đúng quyền/phiên/thời gian; thao tác lưu bền, không mất bản nháp hoặc tạo báo động giả |
| Nguồn ECG | CSV/JSON, preset, tác vụ phân tích và kết quả | Validation đúng 360 Hz/mV, số mẫu và nguồn; upload không tự thay thế nhánh live |
| Thiết bị & phiên | Định danh người đeo tối thiểu, ngưỡng, Edge/wearable, gắn/thu hồi, phiên, mode/uplink, health | Không gán nhầm dữ liệu; bảo vệ key/scope; hiển thị desired khác applied |
| Thực nghiệm | Benchmark Edge/Cloud, SQI, model FP32/INT8 và artifact/run ID | Dùng số đã đo có nguồn/hash/protocol; kết quả xấu và giới hạn vẫn giữ |

Landing/hướng dẫn/kiến trúc/nghiên cứu vẫn là trang công khai gọn để giải thích và bắt đầu demo. Giữ Inter và Font Awesome local.

## 3. Phần loại khỏi sản phẩm

- Chatbot, trợ lý LLM, endpoint giải thích dùng Groq/Gemini và cấu hình provider tương ứng.
- Nhật ký triệu chứng, SOS nhập tay và producer tạo cảnh báo từ các thao tác này.
- Danh bạ người thân/liên hệ khẩn cấp và form chỉnh sửa liên hệ.
- Cổng người đeo/viewer riêng, đăng ký công khai và màn lựa chọn nhiều cổng.
- Màn quản trị người dùng/RBAC nhiều tầng trong demo; giữ backend provisioning/grant tối thiểu để không phá xác thực và quyền trên dữ liệu.
- Nghiệp vụ đặt lịch, khám, kê đơn, lễ tân đã loại ở đợt trước.

Xóa route/controller/service/frontend của phần bỏ, không chỉ giấu menu. Dữ liệu và migration cũ được bảo toàn: bảng/field lưu trữ lịch sử có thể còn để nâng cấp/backup, nhưng không có producer hoặc API sản phẩm cho tính năng đã bỏ. Không tự drop bảng có dữ liệu hay xóa bản ghi cũ.

## 4. Tài khoản và ranh giới dữ liệu

Dùng `admin` làm tài khoản trình diễn kỹ thuật duy nhất. Tài khoản phải được cấp grant `monitor` rõ ràng cho các hồ sơ demo mới được đọc và xử lý ECG; quyền admin không tự cho phép đọc mọi người đeo. `monitor` cũ có thể vào cùng cổng với phạm vi được cấp; không cần cổng UI riêng.

Giữ xác thực, đổi mật khẩu/đăng xuất, audit, scope trên list/detail/count/export/job/file/WebSocket. Giữ DB role/token cũ để không phá lịch sử; loại vai trò khỏi giao diện không có nghĩa cấp lại quyền cho tất cả tài khoản.

`/monitor` và `/admin` chỉ chuyển về cùng cổng để link cũ không hỏng. `/wearer`, `/register`, API chatbot/triệu chứng/SOS/LLM bị loại. Tên DB/transport `patients`, `patient_id`, `doctor_id` giữ nguyên cho provenance và gói đang đệm; giao diện gọi người đeo/phiên.

## 5. Luồng kỹ thuật và quyết định cảnh báo

Nguồn ECG → broker → Edge tiền xử lý/SQI/R-peak/BPM/model → outbox hữu hạn → HTTP ingest → Cloud DB/file riêng tư → WebSocket/giao diện.

- Gói có device/session, sample rate, sequence/event ID và sampled time. Retry cùng ID không trùng; cùng ID khác payload bị từ chối.
- SQI kém tạo POOR_SIGNAL; BPM ngoài ngưỡng chọn TACHY/BRADY làm nhãn chính, giữ bằng chứng morphology/HRV và mức nghiêm trọng. Nếu BPM trong ngưỡng, dùng nhánh morphology/HRV hiện có. Một alert/cửa sổ; chính sách này không làm accuracy classifier tăng.
- Cloud chỉ ACK sau mốc lưu bền; đồng bộ muộn giữ thời gian gốc. Mất mạng không có nghĩa người giám sát từ xa vẫn nhận ngay.
- Nhịp, SQI và confidence là đầu ra nghiên cứu; không thay chẩn đoán. Tín hiệu phẳng/tuột điện cực giả lập không được gọi là ngừng tim.

## 6. Công việc và thứ tự thực hiện

| Bước | Việc | Bằng chứng cần có |
|---|---|---|
| 1 | Chốt phạm vi và đường dẫn trong tài liệu | Tài liệu này, demo/test guide đồng nhất |
| 2 | Xóa nghiệp vụ phụ và gom một cổng | OpenAPI không còn API bỏ; frontend không gọi chúng; five-tab console |
| 3 | Giữ luồng ECG/quyền/dữ liệu sau thu gọn | Test scope/ingest/ACK/file/jobs/session, seed idempotent; không reset DB cũ |
| 4 | Nghiệm thu luồng chính trên demo riêng | normal, tachy/brady, poor signal, upload completed, ACK/Resolve, quyền và responsive |
| 5 | Khắc phục runtime chậm/stale và kiểm mất kết nối | Tuổi nguồn, throughput/queue/latency, retry/recovery có bằng chứng; không sửa timestamp để trông mới |
| 6 | Hoàn thiện thực nghiệm khoa học | Input/split/config/hardware cố định, artifact và số liệu tái lập được |
| 7 | Chuyển máy và bàn giao | Dependency sạch, env mẫu, migration/seed/start/stop, test và phần chưa xác minh |

Chỉ đánh đạt khi có bằng chứng trong IMPLEMENTATION_STATUS. Việc có tab benchmark không chứng minh nghiên cứu đã xong.

## 7. Giới hạn nghiên cứu phải giữ

Baseline CNN cũ có macro-F1 khoảng 0,364, recall S/F/Q bằng 0 trên tập khóa. Không lấy accuracy cao để kết luận model đủ dùng. Benchmark cũ 17 cấu hình/170 trial chỉ đúng protocol/máy/source đã ghi; source mới cần run ID mới để đo lại. Không sửa raw artifact hoặc số liệu lịch sử khi dọn code.

Chưa xác minh wearable vật lý, an toàn trên người, độ chính xác lâm sàng, máy thứ hai hoặc triển khai Internet. Preview 8099 từng có nguồn trễ hơn hai phút; đã sửa pacing simulator và quan sát mẫu mới khoảng 1,5–2,4 giây. Vẫn phải kiểm freshness trước mỗi demo realtime.

## 8. ECG là gì? Thiết bị ECG là gì?

ECG/EKG (electrocardiogram) là bản ghi chênh lệch điện thế do hoạt động điện của tim theo thời gian, không phải âm thanh tim và không phải ảnh siêu âm. Điện cực tiếp xúc da, mạch analog khuếch đại/lọc tín hiệu nhỏ, ADC số hóa thành chuỗi mẫu. Trục ngang thường là thời gian (s), trục dọc là điện thế (mV) nếu thiết bị đã hiệu chuẩn.

Trên một nhịp điển hình có sóng P, phức bộ QRS và sóng T. Đỉnh R thường dùng để ước lượng khoảng RR và BPM. Không phải mọi biến dạng đều là bệnh: chuyển động, tiếp xúc điện cực kém, nhiễu điện lưới và bão hòa ADC cũng làm thay đổi sóng.

Phân biệt:

| Khái niệm | Vai trò | Không được hiểu nhầm |
|---|---|---|
| Điện cực/dây đo | Tiếp xúc da, dẫn tín hiệu | Không tự phân loại ECG |
| Module AD8232 | Analog front-end cho thu ECG một kênh | Không phải máy ECG y tế hoàn chỉnh, không tự chạy CNN |
| ESP32 | Vi điều khiển, ADC/kết nối và đóng gói dữ liệu | Không mặc định là máy Edge đã được đo hiệu năng |
| Edge node | Máy gần nguồn: laptop, Raspberry Pi hoặc thiết bị tương đương | Phải báo rõ CPU/OS khi đo; không lấy số WSL2 gọi là số Raspberry Pi |
| Cloud | Lưu, truy vấn, quản lý quyền, đồng bộ và giám sát từ xa | Không thay cảnh báo cục bộ khi uplink thực sự mất |
| Máy ECG 12 chuyển đạo | Thiết bị thu nhiều góc nhìn điện tim cho đánh giá chuyên môn | Không tương đương board AD8232 một kênh hoặc đồng hồ đo từng lúc |
| Cảm biến PPG/SpO₂ | Dùng ánh sáng đo biến thiên mạch máu/ước lượng chỉ số | Không phải tín hiệu điện tâm đồ ECG |

Ở demo hiện có, nguồn là **synthetic/MIT-BIH**, 360 mẫu/giây. Firmware ESP32 còn là hướng tích hợp; sự tồn tại của file firmware không chứng minh đã thu/kiểm thiết bị vật lý. Một kênh ECG không có cùng khả năng cung cấp thông tin với ECG 12 chuyển đạo.

Nguồn kiến thức: [MedlinePlus — Electrocardiogram](https://medlineplus.gov/lab-tests/electrocardiogram/), [Analog Devices — AD8232](https://www.analog.com/en/products/ad8232.html), [PhysioNet — MIT-BIH](https://physionet.org/content/mitdb/1.0.0/).

## 9. Có cần mua thiết bị? Khoảng bao nhiêu tiền?

**Để chạy và bảo vệ phần mềm hiện tại: không cần mua.** Máy tính chạy wearable simulator, Edge và Cloud bằng process riêng. MIT-BIH bổ sung tín hiệu hồi cứu; không thay thử nghiệm người thật hoặc phần cứng.

Nếu trường yêu cầu mô hình phần cứng, cần hỏi rõ phải có thu tín hiệu vật lý hay chỉ mô phỏng kiến trúc. Không mua đồng hồ có chữ ECG rồi giả định lấy được raw stream: nhiều hãng chỉ cho bản ghi từng lúc, export hạn chế hoặc cần SDK/quyền riêng.

| Phương án | Ngân sách tham khảo | Phù hợp |
|---|---|---|
| Synthetic + MIT-BIH trên máy sẵn có | Không cần thêm tiền mua cảm biến; vẫn có chi phí máy/điện/hosting nếu dùng | Hoàn thiện pipeline, demo lỗi và nghiên cứu hồi cứu |
| Board AD8232 + vi điều khiển + dây/điện cực + pin/vỏ | Dự trù khoảng 0,5–1,5 triệu VND cho mô hình phổ thông, chưa gồm máy Edge; đây là ước tính lập ngân sách, chưa phải báo giá nhà bán Việt Nam | Mô hình kỹ thuật cần tích hợp, hiệu chuẩn và kiểm an toàn |
| Board SparkFun AD8232 chính hãng | Trang hãng niêm yết **24,41 USD cho board** khi kiểm ngày 24/12/2026; chưa gồm vận chuyển, thuế, dây, điện cực, ESP32 hoặc nguồn | Tham chiếu chi phí linh kiện, không suy ra giá máy y tế |
| ECG cầm tay/Holter/12 chuyển đạo đạt chuẩn | Cần báo giá theo model/chứng nhận/phụ kiện; không dùng giá board để ước lượng máy | Đo lường chuyên môn theo chỉ định và quy trình phù hợp |

Giá và tồn kho thay đổi. [Trang SparkFun AD8232](https://www.sparkfun.com/sparkfun-single-lead-heart-rate-monitor-ad8232.html) là nguồn cho mức giá board nói trên; khoảng dự trù VND là ước tính, không phải báo giá được xác nhận.

**An toàn phần cứng:** Không nối mạch tự chế đang gắn điện cực trên người trực tiếp với nguồn điện lưới hoặc máy tính/USB chưa có cách ly y tế phù hợp. Dùng thiết bị thương mại đạt chuẩn hoặc bộ mô phỏng tín hiệu để thử phần cứng; thử trên người cần người có chuyên môn đánh giá an toàn. Không làm thử sốc điện, gây loạn nhịp hoặc tự thay đổi thuốc để tạo dữ liệu.


## 10. Tài liệu triển khai và nghiệm thu

- [INSTALL](INSTALL.md): Linux/WSL2, Python 3.12, PostgreSQL 16, Redis; env/migration/seed/chạy/backup.
- [DEMO_SCRIPT](DEMO_SCRIPT.md): thao tác và lời trình bày.
- [ECG_TEST_GUIDE](ECG_TEST_GUIDE.md), [ACCEPTANCE](ACCEPTANCE.md): ca thử và trạng thái.
- [THESIS_REPORT](THESIS_REPORT.md), [RESEARCH](RESEARCH.md): phương pháp, kết quả khóa và giới hạn.

Không thêm framework frontend, dịch vụ hoặc dependency để thực hiện việc thu gọn. Không init Git/commit/push/deploy khi chưa có yêu cầu. Không sửa hoặc restart runtime cũ 8088.
