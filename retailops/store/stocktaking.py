"""Versioned stocktaking; a stale physical snapshot must be recounted."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import UniqueViolation
from pydantic import Field

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, SKU, Text, Limit, Offset, locked_product, record_audit
from retailops.store.inventory import page, required, Version

router = APIRouter(prefix='/api/v1/store/staff/inventory/stocktakes',tags=['stocktaking'])


class CreateStocktake(Input):
    code: SKU
    batches: list[UUID] = Field(min_length=1,max_length=100)


class CountLine(Input):
    batch_id: UUID
    counted: int = Field(strict=True,ge=0,le=1000000)
    reason: Text


class Counts(Input):
    version: int = Field(ge=1)
    items: list[CountLine] = Field(min_length=1,max_length=100)


def detail(db, stocktake_id):
    row = required(db,'SELECT * FROM retail.stocktakes WHERE id=%s',(stocktake_id,))
    row['items'] = db.execute("""SELECT i.*,b.supplier_lot,p.sku,b.on_hand AS current_quantity,
        b.version AS current_batch_version,i.counted-i.system_quantity AS difference
        FROM retail.stocktake_items i JOIN retail.batches b ON b.id=i.batch_id
        JOIN retail.products p ON p.id=b.product_id WHERE stocktake_id=%s ORDER BY p.sku,b.id""",(stocktake_id,)).fetchall()
    return row


@router.get('')
def list_stocktakes(db: DB, role: Staff, q: str = Query(default='',max_length=100),limit: Limit = 20,offset: Offset = 0):
    return page(db.execute("""SELECT * FROM retail.stocktakes WHERE code ILIKE %s
        ORDER BY created_at DESC,id LIMIT %s OFFSET %s""",('%'+q+'%',limit+1,offset)).fetchall(),limit)


@router.get('/{stocktake_id}')
def get_stocktake(stocktake_id: UUID, db: DB, role: Staff):
    return detail(db,stocktake_id)


@router.post('',status_code=201)
def create_stocktake(body: CreateStocktake, db: DB, role: Staff):
    if len(set(body.batches))!=len(body.batches):
        raise HTTPException(422,'Lô bị trùng')
    try:
        with db.transaction():
            lots = db.execute('SELECT * FROM retail.batches WHERE id=ANY(%s) ORDER BY product_id,id',(body.batches,)).fetchall()
            if len(lots)!=len(body.batches):
                raise HTTPException(404,'Lô kiểm kê không tồn tại')
            for pid in sorted({l['product_id'] for l in lots}): locked_product(db,pid)
            lots = db.execute('SELECT * FROM retail.batches WHERE id=ANY(%s) ORDER BY product_id,id FOR UPDATE',(body.batches,)).fetchall()
            row = db.execute('INSERT INTO retail.stocktakes(code,created_by) VALUES (%s,%s) RETURNING id',(body.code,role)).fetchone()
            for lot in lots:
                db.execute('INSERT INTO retail.stocktake_items(stocktake_id,batch_id,system_quantity,batch_version) VALUES (%s,%s,%s,%s)',
                           (row['id'],lot['id'],lot['on_hand'],lot['version']))
            record_audit(db,role,'stocktake_created',detail=str(row['id']))
        return detail(db,row['id'])
    except UniqueViolation:
        raise HTTPException(409,'Mã kiểm kê đã tồn tại') from None


@router.put('/{stocktake_id}/counts')
def count_stock(stocktake_id: UUID, body: Counts, db: DB, role: Staff):
    if len({i.batch_id for i in body.items})!=len(body.items):
        raise HTTPException(422,'Dòng đếm bị trùng')
    with db.transaction():
        row = required(db,'SELECT * FROM retail.stocktakes WHERE id=%s FOR UPDATE',(stocktake_id,))
        if row['state']!='draft' or row['version']!=body.version:
            raise HTTPException(409,'Chỉ ghi đếm vào phiên nháp hiện hành')
        for item in body.items:
            result = db.execute('UPDATE retail.stocktake_items SET counted=%s,reason=%s WHERE stocktake_id=%s AND batch_id=%s RETURNING batch_id',
                                (item.counted,item.reason,stocktake_id,item.batch_id)).fetchone()
            if not result: raise HTTPException(404,'Lô không thuộc phiên kiểm kê')
        db.execute('UPDATE retail.stocktakes SET version=version+1 WHERE id=%s',(stocktake_id,))
        record_audit(db,role,'stocktake_counted',detail=str(stocktake_id))
    return detail(db,stocktake_id)


@router.post('/{stocktake_id}/actions/{action}')
def review_stocktake(stocktake_id: UUID, action: Literal['submit','approve','reject'], body: Version, db: DB, role: Staff):
    with db.transaction():
        row = required(db,'SELECT * FROM retail.stocktakes WHERE id=%s FOR UPDATE',(stocktake_id,))
        if row['version']!=body.version or row['state']!=('draft' if action=='submit' else 'submitted'):
            raise HTTPException(409,'Trạng thái hoặc phiên bản kiểm kê đã thay đổi')
        items = detail(db,stocktake_id)['items']
        if any(i['counted'] is None for i in items):
            raise HTTPException(422,'Cần số đếm và lý do cho mọi dòng')
        if action=='reject' and not body.reason:
            raise HTTPException(422,'Cần lý do từ chối')
        if action=='approve':
            ids=[i['batch_id'] for i in items]
            lots=db.execute('SELECT * FROM retail.batches WHERE id=ANY(%s) ORDER BY product_id,id',(ids,)).fetchall()
            for pid in sorted({l['product_id'] for l in lots}): locked_product(db,pid)
            lots={str(l['id']):l for l in db.execute('SELECT * FROM retail.batches WHERE id=ANY(%s) ORDER BY product_id,id FOR UPDATE',(ids,)).fetchall()}
            for item in items:
                lot=lots[str(item['batch_id'])]
                if lot['version']!=item['batch_version']:
                    raise HTTPException(409,'Tồn đã phát sinh sau mốc kiểm kê; từ chối phiên và tạo phiên đếm mới')
                if item['counted']<lot['reserved']:
                    raise HTTPException(409,'Số đếm nhỏ hơn lượng đang giữ; xử lý giữ hàng trước')
                difference=item['counted']-item['system_quantity']
                if difference:
                    db.execute("""INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor)
                        VALUES (%s,%s,'adjustment',%s,%s,%s)""",
                        (lot['product_id'],lot['id'],difference,f'{stocktake_id}:{lot["id"]}',role))
        target={'submit':'submitted','approve':'approved','reject':'rejected'}[action]
        db.execute('UPDATE retail.stocktakes SET state=%s,version=version+1,approved_by=%s WHERE id=%s',
                   (target,role if action=='approve' else None,stocktake_id))
        record_audit(db,role,'stocktake_'+target,detail=f'{stocktake_id};{body.reason or ""}')
    return detail(db,stocktake_id)
