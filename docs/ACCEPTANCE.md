# Nghiệm thu ECG–Edge

Đặc tả: [PRODUCT_SPEC](PRODUCT_SPEC.md). Các bước test, mẫu và phiếu ghi kết quả: [ECG_TEST_GUIDE](ECG_TEST_GUIDE.md). Bằng chứng/môi trường: [IMPLEMENTATION_STATUS](../IMPLEMENTATION_STATUS.md).

| ID | Ca | Trạng thái hiện tại |
|---|---|---|
| ECG01 | Landing, hướng dẫn, không có nghiệp vụ phòng khám | Đã kiểm một cổng 5 mục và phần cấu hình kỹ thuật; route chatbot/SOS/register/wearer đã loại |
| ECG02 | Grant→gắn thiết bị→mở/dừng/đổi phiên | Đạt API và test khóa/quyền; cần nghiệm thu hành trình browser toàn ca |
| ECG03 | ECG live, SQI/BPM, freshness và provenance | Có ingest/đoạn sóng thật; đã kiểm giữ canvas khi cập nhật và nhãn trạng thái dữ liệu; reconnect/offline toàn ca vẫn cần kiểm riêng |
| ECG04 | Cảnh báo mới, đoạn ECG, ACK/Resolve | Smoke live TACHY/BRADY/POOR_SIGNAL đạt; browser giữ bản nháp, lưu/xóa ghi chú, tải sóng; đọc đoạn và ACK/Resolve đạt; chưa kiểm lâm sàng |
| ECG05 | Upload mẫu, job, reload | Browser tải normal.csv,202/completed/reload; kiểm file bỏ chọn, tác vụ cập nhật không xóa file/mẫu nhập tiếp; nguồn uploaded |
| ECG06 | Offline/restore/retry/ownership | Có test Redis/PostgreSQL/process và benchmark uplink; cần hành trình browser/fault thật riêng, không thay bằng nút mô phỏng |
| ECG07 | Role và riêng tư | Test scope/403/audit/rollback và export; không coi ẩn nút là quyền |
| ECG08 | Cài/chuyển máy và Git | Venv sạch cùng Linux đạt; chưa thử máy thứ hai hoặc production |
| ECG09 | Model/benchmark trung thực | Giữ run cũ/hash/split và kết quả âm tính; source mới không tự biến thành kết quả nghiên cứu mới |
| ECG10 | Thiết bị vật lý/an toàn | Chưa thực hiện; ngoài bằng chứng simulator |

Chỉ đánh đạt đúng phần có bằng chứng. Cảnh báo từ seed không tính là phát hiện mới. Không có cảnh báo không xác nhận sức khỏe bình thường. Không gửi provider thật hoặc thử người thật để làm dữ liệu test.
