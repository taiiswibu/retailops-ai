from datetime import date, datetime
from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field, model_validator


class Filters(BaseModel):
    start: date | None = Field(None, ge=date(1900, 1, 1), le=date(2100, 12, 31))
    end: date | None = Field(None, ge=date(1900, 1, 1), le=date(2100, 12, 31))
    country: str | None = Field(None, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
    stock_code: str | None = Field(None, min_length=1, max_length=40, pattern=r"^[^\x00-\x1f\x7f]+$")

    @model_validator(mode="after")
    def validate_dates(self):
        if (self.start is None) != (self.end is None):
            raise ValueError("Supply both start and end")
        if self.start and self.end <= self.start:
            raise ValueError("End must be after start (exclusive)")
        return self


class TrendFilters(Filters):
    grain: Literal["day", "week", "month"] = "month"


class PageFilters(Filters):
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=10000)


class Snapshot(BaseModel):
    source_sha256: str
    processed_at: datetime
    loaded_at: datetime
    first_seen: datetime | None
    last_seen: datetime | None
    mode: Literal["historical"] = "historical"
    currency: Literal["GBP"] = "GBP"


class Period(BaseModel):
    start: date
    end: date
    coverage: Literal["inside_observed_span", "partial", "outside_observed_span"]


class Kpis(BaseModel):
    lines: int
    sale_lines: int
    sale_invoices: int
    cancellation_invoices: int
    gross_gbp: Decimal
    cancellation_gbp: Decimal
    adjustment_gbp: Decimal
    net_gbp: Decimal
    aov_gbp: Decimal | None
    observed_days: int


class TrendPoint(Kpis):
    bucket: date
    coverage: Period


class Comparison(BaseModel):
    current: Kpis
    previous: Kpis
    previous_period: Period
    comparable: bool
    gross_delta_gbp: Decimal
    cancellation_effect_gbp: Decimal
    net_delta_gbp: Decimal
    invoice_delta: int
    aov_delta_gbp: Decimal | None


class RankedItem(Kpis):
    key: str
    kind: Literal["market", "sku_pattern", "special_code", "review_code"]
    gross_share: Decimal | None


class CustomerSummary(BaseModel):
    sale_lines: int
    known_sale_lines: int
    coverage_ratio: Decimal | None
    known_customers: int
    repeat_customers: int
    repeat_ratio: Decimal | None
    average_invoices: Decimal | None
    known_gross_gbp: Decimal


class Segment(BaseModel):
    segment: Literal["active_high_value", "recent_single", "lapsed_priority", "monitor"]
    customers: int
    avg_recency_days: Decimal
    avg_frequency: Decimal
    gross_gbp: Decimal
    avg_r: Decimal
    avg_f: Decimal
    avg_m: Decimal
    action: str


class CustomerSegments(BaseModel):
    summary: CustomerSummary
    as_of: date
    segments: list[Segment]


class DataQuality(BaseModel):
    raw: int
    accepted: int
    rejected: dict[str, int]
    missing_customer_accepted: int
    missing_description_accepted: int
    rows_by_sheet: dict[str, int]
    event_counts: dict[str, int]
    signed_value_gbp_by_kind: dict[str, Decimal]
    reconciliation: Literal["matched", "mismatch", "manifest_unavailable"]


class Evidence(BaseModel):
    label: str
    value: Decimal | int | None
    unit: Literal["GBP", "count", "ratio", "score"]


class Drilldown(BaseModel):
    page: Literal["sales", "products", "customers", "forecast", "quality"]
    start: date | None = None
    end: date | None = None
    country: str | None = None
    stock_code: str | None = None
    rank: Literal["sales", "cancellations"] | None = None


class Insight(BaseModel):
    id: str
    title: str
    period: Period
    priority: Literal["high", "medium", "info"]
    status: Literal["review", "observed", "insufficient_data"]
    owner: str
    evidence: list[Evidence]
    action: str
    limitation: str
    drilldown: Drilldown


T = TypeVar("T")


class Report(BaseModel, Generic[T]):
    snapshot: Snapshot
    period: Period
    country: str | None
    stock_code: str | None
    data: T


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_offset: int | None
