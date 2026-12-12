# OpenClaw, Browser QA và Incident

**LIVE ONLY · 12/12/2026:** một Gateway18789, API8000, frontend4173 và n8n5678. Token operations trong `.env` local; provider qua namespace `RETAILOPS_REPORTING_`, Gemini → Groq. Worker `retailops.qa_worker` chạy runner cố định trên Windows, không mở cổng, claim/complete có xác thực và revision. Docker chỉ đọc artifact qua bind mount. Fixture bị chặn trên LIVE; TEST tạm chạy độc lập. Ba launcher local quản lý worker/gateway cùng hệ thống. Không dùng lại các lệnh DEMO lịch sử bên dưới. Thiếu staff credential thì nhóm admin QA phải BLOCKED; không tự tạo/reset tài khoản.

## Checkpoint lịch sử trước LIVE ONLY

**Cập nhật 12/12/2026:** Gateway2026.12.5 ready; valid QA/replay và incident qua Master đạt. Groq thật2lượt/5.362token; Gemini sau sửa replay signature đã probe thật14:02 đạt2lượt/2HTTP200/5.170token với retailops_health. Giữ cap4request/giờ, đợi quota tự hồi phục; không đổi key/model hoặc mở tool. Các checkpoint bên dưới là lịch sử trước sửa. [Nghiệm thu mới](SYSTEM_ACCEPTANCE_2026-12-12.md) và [bằng chứng sửa](SECURITY_ACCEPTANCE_2026-12-12.md).

## Decision card và Definition of Done

IT Operations và quản lý cửa hàng là persona giả định. Vấn đề: phải ghép health, browser, execution và báo cáo để quyết định tái hiện, ưu tiên hoặc giao sửa. Dữ liệu cần có: revision, môi trường, run/execution ID, HTTP status, ảnh đã che dữ liệu, bước tái hiện, log đã lọc và approval version. Chưa có incident/customer validation thật để đo MTTR hoặc tiết kiệm.

Baseline là health HTTP, Playwright và phân loại theo quy tắc. OpenClaw dùng LLM để chọn các công cụ đã giới hạn; không tính KPI hoặc suy đoán nguyên nhân gốc. n8n vẫn điều phối QA → evidence → đề xuất. Quản lý duyệt đúng báo cáo/phiên bản, Codex mới xử lý phạm vi được phép rồi retest. Không tự sửa production, notification, push hoặc merge bằng Agent.

DoD: OpenClaw thật có version; gọi được sáu tool; browser thật kiểm storefront/search/detail/cart/login/quyền/admin/dashboard/orders/chatbot/Agent/Approval/health/console/network; COD chỉ trên TEST. Mỗi check có PASS/FAIL/BLOCKED, URL, bước, ảnh hoặc lý do thiếu ảnh. Incident có owner, evidence, giới hạn và liên kết retest. Đo coverage và false positive trong bộ kịch bản, không công bố MTTR/ROI cửa hàng.

## Công nghệ và ranh giới

- OpenClaw chính thức **2026.12.5**, CLI source identity **7dea2a3**, Node **26.13.1**, chạy native Windows trên D. Đã thử image GHCR chính thức nhưng C đầy và Docker chuyển filesystem chỉ đọc; dừng tải, không prune/xóa volume. Sau người dùng dọn C, restart Docker Desktop và chạy lại đúng container/volume cũ. Native npm là đường cài chính thức có trong [hướng dẫn Windows](https://docs.openclaw.ai/platforms/windows), không gọi Python wrapper là OpenClaw.
- Gateway loopback **18789**, token riêng ngoài Git, workspace rỗng riêng; plugin JavaScript dùng `definePluginEntry`/`registerTool` chính thức. Không cấp repository, shell, SQL, file tools, browser tùy ý, messaging, node relay, deploy hoặc schedule cho model. Chỉ sáu schema RetailOps hiện trong system prompt đã kiểm. Tắt Tool Search và Code Mode để dùng schema trực tiếp; xem [Tool Search](https://docs.openclaw.ai/tools/tool-search) và [Code Mode](https://docs.openclaw.ai/tools/code-mode).
- Python/FastAPI/PostgreSQL hiện có cung cấp API giới hạn; token operations khác service/staff. Chỉ DEMO chấp nhận token; bearer không cấp quyền nhân viên. Health/n8n không phụ thuộc kết nối DB của tool, giúp quan sát khi database lỗi. Chỉ metadata báo cáo và QA log hữu hạn; không customer export, prompt, request body, raw provider error hoặc raw browser trace.
- OpenClaw dùng Groq `openai/gpt-oss-20b`, Gemini dự phòng qua API gateway local. Key provider chỉ ở namespace DEMO cũ; OpenClaw không nhận key provider. Free tier dựa trên xác nhận chủ tài khoản ở handoff, chưa kiểm billing độc lập. Usage thiếu giữ null; giá cost=0 do SDK mặc định không phải bằng chứng chi phí.
- Chung advisory lock với native n8n: **12 reservation/giờ**, **6/provider/phút**; OpenClaw thêm **4/giờ**, tối đa **512 output token/request**. HTTP retries đều qua gate. Model/QA bị gián đoạn giữ reservation, stale >5 phút đóng failed với `operations_outcome_unknown`, không retry mù.
- Browser dùng **Playwright 1.66.0-alpha-2026-11-18** đã có từ milestone trước, pin và lockfile riêng, Edge thật; không tải browser mới. Runner là đường dẫn cố định, `shell=False`, không nhận URL/code/command. Child không nhận DB/provider/n8n/operations tokens. Suite đọc chặn business POST; chỉ login/logout và chatbot policy local để kiểm chức năng, ghi session/telemetry. COD và mutation chỉ khi xác minh DB TEST/cổng cố định **4181/8017**, SKU/customer/giá/tồn đều nhãn TEST.

## Sáu công cụ

| OpenClaw tool | Hành động cho phép |
|---|---|
| `retailops_health` | Đọc revision và health DEMO frontend/API/database |
| `retailops_n8n` | Đọc readiness n8n; không suy ra owner đăng nhập hoặc schedule từ health |
| `retailops_reports` | Đọc tối đa 20 metadata Agent, không nội dung khách hàng |
| `retailops_request_qa` | Yêu cầu Master chạy suite đọc; UUID key chống lặp |
| `retailops_results` | Đọc tối đa 10 QA/Incident cùng log đã lọc |
| `retailops_propose_incident` | Tạo/replay đề xuất từ QA hoàn tất, không thực hiện sửa |

Master vẫn cùng ID `RetailOpsDay3Master`, **84 nodes**, chỉ thêm nhánh webhook tay → fixed Browser QA → nếu FAIL thì đề xuất Incident → receipt. Credential operations DEMO riêng, không đổi credential native hoặc encryption key. Mọi schedule vẫn disabled. Không tạo orchestrator hoặc trang quản trị mới: kết quả nằm trong Agent Center, proposal vào Approval Center. Approval của Incident là artifact để người xử lý kiểm tra; không tự thực thi sửa từ nút duyệt.

`status` phản ánh toàn bộ coverage; suite đọc ghi COD BLOCKED theo policy. `scope_status` phản ánh phần được phép chạy; policy này không tạo incident hoặc tăng failed telemetry. QA budget **6/giờ**, chỉ một lượt chạy; key trùng trả kết quả cũ, key dùng cho suite/retest khác trả 409. Lượt bị kẹt cần kiểm evidence trước khi chạy lại.

## Bằng chứng đã đo

- P0 runtime base `db4d7b6` xác minh; connections Master khớp base. Sau Docker recovery, DEMO vẫn **118 SKU / 10 đơn / 48 movements / 2 receipts**. Không thêm đơn DEMO/LIVE. Native execution **46** success: Sales/Admin/AI Ops cùng Gemini thật, **6 request / 6.398 token**, ba nháp có evidence. Delivery cũ tiếp tục mock; không gửi Telegram thật.
- OpenClaw Groq thực: **2 request**, **5.124 input / 230 output token**. Terminal receipt xác nhận `successfulToolNames=[retailops_health]`, đúng revision; system prompt đúng sáu tool. Cả sáu lời gọi Gateway đạt HTTP200; `exec/read/write/edit/browser/web_fetch/cron/gateway/nodes/message/sessions_spawn` đều HTTP404.
- OpenClaw Gemini request đầu thành công (**2.507 input / 11 output token**), lượt sau response JSON ngoài schema làm route cũ gián đoạn và CLI hết deadline. Không gọi toàn Gemini turn là PASS. Đã sửa xử lý error-array/JSON/schema và stale reservation, kiểm bằng mock có assertion không lộ error body; không gọi lại để vượt quota. Groq là đường đã nghiệm thu; Gemini OpenClaw multi-turn còn cần kiểm lại khi quota hồi phục. Native Gemini trong execution46 đạt riêng.
- Browser TEST baseline cuối **9/9 PASS**. Lượt đầu có selector/API assertion sai và race sau login, đã sửa; giữ kết quả thất bại ngoài Git. Test COD chỉ tạo đơn trong `retailops_test_quality_20261208`, không xóa DB sau test. Snapshot test không phải chứng từ bán hàng thật.
- Drill n8n **48**: TEST browser-local route chủ động trả catalog503, QA `e38b45e9-475b-4005-b268-a0c801f5b360` **FAIL**, `simulated=true`. HTTP503/console/ảnh/bước được giữ. Incident report `97291a0d-428e-43d0-903d-e663b906d1db` v1 được trình/duyệt qua UI, không delivery. Kịch bản sửa fixture bắt buộc kiểm report approved/version1; gỡ route lỗi, **execution49** retest `39b14d03-db55-4136-9cb7-c59e8fd98c02` **9/9 PASS**, liên kết `retest_of` về lượt FAIL. Đây là gỡ lỗi mô phỏng theo phạm vi được giao, không chứng minh Agent tự sửa lỗi production.
- OpenClaw → Master **execution50** → Edge thật: **8 PASS**, COD **BLOCKED** đúng policy, không pageerror/console/network bất thường. Execution47 trước đó BLOCKED vì child thiếu biến Windows để tìm Edge; đã bổ sung allowlist đường dẫn Windows, không nới quyền công cụ.
- Kiểm sau implementation commit `e1bd35a`: **execution51**, QA `79d3fa24-3d0f-4b98-9a9f-dae9bb208cd1`, **8 PASS / COD BLOCKED**, `scope_status=PASS` và state succeeded; logs[]. Sáu Gateway calls HTTP200/11denial404 được chạy lại. Master84nodes+connections khớp chính xác bản DEMO từ source, schedule disabled. Snapshot cuối DEMO118SKU/10đơn/48movements/2receipts/30000VND; LIVE đọc transaction READ ONLY118SKU/0đơn/0movement/0giá. [Draft PR #20](https://github.com/taiiswibu/retailops-ai/pull/20), base feature/workflow-automation/phụ thuộc#19, chưa merge.
- Kiểm cuối hiện tại: **9 passed /1,67s** trên `test_quality_contracts.py` và `test_quality_operations.py`. PostgreSQL TEST riêng, rollback từng test, provider/runner mock trong unit/integration; browser/drill/provider thật ở các lượt trên. Node syntax, frontend TypeScript, build và pip check đạt; warning bundle >500 kB cũ. Không full suite hoặc CI. Quota chung, auth DEMO/LIVE/staff, replay, provider error-array, child secret boundary, incident idempotency và interrupted recovery có assertion.

Artifacts đều ngoài Git ở `output/playwright/openclaw/` và `output/playwright/quality/<run-id>/`: tool-calls, agent-groq, native acceptance, manager-review, incident fail/retest, ảnh và log lọc. Token/session/credential/database/dataset không commit.

## Runbook

Dùng venv hiện có và PowerShell tại worktree; `<root>` là workspace chính chứa cấu hình local. Ba script cá nhân `start.ps1/stop.ps1/status.ps1` giữ ngoài Git, không sửa.

```powershell
./scripts/openclaw.ps1 -Action install -Root <root>
./scripts/openclaw.ps1 -Action start -Root <root>
./scripts/openclaw.ps1 -Action status -Root <root>
./scripts/demo.ps1 -Action start -Root <root> -Revision feature/openclaw-operations -NoBrowser
./scripts/quality-fixture.ps1 -Action start -Root <root>
./scripts/quality-fixture.ps1 -Action seed -Root <root>
```

`install` pin OpenClaw2026.12.5, runtime/cache/state ngoài Git; không global npm hoặc paid API. `prepare` sinh token nếu chưa có và config theo code, không sao chép model key. Không chạy prepare/install khi Gateway đang hoạt động; dừng đúng tiến trình Gateway đã xác minh trước khi đổi host config. `RETAILOPS_QA_FIXTURE_ENABLED=1` trong `.env.demo-operations` chỉ dành nghiệm thu TEST; mặc định0. Nghiệm thu bình thường yêu cầu QA ở Agent Center, suite đọc qua Master; không chạy drill lặp chỉ để xem trang.

```powershell
<venv-python> -m retailops.verify_openclaw tools --root <root>
<venv-python> -m retailops.verify_operations fault-run --root <root>
# Quản lý xem bằng chứng, trình/duyệt đúng incident v1 trong Approval Center.
<venv-python> -m retailops.verify_operations retest --root <root>
```

Drill chỉ thay route Playwright trong TEST. Không migration/write LIVE, reset owner, đổi key hoặc xóa database/volume. Khi QA/network timeout: kiểm Agent Center/request key/execution trước retry. Khi model429: giữ local tools, chờ quota; không đổi key hoặc nâng billing. Khi gateway chưa ready: cold start Windows đo khoảng 2–3 phút; chỉ coi ready sau `/readyz`200. Optional native fs-safe chưa build do cài `--ignore-scripts`; file/shell tools bị deny, chưa chứng nhận hard sandbox cho plugin code. Chỉ dùng plugin nguồn của repository này.

## Blocker độc lập

**n8n login:** browser5683 vẫn Sign in, một owner tồn tại, SMTP chưa cấu hình. [n8n chính thức](https://docs.n8n.io/hosting/configuration/user-management-self-hosted/) yêu cầu SMTP cho reset password và không hỗ trợ tắt login. Chủ máy kiểm tài khoản/password đã lưu trong password manager của trình duyệt; không trích xuất password qua Agent. Nếu có SMTP hiện hành, cấu hình có chủ đích rồi dùng Forgot password. Nếu không còn quyền/SMTP, chỉ chuẩn bị phương án [CLI user management reset](https://docs.n8n.io/hosting/cli-commands/#user-management): backup volume nhất quán và key hiện tại ngoài Git, ghi inventory workflow/credential, duyệt rõ reset owner rồi mới làm. **Chưa được phép và chưa chạy reset**; không đổi encryption key. Canvas UI vẫn BLOCKED nhưng webhook/CLI/native execution đã kiểm độc lập.

**Telegram:** chưa được phép gửi thật và chưa xác minh chat riêng; DEMO mock-only. **VNPAY:** merchant Sandbox/HTTPS Return-IPN vẫn là blocker từ milestone thanh toán; không cản OpenClaw/QA/Incident. **Gemini OpenClaw:** cần retest multi-turn khi quota hồi phục; không ảnh hưởng native reporting Gemini đã đạt hoặc tool Gateway/Groq đã đạt. Không bật schedule, không merge main, không deploy production.
