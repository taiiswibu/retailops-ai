# Thử nghiệm dự báo Day 2

Planning cần ước lượng mức sale trong 7 ngày để chọn giai đoạn cần xem lại kế hoạch. Bài toán dùng tổng GBP của dòng sale theo ngày trên snapshot lịch sử UCI. Dữ liệu hiện có đủ để phát lại thử nghiệm, thiếu tồn kho, lead time và hoạt động hiện tại để ra quyết định nhập hàng.

## Cách chạy và kiểm định

Trong PowerShell đã có cấu hình kết nối PostgreSQL từ README:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m retailops.train_forecast
.\.venv\Scripts\python.exe -m pytest tests/test_forecast.py -q
```

Mốc mặc định là cuối tháng trước tháng cuối có giao dịch. Từ snapshot hiện hành, đó là 30/11/2011. Bỏ ngày biên đầu tiên, kết thúc huấn luyện trước tháng 12/2011. Toàn bộ dữ liệu tính đến mốc có 595 ngày ghi nhận và 134 ngày không có dòng. Một ngày có bản ghi nhưng tổng sale bằng 0 có ý nghĩa khác ngày vắng bản ghi. Ngày vắng được giữ thiếu. Cả hai phương pháp bỏ dự đoán khi thiếu ngày cùng thứ tuần trước.

- Seasonal naive lấy giá trị cùng thứ tuần trước. Ridge dùng lag theo ngày đích, trung bình trượt đến mốc, số ngày quan sát, lịch và horizon. Các đặc trưng của ngày đích chỉ dựa trên giá trị đến mốc dự báo.
- Train ban đầu 02/12/2009–10/08/2011, validation 11/08/2011–05/10/2011, test 06/10/2011–30/11/2011. Mỗi khối validation/test có 8 tuần. Mỗi lần fit mở rộng đến trước tuần cần dự báo và fit lại imputer, scaler cùng Ridge trên phần đã quan sát. Alpha 10 và solver SVD cố định trước khi đánh giá. Ridge được phát hành khi giảm WAPE ở cả validation và test, ngược lại dùng seasonal naive.
- MAE là trung bình tuyệt đối sai số. RMSE nhạy hơn với sai số lớn. WAPE là tổng tuyệt đối sai số chia tổng tuyệt đối giá trị thực tế, để trống khi mẫu số bằng 0. Hai mô hình chỉ được chấm trên giao của ngày có thực tế và có đầu vào cho cả hai phương pháp. API cung cấp sai số từng tuần và theo horizon.

## Kết quả local trên snapshot UCI

| Tập | Ngày so sánh | Mô hình | MAE (GBP) | RMSE (GBP) | WAPE |
|---|---:|---|---:|---:|---:|
| Validation | 46 | Seasonal naive | 16.549,74 | 21.805,16 | 44,08% |
| Validation | 46 | Ridge | 13.119,78 | 17.898,98 | 34,95% |
| Test | 48 | Seasonal naive | 13.403,42 | 17.978,14 | 26,14% |
| Test | 48 | Ridge | 11.997,05 | 15.916,40 | 23,40% |

Tập validation quan sát được 47/56 ngày, trong đó một ngày thiếu lag tuần trước. Test quan sát được 48/56 ngày. Chọn Ridge vì đạt điều kiện đã đặt. Kết quả dự báo lịch sử 01–07/12/2011 có 6/7 ngày đủ đầu vào. Bằng chứng trên một snapshot và hai khoảng kiểm định chưa đủ để kết luận sai số chấp nhận được về nghiệp vụ hoặc dự báo doanh số hiện tại.

Artifact JSON local theo checksum workbook nằm trong `data/processed/forecasts/`. Artifact có mốc dữ liệu, giờ huấn luyện UTC, mã SHA-256 của trainer, phiên bản thư viện, alpha, seed, đặc trưng, hệ số, tham số tiền xử lý, dự báo và kết quả đánh giá. API đọc JSON và kiểm tra checksum snapshot, không nạp pickle. Chạy lại cùng dữ liệu có thể so sánh kết quả ngoài trường giờ huấn luyện.

Ba test ML bao phủ mốc thời gian, dữ liệu tương lai bị sửa, baseline tái lập, ngày thiếu, công thức sai số và khôi phục artifact. Kết quả test thực tế và kiểm tra API nằm trong [PROGRESS](PROGRESS.md).
