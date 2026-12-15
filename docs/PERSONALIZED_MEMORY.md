# Personalized Shopping Memory

## Vấn đề và thiết kế

Khách mua hàng cần tìm lại sản phẩm họ đã chọn và nhận gợi ý trong ngân sách hiện tại. Bộ nhớ ngắn hạn giữ ngữ cảnh mua sắm trong RAM, hết hạn sau 30 phút không hoạt động và giới hạn 256 phiên trong tiến trình API. Bộ nhớ dài hạn dùng PostgreSQL. Tài khoản có thể chủ động bật, lưu tối đa 20 sản phẩm, xóa từng mục hoặc tắt để xóa mọi liên kết. Mỗi sở thích chỉ có ID sản phẩm và thời điểm lưu gắn với tài khoản. `customer_id` lấy từ cookie phiên đã xác thực. API ghi yêu cầu header xác nhận của storefront. Giao dịch thêm/xóa khóa hàng tài khoản để giữ giới hạn khi có nhiều yêu cầu cùng lúc.

Vector hóa toàn bộ hội thoại sẽ làm CPU và dung lượng tăng theo số lượt chat, đồng thời giữ cả thông tin riêng tư và nhu cầu nhất thời. Thiết kế lưu một vector 384 chiều cho mỗi sản phẩm công bố, tạo từ tên, thương hiệu, danh mục và quy cách bằng E5 ONNX. Số vector tăng theo SKU. Số liên kết nhỏ trong PostgreSQL tăng theo khách đã bật bộ nhớ. Refresh do người vận hành chạy, quét tối đa 1.000 SKU và gọi encoder theo lô tối đa 16 mục. Hash nội dung và mã phiên bản mô hình xác định mục cần cập nhật.

Chrome gọi FastAPI khi khách bấm gợi ý cá nhân. SQL lấy tối đa 5 sở thích mới nhất cùng giá, tồn và ứng viên từ catalog hiện hành. NumPy tính cosine trên tối đa 1.000 ứng viên, kết hợp với sản phẩm đã lưu, danh mục và thương hiệu. Ngân sách khách nhập và khả năng đặt hàng lọc kết quả trước khi chấm điểm, rồi API trả tối đa 5 sản phẩm. Tra cứu nhu cầu hiện tại trong ô chat tiếp tục theo luồng Copilot. Đường gợi ý cá nhân không encode mới, không gọi LLM và giữ kích thước dữ liệu mỗi lượt ở mức hữu hạn. API dùng metadata khi thiếu vector hợp lệ, và có thể tiếp tục dùng vector đã lưu khi file ONNX không khả dụng.

## Phát hành LIVE ngày 15/12/2026

**PORTFOLIO · MÔ PHỎNG.** API đã chạy mã `45ea083` và migration 020 đã hiện diện khi kiểm tra đầu phiên. Chạy lại riêng `020_shopping_memory.sql` bằng `psql --single-transaction -v ON_ERROR_STOP=1` thành công. Build từ source checkpoint cho nội dung trùng từng byte với frontend đang phục vụ tại 4173. Backend, frontend, PostgreSQL và n8n đã khớp bản cần phát hành nên không cần khởi động lại.

| Kiểm tra LIVE | Kết quả |
| --- | --- |
| Backup | `pg_dump -Fc` tạo archive 24.155.854 byte ngoài Git, SHA-256 `e8fc9c435f3b587dd788ec1d4313679c4ac575ef5a4ea96af522dbd893d45d64`. Hash bản sao khớp, `pg_restore --list` đọc 399 mục và `pg_restore --exit-on-error -f /dev/null` giải nén toàn bộ archive. Chưa restore vào PostgreSQL để giữ phạm vi một database LIVE. |
| Vector | 118/118 SKU công bố, mỗi vector 384 chiều, đúng mã model và hash metadata. Bảng vector 294.912 byte gồm index và TOAST. PostgreSQL ghi nhận kích thước database 387.210.263 byte sau refresh. |
| Refresh | Nạp E5 8,299 s. Tạo 118 vector trong 8 lần gọi encoder, 4,254 s sau khi nạp. Lượt kế tiếp quét 118 SKU, cập nhật 0 mục và gọi encoder 0 lần trong 0,026 s. |
| Quyền và giao diện | Chrome 1280×900 và 390×600 xác nhận ô nhập và nút Gửi không bị che. Phiên khách nhớ sản phẩm vừa tra, phiên khách mới không nhận ngữ cảnh cũ và API bộ nhớ trả 401. Tài khoản bật, lưu, xem sau khi đăng nhập lại, xóa một mục, xóa tất cả và tắt bộ nhớ. Tài khoản khác không thấy và không xóa được sở thích đó. Yêu cầu ghi thiếu header trả 403. |
| Ngân sách và giới hạn | Mục thứ 21 trả 409. Đọc 5 sở thích khi tài khoản có 20 mục. Lượt gợi ý ở ngân sách 30.000 VND trả tối đa 5 SKU còn hàng, `mode=local`, `provider=null` và `engine=numpy`. Ngân sách 1.000 VND trả danh sách rỗng. Năm lượt HTTP tuần tự qua frontend proxy mất 73, 79, 68, 77 và 87 ms, gồm đọc phản hồi JSON. Đây là smoke check trên LIVE, các số đo tải đồng thời ở bảng benchmark TEST. |
| Bảo toàn dữ liệu | Đối chiếu hash xác nhận 118 sản phẩm, 398 revisions, 118 bản ghi giá, 122 biến động kho và 2 đơn hàng khớp trước và sau. Catalog LIVE phân loại 98 giá đã duyệt có nguồn và 20 giá giả định portfolio. Hai tài khoản có sẵn được giữ lại. Các lượt thử Chrome để lại 8 tài khoản tổng hợp riêng, đã tắt bộ nhớ và đăng xuất hết. |

Năm ảnh WebP trong [README](../README.md#31-cá-nhân-hóa-trợ-lý-và-tối-ưu-bộ-nhớ) tổng 75.174 byte. Các lần thử Chrome đầu có lỗi chờ điều hướng hoặc mở hộp thoại trước khi storefront nhận diện tài khoản. Lượt nghiệm thu đợi trạng thái đăng nhập hiển thị rồi mở Copilot, theo dõi fragment của URL và kiểm tra màn hình sau phản hồi API. Source đã nghiệm thu ở checkpoint được giữ nguyên.

## Nghiệm thu checkpoint trước phát hành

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
| pgvector | Chưa đánh giá | `pg_available_extensions` và `pg_extension` đều có 0 hàng `vector` trong đợt kiểm tra. Nghiệm thu NumPy trên PostgreSQL hiện có. |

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

## Chạy dự án và refresh trên LIVE

Làm theo [hướng dẫn chạy dự án](../README.md#hướng-dẫn-chạy-dự-án) với API cổng 8000, PostgreSQL 55432 và frontend preview 4173 trên loopback. Migration 020 chạy qua store runner khi API khởi động. Provision E5 ONNX trong thư mục dữ liệu đã gắn, theo [Shopping Copilot V3](SHOPPING_COPILOT_V3.md). Xác minh `/api/v1/store/status` báo LIVE và model đọc được trong container API trước khi chạy lệnh. Refresh chỉ ghi bảng vector dùng chung, dùng credential đã nạp trong container.

```powershell
docker compose -p retailops_ai -f compose.yaml -f compose.automation.yaml exec -T -e TOKENIZERS_PARALLELISM=false -e OPENBLAS_NUM_THREADS=1 automation-api python -m retailops.store.shopping_memory --refresh
```

NumPy tính cosine trực tiếp trên tập ứng viên hữu hạn và tải vector hợp lệ về tiến trình API. Khi ứng viên hoặc lưu lượng tăng, cần đo lại độ trễ, lưu lượng truyền giữa PostgreSQL và API và khả năng bao phủ SKU. Giới hạn refresh và truy xuất hiện tại là 1.000 SKU. pgvector là phương án mở rộng cần benchmark riêng. Độ phù hợp với khách thực cần được đánh giá bằng dữ liệu có sự đồng ý.

Nếu phải rollback ứng dụng, quay về source ổn định trước feature ở `019ce19` và dùng lại đúng cấu hình LIVE. Build lại frontend và chỉ thay container API trên stack hiện có, kiểm tra lại health, catalog và đăng nhập. Giữ các bảng 020 để bảo toàn lựa chọn khách đã lưu. Archive trên là điểm phục hồi dữ liệu khi có sự cố PostgreSQL. Bước phục hồi vào database cần xác minh riêng trước khi phục hồi đè LIVE.

## Hướng mở rộng: bộ nhớ từ hội thoại qua nhiều phiên (đề xuất)

Bản hiện tại ghi nhớ có cấu trúc trong RAM theo phiên (cả guest và thành viên), còn PostgreSQL chỉ lưu liên kết sản phẩm mà thành viên chủ động chọn. API chat không đọc sở thích dài hạn; API recommendations không đọc tin nhắn. Để cá nhân hóa theo hội thoại qua nhiều lần đăng nhập, đề xuất mở rộng riêng, chưa triển khai hoặc đo tải.

- Opt-in theo tài khoản; chỉ đề xuất lưu nhu cầu mua sắm được nói rõ (danh mục, thương hiệu, ngân sách thường dùng). Yêu cầu xác nhận riêng trước khi ghi; không suy diễn hồ sơ nhạy cảm, không lưu raw chat hoặc thông tin nhận hàng.
- Ưu tiên trường có cấu trúc trong PostgreSQL, gộp theo loại và giá trị đã chuẩn hóa. Có giới hạn riêng cho bộ nhớ hội thoại (ví dụ 10–20 mục ban đầu), thời hạn xem xét lại và quyền xem/sửa/xóa. Chỉ tạo vector nếu cần tìm theo nghĩa, dùng model hiện có, không encode lại mục không đổi.
- Khi xử lý chat, ưu tiên yêu cầu hiện tại và điều kiện bắt buộc; chỉ đọc 3–5 mục liên quan của chính tài khoản khi hữu ích. Không lấy toàn bộ lịch sử hoặc gửi bộ nhớ riêng đến provider mặc định. Local fast path vẫn được ưu tiên; không thay đổi đường đơn hàng hoặc quyền nghiệp vụ.
- Kiểm thử đồng ý/từ chối, xóa/tắt, logout/login, cách ly tài khoản, mâu thuẫn ngân sách, giới hạn đồng thời, fallback, độ phù hợp và P95 ở tải đại diện trước khi đưa vào LIVE. Không dùng benchmark hiện tại làm bằng chứng cho tính năng chưa triển khai.
