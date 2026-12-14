# Catalog và bán hàng · nghiệm thu 11/12/2026

## Quyết định và phạm vi

Admin cần kiểm toàn bộ lô giá trước khi công bố; kho cần nhập chứng từ nhiều dòng mà vẫn giữ PO, lô và ledger. Yêu cầu đã xác nhận: giữ nguyên mọi SKU hợp lệ và 48 giá bán được duyệt; giá/tồn LIVE chỉ thay đổi khi có quyết định/chứng từ thật. Baseline dùng PostgreSQL/Python và giao dịch có khóa, không dùng LLM đặt giá/tồn. Persona là giả định thiết kế, chưa có xác thực tại cửa hàng. Owner nghiệp vụ: Admin giá, Admin catalog và Kho/Mua hàng; owner kiểm kỹ thuật: người triển khai.

Gate: SQL/API cùng SKU/revision/giá/tồn; import preview không ghi nghiệp vụ; confirm kiểm digest và toàn bộ dòng, replay không nhân tồn; COD giữ/xuất/thu tiền riêng; ledger không lệch; nguồn thiếu bằng chứng giữ blocker. Chỉ tiêu catalog là độ phủ thực, không ép đạt 100%.

## LIVE trước và sau đợt triển khai

Đo trực tiếp PostgreSQL `retailops` và API loopback; 118/118 bản ghi khớp ở lượt đối chiếu 15:08:58 UTC ngày 11/12/2026. Đây là dữ liệu LIVE, không phải fixture. Đợt này không công bố metadata, giá hoặc tồn mới.

| Chỉ tiêu | Trước | Sau |
|---|---:|---:|
| SKU đang công bố | 118 | 118 |
| Quy cách | 76 | 76 |
| Giá tham chiếu | 48 | 48 |
| Giá bán được duyệt | 48 | 48 |
| Tồn đủ điều kiện bán | 0 | 0 |
| Có thể đặt hàng | 0 | 0 |
| Ảnh | 102 | 102 |
| Tên Việt | 115 | 115 |
| Thương hiệu | 115 | 115 |
| Danh mục | 113 | 113 |
| Thiếu ít nhất một trường metadata/giá tham chiếu | 84 | 84 |
| Có giá tham chiếu, chờ Admin quyết định giá bán | 0 | 0 |
| Nháp quy cách có nguồn, chờ quyết định giá/revision | 0 | 11 |
| Chưa có giá bán, đồng thời thiếu giá tham chiếu | 70 | 70 |
| Chờ chứng từ để có tồn đủ bán | 118 | 118 |

348 revision, 48 sale-price rows, 826 catalog audit, 0 movement và 0 đơn là baseline bảo toàn. “Có ảnh” chỉ đếm URL đã công bố; không claim đã tải/giải mã lại 102 ảnh trong phiên này. Số 84 là hợp của các trường thiếu trên bản công bố, không cộng các số thiếu riêng và không đồng nghĩa 84 SKU hoàn toàn không có ứng viên bằng chứng. 11 nháp có nguồn chưa được tính vào độ phủ công bố.

## Thay đổi chức năng

- Catalog giữ endpoint `POST /api/v1/store/staff/prices/bulk`. Nháp hiện quy cách, đơn vị, ngày và URL tham chiếu; nhập giá, bằng chứng và lý do; xem trước toàn bộ lô rồi xác nhận lần hai. Sửa bất kỳ trường nào yêu cầu preview lại. Hiện số duyệt/replay thật từ API. Bộ lọc `sale_missing=true` hiển thị cả SKU chưa có tham chiếu, bên cạnh `reference_pending=true` dành cho lô đã có căn cứ. Backend giữ atomicity, revision, digest và audit hiện có. Không tự duyệt 70 SKU thiếu căn cứ.
- Kho thêm CSV UTF-8 theo **PO đã duyệt**: tải mẫu theo PO, chọn tệp, preview lỗi từng dòng rồi xác nhận. Preview không tạo receipt/lot/movement. Confirm khóa receipt key → PO → SKU, kiểm lại snapshot/digest, tái sử dụng `receive_goods` và validator chung. Cùng chứng từ + các dòng đã chuẩn hóa có key ổn định, đổi BOM/xuống dòng/thứ tự không tạo thêm tồn. Không migration hay dependency mới.
- Audit bổ sung giá bán/tồn/policy/supplier và đối chiếu SQL/API; bỏ ràng buộc cứng 118 để giữ toàn bộ SKU hợp lệ. CSV blocker có owner, dữ liệu thiếu, nguồn đã kiểm và bước tiếp. Bundle tạo checklist chứng từ và nháp giá đủ căn cứ; hiện có 118 dòng checklist và 0 nháp đủ nguồn mới.

## Import chứng từ

Mở Backoffice → Kho → Đơn nhập → PO đã duyệt → **Nhập phiếu nhận từ CSV**. Tải mẫu của chính PO, không dùng checklist tổng SKU làm phiếu nhập. Mỗi tệp tối đa 1 MB và 100 SKU; nhiều hơn cần tách PO/chứng từ. Không tự tạo supplier hoặc PO từ tệp. Mẫu minh họa [receipt-import.csv.example](inventory/receipt-import.csv.example) chỉ là TEST tổng hợp; cần thay toàn bộ giá trị bằng chứng từ thật và lưu thành CSV UTF-8.

| Cột, đúng thứ tự | Quy tắc |
|---|---|
| sku | Đúng SKU thuộc PO, mỗi SKU một dòng |
| barcode | Khớp chính xác SKU; giữ số 0 đầu, để trống chỉ nếu catalog cũng null |
| stock_unit | Đúng đơn vị tồn/số lượng trên PO; chưa có quy đổi thùng/lốc tự động |
| received | Số nguyên dương; không vượt số còn nhận của PO |
| accepted, rejected | Số nguyên không âm; tổng bằng received; hàng từ chối không tăng tồn |
| supplier_lot | Mã lô có chứng từ, bắt buộc |
| manufactured_on | ISO YYYY-MM-DD hoặc trống; không ở tương lai |
| expires_on | ISO YYYY-MM-DD hoặc trống; bắt buộc theo chính sách SKU, không nhận hàng chấp nhận đã hết hạn |
| unit_cost_vnd | Số nguyên VND dương, không dấu phân cách; phải khớp giá PO được duyệt |

Chứng từ nhập ở trường riêng trên giao diện, tối đa 240 ký tự. Ngày nhận là thời điểm hệ thống ghi phiếu; chưa hỗ trợ backdate. Chỉ Admin/manager có quyền staff hiện hành; service/guest bị chặn. Đơn vị nhập khác đơn vị tồn cần chủ kho xác nhận quy đổi và PO đúng đơn vị trước khi nhập; ứng dụng chặn, không suy từ tên hoặc giá. Khóa chống trùng bảo vệ cùng nội dung chuẩn hóa; sửa chứng từ/số lượng tạo ý định nhận mới, người nhận phải đối chiếu phiếu cũ.

## Nguồn và blocker

Collector HTTPX khảo sát robots/đường dẫn điều khoản của Genshai, Bách Hóa Xanh, WinMart, Lotte Mart, AEON, Co.opmart, GO, La Vie và Suntory PepsiCo. Kết quả/SHA/time ở `output/live-catalog-audit/readiness-research/`. HTTP 200 hoặc robots cho phép không chứng minh quyền tái phân phối. AEON đường dẫn điều khoản khảo sát trả 404, Co.opmart lỗi kết nối, GO/La Vie có redirect chưa được xác minh; La Vie root trả 403, không vượt hàng rào. Chưa thêm adapter cho nguồn chưa qua quyền. [WinMart](https://winmart.vn/info/transaction-policy) và [AEON](https://dathang.aeoneshop.com/pages/dieu-khoan-va-dieu-kien-su-dung-chung) có điều kiện giao dịch, chưa đủ để suy giấy phép catalog.

OFF đã thử 17 GTIN thiếu quy cách, 16 HTTP 200 chưa có quantity/unit phù hợp, GTIN thứ 17 trả 429 và dừng ngay. Không coi các GTIN chưa gọi là đã kiểm mới; không gọi lại bằng client khác. Evidence trước đó của Genshai/Open Prices được giữ nguyên. Tìm kiếm thấy ứng viên [nhãn tự công bố La Vie 1,5 L](https://www.laviewater.com/media/product-self-declaration/01_2026.%20B%E1%BA%A2N%20T%E1%BB%B0%20C%C3%94NG%20B%E1%BB%90%20S%E1%BA%A2N%20PH%E1%BA%A8M_N%C6%B0%E1%BB%9Bc%20kho%C3%A1ng%20thi%C3%AAn%20nhi%C3%AAn%20La%20Vie%20kh%C3%B4ng%20ga%20%28them%20CV%20thong%20bao%20nhan%20Tet%202027%29.pdf), chưa tải và gắn SHA/review nên chưa công bố. Không lấy search snippet làm bằng chứng phát hành.

Còn thiếu 42 quy cách, 70 giá tham chiếu, 16 ảnh, 3 tên Việt, 3 thương hiệu, 5 danh mục. Cần nguồn/ảnh nhãn exact GTIN có quyền sử dụng. Owner Admin catalog; chủ dự án/nhà cung cấp bổ sung feed hoặc chứng thực nguồn. Kho/Mua hàng bổ sung chứng từ cho 118 SKU. Không có lô giá mới đủ điều kiện để yêu cầu Admin xác nhận lúc này.

Rà soát cuối tận dụng evidence Genshai cùng ngày cho **11 nháp quy cách** có exact handle/variant SKU, barcode, thương hiệu, đơn vị, URL/time/SHA. Lưu `priced-package-review-proposals.json`, digest `c6b794e9deb124caf43c440b4c2200e64dcc92aa64d70517d95197cc6ab43b36`. Tất cả11SKU đang có giá bán duyệt ràng buộc revision cũ. Validation và staging trên bản restore TEST thành công, sau đó rollback; sale-price rows vẫn48. Cổng `catalog_quality.stage` hiện **chặn chuẩn bị metadata có giá trên LIVE**, và `approve` không cho chuyển phê duyệt giá DEMO sang LIVE. Không sửa yếu guard hoặc gọi publish trực tiếp để vượt cổng này. Vì vậy nháp chỉ lưu local, chưa stage/publish LIVE; cần Admin catalog/giá review một lô và quyết định phê duyệt giá theo revision mới qua workflow phù hợp trước khi công bố. Có11SKU chờ quyết định này, bên cạnh0SKU có giá tham chiếu mới chờ duyệt lần đầu. Hai ứng viên thiếu ảnh vẫn thiếu ảnh sau khi bổ sung quy cách; không coi nháp là hoàn thiện toàn bộ SKU.

`admin-metadata-price-review.json` trình bày cả11package, revision cũ và giá đã duyệt để đối chiếu; CSV blocker bổ sung draft_package, nguồn/SHA và lý do khóa revision. Owner là Admin catalog/Admin giá. Không lấy quyết định giữ nguyên48giá cũ làm phê duyệt tự động cho11revision mới.

## Bằng chứng kiểm thử và phục hồi

- `.venv/Scripts/python.exe output/run_readiness_tests.py`: **179 passed/253,23 giây**, PostgreSQL TEST mới `retailops_test_readiness_full_a`; bao gồm catalog, giá lô stale/replay/quyền/rollback, kho/checkout/payment, Shopping fallback và security/permission hiện có. Provider/Telegram là mock; không claim Gemini/Groq thật đã nghiệm thu lại.
- Hồi quy kho trước đó: **15 passed/40,75 giây**, gồm hai test import mới. Sau bổ sung malformed CSV, nhóm import trên TEST mới đạt **3 passed/177 deselected/12,19 giây**.
- Sau bổ sung bộ lọc thiếu giá, `.venv/Scripts/python.exe output/run_readiness_tests.py -k "operating_catalog or shopping or receipt_import"` trên TEST mới đạt **62 passed/118 deselected/29,97 giây**. Frontend production build và sáu nhóm Browser TEST chạy lại đạt.
- `npm.cmd run check --prefix frontend`, `npm.cmd run build --prefix frontend`, `npm.cmd run check --prefix qa`, `npm.cmd run test:contracts --prefix qa` (**5/5**), `npm.cmd run test:formatters --prefix qa` (**6/6**), pip check, diff check: đạt ở checkpoint đã chạy.
- `node qa/catalog-sales-readiness.mjs`: sáu nhóm đạt trên `retailops_test_readiness_browser_a`. Browser Edge desktop 1440/mobile 390 kiểm preview giá, CSV, mua hàng và checkout COD qua UI; API integration tiếp tục confirmation → preparing → shipping → completed → COD receipt/replay → reconciliation `[]`. Không page error. Hai lượt đầu lỗi selector của harness cũ, đã sửa theo DOM thật; không tính các lượt đó PASS.
- Backup custom gồm retail/auth/open_catalog/automation và schema historical + snapshot được tham chiếu; **loại historical.transaction_lines/rejected_rows data** để không tải dataset lớn. Restore `--exit-on-error` vào `retailops_test_readiness_restore_b` thành công, count nghiệp vụ khớp. Dump SHA256 `546ff6ac6279c818afc1106964adc84469ba12c36fa78fcb3879024730b87ec3`. Bản thử `restore_a` thiếu schema historical đã thất bại và được giữ nguyên; LIVE không bị tác động. Đây là backup nghiệp vụ/catalog, không phải backup đầy đủ UCI/n8n volume.
- n8n export read-only xác nhận `RetailOpsDay3Master`, 86 node, 4/4 schedule disabled. Không sửa graph/credential/execution; không tạo Master mới. OpenClaw `/readyz` trả ready/coreReady=true; không gọi model qua gateway.
- Launcher local đã khởi động lại API/frontend tại commit code cuối `f1c5198`, xác nhận hash mã API khớp source và các service healthy. API public hiện chưa gắn `RETAILOPS_REVISION`, nên không dùng trường revision null để claim commit; đối chiếu thực hiện bằng hash file của launcher. OpenAPI LIVE xác nhận filter và route import mới hiện diện. Không chạy `stop.ps1` vì script đó dừng cả DB/n8n; chỉ launcher `start.ps1` build/recreate API cần thay đổi.
- Sau restart cuối, tám bảng nghiệp vụ LIVE so với bản restore trước triển khai khớp **count + SHA256 từng bảng**, gồm products, revisions, sale_prices, catalog_audit, movements, orders, goods_receipts và purchase_orders. Bằng chứng ở `output/live-catalog-audit/readiness-after/business-preservation.json`. Browser LIVE chạy lại bốn nhóm đạt, không có pageerror. Audit/blocker/checklist tại thư mục gốc `output/live-catalog-audit/` đã được cập nhật, bên cạnh bản trong `readiness-after/`.
- `node output/playwright/readiness/live-check.mjs`: **4 nhóm LIVE đạt**, desktop/mobile, search tên Việt/SKU/barcode/thương hiệu/danh mục; tất cả nút mua khóa theo can_order. Shopping Assistant LIVE Tea+/Toonies trả đúng giá/quy cách/tồn, local/0providercall. Không ghi giao dịch LIVE; endpoint hỗ trợ ghi telemetry thực. Số liệu SQL/API sau restart vẫn118/118khớp, giá/tồn/đơn không đổi. n8n giữ cấu hình Telegram có sẵn; không gửi thông báo.

Artifact local: `readiness-before/`, `readiness-after/` (summary, per-sku, blockers, SQL/API comparison, receipt checklist, price drafts, SHA manifest); ảnh/browser-results ở `output/playwright/readiness/`. Tất cả ngoài Git. DEMO không được ghi trong phiên này. TEST có supplier/giá/tồn/đơn/COD tổng hợp, không phải nghiệp vụ thật. Chưa push/CI remote, chưa merge.

Rollback: không có migration hoặc dữ liệu LIVE mới cần đảo. Chạy lại source checkpoint `f09d25c` bằng launcher local đã xác minh nếu rollback ứng dụng. Chỉ restore dump vào database cô lập để kiểm trước; thay database vận hành cần quyết định riêng, không ghi đè LIVE từ bản thử.
