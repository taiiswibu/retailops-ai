# RetailOps AI — AI-Powered Retail Management & E-commerce Automation Platform

Nền tảng local-first dành cho siêu thị mini Việt Nam, gồm cửa hàng trực tuyến, quản trị kho và đơn hàng, thanh toán sandbox, hỗ trợ khách và báo cáo có phê duyệt. Thiết kế Foundation phát triển theo chức năng và phiên bản.

## Trạng thái

Nền đang chạy có phân tích lịch sử UCI, checkout sandbox, catalog nguồn mở có duyệt, Support Agent local và n8n Master gửi báo cáo sau phê duyệt. Store vận hành mới, tồn theo lô, giá bán xác nhận và VNPAY sandbox đang ở mức thiết kế. Catalog pilot đang hiển thị local có 118 mục nguồn mở và một quan sát giá VND khớp. Cổng catalog đầy đủ còn chờ feed đủ quyền và độ phủ.

## Chạy trên workspace đã cấu hình

Từ thư mục chính, dùng PowerShell:

```powershell
.\start.ps1
.\status.ps1
.\stop.ps1
```

Ba script cá nhân ở ngoài Git và dùng Docker Desktop cùng dữ liệu đang có. Cửa hàng ở [loopback 4173](http://127.0.0.1:4173/#/store), quản trị ở [nhánh giao diện nhân viên](http://127.0.0.1:4173/#/commerce-admin) và n8n ở [loopback 5678](http://127.0.0.1:5678). Dùng `.\start.ps1 -MockTelegram` khi chạy hồi quy thông báo. Cài mới theo cấu hình Compose và `.env.example`, giữ admin và DB ở loopback. Tài liệu vận hành baseline có ở [hồ sơ catalog](docs/DAY4_REAL_DATA.md#chạy-local-và-kiến-thức-phỏng-vấn) và [API](docs/API.md).

## Tài liệu sản phẩm

| Cần biết | Tài liệu |
|---|---|
| Mục tiêu, vai trò, phạm vi và phiên bản | [PRD](docs/PRODUCT_REQUIREMENTS.md) · [BRD](docs/BUSINESS_REQUIREMENTS.md) · [Roadmap](docs/ROADMAP.md) |
| Hợp đồng, kiến trúc, kho và giao dịch | [SRS](docs/SYSTEM_REQUIREMENTS.md) · [Architecture](docs/ARCHITECTURE.md) · [ERD](docs/DATA_MODEL.md) |
| Nguồn, migration và thanh toán | [Data Sources](docs/DATA_SOURCES.md) · [Data Migration](docs/DATA_MIGRATION.md) · [Payment Design](docs/PAYMENT_DESIGN.md) |
| AI, kiểm thử và handoff | [AI Automation](docs/AI_AUTOMATION.md) · [Test Strategy](docs/TEST_STRATEGY.md) · [Progress](docs/PROGRESS.md) |

Dữ liệu lịch sử UCI, catalog tham chiếu và đơn sandbox có nhãn và phạm vi riêng. Dữ liệu nghiệp vụ tương lai phải có nguồn, không suy ra giá bán, tồn kho hoặc doanh thu từ dữ liệu crawl.
