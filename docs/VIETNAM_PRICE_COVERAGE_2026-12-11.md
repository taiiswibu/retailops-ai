# Giá bán lẻ Việt Nam · 11/12/2026

**Cập nhật 12/12/2026:** runtime đã phục hồi, full regression PostgreSQL 189 PASS tại cổng publication. Chủ dự án đã phê duyệt đúng digest lô 46; backup/restore mới đạt rồi công bố LIVE thành công: **94 giá tham chiếu/99 quy cách/48 giá bán**, SQL/API khớp 118 SKU. Mọi revision cũ và giá/tồn/đơn được bảo toàn. Có thêm 4 hồ sơ riêng đã đạt TEST; lô kết hợp 50 đạt 98 reference/99 package trên TEST, chưa được công bố cả lô này. [Bằng chứng, owner, nháp Admin và bảng nghiệm thu mới](SYSTEM_ACCEPTANCE_2026-12-12.md). Các phần bên dưới giữ nguyên checkpoint ngày 11/12, không phải trạng thái hiện tại.

## Quyết định và trạng thái

Ưu tiên của chủ dự án là hoàn thiện giá cho 118 SKU, tạm dừng mở rộng chức năng khác. Admin catalog cần giá tham chiếu đúng mặt hàng/đơn vị; Admin giá quyết định giá bán qua preview lô hiện có. Baseline dùng HTTPX, PostgreSQL, GTIN, đối chiếu tên thương mại/nhãn và review thủ công. Không dùng LLM để tạo giá, chia giá thùng hoặc suy tồn/lợi nhuận.

**Chưa cập nhật LIVE trong đợt này.** Đã hoàn thiện hồ sơ 46 SKU/65 observation và 23 quy cách còn thiếu. Lô trước đó 44 SKU đã công bố thật trên database TEST khôi phục từ backup. Khi kiểm chứng lô cuối 46 SKU và chạy hồi quy đầy đủ, ổ C gần hết dung lượng và Docker/PostgreSQL bị treo. Cổng TEST cuối, LIVE publication và API/browser sau publication còn chờ runtime phục hồi. Không được coi hồ sơ đã chuẩn bị là giá LIVE.

| Chỉ tiêu | LIVE trước / lần đo gần nhất | TEST đã kiểm chứng: lô44 | Hồ sơ lô cuối46, chưa công bố LIVE |
|---|---:|---:|---:|
| Tổng SKU | 118 | 118 | Giữ118 |
| Giá tham chiếu | 48 | 92 | Đủ bằng chứng đề xuất94; còn24 |
| Giá bán đã duyệt | 48 | 48 | Giữ48; nháp mới46 chờ Admin |
| Quy cách | 76 | 97 | Đề xuất99; thêm23, sửa2 |
| Có tồn đủ điều kiện / có thể đặt | 0 / 0 | 0 / 0 | Không tạo tồn |
| Ảnh / tên Việt / thương hiệu / danh mục | 102 / 115 / 115 / 113 | Giữ nguyên | Không ép đủ dữ liệu |

Các metric là độ phủ catalog kỹ thuật, chưa phải hiệu quả cửa hàng thật. Owner: người vận hành runtime đối với dung lượng/Docker; Admin catalog đối với bằng chứng/đơn vị; Admin giá đối với giá bán. Thời gian quan sát từng nguồn nằm trong artifact, UTC kèm offset; giao diện/nghiệp vụ dùng múi giờ Việt Nam.

## Nguồn và cách chọn giá

Đã tìm exact GTIN cho 70 SKU thiếu giá, rồi mở rộng tên Việt, tên thương mại, thương hiệu và quy cách. Các SKU còn thiếu có đợt tìm theo tên riêng lưu trong `remaining-name-searches.json`. Bách Hóa Xanh, WinMart, Co.op, LOTTE, AEON, GO!, Genshai, nhà sản xuất và các nhà bán lẻ khác là nguồn khảo sát; không mặc định là nguồn được phép crawl.

Lô46 chọn24 giá LOTTE, 6 Minh Cầu, 3 Satra, 3 7-Eleven, 4 Prolife, 3 LSPlace, 1 Sato, 1 Sakura, 1 Tèobokki. Nhiều observation cho cùng SKU được lưu riêng, không lấy trung bình hoặc chọn giá thấp nhất. Thứ tự ưu tiên được ghi trong `source-use-review.json`; ưu tiên đơn vị bán rõ ràng, giá thường được hiển thị và xác minh độc lập nếu có, sau đó mới dùng giá hiện hiển thị với nhãn khuyến mại phù hợp. Mỗi URL LOTTE chứa khu vực cụ thể; đây không phải cam kết một mức giá toàn quốc.

LOTTE: `price.VND.default` là giá hiện tại, `price.VND.price` là giá thường. Adapter đối chiếu JSON-LD, SSR SKU và cả giá hiển thị. Lưu riêng giá hiện tại/giá thường/khuyến mại, không đảo hai trường. LSPlace và 7-Eleven có mã nội bộ khác GTIN; chỉ nhận khi GTIN được ghi nhãn rõ và giá biến thể được xác minh. Minh Cầu/Satra cần mã sản phẩm và giá VND/đơn vị ngay trong khối sản phẩm. Hai schema trùng của Tèobokki chỉ hợp nhất khi tên, GTIN, một offer, currency và giá hiển thị cùng khớp.

Open Prices được truy vấn lại thật: HTTP200, tổng4 observation VND, không trùng 70 SKU đang thiếu. Không lấy giá nước ngoài đổi tỷ giá. Website tổng hợp chỉ dùng tìm đường dẫn nguồn chính; không dùng giá tổng hợp làm evidence publication.

Robots và tài liệu điều khoản được lưu kèm thời điểm/SHA. HTTP200/robots cho phép không phải giấy phép tái sử dụng. Phạm vi hồ sơ là observation sự kiện giá/định danh có giới hạn, không sao chép ảnh, mô tả hay phân phối lại database nhà bán lẻ, không khẳng định có open licence. Một số nguồn chỉ công khai chính sách giao dịch/bảo mật; thu thập định kỳ cần đánh giá/quyền riêng. Co.op không được đưa vào lô do điều khoản tái sử dụng hạn chế; collector AEON dừng ở403. Không vượt CAPTCHA/cổng tuổi/xác thực/rate limit. Redirect chỉ cùng host, kiểm robots trước mỗi đích.

## Quy cách và chống ghép sai

- TH mã8935217400058: giá cho lốc4×180ml, giữ đúng lốc. TH yogurt8935217413409: chọn nguồn một hũ100g; loại observation LOTTE lốc4 khỏi lô cho SKU này.
- AFC8934680025980: ảnh nhãn OFF đã có SHA đọc rõ172g (8×21.5g), nguồn Satra cùng GTIN cũng172g. Đề xuất sửa `2×200g+64g` thành172g.
- Cocoxim8938507849094: nguồn LOTTE cùng GTIN ghi trực tiếp1L; đề xuất thay trường OFF1000g bằng1L theo nguồn thể tích, không quy đổi qua tỷ trọng. Ảnh mặt trước hiện có không tự chứng minh được dung tích.
- Custas8936036026375: tiêu đề nguồn hiện tại281.4g, URL cũ còn276g; không lấy quy cách từ slug lỗi thời. Giá giữ theo cả hộp. C'est Bon101.5g là cả gói5bánh×20.3g.
- Không nhận các xung đột Green Farm125/123g, Tường An100/200g, Poca30/50g, CloudMart135g/24hộp khi chưa đủ chứng cứ đơn vị tính giá.

## Pipeline, bảo toàn và lô duyệt

`retailops/catalog/retail_prices.py` dùng HTTPX hiện có, allowlist HTTPS, tối đa2MB, dừng401/403/429. `scripts/collect_retail_prices.py` nhận CSV `barcode,url` và hồ sơ nguồn đã review, ghi observation dưới `output/`; không ghi catalog. Không có dependency, dịch vụ hay Master n8n mới.

`retailops/catalog/price_review.py` ghi `raw_pages`, `product_sources`, từng `price_observations`, `data_quality_results`, `catalog_proposals` và collection events hiện có. Review gắn plan digest, source-use SHA, actor, package evidence, base version, ảnh cũ có byte proof. Publication gọi lại `catalog.automation.review` trong một transaction; giữ optimistic concurrency, replay và audit. Từ chối SKU có bất kỳ giá bán đã duyệt hoặc giá tham chiếu sẵn có. Không gọi endpoint duyệt giá bán.

Lệnh operator tái lập: `python -m scripts.collect_retail_prices --targets <csv> --source-review <json> --output output/<file>.json`; sau review dùng `python -m scripts.review_retail_prices stage|publish --plan <json> --database <db> --actor <actor> --digest <sha>`. Publish cần `--run-id`; LIVE còn cần `--backup` và `--restore-evidence` khớp SHA. PostgreSQL dùng biến môi trường từ runtime local, không truyền credential qua command line. Không tự chạy collector nguồn mới theo lịch chưa được cấp quyền.

Master `RetailOpsDay3Master` được giữ nguyên; các run/proposal/event dùng schema pipeline hiện có. Chưa nối lịch thu thập định kỳ cho nguồn mới. Reporting và Shopping tiếp tục đọc PostgreSQL qua code hiện có; chưa nghiệm thu dữ liệu mới trên LIVE.

`selling-price-batch-draft.json` có46 nháp, giá đề xuất, quy cách, đơn vị bán, URL, SHA và version dự kiến sau publication; `executable=false`, chưa có bằng chứng/lý do hay xác nhận Admin. Khi runtime ổn định: kiểm chứng lô46 trên TEST, công bố tham chiếu, đọc lại version từ API, rồi Admin lọc chưa có giá bán và có tham chiếu, chọn cả46, điền nháp, chỉnh giá, nhập bằng chứng/lý do và preview một lô qua chức năng hiện có. Không coi giá tham chiếu là quyết định giá bán. Tổng độ phủ sẵn có + nháp là94/118, không phải118/118.

## Backup và kiểm chứng

Dump trước tác động gồm retail/auth/open_catalog/automation và schema historical với bảng historical khối lớn bỏ dữ liệu: SHA256 `a58a567d852f2b33f120be897e3c1a26abafc6ea3f892c86a3add482541a768e`. Restore cô lập `retailops_test_price_completion_restore` thành công, baseline118product/348revision/48price. Không thay volume/key/credential/workflow/execution n8n.

TEST lô44: publish44, reference92, package97; SHA toàn bộ48 dòng sale_prices,118 inventory_balances,0 stock_movements,0 orders và mọi revision cũ khớp trước/sau. Một lượt kiểm chứng ban đầu dùng điều kiện `version<=3` sai vì baseline có version2–5; transaction đã rollback, sửa bộ kiểm bằng tập khóa revision ban đầu rồi chạy lại thành công. Đây là lỗi harness, không sửa dữ liệu để đạt PASS.

| Kiểm tra đã chạy thật | Kết quả |
|---|---|
| PostgreSQL TEST: pipeline + adapter tại checkpoint trước bộ guard cuối | 7 passed,180 deselected/13.80s |
| Adapter cuối: identity, currency, promo, response bound, redirect robots, unit, duplicate schema | 6 passed/0.18s |
| Full PostgreSQL regression | INTERRUPTED: Docker/ổ C; chưa có kết quả toàn suite |
| Frontend `npm run check`, `npm run build` | PASS |
| QA check, contracts | PASS; contracts5/5 |
| `pip check`, compileall, diff check | PASS tại checkpoint thực hiện |
| Browser/API sau publication LIVE, runtime source revision cuối | PENDING_RUNTIME; chưa publication LIVE |

Ổ C có lúc còn khoảng200MB, các truy vấn/`createdb` và Docker exec treo. Đã chuyển nguyên cache npm sang `output/local-cache-relocation/npm-cache` trên ổ D; cache được giữ lại, không xóa dataset/backup/volume. Sau đó ổ C vẫn chỉ còn vài trămMB. `docker desktop restart --timeout 45` thất bại ở bước stop; Docker báo `stopping`. Đã yêu cầu chủ máy giải phóng5–10GB; không force-kill WSL, reset database hay tuyên bố các kiểm tra treo là PASS. Cần phục hồi runtime, xác minh baseline LIVE, chạy lại phần TEST cuối và backup/restore gate trước publication.

Kiểm tra API read-only cuối lúc23:30 ngày11/12/2026: cả `GET /api/v1/store/status`, `GET /api/v1/store/products?q=8935049510161` và `GET /api/v1/store/staff/products` đều ReadTimeout5s. Runtime hiện không đủ điều kiện nghiệm thu. Đã dừng launcher tạo/restore TEST đang treo và runner regression; không có LIVE publication được xếp chờ. Evidence: `price-research/runtime-api-check.json`. Các thay đổi unit provenance và thứ tự advisory lock sau checkpoint TEST cần chạy lại hồi quy trên PostgreSQL khi runtime phục hồi.

## 24 SKU còn thiếu evidence giá

| Barcode | Hàng / thiếu bằng chứng |
|---|---|
| 19345888 | Tea+455ml: cầu nối mã8số tới GTIN bán lẻ |
| 2100180360012 | Salad gà/trứng7-Eleven: mã nội bộ, khối lượng, giá đúng món |
| 6940188813181 | Kam Yuen: quy cách và nguồn VN đúng SKU |
| 7622210558244 | Cosy135g: giá theo hộp hay thùng24 |
| 8850718803873 | Lay Stax tôm hùm:103/105/110g, biến thể và GTIN |
| 8934673501033 | Green Farm:125g/123g |
| 8934673701778 | Sữa hạt cao đạm: hộp/lốc4/thùng24 |
| 8934673736916 | Dielac Alpha2: giá hiện hành nối đúng SKU900g |
| 8934760122226 | Daisy80g: một đơn vị hay hai gói |
| 8934760219278 | Tipo39g: mã nội bộ/nhãn, giá hộp/lốc/thùng |
| 8934804027333 | Nestea:196g/195g |
| 8934804044361 | Milo: giá đúng một hộp, nguồn gộp8hộp |
| 8934822101336 | Tiger330ml: source-use/giới hạn truy cập |
| 8935005801036 | LaVie350ml: giá chai thay vì thùng24 |
| 8936017368111 | Omachi bò hầm:79/80/81g và đơn vị báo giá |
| 8936035100403 | Tường An:100g/200g |
| 8936036023633 | ChocoPie33g: giá đơn chiếc đúng nhãn |
| 8936079120092 | Lay Classic30g: đúng gói/GTIN |
| 8936079120733 | Poca:30g/50g×60 |
| 8936214081325 | Hảo Hảo: xác nhận GTIN/nhãn/quy cách |
| 8938506170748 | Karo: bánh lẻ26g/túi6bánh |
| 8938536339009 | Satuchin: giá đúng hai hộp |
| 8993175532457 | Nabati16g: vị phô mai, gói lẻ/hộp20 |
| 8996001303078 | Danisa681g: primary evidence đúng GTIN có quyền dùng |

Owner các blocker: Admin catalog cùng nhà cung cấp/quản lý nguồn dữ liệu, không yêu cầu Admin phê duyệt một mức giá chưa có evidence. Hành động: cung cấp ảnh nhãn đủ mã/quy cách, báo giá có đơn vị và quyền sử dụng, hoặc feed đối tác. `output/live-catalog-audit/blockers-by-sku.csv` có118dòng, trạng thái riêng cho48giữ nguyên/46sẵn hồ sơ/24thiếu evidence, nguồn đã truy cập, query evidence, dữ liệu thiếu, owner và bước tiếp.

Artifact local không commit: `price-completion-before/`, `price-research/{observations*.json,source-access.json,source-terms-review.json,source-use-review.json,research-ledger.json,reviewed-price-plan.json,missing-prices.csv,selling-price-drafts.csv,selling-price-batch-draft.json,publication-retailops_test_price_completion_restore.json}`. Plan cuối: `c05d88691471f9e4b08c34b6f9405e499d87763632f8b4be48854cdecceb721b`. Nhánh `feature/vietnam-price-coverage`, không push/merge; chưa đạt mục tiêu118giá.
