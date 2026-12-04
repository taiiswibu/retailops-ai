"""Cross-check live Day 2 API results with an independent PostgreSQL query."""

import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    with connect() as db, httpx.Client(base_url=args.url, timeout=30) as client:
        verify(db, client, "2009-12-01", "2011-12-10")
        verify(db, client, "2011-11-01", "2011-12-01", "United Kingdom")
        for endpoint in ("health", "data/quality", "data/snapshot", "sales/kpis", "sales/trends",
                         "sales/comparison", "products/top", "products/cancellations", "customers/summary",
                         "customers/segments", "markets/summary"):
            started = perf_counter()
            response = client.get("/api/v1/" + endpoint)
            response.raise_for_status()
            print(f"{endpoint}: {response.status_code}, {(perf_counter() - started) * 1000:.0f} ms")
        client.get("/openapi.json").raise_for_status()


if __name__ == "__main__":
    main()
