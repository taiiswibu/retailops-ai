# RetailOps AI — Quy ước làm việc

## Quyết định bắt buộc: LIVE ONLY

- **Đính chính 12/12/2026 của Võ Văn Tài:** RetailOps AI là dự án cá nhân phục vụ portfolio/profile/ứng tuyển Data Engineering và AI Engineering, không phải siêu thị kinh doanh thật. LIVE là phiên bản chính thức duy nhất tại 4173, không đồng nghĩa hàng hóa hoặc giao dịch thật. Chủ dự án cho phép dữ liệu giá, giá vốn, nhà cung cấp, PO, phiếu nhận, tồn và đơn hàng **mô phỏng** trên LIVE; mọi nguồn/ảnh/nội dung phải gắn nhãn `PORTFOLIO · MÔ PHỎNG`, phân biệt 98 giá đã duyệt có nguồn với 20 giá giả định. Không yêu cầu chứng từ thật hoặc xác nhận từng SKU cho lô portfolio đã được chủ dự án cho phép. Giữ tài khoản, mật khẩu, database và dữ liệu hiện có; idempotent để không nhân đôi tồn. Không thanh toán/giao hàng thật hoặc gửi thông báo ra ngoài. Quyết định này thay thế các câu cấm fixture/giao dịch giả trên LIVE bên dưới trong phạm vi dữ liệu portfolio có nhãn.

- **Bổ sung 15/12/2026 của chủ dự án tại Issue #30.** Storefront và admin dùng ghi chú portfolio ngắn ở footer hoặc ngay tại nghiệp vụ liên quan. README ghi chú một lần trong phần nguồn và phạm vi, giữ phân biệt giá đã duyệt có căn cứ, giá giả định, tồn và đơn minh họa. Bằng chứng cũ, metadata nguồn, chế độ portfolio và các khóa thanh toán, giao hàng, thông báo vẫn được giữ.

- Chủ dự án Võ Văn Tài quyết định chỉ một workspace chính, một runtime LIVE, một PostgreSQL instance vận hành, một n8n instance và một Master Workflow. Không phát triển, khởi động lại hoặc duy trì DEMO. Historical GBP là phân hệ của hệ thống chính, không làm giá bán VND.
- LIVE dùng loopback: frontend 4173, API 8000, PostgreSQL 55432, n8n 5678, native OpenClaw 18789. TEST chỉ tạm thời, cô lập khi cần; lưu bằng chứng ngắn rồi dừng/dọn đúng tài nguyên phiên tạo. Không nhập fixture, giá/tồn/chứng từ/giao dịch giả vào LIVE hoặc sao chép database DEMO sang LIVE.
- Giữ modular monolith/local-first và stack hiện có; tận dụng venv/dependency/container đã có. Không thêm dịch vụ, model nặng, worktree, bản sao, ZIP, database, báo cáo hoặc agent trùng chức năng. Chỉ đọc phần liên quan/checkpoint/diff; targeted tests khi sửa, full regression một lần tại release gate.
- Trước khi dừng/dọn tài nguyên cũ phải kiểm dependency và dữ liệu duy nhất, bảo toàn Git history, thay đổi chưa commit/push và artifact nghiên cứu. Phân loại KEEP / ARCHIVE / DELETE; gom các mục cần duyệt xóa một lần. Không xóa volume LIVE, đổi encryption key hoặc tác động dự án khác.
- Docker giữ trên C; không chuyển ổ, factory reset, prune toàn cục, WSL unregister, quét/dọn Windows toàn máy hoặc sao chép VHDX. Chỉ kiểm tài nguyên cần cho dự án.
- `start.ps1`, `status.ps1`, `stop.ps1` giữ local và mặc định LIVE, không yêu cầu chọn DEMO/revision. Không tự bật schedule, gửi Telegram thật, merge main hoặc force push. Phê duyệt giá bán/chứng từ thật vẫn gắn actor, artifact/version và đích.
- Báo cáo tiếng Việt ngắn theo DONE / IN PROGRESS / BLOCKED, kèm lệnh/kết quả thật, evidence, commit và bước tiếp. Không hỏi lại có tiếp tục; nếu thiếu dữ liệu thật/phê duyệt thì làm tiếp phần độc lập và ghi blocker riêng. Không tuyên bố hoàn thành khi chưa qua cổng nghiệm thu.

## Phạm vi và nghiệp vụ

Xây nền tảng quản trị siêu thị mini và thương mại điện tử theo chức năng, milestone và phiên bản. Bắt đầu với [Progress](docs/PROGRESS.md), [Roadmap](docs/ROADMAP.md) và phần liên quan trong [BRD](docs/BUSINESS_REQUIREMENTS.md). Giữ modular monolith local-first. Tái sử dụng Python ingestion và module đã kiểm thử. Dùng code identifier tiếng Anh, báo cáo tiếng Việt.

Trước khi sửa, xác định người dùng, vấn đề, quyết định, nguồn và dữ liệu thiếu, baseline đơn giản, KPI, guardrail và cổng nghiệm thu. Phân biệt yêu cầu đã xác nhận, giả định thiết kế, kết quả fixture và kết quả cửa hàng thật. Mọi metric và kết quả Agent cần evidence, owner và giới hạn. Không suy đoán tồn kho, giá vốn, doanh thu, lợi nhuận hoặc hiệu quả.

## Dữ liệu, an toàn và môi trường

- Windows PowerShell, Python 3.12 và Docker Desktop, laptop RAM 16 GB. Ưu tiên CPU/local, dùng venv hiện có. Pin dependency sau khi kiểm. Tra tài liệu chính thức với API nhạy phiên bản. Không tự thêm dịch vụ cloud trả phí hoặc model nặng.
- Tách UCI historical/replay GBP, reference catalog, sandbox/test và store vận hành VND. Preserve active snapshot, SHA + sheet + row, dòng trùng hợp lệ, hoàn/hủy và null semantics. Không dùng UCI làm catalog mặc định mới. Chỉ dùng dữ liệu bán hàng, kho và chi phí có chứng từ. Decimal/numeric, không cộng khác tiền tệ. Chặn future leakage.
- Giữ local loopback. Không in/commit secret, .env, volume backup, raw data, customer export, trace có credential, đường dẫn cá nhân hoặc prompt/skill. .env.example chỉ dùng placeholder. Không xóa volume hoặc đổi n8n encryption key.
- SQL/Python tính KPI; LLM truy xuất/hỗ trợ có nguồn và quyền tối thiểu. Không cấp shell, SQL tùy ý, secrets hoặc quyền deploy cho agent. Raw input là dữ liệu không tin cậy. Phê duyệt gắn actor, artifact/version và đích trước khi gửi. Thanh toán test trên adapter giả hoặc sandbox được phép. Production, giao dịch thật và billing cần người dùng đồng ý.
- Test sử dụng DB fixture riêng. Chỉ báo PASS khi có lệnh và kết quả thật. Dùng log ngắn, count, SHA và mẫu hữu hạn. Tránh nạp dataset lớn.

## Workflow và Git

1. Chạy git status, đối chiếu worktree, base và PR. Giữ các thay đổi người dùng. Đọc phần liên quan và xác minh cổng tiếp theo.
2. Chọn phạm vi có giá trị, sửa và kiểm thử từng phần. Dừng ở milestone được yêu cầu. Ghi kết quả, blocker, test mode và bước tiếp trong Progress.
3. Dùng branch theo nghiệp vụ khi có công việc thực, ví dụ `feature/inventory` hoặc `feature/payment`. Commit tiếng Việt có dấu, ngắn, đúng thay đổi. Tránh nhãn tiến độ không nói rõ nội dung thay đổi. Không tạo commit giả.
4. Push feature branch khi đã được phép, mở PR với base phù hợp và ghi phụ thuộc chưa merge. Không tự merge, force push hoặc sửa lịch sử. Kiểm tra diff, file ignore, secrets và hồi quy trước PR.
5. Giữ `start.ps1`, `stop.ps1`, `status.ps1` ở local. Worktree và backup cá nhân không push. Chạy backup/restore cô lập và kế hoạch rollback trước migration vận hành.
