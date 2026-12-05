import json
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field

from retailops.catalog import read
from retailops.commerce.auth import Input

SKU = Annotated[str, Field(pattern=r"^(?:[0-9]{5}[A-Z]{0,2}|OFF-[0-9]{8,14})$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Status = Literal["pending", "confirmed", "processing", "completed", "cancelled"]
TRANSITIONS = {
    "pending": ("confirmed", "cancelled"),
    "confirmed": ("processing", "cancelled"),
    "processing": ("completed",),
    "completed": (),
    "cancelled": (),
}


class CartLine(Input):
    sku: SKU
    quantity: Annotated[int, Field(strict=True, ge=1, le=99)]


class Checkout(Input):
    key: UUID
    items: list[CartLine] = Field(min_length=1, max_length=30)


class Transition(Input):
    expected_status: Status
    status: Status


PRODUCT_COLUMNS = "sku, description, price_gbp::text AS price_gbp, source_sha256, source_sheet, source_row, observed_on"


def catalog(db, query="", maximum=None, limit=24, offset=0, *, max_vnd=None, category="", brand=""):
    run = read.active_run(db)
    if run:
        if maximum is not None:
            raise HTTPException(422, "Bộ lọc hiện dùng VND")
        return read.products(db, run, query, max_vnd, limit, offset, category, brand)
    if max_vnd is not None:
        raise HTTPException(422, "Bộ lọc hiện dùng GBP")
    return db.execute(f"""
        SELECT {PRODUCT_COLUMNS} FROM sandbox.products
        WHERE (%(query)s = '' OR sku = upper(%(query)s)
               OR search @@ plainto_tsquery('english', %(query)s))
          AND (%(maximum)s::numeric IS NULL OR price_gbp <= %(maximum)s)
        ORDER BY sku LIMIT %(limit)s OFFSET %(offset)s
    """, {"query": query.strip(), "maximum": maximum, "limit": limit, "offset": offset}).fetchall()


def find_product(db, sku):
    if sku.startswith("OFF-"):
        rows = read.products(db, read.active_run(db), limit=1, skus=[sku])
        return rows[0] if rows else None
    return db.execute(f"SELECT {PRODUCT_COLUMNS} FROM sandbox.products WHERE sku = %s", (sku,)).fetchone()


ORDER_MONEY = """total_gbp::text AS total_gbp, total_vnd::text AS total_vnd,
    CASE WHEN total_vnd IS NULL THEN 'GBP' ELSE 'VND' END AS currency"""


def order_detail(db, order_id, customer_id=None, staff=False):
    order = db.execute(f"""
        SELECT id, status, {ORDER_MONEY}, created_at
        FROM sandbox.orders WHERE id = %s AND (%s OR customer_id = %s)
    """, (order_id, staff, customer_id)).fetchone()
    if not order:
        raise HTTPException(404, "Không tìm thấy đơn hàng")
    order["items"] = db.execute("""
        SELECT sku, description, price_gbp::text AS price_gbp, quantity, (price_gbp * quantity)::text AS subtotal_gbp,
               price_vnd::text AS price_vnd, (price_vnd * quantity)::text AS subtotal_vnd
        FROM sandbox.order_items WHERE order_id = %s ORDER BY sku
    """, (order_id,)).fetchall()
    event_fields = "id, event_type, previous_status, status, created_at"
    if staff:
        event_fields += ", actor, processed_at, attempts, last_error"
    order["events"] = db.execute(f"""
        SELECT {event_fields} FROM sandbox.order_events AS e
        LEFT JOIN sandbox.order_outbox AS o ON o.event_id = e.id
        WHERE order_id = %s ORDER BY created_at, id
    """, (order_id,)).fetchall()
    order["allowed_transitions"] = TRANSITIONS[order["status"]] if staff else []
    return order


def append_event(db, order_id, actor, status, previous=None):
    db.execute("""
        WITH recorded AS (
            INSERT INTO sandbox.order_events(order_id, event_type, previous_status, status, actor)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
        )
        INSERT INTO sandbox.order_outbox(event_id) SELECT id FROM recorded
    """, (order_id, "order.status_changed" if previous else "order.created", previous, status, actor))


def checkout(db, customer_id, payload):
    quantities = {item.sku: item.quantity for item in payload.items}
    if len(quantities) != len(payload.items):
        raise HTTPException(422, "Mỗi mã hàng chỉ xuất hiện một lần")
    fingerprint = sha256(json.dumps(quantities, sort_keys=True).encode()).hexdigest()
    with db.transaction():
        # Serialize submissions for one customer before inspecting the persisted idempotency key.
        db.execute("SELECT id FROM sandbox.customers WHERE id = %s FOR UPDATE", (customer_id,))
        saved = db.execute("""
            SELECT id, cart_hash FROM sandbox.orders WHERE customer_id = %s AND checkout_key = %s
        """, (customer_id, payload.key)).fetchone()
        if saved:
            if saved["cart_hash"] != fingerprint:
                raise HTTPException(409, "Mã đặt hàng đã dùng cho giỏ khác")
            return order_detail(db, saved["id"], customer_id)
        run = read.active_run(db)
        is_vnd = run is not None
        if is_vnd:
            products = read.products(db, run, limit=len(quantities), skus=list(quantities))
            if any(not product["orderable"] for product in products):
                raise HTTPException(422, "Sản phẩm chưa có giá VND đủ mới để đặt demo")
            for product in products:
                product["unit_price"] = Decimal(product["price_amount"])
        else:
            products = db.execute("""
                SELECT sku, description, price_gbp AS unit_price FROM sandbox.products WHERE sku = ANY(%s)
            """, (list(quantities),)).fetchall()
        if len(products) != len(quantities):
            raise HTTPException(422, "Có sản phẩm không còn trong danh mục đang mở")
        total = sum(product["unit_price"] * quantities[product["sku"]] for product in products)
        order_id = db.execute("""
            INSERT INTO sandbox.orders(customer_id, checkout_key, cart_hash, total_gbp, total_vnd)
            VALUES (%s, %s, %s, %s, %s) RETURNING id
        """, (customer_id, payload.key, fingerprint, None if is_vnd else total, total if is_vnd else None)).fetchone()["id"]
        with db.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO sandbox.order_items(order_id, sku, description, price_gbp, price_vnd, quantity)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, [(order_id, row["sku"], row["description"], None if is_vnd else row["unit_price"],
                   row["unit_price"] if is_vnd else None, quantities[row["sku"]])
                  for row in products])
        append_event(db, order_id, "customer", "pending")
        return order_detail(db, order_id, customer_id)


def transition(db, order_id, actor, payload):
    with db.transaction():
        current = db.execute("SELECT status FROM sandbox.orders WHERE id = %s FOR UPDATE", (order_id,)).fetchone()
        if not current:
            raise HTTPException(404, "Không tìm thấy đơn hàng")
        previous = current["status"]
        if previous != payload.expected_status or payload.status not in TRANSITIONS[previous]:
            raise HTTPException(409, "Trạng thái đã thay đổi hoặc không cho phép chuyển")
        db.execute("UPDATE sandbox.orders SET status = %s WHERE id = %s", (payload.status, order_id))
        append_event(db, order_id, actor, payload.status, previous)
        return order_detail(db, order_id, staff=True)
