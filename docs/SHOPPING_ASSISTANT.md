# AI Shopping Assistant · 08/12/2026

## Decision card và Definition of Done

- **User/pain:** khách DEMO cần tìm hàng trong ngân sách, đối chiếu hai mặt hàng, hỏi giá/tồn/chính sách và xem đơn của mình. Persona là giả thuyết; chưa phỏng vấn khách hàng hoặc đo tiết kiệm/ROI.
- **Decision/action/owner:** khách mở thẻ nguồn và chọn sản phẩm; nhân viên xử lý khi không đủ dữ liệu; quản lý catalog chịu trách nhiệm tên/quy cách/nguồn và chính sách thương mại. Trợ lý không mua hàng, gửi thông báo hoặc sửa dữ liệu kinh doanh.
- **Data/gaps:** catalog retail đã công bố, giá bán duyệt theo revision, inventory ledger và đơn theo customer session. DEMO có 118 SKU, 24 SKU có giá/tồn mô phỏng. Không có thành phần/dinh dưỡng/công dụng đã kiểm chứng hoặc chính sách hoàn tiền/SLA giao được doanh nghiệp xác nhận. Trả thiếu dữ liệu, không hứa thay cửa hàng.
- **Baseline:** Support SQL full-text hiện có; thử bộ 30 câu và đối chiếu SKU kỳ vọng trước khi thêm công nghệ. RAG local dùng full-text có sẵn + policy theo topic, phiên bản 1 rút từ hợp đồng Checkout/Payment. Không embeddings, pgvector, vector database, fine-tuning hoặc framework Agent mới.
- **Success/guardrails:** giá/tồn trả về khớp SQL độc lập; không truy đơn ngoài quyền; chỉ sáu công cụ đọc, schema extra=forbid; tối đa 4 tool calls/lượt, không đưa kết quả tool hoặc đơn riêng vào provider. Evidence và next step trên từng câu/thẻ. Nghiệm thu browser 4180, tests, evaluation, telemetry và nhãn local/provider là DoD. Đây là đo kỹ thuật local DEMO, không phải xác nhận của khách hoặc chứng nhận production.

## Kiến trúc thực dùng

React chat nổi tái dùng POST `/api/v1/store/support` và client `storeApi`. FastAPI/Pydantic kiểm input, cookie/rate limit, native function calling qua HTTPX client mở rộng từ `automation/providers.py`. Gemini primary, Groq fallback, rồi baseline local. Server thực thi allowlist và dựng tiếng Việt từ bằng chứng; không hiển thị văn xuôi do LLM tạo. Đây là retrieval + tool planning + grounded rendering, không phải chatbot sinh văn bản tự do.

| Tool | Nguồn và giới hạn |
|---|---|
| search_products | SQL parameterized/full-text hiện có, published/active; ngân sách VND áp lại trên server, gợi ý chỉ hàng mua được |
| get_product | Một UUID sản phẩm công khai, giá bán theo revision công bố |
| check_stock | Cùng API query catalog lấy sellable; không dùng reference price làm sale price |
| compare_products | 2–3 ID; nếu hai tên, lấy mặt hàng khớp đầu tiên mỗi tìm kiếm và yêu cầu khách kiểm quy cách |
| get_my_orders | SQL `customer_id` từ session server; tối đa 5 đơn, không địa chỉ/email/điện thoại, không gọi provider |
| get_store_policy | 5 topic/version 1 có đường dẫn tài liệu và trang nguồn; không dùng KB sandbox GBP cũ |

Chỉ quyền đọc nghiệp vụ; endpoint có ghi rate limit và Agent run. Không migration hoặc DB service mới. Input tối đa 400 ký tự, query 120, ngân sách số nguyên VND; không tỷ giá tự suy. Mỗi provider tối đa một request/lượt, connect 3s/read 8s, tối đa hai provider. HTTP/network/timeout/schema lỗi → provider tiếp theo/local, không retry vô hạn. Không cấp URL, SQL, shell, hoặc hosted tools cho model.

Phiên server RAM tối đa 256, TTL 30 phút; chỉ giữ tối đa 6 ID sản phẩm công khai. Cookie HttpOnly/SameSite Strict, bind hash token đăng nhập; đổi tài khoản/logout xóa context cũ. UI giữ 6 lượt trong RAM, không localStorage transcript. Restart mất context. Không nhận history, customer ID hoặc tool names tùy ý từ browser.

Defense dựa trên capability: model chỉ đề xuất tool theo schema, output text bị bỏ, mọi giá/tồn/status dựng bằng database. Nội dung crawl không vào prompt, không được thực thi; React render text. Bộ lọc từ khóa từ chối sớm một số yêu cầu nguy hiểm, không coi nó là cơ chế bảo vệ duy nhất. User question và ID công khai có thể tới provider; không gửi kết quả đơn. Log chỉ metadata/tools/attempts, không chat, tool args, account hoặc prompt.

## Provider và cấu hình

Model dùng thật: **Gemini `gemini-3.5-flash-lite`**, **Groq `openai/gpt-oss-20b`**. GET model list chính thức trả 200 và chứa cả hai ID. Đã đọc [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling), [model list](https://ai.google.dev/api/models), [pricing Free tier](https://ai.google.dev/gemini-api/docs/pricing), [Groq tool use](https://console.groq.com/docs/tool-use/overview), [models](https://console.groq.com/docs/models) và [limits](https://console.groq.com/docs/rate-limits). Gemini protobuf Schema không nhận `additionalProperties`; adapter bỏ trường này khi gửi Gemini, server vẫn enforce đầy đủ. Lượt HTTP 400 ban đầu được ghi là lỗi, không tính thành công.

Chủ tài khoản xác nhận cả hai Free tier chưa billing và cho phép thử trong phiên này; không có API xác minh billing độc lập. Không bật billing, đổi credential hoặc dịch vụ trả phí. Cấu hình shopping DEMO riêng trong `.env.demo-shopping` ở workspace chính, ngoài Git, với các tên `RETAILOPS_DEMO_SHOPPING_{ENABLED,FREE_TIER_CONFIRMED,GEMINI_API_KEY,GEMINI_MODEL,GROQ_API_KEY,GROQ_MODEL}`; hai flag phải bằng 1 mới gọi. `.env.example` chỉ placeholder. LIVE dùng namespace `RETAILOPS_SHOPPING_`; runtime DEMO chỉ nạp namespace DEMO, vẫn chặn generic LLM/Telegram credentials và giữ delivery mock. Không thay ba script cá nhân, n8n, Docker volume hoặc LIVE.

## Đánh giá đo được

`tests/shopping_questions.json`: 30 câu dựa vào catalog/policy hiện có; 14 câu có SKU kỳ vọng, còn lại kiểm ngân sách rỗng, SKU không có, thành phần/công dụng thiếu, chính sách, quyền và injection. Giá/tồn đối chiếu bằng SQL riêng theo từng sản phẩm, không lấy câu LLM làm đáp án chuẩn. Bộ cố định do người triển khai soạn; không phải benchmark độc lập hoặc bộ holdout khách hàng.

| Cùng tập câu hỏi, lượt cuối | Kết quả |
|---|---|
| Legacy Support retrieval | 8/14 câu tìm đủ SKU kỳ vọng |
| Local mới | 30/30 tiêu chí; retrieval 14/14 |
| Provider thật + fallback | 30/30 tiêu chí; retrieval 14/14 |
| Giá/tồn tất cả kết quả | Khớp SQL đối chiếu, không có giá/tồn do LLM điền |
| Generation requests trong lượt cuối | 30 requests thật: Gemini 16 ok/4 timeout/3 HTTP503; Groq 6 ok/1 HTTP400 |
| Cách hoàn tất 30 câu | 22 câu có tool plan provider thành công; 7 câu local do quyền/guardrail; 1 so sánh local sau cả hai lỗi |
| Usage trong response thành công | 14.833 token tổng input/output có báo; request timeout/lỗi chưa có usage, không suy ra chi phí 0 |
| Độ trễ hàm cả local/provider | Median theo cách chọn upper-middle 2.137 ms, max 9.628 ms; không phải SLA |

Lượt đầu trước sửa: local 28/30, provider+fallback 29/30. Sửa stop words, so sánh chọn một SKU mỗi tên, câu hỏi giá/tồn không ẩn SKU chưa bán rồi chạy lại đủ 30. Baseline mới đã đạt mục tiêu trên tập này nên chưa cần semantic search. Không chứng minh semantic retrieval kém hơn; câu tự nhiên chưa thấy, lỗi gõ và đồng nghĩa ngoài tập còn có thể không tìm được.

Lệnh tái lập (venv hiện có, root là workspace chứa config local):

```powershell
D:/Code/project_AI/RetailOps_AI/.venv/Scripts/python.exe -m retailops.evaluate_shopping --root D:/Code/project_AI/RetailOps_AI --live
npm.cmd run check
# frontend: build do launcher DEMO thực hiện
./scripts/demo.ps1 -Action start -Root D:/Code/project_AI/RetailOps_AI -Revision feature/shopping-assistant -NoBrowser
```

Chỉ dùng `--live` khi đã xác nhận Free tier. Artifact `output/playwright/shopping-assistant/evaluation-live.json` là dữ liệu local thật; tests fixture/provider MockTransport là mock, phân biệt rõ. API `/staff/shopping-metrics` và Agent Center tái dùng `retail.agent_runs`: số lượt hỏi, attempts theo provider/model, latency, lỗi, usage khi có và fallback. Không log nội dung người dùng, không tự điền cost hoặc token thiếu.

## Giới hạn và bước tiếp

Không sinh tư vấn công dụng/thành phần; so sánh chỉ metadata, giá và tồn. Provider lỗi hoặc quota đổi vẫn dùng local với nhãn rõ. Policies là sự thật kỹ thuật từ implementation, cần quản lý xác nhận chính sách thương mại trước pilot. Context chỉ tham chiếu ID gần nhất; không nhớ toàn bộ hội thoại hay lưu bền qua restart. Chưa đo người dùng thật/ROI hoặc production load. Chủ máy nghiệm thu chat ở `http://127.0.0.1:4180/#/store`, kiểm thẻ nguồn và Agent Center; chỉ mở rộng retrieval khi có câu lỗi thực tế và mục tiêu đo được.
