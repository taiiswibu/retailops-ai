"""Operational orders, support and reporting. All business reads use retail.*."""
import re
import os
from time import perf_counter
from psycopg.types.json import Jsonb
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field

from retailops.automation import delivery
from retailops.catalog.api import enqueue
from retailops.commerce.auth import DB, STORE_AUTH, Credentials, Input, authenticate, digest, rate_limit, session_account
from retailops.store import operating_store
from retailops.store.catalog import Service, Staff, search, locked_product, record_audit

router = APIRouter(prefix="/api/v1/store", tags=["retail operations"])


@router.get("/status")
def mode(db: DB):
    demo = os.getenv("RETAILOPS_DEMO") == "1"
    return {"operating": operating_store(), "test_environment": db.info.dbname.startswith('retailops_test_'),
            "demo": demo, "environment": "DEMO" if demo else "LIVE", "database": db.info.dbname if demo else None,
            "revision": os.getenv("RETAILOPS_REVISION")}


def browser_write(request: Request):
    if request.headers.get("X-RetailOps-Action") != "store":
        raise HTTPException(403, "Thiếu xác nhận yêu cầu")


def optional_customer(request: Request, db: DB):
    return session_account(request, db, STORE_AUTH)


def require_customer(account: Annotated[dict | None, Depends(optional_customer)]):
    if account is None:
        raise HTTPException(401, "Đăng nhập vào cửa hàng để tiếp tục")
    return account


Customer = Annotated[dict, Depends(require_customer)]
WRITE = [Depends(browser_write)]


@router.get("/session")
def session(account: Annotated[dict | None, Depends(optional_customer)]):
    return account


@router.post("/register", status_code=201, dependencies=WRITE)
def register(request: Request, response: Response, db: DB, body: Credentials):
    return authenticate(request, response, db, body, register=True, scope=STORE_AUTH)


@router.post("/login", dependencies=WRITE)
def login(request: Request, response: Response, db: DB, body: Credentials):
    return authenticate(request, response, db, body, register=False, scope=STORE_AUTH)


@router.post("/logout", dependencies=WRITE, status_code=204)
def logout(request: Request, db: DB):
    _, cookie, path = STORE_AUTH
    token = request.cookies.get(cookie)
    if token:
        db.execute("DELETE FROM retail.sessions WHERE token_hash=%s", (digest(token),))
    response = Response(status_code=204)
    response.delete_cookie(cookie, path=path)
    return response


class Line(Input):
    product_id: UUID
    quantity: int = Field(strict=True, ge=1, le=99)


class Checkout(Input):
    key: UUID
    items: list[Line] = Field(min_length=1, max_length=30)
    address_id: UUID | None = None
    recipient: dict | None = None
    fulfillment: str = Field(default='pickup',pattern='^(pickup|delivery)$')
    payment_method: str = Field(default='cod',pattern='^(cod|vnpay)$')
    expected_total_vnd: int | None = Field(default=None,strict=True,ge=0)


@router.post("/orders", status_code=201, dependencies=WRITE)
def checkout(body: Checkout, db: DB, account: Customer):
    quantities = {line.product_id: line.quantity for line in body.items}
    if len(quantities) != len(body.items):
        raise HTTPException(422, "Mỗi sản phẩm chỉ xuất hiện một lần trong giỏ")
    managed = body.address_id is not None or body.recipient is not None
    if not managed and not db.info.dbname.startswith('retailops_test_'):
        raise HTTPException(422,'Cần thông tin người nhận và xác nhận tổng tiền')
    from retailops.store.checkout import Address
    from pydantic import ValidationError
    try:
        snapshot = Address(**body.recipient).model_dump() if body.recipient else None
    except ValidationError:
        raise HTTPException(422,'Thông tin người nhận không hợp lệ') from None
    fingerprint = delivery.digest({'items':{str(key): value for key,value in quantities.items()},
        'address_id':str(body.address_id) if body.address_id else None,'recipient':snapshot,
        'fulfillment':body.fulfillment,'payment_method':body.payment_method,'expected_total':body.expected_total_vnd})
    with db.transaction():
        db.execute("SELECT 1 FROM retail.customers WHERE id=%s FOR UPDATE", (account["id"],))
        order = db.execute("""
            SELECT id,total_vnd,status,expires_at FROM retail.orders WHERE customer_id=%s AND checkout_key=%s
            AND fingerprint=%s
        """, (account["id"], body.key, fingerprint)).fetchone()
        if order:
            return order
        if db.execute("SELECT 1 FROM retail.orders WHERE customer_id=%s AND checkout_key=%s",
                      (account["id"], body.key)).fetchone():
            raise HTTPException(409, "Khóa đặt hàng đã dùng cho giỏ khác")
        if body.address_id:
            address=db.execute('SELECT recipient,phone,address_line,locality FROM retail.addresses WHERE id=%s AND customer_id=%s FOR SHARE',(body.address_id,account['id'])).fetchone()
            if not address:raise HTTPException(404,'Không có địa chỉ')
            snapshot=dict(address)
        total = 0
        products = []
        for product_id in sorted(quantities):
            locked_product(db, product_id)
            records = search(db, product_id=product_id)
            units = quantities[product_id]
            if not records or not records[0]["can_order"] or records[0]["available"] < units:
                raise HTTPException(409, "Sản phẩm chưa có giá bán được duyệt hoặc không còn đủ tồn")
            product = records[0]
            total += units * product["sale_vnd"]
            products.append(product)
        if managed and body.expected_total_vnd != total:
            raise HTTPException(409,'Giá đã thay đổi; kiểm tra và xác nhận lại tổng tiền')
        order = db.execute("""
            INSERT INTO retail.orders(customer_id,checkout_key,fingerprint,total_vnd,expires_at)
            VALUES (%s,%s,%s,%s,now()+(SELECT hold_minutes FROM retail.inventory_policy)*interval '1 minute')
            RETURNING id,total_vnd,status,expires_at
        """, (account["id"], body.key, fingerprint, total)).fetchone()
        db.execute('UPDATE retail.orders SET recipient=%s,fulfillment=%s,managed=%s,shipping_fee_vnd=%s,fee_accepted=%s,payment_method=%s WHERE id=%s',
                   (Jsonb(snapshot) if snapshot else None,body.fulfillment,managed,0 if body.fulfillment=='pickup' else None,body.fulfillment=='pickup',body.payment_method,order['id']))
        db.execute("INSERT INTO retail.order_events(order_id,state,actor,evidence) VALUES (%s,'held',%s,'checkout')",(order['id'],'customer:'+str(account['id'])))
        for product in products:
            product_id = product["id"]
            units = quantities[product_id]
            db.execute("""
                INSERT INTO retail.order_items(order_id,product_id,sku,name,price_vnd,quantity)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (order["id"], product_id, product["sku"], product["name_vi"] or product["name"],
                  product["sale_vnd"], units))
            from retailops.store.stock import reserve
            reserve(db,product_id,order['id'],units)
    return order


@router.get("/orders")
def order_list(db: DB, account: Customer):
    return db.execute("""
        SELECT id,total_vnd,status,order_state,payment_method,payment_state,shipping_state,version,shipping_fee_vnd,fee_accepted,created_at,expires_at,
          (SELECT coalesce(jsonb_agg(jsonb_build_object('name',i.name,'quantity',i.quantity) ORDER BY i.sku),'[]'::jsonb)
           FROM retail.order_items i WHERE i.order_id=o.id) AS items
        FROM retail.orders o WHERE customer_id=%s
        ORDER BY created_at DESC,id LIMIT 100
    """, (account["id"],)).fetchall()


@router.post("/orders/{order_id}/cancel", dependencies=WRITE)
def cancel(order_id: UUID, db: DB, account: Customer):
    with db.transaction():
        order = db.execute("""
            SELECT id,status,managed,expires_at<=now() overdue FROM retail.orders WHERE id=%s AND customer_id=%s FOR UPDATE
        """, (order_id, account["id"])).fetchone()
        if not order:
            raise HTTPException(404, "Không tìm thấy đơn")
        from retailops.store.stock import close_hold
        if order['status']=='confirmed' and order['managed']:raise HTTPException(409,'Đơn đã xuất không còn được hủy')
        db.execute("SELECT set_config('retailops.actor',%s,true)",('customer:'+str(account['id']),))
        return close_hold(db,order,'expired' if order['overdue'] else 'cancelled','customer:'+str(account['id']))


class Question(Input):
    message: str = Field(min_length=1, max_length=400, pattern=r'\S')
    max_vnd: int | None = Field(default=None, strict=True, ge=0, le=9999999999)


@router.get('/policies/{topic}')
def store_policy(topic: str):
    from retailops.store.shopping import POLICIES
    if topic not in POLICIES:
        raise HTTPException(404, 'Chưa có chính sách được xác nhận')
    title, content, source = POLICIES[topic]
    return {'id':topic,'title':title,'content':content,'version':1,'source':source}


@router.post("/support", dependencies=WRITE)
def ask(body: Question, request: Request, response: Response, db: DB):
    from retailops.store import shopping
    peer = request.client.host if request.client else 'local'
    rate_limit(db, f'shopping:{peer}', 30, scope=STORE_AUTH)
    account = optional_customer(request, db)
    key, context = shopping.conversation(request, response, account)
    started=perf_counter()
    run=db.execute("INSERT INTO retail.agent_runs(agent,state) VALUES ('support','running') RETURNING id").fetchone()
    try:
        result=shopping.answer(db,body.message,body.max_vnd,context,account)
        shopping.remember(key,result)
        attempts = result['attempts']
        token_counts = [a[k] for a in attempts for k in ('input_tokens','output_tokens') if a[k] is not None]
        errors = [a['outcome'] for a in attempts if a['outcome'] != 'ok']
        db.execute("""UPDATE retail.agent_runs SET state='succeeded',finished_at=now(),duration_ms=%s,
                   mode=%s,provider=%s,model=%s,tokens=%s,fallback=%s,error=%s,retry_count=%s,result=%s WHERE id=%s""",
                   (result['duration_ms'],result['mode'],result['provider'],result['model'],
                    sum(token_counts) if token_counts else None,result['fallback'],','.join(errors) or None,
                    max(0,len(attempts)-1),Jsonb({'matches':len(result['items']),'evidence':'retail published + policy v1',
                    'tool_calls':len(result['tools']),'tools':result['tools'],'attempts':attempts}),run['id']))
        return result
    except Exception:
        db.execute("UPDATE retail.agent_runs SET state='failed',finished_at=now(),error='support_failed',duration_ms=%s WHERE id=%s",
                   (round((perf_counter()-started)*1000),run["id"]))
        raise


def answer_support(body, request, db):
    peer = request.client.host if request.client else "local"
    rate_limit(db, f"support:{peer}", 30, scope=STORE_AUTH)
    question = body.message.strip().lower()
    if any(word in question for word in ("đơn hàng", "đơn của", "thanh toán")):
        return {"answer": "Đăng nhập và mở Đơn của tôi để xem yêu cầu giữ hàng. Cửa hàng chưa thu tiền trực tuyến.",
                "items": []}
    terms = re.sub(r"\b(?:giá|mua|tìm|bao nhiêu|sản phẩm|cho tôi|cho tui)\b", "", question).strip(" ?.!:")
    if not terms and body.max_vnd is None:
        return {"answer": "Nhập tên, thương hiệu, SKU hoặc mức giá để tra cứu catalog đang công bố.", "items": []}
    items = search(db, q=terms, limit=5, budget=body.max_vnd)
    answer = "Kết quả từ catalog đang công bố. Giá tham chiếu và giá bán được hiển thị riêng."
    if not items:
        answer = "Chưa có dữ liệu phù hợp trong catalog cửa hàng."
    return {"answer": answer, "items": items}


def metrics(db):
    return db.execute("""
      SELECT (SELECT count(*) FROM retail.products WHERE active AND published_version IS NOT NULL) AS published,
       (SELECT count(*) FROM retail.customers) AS customers,
       (SELECT count(*) FROM retail.orders WHERE status='reserved') AS reservations,
       (SELECT coalesce(sum(total_vnd),0)::bigint FROM retail.orders WHERE status='reserved') AS reserved_vnd
    """).fetchone()


@router.get("/staff/summary")
def summary(db: DB, role: Staff):
    return metrics(db)


@router.post("/service/catalog/runs", status_code=202)
def service_collect(db: DB, role: Service):
    return enqueue(db, "retail-master")


@router.post("/staff/catalog/runs", status_code=202)
def manual_collect(db: DB, role: Staff):
    return enqueue(db, f"retail-{role}")


@router.post("/staff/report", status_code=201)
def staff_report(db: DB, role: Staff):
    return create_report(db, role)


@router.post("/service/report", status_code=201)
def master_report(db: DB, role: Service):
    from uuid import uuid4
    from retailops.store.admin import execute
    result = execute(db, "sales", "retail-master", uuid4())
    return {"id": result["result"]["report_id"], "state": "draft"}


def create_report(db, actor):
    values = metrics(db)
    content = (
        "RetailOps · Tình trạng cửa hàng VND\n"
        f"Sản phẩm công bố: {values['published']}\n"
        f"Tài khoản cửa hàng: {values['customers']}\n"
        f"Đơn giữ hàng: {values['reservations']} · {values['reserved_vnd']:,} VND đang giữ\n"
        "Doanh thu: chưa có dữ liệu bán hàng đã ghi nhận."
    )
    with db.transaction():
        report = db.execute('INSERT INTO retail.reports(content,generated_by) VALUES (%s,%s) RETURNING id,state',
                            (content,actor)).fetchone()
        db.execute('INSERT INTO retail.report_versions(report_id,version,content,evidence,actor) VALUES (%s,1,%s,%s,%s)',
                   (report['id'],content,Jsonb(values),actor))
    return report


@router.get("/staff/reports")
def reports(db: DB, role: Staff):
    return db.execute("""
        SELECT id,content,state,version,created_at,delivery_mode FROM retail.reports ORDER BY created_at DESC,id LIMIT 20
    """).fetchall()


def locked_report(db, report_id):
    report = db.execute("SELECT * FROM retail.reports WHERE id=%s FOR UPDATE", (report_id,)).fetchone()
    if not report:
        raise HTTPException(404, "Không tìm thấy báo cáo")
    return report


@router.post("/staff/reports/{report_id}/approve")
def approve_report(report_id: UUID, db: DB, role: Staff):
    raise HTTPException(409, "Duyệt qua luồng review kèm phiên bản hiện hành")


@router.post("/staff/reports/{report_id}/send")
def send_report(report_id: UUID, db: DB, role: Staff, expected_version: int | None = None):
    if expected_version is None:
        raise HTTPException(422, "Cần phiên bản báo cáo")
    target = delivery.destination()
    with db.transaction():
        report = locked_report(db, report_id)
        if (expected_version is not None and report["version"] != expected_version) or report["state"] != "approved" or report["delivery_digest"] != delivery.digest([target, report["content"]]):
            raise HTTPException(409, "Chưa duyệt đúng nội dung và đích Telegram")
        db.execute("UPDATE retail.reports SET state='sending' WHERE id=%s", (report_id,))
    outcome, message_id, error = delivery.send(target, report["content"])
    with db.transaction():
        db.execute("UPDATE retail.reports SET state=%s,delivery_mode=%s,message_id=%s WHERE id=%s",
                   (outcome, target[0], message_id, report_id))
        record_audit(db, role, "report_" + outcome, detail=f"{report_id};{error or 'ok'}")
    return {"state": outcome}
