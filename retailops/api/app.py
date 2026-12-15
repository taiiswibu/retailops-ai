"""FastAPI entry point for the historical BI portal."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

from retailops.api import decisions, repository as repo, services
from retailops.api.db import database
from retailops.api.schemas import (
    Comparison, CustomerSegments, CustomerSummary, DataQuality, Filters, Insight, Kpis, Page, PageFilters,
    RankedItem, Report, Snapshot, TrendFilters, TrendPoint,
)
from retailops.automation.api import router as automation_router
from retailops.automation.master import router as master_router
from retailops.catalog.api import router as catalog_router
from retailops.catalog.automation import router as collection_router
from retailops.catalog.collect import worker as catalog_worker
from retailops.commerce.api import router as commerce_router
from retailops.commerce.outbox import run_worker
from retailops.staff import router as staff_router, authorize as authorize_staff, authorized
from retailops.store import operating_store
from retailops.store.admin import router as admin_router
from retailops.store.catalog import router as store_catalog_router
from retailops.store.operations import router as store_operations_router
from retailops.store.inventory import router as inventory_router
from retailops.store.receipt_import import router as receipt_import_router
from retailops.store.bulk_receiving import router as bulk_receiving_router
from retailops.store.inventory import service_router as inventory_service_router
from retailops.store.stock import expiration_worker
from retailops.store.stocktaking import router as stocktaking_router
from retailops.store.inventory_analysis import router as inventory_analysis_router
from retailops.store.reporting import router as reporting_router
from retailops.store.native_reporting import router as native_reporting_router
from retailops.store.report_delivery import router as report_delivery_router
from retailops.store.quality import router as quality_router
from retailops.store.copilot import router as copilot_router
from retailops.forecast_contract import ForecastEvaluation, ForecastResult, read_artifact

@asynccontextmanager
async def lifespan(_app):
    if os.getenv("RETAILOPS_DEMO") == "1":
        if (os.getenv("PGDATABASE") != "retailops_demo" or
                os.getenv("RETAILOPS_DELIVERY") != "mock" or
                any(os.getenv(key) for key in ("GEMINI_API_KEY", "GROQ_API_KEY", "TELEGRAM_BOT_TOKEN", "RETAILOPS_ORDER_WEBHOOK_URL"))):
            raise RuntimeError("Unsafe DEMO configuration: isolated database and mock-only delivery required")
    stop = asyncio.Event()
    if os.getenv('RETAILOPS_DEMO')=='1':
        from retailops.load import connect
        from psycopg.rows import dict_row
        from retailops.store.report_delivery import recover
        with connect() as recovery_db:
            recovery_db.autocommit=True
            recovery_db.row_factory=dict_row
            if recovery_db.execute("SELECT to_regclass('retail.delivery_outbox') name").fetchone()['name']:
                recover(recovery_db)
            from retailops.store.quality import recover as recover_operations
            recover_operations(recovery_db)
    archive = not operating_store()
    worker = asyncio.create_task(run_worker(stop)) if archive and os.getenv("RETAILOPS_ORDER_WEBHOOK_URL") else None
    collector = asyncio.create_task(catalog_worker(stop)) if os.getenv("RETAILOPS_CATALOG_WORKER") == "1" else None
    expiration = asyncio.create_task(expiration_worker(stop)) if not archive and os.getenv('RETAILOPS_EXPIRATION_WORKER') == '1' else None
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*(task for task in (worker, collector, expiration) if task is not None))


app = FastAPI(title="RetailOps AI", version="0.4.1", lifespan=lifespan)
from retailops.store.checkout import router as checkout_router
app.include_router(checkout_router)
from retailops.store.shopping_memory import router as shopping_memory_router
app.include_router(shopping_memory_router)
from retailops.store.payment_routes import router as payment_router
app.include_router(payment_router)
app.include_router(staff_router)
app.include_router(inventory_router)
app.include_router(receipt_import_router)
app.include_router(bulk_receiving_router)
app.include_router(inventory_service_router)
app.include_router(stocktaking_router)
app.include_router(inventory_analysis_router)
app.include_router(reporting_router)
app.include_router(native_reporting_router)
app.include_router(report_delivery_router)
app.include_router(quality_router)
app.include_router(copilot_router)
api = APIRouter(prefix="/api/v1")
DB = Annotated[psycopg.Connection, Depends(database)]
logger = logging.getLogger(__name__)


@app.exception_handler(psycopg.Error)
async def postgres_error(request: Request, error: psycopg.Error):
    logger.warning("Database request failed: %s %s (%s)", request.method, request.url.path,
                   error.sqlstate or type(error).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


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
# Reuse the exact historical GET handlers inside Backoffice. Their database
# dependency selects the separate UCI database; existing operating routes stay closed.
historical_staff = APIRouter(prefix='/api/v1/store/staff/historical',
                             tags=['historical read only'], dependencies=[authorized('admin', 'manager')])
for route in api.routes:
    if isinstance(route, APIRoute) and route.path != '/api/v1/health':
        if route.methods != {'GET'}:
            raise RuntimeError('Historical staff adapter only accepts GET routes')
        historical_staff.add_api_route(route.path.removeprefix('/api/v1'), route.endpoint,
                                       methods=['GET'], response_model=route.response_model)
app.include_router(historical_staff)
app.include_router(automation_router)
app.include_router(master_router)


app.include_router(commerce_router)
app.include_router(catalog_router)
app.include_router(collection_router)
app.include_router(store_catalog_router)
app.include_router(store_operations_router)
app.include_router(admin_router)


@app.middleware("http")
async def protect_staff_dashboard(request, call_next):
    path = request.url.path
    store = path.startswith("/api/v1/store/")
    sandbox = path.startswith("/api/v1/commerce/")
    if (operating_store() and path.startswith("/api/v1/")
            and path != "/api/v1/health" and not store):
        return JSONResponse(status_code=404, content={"detail": "Tuyến này thuộc bản lưu trữ"})
    if (os.getenv("RETAILOPS_REQUIRE_STAFF") == "1" and path.startswith("/api/v1/")
            and path != "/api/v1/health" and not sandbox and not store
            and not path.startswith("/api/v1/automation/")):
        from retailops.commerce.auth import database as staff_database
        try:
            with contextmanager(staff_database)() as db:
                authorize_staff(request, db, ("admin", "manager"))
        except HTTPException as error:
            return JSONResponse(status_code=error.status_code, content={"detail": error.detail})
        except psycopg.Error:
            return JSONResponse(status_code=503, content={"detail": "Database unavailable"})
    response = await call_next(request)
    if store or sandbox or path.startswith("/api/v1/automation/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def safe_validation_error(request, error):
    if request.url.path.startswith(("/api/v1/commerce/", "/api/v1/store/")):
        return JSONResponse(status_code=422, content={"detail": "Dữ liệu yêu cầu không hợp lệ"})
    return await request_validation_exception_handler(request, error)
