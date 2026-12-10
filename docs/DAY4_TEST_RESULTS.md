# Báo cáo kiểm thử Day 4

| Phép kiểm | Môi trường | Bằng chứng chạy |
|---|---|---|
| Day 1–4 pytest | PostgreSQL local, cơ sở dữ liệu fixture riêng | **20 passed trong 22,47 giây** từ `pytest -q -s --tb=short`. Product API, tài khoản, CSRF, giỏ/giá, concurrent duplicate, state machine, quyền sở hữu, webhook service role, retry/replay, policy version, từ chối prompt injection và rate limit. Test Telegram và provider sử dụng mock. |
| ETL và BI hồi quy | Docker PostgreSQL với snapshot UCI hiện hữu | `retailops.load --check` đối soát 1.067.001 dòng hợp lệ và 370 loại. `retailops.verify_analytics` khớp 5 KPI ở 2 lát cắt, RFM 4.297 khách và 395.084 dòng có mã, kiểm tra 11 tuyến HTTP. |
| Master Day 3 sau khi publish Day 4 | n8n 2.50.7 và PostgreSQL local, Telegram mock | Master tạo 3 bản nháp. Gửi trước duyệt trả 409. Trình, duyệt, gửi đúng một lần với delivery mock. Gửi lần hai trả 409. |
| Auth, dedup và phục hồi n8n | Master trên n8n local, API và PostgreSQL thật | Thiếu auth trả 403. Dừng n8n, checkout vẫn commit với £0,85 và outbox ghi lỗi transport. Sau khi khởi động lại, lần thử thứ hai được xác nhận. Phát lại cùng event qua webhook trả 200, giữ nguyên dấu thời gian audit. |
| Giao diện | Playwright CLI trên Edge và stack local | Đăng ký, đăng xuất và đăng nhập, tìm `mug` dưới £10, chi tiết nguồn, thêm giỏ, tăng số lượng, checkout, xem đơn, hỏi Agent, khách thứ hai bị chặn, màn hình nhân viên nhận mã hợp lệ, chuyển qua ba trạng thái, Sandbox Analytics. Viewport 390 px không tràn ngang, Tab có focus. |
| Canvas n8n | Export local đã publish và trình duyệt n8n cô lập | Export xác nhận 49 node ban đầu được giữ, Master mới có 53 node và WF10. Ảnh là editor n8n cùng phiên bản dùng cùng JSON đã loại credential values. |

Kiểm tra tĩnh dùng `npm run check`, `npm run build`, `python -m pip check` và `git diff --check`. Node 26.13.1, PostgreSQL 16 và n8n 2.50.7. Chiến lược giữ dataset gốc và hai volume, dùng bản ghi sandbox từ thao tác test. Không chạy Telegram thật hoặc API trả phí trong hồi quy.

[Storefront](day4/store.png) · [Danh mục](day4/catalog.png) · [Điện thoại](day4/mobile.png) · [Hỗ trợ](day4/support.png) · [Xử lý đơn](day4/staff.png) · [Analytics](day4/analytics.png) · [Canvas n8n](day4/n8n.png)

[Hợp đồng và giới hạn](DAY4_COMMERCE.md) · [Bộ đánh giá và số đo hỗ trợ](DAY4_SUPPORT_EVALUATION.md)
