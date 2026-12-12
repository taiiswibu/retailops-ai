# Kiểm tra bảo mật local · 12/12/2026

Phạm vi: FastAPI/Python, React/TypeScript, quyền staff/customer/service/operations, tool gateway, dependency và loopback runtime. Đây là review code cùng regression có fixture và probe hữu hạn; không phải pentest, chứng nhận production hoặc bằng chứng không còn lỗ hổng. Owner: IT Operations; nghiệp vụ giá/tồn/tiền vẫn do Admin/Kho quyết định.

## Phát hiện mức trung bình

**S01 · Tài khoản DB của ứng dụng còn quyền quản trị.** SQL runtime `SELECT current_user,rolsuper,rolcreatedb FROM pg_roles WHERE rolname=current_user` trả `retailops|t|t`. [Kết nối mặc định](../retailops/load.py#L28) và [dependency historical](../retailops/api/db.py#L20) dùng cùng PGUSER. Nếu ứng dụng bị chiếm quyền, quyền DB rộng làm tăng phạm vi tác động. Chưa có bằng chứng SQL injection; SQL nghiệp vụ đang parameterized, historical đọc bằng transaction READ ONLY và tool Agent không nhận SQL.

Giới hạn chấp nhận hiện tại: portfolio loopback, không mở internet hoặc gọi là production-ready. Trước pilot, IT Operations cần tách tài khoản migration/backup khỏi runtime DML, kiểm grant từng schema/sequence/function trên restore TEST và kiểm lại toàn suite trước đổi cấu hình vận hành. Chưa tự đổi role/password/owner trên LIVE: startup còn dùng đường migration hiện có, đổi quyền tùy tiện có thể làm gián đoạn runtime. Không hạ quyền hoặc sửa credential của n8n.

Đã chuẩn bị [harness quyền runtime](../scripts/verify_runtime_privileges.py) và chạy thật trên TEST: role NOLOGIN không superuser/createdb/createrole/replication/bypassrls, không server-file/program roles; đọc historical được, UPDATE historical và DDL retail bị từ chối. Staff login, đọc catalog, tạo supplier/mapping/PO, duyệt, nhận hàng và đối soát ledger qua ASGI đều đạt dưới role giới hạn. Toàn bộ grants/role/giao dịch được rollback; fingerprint TEST giữ nguyên. Plan SQL review nằm trong `output/system-acceptance-20261212/runtime-privileges.sql`, chưa áp dụng LIVE và chưa tạo login/password. [GRANT](https://www.postgresql.org/docs/16/sql-grant.html) và [SET ROLE](https://www.postgresql.org/docs/16/sql-set-role.html) dùng đúng PostgreSQL16. Đây chưa phải full regression dưới tài khoản runtime mới hoặc triển khai phân tách migration.

## Lỗi tương thích đã sửa và probe thật đạt

**S02 · OpenClaw–Gemini không hoàn tất tool loop.** Probe thật có một lượt200/call `retailops_health`, lượt tiếp theo upstream400; Groq cùng kịch bản đạt hai lượt/5.362 token. Đây là lỗi tính sẵn sàng, không phải bằng chứng vượt quyền.

SDK `@openclaw/ai@2026.12.5` chọn generic envelope cho provider loopback tự đặt tên và phát lại `provider_specific_fields.thought_signature`. [Gemini OpenAI compatibility](https://aistudio.google.com/docs/openai) và [thought signatures](https://docs.cloud.google.com/gemini/platform/models/capabilities/thinking/thought-signatures) yêu cầu giữ chữ ký opaque đúng envelope của Google. [Gateway](../retailops/store/quality.py) chuyển nguyên chữ ký sang `extra_content.google.thought_signature` chỉ cho Gemini; không tạo chữ ký, không lưu giá trị vào telemetry, không đổi quyền, model, key hoặc quota. Giữ envelope Groq.

Hai test protocol mới mô phỏng cả lượt đầu SSE và lượt sau; provider mock trả400 khi thiếu envelope, sau sửa trả200. Targeted25PASS; full cuối192PASS/203,85s gồm guard CSV. Sau quota tự hết hạn, probe thật lúc14:02 ngày12/12 đạt hai lượt, hai upstream HTTP200, tool `retailops_health`, tổng5.170token. Evidence `gemini-after-signature-fix.json`; không xóa reservation/nới budget hoặc thay model/key. Một probe đạt không chứng minh SLA của provider.

## Bằng chứng kiểm soát đã đạt

**S03 · CSV formula injection qua nhãn đơn vị tồn — đã khắc phục.** [Policy](../retailops/store/inventory.py#L330) trước sửa chấp nhận `=1+1` (test đỏ nhận200 thay vì422), trong khi mẫu CSV dùng đơn vị đó làm ô bảng tính. Theo [OWASP CSV Injection](https://community.owasp.org/attacks/CSV_Injection), dấu công thức còn có biến thể full-width theo locale. Bản sửa từ chối tiền tố công thức ASCII/full-width và ký tự điều khiển khi lưu, đồng thời [chặn xuất template từ dữ liệu cũ không an toàn](../retailops/store/receipt_import.py#L136) bằng409. Không chèn ký tự làm đổi đơn vị trong vòng xuất/nhập CSV. Cần quyền staff và thao tác mở bảng tính để khai thác; chưa thực thi công thức hoặc chứng minh tác động ngoài TEST.

Kiểm chứng: targeted19PASS/49,11s; full cuối **192PASS/203,85s** sau mở rộng full-width, trên TEST mới. Kiểm trực tiếp3nhãn hợp lệ giữ nguyên/9biến thể nguy hiểm bị chặn. SQL LIVE có0đơn vị nguy hiểm, không migration/backfill hoặc sửa dữ liệu. Evidence `csv-security-proof.json` và `csv-security-implementation.json` giữ local.

| Kiểm tra | Bằng chứng / giới hạn |
|---|---|
| Staff/customer/object ownership | Full PostgreSQL192PASS gồm auth, session, permission và đơn không thuộc chủ; browser TEST9/9, Backoffice34/34, historical guest deny. Không suy thành penetration test. |
| CSRF/browser và output | Header hành động, kiểm cross-site của staff, HttpOnly/SameSite cookie; không tìm thấy `dangerouslySetInnerHTML`, `eval`, `shell=True` trong phạm vi source đã rà. Loopback HTTP là thiết kế local, không đánh thành lỗi TLS. |
| SSRF và nguồn | Collector HTTPS allowlist, robots, same-host redirect,2MB và dừng401/403/429; adapter regression7PASS, pipeline rollback/replay có TEST restore. Robots không được suy thành quyền tái sử dụng dữ liệu. |
| Tool boundary | 4 read tool200/ok; 2 write tool schema sai trả structured invalid_arguments; 11 tool ngoài allowlist404; token sai401. Valid QA/replay và incident đã chạy qua Gateway. |
| Child process/secrets | Regression xác minh runner `shell=False`, không nhận DB/provider/operations token; screenshot masking trong QA. Không đưa trace/session/dump/raw export vào Git. |
| Phê duyệt và gửi | Lô46 và lô4 LIVE gắn xác nhận chủ dự án/digest/actor/DB; 48 selling prices bảo toàn. Báo cáo DEMO v1 có submit/approve; không gọi send, không queue/gửi Telegram thật. |
| Dependency JavaScript | `npm audit --json --ignore-scripts` trong frontend và qa trả0advisory; không tự audit fix hoặc đổi dependency. |
| Dependency Python |40package installed được tra tên/version qua [OSV querybatch](https://google.github.io/osv.dev/post-v1-querybatch/),0match/không pagination. `pip check` đạt riêng; không gọi nó là vulnerability scanner. |

Artifact local: `output/system-acceptance-20261212/{python-osv-audit,frontend-npm-audit,qa-npm-audit,openclaw-tools,openclaw-valid-qa,openclaw-qa-replay,openclaw-valid-incident,incident-acceptance}.json`; các log/model artifact thô chỉ giữ local ngoài Git. Không phát hiện mới mức cao/critical trong phạm vi kiểm tra này; S01 còn mở trước pilot; S02 đã được probe thật sau sửa và S03 có regression đạt.
