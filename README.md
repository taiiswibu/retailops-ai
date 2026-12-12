# RetailOps AI

Nền tảng bán lẻ local-first cho siêu thị mini Việt Nam: khách tìm hàng và đặt COD; nhân viên xử lý đơn/kho; quản lý đọc báo cáo có nguồn, duyệt trước khi gửi. Đây là **portfolio MVP/DEMO**, chưa chứng nhận production hoặc xác thực nhu cầu với cửa hàng thật.

[Release V2 audit/checklist](docs/RELEASE_AUDIT_V2.md) · [Handoff](docs/PROGRESS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md) · [Release V1](docs/RELEASE_AUDIT.md)

[Nghiệm thu ngày 12/12/2026](docs/SYSTEM_ACCEPTANCE_2026-12-12.md): lô46 và lô4 đã được chủ dự án phê duyệt riêng và công bố LIVE, đạt **98/118 giá tham chiếu, 99/118 quy cách**, giữ nguyên **48 giá bán đã duyệt**. SQL/API khớp118SKU; 50giá bán mới chờ Admin, mọi SKU vẫn chờ chứng từ tồn kho. Còn20SKU chưa đủ bằng chứng giá; không coi nháp hoặc giá tham chiếu là giá bán.

![Storefront DEMO chụp bằng Edge trên Release V2](docs/release-v2/storefront.png)

## Người dùng và nghiệp vụ

| Persona giả định | Vấn đề | Quyết định/thao tác |
|---|---|---|
| Khách hàng | Khó biết giá, quy cách, hàng mua được | Tìm/lọc, so sánh có nguồn, giỏ, địa chỉ, COD, xem đơn của mình |
| Nhân viên bán hàng/kho | Đơn, nhập hàng và tồn khó đối soát | Xử lý trạng thái, nhận PO theo lô, FEFO, kiểm kê có chứng từ |
| Quản lý | Tổng hợp thủ công, nhầm tiền thu với giá trị đơn | SQL BI, duyệt giá/catalog/báo cáo theo phiên bản, xử lý chênh lệch |
| IT Operations | Khó gắn lỗi với lượt chạy | Health, QA cố định, incident có evidence, owner và bước tiếp |

Baseline là Python/SQL/rules và phê duyệt thủ công. LLM hỗ trợ chọn/giải thích bằng chứng; không tính KPI hoặc tự đặt giá/tồn. Chưa đo ROI, MTTR hay thời gian tiết kiệm tại cửa hàng thật.

## Kiến trúc và công nghệ

```mermaid
flowchart LR
  Users[Khách hàng / Nhân viên] --> UI[React / TypeScript / Vite]
  UI --> API[FastAPI modular monolith]
  API --> PG[(PostgreSQL)]
  Sources[UCI / OFF / Open Prices] --> ETL[Python ingestion / HTTPX / staging]
  ETL --> PG
  Master[n8n Master] --> API
  API --> Master
  Master --> Delivery[Outbox / Telegram mock có duyệt]
  OC[OpenClaw / 6 tool giới hạn] --> API
  API --> QA[Playwright / Edge / TEST riêng]
  API --> Models[Gemini / Groq / local fallback]
```

Python **3.12**, FastAPI/Pydantic, psycopg, PostgreSQL **16.16**; React **19.3.1**, TypeScript **7.0.2**, Vite **8.4.1**, Tailwind **4.3.5**, ECharts **6.1.0**. n8n **2.50.7**, native OpenClaw **2026.12.5**, Node **26.13.1**, Playwright **1.66.0-alpha-2026-11-18** với Edge. HTTPX/requests, openpyxl/Pillow xử lý nguồn/ảnh; scikit-learn phục vụ baseline dự báo CPU trong archive. Dependency pin trong requirements/npm lockfiles; không cloud trả phí.

[Architecture](docs/ARCHITECTURE.md) · [ERD](docs/DATA_MODEL.md) · [API](docs/API.md)

## Tính năng

- **Storefront:** tìm tên/SKU/barcode, danh mục/thương hiệu, chi tiết và nguồn ảnh, giỏ, tài khoản/địa chỉ, COD, lịch sử đơn theo chủ sở hữu.
- **Backoffice:** tám nhóm menu theo quyền thực tế. Dashboard tách giá trị đơn với tiền đã/chưa thu và việc cần xử lý; đơn có trạng thái, payment, delivery và audit; catalog hiển thị tên/ảnh/nguồn/revision; kho có supplier, PO, lô/hạn/FEFO, kiểm kê và ledger; khách hàng và báo cáo vận hành nằm trong cùng app.
- **Đơn/thanh toán:** state machine, báo/chấp nhận phí giao, giữ/nhả/xuất tồn và idempotency. Hoàn thành đơn chưa tự paid; COD cần chứng từ thu. VNPAY có adapter Sandbox/signature/reconciliation và mock tests, **chưa có merchant thật**.
- **AI Automation trong Backoffice:** Agent Center theo mục tiêu, Approval Center có nháp/sửa/nộp/duyệt/từ chối/giao, Workflow Center hiển thị Master thật và Monitoring/QA/Incident theo quyền. Tài khoản nhân viên, phân quyền, audit, approval gắn actor/version/digest/đích, outbox/checkpoint và đối soát kết quả gửi chưa rõ.

[Kho](docs/INVENTORY_MANAGEMENT.md) · [Checkout](docs/CHECKOUT.md) · [Payment](docs/PAYMENT.md) · [Staff](docs/STAFF_AUTHENTICATION.md)

## AI Agents

| Agent | Nguồn | Đầu ra và giới hạn |
|---|---|---|
| Shopping Assistant | Catalog/giá/tồn, KB, đơn của khách đã đăng nhập | Thẻ sản phẩm và nguồn; Gemini → Groq → local; từ chối ngoài quyền |
| Sales Agent | Đơn retail VND, kỳ và receipt | Tiền đã/chưa thu, finding/action/owner; không gọi tiền thu là doanh thu |
| Admin Agent | Catalog, kho, hạn và ledger | Công việc cần kiểm và khoảng trống dữ liệu |
| AI Ops Agent | Run/provider/token/fallback/error | Ưu tiên điều tra; không gọi mọi fallback là lỗi provider |
| Inventory Agent | SQL/rules tồn/lô/hạn | Nháp đề xuất cho quản lý duyệt |
| Browser QA / Incident | Kịch bản cố định, URL/revision/ảnh/log lọc | PASS/FAIL/BLOCKED, incident và retest; không tự sửa production |

Ba Reporting Agent chỉ chọn finding IDs hợp lệ; SQL/Python dựng số liệu từ evidence. Nháp phải trình/duyệt đúng phiên bản trước gửi; quota/fallback được ghi rõ.

[Shopping Assistant](docs/SHOPPING_ASSISTANT.md) · [Reporting Agents](docs/REPORTING_AGENTS.md)

[Ảnh nghiệm thu mới: cùng SKU DEMO từ Shopping vào giỏ](docs/acceptance-20261212/README.md), chụp Edge ngày12/12/2026. Giá/tồn trong ảnh là mô phỏng có nhãn DEMO.

## n8n Master và OpenClaw

Một Master **86 node** điều phối reporting, delivery, collection, inventory, QA và error monitoring. Bốn schedule **đều disabled**. Nhánh chạy tay/webhook có xác thực; Telegram DEMO chỉ mock. Native Agent/Model/Tool/Parser đi qua gateway chung giới hạn 12 request/giờ; OpenClaw thêm giới hạn 4/giờ, tính cả retry/loop. Webhook read-only đã chạy và replay idempotent; owner UI n8n vẫn cần quyền đăng nhập riêng.

OpenClaw thật chạy loopback **18789**, plugin ở `openclaw/retailops`. Chỉ sáu tool: health, n8n, report metadata, QA results, đề xuất incident, yêu cầu QA. Không cấp shell, SQL tùy ý, file/messaging/deploy cho model. n8n giữ vai trò điều phối. Groq và Gemini OpenClaw đã probe tool loop thật hai lượt; Gemini sau sửa signature đạt5.170token/2HTTP200. Reporting Gemini cũng chạy được qua Master.

[Master/outbox](docs/WORKFLOW_AUTOMATION.md) · [OpenClaw/QA/Incident](docs/OPENCLAW_OPERATIONS.md)

## Data Automation và dữ liệu

| Phạm vi | Nguồn và ý nghĩa |
|---|---|
| Historical/replay | UCI Online Retail II, GBP; SHA workbook + sheet + row, active snapshot, giữ lặp hợp lệ; loại China/Hong Kong/Macau theo cấu hình |
| Reference | 118 SKU Open Food Facts/Open Prices; license/attribution, barcode, ngày quan sát/provenance; giá tham chiếu không phải giá bán |
| LIVE retail | Đo 11/12/2026: 118 SKU, 48 giá bán duyệt; 0 đơn/movement/tồn đủ bán. Giá và tồn mới cần quyết định/chứng từ thật |
| DEMO | `retailops_demo`: metadata nguồn thật; **giá/tồn/PO/lô/đơn/COD mô phỏng**, banner rõ; không thu tiền thật |
| TEST/sandbox | Fixture tổng hợp riêng cho concurrency, lỗi và checkout; không customer export vào Git |

HTTPX collector có checkpoint/retry/dedup, ảnh Pillow/SHA → staging → duyệt/reject theo digest/base version → catalog. Crawl không đổi tồn, giá vốn hoặc giá bán. Chưa có feed Việt Nam đủ quyền/độ phủ; không dùng Olist. Quan sát giá cũ không phải giá thị trường hiện tại.

[Data Automation](docs/DATA_AUTOMATION.md) · [Nguồn và quyền](docs/DATA_SOURCES.md) · [DEMO](docs/DEMO_ENVIRONMENT.md)

[Nghiệm thu catalog và bán hàng](docs/CATALOG_SALES_READINESS.md): preview toàn bộ lô giá rồi xác nhận; import CSV theo PO đã duyệt, lỗi từng dòng, digest/replay và stock ledger. Mẫu chứng từ theo PO tải trong Backoffice → Kho → Đơn nhập. Giá tham chiếu chỉ là căn cứ; dữ liệu TEST không nhập vào LIVE. Checklist 118 SKU chờ chứng từ và blocker có owner giữ local trong `output/live-catalog-audit/readiness-after/`.

## Cài đặt và chạy

Windows PowerShell, Python3.12, Node26.13.1, Docker Desktop. Dùng venv hiện có; máy mới tạo bằng `py -3.12 -m venv .venv`:

```powershell
.venv/Scripts/python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix frontend
npm.cmd ci --prefix qa --ignore-scripts
# Chỉ copy khi chưa có .env, rồi tự đặt POSTGRES_PASSWORD local.
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose -p retailops_ai up -d db
```

Tại checkout cần chạy, chọn đúng commit hiện tại; `$root` chứa `.venv` và `.env`. Với worktree, trỏ `$root` về workspace chính:

```powershell
$root = (Get-Location).Path
$revision = git rev-parse HEAD
./scripts/demo.ps1 -Action init -Root $root -Revision $revision
./scripts/demo.ps1 -Action bootstrap -Root $root -Revision $revision
./scripts/demo.ps1 -Action start -Root $root -Revision $revision -NoBrowser
./scripts/demo.ps1 -Action status -Root $root -Revision $revision
```

Bootstrap hỏi mật khẩu ẩn cho `demo-admin`, không password mặc định. Máy mới có catalog trống; repo không chứa dataset/dump. Nhập và duyệt nguồn theo [catalog runbook](docs/OPERATING_CATALOG.md), rồi seed theo [DEMO runbook](docs/DEMO_ENVIRONMENT.md). Không tự tái tạo snapshot 118 SKU nếu nguồn chưa được nhập. [TEST fixture](docs/OPENCLAW_OPERATIONS.md#runbook) cho phép thử checkout riêng.

| Runtime DEMO trên máy bàn giao | Địa chỉ |
|---|---|
| Storefront / Admin | http://127.0.0.1:4180/#/store · http://127.0.0.1:4180/#/admin |
| FastAPI / OpenAPI | http://127.0.0.1:8016/docs |
| PostgreSQL | loopback55432, database DEMO/LIVE/TEST riêng |
| n8n | http://127.0.0.1:5683 — owner login BLOCKED |
| OpenClaw Gateway | http://127.0.0.1:18789/readyz — Control UI cần token local |

Launcher không tự cài n8n/LLM. Môi trường mới theo [Master](docs/WORKFLOW_AUTOMATION.md) và [OpenClaw](docs/OPENCLAW_OPERATIONS.md) runbook với volume/credential riêng. Ba script cá nhân start/stop/status không nằm trong Git. Launcher `-Action stop` chỉ dừng DEMO API/frontend; không reset owner hoặc xóa volume để chạy demo.

## Kết quả kiểm thử

**Nghiệm thu local 12/12/2026: 192/192 backend PASS trong 203,85 giây** trên PostgreSQL TEST riêng; frontend check/build, QA contracts5/5 và formatters6/6 đạt. Browser: Storefront DEMO26/26, Backoffice34/34, Automation10/10, historical6/6, TEST toàn app9/9 và luồng kho/giá/COD6nhóm đạt. Chuỗi DEMO cùng SKU đi từ supplier/PO/receipt tới Shopping, COD, ledger và báo cáo; Master73 tạo3nháp và Admin duyệt v1; OpenClaw QA/replay cùng drill lỗi TEST→incident→duyệt→retest đạt. Các tiền/giá vốn/tồn DEMO là mô phỏng; doanh thu kế toán giữ null khi thiếu chính sách. [Bảng nghiệm thu và blocker thực tế](docs/SYSTEM_ACCEPTANCE_2026-12-12.md).

[Review bảo mật](docs/SECURITY_ACCEPTANCE_2026-12-12.md): npm audit frontend/qa và OSV40package Python không có advisory match tại lượt chạy. Role API LIVE còn quyền DB rộng; phương án giới hạn đã thử trên TEST/rollback, chưa triển khai. Gemini native n8n thật đạt, Groq–OpenClaw đạt; bản sửa replay OpenClaw–Gemini đã qua regression và probe thật hai lượt/5.170token. Không coi đây là chứng nhận production.

Các số dưới đây giữ checkpoint Release V2 trước đó:

**Local Release V2: 122/122 backend PASS trong 215,15 giây** trên PostgreSQL TEST mới. Frontend typecheck/build và QA syntax/contract đạt. Edge thật: Storefront DEMO **26/26** không ghi dữ liệu; Backoffice **34/34**; AI Automation DEMO **10/10**, TEST **11/11**; lịch sử UCI Sales/RFM/forecast/quality **6/6** desktop/mobile; TEST kho browser **7/7** từ supplier tới receipt/ledger; QA runner TEST **9/9** sau fault và retest. Checkout, COD và nhân viên ghi chứng từ chỉ chạy TEST. Đây là phép đo kỹ thuật theo fixture, không phải kết quả vận hành cửa hàng.

Master webhook read-only execution68/69 replay,70 sau publish và71 trên code Release V2 đạt 8 PASS/COD BLOCKED, 8 bảng DEMO bất biến. OpenClaw Gateway 4 tool đọc200/11 tool ngoài allowlist404; Groq tool loop thật thành công, Gemini multi-turn ở checkpoint Release V2 bị BLOCKED; probe mới12/12 sau sửa đã đạt. Frontend main chunk giảm 625,46→61,83 kB bằng lazy route; npm audit frontend/QA tại lượt kiểm tra không báo vulnerability. [Bảng bằng chứng, giới hạn và lỗi đã sửa](docs/RELEASE_AUDIT_V2.md).

```powershell
# Cấu hình PGHOST=127.0.0.1, PGPORT, PGUSER, PGPASSWORD trong môi trường local.
# Không ghi password vào Git. Chọn tên TEST mới, chưa tồn tại.
$env:PGDATABASE = 'retailops_test_my_release'
.venv/Scripts/python.exe scripts/test_suite.py
npm.cmd run check --prefix frontend
npm.cmd run build --prefix frontend
npm.cmd run check --prefix qa
.venv/Scripts/python.exe -m pip check
```

Runner giữ TEST DB để đối chiếu. [CI](.github/workflows/release.yml) dùng PostgreSQL độc lập, Python3.12 và npm lockfiles, không API key/dữ liệu khách hàng. Kết quả local không thay thế CI; trạng thái remote ở [release audit V2](docs/RELEASE_AUDIT_V2.md).

## Ảnh thật đã che dữ liệu riêng

| Luồng | Bằng chứng Edge |
|---|---|
| Storefront | [Danh mục](docs/release-v2/storefront.png) · [Giỏ](docs/release-v2/cart.png) · [Mobile](docs/release-v2/storefront-mobile.png) |
| Backoffice | [Dashboard](docs/release-v2/dashboard.png) · [Kho](docs/release-v2/inventory.png) · [Nhập hàng TEST](docs/release-v2/purchase-test.png) |
| Báo cáo có nguồn | [Sales UCI](docs/release-v2/history-sales.png) · [RFM](docs/release-v2/history-rfm.png) · [Forecast](docs/release-v2/history-forecast.png) |
| AI Automation | [Agent Center](docs/release-v2/agents.png) · [Approval](docs/release-v2/approval.png) · [Master](docs/release-v2/workflow.png) · [Monitoring](docs/release-v2/monitoring.png) |

Không dựng ảnh/canvas giả. Canvas n8n và Control UI OpenClaw chưa nghiệm thu có quyền; Gateway health/tool được kiểm độc lập.

## Giới hạn và hướng phát triển

Catalog Standardization còn BLOCKED: nhãn Milo chưa chứng minh tên đề xuất “bột”, nên review 40 SKU/23 giá DEMO vẫn draft, chưa có completeness sau công bố. Owner UI n8n chưa nghiệm thu đăng nhập; Gemini OpenClaw đã đạt probe mới12/12; merchant VNPAY Sandbox/HTTPS, Telegram thật và lịch cần quyền/cấu hình riêng. [Bằng chứng catalog](docs/PORTFOLIO_V2.md) · [Portfolio pitch và câu hỏi phỏng vấn](docs/PORTFOLIO_PITCH_V2.md).

Trước pilot: feed có quyền, chứng từ nhập/giá bán thực, phỏng vấn/đo tác vụ tại cửa hàng; xác nhận kế toán/thuế/giao/hoàn, backup/restore và vận hành. Không suy diễn số mô phỏng thành doanh thu/lợi nhuận/hiệu quả khách hàng. Chưa audit bảo mật, tải lớn hoặc accessibility toàn diện; không triển khai production trong milestone này.
