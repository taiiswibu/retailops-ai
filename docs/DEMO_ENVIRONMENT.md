# Demo riêng cho trình diễn

## Quyết định và cổng nghiệm thu

Người trình diễn cần thử mua hàng và quản lý đơn trên catalog thật mà không đưa giá/tồn giả vào LIVE. Baseline là database riêng và quy trình SQL/API hiện có, không LLM. Metadata 118 SKU, nguồn, ảnh, barcode và giá tham chiếu được sao chép chỉ đọc; giá bán, giá vốn, supplier, PO, lô, hạn dùng và giao dịch DEMO là mô phỏng. Không suy ra giá thị trường hay doanh thu thật từ Demo.

Tiêu chí: ít nhất 20 SKU có giá được duyệt và tồn qua receipt/ledger; browser thực hiện giỏ nhiều sản phẩm, tài khoản, địa chỉ, checkout và staff xử lý đơn. Người vận hành chịu trách nhiệm bảo quản mật khẩu và dữ liệu Demo. Không thanh toán trực tuyến hoặc thông báo thật.

## Khởi động bền vững

API Demo chỉ loopback `8016`, frontend `4180`, database cố định `retailops_demo`. PostgreSQL local hiện có được tái sử dụng; không xóa volume. Demo không khởi động hoặc đổi n8n. Cookie nhân viên/khách có hậu tố `_demo`; localStorage giỏ khác origin cổng. Dashboard/Agent dùng database đang chạy, không truy vấn chéo LIVE.

Ba script cá nhân ngoài Git nhận `-Demo` hoặc `-Live`. Từ workspace chính:

```powershell
.\start.ps1 -Demo -NoBrowser
.\status.ps1 -Demo
.\stop.ps1 -Demo
.\start.ps1 -Live -NoBrowser
```

Lần đầu trên máy mới, dùng launcher có trong Git với worktree/revision rõ ràng:

```powershell
.\scripts\demo.ps1 -Action init -Root D:\Code\project_AI\RetailOps_AI -Revision feature/demo-environment
.\scripts\demo.ps1 -Action bootstrap -Root D:\Code\project_AI\RetailOps_AI -Revision feature/demo-environment
```

Bootstrap hỏi mật khẩu ẩn, không mật khẩu mặc định; không đổi tài khoản đã có. Admin dùng username `demo-admin` tại `http://127.0.0.1:4180/#/admin`. Tạo tài khoản khách DEMO riêng trên Storefront. Không dùng thông tin khách hàng thật.

Có thể chạy seed bằng launcher (hỏi mật khẩu ẩn):

```powershell
.\scripts\demo.ps1 -Action seed -Root D:\Code\project_AI\RetailOps_AI -Revision feature/demo-environment
```

Tài khoản đã tạo trên máy này: `demo-admin`. Mật khẩu bàn giao nằm ngoài Git, mã hóa DPAPI chỉ tài khoản Windows hiện tại đọc được. Chủ máy có thể xem trong terminal riêng (không chụp hoặc gửi nội dung):

```powershell
(Import-Clixml D:\Code\project_AI\RetailOps_AI\.env.demo-admin.credential.xml).GetNetworkCredential().Password
```

Seed `python -m retailops.demo_seed` chỉ chấp nhận database `retailops_demo` và API loopback8016 xác nhận DEMO. Cần cấu hình PG và `RETAILOPS_DEMO_SOURCE_DSN` trong RAM; mật khẩu Admin hỏi ẩn. Không đặt credential trong command line, log hay file Git. Seed chỉ chép metadata và gọi API được xác thực; chạy lại không tự bù hàng đã bán. Sau khi dùng hết tồn, tạo PO/nhận hàng DEMO mới bằng Admin.

`http://127.0.0.1:4180/#/store` là Demo; `http://127.0.0.1:4173/#/store` vẫn là LIVE. Hai môi trường có thể chạy đồng thời. Chỉ dừng Demo không dừng PostgreSQL/LIVE/n8n. Dịch vụ chạy nền đến khi stop hoặc tắt máy; sau khởi động Windows chạy lại start. Không tự mở ra Internet.

## Giới hạn

Payment Provider chưa tích hợp; trạng thái thanh toán vẫn unpaid. Mua ngay chỉ thêm vào giỏ rồi chuyển đến kiểm tra checkout, không bỏ bước xác thực giá/tồn/người nhận. Phiên bản DEMO này không chứng nhận production và không cung cấp giá thị trường cho SKU chưa có nguồn khớp.

Kết quả thực đo, nguồn giá và đường dẫn bằng chứng được ghi trong PROGRESS khi bàn giao.
