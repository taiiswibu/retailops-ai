# RetailOps AI · Phân tích bán lẻ lịch sử

Source: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D (CC BY 4.0).

## Day 1 trên Windows

Cần Python 3.12 và Docker Desktop. Dùng lại `.venv` và dữ liệu local nếu đã có.

```powershell
if (!(Test-Path .venv)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path data/processed/manifest.json)) { .\.venv\Scripts\python.exe -m retailops.ingest }
.\.venv\Scripts\python.exe -m retailops.profile
```

If download fails, download the official workbook from https://archive.ics.uci.edu/dataset/502/online_retail%2Bii and run:

```powershell
.\.venv\Scripts\python.exe -m retailops.ingest --workbook "D:\path\online_retail_II.xlsx"
```

Outputs: `data/processed/transactions.csv`, `rejected.csv` (row locations and reasons), `manifest.json` (audit counts, SHA256, signed amounts). The original workbook is never modified; the processed output excludes the configured country labels (China, Hong Kong, Macau and variants), if present. The archive is the original unfiltered UK retailer dataset. Review the country coverage before business use.

Missing customers and descriptions are retained, negative adjustments kept separate from cancellations. Zero price classified as adjustment. Apparent duplicate rows retained with stable source identity because there is no line identifier in the original. Review non-merchandise stock codes and abnormal prices before producing official KPIs. The dataset is historical; no live transactions claimed.

Nếu chưa có `.env`, tạo từ `.env.example` rồi thay giá trị mẫu bằng mật khẩu local chỉ gồm chữ và số. Giữ mật khẩu đã đặt cho volume PostgreSQL đang dùng. Nếu đổi cổng trong `.env`, đặt cùng giá trị cho `$env:PGPORT` trước khi chạy Python.

```powershell
docker compose up -d --wait
$env:PGPASSWORD = (Get-Content -LiteralPath .env | Where-Object { $_ -like 'POSTGRES_PASSWORD=*' }).Split('=', 2)[1]
.\.venv\Scripts\python.exe -m retailops.load
.\.venv\Scripts\python.exe -m retailops.load
.\.venv\Scripts\python.exe -m retailops.load --check
$env:RETAILOPS_TEST_POSTGRES = '1'
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:PGPASSWORD, Env:RETAILOPS_TEST_POSTGRES
```

PostgreSQL mở tại `127.0.0.1:55432` theo mặc định và lưu dữ liệu trong volume Compose. Lần nhập thứ hai phải báo 0 dòng mới. `--check` truy vấn snapshot đang hoạt động. Truy vấn nghiệp vụ qua `historical.active_transaction_lines`; dùng `historical.active_rejected_rows` để đối soát dòng lỗi. Test tích hợp mặc định được bỏ qua và khi bật sẽ tạo cơ sở dữ liệu tạm riêng.

Nếu dùng workbook ở đường dẫn khác, truyền cùng đường dẫn cho `retailops.profile --workbook`. Xem [báo cáo chất lượng Day 1](docs/DAY1_DATA_QUALITY.md) để biết KPI được dùng, cách diễn giải và số đo trên dữ liệu lịch sử.

## Day 2 trên Windows

Cần Node.js tương thích Vite (đã thử với Node 26.13.1), PostgreSQL đang chạy và snapshot Day 1 đã nhập. Ở cửa sổ PowerShell thứ nhất, từ thư mục dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PGPASSWORD = (Get-Content -LiteralPath .env | Where-Object { $_ -like 'POSTGRES_PASSWORD=*' }).Split('=', 2)[1]
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -m retailops.train_forecast
.\.venv\Scripts\python.exe -m uvicorn retailops.api.app:app --host 127.0.0.1 --port 8000
```

Ở cửa sổ thứ hai:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Mở dashboard tại `http://127.0.0.1:5173` và Swagger tại `http://127.0.0.1:8000/docs`. Chạy `npm run build` để kiểm tra TypeScript và tạo bản build. Từ thư mục dự án, dùng `.\.venv\Scripts\python.exe -m retailops.verify_analytics` khi API đang chạy và biến PostgreSQL đã được đặt để đối chứng KPI. [Hợp đồng API](docs/API.md).

Luồng demo: mở Tổng quan, chọn tháng 12/2011 để xem nhãn kỳ thiếu, rồi vào Quyết định và mở mã hủy hoặc ngày bất thường để điều tra. Tab Dự báo hiển thị kiểm định lịch sử. Xem [decision card và hợp đồng nghiệp vụ](docs/DAY2_BUSINESS_INTELLIGENCE.md), [kết quả forecast](docs/DAY2_FORECAST.md) và [bàn giao kiểm thử](docs/PROGRESS.md).

## Day 3 trên Windows

Automation mở rộng dashboard Day 2 bằng các báo cáo Sales, Admin, AI Ops và luồng duyệt theo phiên bản. n8n dùng chung PostgreSQL hiện có qua FastAPI, còn UI và n8n chạy trên các cổng loopback. Mặc định báo cáo dùng template local và gửi mock. Mở **RetailOps AI — Master Automation** trong n8n để tạo ba bản nháp, rồi duyệt và gửi từ tab Automation của web.

[Thiết lập, chạy thử, kiểm thử và đo giá trị](docs/DAY3_AUTOMATION.md) · [Hợp đồng API](docs/API.md) · [Ảnh luồng duyệt thật trên Edge](docs/day3-approval.png)

## Day 4 trên Windows

RetailOps Store có catalog từ UCI Online Retail II, giỏ, đơn thử, tài khoản và hỗ trợ có nguồn. Nhân viên dùng cùng backend để quản lý đơn, yêu cầu hỗ trợ, chính sách và Sandbox Analytics. Snapshot UCI và số liệu sandbox hiển thị ở hai khu vực riêng.

Từ thư mục chính đã cấu hình, chạy `.\start.ps1`, `.\status.ps1` hoặc `.\stop.ps1`. Các script cá nhân nằm ngoài Git. Mở Storefront ở http://127.0.0.1:4173/#/store và quản trị ở http://127.0.0.1:4173/#/commerce-admin. Nhân viên dùng mã Admin hoặc Manager hiện có. Dùng `.\start.ps1 -MockTelegram` cho lần hồi quy có thử gửi báo cáo.

[Chạy, kiến trúc và quyết định nghiệp vụ](docs/DAY4_COMMERCE.md) · [API](docs/API.md#day-4--sandbox-commerce) · [Kiểm thử và ảnh Edge/n8n](docs/DAY4_TEST_RESULTS.md) · [Đánh giá Support Agent](docs/DAY4_SUPPORT_EVALUATION.md)

## Day 4.1 · Catalog dữ liệu thật

Storefront mặc định dùng bản nguồn mở sau khi Admin duyệt. Catalog lấy tên, ảnh, thương hiệu và quy cách có trên Open Food Facts. Giá VND chỉ hiển thị khi có quan sát Open Prices ghép đúng barcode tại Việt Nam. Checkout yêu cầu quan sát trong 90 ngày.

Dùng ba script cá nhân ở thư mục chính để chạy, kiểm tra hoặc dừng stack. Mở **Nhân viên → Dữ liệu sản phẩm** để chạy job, xem chất lượng, duyệt catalog hoặc quay về UCI. Lịch n8n chưa bật.

[Khảo sát nguồn, cách chạy và số liệu pilot](docs/DAY4_REAL_DATA.md) · [API](docs/API.md#day-41--catalog-mở)
