# Design System · checkpoint 1

## Decision card và Definition of Done

- Người dùng: khách mua hàng, nhân viên và quản lý; persona vẫn là giả thuyết, chưa customer validation. Owner nghiệm thu: chủ dự án.
- Vấn đề: control/màu/kích thước khác nhau, ngày phụ thuộc máy khách, mã ngắn có thể trùng; detail chưa đưa focus tới nội dung.
- Quyết định: chuẩn hóa nền tảng hiển thị và tương tác để các milestone sau tái sử dụng. Baseline nhỏ nhất là CSS tokens + React/TypeScript + Intl + dialog native, không AI/framework/dependency mới.
- Dữ liệu: API hiện hữu; VND vận hành tách GBP lịch sử. Thiếu mã đơn nghiệp vụ duy nhất nên dùng UUID đầy đủ. Không suy quy cách/đơn vị, không sửa catalog/giá/tồn.
- Chỉ số kỹ thuật trong phiên local: số kịch bản thực chạy/pass/fail; pageerror; overflow tại 1440/390/320px; focus trở về trigger, Tab trong dialog, Escape và tabs bằng phím. Mục tiêu: không regression ở các kịch bản kiểm. Đây không phải KPI doanh nghiệp hoặc chứng nhận WCAG.
- Guardrail: API/checkout/payment/auth/approval không đổi; DEMO không thành LIVE; dữ liệu kỹ thuật/raw còn ở backend và khu chi tiết. Chụp ảnh public/đã che PII, không trace/profile/credential vào Git.
- DoD: component/formatter được sử dụng trong app thật, typecheck/build, targeted regression và kiểm trực tiếp ảnh desktop/mobile, issue mapping, measured evidence/handoff; dừng cho chủ máy kiểm trước Catalog Quality.

## Quyết định kiến trúc

`frontend/src/ui` chỉ sở hữu hiển thị và state tương tác. Route/module vẫn sở hữu API, permission và mutation. Không thay schema hoặc transaction. CSS dùng token semantic, system font 16px, label 14px, spacing 4/8/12/16/24/32, control tối thiểu 44px, Lucide hiện có. Giữ layout/routes nghiệp vụ; adapter CSS nối component cũ vào nền chung trong checkpoint này.

`formatMoney` hiển thị decimal string qua Intl, không tính tiền; null khác 0, input không hợp lệ không thành 0. VND và GBP có formatter riêng. Ngày nghiệp vụ cố định Asia/Ho_Chi_Minh; date-only không đổi ngày; timestamp thiếu offset báo không hợp lệ. Unit chỉ lấy từ nguồn/API. Status có domain; enum mới giữ nguyên mã kèm nhãn chưa hỗ trợ. UUID đầy đủ là định danh khi chưa có mã duy nhất.

Dialog/drawer dùng `showModal()` để browser quản lý top layer/inert/ESC; wrap Tab/Shift+Tab trong dialog và đóng trả focus về nút mở. Tabs hỗ trợ mũi tên/Home/End; dropdown là disclosure native với Tab/Enter/Escape, không giả menu ARIA. Không innerHTML/eval hoặc lưu credential mới. Các form catalog giữ nguyên version/evidence/release gate.

Nguồn API kỹ thuật: [MDN dialog](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog), [Intl.format decimal strings](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat/format), [WAI tabs](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/). Đây là kiểm API, không khảo sát/prototype sản phẩm mới.

## Phạm vi áp dụng và issue mapping

| Audit | Checkpoint này | Phần còn lại |
|---|---|---|
| U07 | Formatter chung VND/ngày/status/quantity/ID; mã đơn đầy đủ | Migrate dần các màn ngoài phạm vi, raw vẫn giữ |
| U10 | Drawer catalog và đơn hàng: chi tiết vào viewport, focus và Escape | Các màn kho/Agent/approval chưa đổi cấu trúc |
| U06 | Token/control/card/table/navigation chung, loading/error nhất quán | Copy và bố cục từng tác vụ cần milestone riêng |
| H01 | Card Agent ưu tiên trạng thái/ngày; tools/mode/provider/model/token/latency/error trong disclosure kỹ thuật | Chưa tách lại tác vụ/run/usage/QA |
| U11/U14 | Có primitive status/detail, không xóa telemetry | Chưa redesign Monitoring/Data Quality |
| D01/D02/D03 | Chưa sửa dữ liệu | Catalog Quality sau nghiệm thu checkpoint; profile DB lại, cần nguồn và approval |
| U08/U09/U12/U13/U15/U16/F01 | Giữ nguyên luồng/bố cục | Ngoài checkpoint nền tảng |

## Kiểm thử, chạy lại và giới hạn

Kết quả local ngày 09/12/2026:

| Lệnh/kiểm tra | Kết quả thực |
|---|---|
| `npm.cmd run check --prefix frontend` | TypeScript đạt |
| Launcher `-Action start` | `tsc --noEmit && vite build --outDir dist-demo` đạt; main chunk 588,44 kB, còn warning >500 kB |
| `npm.cmd run test:formatters --prefix qa` | 6/6 test đạt: null/0/invalid, decimal string lớn, GBP/VND, quantity, timezone khác Việt Nam, ngày sai, status domain, ID cùng prefix, lỗi mạng |
| `node qa/design-system.mjs --before` | 9 PASS / 1 FAIL: Dashboard tràn tạm thời khi resize; không gọi đây là baseline toàn app |
| `node qa/design-system.mjs` | Lượt cuối 44 PASS / 0 FAIL, Edge thật trên app DEMO; 1440/390/320px, không pageerror/HTTP5xx, không ghi nghiệp vụ |
| Hồi quy Python qua wrapper local gọi `scripts/test_suite.py` | 94 passed / 220,38 giây; DB `retailops_test_design_system_20261209_a`, giữ TEST DB; provider/network/Telegram fixture/mock, không remote CI |
| SQL READ ONLY, repeatable-read, count + digest | 9 bảng được chọn ở DEMO/LIVE không đổi; `payment_receipts` chưa tồn tại ở schema LIVE được ghi rõ, không migrate |
| API public catalog trước/sau | 118 SKU, 24 mua được; thiếu package 66, trong nhóm mua được 11/24; thiếu brand 23, name_vi 19, category 20, image 18; checksum trường catalog không đổi |

Browser kiểm: Storefront, giỏ (qty 2/tổng theo API/reload/xóa) và 33 tuyến trong navigation Admin, gồm trang tham chiếu mới. Drawer catalog còn form/evidence/publish gate, drawer đơn, modal, tabs End/mũi tên, dropdown Escape, menu mobile, login/restore/logout/guest401. Loading/error được **inject bằng intercept mạng**, khác lỗi thật. Nút chính đo cao >=44px và tương phản chữ 7,18:1; không suy ra toàn app đã đạt WCAG. Browser timezone Pacific/Honolulu giúp kiểm formatter không phụ thuộc máy khách. Archive không có browser runtime riêng trong lượt này; adapter ngày của archive được typecheck/unit-test, không gọi là đã browser-test archive.

Hai lỗi UI trong lượt đầu đã sửa: focus Tab có thể ra BODY sau control cuối của native dialog; grid tham chiếu bảng ép rộng mobile. Dashboard canvas tràn trong khoảng chờ ResizeObserver được giới hạn trong `.plot`, không ẩn overflow toàn trang. Harness sửa mask header sau modal để không che nhầm barcode/UUID, đợi ảnh tải, reset tab trước đo contrast; lỗi harness không tính là lỗi ứng dụng.

Ảnh đã xem trực tiếp, chỉ lưu local trong `output/playwright/design-system/`: `before-store-desktop.png` / `after-store-1440.png`, `before-catalog-390.png` / `after-catalog-390.png`, `after-catalog-drawer-390.png`, `after-order-drawer-390.png`, `after-components-390.png`, `after-agents-1440.png`. Header/khách/địa chỉ được mask; barcode/UUID giữ rõ khi không phải PII. JSON aggregate, log và ảnh không commit. `before-db.json`/`after-db.json` chỉ có counts/digests, không customer export hoặc dump.

Giới hạn: chưa real iOS/screenreader, chưa customer validation; browser không tạo checkout/phê duyệt/giao dịch. Bất biến nghiệp vụ có kiểm hồi quy PostgreSQL và digest, không tuyên bố production certification. Catalog thiếu dữ liệu, F01 chat, các màn detail kho/approval và bundle warning vẫn còn. Không tự nhận tất cả màn đã migrate.

Chạy từ PowerShell 7 với launcher có guard hiện hữu:

```powershell
pwsh -NoProfile -File scripts/demo.ps1 -Action start -Root D:/Code/project_AI/RetailOps_AI -Revision feature/design-system -NoBrowser
pwsh -NoProfile -File scripts/demo.ps1 -Action status -Root D:/Code/project_AI/RetailOps_AI -Revision feature/design-system -NoBrowser
```

Khi đang có runtime cũ, dùng cùng tham số với `-Action stop` trước `start`. Không dùng Windows PowerShell 5.1 cho launcher UTF-8. Không đổi/commit launcher cá nhân hoặc tắt check HEAD/ref/sourceHash/DB/port. Rollback bằng stop nhánh đang chạy, checkout release khi working tree phù hợp rồi start với đúng revision; không reset hoặc sửa dữ liệu.

URL nghiệm thu: [Storefront](http://127.0.0.1:4180/#/store), [Catalog](http://127.0.0.1:4180/#/admin/catalog), [Tham chiếu component](http://127.0.0.1:4180/#/admin/design-system). Khu Admin dùng tài khoản DEMO hiện có. Selector Git **local** trỏ `feature/design-system` và worktree `_data`; launcher cá nhân giữ ngoài Git.

Để lặp browser suite từ repo root, đặt `QA_STAFF_CREDENTIAL` trỏ tệp DPAPI DEMO có sẵn rồi chạy `node qa/design-system.mjs`; không nhập password vào command/source/chat. Hồi quy dùng guard trong `scripts/test_suite.py`, loopback và TEST DB mới; wrapper local chỉ đọc allowlist password/port DB vào RAM. Không dùng DB DEMO/LIVE cho tests.

Checkpoint kế tiếp: chỉ sau chủ máy xem/duyệt nền tảng này mới checkout `feature/catalog-standardization`, profile lại database, chuẩn bị evidence/revision/approval cho từng SKU. Nhánh kế thừa checkpoint Design System; chưa có thay đổi catalog hoặc LIVE.
