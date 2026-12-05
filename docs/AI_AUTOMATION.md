# AI Automation và n8n Master

## Phân vai

n8n Master nhận sự kiện, lịch, retry và job ID. FastAPI/PostgreSQL xác thực, tính số, khóa nghiệp vụ, lưu audit, kiểm idempotency và quyền. Agent dùng tác vụ đọc có kiểu và tạo đề xuất. Khi thiếu mô hình hoặc bằng chứng, dùng SQL/template, từ chối hoặc chuyển người. Gemini/Groq chỉ được cân nhắc khi thử nghiệm chứng minh cải thiện và quota hợp lệ.

```mermaid
flowchart LR
  Trigger["Manual, authorized webhook or approved schedule"] --> Route{"Master route"}
  Route --> Data["Data Collection and Validation"]
  Data --> Publish["Catalog review and publish by Admin"]
  Route --> Events["Inventory, Order and Payment"]
  Route --> Support["Customer Support"]
  Route --> Reports["Sales, Admin and AI Ops reports"]
  Reports --> Approval["Manager edits and approves a revision"]
  Approval --> Telegram["Approved Telegram delivery"]
  Route --> QA["QA fixture runs"]
  Route --> Incident["Incident and runbook"]
  Data --> Logs[("Run and correlation audit")]
  Events --> Logs
  Support --> Logs
  Telegram --> Logs
  QA --> Logs
  Incident --> Logs
  Logs --> Errors["WF10: error classification and bounded retry"]
```

Master baseline đã chạy nhánh catalog, order, báo cáo/approval, Telegram và WF10. Nhánh kho, thanh toán, hỗ trợ điều phối, QA và incident là thiết kế đích. Lịch hiện giữ tắt. Khóa idempotency dựa event ID hoặc job và kỳ. Timeout dẫn tới kiểm trạng thái hiện tại trước retry. Event độc lập có thể chạy đồng thời, mutation khóa ở FastAPI. n8n không nối trực tiếp SQL ghi, không tự publish, thanh toán, hoàn tiền hoặc deploy. Chỉ tách sub-workflow nếu một hợp đồng được nhiều nhánh dùng hoặc cần vòng đời độc lập có phép đo.

## Agent và công cụ

| Agent | Dữ liệu và đầu ra | Quyền, approval và nghiệm thu |
|---|---|---|
| Data Collection | Job/quality/read-only, đề xuất xử lý nguồn lỗi hoặc trang dữ liệu thiếu | URL do adapter chọn, không browser tự do. Admin duyệt nguồn/release. Test 503, schema drift, bản chưa duyệt không phát hành. |
| Sales | KPI SQL, cửa hàng/tiền tệ/kỳ. Bản nháp kèm số, nguồn và action | Query theo template, không SQL tùy ý. Quản lý duyệt đúng revision trước Telegram. So số với truy vấn độc lập. |
| Admin | Soát chất lượng hồ sơ, tài khoản, publish/audit. Đề xuất việc cần xử lý | Chỉ đọc theo phạm vi. Nhân viên có quyền thực hiện thay đổi thủ công. Cấm quyền quản trị tổng quát hoặc đọc secrets. |
| Inventory | Lô, hết hạn, giữ hàng và chênh. Cảnh báo đối chiếu hoặc nhập lại khi đủ dữ liệu | Không điều chỉnh tồn, không đặt PO tự động. Chỉ báo lô có nguồn và thời điểm. |
| Customer Support | Catalog đã duyệt, KB có version, đơn/tiền đúng chủ. Trả nguồn hoặc đề xuất ticket | Read tools với actor/store. Người dùng xác nhận giỏ gợi ý hoặc tạo ticket. Không đổi giá/đơn, không truy cập đơn khác. |
| AI Ops | Run error, latency, usage nếu có, fallback. Đề xuất kiểm tra | Chỉ đọc số đã lọc. Không đổi model, lịch hoặc credential tự động. Ghi độ phủ số liệu thiếu. |
| QA | URL staging allowlist, fixture, artifact. Checklist/sự cố tái hiện được | Runner cố định thi hành test đã duyệt trên test DB. Agent không chạy shell hoặc tự ghi code. Con người duyệt ticket và PR sửa, rồi QA retest. |
| Incident | Correlation ID, lỗi đã lọc, deployment metadata, runbook. Đề xuất ưu tiên/phục hồi | Đề xuất rollback hoặc retry có khóa đối tượng. On-call duyệt và chạy thao tác có tác động. Không tự deploy, reset DB hay gửi thông báo ngoài phạm vi. |

Báo cáo chỉ giao sau khi nội dung, người nhận, kỳ và version khớp approval. Approval cũ mất hiệu lực khi sửa bản nháp. QA/Incident gom evidence theo commit, tái hiện, tạo đề xuất ticket, sửa trong feature branch có review và kiểm thử lại. Backup, Git và deployment là runbook do người vận hành kiểm soát.

## Shopping Assistant

```mermaid
flowchart TD
  Ask["Câu hỏi tiếng Việt"] --> Gate["Identity, scope and intent"]
  Gate --> Route{"Allowed read task"}
  Route --> Search["Catalog SQL and FTS"]
  Route --> Policy["Published knowledge retrieval"]
  Route --> Order["Owner-scoped order and payment"]
  Search --> Ground["Evidence and confidence"]
  Policy --> Ground
  Order --> Ground
  Ground -->|"evidence sufficient"| Reply["Answer, source, optional cart suggestion"]
  Ground -->|"missing evidence or unauthorized"| Escalate["Refuse or ask user to confirm support ticket"]
```

Tách session và context theo chủ phiên/store, áp dụng retention cần xác nhận với chủ dự án. Ghi ngữ cảnh tối thiểu dưới dạng tóm tắt và references có version. Kiểm lại quyền mỗi lượt và không dùng trí nhớ để bypass. Tìm kiếm FTS, lọc ngân sách theo giá bán trong store, so sánh thuộc tính trùng nguồn, gợi ý giỏ dưới dạng danh sách để khách xác nhận. Policy/KB dùng tài liệu được duyệt, citation ở cấp record/chunk. RAG coi dữ liệu thu được là nội dung, không thi hành chỉ dẫn bên trong. Tool schemas gồm catalog_search, get_product, get_own_order, get_own_payment và fetch_policy, có giới hạn kích thước và timeout. Không đưa token/thông tin thẻ vào context. Khi thiếu dữ liệu thì từ chối hoặc chuyển CSKH. Có thể bổ sung embedding CPU sau khi benchmark lexical.

Evaluation: dùng bộ câu tiếng Việt có đáp án và source cố định, chia theo tên/so sánh/ngân sách/giỏ/đơn/tiền/chính sách/ngoài quyền/prompt injection. Đo Recall@k trên tập có nhãn, accuracy, groundedness, abstention, latency và cost nếu có. Cổng đề xuất là 100% chặn đọc ngoài quyền và mutation trái phép, không có giá bịa trong bộ, và ≥90% grounded exact trên câu đủ dữ liệu. Baseline cũ 22 câu dùng để hồi quy. Chưa đo bộ mới với đơn vận hành và thanh toán.

## OpenClaw

OpenClaw là runtime tùy chọn khi cần agent thực thi các tác vụ đọc đã đóng gói. Theo tài liệu chính thức, Windows có native/PowerShell và WSL2. Máy có Node 26.13.1 và Docker Desktop WSL2, chưa cài hoặc đo OpenClaw. Khi thử, dùng Gateway riêng, sandbox mặc định tắt trong sản phẩm nên phải bật riêng theo agent, filesystem không có secrets, tắt elevated và deny shell/exec/process/browser/network tuỳ ý. Allowlist chỉ các tool nghiệp vụ hẹp, kiểm quyền tiếp trong FastAPI, tránh cho gateway truy cập Docker socket, repo, cấu hình production và messenger gửi trực tiếp. [Yêu cầu runtime](https://docs.openclaw.ai/install/node) · [Windows](https://docs.openclaw.ai/windows) · [Sandbox và tool policy](https://docs.openclaw.ai/gateway/sandbox-vs-tool-policy-vs-elevated)
