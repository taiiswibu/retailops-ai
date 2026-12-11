# Catalog LIVE · kiểm tra và cập nhật 11/12/2026

## Phạm vi và cổng nghiệm thu

Người dùng: chủ cửa hàng/Admin cần catalog đúng sản phẩm và giá tham chiếu có URL trước khi tự duyệt giá bán. Baseline đơn giản: exact barcode + quy cách + nhãn/nguồn + ngày; không suy diễn giá vốn, giá bán hoặc tồn kho. Chỉ tiêu: số SKU có giá tham chiếu, ảnh tải được, quy cách, tên Việt, thương hiệu, danh mục; guardrail: sale price/stock/order bất biến, không dùng nguồn Trung Quốc/giá DEMO, lịch n8n tắt. Cổng nghiệm thu cuối: API LIVE và Storefront phản ánh bản đã công bố; giá bán vẫn cần Admin duyệt riêng.

| Chỉ tiêu API LIVE | Trước | Sau đợt ghi LIVE | Trạng thái |
| --- | ---: | ---: | --- |
| Sản phẩm | 118 | 118 | Không đổi |
| Giá tham chiếu VND | 1 | 34 | 33 URL Genshai cùng barcode/quy cách/thương hiệu đã công bố |
| Giá bán duyệt | 0 | 0 | Chờ Admin quyết định, không tự suy từ giá tham chiếu |
| Có ảnh | 100 | 100 | 100/100 URL tải và giải mã được; SHA trùng bản lưu |
| Có quy cách | 52 | 59 | 7 nhãn có đơn vị từ review cũ được công bố |
| Có tên Việt | 99 | 112 | 13 nhãn được công bố |
| Có thương hiệu | 95 | 100 | 5 bổ sung |
| Có danh mục | 98 | 101 | 3 bổ sung |
| Có tồn / đặt được | 0 / 0 | 0 / 0 | Đúng cổng bán hàng; không tạo tồn giả |

Đo sau qua `GET /api/v1/store/products?limit=100&offset=0` và `offset=100` trên `127.0.0.1:8000`, cả hai HTTP 200. Mẫu `8934637011523` trả tham chiếu 14.200 VND và URL Genshai; `8934673101097` trả 11.800 VND. Giá bán cả hai `null`. 35 metadata revisions công bố trong review `eab8e17e-4b70-4964-a581-e9c88edd6fef`; 33 price reference revisions công bố riêng. Bản sao lưu catalog trước hai lượt ở `output/live-catalog-audit/*.dump`, ngoài Git; chưa thử restore.

## Nguồn và phương pháp

- Open Food Facts/Open Prices: dữ liệu OFF dùng ODbL, yêu cầu ghi nguồn và share-alike. Staging có 592 bản ghi sản phẩm cho 118 GTIN, nhưng chỉ 6 quan sát giá của 1 GTIN; không coi số bản ghi lặp là độ phủ mới. [Điều kiện API OFF](https://support.openfoodfacts.org/help/en-gb/12-api-data-reuse/94-are-there-conditions-to-use-the-api), [Open Prices API](https://openfoodfacts.github.io/documentation/docs/Open-prices/prices/prices_retrieve/).
- [Genshai](https://genshai.com.vn/products/8934637011523): kiểm `robots.txt` và [điều khoản công khai](https://genshai.com.vn/pages/dieu-khoan-dich-vu) trước khi truy cập. Thu thập 116 GTIN còn thiếu giá, có giới hạn tốc độ; chỉ lưu fact giá, URL, thời điểm, SHA trang, tên/brand/quy cách để kiểm, không lưu HTML/ảnh nhà bán lẻ. 49 ứng viên, 45 không có trang, 17 variant/handle sai GTIN, 5 thiếu/lệch quy cách; 33/49 ứng viên qua cổng brand và revision LIVE, 16 giữ lại. Giá là quan sát tại thời điểm thu thập, không phải giá vốn, giá bán hay cam kết giá hiện hành. Điều khoản không công bố giấy phép tái phân phối toàn bộ database; không xuất bản dữ liệu thô.
- [Cá Buồm](https://cabuom.com/en/terms/) có giá cùng barcode nhưng điều khoản cấm tải hàng loạt/sao chép database, nên không dùng cho crawler. Đi Chợ/DuLieu.dev có API thương mại hoặc điều kiện quyền chưa xác nhận; không dùng làm nguồn tự động. Crawl4AI/Firecrawl/Browser Use/ScrapeGraphAI không giúp vượt cổng barcode, quyền sử dụng hay chứng từ; HTTPX hiện đủ cho trang cấu trúc rõ.
- 40 đề xuất metadata cũ: 35 có đọc nhãn + ảnh cùng URL/SHA hiện hành + phiên bản LIVE khớp được công bố; loại Milo chưa đủ chứng thực, 1 sản phẩm Trung Quốc và 3 nhãn thiếu chứng thực. Không chuyển price binding từ DEMO. 18 ảnh thiếu: staging chỉ có 1 URL mới cho GTIN `4901313216347` nhưng là mặt sau, không dùng làm đại diện. Ba giá trị quy cách staging mới chỉ có số, không suy đơn vị. OFF API trả HTTP 503 khi tra lại lô ảnh thiếu trong lượt này.

## Kiểm thử và giới hạn

- `scripts/test_suite.py` trên TEST mới: **174 passed**, 265,03 giây (toàn bộ suite tại checkpoint metadata). Source VN mới: `-k vn_retail` trên TEST mới **3 passed, 174 deselected**; gồm exact GTIN, 429 stop, service queue, lưu price observation và proposal mà không ghi sale price. Hồi quy automation/catalog trên TEST khác: **32 passed, 145 deselected**, 33,44 giây. `npm run check`, `npm run build`, `compileall`, `git diff --check`: PASS.
- **n8n runtime:** export cho thấy Master thật đang chạy **75 node**, trong khi `workflows/MASTER.json` có 86 node và credential binding khác. Giữ nguyên ID `RetailOpsDay3Master`, 75 node, ba credential hiện hành, mọi schedule tắt; chỉ vá hai node catalog (HTTP job + chú thích), import và publish lại, không tạo workflow mới. Lần đầu trên graph cũ trả job `dafe4039-...` với source `both` rồi lỗi `off_retry_exhausted` vì OFF HTTP 503; không tác động business. Lần sau webhook trả job `2072f006-3753-4ac3-abeb-99b8c7aad3ec` với `source=vn`, trạng thái **ready**, 119 request gồm robots, 118 raw page fact, 55 trang cấu trúc ứng viên, 34 quan sát giá qua cổng, 21 ứng viên bị loại, 118 proposal `pending`. `retail.sale_prices=0`, tồn khả dụng `0`, đơn hàng `0`. Dữ liệu staging này không tự công bố; không đếm 34 observation là 34 SKU có giá mới (34 giá tham chiếu LIVE là lượt duyệt riêng trước đó). Bản export runtime trước/sau và JSON patch nằm ngoài Git trong `output/live-catalog-audit/` để có đường rollback. Graph 86 node trong repo chưa được nghiệm thu trên runtime hiện hành.
- **Storefront đọc LIVE:** Playwright CLI mở `127.0.0.1:4173/#/store`, tìm GTIN `8934637011523`, vào trang chi tiết, mở nguồn; thấy tên Việt, Cholimex, `270 g`, giá tham chiếu **14.200 ₫** ngày 11/12/2026 với URL Genshai. “Chưa có giá bán” và nút giỏ hàng bị khóa đúng cổng. Snapshot `output`/`.playwright-cli` chỉ ở local, ngoài Git.
- Mỗi SKU và lý do thiếu nằm trong `output/live-catalog-audit/blockers-by-sku.csv` (local, ngoài Git); chứng cứ nguồn ở `genshai-evidence.json`, ảnh ở `per-sku.json`. Owner xử lý các mục sai barcode/quy cách: Admin catalog; nguồn giá khác/quyền dùng ảnh: chủ dự án hoặc nhà cung cấp. Không khẳng định 118 sản phẩm đã sẵn sàng bán; 84 thiếu giá tham chiếu, 18 thiếu ảnh, 59 thiếu quy cách, 0 giá bán duyệt và 0 tồn có chứng từ.
