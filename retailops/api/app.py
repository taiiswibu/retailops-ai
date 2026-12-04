"""FastAPI entry point for the historical BI portal."""

import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from retailops.api import decisions, repository as repo, services
from retailops.api.db import database
from retailops.api.schemas import (
    Comparison, CustomerSegments, CustomerSummary, DataQuality, Filters, Insight, Kpis, Page, PageFilters,
    RankedItem, Report, Snapshot, TrendFilters, TrendPoint,
)
from retailops.automation.api import router as automation_router
from retailops.automation.master import router as master_router
from retailops.forecast_contract import ForecastEvaluation, ForecastResult, read_artifact

app = FastAPI(title="RetailOps AI", version="0.3.0", description="Historical retail analytics and report approval.")
api = APIRouter(prefix="/api/v1")
DB = Annotated[psycopg.Connection, Depends(database)]
logger = logging.getLogger(__name__)


@app.exception_handler(psycopg.Error)
async def postgres_error(request: Request, error: psycopg.Error):
    logger.warning("Database request failed: %s %s (%s)", request.method, request.url.path,
                   error.sqlstate or type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Historical database unavailable"})


@api.get("/health")
def health(connection: DB) -> dict[str, str | bool]:
    active = connection.execute("SELECT EXISTS (SELECT 1 FROM historical.active_snapshot)").fetchone()[0]
    return {"status": "ok", "database": "reachable", "active_snapshot": active}


@api.get("/data/snapshot")
def snapshot(connection: DB) -> Snapshot:
    return services.active_snapshot(connection)


@api.get("/data/quality")
def data_quality(connection: DB) -> Report[DataQuality]:
    selected = services.active_snapshot(connection)
    if selected.first_seen is None or selected.last_seen is None:
        raise HTTPException(409, "Active snapshot has no date coverage")
    start, end = selected.first_seen.date(), selected.last_seen.date() + services.DAY
    scope = services.ReportScope(selected, services.describe_period(selected, start, end), Filters())
    return scope.wrap(services.quality(connection, selected))


@api.get("/sales/kpis")
def sales_kpis(connection: DB, filters: Annotated[Filters, Query()]) -> Report[Kpis]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(repo.kpis(connection, scope.parameters()))


@api.get("/sales/trends")
def sales_trends(connection: DB, filters: Annotated[TrendFilters, Query()]) -> Report[list[TrendPoint]]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(list(services.trend_report(connection, scope, filters.grain)))


@api.get("/sales/comparison")
def sales_comparison(connection: DB, filters: Annotated[Filters, Query()]) -> Report[Comparison]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(services.comparison(connection, scope))


@api.get("/products/top")
def top_products(connection: DB, filters: Annotated[PageFilters, Query()]) -> Report[Page[RankedItem]]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(services.ranking(connection, scope, "stock_code", "gross_gbp"))


@api.get("/products/cancellations")
def product_cancellations(connection: DB, filters: Annotated[PageFilters, Query()]) -> Report[Page[RankedItem]]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(services.ranking(connection, scope, "stock_code", "cancellation_gbp"))


@api.get("/markets/summary")
def market_summary(connection: DB, filters: Annotated[PageFilters, Query()]) -> Report[Page[RankedItem]]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(services.ranking(connection, scope, "country", "market"))


@api.get("/customers/summary")
def customer_summary(connection: DB, filters: Annotated[Filters, Query()]) -> Report[CustomerSummary]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(repo.customer_summary(connection, scope.parameters()))


@api.get("/customers/segments")
def customer_segments(connection: DB, filters: Annotated[Filters, Query()]) -> Report[CustomerSegments]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(services.customer_segments(connection, scope))


def forecast_artifact(connection):
    selected = services.active_snapshot(connection)
    try:
        return read_artifact(selected.source_sha256)
    except FileNotFoundError:
        raise HTTPException(404, "No forecast trained for the active historical snapshot") from None
    except (OSError, ValueError):
        raise HTTPException(503, "Forecast artifact is unreadable or invalid") from None


@api.get("/ml/forecast")
def forecast(connection: DB) -> ForecastResult:
    return forecast_artifact(connection)


@api.get("/ml/metrics")
def forecast_metrics(connection: DB) -> ForecastEvaluation:
    return forecast_artifact(connection)


@api.get("/decisions")
def decision_center(connection: DB, filters: Annotated[Filters, Query()]) -> Report[list[Insight]]:
    scope = services.ReportScope.resolve(connection, filters)
    return scope.wrap(decisions.insights(connection, scope))


app.include_router(api)
app.include_router(automation_router)
app.include_router(master_router)
