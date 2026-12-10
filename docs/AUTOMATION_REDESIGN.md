# AI Automation V2

## Decision card

Quản lý chọn báo cáo cần quyết định; IT điều tra lần chạy/lỗi; khách dùng Shopping Assistant tại Storefront. Persona và lợi ích chưa customer validation. Pain point: tác vụ, telemetry, kết quả nghiệp vụ và delivery đang nằm chung một màn hình, khó phân biệt chạy xong với đã duyệt/gửi.

Baseline SQL/rules + nguồn API và state machine hiện hữu. Dữ liệu: registry/agent_runs, report_versions/audit, native attempts, delivery outbox/parts, QA evidence; không bịa cost, quota còn lại hoặc root cause. Nguồn khác population không cộng thành tỷ lệ lỗi chung. Owner: quản lý duyệt nội dung, IT điều tra/retry có đối soát, chủ dự án nghiệm thu kỹ thuật.

DoD: sáu mục tiêu tác vụ dễ đọc, trạng thái/kết quả/bước tiếp và lịch sử; Approval lọc tập báo cáo thật, xem content/evidence trước duyệt, sửa/submit/approve/reject/send đúng version; một Master và link n8n thật; telemetry mở dần theo nguồn, tool capability không coi là executed tool call. Giữ quyền, digest, outbox, idempotency. Browser đọc DEMO; mọi write/fault test chỉ TEST riêng, provider và Telegram mock. Đo bằng test contract/browser, không suy ROI.

## Ranh giới

AI Automation nằm trong tám nhóm của cùng Backoffice; không ứng dụng quản trị hoặc canvas mới. Admin và Inventory vẫn hai implementation có sẵn, trình bày một mục tiêu nghiệp vụ với hai lựa chọn chạy có giải thích. QA/Incident dùng evidence đã lưu và API retest hiện hữu; đề xuất không cấp quyền sửa/deploy.

Approval list API chỉ trả 20 báo cáo gần nhất; bộ lọc frontend ghi rõ phạm vi. Duyệt và gửi là hai hành động riêng. UI hiển thị version/đích mô phỏng và nguồn/giới hạn, digest/full ID trong chi tiết. Backend tiếp tục quyết định version/digest/đích hợp lệ.

Monitoring tách Shopping aggregate khỏi native reporting HTTP/execution/outbox; chi phí/quota còn lại chưa có measurement giữ trạng thái chưa đo. Lịch sử nguồn không đồng nghĩa mọi lỗi phát sinh trong phiên này. Nguồn, time và retry cần được đối chiếu trước hành động, đặc biệt delivery unknown.

## Kiểm chứng local

- `output/test_automation_v2.py` gọi runner TEST với nhóm reporting/workflow/quality/admin: **24 passed, 92 deselected, 49,21 giây**. Provider/network dùng fixture mock. Có regression mới chứng minh quality fixture không kế thừa delivery webhook và service token DEMO; không thay permission hoặc outbox nghiệp vụ.
- Frontend TypeScript/Vite đạt; bundle cuối 625,46 kB còn warning. QA syntax và formatter 6/6 đạt. Detector một lượt trả [] trước batch cuối; không gọi đây là chứng nhận toàn ứng dụng.
- `node qa/automation-redesign.mjs`: **10/10 nhóm DEMO** đạt; `--test`: **11/11 nhóm TEST** đạt. 0 page error/HTTP 5xx bất ngờ; DEMO chỉ login. TEST có 7 request ghi từ UI và 4 direct API request: hai version cũ bị 409, một mock dispatch và một replay. Edit 1→2, submit/reject/submit/approve, queue, digest, parts sent và audit không tăng sau replay được kiểm thật trên PostgreSQL TEST riêng.
- TEST delivery tắt webhook DEMO, gọi service contract bằng execution ID tổng hợp có nhãn TEST; **không phải execution n8n thật mới**. Sender mock, không provider HTTP hoặc Telegram thật. Backend và Master thật dành gate Reliability.
- Reviewer yêu cầu recapture vì ảnh đầu còn loading ở health QA. Harness sửa chờ hết skeleton/trạng thái tải; 8 nhóm capture đọc đạt, ảnh tại `output/playwright/automation-design`. Không coi loading capture là nghiệm thu UI. Kết luận review được ghi tại PROGRESS.md.
- Review đầy đủ theo Design System/brief xác định một ambiguity: status ở mục Admin/Inventory thuộc registry Admin. Đã thêm “Lượt Admin gần nhất” và giải thích lượt Inventory riêng trong disclosure, không tạo latest giả. Rebuild/recapture cùng bốn viewport, 5 nhóm đọc đạt; verdict pass resolved/ship đúng finding này, không phải chứng nhận toàn hệ thống.

TEST database `retailops_test_storefront_v2_automation_20261209_a`, API 8017/frontend 4181 loopback, tồn tại để đối chiếu, không xóa. Hai service TEST dùng runtime/venv hiện hữu và phiên terminal có kiểm soát; lệnh ghép khởi động nền bị policy từ chối, không phải lỗi ứng dụng. Không bỏ kiểm soát database/port hoặc dùng token DEMO cho TEST để vượt lỗi.
