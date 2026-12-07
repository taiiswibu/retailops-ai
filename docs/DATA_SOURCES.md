# Nguồn catalog và cổng chất lượng

07/12/2026: [pipeline DEMO có chọn nguồn, kiểm ảnh, staging và duyệt digest](DATA_AUTOMATION.md); số đo thật và giới hạn nằm trong báo cáo này. Không thay ngưỡng độ phủ của catalog đầy đủ bên dưới.

Cập nhật 07/12/2026: [kiểm tra toàn bộ 118 SKU, nguồn khảo sát, số đo trước/sau và giới hạn](CATALOG_QUALITY.md). Các số pilot bên dưới giữ làm bằng chứng lịch sử.

## Quyết định và bằng chứng

Ưu tiên feed được cấp phép của nhà cung cấp có SKU/GTIN, tên Việt, ảnh có quyền dùng, giá VND, ngày hiệu lực và điều khoản lưu/hiển thị. Chưa có feed hoặc điều khoản phân phối xác nhận cho RetailOps. Các website bán lẻ Việt Nam từng khảo sát chưa có bằng chứng quyền phát hành lại hình ảnh và catalog. Không cào trang bán lẻ. Nếu nguồn cấp quyền HTML nhưng không có feed, ưu tiên JSON-LD rồi mới xem Crawl4AI/Playwright, tôn trọng robots, rate limit và hàng rào truy cập.

| Nguồn | Đủ dùng cho | Hạn chế và quyết định |
|---|---|---|
| [Open Food Facts](https://openfoodfacts.github.io/openfoodfacts-server/api/) | Pilot metadata và ảnh nhãn. ODbL với database và CC BY-SA đối với ảnh theo hướng dẫn chính thức. | API JSON công bố dùng User-Agent định danh. Robots chặn crawler trang. Tên Việt và ảnh còn thiếu. Dữ liệu mở có giấy phép riêng, chỉ xuất bản qua bản đã duyệt. |
| [Open Prices](https://openfoodfacts.github.io/open-prices/guides/data/) | Giá quan sát cộng đồng theo barcode/địa điểm/ngày, ODbL. | Đọc lại API ngày 05/12/2026, có 4 quan sát currency VND. Bản pilot ghép một GTIN đúng và market VN. Giá quan sát không tự thành giá bán. |
| Feed nhà cung cấp hoặc nhà bán lẻ có hợp đồng | Nguồn ưu tiên để đạt độ phủ tên Việt, ảnh và giá cho cửa hàng. | Yêu cầu mẫu CSV/API với điều khoản phân phối, phạm vi ảnh, giá/khuyến mại và lịch cập nhật. Chưa có đối tác cung cấp. |
| [Danh sách API Cục An toàn thực phẩm](https://thongtinattp.vfa.gov.vn/app/POPENAPILIST) | Có thể bổ trợ xác minh hồ sơ thực phẩm nếu truy cập và quyền phù hợp. | Danh sách công bố dịch vụ hành chính. Chưa xác minh dataset catalog có ảnh và giá, không dùng để lấp thiếu. |

Công cụ đã được khảo sát theo [báo cáo pilot](DAY4_REAL_DATA.md#khảo-sát-nguồn-và-công-cụ): Awesome AI Web Scraping là chỉ mục, Browser Use là agent trình duyệt, ScrapeGraphAI có graph trích xuất, Firecrawl cần dịch vụ riêng và Crawl4AI hỗ trợ HTML local. Hai nguồn đang dùng có JSON cấu trúc nên giữ HTTPX có sẵn và Playwright chỉ kiểm thử giao diện. Chưa cài crawler hay dịch vụ mới.

## Pilot đã thực hiện và gate cho catalog đầy đủ

| Tiêu chí | Pilot kiểm tra lại | Mục tiêu phát hành |
|---|---:|---:|
| Sản phẩm thực | 118 từ 169 mục, 51 loại | ≥ 500 nếu nguồn cho phép |
| Tên Việt do nguồn cung cấp | 49/118, 41,5% | ≥ 95% |
| Ảnh tải được | 100/118 có URL đúng cấu trúc/GTIN, 10/10 URL lấy mẫu trả image HTTP | ≥ 95% kiểm HTTP trên cả bản |
| Giá tham chiếu có nguồn | 1/118, 0,8% | ≥ 95%, đúng quy cách và market |
| Provenance và trùng | 118/118 có bản ghi nguồn, 0 trùng theo job | 100% có nguồn và quyền, 0 trùng |

PostgreSQL giữ pilot đã công bố và lần chạy lại ở staging. Pilot có 14 request trong 92,06 giây. Bằng chứng gốc gồm đối chiếu 30 mẫu theo payload gốc, 10 URL ảnh và giá/GTIN đối chiếu dịch vụ live. [Chi tiết pilot](DAY4_REAL_DATA.md#pilot-và-kiểm-thử)

**Blocker catalog vận hành.** chưa có nguồn được cấp quyền đủ để đạt cả bốn ngưỡng độ phủ. Không mở rộng số lượng chỉ bằng GTIN thiếu giá. Owner là quản lý catalog. Gate mở khi nhận feed đủ quyền hoặc kết hợp nguồn tương thích, đối soát tối thiểu 30 mẫu và kiểm toàn tập về provenance, uniqueness, ảnh và cặp giá/GTIN.

```mermaid
flowchart LR
  Source["Feed or documented API"] --> Connect["Allowlist and rate limit"]
  Connect --> Raw["Raw fields and SHA"]
  Raw --> Normalize["Normalize GTIN, name, category and package"]
  Normalize --> Gate{"Data quality"}
  Gate -->|"reject or retry"| ReviewLog["Quarantine and run log"]
  Gate -->|"valid"| Stage["Staging release"]
  Stage --> Approve{"Admin review"}
  Approve -->|"approved"| Reference["Reference release"]
  Reference -. "verified mapping" .-> SKU["Store SKU"]
  Operator["Store manager"] --> Sale["Approved selling price"]
  Receipt["Supplier receipt"] --> Cost["Cost and stock movement"]
  Sale --> SKU
```

Từ điển trường gồm SKU/store, source ID và GTIN, tên Việt/tên gốc, brand, cây danh mục, quy cách, ảnh/mô tả, license và attribution, giá tham chiếu/currency/địa điểm/ngày, thời điểm lấy và SHA. Không gán SKU khi mapping không chắc chắn. Tách ODbL khỏi dữ liệu nội bộ nếu điều kiện dùng yêu cầu, giữ export và attribution cho bản phát hành.
