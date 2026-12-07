# Payment · 07/12/2026

## Decision card và Definition of Done

Khách chọn cách trả tiền; nhân viên bán hàng xác nhận tiền thực nhận; quản lý đối chiếu tiền còn phải thu. Pain point: giao thành công dễ bị hiểu là đã thu tiền, thao tác retry dễ ghi hai lần. Dữ liệu cần: tổng đơn và phí được khách chấp nhận, reservation/fulfillment, mã chứng từ và căn cứ, staff UUID, attempt/reference provider. Thiếu merchant Sandbox và endpoint HTTPS được VNPAY chấp nhận. Persona là giả thuyết; chưa customer validation hoặc đo ROI.

Baseline: SQL, transaction và form hiện có; không AI, Agent hoặc menu mới. Owner COD là nhân viên ghi nhận chứng từ; quản lý xử lý khoản cần kiểm tra. DoD: thu đúng tổng gồm phí; giao không tự paid; retry không nhân tiền/stock; hủy trả giữ kho; tiền đến muộn không hồi sinh đơn; owner/quyền/CSRF giữ nguyên; DEMO/LIVE tách database và merchant namespace. Metric đo là chênh số tiền/ledger và số tình huống kiểm thử, không coi là doanh thu hoặc lợi ích khách hàng.

## COD

Checkout mặc định COD, có nhãn phương thức và lựa chọn VNPAY Sandbox bị khóa khi chưa cấu hình. Admin → Đơn hàng có form thu COD khi shipping/completed, yêu cầu số tiền chính xác, mã chứng từ, căn cứ và checkbox xác nhận. API kiểm staff Admin/Manager, version, trạng thái, tổng gồm phí, khóa order và unique receipt/order/reference/request key. Replay phải đúng payload và actor; key mới hoặc mã chứng từ dùng lại bị 409. Đơn completed vẫn unpaid đến khi ghi chứng từ. Không hỗ trợ thu từng phần, sửa/xóa chứng từ hoặc hoàn tiền tự động.

Trạng thái đơn, thanh toán và giao nhận độc lập. Đơn cũ giữ phương thức unspecified, không gán ngược thành COD. Chi tiết đơn có chứng từ tiền, staff UUID/thời gian và lịch sử đối soát; không chứa merchant secret.

Thống kê toàn database hiện tại: `collected_vnd` = tổng chứng từ thu; `outstanding_vnd` = tổng hàng + phí đã chấp nhận của đơn chưa paid, loại cancelled/expired; đơn chờ phí đếm riêng; khoản tiền cần review đếm riêng. Bộ lọc bảng đơn không lọc tổng; UI ghi rõ phạm vi, currency/môi trường/as-of. Tiền đã thu có thể gồm khoản đang chờ hoàn thủ công; đây không phải doanh thu kế toán hoặc tiền thu ròng sau hoàn.

## VNPAY Sandbox · adapter đã kiểm thử mock, chưa nghiệm thu provider

Đã GET HTTP200 tài liệu chính thức trên máy local ngày 07/12/2026: [PAY 2.1.0](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html), [querydr/refund](https://sandbox.vnpayment.vn/apis/docs/truy-van-hoan-tien/querydr%26refund.html). Web reader lỗi; bản text local ở output/playwright/payment/*-official.txt. Đối chiếu HMAC-SHA512, percent encoding/sắp xếp tham số, Amount×100, mã phản hồi IPN và thứ tự ký querydr; tài liệu querydr hiện tại có PromotionCode/PromotionAmount ở cuối chữ ký response. Chưa có kết nối merchant hoặc thanh toán provider thật.

Tái sử dụng Protocol PaymentProvider; adapter chỉ có URL sandbox cố định, không production URL. Một attempt duy nhất mỗi đơn, reference UUID, snapshot tổng/merchant/môi trường/expiry, retry trả cùng URL. Attempt đã failed/expired không tạo lần thu mới; nhân viên đối soát và giải quyết thủ công. Báo phí bị khóa sau khi tạo attempt. Timestamp Asia/Ho_Chi_Minh, DB timestamptz; tiền VND nguyên.

- POST `/api/v1/store/orders/{id}/payment`: owner + browser-write, tạo URL ký sau khi tổng/phí được chốt; thiếu merchant trả503, không tạo receipt.
- GET `/api/v1/store/payments/vnpay/return`: kiểm chữ ký và trả lời chỉ là browser return (`settled:false`); không ghi tiền. Cấu hình URL qua storefront proxy và mở Đơn của tôi để xem trạng thái backend.
- GET `/api/v1/store/payments/vnpay/ipn`: server xác minh chữ ký/merchant/reference/tổng/mã giao dịch. Tham số lặp bị loại; kết quả thành công cần cả ResponseCode/TransactionStatus00 và mã transaction số khác0. RspCode97/01/04/02/99 cho sai chữ ký/không có attempt/sai tiền/đã xử lý/xung đột. Chỉ callback ký hoặc querydr đã xác minh mới ghi receipt.
- POST `/api/v1/store/staff/payments/orders/{id}/reconcile`: staff gọi querydr server, timeout15s/no redirects, kiểm chữ ký response và reference/tổng. Timeout hoặc phản hồi không xác minh giữ nguyên payment và ghi check thất bại. Không có nút tự paid VNPAY.
- IPN trùng hoặc mã transaction dùng cho đơn khác không cộng tiền. Failure không ghi receipt; success đến sau failure vẫn ghi receipt duy nhất. Tiền đến sau hủy/expiry được ghi nhận paid có review_required, giữ trạng thái đơn/kho. Hủy hoặc hết hạn sau khi paid cũng đánh dấu cần quản lý kiểm tra/hoàn thủ công. Không tự hoàn tiền hoặc gửi thông báo.

Cấu hình bằng environment ngoài Git: xem `.env.example`. DEMO dùng `RETAILOPS_DEMO_VNPAY_*`; fixture PostgreSQL riêng dùng `RETAILOPS_TEST_VNPAY_*`. LIVE luôn chặn adapter Sandbox, không đưa tiền mô phỏng vào database vận hành. Cần SANDBOX=1, TMN_CODE, HASH_SECRET, RETURN_URL và IPN_URL HTTPS được merchant đăng ký. Launcher Demo chỉ đọc PG từ .env; biến merchant Demo phải nạp vào environment phiên khởi động, không đặt trực tiếp trên command line hay browser. Hai bộ DEMO/TEST không dùng chung; không cấu hình merchant production. IPN_URL là cấu hình đăng ký provider, không phải tham số gửi trong URL pay. Không tự mở tunnel, đổi credentials hoặc đăng ký dịch vụ.

## Backup, đo thực và giới hạn

Backup trước migration ngoài Git: `D:/Code/retailops-backups/payment-20261207/demo-before.dump`, 194864bytes, SHA256 `f0927be8c5553c4a6ee3565e46f3a6e370a2d23b841d42d155baaabb37acb688`. Restore riêng `retailops_restore_payment_20261207`; migration016 rollback rồi repeat đạt. DEMO migration repeat giữ nguyên5đơn/tổng137000VND. LIVE không migration, không business write. Không xóa DB/volume/đổi password.

Browser Edge/Playwright thật tại4180: chọn SKU → thêm giỏ → đăng ký khách DEMO → COD15000 → duplicate checkout cùng đơn → Admin confirmed/preparing/shipping/completed vẫn unpaid → ghi chứng từ → paid/receipt1. Exact replay200, key mới hoặc evidence khác409; khách vào tuyến staff401; thu tăng15000/phải thu giảm15000; tồn khả dụng25→24 đúng1 lần. Đơn COD thứ hai hủy bằng UI và hủy lại200, trả reservation; reconciliation=[]; không pageerror. Admin390px không tràn. Đây là tiền/stock/chứng từ DEMO mô phỏng; không thu tiền thật.

Evidence ngoài Git: `output/playwright/payment/browser-results.json`, ảnh01-checkout-cod,02-customer-unpaid,03-completed-unpaid,04-admin-paid-totals,05-admin-mobile,06-customer-paid-history.png. Kết quả pytest/build cuối nằm đầu PROGRESS. Không có kết quả sandbox success, CI mới hoặc customer validation được suy diễn.

Bước tiếp: chủ máy nghiệm thu COD4180; chuẩn bị merchant Sandbox + Return/IPN HTTPS đã đăng ký; sau đó test provider thật (pay→IPN→querydr) trước khi đánh dấu đạt integration. Hoàn tiền, reversal/chargeback và thanh toán nhiều lần nằm ngoài MVP; các trường hợp cần kiểm tra giữ audit để quản lý xử lý. Chưa mở LIVE bán hàng hoặc production.
