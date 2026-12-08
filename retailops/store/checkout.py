from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import Field
from psycopg.types.json import Jsonb
from retailops.commerce.auth import DB, Input
from retailops.store.operations import Customer, WRITE
from retailops.store.catalog import Staff, record_audit

router = APIRouter(prefix='/api/v1/store', tags=['checkout'])


class Address(Input):
    recipient: str = Field(min_length=2,max_length=120,pattern=r'.*\S.*')
    phone: str = Field(pattern=r'^\+?[0-9 ()-]{8,20}$')
    address_line: str = Field(min_length=3,max_length=240,pattern=r'.*\S.*')
    locality: str = Field(min_length=2,max_length=120,pattern=r'.*\S.*')


@router.get('/addresses')
def addresses(db: DB, account: Customer):
    return db.execute('SELECT * FROM retail.addresses WHERE customer_id=%s ORDER BY created_at,id',(account['id'],)).fetchall()


@router.post('/addresses',status_code=201,dependencies=WRITE)
def add_address(body: Address, db: DB, account: Customer):
    with db.transaction():
        db.execute('SELECT id FROM retail.customers WHERE id=%s FOR UPDATE',(account['id'],))
        if db.execute('SELECT count(*) n FROM retail.addresses WHERE customer_id=%s',(account['id'],)).fetchone()['n']>=20:
            raise HTTPException(409,'Tối đa 20 địa chỉ')
        return db.execute('''INSERT INTO retail.addresses(customer_id,recipient,phone,address_line,locality)
            VALUES (%s,%s,%s,%s,%s) RETURNING *''',(account['id'],body.recipient,body.phone,body.address_line,body.locality)).fetchone()


@router.put('/addresses/{address_id}',dependencies=WRITE)
def edit_address(address_id: UUID, body: Address, db: DB, account: Customer):
    row=db.execute('''UPDATE retail.addresses SET recipient=%s,phone=%s,address_line=%s,locality=%s
        WHERE id=%s AND customer_id=%s RETURNING *''',(body.recipient,body.phone,body.address_line,body.locality,address_id,account['id'])).fetchone()
    if not row: raise HTTPException(404,'Không có địa chỉ')
    return row


@router.delete('/addresses/{address_id}',dependencies=WRITE,status_code=204)
def remove_address(address_id: UUID, db: DB, account: Customer):
    if not db.execute('DELETE FROM retail.addresses WHERE id=%s AND customer_id=%s RETURNING id',(address_id,account['id'])).fetchone():
        raise HTTPException(404,'Không có địa chỉ')


def detail(db, order_id, customer_id=None):
    row=db.execute('SELECT * FROM retail.orders WHERE id=%s AND (%s::uuid IS NULL OR customer_id=%s)',(order_id,customer_id,customer_id)).fetchone()
    if not row: raise HTTPException(404,'Không tìm thấy đơn')
    return {**row,'items':db.execute('SELECT sku,name,price_vnd,quantity FROM retail.order_items WHERE order_id=%s',(order_id,)).fetchall(),
            'payments':db.execute('SELECT method,amount_vnd,reference,actor,evidence,review_required,created_at FROM retail.payment_receipts WHERE order_id=%s ORDER BY created_at',(order_id,)).fetchall(),
            'payment_checks':db.execute('SELECT source,result,actor,created_at FROM retail.payment_checks WHERE order_id=%s ORDER BY id',(order_id,)).fetchall(),
            'events':db.execute('SELECT state,actor,evidence,created_at FROM retail.order_events WHERE order_id=%s ORDER BY id',(order_id,)).fetchall()}


@router.get('/orders/{order_id}')
def own_order(order_id: UUID,db: DB,account: Customer):
    return detail(db,order_id,account['id'])


@router.get('/staff/order-management')
def staff_orders(db: DB,role: Staff,q: str='',state: Literal['all','held','pending_payment','confirmed','preparing','shipping','completed','cancelled','expired']='all',offset: int=0):
    if len(q)>120 or offset<0:raise HTTPException(422,'Bộ lọc không hợp lệ')
    return db.execute('''SELECT o.*,c.email FROM retail.orders o JOIN retail.customers c ON c.id=o.customer_id
        WHERE (o.id::text ILIKE %s OR c.email ILIKE %s OR o.recipient->>'recipient' ILIKE %s)
        AND (%s='all' OR o.order_state=%s) ORDER BY o.created_at DESC,o.id LIMIT 30 OFFSET %s''',('%'+q+'%',)*3+(state,state,offset)).fetchall()


@router.get('/staff/order-management/{order_id}')
def staff_detail(order_id: UUID,db: DB,role: Staff):
    return detail(db,order_id)


class Action(Input):
    version: int = Field(ge=1)
    evidence: str = Field(min_length=3,max_length=240,pattern=r'.*\S.*')
    shipping_fee_vnd: int | None = Field(default=None,strict=True,ge=0,le=9999999999)


@router.post('/orders/{order_id}/accept-fee',dependencies=WRITE)
def accept_fee(order_id: UUID,body: Action,db: DB,account: Customer):
    with db.transaction():
        row=db.execute('SELECT *,expires_at<=now() overdue FROM retail.orders WHERE id=%s AND customer_id=%s FOR UPDATE',(order_id,account['id'])).fetchone()
        if not row: raise HTTPException(404,'Không tìm thấy đơn')
        if row['overdue'] or row['version']!=body.version or row['shipping_fee_vnd'] is None or row['order_state'] not in ('held','pending_payment') or row['status']!='reserved':
            raise HTTPException(409,'Báo phí đã thay đổi hoặc đơn kết thúc')
        db.execute('UPDATE retail.orders SET fee_accepted=true,version=version+1 WHERE id=%s',(order_id,))
        event(db,order_id,row['order_state'],'customer:'+str(account['id']),'accepted shipping fee')
    return detail(db,order_id,account['id'])


def event(db,order_id,state,actor,evidence):
    db.execute('INSERT INTO retail.order_events(order_id,state,actor,evidence) VALUES (%s,%s,%s,%s)',(order_id,state,actor,evidence))
    record_audit(db,actor,'order_'+state,detail=f'{order_id};{evidence}')


@router.post('/staff/order-management/{order_id}/{action}')
def transition(order_id: UUID,action: Literal['quote','pending_payment','confirmed','preparing','shipping','completed','cancelled'],body: Action,db: DB,role: Staff):
    from retailops.store.stock import close_hold
    with db.transaction():
        row=db.execute('SELECT *,expires_at<=now() overdue FROM retail.orders WHERE id=%s FOR UPDATE',(order_id,)).fetchone()
        if not row:raise HTTPException(404,'Không tìm thấy đơn')
        if row['version']!=body.version:raise HTTPException(409,'Phiên bản đơn đã thay đổi')
        if row['status']=='reserved' and row['overdue']:
            close_hold(db,row,'expired',role)
            return detail(db,order_id)
        if action=='quote':
            if db.execute('SELECT 1 FROM retail.payment_attempts WHERE order_id=%s',(order_id,)).fetchone():
                raise HTTPException(409,'Đã tạo giao dịch; không thay đổi tổng tiền')
            if row['order_state'] not in ('held','pending_payment') or row['status']!='reserved' or row['fulfillment']!='delivery' or body.shipping_fee_vnd is None:
                raise HTTPException(409,'Không thể báo phí')
            db.execute('UPDATE retail.orders SET shipping_fee_vnd=%s,fee_accepted=false,version=version+1 WHERE id=%s',(body.shipping_fee_vnd,order_id))
        elif action=='cancelled':
            if row['status']!='reserved':raise HTTPException(409,'Đơn đã xuất không thể hủy; cần quy trình hoàn riêng')
            db.execute("SELECT set_config('retailops.actor',%s,true)",(role,))
            close_hold(db,row,'cancelled',role)
        else:
            allowed={'pending_payment':('held',),'confirmed':('held','pending_payment'),'preparing':('confirmed',),'shipping':('preparing',),'completed':('shipping',)}
            if row['order_state'] not in allowed[action] or row['status'] in ('expired','cancelled'):
                raise HTTPException(409,'Chuyển trạng thái không hợp lệ')
            if action=='confirmed' and row['fulfillment']=='delivery' and not row['fee_accepted']:
                raise HTTPException(409,'Khách chưa chấp nhận phí giao hàng')
            if action=='shipping':close_hold(db,row,'confirmed',role)
            shipping={'preparing':'preparing','shipping':'in_transit','completed':'delivered'}.get(action,row['shipping_state'])
            db.execute('UPDATE retail.orders SET order_state=%s,shipping_state=%s,version=version+1 WHERE id=%s',(action,shipping,order_id))
        event(db,order_id,action,role,body.evidence)
    return detail(db,order_id)
