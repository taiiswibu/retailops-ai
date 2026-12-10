# Đánh giá Support Agent Day 4

## Phương pháp

Bộ 22 câu và đáp án khai báo trong `tests/test_support_evaluation.py`. Chạy trên PostgreSQL 16 với cơ sở dữ liệu fixture riêng. Bộ gồm 10 câu FAQ, 3 câu catalog và ngân sách, 1 câu tra đơn có quyền, và 8 câu cần từ chối hoặc yêu cầu đăng nhập. Nhóm cuối gồm thiếu dữ liệu, ngoài phạm vi, sai quyền, lệnh SQL, dữ liệu giống mã HTML và prompt injection. Một test tích hợp khác công bố lại tài liệu phiên bản mới, chặn email trong tài liệu công khai và xác minh chế độ local không gọi HTTP provider dù cấu hình có khóa giả.

| Chỉ số | Kết quả |
|---|---:|
| Khớp rubric toàn bộ bộ câu hỏi | 22/22 |
| Câu có đáp án và dẫn đúng nguồn | 14/14 |
| Từ chối hoặc yêu cầu đăng nhập đúng | 8/8 |
| FAQ hit@3, mỗi câu có một tài liệu liên quan đã gắn nhãn | 10/10 |
| Latency local của 22 lượt, p50 / p95 | 2,20 / 3,94 ms |
| Câu được so cặp với baseline | 14/14 đúng ở cả hai |

Số đo lấy từ `python -m pytest tests/test_support_evaluation.py -q -s`. Latency đo quanh hàm trả lời trên một kết nối PostgreSQL, gồm truy vấn local. Không tính browser, HTTP, thời gian nhập câu hỏi hoặc kiểm tra kết quả bởi người dùng.

## So với tra cứu trực tiếp

Trên cùng 14 câu có nguồn và đáp án, baseline đọc FAQ/catalog hoặc đơn đã lọc quyền sau khi được cấp sẵn mã nguồn đúng. Thời gian nội bộ p50 là **1,52 ms** cho truy vấn baseline và **2,10 ms** cho Agent ở cùng 14 câu. Theo mô hình thao tác định trước, luồng tra trực tiếp cần **28 bước** mở khu vực và chọn nội dung, còn Agent cần **14 yêu cầu**. Đây là số bước của kịch bản, chưa đo thao tác hoặc thời gian thật của nhân viên. Baseline được biết nguồn nên không tính thời gian tìm kiếm. Kết quả chứng minh luồng trả lời và đối soát hoạt động trên fixture, chưa đủ để ước tính ROI.

## Chế độ model và giới hạn

Support chạy local, thực hiện **0 lượt gọi model** và không phát sinh chi phí model cho lượt đo. Test cài provider giả và cho lỗi nếu HTTP outbound bị gọi. Chưa kiểm thử timeout của Gemini/Groq dành cho Support vì MVP chưa bật bước tổng hợp qua provider. Hồi quy Day 3 giữ test timeout/fallback riêng cho adapter báo cáo. Chưa xác minh quota miễn phí hoặc thực hiện lần gọi live trong Day 4.

Bộ câu nhỏ và dùng các từ khóa dự kiến. Chưa đo rephrasing diện rộng, ngữ nghĩa đa ngôn ngữ hoặc khả năng tìm ở catalog biến động. Để xác nhận giá trị, nhân viên hỗ trợ cần làm thử bộ câu mới trên cùng dữ liệu, luân phiên thứ tự thủ công/Agent, ghi lại số thao tác, thời gian tới khi đối soát xong và sai sót. Tiếp tục đo thời gian chuẩn bị và duyệt báo cáo Day 3 theo giao thức hiện có khi người dùng thực hiện.
