# Demo đồ án ECG – thiết bị đeo – điện toán biên

## 1. Hệ thống làm gì?

ECG (điện tâm đồ) là tín hiệu điện phát sinh khi tim hoạt động. Thiết bị ECG thu chênh lệch điện thế qua điện cực; nó khác cảm biến quang đo mạch trên nhiều đồng hồ. Đồ án xử lý chuỗi ECG gần nguồn tại Edge, phát hiện dấu hiệu bất thường, gửi cảnh báo kèm đoạn sóng lên Cloud để kiểm tra.

Giá trị cần chứng minh: giảm độ trễ và dữ liệu truyền so với gửi mọi mẫu lên Cloud; tiếp tục xử lý/đệm tại biên khi mất uplink; khôi phục vẫn đúng phiên và thời gian. Không đánh giá độ tốt bằng số màn CRUD.

Nguồn demo là ECG tổng hợp hoặc MIT-BIH hồi cứu, chưa có wearable vật lý được kiểm chứng. Chưa cần mua thiết bị để test phần mềm. Module AD8232 chỉ là mạch thu, còn cần điện cực, ADC/vi điều khiển, nguồn và truyền dữ liệu; không phải thiết bị y tế hoàn chỉnh. Chi phí phụ thuộc bộ linh kiện và nhà bán, chưa có báo giá xác minh. Không nối mạch thử nghiệm chưa cách ly điện an toàn lên người.

## 2. Chuẩn bị

Cài theo INSTALL bằng DB/runtime riêng. Start bằng `bash scripts/start_all.sh` sau khi nạp `.env`. Dùng địa chỉ script in ra, mặc định localhost:8088; preview phát triển riêng dùng localhost:8099.

Đăng nhập `admin/admin123` chỉ trên demo local đã seed. Mở `/dashboard`. Mật khẩu mẫu không dùng khi triển khai công khai. Admin demo có grant monitor trên ba hồ sơ synthetic; hồ sơ ngoài scope vẫn bị chặn.

Năm mục điều khiển:

| Mục | Dùng để demo |
|---|---|
| Giám sát ECG | Chọn người đeo, xem sóng, thời gian gốc, SQI và trạng thái dữ liệu; chèn kịch bản synthetic |
| Cảnh báo ECG | Xem lý do, đoạn sóng, nguồn/model, độ trễ; ACK, Resolve, đánh giá TP/FP và CSV |
| Người đeo, thiết bị & Edge | Mã/tên/ngưỡng, gắn–thu hồi, phiên; mở cấu hình Edge và sức khỏe hệ thống |
| Nguồn ECG & phân tích | Tải CSV, gửi tác vụ, xem kết quả thật và lịch sử riêng |
| Thực nghiệm | Mô hình/artifact, benchmark Edge/Cloud, kết quả và tài nguyên |

## 3. Kịch bản trình diễn 10–15 phút

1. Giới thiệu mục tiêu bằng sơ đồ nguồn → broker → Edge → Cloud → cảnh báo. Nói rõ dữ liệu synthetic và giới hạn nghiên cứu.
2. Trong Giám sát, chọn hồ sơ có phiên active. Kiểm timestamp mới, SQI và nguồn. Stale/no data là trạng thái thiếu dữ liệu, không phải sức khỏe bình thường.
3. Chèn tachycardia 30–60 giây cho đúng thiết bị synthetic. Chờ requested thành applied, cửa sổ ECG xử lý xong. Đối chiếu BPM với ngưỡng, không chỉ tin tên kịch bản.
4. Sang Cảnh báo ECG, mở cảnh báo mới đúng người/thiết bị/phiên. Đọc lý do, SQI, model/backend, thời gian gốc/nhận và độ trễ. ACK rồi Resolve có lý do. Reload để chứng minh lưu bền.
5. Chèn lead_off/noise: xem chất lượng kém và cảnh báo kỹ thuật. Không gọi tín hiệu phẳng là ngừng tim.
6. Trong `/guide`, tải normal.csv rồi phân tích ở Nguồn ECG. Kiểm 360 Hz, mV, 4.320 mẫu, nguồn uploaded và trạng thái completed. Upload không tự tạo cảnh báo live.
7. Trong Thiết bị & Edge, giải thích nguồn gắn với phiên; trong Thực nghiệm, chỉ trình bày run ID và số thực đo. Desired mode khác reported mode cho tới khi Edge xác nhận.
8. Nếu demo mất uplink, dùng điều khiển mô phỏng hiện có trên runtime riêng. Mất uplink khác tắt nguồn phát ECG. Kiểm xử lý/đệm cục bộ, khôi phục, thời gian gốc và chống trùng. Không nói Cloud nhận ngay lúc mất mạng.

## 4. Bằng chứng cần lưu

Ghi nguồn/hash, phiên, thiết bị, model/backend, ngưỡng và thời gian từng ca. Lưu kết quả cả khi sai; không sửa expected để khớp. Sáu file synthetic chỉ kiểm luồng, không đo độ chính xác y khoa. Model cũ macro-F1 khoảng 0,364, recall S/F/Q bằng 0: phải báo hạn chế này.

Chi tiết ca và expected: ECG_TEST_GUIDE.md. Cài lại máy khác, wearable thật và triển khai Internet là các mục kiểm riêng; không suy ra đã đạt từ demo local.
