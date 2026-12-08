# Chất lượng catalog · 07/12/2026

## Decision card

Khách hàng cần nhận diện đúng sản phẩm/quy cách trước khi chọn; quản lý catalog quyết định phát hành hoặc giữ bản nháp. Vấn đề là trường tên Việt trống hoặc lẫn tiếng Anh, ảnh chỉ được kiểm HEAD, taxonomy không đều và quy cách có số nhưng thiếu đơn vị. Owner là quản lý catalog; persona và lợi ích kinh doanh vẫn chưa được customer validation.

Đầu vào là toàn bộ 118 SKU đã phát hành, revision/source/time hiện có, snapshot API lưu trước đó và phần nguồn mới truy cập được. Baseline là SQL, quy tắc biên tập có kiểm tra, HTTPX GET, Pillow giải mã và Playwright xác minh trình duyệt; không cần LLM. Không thêm SKU, giá bán, tồn hoặc chứng từ. Tên gốc, nguồn và observed_at được đối chiếu bất biến trên cả 118 SKU.

Cổng nghiệm thu: không công bố trước phê duyệt digest/version; ảnh phải tải và giải mã được; tên dịch có nhãn riêng; giá tham chiếu không trở thành giá bán; không gán đơn vị/brand khi không có căn cứ. Thiếu dữ liệu thì giữ trống và hiển thị cảnh báo ở chi tiết. Số đo dưới đây là local trên dữ liệu công khai, không phải ROI hoặc xác nhận của hãng.

## Trước và sau

Mẫu số 118 SKU; bảng dùng bản công khai sau duyệt, toàn bộ current_version đã khớp published_version.

| Chỉ tiêu | Trước | Sau |
|---|---:|---:|
| SKU | 118 | 118 |
| Tên Việt có giá trị, gồm cả tên nhãn hiệu | 49 | 99 |
| URL ảnh đại diện | 100 | 100 |
| Ảnh có dấu xác minh | 9, chỉ HEAD cũ | 100, GET + giải mã + SHA/kích thước |
| Thương hiệu có giá trị | 95 | 95 |
| Danh mục có giá trị | 63 | 98 |
| Quy cách có giá trị | 52 | 52 |
| Giá tham chiếu VND | 1 | 1 |
| SKU có giá bán duyệt | 0 | 0 |
| SKU đủ điều kiện bán | 0 | 0 |

Không đánh đồng tên Việt có giá trị với mô tả đầy đủ đã được hãng xác nhận: còn 19 trường trống; một số tên nguồn chỉ là nhãn hiệu/tên dòng. Sau xử lý có 47 tên do nguồn cung cấp và 52 tên biên tập/dịch, có trường `name_vi_origin` và thông báo trên UI. Các bản sửa không thay `name` gốc. Thực tế thay 55 tên hiển thị (thêm 50), chuẩn hóa 12 brand, thay 37 phân loại (bổ sung 35) và 40 chuỗi quy cách.

Ba quy cách `135`, `320`, `63` thiếu đơn vị được bỏ khỏi trường chuẩn hóa, giữ nguyên trong evidence. Bổ sung ba quy cách có căn cứ: hai từ tên nguồn có đơn vị, một từ nhãn Fuze Tea 450 ml. Không đoán cân nặng từ loại sản phẩm hoặc barcode.

## Ảnh và điều tra lỗi

- Trước thay đổi: host GET 100/100 HTTP 200 và Pillow giải mã 100/100; container GET 100/100; Edge `Image.decode()` 100/100. 18 SKU thiếu URL, không phải 18 lỗi mạng. Chưa tái hiện lỗi tải ảnh trong lần đo này; không khẳng định lỗi người dùng chưa từng xảy ra.
- Sửa verifier HEAD thành GET giới hạn 5 MiB, JPEG/PNG/WebP, MIME khớp bytes, verify rồi load pixels, tối đa 16 triệu pixel. Không theo redirect, giữ HTTPS/allowlist; HTTP 403/429 dừng batch. Lưu SHA-256, width/height và thời điểm; lần kiểm lại thất bại thu hồi dấu xác minh.
- Bổ sung ảnh Tea+ GTIN `19345888`: nguồn dùng đường dẫn barcode được đệm số 0. So sánh chuẩn hóa zero-padding vẫn yêu cầu đúng GTIN, không nhận đường dẫn SKU khác. Ảnh thực tế là chai Tea+ và nhãn Oolong Tea; tên Việt biên tập có ghi căn cứ.
- Loại một ảnh gắn nhãn front nhưng thực tế chụp hướng dẫn/nhãn sau ở SKU chỉ có tên barcode `4901313216347`. URL gốc giữ trong evidence, UI cảnh báo cần nhận diện. Hai ứng viên ảnh thô Monster/Nongshim được xem nhưng chỉ chụp mã vạch nên không bổ sung.
- Nhãn Fuze Tea xác nhận tên Trà đào & hạt chia và 450 ml; sửa brand từ tên công ty sang nhãn hiệu nhìn thấy, giữ giá trị nguồn cũ trong evidence. Ảnh Lay's đối chiếu trực tiếp chữ Thăn bò nướng Texas; không suy đoán khối lượng.
- Sau rebuild: container giải mã và đối chiếu SHA/kích thước khớp 100/100 ảnh đang công khai; Edge giải mã 100/100, thiếu 18, không có ảnh decode lỗi. Đây là kiểm tra kỹ thuật; chưa kiểm định ngữ nghĩa mặt trước của toàn bộ ảnh cộng đồng.

## Nguồn khảo sát và giới hạn truy cập

| Nguồn | Kết quả phiên này |
|---|---|
| [Open Food Facts API](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/) | 13 product response mới thành công, request tiếp theo trả 429; dừng ngay, không đổi endpoint/proxy để né. Dùng thêm snapshot 169 bản ghi đã lưu để đối chiếu 118 SKU. Giữ nguồn/time/hash. |
| [OFF license](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/tutorials/license-be-on-the-legal-side/) | Metadata theo ODbL; ảnh cộng đồng theo [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Duy trì attribution, link ảnh nguồn, tên gốc và nhãn biên tập. Giấy phép không thay thế quyền nhãn hiệu/bao bì nếu có. |
| [Open Prices](https://prices.openfoodfacts.org/api/docs) | Request VND trả 4 quan sát; chỉ một quan sát đủ điều kiện và khớp GTIN hiện có: 8076809513739, 99.000 VND, ngày 03/12/2026, [record 371455](https://prices.openfoodfacts.org/api/v1/prices/371455). Không có giá VND mới được nhập. |
| [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) | Phải kiểm license từng file và đúng bao bì/biến thể. API khảo sát trả 403; dừng, không dùng ảnh tương tự hoặc ảnh thương hiệu để giả ảnh SKU. |
| [Verified by GS1](https://support.gs1.org/support/solutions/articles/43000734077-what-is-verified-by-gs1-) | Hữu ích xác minh danh tính; truy vấn miễn phí giới hạn 30/ngày, API mở rộng cần quan hệ thành viên. Không có feed/điều khoản tái phân phối ảnh và giá cho dự án nên không nhập hàng loạt. |
| [Open Beauty/Open Products Facts](https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/) | Có API hệ sinh thái, nhưng chưa có đối chiếu GTIN mới phù hợp tập thực phẩm hiện tại. Không mở rộng SKU chỉ để tăng số lượng. |
| [Bách Hóa Xanh](https://www.bachhoaxanh.com/), [WinMart](https://winmart.vn/), [Sendo](https://www.sendo.vn/) | Khảo sát web/điều khoản chưa cung cấp bằng chứng quyền sao chép catalog/ảnh hoặc feed dùng được; có trang không truy cập được qua công cụ. Không cào sản phẩm, lấy giá tìm kiếm hoặc vượt hạn chế. Cần đối tác cấp feed/quyền trước. |
| Feed hãng/nhà cung cấp | Nguồn ưu tiên cho variant, quy cách và giá Việt Nam; chưa có hợp đồng/feed được cấp. Không dùng tri thức thương hiệu để lấp trường thiếu. |

[Crawl4AI](https://docs.crawl4ai.com/advanced/advanced-features/) được đánh giá cho nguồn HTML được phép, không được cài/chạy trong phiên này: các nguồn dùng được đã có JSON; nguồn HTML còn thiếu quyền hoặc bị chặn. HTTPX và Playwright đủ cho bằng chứng hiện tại. Không gửi email xin quyền, không gọi LLM, không gửi Telegram.

## Staging, kiểm tra và phê duyệt

`python -m retailops.store.catalog_quality prepare --fresh <local-json> --file <local-proposals>` tạo đề xuất, tải ảnh thật và giữ evidence. `stage --file <reviewed-proposals> --actor <operator>` chỉ tạo revision nháp cho sản phẩm có sẵn. Không có phép tạo SKU/stock/sale-price qua công cụ này; SKU đã có giá bán bị chặn để tránh mất giá khi đổi revision.

`approve --review <uuid> --digest <sha256> --actor <reviewer>` gọi cơ chế release hiện có; sai digest/stale version không phát hành. Các lệnh dùng quyền DB của người vận hành local, không tạo session hoặc mạo danh tài khoản nhân viên. Phiên này được thực thi theo yêu cầu người dùng bởi coding agent; audit `local-catalog-quality:stage/review`, không tuyên bố human/two-person approval hoặc hãng xác nhận.

Lô live 118 SKU: `6433759f-aa7a-4332-b5b5-47c05102bbbb`, digest `67752a4c14f7a752c22c727a3f4624729f180e3a96a06548d684485a48071a15`. Khi chưa duyệt, public vẫn 49 tên Việt và 9 dấu HEAD cũ. Sau đó có lô bổ sung một SKU Fuze Tea từ nhãn, `b2cda57a-52d8-4003-a18f-e665e81872af`, digest `425cce5bba7245351fb19a2f4c2830d1a0b404cadd59ae14dc4a4841371094d4`. Cả hai approved; toàn bộ revision gốc giữ nguyên. Payload/ảnh tải nằm local, ngoài Git.

## Kiểm thử và handoff

- Venv hiện có, `RETAILOPS_TEST_POSTGRES=1 OPENBLAS_NUM_THREADS=1 python -m pytest tests/test_catalog_quality.py tests/test_operating_catalog.py tests/test_inventory.py -q --tb=short`: **21 passed / 46.66s**. Nhóm catalog/operating/admin sau cập nhật origin: **11 passed / 14.13s**. Nhóm cuối catalog-quality/staff-authentication/operating/admin: **16 passed / 30.31s**. Có một lỗi phân loại `steak` bị khớp substring `tea` được phát hiện/sửa và thêm regression. Sau tinh chỉnh bảo toàn origin, unit cuối **6 passed, 2 DB tests skipped** do lượt đó không bật biến DB; các DB tests đã đạt ở nhóm 16 trước đó. Không ghi là full suite hoặc CI remote.
- Bao phủ GET/bytes/MIME/ảnh hỏng/redirect/403/429/size, GTIN padding đúng/sai, tên gốc/plant milk/đơn vị không đoán, source vs editorial, staging không public, digest/version/idempotency, stale approval rollback và chặn SKU có giá bán. Authentication/Admin/Inventory giữ hồi quy fixture.
- Playwright Edge đã tái hiện URL `expiry?state=expired` nhưng select vẫn `near`; sửa key theo query để trạng thái/form/request đổi cùng đường dẫn. Sau sửa selected=expired và request batches có state=expired. Không thay logic ledger/FEFO. Chi tiết nhãn nguồn/dịch và ảnh nguồn kiểm trên UI thật.
- `npm run check`, `npm run build`, host `pip check` đạt. Pillow **13.0.0** pin và chạy thật trên Python 3.12 Windows/Linux; bundle cuối 537.91 kB còn cảnh báo >500 kB.
- Backup PostgreSQL ngoài repo trước ghi, 23.692.274 bytes; restore riêng `retailops_restore_catalog_quality_20261207`, thử staging/approve trên bản restore trước publish live. Migration 014 kiểm rollback và chạy lại hai lần. Không thay database/volume/credential/n8n workflows; guardrail live: historical 1.067.001, staff 1, orders/movements/sale-price 0. Không nhập lại UCI.

Còn thiếu 19 tên Việt, 18 ảnh đại diện, 23 brand, 20 danh mục và 66 quy cách; cần nguồn/nhãn rõ hơn. Một giá tham chiếu lịch sử không đủ để mở bán; chưa có giá bán hoặc stock chứng từ. Bước sau: quản lý xác nhận các variant/nhãn còn thiếu và cung cấp feed có quyền, không mở rộng số lượng hoặc tự suy ra giá/tồn. Ba script cá nhân luôn ngoài Git.
