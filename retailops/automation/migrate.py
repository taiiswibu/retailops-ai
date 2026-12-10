from pathlib import Path

from retailops.load import connect


def main():
    folder = Path(__file__).resolve().parents[2] / "sql"
    with connect() as connection:
        for name in ("003_automation.sql", "004_automation_master.sql"):
            connection.execute((folder / name).read_text(encoding="utf-8"))
    print("Automation schema applied.")


if __name__ == "__main__":
    main()
