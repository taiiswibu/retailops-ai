# Kiến trúc và thiết kế giao dịch

## Kiến trúc V4 (LIVE ONLY)

```mermaid
flowchart TD
  Src["Catalog sources / UCI historical"] --> ETL["Python / SQL ingestion"]
  ETL --> PG[("PostgreSQL · catalog, retail, historical")]
  Shop["React Storefront"] --> API["FastAPI modular monolith"]
  Admin["React Admin Portal"] --> API
  API --> PG
  API --> RAG["Hybrid RAG · lexical + E5 ONNX + RRF"]
  RAG --> PG
  RAG -. "bounded provider" .-> LLM["Groq / Gemini"]
  Admin --> Plan["Admin Copilot · task proposal"]
  Plan -. "one bounded request" .-> LLM
  Plan --> Confirm["Staff confirmation"]
  Confirm --> Jobs[("agent_runs")]
  Jobs --> Worker["Existing Windows worker"]
  Worker --> OC["OpenClaw · seven allowlisted tools"]
  OC --> API
  OC --> Master["n8n Master"]
  Master --> API
  Master --> QA["Fixed Playwright / Edge QA"]
  QA --> Worker
  Clock["Four schedule triggers · pending verification"] --> Master
  API --> Draft["Evidence / report draft"]
  Draft --> Approve["Approval Center · version + destination"]
  Approve --> Outbox["Delivery outbox"]
  Outbox --> Master
  Master --> TG["Private Telegram · approved report only"]
```

Một PostgreSQL, một API, một frontend, một n8n và một native OpenClaw; không có vector DB/service hoặc bản DEMO đang chạy. Các giới hạn và evidence hiện tại ở [Release V4](RELEASE_V4.md). Sơ đồ bên dưới là thiết kế nghiệp vụ nền; nhánh thanh toán sandbox không phải vận hành thật.

## Quyết định kiến trúc

Giữ modular monolith vì cửa hàng đầu tiên có một phạm vi dữ liệu và hạn chế RAM. FastAPI sở hữu hợp đồng và transaction. PostgreSQL là nguồn chuẩn của tồn, đơn và tiền. n8n điều phối bất đồng bộ, LLM chỉ đề xuất có nguồn. Giữ Redis, vector service, microservice và Kubernetes ngoài MVP. Tách service khi phép đo cho thấy contention hoặc nhu cầu scale/ràng buộc an toàn khác nhau.

```mermaid
flowchart LR
  Web["React Storefront / Admin"] --> API["FastAPI modular monolith"]
  API --> IAM["Identity and permissions"]
  API --> Cat["Catalog and Data Intelligence"]
  API --> Core["Inventory, Orders and Payments"]
  API --> Sup["Support, reports and QA"]
  Cat --> PG[("PostgreSQL")]
  Core --> PG
  Sup --> PG
  Core -. "sandbox adapter" .-> Pay["Hosted VNPAY sandbox"]
  Pay -. "verified IPN" .-> API
  PG --> Out["Outbox and workers"]
  Out --> Master["n8n Master"]
  Master -->|"bounded commands"| API
  Master -->|"version approved"| TG["Telegram"]
  API -. "bounded read tool contract" .-> AI["Local retrieval, optional Gemini or Groq"]
  PG --> Hist["Historical reporting · GBP"]
```

Frontend qua Vite proxy local, FastAPI 8000, PostgreSQL 55432 và n8n 5678 đều loopback trên máy. Đường callback sandbox tương lai chỉ expose endpoint IPN đã duyệt, frontend return có thể đọc API, console n8n/admin vẫn private. Worker log correlation ID và chỉ log định danh kỹ thuật, trạng thái, mã lỗi. Lịch n8n dùng Asia/Ho_Chi_Minh, chống chồng run bằng idempotency key.

## Kiểm tra và quyết định chuyển đổi

| Phần | Nền đã kiểm tra | Xử lý |
|---|---|---|
| Historical và phân tích | Python ETL, SQL historical, React KPI/Forecast/RFM | Giữ read-only và nhãn nguồn, không dùng làm catalog hoặc doanh thu vận hành. |
| Catalog | open_catalog, FastAPI Collector, Admin preview/approval, Product/Price API | Tái sử dụng source adapters, snapshot, hash và approval. Chuyển sang SKU store và giá bán riêng. Thay fallback UCI bằng màn hình rỗng trong cấu hình storefront vận hành mới. |
| Commerce và IAM | Đăng ký, cookie khách, token staff/service, giỏ/checkout và lịch sử thuộc chủ, outbox | Tái sử dụng khung, kiểm thử quyền và idempotency. Nâng lên nhân viên định danh và order vận hành với inventory/payment. Giữ demo trong môi trường thử. |
| Automation | n8n Master đang publish 57 node, WF10, catalog schedule disabled. Backend approvals và Telegram | Giữ nhánh hiện hữu, bổ sung nhánh theo [Automation](AI_AUTOMATION.md) sau khi có hợp đồng. Không đổi credential hoặc n8n volume ở Foundation. |
| Quan sát và test | pytest, kiểm tra SQL, Vite build, Playwright evidence, Compose healthcheck | Duy trì test database riêng, thêm pipeline CI fixture và incident gates ở milestone kế tiếp. |

## Quy trình kho và đơn hàng

- **Nhập hàng:** kho mở PO đã duyệt, ghi hàng nhận từng phần theo chứng từ, SKU, lô, hạn dùng và số lượng. Transaction khóa dòng PO, kiểm số còn nhận, tạo receipt, lot và movement IN. Chứng từ nhập xác định giá vốn, lô đưa vào khả dụng sau kiểm hàng. Sai lệch ghi lý do và duyệt riêng. Thử lại dùng mã chứng từ/khóa idempotency đã lưu.
- **Kiểm kê:** đếm theo SKU/lô với mốc phiên bản. Quản lý duyệt chênh dựa trên sổ và kiểm lại phiên bản trước commit. Ghi movement ADJUST có dấu, lý do và người duyệt. Khi giao dịch làm số sổ thay đổi, kiểm kê chụp lại hoặc đối soát chênh thay vì ghi đè.
- **Checkout:** giỏ chỉ là ý định. Server đọc bảng giá hiệu lực, tính lại tiền và khóa lô khả dụng theo thứ tự nhất quán kho/SKU/lô. Chọn FEFO cho lô có hạn và FIFO cho SKU không theo hạn. Tồn khả dụng = tồn sổ − tồn giữ − tồn cách ly, bỏ lô hết hạn. Lưu order, dòng giá, reservations và outbox cùng transaction. Sau commit mới tạo payment attempt. Hai checkout tranh suất cuối phải có đúng một đơn giữ được tồn, bên còn lại nhận 409.
- **Fulfillment:** payment hợp lệ chuyển order sang đủ điều kiện chuẩn bị. Khi bàn giao, commit movement OUT và chuyển reservation thành consumed một lần. Giao thất bại tạo sự kiện riêng để CSKH xử lý. Hàng trả chỉ trở lại tồn khả dụng sau kiểm tra có audit. Đơn hủy trước bàn giao cập nhật trạng thái, giải phóng giữ và xếp yêu cầu hoàn nếu đã thu.
- **Quá hạn và bất đồng bộ:** scheduler khóa order/reservations cùng thứ tự như payment IPN. Nếu đã nhả giữ rồi mới thấy tiền, đưa vào ngoại lệ đối soát và yêu cầu quyết định hoàn/cấp lại khác lô. Không tự giao, không khôi phục giữ cũ. Outbox được retry có giới hạn, đích dùng event key để loại trùng.

```mermaid
stateDiagram-v2
  [*] --> PendingPayment: Reserve succeeded
  PendingPayment --> Confirmed: Verified payment and active reservation
  PendingPayment --> Expired: Hold released
  PendingPayment --> Cancelled: Unpaid cancellation and release
  PendingPayment --> Exception: Verified money but no active hold
  Expired --> Exception: Late payment
  Cancelled --> Exception: Late payment
  Confirmed --> Picking
  Picking --> HandedOver: Consume reservation and post stock movement
  Confirmed --> Cancelled: Release and request refund
  Picking --> Cancelled: Release and request refund
  HandedOver --> Delivered
  HandedOver --> Exception: Delivery failure
  Delivered --> ReturnReview
  ReturnReview --> Closed: Reconcile accepted return
  Delivered --> Closed
  Exception --> Closed: Reconciled by operator
```

Payment và refund dùng state riêng để phân biệt đơn hủy với tiền đã hoàn. Giá trước và sau chiết khấu lưu theo dòng, đơn cũ không lấy lại giá catalog. [Data model](DATA_MODEL.md) · [Payment design](PAYMENT_DESIGN.md) · [Migration](DATA_MIGRATION.md)
