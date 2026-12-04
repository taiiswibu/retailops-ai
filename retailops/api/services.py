"""Historical reporting policy, completeness, and actions."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import HTTPException

from retailops.api import repository as repo
from retailops.api.db import processed_directory
from retailops.api.schemas import Filters, Period, Snapshot
from retailops.load import summarize
from retailops.profile import read_manifest, reconcile
from psycopg import sql

DAY = timedelta(days=1)
SPECIAL_CODES = {"POST", "DOT", "M", "AMAZONFEE", "BANK CHARGES", "C2", "ADJUST", "ADJUST2"}
SEGMENT_ACTIONS = {
    "active_high_value": "Ưu tiên khảo sát nhóm mua đều, giá trị cao.",
    "recent_single": "Thiết kế thử nhắc mua lần hai nếu có đồng ý liên hệ.",
    "lapsed_priority": "Xem lại lịch mua trước khi đề xuất thử nghiệm tái kích hoạt.",
    "monitor": "Theo dõi ở kỳ tiếp theo trước khi ưu tiên chăm sóc.",
}


def active_snapshot(connection):
    record = repo.snapshot(connection)
    if record is None:
        raise HTTPException(503, "No active historical snapshot")
    return Snapshot.model_validate(record)


def next_month(day):
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def describe_period(snapshot, start, end):
    first, last = snapshot.first_seen, snapshot.last_seen
    if not first or not last or end <= first.date() or start > last.date():
        coverage = "outside_observed_span"
    elif start <= first.date() or end > last.date():
        coverage = "partial"
    else:
        coverage = "inside_observed_span"
    return Period(start=start, end=end, coverage=coverage)


@dataclass(frozen=True)
class ReportScope:
    snapshot: Snapshot
    period: Period
    filters: Filters

    @classmethod
    def resolve(cls, connection, filters):
        snapshot = active_snapshot(connection)
        start, end = filters.start, filters.end
        if start is None:
            if not snapshot.first_seen or not snapshot.last_seen:
                raise HTTPException(409, "Active snapshot has no date coverage; supply an explicit period")
            last = snapshot.last_seen.date()
            end = last.replace(day=1)
            start = (end - DAY).replace(day=1)
            first = snapshot.first_seen.date()
            if start <= first:
                start, end = first, last + DAY
        return cls(snapshot, describe_period(snapshot, start, end), filters)

    def parameters(self, period=None):
        selected = period or self.period
        return {
            "start": selected.start,
            "end": selected.end,
            "country": self.filters.country,
            "stock_code": self.filters.stock_code,
        }

    def wrap(self, data):
        return {
            "snapshot": self.snapshot,
            "period": self.period,
            "country": self.filters.country,
            "stock_code": self.filters.stock_code,
            "data": data,
        }


def comparison(connection, scope):
    period = scope.period
    previous_period = describe_period(scope.snapshot, period.start - (period.end - period.start), period.start)
    current = repo.kpis(connection, scope.parameters())
    previous = repo.kpis(connection, scope.parameters(previous_period))
    return {
        "current": current,
        "previous": previous,
        "previous_period": previous_period,
        "comparable": (period.coverage == previous_period.coverage == "inside_observed_span"
                       and bool(current["lines"]) and bool(previous["lines"])),
        "gross_delta_gbp": current["gross_gbp"] - previous["gross_gbp"],
        "cancellation_effect_gbp": previous["cancellation_gbp"] - current["cancellation_gbp"],
        "net_delta_gbp": current["net_gbp"] - previous["net_gbp"],
        "invoice_delta": current["sale_invoices"] - previous["sale_invoices"],
        "aov_delta_gbp": current["aov_gbp"] - previous["aov_gbp"]
        if current["aov_gbp"] is not None and previous["aov_gbp"] is not None else None,
    }


def trend_report(connection, scope, grain):
    for point in repo.trends(connection, {**scope.parameters(), "grain": grain}):
        bucket = point["bucket"]
        natural_end = next_month(bucket) if grain == "month" else bucket + timedelta(
            days=7 if grain == "week" else 1
        )
        start, end = max(bucket, scope.period.start), min(natural_end, scope.period.end)
        coverage = describe_period(scope.snapshot, start, end)
        if (bucket != start or natural_end != end) and coverage.coverage == "inside_observed_span":
            coverage.coverage = "partial"
        yield {**point, "coverage": coverage}


def ranking(connection, scope, group, order):
    filters = scope.filters
    rows = repo.ranked(connection, {**scope.parameters(), "limit": filters.limit + 1, "offset": filters.offset},
                       group, order)
    for row in rows:
        key = row["key"]
        if group == "country":
            row["kind"] = "market"
        elif key.upper() in SPECIAL_CODES:
            row["kind"] = "special_code"
        else:
            row["kind"] = "sku_pattern" if re.fullmatch(r"[0-9]{5}[A-Za-z]*", key) else "review_code"
    return {
        "items": rows[:filters.limit],
        "next_offset": filters.offset + filters.limit
        if len(rows) > filters.limit and filters.offset + filters.limit <= 10000 else None,
    }


def customer_segments(connection, scope):
    params = scope.parameters()
    return {
        "summary": repo.customer_summary(connection, params),
        "as_of": scope.period.end - DAY,
        "segments": [
            {**row, "action": SEGMENT_ACTIONS[row["segment"]]} for row in repo.segments(connection, params)
        ],
    }


def quality(connection, snapshot):
    manifest = {"source_sha256": snapshot.source_sha256, "rows_by_sheet": {}}
    status = "manifest_unavailable"
    try:
        candidate = read_manifest(processed_directory())
        if candidate["source_sha256"] == snapshot.source_sha256:
            if isinstance(candidate.get("rows_by_sheet"), dict):
                manifest = candidate
                status = "matched"
            else:
                status = "mismatch"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    observed = summarize(connection, manifest, sql.Identifier("historical", "active_transaction_lines"),
                         sql.Identifier("historical", "active_rejected_rows"))
    if status == "matched":
        try:
            reconcile(manifest, observed)
        except (ValueError, TypeError, KeyError, ArithmeticError):
            status = "mismatch"
    return {**observed, "reconciliation": status}
