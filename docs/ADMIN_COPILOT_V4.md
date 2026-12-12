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


## Final checkpoint — LLM đề xuất có xác nhận

Bật `RETAILOPS_COPILOT_LLM_ENABLED=1` trong .env local cùng reporting free-tier gate và provider đã cấu hình. Chỉ nhập yêu cầu nghiệp vụ ngắn, không nhập dữ liệu khách hàng, bí mật. Model dùng gateway Operations hiện có, ưu tiên Groq rồi Gemini nếu Groq không được cấu hình, một request/lượt, ngân sách hiện có 4/h và combined 12/h. Không gửi prompt vào DB; gateway ghi provider/token telemetry. Model chỉ đề xuất một enum tác vụ; nếu không hợp lệ hoặc provider lỗi dùng fallback cố định, không thử model thứ hai. Staff xác nhận phạm vi (token HMAC 5 phút gắn task/key/role) rồi mới tạo job như cũ. Không gửi Telegram, sửa dữ liệu, chạy SQL/shell, tùy chỉnh kỳ báo cáo hoặc tự lập chuỗi hành động. Các nút nhanh vẫn dùng rule. Không thay đổi worker/OpenClaw runtime; model routing thực tế cần kiểm thử bằng câu tự nhiên và bằng chứng routing/telemetry. Cảnh báo Telegram tự động chưa triển khai; mọi gửi hiện tại vẫn qua Approval Center. Lịch cần nghiệm thu sau Publish.
