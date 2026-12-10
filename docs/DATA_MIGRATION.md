# Chuyển đổi dữ liệu và quay lui

## Mốc an toàn hiện tại

Baseline đã kiểm tra ở commit `814e39a` trên `feature/day4-real-data`. Có ref backup local và Git bundle được `git bundle verify` xác nhận. Master hiện hành đã export trước thay đổi như một snapshot so sánh, giữ local. Đây là bản sao mã/định nghĩa workflow. Foundation không sửa schema, dữ liệu, credential hoặc volume. Backup đầy đủ PostgreSQL và n8n là gate bắt buộc trước migration vận hành đầu tiên.

| Hiện có | Quyết định |
|---|---|
| `historical` · 4 bảng | Giữ snapshot UCI và các tuyến KPI/forecast/RFM. Dữ liệu lại không cần tải hay nhập lại khi nâng cấp store. |
| `sandbox` · 11 bảng | Giữ demo checkout, session, đơn, event, hỗ trợ. Không đưa tài khoản, giỏ, đơn fixture hoặc báo cáo demo vào store vận hành. Giữ đơn test trong môi trường riêng. |
| `open_catalog` · 7 bảng | Giữ raw đã lọc trường, jobs, release và ước giá có nguồn. Chỉ map GTIN sang SKU thật khi quản lý duyệt. Pilot 118 mục không mặc định trở thành hàng đang bán. |
| `automation` · 9 bảng | Giữ approvals, audit, báo cáo và WF10. Gắn phạm vi dữ liệu và namespace loại run khi bổ sung nghiệp vụ. |

## Trình tự migration store

1. Chốt cửa sổ triển khai, revision, số đếm/hash, Docker images/tag và RPO/RTO. Tạo backup dùng `pg_dump` custom format qua tài khoản đủ quyền. Backup định nghĩa n8n và metadata/config được mã hóa ở nơi lưu riêng, tách khóa n8n hiện hành. Nếu cần backup SQLite/volume, lấy snapshot nhất quán khi dừng ghi trong cửa sổ đã duyệt. Không copy nguyên file đang ghi để nhận là backup nhất quán.
2. Restore vào instance PostgreSQL và n8n riêng, cổng loopback khác, outbound gửi thông báo tắt hoặc mock. Đo thời gian và đối chiếu schema, số lượng, SHA catalog, snapshot đang active, tổng GBP/VND riêng, credential mapping và workflow settings. Không thử restore đè volume vận hành.
3. Mở rộng schema tương thích trước. Thêm store, inventory, payment và quyền theo feature flag. Migration có version và lock, diễn tập trên bản khôi phục riêng. Seed chỉ schema và dữ liệu cấu hình hợp lệ. Backfill SKU staging từ nguồn có quyền, mapping theo GTIN và duyệt diff. Nhập giá bán, tồn đầu kỳ và giá vốn từ chứng từ đã xác nhận.
4. Kiểm cổng dữ liệu và chạy smoke trước khi đổi con trỏ release. Chạy song song read-only để đối soát. Cửa hàng mới hiển thị trống khi chưa công bố catalog. Không dùng UCI hoặc sandbox để lấp dữ liệu vận hành.
5. Nếu có sai lệch, tắt checkout mới, giữ worker đối soát sự kiện tiền còn tồn, đưa đọc về bản SKU phát hành trước đã duyệt hoặc rỗng. Revert ứng dụng về revision tương thích trên cùng dữ liệu khi cần. Forward-fix các giao dịch đã commit. Rollback bản catalog không đổi snapshot đơn. Nếu phải restore vì hỏng dữ liệu, đối chiếu lại payment/stock event phát sinh từ điểm backup trước khi mở ghi.
6. Chuẩn bị runbook owner, cách xác định mốc dừng, lệnh kiểm count/hash, dấu vết approval và phương án thông báo nội bộ. Contract hoặc bỏ cột là release riêng, chỉ sau khi không còn caller phụ thuộc và đã đo restore.

Ba script cá nhân trỏ branch Foundation, giữ mã hóa n8n và volumes hiện có. Không đưa dump, export có bí mật, fixture khách hàng hoặc script cá nhân lên Git.

Bản cắt chuyển Catalog đã chạy. Xem [bằng chứng backup/restore và thao tác quay lui](OPERATING_CATALOG.md#cắt-chuyển-và-quay-lui).
