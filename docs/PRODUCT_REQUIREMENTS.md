# RetailOps AI — AI-Powered Retail Management & E-commerce Automation Platform

## Mục tiêu và phạm vi

Một cửa hàng mini tại Việt Nam có thể quản lý danh mục, chứng từ nhập, tồn theo lô, bán trực tuyến và hỗ trợ khách trên cùng dữ liệu. Quản lý duyệt ngoại lệ và nhận báo cáo có nguồn. Bản Foundation xác minh nền sẵn có và chốt thiết kế để triển khai theo chức năng. Mô tả người dùng, giả định và cách đo nằm trong [BRD](BUSINESS_REQUIREMENTS.md).

| Ưu tiên | Website khách hàng | Website quản trị |
|---|---|---|
| P0 · MVP | Trang chủ, danh mục nhiều cấp, sản phẩm thật, tìm kiếm/lọc, chi tiết, giỏ, checkout, đăng ký/đăng nhập, theo dõi đơn, thanh toán VNPAY sandbox, trợ lý tra cứu sản phẩm và hỗ trợ có nguồn | Executive Dashboard theo dữ liệu thật, Category/Product/Brand, Supplier và Purchase Orders cơ bản, Inventory theo lô, Order/Payment/Customer Management, nhân viên và phân quyền cơ bản, Customer Support, Data Intelligence, báo cáo có duyệt, audit và healthcheck |
| P1 · Sau MVP | Yêu thích, đánh giá từ tài khoản đã mua hàng, voucher, so sánh và gợi ý giỏ có kiểm chứng | Promotion Management, AI Agent Center nâng cao, Workflow Center, QA Center, Incident Management, System Monitoring nâng cao, báo cáo ngoại lệ tồn kho/giá và phân quyền nhiều cửa hàng |
| Mở rộng | POS và Barcode Scanner tại quầy, thanh toán production khi được duyệt | Nhiều kho/cửa hàng, forecast và gợi ý nhập, tích hợp hãng giao hàng, vận hành hoàn tiền mở rộng |

## Tiêu chí MVP

- Cửa hàng mới dùng catalog đã duyệt đủ quyền tái sử dụng. Nếu chưa có bản duyệt, hiển thị chưa có sản phẩm. Pilot hiện tại là catalog tham chiếu, chưa đạt chuẩn công bố vận hành. [Nguồn và gate catalog](DATA_SOURCES.md)
- Đơn vận hành chỉ checkout được với giá bán đã duyệt, hàng khả dụng và quyền khách hợp lệ. Bản sandbox kiểm thử riêng. Đơn giữ giá, tiền tệ và chiết khấu đã chốt. [Luồng giao dịch](ARCHITECTURE.md#quy-trình-kho-và-đơn-hàng)
- Quản lý xác nhận số tồn và doanh thu từ chứng từ, fulfillment và chứng từ hoàn. Dashboard lịch sử UCI và dữ liệu kiểm thử giữ nhãn riêng, không tính vào KPI vận hành.
- Báo cáo có nguồn và phê duyệt đúng phiên bản trước khi gửi. QA có thể tái hiện lỗi trên fixture và tạo đề xuất ticket để con người duyệt. [Automation](AI_AUTOMATION.md)

Phạm vi, phụ thuộc và điều kiện ra phiên bản được quản lý ở [Roadmap](ROADMAP.md). Nếu chưa đủ dữ liệu nguồn, chặn catalog vận hành và tiếp tục xây phần luồng kho/thanh toán trên môi trường test riêng.
