# Catalog Standardization · 09/12/2026

## Decision card và trạng thái

Khách cần nhận diện đúng hàng/biến thể trước khi chọn, quản lý catalog quyết định phát hành dữ liệu có nguồn. Persona và giá trị kinh doanh vẫn là giả thuyết; owner nghiệm thu là chủ dự án. Baseline là GTIN, HTTPX/SQL, đối chiếu nhãn và biên tập có bằng chứng; không dùng LLM hoặc thêm crawler/pipeline thứ hai.

Nhánh `feature/catalog-standardization` kế thừa `6be7690`. Nhánh đã được chuẩn bị ở `23a7916`, được xác minh là tổ tiên rồi fast-forward tới checkpoint đã nghiệm thu; giữ nguyên 27 dòng PROGRESS và output local có sẵn. Design System/release/main không đổi.

**Đang chờ duyệt lô metadata và giữ nguyên các giá DEMO gắn với revision mới.** Chưa công bố lô 40 SKU. Digest payload: `818e7b414fcce8c3c49bfbd451eb6a78bf2d60a3422000c01dfa0114aa2c5e5c`. Quality review nháp: `31b40ecf-4c54-495a-b1f0-6a0156bb4cc2`. Bảng chi tiết local: `output/catalog-standardization/PROPOSAL.md`; không commit manifest dữ liệu/ảnh/raw capture/credential.

DoD: profile cùng tập 118 SKU, ưu tiên 24 đang mua được; nguồn/GTIN, lịch sử revision, digest và approval có ràng buộc; kiểm TEST riêng, nguồn thật và Playwright; ghi số đo trước/sau, phần thiếu căn cứ; commit/push đúng nhánh và DEMO đúng HEAD. Không đổi giá theo nguồn web, tồn hoặc đơn vị sổ kho; không sửa LIVE/n8n/OpenClaw, không chuyển Storefront Redesign trước nghiệm thu.

## Profile mới và các lớp bằng chứng

Grain là một sản phẩm active/GTIN ở revision đang công bố. Số liệu public từ DEMO, không phải cửa hàng thật. 24 SKU mua được dựa trên giá/tồn mô phỏng hiện hữu; không coi là 24 SKU đủ dữ liệu vận hành LIVE.

| Trường thiếu | Toàn bộ 118, trước | Nhóm 24 mua được, trước |
|---|---:|---:|
| Tên Việt | 19 | 0 |
| Thương hiệu | 23 | 3 |
| Quy cách | 66 | 11 |
| Danh mục | 20 | 0 |
| Ảnh | 18 | 0 |
| Barcode | 0 | 0 |

118/118 GTIN đúng checksum, không trùng; 118/118 response mới khớp đúng mã yêu cầu. Đây là kiểm tra identity kỹ thuật, không chứng minh mọi tên/khối lượng của OFF chính xác. Đã đọc nhãn 38 SKU (24 ưu tiên, 14 SKU thiếu tên Việt); các trường không đọc được vẫn thiếu. Không có ground truth cho toàn bộ 118 SKU để công bố tỷ lệ accuracy tổng thể hoặc xác nhận của hãng.

Lô nháp, **chưa phải kết quả công bố**, dự kiến giảm trường thiếu toàn catalog: tên Việt19→5, brand23→18, quy cách66→59, danh mục20→15, ảnh vẫn18. Nhóm24 dự kiến giảm thiếu brand3→0 và quy cách11→6. Số này được tính trên payload đã kiểm; chỉ đo lại public API sau khi có phê duyệt mới gọi là kết quả trước/sau thực tế.

Đã tách ba lớp: raw source giữ tên/công ty/quantity gốc và thời điểm/hash; dữ liệu biên tập ghi delta, căn cứ nhãn, SHA ảnh và transform version; giá/tồn/đơn vị sổ kho vẫn ghi rõ DEMO. Metadata không tạo tồn, giá vốn, doanh số hay giá bán thực.

## Nguồn và đối chiếu

- [Open Food Facts API](https://openfoodfacts.github.io/openfoodfacts-server/api/) và [bulk lookup được tài liệu hóa](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/ref-cheatsheet/): dùng nguồn JSON được phép, exact GTIN, giới hạn trường và batch tối đa 28 mã. Metadata ODbL/DbCL, ảnh theo CC BY-SA; giữ attribution/link nguồn hiện hữu theo [hướng dẫn license](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/). Dữ liệu cộng đồng có thể sai/thiếu.
- Thông tin thực tế trên nhãn OFF được dùng cho tên/brand/quy cách. Giữ tên gốc, source_id và observed_at của revision cũ; nguồn mới/captured_at nằm trong quality_evidence. Không gán nhãn “được hãng xác nhận” cho biên tập.
- Aquafina 500 ml được đối chiếu thêm hồ sơ nhà sản xuất 009/SPVB/2021, nhãn GTIN 8934588063053 trong [bản công bố công khai](https://prod-cdn.pharmacity.io/e-com/attachments/product-notification/20250428112012-0-d8e3cecef96feba4b0249235f18d18b4.pdf). Chỉ dùng làm căn cứ facts; không lấy ảnh bán lẻ hoặc giá từ trang bán.
- Không dùng nguồn dữ liệu Trung Quốc hoặc host `.cn`, không crawl trang bán lẻ/iCheck, không ghép nguồn tương tự theo tên. OFF là nguồn toàn cầu được cấu hình; GTIN prefix hoặc chữ trên nhãn không tự xác định nơi sản xuất. Không tuyên bố đã loại hàng sản xuất Trung Quốc chỉ bằng prefix.

Ví dụ được kiểm: Promess có 1 l trên nhãn; Tea+ mã ngắn có 455 ml; Vinamilk không đường có 220 ml. Revive có barcode và “1 chai 500 ml” trên nhãn sau; ảnh số 1 cùng GTIN được chọn làm mặt trước, byte proof riêng. Cosy 135 g lấy đơn vị từ nhãn, không thêm g vào số trần 135 chỉ bằng suy đoán. 22 cl → 220 ml và 1 l → 1000 ml là quy đổi đơn vị đã có, không tính lại đơn vị kho.

Một source vẫn chỉ đặt tên bằng barcode, ảnh không đủ nhận diện: không đưa vào lô chuẩn hóa; collection approval cũng chặn trường hợp không có tên/nhãn. Không đưa lại ảnh mặt sau/mã vạch để tăng số đếm completeness. Những SKU thiếu ảnh/tên/quy cách chưa đủ nguồn tiếp tục để trống.

## Pipeline hiện có, checkpoint và approval

Tái sử dụng `CollectionRequest → queue → Collector.fetch/save_products → raw_pages/product_sources → catalog_proposals`, HTTPX, retry, event log và worker hiện có. Thêm barcodes/key tùy chọn cho đối chiếu catalog hiện hữu; không thêm schema, cron hoặc graph n8n mới. Contract n8n cũ chỉ truyền source vẫn giữ; contract service/role/idempotency được kiểm trên TEST, không gọi đó là execution n8n thật mới.

Hai job thật: ưu tiên `fd071e88-568e-4d40-a9c6-e5603a6bc05e`, phần còn lại `f5439c43-c1f2-4221-ab96-626fd4f90bdb`, đều ready. Tổng 6 request API: 5 response200, một503 được retry thành công theo policy cũ. 118 source proposal đã staging, không tự công bố. Không đo “tiết kiệm API” bằng số baseline chưa chạy.

Selection/UUID key lưu trong raw_pages cùng transaction queue. Replay cùng key/payload trả cùng run; khác payload409. Mỗi batch GTIN có checkpoint, resume không tải lại batch đã lưu; không nhận response lẫn GTIN khác. Không gọi Open Prices trong chế độ metadata, không tính giá từ web.

Chỉ chế độ GTIN mới được dùng cache byte proof cùng URL, còn hạn7ngày, giữ nguyên ngày kiểm. Luồng collection thông thường/verify-image vẫn GET mới. Hai job tái sử dụng100proof, GET/giải mã thêm1ứng viên; việc GET thành công không có nghĩa ảnh đúng mặt hàng/mặt trước. Các ảnh operator đọc nhãn được giữ riêng với SHA, không ghi thời điểm kiểm cũ thành mới.

Lô metadata dùng lại `quality_reviews`, `save_revision` và `publish_release`. Mặc định SKU đã có giá vẫn bị chặn như cũ. Chế độ chuẩn bị nháp có giá chỉ cho DEMO/TEST, không công bố. Phê duyệt phải chỉ rõ giữ các giá DEMO trong payload; manifest khóa revision digest, base published_version, mã giá/số tiền/phiên bản và fingerprint toàn lịch sử giá. Giá/revision thay đổi →409; lỗi giữa lô rollback toàn bộ; duyệt lại không thêm revision/price.

23 trong40SKU có giá DEMO cần duyệt giữ nguyên số tiền, bằng cơ chế approve_price hiện có, không tự mang approval sang version khác. Nếu được duyệt, sẽ thêm23bản phê duyệt gắn revision mới, giữ24bản lịch sử; không phải23giá mới lấy từ internet. Các số tiền/tồn/đơn cũ bất biến. Đơn cũ giữ snapshot, không được tính lại.

## Kiểm chứng và kết quả hiện tại

- PostgreSQL TEST riêng: **49 passed / 61,63 giây** ở lượt cuối, `output/catalog-standardization/tests.log`. Bao phủ normalize, request identity, source/cache, idempotency/resume, role/service, digest, stale price/revision, approval, rollback lỗi giữa lô và checkout/payment. Fixture HTTP/ảnh là mock; không coi dữ liệu fixture là hàng hóa thực. Lượt đầu có3FAIL đã sửa (giữ guard legacy, cache chỉ ở targeted, fingerprint lịch sử giá), không gọi các lượt lỗi là PASS. Không chạy lại toàn bộ backend vì đã chọn7file có contract bị ảnh hưởng.
- Playwright trước duyệt: 32/32 PASS, 24 trang sản phẩm mua được có ảnh decode được, GTIN/search đúng sản phẩm, desktop1440 và mobile320/390/414/480 không tràn. Admin thấy revision mới ở nháp, public còn revision cũ. Không pageerror/business write; chỉ tạo staff session,401 trước login được tách riêng.
- Đã stage40revision: retail.products118, revisions277 (trước237), sale_prices24, stock_movements48, orders10. Public catalog/name/price/stock vẫn khớp trước; chưa gọi đây là số liệu sau công bố. Không sửa database LIVE để lấy bằng chứng.
- Backup DEMO trước ghi nháp được giữ ngoài Git; SHA `42a35139c7627887d31a2ce6ae40de598f6ce658492e70d93298c252dab78580`. Restore vào `retailops_test_catalog_restore_20261209` khớp118products/237revision/24giá/10đơn. Không restore hoặc xóa dữ liệu gốc.

## Runbook và handoff

Từ môi trường đã cấu hình PG loopback/DEMO hoặc TEST, dùng venv hiện hữu:

```powershell
python -m retailops.store.catalog_standardization profile --output output/catalog-standardization/profile.json
python -m retailops.store.catalog_standardization plan --run <priority-run> --run <remaining-run> --annotations <local-annotations.json> --output <local-plan.json>
# catalog_quality.stage() nhận plan['proposals']; include_priced_demo chỉ tạo nháp.
# catalog_quality.approve() luôn cần đúng review/digest; preserve_demo_prices chỉ dùng sau duyệt riêng.
node qa/catalog-standardization.mjs --before
# Sau duyệt: node qa/catalog-standardization.mjs
```

Không commit raw/proposal/ảnh/backup/credential/skill. Tài liệu và mã transform có thể commit; tiền/stock unit trong nguồn mô phỏng không được đổi thành chứng từ thật. Mục tiêu 500SKU/95% theo feed được phép trong roadmap vẫn chưa đạt; milestone này chuẩn hóa118SKU hiện hữu, không mở rộng số lượng để làm đẹp metric. Chưa Storefront Redesign.

## Runtime bàn giao phần kỹ thuật

Code pipeline đã push `eb81edc` trên `feature/catalog-standardization`; DEMO loopback4180 chạy đúng commit này trước commit tài liệu/QA tiếp theo. TypeScript và Vite build đạt; warning main chunk590,48kB còn như checkpoint trước. Runtime mới đạt32 kiểm tra giao diện; kiểm tra replay đầu bị chặn vì harness thiếu header X-RetailOps-Action, đã sửa harness và chạy lại. Lượt cuối33/33PASS,0error/business write; replay trả đúng job cũ, không thêm job/API nguồn. Kết quả/digest/runtime ở output/catalog-standardization; lô40SKU vẫn pending, không tự công bố.
