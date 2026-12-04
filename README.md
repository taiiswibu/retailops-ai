# RetailOps AI | Phase 1 — Data foundation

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
