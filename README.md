# RetailOps AI

Nền tảng bán lẻ local-first cho siêu thị mini Việt Nam: khách tìm hàng và đặt COD; nhân viên xử lý đơn/kho; quản lý đọc báo cáo có nguồn, duyệt trước khi gửi. Đây là **portfolio MVP/DEMO**, chưa chứng nhận production hoặc xác thực nhu cầu với cửa hàng thật.

[Release audit/checklist](docs/RELEASE_AUDIT.md) · [Handoff](docs/PROGRESS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md)

![Storefront DEMO chụp bằng Edge](docs/release/storefront.png)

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
- **Admin:** Dashboard/BI, catalog/giá có phiên bản, nhà cung cấp, PO/nhận hàng, lô/hạn/FEFO, giữ hàng có TTL, kiểm kê có duyệt và stock ledger.
- **Đơn/thanh toán:** state machine, báo/chấp nhận phí giao, giữ/nhả/xuất tồn và idempotency. Hoàn thành đơn chưa tự paid; COD cần chứng từ thu. VNPAY có adapter Sandbox/signature/reconciliation và mock tests, **chưa có merchant thật**.
- **Quản trị:** tài khoản nhân viên, phân quyền, audit, approval gắn actor/version/digest/đích, outbox/checkpoint và đối soát kết quả gửi chưa rõ.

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

## n8n Master và OpenClaw

Một Master **84 node** điều phối reporting, delivery, collection, inventory, QA và error monitoring. Ba schedule **đều disabled**. Nhánh chạy tay/webhook có xác thực; Telegram DEMO chỉ mock. Native Agent/Model/Tool/Parser đi qua gateway chung giới hạn 12 request/giờ; OpenClaw thêm giới hạn 4/giờ, tính cả retry/loop.

OpenClaw thật chạy loopback **18789**, plugin ở `openclaw/retailops`. Chỉ sáu tool: health, n8n, report metadata, QA results, đề xuất incident, yêu cầu QA. Không cấp shell, SQL tùy ý, file/messaging/deploy cho model. n8n giữ vai trò điều phối. Groq/tool path có bằng chứng handoff; Gemini OpenClaw multi-turn còn **BLOCKED** sau retest deadline, độc lập với Reporting Gemini đã chạy được.

[Master/outbox](docs/WORKFLOW_AUTOMATION.md) · [OpenClaw/QA/Incident](docs/OPENCLAW_OPERATIONS.md)

## Data Automation và dữ liệu

| Phạm vi | Nguồn và ý nghĩa |
|---|---|
| Historical/replay | UCI Online Retail II, GBP; SHA workbook + sheet + row, active snapshot, giữ lặp hợp lệ; loại China/Hong Kong/Macau theo cấu hình |
| Reference | 118 SKU Open Food Facts/Open Prices; license/attribution, barcode, ngày quan sát/provenance; giá tham chiếu không phải giá bán |
| LIVE retail | Chứng từ nghiệp vụ được xác nhận; hiện 0 đơn/movement/giá bán, chưa có hàng đủ điều kiện bán |
| DEMO | `retailops_demo`: metadata nguồn thật; **giá/tồn/PO/lô/đơn/COD mô phỏng**, banner rõ; không thu tiền thật |
| TEST/sandbox | Fixture tổng hợp riêng cho concurrency, lỗi và checkout; không customer export vào Git |

HTTPX collector có checkpoint/retry/dedup, ảnh Pillow/SHA → staging → duyệt/reject theo digest/base version → catalog. Crawl không đổi tồn, giá vốn hoặc giá bán. Chưa có feed Việt Nam đủ quyền/độ phủ; không dùng Olist. Quan sát giá cũ không phải giá thị trường hiện tại.

[Data Automation](docs/DATA_AUTOMATION.md) · [Nguồn và quyền](docs/DATA_SOURCES.md) · [DEMO](docs/DEMO_ENVIRONMENT.md)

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

Tại checkout nhánh release, `$root` chứa `.venv` và `.env`; với worktree, trỏ về workspace chính:

```powershell
$root = (Get-Location).Path
./scripts/demo.ps1 -Action init -Root $root -Revision release/portfolio-v1
./scripts/demo.ps1 -Action bootstrap -Root $root -Revision release/portfolio-v1
./scripts/demo.ps1 -Action start -Root $root -Revision release/portfolio-v1 -NoBrowser
./scripts/demo.ps1 -Action status -Root $root -Revision release/portfolio-v1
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

**Local: 94 passed / 184,42 giây, 0 skipped**, PostgreSQL TEST riêng; provider/network/Telegram mock trong suite. Edge thật: **37 PASS / 2 BLOCKED** trên Storefront + 32 trang Admin + QA panel; TEST regression **9/9 PASS**, thêm checkout → staff hoàn thành → chứng từ COD → guest denial đạt. Mobile390px, không pageerror/HTTP5xx trong lượt quét. Đây là số đo kỹ thuật trên kịch bản cố định.

Master execution52 tạo ba nháp: Sales Gemini, Admin/AI Ops fallback local. Browser sửa/duyệt/gửi mock cả ba, kiểm replay/sai version/digest; OpenClaw6tool200/11deny404; SQL đối soát khớp. TypeScript/build/QA syntax/pip check đạt; npm audit frontend/QA không báo vulnerability ở lượt audit. Bundle571,79kB còn warning >500kB.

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

Runner giữ TEST DB để đối chiếu. [CI](.github/workflows/release.yml) dùng PostgreSQL độc lập, Python3.12 và npm lockfiles, không API key/dữ liệu khách hàng. Trạng thái remote và lệnh/bằng chứng ở [release audit](docs/RELEASE_AUDIT.md); kết quả local không thay thế CI.

## Ảnh thật đã che dữ liệu riêng

| Luồng | Bằng chứng Edge |
|---|---|
| Sản phẩm/checkout | [Sản phẩm](docs/release/product.png) · [Giỏ DEMO](docs/release/checkout.png) · [Checkout TEST](docs/release/checkout-test.png) |
| Quản lý | [Dashboard](docs/release/dashboard.png) · [Đơn hàng](docs/release/orders.png) |
| AI/phê duyệt | [Chatbot](docs/release/chatbot.png) · [Agent Center](docs/release/agents.png) · [Approval](docs/release/approvals.png) |
| Automation | [Workflow Center](docs/release/workflows.png) · [QA/Incident + OpenClaw health](docs/release/qa-incident.png) · [n8n Sign in BLOCKED](docs/release/n8n-signin.png) |

Không dựng ảnh/canvas giả. Canvas n8n và Control UI OpenClaw chưa nghiệm thu có quyền; Gateway health/tool được kiểm độc lập.

## Giới hạn và hướng phát triển

Blocker: owner n8n, Gemini OpenClaw multi-turn, merchant VNPAY Sandbox/HTTPS. Chưa Telegram thật hoặc schedule được phép. [Khôi phục n8n chính thức](docs/RELEASE_AUDIT.md#khôi-phục-quyền-n8n) cần chủ máy xử lý, chưa reset.

Trước pilot: feed có quyền, chứng từ nhập/giá bán thực, phỏng vấn/đo tác vụ tại cửa hàng; xác nhận kế toán/thuế/giao/hoàn, backup/restore và vận hành. Không suy diễn số mô phỏng thành doanh thu/lợi nhuận/hiệu quả khách hàng. Chưa audit bảo mật, tải lớn hoặc accessibility toàn diện; không triển khai production trong milestone này.
