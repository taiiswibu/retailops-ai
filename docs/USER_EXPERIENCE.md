# Đơn giản hóa trải nghiệm · 07/12/2026

## Decision card và Definition of Done

- Người dùng giả định: khách DEMO chọn và đặt hàng; Admin xử lý đơn. Chủ shop chịu trách nhiệm xác nhận giá/tồn, người nhận và căn cứ xử lý. Chưa phỏng vấn khách hàng hoặc đo ROI.
- Vấn đề: thông tin kỹ thuật lấn nội dung mua, hàng không mua được xuất hiện sớm, mã đơn dài, menu nhiều mục và danh sách đơn khó quét.
- Dữ liệu: catalog/ảnh/nguồn đã công bố, giá được duyệt, tồn sellable và snapshot order_items; tất cả giao dịch kiểm thử ghi riêng `retailops_demo`. Không suy ra tồn hay giá thị trường từ UCI. 94 SKU chưa thể mua vẫn giữ lý do khóa.
- Baseline: SQL xếp hạng trước LIMIT/OFFSET, React/API hiện có; không cần AI hoặc schema mới. UUID backend giữ nguyên; mã 12 ký tự đầu chỉ phục vụ hiển thị, không cam kết duy nhất. Mã đầy đủ luôn có trong chi tiết.
- Tiêu chí: tìm → giỏ → checkout → xem đơn → Admin xử lý thành công; tổng 46.000đ (2 × 15.000 + 16.000), lượt Mua ngay 15.000đ; quyền/giá/tồn/phiên bản vẫn được kiểm tra backend. Responsive không tràn trang; lỗi có thông báo và thao tác khóa khi đang gửi.

## Bằng chứng local thực chạy

- `pytest.main(['tests/test_checkout.py','tests/test_operating_catalog.py','tests/test_staff_authentication.py','tests/test_demo_isolation.py','tests/test_demo_seed.py','-q','--tb=short'])`, qua `.venv/Scripts/python.exe`, PostgreSQL bật và OPENBLAS_NUM_THREADS=1: **15 passed / 45.23s**. Credentials PostgreSQL được đọc allowlist vào RAM từ cấu hình local, không ghi log. Fixture database riêng; Telegram mock. Có assertion mới cho tóm tắt đúng chủ đơn, tìm mã ngắn, ưu tiên hàng mua được và phân trang; hồi quy concurrent/idempotency/giá/expiry/quyền giữ nguyên.
- `npm.cmd run check --prefix frontend`, `npm.cmd run build --prefix frontend -- --outDir dist-demo`, `python -m pip check`, `git diff --check`: đạt. Bundle chính 551,58 kB có cảnh báo >500 kB; chưa tối ưu bundle trong phạm vi này.
- Playwright CLI 0.1.25 + Edge trên 4180: 118 sản phẩm / 24 mua được, trang đầu 12/12 mua được; tìm Barilla, tìm trống, mở metadata/attribution, thêm nhiều SKU, tăng/giảm/xóa/reload, đăng ký, địa chỉ, checkout, mã ngắn và chi tiết. Mua ngay thêm giỏ và checkout riêng. Đây là giao dịch DEMO, không thanh toán thật.
- Playwright Edge trực tiếp bổ sung cho Admin: đăng nhập bằng DPAPI trong RAM, không lưu trace/storage state/credential; bốn nhóm menu, bảng/tìm mã ngắn/lọc trạng thái/rỗng, chi tiết; hai đơn phiên này đều qua confirmed → preparing → shipping → completed, payment vẫn unpaid. Chỉ thấy thao tác phù hợp, form ẩn sau kết thúc. Dashboard và Agent Center tải thành công; không gọi provider hoặc gửi thông báo.
- 390 × 844: catalog, chi tiết, giỏ, đơn khách, đơn Admin, Dashboard, Agent Center không tràn trang. Admin orders đo scrollWidth=innerWidth=390; bảng có khung cuộn ngang riêng. Desktop 1440 × 1000. Các lượt khách không có console/network lỗi; Admin có 401 guest session dự kiến, không có lỗi JS/API bất thường.
- Chứng cứ ngoài Git: `output/playwright/user-experience/{customer.js,customer-extra.js,admin.cjs,admin-results.json}` và ảnh cùng thư mục. Không phải CI hoặc customer validation. Kiểm tra trang không thay thế full audit; không tạo 31 đơn chỉ để thử nút trang sau (trạng thái vô hiệu ở trang đầu và API phân trang đã được kiểm tra).
- Đối soát chỉ đọc cuối lượt: LIVE 118 sản phẩm / 0 đơn; DEMO 118 sản phẩm / 5 đơn (3 completed, 1 cancelled, 1 expired), tất cả unpaid. Hai đơn mới của phiên này có tổng 61.000đ và 4 units mô phỏng, không phải doanh thu thật.

## Lỗi sửa và giới hạn

Tổng đơn pickup trước đây ghi chờ phí được sửa thành phí 0/tổng xác định. Menu thao tác trước đây cho chọn quote cho pickup hoặc bước nhảy không hợp lệ; UI mới chỉ hiện bước phù hợp, backend vẫn là nơi quyết định. Chưa Payment, OpenClaw, Agent mới, thông báo thật hoặc tối ưu kho chuyên sâu. Kiểm thử Agent Center chỉ xác minh tải trang, không đánh giá provider. Mã ngắn có khả năng trùng prefix; dùng mã đầy đủ khi cần đối chiếu. Chưa có phép đo usability với khách thật.

Giải thích phỏng vấn: giảm thông tin trước quyết định mua, dùng SQL và snapshot đã có để bảo đảm dữ liệu đúng; đo bằng luồng browser và hồi quy quyền/giá/tồn, thay vì tuyên bố tăng doanh thu hoặc tiết kiệm chưa đo. Bước tiếp: chủ máy nghiệm thu DEMO và thu phản hồi trước khi mở rộng.
