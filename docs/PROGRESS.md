# Progress / handoff — 2026-12-04

## Day 2 · API phân tích đã kiểm tra

- Sales so sánh kỳ và chọn mã cần điều tra. Admin kiểm tra snapshot và độ phủ. Các persona vẫn là giả định. Day 2 tái sử dụng psycopg và view Day 1 với transaction chỉ đọc, chưa cần ORM, migration hoặc index mới.
- `python -m retailops.verify_analytics` đối chiếu 5 KPI ở 2 lát cắt dữ liệu thật, gồm toàn bộ snapshot và UK tháng 11/2011. 11 tuyến và OpenAPI trả HTTP 200. Đo một lượt local, KPI mặc định 190 ms, so sánh 236 ms, chất lượng 662 ms.
- `python -m pytest -q` với PostgreSQL bật có 7 test đạt. Backend nằm trong `retailops/api/`, kiểm chứng SQL trong `retailops/verify_analytics.py`, API contract trong [docs/API.md](API.md).
- Dashboard React trong `frontend/` đã build thành công bằng `npm run build`. Playwright Edge trên preview xác minh dữ liệu thật, lọc UK tháng 12/2011, nhãn kỳ thiếu và mở từ danh sách hủy đến xu hướng mã 23843. Bộ lọc thị trường không tồn tại cho trạng thái trống, giả lập HTTP 503 cho trạng thái lỗi. Khung 390 px trên trang chất lượng không tràn ngang. Ảnh desktop local ở `output/playwright/day2-dashboard.png`.
- Planning dùng dự báo sale 7 ngày từ mốc lịch sử để xem lại kế hoạch. `python -m retailops.train_forecast` chạy 2,88 giây khi giới hạn OpenBLAS một luồng. Ridge đạt WAPE 34,95% trên 46 ngày validation và 23,40% trên 48 ngày test. Seasonal naive lần lượt 44,08% và 26,14%. Lần tính lại khớp dự báo, metrics và tham số artifact local. [Phương pháp, sai số và giới hạn](DAY2_FORECAST.md).
- `python -m pytest tests/test_forecast.py -q` có 3 test đạt. HTTP thật xác minh hai tuyến ML cùng SHA với snapshot, trả 7 mốc dự báo và 56 mốc test. Bản preview đã hiển thị biểu đồ, so sánh mô hình và một ngày thiếu dự báo trên Edge. Ảnh local ở `output/playwright/day2-forecast.png`. Phần tiếp theo là Decision Center và kiểm thử bàn giao.

## Day 1 · Gate đạt trên máy local

- **Quyết định.** Admin dùng đối soát để quyết định phát hành snapshot. Sales dùng chỉ số lịch sử để chọn biến động cần kiểm tra. Baseline là SQL và Python, với tiêu chí số đếm/tổng GBP khớp và nhập lại thêm 0 dòng. [Decision card, KPI và giới hạn](DAY1_DATA_QUALITY.md).
- **Local, dữ liệu thật.** Manifest do người dùng chạy trước handoff đã được xác minh lại từ workbook SHA-256, hai CSV và PostgreSQL. Không tải lại hoặc thay đổi workbook. 1.067.371 dòng nguồn = 1.067.001 hợp lệ + 370 bị loại. Sale 20.948.700,248 GBP, cancellation −1.517.186,41 GBP, adjustment 0 GBP, ròng tạm tính 19.431.513,838 GBP.
- **Local, PostgreSQL 16.16 / Docker Compose 2.32.4.** `docker compose up -d --wait` báo healthy, bind `127.0.0.1:55432`. `python -m retailops.profile` xác minh checksum và đọc CSV. `python -m retailops.load` lần đầu +1.067.001/+370 trong 36,72 giây, lần hai +0/+0 trong 14,46 giây. `python -m retailops.load --check` đối soát snapshot hiện hành trong 1,96 giây. 242.637 dòng thiếu mã khách, 4.382 dòng thiếu mô tả.
- **Fixture tổng hợp trên PostgreSQL thật.** `python -m pytest -q` trước thay đổi có 3 test đạt. Với `RETAILOPS_TEST_POSTGRES=1`, test loader có 3 test đạt và bộ đầy đủ có 6 test đạt (1,99 giây ở lần cuối). Bao phủ nhập đồng thời, dòng lặp hợp lệ, đổi snapshot, xung đột cùng SHA, sai header, thiếu dòng bị loại và rollback khi ghi metadata lỗi sau khi đã ghi dòng. `python -m pip check` đạt. Dùng `.venv\Scripts\python.exe` cho các lệnh Python trên Windows.
- **Phạm vi bằng chứng.** Đây là demo kỹ thuật trên lịch sử UCI. Chưa đo tính hữu ích với khách hàng, thời gian làm báo cáo hoặc ROI. Kiểm tra cohort chỉ có thể dựa trên khách đã định danh. Kỳ cuối tháng 12/2011 là kỳ chưa đầy đủ.

## Thay đổi và bàn giao

- `compose.yaml`, `.env.example`, `requirements.txt`, `sql/001_historical.sql`, `sql/002_historical_snapshots.sql` thiết lập DB local và view snapshot. `retailops/load.py`, `retailops/profile.py`, `tests/test_load.py` triển khai nhập, đối soát và kiểm thử. [README](../README.md#day-1-trên-windows) có lệnh tái lập.
- Đầu phiên, GitHub `main` và local cùng ở `f86bd38`. Dataset, mật khẩu local và môi trường Python thuộc phần bị Git ignore.
- Day 1 không có blocker. Bước kế tiếp là Day 2, ưu tiên FastAPI KPI/trends và luồng dashboard theo kỳ trên snapshot hoạt động. Đối chiếu kết quả API với SQL và hiển thị ngày chốt dữ liệu, kỳ thiếu và hành động điều tra.
