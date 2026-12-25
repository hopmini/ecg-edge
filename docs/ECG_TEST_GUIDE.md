# Dữ liệu mẫu và hướng dẫn kiểm thử ECG

## 1. Hiểu kết quả trước khi thử

ECG là điện thế tim được ghi theo thời gian; demo biểu diễn một kênh, 360 mẫu/giây, mV. Đỉnh R giúp tính khoảng RR, BPM là số nhịp/phút ước lượng. SQI là chỉ số chất lượng theo thuật toán hiện có, không phải phần trăm chắc chắn có bệnh.

Ba nhóm cần tách rõ:

| Nhóm | Ví dụ | Ý nghĩa |
|---|---|---|
| Tín hiệu/nhịp nghi bất thường | Nhịp nhanh/chậm so ngưỡng, nhãn V từ model | Cần xem đoạn ECG, nguồn và chất lượng; chưa phải chẩn đoán |
| Kỹ thuật | SQI kém, tuột điện cực mô phỏng, pin thấp, mất kết nối | Kiểm dữ liệu/thiết bị; tín hiệu phẳng không được kết luận ngừng tim |
| Người dùng bổ sung | Triệu chứng/SOS | Yêu cầu do người đeo gửi, không phải thuật toán phát hiện từ ECG |

Mặc định cấu hình BPM thấp 50/cao 120, có thể khác theo người đeo. Ngưỡng kỹ thuật này không áp dụng làm tiêu chuẩn lâm sàng chung. Nhãn N/S/V/F/Q là nhóm beat nghiên cứu; kết quả CNN hiện còn yếu ở nhóm hiếm. Model thiếu hoặc không hợp lệ có thể chạy heuristic, UI phải công bố backend/fallback.

## 2. Ba loại dữ liệu test

### A. CSV tổng hợp đi kèm source

`static/samples/`: sáu file12 giây,360 Hz,4.320 mẫu,header `mV`, số hữu hạn trong giới hạn API. Seed42 và SHA-256 nằm trong `manifest.json`; tái tạo bằng `scripts/generate_samples.py`, xác minh không ghi bằng `--check`.

| File | Thiết kế sóng | Kiểm được | Không được kết luận |
|---|---|---|---|
| normal.csv | Khoảng72 BPM | Tải file, SQI, R-peaks/BPM | Độ đặc hiệu lâm sàng |
| tachycardia.csv | Khoảng150BPM | Nhánh nhịp nhanh | Chẩn đoán nguyên nhân nhịp nhanh |
| bradycardia.csv | Khoảng42 BPM | Nhánh nhịp chậm | Chẩn đoán bệnh dẫn truyền |
| pvc_like.csv | Mỗi bốn nhịp có dạng rộng đảo pha | Hiển thị biến dạng, thử phân loại | Bắt buộc model phải trả V hoặc đo sensitivity |
| lead_off.csv | Biên độ rất thấp | SQI poor, không tính BPM tin cậy | Ngừng tim trên người thật |
| noise.csv | Nhiễu ngẫu nhiên mạnh | Độ nhạy SQI với nhiễu | Mọi cửa sổ luôn poor |

BPM trong manifest là tham số máy phát, chưa phải kết quả detector. Sáu file này không phải bộ dữ liệu đánh giá độ chính xác y khoa. Mẫu tổng hợp dùng công thức riêng, không sao chép ECG bệnh nhân.

### B. Simulator trực tiếp

Bộ chạy local phát ECG synthetic theo thiết bị/phiên thực sự. Chèn kịch bản bằng thanh demo trong `/dashboard` hoặc `POST /api/v1/demo/inject`. Đây là cách kiểm liên kết producer→Redis→Edge→Cloud→DB/WebSocket. Mỗi lệnh có generation/thời hạn, phải kiểm reported/applied.

### C. MIT-BIH hồi cứu

Chỉ dùng khi đã có dataset hợp lệ theo `RESEARCH.md`; không tự thay thành synthetic nếu thiếu file. MIT-BIH cung cấp dữ liệu ECG/annotation cho nghiên cứu hồi cứu, không chứng minh thiết bị wearable vật lý hoặc an toàn lâm sàng. Train/test phải tách theo bệnh nhân; không lấy beat của cùng người trộn hai tập để có số đẹp.

## 3. Chuẩn bị trước mỗi lượt nghiệm thu

1. Cài theo INSTALL, dùng DB/runtime test riêng, notification sink, không nối người thật hoặc gửi provider thật.
2. Đăng nhập admin và dùng cùng cổng điều khiển để kiểm giám sát và vận hành. Admin không tự có quyền đọc mọi ECG.
3. Ghi giờ bắt đầu, commit/source version nếu đã có Git, hệ điều hành/CPU, nguồn, model/hash/backend, ngưỡng BPM và ID người đeo/thiết bị/phiên.
4. Kiểm trạng thái worker và dữ liệu mới. Cảnh báo resolved từ seed không tính là cảnh báo mới.
5. Với mỗi ca, lưu kết quả thực tế và ảnh đã che thông tin riêng; lỗi ghi FAIL kèm bằng chứng, không đổi expected cho khớp.

## 4. Thử tải và phân tích CSV trên giao diện

1. Mở `/guide`, tải `normal.csv`.
2. Đăng nhập `admin/admin123` local, vào `/dashboard` → **Nguồn ECG & phân tích**.
3. Chọn file CSV. Nếu màn có cấu hình tần số/đơn vị, chọn360 Hz/mV. Không tải dữ liệu khác tần số rồi khai360 Hz.
4. Chạy phân tích, kiểm input source là uploaded, độ dài4.320 mẫu, SQI/BPM và backend/model. Normal thường gần72 BPM, có sai số detector.
5. Thử lần lượt nhanh/chậm/tuột điện cực. Không buộc pvc_like phải ra nhãn V nếu model chưa đạt.
6. Thử JSON số hoặc CSV sai header/cột, NaN/Infinity, file rỗng: phải bị từ chối, không âm thầm thay bằng preset.
7. Nếu dùng tác vụ phân tích bất đồng bộ, chờ trạng thái completed/failed thật; reload rồi kiểm lịch sử đúng chủ sở hữu.

API tạo tác vụ dành cho admin/monitor; lịch sử tác vụ riêng theo chủ sở hữu và scope hồ sơ/phiên. API tải file hiện dùng JSON body, **không phải multipart**: `/api/v1/ai/jobs`, gồm filename, csv hoặc samples (chọn một), sample_rate_hz360,unitmV,source uploaded. `patient_id`/`session_id` tùy chọn phải có quyền. API phân tích nhanh `/api/v1/ai/analyze` nhận samples hoặc preset (normal/pvc/tachycardia/lead_off), không nhận cả hai. Xem `/docs` để lấy contract hiện tại. Không đưa bearer token vào URL, screenshot hoặc shell history dùng chung.

Nhánh upload/AI Lab **không tự tạo cảnh báo live**; phải thử mục5 để kiểm pipeline.

## 5. Ma trận luồng trực tiếp

Mở **Giám sát → Phân luồng**, chọn đúng thiết bị synthetic đang có phiên active. Mỗi ca nên chạy30–60 giây; lệnh tối đa120 giây. Simulator poll control có thể tới5 giây và Edge cần tích đủ cửa sổ. Không dùng lệnh1 giây rồi chấm FAIL ngay.

| Mã | Thao tác | Đối chiếu bắt buộc |
|---|---|---|
| E01 | Chạy normal30 giây | Timestamp/sequence tiếp tục tăng, BPM/SQI mới, đúng phiên/thiết bị, không dùng số cũ như live |
| E02 | Chèn tachycardia30 giây | requested rồi applied; BPM vượt ngưỡng, cảnh báo mới nếu đủ điều kiện; xem ECG và thời gian gốc |
| E03 | Chèn bradycardia30 giây | BPM dưới ngưỡng khi đủ cửa sổ; đối chiếu BPM thực tế, không chỉ tin tên kịch bản |
| E04 | Chèn lead_off30 giây | SQI giảm/poor hoặc cảnh báo kỹ thuật; không hiện bình thường hoặc kết luận ngừng tim |
| E05 | Chèn noise, mức1.5,30 giây | Sóng nhiễu và SQI phản ánh dữ liệu; ghi ngưỡng thực tế, không buộc mọi cửa sổ cùng nhãn |
| E06 | Chèn battery10%,30 giây | Pin thấp theo contract; không biến cảnh báo kỹ thuật thành loạn nhịp |
| E07 | Chèn disconnect30–60 giây | Tuổi dữ liệu tăng, stale/offline theo timeout; không tiếp tục hiển thị số cũ là live |
| E08 | Chọn normal sau bất thường | Xác nhận đã áp dụng, dữ liệu hồi phục; lịch sử cảnh báo cũ còn nguyên |
| E09 | ACK rồi Resolve cảnh báo mới | Lưu actor/time/reason; reload vẫn đúng, tránh nhầm ACK là xóa cảnh báo |
| E10 | Xem đoạn ECG cảnh báo | File đúng source/session/sample time, đủ metadata và quyền; thiếu dữ liệu phải ghi pending/missing |
| E11 | Viewer/người đeo gọi thao tác giám sát | Backend từ chối403; không chỉ ẩn nút |
| E12 | Người đeo A truy cập ECG của B |403/404 theo contract; không lộ tên/file/metadata của B |
| E13 | Thu hồi rồi gắn thiết bị sang người khác | Gói đến muộn còn thuộc phiên/người gốc, không nhập vào người mới |
| E14 | Gửi cùng event ID/cùng payload rồi sửa payload | Retry không tạo bản ghi trùng; payload khác cùng ID trả xung đột |
| E15 | Dừng/bật lại đúng bộ chạy local | Không sinh worker trùng, giữ dữ liệu, thời hạn lệnh demo cũ không sống lại |

Nếu chỉ thấy requested mà không applied: kiểm simulator heartbeat, generation, session binding và TTL. Nếu applied mà không có alert: kiểm SQI, BPM thực tế, ngưỡng, model/backend, cooldown, ingest response và freshness trước khi sửa thuật toán. Không chèn alert giả vào DB để làm ca test đạt.

**Máy phát đã sửa:** giữ pha nhịp qua ranh giới gói1 giây; nhịp chậm1,45 giây không còn bị cắt rồi lặp lại từ đầu mỗi gói. Test ghép12gói kiểm BPM chậm/nhanh, độc lập nhãn model.

## 6. Mất mạng và đồng bộ

Nút mô phỏng uplink chỉ làm gián đoạn data plane do ứng dụng điều khiển; control plane có thể vẫn poll. Đây không tương đương cắt WAN thật. Trên instance cô lập:

1. Ghi outbox pending/bytes và timestamp trước mất uplink.
2. Bật mô phỏng uplink down tại node đúng quyền. Kiểm Edge còn xử lý local, queue tăng trong giới hạn và Cloud báo stale.
3. Bật uplink lại. Chờ drain, đối chiếu số event unique, sequence và thời gian gốc; không gán gói trễ sang phiên mới.
4. Lặp với restart process thuộc runtime đó; giữ SQLite/Redis để kiểm recovery.

Để claim mất mạng thật cần fault injection mạng riêng và log cả hai phía, không cắt dịch vụ hoặc mạng máy đang phục vụ người khác. Queue có giới hạn dung lượng/retention; ghi rõ dropped/pending thay vì hứa không mất dữ liệu vô hạn.

## 7. Kiểm phiên và schema không còn phòng khám

- Tạo người đeo; admin cấp monitor grant; tạo Edge và wearable trống; monitor gắn wearable là mở phiên, không tạo lịch.
- Gắn trùng phải409; viewer không được gắn; gửi appointment_id phải422.
- Thu hồi kết thúc phiên; gắn lại tạo phiên mới; dữ liệu cũ vẫn xem theo quyền.
- `/services`, `/doctor`, `/patient`, API appointments/medical-services/encounters/prescriptions phải404.
- Schema mới16 bảng, không có medical_services/appointments/clinical_encounters/prescriptions. DB cũ có dữ liệu phải dừng nâng trước xóa khi thiếu cờ explicit.

## 8. Lệnh kiểm tự động

Sau khi cài dependency dev/research theo INSTALL:

```bash
.venv/bin/python scripts/generate_samples.py --check
env ENVIRONMENT=test SQLALCHEMY_DATABASE_URI=sqlite:// \
  .venv/bin/pytest -q tests/test_monitoring.py tests/test_samples.py tests/test_manage.py tests/test_migrations.py
```

Full suite: bỏ danh sách test phía sau. Nhóm PostgreSQL opt-in cần `ECG_TEST_DATABASE_URI` trỏ DB riêng tên bắt đầu `ecg_test_`, mới/rỗng hoặc chỉ chứa dữ liệu test. Không dùng URI DB demo đang chạy và không đưa password lên log. Test concurrency sử dụng transaction/schema cô lập; SQLite không thay thế bằng chứng khóa thật trên PostgreSQL.

## 9. Phiếu nghiệm thu mẫu

| Trường | Ghi thực tế |
|---|---|
| Ca / giờ / phiên bản source | … |
| OS/CPU, mode, model/hash/backend | … |
| Source / file SHA-256 / người đeo-thiết bị-phiên | … |
| Ngưỡng / thời lượng / command generation | … |
| Kết quả mong đợi | … |
| Kết quả thực tế, event ID, timestamp, SQI/BPM | … |
| PASS / FAIL / BLOCKED và lý do | … |
| Ảnh/log đã loại thông tin riêng | … |

Hoàn tất một ca khi đối chiếu được bằng chứng và quyền, không phải khi màn hình trông có dữ liệu. Thiết bị vật lý, thử người thật, độ chính xác lâm sàng và triển khai Internet cần nghiệm thu riêng.

## 10. Kết quả thực tế của đợt sửa phạm vi

Đã chạy source hiện tại trên PostgreSQL16 UTF-8 và Redis AOF riêng, API/Edge/scanner/simulator riêng cổng8099. Không động DB/runtime ứng dụng gốc cổng8088.

- Tải `normal.csv` qua giao diện trả202; tác vụ chuyển completed; reload thành công.
- Trước nâng cấp quy tắc: nhịp nhanh BPM161/SQI1 có nhãn Q, chưa đạt TACHY. Sau nâng cấp đã chạy lại: lệnh applied, cảnh báo mới TACHY, BPM154,3/SQI1. Đây là hai lượt kiểm khác phiên bản quy tắc; không sửa kết quả cũ.
- Nhịp chậm: BRADY, BPM41,4/SQI1. Tuột điện cực: POOR_SIGNAL, BPMnull/SQI0,05.
- Cả ba ca có đoạn ECG đọc được và lưu ACK/Resolve. Kết quả là engineering smoke trên synthetic, chưa kiểm độ chính xác lâm sàng.
- Sau restart có dữ liệu đến muộn giữ thời gian nguồn cũ. Khi kiểm, so event ID trước/sau và received/created time; lọc `since` theo sampled time có thể bỏ qua sự kiện vừa đồng bộ. Không sửa thời gian nguồn để làm dữ liệu trông mới.

Quy tắc hiện kiểm SQI trước; BPM ngoài ngưỡng chọn TACHY/BRADY làm nhãn chính, giữ nhóm morphology/HRV trong lý do và giữ mức nghiêm trọng cao nhất. Nếu BPM trong ngưỡng, dùng nhánh morphology/HRV hiện có. Vẫn chỉ một cảnh báo mỗi cửa sổ; classifier chưa được cải thiện hay kiểm chứng lâm sàng.

## 11. Kiểm bộ lọc và chi tiết cảnh báo

1. Mở `/monitor?tab=alerts`, chọn loại TACHY. Mỗi hàng phải đúng loại; đổi bộ lọc phải về trang đầu.
2. Nếu hơn 50 cảnh báo, thử Trang sau/Trang trước; tổng số phải khớp bộ lọc. CSV xuất cùng bộ lọc, tối đa 500 bản ghi mới nhất, chỉ trong quyền.
3. Dùng Tab và Enter mở nút loại cảnh báo. Đối chiếu lý do, SQI/BPM, thời gian tín hiệu và Cloud nhận; dữ liệu đồng bộ muộn phải giữ giờ gốc.
4. Nếu snapshot chưa có nhưng đoạn ECG sẵn sàng, bấm **Tải sóng**. Phải đọc đoạn thật từ API có quyền; lỗi phải hiện thông báo, không vẽ sóng thay thế.
5. Gõ ghi chú và giữ focus trong form khi có cảnh báo mới. Bản nháp phải còn; chỉ nút lưu mới ghi thay đổi.
6. Thử màn 375 px: checkbox đúng cỡ, bộ lọc và panel vừa màn; bảng được cuộn ngang trong khung riêng.

Kiểm tự động cho nâng cấp: `tests/test_alert_upgrades.py`. Browser và live smoke lưu tạm tại `/tmp/ecg-clean-preview/upgrade-*-results.json`; không phải bộ dữ liệu nghiên cứu.


## 12. Kiểm hồi quy giao diện hiện có

`tests/check_ui_flows.cjs` là kiểm trình duyệt có thể chạy lại, cần Node.js, Playwright và Chromium trong môi trường kiểm thử; không phải dependency của ứng dụng Python. Trỏ `ECG_TEST_URL` tới demo local riêng (mặc định cổng 8099). Không dùng DB/runtime gốc cổng 8088.

```bash
ECG_TEST_PASSWORD='<mật khẩu monitor demo>' \
ECG_WEARER_PASSWORD='<mật khẩu wearer1 demo>' \
ECG_VIEWER_PASSWORD='<mật khẩu viewer demo>' \
ECG_BROWSER='/đường/dẫn/chromium' \
node tests/check_ui_flows.cjs
```

Mặc định không lưu ghi chú/hồ sơ hoặc gửi tác vụ. Đặt thêm `ECG_TEST_WRITES=1` chỉ trên demo riêng để kiểm lưu/xóa ghi chú, lưu lại hồ sơ wearer1 và tạo tác vụ ECG tổng hợp. Script chỉ chấp nhận host loopback; cần demo có cảnh báo mới và BRADY. Mật khẩu lấy từ biến môi trường, không ghi vào kết quả.

Các ca gồm phản hồi tab/bộ lọc đến chậm, bản nháp sau blur/đổi tab/cảnh báo, giữ canvas ECG khi cập nhật hàng đợi, lỗi tải file, file bỏ chọn, tác vụ completed mà không xóa dữ liệu đang nhập, bốn tab người đeo và viewer chỉ xem. Phần kiểm sự kiện giao diện chủ động gọi handler với fixture; đó không phải bằng chứng thiết bị hoặc phát hiện tự động. Ca upload/lưu gọi API thật của demo và đối chiếu kết quả.

Kiểm tay thêm: mở tổng quan người đeo, ngắt kết nối rồi chờ tối đa một giây để cập nhật nhãn nếu WebSocket đã đóng; nếu chỉ ngừng gửi gói, chờ quá 30 giây. Không được còn nhãn trực tiếp. Khôi phục kết nối và có gói mới hợp lệ mới được trở lại nhãn trực tiếp. Không gửi thêm thông báo/provider thật để thử.
