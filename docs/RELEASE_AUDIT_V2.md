# RetailOps AI · Portfolio V2 release audit

## Quyết định và phạm vi

Người xem portfolio, quản lý và IT cần tự kiểm tra luồng mua hàng, nhập kho, báo cáo có nguồn và automation có cổng duyệt. Đây là persona giả định; chưa đo tại cửa hàng thật. Baseline là SQL/Python, state machine, rule-based QA và con người phê duyệt. LLM chỉ giúp giải thích/tìm thông tin có nguồn. Chủ dự án là owner nghiệm thu; staff/manager xử lý ngoại lệ, IT theo dõi Gateway/incident. Chỉ dữ liệu TEST được dùng cho giao dịch/fault. Không coi COD mô phỏng là tiền thu thật hoặc UCI GBP là doanh thu hiện tại.

DoD release: full pytest trên TEST mới, TypeScript/build/QA checks, Edge thật ở desktop/mobile, nguồn DEMO/LIVE/TEST tách biệt, approval version/digest/outbox, Master và Gateway có bằng chứng, README/ảnh/CI/PR/ZIP đã lọc. Guardrail: catalog chỉ công bố khi review/payload/evidence chính xác; không bật lịch, gửi Telegram thật, ghi LIVE, deploy production, merge main hoặc force push.

## Checklist hiện tại

| Hạng mục | Trạng thái | Bằng chứng đúng phạm vi |
|---|---|---|
| Catalog Standardization | BLOCKED | Review 40 SKU/23 price binding vẫn draft; nhãn Milo là chai, tên “bột” chưa có nguồn. Public118/24, không có số sau công bố |
| Storefront | PASS DEMO/TEST | DEMO catalog/search/detail/cart 26/26, không write; TEST đăng ký/login/địa chỉ/COD pickup+delivery/theo dõi/hủy, 6/6 browser checks |
| Backoffice | PASS giao diện | 34/34 browser checks, 320–1440px, dashboard/đơn/catalog/kho/khách/báo cáo; TEST staff hoàn tất COD unpaid rồi ghi một receipt có chứng từ |
| Kho | PASS TEST | Manager browser tạo supplier, gắn SKU, xác nhận expiry policy, PO draft→submit→approve→receipt 3 đơn vị→movement; 7 bước PASS. SKU có reservation bị chặn đổi policy 409 đúng guardrail |
| UCI historical BI | PASS chỉ đọc | Active snapshot 1.067.001 dòng; route staff riêng trả GBP, guest401/service403, route legacy404; Sales/RFM/forecast/quality render desktop/mobile, artifact forecast khớp SHA. Không dùng cho DEMO VND |
| Agent/Approval | PASS DEMO/TEST | DEMO10/10, TEST11/11 browser checks; version cũ409, digest/outbox/replay, Telegram mock; không gửi thật |
| Browser QA/Incident | PASS TEST có giới hạn | Runner9/9 TEST; fault catalog503→QA FAIL→incident report v1 approved→retest9/9 PASS/replay cùng run. Harness gọi trực tiếp, không gọi là n8n execution |
| n8n Master | PASS webhook read-only; lịch tắt | ID RetailOpsDay3Master, 86 node/4 schedule disabled, timeout240s, owner/credentials giữ nguyên; execution68/69 replay,70 sau publish và **71 trên code Release V2**; DEMO8 PASS/COD BLOCKED, 8 bảng nghiệp vụ bất biến |
| OpenClaw | PASS Gateway/tools, Gemini BLOCKED | Ready, 4 read200/2 invalid write structured reject/11 deny404. Groq tool loop thành công; Gemini chưa hoàn tất và chưa có kết luận nguyên nhân |
| n8n owner UI / OpenClaw Control UI | BLOCKED quyền giao diện | Webhook/export/health/API kiểm riêng; không đăng nhập owner hoặc nhập Gateway token vào browser để tạo ảnh giả |
| VNPAY merchant/Telegram thật/schedule | BLOCKED/NOT TESTED | Mock contract đạt; thiếu merchant HTTPS và quyền riêng cho gửi/bật lịch |
| Full backend / frontend / CI | PASS local và PR #22 | Full suite lần đầu120 PASS/1 FAIL do cờ staff DEMO kế thừa; lần hai120 PASS/2 FAIL do `database()` direct caller; targeted4 PASS sau sửa, full cuối **122/122 PASS/215,15 giây**. Build code split PASS. GitHub Actions PR run48566927976: backend/frontend PASS trên `c68b742`; commit tài liệu cuối cần check riêng |

## Bằng chứng và số đo

- DEMO public trước/sau các thay đổi giao diện: 118 SKU, 24 có thể mua; 277 revisions, 24 sale prices, 48 stock movements, 10 orders tại baseline catalog. Review vẫn draft, không đo completeness “sau công bố”. Thiếu tên Việt19, brand23, package66, category20, image18 trên 118 SKU. Lịch sử giá/binding 23/23 và revision40/40 đã đối chiếu chỉ đọc trong [catalog handoff](PORTFOLIO_V2.md). Master execution71 đối chiếu count+digest tám bảng, bất biến.
- TEST dùng PostgreSQL riêng; các record PO/đơn/COD/incident là fixture tổng hợp. DEMO Browser QA execution70 giữ count+digest orders/items/movements/prices/products/revisions/reviews/receipts không đổi. UCI historical dùng snapshot theo SHA workbook/sheet/row, loại China/Hong Kong/Macau theo cấu hình; 1.067.001 dòng của active view là số đo từ database hiện tại, không phải doanh số Việt Nam.
- Code splitting route: main frontend chunk 625,46 kB→61,83 kB (minified), admin/history tải khi mở. Build không còn warning >500 kB. Đây là kích thước file local, không phải đo hiệu năng người dùng. Ảnh Edge thực đã xem từng ảnh để lọc nội dung cá nhân trong `docs/release-v2/`; không đưa trace/credential vào Git.
- `npm audit --omit=dev --prefix frontend` và `npm audit --prefix qa`: 0 vulnerability tại lượt audit; `pip check` đạt. Search code frontend không thấy `dangerouslySetInnerHTML`, `innerHTML=`, `eval/new Function`, `postMessage` hoặc `VITE_*` secret pattern trong `frontend/src`. Kiểm quyền khách/service/staff và TEST isolation ở trên; chưa penetration, load test, CSP/HTTPS production hoặc audit dependency Python theo CVE.

## Lỗi đã xử lý trong V2

Catalog không công bố do bằng chứng Milo; giữ nguyên draft. Backoffice sửa loader ảnh phủ menu và tên dài lấn cột; AI Automation sửa phạm vi nhãn Admin và UI capture khi còn loading. TEST fixture bỏ webhook/token DEMO kế thừa. Browser QA runner cập nhật selector theo UI. OpenClaw thêm kiểm schema cho native và HTTP bridge, readiness/PID guard. Provider adapter tách timeout/network/invalid response và giữ HTTP429. Master timeout95→240 giây, thêm lịch QA disabled. Release nối UCI qua staff GET-only/read-only, giữ route legacy đóng; test runner cô lập staff flag, DB dependency giữ direct caller; frontend tách bundle. Screenshot review phát hiện header UCI còn nhãn Retail VND và ngày nguồn không hợp lệ; sửa và chụp lại, browser 6/6 PASS. Monitoring chuyển timestamp ISO khỏi bảng chính sang nhãn thời gian dễ đọc.

## Chạy và giới hạn

[Draft PR #22](https://github.com/taiiswibu/retailops-ai/pull/22) mở vào `main`, mergeable tại lượt đọc; không merge. PR có 98 commit/277 file vì `main` chưa nhận các nhánh tiền nhiệm. Release V2 kế thừa Release V1 và nhánh Storefront/Backoffice/Automation/Reliability; [Draft PR V1 #21](https://github.com/taiiswibu/retailops-ai/pull/21) và chuỗi PR #5–#20 vẫn mở. Cần review/thống nhất thứ tự merge trước khi thay đổi main; không tự bỏ commit hoặc viết lại lịch sử. Bản review đã lọc tạo tại `D:/RetailOps_Portfolio_V2_Review.zip` (20 mục, SHA-256 `ed3c8a2ba12657f4eafd92f172c1bc10e6d9510daf693da3bbe3f704d7b9cdbb` ở lượt tạo đầu; ZIP cuối có thể đổi hash khi cập nhật audit).

Tại worktree release, đặt `-Root` tới workspace chính có `.venv` và `.env` local:

```powershell
./scripts/demo.ps1 -Action start -Root <workspace-chinh> -Revision release/portfolio-v2 -NoBrowser
./scripts/demo.ps1 -Action status -Root <workspace-chinh> -Revision release/portfolio-v2
./scripts/demo.ps1 -Action stop -Root <workspace-chinh> -Revision release/portfolio-v2 -NoBrowser
./scripts/openclaw.ps1 -Action status -Root <workspace-chinh>
```

DEMO Storefront `http://127.0.0.1:4180/#/store`, Backoffice `http://127.0.0.1:4180/#/admin`, API8016, n8n5683, Gateway18789 đều loopback. TEST fixture dùng DB/port riêng 8017/4181, không để business write trên DEMO. Launcher stop chỉ dừng DEMO API/frontend, giữ PostgreSQL/n8n/volumes. Chưa production ready: cần feed có quyền, merchant/HTTPS, cấu hình đích gửi/lịch được duyệt, security/load/accessibility sâu, backup/restore vận hành và customer validation. Không có ROI hoặc doanh thu thật đã xác minh.
