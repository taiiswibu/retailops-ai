"""Validate one reviewed workbook and reuse the existing supplier/PO/CSV receipt API.

No writes without an exact workbook SHA, a real-data sheet and an admin login.
The simulated sheet is intentionally rejected for LIVE.
"""

from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from io import StringIO
from pathlib import Path

import httpx
from openpyxl import load_workbook

from retailops.store.receipt_import import COLUMNS


BASE = "http://127.0.0.1:8000/api/v1/store/"
SHEET = "Chứng từ thật - điền"
REQUIRED = ("Nhà cung cấp", "Tên nhà cung cấp", "Bằng chứng liên kết SKU", "Giá nhập VND",
            "Số lượng nhập", "Mã lô", "Hạn sử dụng", "Chứng từ")


def read_rows(path):
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        assert SHEET in workbook.sheetnames
        sheet = workbook[SHEET]
        rows = sheet.iter_rows(values_only=True)
        headers = next(rows)
        assert len(set(headers)) == len(headers)
        result = [dict(zip(headers, row)) for row in rows]
        assert len(result) == 118 and len({row["Mã sản phẩm"] for row in result}) == 118
        return result
    finally:
        workbook.close()


def request(client, method, route, **kwargs):
    response = client.request(method, BASE + route, **kwargs)
    if response.status_code >= 400:
        raise RuntimeError(f"{method} {route}: HTTP {response.status_code} {response.text[:240]}")
    return response.json()


def expiry_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def preflight(rows):
    missing = Counter()
    for row in rows:
        for field in REQUIRED:
            if row[field] is None or str(row[field]).strip() == "":
                missing[field] += 1
        if row["Nhà cung cấp"] and not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,39}", str(row["Nhà cung cấp"])):
            missing["Mã nhà cung cấp sai định dạng"] += 1
        if row["Số lượng nhập"] is not None and (type(row["Số lượng nhập"]) is not int or not 1 <= row["Số lượng nhập"] <= 1_000_000):
            missing["Số lượng không hợp lệ"] += 1
        if row["Giá nhập VND"] is not None and (type(row["Giá nhập VND"]) is not int or not 1 <= row["Giá nhập VND"] <= 9_999_999_999):
            missing["Giá nhập không hợp lệ"] += 1
        if row["Hạn sử dụng"]:
            try:
                expiry = expiry_date(row["Hạn sử dụng"])
                if expiry <= date.today():
                    missing["Hạn sử dụng không ở tương lai"] += 1
            except ValueError:
                missing["Hạn sử dụng không theo YYYY-MM-DD"] += 1
        if row["Mã lô"] and len(str(row["Mã lô"])) > 120:
            missing["Mã lô quá dài"] += 1
        if row["Chứng từ"] and len(str(row["Chứng từ"])) > 240:
            missing["Chứng từ quá dài"] += 1
        if any(re.match(r"^(SIM(?:ULATED)?|TEST|DEMO|MOCK|FIXTURE|EXAMPLE)(?:\b|[-_])", str(row[field]).strip(), re.I)
               for field in ("Nhà cung cấp", "Tên nhà cung cấp", "Bằng chứng liên kết SKU", "Mã lô", "Chứng từ")):
            missing["Dữ liệu giả trên sheet hàng thật"] += 1
    return missing


def current_catalog(client):
    status = request(client, "GET", "status")
    if status["environment"] != "LIVE" or status["test_environment"] or status["demo"]:
        raise RuntimeError("Chỉ cho phép runtime LIVE8000")
    products = {}
    for offset in (0, 100):
        result = request(client, "GET", f"products?limit=100&offset={offset}")
        products.update({item["id"]: item for item in result["items"]})
    if len(products) != 118:
        raise RuntimeError("Catalog LIVE đã thay đổi; tạo lại workbook")
    return products


def validate_identity(rows, products):
    for row in rows:
        current = products.get(row["Mã sản phẩm"])
        if not current or any((row[field] or "") != (current[key] or "") for field, key in (
            ("SKU", "sku"), ("Barcode", "barcode"), ("Quy cách", "package"),
            ("Đơn vị bán/tồn", "stock_unit"), ("Giá bán VND", "sale_vnd"))):
            raise RuntimeError(f"Catalog SKU {row['SKU']} đã đổi; tạo lại workbook")
        if row["Phiên bản"] != current["published_version"]:
            raise RuntimeError(f"Revision SKU {row['SKU']} đã đổi")


def receipt_csv(group):
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=COLUMNS)
    writer.writeheader()
    for row in group:
        writer.writerow({"sku": row["SKU"], "barcode": row["Barcode"] or "",
                         "stock_unit": row["Đơn vị bán/tồn"], "received": row["Số lượng nhập"],
                         "accepted": row["Số lượng nhập"], "rejected": 0,
                         "supplier_lot": row["Mã lô"], "manufactured_on": "",
                         "expires_on": expiry_date(row["Hạn sử dụng"]).isoformat(),
                         "unit_cost_vnd": row["Giá nhập VND"]})
    return stream.getvalue()


def apply(client, rows, sha):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["Nhà cung cấp"], row["Chứng từ"])].append(row)
    suppliers = {}
    for code in sorted({row["Nhà cung cấp"] for row in rows}):
        names = {row["Tên nhà cung cấp"] for row in rows if row["Nhà cung cấp"] == code}
        if len(names) != 1:
            raise RuntimeError(f"Tên nhà cung cấp không nhất quán: {code}")
        matches = request(client, "GET", f"staff/inventory/suppliers?q={code}&limit=100")["items"]
        existing = next((item for item in matches if item["code"] == code), None)
        if existing and existing["name"] != next(iter(names)):
            raise RuntimeError(f"Nhà cung cấp {code} trùng mã nhưng khác tên")
        suppliers[code] = existing or request(client, "POST", "staff/inventory/suppliers", json={
            "code": code, "name": next(iter(names))})
    for row in rows:
        supplier = suppliers[row["Nhà cung cấp"]]
        request(client, "POST", f"staff/inventory/suppliers/{supplier['id']}/products", json={
            "product_id": row["Mã sản phẩm"], "evidence": row["Bằng chứng liên kết SKU"]})
        request(client, "PUT", f"staff/inventory/products/{row['Mã sản phẩm']}/policy", json={
            "expiry_required": True, "stock_unit": row["Đơn vị bán/tồn"], "minimum_stock": 0,
            "evidence": f"Chính sách hạn dùng bắt buộc; workbook SHA256 {sha}; Admin duyệt lô"})
    completed = []
    for (code, document), source in sorted(grouped.items()):
        for part, start in enumerate(range(0, len(source), 100), 1):
            group = source[start:start + 100]
            document_hash = hashlib.sha256(document.encode("utf-8")).hexdigest()[:6].upper()
            po_code = f"LIVE-{sha[:10].upper()}-{code[:8]}-{document_hash}-{part:02d}"
            matches = request(client, "GET", f"staff/inventory/purchases?q={po_code}&limit=100")["items"]
            po = next((item for item in matches if item["code"] == po_code), None)
            if po is not None:
                po = request(client, "GET", f"staff/inventory/purchases/{po['id']}")
                expected = {row["Mã sản phẩm"]: (row["Số lượng nhập"], row["Giá nhập VND"]) for row in group}
                actual = {item["product_id"]: (item["ordered"], item["unit_cost_vnd"]) for item in po["items"]}
                if po["supplier_id"] != suppliers[code]["id"] or po["document"] != document or actual != expected:
                    raise RuntimeError(f"PO {po_code} đã tồn tại nhưng nội dung không khớp")
            if po is None:
                po = request(client, "POST", "staff/inventory/purchases", json={
                    "code": po_code, "supplier_id": suppliers[code]["id"], "document": document,
                    "notes": f"Bulk workbook SHA256 {sha}", "items": [{
                        "product_id": row["Mã sản phẩm"], "ordered": row["Số lượng nhập"],
                        "unit_cost_vnd": row["Giá nhập VND"]} for row in group]})
            if po["status"] == "draft":
                po = request(client, "POST", f"staff/inventory/purchases/{po['id']}/actions/submit", json={"version": po["version"]})
            if po["status"] == "submitted":
                po = request(client, "POST", f"staff/inventory/purchases/{po['id']}/actions/approve", json={"version": po["version"]})
            if po["status"] not in ("approved", "partially_received", "received"):
                raise RuntimeError(f"PO {po_code} không thể nhận hàng: {po['status']}")
            content = receipt_csv(group)
            route = f"staff/inventory/purchases/{po['id']}/receipt-import/"
            if po["status"] == "received":
                completed.append(po_code)
                continue
            preview = request(client, "POST", route + "preview", json={"content": content, "document": document})
            if not preview["valid"]:
                raise RuntimeError(f"PO {po_code}: preview không hợp lệ {preview['errors'][:3]}")
            request(client, "POST", route + "confirm", json={
                "content": content, "document": document, "expected_digest": preview["digest"]})
            completed.append(po_code)
    return completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--approved-sha256", default="")
    parser.add_argument("--username", default="")
    args = parser.parse_args()
    sha = hashlib.sha256(args.workbook.read_bytes()).hexdigest()
    rows = read_rows(args.workbook)
    missing = preflight(rows)
    print(json.dumps({"sha256": sha, "rows": len(rows), "missing_or_invalid": dict(missing)}, ensure_ascii=True))
    if missing:
        if args.apply:
            raise SystemExit("Dữ liệu chưa đủ; không ghi LIVE")
        return
    with httpx.Client(timeout=30, trust_env=False, headers={"X-RetailOps-Action": "store"}) as client:
        validate_identity(rows, current_catalog(client))
        if not args.apply:
            print("DRY RUN: catalog khớp; không ghi LIVE")
            return
        if args.approved_sha256 != sha or not args.username:
            raise SystemExit("Cần đúng SHA256 đã được chủ dự án duyệt và tên Admin")
        identity = request(client, "POST", "staff/login", json={
            "username": args.username, "password": getpass.getpass("Mật khẩu Admin LIVE: ")})
        if identity["role"] != "admin":
            raise SystemExit("Chỉ Admin LIVE được duyệt lô")
        try:
            print({"po_received": apply(client, rows, sha)})
        finally:
            client.post(BASE + "staff/logout")


if __name__ == "__main__":
    main()
