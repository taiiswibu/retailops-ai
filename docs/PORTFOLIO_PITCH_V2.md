# RetailOps AI V2 · nội dung portfolio và phỏng vấn

## Giới thiệu ngắn

RetailOps AI là MVP local-first cho siêu thị mini Việt Nam. Khách xem catalog có nguồn, đặt đơn COD và theo dõi đơn; nhân viên xử lý đơn, nhập hàng, lô/hạn và đối soát tiền thu; quản lý xem báo cáo và duyệt thay đổi hoặc thông báo theo phiên bản. AI Automation nằm trong Backoffice: một n8n Master điều phối, OpenClaw dùng sáu tool giới hạn, SQL/Python tính số liệu, LLM chỉ giải thích bằng chứng hoặc chọn tool. Demo không thu tiền thật, lịch gửi đều tắt.

Giá trị kỹ thuật có thể kiểm: pipeline UCI Online Retail II GBP với row identity và active snapshot; catalog provenance/revision; PostgreSQL ledger, reservation, receipt và approval digest/outbox; FastAPI modular monolith; React responsive; Playwright Edge thật; môi trường DEMO/TEST/LIVE tách biệt. Release V2 có 122/122 backend tests trên TEST mới, Storefront DEMO 26/26 browser checks, Backoffice 34/34, Automation DEMO 10/10 và TEST 11/11. Các con số là độ phủ kịch bản local, không chứng minh ROI, hiệu quả khách hàng hay production readiness.

**Ảnh và số đo:** [Release audit](RELEASE_AUDIT_V2.md) · [Storefront](release-v2/storefront.png) · [Dashboard](release-v2/dashboard.png) · [Agent Center](release-v2/agents.png) · [Workflow Center](release-v2/workflow.png). Catalog review 40 SKU/23 giá DEMO còn draft vì bằng chứng Milo chưa chứng minh tên đề xuất; không có completeness “sau công bố”.

## Giải thích khi phỏng vấn AI Automation Engineer

| Câu hỏi | Cách trả lời có bằng chứng |
|---|---|
| Tại sao không dùng LLM tính KPI? | SQL/Python gắn số liệu với kỳ, currency, source và snapshot. Agent chỉ giải thích finding IDs hợp lệ. Dashboard tách giá trị đơn, tiền thực thu và chưa thu; không gọi COD hoàn tất là đã thanh toán. |
| Agent có thể làm gì? | OpenClaw chỉ có health, n8n, report metadata, QA result, đề xuất incident và yêu cầu QA. Tool ngoài allowlist trả 404; input ghi sai schema bị từ chối. Không cấp shell/SQL tùy ý, deploy hay gửi tin trực tiếp. |
| Chặn gửi báo cáo sai thế nào? | Draft → sửa → submit → approve/reject → delivery. Approval buộc đúng version/digest; outbox và idempotency giữ replay an toàn. Telegram chỉ mock trong DEMO; lịch chưa bật. |
| Workflow thật hay chỉ giao diện? | Master `RetailOpsDay3Master` thực tế 86 node, bốn lịch disabled. Webhook read-only execution 68/69 replay và 70 sau publish trả QA 8 PASS/COD BLOCKED; đối chiếu 8 bảng DEMO không đổi. UI mở workflow thật trong n8n nhưng owner UI chưa có quyền đăng nhập. |
| Có kiểm lỗi và recovery không? | Browser QA chạy fixture TEST: tiêm lỗi catalog 503, tạo incident có evidence, quản lý duyệt report, bỏ lỗi và retest 9/9 PASS. n8n timeout 240 giây; backup/restore workflow giữ owner/credential. Không fault injection trên DEMO/LIVE. |
| Provider fallback ra sao? | Groq tool loop hai lượt thành công; Gemini gọi đầu thành công, lượt sau chưa hoàn tất trước deadline. Adapter phân biệt timeout, mạng, JSON/schema và giữ mã HTTP 429. Không quy kết lỗi cho provider khi chưa có bằng chứng. Local fallback có nhãn riêng. |
| Data và ML có dùng đúng phạm vi? | UCI là lịch sử GBP, loại nhãn China/Hong Kong/Macau theo cấu hình, không dùng để quyết định tồn/giá Việt Nam. Snapshot 1.067.001 dòng và forecast artifact có SHA khớp. Forecast là backtest lịch sử, không phải dự báo doanh số cửa hàng thật. |
| Điều gì còn thiếu để pilot? | Nguồn catalog có quyền và đủ độ phủ, chứng từ nhập/giá thật, merchant/HTTPS, vận hành backup/restore, security/load/accessibility sâu và phỏng vấn cửa hàng. Catalog Milo cần review mới và phê duyệt payload mới trước publication. |

## Đo lường tiếp theo

Với cửa hàng thật, đo thời gian xử lý đơn, tỷ lệ đối soát COD có chứng từ, độ chính xác tồn theo kiểm kê, tỷ lệ cảnh báo được xử lý và tỷ lệ báo cáo bị sửa/từ chối. Xác định kỳ gốc, owner, mẫu quan sát và quyền dữ liệu trước khi đặt mục tiêu. Không chuyển số DEMO hoặc TEST thành doanh thu, lợi nhuận, tiết kiệm hoặc tỷ lệ lỗi vận hành thật.
