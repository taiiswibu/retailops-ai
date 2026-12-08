# Checkout và xử lý đơn · 07/12/2026

Cập nhật Payment: [COD và VNPAY Sandbox](PAYMENT.md). Các đoạn “chưa COD/provider” bên dưới mô tả mốc Checkout trước Payment; trạng thái mới theo PAYMENT.md.

## Quyết định và phạm vi
Khách xác nhận giỏ, người nhận và cách nhận; nhân viên xác nhận, chuẩn bị và bàn giao đơn có audit. Pain point: giỏ mất sau tải lại, thiếu snapshot địa chỉ và chưa tách tiến độ xử lý khỏi stock/payment. Baseline là SQL/state machine, không LLM hoặc dịch vụ mới. Owner: khách chịu trách nhiệm thông tin nhận/chấp nhận phí; nhân viên chịu trách nhiệm chứng từ xử lý; Admin quản lý expiration policy. Persona vẫn là giả thuyết, chưa customer validation/ROI.

DoD: giá/tồn tính lại ở backend; snapshot không đổi khi địa chỉ sửa/xóa; owner khác không đọc/ghi được; retry không giữ kho hai lần; race không oversell; xuất đúng FEFO và đủ điều kiện hạn; hết hạn không xác nhận; sai version không chuyển trạng thái; không có paid hoặc callback thành công giả. Input thiếu: giá bán/chứng từ stock thật, biểu phí giao, cấu hình merchant. Không lấy giá tham chiếu làm giá bán.

## Đã triển khai

- Tái sử dụng giỏ hiện có; localStorage chỉ giữ sản phẩm công khai/số lượng/checkout key, không token, địa chỉ hoặc session. Có sửa/xóa, reload vẫn còn; dữ liệu giá/tồn lấy lại trước xác nhận. Backend tính tổng và so expected_total_vnd; giá đổi trả 409 để khách kiểm lại. Tạo key mới khi sửa giỏ; retry cùng key trả cùng đơn, thay payload cùng key bị từ chối. Giỏ tối đa 30 dòng, 99 mỗi dòng; tổng VND nguyên trong giới hạn số nguyên an toàn JS.
- Sổ địa chỉ riêng từng khách, CRUD tối đa 20 địa chỉ; checkout nhận address_id hoặc thông tin trực tiếp, sao chép người nhận/điện thoại/địa chỉ/locality vào đơn. Không xuất địa chỉ khách ra log hoặc giỏ localStorage. Sửa/xóa sổ không đổi snapshot.
- Nhận tại cửa hàng: không phí giao. Giao đến địa chỉ: chưa có biểu phí; shipping_fee_vnd=null, UI nói tổng tiền hàng chưa gồm phí. Nhân viên báo phí có evidence/version, khách chấp nhận đúng version trước khi được confirmed. Không đoán phí 0 và không tự thu tiền. Tổng hiển thị = total_vnd (tiền hàng) + shipping_fee_vnd khi có báo phí.
- order_state: held → pending_payment (nếu cần) → confirmed → preparing → shipping → completed; cancelled/expired trước xuất. payment_state riêng, hiện giữ unpaid; shipping_state riêng not_started/preparing/in_transit/delivered/cancelled. Hoàn thành giao nhận không đồng nghĩa đã thu tiền. Chưa có nghiệp vụ ghi nhận COD đã thu hoặc refund.
- `retail.orders.status` tiếp tục là trạng thái reservation cũ để không phá Inventory/BI: reserved đến lúc xuất; shipping gọi close_hold confirmed, tiêu thụ allocation/stock đúng một lần. Khóa order rồi product, FEFO/reservation/transactions cũ giữ nguyên. Đơn managed phải qua tuyến xử lý đơn, không bypass bằng nút dispatch Inventory cũ. Khách không hủy sau xuất. Hủy lặp/đua với expiry vẫn idempotent; legacy dispatch/cancel giữ tương thích.
- Admin → Đơn hàng có tìm mã/email/người nhận, lọc lifecycle, phân trang, snapshot/dòng hàng/tổng/phí, lịch sử state, actor staff:UUID, evidence và version. Khách chỉ xem chi tiết/duyệt phí/hủy đơn của mình. Event hủy/hết hạn ghi đồng bộ với trạng thái reservation.
- PaymentProvider là Protocol create_payment/verify_notification; UnavailableProvider luôn 503, không giao dịch tiền thật, không callback giả. Không nhúng API key. Không thêm webhook công khai hoặc endpoint tự đánh dấu paid.
- Không tạo workflow n8n rời rạc hoặc notification tự động. Master/Agent Center hiện có giữ nguyên; order_events lưu lịch sử để nối một nhánh Master sau khi chốt policy. Chưa có realtime order webhook vào Master trong milestone này (không cần để checkout chạy đúng).

## API mới và tương thích

Tiền tố /api/v1/store. Customer cookie riêng; browser writes cần X-RetailOps-Action: store. Staff routes vẫn kiểm Admin/Manager, không chấp nhận service token như nhân viên.

- GET/POST addresses, PUT/DELETE addresses/{id}.
- POST orders: key, items, recipient hoặc address_id, fulfillment pickup/delivery, expected_total_vnd. Luồng thiếu người nhận chỉ còn compatibility fixture trong DB retailops_test_*; production từ chối.
- GET orders và orders/{id}; POST orders/{id}/cancel, accept-fee (version/evidence), payment (503 chưa cấu hình).
- GET staff/order-management?q=&state=&offset=, GET staff/order-management/{id}; POST staff/order-management/{id}/{action} với version/evidence, quote thêm shipping_fee_vnd. Không thay các tuyến BI/Inventory cũ.

## Bằng chứng thực tế

- Base local/remote fix/catalog-quality 1480ac5 đã đối chiếu; nhánh feature/checkout. Main/untracked người dùng giữ nguyên. Ba script chỉ local, không commit/push.
- Lượt đầu không chạy được DB tests do Docker Desktop tắt, không tính là pass. Sau bật DB: test_checkout 2 passed /11.84s; phát hiện hai lỗi tương thích hủy ở regression và sửa. Lượt cuối `RETAILOPS_TEST_POSTGRES=1 OPENBLAS_NUM_THREADS=1 python -m pytest tests/test_checkout.py tests/test_inventory.py tests/test_operating_catalog.py tests/test_staff_authentication.py tests/test_admin_portal.py -q --tb=short`: **21 passed /71.23s**. Gồm ownership địa chỉ/đơn, snapshot sửa/xóa, quote acceptance, giá đổi, duplicate/concurrent checkout, hết hạn/trả reservation, state sai/version, service denial, FEFO/stocktake/receipt, auth/audit/BI và reconciliation []. Không gọi đây là full suite/CI remote.
- `npm run check`, `npm run build`, host `pip check` đạt. Bundle cuối 546.60 kB còn cảnh báo >500 kB.
- Playwright Edge: 5184 → API 8013 → retailops_test_checkout_browser_20261207. Metadata một SKU Barilla Basilico/GTIN8076809513739 được đọc từ DB vận hành, copy read-only; giá 15.000 VND, tồn 5, supplier/PO/receipt/customer/đơn đều TEST. Có banner TEST và Telegram mock. Add → login → reload còn giỏ → quantity2/tổng30.000 → recipient snapshot → checkout; staff login → confirmed/preparing/shipping/completed, vẫn unpaid, audit nhân viên. Hai ảnh dưới chỉ chứa dữ liệu TEST; không password/credential.
- Backup ngoài repo trước migration (23.721.788 bytes). Restore riêng retailops_restore_checkout_20261207, migration015 rollback/repeat đạt. Rebuild API healthy; live historical1.067.001, products118, orders0, addresses0, staff1. Không nhập giá/tồn/customer/giao dịch TEST vào DB vận hành. Không đổi volume, credential, API keys, workflows hoặc chạy lại ingestion.

![Checkout TEST](checkout/checkout-test.png)
![Admin xử lý đơn TEST](checkout/orders-admin-test.png)

## Chuẩn bị VNPAY Sandbox và giới hạn

Cần merchant Sandbox được cấp, TmnCode/HashSecret và URL provider đúng môi trường (chỉ để .env/credential ngoài Git), return/IPN HTTPS được provider chấp nhận, quy tắc phí và expiry đã chốt. Milestone sau phải bổ sung attempt/reference duy nhất, ký/xác minh IPN server, đối chiếu tổng gồm phí/currency, callback duplicate/sai chữ ký/sai tiền, query reconciliation, thanh toán đến sau expiry và refund/unknown outcome. Không tin return URL của browser là bằng chứng paid. [Tài liệu provider cần xác minh lại khi tích hợp](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html); trang không truy cập được qua công cụ trong phiên này, chưa kiểm chứng cấu hình merchant hoặc callback thực tế.

Live chưa có giá bán/stock chứng từ để mua; đây là blocker dữ liệu, không bỏ gate để mở bán. Expiration worker giữ cấu hình cũ (chỉ chạy khi explicit bật); cần Admin chốt lịch/chạy expire trước pilot, không tự bật lịch hoặc gửi notification. Hoàn tiền/return, COD collection, carrier tracking, real payment, order realtime vào Master, server-side cart đồng bộ nhiều thiết bị còn ngoài phạm vi. Giỏ hiện lưu theo trình duyệt và dữ liệu không nhạy cảm.
