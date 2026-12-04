"""Rule-based insights with evidence and drilldowns for Day 2."""

from datetime import timedelta
from decimal import Decimal
from statistics import median

from retailops.api import repository as repo, services
from retailops.api.schemas import Drilldown, Evidence, Insight
from retailops.forecast_contract import read_artifact

DROP_THRESHOLD = Decimal("-0.10")
COVERAGE_THRESHOLD = Decimal("0.90")
ANOMALY_THRESHOLD = Decimal("3.5")


def evidence(label, value, unit):
    return Evidence(label=label, value=value, unit=unit)


def drilldown(scope, page, **changes):
    params = scope.parameters()
    return Drilldown(page=page, **{**params, **changes})


def sales_insight(connection, scope):
    comparison = services.comparison(connection, scope)
    current, previous = comparison["current"], comparison["previous"]
    usable = comparison["comparable"] and previous["net_gbp"] > 0
    movement = comparison["net_delta_gbp"] / previous["net_gbp"] if usable else None
    falling = movement is not None and movement < 0
    return Insight(
        id="net_movement",
        title="Giá trị giao dịch ròng giảm" if falling else "Biến động giá trị giao dịch ròng",
        period=scope.period,
        priority="high" if falling and movement <= DROP_THRESHOLD else "medium" if falling else "info",
        status="review" if falling else "observed" if usable else "insufficient_data",
        owner="Quản lý Sales",
        evidence=[
            evidence("Dòng kỳ hiện tại", current["lines"], "count"),
            evidence("Dòng kỳ liền trước", previous["lines"], "count"),
            evidence("Chênh lệch ròng", comparison["net_delta_gbp"] if usable else None, "GBP"),
            evidence("Thay đổi so với kỳ liền trước", movement, "ratio"),
            evidence("Đóng góp sale gộp", comparison["gross_delta_gbp"] if usable else None, "GBP"),
            evidence("Ảnh hưởng giao dịch hủy", comparison["cancellation_effect_gbp"] if usable else None, "GBP"),
        ],
        action=("Kiểm tra số hóa đơn, AOV và mã hủy đóng góp vào chênh lệch."
                if usable else "Chọn hai kỳ đủ phạm vi quan sát, có dòng giao dịch và kỳ đối chiếu ròng dương."),
        limitation="Hai kỳ cùng số ngày. Khác biệt mùa vụ và lịch hoạt động có thể ảnh hưởng kết quả.",
        drilldown=drilldown(scope, "sales"),
    )


def cancellation_insight(connection, scope):
    rows = repo.ranked(connection, {**scope.parameters(), "limit": 1, "offset": 0}, "stock_code", "cancellation_gbp")
    top = rows[0] if rows else None
    return Insight(
        id="cancellation_review",
        title=f"Mã {top['key']} có giá trị hủy cao nhất" if top else "Chưa có mã hủy để xếp hạng",
        period=scope.period, priority="medium" if top else "info",
        status="review" if top else "insufficient_data", owner="Quản lý Sales",
        evidence=[
            evidence("Giá trị hủy", top["cancellation_gbp"] if top else None, "GBP"),
            evidence("Hóa đơn hủy", top["cancellation_invoices"] if top else None, "count"),
        ],
        action=("Xác minh mã hàng hay mã phí, rồi kiểm tra hồ sơ giao dịch liên quan."
                if top else "Thử mở rộng kỳ hoặc bỏ bộ lọc mã."),
        limitation="Dữ liệu thiếu lý do hủy và liên kết đáng tin cậy với hóa đơn gốc.",
        drilldown=drilldown(scope, "products", rank="cancellations",
                            stock_code=top["key"] if top else scope.filters.stock_code),
    )


def customer_insight(connection, scope):
    customers = repo.customer_summary(connection, scope.parameters())
    coverage = customers["coverage_ratio"]
    low_coverage = coverage is not None and coverage < COVERAGE_THRESHOLD
    return Insight(
        id="identity_coverage",
        title="Độ phủ mã khách dưới 90%" if low_coverage else "Độ phủ định danh khách hàng",
        period=scope.period, priority="medium" if low_coverage else "info",
        status="review" if low_coverage else "observed" if coverage is not None else "insufficient_data",
        owner="Marketing",
        evidence=[
            evidence("Dòng sale có mã", customers["known_sale_lines"], "count"),
            evidence("Dòng sale", customers["sale_lines"], "count"),
            evidence("Độ phủ dòng sale", coverage, "ratio"),
            evidence("Khách quay lại trong nhóm có mã", customers["repeat_ratio"], "ratio"),
        ],
        action=("Đọc RFM trong tập có mã và xem lại kỳ phân tích trước khi chọn nhóm thử nghiệm."
                if coverage is not None else "Chọn kỳ có dòng sale để kiểm tra độ phủ."),
        limitation="Dữ liệu không có thông tin đồng ý liên hệ. Tỷ lệ quay lại chỉ mô tả nhóm đã định danh.",
        drilldown=drilldown(scope, "customers"),
    )


def anomaly_candidates(series, start, end):
    """Score observed days using up to eight earlier observations on the same weekday."""
    for day in sorted(series):
        if not start <= day < end:
            continue
        prior_days = [day - timedelta(weeks=offset) for offset in range(1, 9)]
        reference = [series[prior] for prior in prior_days if prior in series]
        if len(reference) < 6:
            continue
        center = median(reference)
        spread = median(abs(value - center) for value in reference)
        if spread == 0:
            continue
        actual = series[day]
        score = (actual - center) / (Decimal("1.4826") * spread)
        if abs(score) >= ANOMALY_THRESHOLD:
            yield day, actual, center, score, len(reference)


def anomaly_insight(connection, scope):
    snapshot = scope.snapshot
    if not snapshot.first_seen or not snapshot.last_seen:
        return None
    start = max(scope.period.start, snapshot.first_seen.date() + services.DAY)
    end = min(scope.period.end, snapshot.last_seen.date())
    if start >= end:
        return None
    lookback = max(start - timedelta(weeks=8), snapshot.first_seen.date() + services.DAY)
    rows = repo.trends(connection, {**scope.parameters(), "start": lookback, "end": end, "grain": "day"})
    values = {row["bucket"]: row["gross_gbp"] for row in rows}
    candidate = max(anomaly_candidates(values, start, end), key=lambda item: abs(item[3]), default=None)
    if candidate is None:
        return None
    day, actual, center, score, sample_size = candidate
    return Insight(
        id="unusual_sale_day",
        title=f"Giá trị sale khác mức thường thấy ngày {day:%d/%m/%Y}",
        period=services.describe_period(snapshot, day, day + services.DAY),
        priority="medium", status="review", owner="Quản lý Sales",
        evidence=[
            evidence("Sale gộp ghi nhận", actual, "GBP"),
            evidence("Trung vị các ngày cùng thứ", center, "GBP"),
            evidence("Số ngày làm mốc", sample_size, "count"),
            evidence("Độ lệch chuẩn hóa theo MAD", score, "score"),
        ],
        action="Kiểm tra hóa đơn lớn và mã đóng góp nhiều trong ngày.",
        limitation="Tín hiệu thống kê từ 6–8 ngày cùng thứ, chưa xác định nguyên nhân kinh doanh.",
        drilldown=drilldown(scope, "products", start=day, end=day + services.DAY),
    )


def forecast_insight(scope):
    if scope.filters.country or scope.filters.stock_code:
        return None
    try:
        artifact = read_artifact(scope.snapshot.source_sha256)
    except (OSError, ValueError):
        return None
    if not scope.period.start <= artifact.origin < scope.period.end:
        return None
    selected = f"{artifact.selected_model}_gbp"
    supported = [point for point in artifact.points if getattr(point, selected) is not None]
    estimate = sum(getattr(point, selected) for point in supported) if supported else None
    return Insight(
        id="forecast_review", title="Ước lượng sale cho bảy ngày lịch sử tiếp theo",
        period=services.describe_period(scope.snapshot, artifact.points[0].date, artifact.points[-1].date + services.DAY),
        priority="info", status="observed" if supported else "insufficient_data", owner="Planning",
        evidence=[
            evidence("Ngày đủ đầu vào", len(supported), "count"),
            evidence("Giá trị dự báo trên các ngày đủ đầu vào", estimate, "GBP"),
        ],
        action="Mở kiểm định, xem sai số và ngày thiếu trước khi dùng cho kịch bản kế hoạch.",
        limitation="Dự báo toàn bộ thị trường từ mốc lịch sử. Thiếu tồn kho, lead time và giao dịch hiện tại.",
        drilldown=Drilldown(page="forecast"),
    )


def insights(connection, scope):
    items = [
        sales_insight(connection, scope),
        cancellation_insight(connection, scope),
        customer_insight(connection, scope),
        anomaly_insight(connection, scope),
        forecast_insight(scope),
    ]
    priority = {"high": 0, "medium": 1, "info": 2}
    return sorted((item for item in items if item is not None), key=lambda item: priority[item.priority])
