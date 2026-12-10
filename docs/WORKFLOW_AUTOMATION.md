# Master và delivery retail · 08/12/2026

**Milestone tiếp theo:** [OpenClaw, Browser QA và Incident](OPENCLAW_OPERATIONS.md) thêm nhánh QA tay trong cùng Master (84 nodes), có native reporting execution46 và incident drill48→49. Phần dưới giữ bằng chứng lịch sử workflow-automation; owner login vẫn BLOCKED, mọi schedule tắt, Telegram thật chưa được phép.

## Decision card / Definition of Done

Quản lý bán hàng, catalog/kho và IT Ops là persona giả định. Họ cần chọn việc từ số liệu có nguồn, sửa nháp, duyệt đúng phiên bản rồi gửi đúng nơi nhận. Baseline là SQL/Python và template; LLM chỉ chọn finding IDs. Dữ liệu là retail VND DEMO, không dùng UCI/GBP thay dữ liệu vận hành. Chưa có customer validation, ROI hay số liệu tiết kiệm.

DoD: số liệu khớp SQL; ba nháp có kỳ/evidence/owner/giới hạn; replay prepare→draft→prepare→draft không thêm báo cáo; approval/outbox khóa version/digest/đích; native execution và HTTP usage đối chiếu được; mock gửi thành công và không gửi lặp; timeout cần đối soát. Nghiệm thu canvas **BLOCKED** vì owner quên user/password. Không reset owner, credential hoặc encryption key. Chưa gửi Telegram thật, chưa bật schedule.

## Native n8n và quota

- Giữ `RetailOpsDay3Master`, cùng các ID cũ; thêm daily schedule, error monitor và checkpoint Groq trong chính Master. SQLite chỉ có một workflow. Collection, ba reporting Agent, inventory và approved delivery cùng graph.
- Native Gemini Agent/Model, Decision Center Tool và Structured Parser đã chạy thực. Groq dùng native OpenAI-compatible Model trên ID/tên Groq cũ: node Groq trong n8n 2.50.7 không có base URL override. `responsesApiEnabled=false`; không gọi OpenAI. API đích thật là Groq.
- DEMO credential mới chỉ chứa service token DEMO local và địa chỉ gateway. Key provider nằm trong namespace `.env.demo-shopping` ngoài Git, đã được chủ tài khoản xác nhận free tier từ milestone trước; chưa xác minh billing độc lập. Không đọc hoặc sửa credential LIVE. Master gốc dùng gateway credential placeholders riêng; cần cấu hình có chủ đích trước khi dùng ngoài DEMO.
- Gateway allowlist provider/model/tool, không hosted search/code tools, không URL tùy ý, không streaming. Gemini primary → Groq → local. Advisory lock PostgreSQL đặt reservation trước mỗi HTTP: **12/giờ, 4/run, 2/provider/run, 6/provider/phút**, tối đa 512 output token/request. SDK retry và vòng lặp Agent đều đi qua gate. Reservation bị gián đoạn được giữ để giới hạn bảo thủ; không khẳng định provider đã nhận nếu chưa có response.
- `native_attempts` lưu provider/model/latency/outcome/token thực; usage thiếu giữ null. `save_draft` đọc telemetry từ DB, không nhận usage do caller khai. Error workflow đóng run bị gián đoạn và giữ attempts. Agent Center hiển thị gateway requests và reporting execution IDs; không gọi đây là toàn bộ n8n execution.
- Tool nhận UUID snapshot qua `$fromAI`; Model dùng input của Agent. Main checkpoint đọc lượt prepare mới nhất trong execution. Tránh `.item` ghép nhầm snapshot khi các nhánh có số lần chạy khác nhau. Fingerprint loại `selected_ids` ở cả prepare và save.

Thiết kế theo [Tools Agent](https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.agent/tools-agent/), [Gemini generateContent](https://ai.google.dev/api/generate-content) và [Groq OpenAI compatibility](https://console.groq.com/docs/openai); đã đọc source cài sẵn để xác nhận retry và options của n8n 2.50.7.

## Approval, outbox và Telegram

1. Người quản lý sửa nháp → version mới → submit → approve. Digest server khóa nội dung và destination, gồm bot/chat cấu hình lúc duyệt.
2. `review/send` chỉ tạo `retail.delivery_outbox` và `delivery_parts`, sau đó gọi webhook n8n đã cấu hình. Commit queue trước HTTP. API chưa liên lạc được n8n thì queue vẫn bền vững; không tự gửi Telegram.
3. Master POST `/api/v1/store/service/reporting/delivery` với `report_id/version/digest/execution_id`. Không dùng endpoint historical `automation/master/delivery`.
4. API khóa report/outbox, kiểm version/digest/đích và claim `sending` trước side effect. Mỗi part có hash và checkpoint riêng. Replay `sent` trả receipt cũ, không gọi sender. Không resend `sending/unknown/failed` tự động.
5. Text chia tối đa 3.800 UTF-16 units/part, có nhãn thứ tự, giữ nguyên nhãn DEMO trong nội dung. Dưới giới hạn [Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage); không dùng parse mode.
6. Telegram timeout/response không rõ → `unknown`. `sending` quá hai phút → `unknown` khi khởi động DEMO, đọc monitoring hoặc dispatch tiếp. Phần đã xác nhận giữ `message_id`; phần chưa gửi vẫn `pending`. Quản lý kiểm tra chat và checkpoint trước quyết định tiếp, không xóa outbox để retry. Chưa có UI giải quyết tranh chấp thủ công.
7. Timeout n8n→API trả receipt `unknown/reconciliation_required`, nguồn transport riêng; không suy ra Telegram đã nhận. Đọc outbox trước khi thử lại. Queue còn `queued` có thể gọi lại đúng webhook/version/digest bằng thao tác có kiểm soát.

DEMO runtime bắt buộc mock. Sender thật hiện chỉ cho chat ID dương riêng; **chưa gửi thử thật**, cần người dùng cho phép rõ ràng một báo cáo tới chat riêng đã xác minh. Không gửi nhóm/khách hàng. Chưa nghiệm thu Telegram thật.

## Bằng chứng đo được

- Native execution **4**: 6 Gemini requests, nhưng Admin/Ops bị selection gate loại vì snapshot cũ; không tính toàn execution là pass. Execution **5**: Groq Agent/Model/Tool/Parser thật, 2 Groq requests; 1 Gemini request rồi lỗi reference. Error execution **6** ghi lỗi. Execution **7** fallback local do lỗi model expression, không phát sinh provider HTTP. Các lỗi này đã sửa; giữ artifact thất bại.
- Execution **8** success: đủ ba nháp; Sales dùng Gemini thật, Admin/Ops local khi trần quota chặn. Execution **21** tạo ba nháp local khi đủ 12 reservation/giờ; Browser trực tiếp gọi webhook, sửa v1→v2, trình và duyệt cả ba. Delivery mock **22/26/30** sent, audit đủ draft/edit/pending/approved/queued/sending/sent. Replay, digest sai, version cũ và thiếu auth được kiểm; parts/audit không tăng sau replay.
- Replay API thực sau restart: execution21, cả ba Agent prepare→draft→prepare→draft giữ fingerprint/report/kỳ 09/11–08/12/2026; sai kỳ409. Report count **24→24**, native attempts **12→12**, không gọi model hoặc delivery mới.
- Tổng generation HTTP thật **12**: Gemini **10** (8.101 vào/321 ra), Groq **2** (1.911 vào/244 ra), tổng **10.577 token**. SQLite native Model usage và PostgreSQL gateway accounting khớp từng execution/provider. Quota-denied/parameter error không cộng thành request provider thật. Không gọi thêm để vượt trần.
- Một request digest sai gặp timeout n8n→API thật ở execution **19**, monitor **20**; không phải Telegram/provider timeout. Sau bổ sung receipt transport, browser verifier chạy đạt. Telegram timeout và provider 503 được kiểm bằng HTTP mock/fixture PostgreSQL, không gọi đó là incident thật.
- SQL độc lập: Sales **10 đơn / 3 hủy / 2 hết hạn / 30.000 VND thu / 2 chứng từ / 107.000 VND chưa thu**; Admin **118 SKU / 94 thiếu giá / 18 thiếu ảnh / 94 hết hàng**, ledger khớp. AI Ops snapshot execution21: **43 runs / 19 chatbot / 16 fallback / 8 lỗi / 20.180 token tích lũy**, gồm usage từ milestone trước; không cộng lại với 10.577 token phiên này.
- Browser Edge 1440/390: xem Agent Center/outbox/report, sửa và duyệt, mock delivery, replay/denial; **0 pageerror**, không tràn ngang. Mở trực tiếp localhost:4180 và localhost:5683; canvas redirect Sign in nên vẫn BLOCKED.
- Collection job `d296014b-720e-44bd-bede-8ba60467e6e9`: **ready, 5 request**, không tự duyệt catalog. Inventory run `5e5abcad-49b4-4ec1-add4-a7120a341510`: nháp chờ duyệt, replay cùng key giữ ID/report, không thêm báo cáo.
- DEMO cuối: **118 SKU / 237 revisions / 10 đơn / 48 movements / 24 giá bán / 2 receipts / 30.000 VND**. LIVE chỉ đọc **118/237/0 đơn/0 movement/0 giá bán**, không có `native_attempts`. Không migration/write LIVE.

Artifacts ngoài Git: `output/playwright/workflow-automation/` gồm browser-results, ảnh, SQL reconciliation, telemetry-reconciliation, native-database-final, live-read-only và execution exports. Không commit secret/session/trace/dump. Backup trước migration 018: `D:/Code/backups/retailops_workflow_20261208/demo-before-018.dump`, 229.556 bytes, SHA256 `3194b0cb66eee7f7288254373721ead9cde3d4b09af8b42d08c56e17bdea2778`. Migration chỉ thêm bảng/index DEMO, không xóa volume.

## Vận hành và nghiệm thu còn lại

Kiểm thử cuối qua venv hiện có, PostgreSQL fixture riêng và provider/Telegram mock: wrapper `pytest.main` trên `test_reporting`, `test_workflow_automation`, `test_admin_portal`, `test_data_automation`, `test_inventory`, `test_operating_catalog`, `test_demo_isolation`, `-q --tb=short`: **30 passed / 62,82 giây**. Bao gồm reservation đồng thời, error-workflow giữ usage, hosted-tool denial, replay fingerprint, quyền/version/digest/đích, timeout, UTF-16 parts và stale sending recovery. `npm.cmd run check --prefix frontend`, DEMO build và `python -m pip check` đạt; bundle còn warning >500 kB cũ. Không chạy CI/full suite. Lượt đầu 26 pass/1 assertion cũ sai đã sửa; các lượt browser readiness/assertion HTTP và runtime lỗi ở trên không tính là pass cuối.

Script cá nhân ngoài repository: `D:/Code/project_AI/retailops-demo-automation.ps1 -Action start -NoBrowser`; đổi `start` thành `status` hoặc `stop`. Kiểm tra đúng container ID, volume cũ và bind loopback5683; không tự tạo/thay n8n. `stop` chỉ dừng API/frontend/n8n DEMO, giữ PostgreSQL/LIVE/volume.

Daily report chuẩn bị **18:00 hàng ngày**, inventory **08:00 hàng ngày**, collection **08:30 thứ Hai**, timezone `Asia/Ho_Chi_Minh`. **Tất cả schedule tắt**, thời điểm là đề xuất cần quản lý nghiệm thu và cho phép bật. Không gọi expiration worker có cờ của milestone cũ là schedule n8n mới.

Còn thiếu owner login để trực tiếp xem canvas/execution trên UI n8n. Người dùng báo quên user/password; giữ nguyên owner/credentials theo yêu cầu không reset. Sau khi đăng nhập được, kiểm lại native path trên canvas với quota mới, rồi mới quyết định lịch. Chưa bật lịch, chưa Telegram thật, chưa merge main.

Git: `718ef06`, `99085fb` đã push trên feature/workflow-automation. [Draft PR #19](https://github.com/taiiswibu/retailops-ai/pull/19), base feature/reporting-agents; phụ thuộc #18, chưa merge. Launcher stop/start/status đã kiểm thành công; DEMO tiếp tục chạy, không dừng PostgreSQL hoặc LIVE.
