# Day 4 · Cửa hàng và hỗ trợ sandbox

## Quyết định nghiệp vụ

Ba persona bên dưới là giả định cho demo. Chưa có doanh nghiệp hoặc khách hàng tham gia xác nhận.

| Persona và người phụ trách | Vấn đề và quyết định | Nguồn dữ liệu và khoảng trống | Baseline và tiêu chí demo |
|---|---|---|---|
| Khách mua | Mỗi lần mua, tìm mặt hàng trong ngân sách và kiểm tra tổng đơn ngay khi đặt. | SKU, mô tả và giá GBP từ snapshot UCI. Chưa có giá hiện hành, tồn kho, thuế, giao nhận hoặc thanh toán thật. | Tìm SQL và giỏ local. Tổng đúng đến penny, đúng một đơn khi gửi lại cùng giỏ và có đường xem đơn sau checkout. |
| Nhân viên quản lý đơn | Khi có đơn hoặc đổi trạng thái, chọn bước xử lý hợp lệ và biết webhook đã chạy chưa. | Đơn, dòng hàng và lịch sử do sandbox ghi. Không có trạng thái vận chuyển ngoài hệ thống. | State machine và audit trong PostgreSQL. Từ chối bước sai và phiên bản cũ. Thử n8n offline rồi phục hồi với cùng event ID. |
| Nhân viên hỗ trợ | Khi nhận câu hỏi, tra tài liệu đã phát hành hoặc đơn thuộc khách. Nếu chưa đủ dữ liệu thì tạo ticket sau xác nhận của khách. | Chính sách demo có phiên bản, catalog và đơn đã xác thực. Chưa có SLA, tồn kho hoặc sự kiện vận chuyển thực. | Tra từ khóa và template. Kiểm tra câu trả lời theo đáp án, nguồn dẫn và từ chối đúng. Quyền kiểm tra trong FastAPI. |
| Quản lý vận hành | Khi xem tình hình demo, biết số đơn, giá trị hoàn thành và nhóm yêu cầu cần xử lý. | Đếm bản ghi sandbox tại một thời điểm SQL. Chưa có thanh toán, giá vốn hoặc ROI. | Tổng hợp SQL và xem drill-down. Giá trị và số đếm khớp bản ghi, hiển thị trống khi thiếu dữ liệu. |

## Kiến trúc

```mermaid
flowchart LR
  UCI["Snapshot lịch sử UCI"] -->|"SKU, mô tả, giá tham chiếu"| PG["PostgreSQL · sandbox"]
  Store["React · Storefront"] --> API["FastAPI · Commerce"]
  Staff["React · Quản trị"] --> API
  API -->|"Phiên, quyền sở hữu, SQL GBP"| PG
  PG -->|"Đơn + sự kiện + outbox cùng commit"| Worker["FastAPI · Outbox worker"]
  Worker -->|"UUID và Header Auth"| Master["n8n · Master Automation"]
  Master -->|"Đọc đơn và ghi nhận một lần"| API
  Store -->|"Hỏi và xác nhận ticket"| Support["Support Agent · local"]
  Support -->|"FTS, catalog và đơn đúng quyền"| PG
```

FastAPI và PostgreSQL hiện có phục vụ cả hai khu vực. Migration `005_commerce.sql` tạo schema `sandbox` và khởi tạo catalog nếu chưa có sản phẩm. Nó có thể chạy lại. Trong chế độ Compose, FastAPI khởi động sau cả migration Day 3 và Day 4. Bản ghi sandbox và lịch sử phê duyệt vẫn nằm trên cùng PostgreSQL volume với các schema riêng. Khi chuyển về bản ứng dụng trước, dừng bản Day 4 rồi chạy bản cũ trên cùng volume để giữ đơn. Khi cần phục hồi webhook, publish lại phiên bản Master mong muốn qua lịch sử n8n.

**Catalog.** Dùng `historical.active_transaction_lines`. Whitelist năm chữ số và tối đa hai chữ cái, loại mã điều chỉnh dạng phí như `POST`, `AMAZONFEE`, `BANK CHARGES` và dòng không phải sale. Chọn dòng bán dương gần nhất có mô tả và giá từ £0,01, dùng sheet và số dòng để phá hòa. Làm tròn giá về hai chữ số, lưu SHA + sheet + số dòng + ngày quan sát. Đây là catalog tại lần nhập đầu, giá tham chiếu có nguồn và hình minh họa. Lần khởi động lại giữ catalog đang dùng. Dòng hàng lúc checkout giữ lại tên, giá và số lượng tại thời điểm đặt.

**Đơn và sự kiện.** FastAPI khóa hàng khách khi checkout, đọc lại giá và tính bằng Decimal. Khóa chống trùng theo khách + UUID checkout. Cùng khóa và cùng giỏ trả lại đơn đã tạo. Cùng khóa nhưng giỏ khác trả 409. API quản trị yêu cầu trạng thái dự kiến, đối chiếu dưới khóa hàng đơn. Luồng đi từ `pending` qua `confirmed`, `processing` đến `completed`. Có thể hủy từ `pending` và `confirmed`. Mỗi lần tạo hoặc đổi trạng thái ghi sự kiện và outbox trước khi commit.

**Master.** Worker kiểm tra hàng đợi mỗi 5 giây. Claim tối đa tám sự kiện với `SKIP LOCKED`, đặt lại thời điểm thử với khoảng chờ tăng dần và tối đa sáu lượt. Node Header Auth nhận UUID, Code kiểm tra định dạng, node HTTP gọi FastAPI với service account. Backend đọc loại sự kiện và trạng thái hiện tại, khóa sự kiện và ghi `processed_at` một lần. HTTP 200 từ webhook xác nhận đã nhận tín hiệu, còn `processed_at` là bằng chứng xử lý xong. Xem lỗi và số lượt trong chi tiết đơn. Khi hết lượt thử, nhân viên có thể xếp lại đúng event ID. WF10 vẫn nhận lỗi workflow. Nhánh đơn không gửi Telegram hay dữ liệu cá nhân.

**Quyền.** Khách có cookie HTTP-only, SameSite Strict, TTL tám giờ, token ngẫu nhiên lưu dưới dạng SHA-256 và thu hồi khi đăng xuất. Mật khẩu dùng PBKDF2-SHA256 600.000 vòng và salt riêng. API kiểm tra customer ID ở truy vấn đơn và ticket. Admin/Manager dùng mã truy cập Day 3 trong bộ nhớ phiên UI. Service token chỉ dùng phía máy chủ, không dùng để vào màn hình nhân viên. Compose yêu cầu staff/service cho API phân tích lịch sử. Dùng cookie Secure khi có HTTPS.

**Support Agent.** FastAPI chọn từ catalog, FAQ hoặc tra đơn theo một trong các tác vụ đọc cho phép. PostgreSQL FTS tìm tài liệu/chunk phiên bản mới nhất. Câu trả lời có đường dẫn tới nguồn và giới hạn theo dữ liệu demo. Người dùng có thể tự xác nhận tạo yêu cầu cho nhân viên. Admin phát hành chính sách công khai theo mã tài liệu, có kiểm tra các mẫu email và thông tin xác thực thông dụng trước khi index. Khách không được cấp công cụ ghi đơn, hoàn tiền, sửa giá hoặc chạy câu lệnh. Local template phục vụ mọi lượt trong MVP. Ngữ nghĩa tiếng Việt, reranking và tổng hợp LLM có thể đánh giá lại khi có lỗi thực tế hoặc quota đã xác nhận.

## Chỉ số sandbox

Phạm vi là toàn bộ bản ghi sandbox tại `as_of` do PostgreSQL trả về. Giao diện hiển thị ngày giờ theo múi giờ trình duyệt. Số đơn là số UUID đơn đã commit. Giá trị đặt là tổng GBP của các đơn đã commit, kể cả đơn hủy. Giá trị hoàn thành chỉ lấy trạng thái hiện tại `completed`. Trung bình dùng mẫu số là tổng số đơn đã đặt, trống khi mẫu số bằng 0. Xếp hạng sản phẩm dùng số lượng đã đặt trừ các đơn hủy. Số yêu cầu hỗ trợ đếm ticket đã lưu. Thời gian xử lý là trung bình số giây từ tạo đến giải quyết trên ticket đã giải quyết, trống nếu chưa có. Giá trị đặt chỉ dùng cho bài thử vận hành. Forecast và RFM tiếp tục phục vụ câu hỏi lịch sử Day 2, chưa có đủ dữ liệu sandbox để huấn luyện lại.

## Chạy và kiểm tra

Từ thư mục chính đã cấu hình, chạy `.\start.ps1` để mở Storefront. `.\status.ps1` xem tình trạng các dịch vụ và chế độ Telegram đang chạy. `.\stop.ps1` dừng stack và giữ hai volume. `.\start.ps1 -NoBrowser -MockTelegram` dùng cho hồi quy. Script cá nhân tìm worktree của nhánh `feature/day4-commerce` và nằm ngoài Git. Nút **Nhân viên** dẫn đến màn hình nhập mã Admin hoặc Manager hiện có. Tab **Dashboard lịch sử** mở báo cáo Day 1–3. Cổng đều bind loopback.

Với máy đã có n8n Day 3 nhưng chưa áp dụng Day 4, lưu bản hiện hành trước, thêm nhánh Order vào cùng Master, giữ ID `RetailOpsDay3Master` và WF10. Export trong repo dùng credential tham chiếu `RetailOps service`. Sau khi publish, thử webhook không có Authorization phải trả 403 rồi tạo đơn sandbox. Trên workspace đã kiểm thử, nhánh mới đã được publish tại chỗ và bản Master trước vẫn export được. Xem [tài liệu Day 3](DAY3_AUTOMATION.md), [hợp đồng API](API.md), [kiểm thử](DAY4_TEST_RESULTS.md) và [đánh giá hỗ trợ](DAY4_SUPPORT_EVALUATION.md).

## Giải thích khi phỏng vấn

- Transactional outbox tránh khoảng hở giữa commit đơn và gọi HTTP. Giao nhận có thể lặp, nhưng khóa hàng và ghi audit ở đích làm hiệu ứng xử lý xảy ra một lần.
- Idempotency key cùng dấu vân tay giỏ bảo vệ retry khi mất phản hồi. State machine cùng trạng thái dự kiến bảo vệ cập nhật đồng thời của hai nhân viên.
- UUID làm khó đoán mã, còn điều kiện customer ID trong SQL mới bảo đảm quyền sở hữu. Dữ liệu UCI chỉ cấp catalog có provenance.
- Retrieval hit đo nguồn có xuất hiện trong top-k. Rubric trả lời còn kiểm tra đúng câu, dẫn nguồn và từ chối theo quyền. Benchmark máy không đại diện cho giờ công.
