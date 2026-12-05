# Admin Portal · Quản trị và BI retail

## Quyết định nghiệp vụ

Quản lý cửa hàng dùng KPI để ưu tiên giá cần duyệt, nguồn ảnh cần bổ sung và chứng từ tồn cần kiểm tra. Kho dùng lịch sử nhập/giữ/nhả để đối soát. Quản lý catalog dùng snapshot và lịch sử giá để duyệt dữ liệu. Người duyệt báo cáo kiểm tra số liệu và nội dung trước Telegram. AI Ops dùng trạng thái và thời gian đo từ runtime để chọn lỗi cần điều tra. Personas tiếp tục là giả định, chưa đo hiệu quả với cửa hàng thật.

Baseline là SQL, tìm kiếm và template local. Tiêu chí kiểm là KPI khớp truy vấn retail độc lập, drill-down đúng bản ghi, Agent có run ID và thời gian thực, report sửa có phiên bản và từ chối gửi khi chưa duyệt hoặc version cũ. Quyền Admin/Manager được kiểm ở từng endpoint. Service account chỉ gọi tác vụ đã cấp. Customer và anonymous không đọc API quản trị.

## Các khu vực

- **Điều hành** có Dashboard, Sales/Product/Customer/Inventory Analytics, Decision Center. Thẻ KPI dẫn tới bản ghi, lọc ngày áp dụng cho đơn theo Asia/Ho_Chi_Minh; catalog và khách là hiện trạng. Cơ cấu danh mục dùng ECharts. Không có đơn thì biểu đồ trống. Revenue là null vì chưa có mô hình payment/fulfillment ghi nhận doanh thu.
- **Cửa hàng** giữ biểu mẫu catalog đã kiểm thử. Danh mục cây và thương hiệu có trang riêng. Giá có danh sách cần xử lý và mở quản lý giá theo phiên bản. Đơn có chi tiết dòng hàng và movement. Khách, tồn và lịch sử có tìm kiếm/phân trang. Trạng thái chỉ dùng reserved/cancelled hiện có. Supplier, PO/receipt, lô/hạn, kiểm kê và Inventory Analytics đã được nối trong milestone inventory; payment và giao vận đầy đủ vẫn theo roadmap.
- **Data Intelligence** chứa nguồn, import, job, checkpoint và lỗi. Data Quality theo tập SKU hiện hành; lịch sử tham chiếu đọc revisions. Provenance và blocker feed đủ quyền tiếp tục hiện rõ.
- **Agent Center** thực thi Sales, Admin và AI Ops bằng SQL/template local. Support Agent có telemetry từ câu hỏi thật, chỉ lưu số kết quả và loại evidence trong run. Data Collection là pipeline job Python có lịch sử riêng. Inventory Agent đọc SQL retail, tạo báo cáo kho có evidence và telemetry. QA/OpenClaw giữ backlog.
- **Approval Center** có list, edit, submit, reject có lý do, approve và send. Mỗi report revision lưu content và evidence. Chỉ draft/rejected hiện hành được sửa. Sau chỉnh sửa phải trình/duyệt lại. Digest ràng buộc nội dung và đích Telegram. Gửi khóa hàng một lần, stale version và gửi trùng trả 409.
- **Workflow Center** hiển thị các nhánh đã triển khai, link n8n, job được điều phối và kết quả báo cáo. Lịch sử ở đây là log nghiệp vụ từ FastAPI/PostgreSQL và crawl job, chưa đồng bộ toàn bộ execution nội bộ n8n. Master tạo nháp sẽ ghi run Sales. Lịch catalog giữ tắt.
- **System Monitoring** đọc DB và HTTP readiness n8n, trạng thái cấu hình worker/local runtime/Telegram. Telegram hiển thị mode và đã cấu hình, không gửi probe. Audit dùng retail.catalog_audit, chưa có module incident riêng.

## KPI và telemetry

Tổng catalog tính SKU retail; công bố đòi active và published_version. Đủ bán đòi thêm giá của bản công bố và sellable từ view inventory_balances dương. Thiếu giá/thiếu tồn áp dụng sản phẩm active. Tên Việt/ảnh/giá tham chiếu đo trên revision hiện hành, tỷ lệ có thể tính bằng số mục / tổng SKU. API nêu phạm vi hiện trạng. Reference price luôn riêng với sale price. Giá trị đơn đã đặt gồm cả đơn hủy, giá trị đang giữ chỉ reserved. Revenue và các giá trị chưa có nguồn giữ null.

Agent run có thời gian bắt đầu/kết thúc, duration_ms, trạng thái và kết quả/lỗi đã lọc. Các adapter local không dùng provider/model/token/cost nên các trường này null. Retry bằng request key trả cùng run, không sinh report lặp. Run bị ngắt có thể còn running; vận hành kiểm sự cố trước khi tạo yêu cầu mới. Cost và chất lượng nội dung chưa được đo tự động trong portal. Evaluation hỗ trợ cũ còn là benchmark riêng.

## API mới

Tiền tố /api/v1/store và Bearer Admin/Manager.

| Endpoint | Hợp đồng |
|---|---|
| GET /staff/bi | start/end tùy chọn, KPI, trend, category và telemetry retail. |
| GET /staff/records/{kind} | products/orders/customers/inventory/movements/audit/prices/support. q, limit, offset; issue chọn missing_price/missing_stock/missing_image/ready cho product drill-down. |
| GET /staff/orders/{id}, /staff/decisions | Chi tiết đơn và các card có owner/evidence/action. |
| GET /staff/agents, /staff/runs | Registry và telemetry local. |
| POST /staff/agents/{sales,admin,ai-ops}/run | JSON key UUID, idempotency cùng tác vụ. |
| GET/PATCH /staff/reports/{id} | Đọc revision/audit hoặc sửa draft/rejected bằng version và content. |
| POST /staff/reports/{id}/review/{action} | action submit/approve/reject/send, version bắt buộc; reject cần reason. |
| GET /staff/workflows, /staff/system | Run nghiệp vụ và readiness/config đã lọc. |

Endpoint approve cũ từ chối để buộc dùng luồng có phiên bản. Endpoint send cũ đòi expected_version. Các API archive tiếp tục 404 trong operating mode.

## Kiểm thử thực tế

- Lệnh `python -m pytest -q --tb=short` với PostgreSQL fixture: 26 test đạt trong 32,25 giây; `python -m pip check` không có xung đột. Bao phủ versioning, báo cáo retail và quyền. Kiểm chỉnh revision, stale request, reject/resubmit, gửi mock một lần, idempotent Agent và lịch sử evidence. Hồi quy store cũ dùng fixture, không thêm khách/đơn giả ở runtime live.
- SQL live đối chiếu 118 SKU và 118 công bố, retail có 0 đơn/khách. API BI khớp; endpoints orders/customers/workflows/system/decisions trả 200 khi có staff. Guest 401, service 403 và historical 404 được kiểm.
- `npm run check` và `npm run build` trong frontend đạt. Vite có cảnh báo bundle chính hơn 500 kB, code splitting sẽ xử lý ở milestone tối ưu hiệu năng.
- Playwright Edge chạy login, sidebar, drill-down, catalog editor, danh mục, thương hiệu, đơn/khách empty, Agent Admin/AI Ops/Sales, edit report tới version 2, submit/reject/resubmit/approve/send mock, monitoring/workflows/system/audit và mobile 390 px. Không thêm khách hoặc đơn giả vào runtime retail.
- Master n8n chạy manual thành công, tạo report draft retail và telemetry Sales local. Không đổi canvas, credential hoặc bật lịch. Telegram mock được dùng cho phép gửi. Sau kiểm thử khôi phục cấu hình Telegram local ban đầu.
- Đã sao lưu PostgreSQL local trước migration 008. Migration có thể chạy lại, backfill report hiện có thành revision 1. Các schema cũ và volume giữ tại chỗ.

Ảnh chụp thực tế nằm trong thư mục [admin](admin/dashboard.png). [Catalog](admin/catalog.png) · [Decision Center](admin/decisions.png) · [Đơn trống](admin/orders.png) · [Agent](admin/agents.png) · [Monitoring](admin/monitoring.png) · [Duyệt và gửi mock](admin/approval.png) · [Workflow](admin/workflows.png) · [Data Intelligence](admin/data.png) · [System](admin/system.png) · [Mobile](admin/mobile.png)

## Chạy

Dùng start.ps1, status.ps1, stop.ps1 local ở thư mục chính, bộ chọn worktree theo feature/inventory. Mở /#/admin để vào portal. Storefront giữ UI hiện tại; thay đổi ở phần import component quản trị. Phần tiếp theo ưu tiên feed và dữ liệu kho thật, sau đó lô/hạn, payment, test CI và telemetry n8n chi tiết khi có quyền API phù hợp.

## Mở rộng Inventory

Các trang mua hàng/kho dùng API thật và schema retail, không seed giao dịch vào runtime.
[Quy trình, bảng dữ liệu, KPI, ảnh TEST, retry và giới hạn](INVENTORY_MANAGEMENT.md).
Lịch mới mặc định tắt; báo cáo gửi theo phiên bản được quản lý duyệt.
