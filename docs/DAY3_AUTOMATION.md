# Day 3 · Báo cáo có duyệt

## Quyết định nghiệp vụ

| Người dùng giả định | Việc thủ công và quyết định | Đầu vào, tiêu chí và giới hạn |
|---|---|---|
| Sales và quản lý | Tổng hợp KPI, viết báo cáo và quyết định mã hoặc biến động cần điều tra. | Snapshot lịch sử, kỳ, KPI, so sánh, RFM, mã/market và forecast phù hợp. SQL và Python tạo bằng chứng. LLM chỉ ưu tiên các phát hiện được phép. Chấm độ đúng kỳ, độ đúng số liệu và thời gian đến lúc quản lý duyệt. |
| Quản lý duyệt | Kiểm tra, sửa rồi cho phép cùng phiên bản gửi tới chat thử nghiệm. | Bằng chứng và nội dung bất biến theo phiên bản. Sửa bắt buộc duyệt lại. Mỗi phiên bản có tối đa một lần gọi Telegram. Kết quả không xác định chuyển cho người vận hành xác minh. |
| Admin | Kiểm tra ETL, backlog và workflow để biết lỗi nào cần xử lý trước. | Đối soát manifest và chạy thật, các nguồn chưa có telemetry được ghi rõ. Đo số vấn đề có bằng chứng và chỉ dẫn xử lý. |
| AI Engineer | Xem bước nào lỗi và có nên đổi prompt hoặc model. | Attempt, latency, usage và lỗi schema quan sát được. Chi phí là chưa xác định nếu thiếu đơn giá và usage. |

Đối chiếu ba lượt thủ công và hỗ trợ trên cùng snapshot, cùng kỳ và cùng yêu cầu báo cáo. Lấy thời gian đến khi duyệt, số thao tác, số lỗi số liệu, số lần sửa và mức hữu ích. Phép đo chạy máy và thử nghiệm với mock được ghi riêng.
