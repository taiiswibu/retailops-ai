# Progress / handoff — 2026-12-04

## Day 3 · Master Workflow và màn hình báo cáo

- Quyết định nghiệp vụ: Sales Manager chọn việc điều tra và kiểm tra trước khi gửi. Admin/AI Ops dùng kết quả local để ưu tiên vấn đề. Baseline là SQL/Python và template. Tiêu chí là kỳ/SHA/GBP khớp nguồn và đúng một lượt gửi cho mỗi phiên bản. [Canvas, hợp đồng và cách chạy](DAY3_AUTOMATION.md#retailops-ai--master-automation).
- Sửa lỗi trang trắng báo cáo Admin do React render bản đồ lý do loại dòng như văn bản. Edge xác minh hiển thị 370 dòng bị loại, mở Sales, trình duyệt, duyệt và thấy trạng thái gửi mock tự động. Gọi lại webhook không tạo thêm audit gửi thành công.
- n8n 2.50.7 chạy Master từ dữ liệu UCI qua gate chất lượng, nhánh template, merge, đối soát, lưu ba bản nháp và audit. Export sáu workflow trước khi chuyển đổi. Master là workflow duy nhất được publish và chỉ có trigger tay cùng webhook. WF10 xử lý lỗi n8n.
- Telegram: chế độ local đã chuyển sang gửi thật theo yêu cầu. Một báo cáo Sales thử đã được duyệt và trả message ID thật. Ảnh canvas và executions chụp từ n8n đang chạy, lưu local. n8n cô lập dùng Gemini giả lập để xác nhận AI Agent gọi công cụ Decision Center trên FastAPI và trả ID qua Structured Output Parser. Chưa gọi Gemini hoặc Groq thật vì quota theo tài khoản chưa xác minh.
- Hồi quy: pytest với PostgreSQL thật có 14 test đạt, gồm phiên bản cũ, concurrent delivery, ID Agent sai và snapshot/digest thay đổi. TypeScript và Vite build đạt. Đối soát lại 1.067.001 dòng hợp lệ. Đầu việc còn lại là đo thời gian duyệt/nghiệp vụ với người dùng và xác nhận quota trước khi bật LLM live.

## Day 3 · Báo cáo có duyệt chạy local

- Sales Manager dùng báo cáo lịch sử để chọn biến động cần điều tra. Người duyệt dùng bằng chứng và lịch sử đúng phiên bản trước khi cho gửi. Admin và AI Ops dùng log thật để chọn lỗi cần ưu tiên. Personas là giả định. [Decision card và quy trình đo](DAY3_AUTOMATION.md).
- Compose chạy n8n 2.50.7 cùng FastAPI và PostgreSQL hiện có. WF04–WF08 đã chạy tay qua n8n. WF10 có kiểm tra đường ghi log thủ công. Lịch 08:00, 08:15, 17:00 đang tắt. Edge tạo báo cáo phiên bản 2, sửa, duyệt, xếp hàng, xác minh gửi mock và kiểm tra khung 390 px.
- pytest với PostgreSQL xác minh Day 1–3. load --check khớp 1.067.001 dòng hợp lệ và 370 dòng loại. verify_analytics khớp năm KPI bằng SQL độc lập trên hai lát cắt và khớp RFM. npm run check, npm run build, pip check chạy thành công.
- Ba lượt tạo template trên kỳ tháng 11/2011 mất 1.772, 1.523 và 1.481 ms, khớp 5/5 KPI với API Day 2. Thao tác và thời gian người duyệt đang chờ thử nghiệm với người dùng. Mock kiểm tra provider và Telegram. Catalog provider live có phản hồi, chưa xác minh mức miễn phí để thử sinh nội dung. Telegram live chờ chat ID riêng. Chưa có số token hoặc chi phí live.
- Thay đổi ở compose.automation.yaml, Dockerfile.automation, workflows/, sql/003_automation.sql, retailops/automation/, frontend/src/, tests/ và tài liệu. Bước tiếp theo trong phạm vi Day 3 là kiểm tra một tin Telegram riêng sau khi có chat ID, xác minh quota nếu bật LLM và lấy số đo so sánh thủ công bằng biểu mẫu. Chưa bắt đầu Day 4.


## Day 2 · Gate đạt trên máy local

- Sales so sánh kỳ và chọn mã cần điều tra. Admin kiểm tra snapshot và độ phủ. Các persona vẫn là giả định. Day 2 tái sử dụng psycopg và view Day 1 với transaction chỉ đọc, chưa cần ORM, migration hoặc index mới.
- `python -m retailops.verify_analytics` đối chiếu 5 KPI ở 2 lát cắt dữ liệu thật, gồm toàn bộ snapshot và UK tháng 11/2011. 11 tuyến và OpenAPI trả HTTP 200. Đo một lượt local, KPI mặc định 190 ms, so sánh 236 ms, chất lượng 662 ms.
- `python -m pytest -q` với PostgreSQL bật có 7 test đạt. Backend nằm trong `retailops/api/`, kiểm chứng SQL trong `retailops/verify_analytics.py`, API contract trong [docs/API.md](API.md).
- Dashboard React trong `frontend/` đã build thành công bằng `npm run build`. Playwright Edge trên preview xác minh dữ liệu thật, lọc UK tháng 12/2011, nhãn kỳ thiếu và mở từ danh sách hủy đến xu hướng mã 23843. Bộ lọc thị trường không tồn tại cho trạng thái trống, giả lập HTTP 503 cho trạng thái lỗi. Khung 390 px trên trang chất lượng không tràn ngang. Ảnh desktop local ở `output/playwright/day2-dashboard.png`.
- Planning dùng dự báo sale 7 ngày từ mốc lịch sử để xem lại kế hoạch. `python -m retailops.train_forecast` chạy 2,88 giây khi giới hạn OpenBLAS một luồng. Ridge đạt WAPE 34,95% trên 46 ngày validation và 23,40% trên 48 ngày test. Seasonal naive lần lượt 44,08% và 26,14%. Lần tính lại khớp dự báo, metrics và tham số artifact local. [Phương pháp, sai số và giới hạn](DAY2_FORECAST.md).
- `python -m pytest tests/test_forecast.py -q` có 3 test đạt. HTTP thật xác minh hai tuyến ML cùng SHA với snapshot, trả 7 mốc dự báo và 56 mốc test. Bản preview hiển thị biểu đồ, so sánh mô hình và một ngày thiếu dự báo trên Edge. Ảnh local ở `output/playwright/day2-forecast.png`.
- **Decision Center và RFM.** `python -m retailops.verify_analytics` khớp SQL cho 4.297 khách và 395.084 dòng sale có mã trong kỳ 12 tháng, cùng tổng GBP. Mã hủy đứng đầu trong kỳ mặc định là AMAZONFEE, 14.163,40 GBP. Decision Center trả HTTP 200 trong 1,24 giây ở một lượt local. Edge mở đúng mã từ thẻ quyết định, hiển thị RFM và không tràn ngang ở 390 px. Ảnh local ở `output/playwright/day2-decisions.png` và `output/playwright/day2-mobile.png`. [Decision card, công thức và giới hạn](DAY2_BUSINESS_INTELLIGENCE.md).
- **Hồi quy cuối.** `python -m pytest -q` với PostgreSQL bật và một luồng OpenBLAS có 11 test đạt trong 10,98 giây, gồm toàn bộ 6 test Day 1. `npm run check`, `npm run build` và `python -m pip check` đạt. `python -m retailops.load --check` vẫn đối soát 1.067.001 dòng hợp lệ, 370 dòng bị loại và đúng tổng GBP trước Day 2. PostgreSQL healthy, Swagger và Vite proxy truy cập được.
- **Bàn giao.** Day 2 không có blocker. Chỉ có phép đo kỹ thuật local, fixture tổng hợp và kiểm thử trình duyệt, trong đó lỗi HTTP 503 được mô phỏng. Chưa đo thời gian tiết kiệm hoặc ROI. Bước sau theo roadmap là Day 3, dùng `/api/v1/decisions` và KPI snapshot để tạo báo cáo Sales có duyệt phiên bản. Trạng thái Day 3 ở đầu trang.

## Day 1 · Gate đạt trên máy local

- **Quyết định.** Admin dùng đối soát để quyết định phát hành snapshot. Sales dùng chỉ số lịch sử để chọn biến động cần kiểm tra. Baseline là SQL và Python, với tiêu chí số đếm/tổng GBP khớp và nhập lại thêm 0 dòng. [Decision card, KPI và giới hạn](DAY1_DATA_QUALITY.md).
- **Local, dữ liệu thật.** Manifest do người dùng chạy trước handoff đã được xác minh lại từ workbook SHA-256, hai CSV và PostgreSQL. Không tải lại hoặc thay đổi workbook. 1.067.371 dòng nguồn = 1.067.001 hợp lệ + 370 bị loại. Sale 20.948.700,248 GBP, cancellation −1.517.186,41 GBP, adjustment 0 GBP, ròng tạm tính 19.431.513,838 GBP.
- **Local, PostgreSQL 16.16 / Docker Compose 2.32.4.** `docker compose up -d --wait` báo healthy, bind `127.0.0.1:55432`. `python -m retailops.profile` xác minh checksum và đọc CSV. `python -m retailops.load` lần đầu +1.067.001/+370 trong 36,72 giây, lần hai +0/+0 trong 14,46 giây. `python -m retailops.load --check` đối soát snapshot hiện hành trong 1,96 giây. 242.637 dòng thiếu mã khách, 4.382 dòng thiếu mô tả.
- **Fixture tổng hợp trên PostgreSQL thật.** `python -m pytest -q` trước thay đổi có 3 test đạt. Với `RETAILOPS_TEST_POSTGRES=1`, test loader có 3 test đạt và bộ đầy đủ có 6 test đạt (1,99 giây ở lần cuối). Bao phủ nhập đồng thời, dòng lặp hợp lệ, đổi snapshot, xung đột cùng SHA, sai header, thiếu dòng bị loại và rollback khi ghi metadata lỗi sau khi đã ghi dòng. `python -m pip check` đạt. Dùng `.venv\Scripts\python.exe` cho các lệnh Python trên Windows.
- **Phạm vi bằng chứng.** Đây là demo kỹ thuật trên lịch sử UCI. Chưa đo tính hữu ích với khách hàng, thời gian làm báo cáo hoặc ROI. Kiểm tra cohort chỉ có thể dựa trên khách đã định danh. Kỳ cuối tháng 12/2011 là kỳ chưa đầy đủ.

## Thay đổi và bàn giao

- `compose.yaml`, `.env.example`, `requirements.txt`, `sql/001_historical.sql`, `sql/002_historical_snapshots.sql` thiết lập DB local và view snapshot. `retailops/load.py`, `retailops/profile.py`, `tests/test_load.py` triển khai nhập, đối soát và kiểm thử. [README](../README.md#day-1-trên-windows) có lệnh tái lập.
- Đầu phiên, GitHub `main` và local cùng ở `f86bd38`. Dataset, mật khẩu local và môi trường Python thuộc phần bị Git ignore.
- Handoff Day 1 lấy FastAPI KPI/trends và dashboard theo kỳ làm mốc tiếp theo. Kết quả Day 2 nằm ở đầu trang.
