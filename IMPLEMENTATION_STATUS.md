# Tình trạng ECG Edge Alert sau thu gọn phạm vi

Đặc tả: [PRODUCT_SPEC](docs/PRODUCT_SPEC.md). Cài và chuyển máy: [INSTALL](docs/INSTALL.md). Demo: [DEMO_SCRIPT](docs/DEMO_SCRIPT.md). Ma trận test: [ECG_TEST_GUIDE](docs/ECG_TEST_GUIDE.md).

## Phần đã sửa

- Sửa sidebar hụt nền khi cuộn: cố định theo viewport, main bù chiều rộng trên desktop, bỏ vùng cuộn body gây topbar sticky sai; drawer mobile giữ riêng. Bổ sung phát lại ECG theo đúng mẫu đã gửi sau khi backend nhận job, điều khiển phát/tạm dừng/phát lại/tua, 1×/360 Hz và dừng khi hết file. Job lưu tải đủ mọi trang waveform; kết quả job có sóng. Ghi rõ bản ghi và tiến độ AI độc lập; giảm chuyển động không tự phát, đóng/chuyển tab dọn bộ phát. Không thêm dependency/API/schema.

- Bổ sung Groq API thật theo yêu cầu: giải thích tiếng Việt cho mẫu ECG, job hoàn tất và cảnh báo trong scope. Chỉ gửi chỉ số/enum, không gửi ID/tên/ghi chú/sóng thô. Key ở môi trường backend, không vào source/browser. Có cooldown, giới hạn đồng thời, timeout, kiểm schema và báo lỗi thật. LLM không tạo/đổi cảnh báo; không huấn luyện lại hoặc cải thiện chỉ số CNN bằng tích hợp này.

- Tích hợp mặc định CNN INT8 thật (~20 KB) từ run MIT-BIH đã xác minh vào `models/`, kèm model card và SHA-256 ghim trong source. Edge/Cloud/upload dùng ONNX Runtime khi hợp lệ, lỗi nạp/chạy báo fallback; không cần Torch/dataset/API key. Cảnh báo hình thái chỉ mang nguồn AI khi backend thực sự là ONNX; luật BPM/SQI/HRV và heuristic mang nguồn rule, giữ lịch sử cũ. UI hiển thị runtime Cloud và backend Edge theo gói preview. Hướng dẫn: [AI_DETECTION](docs/AI_DETECTION.md). Đây là artifact nghiên cứu cũ, chưa huấn luyện lại, recall S/F/Q vẫn bằng 0 trên đánh giá cũ.
- Làm lại giao diện: sidebar tối, bề mặt sáng và màu tín hiệu thống nhất trên dashboard, trang chủ, đăng nhập; giữ Inter/Font Awesome local. Giám sát tự chọn người đeo đầu tiên trong scope, cho đổi tại vùng sóng rộng; nguồn mô phỏng, SQI và thời điểm đo hiển thị riêng. Đoạn lưu và kịch bản demo thu gọn. Bảng cảnh báo cuộn độc lập; canvas khớp kích thước hiển thị trên điện thoại. Không thêm API/schema/dependency.
- `bash run.sh` cài phần còn thiếu trên Ubuntu 24.04/WSL2, tạo cluster PostgreSQL riêng chỉ qua Unix socket, Redis/venv và khởi động demo; `bash run.sh stop` dừng đúng runtime và PostgreSQL riêng. Giữ `.env` thủ công và DB/service có sẵn. Repo: https://github.com/hopmini/ecg-edge.
- Một cổng `/dashboard`, năm mục: giám sát, cảnh báo, nguồn/phân tích, người đeo–thiết bị–Edge, thực nghiệm. `/admin` và `/monitor` chuyển về cùng cổng.
- Xóa controller/service/UI chatbot, giải thích LLM, triệu chứng/SOS, đăng ký công khai và cổng người đeo. Bỏ màn quản trị user/RBAC, form liên hệ khẩn, form hỏi đáp chỉ xác nhận giả ở trình duyệt, các bảng/điều khiển bị lặp.
- Giữ API provisioning/grant cho vận hành an toàn. Admin đọc/xử lý ECG, đổi ngưỡng, quản lý phiên và điều khiển synthetic theo grant monitor; không vượt scope vì role admin. Seed chỉ thêm grant còn thiếu, không khôi phục grant đã thu hồi.
- Giữ ECG, cảnh báo, phiên và migration cũ. Bảng symptom_logs và field liên hệ chỉ lưu lịch sử; không có producer/API triệu chứng. Hàng đợi và báo cáo ECG loại nguồn thủ công cũ mà không xóa bản ghi.
- Thông báo thủ công cũ không hiển thị trong danh sách/count hiện hành và không được escalation/phát tiếp; intent đang chờ chuyển suppressed với lý do retired_alert_source. Giữ bản ghi để đối soát.
- Tác vụ phân tích riêng theo chủ sở hữu, kiểm lại scope hồ sơ/phiên. Giữ bản nháp cảnh báo và dữ liệu nhập khi polling, chống phản hồi chậm ghi đè tab/bộ lọc mới.
- Simulator realtime chờ tới mốc phát kế tiếp thay vì cộng thêm một giây sau xử lý. Không đổi timestamp gốc, không bỏ gói pending. Sau phục hồi/backlog, giao diện giữ nhãn stale cho tới khi dữ liệu thật bắt kịp.
- Giữ Inter và Font Awesome local; không thêm dependency/schema. Bộ chạy cũ 8088 và DB gốc không được reset/restart trong đợt này. Demo kiểm trên runtime cô lập 8099, PostgreSQL riêng.

## Bằng chứng kiểm lần này

| Kiểm | Kết quả |
|---|---|
| AI đóng gói và luồng cảnh báo | 9 ca hồi quy riêng qua; nhóm inference/ingest/governance/Edge: 89 passed, 2 skipped; durable Edge/SQI/HRV/alert/bootstrap: 62 passed, 2 subtests passed. Kiểm model thật từ Edge qua outbox tới Cloud, nguồn AI/luật, checksum và fallback. Demo riêng cổng 48107: sandbox 4 mẫu, upload CSV completed, browser đăng nhập/phân tích PVC/preview Edge ONNX, 390 px không tràn và không pageerror. Không huấn luyện hoặc công bố chỉ số lâm sàng mới |
| Groq theo yêu cầu | Nhóm Groq/CNN/alert/bootstrap: 38 passed, 2 subtests passed; local operations: 27 passed. Bổ sung 4 ca kiểm response envelope sau nhóm đầu, kiểm lại riêng Groq: 18 passed. Gọi thật Groq `openai/gpt-oss-20b`: UI mẫu PVC trả giải thích tiếng Việt; API cảnh báo giữ nguyên status/severity/origin/beat_class; job upload hoàn tất được giải thích. Browser không gọi trực tiếp provider, không pageerror, 390 px không tràn. Phản hồi không hợp lệ bị từ chối, không có văn bản mẫu thay thế |
| Sidebar và phát lại file ECG | `check_ecg_playback.cjs` qua trên demo 48107: sidebar/topbar giữ vị trí khi cuộn 1920/1440/1024 px; upload file tổng hợp 12960 mẫu (36 giây), đầu vào renderer khớp file, bản lưu tải hơn một trang và khớp float32; chạy/dừng/tua/phát lại/kết thúc/dọn bộ phát và reduced motion qua; 390 px không tràn. `check_ui_flows.cjs`: 8 nhóm hồi quy qua, không pageerror, không ghi nghiệp vụ. Sửa kiểm filter đối chiếu API thật thay vì giả định demo luôn có BRADY. Syntax JS và diff check qua |
| Giao diện sau thiết kế lại | Browser hồi quy 8 nhóm qua, không thao tác ghi nghiệp vụ: chuyển tab, tự mở/đổi người đeo, giữ canvas, giữ bản nháp, phản hồi download lỗi, bộ lọc chậm, 5 mục/phần kỹ thuật, responsive/menu. Kiểm 1440/1024/768/375 px, không tràn trang và bitmap canvas khớp chiều rộng. Quan sát WebSocket thật nhận 6 gói preview trong 8 giây trên demo local; không phải SLA |
| Browser một cổng | 5 mục và các phần kỹ thuật mở được, không pageerror hoặc thông báo lỗi hiển thị |
| Browser hồi quy có thao tác ghi | 8 nhóm qua: phản hồi tab chậm, giữ canvas, giữ bản nháp, lưu/xóa ghi chú, lỗi download, bộ lọc đua, upload completed giữ input, các mục kỹ thuật |
| Synthetic nhịp nhanh | Lệnh applied, cảnh báo mới TACHY, BPM 142,5, SQI 1; đọc sóng, ACK/Resolve thành công |
| Synthetic nhịp chậm | Lệnh applied, cảnh báo mới BRADY, BPM 41,4, SQI 1; đọc sóng, ACK/Resolve thành công |
| Synthetic lead-off | Lệnh applied, POOR_SIGNAL, SQI 0,05, BPM không khả dụng; đọc sóng, ACK/Resolve thành công |
| Freshness sau sửa pacing | Ba nguồn measurement_available, tuổi mẫu quan sát khoảng 1,5–2,4 giây; đây là quan sát local, không phải SLA |
| Model/jobs/notification/benchmark | 75 passed, 2 skipped trong nhóm kiểm liên quan; không suy ra đã chạy lại ma trận nghiên cứu |
| Thông báo sau thu gọn | 12 passed sau sửa cuối: fanout, scope, ACK/escalation, retry/sink và chặn nguồn thủ công lịch sử |
| Lượt toàn suite | 330 passed, 70 skipped, 1 failed trong ca audit còn gửi trường emergency_contact đã bỏ. Đã sửa ca kiểm theo contract mới và kiểm lại nhóm quyền/audit/phiên: 10 passed; riêng audit và pacing: 2 passed. Chưa có lượt toàn suite mới sau các sửa cuối, không ghi toàn suite xanh |
| Pacing simulator | Test đồng hồ giả xác nhận publish mất 0,4 giây thì chỉ chờ 0,6 giây, sequence và thời gian nguồn vẫn cách đúng 1 giây |
| Trang công khai | 5 trang ở 390 px, VI/EN qua; không tràn ngang, không còn link wearer/register hoặc form hỏi đáp giả |
| Giữ lịch sử/quyền seed | Test cảnh báo thủ công cũ còn trong DB nhưng ngoài queue ECG; seed không đổi mật khẩu hoặc khôi phục grant bị thu hồi |
| Mẫu / syntax / dependency | 6 CSV tổng hợp khớp manifest; Python compile, JavaScript syntax và pip check qua |
| Bootstrap | Kiểm nhánh gói thiếu/đã cài bằng unittest không chạy apt thật; chạy thực với dependency OS đã có, source sao chép sạch, venv mới và đường dẫn có khoảng trắng. Đăng nhập admin, 3 hồ sơ trong scope và upload CSV completed; chạy lại giữ nguyên process manifest, stop dừng ứng dụng/DB riêng. Chưa thử cài OS package thật trên máy mới |

Log kiểm nằm ngoài repository: `/tmp/ecg-thesis-ui-final.log`, `/tmp/ecg-thesis-browser-final.log`, `/tmp/ecg-thesis-live.log`, `/tmp/ecg-thesis-recheck.log`. Chỉ dữ liệu synthetic, không gửi provider bên ngoài. Test PostgreSQL opt-in trong toàn suite được skip nếu không cấu hình DB test riêng.

## Việc còn lại và giới hạn

1. Nghiệm thu đầy đủ ngắt uplink/khôi phục trên source hiện tại với fault thật, đối soát queue/receipt/file theo protocol; không lấy riêng nút disconnect làm bằng chứng uplink.
2. Tái chạy ma trận nghiên cứu trên source cuối nếu muốn công bố số mới. Số cũ vẫn là số của run cũ, không sửa artifact cho đẹp.
3. Cài và demo trên máy thứ hai. Venv sạch trên cùng Linux không chứng minh portability sang mọi OS; hỗ trợ local hiện là Linux/WSL2.
4. Tích hợp wearable vật lý và kiểm an toàn riêng. Chưa thu trên người; chưa chứng nhận/đánh giá lâm sàng; không dùng thay chẩn đoán.
5. Chuẩn bị triển khai Internet riêng: TLS, secret thật, đổi/bỏ tài khoản demo, backup và quản lý tiến trình. Có bootstrap local và repository GitHub; chưa triển khai production.

Baseline CNN có macro-F1 khoảng 0,364 và recall S/F/Q bằng 0; không công bố accuracy tổng thể như bằng chứng phát hiện bệnh đủ tốt. Xem [RESEARCH](docs/RESEARCH.md) và [THESIS_REPORT](docs/THESIS_REPORT.md).
