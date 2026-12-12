# Nghiệm thu hệ thống · 12/12/2026

Chủ dự án: Võ Văn Tài. Người thực hiện: Codex. Phạm vi là portfolio/local; chưa nghiệm thu vận hành cửa hàng. Các số bên dưới được đo lại trong phiên này, không dùng kết quả cũ làm bằng chứng duy nhất.

## Quyết định và cổng dữ liệu

Admin catalog cần công bố giá tham chiếu đúng SKU/đơn vị; Admin giá quyết định giá bán; Kho/Mua hàng cung cấp chứng từ để mở tồn. Baseline HTTPX + PostgreSQL + quy tắc xác định, không suy giá vốn/doanh thu/tồn. KPI kỹ thuật: độ phủ giá/quy cách, số test đạt, replay không tăng bản ghi, ledger khớp và dữ liệu bảo vệ giữ count/SHA. Chưa đo tác động kinh doanh hoặc người dùng thật.

LIVE trước publication: 118 SKU, 48 giá tham chiếu, 48 giá bán, 76 quy cách. Chủ dự án phê duyệt lô46 và lô4 riêng theo digest, đã công bố **98 giá tham chiếu/99 quy cách**, giữ nguyên **48 giá bán**, 102 ảnh, 115 tên Việt, 116 thương hiệu, 113 danh mục; 0 SKU đặt được, 0 đơn, 0 stock movement. SQL/API khớp118/118. Không tạo giao dịch hoặc tồn kho giả LIVE. 50nháp giá bán chờ Admin; 20SKU còn thiếu bằng chứng giá.

## Bảng nghiệm thu tại checkpoint

| Hạng mục | Kết quả mới | Giới hạn / owner / bước tiếp |
|---|---|---|
| Git | Workspace ban đầu sạch, nhánh `feature/vietnam-price-coverage`, HEAD `b1d1d48`; PR27 open, base main `f09d25c` | Giữ hai commit local; không push/merge. Owner chủ dự án cấp quyền push khi cần. |
| Runtime LIVE | PostgreSQL accepting connections; API source hash khớp HEAD; frontend/API/n8n healthy | Loopback. Không migration hoặc thay credential/key/volume. |
| Lô 46 | PASS TEST và publication LIVE: 94 reference, 99 package, giữ 48 sale price | Digest `c05d88691471f9e4b08c34b6f9405e499d87763632f8b4be48854cdecceb721b`. Actor Võ Văn Tài theo xác nhận trong phiên; 46 giá bán vẫn cần Admin. |
| Nghiên cứu bổ sung |4SKU đã được duyệt riêng và công bố LIVE:94→98reference, giữ48sale/99package | La Vie350ml/Dielac900g/Daisy80g/Danisa681g; digest `2a79166b558d734cbdee1eaf51f8b646df1d5b2795e68770183fdef21052b8d5`. Restore trước lô4 có SHA `1a1f6b33c3776e859db051efc84ccc794aa20826e8e92c18ede1c0af7fc668cb`. |
| Lô kết hợp 50 | PASS TEST: 98 reference/99 package/48 sale price; 69 observations | Digest `5b8ae4ee751f63c558471e415ff5408d7e5373ccef39f8591a2cb5e59479d333`. 20 SKU chưa đủ bằng chứng giá. Đây là kết quả TEST độc lập; số LIVE hiện đã đạt98 qua hai publication riêng. |
| Backup/restore nghiệp vụ | PASS: custom dump mới, restore fresh TEST; mọi bảng retail khớp trước thử | Bỏ data hai bảng historical lớn; không thay thế backup đầy đủ UCI. n8n được backup/restore riêng bên dưới. Backup local ngoài Git. |
| Rollback/idempotency | PASS lô46, lô4 và lô50 | Transaction publish rồi abort khôi phục fingerprint; stage/publish replay không đổi dữ liệu; revision cũ/48 giá/tồn/đơn giữ nguyên. |
| Backend PostgreSQL | PASS188→189→191; cuối192/203,85s sau chặn CSV ASCII/full-width; targeted gateway25PASS/kho19PASS | DB TEST mới riêng; provider/payment/network mock trong regression, không gọi là provider thật. Code replay `059be4e`. |
| Frontend | PASS check/build | Có lazy chunks; chưa benchmark tải production. |
| QA contracts / formatter | PASS 5/5 và 6/6 | Node contract tests; không thay bằng bằng chứng browser. |
| Browser kho/giá/COD | PASS 6 nhóm TEST, desktop1440/mobile390, không pageerror, reconciliation `[]` | Duyệt giá → PO nhận CSV → lot/ledger → cart → COD → giao → thu tiền/replay. |
| Supplier/PO/Inventory | PASS API DEMO supplier→mapping→PO submit/approve→receipt/lot→ledger→sellable; receipt replay và cancellation release | Các case FEFO/expiry/concurrency/adjustment/stocktaking/RBAC nằm trong full PostgreSQL fixture. LIVE chưa có chứng từ nhập; không tạo tồn giả. |
| Storefront/Admin Portal | DEMO Storefront26/26, Backoffice34/34, Automation10/10 PASS; 0 business writes trong các suite đọc | Desktop/mobile320–1440; đã sửa selector environment-note và cho baseline hiện tại rõ ràng, không dùng snapshot cũ đã mất. |
| Browser toàn app | TEST 9/9 PASS; DEMO 8 PASS/COD BLOCKED đúng guard | DEMO chỉ auth/chat telemetry, không giao dịch trong read-only suite. Lượt TEST đầu thiếu customer fixture đã thất bại; seed đúng rồi chạy lại đạt. |
| Shopping Assistant | PASS local 30/30, 14/14 retrieval cases, facts khớp SQL | Bộ câu cố định DEMO; không phải độ chính xác khách hàng thật. Chưa re-probe Gemini/Groq. |
| OpenClaw | Gateway2026.12.5 ready; 4 read tools200/ok; valid QA/replay và incident đạt; 11 tool ngoài allowlist404; auth sai401 | Groq tool loop thật đạt2lượt/5.362token; Gemini sau sửa replay đạt2lượt/2HTTP200/5.170token, tool retailops_health. Một probe không chứng minh SLA. Cold start khoảng172s, không start trùng sau launcher45s timeout. |
| n8n LIVE | Đúng `RetailOpsDay3Master`, 86 node, active version, 35 credential binding, 4/4 schedule disabled | Chỉ export/read metadata; chưa trigger workflow LIVE. Không tạo Master mới. |
| Historical | 1.067.001 accepted transaction lines/370 rejected; browser staff sales/RFM/forecast/quality và quyền guest 6/6 PASS | SHA `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`, GBP. Không gọi số dòng là số đơn hoặc dùng làm giá VND. |
| Dependency | npm audit frontend/qa: 0 advisory; OSV querybatch 40 package Python: 0 match, không pagination; pip check PASS | Tra cứu advisory theo tên/version tại thời điểm chạy, không chứng minh mọi thành phần không có lỗ hổng. Không cài dependency mới. |
| Bảo mật và quyền DB | Regression RBAC/ownership/SSRF/prompt/tool-boundary đạt; rehearsal role hạn chế + API kho TEST PASS/rollback | [Review các finding](SECURITY_ACCEPTANCE_2026-12-12.md). Role API LIVE còn superuser; plan tách runtime/migration chưa triển khai. |
| Data isolation | LIVE chỉ publication đã duyệt; TEST transaction/role rollback; DEMO SKU/supplier/PO/đơn có nhãn; historical staff GBP read-only | Backup/CSV/sample/mock không phải dữ liệu cửa hàng. Không cộng tiền khác currency hoặc lấy UCI làm catalog mới. |
| DEMO nghiệp vụ → Agent → n8n → review → QA | PASS luồng API DEMO, browser nghiệp vụ TEST, Master reporting73, OpenClaw QA72/replay, fault75 → incident v1 duyệt → retest78 PASS | Chứng minh từng đoạn nối cùng hệ thống local; chưa phải một browser script duy nhất20bước. Không giao tiền/gửi thông báo thật. |

## Thay đổi và tái lập

- `scripts/accept_price_batch.py`: backup nghiệp vụ mới, restore fresh TEST, đối chiếu tất cả bảng retail, bind source-use SHA/allowlist, chạy publication/rollback/replay; chỉ ghi TEST và ignored output. Không có nhánh publish LIVE.
- `retailops/catalog/retail_prices.py`: nhận đúng đơn vị “Cái” được nguồn ghi rõ. Trước sửa Daisy80g bị từ chối dù mã/giá/đơn vị hiển thị; không thay guard định danh, currency, robots hay hạn mức.
- `tests/test_retail_prices.py`: kiểm cả “Chiếc” và “Cái”, giữ kiểm sai GTIN bị từ chối.
- `qa/catalog-sales-readiness.mjs`: chọn DB/output TEST rõ ràng, giới hạn SKU của kịch bản trước duyệt; không phụ thuộc số sản phẩm chờ giá của fixture khác.
- `retailops/store/quality.py` và test protocol: chuyển chữ ký tool call của custom provider sang envelope Google, chỉ cho Gemini. Giữ key/model/budget/tool allowlist; không log chữ ký. Full cuối192PASS; probe Gemini thật sau sửa đạt2lượt/2HTTP200/5.170token.
- `qa/{storefront,backoffice}-redesign.mjs`: baseline qua môi trường, xử lý barcode null bằng SKU, selector nhãn môi trường khớp component hiện tại. Chỉ sửa harness.
- `scripts/verify_runtime_privileges.py`: rehearsal grants/role/API trên TEST trong transaction rollback; xuất plan SQL NOLOGIN để review, không ghi quyền LIVE.

Lệnh đã chạy: venv Python qua wrapper gọi `scripts.test_suite.main()` trên `retailops_test_acceptance_20261212_a` và `_b`; `python -m pytest tests/test_retail_prices.py -q --tb=short`; `npm.cmd run check --prefix frontend`; `npm.cmd run build --prefix frontend`; `npm.cmd run check --prefix qa`; `npm.cmd run test:contracts --prefix qa`; `npm.cmd run test:formatters --prefix qa`; `python -m pip check`; `python -m retailops.evaluate_shopping --root .`; `node qa/catalog-sales-readiness.mjs`; `node qa/runner.mjs`; `npm.cmd audit --json --ignore-scripts` trong frontend/qa. Wrapper allowlist DB credential trong RAM, không in secret.

```powershell
.venv/Scripts/python.exe -m scripts.accept_price_batch `
  --plan output/live-catalog-audit/price-research/reviewed-price-plan.json `
  --source-review output/live-catalog-audit/price-research/source-use-review.json `
  --database retailops_test_<fresh_name> --output output/<new_acceptance_directory>
```

Không tái sử dụng DB/output đã tồn tại. Observation hết24giờ cần thu thập/review lại; không sửa timestamp để vượt gate. Kế hoạch rollback LIVE khi được duyệt: chặn publication nếu version đổi; lỗi trong transaction rollback cả lô; sau commit phải forward revision qua cơ chế review, không sửa/xóa ledger hoặc restore đè vận hành.

Evidence local: `output/system-acceptance-20261212/{live-before,prices-46,prices-extra-4,prices-50,research,live-publication-gate,live-after}/`, approval/publication/preservation JSON, runtime-privileges JSON/SQL, OpenClaw/n8n/provider/audit JSON; browser ở `output/playwright/acceptance-20261212/`. Backup ngay trước publication có SHA `01bbb3776192e252a2c89828fd5fefcfb62d6ecc3a26a1fa1c7cd4181fcf8299`. Dump, raw data, session và credential không commit. Không migration LIVE; có publication đã duyệt, dữ liệu DEMO/TEST và role/grants TEST rollback.

## Đối chiếu kịch bản DEMO 20 bước

| Bước yêu cầu | Kết quả và evidence mới |
|---|---|
|1–3 · supplier, PO, phê duyệt | PASS: `demo-business.json`, supplier/mapping/PO riêng có nhãn DEMO, submit/approve qua API. |
|4–7 · receipt, lot, balance, storefront | PASS: nhận3, receipt replay cùng ID, lot/ledger/sellable và giá duyệt mô phỏng; không thay LIVE. |
|8–10 · tìm hàng, Shopping, giỏ | PASS trên browser mobile với **cùng SKU** của PO/receipt/order; Shopping đúng12.000VND/2đơn vị còn lại,0provider call. `demo-same-sku/result.json`. |
|11–15 · COD, giữ hàng, xử lý/giao/thu, ledger | PASS API cùng SKU: checkout replay, giữ tồn, lifecycle, completed vẫn unpaid trước chứng từ COD, thu/replay một lần và ledger `[]`. Browser TEST kiểm thêm checkout UI. |
|16 · báo cáo | PASS cập nhật tiền thu/giá trị dòng completed và đối chiếu SQL. **BLOCKED doanh thu kế toán**: `revenue_vnd=null` vì thiếu chính sách ghi nhận/hoàn; owner quản lý/kế toán xác nhận trước pilot. Không đổi tên tiền thu thành doanh thu. |
|17 · Inventory/Sales/Admin/AI Ops | PASS4báo cáo local có evidence; Sales/Admin/AI Ops đối chiếu SQL độc lập, Inventory dựa SQL/rules/ledger. |
|18–19 · n8n tạo nháp, Admin review/approve | PASS Master execution73:3báo cáo, Gemini thật2lượt/Agent; cả3submit/approve v1, không delivery queue/send. |
|20 · OpenClaw QA/incident | PASS QA72 scope/replay; faultTEST75→incident test_simulation→duyệt v1→retest78PASS. Cờ fixture/fault được khôi phục. |

Các lượt retest bị BLOCKED do hết tồn fixture, lỗi mã PO viết thường hoặc harness giữ pipe của launcher Windows đã được ghi riêng, không tính PASS. Đã bổ sung tồn TEST bằng PO/receipt hợp lệ và chạy retest đạt; không sửa tồn trực tiếp. Bằng chứng là bộ kịch bản nối nhau, không tuyên bố một browser script duy nhất chạy20bước.

## Runtime, hiệu năng và checkpoint

API loopback đo10GETtuần tự mỗi route: health p50=15,14ms/p95nearest-rank=19,43ms; products limit20 p50=30,21ms/p95=88,74ms. Đây là sample local warm, không phải load test hoặc SLO production. Có73indexretail; không thêm index/cache khi chưa có query chậm được chứng minh. Một sample Docker: API112MiB, n8nLIVE606MiB, n8nDEMO552MiB, DB796MiB; không suy thành benchmark RAM dài hạn. C còn khoảng7,9GB sau fixtures; không prune/xóa DB/volume hay đổi Docker.

Git giữ nhánh `feature/vietnam-price-coverage`, commit harness/parser `7664480`, code replay/QA `059be4e`; không push/merge. Cổng chốt local dùng start/status scripts hiện có, yêu cầu API source hash khớp và DEMO revision khớp HEAD; evidence cuối ở `runtime-final.json`. Probe Gemini sau sửa đã đạt sau quota tự hồi phục; không xóa reservation hoặc nới hạn mức. Commit tiếp theo chỉ chốt tài liệu; không cần chạy lại full suite khi code không đổi.


## Backup n8n đã restore độc lập

Online SQLite snapshot LIVE4.984.832byte/DEMO8.396.800byte, không dừng container. Restore riêng bằng SQLite backup, cả hai integrity_check=ok; count/SHA của workflow, encrypted credentials, execution, workflow history và user khớp. Master saved/published86node; execution checkpoint43LIVE/71DEMO còn. Key không đổi; backup mã hóa DPAPI đã round-trip trên cùng tài khoản Windows. Không giải mã credentials, chưa chứng nhận phục hồi mất OS/offsite. File nhạy cảm được giới hạn ACL trong ignored output; chỉ summary `n8n-backup-restore.json` dùng làm evidence. Không thay credential, key hoặc lịch.

## Giá bổ sung và phần còn thiếu

Nguồn trực tiếp: [La Vie350ml](https://prolife.com.vn/products/nuoc-khoang-lavie-350ml), [Dielac Alpha2 900g](https://minhcaumart.vn/san-pham/sua-bot-va-sua-khac/sua-bot-cac-loai/vinamilk/sua-bot-dielac-alpha-2-hop-thiec-900g-tu-6-12-thang-tuoi.html), [Daisy80g](https://minhcaumart.vn/san-pham/banh-keo/do-an-vat/luong-kho-hat-dinh-duong-gold-daisy-goi-80g.html), [Danisa681g](https://www.lottemart.vn/en-dda/product/banh-ht-danisa-681g-8996001303078-p4209). Artifact giữ GTIN, amount, đơn vị, URL, thời điểm, source/policy SHA; không sao chép mô tả/ảnh. HTTP200/robots không được suy là giấy phép crawl định kỳ hoặc phân phối lại database.

Chưa nhận Green Farm125/123g, Tipo39/48g, Lay's30/54/56g, Poca30/28/42/50g, Cosy135/153/163g, Tường An100/200g dù trùng barcode. Giữ blocker đến khi có nhãn/cầu nối phiên bản/đơn vị bán được chứng minh. Milo chỉ thấy lốc8, sữa hạt lốc4, không chia giá để gán một hộp. Các SKU còn lại cần nguồn cấp quyền/ảnh nhãn/báo giá đúng đơn vị. Owner Admin catalog và nhà cung cấp; 118 SKU LIVE vẫn chờ chứng từ Kho/Mua hàng.

Nghiệm thu cuối toàn hệ thống còn mở. Không báo100%, không mở bán LIVE hoặc nhận regression mock là dịch vụ thực đã đạt.
