# RetailOps AI — AI-Powered Retail Management & E-commerce Automation Platform

[Checkout và xử lý đơn: chức năng, ảnh TEST, kiểm thử và bước VNPAY Sandbox](docs/CHECKOUT.md).

[Catalog Quality: kiểm tra 118 SKU, tên Việt/ảnh và nguồn dữ liệu thực tế](docs/CATALOG_QUALITY.md).

Đăng nhập nhân viên bằng tài khoản và mật khẩu; tạo Admin đầu tiên với `docker exec -it retailops_ai-automation-api-1 python -m retailops.staff admin`. [Hướng dẫn tài khoản, quyền và chạy local trên nhánh Staff](docs/STAFF_AUTHENTICATION.md). Token Admin/Manager cũ không còn đăng nhập được.


Nền tảng local-first dành cho siêu thị mini Việt Nam, gồm cửa hàng trực tuyến, quản trị kho và đơn hàng, hỗ trợ khách và báo cáo có phê duyệt. Thanh toán sandbox đang ở mức thiết kế cho milestone sau.

## Trạng thái

Storefront và Admin đọc schema retail vận hành. Đã có nhà cung cấp, PO có duyệt, nhận từng phần có idempotency, ledger theo lô, FEFO/hạn dùng, giữ hàng có TTL, kiểm kê có duyệt và lịch sử giá nhập/giá bán. Inventory Analytics và Inventory Agent dùng SQL, nối Master/Approval/Telegram. Lịch kho mới giữ tắt. [Quy trình, API, kiểm thử và giới hạn kho](docs/INVENTORY_MANAGEMENT.md).

Catalog vận hành giữ 118 SKU tham chiếu thật và một giá tham chiếu VND có nguồn. Chưa có chứng từ nhập hoặc giá bán thật được xác nhận, nên cửa hàng tiếp tục chưa có hàng để bán. Supplier, chứng từ, lượng tồn và giá mô phỏng chỉ nằm trong PostgreSQL test riêng. [Nguồn catalog](docs/OPERATING_CATALOG.md).

## Chạy trên workspace đã cấu hình

Từ thư mục chính, dùng PowerShell:

```powershell
.\start.ps1
.\status.ps1
.\stop.ps1
```

Ba script cá nhân ở ngoài Git và dùng Docker Desktop cùng dữ liệu đang có. Cửa hàng ở [loopback 4173](http://127.0.0.1:4173/#/store), quản trị ở [nhánh giao diện nhân viên](http://127.0.0.1:4173/#/admin) và n8n ở [loopback 5678](http://127.0.0.1:5678). Dùng `.\start.ps1 -MockTelegram` khi chạy hồi quy thông báo. Cài mới theo cấu hình Compose và `.env.example`, giữ admin và DB ở loopback. Tài liệu vận hành baseline có ở [hồ sơ catalog](docs/DAY4_REAL_DATA.md#chạy-local-và-kiến-thức-phỏng-vấn) và [API](docs/API.md).

## Tài liệu sản phẩm

| Cần biết | Tài liệu |
|---|---|
| Mục tiêu, vai trò, phạm vi và phiên bản | [PRD](docs/PRODUCT_REQUIREMENTS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md) |
| Hợp đồng, kiến trúc, kho và giao dịch | [SRS](docs/SYSTEM_REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE.md) · [ERD](docs/DATA_MODEL.md) |
| Nguồn, migration và thanh toán | [Data Sources](docs/DATA_SOURCES.md) · [Data Migration](docs/DATA_MIGRATION.md) · [Payment Design](docs/PAYMENT_DESIGN.md) |
| AI, kiểm thử và handoff | [AI Automation](docs/AI_AUTOMATION.md) · [Test Strategy](docs/TEST_STRATEGY.md) · [Progress](docs/PROGRESS.md) |

Dữ liệu lịch sử UCI, catalog tham chiếu và đơn sandbox có nhãn và phạm vi riêng. Dữ liệu nghiệp vụ tương lai phải có nguồn, không suy ra giá bán, tồn kho hoặc doanh thu từ dữ liệu crawl.

## Admin Portal vận hành

Mở /#/admin để xem Dashboard, BI, Decision Center, quản lý cửa hàng, AI Agent Center, Approval Center, Workflow Center và giám sát hệ thống. Portal dùng PostgreSQL retail, các biểu đồ chưa có đơn hoặc thanh toán sẽ hiển thị trống. Báo cáo có phiên bản và phải trình, duyệt trước khi gửi Telegram.

[Phạm vi, API, kiểm thử và ảnh Admin](docs/ADMIN_PORTAL.md)
