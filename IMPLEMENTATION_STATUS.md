# Tình trạng ECG Edge Alert sau thu gọn phạm vi

Đặc tả: [PRODUCT_SPEC](docs/PRODUCT_SPEC.md). Cài và chuyển máy: [INSTALL](docs/INSTALL.md). Demo: [DEMO_SCRIPT](docs/DEMO_SCRIPT.md). Ma trận test: [ECG_TEST_GUIDE](docs/ECG_TEST_GUIDE.md).

## Phần đã sửa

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
