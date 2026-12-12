"""Prepare one review workbook from the current LIVE catalog; never write business data."""

from __future__ import annotations

import hashlib
import os
from datetime import date, timedelta
from pathlib import Path

import httpx
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from psycopg.rows import dict_row

from retailops.load import connect


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/live-catalog-audit/live-receiving-118.xlsx"
API = "http://127.0.0.1:8000/api/v1/store/products"
HEADERS = (
    "SKU", "Barcode", "Tên sản phẩm", "Quy cách", "Đơn vị bán/tồn", "Giá bán VND",
    "Nhà cung cấp", "Giá nhập VND", "Số lượng nhập", "Mã lô", "Hạn sử dụng",
    "Chứng từ", "Mã sản phẩm", "Phiên bản", "Cần hạn sử dụng", "Chính sách đã duyệt",
    "Trạng thái giá", "Ghi chú kiểm tra", "Tên nhà cung cấp", "Bằng chứng liên kết SKU",
)


def database_password() -> None:
    settings = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        key, separator, value = line.partition("=")
        if separator and key in {"POSTGRES_PASSWORD", "PGPORT"}:
            settings[key] = value.strip().strip('"').strip("'")
    os.environ["PGHOST"] = "127.0.0.1"
    os.environ["PGPORT"] = settings.get("PGPORT", "55432")
    os.environ["PGUSER"] = "retailops"
    os.environ["PGPASSWORD"] = settings["POSTGRES_PASSWORD"]
    os.environ["PGDATABASE"] = "retailops"
    os.environ["RETAILOPS_DEMO"] = "0"


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def live_products():
    with httpx.Client(timeout=10, trust_env=False) as client:
        health = client.get("http://127.0.0.1:8000/api/v1/health")
        health.raise_for_status()
        assert health.json()["database"] == "reachable"
        items = []
        for offset in (0, 100):
            response = client.get(API, params={"limit": 100, "offset": offset})
            response.raise_for_status()
            items.extend(response.json()["items"])
    assert len(items) == 118 and len({item["id"] for item in items}) == 118
    database_password()
    with connect() as db:
        db.row_factory = dict_row
        db.read_only = True
        identity = db.execute("SELECT current_database() AS db").fetchone()
        assert identity["db"] == "retailops"
        counts = db.execute("""SELECT
            (SELECT count(*) FROM retail.suppliers) AS suppliers,
            (SELECT count(*) FROM retail.supplier_products) AS supplier_links,
            (SELECT count(*) FROM retail.purchase_orders) AS purchase_orders,
            (SELECT count(*) FROM retail.goods_receipts) AS goods_receipts,
            (SELECT count(*) FROM retail.products WHERE expiry_policy_confirmed) AS confirmed_policies
        """).fetchone()
        db_ids = {str(row["id"]) for row in db.execute("""SELECT id FROM retail.products
            WHERE active AND published_version IS NOT NULL""")}
        assert db_ids == {item["id"] for item in items}, "API and LIVE DB catalog differ"
    return sorted(items, key=lambda item: item["sku"]), counts


def add_sheet(workbook, title, products, simulated=False):
    sheet = workbook.create_sheet(title)
    sheet.append(HEADERS)
    for index, item in enumerate(products, 1):
        note = "MÔ PHỎNG; KHÔNG PHẢI HÀNG THẬT" if simulated else "Cần chứng từ nhập hàng thật"
        if item["sale_vnd"] is None:
            note += "; thiếu giá bán, chưa thể mở bán"
        if not item["expiry_policy_confirmed"]:
            note += "; chính sách hạn dùng chưa được xác nhận"
        row = (
            item["sku"], item["barcode"] or "", item["name_vi"] or item["name"],
            item["package"] or "", item["stock_unit"], item["sale_vnd"],
            "SIM-PORTFOLIO" if simulated else "", 1000 if simulated else None,
            3 if simulated else None, f"SIM-{index:03d}" if simulated else "",
            (date.today() + timedelta(days=30)).isoformat() if simulated else "",
            "SIMULATED PORTFOLIO ONLY - NOT REAL RECEIPT" if simulated else "",
            item["id"], item["published_version"], item["expiry_required"],
            item["expiry_policy_confirmed"], "APPROVED" if item["sale_vnd"] else "MISSING", note,
            "NHÀ CUNG CẤP MÔ PHỎNG" if simulated else "",
            "SIMULATED PORTFOLIO ONLY" if simulated else "",
        )
        sheet.append([safe_cell(value) for value in row])
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:T{sheet.max_row}"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="9C3A19" if simulated else "164E63")
    for row in sheet.iter_rows(min_row=2):
        row[1].number_format = "@"  # Keep barcode leading zeros in Excel.
        row[12].number_format = "@"
    for column, width in {"A": 24, "B": 19, "C": 54, "D": 20, "E": 18, "F": 18,
                          "G": 24, "H": 18, "I": 18, "J": 20, "K": 20,
                          "L": 48, "R": 60}.items():
        sheet.column_dimensions[column].width = width
    return sheet


def main():
    products, counts = live_products()
    workbook = Workbook()
    guide = workbook.active
    guide.title = "Hướng dẫn"
    for row in (
        ("LIVE · bảng kiểm 118 SKU", "Dữ liệu catalog đọc từ API8000 và PostgreSQL retailops."),
        ("Hàng thật", "Điền nhà cung cấp, giá nhập, số lượng, mã lô, hạn dùng, chứng từ đúng đơn vị bán/tồn."),
        ("Mô phỏng", "Giá nhập 1.000 VND, số lượng 3, lô SIM và hạn +30 ngày là GIẢ ĐỊNH, không phải chứng từ."),
        ("Chặn ghi LIVE", "Chưa tạo supplier, policy, PO, receipt, lot, ledger, balance hoặc đơn hàng."),
        ("Giới hạn nghiệp vụ", "PO/CSV hiện tối đa 100 dòng; 118 SKU cần ít nhất hai PO sau khi duyệt."),
        ("Mở bán", "Chỉ khi có giá duyệt, chính sách SKU, receipt hợp lệ và tồn khả dụng; 20 SKU vẫn thiếu giá."),
    ):
        guide.append(row)
    guide.column_dimensions["A"].width = 25
    guide.column_dimensions["B"].width = 110
    add_sheet(workbook, "Chứng từ thật - điền", products)
    add_sheet(workbook, "MÔ PHỎNG - CHƯA DUYỆT", products, simulated=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUTPUT)
    loaded = load_workbook(OUTPUT, read_only=True, data_only=True)
    assert all(loaded[name].max_row == 119 for name in ("Chứng từ thật - điền", "MÔ PHỎNG - CHƯA DUYỆT"))
    loaded.close()
    print({"path": str(OUTPUT), "sha256": hashlib.sha256(OUTPUT.read_bytes()).hexdigest(),
           "sku": len(products), "priced": sum(item["sale_vnd"] is not None for item in products),
           "supplier_count": counts["suppliers"], "supplier_links": counts["supplier_links"],
           "confirmed_policies": counts["confirmed_policies"], "purchase_orders": counts["purchase_orders"],
           "goods_receipts": counts["goods_receipts"]})


if __name__ == "__main__":
    main()
