# Thiết kế thanh toán VND

## Provider đề xuất

| Provider | Sandbox, tài khoản và phí | IPN, đối soát và hoàn | Đánh giá local |
|---|---|---|---|
| **VNPAY** | Có sandbox riêng và đăng ký thông tin test qua portal. Production cần xác minh hợp đồng merchant và biểu phí áp dụng. Chưa có báo giá cho RetailOps. | Signed request/IPN bằng secure hash theo spec 2.1.0. Có truy vấn giao dịch và hoàn tiền sandbox. Chỉ dựa trên IPN hợp lệ hoặc đối soát server. | Chọn cho MVP vì có môi trường cách ly và khả năng kiểm tra tạo, truy vấn và hoàn. Local dùng adapter giả trước, sau đó endpoint callback giới hạn khi đã được duyệt. [Tích hợp](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) · [Biểu phí](https://vnpay.vn/bieu-phi-dich-vu-0f61zmr3hwgs) |
| MoMo | Có test host riêng, yêu cầu thông tin tích hợp merchant và thủ tục MoMo for Business. Phí merchant cần báo giá theo phương thức/hợp đồng. | IPN/request ký HMAC SHA-256 theo phương thức. Có API hoàn tiền và query refund. | Phương án tiếp theo nếu quy trình xác thực merchant và nhu cầu người dùng phù hợp. [Onboarding](https://developers.momo.vn/v3/docs/payment/onboarding/integration-process/) · [Refund](https://developers.momo.vn/v3/docs/payment/api/payment-api/refund/) |
| payOS | Tài liệu ghi giao dịch thử chạy trên môi trường thực. Có gói phí và điều kiện kênh, phí thực tế tùy gói/đối tác. | Payment links, webhook có HMAC, truy vấn link. Payout là dòng tiền riêng cần quyền và đối soát, không giả định refund tự động. | Chỉ mock ở local vì yêu cầu không giao dịch tiền thật. [Môi trường test](https://payos.vn/docs/moi-truong-test/) · [API](https://payos.vn/docs/api/) · [Bảng giá](https://payos.vn/bang-gia-payos-2026-goi-mien-phi-goi-pro-va-cach-tinh-phi-tung-giao-dich/) |

Chọn ở mức thiết kế. Chưa đăng ký tài khoản, lấy credential hoặc gửi giao dịch. Xác nhận callback và điều kiện sandbox với provider khi triển khai. Phí production, billing, hồ sơ pháp lý, thuế, bảo mật và thỏa thuận SLA cần kiểm tra lại trước pilot thương mại.

```mermaid
sequenceDiagram
  actor C as Customer
  participant A as RetailOps API
  participant D as PostgreSQL
  participant P as VNPAY Sandbox
  participant J as Reconciliation Worker
  C->>A: Checkout with key
  A->>D: Reserve stock and persist order plus attempt reference
  A-->>C: Hosted payment redirect
  C->>P: Sandbox payment
  P-->>C: Return display only
  P->>A: Signed IPN
  A->>D: Lock order then attempt and reservations
  alt Verified, matching and timely
    A->>D: Commit paid plus order event exactly once
    A-->>P: Acknowledge after commit
  else Verified but stock hold expired
    A->>D: Record payment and reconciliation exception
    A-->>P: Acknowledge after commit
  end
  J->>P: Query unresolved attempts
  J->>D: Reconcile with same idempotent transition
```

## Kiểm soát giao dịch

- Payment attempt tách order. Trạng thái `created → pending → paid / failed / expired / review`. Payment có thể được xác nhận đến muộn sau khi order hết hạn. Mỗi attempt dùng merchant reference duy nhất và total VND snapshot. VNPAY truyền amount theo hệ số 100 trong hợp đồng. Server kiểm amount chính xác theo đơn vị đó. Provider đích được allowlist và khóa mode sandbox.
- Return URL chỉ hiển thị trạng thái từ API, không cập nhật tiền. IPN hoặc truy vấn server phải xác minh chữ ký theo canonicalization chính thức, merchant, environment, merchant reference, giao dịch, số tiền, đơn vị và mã thành công trước khi cập nhật. Event trùng được ack idempotently. Signed callback mâu thuẫn đi vào review, không ghi đè thành công. Log chỉ giữ event hash, provider/reference đã rút gọn, trạng thái và mã lỗi.
- Nếu HTTP timeout khi cấp link hoặc hoàn, khóa reference và truy vấn phục hồi trước khi tạo attempt mới hay gửi lại. Mất IPN xử lý bằng job reconciliation. Đối soát cuối ngày so reference, amount/currency, thời điểm, phí và settlement theo file/API provider và sổ nội bộ. Payment đã thu chưa đồng nghĩa có thể xuất kho.
- Hoàn tiền nhận từ quản lý hoặc ticket xác minh. Approval gắn payment/order, số tiền, lý do và version. Khi gửi hoàn, khóa payment và kiểm tổng các yêu cầu pending/success không vượt tiền thu. Trạng thái refund `requested → approved → submitted → succeeded / failed / review`. Partial refund giữ các dòng và số tiền, ghi nhận sau bằng chứng provider. Stock return xử lý riêng sau kiểm hàng.
- Tương lai production cần merchant hợp lệ, xác nhận phí và điều khoản, endpoint HTTPS giới hạn, secret rotation, đối soát/backup, test refund và quyết định go-live của con người. Agent chỉ đọc trạng thái hữu hạn. Không lưu thông tin thẻ và không expose admin/n8n qua callback.

[Ma trận kiểm thử thanh toán](TEST_STRATEGY.md)
