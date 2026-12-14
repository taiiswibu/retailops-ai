# Nghiệm thu Personalized Shopping Memory

## Vấn đề và thiết kế

Khách mua hàng cần tìm lại sản phẩm họ đã chọn và nhận gợi ý trong ngân sách hiện tại. Khách vãng lai giữ ngữ cảnh mua sắm trong RAM tối đa 30 phút. Tài khoản có thể chủ động bật bộ nhớ, lưu tối đa 20 sản phẩm, xóa từng mục hoặc tắt để xóa mọi liên kết. Hệ thống chỉ ghi ID sản phẩm và thời điểm lưu cho mỗi sở thích. `customer_id` lấy từ phiên đăng nhập. Giao dịch thêm/xóa khóa hàng tài khoản để giữ giới hạn khi có nhiều yêu cầu cùng lúc.

Mỗi sản phẩm có một vector chung 384 chiều tạo từ metadata công bố bằng E5 ONNX. Refresh do người vận hành chạy, xử lý tối đa 1.000 SKU và gọi encoder theo lô tối đa 16 mục. Hash nội dung và mã phiên bản mô hình xác định mục cần cập nhật. Gợi ý kết hợp ID sản phẩm, danh mục, thương hiệu và cosine. Mỗi yêu cầu đọc tối đa 5 sở thích mới nhất, xếp hạng tối đa 1.000 ứng viên đủ điều kiện về giá và tồn, và trả tối đa 5 kết quả. API gợi ý xử lý local với PostgreSQL và NumPy. API dùng gợi ý metadata khi thiếu vector hợp lệ, và có thể tiếp tục dùng vector đã lưu khi file ONNX không khả dụng.

## Môi trường và cổng nghiệm thu ngày 15/12/2026

PR #29 dùng base `main`, điểm bắt đầu `b6401e226750e48b3ad8d5aad9963b7cf904771e`. Máy Windows có Ryzen 7 4800H (8 nhân, 16 luồng) và 15,42 GiB RAM. Ổ C còn 24,2 GiB, ổ D còn 102,5 GiB. Docker 27.5.1 cấp 16 CPU logic và 7,47 GiB RAM. PostgreSQL `postgres:16.16`, API và n8n healthy. Các cổng LIVE 4173, 8000, 55432, 5678 và 18789 đều lắng nghe trên loopback. Storefront, API `/api/v1/health`, n8n `/healthz` và trang OpenClaw đều trả HTTP 200.

| Hạng mục | Kết quả | Bằng chứng |
| --- | --- | --- |
| Git và migration | PASS | Worktree sạch trước khi chuyển sang nhánh tracking. Fixture áp dụng toàn bộ SQL, gọi runner store hai lượt và kiểm tra cascade khi tắt bộ nhớ. Migration 020 chỉ tạo bảng/index trong `retail`, giữ `real[]` 384 chiều. |
| E5 ONNX | PASS | Venv chạy ONNX Runtime 1.32.0, `CPUExecutionProvider`. Model 470.268.510 byte, tokenizer 17.082.730 byte, output thử hai văn bản có shape `(2, 384)`. File model SHA-256 `ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665`. |
| Khách vãng lai | PASS | API bộ nhớ trả 401. Câu hỏi nối tiếp dùng ID SKU trong cùng phiên, trình khách mới không nhận ngữ cảnh cũ. Chrome không thấy vùng bộ nhớ hoặc request API bộ nhớ khi là khách. |
| Opt-in, xóa và phân quyền | PASS | Tài khoản A bật, lưu, xem, xóa từng mục và xóa tất cả. Sau logout/login vẫn đọc được mục đã lưu. B không đọc/xóa được mục A. Tắt rồi bật lại trả danh sách rỗng, liên kết của B và vector sản phẩm giữ nguyên. |
| Giới hạn và đồng thời | PASS | 4 yêu cầu lưu cùng một SKU đều trả 200 và chỉ có 1 liên kết. Tại 19 mục, 3 yêu cầu thêm SKU khác nhau cho kết quả 200/409/409 và chốt 20 liên kết. |
| Gợi ý và fallback | PASS | Kiểm tra ngân sách 1.000/20.000 VND, loại lô bị chặn, từ chối vector mã mô hình cũ và hash metadata cũ. Hai lần đọc thấy hai phiên bản của cùng SKU sẽ bỏ SKU đó khỏi phần cosine của lượt gợi ý. Model vắng và vector không hợp lệ vẫn có kết quả theo metadata. |
| Chrome TEST | PASS | Viewport 390×600 qua Vite proxy và API cục bộ tạm thời. Danh sách 20 mục cuộn riêng, ô nhập chat còn trong khung, có thể xóa một mục hoặc tắt bộ nhớ. |
| Hồi quy | PASS | `python scripts/test_suite.py` với `PGDATABASE=retailops_test_memory_gate_<id>` chạy 229 test trong 251,32 giây. `npm run build --prefix frontend` qua TypeScript và Vite với output TEST. `npm run check --prefix qa` thành công, 6 formatter và 9 QA contract PASS. |
| pgvector | BLOCKED | `pg_available_extensions` và `pg_extension` đều có 0 hàng `vector`. Nghiệm thu NumPy trên PostgreSQL hiện có. |
| LIVE | BLOCKED | Gate này chỉ xác nhận TEST. Trước khi phát hành cần chốt backup/restore cách ly và rollback. Kiểm tra chỉ đọc xác nhận LIVE chưa có bảng migration 020. |

TEST dùng database logic tạm trên cùng instance, dữ liệu tổng hợp và DB fixture riêng cho từng lần kiểm thử. Trình duyệt dùng profile riêng. Không thực hiện giao dịch hoặc gửi thông báo thật.

Hai lỗi đã xử lý trong lượt nghiệm thu. Vùng bộ nhớ mở ở giới hạn 20 mục từng che ô nhập trên mobile; sau khi giới hạn chiều cao và cho vùng này cuộn, cùng kịch bản Chrome đã PASS. Hàm cosine từng lấy hash từ lần đọc sở thích ghi đè lên hash ứng viên khi catalog đổi giữa hai truy vấn. Hai hash hiện được đối chiếu trước khi đọc vector. Truy vấn lấy embedding đồng thời lọc mã model và hash, giảm một lượt đọc PostgreSQL khi xếp hạng bằng vector.

## Benchmark TEST

Fixture tăng dần từ 118 đến 500 và 1.000 SKU có giá và tồn tổng hợp. Tám tài khoản dùng cùng năm SKU yêu thích, tạo 40 liên kết sở thích. Từng mức tải chạy 32 request có phiên đăng nhập qua HTTPX ASGI, sau một request làm nóng ở mức đó. Đồng thời tăng từ 1 lên 4 và 8 request. PostgreSQL nhận kết nối qua loopback. Lượt so sánh dùng cùng fixture và thay riêng hàm tính điểm bằng phiên bản ở `b6401e2`. Số đo bao gồm xác thực, giới hạn tần suất, truy vấn giá/tồn, xếp hạng và serialize phản hồi. Thời gian trình duyệt và overhead HTTP qua socket không nằm trong phép đo ASGI. ONNX dùng 2 thread intra-op, 1 thread inter-op, tokenizer chạy tuần tự và OpenBLAS dùng 1 thread.

Đo wall clock cho P50/P95 và throughput, `process_time` cho CPU Python, working set hiện tại/đỉnh qua `Get-Process`, dung lượng toàn database qua `pg_database_size` và dung lượng bảng vector kèm index/TOAST qua `pg_total_relation_size`. CPU và RAM của container PostgreSQL là số đo cgroup toàn instance. Model ONNX giữ trong cùng process benchmark để đo refresh. Mỗi request gợi ý đều kiểm tra đúng số kết quả, cùng tập kết quả giữa hai phiên bản, `provider=null`, không gọi encoder và không được phép gửi HTTP ra ngoài qua transport của provider.

| SKU | Vector mới / số lô | Refresh có thay đổi | Refresh chạy lại | DB (byte) | Bảng vector (byte) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 118 | 118 / 8 | 1,384 s | 0,010 s | 12.188.695 | 294.912 |
| 500 | 382 / 24 | 4,614 s | 0,019 s | 13.614.103 | 1.097.728 |
| 1.000 | 500 / 32 | 5,940 s | 0,033 s | 15.301.655 | 2.138.112 |

Từng lần refresh chạy lại đều cập nhật 0 vector và gọi encoder 0 lần. Số vector bằng số SKU tại cả ba mốc dù 40 liên kết thuộc 8 tài khoản. Khởi tạo E5 mất 4,860 giây. Ở lượt thêm 500 SKU, CPU Python dùng 10,438 giây, tương đương 175,7% một lõi trong 5,940 giây wall clock. Working set đỉnh của process Python trong phiên đo là 1.190,9 MiB, gồm runtime, E5 và fixture.

| SKU | Nhánh tính điểm | Đồng thời | P50 (ms) | P95 (ms) | req/s | CPU Python (% một lõi) | RAM Python (MiB) | CPU PostgreSQL (s) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 118 | `b6401e2` | 1 | 71,04 | 99,97 | 13,1 | 37,2 | 847,8 | 1,242 |
| 118 | NumPy | 1 | 70,25 | 79,82 | 13,8 | 42,6 | 849,0 | 1,173 |
| 118 | NumPy | 4 | 114,27 | 132,23 | 30,2 | 91,5 | 851,6 | 1,256 |
| 118 | NumPy | 8 | 196,44 | 242,88 | 32,8 | 126,4 | 856,9 | 1,625 |
| 500 | `b6401e2` | 1 | 139,81 | 159,55 | 7,0 | 55,5 | 862,2 | 1,993 |
| 500 | NumPy | 1 | 128,90 | 148,42 | 7,6 | 56,4 | 860,8 | 1,911 |
| 500 | NumPy | 4 | 313,01 | 398,37 | 10,7 | 90,0 | 871,7 | 2,365 |
| 500 | NumPy | 8 | 512,33 | 632,87 | 12,6 | 115,9 | 888,1 | 2,272 |
| 1.000 | `b6401e2` | 1 | 227,27 | 302,89 | 4,2 | 62,8 | 888,2 | 3,605 |
| 1.000 | NumPy | 1 | 213,67 | 253,54 | 4,6 | 60,2 | 886,7 | 3,076 |
| 1.000 | NumPy | 4 | 469,35 | 639,61 | 6,7 | 92,3 | 896,0 | 3,266 |
| 1.000 | NumPy | 8 | 898,21 | 1.208,67 | 6,7 | 98,5 | 891,8 | 3,552 |

**PASS trên tải đã đo.** Harness pytest tạm chạy 384 request đo và 12 request làm nóng trong 98,99 giây, bao gồm seed và refresh. Ghi nhận 0 request HTTP tới LLM và 0 lượt encode trong đường gợi ý. RAM cgroup PostgreSQL lấy mẫu từ 275,7 đến 279,4 MiB lúc đo gợi ý và đạt 282,6 MiB sau lượt refresh 1.000 SKU. Ở 1.000 SKU và một request đồng thời, P95 giảm 16,3% so với hàm tính điểm ban đầu. Cũng ở 1.000 SKU, tăng từ 4 lên 8 request đồng thời giữ tốc độ khoảng 6,7 req/s trong phép đo này và đẩy P95 từ 639,61 lên 1.208,67 ms. Mỗi ô chỉ có 32 mẫu trên máy dùng chung, phù hợp làm mốc so sánh cục bộ. Cổng triển khai do chủ dự án quyết định dựa trên tải mục tiêu và đo lại trên runtime dự kiến.

## Vận hành refresh trên TEST

Chạy lệnh từ thư mục gốc sau khi `PGDATABASE` trỏ tới fixture TEST đã áp dụng 020 và `RETAILOPS_RAG_MODEL_DIR` trỏ tới thư mục E5 đang có. Credential đi qua môi trường cục bộ. Lệnh refresh chỉ ghi bảng vector dùng chung. Hướng dẫn provision tại [Shopping Copilot V3](SHOPPING_COPILOT_V3.md).

```powershell
if ($env:PGDATABASE -notlike 'retailops_test_*') { throw 'Chọn database TEST tách biệt' }
.\.venv\Scripts\python.exe -m retailops.store.shopping_memory --refresh
```

NumPy tính cosine trực tiếp trên tập ứng viên giới hạn và tải vector hợp lệ về process API, làm tăng dữ liệu chuyển qua kết nối PostgreSQL khi ứng viên tăng. Refresh lẫn lượt gợi ý đều giới hạn catalog ở 1.000 SKU. Bộ thử này dùng fixture tổng hợp để kiểm tra chức năng và tài nguyên. Chất lượng gợi ý đối với catalog thực tế và hiệu năng pgvector vẫn cần dữ liệu riêng để xác nhận.

Trước khi áp dụng 020 lên LIVE, cần kiểm tra backup bằng một lượt restore cô lập và chốt điểm quay về phiên bản ứng dụng trước đó. Khi rollback ứng dụng, giữ các bảng 020 để bảo toàn lựa chọn khách đã lưu. Việc xóa dữ liệu khi rollback cần phê duyệt riêng.
