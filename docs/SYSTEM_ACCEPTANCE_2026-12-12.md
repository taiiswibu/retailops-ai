# Nghiệm thu hệ thống · 12/12/2026

Chủ dự án: Võ Văn Tài. Người thực hiện: Codex. Phạm vi là portfolio/local; chưa nghiệm thu vận hành cửa hàng. Các số bên dưới được đo lại trong phiên này, không dùng kết quả cũ làm bằng chứng duy nhất.

## Quyết định và cổng dữ liệu

Admin catalog cần công bố giá tham chiếu đúng SKU/đơn vị; Admin giá quyết định giá bán; Kho/Mua hàng cung cấp chứng từ để mở tồn. Baseline HTTPX + PostgreSQL + quy tắc xác định, không suy giá vốn/doanh thu/tồn. KPI kỹ thuật: độ phủ giá/quy cách, số test đạt, replay không tăng bản ghi, ledger khớp và dữ liệu bảo vệ giữ count/SHA. Chưa đo tác động kinh doanh hoặc người dùng thật.

LIVE vẫn 118 SKU, 48 giá tham chiếu, 48 giá bán, 76 quy cách, 102 ảnh, 115 tên Việt, 115 thương hiệu, 113 danh mục; 0 SKU đặt được, 0 đơn, 0 stock movement. SQL/API khớp 118/118. Không có publication hoặc giao dịch giả LIVE trong các lượt kiểm chứng này.

## Bảng nghiệm thu đang cập nhật

| Hạng mục | Kết quả mới | Giới hạn / owner / bước tiếp |
|---|---|---|
| Git | Workspace ban đầu sạch, nhánh `feature/vietnam-price-coverage`, HEAD `b1d1d48`; PR27 open, base main `f09d25c` | Giữ hai commit local; không push/merge. Owner chủ dự án cấp quyền push khi cần. |
| Runtime LIVE | PostgreSQL accepting connections; API source hash khớp HEAD; frontend/API/n8n healthy | Loopback. Không migration hoặc thay credential/key/volume. |
| Lô 46 | PASS trên restore TEST: 94 reference, 99 package, giữ 48 sale price | Digest `c05d88691471f9e4b08c34b6f9405e499d87763632f8b4be48854cdecceb721b`. Chờ chủ dự án phê duyệt publication LIVE; giá bán vẫn cần Admin. |
| Nghiên cứu bổ sung | 4 SKU có plan riêng, restore TEST PASS | La Vie350ml/Dielac900g/Daisy80g/Danisa681g; không đổi lô46 đang xin duyệt. |
| Lô kết hợp 50 | PASS TEST: 98 reference/99 package/48 sale price; 69 observations | Digest `5b8ae4ee751f63c558471e415ff5408d7e5373ccef39f8591a2cb5e59479d333`. 20 SKU chưa đủ bằng chứng giá. Đây không phải số LIVE. |
| Backup/restore nghiệp vụ | PASS: custom dump mới, restore fresh TEST; mọi bảng retail khớp trước thử | Bỏ data hai bảng historical lớn; không thay thế backup đầy đủ UCI/n8n. Backup local ngoài Git. |
| Rollback/idempotency | PASS lô46, lô4 và lô50 | Transaction publish rồi abort khôi phục fingerprint; stage/publish replay không đổi dữ liệu; revision cũ/48 giá/tồn/đơn giữ nguyên. |
| Backend PostgreSQL | PASS 188 tests/223,40s trước sửa unit; PASS 189 tests/206,96s sau sửa | DB TEST mới riêng; provider/payment/network mock trong regression, không gọi là provider thật. |
| Frontend | PASS check/build | Có lazy chunks; chưa benchmark tải production. |
| QA contracts / formatter | PASS 5/5 và 6/6 | Node contract tests; không thay bằng bằng chứng browser. |
| Browser kho/giá/COD | PASS 6 nhóm TEST, desktop1440/mobile390, không pageerror, reconciliation `[]` | Duyệt giá → PO nhận CSV → lot/ledger → cart → COD → giao → thu tiền/replay. |
| Browser toàn app | TEST 9/9 PASS; DEMO 8 PASS/COD BLOCKED đúng guard | DEMO chỉ auth/chat telemetry, không giao dịch trong read-only suite. Lượt TEST đầu thiếu customer fixture đã thất bại; seed đúng rồi chạy lại đạt. |
| Shopping Assistant | PASS local 30/30, 14/14 retrieval cases, facts khớp SQL | Bộ câu cố định DEMO; không phải độ chính xác khách hàng thật. Chưa re-probe Gemini/Groq. |
| OpenClaw | Gateway2026.12.5 ready; 4 read tools200/ok; 11 tool ngoài allowlist404; auth sai401 | Hai write tool input sai trả transport200/structured error. Chưa tính là valid QA/incident tool acceptance. Cold start khoảng172s, lượt launcher45s timeout rồi readiness đạt, không start trùng. |
| n8n LIVE | Đúng `RetailOpsDay3Master`, 86 node, active version, 35 credential binding, 4/4 schedule disabled | Chỉ export/read metadata; chưa trigger workflow LIVE. Không tạo Master mới. |
| Historical | 1.067.001 accepted transaction lines, 370 rejected rows, active SHA đối chiếu SQL | Không gọi số dòng là số đơn. SHA `bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980`. Cần kiểm browser/API staff và forecast trong lượt mới. |
| Dependency | npm audit frontend/qa: 0 advisory tại thời điểm chạy; pip check PASS | Chưa audit advisory Python vì chưa có pip-audit; không coi pip check là vulnerability scan. |
| Bảo mật | Regression RBAC/ownership/SSRF/prompt/tool-boundary đạt trong full suite | Đang review theo phạm vi local; chưa pentest hoặc chứng nhận production. |
| DEMO 20 bước | Đang tiếp tục | Cần chứng minh cùng chuỗi nghiệp vụ → Agent → n8n → review → QA; chưa đánh dấu hoàn tất. |

## Thay đổi và tái lập

- `scripts/accept_price_batch.py`: backup nghiệp vụ mới, restore fresh TEST, đối chiếu tất cả bảng retail, bind source-use SHA/allowlist, chạy publication/rollback/replay; chỉ ghi TEST và ignored output. Không có nhánh publish LIVE.
- `retailops/catalog/retail_prices.py`: nhận đúng đơn vị “Cái” được nguồn ghi rõ. Trước sửa Daisy80g bị từ chối dù mã/giá/đơn vị hiển thị; không thay guard định danh, currency, robots hay hạn mức.
- `tests/test_retail_prices.py`: kiểm cả “Chiếc” và “Cái”, giữ kiểm sai GTIN bị từ chối.
- `qa/catalog-sales-readiness.mjs`: chọn DB/output TEST rõ ràng, giới hạn SKU của kịch bản trước duyệt; không phụ thuộc số sản phẩm chờ giá của fixture khác.

Lệnh đã chạy: venv Python qua wrapper gọi `scripts.test_suite.main()` trên `retailops_test_acceptance_20261212_a` và `_b`; `python -m pytest tests/test_retail_prices.py -q --tb=short`; `npm.cmd run check --prefix frontend`; `npm.cmd run build --prefix frontend`; `npm.cmd run check --prefix qa`; `npm.cmd run test:contracts --prefix qa`; `npm.cmd run test:formatters --prefix qa`; `python -m pip check`; `python -m retailops.evaluate_shopping --root .`; `node qa/catalog-sales-readiness.mjs`; `node qa/runner.mjs`; `npm.cmd audit --json --ignore-scripts` trong frontend/qa. Wrapper allowlist DB credential trong RAM, không in secret.

```powershell
.venv/Scripts/python.exe -m scripts.accept_price_batch `
  --plan output/live-catalog-audit/price-research/reviewed-price-plan.json `
  --source-review output/live-catalog-audit/price-research/source-use-review.json `
  --database retailops_test_<fresh_name> --output output/<new_acceptance_directory>
```

Không tái sử dụng DB/output đã tồn tại. Observation hết24giờ cần thu thập/review lại; không sửa timestamp để vượt gate. Kế hoạch rollback LIVE khi được duyệt: chặn publication nếu version đổi; lỗi trong transaction rollback cả lô; sau commit phải forward revision qua cơ chế review, không sửa/xóa ledger hoặc restore đè vận hành.

Evidence local: `output/system-acceptance-20261212/{live-before,prices-46,prices-extra-4,prices-50,research}/`, `openclaw-tools.json`, `n8n-master-summary.json`, frontend/qa audit JSON; browser ở `output/playwright/acceptance-20261212/`. Dump, raw data, session và credential không commit. Không migration database trong milestone này; chỉ tạo DB TEST và restore cô lập.

## Giá bổ sung và phần còn thiếu

Nguồn trực tiếp: [La Vie350ml](https://prolife.com.vn/products/nuoc-khoang-lavie-350ml), [Dielac Alpha2 900g](https://minhcaumart.vn/san-pham/sua-bot-va-sua-khac/sua-bot-cac-loai/vinamilk/sua-bot-dielac-alpha-2-hop-thiec-900g-tu-6-12-thang-tuoi.html), [Daisy80g](https://minhcaumart.vn/san-pham/banh-keo/do-an-vat/luong-kho-hat-dinh-duong-gold-daisy-goi-80g.html), [Danisa681g](https://www.lottemart.vn/en-dda/product/banh-ht-danisa-681g-8996001303078-p4209). Artifact giữ GTIN, amount, đơn vị, URL, thời điểm, source/policy SHA; không sao chép mô tả/ảnh. HTTP200/robots không được suy là giấy phép crawl định kỳ hoặc phân phối lại database.

Chưa nhận Green Farm125/123g, Tipo39/48g, Lay's30/54/56g, Poca30/28/42/50g, Cosy135/153/163g, Tường An100/200g dù trùng barcode. Giữ blocker đến khi có nhãn/cầu nối phiên bản/đơn vị bán được chứng minh. Milo chỉ thấy lốc8, sữa hạt lốc4, không chia giá để gán một hộp. Các SKU còn lại cần nguồn cấp quyền/ảnh nhãn/báo giá đúng đơn vị. Owner Admin catalog và nhà cung cấp; 118 SKU LIVE vẫn chờ chứng từ Kho/Mua hàng.

Nghiệm thu cuối toàn hệ thống còn mở. Không báo100%, không mở bán LIVE hoặc nhận regression mock là dịch vụ thực đã đạt.
