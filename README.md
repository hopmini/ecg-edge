# ECG Edge Alert

**Nghiên cứu giải pháp cho hệ thống cảnh báo bất thường qua tín hiệu điện tâm đồ sử dụng thiết bị đeo và mạng điện toán biên.**

Simulator thu/phát ECG → Edge kiểm chất lượng, phân tích và đệm offline → Cloud lưu tín hiệu, cảnh báo và lịch sử xử lý. Nguồn hiện tại: synthetic/MIT-BIH; chưa kiểm chứng thu ECG bằng wearable vật lý. Đây là phần mềm nghiên cứu, không dùng để chẩn đoán hoặc xử trí cấp cứu.

## Đọc và chạy

**Ubuntu 24.04 / WSL2 Ubuntu 24.04:** tải source rồi chạy:

```bash
git clone https://github.com/hopmini/ecg-edge.git
cd ecg-edge
bash run.sh
```

Chưa có Git thì tải **Code → Download ZIP**, giải nén, mở terminal trong thư mục rồi chạy `bash run.sh`. Script tự cài gói hệ thống còn thiếu (hỏi mật khẩu sudo nếu cần), tạo venv, cài thư viện Python, tạo PostgreSQL riêng và khởi động demo. Phần đã cài được bỏ qua. Mở URL script in ra, đăng nhập `admin` / `admin123` chỉ để thử local. Dừng bằng `bash run.sh stop`; chạy lại cùng lệnh để tiếp tục. Không cần mua ECG, cài Node.js hoặc tải dataset để chạy demo tổng hợp.

DB, ECG và khóa nằm trong `.local-runtime/`, không đưa lên Git. Không xóa thư mục này nếu cần giữ dữ liệu. Có sẵn CNN INT8 khoảng 20 KB trong `models/`, chạy ONNX Runtime trên CPU; không cần dataset, Torch hoặc API key. Thiếu/hỏng model sẽ ghi rõ heuristic fallback. Model chỉ phục vụ nghiên cứu, recall S/F/Q bằng 0 trên đánh giá cũ; xem [model card](models/README.md). Windows thuần cần cài WSL2 Ubuntu 24.04 trước; macOS chưa hỗ trợ bộ chạy này.

Tùy chọn **Phân tích bằng Groq** giải thích chỉ số và kết quả ECG qua API thật, trong mẫu/file đã phân tích và chi tiết cảnh báo. Cần `GROQ_API_KEY` tại backend; không gửi thông tin định danh hoặc sóng thô, không tạo/đổi cảnh báo bằng LLM. Xem [tích hợp Groq và demo](docs/AI_DETECTION.md#groq-api-tùy-chọn).

| Cần biết | Tài liệu |
|---|---|
| ECG là gì, thiết bị/chi phí, phạm vi, UI, công việc cần làm | [Đặc tả sản phẩm](docs/PRODUCT_SPEC.md) |
| Cài trên máy mới, tài khoản, backup, chuẩn bị Git | [Cài đặt Linux / WSL2](docs/INSTALL.md) |
| Dữ liệu mẫu và cách test từng luồng | [Hướng dẫn kiểm thử ECG](docs/ECG_TEST_GUIDE.md) |
| Tài khoản, lời trình bày và kịch bản demo 10–15 phút | [Kịch bản demo](docs/DEMO_SCRIPT.md) |
| Kết quả đã kiểm và giới hạn còn lại | [Tình trạng bàn giao](IMPLEMENTATION_STATUS.md) |
| Tái lập nghiên cứu/model/benchmark | [Nghiên cứu](docs/RESEARCH.md) |
| Schema cuối gồm 16 bảng | [Từ điển dữ liệu](docs/DATA_DICTIONARY.md) |

`run.sh` ưu tiên cổng 8088, tự chọn cổng trống nếu bị chiếm và giữ cấu hình cho lần sau. `/guide` có 6 CSV mẫu. Bộ chạy thủ công `scripts/start_all.sh` vẫn dùng `.env` và DB do người vận hành chuẩn bị, xem INSTALL; hai cách dùng runtime riêng.

## Phạm vi hiện tại

- `/dashboard`: một cổng điều khiển với 5 mục: Giám sát ECG, Cảnh báo ECG, Nguồn ECG & phân tích, Người đeo/thiết bị/Edge, Thực nghiệm.
- Dùng tài khoản `admin` demo; seed cấp quyền monitor rõ ràng trên ba hồ sơ tổng hợp. Admin không tự có quyền trên mọi dữ liệu.
- `/`: giới thiệu; `/guide`: file mẫu; `/architecture`: kiến trúc; `/research`: kết quả và giới hạn; `/docs`: OpenAPI.
- `/admin` và `/monitor` chuyển về `/dashboard`. Đã xóa cổng người đeo, đăng ký công khai, chatbot tự do, triệu chứng/SOS, danh bạ khẩn cấp và nghiệp vụ phòng khám. Groq chỉ giải thích kết quả ECG theo yêu cầu.
- Dữ liệu, schema/migration cũ giữ để nâng cấp an toàn. Tên `patient_id`, `doctor_id` còn trong DB/transport để giữ provenance và gói đang đệm.

Phạm vi và phần cần làm: [PRODUCT_SPEC](docs/PRODUCT_SPEC.md). Demo từng bước: [DEMO_SCRIPT](docs/DEMO_SCRIPT.md). Ma trận kiểm thử: [ECG_TEST_GUIDE](docs/ECG_TEST_GUIDE.md).

Migration `0008_monitoring_scope` xóa bốn bảng phòng khám. Nếu còn dữ liệu sẽ dừng: sao lưu, kiểm bản phục hồi trước khi tự chọn `manage.py migrate --remove-clinic-data`. Không chạy cờ này trên DB chưa được duyệt. Migration cũ giữ để nâng cấp đúng lịch sử.

## Mẫu và kiểm thử

`static/samples/` chứa 6 ECG tổng hợp, 360 Hz, 12 giây, CSV một cột mV và manifest SHA-256. Không chứa dữ liệu người thật. Không cần mua cảm biến để test phần mềm.

```bash
.venv/bin/python scripts/generate_samples.py --check
env ENVIRONMENT=test SQLALCHEMY_DATABASE_URI=sqlite:// \
  .venv/bin/pytest -q
```

Cài dependency kiểm thử/nghiên cứu trước khi chạy toàn suite: xem INSTALL. Test PostgreSQL cần DB `ecg_test_*` riêng, không dùng DB ứng dụng. Dataset, artifact huấn luyện đầy đủ và benchmark raw trong `data/` không đưa Git; bản model suy luận đã xác minh có trong `models/`. Muốn tái lập nghiên cứu cần chuyển dữ liệu/manifest riêng. Heuristic phải hiển thị fallback, không coi là CNN.
