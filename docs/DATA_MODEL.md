# ERD và từ điển dữ liệu

Thiết kế logic cho PostgreSQL. Tên bên dưới mô tả đích, không phải bảng cam kết đã tạo. Dùng UUID cho bản ghi public, khóa tự nhiên hoặc unique scope cho mã nghiệp vụ, `timestamptz` UTC, tiền VND nguyên và GBP Decimal hai chữ số hoặc theo hợp đồng dữ liệu lịch sử. Không dùng float cho tiền. Bảo toàn precision nguồn historical.

```mermaid
erDiagram
  STORE ||--o{ SKU : sells
  CATEGORY o|--o{ CATEGORY : parent
  CATEGORY ||--o{ SKU : includes
  BRAND o|--o{ SKU : labels
  SKU ||--o{ SELL_PRICE : prices
  DATA_SOURCE ||--o{ CRAWL_JOB : feeds
  CRAWL_JOB ||--o{ PRODUCT_SOURCE : captures
  SKU ||--o{ PRODUCT_SOURCE : links
  PRODUCT_SOURCE ||--o{ PRICE_OBSERVATION : observes
  SUPPLIER ||--o{ PURCHASE_ORDER : fulfills
  PURCHASE_ORDER ||--|{ PURCHASE_ITEM : includes
  PURCHASE_ITEM ||--o{ RECEIPT_ITEM : receives
  SKU ||--o{ INVENTORY_LOT : stocks
  RECEIPT_ITEM ||--o{ INVENTORY_LOT : creates
  INVENTORY_LOT ||--o{ STOCK_MOVEMENT : records
  STORE ||--o{ WAREHOUSE : operates
  WAREHOUSE ||--o{ INVENTORY_LOT : locates
  WAREHOUSE ||--o{ INVENTORY_BALANCE : summarizes
  SKU ||--o{ INVENTORY_BALANCE : summarizes
  INVENTORY_LOT ||--o{ RESERVATION : holds
  USER ||--o{ ROLE_ASSIGNMENT : owns
  ROLE ||--o{ ROLE_ASSIGNMENT : grants
  ROLE ||--o{ ROLE_PERMISSION : grants
  PERMISSION ||--o{ ROLE_PERMISSION : defines
  USER ||--o| CUSTOMER : represents
  CUSTOMER ||--o{ CART : starts
  CART ||--o{ CART_ITEM : contains
  CUSTOMER ||--o{ SHOP_ORDER : places
  SHOP_ORDER ||--|{ ORDER_ITEM : contains
  ORDER_ITEM ||--o{ RESERVATION : allocated
  SHOP_ORDER ||--o{ PAYMENT : attempts
  PAYMENT ||--o{ PAYMENT_EVENT : receives
  PAYMENT ||--o{ REFUND : reverses
  PROMOTION o|--o{ ORDER_ITEM : discounts
  CUSTOMER ||--o{ SUPPORT_TICKET : opens
  CUSTOMER ||--o{ CHAT_SESSION : starts
  CHAT_SESSION o|--o{ SUPPORT_TICKET : escalates
  KB_DOCUMENT ||--o{ KB_CHUNK : versions
  WORKFLOW_RUN ||--o{ AGENT_RUN : dispatches
  AGENT_RUN o|--o{ APPROVAL : proposes
  WORKFLOW_RUN o|--o{ AUDIT_EVENT : explains
  TEST_RUN o|--o{ INCIDENT : detects
```

| Nhóm | Grain, khóa và các trường chính | Constraint, index và lifecycle |
|---|---|---|
| Catalog | Store, SKU `store_id, sku_code, gtin, name_vi, category_id, brand_id, package, description, image_ref`; Category `parent_id`; SellPrice `sku_id, effective_from, amount, currency, version, approver` | Unique store/SKU; GTIN là mã của đúng quy cách, có thể null. Tránh vòng phân cấp, index category/brand, FTS. Không chồng thời đoạn giá hoạt động cùng SKU. `draft → approved → active → retired`. |
| Nguồn | Source `license, access_policy, allowlisted_host`; CrawlJob theo run/checkpoint; ProductSource theo source/source_id/run, SHA và thời điểm; PriceObservation theo nguồn, observation ID, GTIN, market, amount, currency, date | Unique nguồn/source ID trong snapshot, FK đúng bản ghi, index GTIN + market + observed_at. Retain release/payload hợp lệ và approval. Raw pii-safe, lỗi/retry có mã. |
| Mua hàng | Supplier `store_id, supplier_code`; PO, dòng PO `sku_id, qty, agreed_cost, currency`. Receipt/dòng nhận theo chứng từ và dòng PO | Unique mã chứng từ và idempotency key. Số lượng dương, tổng nhận không vượt số đã duyệt. PO draft/approved/partial/received/cancelled. Cost chỉ lấy từ chứng từ được xác nhận. |
| Kho | Warehouse theo cửa hàng và mã kho duy nhất. Lot `warehouse_id, sku_id, lot_code, expiry_on, receipt_item_id, unit_cost`; Balance tổng theo kho/SKU; Movement append-only theo lô; Reservation theo dòng đơn/lô, expiry và state | Unique chứng từ/dòng/operation. Index kho/SKU/hạn dùng và reservation active/expiry. Kiểm số dư không âm và tổng reserved không vượt stock bán được trong transaction. Trạng thái held/consumed/released. Ledger là nguồn chuẩn, balance là projection đối soát được. |
| Quyền và khách | User, Customer, Session, Role, Permission, RoleAssignment theo cửa hàng. Session dùng hash token và expiry | Unique identity/email chuẩn hóa khi phù hợp, token hash riêng, audit chu kỳ cấp quyền. Password hash và session revoke. Quyền object-level theo actor/store và owner. |
| Giỏ, ưu đãi và đơn | Cart/CartItem theo khách và SKU; Order/OrderItem theo cửa hàng, UUID và snapshot giá, tiền tệ, thuế/giảm khi quy tắc duyệt; Promotion theo mã và hiệu lực | Mỗi giỏ một đơn vị tiền. Unique khách/store/idempotency và dòng đơn. Index store/state/created_at, customer/created_at. Redemption unique theo chính sách, không cộng dồn mặc định. |
| Tiền | Payment theo attempt `provider, environment, merchant_ref, amount, currency, provider_transaction_id`; PaymentEvent theo event key; Refund theo yêu cầu đã duyệt và tham chiếu provider | Unique provider/env/merchant_ref và provider transaction ID khi có. Unique event key và refund key. Tổng hoàn không vượt thu đã xác nhận dưới khóa payment. Index state/next_reconcile. |
| CSKH/KB | Ticket, ChatSession/ChatTurn, KBDocument/KBChunk theo version nguồn và policy scope. Giữ liên kết đơn hợp lệ nếu có | Session có retention và xóa theo chính sách, tránh lưu dữ liệu thẻ và raw secret. Ticket open/assigned/resolved. Chunk index lexical theo bản duyệt. |
| Automation và QA | WorkflowRun, AgentRun, VersionedArtifact, Approval, AuditEvent, OutboxEvent, TestRun, Incident | Unique correlation/event key, index retry/state/created_at. Approval gắn actor, phiên bản và target. Audit append-only. Incident opened/triaged/mitigated/resolved, test evidence gắn commit và fixture. |

Legacy `historical`, `sandbox`, `automation` và `open_catalog` giữ dữ liệu hiện có. Store vận hành mới dùng schema riêng, không backfill khách hàng/đơn từ fixture. Các ranh giới và cách chuyển đổi ở [Data Migration](DATA_MIGRATION.md).
# Schema kho đã triển khai

Migration 009–012 mở rộng `retail`, giữ các schema archive/reference hiện có.

| Bảng/view thực tế | Grain và ràng buộc |
|---|---|
| suppliers / supplier_products | Supplier UUID, code unique, version optimistic; liên kết supplier/product PK composite, evidence/actor/time bắt buộc. Không xóa lịch sử khi inactive. |
| purchase_orders / purchase_items | PO code unique, state/version/approver, giá nhập VND nguyên; mỗi SKU một dòng/PO, 0 <= accepted cumulative (`received`) <= ordered. |
| goods_receipts / receipt_items | request_key UUID unique toàn cục + fingerprint; received = accepted + rejected; mỗi dòng PO một dòng trong phiếu. Reject không tăng stock. |
| batches | Product + receipt_item unique, source evidence, mã lô, ngày thật, cost nullable cho legacy, on_hand/reserved/version; 0 <= reserved <= on_hand. Composite FK movement(batch_id,product_id) chống nhầm SKU. |
| reservations | PK order/batch, quantity dương, held/released/consumed; expires_at ở order. FEFO allocation trong transaction. |
| stock_movements | Bổ sung batch_id, sale/adjustment và các loại vật lý dự kiến; identity cũ giữ nguyên, trigger append-only và projection balance, unique product/kind/evidence. Return/damage mới có loại ở ledger, chưa có quy trình trả/hỏng riêng trên UI. |
| inventory_balances | View on_hand/reserved/available/sellable theo SKU, đơn vị, threshold, giá trị phần có cost và số lượng thiếu cost; không cộng khác đơn vị. |
| inventory_policy / products | TTL và ngưỡng cận hạn versioned; SKU có stock_unit, minimum_stock, expiry_required, expiry_policy_confirmed. Nhận PO đòi quản lý xác nhận chính sách hạn, không tự phân loại từ tên hàng. |
| stocktakes / stocktake_items | Header state/version, batch snapshot quantity/version, counted/reason; approval stale 409 và adjustment movement có audit. |
| workflow_events | event_key PK, error/manual_check, actor/time; WF10 operating không cần gọi archive. |

Index hỗ trợ supplier active, PO status/time, receipt purchase, batch product/expiry/time,
order reserved/expiry và các lookup cũ. Migrate giữ advisory lock trong transaction và chạy lại an toàn.
Chi phí theo batch nhập, không bình quân từ giá tham chiếu. Chưa có promotion, thuế hoặc lợi nhuận tự suy ra.
Xem [semantics, migration/rollback và bằng chứng](INVENTORY_MANAGEMENT.md).
