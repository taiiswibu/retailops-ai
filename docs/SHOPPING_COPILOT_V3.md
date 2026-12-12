# Shopping Copilot V3 — bước 1

Phạm vi: UI mới, tùy chọn Hybrid RAG local, bộ đệm vector RAM, RRF, đo truy xuất trong API/agent_runs.
Giữ nguyên tài khoản, giá, tồn, PO, giỏ hàng, quy tắc LIVE và mock delivery.

## Kiến trúc

PostgreSQL keyword search + multilingual E5 small (384 chiều, cosine chính xác với NumPy) → RRF → tối đa 5 SKU → phản hồi local hoặc Gemini/Groq như trước. Chỉ bật semantic cho tìm kiếm mang tính gợi ý, không thay kết quả tra mã, giá, so sánh hoặc chọn SKU để thêm giỏ. Không cache giá/tồn: mỗi lần lấy dữ liệu mới từ PostgreSQL. Cache query 256 mục/5 phút, passage theo hash metadata, tối đa 1000 mục RAM; thay đổi tên, thương hiệu, danh mục, quy cách thì encode lại nội dung thay đổi. Khởi động lại API sẽ mất cache. Ngưỡng cosine 0.80 là baseline chưa hiệu chỉnh, không phải số liệu đo thực tế.

## Kích hoạt E5 tùy chọn

Không tự tải model khi khách hỏi. Mặc định keyword cũ vẫn hoạt động. Model card chính thức: https://huggingface.co/intfloat/multilingual-e5-small (MIT; tiền tố query:/passage:, mean pooling, normalize).
Model ONNX FP32 khoảng 470 MB; tokenizer khoảng 17 MB. Không chọn bản AVX512 cho Ryzen chưa kiểm tra tương thích. Lưu model dưới thư mục data/processed/models/e5-small trên ổ D, dùng bind mount data/processed hiện có. Tải riêng hai file chính thức từ revision 8d923955b027282ba975c0a4c825486c9ca4c490: onnx/model.onnx và onnx/tokenizer.json. Không commit model.

Khi đủ dung lượng ổ C (ưu tiên >= 10 GB), đặt biến môi trường RETAILOPS_RAG_ONNX=1 lúc build image API hiện có, RETAILOPS_RAG_MODEL_DIR=/app/data/processed/models/e5-small lúc chạy. Compose đã hỗ trợ hai biến, mặc định tắt. Không tạo service hoặc database mới. Kiểm tra start.ps1 local chuyển tiếp biến và đang mount đúng data/processed trước khi build. Không build khi ổ C khoảng 2 GB. Khởi động không có model vẫn trả keyword.

## Nghiệm thu còn phải chạy

- pytest -q tests/test_shopping_retrieval.py tests/test_shopping_skills.py
- npm --prefix frontend run check
- Trên LIVE: so sánh tên/barcode chính xác, gợi ý tiếng Việt, lọc giá, hết hàng, chọn giỏ; mở chi tiết tra cứu xác nhận mode hybrid và cache hit lần 2.
- Đo Recall@5/MRR, P50/P95, số request LLM và tokens trước/sau với cùng tập câu hỏi. Chưa có benchmark E5 thật.
- UI và RAG phải qua cổng trên trước khi gọi là hoàn thành. Memory hiện tại và 8 skill được giữ nguyên; smart budget cả giỏ, giảm lượt gọi model, pipeline n8n incremental chủ động, benchmark thật là các milestone sau.
