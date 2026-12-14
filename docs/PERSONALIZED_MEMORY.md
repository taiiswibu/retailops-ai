# Personalized shopping memory — giai đoạn đầu

## Phạm vi

Bổ sung bộ nhớ opt-in theo tài khoản trên PostgreSQL hiện có. Giữ nguyên RAM cache hội thoại khách và đường Hybrid RAG đang chạy. Không lưu raw chat, không dùng order history, không gửi sở thích tới LLM. Người dùng lưu mục từ thẻ sản phẩm đã công bố. Không gán hồ sơ từ tài khoản khách khác.

- `shopping_memory_settings`: có hàng nghĩa là bật; tắt xóa hàng và cascade toàn bộ liên kết sở thích.
- `shopping_preferences`: khóa (customer_id, product_id), tối đa 20; khóa row customer trong transaction khi thêm/xóa/bật/tắt để tránh vượt giới hạn đồng thời.
- `shopping_product_embeddings`: một vector public metadata/product; hash nội dung và model key dùng kiểm tra độ mới. Sở thích không nhân bản vector. Không cần vector service mới.
- Gợi ý riêng: tối đa 5 sở thích gần đây, 1.000 ứng viên, tối đa 5 kết quả. Exact product/category/brand + cosine nếu có embedding, luôn kiểm tra giá/tồn. Không gửi tới provider. Không làm thay đổi đường tra cứu tên/mã, giỏ hàng hay đơn.
- PostgreSQL real[] là đường tương thích; nếu extension pgvector thực sự được cài trong schema public, API dùng cosine_distance với vector(384). Không tự cài extension, không tự đổi image. Đây là exact scoring có giới hạn, chưa sử dụng HNSW/ANN. Tham khảo [pgvector](https://github.com/pgvector/pgvector).
- Chưa có lịch refresh tự động: chạy theo yêu cầu quản trị sau khi catalog cập nhật. Không encode trong request của khách. Không quét sở thích của tất cả khách.

## Triển khai an toàn trên workspace TEST

Chưa chạy lệnh trên máy chủ LIVE. Không áp dụng migration trước khi backup và có kết quả CI/TEST. Tái sử dụng model ONNX được provision đúng revision trong [Shopping V3](SHOPPING_COPILOT_V3.md); không tải thêm model hoặc đổi database chỉ để nghiệm thu.

Migration `sql/020_shopping_memory.sql` nằm trong runner store/migrate; lệnh refresh trong môi trường đã cấu hình model và DB phù hợp:

```powershell
.\.venv\Scripts\python.exe -m retailops.store.shopping_memory --refresh
```

Lệnh trên ghi **chỉ** bảng embedding public; chạy trên database TEST được chỉ định rõ trước khi triển khai. Nếu model chưa cấu hình, dừng; nhánh metadata vẫn hoạt động. Cần chạy trong môi trường đã cài ONNX Runtime và có RETAILOPS_RAG_MODEL_DIR trỏ đến model/tokenizer đúng revision. Nếu dùng API container hiện có, thực hiện theo cấu hình mount và credential hiện tại, không tạo stack mới.

pgvector là tùy chọn: kiểm tra extension trên TEST, nếu chưa có thì giữ NumPy. Chỉ cài extension sau khi có kế hoạch backup/restore, tương thích PG16 và disk. Không dùng container PostgreSQL mới thay LIVE tùy tiện.

## Tiêu chí nghiệm thu

- Khách vãng lai không được truy cập API memory; tài khoản mặc định tắt.
- Bật/tắt, lưu trùng không tăng số mục, xóa từng mục/xóa tất cả, lưu qua logout/login; tài khoản B không xem/xóa của A.
- Không vượt 20 mục kể cả đồng thời; chỉ sản phẩm đã công bố.
- Không gợi ý vượt ngân sách hoặc hết hàng; không gọi LLM khi bấm gợi ý.
- Refresh incremental và dùng chung embedding; không có model thì metadata fallback; vector cũ bị bỏ qua; test cả NumPy và pgvector thực trước khi tuyên bố hỗ trợ production.
- Chạy regression shopping, TypeScript check, Browser QA scope trên TEST. Đo p50/p95, RAM/CPU, throughput và chi phí lưu trữ với tải đại diện trước khi mở rộng. Chưa có số đo thực.
- CI dùng PostgreSQL chuẩn nên không chứng minh extension pgvector đã nghiệm thu. Không bật tính năng trên LIVE trước khi kiểm tra migration, UI, isolation và rollback.

## Giới hạn và bước tiếp

Giai đoạn đầu dùng lựa chọn product ID chứ không học tự động từ tất cả hội thoại. Không dùng Redis, không lưu vector cá nhân riêng cho mỗi tin nhắn. Top 5 là sở thích gần đây, chưa tìm bộ nhớ theo câu hỏi bất kỳ. Cần bổ sung kiểm thử tải và cân nhắc truy xuất bộ nhớ theo ngữ nghĩa khi có nhu cầu; chỉ bổ sung index hoặc service khi số đo chứng minh cần thiết. Không coi thiết kế là kết quả đã đo.
