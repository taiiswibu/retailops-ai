# Day 4.1 · Catalog mở và thu thập dữ liệu

## Quyết định nghiệp vụ

Các vai trò và nhu cầu dưới đây là giả định của demo.

| Người dùng | Quyết định | Dữ liệu và giới hạn | Tiêu chí và chủ sở hữu |
|---|---|---|---|
| Khách và nhân viên hỗ trợ | Tìm đúng sản phẩm bằng tên, thương hiệu hoặc barcode, xem giá nếu có. | Dữ liệu nhãn và ảnh từ Open Food Facts, giá quan sát từ Open Prices. Chất lượng tiếng Việt, brand và quy cách khác nhau theo sản phẩm. | Chọn đúng mã và nguồn, hiển thị trường thiếu. Hỗ trợ kiểm tra câu trả lời bằng liên kết dẫn nguồn. |
| Quản lý catalog | Duyệt phát hành sau khi xem độ phủ, mẫu nguồn, số mục mới hoặc thay đổi. | Từng job có raw snapshot dạng JSON đã chọn trường, SHA-256 và bản ghi staging. | Admin đối chiếu 30 sản phẩm hoặc toàn bộ khi ít hơn. Quản lý ở quyền Manager có thể xem trước. |
| Quản lý và Admin | Xem giá có đủ căn cứ để so sánh và xác định job cần tiếp tục. | Giá VND theo barcode, ngày và thị trường VN. Số quan sát hiện tại quá ít để suy ra xu hướng. | Dùng lịch sử quan sát, xem mã lỗi và checkpoint. Quyết định bổ sung nguồn sau khi xác minh quyền. |

Baseline là HTTP JSON, chuẩn hóa có quy tắc, SQL và local Support Agent. Không gửi dữ liệu khách hàng đến nguồn ngoài. Ưu tiên giá quan sát có nguồn trong 90 ngày cho checkout demo. Dữ liệu nhãn, giá và ảnh không đủ để suy ra tồn kho, doanh số hoặc tính đại lý.

## Khảo sát nguồn và công cụ

| Nguồn | Điều kiện và kết quả |
|---|---|
| [Open Food Facts API](https://openfoodfacts.github.io/openfoodfacts-server/api/) | Khi soát, API có 1.747 kết quả gắn thị trường Việt Nam. Dùng endpoint JSON công bố cho ứng dụng, User-Agent ghi tên và repository. API search giới hạn 10 request/phút. `robots.txt` chặn các tuyến dành cho crawler, trong đó có `/api`, nên không dùng web crawler hay browser automation để thu trang OFF. Quyền sử dụng dữ liệu ODbL và ảnh CC BY-SA lấy từ hướng dẫn tích hợp chính thức. [Giấy phép](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/) |
| [Open Prices](https://openfoodfacts.github.io/open-prices/guides/data/) | API cho đọc công khai, dữ liệu ODbL. Kiểm tra định dạng bản ghi, thị trường Việt Nam và VND trước khi ghép chính xác barcode. Bỏ thông tin tác giả, tài khoản và chứng từ khỏi raw storage của app. |
| [Open Beauty Facts](https://github.com/openfoodfacts/openbeautyfacts) và [Open Products Facts](https://github.com/openfoodfacts/openfoodfacts-server/blob/main/docs/api/tutorials/scanning-cosmetics-pet-food-and-other-products.md) | Có dữ liệu cho mỹ phẩm và mặt hàng khác. Chưa kiểm định độ phủ ảnh, tiếng Việt và quan sát giá cho các nhóm này. |
| [Bách Hóa Xanh](https://www.bachhoaxanh.com/privacy-policy-app.html), [WinMart](https://winmart.vn/info/privacy-policy), [Co.op Online](https://cooponline.vn/quy-che-hoat-dong) | robots.txt của ba domain trả HTTP 200. Chưa xác nhận feed hoặc quyền phát hành lại ảnh và danh mục theo các trang đã khảo sát. Không thu thập trang sản phẩm. Feed cấp phép cho RetailOps chưa có. |

| Repository | License, môi trường và quyết định |
|---|---|
| [awesome-ai-web-scraping](https://github.com/h4ckf0r0day/awesome-ai-web-scraping) | Danh sách CC0-1.0 để đối chiếu kiến trúc. Không cần runtime. |
| [Browser Use](https://github.com/browser-use/browser-use) | MIT, Python 3.11+, điều khiển trình duyệt qua CDP và dùng LLM cho tác vụ agent. Hai API đã có JSON cấu trúc nên không cài. |
| [ScrapeGraphAI](https://github.com/scrapegraphai/scrapegraph-ai) | MIT, Python với graph trích xuất và cấu hình model local hoặc provider, có phương án hosted riêng. Trường dữ liệu đã có kiểu rõ nên không cài. |
| [Firecrawl](https://github.com/firecrawl/firecrawl) | AGPL-3.0. Self-host cần vận hành bộ ứng dụng và dịch vụ hỗ trợ. JSON API trực tiếp có ít thành phần hơn cho pilot. [Self-host](https://docs.firecrawl.dev/contributing/self-host) |
| [Crawl4AI](https://github.com/unclecode/crawl4AI) | Apache-2.0. Hỗ trợ Python hoặc Docker, bản Python dùng trình duyệt với Playwright. Là lựa chọn HTML local khi có nguồn cho phép, sau khi xem feed/API và JSON-LD. Pilot dùng `httpx` đã pin cùng Playwright để kiểm thử ứng dụng, chưa cài Crawl4AI. [Cài đặt local](https://docs.crawl4ai.com/core/installation/) |

## Luồng dữ liệu và vận hành

1. Admin bấm **Chạy thu thập**, hoặc gọi webhook có Header Auth `POST /webhook/retailops-master-catalog` trên Master. Master trả ID job đang xếp hàng. Lịch của nhánh catalog được thêm ở trạng thái **disabled**.
2. FastAPI lấy khóa advisory PostgreSQL, chạy một job mỗi lần và lấy tối đa sáu trang sản phẩm 28 mục. Giá VND lấy theo các trang API với giới hạn năm trang. HTTP chỉ dùng host và đường dẫn đã định, TLS, không follow redirect, timeout 8 giây, tối đa ba lần thử với backoff và ngắt khi gặp lỗi quyền hoặc `Retry-After` quá giới hạn. Khoảng cách request tối thiểu bảy giây trong job.
3. Mỗi trang sản phẩm commit raw đã lọc trường, SHA-256, kết quả chuẩn hóa, số mục lỗi/trùng và checkpoint cùng một transaction. Khi chạy lại, tiếp tục từ checkpoint và dùng trang giá đã cache nếu có. GTIN qua checksum, trùng theo barcode trong nguồn. Bản mới so sánh hash với bản đang chạy để ghi nhận số mục thêm và đổi. Hash là của tập trường đã chọn, không phải toàn bộ record upstream.
4. Admin xem kết quả, mở mẫu, xác nhận số mục đối chiếu và phát hành. Worker không có quyền publish. Phát hành đổi con trỏ catalog, giữ cả các bản đã duyệt và UCI. **Quay về UCI** đổi con trỏ; có thể phát hành lại bản đã duyệt từ lịch sử. Cột VND riêng giữ tên, tiền và tổng của đơn thử sau khi thay giá hoặc rollback. Dashboard tính GBP/VND riêng.
5. Catalog hiển thị ảnh nếu URL và barcode khớp, dùng tên Việt có sẵn rồi đến tên gốc. Trang chi tiết dẫn nguồn sản phẩm, ảnh và giá riêng. Giá không có quan sát đủ mới thì chỉ xem. Lịch sử giá công khai theo từng barcode và chỉ lấy quan sát đã phát hành. Support Agent dùng cùng catalog, tra được tên, thương hiệu, quy cách và ngân sách VND từ dữ liệu hiện có.

Dữ liệu nguồn mở nằm ở schema `open_catalog`. Lịch sử UCI và đơn sandbox vẫn ở các schema cũ. Bản công khai có thể đọc phân trang từ `/api/v1/commerce/catalog/open-data` theo ID bản đã phát hành. Dữ liệu dẫn xuất trong export giữ ODbL-1.0. Ảnh gốc dẫn về nguồn và ghi CC BY-SA. Repository không chứa dump, ảnh sản phẩm hay dữ liệu thu hàng loạt.

## Pilot và kiểm thử

| Chỉ số | Kết quả |
|---|---:|
| Tổng mục sản phẩm nguồn / hợp lệ / bị loại / trùng trong run | 169 / 118 / 51 / 0 |
| Tỷ lệ hợp lệ trên mục đã nhận | 69,8% |
| Có URL ảnh khớp mẫu nguồn và barcode | 100/118 |
| Có trường tên tiếng Việt / brand / danh mục ánh xạ / quy cách | 49 / 95 / 63 / 52 trên 118 |
| VND từ Open Prices / ghép đúng GTIN trong catalog | 4 / 1 |
| Request và thời gian job pilot, gồm khoảng cách và retry | 14 request / 92,06 giây |
| Mẫu so với payload gốc đã chụp / ảnh trả HTTP image / giá đối chiếu API live | 30 / 10 / 1 |

Quan sát dùng cho checkout là **99.000 VND** của barcode `8076809513739`, ngày **03/12/2026**, giá trước giảm ghi nhận **115.000 VND**. Đây là quan sát ở một địa điểm và ngày, không đại diện giá thị trường hiện tại. [Bản ghi Open Prices](https://prices.openfoodfacts.org/api/v1/prices/371455)

- Thử lấy lại trang gốc độc lập gặp HTTP 503. Kiểm tra 30 mục dùng payload gốc đã lưu khi thu thập, kiểm SHA và trường liên quan. Kiểm tra mạng độc lập với 10 URL ảnh và API của sản phẩm có giá cùng bản ghi giá.
- Master thiếu auth trả HTTP 403. Lượt đủ auth trả HTTP 200 và JSON `queued` có ID. Job gặp lỗi 503 ở lần đầu. Tiếp tục cùng ID thành công với 169 mục, 0 sản phẩm mới và 0 thay đổi so với bản đã công bố. Bản chạy lại nằm ở staging. Master Day 3 vẫn tạo ba bản nháp và gửi đúng một lần sau duyệt với Telegram mock.
- PostgreSQL fixture có **23 test đạt** với pytest cho hồi quy Day 1–4, checksum, redirect, retry, resume, công bố, giá và tiền tệ, hỗ trợ và rollback. Đối soát dữ liệu UCI thật giữ 1.067.001 dòng hợp lệ, 370 dòng loại, khớp 5 KPI ở hai lát cắt và khớp RFM. `npm run check`, `npm run build` và `pip check` đạt.
- Playwright Edge tải ảnh sản phẩm, lọc barcode/giá VND, mở nguồn, lập đơn demo 99.000 VND và nhận câu trả lời có dẫn chứng. Khu quản trị hiển thị nguồn, số liệu thật và mẫu đối chiếu. Ảnh kiểm thử lưu local ở `output/playwright/day41-*.png`.
- Không gọi LLM hoặc dịch vụ trả phí. Chưa mở rộng vượt pilot vì chỉ một sản phẩm có giá VND khớp và tên Việt còn thiếu. Chưa bật schedule, semantic enrichment hoặc phân tích xu hướng giá. Chưa đo giá trị với khách hàng thật.

## Chạy local và kiến thức phỏng vấn

Từ thư mục chính chạy `.\start.ps1`, `.\status.ps1` và `.\stop.ps1`. Ba script tìm worktree `feature/day4-real-data` trên máy đã cấu hình và nằm ngoài Git. Dùng `.\start.ps1 -MockTelegram` khi kiểm tra gửi báo cáo. Mở **Nhân viên → Dữ liệu sản phẩm** để xem job, chạy thủ công, duyệt hoặc rollback. Sau khi kiểm thử, Storefront local mặc định dùng bản nguồn mở đã duyệt.

Khi phỏng vấn, giải thích khác nhau giữa provenance và quyền tái sử dụng, giữa checkpoint và in-flight request, giữa GTIN match và tên giống nhau, và giữa giá quan sát với giá hiện hành. Trình bày cách giữ approval tách khỏi worker và tại sao giá đơn được chốt ở cấp dòng hàng.
