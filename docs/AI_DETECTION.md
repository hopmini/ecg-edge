# Phân tích ECG và tạo cảnh báo

## Hệ thống dựa trên gì?

1. Lọc ECG, tìm đỉnh R, tính BPM, SQI và HRV theo điều kiện dữ liệu.
2. Tách nhịp thành 187 mẫu ở 360 Hz, chuẩn hóa theo đúng preprocessing của model.
3. CNN INT8 chạy bằng ONNX Runtime trên CPU, trả nhóm hình thái N/S/V/F/Q và điểm softmax chưa hiệu chuẩn.
4. Bộ đánh giá kết hợp kết quả nhịp với ngưỡng BPM của người đeo (mặc định 50–120 BPM). SQI dưới 0,4 hoặc trạng thái poor ưu tiên cảnh báo kỹ thuật POOR_SIGNAL; không diễn giải thành bệnh tim. Luật HRV chỉ là nghi ngờ, không phải mô hình chẩn đoán rung nhĩ.
5. Với luồng thiết bị, Edge lưu bằng chứng, gửi cảnh báo và metric qua outbox bền vững; Cloud lưu và đẩy lên dashboard. Chế độ cloud_only chạy cùng model tại Cloud. Cooldown và quyền truy cập giữ theo luồng hiện có.

Trước thay đổi này, bộ chạy không kèm artifact ở đường dẫn mặc định nên thường dùng heuristic hình thái học. Nhãn nguồn `ai` trước đây chỉ dựa vào loại nhịp, có thể gắn nhầm heuristic. Cảnh báo mới chỉ mang nguồn `ai` khi nhịp hình thái thực sự được suy luận bằng ONNX Runtime; BPM/SQI/HRV và fallback mang nguồn `rule`. Lịch sử cũ không bị sửa/xóa.

## Demo

Trong thư mục source, chạy `bash run.sh`. Nếu bộ chạy này đang hoạt động từ phiên bản trước, dùng `bash run.sh stop` rồi `bash run.sh`. Không dùng DB production.

Đăng nhập admin, mở **Dữ liệu & phân tích**. Banner hiển thị backend Cloud thực tế, version và checksum. Bấm mẫu có sẵn:

| Mẫu sandbox | Kết quả quan sát với model đóng gói | Nguồn quyết định |
|---|---|---|
| Normal | Nhóm N, không có cảnh báo nghiên cứu | CNN; không xác nhận sức khỏe bình thường |
| PVC | Có nhịp V | CNN ONNX |
| Tachycardia | TACHY, khoảng 150 BPM | Luật BPM dù CNN vẫn phân loại nhịp |
| Lead off | POOR_SIGNAL, không có BPM hợp lệ | SQI; suy luận nhịp không chạy khi không có nhịp đầu vào |

Phân tích file/sandbox trả kết quả độc lập, **không tự tạo cảnh báo cho hồ sơ người đeo**. Muốn thử cảnh báo toàn luồng: mở **Giám sát ECG**, chọn người đeo đang có phiên synthetic và dùng **Kịch bản mô phỏng**. Đối chiếu nguồn AI/luật, backend/version trong chi tiết cảnh báo và đoạn ECG. Nút mô phỏng PVC không bảo đảm model nhận đúng mọi lần; cần xem kết quả thật.

Luồng trực tiếp báo bộ suy luận Edge theo từng gói preview, không lấy trạng thái Cloud để suy ra Edge đã chạy AI. Khi chưa nhận gói thì hiển thị đang chờ xác minh.

### Phát lại sóng từ file đã gửi

Trong **Dữ liệu & phân tích**, chọn CSV/JSON hợp lệ ở phần tải file, bấm **Gửi tác vụ phân tích**. Sau khi backend nhận job, vùng **Phát lại bản ghi ECG** xuất hiện ngay dưới nút gửi, phát đúng mẫu trong file ở tốc độ 1× (360 mẫu/giây), cửa sổ sóng 6 giây. Có **Tạm dừng**, **Phát lại từ đầu**, thanh tua và thời gian hiện tại/tổng. Sóng tự dừng khi hết file; không lặp hoặc sinh thêm nhịp giả.

Đây là phát lại bản ghi, không phải đo trực tiếp và không phải phần trăm tiến độ AI. Trạng thái job queued/running/completed/failed vẫn hiển thị riêng trong bảng. Khi job hoàn tất, **Xem** mở kết quả kèm phát lại sóng; **Xem sóng** mở toàn bộ bản ghi đã lưu, tải phân trang đến hết thay vì chỉ cửa sổ đầu. Dữ liệu lưu float32 có sai số làm tròn so với giá trị thập phân gốc.

Chuyển tab hoặc đóng hộp thoại sẽ dọn bộ phát; ẩn trình duyệt sẽ tạm dừng. Nếu OS bật giảm chuyển động, sóng không tự phát, vẫn có thể chủ động bấm **Phát sóng**. Bộ kiểm local (tạo một job từ dữ liệu tổng hợp, không gọi Groq):

```bash
ECG_TEST_URL=http://127.0.0.1:48107 ECG_TEST_PASSWORD=admin123 node tests/check_ecg_playback.cjs
```

Thay URL/mật khẩu theo demo riêng. Cần Playwright và Chromium đã cài; có thể đặt `ECG_BROWSER` tới executable Chromium trên máy.

## Giới hạn và tái lập

Model đóng gói là artifact cũ, không phải lần huấn luyện mới. Macro-F1 0,363821; recall V 0,746539; recall S/F/Q bằng 0 trên tập test cũ. Dữ liệu tổng hợp dùng kiểm luồng, không chứng minh hiệu quả trên người. Điểm model không phải xác suất mắc bệnh; nhãn N không loại trừ bệnh. Xem [model card](../models/README.md) và [RESEARCH](RESEARCH.md).

`ECG_MODEL_PATH` cho phép chọn artifact tùy chỉnh; giá trị rỗng chủ động dùng fallback. Artifact đóng gói bị thay đổi sẽ không vượt checksum gắn trong source. ONNX được kiểm tensor, nhãn, preprocessing và giới hạn CPU; lỗi nạp/chạy báo fallback. Phát hiện tại Edge không cần gọi LLM hoặc dịch vụ AI bên ngoài.

## Groq API tùy chọn

CNN là AI chuyên phân loại nhịp ECG. Groq cung cấp thêm LLM để giải thích bằng chứng đã tính: BPM, SQI, HRV nếu có, số nhịp N/S/V/F/Q, nhãn/mức cảnh báo gốc, backend và nguồn dữ liệu. Không gửi tên, ID người đeo/phiên/thiết bị, ghi chú, thời gian đo hoặc sóng ECG thô. Đây là dữ liệu sức khỏe đã giảm thông tin định danh, không phải cam kết ẩn danh tuyệt đối; cần xét chính sách xử lý dữ liệu của nhà cung cấp trước khi dùng dữ liệu người thật.

LLM không trực tiếp đọc sóng thô, không được tạo/hủy/hạ mức cảnh báo hoặc kết luận người đeo khỏe mạnh. Tích hợp này không cải thiện các chỉ số đánh giá của CNN. Mất mạng/Groq hết hạn mức không ngăn luồng cảnh báo tại Edge.

**Cấu hình:** biến môi trường backend `GROQ_API_KEY`; mặc định `GROQ_MODEL=openai/gpt-oss-20b` (model được truy vấn thấy trong danh mục Groq khi tích hợp). Không cần cài SDK/dependency mới. Chưa có key vẫn dùng được CNN và cảnh báo. Trạng thái “đã cấu hình” chỉ nghĩa có key, không chứng minh kết nối hợp lệ.

Với `bash run.sh`, sau lần chạy đầu hãy mở `.local-runtime/setup.env` bằng editor, thêm hoặc sửa dòng `GROQ_API_KEY` thành key riêng của bạn, giữ quyền file `0600`. Có thể thêm `GROQ_MODEL` nếu muốn dùng model khác được tài khoản Groq cấp. Không đưa file này lên Git hoặc chụp màn hình có key. Dùng `bash run.sh stop`, rồi `bash run.sh` để nạp cấu hình mới. Với bộ chạy thủ công, đặt biến trong `.env` mode0600, nạp môi trường theo INSTALL rồi khởi động lại. Key đã lộ cần thu hồi và thay key mới; gói miễn phí vẫn bị dùng hết hạn mức.

**Demo:**

1. Đăng nhập admin, mở **Dữ liệu & phân tích**, bấm **Mẫu PVC** rồi **Phân tích bằng Groq** ngay dưới kết quả. Chờ API thật trả phần tóm tắt, bằng chứng, kiểm tra tiếp theo và giới hạn.
2. Upload CSV, đợi job `completed`, bấm **Xem** rồi **Phân tích bằng Groq** để giải thích đúng kết quả của job đó.
3. Vào **Cảnh báo ECG**, chọn cảnh báo rồi bấm **Phân tích bằng Groq**. Cảnh báo gốc và lịch sử ACK/Resolve giữ nguyên.
4. Thử key sai, thiếu key hoặc hết quota: UI báo lỗi thật, không trả văn bản mẫu thay thế. Cách nhau ít nhất 10 giây mỗi tài khoản; tối đa 2 lượt đang gọi trong một API process. Không retry tự động.

Backend gọi cố định `https://api.groq.com/openai/v1/chat/completions`, giới hạn token, kích thước phản hồi, timeout và kiểm schema JSON. Không log key/nội dung provider lỗi. Không lưu lời giải thích vào DB; trình duyệt giữ tạm tối đa 20 kết quả đến khi tải lại trang. LLM vẫn có thể diễn giải sai dù JSON hợp lệ; cần đọc cùng ECG và bằng chứng gốc.

API có xác thực và kiểm scope: `POST /api/v1/ai/explain` phân tích lại mẫu/dữ liệu đầu vào trên server; `POST /api/v1/ai/jobs/{job_id}/explain` chỉ nhận job hoàn tất của chủ sở hữu; `POST /api/v1/alerts/{alert_id}/explain` yêu cầu quyền monitor trên người đeo. Không nhận prompt tự do hoặc bản tóm tắt do trình duyệt tự khai.

Kiểm hồi quy:

```bash
.venv/bin/python -m pytest tests/test_bundled_ai.py tests/test_groq_ecg.py -q
```
