# Portfolio v1 · Release audit

Ngày 08/12/2026, local Windows/Edge + GitHub Actions. Nhánh `release/portfolio-v1`, base đã fetch/xác minh `9dc4d7a` của `feature/openclaw-operations`. Sửa API/CI ở `fb2899c`, mobile/harness ở `c231d5f`; commit kế tiếp hoàn thiện tài liệu/ảnh. Không merge main hoặc triển khai production.

## Decision card và DoD

Người xem portfolio/quản lý/IT Ops (persona giả định) cần tự kiểm chứng chức năng, biết blocker và chọn bước nghiệm thu tiếp. Baseline là pytest/PostgreSQL, SQL đối soát và browser thật; không thêm module/model. Dữ liệu thiếu: merchant VNPAY, owner login n8n, xác nhận Telegram/schedule, feed đủ quyền, customer validation.

DoD: full suite không skip, browser có phạm vi và bằng chứng, runtime đúng revision/source hash, TEST riêng và LIVE bảo toàn, README/CI/PR review được. Không lấy test kỹ thuật làm doanh thu, ROI hoặc MTTR khách hàng. Owner bàn giao: chủ dự án; owner blocker cụ thể ở checklist.

## Checklist chức năng cuối

PASS chỉ áp dụng phạm vi ghi trong cột bằng chứng. BLOCKED cần quyền/đầu vào hoặc chưa có kết quả đầy đủ; NOT TESTED là chủ đích ngoài phạm vi. FAIL ban đầu được giữ trong lịch sử bên dưới.

| Hạng mục | Kết quả | Bằng chứng và giới hạn |
|---|---|---|
| Dung lượng/Docker/PostgreSQL | PASS | C5,32GB/D81,35GB sau test; DB healthy, n8n running, loopback; không pull image/prune |
| Runtime4180/8016 | PASS | Launcher stop/start/status kiểm HEAD, worktree/source hash và `retailops_demo`; kiểm lại sau commit bàn giao |
| Full Python/PostgreSQL | PASS | Local94/94,0skip/184,42s; CI94/94/77,60s trên TEST riêng |
| TypeScript/build/dependencies | PASS | tsc/Vite/QA syntax/pip check; npm audit frontend cả dev + QA0vulnerability; CI clean npm ci đạt |
| Storefront/product/cart | PASS | Playwright tìm SKU, chi tiết, ảnh thật, thêm giỏ, tiền/quantity; không tạo đơn DEMO |
| Khách/COD/fulfillment/receipt | PASS | TEST9/9 + browser login/checkout/4staffstate/completed-unpaid/receipt-paid/guest401; dữ liệu TEST mô phỏng |
| Địa chỉ/phí giao/hủy/retry/tồn/payment replay | PASS | Regression PostgreSQL riêng; không claim mọi nhánh đã được click browser trong audit này |
| 32 trang Admin | PASS | Mỗi route có nội dung, không alert lỗi;390px không tràn; gồm BI/catalog/kho/PO/nhận/kiểm kê/staff/audit |
| Shopping Assistant | PASS | 6 câu browser: ngân sách, so sánh SKU, phí giao có nguồn, đơn chưa login, prompt injection; click sản phẩm, so API giá/tồn, mobile,0pageerror.1Gemini/5local ở lượt cuối |
| Sales/Admin/AI Ops Agents | PASS | Master52 tạo3nháp; SalesGemini/Admin+Opslocal; SQL verifier khớp nguồn/as-of; không claim3Gemini cùng lượt |
| Approval/outbox/delivery | PASS | Browser sửa3reportv2→trình→duyệt→sentmock; executions53/57/61, audit7bước/report; replay đúng và chặn digest/version sai |
| Master graph/schedule | PASS | SQLite đọcUTF-8:84nodes+connections khớp `demo_workflow.prepare()`,1Master,3schedule disabled |
| Data Automation | PASS | Full suite kiểm staging/provenance/ảnh/quyền/digest/dedup; trang nguồn đọc được. Không crawl/duyệt metadata mới chỉ để tạo kết quả |
| OpenClaw Gateway/plugin | PASS |6HTTP200/11tool ngoàiallowlist404; health18789 ready; QA qua Masterexecution65:8PASS/CODBLOCKED,scopePASS |
| Incident proposal/replay/approval | PASS | Tool đề xuất replay200, regression evidence/replay/rollback/quyền; panel hiển thị FAIL→retest TEST đã lưu. Không tạo sự cố DEMO mới |
| n8n canvas/execution UI | BLOCKED | Owner Sign in, không SMTP; webhook/SQLite/native executions kiểm riêng. Owner dùng phương án chính thức bên dưới |
| OpenClaw Control UI có quyền | BLOCKED | Không nhập token vào browser; không claim đã thao tác UI. Dùng Gateway/API evidence và panel thật |
| Gemini OpenClaw multi-turn | BLOCKED | Retest CLI deadline100s; không reservation/provider run mới trong DB;4record cũ còn nguyên. Không retry mù, chưa kết luận nguyên nhân provider |
| VNPAY Sandbox merchant | BLOCKED | Thiếu merchant/HTTPS Return-IPN; adapter/mock suite đạt, chưa thanh toán provider thật. Không chặn DEMO COD |
| Telegram thật/schedule bật | NOT TESTED | Chưa được phép; DEMOmock,3schedule disabled. Owner cần duyệt rõ đích/version/lịch |
| Production/load/security/accessibility toàn diện | NOT TESTED | Không thuộc release portfolio; pattern scan không chứng minh không có secret trong toàn lịch sử Git |

## Lỗi phát hiện và sửa

1. **Xung đột API:** catalog và Browser QA cùng GET `/api/v1/store/staff/quality`. Catalog bị nhận payload QA, `verified_images` thiếu. Giữ route catalog, chuyển GET operations sang `/staff/quality/operations`, cập nhật Agent Center và test hai payload độc lập/quyền.
2. **Assertion cũ:** allowlist Master thiếu `RetailOpsOperations01` đã có trong OpenClaw. Cập nhật test theo đúng credential DEMO hiện có; không thêm credential hoặc đổi graph runtime.
3. **Teardown không phù hợp audit:** fixture cũ tự DROP TEST DB. Thêm retain flag và runner buộc prefix TEST/loopback/fresh name; audit giữ toàn bộ DB. Không xóa DB/volume đã có.
4. **Handoff README cũ:** còn mô tả payment ở mức thiết kế, chỉ cổng LIVE và thiếu AI/DEMO mới. Viết lại từ trạng thái đã kiểm, phân biệt dữ liệu thật/mô phỏng và blocker.
5. **Tràn mobile khi dữ liệu tải xong:** select sản phẩm ở Tồn kho/Đơn nhập rộng578px trên viewport390px. Chờ API hoàn tất mới tái hiện được; sửa `min-width:0` cho select/label trong form Admin, giữ bảng cuộn riêng. Browser harness kiểm lại toàn32trang sau sửa.

Lượt đầu full suite92PASS/2FAIL/171,31s; lượt sau94PASS/184,42s. Browser quét đầu37PASS/2BLOCKED chờ dữ liệu chưa đủ; khi chờ API đầy đủ thì35PASS/2FAIL/2BLOCKED, phát hiện tràn mobile ở hai trang trên; chỉ kết quả sau sửa mới dùng làm checklist cuối. Mask ảnh chờ dữ liệu ổn định và che cố định cột khách hàng trước publish. Không gọi lượt lỗi là PASS. Các lỗi harness khác: run ID không phải UUID; TEST port thuộc runtime cũ; decode output Docker theo Windows sai; OpenClaw UI networkidle timeout; script shopping cũ chờ heading sau restart. Đã sửa harness/khởi động đúng source và chạy lại phần liên quan. Master không hỏng encoding, không import lại.

## Lệnh và bằng chứng

| Kiểm tra thực chạy | Kết quả |
|---|---|
| Venv Python wrapper allowlist password/port local trong RAM → `scripts/test_suite.py` | TEST baseline `retailops_test_release_20261208_b`;94passed/184,42s; provider/HTTP/Telegram mock trong test |
| `npm.cmd run check --prefix frontend`; launcher build `dist-demo` | PASS, bundle571,79kB warning >500kB giữ nguyên |
| `npm.cmd run check --prefix qa`; `python -m pip check` | PASS |
| `npm.cmd audit --prefix frontend --json`; QA audit |0vulnerability; Python CVE audit riêng NOT TESTED |
| `node qa/runner.mjs` với env QA | DEMO8PASS/1BLOCKED; TEST9PASS, không simulation fault ở lượt baseline |
| `node qa/release.mjs` |37PASS/2BLOCKED/0FAIL;32Admin+4Storefront+QApanel;0pageerror/HTTP5xx |
| `node output/playwright/release/commerce.mjs` | TESTCOD→staff lifecycle→receipt, guest401,0pageerror |
| `node output/playwright/release/shopping.cjs` |6câu, click product, APItruth, mobile,0pageerror;1Gemini/5local |
| `node output/playwright/release/automation.cjs` | Master52/3reportv2/mock delivery53/57/61, replay/digest/version đạt |
| `python -m retailops.verify_reporting --root <root> --output <artifact>` | Sales/Admin/AI Ops đối soát độc lập khớp nguồn |
| `python -m retailops.verify_openclaw tools --root <root>` |6allow200/11deny404, QAexecution65 qua Master |
| `python -m retailops.verify_openclaw agent --root <root> --provider gemini` | BLOCKED deadline, không request lặp tự động |
| `git diff --check`; tracked-file pattern scan | PASS;237trackedfiles ở lượt đầu,0secretpattern/0forbiddenpath. Không scan toàn bộ lịch sử |

Artifacts đầy đủ ngoài Git: `output/playwright/release/`, `output/playwright/release-tests-final.log`, `output/playwright/openclaw/tool-calls.json`. Không lưu credential/browser trace/customer export vào Git. Bộ screenshot công khai ở [release/](release/), chỉ ảnh thật đã che PII; OpenClaw dùng ảnh QA panel, n8n chỉ Sign in vì quyền bị chặn.

**CI đã xác minh độc lập:** [run48096837645](https://github.com/taiiswibu/retailops-ai/actions/runs/48096837645), commit `fb2899c`, hai job backend/frontend SUCCESS. Backend **94passed/77,60s**,1deprecation warning OpenTelemetry từ dependency; frontend clean install/check/build/audit và QA syntax/audit đạt. Commit tài liệu sau đó kích hoạt lượt CI mới; xem check của PR cho HEAD mới nhất. Workflow không deploy/gọi model/gửi Telegram.

## Dữ liệu và bảo toàn

Đối chiếu database bằng transaction READ ONLY, chỉ ghi aggregate ra artifact:

| Phạm vi | SKU/revision | Đơn/movement | Giá bán/receipt/tiền thu |
|---|---|---|---|
| DEMO |118/237|10/48|24/2/30.000VND mô phỏng|
| LIVE |118/237|0/0|0; không phát sinh giao dịch audit|

Counts DEMO nghiệp vụ khớp trước/sau đợt audit; chỉ telemetry/report/outbox bổ sung có chủ đích. TEST riêng có checkout/receipt mới và được giữ để kiểm. AI Ops65run/24chatbot/23fallback/8error/36411token là **snapshot tích lũy lúc SQL verifier chạy**, không phải phát sinh mới toàn bộ; lượt chatbot sau đó thay telemetry. Không cộng GBP/VND hoặc gọi thu COD mô phỏng là doanh thu thật.

## PR và kế hoạch hợp nhất

Fetch/đọc19PRmở trước khi tạo releasePR; toàn bộ19head đều là ancestor của release, main cũng là ancestor. Các PR cũ không có CI checks tại snapshot; trạng thái MERGEABLE/UNKNOWN chỉ là quan sát tức thời, UNKNOWN không được gọi là conflict.

| PR | Base → head | Trạng thái |
|---|---|---|
|#2|main → feature/day3-automation|OPEN|
|#3|feature/day3-automation → feature/day4-commerce|OPEN|
|#4|feature/day4-commerce → feature/day4-real-data|OPEN|
|#5|main → feature/day4-real-data|OPEN; gom phần#2–#4|
|#6|feature/day4-real-data → feature/retail-platform|OPEN|
|#7|feature/retail-platform → feature/product-catalog|OPEN|
|#8|feature/product-catalog → feature/admin-portal|OPEN|
|#9|feature/admin-portal → feature/inventory|OPEN|
|#10|feature/inventory → feature/staff-authentication|OPEN|
|#11|feature/staff-authentication → fix/catalog-quality|OPEN|
|#12|fix/catalog-quality → feature/checkout|OPEN|
|#13|feature/checkout → feature/demo-environment|OPEN|
|#14|feature/demo-environment → fix/user-experience|OPEN|
|#15|fix/user-experience → feature/payment|OPEN|
|#16|feature/payment → feature/data-automation|OPEN|
|#17|feature/data-automation → feature/shopping-assistant|OPEN|
|#18|feature/shopping-assistant → feature/reporting-agents|OPEN|
|#19|feature/reporting-agents → feature/workflow-automation|OPEN/DRAFT|
|#20|feature/workflow-automation → feature/openclaw-operations|OPEN/DRAFT|

Diff `origin/main...release/portfolio-v1` trước commit ảnh/tài liệu:209file,+21890/−177; đây là toàn bộ stack, không phải chỉ bản sửa audit. Reviewer cần phân biệt diff `9dc4d7a...HEAD` (audit) với diff main (toàn sản phẩm).

**Đề xuất:** một Draft releasePR vào main để review snapshot tích hợp + CI, chưa merge. Chủ dự án chọn cách hợp nhất sau nghiệm thu:

[Draft PR #21](https://github.com/taiiswibu/retailops-ai/pull/21) đã tạo, OPEN/base main/MERGEABLE được đọc lại trên `c2cee57`;223file,+22336/−172 là diff toàn stack tại snapshot đó. Runtime cùng SHA được launcher kiểm và smoke cuối8PASS/CODBLOCKED; n8n/OpenClaw readiness200. Commit handoff kế tiếp chỉ sửa tài liệu và cần cập nhật manifest runtime. CI trên HEAD mới nhất xem trực tiếp ở PR; không dùng trạng thái của SHA trước thay thế.

1. Xác minh main/head không đổi và backup/restore theo runbook trước thao tác vận hành; review migrations và phạm vi dữ liệu.
2. Nếu dùng releasePR tổng hợp: review toàn diff và CI trên HEAD cuối, chủ dự án tự merge bằng chiến lược giữ ancestry; sau đó tự quyết định đánh dấu các PR stack đã được thay thế. Agent không đóng PR/xóa nhánh.
3. Nếu giữ review từng PR: review#2→#3→#4 rồi#6…#20 từ dưới lên, kiểm lại base/checks từng bước;#5 là aggregate trùng, không dùng thêm như một feature độc lập. Sau đó cập nhật releasePR theo main mới, chạy lại CI/review diff trước khi chủ dự án merge.

Không squash/cherry-pick cả hai đường aggregate và stack, không force push/rebase sửa lịch sử, không bật auto-merge. Dừng để chủ máy nghiệm thu DEMO.

## Khôi phục quyền n8n

Owner cần kiểm password manager của chính mình; agent không trích password trình duyệt. Instance hiện có owner nhưng chưa SMTP. Nếu có SMTP được cấu hình đúng, owner dùng Forgot password. n8n không hỗ trợ tắt login ở phiên bản hiện hành; theo [hướng dẫn user management chính thức](https://docs.n8n.io/deploy/host-n8n/configure-n8n/user-management.md).

Nếu không còn password/SMTP: chỉ chuẩn bị phương án CLI `user-management:reset` theo [tài liệu chính thức](https://docs.n8n.io/deploy/host-n8n/configure-n8n/use-the-command-line.md#user-management). Trước khi được phép thực hiện cần backup nhất quán volume SQLite/key hiện tại ngoài Git, checksum/kiểm restore cô lập và inventory workflow/credential. Reset làm thay đổi tài khoản/ownership; không phải đổi password đơn giản. Cần chủ máy duyệt rõ ảnh hưởng, khung bảo trì và phương án khôi phục. **Chưa reset, chưa đổi encryption key, chưa gửi email khôi phục.**

## Chủ máy nghiệm thu tiếp

Mở4180Storefront/Admin, xem Agent Center/Approval và các ảnh. Owner xử lý n8n; kiểm Gemini OpenClaw khi budget/provider cho phép; merchant cung cấp VNPAYSandbox/HTTPS nếu cần. Telegram thật và schedule phải có yêu cầu riêng. DEMO4180/8016, n8n5683, OpenClaw18789 và PostgreSQL được giữ chạy; runtime cuối được launcher đối chiếu với HEAD sau commit.
