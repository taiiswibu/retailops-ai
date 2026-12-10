# Storefront Redesign · hoàn thiện giao diện · 09/12/2026

## Kết quả triển khai

Tiếp tục đúng `feature/storefront-redesign` từ `cb0fbf5`; giao diện ở `cc39ac0`. Môi trường đã đủ điều kiện: C còn 16,3 GiB và D 82,3 GiB khi bắt đầu, cuối kiểm thử C khoảng 15,3 GiB. Docker 27.5.1, Python venv 3.12.2, Node 26.13.1/npm 11.20.0 có sẵn. PostgreSQL hoàn thành crash recovery sau lần tắt máy trước, rồi healthy/accepting; lần start đầu hết thời gian chờ, lần sau thành công. Không tải image/browser/dependency, xóa database hoặc volume.

Khách mua hàng là persona giả định; vấn đề, hành động, baseline và owner trong decision card dưới đây giữ nguyên. Nghiệm thu kỹ thuật đã thực hiện trên catalog công bố, không phải customer validation. Impeccable làm chính, kế thừa Design System và wireframe Product Audit V2 đã duyệt; Unslop phản biện trên sản phẩm chạy thật. Không khảo sát đối thủ hoặc tạo prototype mới.

Hướng giao diện: siêu thị mini gần gũi, rõ ràng, trật tự; nền sáng như kệ hàng, xanh lá cho nhận diện/hành động, ảnh bao bì thật và giá làm trọng tâm, biểu tượng giỏ nhất quán. Unslop giữ hướng đã duyệt, giảm độ dày card, số CTA và telemetry trong luồng mua. Attribution: Damir Sokolovsky (@heydamir), CC BY 4.0.

| Phạm vi | Kết quả |
|---|---|
| U01 · Tìm hàng | Search ở header; danh mục lấy trực tiếp từ facets, cuộn ngang, đưa mục đang chọn vào vùng nhìn. Query/filter/trang nằm trên URL, hỗ trợ Back. Bộ lọc mobile mở khi cần; giữ đầy đủ thương hiệu và danh mục nhiều cấp. |
| U02 · Card | 4 cột desktop, 2 cột mobile; ảnh giữ nguyên SKU/tỷ lệ, tên đầy đủ, metadata thiếu nói rõ. Giá và đơn vị nguồn tách biệt, một CTA thêm một sản phẩm; chọn số lượng/Mua ngay ở detail. CTA cuối card cùng hàng. |
| U03 · Recovery | Empty search có xóa bộ lọc, empty giỏ/đơn có đường chọn hàng. API lỗi có retry, tải ảnh có trạng thái và ảnh lỗi có fallback; không bù ảnh giả. |
| F01/U04 · Chat | Dialog dùng foundation hiện có: focus trap/Escape/return focus, close >=44px. Mobile toàn màn hình, launcher trong thanh điều hướng có vùng chừa bên dưới; không che nút mua. Không gọi provider DEMO để kiểm giao diện. |
| Giỏ/checkout | Dòng hàng rõ ảnh/tên/số lượng/thành tiền; tách phần xác nhận. Phí giao chưa biết giữ “Chờ báo phí”, không cộng thành phí 0. Giữ reservation, refresh giá/tồn, COD và VNPAY Sandbox/gate merchant như cũ. |
| Tài khoản/đơn/hỗ trợ | Login/register/profile/địa chỉ có layout thống nhất; đơn có trạng thái tiền tách trạng thái đơn, detail trong drawer có đầy đủ mã/copy/audit. Chat giữ citations/grounding, thông tin provider thu vào disclosure. |

## Bằng chứng và Definition of Done

- `npm.cmd run check --prefix frontend`, `npm.cmd run check --prefix qa`, launcher build `tsc --noEmit && vite build --outDir dist-demo`, `python -m pip check` và `git diff --check` đạt. Formatter 6/6. Bundle chính 601,18 kB còn warning >500 kB, không coi đây là kết quả tối ưu tốc độ mạng thực tế.
- Wrapper local ngoài Git chỉ nạp DB credential/port vào RAM rồi gọi `scripts/test_suite.py -k 'checkout or payment or shopping or catalog_standardization or operating_catalog or catalog_quality'`: **50 passed, 65 deselected /111,26s**. PostgreSQL TEST riêng; bao phủ giá/tồn, ownership, replay/concurrency/expiry, chữ ký và callback thanh toán, grounding và gate catalog. Không chạy lại 115 test toàn repository; provider/HTTP/ảnh/thanh toán ngoài được mock theo fixture.
- `node qa/storefront-redesign.mjs`: **26/26 nhóm PASS**, Edge local ở 1440/1280 và 320/390/414/480; search đúng SKU, brand/category, phân trang/Back, detail/source, sản phẩm chưa mua được, giỏ đổi lượng/tổng API/reload/xóa, guest, chat/focus/Escape, skip link, lỗi/retry/loading/ảnh fallback. 0 pageerror/HTTP5xx bất ngờ, **0 business write DEMO**. HTTP 503, chậm mạng và ảnh hỏng là inject có nhãn.
- `node qa/storefront-redesign.mjs --test`: **6/6 nhóm PASS**, database TEST có tên riêng và guard identity. Browser thực đăng ký/login/restore/logout, tạo/sửa/xóa địa chỉ, COD pickup và delivery rồi hủy, drawer/trạng thái chưa thu tiền, guest 401, chat local có citation. 11 request ghi trong lượt cuối chỉ trên fixture TEST; không giao dịch thật hoặc provider trả phí.
- Sản phẩm đầu bắt đầu khoảng y409px ở 390/414/480 và y427px ở 320; CTA đầu kết thúc y779–799px tại viewport cao 896, trên thanh điều hướng. Nút mua/đóng dialog đo >=44px; tương phản nút chính đo **7,36:1**. Không có page overflow ở sáu chiều rộng. Navigation warm local một lượt DOMContentLoaded ~54ms/load ~55ms; không phải benchmark thiết bị thật, LCP hoặc cam kết hiệu năng.
- SQL READ ONLY/repeatable-read đối chiếu count+digest 12 bảng được chọn ở DEMO/LIVE, gồm catalog/revision/giá/đơn/items/stock/batch/reservation/payment/review; bảng chưa có ở LIVE được ghi absent. Trước/sau khớp. Public API **118 SKU/24 mua được**, identity/metadata/ảnh/giá/tồn/đơn vị khớp baseline; DEMO 277 revisions. Review `31b40ecf-4c54-495a-b1f0-6a0156bb4cc2` vẫn **draft/40 SKU**, digest `818e7b414fcce8c3c49bfbd451eb6a78bf2d60a3422000c01dfa0114aa2c5e5c` không đổi. Không sửa backend/schema/nghiệp vụ hoặc duyệt lô.
- Đã xem ảnh desktop/mobile, giỏ, chat và đơn TEST. Detector source trả `[]`. Detector URL mobile ghi nhận chip danh mục kế tiếp bị cắt ở mép của thanh cuộn; đây là thanh cuộn ngang có padding/scroll-padding và điều hướng bàn phím, không phải page overflow. Advisory heading đã thêm balance. Không suy detector thành chứng nhận WCAG.

Lỗi gặp/sửa: tràn 4px ở 320 do gutter thanh danh mục, overlay tải ảnh giữ khi ảnh đã vào cache. Đã bổ sung kiểm cached image không còn overlay sau load. Harness từng đọc drawer trước khi dữ liệu tải xong, mask form nền qua dialog và gỡ intercept trước request trễ hoàn tất; sửa/rerun, không gọi lỗi harness là lỗi app hoặc gọi lượt lỗi PASS. Ảnh chụp ngay khi trang mở có thể còn loading; bằng chứng browser chờ ảnh hoặc ghi trạng thái chờ/fallback trung thực.

Rà accessibility bổ sung phát hiện empty dưới H1 dùng H3. Đã thêm tùy chọn `headingLevel` cho EmptyState, chỉ Storefront dùng H2 ở search/giỏ/đơn, giữ mặc định cũ cho các nơi khác; browser kiểm lại cả ba trạng thái. Detector URL đầy hàng có một lượt navigation timeout 30s khi ảnh ngoài tải chậm; lần kiểm empty vẫn chạy được và giữ cảnh báo mép chip cuộn. Không ghi lượt timeout thành PASS. Build cuối main chunk 601,25 kB; C còn ~14,2 GiB tại lượt đo sau kiểm thử.

DoD kỹ thuật hoàn tất trong phạm vi trên; owner chủ dự án trải nghiệm/nghiệm thu. Chưa customer validation, conversion/ROI, thiết bị iOS thật, screenreader hoặc kiểm thử thanh toán production. Dừng ở Storefront, chưa chuyển Backoffice.

## Chạy lại và bàn giao

Các file thay đổi: `frontend/src/{RetailStore,ShoppingChat,main}.tsx`, `frontend/src/storefront.css`, `frontend/src/ui/index.tsx`, `qa/{storefront-redesign.mjs,storefront_fixture.py,package.json}`, tài liệu này và mục mới trong `PROGRESS.md`. Giữ 27 dòng diff PROGRESS và output có sẵn của chủ máy ngoài commit. Evidence local ngoài Git tại `output/storefront-redesign/`: `before-*.png`, `browser/`, `test/`, `final/`, `db-{before,final}.json`, log/detector; không credential, trace hoặc customer export.

Từ worktree này, `$Root` là workspace chính có venv và cấu hình local. PowerShell 7:

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Action stop -Root $Root -Revision feature/storefront-redesign -NoBrowser
pwsh -NoProfile -File scripts/demo.ps1 -Action start -Root $Root -Revision feature/storefront-redesign -NoBrowser
pwsh -NoProfile -File scripts/demo.ps1 -Action status -Root $Root -Revision feature/storefront-redesign -NoBrowser
node qa/storefront-redesign.mjs
```

Baseline public trước test nằm ở `output/storefront-redesign/public-before.json`, chỉ chứa catalog công bố; có thể chỉ định `QA_STOREFRONT_BASELINE`. Máy khác lấy GET products có phân trang trước thay đổi để lập baseline riêng, không lấy draft làm expected. Không đưa dữ liệu catalog local vào Git.

Fixture mới tái sử dụng module kiểm thử hiện có, không sửa backend. Chạy `python qa/storefront_fixture.py init --root $Root`, rồi `serve` trong terminal riêng; Vite preview `dist-demo` tại loopback4181 với `RETAILOPS_API_TARGET=http://127.0.0.1:8017`. Gọi `seed` trước `node qa/storefront-redesign.mjs --test`. DB mặc định `retailops_test_storefront_browser_20261209_a`, có thể đặt `QA_STOREFRONT_DATABASE=retailops_test_storefront_*` cho cả server và harness. Không xóa DB cũ. TEST chỉ synthetic; không dùng credential DEMO cho fixture.

Commit/push đúng nhánh; khởi động lại DEMO và đối chiếu runtime revision/sourceHash với HEAD bàn giao, sau đó lặp browser trên HEAD đó. Giữ DEMO tại [Cửa hàng](http://127.0.0.1:4180/#/store) để chủ máy trải nghiệm. Selector Git local trỏ `feature/storefront-redesign`; launcher/secret cá nhân không commit. Không merge main, deploy production hoặc khởi động n8n/OpenClaw.

Giải thích phỏng vấn: khách cần tìm đúng SKU và kiểm tra giỏ trước khi đặt; dùng catalog công bố và API đã có, CSS/component giải quyết độ dày và điều hướng, không cần AI mới. Đo bằng kịch bản browser/SQL/fixture, giữ dữ liệu thiếu và phí chưa biết trung thực; bước tiếp là chủ dự án thử thực tế và xác nhận khả năng sử dụng.

## Checkpoint preflight trước khi giải phóng ổ C

**BLOCKED ở preflight; chưa triển khai giao diện.** Nhánh `feature/storefront-redesign` kế thừa `ae4d36fddf113d3f871868a8fc0f954bbb7e8c56`, đã đối chiếu remote `feature/catalog-standardization`. Không merge main.

## Quyết định và nghiệm thu

Khách mua hàng là persona giả định, chưa customer validation; chủ dự án nghiệm thu. Vấn đề đã ghi trong Product Audit V2: hero/search đẩy sản phẩm xuống, card dày và CTA lệch, chat che vùng mua trên mobile (U01/U02/F01/U04). Hành động cần hỗ trợ: tìm đúng SKU → xem thông tin → thêm giỏ → xác nhận đơn → theo dõi đơn; giữ luồng tài khoản và trợ lý có grounding.

Baseline: React/TypeScript, CSS tokens, API và nghiệp vụ hiện có; không thêm model, dependency hoặc prototype. Giữ xanh lá, nền sáng, ảnh sản phẩm thật; dùng wireframe đã duyệt và [Design System](DESIGN_SYSTEM.md). Đã đọc BRD, CODEX_PLAN/Roadmap và Product Audit V2 local, không nghiên cứu lại đối thủ.

Dữ liệu là catalog đang công bố; thông tin thiếu giữ trống. Theo handoff trước: 118 SKU/24 mua được, lô 40 SKU còn draft. Đây là số lịch sử, **chưa truy vấn lại trong preflight này**. Không sửa LIVE/giá/tồn, không công bố draft, không tự duyệt. Review `31b40ecf-4c54-495a-b1f0-6a0156bb4cc2`, digest `818e7b414fcce8c3c49bfbd451eb6a78bf2d60a3422000c01dfa0114aa2c5e5c` giữ theo handoff; chưa đo lại digest DB.

DoD chưa đạt: Playwright các luồng mua hàng/tài khoản/đơn/chat tại 1440/1280 và 320/390/414/480 px; bằng chứng trước/sau; keyboard, loading/error/retry và kiểm tra accessibility/hiệu năng cơ bản; targeted regression trên TEST riêng, TypeScript/build/detector, Impeccable và Unslop review cuối. Chỉ số là số kịch bản thực chạy/pass/fail, lỗi JS/API, tràn ngang và bất biến dữ liệu trước/sau, owner chủ dự án; không suy thành conversion hoặc tiết kiệm kinh doanh. Không dùng DEMO/LIVE để test nghiệp vụ ghi. Giữ reservation/COD/VNPAY Sandbox, không thu tiền thật hay gọi LLM chỉ để chụp ảnh.

## Kết quả preflight thực tế

- `git status`, `git worktree list`, `git log`, `git ls-remote origin refs/heads/feature/catalog-standardization refs/heads/feature/storefront-redesign`: base đúng `ae4d36f`; tạo nhánh bằng `git switch -c feature/storefront-redesign ae4d36f`. Giữ 27 dòng diff PROGRESS có sẵn và output local; workspace main có untracked riêng, không sửa.
- `Get-Volume -DriveLetter C,D`: lúc lưu evidence, C còn **785.108.992 bytes (~0,73 GiB)**, D còn **87.535.951.872 bytes (~81,52 GiB)**. Dung lượng C biến động trong phiên; các lượt trước chỉ còn ~0,21–0,33 GiB.
- Docker client/server **27.5.1**; PostgreSQL `retailops_ai-db-1` healthy, `docker exec retailops_ai-db-1 pg_isready` trả accepting connections. Đĩa Docker VHDX nằm trên **C**, dung lượng file khoảng 30,43 GB. Cache/temp trên D không giải quyết được rủi ro thiếu chỗ ghi PostgreSQL trên C.
- Python venv **3.12.2**, Node **26.13.1**, npm **11.20.0**, Git **2.47.1**. TypeScript, Playwright và Edge đã có. Không cài dependency, tải image/browser hoặc xóa database/volume.
- GET `http://127.0.0.1:8016/api/v1/store/status`: **DEMO**, DB `retailops_demo`, revision **ae4d36f**. Listener frontend4180/API8016 chỉ loopback. Giữ runtime cũ; chưa restart sang HEAD bàn giao preflight.
- Đã đọc Impeccable, Unslop, business-product-thinking, fullstack-engineering và Playwright local. Impeccable context chạy được, không tìm thấy PRODUCT.md/DESIGN.md theo convention của skill; tài liệu dự án hiện có vẫn ở docs. Chưa thực hiện thiết kế, critique/audit/polish hoặc security review.

Evidence local ngoài Git: `output/storefront-redesign/preflight.json` và `runtime-before.json`. Chưa chạy build/TypeScript/regression/browser/detector; chưa có ảnh trước/sau. Không có business write hoặc integrity check DB mới trong phiên này.

## Bước tiếp theo

Chủ máy giải phóng dung lượng ổ C, không xóa database/volume. Ngưỡng làm việc đề xuất trước khi chạy lại: tối thiểu **5 GiB trống**, ưu tiên 10 GiB; đây là mức dự phòng vận hành, không bảo đảm mọi bài test đủ dung lượng. Đo lại C/D và vị trí Docker trước khi tiếp tục. Sau đó triển khai trực tiếp Storefront theo brief đã duyệt, chạy đủ gate ở trên, commit theo nhóm chức năng, push và khởi động DEMO đúng HEAD. Chưa hoàn thành Storefront Redesign và chưa đủ điều kiện nghiệm thu.
