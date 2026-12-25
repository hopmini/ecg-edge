# Kế hoạch đồ án ECG

Phạm vi hiện tại được chốt trong [PRODUCT_SPEC](docs/PRODUCT_SPEC.md); trạng thái và bằng chứng tại [IMPLEMENTATION_STATUS](IMPLEMENTATION_STATUS.md).

Một cổng `/dashboard`, năm mục: giám sát ECG, cảnh báo, nguồn/phân tích, người đeo–thiết bị–Edge, thực nghiệm. Dùng admin có grant monitor theo hồ sơ. Giữ pipeline/nguồn/phiên/thời gian, SQI, xử lý và đồng bộ ngoại tuyến; bỏ sản phẩm phòng khám, chatbot, triệu chứng/SOS và các cổng phụ.

Thứ tự: thu gọn code và tài liệu; kiểm quyền và luồng ECG; kiểm demo trực tiếp và freshness; tái lập thực nghiệm; thử cài máy thứ hai và phần cứng riêng. Chỉ đánh hoàn tất mục có bằng chứng. Không thêm chức năng để tăng số màn hình.
