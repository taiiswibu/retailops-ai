# Đăng nhập nhân viên

## Decision card và Definition of Done

- **Người dùng/vấn đề.** Admin cấp hoặc khóa tài khoản; Manager làm nghiệp vụ bằng định danh riêng. Token dùng chung trước đây không cho biết nhân viên nào thao tác. Personas và lợi ích vận hành vẫn là giả thuyết, chưa customer validation.
- **Quyết định/owner.** Admin chịu trách nhiệm cấp đúng vai trò, khóa người nghỉ; Manager chịu trách nhiệm thao tác hàng hóa/kho/báo cáo. Backend quyết định quyền ở từng request, không dựa vào việc ẩn nút.
- **Dữ liệu/gaps.** `auth.users` là nhân viên do Admin nhập, không suy ra từ UCI hoặc khách hàng. Chưa có danh sách nhân viên thật. Audit mới dùng `staff:<UUID>` ổn định; audit token cũ giữ nguyên, không gán ngược cho người chưa biết.
- **Baseline.** SQL + Python stdlib scrypt + opaque session, không LLM và không thêm dịch vụ/dependency. Scrypt N=131072/r=8/p=1, salt 16 byte, digest 64 byte; tham số theo [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), API theo [Python 3.12 hashlib](https://docs.python.org/3.12/library/hashlib.html#hashlib.scrypt).
- **Output/action/fallback.** Login bằng username/password, hiển thị tên/vai trò; phiên hết hạn hoặc bị khóa phải đăng nhập lại. Admin dùng Tài khoản nhân viên để cấp/khóa. Login sai trả cùng thông báo, không tiết lộ tài khoản tồn tại.
- **Cổng đo.** 0 token chung vào tuyến nhân viên, Manager không quản lý tài khoản/nguồn Admin, khách không vào staff, không dùng session nhân viên gọi tuyến service; session hết hạn/logout/khóa bị từ chối; audit mutation đúng UUID. Các phép thử local bên dưới là bằng chứng kỹ thuật, không phải số đo tiết kiệm kinh doanh.

## Quyền và vòng đời

| Identity | Quyền |
|---|---|
| Admin | Nghiệp vụ hiện có; nguồn dữ liệu vốn yêu cầu Admin; thêm/liệt kê/khóa/mở tài khoản |
| Manager | Dashboard, Inventory, Catalog, Agent Center, approval theo version và nghiệp vụ cũ; không quản lý tài khoản hoặc các tuyến Admin |
| Service | Chỉ các tuyến service hiện có dành cho n8n; không session/BI/Inventory UI hoặc duyệt nhân viên |
| Customer/guest | Giữ nguyên catalog và session khách/đơn của chính mình; không vào staff |

`RETAILOPS_ADMIN_TOKEN` và `RETAILOPS_MANAGER_TOKEN` không còn được backend chấp nhận. Có thể giữ giá trị local để tương thích cấu hình/script cũ nhưng không dùng để đăng nhập. `RETAILOPS_SERVICE_TOKEN` và credential n8n giữ nguyên; không đặt token trong UI/browser storage. Có header Authorization thì chỉ service credential hợp lệ được xét, không fallback sang cookie nhân viên.

Cookie riêng `retailops_staff_session`: HttpOnly, SameSite=strict, path `/api/v1`, hạn tuyệt đối 8 giờ. DB chỉ lưu SHA-256 của token ngẫu nhiên 32 byte. Login xoay session hiện tại, logout xóa session server và cookie. Khóa/mở tài khoản thu hồi tất cả session của tài khoản, tránh khôi phục cookie cũ. Không khóa chính mình hoặc Admin hoạt động cuối cùng. Thay đổi quyền trong DB được đọc lại mỗi request. Không có API tự đăng ký nhân viên.

Request ghi từ browser cần `X-RetailOps-Action: store` (archive dùng `sandbox`); cross-site bị chặn và API không bật CORS. Login giới hạn 12 lượt/IP/phút và 6 lượt/tài khoản/phút trong DB, trả 429/Retry-After. `RETAILOPS_COOKIE_SECURE=0` chỉ phù hợp localhost HTTP; dùng HTTPS phải bật 1. Không coi MVP là production certification; chưa MFA, tự phục hồi mật khẩu, idle timeout hoặc quy trình đổi mật khẩu bắt buộc.

API: POST `store/staff/login`, GET `store/staff/session`, POST `store/staff/logout`; Admin GET/POST `store/staff/users`, PATCH `store/staff/users/{id}` với `{ "active": false }`. Login nhận `{ "username": "...", "password": "..." }`; không trả hash/salt/token. Audit login/logout/tạo/khóa nằm ở `auth.audit`; nghiệp vụ cũ tiếp tục ghi actor `staff:<UUID>` ở bảng audit/chứng từ hiện có.

## Tạo Admin đầu tiên và sử dụng

API container tự chạy migration `013_staff_authentication.sql` khi khởi động. Không có mật khẩu mặc định và không tạo nhân viên mẫu trong DB vận hành. Khi API healthy, chạy PowerShell:

```powershell
docker exec -it retailops_ai-automation-api-1 python -m retailops.staff admin
```

Nhập mật khẩu hai lần, 12–128 ký tự; terminal nhập ẩn, không đưa mật khẩu vào tham số/history/env. Lệnh chỉ chạy được khi bảng nhân viên trống và có khóa transaction chống bootstrap đồng thời. Sau đó mở [Quản trị](http://127.0.0.1:4173/#/admin), nhập `admin` và mật khẩu vừa đặt. Vào **Hệ thống → Tài khoản nhân viên** để tạo tài khoản Manager/Admin riêng. [Storefront](http://127.0.0.1:4173/#/store) không đổi. API local cổng 8000; n8n local 5678. Không dùng tài khoản fixture từ test cho cửa hàng.

Ba script cá nhân `start.ps1`, `stop.ps1`, `status.ps1` giữ nguyên và ngoài Git theo yêu cầu. Bộ chọn trong script hiện cố định `feature/inventory`; khi worktree chuyển sang nhánh này, `start/status` không chọn được worktree. Phiên này khởi động bằng Compose/Vite trực tiếp, không thay script, credential hay `.env`. Có thể chạy lại từ worktree Staff với cấu hình local hiện có:

```powershell
$env:RETAILOPS_AUTOMATION_SOURCE = (Get-Location).Path
$env:RETAILOPS_WORKFLOWS_HOST = Join-Path (Get-Location).Path 'workflows'
$env:RETAILOPS_PROCESSED_HOST = Join-Path (Split-Path (Get-Location).Path -Parent) 'RetailOps_AI/data/processed'
docker compose -p retailops_ai --env-file ../RetailOps_AI/.env -f ../RetailOps_AI/compose.yaml -f compose.automation.yaml up -d --build --wait db automation-api n8n
Set-Location frontend
npm.cmd run build
npm.cmd run preview
```

Đây là lệnh cấu hình riêng máy hiện tại, không đổi remote hoặc volume. Không chạy hai frontend cùng cổng. Các script cá nhân cần được chủ máy cho phép đổi bộ chọn nếu muốn tiếp tục sử dụng chúng với nhánh Staff.

## Bằng chứng local · 07/12/2026

- `RETAILOPS_TEST_POSTGRES=1`, `OPENBLAS_NUM_THREADS=1`, venv Python 3.12 hiện có: `python -m pytest -q --tb=short`: **41 passed / 125.51s**. Bổ sung sau lượt đó: `python -m pytest tests/test_staff_authentication.py::test_bootstrap_only_once_without_password_in_output -q --tb=short`: **1 passed / 3.35s**. Tổng 42 test riêng biệt đạt, không ghi là một lượt full 42.
- Bao phủ hash/session/logout/expiry/rotation, chống token chung, customer isolation, quyền Admin/Manager/Service, CSRF/rate limit, khóa/mở/thu hồi, actor nhân viên; cùng hồi quy checkout, Inventory/FEFO/PO/stocktake, BI/Agent/report/version/delivery mock và archive. Chỉ fixture tổng hợp trong DB test; không LLM, Telegram thật hoặc payment thật.
- Sau khi tinh chỉnh helper quyền và giữ contract role của archive, `python -m pytest tests/test_staff_authentication.py tests/test_commerce.py tests/test_automation.py tests/test_master.py -q --tb=short`: **12 passed / 46.08s**, gồm bootstrap.
- `npm run check`, `npm run build`, `python -m pip check` đạt. Bundle chính 537.03 kB còn cảnh báo >500 kB vốn có, không ảnh hưởng kết quả build.
- Backup PostgreSQL ngoài repo trước migration; restore vào `retailops_restore_staff_20261207`, migration rollback và chạy lại hai lần đạt. Count trên bản restore và live sau rebuild: historical 1.067.001, products 118, orders 0, staff 0. Không sửa chứng từ, volume, credential, encryption key hoặc workflow n8n.
- API Docker rebuild/healthy; frontend preview 4173 trả health/status/catalog 200, guest staff/session 401, operating=true và test_environment=false. Chưa tạo Admin thật: chủ máy tự chọn mật khẩu bằng lệnh trên.

Các phép thử trình duyệt riêng dùng Edge → Vite 5174 → API 8001 → `retailops_test_staff_browser_20261207`, không phải DB cửa hàng. Đã kiểm tra Admin login → reload giữ phiên → tạo Manager → logout; Manager login, bị chặn quản lý tài khoản, mở Inventory/Agent Center và Storefront. Lỗi HTML pattern của form được sửa và thử tạo tài khoản lại thành công, không còn lỗi regex. Không kích hoạt Agent hoặc LLM. Chi tiết kết quả cuối nằm ở Progress.
