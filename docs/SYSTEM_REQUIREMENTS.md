# SRS · Retail Platform

Các yêu cầu dưới đây là thiết kế đích trừ khi ghi đã chạy. Phạm vi bản Foundation là hồ sơ thiết kế và xác minh baseline.

| ID | Hợp đồng quan sát được | Cổng nghiệm thu |
|---|---|---|
| CAT-01 | Cửa hàng mới lấy bản đã phát hành, danh mục cây không tạo vòng, SKU duy nhất trong cửa hàng. Tách nguồn tham chiếu khỏi SKU kinh doanh, giá bán có hiệu lực. | Bản chưa duyệt trả danh mục rỗng, không checkout. Giá bán và nguồn truy được theo phiên bản. Data gate ở [Data Sources](DATA_SOURCES.md). |
| SRC-01 | Nguồn allowlist, URL/redirect xác thực, rate limit, checkpoint và staging. Worker trả job ID trước khi xong, review độc lập trước publish. | 503/duplicate phục hồi cùng ID. So count/hash. Service thu thập không có quyền publish. Pilot collector đã chạy. |
| IAM-01 | Phiên khách chỉ đọc tài nguyên của mình. Nhân viên dùng định danh cá nhân, role và phạm vi cửa hàng. Service identity tách khỏi người dùng và giới hạn tuyến. | Cookie khách và nhân viên tách biệt; Admin/Manager có tài khoản riêng, logout/khóa thu hồi session, audit UUID. Service chỉ gọi tuyến service, token chung không đăng nhập staff. [Bằng chứng local](STAFF_AUTHENTICATION.md); hiện một cửa hàng, phân phạm vi nhiều cửa hàng chưa triển khai. |
| STK-01 | Nhận hàng theo PO, theo lô và hạn dùng. Ledger append-only. Dự trữ giữ dưới khóa hàng. Đếm tồn có phiên bản và phê duyệt điều chỉnh. | Khi tranh suất cuối chỉ một order có reserve. Không xuất lô hết hạn. Dự trữ quá hạn được giải phóng một lần. Đối chiếu ledger với số tồn đọc nhanh. |
| ORD-01 | Checkout có key và fingerprint. Tổng tiền tính phía server, lưu snapshot. Order và stock reservation commit cùng lúc, sự kiện vào outbox. | Retry trả lại đúng đơn, giao/nhả kho hợp lệ, event trùng không đổi tồn. Tra cứu trạng thái theo quyền. |
| PAY-01 | Thanh toán hosted VND. Chỉ IPN hợp lệ hoặc kết quả reconciliation tin cậy xác nhận payment. Payment/refund có state và audit riêng. | Sai chữ ký/số tiền, replay, timeout, trễ, đảo thứ tự và partial refund được test bằng fakes trước sandbox provider. Cấm lưu PAN/CVV. |
| SUP-01 | Trợ lý tiếng Việt tìm kiếm, lọc, so sánh và gợi ý giỏ dựa trên dữ liệu. Chỉ đọc thanh toán/đơn của khách có quyền. Có đường chuyển người. | Trả nguồn, yêu cầu đăng nhập khi cần, từ chối khi thiếu dữ liệu, không thay giá/giỏ/đơn/tiền nếu không có quy trình xác nhận do hệ thống kiểm soát. |
| OPS-01 | Master dispatch và retry theo ID, chạy report có approval, log correlation ID, quản lý incident và trạng thái. | Retry one effect, rollback đã diễn tập, vận hành đọc health/error/latency và tìm log mà không cần secret. |
| BI-01 | Báo cáo store dựa trên dữ liệu thật. Chế độ lịch sử và sandbox hiện hữu gắn nhãn riêng, mọi tổng tiền nhóm theo currency. | Baseline chỉ có historical/sandbox. Khi có dữ liệu vận hành, đối soát báo cáo bằng truy vấn độc lập và giữ giá trị thiếu là null. |

## Phi chức năng và ranh giới

- Windows PowerShell, Docker Desktop, PostgreSQL, Python/FastAPI, React/TypeScript và n8n. Giữ chung PostgreSQL với schema có ownership, dùng DB test ngắn hạn hoặc instance biệt lập. Không thêm hạ tầng phân tán cho v1.
- Sử dụng local loopback mặc định. Chỉ sandbox callback thanh toán có đường TLS giới hạn trong phiên thử được cấp quyền. Secrets qua config riêng, redact log và không in raw payload có PII. Update giá có optimistic version. Write giao dịch dùng transaction và idempotency.
- Mục tiêu đề xuất trên laptop 16 GB: khi test 10 kết nối fixture và một job crawl, p95 đọc catalog qua API ≤ 500 ms, checkout DB-only ≤ 1 giây. Loại latency provider khỏi số này, ghi riêng lượng dữ liệu và tải. Chưa chạy benchmark tải. Job nhận và trả ID dưới 2 giây ở môi trường đo khi DB sẵn sàng.
- Khả năng phục hồi đề xuất: RPO tối đa 24 giờ, RTO 2 giờ ở pilot nội bộ, đo sau bài restore. Kiểm tra startup, migration và rollback trước nâng cấp. Không cam kết SLA cho cửa hàng thật khi chưa đo.
- Lỗi API có mã ổn định: 401/403 khi thiếu quyền, 409 khi xung đột/replay đổi payload, 422 khi dữ liệu nghiệp vụ sai, 503 khi dependency thất bại. UI phân biệt loading, trống và lỗi, điều hướng bàn phím và mobile.

Ma trận kiểm thử chi tiết ở [Test Strategy](TEST_STRATEGY.md).
