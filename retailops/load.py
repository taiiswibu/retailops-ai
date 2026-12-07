"""Load and reconcile one processed historical snapshot in PostgreSQL."""

import argparse
import json
import os
from collections import Counter
from pathlib import Path
from time import perf_counter

import psycopg
from psycopg import sql

from retailops.ingest import EXCLUDED
from retailops.profile import read_manifest, reconcile

TABLES = (
    ("transaction_lines", "transactions.csv"),
    ("rejected_rows", "rejected.csv"),
)


def connect():
    if os.getenv("RETAILOPS_DEMO") == "1" and os.getenv("PGDATABASE") != "retailops_demo":
        raise RuntimeError("DEMO requires its dedicated retailops_demo database")
    return psycopg.connect(
        host=os.getenv("PGHOST", "127.0.0.1"),
        port=os.getenv("PGPORT", "55432"),
        dbname=os.getenv("PGDATABASE", "retailops"),
        user=os.getenv("PGUSER", "retailops"),
        connect_timeout=5,
    )


def stage_csv(connection, table_name, path, source):
    stage = sql.Identifier("stage_" + table_name)
    stored = sql.Identifier("historical", table_name)
    connection.execute(sql.SQL("""
        CREATE TEMP TABLE {} (LIKE {} INCLUDING CONSTRAINTS,
            PRIMARY KEY (source_sha256, source_sheet, source_row),
            CHECK (source_sha256 = {}))
        ON COMMIT DROP
    """).format(stage, stored, sql.Literal(source)))
    with path.open("rb") as file, connection.cursor() as cursor:
        with cursor.copy(sql.SQL("""
            COPY {} FROM STDIN (FORMAT CSV, HEADER MATCH, ENCODING 'UTF8')
        """).format(stage)) as copy:
            while block := file.read(1024 * 1024):
                copy.write(block)
    connection.execute(sql.SQL("ANALYZE {}").format(stage))


def summarize(connection, manifest, lines, rejected):
    source = manifest["source_sha256"]
    sheets = Counter({sheet: 0 for sheet in manifest["rows_by_sheet"]})
    kinds, values, reasons = Counter(), Counter(), Counter()
    missing_customer = missing_description = 0
    for sheet, kind, count, no_customer, no_description, amount in connection.execute(
        sql.SQL("""
            SELECT source_sheet, event_kind, count(*),
                   count(*) FILTER (WHERE nullif(customer_id, '') IS NULL),
                   count(*) FILTER (WHERE nullif(description, '') IS NULL),
                   sum(line_value_gbp)
            FROM {} WHERE source_sha256 = %s GROUP BY source_sheet, event_kind
        """).format(lines), (source,)
    ):
        sheets[sheet] += count
        kinds[kind] += count
        values[kind] += amount
        missing_customer += no_customer
        missing_description += no_description
    for sheet, reason, count in connection.execute(
        sql.SQL("""
            SELECT source_sheet, reason, count(*)
            FROM {} WHERE source_sha256 = %s GROUP BY source_sheet, reason
        """).format(rejected), (source,)
    ):
        sheets[sheet] += count
        reasons[reason] += count
    return {
        "raw": sheets.total(),
        "accepted": kinds.total(),
        "rejected": dict(reasons),
        "missing_customer_accepted": missing_customer,
        "missing_description_accepted": missing_description,
        "rows_by_sheet": dict(sheets),
        "event_counts": dict(kinds),
        "signed_value_gbp_by_kind": dict(values),
    }


def verify_stage(connection):
    invalid = connection.execute("""
        SELECT EXISTS (
            SELECT 1 FROM stage_transaction_lines
            WHERE source_row < 2 OR source_sheet = '' OR invoice_no = ''
               OR stock_code = '' OR country = '' OR lower(country) = ANY(%s)
               OR (upper(left(invoice_no, 1)) = 'C' AND quantity > 0)
               OR event_kind <> CASE
                   WHEN upper(left(invoice_no, 1)) = 'C' THEN 'cancellation'
                   WHEN quantity < 0 OR unit_price = 0 THEN 'adjustment'
                   ELSE 'sale'
               END
        )
    """, (sorted(EXCLUDED),)).fetchone()[0]
    if invalid:
        raise ValueError("Invalid transaction semantics in staged transactions.csv")
    overlap = connection.execute("""
        SELECT EXISTS (
            SELECT 1 FROM stage_transaction_lines
            JOIN stage_rejected_rows USING (source_sha256, source_sheet, source_row)
        )
    """).fetchone()[0]
    if overlap:
        raise ValueError("A source row appears in both accepted and rejected CSVs")


def merge(connection, table_name, source, registered, expected_count):
    stage = sql.Identifier("stage_" + table_name)
    stored = sql.Identifier("historical", table_name)
    inserted = 0
    if not registered:
        inserted = connection.execute(sql.SQL("""
            INSERT INTO {} SELECT * FROM {} ON CONFLICT DO NOTHING
        """).format(stored, stage)).rowcount
    if registered or inserted != expected_count:
        mismatch = connection.execute(sql.SQL("""
            SELECT EXISTS (
                SELECT 1 FROM {} AS incoming
                LEFT JOIN (
                    SELECT * FROM {} WHERE source_sha256 = %s
                ) AS stored USING (source_sha256, source_sheet, source_row)
                WHERE ROW(incoming.*) IS DISTINCT FROM ROW(stored.*)
            )
        """).format(stage, stored), (source,)).fetchone()[0]
        if mismatch:
            raise ValueError(f"Stored snapshot differs from incoming {table_name}")
    return inserted


def load(connection, processed):
    manifest = read_manifest(processed)
    source = manifest["source_sha256"]
    with connection.transaction():
        for table_name, file_name in TABLES:
            stage_csv(connection, table_name, processed / file_name, source)
        verify_stage(connection)
        observed = summarize(connection, manifest, sql.Identifier("stage_transaction_lines"),
                             sql.Identifier("stage_rejected_rows"))
        reconcile(manifest, observed)

        # Serialize promotions while allowing readers and independent staging.
        connection.execute("LOCK TABLE historical.active_snapshot IN SHARE ROW EXCLUSIVE MODE")
        registered = connection.execute(
            "SELECT 1 FROM historical.snapshots WHERE source_sha256 = %s", (source,)
        ).fetchone() is not None
        inserted_lines = merge(connection, "transaction_lines", source, registered, observed["accepted"])
        inserted_rejected = merge(connection, "rejected_rows", source, registered,
                                  sum(observed["rejected"].values()))
        stored = summarize(connection, manifest, sql.Identifier("historical", "transaction_lines"),
                           sql.Identifier("historical", "rejected_rows"))
        reconcile(manifest, stored)
        connection.execute("""
            INSERT INTO historical.snapshots (source_sha256, processed_at)
            VALUES (%s, %s) ON CONFLICT DO NOTHING
        """, (source, manifest["processed_at"]))
        connection.execute("""
            INSERT INTO historical.active_snapshot AS active (source_sha256) VALUES (%s)
            ON CONFLICT (singleton) DO UPDATE SET source_sha256 = excluded.source_sha256
            WHERE active.source_sha256 IS DISTINCT FROM excluded.source_sha256
        """, (source,))
    return {
        "source_sha256": source,
        "inserted_accepted": inserted_lines,
        "inserted_rejected": inserted_rejected,
        **stored,
    }


def check(connection, processed):
    manifest = read_manifest(processed)
    source = manifest["source_sha256"]
    with connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        active = connection.execute("SELECT source_sha256 FROM historical.active_snapshot").fetchone()
        if active != (source,):
            raise ValueError("Active snapshot does not match the manifest")
        observed = summarize(connection, manifest, sql.Identifier("historical", "active_transaction_lines"),
                             sql.Identifier("historical", "active_rejected_rows"))
        reconcile(manifest, observed)
        columns = connection.execute("""
            SELECT min(invoice_date) AS invoice_date_min, max(invoice_date) AS invoice_date_max,
                   count(DISTINCT invoice_no) FILTER (WHERE event_kind = 'sale') AS distinct_sale_invoices,
                   count(DISTINCT invoice_no) FILTER (WHERE event_kind = 'cancellation')
                       AS distinct_cancellation_invoices,
                   count(*) FILTER (WHERE event_kind = 'sale' AND nullif(customer_id, '') IS NOT NULL)
                       AS known_customer_sale_lines,
                   sum(line_value_gbp) FILTER (WHERE event_kind = 'sale')
                       / nullif(count(DISTINCT invoice_no) FILTER (WHERE event_kind = 'sale'), 0) AS aov_gbp
            FROM historical.active_transaction_lines
        """)
        kpis = dict(zip((column.name for column in columns.description), columns.fetchone(), strict=True))
    return {"source_sha256": source, **observed, **kpis}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--check", action="store_true", help="Reconcile the active snapshot without writing")
    args = parser.parse_args()
    started = perf_counter()
    try:
        with connect() as connection:
            result = (check if args.check else load)(connection, args.processed)
    except psycopg.Error as error:
        # COPY errors can contain the input row, including a customer identifier.
        parser.exit(1, f"PostgreSQL failed ({type(error).__name__}, SQLSTATE {error.sqlstate or 'unavailable'}).\n")
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"Load failed ({error}).\n")
    print(json.dumps({**result, "elapsed_seconds": round(perf_counter() - started, 2)}, indent=2, default=str))


if __name__ == "__main__":
    main()
