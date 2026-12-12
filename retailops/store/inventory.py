"""Inventory boundaries: staff writes, source evidence and PostgreSQL transactions."""
from datetime import date
import unicodedata
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import Field, field_validator

from retailops.commerce.auth import DB, Input
from retailops.automation.delivery import digest
from retailops.store.catalog import Staff, Service, Text, Small, SKU, Limit, Offset, web_url, record_audit, locked_product

router = APIRouter(prefix="/api/v1/store/staff/inventory", tags=["inventory"])


def required(db, query, args=()):
    row = db.execute(query, args).fetchone()
    if not row:
        raise HTTPException(404, "Không tìm thấy bản ghi")
    return row


def page(rows, limit):
    return {"items": rows[:limit], "has_more": len(rows) > limit}


class Supplier(Input):
    code: SKU
    name: Text
    contact: str = Field(default="", max_length=500)
    address: str = Field(default="", max_length=1000)
    tax_code: str = Field(default="", max_length=80)
    website: str | None = None
    terms: str = Field(default="", max_length=2000)
    active: bool = True
    expected_version: int = Field(default=1, ge=1)
    check_website = field_validator("website")(web_url)


@router.get("/suppliers")
def suppliers(db: DB, role: Staff, q: str = Query(default="", max_length=100),
              active: bool | None = None, limit: Limit = 20, offset: Offset = 0):
    rows = db.execute("""SELECT * FROM retail.suppliers
        WHERE (code ILIKE %(q)s OR name ILIKE %(q)s)
        AND (%(active)s::boolean IS NULL OR active=%(active)s)
        ORDER BY code,id LIMIT %(limit)s OFFSET %(offset)s""",
        {"q": "%"+q+"%", "active": active, "limit": limit+1, "offset": offset}).fetchall()
    return page(rows, limit)


@router.post("/suppliers", status_code=201)
def add_supplier(body: Supplier, db: DB, role: Staff):
    try:
        with db.transaction():
            row = db.execute("""INSERT INTO retail.suppliers(code,name,contact,address,tax_code,website,terms,active)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                (body.code,body.name,body.contact,body.address,body.tax_code,body.website,body.terms,body.active)).fetchone()
            record_audit(db,role,"supplier_created",detail=str(row["id"]))
        return row
    except UniqueViolation:
        raise HTTPException(409, "Mã nhà cung cấp đã tồn tại") from None


@router.put("/suppliers/{supplier_id}")
def edit_supplier(supplier_id: UUID, body: Supplier, db: DB, role: Staff):
    try:
        with db.transaction():
            row = required(db,"SELECT * FROM retail.suppliers WHERE id=%s FOR UPDATE",(supplier_id,))
            if row["version"] != body.expected_version:
                raise HTTPException(409,"Nhà cung cấp đã thay đổi, tải lại trước khi sửa")
            row = db.execute("""UPDATE retail.suppliers SET code=%s,name=%s,contact=%s,address=%s,
                tax_code=%s,website=%s,terms=%s,active=%s,version=version+1 WHERE id=%s RETURNING *""",
                (body.code,body.name,body.contact,body.address,body.tax_code,body.website,body.terms,body.active,supplier_id)).fetchone()
            record_audit(db,role,"supplier_updated",detail=f"{supplier_id};v{row['version']}")
        return row
    except UniqueViolation:
        raise HTTPException(409,"Mã nhà cung cấp đã tồn tại") from None


@router.get("/suppliers/{supplier_id}")
def supplier_detail(supplier_id: UUID, db: DB, role: Staff):
    row = required(db,"SELECT * FROM retail.suppliers WHERE id=%s",(supplier_id,))
    row["products"] = db.execute("""SELECT p.id,p.sku,s.evidence,s.confirmed_at FROM retail.supplier_products s
        JOIN retail.products p ON p.id=s.product_id WHERE supplier_id=%s ORDER BY p.sku""",(supplier_id,)).fetchall()
    row["audit"] = db.execute("""SELECT action,actor,detail,created_at FROM retail.catalog_audit
        WHERE detail LIKE %s ORDER BY id DESC LIMIT 50""",(str(supplier_id)+"%",)).fetchall()
    row["purchases"] = db.execute("""SELECT id,code,status,expected_on,created_at FROM retail.purchase_orders
        WHERE supplier_id=%s ORDER BY created_at DESC,id LIMIT 100""",(supplier_id,)).fetchall()
    return row


class SupplierProduct(Input):
    product_id: UUID
    evidence: Text


@router.post("/suppliers/{supplier_id}/products")
def link_supplier(supplier_id: UUID, body: SupplierProduct, db: DB, role: Staff):
    with db.transaction():
        supplier = required(db,"SELECT * FROM retail.suppliers WHERE id=%s FOR UPDATE",(supplier_id,))
        if not supplier["active"]:
            raise HTTPException(409,"Nhà cung cấp đã ngừng sử dụng")
        locked_product(db,body.product_id)
        db.execute("""INSERT INTO retail.supplier_products(supplier_id,product_id,evidence,actor)
            VALUES (%s,%s,%s,%s) ON CONFLICT(supplier_id,product_id) DO UPDATE
            SET evidence=EXCLUDED.evidence,actor=EXCLUDED.actor,confirmed_at=now()""",
            (supplier_id,body.product_id,body.evidence,role))
        record_audit(db,role,"supplier_product_confirmed",body.product_id,detail=f"{supplier_id};{body.evidence}")
    return {"linked": True}


Quantity = Annotated[int, Field(strict=True, ge=1, le=1000000)]
Cost = Annotated[int, Field(strict=True, ge=1, le=9999999999)]


class PurchaseLine(Input):
    product_id: UUID
    ordered: Quantity
    unit_cost_vnd: Cost


class Purchase(Input):
    code: SKU
    supplier_id: UUID
    items: list[PurchaseLine] = Field(min_length=1,max_length=100)
    expected_on: date | None = None
    notes: str = Field(default="",max_length=2000)
    document: Text


class Version(Input):
    version: int = Field(ge=1)
    reason: Text | None = None


def purchase_detail(db, purchase_id):
    row = required(db,"SELECT * FROM retail.purchase_orders WHERE id=%s",(purchase_id,))
    row["items"] = db.execute("""SELECT i.*,p.sku,p.expiry_required FROM retail.purchase_items i
        JOIN retail.products p ON p.id=i.product_id WHERE purchase_id=%s ORDER BY p.sku""",(purchase_id,)).fetchall()
    # Decimal integer string avoids JSON/JavaScript rounding above 2**53.
    row["total_vnd"] = str(sum(i["ordered"]*i["unit_cost_vnd"] for i in row["items"]))
    row["receipts"] = db.execute("""SELECT id,document,actor,received_at FROM retail.goods_receipts
        WHERE purchase_id=%s ORDER BY received_at,id""",(purchase_id,)).fetchall()
    return row


@router.get("/purchases")
def purchases(db: DB, role: Staff, q: str = Query(default="",max_length=100),
              status: Literal['draft','submitted','approved','partially_received','received','cancelled','rejected'] | None = None,
              limit: Limit = 20, offset: Offset = 0):
    rows = db.execute("""SELECT o.*,s.name AS supplier,
        (SELECT sum(ordered::bigint*unit_cost_vnd)::text FROM retail.purchase_items WHERE purchase_id=o.id) AS total_vnd
        FROM retail.purchase_orders o JOIN retail.suppliers s ON s.id=o.supplier_id
        WHERE (o.code ILIKE %(q)s OR s.name ILIKE %(q)s) AND (%(status)s::text IS NULL OR o.status=%(status)s)
        ORDER BY o.created_at DESC,o.id LIMIT %(limit)s OFFSET %(offset)s""",
        {"q":"%"+q+"%","status":status,"limit":limit+1,"offset":offset}).fetchall()
    return page(rows,limit)


@router.get("/purchases/{purchase_id}")
def get_purchase(purchase_id: UUID, db: DB, role: Staff):
    return purchase_detail(db,purchase_id)


@router.post("/purchases",status_code=201)
def add_purchase(body: Purchase, db: DB, role: Staff):
    if len({i.product_id for i in body.items}) != len(body.items):
        raise HTTPException(422,"SKU trùng trong đơn nhập")
    try:
        with db.transaction():
            supplier = required(db,"SELECT * FROM retail.suppliers WHERE id=%s FOR UPDATE",(body.supplier_id,))
            if not supplier["active"]:
                raise HTTPException(409,"Nhà cung cấp đã ngừng sử dụng")
            for item in sorted(body.items,key=lambda i:i.product_id):
                product = locked_product(db,item.product_id)
                if not product["active"] or not db.execute("""SELECT 1 FROM retail.supplier_products
                    WHERE supplier_id=%s AND product_id=%s""",(body.supplier_id,item.product_id)).fetchone():
                    raise HTTPException(409,"Cần SKU hoạt động và bằng chứng liên kết nhà cung cấp")
            row = db.execute("""INSERT INTO retail.purchase_orders(code,supplier_id,expected_on,notes,document,created_by)
                VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                (body.code,body.supplier_id,body.expected_on,body.notes,body.document,role)).fetchone()
            for item in body.items:
                db.execute("""INSERT INTO retail.purchase_items(purchase_id,product_id,ordered,unit_cost_vnd)
                    VALUES (%s,%s,%s,%s)""",(row["id"],item.product_id,item.ordered,item.unit_cost_vnd))
            record_audit(db,role,"purchase_created",detail=str(row["id"]))
        return purchase_detail(db,row["id"])
    except UniqueViolation:
        raise HTTPException(409,"Mã đơn nhập đã tồn tại") from None


@router.post("/purchases/{purchase_id}/actions/{action}")
def transition_purchase(purchase_id: UUID, action: Literal['submit','approve','reject','cancel'],
                         body: Version, db: DB, role: Staff):
    rules = {'submit':(('draft','rejected'),'submitted'), 'approve':(('submitted',),'approved'),
             'reject':(('submitted',),'rejected'), 'cancel':(('draft','submitted','approved','rejected'),'cancelled')}
    with db.transaction():
        row = required(db,"SELECT * FROM retail.purchase_orders WHERE id=%s FOR UPDATE",(purchase_id,))
        allowed,target = rules[action]
        if row["version"] != body.version or row["status"] not in allowed:
            raise HTTPException(409,"Phiên bản hoặc bước duyệt không hợp lệ")
        if action in ('reject','cancel') and not body.reason:
            raise HTTPException(422,"Cần lý do từ chối hoặc hủy")
        if action == 'approve' and not required(db,"SELECT active FROM retail.suppliers WHERE id=%s FOR SHARE",(row['supplier_id'],))['active']:
            raise HTTPException(409,"Nhà cung cấp đã ngừng sử dụng")
        db.execute("""UPDATE retail.purchase_orders SET status=%s,version=version+1,
            approved_by=CASE WHEN %s='approved' THEN %s ELSE approved_by END WHERE id=%s""",(target,target,role,purchase_id))
        record_audit(db,role,"purchase_"+action,detail=f"{purchase_id};v{body.version};{body.reason or ''}")
    return purchase_detail(db,purchase_id)


class ReceiptLine(Input):
    purchase_item_id: UUID
    received: Quantity
    accepted: int = Field(strict=True,ge=0,le=1000000)
    rejected: int = Field(default=0,strict=True,ge=0,le=1000000)
    supplier_lot: Small
    manufactured_on: date | None = None
    expires_on: date | None = None
    unit_cost_vnd: Cost


class GoodsReceipt(Input):
    key: UUID
    document: Text
    items: list[ReceiptLine] = Field(min_length=1,max_length=100)


def validate_receipt_line(item, line, product, today):
    """Shared gate for manual receipt and CSV preview/confirmation."""
    if not line or item.received != item.accepted + item.rejected:
        raise HTTPException(422, "Dòng PO không hợp lệ hoặc nhận khác chấp nhận + từ chối")
    if item.received > line['ordered'] - line['received']:
        raise HTTPException(409, "Số nhận vượt số còn được nhận trên PO")
    if item.unit_cost_vnd != line['unit_cost_vnd']:
        raise HTTPException(409, "Giá nhập khác PO đã duyệt; cần PO bổ sung")
    if item.accepted and not product['expiry_policy_confirmed']:
        raise HTTPException(409, "Quản lý cần xác nhận chính sách hạn sử dụng cho SKU trước khi nhận hàng")
    if (item.accepted and product['expiry_required'] and not item.expires_on
        or item.manufactured_on and item.manufactured_on > today
        or item.expires_on and item.manufactured_on and item.expires_on < item.manufactured_on
        or item.accepted and item.expires_on and item.expires_on < today):
        raise HTTPException(422, "Thiếu hạn bắt buộc hoặc ngày sản xuất/hạn dùng không hợp lệ")


@router.post("/purchases/{purchase_id}/receipts",status_code=201)
def receive_goods(purchase_id: UUID, body: GoodsReceipt, db: DB, role: Staff):
    fingerprint = digest({"purchase":str(purchase_id),**body.model_dump(mode='json')})
    if len({i.purchase_item_id for i in body.items}) != len(body.items):
        raise HTTPException(422,"Dòng nhận hàng bị trùng")
    with db.transaction():
        # Serialize identical keys even across different purchase orders.
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,710))",(str(body.key),))
        po = required(db,"SELECT * FROM retail.purchase_orders WHERE id=%s FOR UPDATE",(purchase_id,))
        old = db.execute("SELECT id,fingerprint FROM retail.goods_receipts WHERE request_key=%s",(body.key,)).fetchone()
        if old:
            if old["fingerprint"] != fingerprint:
                raise HTTPException(409,"Khóa nhận hàng đã dùng với nội dung khác")
            return {"id":old["id"],"replayed":True}
        if po["status"] not in ('approved','partially_received'):
            raise HTTPException(409,"Chỉ nhận hàng trên PO đã duyệt còn số lượng chưa nhận")
        receipt = db.execute("""INSERT INTO retail.goods_receipts(purchase_id,request_key,fingerprint,document,actor)
            VALUES (%s,%s,%s,%s,%s) RETURNING id""",(purchase_id,body.key,fingerprint,body.document,role)).fetchone()
        lines = {str(i['id']):i for i in db.execute("SELECT * FROM retail.purchase_items WHERE purchase_id=%s",(purchase_id,)).fetchall()}
        for product_id in sorted({lines[str(i.purchase_item_id)]['product_id'] for i in body.items if str(i.purchase_item_id) in lines}):
            locked_product(db,product_id)
        today = db.execute("SELECT (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day").fetchone()['day']
        for item in body.items:
            line = lines.get(str(item.purchase_item_id))
            if not line:
                raise HTTPException(422, "Dòng PO không hợp lệ")
            product = required(db,"SELECT expiry_required,expiry_policy_confirmed FROM retail.products WHERE id=%s",(line['product_id'],))
            validate_receipt_line(item, line, product, today)
            received = db.execute("""INSERT INTO retail.receipt_items(receipt_id,purchase_item_id,received,accepted,rejected)
                VALUES (%s,%s,%s,%s,%s) RETURNING id""",(receipt['id'],item.purchase_item_id,item.received,item.accepted,item.rejected)).fetchone()
            if item.accepted:
                batch = db.execute("""INSERT INTO retail.batches(product_id,supplier_lot,receipt_item_id,source_evidence,
                    manufactured_on,expires_on,unit_cost_vnd) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (line['product_id'],item.supplier_lot,received['id'],body.document,item.manufactured_on,item.expires_on,item.unit_cost_vnd)).fetchone()
                db.execute("""INSERT INTO retail.stock_movements(product_id,kind,quantity,evidence,actor,batch_id)
                    VALUES (%s,'receipt',%s,%s,%s,%s)""",(line['product_id'],item.accepted,str(received['id']),role,batch['id']))
            db.execute("UPDATE retail.purchase_items SET received=received+%s WHERE id=%s",(item.accepted,item.purchase_item_id))
        complete = db.execute("SELECT bool_and(received=ordered) AS complete FROM retail.purchase_items WHERE purchase_id=%s",(purchase_id,)).fetchone()['complete']
        has_stock = db.execute("SELECT bool_or(received>0) AS any FROM retail.purchase_items WHERE purchase_id=%s",(purchase_id,)).fetchone()['any']
        db.execute("UPDATE retail.purchase_orders SET status=%s,version=version+1 WHERE id=%s",
                   ('received' if complete else 'partially_received' if has_stock else 'approved',purchase_id))
        record_audit(db,role,"goods_received",detail=f"{purchase_id};{receipt['id']};{body.document}")
    return {"id":receipt['id'],"replayed":False}


@router.get("/receipts")
def receipts(db: DB, role: Staff, q: str = Query(default="",max_length=100), limit: Limit = 20, offset: Offset = 0):
    return page(db.execute("""SELECT r.id,o.code,r.document,r.actor,r.received_at FROM retail.goods_receipts r
        JOIN retail.purchase_orders o ON o.id=r.purchase_id WHERE o.code ILIKE %s OR r.document ILIKE %s
        ORDER BY r.received_at DESC,r.id LIMIT %s OFFSET %s""",('%'+q+'%','%'+q+'%',limit+1,offset)).fetchall(),limit)


@router.get("/receipts/{receipt_id}")
def receipt_detail(receipt_id: UUID, db: DB, role: Staff):
    receipt = required(db,"SELECT id,purchase_id,document,actor,received_at FROM retail.goods_receipts WHERE id=%s",(receipt_id,))
    receipt['items'] = db.execute("""SELECT i.*,b.id AS batch_id,b.supplier_lot,b.manufactured_on,b.expires_on,b.unit_cost_vnd,
        p.product_id FROM retail.receipt_items i JOIN retail.purchase_items p ON p.id=i.purchase_item_id
        LEFT JOIN retail.batches b ON b.receipt_item_id=i.id WHERE receipt_id=%s""",(receipt_id,)).fetchall()
    return receipt


class Policy(Input):
    version: int = Field(ge=1)
    hold_minutes: int = Field(strict=True,ge=1,le=1440)
    expiry_days: Literal[7,15,30]


@router.get("/policy")
def policy(db: DB, role: Staff):
    return required(db,"SELECT hold_minutes,expiry_days,version FROM retail.inventory_policy")


@router.put("/policy")
def set_policy(body: Policy, db: DB, role: Staff):
    with db.transaction():
        row = db.execute("""UPDATE retail.inventory_policy SET hold_minutes=%s,expiry_days=%s,version=version+1
            WHERE version=%s RETURNING hold_minutes,expiry_days,version""",(body.hold_minutes,body.expiry_days,body.version)).fetchone()
        if not row:
            raise HTTPException(409,"Chính sách đã thay đổi")
        record_audit(db,role,"inventory_policy",detail=f"hold={body.hold_minutes};expiry={body.expiry_days};v{row['version']}")
    return row


def validate_stock_unit(value):
    # Units are labels copied into an operator's spreadsheet template. Reject
    # formula/control prefixes without changing the unit during CSV round trips.
    if (not value.strip() or unicodedata.normalize('NFKC', value).lstrip().startswith(('=', '+', '-', '@'))
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise ValueError('Đơn vị phải là nhãn văn bản, không có công thức hoặc ký tự điều khiển')
    return value


class ProductPolicy(Input):
    expiry_required: bool
    stock_unit: Small
    minimum_stock: int = Field(strict=True,ge=0,le=1000000)
    evidence: Text

    @field_validator('stock_unit')
    @classmethod
    def spreadsheet_safe_unit(cls, value):
        return validate_stock_unit(value)


@router.put("/products/{product_id}/policy")
def product_policy(product_id: UUID, body: ProductPolicy, db: DB, role: Staff):
    with db.transaction():
        locked_product(db,product_id)
        if db.execute("SELECT 1 FROM retail.batches WHERE product_id=%s AND reserved>0",(product_id,)).fetchone():
            raise HTTPException(409,"Giải phóng giữ hàng trước khi thay đổi chính sách SKU")
        if db.execute("SELECT 1 FROM retail.batches WHERE product_id=%s AND on_hand>0",(product_id,)).fetchone():
            unit = required(db,"SELECT stock_unit FROM retail.products WHERE id=%s",(product_id,))['stock_unit']
            if unit != body.stock_unit:
                raise HTTPException(409,"Không đổi đơn vị khi lô còn hàng")
        db.execute("UPDATE retail.products SET expiry_required=%s,expiry_policy_confirmed=true,stock_unit=%s,minimum_stock=%s WHERE id=%s",
                   (body.expiry_required,body.stock_unit,body.minimum_stock,product_id))
        record_audit(db,role,"product_inventory_policy",product_id,detail=body.evidence)
    return {"updated":True}


@router.get("/balances")
def balances(db: DB, role: Staff, q: str = Query(default="",max_length=100),
             issue: Literal['all','out','low'] = 'all',limit: Limit = 20,offset: Offset = 0):
    rows = db.execute("""SELECT i.* FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id
        WHERE (i.sku ILIKE %(q)s OR p.barcode=%(raw)s)
        AND (%(issue)s='all' OR (%(issue)s='out' AND sellable=0) OR (%(issue)s='low' AND sellable<i.minimum_stock))
        ORDER BY i.sku,i.product_id LIMIT %(limit)s OFFSET %(offset)s""",
        {'q':'%'+q+'%','raw':q,'issue':issue,'limit':limit+1,'offset':offset}).fetchall()
    return page(rows,limit)


@router.get("/batches")
def batches(db: DB, role: Staff, q: str = Query(default="",max_length=100), product_id: UUID | None = None,
            state: Literal['all','valid','near','expired','stocked','empty'] = 'all',limit: Limit = 20,offset: Offset = 0):
    rows = db.execute("""SELECT b.*,p.sku,p.stock_unit FROM retail.batches b JOIN retail.products p ON p.id=b.product_id
        CROSS JOIN retail.inventory_policy pol
        WHERE (p.sku ILIKE %(q)s OR b.supplier_lot ILIKE %(q)s OR p.barcode=%(raw)s)
        AND (%(product)s::uuid IS NULL OR b.product_id=%(product)s)
        AND (%(state)s='all' OR (%(state)s='valid' AND (expires_on IS NULL OR expires_on>= (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date))
        OR (%(state)s='near' AND on_hand>0 AND expires_on BETWEEN (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
            AND (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date+pol.expiry_days)
        OR (%(state)s='expired' AND expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date)
        OR (%(state)s='stocked' AND on_hand>0) OR (%(state)s='empty' AND on_hand=0))
        ORDER BY expires_on NULLS LAST,received_at,b.id LIMIT %(limit)s OFFSET %(offset)s""",
        {'q':'%'+q+'%','raw':q,'state':state,'product':product_id,'limit':limit+1,'offset':offset}).fetchall()
    return page(rows,limit)


@router.get("/movements")
def movements(db: DB, role: Staff, q: str = Query(default="",max_length=100),limit: Limit = 20,offset: Offset = 0):
    return page(db.execute("""SELECT m.*,p.sku,b.supplier_lot FROM retail.stock_movements m
        JOIN retail.products p ON p.id=m.product_id LEFT JOIN retail.batches b ON b.id=m.batch_id
        WHERE p.sku ILIKE %s OR m.evidence ILIKE %s ORDER BY m.id DESC LIMIT %s OFFSET %s""",
        ('%'+q+'%','%'+q+'%',limit+1,offset)).fetchall(),limit)


@router.get('/cost-history')
def cost_history(db: DB, role: Staff, q: str = Query(default='',max_length=100),limit: Limit = 20,offset: Offset = 0):
    rows=db.execute("""SELECT p.sku,b.supplier_lot,b.unit_cost_vnd,b.on_hand,b.received_at,
        r.document,o.code AS purchase_code,s.code AS supplier_code,i.accepted
        FROM retail.batches b JOIN retail.products p ON p.id=b.product_id
        LEFT JOIN retail.receipt_items i ON i.id=b.receipt_item_id
        LEFT JOIN retail.goods_receipts r ON r.id=i.receipt_id
        LEFT JOIN retail.purchase_orders o ON o.id=r.purchase_id
        LEFT JOIN retail.suppliers s ON s.id=o.supplier_id
        WHERE p.sku ILIKE %s OR b.supplier_lot ILIKE %s
        ORDER BY b.received_at DESC,b.id LIMIT %s OFFSET %s""",('%'+q+'%','%'+q+'%',limit+1,offset)).fetchall()
    return page(rows,limit)


@router.get("/reconciliation")
def reconciliation(db: DB, role: Staff):
    return db.execute("""SELECT b.id,b.product_id,b.on_hand,b.reserved,
        coalesce(sum(m.quantity) FILTER(WHERE m.kind NOT IN ('reserve','release')),0)::bigint AS ledger_on_hand,
        (-coalesce(sum(m.quantity) FILTER(WHERE m.kind IN ('reserve','release')),0)
        +coalesce(sum(m.quantity) FILTER(WHERE m.kind='sale'),0))::bigint AS ledger_reserved,
        (SELECT coalesce(sum(r.quantity),0) FROM retail.reservations r WHERE r.batch_id=b.id AND r.state='held') AS allocation_reserved
        FROM retail.batches b LEFT JOIN retail.stock_movements m ON m.batch_id=b.id GROUP BY b.id
        HAVING b.on_hand<>coalesce(sum(m.quantity) FILTER(WHERE m.kind NOT IN ('reserve','release')),0)
        OR b.reserved<>(-coalesce(sum(m.quantity) FILTER(WHERE m.kind IN ('reserve','release')),0)
        +coalesce(sum(m.quantity) FILTER(WHERE m.kind='sale'),0))
        OR b.reserved<>(SELECT coalesce(sum(r.quantity),0) FROM retail.reservations r WHERE r.batch_id=b.id AND r.state='held')
        ORDER BY b.id LIMIT 100""").fetchall()


@router.post("/expire")
def staff_expire(db: DB, role: Staff):
    from retailops.store.stock import expire_holds
    return expire_holds(db)


class ConfirmHold(Input):
    evidence: Text


@router.post('/holds/{order_id}/confirm')
def confirm_hold(order_id: UUID, body: ConfirmHold, db: DB, role: Staff):
    from retailops.store.stock import close_hold
    with db.transaction():
        order = required(db,"SELECT id,status,expires_at<=now() AS overdue FROM retail.orders WHERE id=%s FOR UPDATE",(order_id,))
        if db.execute('SELECT managed FROM retail.orders WHERE id=%s',(order_id,)).fetchone()['managed']:
            raise HTTPException(409,'Dùng quy trình xử lý đơn để xác nhận xuất')
        if order['status'] == 'confirmed':
            return {'id':order_id,'status':'confirmed'}
        if order['status'] != 'reserved':
            raise HTTPException(409,'Giữ hàng đã kết thúc, không thể xác nhận xuất')
        result = close_hold(db,order,'expired' if order['overdue'] else 'confirmed',role)
        record_audit(db,role,'inventory_dispatch_confirmation',detail=f"{order_id};{body.evidence};{result['status']}")
        return result


service_router = APIRouter(prefix='/api/v1/store/service/inventory',tags=['inventory automation'])


@service_router.post('/expire')
def service_expire(db: DB, role: Service):
    from retailops.store.stock import expire_holds
    return expire_holds(db)
