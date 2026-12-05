# Roadmap theo chức năng và phiên bản

Mỗi mốc đi qua feature branch, commit tiếng Việt có dấu, hồi quy và Pull Request. Các mã phiên bản dưới đây là đề xuất, không phải tag đã phát hành. Gate theo thứ tự phụ thuộc, triển khai song song chỉ khi có test fixture riêng và module boundary ổn định.

| Mốc | Chủ đề và nhánh khi bắt đầu | Cổng ra |
|---|---|---|
| Foundation · hồ sơ nền tảng | `feature/retail-platform`, audit, BRD/SRS/ERD, nguồn, migration, thanh toán, AI/QA | Nền cũ chạy, có quyết định MVP, tài liệu và PR. Ghi blocker nguồn. |
| 0.1 · Catalog vận hành | `feature/product-catalog`, nhập feed cấp quyền, taxonomy, giá bán duyệt, gallery và nguồn | Đạt gate 500/95%/provenance nếu nguồn cho phép. Show empty nếu thiếu. Quản lý duyệt release rồi mới bật checkout vận hành. |
| 0.2 · Kho và mua hàng | `feature/inventory`, suppliers, PO/receipt, lô, hạn, kiểm kê, adjustment và reserved stock | Đối soát stock ledger và thử receipt/expiry/concurrent checkout. Fixture riêng cho phép làm khi đang chờ feed. |
| 0.3 · Đơn và thanh toán | `feature/payment` và nhánh storefront khi có thay đổi shop, VNPAY sandbox, refund, fulfillment, phân quyền nhân viên | Signed IPN/query, hold expiry và late payment, đối soát currency, browser E2E. Production cần quyết định riêng. |
| 0.4 · Hỗ trợ và vận hành AI | `feature/shopping-assistant`, `feature/automation`, rồi agent orchestration nếu tool gate đạt | Hỏi tiếng Việt, so sánh/giỏ với xác nhận, nguồn và quyền. Master giữ approval và Telegram. Thêm inventory/payment/support jobs. |
| 0.5 · Chất lượng và vận hành | `feature/quality-assurance`, dashboard ngoại lệ, CI, incident, audit, backup/restore | Restore cô lập, drill incident có bằng chứng, quyền/PII/latency đo thật, gate PR. |
| Mở rộng | POS, scanner, voucher, yêu thích, reviews đã mua, nhiều kho, ML và OpenClaw theo nhu cầu | Chỉ mở khi pilot chứng minh nhu cầu, dữ liệu và hiệu quả. |

## Lộ trình ML

| Hạng mục | Dữ liệu và baseline | Gate |
|---|---|---|
| Semantic search | Catalog được phép, query tiếng Việt có relevance. Baseline PostgreSQL FTS | Recall@k/MRR theo nhóm query, p95 và RAM. Model CPU nhỏ sau khi đủ benchmark. |
| Recommendation theo nội dung | Metadata, category/brand và tương thích quy cách, baseline quy tắc | Precision@k đo với nhóm đánh giá, hiển thị giải thích, loại sản phẩm không bán. |
| Market basket | Đơn hoàn tất cùng cửa hàng, SKU ổn định. Baseline đếm cặp | Support, confidence, lift, holdout theo thời gian. Loại cancelled/fixture. Không suy diễn nhân quả. |
| RFM | Liên kết khách với đơn có sự đồng ý, hành vi đã ghi nhận | Coverage và ổn định cohort, kiểm thời gian/chất lượng. RFM UCI chỉ là benchmark lịch sử. |
| Forecast | Sales timeline đủ dài, ngày đóng cửa, hết hàng, mùa vụ. Seasonal naive | Holdout theo thời gian, WAPE/MAE theo nhóm, không leakage. Dùng giá crawl không thể huấn luyện doanh số. |
| Anomaly | Chuỗi event tồn/tiền và incident có nhãn. Baseline ngưỡng và reconciliation | Precision cảnh báo, false positives, thời gian xử lý. Không tự thay đổi tồn/chi tiền. |

Bản `feature/inventory` đã triển khai P0 kho/mua hàng và P1 scanner bàn phím, kiểm kê, analytics,
Inventory Agent, Master/WF10 và Telegram mock. Bằng chứng và giới hạn ở [hồ sơ kho](INVENTORY_MANAGEMENT.md).
Gate vận hành vẫn cần chứng từ nhập và giá bán thật, xác nhận role/policy với cửa hàng và feed đủ quyền;
không dùng fixture để mở bán. Milestone tiếp theo là đơn/thanh toán sandbox khi được yêu cầu,
bao gồm callback/query và race với hold expiry; chưa bắt đầu trong inventory.
