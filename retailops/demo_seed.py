"""Copy public metadata read-only; seed simulated business records through staff APIs.

Never accepts a destination database name: only retailops_demo is writable.
Credentials are supplied in memory or entered with getpass, never as CLI arguments.
"""
import argparse
from datetime import date, timedelta
import getpass
import json
import os
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

import httpx
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from retailops.load import connect

EVIDENCE = "DEMO — mô phỏng nghiệp vụ, không phải giá/tồn/chứng từ thật"
SUPPLIER_CODE = "DEMO-SUPPLIER"
PURCHASE_CODE = "DEMO-INITIAL-24"


def guard_database(db):
    if db.info.dbname != "retailops_demo":
        raise RuntimeError("Chỉ được ghi database retailops_demo")


def copy_catalog(destination, source_dsn):
    """Allow-list public product metadata only; no sessions or business tables."""
    guard_database(destination)
    with psycopg.connect(source_dsn, row_factory=dict_row) as source:
        source.execute("SET TRANSACTION READ ONLY")
        if source.info.dbname == destination.info.dbname:
            raise RuntimeError("Source và Demo phải khác database")
        products = source.execute("SELECT * FROM retail.products ORDER BY sku").fetchall()
        if len(products) != 118:
            raise RuntimeError("Catalog nguồn khác 118 SKU: cần review snapshot trước khi seed")
        tables = {name: source.execute(sql.SQL("SELECT * FROM retail.{}").format(sql.Identifier(name))).fetchall()
                  for name in ("categories", "brands", "sources", "revisions")}
        tables["products"] = products
    with destination.transaction():
        destination.execute("SELECT pg_advisory_xact_lock(741)")
        # Parent categories must be inserted before children.
        pending, ordered, seen = tables["categories"][:], [], set()
        while pending:
            ready = [r for r in pending if r["parent_id"] is None or r["parent_id"] in seen]
            if not ready:
                raise RuntimeError("Category hierarchy is cyclic")
            for row in ready:
                ordered.append(row)
                seen.add(row["id"])
                pending.remove(row)
        tables["categories"] = ordered
        for name in ("categories", "brands", "sources", "products", "revisions"):
            for row in tables[name]:
                query = sql.SQL("INSERT INTO retail.{} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
                    sql.Identifier(name), sql.SQL(",").join(map(sql.Identifier, row)),
                    sql.SQL(",").join(sql.Placeholder() for _ in row))
                destination.execute(query, [Jsonb(v) if isinstance(v, (dict, list)) else v for v in row.values()])
        ids = {r["id"] for r in destination.execute("SELECT id FROM retail.products").fetchall()}
        if ids != {r["id"] for r in products}:
            raise RuntimeError("Demo catalog có SKU khác snapshot; dừng, không xóa dữ liệu")
    return len(products)


def choose_products(db):
    return db.execute("""SELECT p.id,p.sku,p.current_version,p.published_version
        FROM retail.products p JOIN retail.revisions r
        ON r.product_id=p.id AND r.version=p.current_version
        WHERE p.active AND r.name_vi IS NOT NULL AND r.image_sha256 IS NOT NULL
        ORDER BY p.sku LIMIT 24""").fetchall()


def request(client, method, path, body=None):
    response = client.request(method, "/api/v1/store/" + path, json=body)
    if response.status_code >= 400:
        # No auth request bodies, cookies or headers in errors.
        raise RuntimeError(f"Demo API {method} {path}: HTTP {response.status_code}")
    return response.json() if response.content else None


def seed_business(client, products):
    inv = "staff/inventory/"
    suppliers = request(client, "GET", inv + "suppliers?q=" + SUPPLIER_CODE)["items"]
    supplier = next((s for s in suppliers if s["code"] == SUPPLIER_CODE), None)
    if supplier is None:
        supplier = request(client, "POST", inv + "suppliers", {
            "code": SUPPLIER_CODE, "name": "DEMO Nhà cung cấp mô phỏng",
            "contact": "demo-supplier@example.invalid", "terms": EVIDENCE})
    detail = request(client, "GET", inv + f"suppliers/{supplier['id']}")
    linked = {p["id"] for p in detail["products"]}
    prices = {}
    for index, product in enumerate(products):
        pid = str(product["id"])
        if pid not in linked:
            request(client, "POST", inv + f"suppliers/{supplier['id']}/products", {
                "product_id": pid, "evidence": EVIDENCE})
        request(client, "PUT", inv + f"products/{pid}/policy", {
            "expiry_required": True, "stock_unit": "gói/hộp DEMO", "minimum_stock": 5,
            "evidence": EVIDENCE})
        prices[pid] = 15000 + index * 1000
        if product["published_version"] != product["current_version"]:
            request(client, "POST", f"staff/products/{pid}/publish", {
                "version": product["current_version"], "evidence": EVIDENCE})
    purchases = request(client, "GET", inv + "purchases?q=" + PURCHASE_CODE)["items"]
    purchase = next((p for p in purchases if p["code"] == PURCHASE_CODE), None)
    if purchase is None:
        purchase = request(client, "POST", inv + "purchases", {
            "code": PURCHASE_CODE, "supplier_id": supplier["id"], "document": EVIDENCE,
            "notes": "DEMO initial stock: 24 SKU × 30 units; all costs simulated",
            "items": [{"product_id": pid, "ordered": 30, "unit_cost_vnd": price - 5000}
                      for pid, price in prices.items()]})
    else:
        purchase = request(client, "GET", inv + f"purchases/{purchase['id']}")
    for state, action in (("draft", "submit"), ("submitted", "approve")):
        if purchase["status"] == state:
            purchase = request(client, "POST", inv + f"purchases/{purchase['id']}/actions/{action}",
                               {"version": purchase["version"]})
    if purchase["status"] == "approved":
        expiry = (date.today() + timedelta(days=730)).isoformat()
        request(client, "POST", inv + f"purchases/{purchase['id']}/receipts", {
            "key": str(uuid5(NAMESPACE_URL, "retailops-demo-initial-receipt-v1")), "document": EVIDENCE,
            "items": [{"purchase_item_id": line["id"], "received": 30, "accepted": 30, "rejected": 0,
                       "supplier_lot": "DEMO-LOT-" + line["sku"], "expires_on": expiry,
                       "unit_cost_vnd": line["unit_cost_vnd"]} for line in purchase["items"]]})
    elif purchase["status"] != "received":
        raise RuntimeError("Đơn DEMO đã được người dùng thay đổi; không tự nhập thêm stock")
    for product in products:
        pid = str(product["id"])
        detail = request(client, "GET", "products/" + pid)
        if detail.get("sale_vnd") is None:
            request(client, "POST", f"staff/products/{pid}/price", {
                "version": product["current_version"], "amount_vnd": prices[pid], "evidence": EVIDENCE})
    return {"catalog": 118, "seed_skus": len(products), "purchase_code": PURCHASE_CODE,
            "note": "DEMO simulated prices/cost/30 units/expiry; rerun never replenishes consumed stock"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8016")
    parser.add_argument("--username", default="demo-admin")
    args = parser.parse_args()
    address = urlsplit(args.api)
    if address.scheme != "http" or address.hostname not in ("127.0.0.1", "localhost") or address.port != 8016:
        parser.error("Seed chỉ kết nối API Demo loopback:8016")
    source_dsn = os.environ.get("RETAILOPS_DEMO_SOURCE_DSN")
    if not source_dsn:
        parser.error("Cần RETAILOPS_DEMO_SOURCE_DSN trong RAM")
    with connect() as db:
        db.row_factory = dict_row
        guard_database(db)
        with httpx.Client(base_url=args.api, timeout=30, headers={"X-RetailOps-Action": "store"}) as client:
            status = request(client, "GET", "status")
            if not (status.get("demo") or status.get("environment") == "demo"):
                parser.error("API không xác nhận môi trường DEMO")
            password = os.getenv("RETAILOPS_DEMO_ADMIN_PASSWORD") or getpass.getpass("Mật khẩu Admin DEMO: ")
            request(client, "POST", "staff/login", {"username": args.username, "password": password})
            copy_catalog(db, source_dsn)
            products = choose_products(db)
            if len(products) != 24:
                parser.error("Cần 24 SKU có tên Việt và ảnh xác minh")
            db.commit()
            print(json.dumps(seed_business(client, products), ensure_ascii=False))
            request(client, "POST", "staff/logout")


if __name__ == "__main__":
    main()
