from pathlib import Path

from retailops.load import connect


def migrate(connection):
    path = Path(__file__).resolve().parents[2] / "sql" / "007_retail_catalog.sql"
    connection.execute("SELECT pg_advisory_xact_lock(701)")
    connection.execute(path.read_text(encoding="utf-8"))
    connection.execute(path.with_name("008_admin_portal.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("009_suppliers.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("010_inventory.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("011_stocktaking.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("012_inventory_automation.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("013_staff_authentication.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("014_catalog_quality.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("015_checkout.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("016_payment.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("017_data_automation.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("018_workflow_automation.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("019_vn_reference_source.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("020_shopping_memory.sql").read_text(encoding="utf-8"))
    connection.execute(path.with_name("021_conversation_memory.sql").read_text(encoding="utf-8"))


def main():
    with connect() as connection:
        migrate(connection)


if __name__ == "__main__":
    main()
