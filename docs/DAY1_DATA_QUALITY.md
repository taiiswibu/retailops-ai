# Day 1 · Chất lượng dữ liệu và điều kiện sử dụng KPI

## Quyết định nghiệp vụ

| Vai trò giả định | Quyết định và hành động | Dữ liệu, tiêu chí và phương án dự phòng |
|---|---|---|
| Admin, mỗi lần nhập | Đối soát manifest trước khi cho phép dùng snapshot trong báo cáo. Nếu lỗi, xử lý theo sheet, dòng nguồn và lý do loại. | Workbook SHA-256, số dòng theo sheet, phân loại sự kiện, GBP có dấu, tỷ lệ thiếu trường và dòng bị loại. Điều kiện phát hành là khớp toàn bộ chỉ tiêu đối soát và thêm 0 dòng khi nhập lại. Khi lỗi, giữ snapshot gần nhất đã qua kiểm tra và nêu rõ thời điểm dữ liệu. |
| Giám đốc và Sales, mỗi tuần | Chọn biến động giá trị cần điều tra. Giám đốc giao Sales kiểm tra số hóa đơn, giá trị giỏ hàng, dòng hủy và các mã đóng góp lớn. | Dùng dòng hóa đơn lịch sử trên một snapshot, so sánh kỳ cùng độ dài và mùa vụ nếu khả thi. Đánh dấu kỳ thiếu dữ liệu và kiểm tra số hiển thị với SQL. Nếu kỳ thiếu hoặc không so sánh được, chỉ hiện số mô tả cùng khoảng thời gian quan sát. |

Giải pháp Day 1 dùng SQL và Python Decimal để thay việc đối chiếu thủ công giữa các tệp. Giá trị kỳ vọng là giảm thời gian kiểm tra và số lần sửa báo cáo. Thời gian nhập dưới đây là số đo kỹ thuật local. Thời gian chuẩn bị báo cáo, mức hữu ích với người dùng và ROI chưa được đo.

## Đối soát trên UCI Online Retail II

Nguồn có cấp độ dòng hóa đơn và thời gian theo workbook, không có múi giờ đi kèm. Phạm vi quan sát từ 01/12/2009 07:45 đến 09/12/2011 12:50. Tháng 12/2011 có 8 ngày ghi nhận và kết thúc ngày 9, vì vậy không dùng như một tháng đầy đủ. [Nguồn UCI Online Retail II](https://doi.org/10.24432/C5CG6D)

| Kiểm tra | Kết quả local |
|---|---:|
| Workbook SHA-256 | `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980` |
| Tổng dòng theo manifest và hai CSV | 1.067.371 = 1.067.001 hợp lệ + 370 bị loại |
| Tổng theo sheet | 525.461 và 541.910 |
| Lý do loại | 364 quốc gia theo cấu hình, 5 số không hợp lệ, 1 dòng hủy sai dấu |
| Sale / cancellation / adjustment | 1.041.312 / 19.487 / 6.202 |
| Thiếu mã khách / mô tả | 242.637 (22,74%) / 4.382 (0,41%) trên dòng hợp lệ |
| PostgreSQL lần đầu | +1.067.001 dòng hợp lệ, +370 dòng bị loại (36,72 giây) |
| PostgreSQL lần hai | +0 ở cả hai bảng, 1 snapshot (14,46 giây) |
| Nhóm dòng giống nhau về giá trị nghiệp vụ | 32.903 nhóm, 34.331 dòng lặp thêm được giữ nguyên |

Checksum workbook được tính trực tiếp. CSV được đọc độc lập bằng Python và PostgreSQL tính lại tổng trên snapshot hoạt động. So sánh trực tiếp khớp 15 trường, kể cả AOV ở độ chính xác 0,01 GBP. Quy trình này đối soát đầu ra đã xử lý, chưa đối chiếu lại từng ô workbook.

## KPI đủ điều kiện cho báo cáo lịch sử

Mọi KPI tính trên `historical.active_transaction_lines`, theo khoảng `invoice_date >= start AND invoice_date < end` bằng thời gian của workbook. Giữ GBP dạng numeric/Decimal và chỉ làm tròn khi hiển thị. Số dưới đây dùng toàn bộ khoảng quan sát.

| KPI | Công thức và kết quả | Hành động và giới hạn |
|---|---|---|
| Giá trị sale gộp | Tổng `line_value_gbp` của sale = **20.948.700,248 GBP** | Sales xem số hóa đơn, AOV và đóng góp theo mã. Dòng sale có cả mã ngoài mẫu mã hàng. |
| Giá trị hủy | Trị tuyệt đối tổng giá trị cancellation = **1.517.186,41 GBP** | Sales xếp mã theo giá trị hủy để kiểm tra. Không có liên kết đáng tin cậy với hóa đơn gốc hoặc lý do hủy. |
| Giá trị giao dịch ròng tạm tính | Sale gộp trừ giá trị hủy = **19.431.513,838 GBP**. Adjustment được tách riêng, tổng có dấu 0 GBP. | Giám đốc dùng để phát hiện biến động. Đây là chỉ số giao dịch lịch sử, chưa đối soát với sổ kế toán. |
| Số hóa đơn sale / AOV | **40.062** mã hóa đơn sale phân biệt. AOV = sale gộp / số hóa đơn sale = **522,91 GBP**. AOV là null nếu không có hóa đơn sale. | Phân biệt biến động do số hóa đơn với biến động giỏ hàng. Dòng thiếu mã khách vẫn được tính. |
| Độ phủ định danh | Dòng hợp lệ có mã khách / dòng hợp lệ = **77,26%**. Trên dòng sale, **805.549 / 1.041.312 = 77,36%**. | Marketing chỉ phân tích nhóm có mã và hiển thị độ phủ. Mẫu số là dòng giao dịch. |
| Tỷ lệ hóa đơn hủy trên hóa đơn sale | **8.285 / 40.062 = 20,68%**, dùng mã hóa đơn phân biệt theo từng loại. | Chỉ dùng để mô tả tỷ lệ hai tập hóa đơn. Không đủ liên kết để ước lượng xác suất một đơn bị hủy. |

Các mã `M`, `DOT`, `POST` và `AMAZONFEE` xuất hiện trong sale. Kiểm tra theo mẫu mã hàng chỉ đánh dấu trường hợp cần rà soát. Sales cần xác nhận cách phân loại trước khi công bố KPI riêng cho hàng hóa. Dòng sale lớn nhất là 168.469,60 GBP và lượng lớn nhất là 80.995 đơn vị, nên giữ dấu vết để kiểm tra độ nhạy khi phân tích kỳ. Điều kiện dữ liệu hiện tại chỉ hỗ trợ phân tích giao dịch lịch sử. Tồn kho, giá vốn, biên lợi nhuận, lý do hủy và doanh số hiện tại cần nguồn bổ sung.

Chạy lại các lệnh trong [README](https://github.com/taiiswibu/retailops-ai/blob/814e39a1c3d74953942ad9fdbe058caf57af7b44/README.md#day-1-trên-windows). Kết quả kiểm thử và bàn giao nằm trong [PROGRESS](PROGRESS.md).
