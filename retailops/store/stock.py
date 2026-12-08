"""Stock locking order: order (when existing), products sorted, then FEFO batches."""
import asyncio
import logging

from fastapi import HTTPException
from psycopg.rows import dict_row

from retailops.load import connect
from retailops.store.catalog import locked_product, record_audit


def reserve(db, product_id, order_id, quantity):
    lots = db.execute("""SELECT b.id,b.on_hand-b.reserved AS available FROM retail.batches b
        JOIN retail.products p ON p.id=b.product_id WHERE b.product_id=%s AND b.status='active'
        AND b.on_hand>b.reserved AND (b.expires_on IS NULL OR b.expires_on>=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date)
        AND (NOT p.expiry_required OR b.expires_on IS NOT NULL)
        ORDER BY b.expires_on NULLS LAST,b.received_at,b.id FOR UPDATE OF b""",(product_id,)).fetchall()
    remaining = quantity
    for lot in lots:
        take = min(remaining,lot['available'])
        db.execute("INSERT INTO retail.reservations(order_id,batch_id,quantity) VALUES (%s,%s,%s)",
                   (order_id,lot['id'],take))
        db.execute("""INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor,order_id)
            VALUES (%s,%s,'reserve',%s,%s,'customer',%s)""",
            (product_id,lot['id'],-take,f"{order_id}:{lot['id']}",order_id))
        remaining -= take
        if not remaining:
            break
    if remaining:
        raise HTTPException(409,"Lô đủ điều kiện bán không còn đủ số lượng")


def close_hold(db, order, target, actor):
    if order['status'] != 'reserved':
        return {'id':order['id'],'status':order['status']}
    db.execute("SELECT set_config('retailops.actor',%s,true)",(actor,))
    lots = db.execute("""SELECT r.*,b.product_id FROM retail.reservations r JOIN retail.batches b ON b.id=r.batch_id
        WHERE r.order_id=%s AND r.state='held' ORDER BY b.product_id,r.batch_id""",(order['id'],)).fetchall()
    for product_id in sorted({lot['product_id'] for lot in lots}):
        locked_product(db,product_id)
    if target == 'confirmed' and db.execute("""SELECT 1 FROM retail.reservations r
        JOIN retail.batches b ON b.id=r.batch_id JOIN retail.products p ON p.id=b.product_id
        WHERE r.order_id=%s AND r.state='held' AND (b.status<>'active'
        OR b.expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
        OR (p.expiry_required AND b.expires_on IS NULL)) LIMIT 1""",(order['id'],)).fetchone():
        raise HTTPException(409,'Lô giữ hàng không còn đủ điều kiện xuất; hủy và kiểm tra lô')
    for lot in lots:
        db.execute("""INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor,order_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",(lot['product_id'],lot['batch_id'],
            'sale' if target=='confirmed' else 'release',-lot['quantity'] if target=='confirmed' else lot['quantity'],
            f"{order['id']}:{lot['batch_id']}",actor,order['id']))
    db.execute("UPDATE retail.reservations SET state=%s WHERE order_id=%s AND state='held'",
               ('consumed' if target=='confirmed' else 'released',order['id']))
    db.execute("UPDATE retail.orders SET status=%s WHERE id=%s",(target,order['id']))
    record_audit(db,actor,'hold_'+target,detail=str(order['id']))
    return {'id':order['id'],'status':target}


def expire_holds(db, limit=100):
    count = 0
    # One order per transaction avoids acquiring products in different order across orders.
    for _ in range(limit):
        with db.transaction():
            row = db.execute("""SELECT id,status FROM retail.orders WHERE status='reserved' AND expires_at<=now()
                ORDER BY expires_at,id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if not row:
                break
            close_hold(db,row,'expired','inventory-expiration')
            count += 1
    return {'expired':count}


def legacy_receipt(db, product_id, quantity, evidence, actor):
    product = locked_product(db,product_id)
    if product['expiry_required']:
        raise HTTPException(409,"SKU yêu cầu hạn dùng: nhận qua PO và phiếu nhận có lô/hạn")
    if db.execute("SELECT 1 FROM retail.stock_movements WHERE product_id=%s AND kind='receipt' AND evidence=%s",
                  (product_id,evidence)).fetchone():
        raise HTTPException(409,"Chứng từ nhập này đã được ghi cho SKU")
    batch = db.execute("""INSERT INTO retail.batches(product_id,supplier_lot,source_evidence)
        VALUES (%s,'unclassified',%s) RETURNING id""",(product_id,evidence)).fetchone()
    row = db.execute("""INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor)
        VALUES (%s,%s,'receipt',%s,%s,%s) RETURNING id""",(product_id,batch['id'],quantity,evidence,actor)).fetchone()
    record_audit(db,actor,'stock_receipt',product_id,product['current_version'],str(row['id']))
    return row


def expiration_tick():
    with connect() as db:
        db.autocommit = True
        db.row_factory = dict_row
        db.execute("SET statement_timeout='10s'")
        return expire_holds(db)


async def expiration_worker(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(expiration_tick)
        except Exception:
            logging.getLogger(__name__).warning("Inventory hold expiration failed; retry in 30s")
        try:
            await asyncio.wait_for(stop.wait(),timeout=30)
        except TimeoutError:
            pass
