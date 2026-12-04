import asyncio
import json
from decimal import Decimal

import httpx

from retailops.api.app import app
from retailops.api.db import database as request_database
from retailops.load import load
from test_load import database, processed_workbook, pytestmark


def test_snapshot_isolation_filters_and_sql_reconciliation(database, tmp_path, monkeypatch):
    _, first = processed_workbook(tmp_path, "first", 3.1)
    _, second = processed_workbook(tmp_path, "second", 4.2)
    with database() as connection:
        load(connection, first)
        active = load(connection, second)["source_sha256"]
        expected = connection.execute("""
            SELECT sum(quantity * unit_price), count(DISTINCT invoice_no)
            FROM historical.transaction_lines
            WHERE source_sha256 = %s AND invoice_no = '1000'
        """, (active,)).fetchone()

    def override():
        with database() as connection:
            yield connection

    monkeypatch.setenv("RETAILOPS_PROCESSED", str(second))
    monkeypatch.setenv("RETAILOPS_FORECAST_DIR", str(tmp_path))
    app.dependency_overrides[request_database] = override
    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            prefix = "/api/v1"
            scope = {"start": "2010-01-01", "end": "2010-01-02", "country": "United Kingdom", "stock_code": "00001"}
            response = await client.get(f"{prefix}/sales/kpis", params=scope)
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["snapshot"]["source_sha256"] == active
            assert (Decimal(result["data"]["gross_gbp"]), result["data"]["sale_invoices"]) == expected
            assert Decimal(result["data"]["cancellation_gbp"]) == Decimal("4.2")
            assert Decimal(result["data"]["net_gbp"]) == Decimal("12.6")
            assert result["period"]["coverage"] == "partial"

            assert (await client.get(f"{prefix}/sales/kpis", params={"start": "2010-01-01"})).status_code == 422
            assert (await client.get(f"{prefix}/sales/kpis", params={**scope, "end": "2010-01-01"})).status_code == 422
            assert (await client.get(f"{prefix}/sales/trends", params={**scope, "grain": "quarter"})).status_code == 422
            assert (await client.get(f"{prefix}/products/top", params={"limit": 0})).status_code == 422
            empty = (await client.get(f"{prefix}/sales/kpis", params={**scope, "country": "France"})).json()["data"]
            assert empty["lines"] == 0 and empty["aov_gbp"] is None
            outside = (await client.get(f"{prefix}/sales/kpis", params={**scope, "end": "2026-02-01",
                                                                       "start": "2026-01-01"})).json()
            assert outside["period"]["coverage"] == "outside_observed_span"

            assert (await client.get(f"{prefix}/health")).json()["active_snapshot"]
            assert (await client.get(f"{prefix}/data/quality")).json()["data"]["reconciliation"] == "matched"
            manifest_path = second / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest.pop("rows_by_sheet")
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            quality = (await client.get(f"{prefix}/data/quality")).json()["data"]
            assert quality["reconciliation"] == "mismatch" and quality["accepted"] == 4
            assert (await client.get(f"{prefix}/ml/forecast")).status_code == 404
            for endpoint in ("data/snapshot", "sales/trends", "sales/comparison", "products/top",
                             "products/cancellations", "markets/summary", "customers/summary", "customers/segments",
                             "decisions"):
                response = await client.get(f"{prefix}/{endpoint}", params=scope)
                assert response.status_code == 200, response.text
            customer = (await client.get(f"{prefix}/customers/summary", params=scope)).json()["data"]
            assert customer["sale_lines"] == 2 and customer["known_customers"] == 0
            comparison = (await client.get(f"{prefix}/sales/comparison", params=scope)).json()["data"]
            assert not comparison["comparable"]
            assert Decimal(comparison["gross_delta_gbp"]) + Decimal(comparison["cancellation_effect_gbp"]) == Decimal(
                comparison["net_delta_gbp"]
            )
            decisions = (await client.get(f"{prefix}/decisions", params=scope)).json()["data"]
            by_id = {item["id"]: item for item in decisions}
            assert by_id["net_movement"]["status"] == "insufficient_data"
            assert by_id["cancellation_review"]["owner"] == "Quản lý Sales"
            assert by_id["cancellation_review"]["drilldown"]["stock_code"] == "00001"
            assert Decimal(by_id["cancellation_review"]["evidence"][0]["value"]) == Decimal("4.2")
            assert Decimal(by_id["identity_coverage"]["evidence"][2]["value"]) == 0
    try:
        asyncio.run(verify())
    finally:
        app.dependency_overrides.pop(request_database)
