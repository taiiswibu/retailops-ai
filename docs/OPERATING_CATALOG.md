# Catalog vận hành và chuyển đổi dữ liệu

Ưu tiên giá11/12/2026: [hồ sơ46SKU,24SKU thiếu bằng chứng và cổng publication/duyệt giá](VIETNAM_PRICE_COVERAGE_2026-12-11.md). LIVE vẫn48giá tham chiếu/48giá bán; các observation và nháp mới chưa là giá bán. Chờ phục hồi Docker/dung lượng để kiểm chứng lô cuối và công bố tham chiếu trước một đợt Admin xác nhận giá bán.

Cập nhật 11/12/2026: [baseline LIVE hiện tại và nghiệm thu preview lô giá](CATALOG_SALES_READINESS.md). Đã có48giá bán được Admin duyệt ở phiên trước; đợt này giữ nguyên. Mọi lô mới cần bằng chứng/lý do, xem trước toàn bộ và Admin xác nhận riêng.

Cập nhật 07/12/2026: [kiểm tra toàn bộ 118 SKU, nguồn khảo sát, số đo trước/sau và giới hạn](CATALOG_QUALITY.md). Các số pilot bên dưới giữ làm bằng chứng lịch sử.

## Quyết định

Người mua cần phân biệt thông tin tham chiếu với giá có thể đặt. Quản lý cần giữ bằng chứng cho nguồn, giá bán và chứng từ nhập. Baseline dùng PostgreSQL, xét duyệt có phiên bản và tìm kiếm toàn văn. Tiêu chí là cửa hàng chỉ đọc schema vận hành, giá tham chiếu không tự chuyển thành giá bán và hai người tranh phần tồn cuối chỉ một người giữ được hàng. Đây là kiểm chứng kỹ thuật, chưa phải số đo ở cửa hàng thật.

## Cắt chuyển và quay lui

- Sao lưu PostgreSQL bằng `pg_dump -Fc`. Đã restore thành công trong container biệt lập không mạng và so SQL với database gốc: 1.067.001 dòng nguồn UCI, 4 đơn và 6 khách sandbox, 236 dòng sản phẩm tham chiếu tại thời điểm backup, 32 báo cáo cũ.
- Sao lưu SQLite n8n bằng online backup, cùng cấu hình và dữ liệu hỗ trợ. Container n8n biệt lập không mạng kiểm `quick_check`, đọc 7 workflow, 3 credential, 1 tài khoản và 35 execution, rồi thử giải mã credential mà không xuất giá trị. Hash backup và bản sao giữ ngoài repo trong vùng local. Không đổi key hoặc volumes.
- Migration `007_retail_catalog.sql` chỉ thêm schema `retail` trong PostgreSQL hiện có và khóa advisory trong transaction. Các schema `historical`, `sandbox`, `automation` và `open_catalog` giữ tại chỗ như dữ liệu lưu trữ/tham chiếu, không chuyển các bản ghi khách/đơn cũ sang retail.
- Chế độ vận hành mặc định chỉ mở API `/api/v1/store/*` và health. UI Storefront, Admin và Support dùng tuyến mới. Các API catalog cũ, lịch sử, Forecast/RFM và Agent cũ trả 404 kể cả có mã Admin. Nếu API chọn chế độ không tải được, giao diện hiển thị lỗi thay vì tự chọn kho lưu trữ. Master lấy báo cáo từ SQL retail và giữ các nhánh cũ trong định nghĩa, các trigger đơn/giao báo cáo cũ được tắt.
- Rollback có chủ đích: dừng vận hành trước, đặt `RETAILOPS_OPERATING_STORE=0` trong cấu hình local và chạy lại Compose. Master cần republish phiên bản trước migration trong lịch sử hoặc từ bản export local nếu cần chạy automation lưu trữ. Chế độ cũ và quyền đọc còn hoạt động trong regression fixture. Đổi chế độ không xóa dữ liệu retail, không chuyển đơn hoặc giá đã ghi nhận. Bản restore kiểm thử không ghi đè database vận hành.

## Catalog và vận hành

- Admin quản lý nguồn có bằng chứng quyền, danh mục nhiều cấp và thương hiệu. Admin hoặc Manager thêm sản phẩm, sửa tạo revision mới, lọc, duyệt theo revision hoặc theo lô, và ngừng bán. Sửa mục đã công bố giữ nội dung bản công bố tới khi duyệt lại. Giá bán đã duyệt chỉ có hiệu lực với revision hiện đang công bố.
- Nhập feed JSON tối đa 500 mục vào nháp. File là một mảng có `sku` và `name`, cùng trường có thật như `barcode`, `name_vi`, `brand`, `category` (mảng tên theo cấp), `package`, `image_url`, `source_item_url`, `reference_vnd`, `reference_url` và `price_observed_on`. Chọn nguồn đã khai báo. GTIN sai bị từ chối, SKU hoặc GTIN trùng được bỏ qua. Giữ giá và tồn ngoài import catalog.
- Trong **Nguồn dữ liệu**, có thể xếp job mở, theo dõi số request/lỗi và đưa kết quả vào nháp. Nhánh Master cũng xếp job qua webhook Header Auth. Quá trình lấy HTTP JSON, kiểm tra, provenance, checkpoint và raw staging tái sử dụng pipeline `open_catalog`. Admin duyệt sau khi xem chất lượng. Lịch vẫn tắt.
- Chỉ đặt giữ hàng nếu sản phẩm đã phát hành, giá bán được xác nhận và có số lượng ròng từ chứng từ nhập thực. Checkout ràng buộc tài khoản retail, khóa hàng theo thứ tự SKU-ID, tính lại số tiền, ghi đơn và movement trong một transaction. Hủy giữ trả tồn một lần. Hiện chưa thu thanh toán, giao hàng hoặc tự giải phóng giữ quá hạn. Phần kho có ledger nhập/giữ/nhả tối thiểu, chưa triển khai PO và tồn theo lô.
- Support đọc catalog retail và hiển thị giá bán tách khỏi giá tham chiếu. Master tạo nháp hiện trạng catalog, khách và đơn giữ. Báo cáo ghi chưa có dữ liệu doanh thu, cần người duyệt đúng bản và đích trước khi gửi Telegram. Chế độ giao mock được ghi riêng trong audit trạng thái.

## Khảo sát nguồn và kết quả

| Nguồn | Kết quả |
|---|---|
| [Open Food Facts](https://openfoodfacts.github.io/openfoodfacts-server/api/) và [Open Prices](https://openfoodfacts.github.io/open-prices/guides/data/) | API được công bố cho ứng dụng, metadata ODbL và ảnh nguồn CC BY-SA. API giá có 4 quan sát VND tại lần khảo sát nền. Chỉ một quan sát ghép đúng GTIN, thị trường và quy cách. Catalog công bố có export ODbL riêng, không kèm tồn hoặc giá bán của store. |
| [FoodScope Lab](https://quangminh1212.github.io/FoodScope_Lab/en/data/) | Lấy được JSON CC BY 4.0 với 12 nhóm và ví dụ nhà bán lẻ. Đây là mẫu taxonomy, thiếu barcode/giá SKU đầy đủ, không nhập làm sản phẩm. |
| [KiotViet](https://www.kiotviet.vn/huong-dan-su-dung-kiotviet/retail-ket-noi-api/public-api/), [Sapo](https://support.sapo.vn/oauth/), [Nhanh.vn](https://developers.nhanh.group/pos/product/list/) và [Tiki](https://open.tiki.vn/docs/docs/current/api-references/product-api/) | Có API/export dữ liệu gian hàng với quyền cấp từ chủ shop. Chưa được cấp tài khoản/nguồn có quyền phát lại, không dùng khóa mẫu hoặc gọi dữ liệu bên thứ ba. Đây là ứng viên nhập dữ liệu thực của chính cửa hàng. |
| [Đi Chợ](https://dicho.site/pricing.html) | Có API dựa trên API key, chưa có xác nhận quyền phát hành lại nội dung/ảnh từ nguồn con. Chưa dùng để đại diện cho catalog của cửa hàng. |
| [GS1 Việt Nam](https://gs1.gov.vn/?lang=en), [VFA](https://thongtinattp.vfa.gov.vn/app/POPENAPILIST) và nguồn hãng/nhà bán lẻ | Hỗ trợ tìm ứng viên xác minh định danh và hồ sơ. Chưa tìm được feed được cấp phép đủ SKU, ảnh và giá tham chiếu Việt Nam. Không thu thập HTML chưa xác nhận quyền. |

Đã đối chiếu công cụ trong [khảo sát ban đầu](DAY4_REAL_DATA.md#khảo-sát-nguồn-và-công-cụ): Awesome AI Web Scraping, Browser Use, ScrapeGraphAI, Firecrawl và Crawl4AI. Nguồn đã dùng có JSON công bố nên giữ HTTPX. Playwright kiểm tra UI và ảnh hiển thị. Crawl4AI/JSON-LD phù hợp khi có nguồn HTML được phép và không có feed mang cùng trường dữ liệu.

Catalog vận hành hiển thị trống trước khi công bố. Đã stage và phát hành **118 SKU thật**, từ snapshot nguồn mở từng được đối chiếu 30 mẫu. Lượt crawl mới do Master điều phối có **15 request trong 100,63 giây**, nhận 169 mục, hợp lệ 118, loại 51 và trùng 0. Lượt mới chỉ nằm ở staging.

| Phủ trên 118 SKU công bố | Số |
|---|---:|
| Tên tiếng Việt có ở nguồn | 49 |
| URL ảnh nguồn có mặt | 100 |
| URL ảnh thử HTTP trong migration thành công | 9/9 lấy mẫu |
| Thương hiệu, danh mục, quy cách | 95, 63, 52 |
| Giá tham chiếu VND trực tiếp khớp GTIN | 1 |
| Đủ điều kiện bán | 0 |

Giá quan sát có nguồn **99.000 VND** ngày 03/12/2026 cho GTIN **8076809513739**. Cửa hàng hiển thị chưa có giá bán cho SKU này. Chưa có chứng từ nhập thật, giá bán xác nhận hoặc feed đủ để đạt 500 SKU. Playwright đã decode ảnh trên chi tiết. [Quan sát giá](https://prices.openfoodfacts.org/api/v1/prices/371455)

## Chạy và xác minh

Chạy `.\start.ps1`, `.\stop.ps1`, `.\status.ps1` từ thư mục chính. Script local dò branch `feature/product-catalog`. `.\start.ps1 -MockTelegram` dùng cho regression. [Cửa hàng](http://127.0.0.1:4173/#/store) và [quản trị](http://127.0.0.1:4173/#/admin).

- PostgreSQL fixture có 25 test đạt, gồm API archive 404, trạng thái trống, duyệt/retire, lô import trùng, revision giá, kiểm soát quyền và checkout đồng thời. Bật lại mode archive chủ đích trong fixture đọc lại được SKU UCI, còn catalog retail giữ nguyên. TypeScript/Vite build đạt.
- SQL live sau chuyển đổi giữ nguyên 1.067.001 dòng UCI, 4 đơn, 6 khách sandbox và 32 báo cáo cũ. Retail có 118 SKU OFF công bố, không có khách, đơn, giá bán hoặc stock movement giả.
- Playwright Edge mở danh mục, lọc barcode, tải ảnh và dẫn giá, kiểm nút đặt giữ không xuất hiện, hỏi hỗ trợ, xem khung 390 px, đăng nhập quản trị và xem biểu mẫu giá/dữ liệu/báo cáo. Không tạo dữ liệu khách hàng test trên runtime vận hành.
- Master live trả 403 khi thiếu auth, xếp job khi đúng auth, tạo nháp VND, chặn gửi trước duyệt, gửi mock một lần rồi từ chối gửi lại. Không gửi Telegram thật trong phép kiểm.
