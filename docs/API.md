# API phân tích lịch sử

FastAPI phục vụ Swagger tại `/docs` và JSON schema tại `/openapi.json`. Các tuyến dưới đây dùng tiền tố `/api/v1`.

| Tuyến GET | Nội dung |
|---|---|
| `/health`, `/data/snapshot`, `/data/quality` | Kết nối PostgreSQL, snapshot hiện hành và đối soát với manifest local nếu cùng SHA. |
| `/sales/kpis`, `/sales/trends`, `/sales/comparison` | KPI, chuỗi kỳ ngày/tuần/tháng và kỳ liền trước có cùng số ngày. Hiệu ứng hủy bằng giá trị hủy kỳ trước trừ kỳ hiện tại. |
| `/products/top`, `/products/cancellations`, `/markets/summary` | Bảng xếp hạng mã hoặc thị trường. `gross_share` là tỷ trọng gross trong toàn bộ tập lọc trước phân trang. |
| `/customers/summary`, `/customers/segments` | Tổng hợp khách đã định danh, độ phủ trên dòng sale và nhóm RFM. |
| `/ml/forecast`, `/ml/metrics` | Dự báo 7 ngày và đánh giá walk-forward toàn snapshot ở mốc lịch sử. Trả 404 nếu snapshot chưa có artifact. |
| `/decisions` | Insight có trạng thái, kỳ, bằng chứng, ưu tiên, người phụ trách, hành động, giới hạn và tham số mở trang chi tiết. |

Các tuyến phân tích nhận hai ngày `start` và `end` cùng lúc, theo dạng `YYYY-MM-DD`, đầu kỳ gồm và cuối kỳ loại. Mặc định là tháng ngay trước tháng cuối cùng quan sát được, khi đủ phạm vi để dùng kỳ đó. `country` và `stock_code` khớp chính xác. `grain` nhận `day`, `week` (bắt đầu thứ Hai) hoặc `month`. Các bảng phân trang dùng `limit` 1–100, `offset` 0–10000 và trả `next_offset`.

Phản hồi phân tích có `snapshot`, `period`, bộ lọc và `data`. Tiền GBP trả dạng chuỗi thập phân. AOV là null nếu không có hóa đơn sale. Số 0 ở tổng hợp có `lines = 0` chỉ biểu thị không có dòng khớp. Chuỗi thời gian chỉ chứa các kỳ có bản ghi. `inside_observed_span` cho biết kỳ nằm trong khoảng quan sát, chưa xác minh mọi ngày vận hành. Kỳ biên hoặc bucket bị cắt mang trạng thái `partial`. Đọc [hợp đồng KPI Day 1](DAY1_DATA_QUALITY.md#kpi-đủ-điều-kiện-cho-báo-cáo-lịch-sử).

API trả 422 khi tham số sai, 503 khi PostgreSQL hoặc snapshot không dùng được, 409 khi snapshot trống và thiếu mốc ngày. Mỗi yêu cầu dùng một transaction chỉ đọc ở mức Repeatable Read để metadata và số liệu cùng một snapshot.

Khi FastAPI đang chạy, dùng `python -m retailops.verify_analytics` để kiểm tra API với truy vấn độc lập trên bảng gốc và đo thời gian phản hồi local. Truy vấn kiểm chứng dùng `quantity * unit_price` để đối chiếu trường giá trị đã chuẩn hóa.

Các tuyến ML có phạm vi toàn snapshot và không dùng bộ lọc bán hàng. `/ml/forecast` luôn có 7 mốc ngày, các giá trị thiếu trả null. `/ml/metrics` trả cùng nguồn và giờ huấn luyện, split, MAE/RMSE/WAPE, sai số từng tuần và horizon. [Quy trình và kết quả kiểm định](DAY2_FORECAST.md).

`/decisions` trả bằng chứng có `label`, `value` và `unit` (`GBP`, `count`, `ratio`, `score`). Giá trị chưa đủ cơ sở trả null. `drilldown` định danh trang và bộ lọc có kiểu dữ liệu, dùng lại được ở các luồng báo cáo. [Quy tắc và giới hạn nghiệp vụ](DAY2_BUSINESS_INTELLIGENCE.md#decision-center).

## Day 3 · Automation

Các tuyến dưới đây thêm tiền tố /api/v1/automation. Admin và Manager dùng cookie session nhân viên để đọc, chạy agent, sửa, trình, duyệt, từ chối và xếp hàng gửi. Service account dùng Bearer token riêng cho các tuyến service/workflow; không dùng token để đăng nhập giao diện. [Đăng nhập và bootstrap](STAFF_AUTHENTICATION.md).

| Tuyến | Nội dung |
|---|---|
| GET /agents, GET /runs | Agent và 100 lượt gần nhất, gồm thời điểm, trạng thái và attempt nếu có. |
| POST /agents/{agent}/runs | Nhận intent bắt buộc, filters theo hợp đồng Day 2 và use_llm tùy chọn mặc định false. Cùng agent và intent trả lại cùng lượt, còn tham số khác trả 409. |
| GET /reports, GET /reports/{id} | Báo cáo, bằng chứng, các phiên bản, quyết định duyệt, audit và kết quả gửi. |
| PATCH /reports/{id} | Nhận version hiện hành và note tối đa 650 ký tự. ordered_findings tùy chọn phải là hoán vị của đúng tập ID đang có. Tạo bản nháp mới. |
| POST /reports/{id}/{action} | submit, approve, reject, send đều yêu cầu version. reject yêu cầu reason. send chỉ xếp hàng đã duyệt. |
| GET /workflows, GET /metrics | Lịch sử workflow và tổng hợp AI Ops. |
| POST /workflows/{workflow} | Nhận execution_id, slot YYYY-MM-DD nếu chạy lịch và use_llm tùy chọn. WF08 lấy tối đa một mục đã xếp hàng. |

401 là thiếu hoặc sai thông tin xác thực. 403 là vai trò thiếu quyền. 409 là xung đột phiên bản, trạng thái hoặc idempotency. 422 là dữ liệu không hợp lệ. 503 là dependency local chưa sẵn sàng. Delivery có thể là failed hoặc unknown. UI hiển thị lịch sử và message ID; backend giữ nguyên bản duyệt cũ trong audit sau khi có phiên bản mới.

### Các tuyến điều phối Master

Các tuyến sau dùng tiền tố `/api/v1/automation/master`. Service account gọi `GET /context`, `GET /analysis/{agent}`, `GET /tools/{tool}`, `POST /reports/{agent}`, `POST /audit` và `POST /delivery`. Bộ tool chỉ hỗ trợ `kpi`, `products`, `customers`, `decisions`, `forecast` theo snapshot và kỳ lịch sử mặc định. Tạo báo cáo nhận execution ID của n8n, snapshot, dấu vân tay Sales và các ID bằng chứng tùy chọn. API tính lại số trước khi ghi.

Khi quản lý gọi `POST /reports/{id}/send` trên API Automation, kết quả `dispatch` là `accepted`, `unavailable` hoặc `manual`. `accepted` chỉ xác nhận n8n đã nhận tín hiệu. Trạng thái thực tế nằm ở outbox và lịch sử báo cáo. `POST /master/reports/{id}/dispatch` gửi lại tín hiệu nếu đúng phiên bản còn chờ. `GET /master/settings` trả chế độ gửi cho Manager và Admin, không chứa credential. Webhook chuyển UUID và version chính xác cho FastAPI, kể cả khi n8n nhận lại cùng tín hiệu.

## Day 4 · Sandbox Commerce

Tiền tố `/api/v1/commerce`. Đơn vị GBP, giá và tổng là chuỗi thập phân hai chữ số khi trả về chi tiết. UUID công khai dùng cho đơn, sự kiện, phiên bản chunk và ticket. Tuyến công khai gồm catalog, chính sách và hỏi đáp không có dữ liệu riêng. Yêu cầu thay đổi phía khách và `support/ask` cần header `X-RetailOps-Action: sandbox`. Client gửi cookie phiên cùng origin. Với Compose Day 4, tuyến BI lịch sử ngoài health cần Bearer Admin/Manager/Service. Dùng `RETAILOPS_VERIFY_TOKEN` để chạy trình đối soát với stack này.

| Vai trò | Tuyến | Hợp đồng |
|---|---|---|
| Công khai | `GET /products`, `GET /products/{sku}` | `q` là SKU hoặc từ khóa mô tả, `max_gbp`, `limit`, `offset`. Danh sách trả `items` và `has_more`; item chứa nguồn SHA, sheet, dòng và ngày quan sát. |
| Công khai | `POST /auth/register`, `POST /auth/login` | Email và mật khẩu 12–128 ký tự. Tạo cookie phiên HTTP-only. `GET /auth/session` trả tài khoản đang đăng nhập hoặc null. `GET /auth/me` yêu cầu phiên, `POST /auth/logout` thu hồi. |
| Khách | `POST /orders` | `key` là UUID, `items` chứa 1–30 SKU khác nhau, số lượng nguyên 1–99. API tự đọc giá và tính tổng. Cùng khóa và giỏ trả cùng đơn; khác giỏ trả 409. |
| Khách | `GET /orders`, `GET /orders/{id}` | Đơn của khách đã đăng nhập. Mã đơn sai quyền hoặc không tồn tại cùng trả 404. |
| Công khai + Khách | `POST /support/ask`, `GET /knowledge` | `message` tối đa 400 ký tự, `mode` tùy chọn gồm auto/catalog/faq/order, có thể gửi `budget_gbp` và `order_id`. Trả `answered`, `needs_support`, `sign_in` và nguồn. Tra đơn cần phiên và quyền sở hữu. |
| Khách | `POST /support/tickets`, `GET /support/tickets` | Lưu yêu cầu do khách xác nhận, tối đa 1.000 ký tự. Chỉ trả ticket của khách hiện tại. |
| Admin/Manager | `GET /staff/me`, `GET /staff/orders`, `GET /staff/orders/{id}`, `GET /staff/customers` | Cookie session nhân viên. Có thể lọc đơn bằng `status`, `q` theo mã hoặc email. Chi tiết cho biết trạng thái có thể chuyển và audit n8n. |
| Admin/Manager | `PATCH /staff/orders/{id}` | `expected_status` và `status` theo state machine. Thay đổi đồng thời hoặc bước trái quy tắc trả 409. |
| Admin/Manager | `GET /staff/tickets`, `POST /staff/tickets/{id}/resolve`, `GET /staff/analytics` | Xem yêu cầu, ghi nhận giải quyết và tổng hợp số liệu sandbox. |
| Admin | `PUT /staff/knowledge/{document_id}` | Nhận `title`, `keywords`, `content`, phát hành phiên bản mới và trả ID chunk. Chỉ dùng văn bản công khai. |
| Service | `POST /service/order-events/{event_id}` | Master tự xác thực Header Auth rồi chuyển UUID. Trả `duplicate`, loại sự kiện, trạng thái tại sự kiện và trạng thái hiện tại. |
| Admin/Manager | `POST /staff/order-events/{event_id}/retry` | Đưa lại sự kiện đã hết lượt thử và chưa xử lý vào hàng đợi, giữ nguyên UUID. |

Danh sách khách, đơn, ticket dùng `limit` mặc định 30 và `offset` mặc định 0. `429` trả `Retry-After: 60` khi vượt giới hạn local. Byte hash, token n8n và thông tin phiên không xuất hiện trong phản hồi hoặc nội dung Support Agent.

## Day 4.1 · Catalog mở

Tất cả tuyến dưới đây dùng tiền tố `/api/v1/commerce`. Đơn vị VND tách khỏi GBP. Số tiền trả bằng chuỗi thập phân.

| Tuyến | Phạm vi |
|---|---|
| `GET /catalog` | Catalog đang hoạt động, tiền tệ, ID bản phát hành, danh mục và thương hiệu. |
| `GET /products`, `GET /products/{sku}` | Khi catalog mở hoạt động, dùng `q`, `brand`, `category`, `max_vnd`, `offset`, `limit`. SKU mới dùng dạng `OFF-{barcode}`. SKU UCI cũ vẫn truy cập được ở chi tiết. |
| `GET /catalog/open-data`, `GET /catalog/prices/{barcode}` | Export ODbL phân trang 100 sản phẩm và lịch sử quan sát đã phát hành. Export hỗ trợ `release` và `offset`. |
| `GET /staff/catalog`, `GET /staff/catalog/runs/{id}/preview` | Admin/Manager đọc nguồn, job, lỗi, số liệu chất lượng và preview 31 mục với `offset`. |
| `POST /staff/catalog/runs`, `POST /staff/catalog/runs/{id}/resume` | Admin nhận HTTP 202 cùng ID, tiếp tục job đã lỗi. Chỉ một job được chạy hoặc xếp hàng. Xung đột trả HTTP 409. |
| `POST /staff/catalog/runs/{id}/publish`, `POST /staff/catalog/rollback` | Admin xác nhận `reviewed_count` và `note` khi phát hành. Rollback về UCI giữ các đơn đã ghi. |
| `POST /service/catalog/runs` | Dùng service token từ Master để xếp hàng. Không thực hiện phát hành. |
| `POST /orders`, `GET /orders`, `GET /orders/{id}` | Checkout lấy giá mới nhất đủ điều kiện trong bản đang duyệt. Đơn đã tạo trả `currency` và `total_vnd` hoặc `total_gbp`, giá dòng giữ lúc đặt. Cart lẫn SKU ngoài catalog đang hoạt động trả 422. |

Support Agent trả nguồn dữ liệu và ngày quan sát. Với catalog mở, ngân sách là VND. Hệ thống không quy đổi GBP.

## Catalog vận hành

Các tuyến dưới đây có tiền tố `/api/v1/store`. Chế độ vận hành mặc định khóa toàn bộ tuyến dữ liệu v1 cũ, trừ health. Chỉ cấu hình rõ `RETAILOPS_OPERATING_STORE=0` mới mở chế độ lưu trữ. Tiền lưu theo số nguyên VND.

| Tuyến | Điều kiện |
|---|---|
| `GET /status`, `GET /facets`, `GET /products`, `GET /products/{id}`, `GET /open-data` | Chỉ bản phát hành công khai. Tìm bằng `q`, lọc `brand`, `category`, phân trang `limit` và `offset`. Export ODbL tách khỏi thông tin kinh doanh. |
| `POST /register`, `POST /login`, `POST /logout`, `GET /session` | Cookie store có path và schema riêng. Write của trình duyệt gửi `X-RetailOps-Action: store`. |
| `POST /orders`, `GET /orders`, `POST /orders/{id}/cancel` | Đơn giữ hàng của đúng tài khoản. Checkout nhận UUID key và các cặp product_id/quantity. Chốt giá duyệt, hết hàng trả 409. |
| `POST /support` | Tìm catalog công bố theo câu hỏi và ngân sách VND. Giá tham chiếu trả riêng. |
| `/staff/products`, `/staff/products/{id}/history`, `/staff/facets`, `/staff/categories`, `/staff/brands` | Cookie session của Admin hoặc Manager. Tạo nháp và cập nhật theo version. |
| `POST /staff/products/{id}/{publish,retire,price,receipt,verify-image}`, `POST /staff/release` | Duyệt revision, giá bán, nhận chứng từ, kiểm ảnh allowlist và công bố lô. Số lượng nhận không lấy từ nguồn crawl. |
| `POST /staff/prices/bulk` | Chỉ Admin duyệt 1–500 giá bán VND explicit theo `product_id`, `version`, `amount_vnd` và bằng chứng chung. Tất cả phải là revision đang công bố; transaction nguyên tử, replay cùng số tiền/bằng chứng không tạo dòng lịch sử mới. Không dùng tự động `reference_vnd`. |
| `POST /staff/collection/runs`, `POST /service/collection/runs`, `POST /service/collection/runs/{id}/resume` | Job `off|prices|both`; LIVE staging exact-GTIN cho catalog active khi không truyền `barcodes`, ghi raw/provenance/proposal vào `open_catalog`. Master được retry checkpoint lỗi, nhưng `service` không tự công bố, duyệt giá, ghi tồn/đơn/payment hoặc gửi Telegram. `both` chỉ ghép giá VND/VN đúng barcode. |
| `/staff/sources`, `POST /staff/import`, `GET /staff/quality`, `/staff/source-runs` | Khai báo nguồn bằng Admin, nhập feed có bằng chứng, kiểm chất lượng và chuyển kết quả crawl sang nháp. |
| `/staff/summary`, `/staff/reports`, `POST /staff/report`, `POST /staff/reports/{id}/{approve,send}` | Chỉ tổng quan cửa hàng, giữ tách giá trị giữ hàng và doanh thu. Gửi Telegram cần approval. |
| `POST /service/catalog/runs`, `POST /service/report` | Service token dành cho Master, xếp job staging hoặc tạo nháp. LIVE collection không có quyền công bố, duyệt giá/tồn/đơn hoặc gửi Telegram. |

[Cách cutover và đối soát](OPERATING_CATALOG.md)
# Inventory và mua hàng

Các tuyến dưới dùng `/api/v1/store/staff/inventory`, Bearer Admin/Manager hiện có.
Anonymous 401, role service không có quyền staff 403; UUID không tồn tại 404;
dữ liệu sai 422, stale version hoặc trạng thái/xung đột nghiệp vụ 409.
List dùng `q`, `limit=20` (tối đa 100), `offset` và trả `{items,has_more}`.
Tiền VND nguyên; tổng tiền PO và giá trị tồn có giá vốn trả chuỗi số nguyên để không mất chính xác trên JavaScript. Frontend dùng BigInt để định dạng. API không nhận tổng tiền/available do frontend tự tính.

| Method + phần đường dẫn | Hợp đồng |
|---|---|
| GET/POST `/suppliers` | Tìm/lọc active, tạo code/name/contact/address/tax_code/website/terms. Không seed. |
| GET/PUT `/suppliers/{id}` | Chi tiết, SKU xác nhận, PO và audit; sửa có expected_version, active=false để ngừng. |
| POST `/suppliers/{id}/products` | product_id và evidence xác nhận nguồn cung bắt buộc. |
| GET/POST `/purchases` | List status; tạo draft với code, supplier_id, expected_on, document, notes, items(product_id,ordered,unit_cost_vnd). |
| GET `/purchases/{id}` | Dòng đặt/đã chấp nhận, total_vnd tính backend và các phiếu nhận. |
| POST `/purchases/{id}/actions/{submit,approve,reject,cancel}` | version bắt buộc, reject/cancel cần reason. State machine ở hồ sơ kho. |
| POST `/purchases/{id}/receipts` | key UUID, document, items(purchase_item_id,received,accepted,rejected,supplier_lot,manufactured_on?,expires_on?,unit_cost_vnd). Retry payload cũ trả cùng id/replayed=true. |
| GET `/receipts`, `/receipts/{id}` | List và dòng nhận với lô, hạn, giá nhập. |
| GET `/balances` | q hỗ trợ SKU/barcode; issue all/out/low; on_hand/reserved/available/sellable, đơn vị và phần giá vốn đã biết. |
| GET `/batches` | q SKU/barcode/lô, product_id?, state all/valid/near/expired/stocked/empty. |
| GET `/movements`, `/cost-history` | Lịch sử sổ và chứng từ giá nhập theo batch/PO/supplier; giá vốn null giữ null. |
| GET/PUT `/policy` | hold_minutes 1–1440, expiry_days 7/15/30, version khi sửa. |
| PUT `/products/{id}/policy` | expiry_required, stock_unit, minimum_stock, evidence; xác nhận chính sách trước nhận hàng. Không đổi đơn vị khi còn hàng. |
| POST `/expire` | Release tối đa 100 đơn quá hạn/lượt, gọi lại an toàn. Worker backend có cờ bật, mặc định tắt; khi bật kiểm mỗi 30 giây. |
| POST `/holds/{order_id}/confirm` | evidence chứng từ xuất, consume reservation một lần, chặn quá hạn/kết thúc. Không xác nhận thanh toán. |
| GET `/reconciliation` | Danh sách lệch giữa lô, ledger và allocation; rỗng khi khớp. |
| GET `/analytics` | KPI hiện trạng, units theo đơn vị, giá trị có giá vốn và giới hạn dữ liệu. |
| GET/POST `/stocktakes`, GET `/stocktakes/{id}` | Tạo code/batches, chụp system_quantity/batch_version. |
| PUT `/stocktakes/{id}/counts` | version, items(batch_id,counted,reason). |
| POST `/stocktakes/{id}/actions/{submit,approve,reject}` | version/reason; approve kiểm lại batch_version và reserved, tạo adjustment movement, không overwrite số dư. |

`POST /api/v1/store/orders` giữ request key/items cũ, nay phân bổ FEFO và trả expires_at.
Cancel thuộc đúng customer; expired/confirmed là terminal. Retry key cũ không tạo đơn mới.
`POST /api/v1/store/staff/agents/inventory/run` nhận `{key:UUID}`, tạo report draft/telemetry;
retry sau lỗi inventory dùng cùng key tối đa ba attempt backend, report và checkpoint commit cùng transaction.

Service account chỉ có các tác vụ cố định:

- `POST /api/v1/store/service/inventory/expire`: release quá hạn, không nhận SQL hoặc số tồn.
- `POST /api/v1/store/service/inventory/run`: `{key:UUID}`; chỉ chạy Inventory Agent.
- `POST /api/v1/store/service/inventory/delivery`: `{report_id,version}`; chỉ report Inventory đã hoàn tất,
  tái kiểm approval/digest/đích hiện hành. Không nhận nội dung hoặc người nhận tùy ý.
- `POST /api/v1/store/service/workflow-errors`: `{execution_id:"error:..."|"check:...",trigger_error}`;
  idempotent, chỉ lưu định danh lỗi đã lọc, không gửi notification.

Luồng phê duyệt báo cáo dùng các route review hiện có. API nhập tồn cũ trên product chỉ mở ở fixture
tương thích có flag explicit; UI vận hành dùng PO/receipt. Xem [quy trình kho](INVENTORY_MANAGEMENT.md).

## Staff Authentication

Tiền tố `/api/v1/store/staff`. Cookie nhân viên có path `/api/v1` để dùng chung các API staff và archive khi được bật, tách khỏi cookie khách hàng.

| Tuyến | Điều kiện |
|---|---|
| `POST /login` | Username/password; rate limit; không tự đăng ký, không token chung |
| `GET /session` | Session Admin/Manager đang hoạt động; trả id, username, display_name, role |
| `POST /logout` | Thu hồi session hiện tại, xóa cookie; header browser write |
| `GET /users`, `POST /users` | Admin liệt kê/tạo tài khoản riêng; không xuất hash/salt |
| `PATCH /users/{id}` | Admin khóa/mở bằng active boolean, thu hồi toàn bộ session; không khóa chính mình hoặc Admin cuối |

Mọi tuyến nghiệp vụ staff giữ kiểm quyền backend; actor ghi `staff:<UUID>`. [Vòng đời, giới hạn và kiểm thử](STAFF_AUTHENTICATION.md).
