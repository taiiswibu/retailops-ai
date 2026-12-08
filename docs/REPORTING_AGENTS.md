# AI Reporting Agents · nghiệm thu DEMO 08/12/2026

**Cập nhật tiếp theo:** [Master và delivery retail](WORKFLOW_AUTOMATION.md) đã sửa model gate/credential DEMO, native usage, fingerprint replay và outbox. Phần dưới ghi bằng chứng của milestone reporting-agents trước khi triển khai workflow-automation; trạng thái native nodes tắt ở đó là lịch sử, không phải cấu hình DEMO hiện tại.

## Decision card và Definition of Done

- **Người dùng (giả thuyết):** quản lý bán hàng chọn đơn/chứng từ cần đối soát; quản lý catalog/kho chọn việc cần xử lý; AI Engineer kiểm tra chất lượng phục vụ chatbot. Vấn đề là phải ghép nhiều màn hình và log, không phải thiếu một ERP mới.
- **Quyết định:** xem vấn đề, số liệu, nguồn và owner → sửa nhận xét → trình → duyệt/từ chối đúng phiên bản → chuẩn bị gửi. Agent không sửa đơn, giá, tồn hoặc tự gửi thông báo.
- **Dữ liệu:** DEMO retail VND, ledger, receipts, catalog revision, agent attempts, crawl jobs và workflow log. UCI/GBP, replay và LIVE không được dùng thay dữ liệu cửa hàng Việt Nam. Đơn/giá/tồn/chứng từ DEMO là mô phỏng; catalog có nguồn riêng. Không tạo thêm đơn cho báo cáo.
- **Khoảng thiếu:** chính sách doanh thu/hoàn tiền chưa đầy đủ; không có toàn bộ n8n execution mirror, không suy ra cost/quota/ROI khi thiếu measurement. Persona chưa được khách hàng thật xác nhận.
- **Baseline:** SQL/Python + finding/action/owner có quy tắc. LLM chỉ ưu tiên finding ID; explanation và đề xuất hiển thị được dựng từ evidence. Không yêu cầu model tự viết hoặc tính số liệu.
- **DoD đo được:** ba loại nháp có kỳ/as-of/nguồn/giới hạn/owner; số đếm và tiền khớp SQL độc lập; sai schema/số liệu/tool bị loại; provider lỗi vẫn local; sửa tạo version mới, stale version bị chặn, có audit; n8n tay lưu đủ ba nháp; không schedule/Telegram thật. Không công bố tiết kiệm thời gian hoặc ROI.

## Số liệu và phạm vi

| Agent | Công thức / nguồn | Giới hạn |
|---|---|---|
| Sales | Đơn theo ngày tạo và order_state; receipts theo ngày ghi nhận; chưa thu = tổng đơn + phí đã chấp nhận của đơn chưa paid, loại cancelled/expired. Bán chạy = số lượng trong đơn completed, group SKU. | Tiền thu không phải doanh thu kế toán. Trạng thái/chưa thu là hiện trạng của nhóm đơn tạo trong kỳ, không phải tái dựng tại ngày quá khứ. Đơn chờ phí đếm riêng. Đơn cũ không tự coi là COD. |
| Admin | Inventory Agent snapshot/view hiện có, batches/expires_on và expiry_days, minimum_stock theo SKU; catalog revision/giá duyệt; hàng đợi order_state. | Hiện trạng lúc lập, không lọc hồi tố theo kỳ. Không cộng khác đơn vị; không gọi hạn null là còn hạn. Không dự báo nhu cầu nhập. |
| AI Ops | agent_runs và từng result.attempts: calls/provider/model, latency, token đo được, error/fallback; crawl_runs; backend workflow_events; execution_id reporting đã lưu. | Lượt đang lập có thể running. Token thiếu giữ null; chi phí không suy ra. Backend log không được gọi là tổng execution n8n. Evaluation gọi hàm nằm ngoài HTTP runtime. |

Ngày nghiệp vụ Asia/Ho_Chi_Minh; mặc định 30 ngày tới ngày hiện tại, tối đa 366 ngày. Snapshot SQL dùng repeatable read; phần đọc của lượt chạy website dùng transaction read only. Snapshot bất biến nằm trong report_versions. Bản do quản lý biên tập giữ evidence gốc và cần kiểm chứng lại trước khi duyệt.

Fallback trong telemetry cũ gồm cả local theo policy/guardrail, không đồng nghĩa provider gặp lỗi. Báo cáo tách lỗi từ attempts và yêu cầu phân loại lý do trước khi đổi model. Sau khi làm rõ giới hạn này, nhóm reporting/admin đã chạy lại **5 passed /22,43s**.

## Công nghệ thực dùng

FastAPI, PostgreSQL/psycopg, Pydantic, HTTPX và React hiện có; không dependency/migration mới. Tái sử dụng Agent Center, Approval Center, staff/service authorization, report version, audit và LLM client `automation.providers.shopping_call`.

Native tool calling Gemini primary → Groq fallback → local. Tool duy nhất `read_report_findings(ids)` chỉ đọc snapshot đã cho, tối đa ba ID duy nhất, enum/allowlist và `extra=forbid`. Model gửi metric, profit, SQL, lệnh hoặc ID lạ sẽ bị từ chối; canonical số liệu và giải thích luôn dựng lại từ evidence. Prompt không chứa đơn/khách, email, chứng từ thô hoặc secret. Tool không có shell, SQL, HTTP tùy ý hay mutation.

DEMO dùng lại namespace shopping riêng đã được chủ tài khoản xác nhận Free tier trong handoff trước; không đọc generic LIVE key. Điều kiện ENABLED và FREE_TIER_CONFIRMED đều phải bật. Tối đa hai generation request/lượt, 512 output token/request, 6 request/provider/phút; soft cap 12 reporting attempts/giờ theo DB, có thể chênh khi nhiều lượt đồng thời. Không retry vô hạn. Không xác minh billing bằng API nên không tuyên bố cost bằng 0. LIVE reporting có namespace riêng, mặc định tắt.

## API và n8n

- Website: POST `/api/v1/store/staff/agents/{sales|admin|ai-ops}/run`, body `key` UUID và `start/end` tùy chọn. Khóa gắn Agent/kỳ; replay cùng khóa không thêm nháp.
- Review giữ GET/PATCH `staff/reports/{id}` và POST `review/{submit|approve|reject}`. Nội dung tối đa 12.000 ký tự; sửa tạo phiên bản mới. Duyệt gắn version/content/destination digest. Chưa gọi send trong nghiệm thu.
- n8n prepare: POST `service/reporting/{agent}/prepare` với `execution_id` số và kỳ; khóa deterministic theo execution/agent. GET `service/reporting/evidence/{run_id}` là read tool allowlist. POST `service/reporting/draft` nhận run_id/fingerprint/ids, khóa row, kiểm digest và lưu atomically report/version/audit/completion. Replay không nhân bản.
- `workflows/MASTER.json` vẫn **75 node**, cùng ID. Loop ba Agent qua checkpoint evidence/selection/save; dùng lại Agent, Gemini/Groq model và structured-parser nodes. Tool cũ trỏ read-only retail; historical tools không còn trong nhánh chạy. Collection nodes/connections khớp base `5127153`.
- Trong bản DEMO cô lập, **native n8n LLM nodes tắt** vì chưa có model credential riêng; model gates trả rỗng. Không gọi đây là n8n LLM đã chạy thật. Provider thật được kiểm ở backend client. Hoàn thiện credential/model usage n8n là bước tiếp cần cấu hình riêng được xác minh; không thay credential đang có.

Chuẩn bị bản DEMO bằng `python -m retailops.catalog.demo_workflow --output output/playwright/reporting-agents/n8n`. Chỉ import workflow vào container n8n DEMO cũ cổng 5683, giữ credential/header và volume. Publish xong restart **container DEMO** để đăng ký webhook; không thao tác n8n LIVE. Trigger POST `/webhook/retailops-master-reporting`, chỉ nhận start/end; mọi schedule/delivery tắt. Collection vẫn hoạt động. Không thêm Master khác.

## Bằng chứng đã chạy

- Venv hiện có, PG credential allowlist trong RAM; `pytest.main([...test_reporting, test_admin_portal, test_providers, test_shopping_assistant, test_demo_isolation, test_payment, test_data_automation], -q --tb=short)` **27 passed /82,21s**. Fixture PostgreSQL riêng, provider HTTP mock trong tests. Sau bổ sung guard 503/quota và rút gọn monitoring, test_reporting + test_admin_portal **5 passed /11,02s**. Không gọi đây là CI/full suite. Lượt lỗi SQL alias, fixture movement và expectation workflow cũ đã được sửa; không tính lượt lỗi là đạt.
- Browser Edge 1440/390: chạy Sales/Admin/AI Ops, mở report, sửa v1→v2, trình/duyệt cả ba; mỗi báo cáo có draft/edit/pending/approved audit, delivery_mode vẫn null. **0 pageerror, không tràn ngang.** Report list dùng tiêu đề; evidence không xuất JSON thô làm nội dung chính.
- Browser gọi thật **3 Gemini requests**, `gemini-3.5-flash-lite`: **1.187 token** tổng usage provider; latency từng request **1178/974/995 ms**. Kiểm riêng fallback: timeout Gemini **được tiêm, không gửi Gemini HTTP**, sau đó **1 Groq request thật** `openai/gpt-oss-20b`, **486 vào/340 ra**, **1512 ms**; artifact riêng, không cộng vào HTTP runtime.
- n8n DEMO 2.50.7: readiness200, thiếu auth403, có auth200; execution **2**, webhook, **success /972ms**, trả ba report ID ở trạng thái draft. Đã đọc execution_entity chỉ đọc để xác minh, không chỉ dựa HTTP200. Lịch và delivery tắt; collection giữ nguyên. Native model path chưa nghiệm thu như nêu trên. Canvas trình duyệt yêu cầu owner đăng nhập; không reset tài khoản.
- `python -m retailops.verify_reporting --root <main-workspace> --output output/playwright/reporting-agents/sql-reconciliation.json` độc lập: **Sales 10 đơn/3 hủy/2 hết hạn, 30.000 VND thu/2 chứng từ, 107.000 VND chưa thu**; status/day/top khớp. **Admin 118 SKU, 94 thiếu giá, 18 thiếu ảnh, 94 hết hàng đủ bán, 0 low/expired/near/unknown expiry**, ledger theo đơn vị khớp. **AI Ops tại snapshot nháp n8n: 26 runs/19 chatbot, 13 fallback, 8 lỗi, 9.603 token ghi nhận**, từng provider usage/call khớp. Đây là telemetry DEMO tích lũy từ trước, không phải tất cả phát sinh ở milestone này.

Artifacts nằm trong `output/playwright/reporting-agents/`, bị Git ignore: browser-results, ảnh, sql-reconciliation, provider-fallback-real, n8n-webhook và workflow export. Không chứa mật khẩu/session/browser trace.

## Bàn giao cuối

- Đã push ba commit tính năng `5f43c2b`, `f11f66e`, `52627e3`. [PR #18](https://github.com/taiiswibu/retailops-ai/pull/18) base feature/shopping-assistant, phụ thuộc #17; GitHub xác minh OPEN/MERGEABLE/CLEAN, chưa merge.
- Sau restart đúng `52627e3`, n8n chạy thêm execution **3**, webhook **success /741ms**, lưu đủ ba nháp. SQL reconciliation cuối giữ nguyên Sales/Admin; AI Ops snapshot mới **29 runs/19 chatbot/13 fallback gồm policy-local/8 lỗi/9.603 token**. Các con số cũ ở phần trên là snapshot execution2, không cộng hai snapshot.
- `node output/playwright/reporting-agents/smoke.cjs` đọc ba nháp mới trên Browser: có nguồn/giới hạn, nội dung không UUID, monitoring trả tóm tắt; 1440/390px,0pageerror/không tràn. Lượt smoke không tạo đơn hoặc gọi provider. Font báo cáo được đổi về font giao diện và có wrap.
- Đối soát chỉ đọc cuối: DEMO **118 SKU/237 revision/10 đơn/48 movement/24 giá bán/2 receipts/30.000 VND mô phỏng**, tồn **711 gói/hộp DEMO, reserved0**, pack0; các chỉ số đã đo đầu phiên 118SKU/10đơn/48movement/2receipt/30000VND giữ nguyên. LIVE **118 SKU/237 revision/0 đơn/0 movement/0 giá bán**, chưa payment schema. Không migration/business write LIVE. Snapshot local `database-final.json` được ghi; lệnh print đầu gặp lỗi codepage Windows, đã đọc lại file UTF-8 để xác minh, không suy ra truy vấn thất bại.
- Main giữ đúng ba mục untracked ban đầu. Ba script cá nhân, LIVE selector, remote và credentials không đổi; Git selector DEMO local trỏ feature/reporting-agents. DEMO 4180/API8016 và n8n5683 tiếp tục chạy. Owner đã được mời đăng nhập n8n DEMO; browser còn ở signin, không reset account/credential.

Milestone sau: nghiệm thu owner n8n/model credentials riêng, delivery/version-bound outbox, lịch có phê duyệt và toàn bộ Master. Không mở ERP/OpenClaw, không tự bật lịch, gửi thật hoặc merge main.
