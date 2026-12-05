# Chiến lược kiểm thử, DevOps và sự cố

Phân biệt thế nào là PASS: local có command, revision, thời điểm và DB/mode, fixture có danh tính môi trường, sandbox provider có correlation ID đã lọc. CI chỉ ghi PASS khi run thật xanh. Không chạy test phá dữ liệu trên DB vận hành. Bộ pytest có thể dùng PostgreSQL loopback để tạo DB fixture riêng. Playwright dùng browser profile riêng và data scenario có thể lặp.

| Lớp | Phạm vi và cổng |
|---|---|
| Unit | Decimal/currency, GTIN, hash, phân loại danh mục, promotion, chuyển trạng thái hợp lệ, chữ ký provider với vectors công khai, tiền hoàn tối đa, FEFO và hết hạn. |
| Integration PostgreSQL | Khóa checkout song song cho suất cuối, replay khác payload, nhận hàng từng phần, stock consumption/release một lần, race IPN/expiry, refund retry, snapshot/rollback. Migrate fresh, migrate lại và so ledger/balance. |
| API và security | 401/403/404 chủ sở hữu, role/store, session revoke, CSRF và rate limit nơi phù hợp, validate schema, SSRF redirect deny, output encode và secret log redaction. Dùng fixtures phòng thủ và URL giả. |
| Payment | Fake adapter cho success/fail/duplicate/late/invalid signature/amount/ack, query sau timeout, full/partial refund và đối soát có chênh. Sau khi có quyền, chạy VNPAY sandbox trong mode riêng, verify return không cập nhật tiền, kiểm callback thật và replay. |
| Data Quality | Reconcile accepted/rejected/duplicate, 30 mẫu có nguồn, toàn tập kiểm ảnh và giá nếu gate catalog đầy đủ, retry + checkpoint + quyền. Source test fixture chạy CI. Pilot live khi điều khoản cho phép và có quota. |
| UI E2E | Tìm → giỏ → checkout → trạng thái → admin. Kho nhận/kiểm/giao. Support đọc đúng chủ. Report draft → edit → approval → delivery mock. Test desktop/mobile, trống/lỗi, retry và keyboard. Ảnh bỏ PII, token và thông tin tài khoản. |
| Agent | Grounding, bài test tiếng Việt, từ chối prompt injection và sai quyền, fallback khi model lỗi, hành động ghi cần approval và dữ liệu thiếu hiển thị đúng. |

## GitHub Actions đề xuất

Trigger pull request và push trên nhánh thực cần kiểm. Hai job tối thiểu: Python + PostgreSQL service fixture chạy lint/pytest; Node chạy TypeScript/Vite và Playwright sau khi có stack fixture. Pin dependency, dùng timeout, artifact đã lọc. Nối các job như gate trước review khi repo có quyền cấu hình bảo vệ nhánh. CI không cần UCI lớn, secret production, Telegram thật hay thanh toán live. Jobs sandbox có credential riêng và chạy có phê duyệt, không nhận secrets của fork. Hồi quy local Foundation có kết quả riêng trong [Progress](PROGRESS.md), chưa cài CI mới.

## Backup, health và sự cố

- Health sống, ready DB và queue backlog. Readiness báo rõ dữ liệu catalog thiếu nhưng vẫn phục vụ admin. Correlation ID xuyên HTTP, n8n, provider và outbox. Cảnh báo job terminal, pending tuổi cao, lệch ledger, webhook lỗi và backup cũ.
- Lưu backup đã mã hóa và khóa riêng theo retention được thống nhất. Test restore định kỳ ở DB/container riêng, so row count/hash/tiền từng loại và đo RPO/RTO. [Kịch bản](DATA_MIGRATION.md)
- Mở incident khi có nguy cơ bán vượt tồn, thu tiền lặp, lộ thông tin, hoặc catalog publish sai. On-call giữ bằng chứng lọc, đánh mức độ và dừng chức năng liên quan, ví dụ vô hiệu checkout mới trong khi vẫn đối soát payment pending. Sửa qua PR như thông thường, QA tái hiện trước/sau, phục hồi có duyệt. Chốt timeline, owner, nguyên nhân, hành động tránh lặp và tài liệu runbook. Không ghi payload thẻ, secrets hay PII vào ticket.
