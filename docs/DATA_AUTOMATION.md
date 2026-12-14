# Thu thập dữ liệu · DEMO, 07/12/2026

Cập nhật11/12/2026: [collector giá Việt Nam,46hồ sơ/65observation, review có digest và cổng runtime](VIETNAM_PRICE_COVERAGE_2026-12-11.md). CLI collector không ghi catalog; publication dùng catalog.automation.review hiện có. Chưa cấp quyền thu thập định kỳ cho nguồn mới, không sửa Master hoặc bật lịch. TEST đã kiểm chứng44SKU; LIVE chưa cập nhật đợt này.

## Decision card và phạm vi

Admin catalog (persona giả định) cần thay thao tác tra barcode, kiểm ảnh và nhập tay bằng đề xuất có nguồn để quyết định duyệt/từ chối. Owner là quản lý catalog; sau duyệt, khách/Support đọc catalog hiện có. Dữ liệu cần GTIN đúng checksum, tên gốc/tên Việt, danh mục, quy cách, ảnh có quyền và giá quan sát đúng GTIN/VND/VN/ngày. Feed nhà cung cấp có quyền vẫn thiếu; không suy ra tồn, giá vốn hoặc giá bán từ crawl.

Baseline dùng HTTPX/Python/PostgreSQL; chưa có lý do dùng LLM cho dữ liệu JSON xác định. Giữ website và crawler hiện có. Không cài Crawl4AI, Firecrawl hay Browser Use; không phí dịch vụ mới. Playwright/Edge chỉ kiểm thử UI. AI/report/Telegram hiện có không được kích hoạt bởi collection; OpenClaw chưa được triển khai hay nghiệm thu trong milestone này.

Thước đo DoD: lượt thu thập thật có provenance và checkpoint; ảnh có byte SHA256/kích thước sau giải mã; nguồn trả lỗi được ghi đúng; SKU không trùng; đúng quyền/digest/base version; duyệt lặp không thêm revision; giá bán/tồn/đơn không đổi. Đây là demo kỹ thuật, chưa đo thời gian tiết kiệm hoặc xác thực nhu cầu khách hàng.

## Nguồn đã khảo sát

| Nguồn | Quyền và dữ liệu | Quyết định |
|---|---|---|
| [Open Food Facts API](https://openfoodfacts.github.io/openfoodfacts-server/api/) | ODbL; nội dung DbCL; ảnh CC BY-SA theo tài liệu chính thức. GTIN, tên, tên Việt nếu có, danh mục, quy cách và ảnh | Tái sử dụng adapter v2 có sẵn (v2 còn hỗ trợ nhưng deprecated; nâng v3 là việc riêng). User-Agent định danh, 7 giây/request, thấp hơn giới hạn search 10/phút và lookup 15/phút. Không crawl HTML. |
| [Open Prices](https://openfoodfacts.github.io/open-prices/guides/data/) | ODbL, quan sát giá có barcode/currency/market/ngày | Ghép exact GTIN, chỉ VND/VN, giữ ID/URL/ngày; không biến thành giá bán. |
| Feed nhà cung cấp có hợp đồng | Ưu tiên độ phủ tên Việt/ảnh/quy cách/giá | Chưa được cung cấp; không tự thêm adapter URL tùy ý. |
| Website bán lẻ Việt Nam/iCheck | Chưa có bằng chứng quyền phù hợp để lưu/phát hành catalog/ảnh | Không thu thập; không vượt chặn truy cập. Xem [khảo sát nguồn trước](DATA_SOURCES.md). |

Đọc lại tài liệu API và giấy phép chính thức trong phiên này. Trang terms-of-use qua web reader trả thông báo chặn bot; không vượt chặn hay coi robots là giấy phép. Quyết định dùng API dựa trên tài liệu công bố, giữ attribution/export nguồn hiện có.

## Pipeline và hợp đồng

`Nguồn được chọn → HTTPX → raw fields + SHA → GTIN/chuẩn hóa → dedup theo run+barcode → kiểm HTTP/giải mã ảnh → proposal → Admin duyệt digest → catalog`.

- Nguồn `prices` (mặc định): tối đa 5 trang Open Prices, sau đó lookup sản phẩm đúng barcode. `off`: tối đa 6 trang × 28 sản phẩm thị trường Vietnam; riêng LIVE nếu không truyền `barcodes` thì backend tự khóa scope vào toàn bộ GTIN active hiện hành. `both` với scope exact kết hợp lookup metadata exact-GTIN và các quan sát giá VND/VN, không suy giá cho barcode không khớp.
- API có timeout, không redirect, giới hạn JSON 2 MiB, tối đa 3 lần thử cho transport/429/502–504; Retry-After vượt giới hạn thì dừng. 403 không retry. Ảnh giới hạn 5 MiB/16 triệu pixel, JPEG/PNG/WebP; 1 giây giữa ảnh và backoff cho transport/502–504; 403/429 dừng toàn job, không đổi host.
- Advisory lock chỉ một worker; unique index chỉ một job queued/running. Trang đã lưu, product checkpoint và proposal đã kiểm ảnh được tái sử dụng khi resume. Log PostgreSQL lưu HTTP status/attempt, SHA ảnh, staging, lỗi và quyết định. Số request UI chỉ tính API, ảnh có event riêng.
- `raw_pages`, `product_sources`, `price_observations` giữ nguồn/ID/SHA/ngày. `catalog_proposals` chứa payload, base product/version, digest ràng buộc payload + raw SHA + image proof + cảnh báo. Staging không viết retail product/price/stock.
- Duyệt từng item: Admin đối chiếu nguồn và SHA trên UI; manager chỉ đọc. Catalog thay đổi/có nháp/ngừng bán → 409, cần thu thập lại. Ảnh có URL nhưng chưa giải mã được → không phát hành. Tên Việt biên tập hiện có được giữ; thiếu trường nguồn không bị tự xóa. Giá quan sát cũ hơn không ghi đè giá mới.
- New/update chỉ tạo và công bố revision sau duyệt. SKU có giá bán đã duyệt bị chặn khi đổi revision, cần quy trình duyệt giá riêng; không tự mang giá sang phiên bản mới. Item không đổi chỉ làm mới bằng chứng ảnh/audit, không thêm revision. Quyết định lặp trả kết quả cũ, quyết định ngược trả 409.
- Không xóa SKU vắng khỏi snapshot giới hạn. Không tự sửa tồn, giá bán, giá vốn hoặc đơn. Endpoint tạo job mới chỉ ghi staging trên DEMO hoặc LIVE; không tự công bố và không bật lịch.

API `/api/v1/store`: POST `staff/collection/runs` (`{"source":"prices"}`), GET `staff/collection`, GET `staff/collection/runs/{id}`, POST `staff/collection/runs/{id}/resume`, POST `staff/collection/runs/{id}/items/{barcode}/review` (`digest`, `action=approve|reject`, `note`). n8n dùng POST `service/collection/runs` và POST `service/collection/runs/{id}/resume` với service credential để retry checkpoint lỗi. Worker xử lý staging trên DEMO hoặc LIVE; LIVE chỉ ghi `open_catalog` raw/provenance/proposal, không tự công bố, ghi giá bán, tồn hoặc đơn. Mọi publish/revision cần Admin review đúng digest; lịch vẫn tắt.

## Chạy lại trên Windows

Worktree `D:/Code/project_AI/RetailOps_AI_data`, base `feature/payment@0124020`. Dùng venv có sẵn ở workspace chính; ba script cá nhân không chỉnh hoặc commit. Sau khi dừng DEMO cũ bằng launcher đúng worktree của nó:

Git config local `retailops.demoWorktree` và `retailops.demoRevision` đã chọn worktree/nhánh data-automation, nên ba script cá nhân tiếp tục mặc định DEMO trên nhánh mới.

```powershell
& D:/Code/project_AI/RetailOps_AI/.venv/Scripts/python.exe -m retailops.demo_runtime init --root D:/Code/project_AI/RetailOps_AI
./scripts/demo.ps1 -Action start -Root D:/Code/project_AI/RetailOps_AI -Revision feature/data-automation -NoBrowser
```

Mở `http://127.0.0.1:4180/#/admin/sources`: chọn nguồn → Thu thập → trạng thái → Dữ liệu chờ duyệt và log → đối chiếu nguồn/ảnh → Duyệt hoặc Từ chối. Lịch sử legacy/feed có quyền nằm trong phần nâng cao. Không dùng nút/import legacy để thay cho pipeline mới.

`workflows/MASTER.json` giữ graph cũ, nhánh collection gửi source đến endpoint mới và trả job ID ngay; không chờ thu thập trong execution n8n. Trạng thái cuối xem bằng job ID ở Admin. Chuẩn bị bản nghiệm thu DEMO cô lập, không đọc credential LIVE:

```powershell
& D:/Code/project_AI/RetailOps_AI/.venv/Scripts/python.exe -m retailops.catalog.demo_workflow --output output/playwright/data-automation
```

Bản này giữ graph Master, đổi riêng target sang `host.docker.internal:8016`, tắt các nhánh không liên quan và mọi schedule, giữ hai node collection. Import `MASTER-demo.json` và credential DEMO sinh trong thư mục bị ignore vào n8n riêng, cùng image/digest 2.50.7 trong Compose hiện có. **Chờ readiness 200 trước khi chạy lệnh CLI import** để tránh đua migration SQLite. Không import credential DEMO vào n8n LIVE. Sau import/publish dùng POST `http://127.0.0.1:5683/webhook/retailops-master-catalog`, body source; dùng credential DEMO đã cấu hình. Bản Master chung mặc định trỏ compose API; LIVE chỉ nhận staging source-bound, không có quyền publish/delivery.

Phiên này dùng container `retailops-data-n8n-20261207`, volume riêng `retailops_data_automation_n8n`, bind `127.0.0.1:5683`. N8n LIVE/volume/credential cũ được giữ nguyên và không khởi động. CLI publish thành công; Browser Edge mở graph và execution thành công. Không có LLM/Telegram thật. Không coi execution queued thành toàn bộ job thành công: đã kiểm job riêng đến ready và duyệt trên Browser.

## Bằng chứng local

Hai lượt thật: UI `d53b320c-0857-478b-aedd-ee480403c041` và Master `cf4f4fee-d2ea-42dc-9b27-3e780dc4eecc`. Mỗi lượt 5 request API, 4 quan sát VND/VN: 1 GTIN ghép được, 3 lookup OFF trả 404. Thu được 1 sản phẩm `8076809513739`, ảnh JPEG giải mã **250×400**, tên Việt hiện có “Xốt cà chua húng quế Basilico”, quy cách 400 g, giá quan sát **99.000 VND ngày 03/12/2026**. Không đại diện cho giá thị trường hiện tại. **Mới 0, cập nhật metadata 0, không đổi 1**; không tạo SKU giả để làm tăng chỉ số.

LIVE staging handoff ngày 11/12/2026: service run `2e3bd213-85f1-442c-bf72-6cc9502bd973` đạt `ready` với 5 request; quality `received=1`, `captured_prices=1`, `unmatched_prices=3`, `new_products=0`, `changed_products=1`. Collector tạo 1 price observation và 1 proposal `pending` cho cùng GTIN, digest `2a74465f0e35f60a84205149938d8e79b5eeae612a17f55f263c66fb7b33a798`; chưa publish, chưa ghi giá bán/tồn/đơn. Đây chỉ là evidence cho pipeline staging LIVE, chưa phải nghiệm thu nguồn giá bán Việt Nam.

Refresh exact-GTIN ngày 11/12/2026: run `d1a6d534-f634-48ff-8d97-39bf58bb3f10` đạt `ready`, nhận đủ **118/118** barcode, 0 reject/duplicate, tạo 80 proposal `unchanged` và 38 `updated`; 101 proposal có image proof. Run `both` mặc định exact scope `6fdd1cc7-700b-4c7a-88cd-67e5a9b986c7` lần đầu dừng ở 503 retry exhaustion sau 84 source rows; route service resume đã tiếp tục checkpoint và run cuối đạt `ready` với 15 request, 118 source rows, 1 exact price observation và 118 proposal `pending`. Run giá riêng `95840df1-565f-483e-a03f-6bd5fb3dc554` cũng đạt `ready`: 1 observation exact GTIN `8076809513739`, 99.000 VND, market `VN`, ngày 03/12/2026; 3 observation khác không khớp và bị loại. Tất cả chỉ nằm trong `open_catalog`, chưa publish/ghi sale price, stock hoặc order.

Master execution **1**, `webhook`, `success`, UI n8n đo **162 ms** cho bước xếp hàng; không phải thời gian thu thập. Webhook không auth403, có auth200/trả queued. Worker hoàn tất job thật; Browser duyệt làm mới bằng chứng ảnh một lần và replay200/không thêm revision. Browser 1440px/390px, 0 pageerror, không tràn ngang.

Backup trước migration ngoài Git: `D:/Code/retailops-backups/data-automation-20261207/demo.dump`, SHA256 `217e95a3d9097bca60f6df1df5b18c654f0378ef838cfc8834aa867e4f6ed1a2`. `pg_restore --exit-on-error` vào database riêng `retailops_restore_data_20261207` thành công. Đối soát trước (restore)/sau: DEMO **118 SKU /237 revision /9 đơn /46 movement /24 giá bán /711 on_hand /0 reserved**, giữ nguyên. LIVE sau chỉ đọc **118 SKU /237 revision /0 đơn /0 movement /0 giá bán**, khớp handoff đã có; không migration LIVE. Không xóa database/volume.

Artifacts ngoài Git: `output/playwright/data-automation/{01-before,02-staged,03-approved,04-mobile,05-n8n-master,06-n8n-execution}.png`, `browser-results.json`, `n8n-webhook.json`, `database-after.json`. Không ghi mật khẩu hay browser trace có credential. Bước tạo owner n8n cô lập chỉ dùng dữ liệu thử; không truy cập hoặc thay tài khoản n8n LIVE.

`pytest.main` với PostgreSQL riêng và các file test_data_automation, test_real_catalog, test_operating_catalog, test_catalog_quality, test_demo_isolation, test_payment, test_checkout: **30 passed /63,79 giây**. PG credential allowlist được nạp trong RAM từ cấu hình local; `RETAILOPS_TEST_POSTGRES=1`, `OPENBLAS_NUM_THREADS=1`. Bao phủ new/update/replay, chặn version cũ/digest sai/quyền sai/SKU có giá bán, ảnh404/429, resume không tải lại proposal và số giá không tăng khi replay. HTTP/ảnh fixture là mock; PostgreSQL thật riêng biệt. TypeScript check/build, pip check và diff check đạt; bundle còn cảnh báo >500 kB như trước. Không chạy CI/full suite.

Commit/PR ghi ở [PROGRESS](PROGRESS.md). Nguồn thật không có thay đổi metadata; nhánh thêm/cập nhật mới được kiểm chứng bằng fixture tổng hợp trên PostgreSQL, không gọi đó là dữ liệu khách hàng. Blocker độ phủ: thiếu feed Việt Nam được cấp quyền và thiếu 3 sản phẩm trên OFF. Cần quản lý cung cấp feed hợp lệ; không dùng fallback cào trang bị chặn. OpenClaw chưa được triển khai; Telegram vẫn mock trong DEMO, không phải nghiệm thu gửi thật.

Giải thích phỏng vấn: Admin cần quyết định nhận thay đổi catalog; dùng GTIN và payload nguồn để tránh ghép sai, HTTPX và SQL đủ cho JSON. Đo bằng lượt nguồn thật, ảnh giải mã, audit duyệt và số đếm DB trước/sau. Chưa đo giá trị với người dùng; bước tiếp là thử feed có quyền và nghiệm thu bởi chủ máy.
