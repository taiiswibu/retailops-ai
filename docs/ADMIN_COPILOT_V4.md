# Admin Copilot V4 — checkpoint tích hợp

Staff UI → FastAPI (staff auth, định tuyến câu hỏi theo quy tắc, UUID job) → agent_runs
→ worker Windows hiện có (thread riêng, không mở cổng/process) → OpenClaw loopback tools
→ health / metadata / n8n Master reporting / read-only QA → lưu checkpoint → UI.

Không chuyển prompt người dùng vào LLM. V4 checkpoint là định tuyến quy tắc + thực thi tool OpenClaw thật, chưa phải LLM agent tự lập kế hoạch. Reporting tạo ba nháp Sales/Admin/AI Ops theo kỳ mặc định 30 ngày; Admin report gồm tình trạng kho. Chưa gọi workflow Inventory riêng vì workflow kho còn xử lý giữ hàng hết hạn. QA dùng thread riêng để không chặn worker Playwright. Không chạy fixture, tự gửi hoặc tự sửa code. Không thêm database, migration, Docker service, worktree, model hoặc Master mới.

## Nghiệm thu

- python -m pytest tests/test_admin_copilot.py tests/test_portfolio_telegram.py tests/test_quality_contracts.py -q
- node --check openclaw/retailops/index.js
- npm --prefix frontend run build
- Cần worker Windows và OpenClaw đang chạy, restart đúng tiến trình hiện có sau cập nhật; không install lại. Prepare lại config để nạp tool thứ bảy, chỉ khi gateway đã dừng.
- Cần Master đã publish, webhook reporting/QA có đúng credential. Thử health trước, reporting sau, rồi QA. Kiểm report ID/execution ID trong n8n/Approval Center. Không kết luận PASS chỉ từ readiness.
- Telegram mặc định mock, lịch tắt. Sau khi chủ dự án tự thiết lập bot và chat riêng, có thể đặt RETAILOPS_ADMIN_DELIVERY=telegram, RETAILOPS_PORTFOLIO_TELEGRAM_ENABLED=1, TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID trong .env local. Webhook delivery mặc định trỏ Master nội bộ. Không đưa token vào chat/Git/log. Adapter chỉ chấp nhận chat ID dương riêng. Chỉ duyệt/gửi phiên bản sau khi kiểm đích; báo cáo cũ duyệt ở mock không tự gửi thật. Nội dung Telegram portfolio có prefix mô phỏng, không gửi khách hàng. Chưa gửi tin thật, chưa bật lịch.
- Kiểm tra dung lượng C trước khi rebuild riêng API. Giữ RETAILOPS_RAG_ONNX và model dir như V3, không rebuild toàn bộ. Giữ App.tsx local.
- Cần nghiệm thu LIVE thật. Không tuyên bố đã chạy OpenClaw/n8n/Telegram từ commit này.
