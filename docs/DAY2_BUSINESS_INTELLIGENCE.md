# Day 2 · Phân tích và hỗ trợ quyết định

## Ai dùng và dùng để làm gì

Các vai trò dưới đây là giả định dành cho demo SME. Tiêu chí chung là truy được KPI về snapshot, hiểu độ phủ và mở đúng trang chi tiết để giao việc.

| Vai trò | Quyết định | Cách làm và tiêu chí |
|---|---|---|
| Giám đốc và Sales | Chọn biến động tuần hoặc tháng cần điều tra. | SQL tách biến động ròng thành phần gross và ảnh hưởng hủy. Xem thêm số hóa đơn và AOV. Hai kỳ phải cùng số ngày, có giao dịch và nằm trong phạm vi quan sát. So sánh này chưa kiểm soát mùa vụ. |
| Sales | Ưu tiên mã hàng hoặc thị trường cần xem lại. | Xếp hạng theo GBP, hiển thị tỷ trọng và mở lại xu hướng theo mã/quốc gia. POST, DOT, M và AMAZONFEE được đánh dấu mã đặc biệt, các mã khác ngoài mẫu SKU cần xác minh. Không suy ra lý do hủy hoặc cơ hội thị trường. |
| Marketing | Chọn nhóm đã định danh để đề xuất thử nghiệm chăm sóc. | RFM theo kỳ lịch sử, chỉ dùng dòng sale có mã, kèm độ phủ và tỷ lệ quay lại trong nhóm có mã. Tổng nhóm và giá trị phải khớp tập đủ điều kiện. Cần dữ liệu đồng ý liên hệ để triển khai chiến dịch thực tế. |
| Planning | Xem xét mức sale của 7 ngày lịch sử kế tiếp. | Đối chứng Ridge với seasonal naive ở cùng ngày và horizon. Dùng số đo kiểm định để quyết định có xem xét mô hình. Tồn kho, lead time, chi phí và giao dịch hiện tại cần nguồn riêng. [Báo cáo kiểm định](DAY2_FORECAST.md). |
| Admin | Xác nhận phạm vi dùng số liệu trước khi chia sẻ. | SQL và manifest cùng checksum để đối soát số dòng, giá trị, trường thiếu và lý do loại. Cần xử lý mismatch hoặc nêu rõ chưa có manifest nếu thiếu. |

## Luồng dữ liệu và hợp đồng

Workbook UCI → pipeline Day 1 → PostgreSQL snapshot hiện hành → FastAPI/Pydantic → React/TypeScript. Vite proxy API qua cùng origin ở local. ECharts hiển thị xu hướng với khoảng trống khi không có bản ghi. Mỗi request giữ một snapshot bằng transaction chỉ đọc. Dùng lại psycopg vì truy vấn SQL đủ cho MVP và phép đo local chưa cho thấy cần ORM, migration hoặc index mới. [KPI Day 1](DAY1_DATA_QUALITY.md) · [API Day 2](API.md).

RFM tính vào ngày trước `end`. R là số ngày từ lần mua cuối trong kỳ, F là số hóa đơn sale phân biệt, M là tổng gross GBP. Điểm R đạt 3/2/1 với ngưỡng 30/90 ngày. F dùng 5/2 hóa đơn và M dùng 500/100 GBP. Xếp nhóm mua đều giá trị cao, mới mua một lần, ưu tiên xem lại hoặc theo dõi. Các ngưỡng là quy tắc demo giúp giải thích lựa chọn. Chưa có bằng chứng về lợi ích bổ sung để dùng K-Means.

## Decision Center

- Sales xem chênh lệch và nguồn đóng góp. Giảm ròng từ 10% được đánh dấu ưu tiên cao khi kỳ liền trước có ròng dương và đủ điều kiện so sánh. Bộ lọc áp dụng cả hai kỳ.
- Sales xem mã hủy dẫn đầu kèm giá trị và số hóa đơn. Marketing kiểm tra độ phủ khi dưới 90% dòng sale. Đây là ngưỡng để sàng lọc demo, chưa phải SLA hoặc kết luận về khách.
- Tín hiệu giá trị sale khác thường dùng trung vị và MAD của 6–8 ngày cùng thứ trước đó, hệ số 1,4826 và ngưỡng tuyệt đối 3,5. Bỏ ngày biên, ngày thiếu mốc hoặc MAD bằng 0. Phương pháp này minh bạch và chưa có nhãn xác minh để chứng minh mô hình phức tạp phù hợp hơn.
- Planning chỉ thấy ước lượng khi dữ liệu khớp snapshot, mốc nằm trong kỳ chọn và không có bộ lọc quốc gia/mã. Tổng dự báo chỉ cộng các ngày đủ đầu vào. Liên kết mở kết quả kiểm định.
- Mỗi insight có kỳ, bằng chứng, ưu tiên, người phụ trách, hành động, trạng thái và liên kết lọc. Nếu thiếu kỳ đối chiếu hoặc mẫu số phù hợp, API trả `insufficient_data`. Các insight chỉ đề xuất điều tra.

## Bằng chứng demo và giá trị cần đo

Trong kỳ mặc định 11/2011, Decision Center đánh dấu 14/11/2011 có sale 114.093,79 GBP so với trung vị 50.407,555 GBP trên 8 ngày cùng thứ trước đó. Hành động là mở mã của ngày này để rà soát hóa đơn lớn. Chưa có dữ liệu để xác nhận nguyên nhân.

Đo kỹ thuật bằng truy vấn đối chứng, hồi quy, kiểm thử trình duyệt và log phản hồi. Để đo giá trị nghiệp vụ, dùng cùng một kỳ cho tác vụ chọn điểm cần điều tra bằng SQL thủ công và bằng dashboard. Ghi thời gian tới quyết định, số lần sửa và độ chính xác, gồm bước xem lại. Chưa đo thời gian tiết kiệm, chưa xác nhận với khách hàng và chưa tính ROI. [Kết quả và lệnh tái lập](PROGRESS.md).
