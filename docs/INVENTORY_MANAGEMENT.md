# Quản lý kho và nhà cung cấp

Cập nhật nghiệm thu12/12/2026: [supplier→PO→receipt/lot/ledger→COD DEMO và các gate LIVE](SYSTEM_ACCEPTANCE_2026-12-12.md). Đơn vị tồn là nhãn văn bản; không nhập công thức bảng tính hoặc ký tự điều khiển. Mẫu CSV sẽ từ chối xuất nếu gặp đơn vị cũ không an toàn; cần sửa chính sách SKU qua quyền và điều kiện hiện có trước khi tải lại, không tự quy đổi đơn vị.

Cập nhật 11/12/2026: [nhập CSV theo PO đã duyệt, mô tả cột, preview/digest/replay, kiểm thử và blocker chứng từ LIVE](CATALOG_SALES_READINESS.md). Tải mẫu của chính PO trong giao diện trước khi nhập; không tự tạo dữ liệu nhập hàng từ catalog.

## Decision card và giới hạn dữ liệu

Personas quản lý, nhập hàng, kho và bán hàng là giả thuyết chưa xác nhận khách hàng.
Quản lý quyết định đối tác, duyệt PO, giá và điều chỉnh; kho nhận hàng theo chứng từ khi hàng tới;
bán hàng cần kiểm tồn trước checkout. Thiếu chứng từ nhập thật thì không mở bán.
Nguồn bắt buộc: catalog retail đã xác minh, xác nhận nhà cung cấp–SKU, PO, phiếu nhận, mã lô,
hạn dùng thực khi bắt buộc, giá nhập từ chứng từ. Không lấy UCI hoặc giá tham chiếu làm tồn/giá vốn.

Baseline là form, state machine và SQL trong modular monolith FastAPI/PostgreSQL hiện có.
Không cần ML/LLM để duyệt hoặc tính tồn. Benefit giảm sai sót là giả thuyết, chưa đo ROI.
Owner nghiệm thu là quản lý cửa hàng; owner đối soát là kho. Trong mỗi lần test:
ledger phải khớp lô, nhận retry tăng 0 dòng, không có available âm, request trái quyền bị chặn.
Phép đo kỹ thuật test tách khỏi validation với cửa hàng thật.

## Ranh giới triển khai

```mermaid
flowchart LR
  Admin[Admin React] --> API[FastAPI typed services]
  Store[Storefront] --> Hold[Checkout và FEFO]
  Hold --> DB[(PostgreSQL retail)]
  API --> DB
  Master[n8n Master] --> Expire[Expire API]
  Expire --> DB
  Master --> Agent[SQL Inventory Agent]
  DB --> Agent
  Agent --> Draft[Report version và evidence]
  Draft --> Review[Approval Center]
  Review --> Send[Delivery kiểm digest và quyền]
  Send --> Telegram[Telegram mock khi kiểm thử]
  Send --> Audit[Audit và telemetry]
```

## Nhà cung cấp

Sidebar Nhà cung cấp hỗ trợ tạo, sửa có expected_version, tìm mã/tên, lọc trạng thái,
phân trang, ngừng sử dụng và chi tiết. Liên kết SKU chỉ sau khi nhập bằng chứng.
Bearer Admin/Manager theo mô hình quyền hiện tại; service/customer không được ghi.
Chưa có phân quyền riêng cho từng nhân viên kho: các chức danh nghiệp vụ chưa được cấp role mới.
Không seed nhà cung cấp vào database vận hành.

## PO, nhận hàng và ledger

`draft → submitted → approved → partially_received → received`. Rejected có thể trình lại;
hủy chỉ trước khi có lượng chấp nhận, reject/cancel cần lý do, mỗi action kiểm version.
Nhận hàng khóa PO, khóa SKU theo thứ tự, kiểm giá và lượng còn lại. Rejected không tăng tồn,
có thể giao bù trong lượng chưa chấp nhận. Không nhận tổng physical vượt outstanding trong một lần.
Ngoại lệ giá/số lượng cần PO bổ sung được duyệt. Khóa nhận UUID toàn cục + fingerprint nội dung;
retry nguyên payload trả cùng phiếu, payload khác trả 409. Commit chứa receipt, batch, movement và trạng thái PO.
Chứng từ lưu mã/tham chiếu văn bản, chưa upload file nhị phân.

Ledger cũ `reserve < 0`, `release > 0` giữ nguyên. On-hand là tổng movement vật lý;
reserved là `−sum(reserve,release)+sum(sale)`; available = on-hand − reserved.
Sellable loại batch blocked, hết hạn hoặc thiếu hạn bắt buộc; catalog/public available dùng sellable.
Lô có hạn xuất FEFO; lô không hạn dùng FIFO theo received_at/id. Ngày hết hạn bao gồm ngày in trên nhãn,
chặn từ ngày tiếp theo theo Asia/Ho_Chi_Minh. Ngưỡng 7/15/30 là chính sách cửa hàng, không phải luật thực phẩm.
Expiry-required cấu hình theo SKU, chưa tự suy luận từ taxonomy chưa xác minh.

Migration 010 backfill receipt/hold cũ vào lô legacy, giữ nguyên movement ID/quantity,
cost/expiry chưa biết giữ null. Không tự gán chứng từ/cost/hạn. Trigger cấm update/delete ledger,
projection lô chỉ thay đổi qua movement, constraint `0 <= reserved <= on_hand`.
API nhận cũ chỉ được mở bằng flag explicit trong fixture tương thích; UI vận hành nhận qua PO.
Giá nhập PO/chứng từ khác giá vốn theo batch, khác giá tham chiếu và sale price đã duyệt.
Chưa có promotion; chưa tính profit/doanh thu tự động. Tổng PO/cost value qua JSON là chuỗi số nguyên, UI định dạng BigInt để giữ đúng cả tổng >2^53.

Checkout khóa customer/idempotency rồi SKU có thứ tự và FEFO batches. Phân bổ reservation lưu theo order/batch.
Backend worker có thể kiểm hạn giữ mỗi 30 giây, xử lý tối đa 100 đơn/lượt, dùng order row lock/SKIP LOCKED.
`RETAILOPS_EXPIRATION_WORKER=0` mặc định để giữ lịch mới tắt trước quyết định của chủ cửa hàng.
Môi trường browser test bật riêng. Khi chưa bật, quản lý có nút release quá hạn và n8n webhook thủ công;
đơn quá hạn vẫn không được xác nhận xuất. Chưa release thì lượng giữ còn làm giảm khả dụng.
TTL mặc định đề xuất 15 phút được cấu hình tại UI, chỉ áp dụng đơn mới. Hủy/expiry/confirm cùng khóa order;
release/consume đúng một lần. Confirm chỉ là xác nhận xuất kho thủ công theo chứng từ, không xác nhận thanh toán.
Giữ hàng quá hạn không được confirm. Payment callback thật là milestone sau.

## Kiểm chứng P0 local

- PostgreSQL riêng: `pytest tests/test_inventory.py -q --tb=short`: 5 passed / 11.87s.
  Supplier/quyền, PO transition, receipt partial/over/duplicate/rollback, FEFO/concurrency,
  expired batch, cancel/expire/dispatch races và nâng cấp signed ledger có rollback.
- Hồi quy toàn bộ trước bổ sung dispatch/guard cuối: 29 passed / 60.80s; nhóm inventory/catalog/admin
  sau dispatch: 7 passed / 17.56s. Sẽ chạy full lần cuối ở bàn giao.
- TypeScript/check/build đã chạy đạt; cảnh báo bundle >500 kB hiện có tiếp tục ghi nhận.
- Playwright Edge trên `127.0.0.1:5174` → FastAPI `8001` → database riêng
  `retailops_test_inventory_browser`: tạo supplier → xác nhận SKU → tạo/trình/duyệt PO → nhận 5
  vào lô `TEST-LOT-UI` → duyệt giá bán 15.000 VND test → khách giữ 1 → hủy.
  SQL/API xác minh 5/1/4 rồi 5/0/5 on-hand/reserved/available. Mobile store 390/390 px.
  GTIN 8076809513739 và metadata là bản sao catalog có nguồn thật; supplier/chứng từ/giá/số lượng/khách là test.
- Backup ngoài repo `D:/Code/backups/retailops_inventory_20261205/postgres.dump`, 23.642.094 bytes;
  đã restore vào `retailops_restore_inventory_check`: historical 1.067.001, retail products 118,
  orders 0, movements 0, reports 3. Chưa dùng backup để ghi đè DB vận hành.

## Kiểm kê, analytics và Agent

Kho đếm theo lô khi tạo phiên, quản lý quyết định chấp nhận chênh lệch sau khi trình.
Snapshot lô gồm số sổ/version; mọi movement sau mốc làm approval stale 409, phải từ chối và đếm phiên mới.
Count không làm đổi stock; approve tạo movement adjustment kèm liên kết phiên/lô. Không giảm dưới reserved.
Success metric kỹ thuật: ledger/allocation/lô khớp, 0 cập nhật số dư trực tiếp, 0 approval stale thành công.
Chưa đo sai lệch kho thực hoặc thời gian kiểm kê với nhân viên thật.

KPI contract: hiện trạng `retail`, UTC as_of, ngày Asia/Ho_Chi_Minh. SKU có tồn khi on_hand>0;
hết hàng khi active/published và sellable=0; dưới ngưỡng khi sellable<minimum_stock (có thể gồm hết hàng).
minimum_stock=0 là chưa bật cảnh báo thấp cho SKU đó. Số lượng nhóm theo stock_unit, không cộng kg với pack.
Giá trị có cost = sum(on_hand × unit_cost_vnd) trên batch có chứng từ cost; null nếu chưa có batch đủ căn cứ.
Bao gồm lượng vật lý hết hạn, chưa phải giá trị thu hồi/giá thị trường hoặc khoản trích lập; không tính lợi nhuận.
Phiếu nhận/PO/adjustment đếm đúng bảng/sự kiện; không suy ra từ catalog/giá tham chiếu.

Inventory Agent dùng SQL/Python, so với baseline báo cáo SQL; không thêm mô hình vì chưa có lợi ích được đo.
Mỗi alert có SKU/lô/PO, priority, owner, action, evidence và limitations theo schema Pydantic.
Các loại: hết hàng, thấp tồn, cận/hết hạn, PO chưa hoàn tất và lệch ledger. Phần evidence giới hạn 100 mỗi nhóm,
có cờ truncated; báo cáo Telegram tóm tắt và chỉ đường tới version evidence trong Approval Center.
Run có timing thật; provider/model/tokens/cost null. Không forecast, không tool SQL/shell tùy ý,
không tự mua hàng hoặc sửa stock. Report và checkpoint thành công cùng transaction;
lỗi inventory cho phép retry cùng key tối đa 3 attempt, không tạo report mồ côi.

## Master, phê duyệt và Telegram

Master giữ node/credential và bố cục đang chạy trước thay đổi, thêm vùng Inventory và approval/delivery.
Webhook `retailops-master-inventory` nhận key UUID qua header auth → expire → checkpoint → Inventory Agent
→ report pending human action. SQL/ngưỡng/hạn nằm trong backend để dùng cùng logic với Admin.
Lịch Inventory 08:00 Asia/Ho_Chi_Minh vẫn **disabled**; catalog schedule cũng giữ disabled.
HTTP timeout 12s, transport retry tối đa 2, HTTP 429/5xx retry tối đa 3 lượt với wait 2s;
401/403/409/422 không vòng retry nghiệp vụ. Sau timeout replay cùng key để đọc checkpoint.

Quản lý xem, chỉnh revision nếu cần, trình và duyệt. Webhook `retailops-master-inventory-delivery`
chỉ nhận report_id/version, service route tái kiểm report Inventory đã hoàn tất và approval/digest/đích.
Gửi không có automatic retry để tránh lặp khi provider timeout không rõ kết quả.
`sending/unknown` cần operator đối chiếu đích trước khi phục hồi; không cam kết exactly-once mạng thực.
Mọi kiểm thử gửi của milestone là **Telegram mock**; không có tin thật được gửi.

WF10 trước đây trỏ API archive và chưa publish để tự chạy. Đã chuyển sang service workflow-errors của retail,
idempotent theo event key, không lưu stack/credential và không gửi notification. Cần publish WF10 khi áp dụng.
Workflow Center thấy error event; lịch sử execution đầy đủ vẫn xem trong n8n, chưa mirror toàn bộ vào portal.

## Bằng chứng P1 đã chạy

- Full PostgreSQL regression sau WF10 và scanner/cost queries: **36 passed / 47.96s**.
  Sau đó thêm cờ worker default disabled và test lifecycle; kết quả cuối ở PROGRESS.
- Test lỗi sau khi insert report rồi rollback: report 0, run failed; retry cùng key thành công,
  retry_count=1 và đúng 1 report. Instruction-in-data trong tên lô không được thực thi;
  unapproved/rejected/stale/duplicate delivery đều bị chặn.
- n8n **2.50.7 cô lập** cổng 5679, fake service/provider credentials riêng, không sửa credentials vận hành.
  Auth thiếu 403; duplicate key cùng run/report; trước duyệt blocked; sau duyệt mock sent rồi duplicate blocked.
  Fault proxy chỉ trỏ test 8001: **1 HTTP 503 mô phỏng, 2 lần gọi Agent, thành công**; replay cùng run_id.
  Invalid UUID tạo failed execution thật và WF10 ghi `error:10` vào database test (không phải incident thật của cửa hàng).
- Playwright Edge: kiểm kê 5 → đếm 4 → trình/duyệt tạo adjustment −1, analytics phản ánh 40.000 VND test;
  chạy Inventory Agent từ portal, xem evidence, trình/duyệt/gửi mock và xem audit thật. Lượt Agent UI quan sát 39ms,
  chỉ là một phép đo local, không phải benchmark khách hàng. Mobile Admin và Store đều 390/390 px.
- Ảnh trong `output/playwright/inventory/` có nhãn TEST. Bản chọn lọc trong `docs/inventory/` để review PR.
  Test source là bản sao đúng GTIN/metadata thật; mọi chứng từ/supplier/customer/cost/quantity/sale price là mô phỏng.

## Chạy lại và khôi phục

Workspace chính dùng ba script local; bộ chọn worktree hiện là `feature/inventory`, không tạo worktree mới.
Từ `D:/Code/project_AI/RetailOps_AI`: `./start.ps1 -NoBrowser`, `./status.ps1`, `./stop.ps1`.
Compose/API/n8n/DB giữ loopback và volume cũ. `.env` không đưa Git; `.env.example` chỉ có cấu hình mẫu.
Không bật lịch mới chỉ để demo. Sau khi chủ cửa hàng chấp nhận TTL/ngưỡng và lịch, mới đặt worker=1
hoặc bật lịch Master theo quyết định riêng, tránh chạy hai schedule báo cáo trùng nhau.

Pytest dùng venv hiện có, `RETAILOPS_TEST_POSTGRES=1`, `OPENBLAS_NUM_THREADS=1` và PGPASSWORD qua môi trường,
chạy từ worktree: `python -m pytest -q --tb=short`. Fixture tạo DB `retailops_test_<uuid>` và xóa DB fixture sau test.
Browser: `python -m retailops.store.test_runtime create` tạo DB mới cố định và copy **một** catalog reference thật;
không seed stock/price/supplier. `... test_runtime serve` phục vụ API test 8001, delivery mock, worker test bật.
Frontend dev đặt `RETAILOPS_API_TARGET=http://127.0.0.1:8001`, `npm run dev -- --port 5174`.
Không dùng script test_runtime để khởi tạo cửa hàng vận hành; create từ chối DB test đã tồn tại.
Scanner bàn phím dùng Enter hoặc nhập/chọn thủ công, không camera/SDK. `tests/manual_inventory_proxy.py`
là proxy 8002 opt-in, từ chối target không có test_environment; chỉ dùng trong n8n fixture.

Migration 009–012 chạy trong transaction/advisory lock. Bản restore độc lập đã thử rollback giữa migration,
chạy hai lần và giữ nguyên số đếm nguồn, không thêm batch/supplier thật. Sau khi đã có giao dịch mới,
không drop bảng để rollback: dừng ghi, forward-fix hoặc restore vào đích mới và đối soát phát sinh trước khi chuyển.
Backup postgres.dump và export workflows trước thay đổi ở thư mục backup ngoài repo nêu trên.

## Giới hạn và đầu vào tiếp theo

Cần chủ cửa hàng cung cấp đối tác, chứng từ nhập, hạn từ nhãn, đơn vị, tồn tối thiểu, giá bán và phân công người duyệt thật.
Role hiện dùng Admin/Manager chung theo nền cũ; chưa có tài khoản riêng cho từng nhân viên kho hay kiểm soát hai người độc lập.
Chứng từ lưu tham chiếu văn bản, chưa upload file. PO draft chưa có sửa dòng: hủy/tạo lại có audit trước nhận.
Chưa có promotion, quy trình trả/hỏng riêng hoặc payment/refund; enum ledger chuẩn bị chỗ cho các event đó.
Không chứng nhận pháp lý/kế toán/production. Feed đủ quyền/độ phủ, giá thực và validation doanh nghiệp còn thiếu.
Bundle frontend chính vẫn >500kB; không refactor Storefront trong milestone này.

## Kiến thức cần nắm khi phỏng vấn

- Giải thích vì sao signed reserve âm chỉ giảm available, không giảm physical on-hand; đối soát với allocation.
- Vẽ receipt transaction và thứ tự khóa PO → SKU theo thứ tự → batch; checkout/cancel/expire/confirm chống race thế nào.
- Phân biệt request retry với chứng từ mới; UUID + fingerprint + unique + transaction giải quyết từng loại lỗi nào.
- FEFO cho expiry, FIFO không expiry; cost theo batch khác giá crawl/giá bán và không tự biến thành profit.
- Optimistic version cho PO/stocktake; stale inventory trong lúc kiểm kê phải đếm lại thay vì ghi đè.
- Tại sao SQL đủ cho cảnh báo này; schema/evidence/owner/approval giữ quyền ngoài Agent và không cần gọi LLM.
- Exactly-once trong DB khác mạng Telegram; ambiguous send phải reconcile. Giải thích test thật, fixture và mock tách nhau.
- Kết quả kỹ thuật không chứng minh ROI; đề xuất pilot với quản lý để đo lỗi, thời gian và false alerts trước mở rộng.

Tham chiếu API đã đối chiếu: [PostgreSQL 16 locking](https://www.postgresql.org/docs/16/explicit-locking.html),
[Psycopg transaction](https://www.psycopg.org/psycopg3/docs/basic/transactions.html),
[n8n HTTP response/retry](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/),
[n8n publish CLI](https://docs.n8n.io/hosting/cli-commands/).

## Bàn giao runtime

Kết quả cuối: 37 PostgreSQL tests passed / 57.17s, TypeScript/build/pip check đạt.
Local 4173/8000/5678/55432 đã nâng cấp và healthy. Inventory run qua Master live 34ms,
report c6be1b88-90a1-4c9a-b2e7-10cf08a3b55d còn draft, 100/118 alert hết hàng có truncated=true.
Đây là phân tích thật của retail chưa có chứng từ tồn, không phải sales hoặc dữ liệu mô phỏng.
Không gửi tin thật. Bằng chứng chi tiết/branch/PR nằm trong PROGRESS.

Ảnh kiểm tra Storefront vận hành: [catalog thật, chưa có hàng để đặt](inventory/store-live-no-stock.png).
Đã chạy thật stop/start/status; sau restart giữ nguyên volume, 118 SKU và nháp Inventory, không có giao dịch kho giả.

Git: [PR #9](https://github.com/taiiswibu/retailops-ai/pull/9), head feature/inventory, base feature/admin-portal, phụ thuộc PR #8. Chưa merge main.
