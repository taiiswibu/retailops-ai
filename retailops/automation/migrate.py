from pathlib import Path

from retailops.load import connect


def main():
    migration = Path(__file__).resolve().parents[2] / "sql" / "003_automation.sql"
    with connect() as connection:
        connection.execute(migration.read_text(encoding="utf-8"))
    print("Automation schema applied.")


if __name__ == "__main__":
    main()
