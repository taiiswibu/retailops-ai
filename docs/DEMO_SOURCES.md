# Dữ liệu Demo và nguồn giá

Decision card: người trình diễn cần thao tác mua và quản lý nhiều SKU; LIVE thiếu giá bán và tồn thật. Baseline là database riêng và các API nghiệp vụ đang có, không AI. Mục tiêu đo được: ít nhất 20 SKU có thể mua, ledger đối soát, chạy lại seed không nhân stock; không ghi giao dịch mô phỏng vào LIVE. Persona và lợi ích chưa được khách hàng xác nhận.

`retailops.demo_seed` chỉ ghi `retailops_demo`, chỉ gọi API loopback cổng 8016 đã xác nhận `demo=true`. Source connection mở transaction READ ONLY. Chỉ allow-list categories, brands, sources, products, revisions; không copy khách hàng, mật khẩu, session hoặc giao dịch. Giữ UUID, barcode, nguồn, thời điểm và nội dung gốc của 118 SKU. Chạy lại chỉ thêm metadata thiếu, không ghi đè dữ liệu đã có.

24 SKU có tên Việt và ảnh đã được xác minh được chọn theo SKU ổn định. Supplier `DEMO-SUPPLIER`, PO `DEMO-INITIAL-24`; nhập 30 đơn vị/SKU, giá vốn 10.000–33.000 VND và giá bán 15.000–38.000 VND theo thứ tự SKU. **Các số này hoàn toàn mô phỏng, không phải giá thị trường hoặc đề xuất định giá.** Lô, hạn dùng (ngày seed + 730 ngày), chứng từ và supplier đều DEMO. Không thay đổi metadata thật để giả nhận diện sản phẩm. Seed đăng nhập nhân viên, tạo liên kết supplier, chính sách hạn dùng, PO, submit/approve, receipt, rồi duyệt giá qua API hiện có; không sửa projection hoặc ledger bằng SQL. Audit mang UUID nhân viên Demo.

Rerun không tự bù tồn đã mua, không tăng receipt, price hoặc movement. PO bị người dùng đổi trạng thái bất thường thì dừng để review. Không reset hoặc xóa dữ liệu. Sau 730 ngày, stock hết hạn phải được bổ sung bằng quy trình nghiệp vụ Demo, không bỏ gate expiration.

## Khảo sát giá tham chiếu 07/12/2026

HTTPX GET API công khai `https://prices.openfoodfacts.org/api/v1/prices?currency=VND&size=50&page=1`, thu thập 09:17:07 UTC (16:17 giờ Việt Nam), HTTP 200, 4 quan sát. Chỉ barcode **8076809513739 / Barilla Basilico 400 g** khớp catalog hiện tại: 99.000 VND, ngày quan sát 03/12/2026, [record 371455](https://prices.openfoodfacts.org/api/v1/prices/371455). Metadata thật đã có reference này; không tạo giá tham chiếu mới hoặc dùng nó làm giá bán Demo. Ba barcode còn lại không có trong catalog 118, không gán sang sản phẩm tương tự. Chi tiết response rút gọn lưu local `output/demo/reference-research.json`.

Khảo sát thêm [iCheck cùng GTIN](https://icheck.vn/san-pham/sot-barilla-vi-ca-chua-400gr-8076809513739) tìm thấy 118.000 VND, nhưng trang tự ghi dữ liệu chưa được nhà sản xuất/chủ sở hữu cung cấp và chưa đủ thông tin. Không có cấp phép feed hoặc xác minh quy cách/thời điểm giá đủ để ingest. Chỉ ghi ứng viên, không đưa vào catalog hoặc gọi là giá đã xác minh. Không crawl hàng loạt, vượt giới hạn truy cập hay sử dụng giá từ snippet để bán hàng. Chưa có nguồn mới đủ điều kiện; chất lượng ưu tiên số lượng.

## Kiểm chứng thực tế seed

Lần đầu qua API tạo 1 supplier, 1 PO đã duyệt, 1 receipt, 24 batch, 24 movement, 24 giá bán; tổng stock 720 đơn vị. Chạy lại không đổi các số đếm này. LIVE kiểm tra đọc trước/sau rerun vẫn 118 sản phẩm, 0 supplier/PO/receipt/batch/movement/giá bán/đơn hàng; có 1 khách hàng có sẵn, không đọc định danh và không nhận là tài khoản do seed tạo. Bằng chứng local: `output/demo/seed-verification.json`. Các lượt mua browser nghiệm thu sau đó sẽ tạo giao dịch thêm **chỉ trong Demo**.

Credential Admin Demo sinh ngẫu nhiên, hash bằng cơ chế staff hiện có; không có mật khẩu mặc định trong source. Bản bàn giao local `../RetailOps_AI/.env.demo-admin.credential.xml` mã hóa DPAPI và ACL chỉ tài khoản Windows hiện tại, nằm ngoài Git. Chỉ giải mã trên máy cá nhân, không gửi password/cookie/token lên chat hoặc đưa vào screenshot/log.

Fingerprint độc lập của toàn bộ metadata: 118 SKU, 237 revisions cùng sources/brands/categories, SHA-256 hai database cùng `62afea8789200968501c4e248d611b90fb23f5548e0ecc1016ddd94ae0fb2ada`. Không đưa policy kho hoặc số tồn mô phỏng vào fingerprint metadata. Bằng chứng local `output/demo/metadata-verification.json`; không export khách hàng.

## Tái lập seed

Khởi động Demo và bootstrap Admin trước theo hướng dẫn runtime. Sau đó chạy từ worktree (mật khẩu nhập ẩn; không dùng tham số dòng lệnh cho secret):

```powershell
@'
import os
from psycopg.conninfo import make_conninfo
from retailops.demo_runtime import configure
configure('../RetailOps_AI')
os.environ['RETAILOPS_DEMO_SOURCE_DSN'] = make_conninfo(
    host=os.environ['PGHOST'], port=os.environ['PGPORT'],
    user=os.environ['PGUSER'], password=os.environ['PGPASSWORD'], dbname='retailops')
from retailops.demo_seed import main
main()
'@ | ..\RetailOps_AI\.venv\Scripts\python.exe -
```

Để nhập mật khẩu tương tác, terminal phải có console TTY; nếu pipeline Python trên Windows không nhận getpass, dùng `python -m retailops.demo_runtime seed --root ../RetailOps_AI` khi runtime cung cấp action này. Không chuyển password thành tham số hoặc lưu plaintext. Seed yêu cầu Admin hợp lệ và không tạo session/token bypass. Ba test safety (`python -m pytest tests/test_demo_seed.py -q`) thực tế **3 passed / 0.81s**, chặn destination LIVE trước source access, chặn API LIVE và remote trước database access.
