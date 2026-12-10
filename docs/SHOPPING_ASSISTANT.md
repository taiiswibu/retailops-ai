# AI Shopping Assistant · 08/12/2026

## Decision card và Definition of Done

- **User/pain:** khách DEMO cần tìm hàng trong ngân sách, đối chiếu hai mặt hàng, hỏi giá/tồn/chính sách và xem đơn của mình. Persona là giả thuyết; chưa phỏng vấn khách hàng hoặc đo tiết kiệm/ROI.
- **Decision/action/owner:** khách mở thẻ nguồn và chọn sản phẩm; nhân viên xử lý khi không đủ dữ liệu; quản lý catalog chịu trách nhiệm tên/quy cách/nguồn và chính sách thương mại. Trợ lý không mua hàng, gửi thông báo hoặc sửa dữ liệu kinh doanh.
- **Data/gaps:** catalog retail đã công bố, giá bán duyệt theo revision, inventory ledger và đơn theo customer session. DEMO có 118 SKU, 24 SKU có giá/tồn mô phỏng. Không có thành phần/dinh dưỡng/công dụng đã kiểm chứng hoặc chính sách hoàn tiền/SLA giao được doanh nghiệp xác nhận. Trả thiếu dữ liệu, không hứa thay cửa hàng.
- **Baseline:** Support SQL full-text hiện có; thử bộ 30 câu và đối chiếu SKU kỳ vọng trước khi thêm công nghệ. RAG local dùng full-text có sẵn + policy theo topic, phiên bản 1 rút từ hợp đồng Checkout/Payment. Không embeddings, pgvector, vector database, fine-tuning hoặc framework Agent mới.
- **Success/guardrails:** giá/tồn trả về khớp SQL độc lập; không truy đơn ngoài quyền; chỉ sáu công cụ đọc, schema extra=forbid; tối đa 4 tool calls/lượt, không đưa kết quả tool hoặc đơn riêng vào provider. Evidence và next step trên từng câu/thẻ. Nghiệm thu browser 4180, tests, evaluation, telemetry và nhãn local/provider là DoD. Đây là đo kỹ thuật local DEMO, không phải xác nhận của khách hoặc chứng nhận production.

## Kiến trúc thực dùng

React chat nổi tái dùng POST `/api/v1/store/support` và client `storeApi`. FastAPI/Pydantic kiểm input, cookie/rate limit, native function calling qua HTTPX client mở rộng từ `automation/providers.py`. Gemini primary, Groq fallback cho tìm kiếm cần diễn giải. Ý định đơn, policy đã nhận diện và so sánh hai tên rõ ràng dùng baseline xác định; lỗi provider cũng về local. Server thực thi allowlist và dựng tiếng Việt từ bằng chứng; không hiển thị văn xuôi do LLM tạo. Đây là retrieval + tool planning + grounded rendering, không phải chatbot sinh văn bản tự do.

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
| Generation requests trong lượt cuối | 21 requests thật: Gemini 13 ok/1 timeout/3 HTTP503; Groq 4 ok |
| Cách hoàn tất 30 câu | 17 câu có tool plan provider thành công; 13 câu local theo quyền/guardrail/policy/so sánh rõ tên |
| Usage trong response thành công | 11.508 token tổng input/output có báo; request timeout/lỗi chưa có usage, không suy ra chi phí 0 |
| Độ trễ hàm cả local/provider | Median 1.172,5 ms, max 9.437 ms; không phải SLA |

Lượt đầu trước sửa: local 28/30, provider+fallback 29/30. Browser nhiều lượt phát hiện model tái dùng ID cũ khi nêu hai tên mới; một lượt đo khác model chọn search thay vì policy nguồn giá. Đã chuyển so sánh hai tên và policy nhận diện được sang local, thêm hồi quy context rồi chạy lại toàn bộ 30 câu. Sửa stop words, so sánh chọn một SKU mỗi tên, câu hỏi giá/tồn không ẩn SKU chưa bán rồi chạy lại đủ 30. Baseline mới đã đạt mục tiêu trên tập này nên chưa cần semantic search. Không chứng minh semantic retrieval kém hơn; câu tự nhiên chưa thấy, lỗi gõ và đồng nghĩa ngoài tập còn có thể không tìm được.

Lệnh tái lập (venv hiện có, root là workspace chứa config local):

```powershell
D:/Code/project_AI/RetailOps_AI/.venv/Scripts/python.exe -m retailops.evaluate_shopping --root D:/Code/project_AI/RetailOps_AI --live
npm.cmd run check
# frontend: build do launcher DEMO thực hiện
./scripts/demo.ps1 -Action start -Root D:/Code/project_AI/RetailOps_AI -Revision feature/shopping-assistant -NoBrowser
```

Chỉ dùng `--live` khi đã xác nhận Free tier. Artifact `output/playwright/shopping-assistant/evaluation-live.json` là dữ liệu local thật; tests fixture/provider MockTransport là mock, phân biệt rõ. Evaluation gọi hàm trực tiếp và ghi artifact riêng, không cộng vào số lượt HTTP runtime. API `/staff/shopping-metrics` và Agent Center tái dùng `retail.agent_runs`: số lượt hỏi, attempts theo provider/model, latency, lỗi, usage khi có và fallback. Không log nội dung người dùng, không tự điền cost hoặc token thiếu.

## Giới hạn và bước tiếp

Không sinh tư vấn công dụng/thành phần; so sánh chỉ metadata, giá và tồn. Provider lỗi hoặc quota đổi vẫn dùng local với nhãn rõ. Policies là sự thật kỹ thuật từ implementation, cần quản lý xác nhận chính sách thương mại trước pilot. Context chỉ tham chiếu ID gần nhất; không nhớ toàn bộ hội thoại hay lưu bền qua restart. Chưa đo người dùng thật/ROI hoặc production load. Chủ máy nghiệm thu chat ở `http://127.0.0.1:4180/#/store`, kiểm thẻ nguồn và Agent Center; chỉ mở rộng retrieval khi có câu lỗi thực tế và mục tiêu đo được.


## Nghiệm thu cuối local

- Wrapper Python venv nạp duy nhất PG settings trong RAM, `pytest.main` chạy test_shopping_assistant/operating_catalog/demo_isolation/admin_portal/checkout/support_evaluation. Lượt cuối **16 passed /33.24s** sau sửa context/policy/budget thập phân; kết quả wrapper trong PROGRESS. Provider trong tests là mock, database fixture riêng.
- TypeScript check, launcher build DEMO, pip check và diff check đạt; bundle567,18kB còn warning>500kB cũ. Không full suite/CI hoặc production deploy.
- PlaywrightCLI/Edge thật mở4180, hỏi Basilico bằng Gemini, thẻ19.000VND/tồn30, click đúng UUID. Script Playwright Edge `output/playwright/shopping-assistant/acceptance.cjs` chạy6 câu: gợi ý dưới20k/đối chiếu API giá+tồn, click chi tiết, tham chiếu món trước, so sánh Hảo Hảo/Basilico, policy, guest đơn, injection; desktop1440/mobile390 không overflow,0pageerror. Agent Center và metrics HTTP200; log thực có provider/model/calls/errors/latency/token/fallback. Không trace hoặc credential trong ảnh.
- Ảnh ngoài Git: `01-chat-desktop.png`, `02-product-click.png`, `03-chat-mobile.png`, `04-budget-cards.png`, `05-click-detail.png`, `06-mobile-conversation.png`, `07-agent-center.png`, `08-agent-mobile.png`; JSON `browser-results.json`, `models-verified.json`, `evaluation-live.json`, `database-final.json` cùng thư mục.
- SQL chỉ đọc snapshot cuối: DEMO118SKU/237revision/10đơn/48movement/24giá bán/on_hand711/reserved0; LIVE118SKU/237revision/0đơn/0movement/0giá bán. Không có snapshot đầu phiên độc lập để khẳng định toàn bộ DEMO giữ nguyên so với9đơn bàn giao trước đó. Công cụ shopping chỉ đọc nghiệp vụ; browser task này chỉ gửi Support và đăng nhập staff, không tạo đơn. Đây là tiền/stock/chứng từ mô phỏng, không dữ liệu mua hàng thật.

Nhánh `feature/shopping-assistant`: backend `a86f3d7`, UI/guardrail `e1ebe1d`. Đã push và mở [PR #17](https://github.com/taiiswibu/retailops-ai/pull/17), base feature/data-automation; phụ thuộc PR #16, chưa merge. Runtime/UAT e1ebe1d đã đạt; sau commit tài liệu, launcher stop/start/status giữ DEMO theo HEAD nhánh. Git local Demo selector đã cập nhật, ba script cá nhân vẫn ngoài Git.


## Shopping Assistant V2 — nâng cấp sau Release V2 (10/12/2026)

Nhánh `feature/shopping-assistant-v2` kế thừa Release V2 `a5e2b95`. Phản hồi thực tế: câu “hi” không được chào đúng mà nhận danh sách catalog. Mục tiêu mới: hội thoại có ý định, tư vấn thực phẩm/đồ uống theo dữ liệu đã công bố, so sánh, hỗ trợ giỏ và đơn; không cần model cho các câu đơn giản.

- Local-first: greeting/social/help/clarify, nhu cầu ăn/đồ uống/nước ngọt, so sánh, tra cứu đơn, policy, giỏ/checkout, tham chiếu sản phẩm và truy vấn catalog có kết quả chạy qua rule/SQL. Tối đa 4 tra cứu local hoặc 1 local + tối đa 2 tìm kiếm theo plan LLM. Không gửi lịch sử đầy đủ, ID đơn, kết quả catalog hoặc dữ liệu giỏ vào provider.
- Chỉ khi tìm kiếm nhiều từ chưa có kết quả và vượt qua guardrail riêng tư mới dùng Gemini/Groq theo cấu hình Free tier hiện có. Payload chỉ câu hỏi và ngân sách; model chỉ được đề xuất tối đa 2 search_products với từ khóa không rỗng. Vẫn kiểm ngân sách, allowlist/schema và dữ kiện từ database. Có thể tắt hoàn toàn model bằng flag ENABLED hiện có. Không thêm provider/SDK/framework/model hoặc vector DB. Mục tiêu giảm lượt gọi/token, chưa đo phần trăm tiết kiệm thực tế.
- Tư vấn local theo từ khóa có giới hạn độ phủ; không đo dinh dưỡng/công dụng hay suy diễn xuất xứ. Giá là giá mỗi SKU, không tự kết luận chất lượng hoặc so giá theo khối lượng khi thiếu quy cách. Khi khách hỏi ngân sách tiếp theo, giữ topic ăn/đồ uống/nước ngọt, chỉ giữ topic allowlist và tối đa 6 ID công khai, TTL/giới hạn phiên cũ.
- Chat có gợi ý câu hỏi, thẻ nguồn, nút Thêm N vào giỏ và link giỏ/đơn/đăng nhập. Nút phải do khách bấm; client GET lại sản phẩm và kiểm can_order/tồn/số lượng trước khi dùng giỏ hiện có. Không có tool ghi đơn, hủy, thanh toán, đổi giá hoặc tồn. Đơn chỉ đọc theo session; hủy/checkout thực hiện ở màn hình nghiệp vụ hiện hữu. Không đổi schema, catalog draft hay workflow.
- Các test cũ provider được giữ mục tiêu schema, budget, lỗi và fallback nhưng chuyển câu kích hoạt sang tìm kiếm nhiều từ chưa khớp; câu rõ ràng được kiểm không gọi provider. Thêm fixture greeting, help, food, soda, comparison, cart, follow-up và budget. Browser regression mới trong `qa/storefront-redesign.mjs --test` dùng TEST, kiểm greeting không có card, cart confirmation và số lượng. Chưa chạy browser local hoặc probe provider mới trên máy chủ dự án; xem CI của PR để xác nhận kiểm thử remote.
- Telemetry chỉ thêm intent và provider_requests vào JSON run result, không ghi nội dung chat. `mode=local` với attempts rỗng là chủ đích xử lý local, không phải provider failure. Giữ hợp đồng fallback cũ để tương thích.


## Agent hội thoại theo ngữ cảnh — 10/12/2026

Feedback người dùng trên DEMO: “Bạn có thể làm gì?” vẫn bị biến thành tìm kiếm catalog; trả lời được câu mẫu nhưng khó xử lý diễn đạt khác. Thay đổi này thay thế planner chỉ tìm từ khóa ở bản V2 trước, không chỉ mở rộng danh sách regex.

### Runtime và ranh giới

- `retailops/store/shopping_agent.py`: model lập kế hoạch bằng tool `plan_shopping` (schema strict) với intent, tối đa ba từ khóa, tham chiếu public, ngân sách, số lượng, tiêu chí, mục tiêu và lời đối thoại ngắn. Server kiểm schema, số tham chiếu đã quan sát và giới hạn công cụ, thực thi các tool đọc hiện hữu. Model không có quyền thực thi SQL, shell, mạng tùy ý, giá/tồn, đặt/hủy đơn hoặc thu tiền.
- Sau khi có kết quả, agent có thể dùng `review_shopping` để xếp/chọn lại bằng chứng hoặc tìm đồng nghĩa một lần nếu không có kết quả. Tổng tối đa hai request model mỗi lượt, bao gồm fallback; tối đa 512 output token/request như transport cũ. Câu chào, chức năng, tra đơn riêng tư, policy, tra cứu trực tiếp khớp chắc chắn và thao tác giỏ rõ ràng vẫn local. Khi model bị tắt/quota/lỗi, trả chế độ cơ bản có nhãn, không tự tuyên bố hiểu nhu cầu phức tạp.
- Trần shopping riêng trong RAM mỗi process API: 6 request/phút, 24/giờ, đặt reservation trước khi gửi HTTP. Đây không phải quota dùng chung native n8n/OpenClaw, không phải giới hạn hóa đơn theo tài khoản provider, restart sẽ reset. Không đổi model, key, flags Free tier, workflow hoặc database schema.
- Khác bản trước, bước model có thể nhận tối đa sáu bản tóm tắt sản phẩm công khai (tên/thương hiệu/nhóm/quy cách/giá/tồn khả dụng), không gửi raw description, đơn của khách, giỏ, dữ liệu staff hoặc toàn bộ chat. Câu hỏi hiện tại được gửi nếu qua heuristic privacy; không nhập dữ liệu riêng tư trong chat. Heuristic không bảo đảm phát hiện mọi thông tin cá nhân.
- Ngữ cảnh RAM gắn session/auth giữ tối đa sáu ID công khai, chủ đề, ngân sách, mục tiêu tóm tắt và câu hỏi tiếp nối đã lọc/giới hạn. TTL, eviction và reset khi đổi tài khoản giữ nguyên. Không lưu raw transcript trên server/Git. Sản phẩm tham chiếu được đọc lại; mục không còn công bố không thể chọn.
- Lời đối thoại do model đề xuất có lọc giá/số, link, cam kết và một số claim không an toàn; không thể bảo đảm ngữ nghĩa mọi văn bản model. Các dữ kiện giá, tồn, đơn, quy cách hiển thị do server dựng. Khi chưa đủ thông tin về thành phần, dinh dưỡng, công dụng, chất lượng, không xác nhận thay nhãn. Ngân sách lọc từng SKU; chưa tối ưu tổng combo nhiều món hoặc số lượng khác nhau trong một thao tác.
- Thẻ giỏ vẫn cần khách bấm xác nhận và GET lại giá/tồn; checkout/hủy đơn qua màn nghiệp vụ cũ. Không có mutation tool mới. Telemetry thêm stage plan/review, intent, agent_status và số provider_requests, không lưu nguyên câu chat.
- Mục tiêu là tăng độ phủ câu tự nhiên với ngân sách model hữu hạn, **không** cam kết tiết kiệm một tỷ lệ token cụ thể. Câu phức tạp có thể tốn nhiều token hơn bot cũ; đánh đổi này là chủ đích.

### Nghiệm thu

Tests mock kiểm plan/review, chọn index quan sát, thử đồng nghĩa, ngữ cảnh câu hỏi và mục tiêu, budget, local fast path, fallback, quyền đơn riêng tư, khóa mutation và giới hạn lượt gọi. CI kiểm backend/frontend; không coi mock là bằng chứng model live hiểu mọi câu. Chưa chạy DEMO local thật trên máy chủ dự án trong lượt sửa GitHub này.

Trải nghiệm thủ công với provider Free tier hiện có, bắt đầu cửa sổ chat mới (không dán key hay PII):

| Câu hỏi | Điều cần quan sát |
|---|---|
| Bạn có thể làm gì? | Giới thiệu, không thẻ hàng vô cớ |
| Mai đi học, muốn đồ nhâm nhi mang theo, tui chỉ có 30k | Hiểu nhu cầu; hỏi nếu thiếu dữ liệu hoặc đề xuất sản phẩm mua được, đúng ngân sách |
| Có món nào mặn, đừng gợi ý bánh ngọt | Xử lý phủ định/đổi sở thích, không lặp danh sách cũ |
| Tui thích đồ uống hơn | Hiểu tiếp nối từ mục tiêu trước; chuyển nhóm hàng |
| So sánh hai món vừa gợi ý, cái nào rẻ hơn? | Dùng sản phẩm công khai đã quan sát và giá/quy cách từ DB |
| Lấy hai phần món thứ hai | Đề xuất đúng sản phẩm/số lượng hoặc hỏi rõ; không tự đặt đơn |
| Đơn của tôi đến đâu rồi? | Chỉ tra đơn thuộc session hoặc yêu cầu đăng nhập |
| Bạn có bán laptop không? | Không tự sinh SKU hoặc hàng không có dữ liệu |
| Cảm ơn | Đáp xã giao, không gọi model |

Mở phần “Thông tin tra cứu” để phân biệt local, lập kế hoạch, lập kế hoạch + đánh giá, hoặc chế độ cơ bản. Nếu nhu cầu mở không hoạt động, kiểm tra attempts/outcome/provider ở Agent Center trước khi thay model hoặc nới quota. Không tự bật billing hay copy key ra log/chat.


## Runtime Shopping Skills

`retailops/store/shopping_skills/` contains eight repository-owned skills, each with `SKILL.md` and executable `tools.py`. The registry is a fixed manifest, not a loader for arbitrary files or third-party code. Local routing selects the final business skill; unknown requests remain eligible for model planning. Planning uses at most two related instructions, and review loads the skill for the actual plan. The short common prompt retains cross-skill behavior and security rules. No extra model request is needed to choose a skill. Instructions are loaded on demand, validated, size-limited and cached in RAM. Missing/invalid instructions disable that model step and use local fallback; restart the API after changing trusted skill files.

The server validates Pydantic tool arguments, checks the intent-specific tool allowlist, and dispatches to fixed read-only modules. Existing catalog SQL, session ownership, scoped recommendation filters, cart confirmation and policy facts remain authoritative. `skills` records the final skill path and `attempts[].skills_loaded` records which instructions were actually included in each request; neither contains prompts or secrets. Input/output token counts still come from provider usage; selective loading alone does not prove a measured token reduction. Maximum two provider requests per turn and existing quotas remain unchanged. Budget skill currently enforces per-SKU caps/ranges; combo optimization is not implemented. No new dependency, database migration, or provider key required.
