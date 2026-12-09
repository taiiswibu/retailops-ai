# Storefront Redesign · 09/12/2026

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
