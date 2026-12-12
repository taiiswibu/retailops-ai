# RetailOps AI

Nền tảng quản lý siêu thị mini và thương mại điện tử local-first phục vụ **portfolio Data/AI Engineering, không kinh doanh thật**. **LIVE ONLY:** một workspace, một PostgreSQL instance, một n8n Master và một native OpenClaw gateway. LIVE là bản chính thức duy nhất; dữ liệu nghiệp vụ hiện được gắn nhãn **PORTFOLIO · MÔ PHỎNG** và không chứng nhận production.

[Nghiệm thu V4 và vận hành](docs/RELEASE_V4.md) · [Progress và checkpoint](docs/PROGRESS.md) · [Quy tắc](AGENTS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md)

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
- Shopping: tám skill conversation, product_advisor, product_search, comparison, budget_planner, cart_assistant, order_support, store_policy; Hybrid RAG kết hợp lexical và multilingual-e5-small ONNX/NumPy cosine + RRF, đọc giá và tồn hiện hành từ PostgreSQL, local fast path/quota, không mutation trái quyền. Không thêm vector database/service.
- Admin Copilot: Groq/Gemini đề xuất một tác vụ trong allowlist, fallback quy tắc; staff xác nhận phạm vi, worker Windows gọi OpenClaw tools, n8n Master điều phối, agent_runs lưu checkpoint. Không cấp LLM quyền tự gửi Telegram, chạy SQL/shell hoặc ghi tồn/đơn.
- Sales/Inventory/Admin/AI Operations: SQL/Python tính số liệu; LLM chọn/giải thích evidence. Approval gắn actor/version/digest/đích; outbox/retry/idempotency giữ nguyên. Tiền COD đã thu không tự là doanh thu kế toán.
- Historical: UCI Online Retail II, **1.067.001 dòng giao dịch** ở checkpoint trước; GBP, active snapshot và provenance riêng. Sales/RFM/segmentation/forecast/product analytics trong hệ thống chính, không dùng làm giá VND.

[Kiến trúc](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Kho](docs/INVENTORY_MANAGEMENT.md) · [Checkout](docs/CHECKOUT.md) · [Shopping](docs/SHOPPING_ASSISTANT.md)

## Catalog và dữ liệu nghiệp vụ

Checkpoint seed portfolio ngày 12/12/2026 (không phải số liệu realtime): 118 SKU, 98 giá có nguồn đã duyệt được bảo toàn, 20 giá giả định có nhãn provenance, 118 SKU có giá/tồn bán được, 11.800 đơn vị khả dụng lúc seed. Hai PO/hai phiếu nhận portfolio, 118 lot, 118 receipt movement, 100 đơn vị/SKU lúc seed. Giá vốn và tồn mô phỏng; không suy ra doanh thu thực tế. Kết quả replay không tăng tồn, xem [Progress](docs/PROGRESS.md). Số hiện hành lấy từ LIVE API/SQL, không hardcode dashboard.

Admin → Kho → Đơn nhập hỗ trợ mẫu Excel theo SKU, upload Excel/CSV, preview, PO, trình/duyệt, xác nhận thực nhận và ledger. Không tự chuyển giá tham chiếu thành giá bán; giá có nguồn và giả định phân biệt bằng provenance. Không thanh toán hoặc giao hàng thực. [Hướng dẫn CSV và giá lô](docs/CATALOG_SALES_READINESS.md).

## Automation, AI và Browser QA

Một Master `RetailOpsDay3Master`: source V4 có 94 node, bản nháp 94 node đã được người dùng xác nhận stage thành công. Bốn lịch đề xuất 08h stock, 12h health, 18h Sales, 21h AI Ops (Asia/Ho_Chi_Minh); các schedule trong Git mặc định tắt. Chưa có evidence lịch đã publish hoặc thực thi theo giờ. Không import thành workflow thứ hai.

OpenClaw có bảy tool giới hạn; không shell, SQL tùy ý, deploy, arbitrary network hoặc quyền Telegram trực tiếp. Admin Copilot dùng LLM để phân loại tác vụ, không phải agent tự lập chuỗi hành động. Groq đã chọn QA đúng ở execution #47 theo log chủ máy. LLM free-tier gate và budget hiện có được tái sử dụng. Báo cáo thủ công execution #45 trả ba mã nháp; chủ máy xác nhận nhận Telegram thật sau phê duyệt. Chưa kiểm message ID/outbox receipt độc lập. Không gửi tự động khi chưa duyệt.

Browser QA dùng worker Python cố định, Edge thật, claim/complete có xác thực, revision và artifact read-only mount. Execution #48 (23:19, 12/12/2026, theo log chủ máy): 8/8 PASS trong scope LIVE read-only, 0 FAIL; Checkout COD BLOCKED theo chính sách, ngoài scope. Ba bài kiểm thử admin trước đó BLOCKED đã PASS sau retest. Không tạo đơn hàng, reset/tạo tài khoản hoặc fixture LIVE để tăng coverage. [Runbook V4](docs/RELEASE_V4.md).

DEMO và workflow cũ giữ lịch sử, không chạy. Dữ liệu/test/backup ngoài Git giữ theo quyết định chủ dự án; không prune, xóa volume hoặc tạo workspace mới.

## Kiểm thử và bằng chứng

[Nghiệm thu trước chuyển LIVE ONLY](docs/SYSTEM_ACCEPTANCE_2026-12-12.md) được giữ làm lịch sử; ảnh/số liệu DEMO cũ là **mô phỏng**, không chứng minh LIVE có hàng. Lệnh/kết quả mới ghi ở đầu [PROGRESS](docs/PROGRESS.md).

Release gate lịch sử trước V4: full PostgreSQL **195 PASS/209,94s**; nhóm Shopping **57 PASS**, nhóm QA **19 PASS**, Edge TEST kho/giá/giỏ/COD/ledger **6 nhóm PASS**. Đây không phải kết quả test của HEAD V4. Nghiệm thu V4 theo log chủ máy: 31 pytest PASS (2,29s) trong bốn file contract mục tiêu, 9 Node contract PASS (135,4087ms), TypeScript check thành công. Không phải full regression PostgreSQL. Xem bảng evidence và các gate còn mở trong [RELEASE_V4](docs/RELEASE_V4.md); không gọi BLOCKED là PASS.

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
