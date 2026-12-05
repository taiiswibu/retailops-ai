# Day 3 · Báo cáo có duyệt

## Quyết định nghiệp vụ

| Người dùng giả định | Việc thủ công và quyết định | Đầu vào, tiêu chí và giới hạn |
|---|---|---|
| Sales và quản lý | Tổng hợp KPI, viết báo cáo và quyết định mã hoặc biến động cần điều tra. | Snapshot lịch sử, kỳ, KPI, so sánh, RFM, mã/market và forecast phù hợp. SQL và Python tạo bằng chứng. LLM chỉ ưu tiên các phát hiện được phép. Chấm độ đúng kỳ, độ đúng số liệu và thời gian đến lúc quản lý duyệt. |
| Quản lý duyệt | Kiểm tra, sửa rồi cho phép cùng phiên bản gửi tới chat thử nghiệm. | Bằng chứng và nội dung bất biến theo phiên bản. Sửa bắt buộc duyệt lại. Mỗi phiên bản có tối đa một lần gọi Telegram. Kết quả không xác định chuyển cho người vận hành xác minh. |
| Admin | Kiểm tra ETL, backlog và workflow để biết lỗi nào cần xử lý trước. | Đối soát manifest và chạy thật, các nguồn chưa có telemetry được ghi rõ. Đo số vấn đề có bằng chứng và chỉ dẫn xử lý. |
| AI Engineer | Xem bước nào lỗi và có nên đổi prompt hoặc model. | Attempt, latency, usage và lỗi schema quan sát được. Chi phí là chưa xác định nếu thiếu đơn giá và usage. |

Đối chiếu ba lượt thủ công và hỗ trợ trên cùng snapshot, cùng kỳ và cùng yêu cầu báo cáo. Lấy thời gian đến khi duyệt, số thao tác, số lỗi số liệu, số lần sửa và mức hữu ích. Phép đo chạy máy và thử nghiệm với mock được ghi riêng.

## Chạy local

Làm từ thư mục chứa repo và dữ liệu Day 1. Giữ project Compose đang dùng để dùng đúng volume PostgreSQL. Nếu tách worktree, chạy với cùng tập tin compose.yaml gốc và chỉ định file compose.automation.yaml bằng đường dẫn từ worktree. Có thể đặt RETAILOPS_AUTOMATION_SOURCE, RETAILOPS_WORKFLOWS_HOST và RETAILOPS_PROCESSED_HOST bằng các đường dẫn tuyệt đối tương ứng. Tránh dùng down -v khi giữ dữ liệu.

1. Giữ POSTGRES_PASSWORD hiện có. Thêm vào .env local các biến từ .env.example. Sinh riêng ba mã truy cập và khóa n8n rồi giữ khóa n8n cố định giữa các lần khởi động. Lệnh sinh một giá trị ngẫu nhiên trong PowerShell là [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)). Dùng các giá trị khác nhau cho từng vai trò.
2. Chạy các lệnh sau tại checkout chính có dữ liệu lịch sử.

```powershell
docker compose -f compose.yaml -f compose.automation.yaml up -d --build --wait
Set-Location frontend
npm ci
npm run dev
```

3. Mở http://127.0.0.1:5173/#/automation và nhập mã Manager. Lượt chạy thủ công tạo bản nháp. Xem KPI và bằng chứng, ghi chú hoặc giữ nguyên, trình duyệt, duyệt phiên bản và đưa vào hàng đợi. Bản chỉnh sửa tạo phiên bản mới và phải duyệt lại. Ghi chú quản lý là phần riêng do người duyệt chịu trách nhiệm.
4. Mở http://127.0.0.1:5678/ để tạo tài khoản chủ n8n local. Import sáu JSON từ workflows/ qua giao diện hoặc dùng lệnh CLI dưới đây để giữ workflow ID. Trong n8n, tạo credential Header Auth tên RetailOps service, header Authorization, value là Bearer kèm mã service. Chọn credential đó trong node Gọi RetailOps của từng workflow. Các workflow dùng URL nội bộ http://automation-api:8000. Nếu import qua giao diện tạo ID khác, chọn WF10 trong Settings của WF04–WF08.
5. Import và publish [Master Workflow](#retailops-ai--master-automation). Sau khi duyệt, bấm nút gửi trên web để kích hoạt webhook. Gửi thành công ở chế độ mock có ID bắt đầu bằng mock-. Chỉ dùng WF04–WF08 thủ công nếu cần quay về luồng cũ. WF10 ghi nhận lỗi n8n.

```powershell
docker compose -f compose.yaml -f compose.automation.yaml exec -T n8n n8n import:workflow --separate --input=/workflows
docker compose -f compose.yaml -f compose.automation.yaml exec -T -e N8N_RUNNERS_BROKER_PORT=5689 n8n n8n execute --id=RetailOpsDay3WF05
```

Các workflow WF04–WF08 cũ giữ trạng thái inactive. Master được publish để nhận webhook. Ba node lịch bị tắt, giờ đề xuất 08:00, 08:15, 17:00 theo Asia/Ho_Chi_Minh. Sau khi được đồng ý, bỏ tắt Schedule Trigger và publish đúng workflow trong n8n. Giữ một lịch thực thi cho từng agent. Manual Trigger dedupe theo execution ID và lịch theo ngày chạy. Ngày chạy lịch dùng cho định danh lịch. Phạm vi báo cáo Sales vẫn là dữ liệu lịch sử theo snapshot và kỳ ghi trong báo cáo.

## Duyệt, gửi và khôi phục

FastAPI dùng role token tách biệt cho Admin, Manager và service. API khóa hàng báo cáo để kiểm tra version và trạng thái. Duyệt ràng buộc nội dung Telegram đã render, chế độ gửi, bot và chat. Outbox có một mục cho mỗi phiên bản được duyệt. Worker ghi trạng thái sending trước khi gọi Telegram. Chỉnh sửa sau khi duyệt làm báo cáo trở lại bản nháp phiên bản mới.

Khi Telegram trả lời từ chối rõ ràng, lưu failed. Khi mất kết nối, quá timeout hoặc phản hồi không xác định, lưu unknown. Lượt sending quá hai phút được đánh dấu unknown ở lần đọc danh sách hoặc chạy WF08 tiếp theo. Người vận hành kiểm tra lịch sử chat và trạng thái audit để xác minh. Hệ thống không tự gửi lại. Không đổi chế độ, bot hoặc chat giữa duyệt và gửi. Nếu đổi cấu hình, tạo và duyệt phiên bản mới.

Để cấu hình gửi thật, dùng bot riêng và nhấn Start tại chat thử. Nạp TELEGRAM_BOT_TOKEN vào biến môi trường của lệnh local rồi chạy python -m retailops.automation.telegram_chat để lấy ID từ tin nhắn /start. Lưu ID vào TELEGRAM_CHAT_ID và đặt RETAILOPS_DELIVERY=telegram. Khởi động lại automation-api với Compose, tạo một báo cáo thử, duyệt và bấm nút gửi một lần để kích hoạt Master. Script chỉ gọi getUpdates nên cần bot không dùng webhook cho thao tác này. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates).

## Provider và dữ liệu gửi ra ngoài

Chỉ Sales có tùy chọn LLM. Gemini là lựa chọn đầu khi có khóa và model. Groq là lượt dự phòng khi cấu hình sẵn và Gemini không cho kết quả dùng được. Mỗi provider tối đa một lượt, tổng tối đa hai lượt mỗi báo cáo, timeout HTTP 8 giây và giới hạn output 256 token. Người chạy cần xác minh model và dự án thuộc hạn mức miễn phí trước khi thêm model. API xác thực schema JSON, loại ID lạ, ID lặp và trường văn bản tự do. Quota, lỗi mạng hoặc phản hồi sai vẫn cho phép tạo template local. Giá trị trả về từ provider chỉ quyết định thứ tự mở mục có sẵn.

Payload chỉ chứa ID chuẩn hóa và mức ưu tiên, không có bản ghi khách. SQL/Python tính và ghép số liệu. Log attempt lưu provider, model, mã lỗi đã giảm chi tiết, thời gian và token nếu provider trả. Chi phí để trống khi thiếu nguồn xác minh. [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) · [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Groq structured output](https://console.groq.com/docs/structured-outputs).

## Đo Business Value

Dùng snapshot hiện hành và kỳ 01–30/11/2011. Chạy ít nhất ba cặp thử. Cùng một yêu cầu cho mỗi cặp, gồm năm KPI, so với kỳ liền trước và một đề xuất có bằng chứng, chủ sở hữu và giới hạn. Quy trình thủ công là mở dashboard Day 2, lấy số liệu, soạn và trình người duyệt. Quy trình hỗ trợ là tạo bản nháp rồi duyệt trên Automation. Đổi thứ tự hai cách giữa các lượt và ghi lại lần gián đoạn. Bấm giờ riêng lúc bắt đầu chuẩn bị và lúc bắt đầu duyệt. Đếm thao tác, lần sửa và lỗi số liệu theo cùng quy ước. Chấm đề xuất 0–2 với 0 là thiếu bằng chứng hoặc thiếu hành động, 1 là có cả hai nhưng thiếu vai trò hoặc giới hạn, 2 là đủ và có thể thực hiện.

| Lượt | Cách làm | Giây chuẩn bị | Giây duyệt | Thao tác | KPI sai | Lần sửa | Đề xuất 0–2 | Chi phí API đã xác minh |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1–3 | Thủ công | | | | | | | |
| 1–3 | Có hỗ trợ | | | | | | | |

Đã đo riêng ba lượt API tạo template local ở kỳ này, lần lượt 1.772, 1.523 và 1.481 ms. Cả ba khớp năm KPI với API Day 2. Đây là độ trễ máy khi tạo báo cáo. Thời gian thao tác thủ công, thời gian duyệt của người dùng, chất lượng đề xuất và lợi ích kinh doanh còn chờ đo bằng biểu mẫu.

## Giải thích khi phỏng vấn

Quản lý Sales cần biết kiểm tra biến động nào trước. SQL giữ nguồn KPI thống nhất, rule-based tạo hành động có bằng chứng, LLM tùy chọn chỉ sắp thứ tự. Phê duyệt gắn với phiên bản và nơi nhận. Outbox bảo vệ khỏi gửi đồng thời, trạng thái unknown buộc xác minh khi mất phản hồi từ Telegram. Độ trễ local và đối soát KPI cho thấy luồng chạy được trên dữ liệu lịch sử; giá trị với người dùng cần đo bằng thử nghiệm cặp.

## Kết quả kiểm thử Day 3

- PostgreSQL 16, FastAPI và n8n 2.50.7 healthy trên Docker Desktop. n8n import sáu workflow từ JSON. Chạy tay WF04, WF05, WF06, WF07 và WF08 thành công. WF10 kiểm tra được đường ghi log bằng trigger tay. Lịch và đường kích hoạt lỗi theo lịch chưa chạy.
- pytest bật RETAILOPS_TEST_POSTGRES=1 kiểm tra đối soát fixture, dữ liệu thiếu, quyền service, stale version, sửa sau duyệt, người nhận thay đổi, hai yêu cầu gửi đồng thời, một lần gửi mock và kết quả unknown. Mock provider kiểm tra schema, ID lạ, timeout, fallback và template.
- python -m retailops.load --check đối soát 1.067.001 dòng hợp lệ và 370 dòng bị loại. python -m retailops.verify_analytics khớp 5 KPI ở hai lát cắt độc lập, cùng RFM và mã đứng đầu theo giá trị hủy. npm run check, npm run build và python -m pip check hoàn tất.
- Playwright Edge kiểm tra tạo báo cáo, ghi chú thành phiên bản 2, duyệt, xếp hàng, chạy WF08 và làm mới để thấy message ID mock. Khung 390 px không tràn ngang. [Ảnh luồng duyệt](day3-approval.png).
- Catalog Gemini và Groq trả dữ liệu cho các khóa cấu hình. Model Gemini 2.5 Flash và Groq GPT-OSS 20B xuất hiện trong catalog, còn trạng thái billing/quota miễn phí của các dự án chưa xác minh. Lượt sinh nội dung live và chi phí live còn mở. Telegram có bot token và cần một chat ID riêng được người dùng cấu hình để kiểm thử gửi thật.

## RetailOps AI — Master Automation

Canvas chính chứa luồng tạo báo cáo và luồng gửi sau khi duyệt. Mở workflow **RetailOps AI — Master Automation** trong n8n để xem hai điểm vào và tám vùng ghi chú. Sales Manager dùng ba bản nháp để quyết định điều tra, giao việc và duyệt nội dung. Đầu vào là snapshot UCI lịch sử đã qua đối soát, KPI và bằng chứng Day 2, cùng metric vận hành local. Baseline là template SQL/Python. Tiêu chí kỹ thuật là số GBP và kỳ khớp nguồn, có phần giải thích khi thiếu dữ liệu, và mỗi phiên bản đã duyệt có tối đa một lần gọi Telegram.

1. **Generate drafts** đọc snapshot và đối soát SHA với manifest. Nếu nguồn lệch hoặc thiếu manifest, ghi audit `bad_quality` và dừng trước khi lưu.
2. Sales chuẩn bị KPI và ID bằng chứng. Admin và AI Ops gọi các phép tính và quy tắc local. Node Merge nhận đủ ba nhánh. Code node đối soát SHA, kỳ, chênh GBP theo số thập phân và ID trước khi gọi API lưu. Backend tính lại tài liệu Sales và kiểm tra fingerprint của bằng chứng, rồi mới lưu ba bản nháp để quản lý xem. Dữ liệu ở kỳ rỗng vẫn được ghi rõ trong template.
3. Nếu bật bằng cấu hình, Sales chạy Gemini Chat Model với AI Agent và Structured Output Parser. Nếu có lỗi hoặc output thiếu bằng chứng, workflow chuyển Groq khi được bật, sau đó về template. Mỗi Agent có tối đa hai vòng model và tối đa 256 token đầu ra mỗi vòng. Bộ tool chỉ đọc tổng hợp KPI, sản phẩm, khách, Decision Center và Forecast từ kỳ mặc định của snapshot, với URL cố định. Mỗi tool được đọc tối đa một lần cho mỗi provider trong một execution. Phải có lượt đọc Decision Center mới chấp nhận ID được ưu tiên. FastAPI không gọi provider cũ khi Master lưu bản nháp.
4. Người dùng duyệt trong Approval Center. Khi bấm **Gửi báo cáo đã duyệt** hoặc **Gửi thử (mock)**, FastAPI tạo outbox rồi gọi webhook có Header Auth với UUID và version. Hai lần chạy n8n được tách theo trigger trên cùng canvas, nên giới hạn 95 giây không tính thời gian quản lý xem bản nháp. Webhook dùng một execution giao hàng riêng. FastAPI khóa đúng phiên bản, kiểm tra nội dung đã duyệt và đích gửi trước khi gọi bot. WF10 nhận lỗi n8n.
5. Nếu webhook tạm thời chưa nhận, báo cáo vẫn ở hàng đợi. Nút **Chuyển lại tới n8n** phát lại tín hiệu của phiên bản đang chờ. Khi trạng thái đã là `unknown`, người vận hành kiểm tra chat và audit.

### Import và vận hành

- Khởi động Compose và React theo cách hiện tại. Trong n8n, import riêng `workflows/MASTER.json`. Dùng credential Header Auth `RetailOps service` và hai credential tùy chọn `RetailOps Gemini`, `RetailOps Groq` đã tạo local. File export chỉ chứa ID và tên để ánh xạ credential.
- Publish Master để bật webhook giao hàng. Bấm **Generate drafts** để chạy thủ công. Các workflow WF04–WF08 cũ là bản lưu và giữ inactive sau khi kiểm tra Master. Giữ WF10 cho Error Trigger. Các phiên bản, lịch sử workflow và dữ liệu PostgreSQL được giữ tại chỗ.
- Compose đặt `RETAILOPS_N8N_LLM=off` mặc định. Khi đã xác nhận model, gói và quota miễn phí của tài khoản, đặt `gemini`, `groq` hoặc `gemini,groq` rồi chạy lại API. Master luôn ưu tiên Gemini nếu cả hai được bật. Khi không có điều kiện gọi model, vẫn tạo đủ bản nháp local. Cơ chế HTTP/cửa hàng API hiện tại tiếp tục phục vụ các lượt chạy agent riêng lẻ trên web.
- `RETAILOPS_DELIVERY=mock` trả ID `mock-…`. Chọn `telegram` để gửi thật tới chat được cấu hình. Nếu thay đổi chế độ hoặc đích sau khi duyệt, dùng một phiên bản duyệt mới.

### Bằng chứng vận hành

Trên n8n 2.50.7, Master tạo đủ ba bản nháp bằng dữ liệu UCI thật. Một lượt kiểm thử n8n cô lập dùng phản hồi Gemini giả lập để chạy AI Agent, gọi công cụ Decision Center trên FastAPI thật, đi qua Structured Output Parser và đến Verify period, GBP and evidence. Kiểm thử này không dùng quota Gemini/Groq. Lượt gửi mock qua giao diện nhận message ID mô phỏng. Khi phát lại webhook của cùng phiên bản, audit vẫn chỉ có một lần gửi. Sau khi được xác nhận gửi thật, một báo cáo Sales thử đã duyệt được bot Telegram chấp nhận ở chat riêng đã cấu hình. Không lưu địa chỉ chat hoặc nội dung tin nhắn trong Git.
