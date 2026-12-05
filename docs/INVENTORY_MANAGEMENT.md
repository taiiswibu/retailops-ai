# Quản lý kho và nhà cung cấp

## Decision card và giới hạn dữ liệu

Personas quản lý, nhập hàng, kho và bán hàng là giả thuyết chưa xác nhận khách hàng.
Quản lý quyết định đối tác, duyệt PO, giá và điều chỉnh; kho nhận hàng theo chứng từ khi hàng tới;
bán hàng cần kiểm tồn trước checkout. Thiếu chứng từ nhập thật thì không mở bán.
Nguồn bắt buộc: catalog retail đã xác minh, xác nhận nhà cung cấp–SKU, PO, phiếu nhận, mã lô,
hạn dùng thực khi bắt buộc, giá nhập từ chứng từ. Không lấy UCI hoặc giá tham chiếu làm tồn/giá vốn.

Baseline là form, state machine và SQL trong modular monolith FastAPI/PostgreSQL hiện có.
Không cần ML/LLM để duyệt hoặc tính tồn. Benefit giảm sai sót là giả thuyết, chưa đo ROI.
Owner nghiệm thu là quản lý cửa hàng; owner đối soát là kho. Trong mỗi lần test:
ledger phải khớp lô, nhận retry tăng 0 dòng, không có available âm, request trái quyền bị chặn.
Phép đo kỹ thuật test tách khỏi validation với cửa hàng thật.

## Nhà cung cấp

Sidebar Nhà cung cấp hỗ trợ tạo, sửa có expected_version, tìm mã/tên, lọc trạng thái,
phân trang, ngừng sử dụng và chi tiết. Liên kết SKU chỉ sau khi nhập bằng chứng.
Bearer Admin/Manager theo mô hình quyền hiện tại; service/customer không được ghi.
Chưa có phân quyền riêng cho từng nhân viên kho: các chức danh nghiệp vụ chưa được cấp role mới.
Không seed nhà cung cấp vào database vận hành.

## PO, nhận hàng và ledger

`draft → submitted → approved → partially_received → received`. Rejected có thể trình lại;
hủy chỉ trước khi có lượng chấp nhận, reject/cancel cần lý do, mỗi action kiểm version.
Nhận hàng khóa PO, khóa SKU theo thứ tự, kiểm giá và lượng còn lại. Rejected không tăng tồn,
có thể giao bù trong lượng chưa chấp nhận. Không nhận tổng physical vượt outstanding trong một lần.
Ngoại lệ giá/số lượng cần PO bổ sung được duyệt. Khóa nhận UUID toàn cục + fingerprint nội dung;
retry nguyên payload trả cùng phiếu, payload khác trả 409. Commit chứa receipt, batch, movement và trạng thái PO.
Chứng từ lưu mã/tham chiếu văn bản, chưa upload file nhị phân.

Ledger cũ `reserve < 0`, `release > 0` giữ nguyên. On-hand là tổng movement vật lý;
reserved là `−sum(reserve,release)+sum(sale)`; available = on-hand − reserved.
Sellable loại batch blocked, hết hạn hoặc thiếu hạn bắt buộc; catalog/public available dùng sellable.
Lô có hạn xuất FEFO; lô không hạn dùng FIFO theo received_at/id. Ngày hết hạn bao gồm ngày in trên nhãn,
chặn từ ngày tiếp theo theo Asia/Ho_Chi_Minh. Ngưỡng 7/15/30 là chính sách cửa hàng, không phải luật thực phẩm.
Expiry-required cấu hình theo SKU, chưa tự suy luận từ taxonomy chưa xác minh.

Migration 010 backfill receipt/hold cũ vào lô legacy, giữ nguyên movement ID/quantity,
cost/expiry chưa biết giữ null. Không tự gán chứng từ/cost/hạn. Trigger cấm update/delete ledger,
projection lô chỉ thay đổi qua movement, constraint `0 <= reserved <= on_hand`.
API nhận cũ chỉ được mở bằng flag explicit trong fixture tương thích; UI vận hành nhận qua PO.
Giá nhập PO/chứng từ khác giá vốn theo batch, khác giá tham chiếu và sale price đã duyệt.
Chưa có promotion; chưa tính profit/doanh thu tự động.

Checkout khóa customer/idempotency rồi SKU có thứ tự và FEFO batches. Phân bổ reservation lưu theo order/batch.
Backend worker kiểm hạn giữ mỗi 30 giây, xử lý tối đa 100 đơn/lượt, dùng order row lock/SKIP LOCKED.
TTL mặc định đề xuất 15 phút được cấu hình tại UI, chỉ áp dụng đơn mới. Hủy/expiry/confirm cùng khóa order;
release/consume đúng một lần. Confirm chỉ là xác nhận xuất kho thủ công theo chứng từ, không xác nhận thanh toán.
Giữ hàng quá hạn không được confirm. Payment callback thật là milestone sau.

## Kiểm chứng P0 local

- PostgreSQL riêng: `pytest tests/test_inventory.py -q --tb=short`: 5 passed / 11.87s.
  Supplier/quyền, PO transition, receipt partial/over/duplicate/rollback, FEFO/concurrency,
  expired batch, cancel/expire/dispatch races và nâng cấp signed ledger có rollback.
- Hồi quy toàn bộ trước bổ sung dispatch/guard cuối: 29 passed / 60.80s; nhóm inventory/catalog/admin
  sau dispatch: 7 passed / 17.56s. Sẽ chạy full lần cuối ở bàn giao.
- TypeScript/check/build đã chạy đạt; cảnh báo bundle >500 kB hiện có tiếp tục ghi nhận.
- Playwright Edge trên `127.0.0.1:5174` → FastAPI `8001` → database riêng
  `retailops_test_inventory_browser`: tạo supplier → xác nhận SKU → tạo/trình/duyệt PO → nhận 5
  vào lô `TEST-LOT-UI` → duyệt giá bán 15.000 VND test → khách giữ 1 → hủy.
  SQL/API xác minh 5/1/4 rồi 5/0/5 on-hand/reserved/available. Mobile store 390/390 px.
  GTIN 8076809513739 và metadata là bản sao catalog có nguồn thật; supplier/chứng từ/giá/số lượng/khách là test.
- Backup ngoài repo `D:/Code/backups/retailops_inventory_20261205/postgres.dump`, 23.642.094 bytes;
  đã restore vào `retailops_restore_inventory_check`: historical 1.067.001, retail products 118,
  orders 0, movements 0, reports 3. Chưa dùng backup để ghi đè DB vận hành.
