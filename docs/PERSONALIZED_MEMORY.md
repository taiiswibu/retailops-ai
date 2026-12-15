# Personalized Shopping Memory

## Vấn đề và thiết kế

Khách mua hàng cần tìm lại sản phẩm đã chọn và nhận gợi ý trong ngân sách hiện tại. Bộ nhớ ngắn hạn giữ ngữ cảnh mua sắm trong RAM, hết hạn sau 30 phút không hoạt động và giới hạn 256 phiên. Bộ nhớ dài hạn dùng PostgreSQL với hai danh sách có giới hạn riêng gồm sản phẩm yêu thích và sở thích hội thoại được xác nhận. `customer_id` lấy từ cookie phiên đã xác thực. API ghi yêu cầu header xác nhận của storefront. Giao dịch thêm/xóa khóa hàng tài khoản để giữ giới hạn khi có nhiều yêu cầu cùng lúc.

Vector hóa toàn bộ hội thoại sẽ làm CPU và dung lượng tăng theo số lượt chat, đồng thời giữ cả thông tin riêng tư và nhu cầu nhất thời. Thiết kế lưu một vector 384 chiều cho mỗi sản phẩm công bố, tạo từ tên, thương hiệu, danh mục và quy cách bằng E5 ONNX. Số vector tăng theo SKU. Số liên kết nhỏ trong PostgreSQL tăng theo khách đã bật bộ nhớ. Refresh do người vận hành chạy, quét tối đa 1.000 SKU và gọi encoder theo lô tối đa 16 mục. Hash nội dung và mã phiên bản mô hình xác định mục cần cập nhật.

Khi khách bấm gợi ý từ sản phẩm yêu thích, SQL lấy tối đa 5 mục gần đây cùng giá, tồn và ứng viên từ catalog hiện hành. NumPy tính cosine trên tối đa 1.000 ứng viên, kết hợp với sản phẩm đã lưu, danh mục và thương hiệu. Ngân sách khách nhập và khả năng đặt hàng lọc kết quả trước khi chấm điểm, rồi API trả tối đa 5 sản phẩm. API dùng metadata khi thiếu vector hợp lệ và có thể tiếp tục dùng vector đã lưu khi file ONNX không khả dụng. [Bộ nhớ từ hội thoại](#bộ-nhớ-hội-thoại-qua-nhiều-phiên--issue-30) xử lý riêng theo ràng buộc của tin nhắn hiện tại.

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

## Bộ nhớ hội thoại qua nhiều phiên · Issue #30

`POST /api/v1/store/support` xử lý yêu cầu ghi nhớ tại máy. Trợ lý nhận câu nêu sở thích rõ ràng như “Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ” hoặc “Ngân sách tôi thường dùng là 30.000đ”. Danh mục, thương hiệu và SKU được đối chiếu catalog công bố. Khi một tên trùng nhiều mục, dùng tên hoặc SKU cụ thể. Trà ô long có tên chuẩn để gợi ý các SKU ô long hiện hành. Câu hỏi mua hàng, dữ liệu nhạy cảm và tên ngoài catalog không trở thành sở thích.

Đề xuất có hiệu lực năm phút, giữ trong RAM và gắn với cookie chat cùng phiên xác thực. Trợ lý chỉ ghi sau thao tác **Xác nhận lưu**, kể cả khi thay ngân sách đã lưu. Migration `021_conversation_memory.sql` bổ sung bảng riêng, khóa giao dịch theo tài khoản, gộp theo loại/định danh và giới hạn 20 mục hội thoại. Bảng sản phẩm yêu thích giữ giới hạn riêng 20. Có thể xóa từng mục, xóa cả hai danh sách hoặc tắt bộ nhớ để xóa toàn bộ. Cookie dùng cho khách và thành viên vẫn có thời hạn 30 phút với tối đa 256 phiên RAM.

Các câu gợi ý rộng như “Gợi ý đồ uống” lấy tối đa bốn mục gần đây phù hợp bước lọc, trong đó tối đa ba sở thích và một ngân sách chung. Giá và tồn lấy từ SQL tại lượt hỏi. Ngân sách trên tin nhắn hoặc biểu mẫu được ưu tiên. Câu nêu sản phẩm cụ thể, tra đơn và chính sách tiếp tục qua luồng nghiệp vụ hiện có. Đề xuất, xác nhận và gợi ý từ bộ nhớ hội thoại xử lý local. SQL chỉ lưu định danh catalog và giới hạn VND. Khi đọc bộ nhớ lỗi hoặc không tạo được gợi ý phù hợp, chat tiếp tục đường thông thường. Quy tắc tiếng Việt có phạm vi hữu hạn và giới hạn giá dùng cùng quy ước mức tối đa của catalog.

### Đo so sánh Issue #30

Đo trên Windows với PostgreSQL 16.16 cùng instance, fixture logic tạm, 1.000 SKU có giá và lô còn hàng, tám tài khoản với hai SKU yêu thích mỗi tài khoản. Cả hai lượt dùng cùng vector tổng hợp 384 chiều và cùng đường ASGI, chỉ đổi hàm đọc/tính điểm giữa `4fc6774` và Issue #30. Mỗi ô có hai lượt làm nóng và 24 request đo, gồm xác thực, mở kết nối, truy vấn, xếp hạng và JSON. Kiểm tra cùng thứ tự năm kết quả ở hai ngưỡng giá, chỉ trả SKU khả dụng. Tính phù hợp với sở thích thật cần dữ liệu khách đồng ý chia sẻ.

| Request đồng thời | Bản | P50 (ms) | P95 (ms) | Request/s | CPU Python (s/24 lượt) | RAM Python cuối lượt (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `4fc6774` | 205,52 | 245,67 | 4,84 | 2,906 | 115,51 |
| 1 | Issue #30 | 133,56 | 163,91 | 7,37 | 1,422 | 115,28 |
| 8 | `4fc6774` | 877,56 | 1.114,76 | 7,12 | 3,359 | 126,40 |
| 8 | Issue #30 | 494,99 | 563,16 | 14,83 | 1,969 | 125,00 |

Profile riêng ở 1.000 SKU trên một kết nối, trung vị năm lượt. Thời gian truy vấn vector và truyền kết quả giảm 60,40 → 51,81 ms; đọc kết quả trong Python giảm 44,45 → 2,23 ms; phần còn lại gồm hash và cosine giảm 28,74 → 12,08 ms. Tổng đường tính điểm giảm 137,22 → 66,16 ms. Đo riêng, P50/P95 mở kết nối là 13,20/33,35 ms và truy vấn catalog là 23,23/25,78 ms. Pha `execute` bao gồm cả PostgreSQL lẫn truyền dữ liệu. Pha `fetchall` đo giải mã kết quả vector, còn P50/P95 API bao gồm cả JSON. Không thêm cache hoặc đổi tập ứng viên. Cả hai bản có 0 lần gọi provider và 0 lần encode. Dung lượng fixture là 15.335.951 byte, gồm bảng vector 2.449.408 byte kể cả index và TOAST. Đây là tải ngắn nội bộ, không gồm trình duyệt, mạng thật hoặc model trong RAM.

### Vận hành và rollback Issue #30

Vận hành API và frontend LIVE trên loopback như hướng dẫn trên. Runner áp dụng 021 trong giao dịch khi container API khởi động. Luồng bộ nhớ hội thoại dùng SQL, do đó không cần refresh vector để dùng tính năng mới. Khi catalog đổi metadata, dùng lệnh refresh chung ở trên. `pg_dump -Fc` trước migration tạo archive 24.385.595 byte ngoài Git, SHA-256 `0cb7feef8240455c34bf6f1478522151e9aba900c0f30d28a6dff13f3b5d079f`. `pg_restore --single-transaction --exit-on-error` đã khôi phục vào fixture logic tạm trên PostgreSQL hiện có. Bản khôi phục và lần chạy thử 021 giữ khớp hash của 10 bảng catalog, kho, đơn, khách và bộ nhớ cũ. Fixture khôi phục đã được dọn.

Khi rollback ứng dụng, triển khai lại image API và bản build frontend đã lưu trước lần phát hành, gắn revision cũ `45ea083`. Giữ 020 và 021 để bảo toàn sở thích, giữ nguyên dữ liệu/config và dịch vụ PostgreSQL, n8n, OpenClaw. Kiểm tra lại `/api/v1/store/status` và đăng nhập sau rollback. Chỉ phục hồi archive khi cần khôi phục dữ liệu và đã tính đến thay đổi phát sinh sau thời điểm backup.

### Nghiệm thu LIVE Issue #30

**PORTFOLIO · MÔ PHỎNG.** Chrome 158 chạy ở 1.280 × 900 và 390 × 600 qua cổng 4173. Phiên khách hỏi tiếp được tồn của SKU vừa tra và API bộ nhớ trả 401. Tài khoản thử từ chối một đề xuất, xác nhận đề xuất khác trên trang Hỗ trợ, đăng xuất và đăng nhập lại. Gợi ý đồ uống dùng mục Trà ô long đã lưu, trả 3 SKU `OFF-19345888` (11.000đ), `OFF-8934588870101` (17.600đ) và `OFF-8934588870552` (10.600đ). Câu “Tìm cà phê dưới 20.000đ” dùng ngân sách mới và trả danh sách rỗng vì catalog không có kết quả phù hợp. Hai lượt này lần lượt mất 16 ms và 11 ms trong hành trình xử lý phía server, `provider=null` và 0 lượt gọi model. Đây là thời gian hai lượt smoke, không đại diện P95.

Tài khoản thử thứ hai chỉ nhận kết quả tra cứu thường. Trên mobile, ô nhập và nút Gửi vẫn thao tác được khi mở quản lý sở thích. Chrome thực hiện xóa từng mục, tắt bộ nhớ và đăng xuất. Ghi chú portfolio hiển thị tại footer storefront và trang đăng nhập quản trị. [Ảnh xác nhận](images/30-conversation-confirm.webp) · [Ảnh đăng nhập lại](images/31-conversation-recall.webp) · [Ảnh mobile](images/32-conversation-mobile.webp) · [Ảnh ưu tiên ngân sách mới](images/33-conversation-priority.webp).

Sau khi dọn hai tài khoản tổng hợp của lượt thử, hash của 10 bảng bảo vệ khớp với trước phát hành. LIVE giữ 118 SKU, 398 revisions, 98 giá có căn cứ và 20 giá giả định, 118 lô, 122 biến động kho, 2 đơn và 10 tài khoản có sẵn. Vector công khai giữ 118 mục và 288 KiB. PostgreSQL và n8n giữ container đang chạy, OpenClaw sẵn sàng và bốn lịch của Master đều tắt. API triển khai mã đã qua [CI của PR #31](https://github.com/taiiswibu/retailops-ai/pull/31/checks).
