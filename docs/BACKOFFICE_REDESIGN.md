# Backoffice V2

## Decision card

Nhân viên bán hàng xử lý đơn, nhân viên kho đối chiếu chứng từ và quản lý quyết định duyệt/thu tiền. Đây là persona giả định, chưa phỏng vấn cửa hàng. Pain point từ Product Audit V2: menu nhiều tầng, việc cần làm nằm dưới metrics, chi tiết nhiều mã kỹ thuật và dữ liệu lịch sử dễ lẫn vận hành.

Baseline React/SQL/API hiện hữu, không LLM, không backend/schema mới. Dữ liệu: staff/bi, payments/summary, inventory/analytics, catalog/revisions, hồ sơ và đơn staff; quyền và mutation vẫn kiểm tại server. Thiếu dữ liệu retail đủ dài để áp RFM/forecast hoặc suy doanh thu kế toán. Không dùng UCI thay thế VND.

Quyết định: mở đơn cần xử lý, đối chiếu tiền chưa thu, kiểm lô cận/hết hạn và kiểm nguồn catalog trước khi duyệt. Owner tác vụ hiển thị theo vai trò nghiệp vụ, không phải assignment giả cho một tài khoản. Owner nghiệm thu kỹ thuật là chủ dự án.

DoD: tám nhóm điều hướng; route nghiệp vụ vẫn truy cập được; tiền thu khớp API riêng, cảnh báo kho dẫn tới chứng từ; tên/ảnh/giá ưu tiên trước mã; UUID đầy đủ trong chi tiết có copy; drawer focus/Escape/return; desktop và mobile không tràn trang; retry/empty/loading; regression Storefront; không business write DEMO hoặc thay quyền. Metric là số kiểm tra có bằng chứng và số request ghi ngoài login bằng 0, không quy thành ROI.

## Thiết kế và ranh giới

Kế thừa docs/DESIGN_SYSTEM.md và wireframe A trong Product Audit V2 đã được chủ dự án duyệt ở checkpoint trước. Surface Operate, triển khai bằng code trên nhận diện xanh hiện có, không tạo visual world/prototype hoặc hỏi lại quyết định đã chốt. Impeccable context không nhận các tên tài liệu riêng của repo; tài liệu/ảnh thật được đọc trực tiếp. Không cài hook/skill hoặc đưa skill cá nhân vào Git.

Menu chính tám nhóm; tác vụ con ở thanh ngữ cảnh, cuộn ngang riêng trên mobile. Cài đặt chứa chính sách kho; AI Automation cùng shell. Staff-users chỉ xuất hiện với role admin hiện có; API và guard trực tiếp vẫn giữ. Ảnh catalog dùng Photo cùng nguồn/guard Storefront; tên kho tra đúng SKU từ staff catalog của dòng đang hiển thị, không join suy đoán theo tên.

Dashboard: tiền hàng của mọi đơn gồm đơn hủy được ghi rõ, chưa gồm phí giao và không gọi là doanh thu. Tiền thu theo receipts; tiền chưa thu chỉ nhóm đơn đủ điều kiện của payment summary, không trừ hai population khác nhau. Kho theo snapshot hiện tại, không cộng các đơn vị khác nhau. Timestamp có offset do Python dùng dấu cách được chuẩn hóa để hiển thị, timestamp thiếu offset vẫn bị từ chối.

UCI Sales/RFM/forecast được tái sử dụng dưới Báo cáo → UCI lịch sử GBP. Runtime vận hành hiện trả 404 có chủ đích cho tuyến lưu trữ; UI ghi chưa truy cập/xác minh được nguồn và cho retry, không kết luận database thiếu snapshot từ lỗi request. Chưa kiểm được các phân tích lịch sử trong DEMO này; cần dịch vụ/route lưu trữ hợp lệ ở gate tích hợp. Không gán số DEMO vào UCI, nhập dataset hoặc sao chép database để làm đẹp màn hình.

## Bằng chứng

Lệnh và số đo cuối được ghi ở PROGRESS.md; ảnh/log ngoài Git tại output/playwright/backoffice-before và backoffice-after. Ảnh che dữ liệu tài khoản/email, không có profile/trace/credential. Kiểm kỹ thuật không thay thế customer validation, WCAG certification, load test hoặc kiểm thiết bị iOS thật.

Lượt cuối `node qa/backoffice-redesign.mjs`, output backoffice-final: 34/34 PASS, 0 pageerror/HTTP5xx bất ngờ/0 business write; chỉ login staff. 18 route nghiệp vụ, API payment/stock, 6 viewport 320–1440, drawer ID/phím/focus, search empty, hồ sơ khách và Storefront source/search/detail/cart. DOM Range kiểm tên sản phẩm không vượt cột sau sửa wrap. Historical check chỉ xác minh unavailable boundary404, không phải analytics PASS.

TypeScript/Vite, QA syntax và formatter6/6 đạt. Lượt TypeScript đầu bắt import dư và sai props Pagination; đã sửa/rerun. Browser từng timeout: một lỗi chọn textbox thay vì searchbox của harness, và lỗi Photo loading overlay thật chặn menu; đã sửa containment và kiểm lại. Impeccable/Unslop phản biện hai finding (copy lịch sử, tên kho lấn cột), sửa một batch và recapture cùng viewports; kết luận verdict pass được ghi riêng trong handoff. Không chạy lại backend full suite ở milestone chỉ presentation; full regression bắt buộc ReleaseV2. Main chunk615,36kB còn warning, chờ gate code splitting.
