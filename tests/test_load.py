import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from openpyxl import Workbook
from psycopg import sql

from retailops.ingest import transform
from retailops.load import check, connect, load
from retailops.profile import profile

pytestmark = pytest.mark.skipif(
    os.getenv("RETAILOPS_TEST_POSTGRES") != "1",
    reason="Set RETAILOPS_TEST_POSTGRES=1 to run integration tests against local PostgreSQL",
)


@pytest.fixture
def database():
    name = "retailops_test_" + uuid4().hex
    with connect() as admin:
        admin.autocommit = True
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            def open_connection():
                return psycopg.connect(admin.info.dsn, dbname=name)

            with open_connection() as connection:
                root = Path(__file__).resolve().parents[1]
                for migration in sorted((root / "sql").glob("[0-9]*.sql")):
                    connection.execute(migration.read_text(encoding="utf-8"))
            yield open_connection
        finally:
            if os.getenv("RETAILOPS_TEST_KEEP_DATABASES") != "1":
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def processed_workbook(tmp_path, name, price):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"])
    when = datetime(2010, 1, 1)
    sale = ["1000", "00001", "Gift", 2, when, price, None, "United Kingdom"]
    sheet.append(sale)
    sheet.append(sale)
    sheet.append(["C1001", "00001", "Gift", -1, when, price, "12345", "United Kingdom"])
    sheet.append(["1002", "00001", None, 1, when, 0, "12345", "United Kingdom"])
    sheet.append(["1003", "00001", "Gift", 1, when, price, "12345", "China"])
    source = tmp_path / f"{name}.xlsx"
    workbook.save(source)
    processed = tmp_path / name
    transform(source, processed)
    return source, processed


def test_concurrent_rerun_reconciles_without_losing_repeated_lines(database, tmp_path):
    workbook, processed = processed_workbook(tmp_path, "first", 3.1)

    def run():
        with database() as connection:
            return load(connection, processed)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(), range(2)))
    assert sorted((result["inserted_accepted"], result["inserted_rejected"]) for result in results) == [
        (0, 0), (4, 1),
    ]

    csv_result = profile(processed, workbook)
    with database() as connection:
        db_result = check(connection, processed)
    assert all(value == csv_result[key] for key, value in db_result.items()
               if key not in {"invoice_date_min", "invoice_date_max"})
    assert db_result["signed_value_gbp_by_kind"] == {
        "sale": Decimal("12.4"), "cancellation": Decimal("-3.1"), "adjustment": Decimal(0),
    }
    assert db_result["missing_customer_accepted"] == 2
    assert db_result["missing_description_accepted"] == 1


def test_switch_snapshot_and_reject_conflicting_content(database, tmp_path):
    _, first = processed_workbook(tmp_path, "first", 3.1)
    _, second = processed_workbook(tmp_path, "second", 4.2)
    with database() as connection:
        first_source = load(connection, first)["source_sha256"]
        second_source = load(connection, second)["source_sha256"]
        assert second_source != first_source
        assert check(connection, second)["accepted"] == 4
        with pytest.raises(ValueError, match="Active snapshot"):
            check(connection, first)

        csv_path = first / "transactions.csv"
        csv_path.write_bytes(csv_path.read_bytes().replace(b"Gift", b"Other"))
        with pytest.raises(ValueError, match="Stored snapshot differs"):
            load(connection, first)

        assert check(connection, second)["source_sha256"] == second_source
        assert connection.execute("SELECT count(*) FROM historical.transaction_lines").fetchone() == (8,)


def test_rollback_on_invalid_new_snapshot(database, tmp_path):
    _, first = processed_workbook(tmp_path, "first", 3.1)
    _, second = processed_workbook(tmp_path, "second", 4.2)
    with database() as connection:
        load(connection, first)
        csv_path = second / "rejected.csv"
        original = csv_path.read_bytes()
        header = original.splitlines(keepends=True)[0]
        csv_path.write_bytes(header)
        with pytest.raises(ValueError, match="Manifest reconciliation failed"):
            load(connection, second)
        csv_path.write_bytes(original.replace(b"source_row", b"wrong_column"))
        with pytest.raises(psycopg.errors.BadCopyFileFormat):
            load(connection, second)

        csv_path.write_bytes(original)
        manifest_path = second / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["processed_at"] = "not-a-timestamp"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with pytest.raises(psycopg.errors.InvalidDatetimeFormat):
            load(connection, second)

        assert check(connection, first)["accepted"] == 4
        assert connection.execute("SELECT count(*) FROM historical.snapshots").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM historical.transaction_lines").fetchone() == (4,)
        assert connection.execute("SELECT count(*) FROM historical.rejected_rows").fetchone() == (1,)
