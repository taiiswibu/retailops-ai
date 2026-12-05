"""Cross-check live Day 2 API results with an independent PostgreSQL query."""

import argparse
import os
from decimal import Decimal
from time import perf_counter

import httpx

from retailops.load import connect

REFERENCE_SQL = """
SELECT sum(CASE WHEN event_kind = 'sale' THEN quantity * unit_price ELSE 0 END),
       abs(sum(CASE WHEN event_kind = 'cancellation' THEN quantity * unit_price ELSE 0 END)),
       count(DISTINCT CASE WHEN event_kind = 'sale' THEN invoice_no END)
FROM historical.transaction_lines
WHERE source_sha256 = (SELECT source_sha256 FROM historical.active_snapshot)
  AND invoice_date >= %(start)s::date AND invoice_date < %(end)s::date
  AND (%(country)s::text IS NULL OR country = %(country)s)
"""


def verify(connection, client, start, end, country=None):
    params = {"start": start, "end": end, "country": country}
    gross, cancellations, invoices = connection.execute(REFERENCE_SQL, params).fetchone()
    response = client.get("/api/v1/sales/kpis", params={k: v for k, v in params.items() if v is not None})
    response.raise_for_status()
    data = response.json()["data"]
    amounts = (Decimal(data["gross_gbp"]), Decimal(data["cancellation_gbp"]), data["sale_invoices"])
    if amounts != (gross, cancellations, invoices) or Decimal(data["net_gbp"]) != gross - cancellations:
        raise ValueError("API totals differ from independent SQL")
    cent = Decimal(".01")
    if Decimal(data["aov_gbp"]).quantize(cent) != (gross / invoices).quantize(cent):
        raise ValueError("API AOV differs from independent SQL")
    print(f"{start} to {end} ({country or 'all markets'}): 5 KPIs matched")


def verify_rfm(connection, client):
    params = {"start": "2010-12-01", "end": "2011-12-01"}
    response = client.get("/api/v1/customers/segments", params=params)
    response.raise_for_status()
    data = response.json()["data"]
    expected = connection.execute("""
        SELECT count(DISTINCT customer_id), count(*), sum(quantity * unit_price)
        FROM historical.transaction_lines
        WHERE source_sha256 = (SELECT source_sha256 FROM historical.active_snapshot)
          AND invoice_date >= %(start)s::date AND invoice_date < %(end)s::date
          AND quantity > 0 AND unit_price > 0 AND upper(left(invoice_no, 1)) <> 'C'
          AND nullif(customer_id, '') IS NOT NULL
    """, params).fetchone()
    customers = sum(segment["customers"] for segment in data["segments"])
    monetary = sum(Decimal(segment["gross_gbp"]) for segment in data["segments"])
    if (customers, data["summary"]["known_sale_lines"], monetary) != expected:
        raise ValueError("RFM population or monetary total differs from independent SQL")
    print(f"RFM: {customers} known customers, {data['summary']['known_sale_lines']} known sale lines and GBP matched")


def verify_decision(connection, decision_response):
    report = decision_response.json()
    candidate = next(insight for insight in report["data"] if insight["id"] == "cancellation_review")
    stock_code, expected = connection.execute("""
        SELECT stock_code, sum(-quantity * unit_price) AS amount
        FROM historical.transaction_lines
        WHERE source_sha256 = (SELECT source_sha256 FROM historical.active_snapshot)
          AND invoice_date >= %(start)s::date AND invoice_date < %(end)s::date
          AND upper(left(invoice_no, 1)) = 'C' AND quantity < 0
        GROUP BY stock_code HAVING sum(-quantity * unit_price) > 0
        ORDER BY amount DESC, stock_code COLLATE "C" LIMIT 1
    """, report["period"]).fetchone()
    if (candidate["drilldown"]["stock_code"], Decimal(candidate["evidence"][0]["value"])) != (stock_code, expected):
        raise ValueError("Cancellation insight differs from independent SQL")
    print(f"Decision Center: leading cancellation code {stock_code} and value GBP {expected} matched")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    token = os.getenv("RETAILOPS_VERIFY_TOKEN", "")
    url = httpx.URL(args.url)
    if token and url.scheme != "https" and url.host not in {"localhost", "127.0.0.1", "::1"}:
        parser.error("A verification token requires HTTPS or a loopback URL")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    with connect() as db, httpx.Client(base_url=url, timeout=30, headers=headers) as client:
        verify(db, client, "2009-12-01", "2011-12-10")
        verify(db, client, "2011-11-01", "2011-12-01", "United Kingdom")
        verify_rfm(db, client)
        for endpoint in ("health", "data/quality", "data/snapshot", "sales/kpis", "sales/trends",
                         "sales/comparison", "products/top", "products/cancellations", "customers/summary",
                         "customers/segments", "markets/summary", "decisions"):
            started = perf_counter()
            response = client.get("/api/v1/" + endpoint)
            response.raise_for_status()
            print(f"{endpoint}: {response.status_code}, {(perf_counter() - started) * 1000:.0f} ms")
            if endpoint == "decisions":
                verify_decision(db, response)
        client.get("/openapi.json").raise_for_status()


if __name__ == "__main__":
    main()
