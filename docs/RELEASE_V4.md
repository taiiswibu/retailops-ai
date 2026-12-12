# RetailOps AI V4 — Release candidate / LIVE ONLY

## Phạm vi chốt

Portfolio Data/AI Engineering, dữ liệu nghiệp vụ mô phỏng, không kinh doanh thật. Không mở V5, không thêm dịch vụ/model/database, không DEMO. Tái sử dụng một runtime hiện có. Source V4 đã triển khai đến LLM routing; cảnh báo Telegram không qua phê duyệt, agent tự lập kế hoạch nhiều bước và production certification **ngoài phạm vi release này**. Không gọi một lần probe là SLA/ROI.

## Evidence hiện có (log chủ máy ngày 12/12/2026)

| Gate | Evidence | Trạng thái |
|---|---|---|
| Health / OpenClaw / worker | Copilot 83bb9d21-3ba9-4681-9c55-540e131350c7 | PASS readiness, không suy ra publish |
| n8n reporting | Execution #45; Copilot 802b120b-ffd0-4772-bbf0-4680ddb5b1ba | DONE: 3 draft IDs |
| Telegram private | Chủ máy xác nhận nhận tin thật sau duyệt | User-confirmed; message ID/outbox chưa đối chiếu |
| LLM planner | Groq chọn QA đúng, execution #47 | DONE một lần; chưa nghiệm thu Gemini fallback thật |
| LIVE Browser QA | Execution #48; QA 8a02db19-40b6-45ff-bf0f-692b1d299f68; Copilot 22ae5398-23c7-46b1-bde6-f0fae2c17da9 | PASS scope: 8 PASS / 1 policy BLOCKED (COD) / 0 FAIL theo log chủ máy |
| Master schedules | Stage 86 → 94 nodes | STAGED; cần publish evidence và execution theo giờ |
| Regression mục tiêu V4 | 31 pytest PASS / 2,29s; 9 Node contract PASS / 135,4087ms; TypeScript check exit thành công | PASS theo log chủ máy; không phải full regression PostgreSQL |

Report IDs execution #45: Sales `25d6a4b8-4a8c-4766-9154-3f2fa554a2e1`, Admin `971dc7af-52d1-4971-845d-4e26f6e12bc4`, AI Ops `b5fe735c-9800-47ec-9ea3-84727cfd64f5`. Không lưu token/customer data trong tài liệu.

## Retest đã đạt và các gate còn mở

23:19 ngày 12/12/2026: chủ máy gửi kết quả execution #48, OpenClaw Gateway PASS, n8n Browser QA PASS, api-health, storefront-search, product-cart, login-permissions, admin-dashboard-orders, agent-approval-center, chatbot, browser-errors-mobile đều PASS. Checkout COD BLOCKED theo scope read-only. Không suy ra checkout ghi đơn đã PASS. Retest này thay thế kết quả coverage #47, giữ #47 làm lịch sử LLM routing.

Không cần chạy lại QA chỉ vì commit tài liệu. Regression mục tiêu đã PASS theo log chủ máy: `tests/test_admin_copilot.py`, `tests/test_portfolio_telegram.py`, `tests/test_quality_contracts.py`, `tests/test_workflow_definition.py` (31 tests); `npm --prefix qa run test:contracts` (9 tests); `npm --prefix frontend run check` (tsc --noEmit). Chưa có SHA từ terminal và chưa chạy full regression PostgreSQL tại V4. Các gate còn thiếu evidence: schedule đã publish và thực thi theo giờ, delivery receipt. Có thể kết thúc phát triển và giữ nhãn Release Candidate đến khi nghiệm thu. Commit evidence chỉ sửa Markdown, không cần rebuild hoặc recreate runtime đang PASS.

## Một lượt nghiệm thu cuối tại workspace Windows

1. `git pull --ff-only origin feature/live-only`. Không reset thay đổi local. Chạy `python -m pytest tests/test_admin_copilot.py tests/test_portfolio_telegram.py tests/test_quality_contracts.py tests/test_workflow_definition.py -q`, `npm --prefix qa run test:contracts`, `node --check qa/runner.mjs`, `npm --prefix frontend run check`. Full regression theo runner TEST trong README nếu đủ dung lượng và được phép tạo DB TEST tạm; không chạy trên LIVE. Không công bố full regression nếu chưa chạy.
2. Đọc `output/playwright/quality/d97ca8ac-b73a-4faa-ad3d-70510c1b8ca3/result.json` chỉ lấy name/status/code. Nếu thiếu credential, dùng tài khoản staff hiện có qua `Get-Credential`; export PSCredential bằng `Export-Clixml` vào `output/playwright/quality/staff.credential.xml` (DPAPI: cùng Windows user/máy; đường dẫn tuyệt đối trong `.env` biến `RETAILOPS_QA_STAFF_CREDENTIAL`). Không in mật khẩu, không tạo/reset account. Windows PowerShell sẵn có đọc credential trong child; runner lấy username thật từ credential, không hardcode admin. Nếu credential cũ hợp lệ, tái sử dụng.
3. Revision guard: QA worker chỉ chạy khi API revision khớp Git HEAD. Nếu API đang chạy commit `427d393` và diff đến HEAD chỉ gồm QA host/tests/docs/.env.example, không rebuild image. Cập nhật `RETAILOPS_REVISION` và recreate riêng API bằng compose `up -d --no-deps --no-build --force-recreate --wait automation-api`, giữ RAG ONNX/model dir, Telegram, provider env đang dùng. Nếu code API thực tế khác, dừng và kiểm diff trước thay đổi. Không chạy nhiều worker. Dừng đúng PID trong worker.pid sau khi không còn tác vụ chạy, kiểm command line là `retailops.qa_worker`, khởi động lại `python -u -m retailops.qa_worker` trong chính repo.
4. Retest Browser QA từ Admin Copilot. Cần 8 PASS trong scope, checkout-cod BLOCKED với code `requires_isolated_test_fixture` đúng policy; không tạo đơn persistent chỉ để đạt PASS. Nếu còn FAIL/BLOCKED khác, ghi đúng code và evidence. Kiểm đúng revision, QA ID và n8n execution. QA có thể ghi session và chatbot telemetry nhưng không ghi đơn/kho. Không tự tái hiện lỗi có mutation.
5. Master: xem workflow hiện hành `RetailOpsDay3Master`, bốn node mới đúng giờ 08/12/18/21; Catalog, Inventory expiration và Browser QA schedule cũ tắt. Chủ máy review và Publish. Cần evidence execution theo giờ (máy/Docker chạy); không replay tự động. Lịch report tạo nháp, không tự gửi. Nếu API không cung cấp active version, kiểm UI Published/version và execution. Không đổi credentials/volume.
6. Approval Center: xác nhận report đã gửi có delivery state và message ID nếu UI cung cấp; không gửi lại để lấy evidence. Telegram token, chat ID, n8n key giữ local, thu hồi key đã lộ. Chỉ chat riêng đã duyệt; không gửi khách hàng.

## Definition of Done

Release final chỉ khi gate regression được ghi nhận đúng phạm vi, LIVE QA scope PASS, schedule được nghiệm thu, trạng thái delivery được đối chiếu và tài liệu khớp runtime. Những gate không thực hiện được phải ghi BLOCKED/DEFERRED rõ ràng. Không tự merge main hoặc tag release final khi chưa có evidence. Commit tài liệu là release candidate, không phải chứng nhận production.

## Portfolio summary

RetailOps AI integrates a local-first commerce and analytics platform with PostgreSQL-backed data pipelines, hybrid retrieval, a bounded LLM task planner, OpenClaw tools, n8n workflow orchestration, approval-gated Telegram delivery and read-only browser regression checks. Demonstrated manual reporting and Groq routing; scope and limitations documented. Không công bố giảm chi phí/MTTR/doanh thu nếu chưa đo.
