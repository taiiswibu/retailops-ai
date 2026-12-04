# API phân tích lịch sử

FastAPI phục vụ Swagger tại `/docs` và JSON schema tại `/openapi.json`. Các tuyến dưới đây dùng tiền tố `/api/v1`.

| Tuyến GET | Nội dung |
|---|---|
| `/health`, `/data/snapshot`, `/data/quality` | Kết nối PostgreSQL, snapshot hiện hành và đối soát với manifest local nếu cùng SHA. |
| `/sales/kpis`, `/sales/trends`, `/sales/comparison` | KPI, chuỗi kỳ ngày/tuần/tháng và kỳ liền trước có cùng số ngày. Hiệu ứng hủy bằng giá trị hủy kỳ trước trừ kỳ hiện tại. |
| `/products/top`, `/products/cancellations`, `/markets/summary` | Bảng xếp hạng mã hoặc thị trường. `gross_share` là tỷ trọng gross trong toàn bộ tập lọc trước phân trang. |
| `/customers/summary`, `/customers/segments` | Tổng hợp khách đã định danh, độ phủ trên dòng sale và nhóm RFM. |
| `/ml/forecast`, `/ml/metrics` | Dự báo 7 ngày và đánh giá walk-forward toàn snapshot ở mốc lịch sử. Trả 404 nếu snapshot chưa có artifact. |
| `/decisions` | Insight có trạng thái, kỳ, bằng chứng, ưu tiên, người phụ trách, hành động, giới hạn và tham số mở trang chi tiết. |

Các tuyến phân tích nhận hai ngày `start` và `end` cùng lúc, theo dạng `YYYY-MM-DD`, đầu kỳ gồm và cuối kỳ loại. Mặc định là tháng ngay trước tháng cuối cùng quan sát được, khi đủ phạm vi để dùng kỳ đó. `country` và `stock_code` khớp chính xác. `grain` nhận `day`, `week` (bắt đầu thứ Hai) hoặc `month`. Các bảng phân trang dùng `limit` 1–100, `offset` 0–10000 và trả `next_offset`.

Phản hồi phân tích có `snapshot`, `period`, bộ lọc và `data`. Tiền GBP trả dạng chuỗi thập phân. AOV là null nếu không có hóa đơn sale. Số 0 ở tổng hợp có `lines = 0` chỉ biểu thị không có dòng khớp. Chuỗi thời gian chỉ chứa các kỳ có bản ghi. `inside_observed_span` cho biết kỳ nằm trong khoảng quan sát, chưa xác minh mọi ngày vận hành. Kỳ biên hoặc bucket bị cắt mang trạng thái `partial`. Đọc [hợp đồng KPI Day 1](DAY1_DATA_QUALITY.md#kpi-đủ-điều-kiện-cho-báo-cáo-lịch-sử).

API trả 422 khi tham số sai, 503 khi PostgreSQL hoặc snapshot không dùng được, 409 khi snapshot trống và thiếu mốc ngày. Mỗi yêu cầu dùng một transaction chỉ đọc ở mức Repeatable Read để metadata và số liệu cùng một snapshot.

Khi FastAPI đang chạy, dùng `python -m retailops.verify_analytics` để kiểm tra API với truy vấn độc lập trên bảng gốc và đo thời gian phản hồi local. Truy vấn kiểm chứng dùng `quantity * unit_price` để đối chiếu trường giá trị đã chuẩn hóa.

Các tuyến ML có phạm vi toàn snapshot và không dùng bộ lọc bán hàng. `/ml/forecast` luôn có 7 mốc ngày, các giá trị thiếu trả null. `/ml/metrics` trả cùng nguồn và giờ huấn luyện, split, MAE/RMSE/WAPE, sai số từng tuần và horizon. [Quy trình và kết quả kiểm định](DAY2_FORECAST.md).

`/decisions` trả bằng chứng có `label`, `value` và `unit` (`GBP`, `count`, `ratio`, `score`). Giá trị chưa đủ cơ sở trả null. `drilldown` định danh trang và bộ lọc có kiểu dữ liệu, dùng lại được ở các luồng báo cáo. [Quy tắc và giới hạn nghiệp vụ](DAY2_BUSINESS_INTELLIGENCE.md#decision-center).
