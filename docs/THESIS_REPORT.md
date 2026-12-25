> Phạm vi source đã cập nhật: bỏ lịch khám/dịch vụ/lượt khám/kê đơn. Kết quả nghiên cứu bên dưới thuộc run đã khóa trước đợt sửa; bằng chứng runtime và giới hạn nhãn hiện tại xem [IMPLEMENTATION_STATUS](../IMPLEMENTATION_STATUS.md).

# Nghiên cứu giải pháp cho hệ thống cảnh báo bất thường qua tín hiệu điện tâm đồ sử dụng thiết bị đeo và mạng điện toán biên

**Bản thảo kỹ thuật đang triển khai.** Chưa áp dụng mẫu trình bày của trường. Các phần mô tả đích đến không thay cho bằng chứng đã nghiệm thu; trạng thái hiện tại ở [IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md). Chương kết quả ghi phép đo đã chạy và giữ đường dẫn raw results. Đã có baseline classifier; chưa có bằng chứng hiệu quả lâm sàng.

## Tóm tắt

Đồ án nghiên cứu pipeline ECG Wearable–Edge–Cloud với thiết bị đeo mô phỏng, xử lý tín hiệu và classifier ONNX tại Edge, hàng đợi lưu bền và API giám sát có phân quyền theo người đeo. Thực nghiệm dùng MIT-BIH chia độc lập người bệnh và các kịch bản synthetic có thể tái lập trên WSL2. Baseline CNN INT8 đạt accuracy 95,78% nhưng macro-F1 chỉ 0,364 và recall S/F/Q bằng 0; model chưa đủ nhận diện lâm sàng năm lớp. Matrix 17 cấu hình gồm 170 trial đo HTTP/process thật cho mức giảm byte body khoảng 97,1% khi tắt preview, 61,2% khi bật preview và 58,6% trong ca snapshot/retry. Edge tiếp tục quyết định cục bộ khi mất uplink, nhưng đồng bộ hết hàng đợi sau khôi phục có độ trễ do retry/backoff. INT8 giảm kích thước artifact và thời gian inference trong run đã đo, song phụ lục RAM 20 process ghi nhận đỉnh RSS cao hơn FP32 khoảng 0,8–1,1%. Full suite backend cuối đạt 428 passed, 3 warnings, no skips. Kết quả chứng minh các hành vi kỹ thuật trong phạm vi thử nghiệm hữu hạn, không chứng minh hiệu năng wearable thật hoặc hiệu quả lâm sàng. Vận hành đã qua review; giao diện giám sát ECG–Edge và nghiệm thu toàn luồng đang được hoàn thiện riêng.

Từ khóa: ECG, điện toán biên, SQI, ONNX, lượng tử hóa INT8, lưu bền, MIT-BIH.

## Abstract

This thesis investigates a Wearable–Edge–Cloud ECG pipeline using a simulated wearable, Edge signal processing and ONNX inference, durable queues, and wearer-scoped monitoring APIs. Experiments combine a patient-disjoint MIT-BIH split with reproducible synthetic scenarios on WSL2. The INT8 CNN baseline achieves 95.78% accuracy but only 0.364 macro-F1 and zero recall for S, F, and Q; it is inadequate for five-class clinical detection. A 17-configuration, 170-trial matrix measures separate processes and real HTTP ingestion. Request-body reductions are approximately 97.1% without preview, 61.2% with preview, and 58.6% in the snapshot/retry configuration. Edge processing continues during uplink outages, while retry backoff delays full synchronization after restoration. INT8 reduces artifact size and measured inference time, but a separate 20-process RAM probe observes a 0.8–1.1% higher resident-memory high-water mark than FP32. These bounded engineering results do not establish physical-wearable performance or clinical efficacy. Local operation, ECG–Edge monitoring interfaces, and complete browser acceptance remain separate work in progress.

Keywords: ECG, edge computing, signal quality, ONNX, INT8 quantization, durability, MIT-BIH.

## 1. Đặt vấn đề

Giám sát ECG liên tục tạo chuỗi mẫu theo thời gian, trong khi cảnh báo cần đến đúng người xử trí và giữ được ngữ cảnh bệnh nhân. Nếu toàn bộ xử lý phụ thuộc Cloud, mất uplink có thể làm gián đoạn phát hiện hoặc làm cảnh báo đến chậm. Xử lý tại Edge cho phép tiếp tục phân tích cục bộ, nhưng bổ sung các bài toán lưu bền, đồng bộ lại, quản lý phiên đo và quan sát trạng thái khi Cloud không kết nối.

Đồ án nghiên cứu các đánh đổi này bằng thiết bị đeo mô phỏng và dữ liệu ECG công khai. Phần demo liên kết người đeo–thiết bị–phiên đo, theo dõi ECG và SQI, phát hiện cục bộ tại Edge, đồng bộ Cloud và cho người giám sát xem/ACK/Resolve cảnh báo. Đặt lịch, lễ tân, dịch vụ và đơn thuốc nằm ngoài phạm vi chính. Phần thực nghiệm so sánh vị trí tính toán, lượng tử hóa model và SQI trong điều kiện kiểm soát. Số màn hình hoặc số endpoint không phải bằng chứng chất lượng thuật toán.

### 1.1. Mục tiêu

1. Xây dựng pipeline ECG có định danh phiên và thời điểm lấy mẫu, kiểm soát mất/trùng/đảo gói và đồng bộ sau mất Cloud.
2. Huấn luyện và đánh giá classifier nhịp nhẹ trên các tập người bệnh độc lập; chạy artifact ONNX thật tại Edge và Cloud.
3. Đo độ trễ, byte uplink, tài nguyên và hành vi khi có lỗi bằng định nghĩa tái lập.
4. Hoàn thiện quy trình demo có phân quyền ở backend, lịch sử xử trí và báo cáo tải từ dữ liệu thật.

### 1.2. Câu hỏi nghiên cứu

| Mã | Câu hỏi | Bằng chứng cần có |
|---|---|---|
| RQ1 | Edge thay đổi độ trễ, lưu lượng uplink và hoạt động khi mất Cloud thế nào so với Cloud-only? | Cùng input/model; đường HTTP/process thật; raw timings/bytes và đối soát sự kiện trước/sau lỗi |
| RQ2 | SQI gating ảnh hưởng cảnh báo trên tín hiệu sạch, nhiễu và lead-off thế nào? | Cặp input và seed cố định; so sánh bật/tắt; số báo giả, bỏ sót và mẫu bị chặn |
| RQ3 | INT8 thay đổi chất lượng, kích thước và chi phí suy luận so với FP32 thế nào? | Cùng test set đã khóa; artifact chạy được; support/confusion matrix, timing và cấu hình CPU |

Giả thuyết Edge giảm nhu cầu uplink trong một số chế độ chỉ là giả thuyết kiểm định. Truyền waveform live, retry và snapshot có thể làm lợi ích giảm. INT8 cũng không được giả định luôn nhanh hơn hoặc luôn giữ nguyên chất lượng.

### 1.3. Phạm vi

Hệ thống chạy local WSL2/Linux với simulator, Redis, Edge worker, FastAPI và PostgreSQL. Không dùng kết quả trên máy này để suy ra latency ESP32, pin wearable hoặc hiệu quả lâm sàng. N/S/V/F/Q là nhóm nhịp; chúng không phải năm chẩn đoán bệnh. Quy tắc `AFIB_SUSPECT` là dấu hiệu sàng lọc thử nghiệm, chưa có tập nhãn AF phù hợp để khẳng định độ nhạy/độ đặc hiệu.

## 2. Cơ sở và công trình liên quan

ECG biểu diễn hoạt động điện tim theo thời gian. Các phép đo trong đồ án dựa vào chuỗi mẫu và vị trí R-peak; lỗi lấy mẫu, phát hiện đỉnh hoặc chất lượng tín hiệu đều truyền sang BPM, HRV và classifier. Do đó cần đánh giá từng tầng, thay vì quy toàn bộ sai số cho CNN.

### 2.1. Tiền xử lý, R-peak và cửa sổ quan sát

Baseline dùng bandpass 0.5–40 Hz, notch 50 Hz và phát hiện R-peak lấy cảm hứng từ phương pháp Pan–Tompkins [3]. Đây là cách triển khai trong đồ án, không mặc nhiên tương đương toàn bộ thuật toán gốc. Phải công bố tham số, quy tắc refractory và xử lý biên khi báo kết quả.

Source hiện dùng `filtfilt` trên cửa sổ hữu hạn. Lọc hai chiều dùng mẫu tương lai trong cửa sổ, vì vậy không thể coi là bộ lọc streaming nhân quả không có look-ahead. Cửa sổ 3 giây đã cần thời gian thu trước khi suy luận. Với beat 187 mẫu, phần cắt bắt đầu 62 mẫu trước R và kết thúc trước vị trí R+125; mẫu cuối cách R 124/360 giây. Phải tách các khoản này khỏi inference-only latency.

### 2.2. SQI và HRV

SQI hiện tổng hợp đặc trưng như biên độ/phương sai, clipping và phổ. Ngưỡng khởi điểm 0.4 là cấu hình cần kiểm chứng trên thí nghiệm, không phải ngưỡng đã được xác nhận lâm sàng. Lead-off là lỗi thu nhận; không được diễn giải tín hiệu gần phẳng thành kết luận sinh lý chắc chắn. Khi SQI thấp, cảnh báo kỹ thuật và trạng thái thiếu dữ liệu vẫn cần hiển thị.

Với R-peak tại chỉ số `r_i`, khoảng RR tính bằng `(r_i-r_(i-1))/fs`. SDNN mô tả độ phân tán RR; RMSSD dựa trên bình phương chênh lệch RR liên tiếp; pNN50 là tỷ lệ chênh lệch tuyệt đối vượt 50 ms với mẫu số được công bố. Phải ghi số khoảng RR, độ dài quan sát và chính sách loại artefact. Không suy ra HRV ổn định hoặc chẩn đoán AF từ vài nhịp trong 3 giây. Ở 360 Hz, một bước mẫu khoảng 2.78 ms cũng đặt giới hạn độ phân giải thời gian.

### 2.3. Dữ liệu MIT-BIH và nhóm nhịp

MIT-BIH Arrhythmia Database 1.0.0 có 48 record từ 47 người [1,2]. Đặc biệt, 201 và 202 thuộc cùng một người theo phần giới thiệu chính thức [4]; split theo tên record mà không nhóm hai record này vẫn có thể rò rỉ người bệnh.

Cache đã tải có nguồn, license và checksum trong [SOURCE.md](../data/mitbih/SOURCE.md) và `data/mitbih/dataset_manifest.json`. Cả hai kênh của 48 record đã được đọc và đối chiếu checksum WFDB. Đây là kiểm tra dữ liệu, không phải kết quả model.

Mapping dự kiến kế thừa nhóm N/S/V/F/Q, công bố từng annotation symbol và chính sách paced/unmapped. Thí nghiệm chính loại các record paced 102,104,107,217 và phải giữ danh sách loại trong manifest. Q rất ít mẫu khi loại paced; không biến lớp Q thành bộ phát hiện nhiễu chung hoặc tuyên bố đã đánh giá tốt lớp thiếu support. Không tuyên bố tuân thủ tiêu chuẩn đánh giá AAMI chỉ từ việc dùng năm tên lớp.

![Phân bố annotation MIT-BIH trước chia tập](figures/mitbih_class_counts.svg)

Đếm trực tiếp annotation sau loại paced cho 44 record/43 nhóm: N=90125, S=2781, V=7009, F=803, Q=15. Đây là số nhãn thô trước loại beat ở biên cửa sổ và trước chia train/validation/test, không phải số mẫu được đánh giá hay metric model. Trục log thể hiện độ lệch lớp; số đếm, mapping và support theo record nằm trong [JSON kèm hình](figures/mitbih_class_counts.json). Hash từng annotation đã đối chiếu manifest trước đếm.

### 2.4. ONNX và lượng tử hóa

ONNX Runtime cung cấp cách chạy cùng artifact trên CPU tại hai vị trí xử lý. FP32 và INT8 cần cùng class mapping, input shape và preprocessing. Artifact có tên INT8 chưa chứng minh đã lượng tử hóa: phải kiểm graph/weights, load thành công, smoke test và đánh giá cùng mẫu. Nếu cần calibration, chỉ dùng train; không dùng test để chọn cấu hình lượng tử hóa.

## 3. Phân tích yêu cầu và kiến trúc

### 3.1. Tác nhân và quyền

| Tác nhân | Phạm vi chính | Giới hạn backend |
|---|---|---|
| Người vận hành (`admin`) | Một cổng ECG: giám sát, nguồn, thiết bị/Edge, model và thực nghiệm | Chỉ đọc/xử lý ECG khi có grant monitor rõ ràng |
| Giám sát (`monitor`) | Dùng cùng cổng trong scope được cấp | Không chỉnh hạ tầng hoặc đọc người đeo ngoài scope |
| Edge | Gửi dữ liệu cho node/session được phép | Khóa transport không cấp quyền truy cập tùy ý bệnh nhân khác |

Ẩn nút không thay kiểm quyền. List, detail, tổng số, export, tác vụ và WebSocket đều phải dùng cùng phạm vi. Thay đổi quyền phải có hiệu lực khi truy vấn hoặc gửi tiếp theo; không dựa vào patient_code do client tự khai.

### 3.2. Kiến trúc xử lý

```mermaid
flowchart LR
    W[Wearable mô phỏng] --> B[Redis Streams cục bộ]
    B --> E[Edge worker]
    E --> R[Raw rolling + SQLite outbox]
    R --> H[HTTP ingest có ACK]
    H --> C[FastAPI + PostgreSQL + ECG files]
    C --> P[Người đeo / Giám sát / Kỹ thuật]
    C --> N[Scanner + notification sink]
    E --> D[Chẩn đoán Edge qua loopback có token riêng]
```

Sơ đồ là kiến trúc đích; tiến độ từng đường ở IMPLEMENTATION_STATUS. Redis Streams chịu trách nhiệm replay đường wearable–Edge. SQLite giữ sự kiện cần gửi sau khi Edge đã xử lý. PostgreSQL và file ECG riêng tư giữ kết quả Cloud trước khi ACK. Các mốc này có trách nhiệm khác nhau; Redis Pub/Sub dùng live preview không thay thế hàng đợi bền.

### 3.3. Identity và lịch sử

Chuỗi liên kết chính là `User → Patient → DeviceAssignment → MonitoringSession → ECGIngestEvent → ECGSegment/ECGAlert`. Thiết bị hiện thuộc ai chỉ là trạng thái hiện tại; ECG đến muộn phải dùng assignment/session tại lúc lấy mẫu. Trả thiết bị hoặc đóng phiên và ingest phải theo cùng thứ tự khóa để không nhận mẫu sau mốc đóng đã commit.

Event ID giữ ổn định qua retry; sequence theo phiên và stream. Cùng ID/cùng payload trả lại kết quả đã commit; cùng ID/nội dung khác là xung đột. Phát hiện gap/out-of-order không đồng nghĩa xóa dữ liệu đến muộn. Metadata không được tự bổ sung session cho dữ liệu cũ khi không có bằng chứng lịch sử.

ERD rút gọn dưới đây chỉ thể hiện xương sống giám sát ECG. Chi tiết 20 bảng, FK, CHECK và partial index ở [từ điển dữ liệu](DATA_DICTIONARY.md); schema và runtime Task8 đã qua gate backend.

```mermaid
erDiagram
    patients ||--o{ device_assignments : assigned
    wearable_devices ||--o{ device_assignments : history
    device_assignments ||--o{ monitoring_sessions : tracks
    monitoring_sessions ||--o{ ecg_ingest_events : receives
    ecg_ingest_events |o--o| ecg_segments : stores
    patients ||--o{ ecg_alerts : concerns
    ecg_segments |o--o{ ecg_alerts : evidence
```

Cardinality của liên kết không thay luật publication hoặc state transition. Ví dụ FK phiên theo dõi tự nó không chứng minh khoảng thời gian ECG hợp lệ; backend còn kiểm assignment và khoảng hiệu lực. Số bảng tăng từ đề xuất 18 lên 20 do ledger ingest chống trùng xuyên stream và job phân tích có lifecycle/quyền sở hữu riêng, không do nhu cầu tạo thêm màn hình.

### 3.4. Lưu ECG và snapshot

Một kênh float32 ở 360 Hz cần `360 × 4 × 86400 = 124416000` byte, khoảng 118.7 MiB/ngày trước overhead. Vì vậy raw rolling, đoạn bất thường và snapshot có chính sách khác nhau; không lưu vô hạn toàn bộ sample trong JSONB.

File Cloud nằm ngoài static, tên do server tạo, có metadata count/rate/time/checksum và kiểm quyền tải. File tạm được fsync, rename, fsync directory trước metadata commit/ACK; rollback chỉ dọn file do transaction đó tạo. Khi crash có thể còn file mồ côi chưa commit; không được dọn tự động bằng cách có thể xóa file đang ghi.

Snapshot yêu cầu 10 giây trước và sau sự kiện. `pending` nghĩa chưa đủ dữ liệu; `ready` nghĩa có mẫu thật bao phủ toàn khoảng; `missing` có lý do. Sự kiện lệch lưới mẫu có thể cần 7201 mẫu thay vì 7200. Không nội suy hoặc chèn số 0 để biến khoảng thiếu thành đủ. Thời gian yêu cầu và thời gian thực của samples được lưu riêng.

### 3.5. Mất Cloud và quan sát cục bộ

Khi uplink mất, Edge vẫn có thể thu/nhận dữ liệu, phát hiện và lưu cảnh báo cục bộ trong giới hạn đã kiểm chứng. Bác sĩ qua Cloud không thể nhận tức thời bằng chính đường đang mất. Bảng chẩn đoán loopback dùng token đọc riêng, không đưa ingest key vào trình duyệt. Khi nối lại, giữ thời điểm gốc và đánh dấu đồng bộ muộn; không đổi thời gian cảnh báo cũ thành thời gian hiện tại.

Không gộp mất Cloud, mất broker, crash worker và hết đĩa thành một ca test. Mỗi lỗi có giới hạn phục hồi riêng và cần bằng chứng riêng.

```mermaid
sequenceDiagram
    participant S as Simulator
    participant B as Redis Streams
    participant E as Edge worker
    participant L as SQLite cục bộ
    participant C as Cloud ingest
    S->>S: Lưu journal packet có ID/thời gian gốc
    S->>B: XADD packet
    B->>E: Giao entry chưa ACK
    E->>L: Transaction raw + outbox + receipt
    L-->>E: Commit thành công
    E->>B: XACK
    E->>C: POST event đã lưu bền
    alt Cloud không kết nối hoặc mất ACK
        E->>L: Giữ pending, lưu lịch retry
        E->>C: Retry cùng event ID/nội dung gốc
    end
    C->>C: Kiểm phiên, lưu file bền và commit metadata
    C-->>E: Receipt đã commit hoặc receipt lần trước
    E->>L: Xác nhận event đã được Cloud nhận
```

Broker ACK chỉ xác nhận trách nhiệm đã chuyển sang store cục bộ, không xác nhận Cloud đã nhận. Byte đo là payload tại biên công bố; cờ giao bù có thể khác trên retry nhưng không làm thay đổi danh tính lâm sàng. Một worker active mỗi node là giới hạn hiện tại; nhiều worker cần cơ chế ownership/lease và phục hồi claim trước khi triển khai.

### 3.6. Phạm vi sản phẩm và tương thích

Quản trị cấp quyền `monitor` cho tài khoản giám sát trên người đeo. Demo bắt đầu từ gắn người đeo với thiết bị và mở phiên đo, không cần lịch khám. Người giám sát đọc ECG/SQI, mở đoạn tín hiệu của cảnh báo, xác nhận/đóng và đánh giá cảnh báo. Quản trị kỹ thuật quản lý thiết bị, Edge, kết nối, model và thực nghiệm. Không cần tác nhân lễ tân.

Module đặt lịch, dịch vụ, lượt khám và đơn thuốc đã gỡ khỏi source ứng dụng. Migration0008 xóa bốn bảng phòng khám, yêu cầu sao lưu và cờ xác nhận khi có dữ liệu. Vai trò là admin/monitor/wearer/viewer; giữ tên cột DB/transport patient_id, patients, doctor_id để bảo toàn lịch sử ECG.

### 3.7. Cảnh báo tự động, idempotency và xử lý

Cảnh báo do pipeline ECG tạo từ tín hiệu và quy tắc/SQI/model. Retry cùng event ID và fingerprint trả receipt gốc; cùng ID khác nội dung trả 409. Gói giữ người đeo, thiết bị, phiên và thời gian nguồn. Cloud chỉ xác nhận sau lưu bền. Notification có intent/stage riêng, kiểm scope và trạng thái trước gửi; demo dùng sink.

Người vận hành mở đoạn sóng rồi ACK hoặc Resolve có lý do. Backend khóa alert và lưu actor/time/audit cùng transaction; ACK không xóa lịch sử. Quyền admin không bỏ qua grant. Không có luồng triệu chứng/SOS, chatbot hoặc cổng người đeo trong phạm vi sản phẩm hiện tại; dữ liệu lịch sử vẫn được bảo toàn.

## 4. Phương pháp thực nghiệm

### 4.1. Protocol classifier

1. Kiểm nguồn/hash; xác định lead, symbol mapping và chính sách paced/unmapped trước train.
2. Khóa manifest train/validation/test theo nhóm người bệnh, gồm 201/202 cùng nhóm; lưu seed và support từng lớp.
3. Dùng train để fit/weight/calibrate; validation để chọn checkpoint/tham số. Không chọn lại seed hoặc split vì test thấp.
4. Chạy FP32, INT8 và heuristic trên cùng held-out samples; lưu prediction và thông tin record/sample để đối soát.
5. Báo confusion matrix, support, precision/recall/F1 theo lớp, accuracy, macro và weighted-F1; khai báo mẫu số macro và lớp không đủ support.

Phân loại beat căn theo annotation đánh giá classifier dưới định vị đỉnh tham chiếu. Pipeline tự phát hiện R-peak có thêm lỗi missed/extra/misaligned peaks; không được lấy số classifier để thay toàn bộ pipeline. Nếu so sánh detected peaks, phải khóa tolerance matching và giữ mẫu số missed/extra, không chỉ chấm các đỉnh trùng thành công.

Với lớp `c`, precision là `TP_c/(TP_c+FP_c)`, recall là `TP_c/(TP_c+FN_c)` và F1 là `2TP_c/(2TP_c+FP_c+FN_c)`. Support là số nhãn thật của lớp. Macro-F1 lấy trung bình đều các lớp được công bố; weighted-F1 lấy trọng số support. Run hiện tại có support cả năm lớp nên macro dùng đủ N/S/V/F/Q, kể cả lớp F1 bằng 0. Accuracy là tổng phần tử đường chéo confusion matrix chia tổng beat. Khi một lớp không có support thì không suy ra recall của lớp đó; chính sách null/zero phải ghi cùng output.

Phương pháp và ngân sách được cố định trước đọc test. Kết quả test thấp là kết quả nghiên cứu, không là lý do chọn lại split. Một nghiên cứu model mới cần protocol/run ID mới và tập đánh giá độc lập phù hợp; kết quả trên tập đã xem không được gọi là bằng chứng xác nhận độc lập.

### 4.2. Protocol hệ thống

| Biến | Cách kiểm soát/ghi nhận |
|---|---|
| Input | Cùng waveform/hash, nguồn/record/start/seed và tốc độ replay |
| Model | Artifact/hash/preprocessing/class mapping và actual backend |
| Vị trí | Edge hoặc Cloud-only, cùng logic được so sánh |
| SQI | Bật/tắt trên cặp tín hiệu sạch/nhiễu/lead-off cố định |
| Mạng | Đường HTTP thật; RTT/loss mô phỏng ghi rõ phương pháp và khoảng thực tế |
| Tải | 1,3,10 simulator khi máy đáp ứng; không suy rộng từ một cấu hình |
| Lặp | Warm-up và tối thiểu 5 lần lặp mỗi cấu hình được chọn |
| Tài nguyên | CPU/RAM theo process tách host; thư viện/threads/OS/CPU ghi trong manifest |

Tách thời gian thu cửa sổ, preprocessing, inference, decision, uplink/ingest, persist và hiển thị. Dùng monotonic clock trong process; khi khác process/host cần nêu đồng bộ và sai số clock. p99 chỉ có ý nghĩa với số quan sát công bố; không lấy một lần chạy làm phân phối.

Byte uplink tính từ payload serialized thực, gồm retry, metric, preview và snapshot theo biên đo đã nêu. Nếu chỉ đo HTTP JSON body thì không gọi đó là toàn bộ byte mạng/TLS. Kết quả dựa sleep hoặc hằng số byte chỉ là mô phỏng.

Batch `task9-final-v1` đã chạy 17 cấu hình, mỗi cấu hình 5 lần cho Edge và 5 lần cho Cloud-only, tổng 170 trial. Bảng dưới ghi thiết kế đã thực thi; kết quả còn qua audit/review riêng, không suy ra kết luận từ trạng thái hoàn tất.

| Nhóm cấu hình | Số cấu hình | Cửa sổ measured / warmup mỗi thiết bị và trial | Protocol |
|---|---:|---|---|
| SQI bật/tắt: clean, noise, lead-off, tachycardia | 8 | 5 / 1 | Replay tăng tốc, chỉ đo compute/HTTP; không giả thời gian thu tín hiệu thật |
| Baseline, RTT mô phỏng 45 ms, 3 thiết bị, 10 thiết bị, preview bật | 5 | 3 / 1 | Thu mỗi cửa sổ đủ 3 giây, trên cùng máy |
| Held-out MIT-BIH record 101 | 1 | 5 / 1 | Replay tăng tốc; nhãn beat không phải episode chẩn đoán |
| Outage HTTP 30 giây và 120 giây | 2 | 12 / 1 và 43 / 1 | Thu thời gian thật, broker và Edge tiếp tục chạy |
| Snapshot kèm HTTP retry | 1 | 8 / 5 | Thu thời gian thật; chặn HTTP từ giây 23 đến 27 |

Cả hai vị trí dùng cùng artifact INT8 đã đánh giá; so sánh FP32/INT8 tái sử dụng run classifier đã khóa, không huấn luyện lại sau khi xem benchmark. Chỉ số CPU/RSS phản ánh khoảng lấy mẫu thực tế sau readiness, có warmup/drain trong khoảng này; phần lớn startup và Cloud shutdown nằm ngoài phép lấy mẫu. Không gọi đó là CPU/RAM toàn vòng đời hoặc công suất vật lý. Source-to-decision của protocol realtime gồm thời gian thu cửa sổ; protocol replay không có số đo acquisition realtime. Chưa đo browser paint trong matrix.

### 4.3. Kiểm độ bền và tính đúng

Đối soát số event phát, broker giữ, Edge lưu bền, Cloud commit, trùng và mất; giữ original sampled_at/received_at. Ca timeout sau Cloud commit phải retry cùng ID và nhận cùng kết quả. Crash/restart cần process hoặc store thật, không chỉ đổi một biến online. Hết dung lượng phải tạo lỗi quan sát được và giữ entry chưa ACK, thay vì âm thầm bỏ.

Kiểm quyền trực tiếp HTTP và stream; cạnh tranh booking/assignment/escalation dùng PostgreSQL thật. SQLite unit test không chứng minh row-lock/constraint của PostgreSQL. Backup/restore phải khôi phục metadata cùng file ECG/artifact tương ứng trên bản sao, không thử phá DB đang dùng.

## 5. Kết quả hiện có và phần chưa có

| Hạng mục | Kết quả được phép ghi | Giới hạn |
|---|---|---|
| Backend nền ở phiên bản nghiên cứu trước | Lịch sử review/test không đại diện source sau loại nghiệp vụ phòng khám | Bằng chứng source hiện tại: IMPLEMENTATION_STATUS.md |
| Race và durability ingest | Có test PostgreSQL chờ lifecycle lock; fault directory fsync rollback; migration adoption từ chối FK phá lịch sử | Môi trường local, chưa phải thử power-cut thiết bị vật lý |
| MIT-BIH cache | Đủ 48 record, checksum WFDB cả hai kênh; manifest 47 nhóm | Classifier loại 4 record paced, còn 44 record/43 nhóm |
| Edge/offline mới | Qua review; ca broker restart, worker SIGKILL, disk failure và mất HTTP được kiểm riêng; pending không chặn gói mới, gửi bù giữ marker và thời điểm | Redis AOF cô lập; chưa chứng minh cấu hình broker triển khai bất kỳ hoặc vận hành dài hạn |
| Classifier FP32/INT8 | Train và đánh giá held-out thật; kết quả dưới đây | Recall S/F/Q bằng 0; chỉ là baseline nghiên cứu |
| SQI/network benchmark | Matrix PostgreSQL 17 cấu hình/170 trial và audit/review độc lập đạt; 2560 hash, 5160 HTTP, 20 snapshot đối soát | Cùng máy WSL2, synthetic ngắn và byte body; không phải WAN/wearable/hiệu quả lâm sàng |
| ECG triage/notification | Giữ kiểm scope, ACK và fanout/escalation; số Task6 cũ là lịch sử trước thu gọn | Provider thật chưa nghiệm thu |
| Module khám/đơn thuốc cũ, ngoài phạm vi chính | Backend Task7 qua review; API journey, PG race, PDF Unicode/phân trang và provenance được kiểm | Chưa nghiệm thu tải/mở bằng browser; SQI Edge1 mơ hồ ghi thiếu dữ liệu |
| Registry/OTA/Nguồn ECG | Backend Task8 qua review; OTA HTTP thật, staged rollback, jobs riêng tư, nguồn/backend rõ | Chưa nghiệm thu UI; model nghiên cứu chưa đủ phát hiện năm lớp, một process app |
| Giao diện giám sát ECG–Edge | Đã điều chỉnh phạm vi; chưa nghiệm thu đầy đủ | Kiểm riêng trình duyệt và runtime, không suy từ test backend |

Các số test không phải thước đo accuracy hoặc hiệu quả điều trị. Khi cập nhật kết quả thực nghiệm, giữ raw results/run manifest và ghi cả trường hợp không cải thiện. Không điền số mục tiêu vào bảng kết quả.

### 5.1. Split và lần huấn luyện đã khóa

Run [mitbih-seed42-cnn12-atomic](../data/research/mitbih-seed42-cnn12-atomic/REPORT.md) dùng StratifiedGroupKFold 7 fold, seed 42: fold 0 test, fold 1 validation, các fold còn lại train. Manifest được khóa trước fit, SHA-256 `7c92c2d67712b878efd8440aa52aec8d0f16ebe54c597712ec1bee5e725a6882`; record 201/202 luôn cùng nhóm. Không tìm lại seed hoặc chỉnh split theo kết quả test.

| Tập | Nhóm người / record | Số beat | N / S / V / F / Q |
|---|---:|---:|---|
| Train | 32 / 32 | 60216 | 54179 / 1995 / 3693 / 340 / 9 |
| Validation | 6 / 6 | 12312 | 10757 / 107 / 1133 / 313 / 2 |
| Test | 5 / 6 | 10801 | 9675 / 181 / 939 / 4 / 2 |

Pipeline dùng các cửa sổ không chồng lấn 1080 mẫu ở 360 Hz, cùng lọc và trích beat 187 mẫu với runtime; vị trí R lấy từ annotation tham chiếu. Từ 100733 annotation đã map, còn 83329 beat sau loại 17254 beat cắt qua biên và 150 beat ở phần đuôi thiếu cửa sổ. Channel 0 là V5 ở record 114 và MLII ở các record còn lại. Lọc `filtfilt` cần toàn cửa sổ 3 giây; beat chứa 124 mẫu sau R, khoảng 344,44 ms. Không lấy thời gian inference thay cho thời gian đợi tín hiệu này.

Ngân sách 12 epoch CPU; checkpoint epoch 5 chọn theo validation macro-F1 = 0,350883. Run cuối mất 74,926493 giây. Rerun chỉ sửa thao tác xuất split-lock thành atomic, giữ nguyên split/cấu hình; loss của 12 epoch và hash cả hai model trùng hoàn toàn run trước. Hash source/config, các artifact và raw prediction ở [run manifest](../data/research/mitbih-seed42-cnn12-atomic/run_manifest.json); không đăng ký hoặc kích hoạt model vào ứng dụng.

### 5.2. Kết quả classifier và phát hiện âm tính

| Backend | Accuracy | Macro-F1, đủ 5 lớp | Weighted-F1 | Kích thước ONNX, byte |
|---|---:|---:|---:|---:|
| CNN FP32 | 0,957597 | 0,363949 | 0,950457 | 39084 |
| CNN INT8 | 0,957782 | 0,363821 | 0,950447 | 19543 |
| Heuristic | 0,894547 | 0,256465 | 0,890412 | Không có artifact ONNX |

**Accuracy xấp xỉ 95,8% không chứng minh nhận diện tốt năm lớp. Cả CNN FP32 và INT8 đều bỏ sót toàn bộ S, F và Q trên test: recall lần lượt 0/181, 0/4 và 0/2. Baseline này chưa đạt yêu cầu nhận diện lâm sàng năm lớp.** FP32 recall N = 0,996486 và V = 0,747604. Heuristic có recall S = 0,342541, dù macro-F1 tổng thể thấp hơn CNN. Không thể kết luận CNN tốt hơn heuristic ở mọi loại nhịp.

![Recall và F1 trên cùng tập test, kèm support từng lớp](figures/mitbih_heldout_class_metrics.svg)

Hình đọc trực tiếp [evaluation.json](../data/research/mitbih-seed42-cnn12-atomic/evaluation.json); [JSON kèm hình](figures/mitbih_heldout_class_metrics.json) giữ source hash, metrics và confusion matrix. Confusion matrix có thứ tự hàng nhãn thật/cột dự đoán N/S/V/F/Q. Nhãn có support nhưng không dự đoán đúng nhận metric 0; không xóa các lớp này khỏi macro-F1. Chỉ 5 nhóm test và support F=4, Q=2 không đủ khẳng định khả năng tổng quát hoặc fairness.

INT8 dùng static QDQ thật, có 8 tensor weight INT8; calibration chỉ lấy train. Agreement với FP32 = 99,9352%; macro-F1 không cải thiện. Kích thước ONNX giảm khoảng 50%, chưa bao gồm bộ nhớ runtime hoặc toàn bộ ứng dụng.

### 5.3. Thời gian inference CPU

| Backend / batch | p50, ms | p95, ms | p99, ms |
|---|---:|---:|---:|
| FP32 / 1 | 0,024825 | 0,030818 | 0,038582 |
| INT8 / 1 | 0,015611 | 0,017446 | 0,025716 |
| FP32 / 4 | 0,062968 | 0,071346 | 0,079501 |
| INT8 / 4 | 0,031696 | 0,035491 | 0,045493 |

Đo trên Intel i5-13500H, WSL2, ONNX Runtime CPUExecutionProvider, 2 thread; mỗi tổ hợp có 20 warm-up và 500 lần gọi thuộc 5 lần lặp. Percentile tính trên raw calls; batch 4 là thời gian cả batch. Chỉ đo `session.run` với input cấp sẵn, không gồm thu tín hiệu, lọc, R-peak, SQI, quyết định, lưu trữ, mạng hoặc trình duyệt. Kết quả chỉ cho thấy INT8 inference nhanh hơn FP32 trong run/hardware này; chưa trả lời RQ1 hoặc chứng minh lợi ích end-to-end.

#### 5.3.1. Đối chứng RAM bổ sung cho RQ3

[Phụ lục precision RAM](../data/research/task9-precision-ram-20261224/REPORT.md) là phép đo tài nguyên post-hoc, tách khỏi run classifier và 17 cấu hình mạng bất biến. Protocol được ghi trước khi chạy: cùng hai artifact Task5, bốn beat đầu của record101 thuộc test đã khóa, batch1/batch4, năm process mới mỗi precision/batch, 20 warmup và 500 inference có kiểm output hữu hạn mỗi process. Không chọn model/ngưỡng/split lại; probe bốn beat không phải đánh giá accuracy mới. Đủ 20/20 process hoàn tất, không thay thế trial lỗi.

| Batch | N process mỗi precision | VmHWM trung bình FP32, KiB | VmHWM trung bình INT8, KiB | INT8 − FP32 |
|---|---:|---:|---:|---:|
| 1, phép đo chính | 5 | 64705,6 | 65430,4 | +724,8 KiB; +1,120% |
| 4, phép đo phụ | 5 | 65015,2 | 65536,8 | +521,6 KiB; +0,802% |

![Đỉnh RSS process theo từng trial, không phải dung lượng weight](../data/research/task9-precision-ram-20261224/precision-ram.svg)

KiB = 1024 byte; VmHWM lấy từ `/proc/self/status` sau 500 lần gọi, gồm interpreter, import thư viện, input nhỏ, session và allocator đến mốc đó. Baseline sau import/load input, các mốc sau load session/warmup/inference và từng giá trị thô nằm trong [CSV](../data/research/task9-precision-ram-20261224/observations.csv). Stage RSS có thể bỏ lỡ peak ngắn; VmHWM là high-water mark của image hiện tại, không cô lập riêng allocation của model. `ru_maxrss` quan sát giữ nguyên 96712 KiB ngay từ baseline, cao hơn VmHWM hiện tại, nên giữ để chẩn đoán nhưng không dùng kết luận precision. Không suy ra RAM vật lý, PSS/USS, pin hoặc năng lượng wearable.

Kết quả này **không cho thấy INT8 giảm RAM process**: peak quan sát còn cao hơn khoảng 0,8–1,1% trong probe ngắn. Artifact nhỏ gần 50% và inference-only nhanh hơn không đồng nghĩa RAM giảm. Năm process/cell trên một WSL2, cache/layout/mapping thư viện và workload nhỏ chưa đủ khẳng định chênh lệch phổ quát. Phụ lục đã qua addendum review độc lập cùng gate Task9.

### 5.4. Benchmark Edge/Cloud đã chạy

Batch [task9-final-v1](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/REPORT.md) đã hoàn tất 170/170 trial, không trial lỗi hoặc bỏ chạy. Audit tái lập kiểm 2560 hash artifact, 1880 cửa sổ nguồn (1560 measured), 5160 cặp HTTP attempt/receive và 20 snapshot đúng checksum lát cắt gốc. Tổng 2125 canonical commit gồm các stream metric/alert/raw/window; không lấy số này làm số packet. Kết quả đã qua review độc lập; các số dưới đây chưa thay nghiệm thu browser/toàn hệ thống.

| Cấu hình realtime | N cửa sổ measured mỗi mode | Body byte trung bình/trial Edge / Cloud | Giảm body byte | Pooled p95 packet-ready → decision Edge / Cloud, ms |
|---|---:|---:|---:|---:|
| 1 thiết bị, không preview | 15 | 2026,4 / 69001,0 | 97,063% | 8,938 / 152,085 |
| 1 thiết bị, RTT mô phỏng 45 ms | 15 | 2026,8 / 69001,0 | 97,063% | 10,374 / 144,540 |
| 3 thiết bị | 45 | 6084,0 / 207003,0 | 97,061% | 42,314 / 283,156 |
| 10 thiết bị | 150 | 20287,6 / 690010,0 | 97,060% | 92,089 / 410,063 |
| Preview bật | 15 | 26745,2 / 69001,0 | 61,239% | 13,277 / 119,977 |
| Snapshot kèm retry | 40 | 157793,6 / 380846,0 | 58,568% | 10,988 / 6225,476 |

Mỗi dòng có 5 trial độc lập/mode; N là tổng cửa sổ trong năm trial. Byte measured gồm retry thuộc pha measured, không gồm warmup, HTTP header/TLS hoặc control GET. Pooled p95 được tính lại từ từng quan sát, không lấy trung bình năm p95. Per-trial variability và phân phối raw ở [analysis.json](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/analysis.json); [CSV aggregate](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/aggregate.csv) và [CSV trial](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/trials.csv) giữ mẫu số riêng.

![Byte và p95 theo từng trial, cùng máy WSL2](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/rq1-traffic-latency.svg)

Packet-ready bỏ phần chờ thu mẫu. Khi cộng acquisition đủ 3 giây, baseline source-to-decision p95 là Edge 3010,499 ms/Cloud 3153,178 ms; 10 thiết bị là 3108,412/3424,985 ms. Chưa có browser paint trong phép đo này. Cloud p95 ở RTT mô phỏng 45 ms thấp hơn baseline 0 ms trong batch nhỏ; không kết luận tác động RTT tăng đơn điệu hoặc tách được quan hệ nhân quả khỏi scheduling/polling trên cùng máy. Bật preview và snapshot làm lợi ích byte giảm rõ; không suy rộng 97% cho mọi chế độ truyền waveform.

### 5.5. Mất uplink và khôi phục

| Blockade HTTP | Mode | Quyết định cục bộ mỗi trial, all / measured | POST thành công đầu sau restore, giây | POST thành công cuối sau restore, giây |
|---|---|---|---|---|
| 30 giây | Edge | 10 / 9 | 0,063–0,195 | 15,234–15,413 |
| 30 giây | Cloud-only | 0 / 0 | 0,124–0,165 | 15,268–15,617 |
| 120 giây | Edge | 40 / 39 | 0,092–0,168 | 63,462–63,629 |
| 120 giây | Cloud-only | 0 / 0 | 0,065–0,179 | 63,374–63,626 |

Khoảng trên dùng đủ 5 trial/mode. Mốc HTTP là lúc middleware hoàn tất ghi quan sát; request-entry có cột riêng trong [outages.csv](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/outages.csv). Trường gốc `arrival_after_restore_seconds` là POST thành công **cuối**, không phải lần nhận đầu. Queue-zero sau khi đã sinh hết nguồn và ghi nhận POST cuối nằm khoảng 15,241–15,626 giây cho outage 30 giây, 63,381–63,644 giây cho outage 120 giây. Retry/backoff giữ nguyên; phục hồi không tức thời.

![Quyết định cục bộ và độ trễ khôi phục](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/rq1-outage-recovery.svg)

Không mất/trùng/quarantine/poison trong các trial hữu hạn đã đối soát; ID, thời điểm nguồn và marker đồng bộ offline được giữ. Đây không phải bảo đảm không mất dữ liệu với mọi lỗi hoặc tải vô hạn. Quyết định cục bộ là quan sát xử lý, khác số alert đã phát và thời điểm Cloud/bác sĩ nhận. All có một cửa sổ warmup; measured không tính cửa sổ đó. Snapshot gồm hai đoạn 20 giây/trial, mỗi đoạn 7200 mẫu; có HTTP503/retry thật và checksum bằng lát cắt float32 gốc. Ca broker/disk/worker crash thuộc bộ bằng chứng Task4, không được gộp thành cùng ca mất Cloud.

### 5.6. SQI và giới hạn chấm episode

Bốn cặp clean/noise/lead-off/tachycardia bật/tắt gate có cùng input/model/source hash và 200 so sánh SQI/status measured theo sequence khớp hoàn toàn. Tắt gate không ghi đè SQI thành 1. Mỗi scenario/mode/gate chỉ quan sát 75 giây qua năm trial.

| Tín hiệu | Gate | Unmatched clinical Edge / Cloud | Technical POOR_SIGNAL Edge / Cloud |
|---|---|---:|---:|
| Noise | Bật | 0 / 0 | 10 / 25 |
| Noise | Tắt | 10 / 10 | 0 / 0 |
| Lead-off | Bật | 0 / 0 | 10 / 25 |
| Lead-off | Tắt | 5 / 20 | 0 / 0 |

![SQI trên tín hiệu synthetic, technical tách clinical](../data/research/benchmark_analysis/task9-final-v1-audit-20261224/rq2-sqi.svg)

Clean không phát alert trong các đoạn đã chọn. Tachycardia ghép được 5/5 episode ở cả hai gate và mode, nhưng support chỉ năm episode synthetic; không gọi đó là sensitivity lâm sàng đã xác nhận. Ghép episode giữ quy tắc khóa trước: cùng class/device, thứ tự thời gian, một-một, dung sai ±3 giây. Alert lặp trong cùng episode thật vẫn bị tính unmatched. Cooldown/emission Edge khác nhịp tạo alert Cloud, nên tachycardia có Edge 5 và Cloud 20 unmatched mặc dù đều ghép đủ episode. Rate unmatched/hour là ngoại suy từ 75 giây theo protocol, không phải xác suất báo giả lâm sàng; không cộng unmatched kỹ thuật vào unmatched clinical. MIT-BIH record101 có annotation beat, không có nhãn event episode để suy ra event sensitivity.

## 6. Thảo luận và giới hạn

MIT-BIH không đại diện toàn bộ quần thể hoặc điều kiện wearable thực tế. Số người bệnh ít, lệch lớp và Q/F ít nhóm hỗ trợ khiến metric từng lớp có độ bất định lớn. Split độc lập người bệnh giảm một dạng leakage nhưng không tự giải quyết domain shift, artefact, lựa chọn lead hoặc thiên lệch dữ liệu.

Phép đo WSL2 chịu lịch CPU, filesystem và các process cùng máy. Local loopback không chứng minh mạng WAN thật; gây trễ nhân tạo phải gắn nhãn mô phỏng. Artifact ONNX chạy được không đồng nghĩa chẩn đoán được. Model thiếu/hỏng phải báo degraded/heuristic rõ ràng, không đổi tên fallback thành model đã đánh giá.

Đồ án không tự ký đơn hoặc quyết định điều trị từ model. Các hành động lâm sàng thuộc bác sĩ có quyền, giữ actor/thời điểm/lý do. Provider chưa cấu hình hoặc sink demo không được ghi đã gửi thành công cho người nhận thật.

## 7. Kết luận dự kiến trình bày sau nghiệm thu

Phần này sẽ tổng hợp câu trả lời RQ1–RQ3 từ kết quả thực, các invariant được chứng minh và giới hạn còn mở. Chưa kết luận Edge nhanh hơn, INT8 tốt hơn hoặc hệ thống giảm biến cố lâm sàng khi chưa có dữ liệu phù hợp.

## Tài liệu tham khảo

1. Moody GB, Mark RG. The impact of the MIT-BIH Arrhythmia Database. IEEE Engineering in Medicine and Biology Magazine. 2001;20(3):45–50. DOI: https://doi.org/10.1109/51.932724.
2. PhysioNet. MIT-BIH Arrhythmia Database, version 1.0.0. https://physionet.org/content/mitdb/1.0.0/. License/provenance cache ở SOURCE.md; không sao chép dữ liệu vào báo cáo ngoài điều kiện attribution.
3. Pan J, Tompkins WJ. A Real-Time QRS Detection Algorithm. IEEE Transactions on Biomedical Engineering. 1985;BME-32(3):230–236. DOI: https://doi.org/10.1109/TBME.1985.325532.
4. PhysioNet. MIT-BIH Arrhythmia Database Introduction. https://physionet.org/physiobank/database/html/mitdbdir/intro.htm. Nguồn xác nhận record 201/202 cùng người.
5. Goldberger AL et al. PhysioBank, PhysioToolkit, and PhysioNet: Components of a New Research Resource for Complex Physiologic Signals. Circulation. 2000;101:e215–e220. DOI: https://doi.org/10.1161/01.CIR.101.23.e215.
6. ONNX Runtime. Quantize ONNX models. https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html. Dùng để đối chiếu quy trình lượng tử hóa; cấu hình thực tế phải ghi trong run manifest.

## Phụ lục bằng chứng

- Phạm vi/acceptance: [MASTER_PLAN.md](../MASTER_PLAN.md).
- Trạng thái sản phẩm: [IMPLEMENTATION_STATUS.md](../IMPLEMENTATION_STATUS.md).
- Hướng dẫn hiện tại: [README.md](../README.md).
- Schema đã đóng băng: [DATA_DICTIONARY.md](DATA_DICTIONARY.md).
- Demo/phản biện đang chuẩn bị: [DEFENSE.md](DEFENSE.md).
- Dữ liệu: [SOURCE.md](../data/mitbih/SOURCE.md), `data/mitbih/dataset_manifest.json`.
- Ledger và test/review task: `.superpowers/sdd/MASTER_PLAN/`; đây là hồ sơ kỹ thuật, chưa phải bảng nghiệm thu toàn hệ thống.
- Model/benchmark/browser/restore evidence: bổ sung đường dẫn run thật khi hoàn tất, không tạo placeholder result có vẻ đã chạy.
