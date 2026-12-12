# RetailOps AI

Nền tảng quản lý siêu thị mini và thương mại điện tử local-first phục vụ **portfolio Data/AI Engineering, không kinh doanh thật**. **LIVE ONLY:** một workspace, một PostgreSQL instance, một n8n Master và một native OpenClaw gateway. LIVE là bản chính thức duy nhất; dữ liệu nghiệp vụ hiện được gắn nhãn **PORTFOLIO · MÔ PHỎNG** và không chứng nhận production.

[Progress và checkpoint](docs/PROGRESS.md) · [Quy tắc](AGENTS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md)

## Chạy trên máy đã cấu hình

Trong workspace chính, dùng Python 3.12/venv, Node và Docker Desktop hiện có:

```powershell
.\start.ps1
.\status.ps1
.\stop.ps1
```

Ba launcher giữ **local, không commit**, mặc định source HEAD hiện tại và LIVE. Start kiểm Git/source hash, credential/volume hiện hành, loopback và chủ tiến trình; build frontend rồi khởi động các dịch vụ. Không tự tạo chứng từ, bật schedule hoặc gửi Telegram. Stop dừng đúng dịch vụ/worker/gateway, giữ volumes và lịch sử. Workspace phải sạch trước start; status/stop dùng được khi có thay đổi source.

| Dịch vụ | LIVE loopback |
|---|---|
| Storefront / Admin | http://127.0.0.1:4173/#/store · http://127.0.0.1:4173/#/admin |
| FastAPI / OpenAPI | http://127.0.0.1:8000/docs |
| PostgreSQL | 127.0.0.1:55432, database `retailops` |
| n8n Master | http://127.0.0.1:5678 |
| OpenClaw | http://127.0.0.1:18789/readyz |

Máy mới: tạo `.env` từ `.env.example` khi chưa có, tự đặt credential local, cài requirements/npm lockfile và bootstrap staff theo [runbook](docs/STAFF_AUTHENTICATION.md). Không ghi đè key n8n hoặc volume đang dùng. Không khởi tạo lại catalog nếu chưa có nguồn hợp lệ. Launcher cá nhân không đóng gói trong repo; cấu hình chuẩn ở [compose.yaml](compose.yaml) và [compose.automation.yaml](compose.automation.yaml).

## Kiến trúc và chức năng

Modular monolith Python/FastAPI/Pydantic, PostgreSQL; React/TypeScript/Vite/Tailwind/ECharts; HTTPX và SQL/Python ingestion. Giữ Docker Desktop/WSL2, Playwright/Edge, GitHub Actions, Gemini → Groq → local fallback. Không thêm cloud hoặc agent framework.

- Storefront: tìm/lọc, ảnh/nguồn, giá bán tách tham chiếu, tài khoản/địa chỉ, giỏ, COD và đơn theo chủ sở hữu.
- Backoffice: supplier → PO → submit/approve → receipt CSV/preview/confirm → lot/FEFO → ledger/balance → reserve/release → đơn/giao/COD. Có kiểm kê, điều chỉnh có chứng từ, customer management và báo cáo có RBAC.
- Giá bán lô: chọn SKU, chỉnh nháp, nhập bằng chứng/lý do, preview rồi Admin xác nhận đúng revision. Không tự chuyển giá tham chiếu thành giá bán.
- Shopping: tám skill conversation, product_advisor, product_search, comparison, budget_planner, cart_assistant, order_support, store_policy; đọc LIVE, giữ local fast path/quota, không mutation trái quyền.
- Sales/Inventory/Admin/AI Operations: SQL/Python tính số liệu; LLM chọn/giải thích evidence. Approval gắn actor/version/digest/đích; outbox/retry/idempotency giữ nguyên. Tiền COD đã thu không tự là doanh thu kế toán.
- Historical: UCI Online Retail II, **1.067.001 dòng giao dịch** ở checkpoint trước; GBP, active snapshot và provenance riêng. Sales/RFM/segmentation/forecast/product analytics trong hệ thống chính, không dùng làm giá VND.

[Kiến trúc](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Kho](docs/INVENTORY_MANAGEMENT.md) · [Checkout](docs/CHECKOUT.md) · [Shopping](docs/SHOPPING_ASSISTANT.md)

## Catalog và mở bán

Đo trực tiếp 12/12/2026: **118 SKU, 98 giá tham chiếu, 98 giá bán duyệt, 99 quy cách, 102 ảnh, 115 tên Việt, 116 thương hiệu, 113 danh mục**. Võ Văn Tài đã duyệt 50 giá theo artifact/digest riêng, bảo toàn 48 giá cũ; backup/restore và replay trên TEST đạt trước khi ghi LIVE. Tea+ barcode `8934588870552`, revision 4, giá bán **10.600 VND**, khớp SQL/API/proxy và Edge. Barcode Tea+ khác giữ riêng.

**0 SKU có tồn đủ bán.** Chỉ mua được khi có revision công bố, giá bán hợp lệ và tồn khả dụng. Không tạo tồn/giá vốn/chứng từ/giao dịch giả LIVE. Còn 20 SKU thiếu bằng chứng giá, 19 quy cách, 16 ảnh và một số metadata; không còn lô giá đã đủ tham chiếu chờ duyệt. Danh sách có owner/nguồn giữ trong ignored `output/live-catalog-audit/`.

Admin mở **Kho → Nhà cung cấp/Đơn nhập**: lập supplier/mapping và PO theo nguồn dữ liệu đã gắn nhãn, trình/duyệt, tải mẫu CSV của PO, nhập mã lô/hạn/số nhận/giá vốn đúng đơn vị, preview rồi xác nhận. Kiểm ledger và số khả dụng sau nhận. Duyệt giá không tạo tồn. [Hướng dẫn CSV và giá lô](docs/CATALOG_SALES_READINESS.md).

Nhập hàng loạt trực tiếp trên **Admin → Kho → Đơn nhập** (`http://127.0.0.1:4173/#/admin/purchases`): tải Excel chứa SKU LIVE, upload Excel/CSV hoặc sửa ngay trên bảng; chọn các dòng hợp lệ, tạo PO (tự chia tối đa 100 SKU), trình/duyệt, nhập thực nhận, xem preview từng phiếu rồi xác nhận. Backend dùng lại supplier, chính sách SKU, PO, CSV receipt và ledger hiện có. Dòng thiếu dữ liệu không thể chọn/duyệt/nhận. Giá bán và tồn khả dụng quyết định nút mua; 20 giá mới có nhãn giả định riêng. Lô portfolio ban đầu dùng 2 PO và 2 phiếu nhận có mã `PORTFOLIO-20261212-*`, mỗi SKU 100 đơn vị và giá vốn khoảng 70% giá bán; chạy lại seed chỉ kiểm replay, không tăng tồn. Không có thanh toán/giao hàng/thông báo thật.

## Automation và Browser QA

Master giữ ID `RetailOpsDay3Master`, **86 node và 4 schedule disabled** ở kiểm tra trực tiếp. Giữ credentials/encryption key/execution history. Telegram thật và schedule cần quyết định riêng.

Chỉ Master đang active; các workflow cũ giữ lịch sử, không publish. DEMO 4180/8016/5683 đã dừng, container cũ tắt auto-restart và giữ volume. Đã xóa đúng 1.275 DB fixture UUID cũ theo manifest được duyệt (13,54 GiB dung lượng logic PostgreSQL, không đồng nghĩa ổ C giảm tương ứng); giữ DB TEST có tên/restore, ZIP nghiên cứu và private backups theo quyết định chủ dự án.

OpenClaw có sáu tool giới hạn đọc health/n8n/report metadata/QA results, yêu cầu QA và đề xuất incident; API LIVE 8000. Provider key ở API; token operations tách staff/service. Gateway không có shell, SQL tùy ý, arbitrary network hoặc quyền deploy.

Browser QA dùng worker Python cố định trên Windows, không mở cổng: claim job có xác thực, chạy đúng Playwright/Edge runner, trả artifact đúng run ID/revision. Master điều phối; Docker đọc evidence qua bind mount read-only. Fixture bị chặn trên LIVE. Checkout ghi dữ liệu chỉ chạy TEST tạm. Admin browser checks cần credential local hợp lệ; thiếu phải BLOCKED. [Runbook](docs/OPENCLAW_OPERATIONS.md).

## Kiểm thử và bằng chứng

[Nghiệm thu trước chuyển LIVE ONLY](docs/SYSTEM_ACCEPTANCE_2026-12-12.md) được giữ làm lịch sử; ảnh/số liệu DEMO cũ là **mô phỏng**, không chứng minh LIVE có hàng. Lệnh/kết quả mới ghi ở đầu [PROGRESS](docs/PROGRESS.md).

Release gate mới: full PostgreSQL **195 PASS/209,94s**; sau sửa barcode chạy nhóm Shopping **57 PASS**, nhóm QA **19 PASS**; Edge TEST kho/giá/giỏ/COD/ledger **6 nhóm PASS** và tài nguyên TEST của phiên đã dọn. QA qua Master LIVE chạy thật: 5 nhóm đọc/mobile PASS, 3 nhóm Admin BLOCKED vì thiếu credential QA local, checkout được giới hạn TEST. Không gọi kết quả BLOCKED là PASS.

```powershell
# DB TEST mới; cấu hình PGHOST/PGPORT/PGUSER/PGPASSWORD local.
$env:PGDATABASE = 'retailops_test_release_unique'
.venv/Scripts/python.exe scripts/test_suite.py
npm.cmd run check --prefix frontend
npm.cmd run build --prefix frontend
npm.cmd run test:contracts --prefix qa
```

Runner mặc định dọn fixture/baseline do chính lượt chạy tạo; opt-in `RETAILOPS_TEST_KEEP_DATABASES=1` nếu cần giữ DB. Không dọn DB cũ hoặc LIVE qua runner. Không duy trì DEMO để test. Backup/restore gần nhất có evidence trong acceptance; backup/key/raw/session giữ ngoài Git.

Cổng trước vận hành cửa hàng: chứng từ nhập thật, Admin duyệt giá, chính sách kế toán, quyền nguồn và quyền DB tối thiểu. Không suy tồn, doanh thu, lợi nhuận, ROI hoặc độ ổn định provider từ fixture/probe.
