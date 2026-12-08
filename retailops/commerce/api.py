import re
from typing import Annotated
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field

from retailops.automation.api import authorized
from retailops.commerce import orders, outbox, support
from retailops.commerce.auth import (
    COOKIE, DB, Credentials, Customer, Input, authenticate, browser_write, digest, optional_customer, rate_limit,
)

router = APIRouter(prefix="/api/v1/commerce", tags=["sandbox"])
Staff = Annotated[str, authorized("admin", "manager")]
Admin = Annotated[str, authorized("admin")]
Service = Annotated[str, authorized("service")]
Write = Depends(browser_write)
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10000)]


@router.post("/auth/register", status_code=201, dependencies=[Write])
def register(request: Request, response: Response, db: DB, body: Credentials):
    return authenticate(request, response, db, body, register=True)


@router.post("/auth/login", dependencies=[Write])
def login(request: Request, response: Response, db: DB, body: Credentials):
    return authenticate(request, response, db, body, register=False)


@router.post("/auth/logout", status_code=204, dependencies=[Write])
def logout(request: Request, db: DB):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute("DELETE FROM sandbox.sessions WHERE token_hash = %s", (digest(token),))
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/api/v1/commerce")
    return response


@router.get("/auth/me")
def profile(account: Customer):
    return {**account, "role": "customer"}


@router.get("/auth/session")
def session(account: Annotated[dict | None, Depends(optional_customer)]):
    return {**account, "role": "customer"} if account else None


@router.get("/products")
def products(db: DB, q: Annotated[str, Query(max_length=100)] = "", max_gbp: orders.Money | None = None,
             limit: Limit = 24, offset: Offset = 0,
             max_vnd: Annotated[Decimal | None, Query(ge=0, max_digits=13, decimal_places=0)] = None,
             category: Annotated[str, Query(max_length=240)] = "",
             brand: Annotated[str, Query(max_length=240)] = ""):
    rows = orders.catalog(db, q, max_gbp, limit + 1, offset, max_vnd=max_vnd, category=category, brand=brand)
    return {"items": rows[:limit], "has_more": len(rows) > limit}


@router.get("/products/{sku}")
def product(sku: orders.SKU, db: DB):
    item = orders.find_product(db, sku)
    if not item:
        raise HTTPException(404, "Không tìm thấy sản phẩm")
    return item


@router.post("/orders", status_code=201, dependencies=[Write])
def checkout(body: orders.Checkout, account: Customer, db: DB):
    rate_limit(db, f"checkout:{account['id']}", 20)
    return orders.checkout(db, account["id"], body)


@router.get("/orders")
def list_orders(account: Customer, db: DB, limit: Limit = 30, offset: Offset = 0):
    return db.execute(f"""
        SELECT id, status, {orders.ORDER_MONEY}, created_at FROM sandbox.orders
        WHERE customer_id = %s ORDER BY created_at DESC, id LIMIT %s OFFSET %s
    """, (account["id"], limit, offset)).fetchall()


@router.get("/orders/{order_id}")
def get_order(order_id: UUID, account: Customer, db: DB):
    return orders.order_detail(db, order_id, account["id"])


@router.get("/staff/me")
def staff_profile(request: Request, role: Staff):
    return {"role": request.state.staff["role"]}


@router.get("/staff/orders")
def staff_orders(role: Staff, db: DB, status: orders.Status | None = None,
                 q: Annotated[str, Query(max_length=254)] = "", limit: Limit = 30, offset: Offset = 0):
    return db.execute(f"""
        SELECT o.id, o.status, {orders.ORDER_MONEY}, o.created_at, c.email
        FROM sandbox.orders o JOIN sandbox.customers c ON c.id = o.customer_id
        WHERE (%(status)s::text IS NULL OR o.status = %(status)s)
          AND (%(q)s = '' OR strpos(lower(c.email), lower(%(q)s)) > 0 OR strpos(o.id::text, %(q)s) > 0)
        ORDER BY o.created_at DESC, o.id LIMIT %(limit)s OFFSET %(offset)s
    """, {"status": status, "q": q.strip(), "limit": limit, "offset": offset}).fetchall()


@router.get("/staff/orders/{order_id}")
def staff_order(order_id: UUID, role: Staff, db: DB):
    return orders.order_detail(db, order_id, staff=True)


@router.patch("/staff/orders/{order_id}")
def change_order(order_id: UUID, body: orders.Transition, role: Staff, db: DB):
    return orders.transition(db, order_id, role, body)


@router.get("/staff/customers")
def staff_customers(role: Staff, db: DB, limit: Limit = 30, offset: Offset = 0):
    return db.execute("""
        SELECT id, email, created_at FROM sandbox.customers ORDER BY created_at DESC, id LIMIT %s OFFSET %s
    """, (limit, offset)).fetchall()


@router.post("/service/order-events/{event_id}")
def accept_outbox(event_id: UUID, role: Service, db: DB):
    return outbox.accept(db, event_id)


@router.post("/staff/order-events/{event_id}/retry", status_code=204)
def retry_outbox(event_id: UUID, role: Staff, db: DB):
    result = db.execute("""
        UPDATE sandbox.order_outbox b SET attempts = 0, next_attempt_at = now(), last_error = NULL
        FROM sandbox.order_events e
        WHERE b.event_id = %s AND e.id = b.event_id AND e.processed_at IS NULL AND b.attempts >= %s
    """, (event_id, outbox.ATTEMPT_LIMIT))
    if not result.rowcount:
        raise HTTPException(409, "Chỉ xếp lại sự kiện chưa xử lý đã hết lượt thử")
    return Response(status_code=204)


@router.post("/support/ask", dependencies=[Write])
def ask(request: Request, body: support.Question, db: DB,
        account: Annotated[dict | None, Depends(optional_customer)]) -> support.Answer:
    subject = account["id"] if account else (request.client.host if request.client else "local")
    rate_limit(db, f"support:{subject}", 30)
    return support.answer(db, body, account)


class Ticket(Input):
    message: str = Field(min_length=5, max_length=1000, pattern=r"\S")


@router.post("/support/tickets", status_code=201, dependencies=[Write])
def create_ticket(body: Ticket, account: Customer, db: DB):
    rate_limit(db, f"tickets:{account['id']}", 6)
    return db.execute("""
        INSERT INTO sandbox.support_tickets(customer_id, message) VALUES (%s, %s)
        RETURNING id, message, created_at, resolved_at
    """, (account["id"], body.message.strip())).fetchone()


@router.get("/support/tickets")
def tickets(account: Customer, db: DB, limit: Limit = 30, offset: Offset = 0):
    return db.execute("""
        SELECT id, message, created_at, resolved_at FROM sandbox.support_tickets
        WHERE customer_id = %s ORDER BY created_at DESC, id LIMIT %s OFFSET %s
    """, (account["id"], limit, offset)).fetchall()


@router.get("/staff/tickets")
def staff_tickets(role: Staff, db: DB, limit: Limit = 30, offset: Offset = 0):
    return db.execute("""
        SELECT t.id, t.message, t.created_at, t.resolved_at, c.email
        FROM sandbox.support_tickets t JOIN sandbox.customers c ON c.id = t.customer_id
        ORDER BY t.resolved_at IS NOT NULL, t.created_at DESC, t.id LIMIT %s OFFSET %s
    """, (limit, offset)).fetchall()


@router.post("/staff/tickets/{ticket_id}/resolve", status_code=204)
def resolve_ticket(ticket_id: UUID, role: Staff, db: DB):
    result = db.execute("""
        UPDATE sandbox.support_tickets SET resolved_at = coalesce(resolved_at, now()) WHERE id = %s
    """, (ticket_id,))
    if not result.rowcount:
        raise HTTPException(404, "Không tìm thấy yêu cầu")
    return Response(status_code=204)


DocId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")]
PRIVATE_TEXT = re.compile(
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|\bBearer\s+\S+|\b(?:api[_ -]?key|password|token|secret)\s*[:=]\s*\S+",
    re.IGNORECASE,
)


@router.get("/knowledge")
def knowledge(db: DB):
    return db.execute("""
        SELECT d.id, d.version, d.title, d.source, c.id AS chunk_id, c.content
        FROM (SELECT DISTINCT ON (id) * FROM sandbox.knowledge_documents ORDER BY id, version DESC) d
        JOIN sandbox.knowledge_chunks c ON (c.document_id, c.version) = (d.id, d.version)
        ORDER BY d.id, c.section
    """).fetchall()


class Policy(Input):
    title: str = Field(min_length=3, max_length=100, pattern=r"\S")
    keywords: str = Field(min_length=3, max_length=200, pattern=r"\S")
    content: str = Field(min_length=10, max_length=1200, pattern=r"\S")


@router.put("/staff/knowledge/{document_id}", status_code=201)
def publish_policy(document_id: DocId, body: Policy, role: Admin, db: DB):
    if any(PRIVATE_TEXT.search(value) for value in (body.title, body.keywords, body.content)):
        raise HTTPException(422, "Chính sách công khai không được chứa email hoặc thông tin xác thực")
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sandbox-knowledge:" + document_id,))
        version = db.execute("""
            INSERT INTO sandbox.knowledge_documents(id, version, title, source)
            SELECT %s, coalesce(max(version), 0) + 1, %s, 'Chính sách Sandbox RetailOps'
            FROM sandbox.knowledge_documents WHERE id = %s RETURNING version
        """, (document_id, body.title.strip(), document_id)).fetchone()["version"]
        return db.execute("""
            INSERT INTO sandbox.knowledge_chunks(document_id, version, section, content, keywords)
            VALUES (%s, %s, 1, %s, %s) RETURNING document_id, version, id AS chunk_id
        """, (document_id, version, body.content.strip(), body.keywords.strip())).fetchone()


@router.get("/staff/analytics")
def analytics(role: Staff, db: DB):
    return db.execute("""
        SELECT now() AS as_of,
          (SELECT count(*) FROM sandbox.customers) AS customers,
          (SELECT count(*) FROM sandbox.support_tickets) AS tickets,
          (SELECT round(avg(extract(epoch FROM resolved_at - created_at)))::integer
           FROM sandbox.support_tickets WHERE resolved_at IS NOT NULL) AS avg_resolution_seconds,
          (SELECT count(*) FROM sandbox.orders) AS orders,
          (SELECT coalesce(sum(total_gbp), 0)::text FROM sandbox.orders) AS ordered_gbp,
          (SELECT coalesce(sum(total_gbp), 0)::text FROM sandbox.orders WHERE status = 'completed') AS completed_gbp,
          (SELECT round(avg(total_gbp), 2)::text FROM sandbox.orders) AS average_order_gbp,
          (SELECT coalesce(sum(total_vnd), 0)::text FROM sandbox.orders) AS ordered_vnd,
          (SELECT coalesce(sum(total_vnd), 0)::text FROM sandbox.orders WHERE status = 'completed') AS completed_vnd,
          (SELECT round(avg(total_vnd))::text FROM sandbox.orders) AS average_order_vnd,
          (SELECT jsonb_object_agg(status, n) FROM (SELECT status, count(*) AS n
           FROM sandbox.orders GROUP BY status) statuses) AS statuses,
          (SELECT coalesce(jsonb_agg(items), '[]'::jsonb) FROM
           (SELECT i.sku, max(i.description) AS description, sum(i.quantity) AS quantity
            FROM sandbox.order_items i JOIN sandbox.orders o ON o.id = i.order_id
            WHERE o.status <> 'cancelled' GROUP BY i.sku ORDER BY quantity DESC, i.sku LIMIT 5) items) AS top_items
    """).fetchone()
