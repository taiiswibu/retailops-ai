from uuid import uuid4
import asyncio
from datetime import date, timedelta
from psycopg.rows import dict_row
from pathlib import Path
from psycopg.errors import CheckViolation

import pytest

from test_load import database, pytestmark
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_operating_catalog import operating, client, SOURCE, ITEM

ROOT = "/api/v1/store/staff/inventory/"


@pytest.mark.anyio
async def test_supplier_crud_permissions_and_evidence(operating):
    async with client() as c:
        assert (await c.get(ROOT+"suppliers")).status_code == 401
        assert (await c.post(ROOT+"suppliers",headers=SERVICE,json={"code":"TEST","name":"TEST only"})).status_code == 403
        payload = {"code":"TEST","name":"TEST nhà cung cấp","contact":"test@example.invalid"}
        r = await c.post(ROOT+"suppliers",headers=ADMIN,json=payload)
        assert r.status_code == 201, r.text
        supplier = r.json()
        assert (await c.post(ROOT+"suppliers",headers=ADMIN,json=payload)).status_code == 409
        assert len((await c.get(ROOT+"suppliers?q=TEST&active=true&limit=1",headers=MANAGER)).json()["items"]) == 1
        changed = await c.put(ROOT+f"suppliers/{supplier['id']}",headers=MANAGER,json={**payload,"active":False})
        assert changed.json()["version"] == 2
        assert (await c.put(ROOT+f"suppliers/{supplier['id']}",headers=MANAGER,json=payload)).status_code == 409
        assert not (await c.get(ROOT+"suppliers?active=true",headers=ADMIN)).json()["items"]
        await c.post("/api/v1/store/staff/import",headers=ADMIN,json={"source":SOURCE,"items":[ITEM]})
        product = (await c.get("/api/v1/store/staff/products",headers=ADMIN)).json()["items"][0]
        link = {"product_id":product["id"],"evidence":"TEST confirmed supplier contract"}
        assert (await c.post(ROOT+f"suppliers/{supplier['id']}/products",headers=ADMIN,json=link)).status_code == 409
        await c.put(ROOT+f"suppliers/{supplier['id']}",headers=ADMIN,json={**payload,"expected_version":2})
        assert (await c.post(ROOT+f"suppliers/{supplier['id']}/products",headers=ADMIN,json=link)).status_code == 200
        d = (await c.get(ROOT+f"suppliers/{supplier['id']}",headers=ADMIN)).json()
        assert len(d["products"]) == 1 and len(d["audit"]) >= 3
        assert (await c.get(ROOT+f"suppliers/{uuid4()}",headers=ADMIN)).status_code == 404


async def setup_purchase(c, quantity=10, expiry=True):
    assert (await c.post('/api/v1/store/staff/import',headers=ADMIN,json={'source':SOURCE,'items':[ITEM]})).status_code == 201
    p = (await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items'][0]
    pid = p['id']
    assert (await c.post(f'/api/v1/store/staff/products/{pid}/publish',headers=ADMIN,json={'version':1,'evidence':'TEST verified catalog'})).status_code == 200
    assert (await c.post(f'/api/v1/store/staff/products/{pid}/price',headers=ADMIN,json={'version':1,'amount_vnd':15000,'evidence':'TEST price approval'})).status_code == 201
    policy = {'expiry_required':expiry,'stock_unit':'pack','minimum_stock':3,'evidence':'TEST product label'}
    assert (await c.put(ROOT+f'products/{pid}/policy',headers=ADMIN,json=policy)).status_code == 200
    s = (await c.post(ROOT+'suppliers',headers=ADMIN,json={'code':'TEST-SUP','name':'TEST supplier only'})).json()
    assert (await c.post(ROOT+f"suppliers/{s['id']}/products",headers=ADMIN,json={'product_id':pid,'evidence':'TEST contract'})).status_code == 200
    r = await c.post(ROOT+'purchases',headers=ADMIN,json={'code':'TEST-PO','supplier_id':s['id'],'document':'TEST purchase agreement',
        'items':[{'product_id':pid,'ordered':quantity,'unit_cost_vnd':10000}]})
    assert r.status_code == 201,r.text
    return pid,r.json()


def receipt_body(po, quantity=2, days=10):
    return {'key':str(uuid4()),'document':'TEST goods receipt only','items':[{'purchase_item_id':po['items'][0]['id'],
        'received':quantity,'accepted':quantity,'rejected':0,'supplier_lot':f'TEST-LOT-{days}',
        'expires_on':(date.today()+timedelta(days=days)).isoformat(),'unit_cost_vnd':10000}]}


async def approve_po(c, po):
    for action in ('submit','approve'):
        r = await c.post(ROOT+f"purchases/{po['id']}/actions/{action}",headers=ADMIN,json={'version':po['version']})
        assert r.status_code == 200,r.text
        po = r.json()
    return po


@pytest.mark.anyio
async def test_purchase_receipt_idempotency_validation_and_reconciliation(operating):
    async with client() as c:
        pid,po = await setup_purchase(c)
        base = ROOT+f"purchases/{po['id']}"
        assert (await c.post(base+'/actions/approve',headers=ADMIN,json={'version':1})).status_code == 409
        response = await c.post(base+'/receipts',headers=ADMIN,json=receipt_body(po))
        assert response.status_code == 409,response.text
        po = await approve_po(c,po)
        assert (await c.get(ROOT+'balances',headers=ADMIN)).json()['items'][0]['on_hand'] == 0
        missing = receipt_body(po); missing['items'][0]['expires_on'] = None
        assert (await c.post(base+'/receipts',headers=ADMIN,json=missing)).status_code == 422
        assert (await c.post(base+'/receipts',headers=ADMIN,json=receipt_body(po,11))).status_code == 409
        wrong_price = receipt_body(po); wrong_price['items'][0]['unit_cost_vnd']=1
        assert (await c.post(base+'/receipts',headers=ADMIN,json=wrong_price)).status_code == 409
        invalid_sum = receipt_body(po); invalid_sum['items'][0]['rejected']=1
        assert (await c.post(base+'/receipts',headers=ADMIN,json=invalid_sum)).status_code == 422
        assert (await c.get(ROOT+'receipts',headers=ADMIN)).json()['items'] == []
        body = receipt_body(po,4)
        a,b = await asyncio.gather(c.post(base+'/receipts',headers=ADMIN,json=body),c.post(base+'/receipts',headers=ADMIN,json=body))
        assert a.status_code == b.status_code == 201,(a.text,b.text)
        assert a.json()['id'] == b.json()['id']
        assert (await c.post(base+'/receipts',headers=ADMIN,json={**body,'document':'DIFFERENT'})).status_code == 409
        partial = (await c.get(base,headers=ADMIN)).json()
        assert partial['status'] == 'partially_received' and partial['items'][0]['received']==4
        assert (await c.post(base+'/actions/cancel',headers=ADMIN,json={'version':partial['version'],'reason':'TEST cancel'})).status_code == 409
        assert (await c.post(base+'/receipts',headers=ADMIN,json=receipt_body(po,6,20))).status_code == 201
        assert (await c.get(base,headers=ADMIN)).json()['status'] == 'received'
        balance = (await c.get(ROOT+'balances',headers=ADMIN)).json()['items'][0]
        assert (balance['on_hand'],balance['reserved'],balance['available'],balance['sellable']) == (10,0,10,10)
        assert balance['verified_value_vnd']==100000
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json() == []
        assert len((await c.get(ROOT+'batches?state=near',headers=ADMIN)).json()['items']) == 1
        assert len((await c.get(ROOT+'receipts',headers=ADMIN)).json()['items']) == 2
        detail = (await c.get(ROOT+f"receipts/{a.json()['id']}",headers=ADMIN)).json()
        assert detail['items'][0]['accepted']==4 and detail['items'][0]['unit_cost_vnd']==10000
        assert (await c.post(f'/api/v1/store/staff/products/{pid}/receipt',headers=ADMIN,json={'quantity':1,'evidence':'TEST legacy bypass'})).status_code == 409


@pytest.mark.anyio
async def test_fefo_concurrent_checkout_cancel_expiration(operating):
    async with client() as c, client() as a, client() as b:
        pid,po = await setup_purchase(c,4)
        po = await approve_po(c,po)
        base = ROOT+f"purchases/{po['id']}/receipts"
        for days in (30,5):
            r = await c.post(base,headers=ADMIN,json=receipt_body(po,2,days))
            assert r.status_code == 201,r.text
        for i,buyer in enumerate((a,b)):
            assert (await buyer.post('/api/v1/store/register',json={'email':f'test-{i}@example.invalid','password':'TEST-password-only'})).status_code == 201
        payload = {'key':str(uuid4()),'items':[{'product_id':pid,'quantity':3}]}
        results = await asyncio.gather(a.post('/api/v1/store/orders',json=payload),b.post('/api/v1/store/orders',json={**payload,'key':str(uuid4())}))
        assert sorted(r.status_code for r in results)==[201,409]
        winner = a if results[0].status_code==201 else b
        won = next(r.json() for r in results if r.status_code==201)
        with operating() as db:
            db.row_factory=dict_row
            allocations = db.execute('SELECT r.quantity,b.supplier_lot FROM retail.reservations r JOIN retail.batches b ON b.id=r.batch_id WHERE r.order_id=%s ORDER BY b.expires_on',(won['id'],)).fetchall()
            assert [r['quantity'] for r in allocations]==[2,1]
            db.execute("UPDATE retail.orders SET expires_at=now()-interval '1 second' WHERE id=%s",(won['id'],))
        cancel,expired = await asyncio.gather(winner.post(f"/api/v1/store/orders/{won['id']}/cancel"),c.post(ROOT+'expire',headers=ADMIN,json={}))
        assert cancel.status_code == expired.status_code == 200
        assert (await c.post(ROOT+'expire',headers=ADMIN,json={})).json()['expired']==0
        bal = (await c.get(ROOT+'balances',headers=ADMIN)).json()['items'][0]
        assert (bal['on_hand'],bal['reserved'],bal['available'])==(4,0,4)
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
        # Retry checkout against the same customer/key returns the same order, including terminal state.
        same = await winner.post('/api/v1/store/orders',json=payload) if winner is a else None
        if same: assert same.json()['id']==won['id']
        # Expired physical stock remains in on-hand, but never enters public sellable stock.
        with operating() as db:
            db.execute("UPDATE retail.batches SET expires_on=current_date-1 WHERE product_id=%s",(pid,))
        assert (await winner.post('/api/v1/store/orders',json={**payload,'key':str(uuid4())})).status_code==409
        bal = (await c.get(ROOT+'balances',headers=ADMIN)).json()['items'][0]
        assert bal['available']==4 and bal['sellable']==0
        assert len((await c.get(ROOT+'batches?state=expired',headers=ADMIN)).json()['items'])==2


@pytest.mark.anyio
async def test_expiration_dispatch_race_and_terminal_states(operating, monkeypatch):
    async with client() as c, client() as buyer:
        pid,po = await setup_purchase(c,3)
        await approve_po(c,po)
        assert (await c.post(ROOT+f"purchases/{po['id']}/receipts",headers=ADMIN,json=receipt_body(po,3))).status_code==201
        await buyer.post('/api/v1/store/register',json={'email':'expiry-test@example.invalid','password':'TEST-password-only'})
        payload = {'key':str(uuid4()),'items':[{'product_id':pid,'quantity':1}]}
        order = (await buyer.post('/api/v1/store/orders',json=payload)).json()
        with operating() as db:
            db.execute("UPDATE retail.orders SET expires_at=now()-interval '1 second' WHERE id=%s",(order['id'],))
        r = await c.post(ROOT+'expire',headers=ADMIN,json={})
        assert r.json()=={'expired':1}
        assert (await c.post(ROOT+f"holds/{order['id']}/confirm",headers=ADMIN,json={'evidence':'TEST dispatch'})).status_code==409
        assert (await buyer.post('/api/v1/store/orders',json=payload)).json()['status']=='expired'
        order = (await buyer.post('/api/v1/store/orders',json={**payload,'key':str(uuid4())})).json()
        confirmed,cancelled = await asyncio.gather(c.post(ROOT+f"holds/{order['id']}/confirm",headers=ADMIN,json={'evidence':'TEST dispatch'}),buyer.post(f"/api/v1/store/orders/{order['id']}/cancel"))
        assert cancelled.status_code==200 and confirmed.status_code in (200,409)
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
        # A fresh confirmation consumes on-hand and reserved exactly once.
        order = (await buyer.post('/api/v1/store/orders',json={**payload,'key':str(uuid4())})).json()
        for _ in range(2):
            assert (await c.post(ROOT+f"holds/{order['id']}/confirm",headers=MANAGER,json={'evidence':'TEST dispatch'})).json()['status']=='confirmed'
        balance = (await c.get(ROOT+'balances',headers=ADMIN)).json()['items'][0]
        assert balance['reserved']==0 and balance['available'] in (1,2)
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
        monkeypatch.delenv('RETAILOPS_ALLOW_UNCLASSIFIED_RECEIPT',raising=False)
        assert (await c.post(f'/api/v1/store/staff/products/{pid}/receipt',headers=ADMIN,json={'quantity':1,'evidence':'TEST bypass'})).status_code==409


def test_upgrade_signed_ledger_and_transaction_rollback(database):
    with database() as db:
        db.row_factory=dict_row
        db.execute('DROP SCHEMA retail CASCADE')  # Isolated randomly named fixture database only.
        root=Path(__file__).resolve().parents[1]/'sql'
        for name in ('007_retail_catalog.sql','008_admin_portal.sql','009_suppliers.sql'):
            db.execute((root/name).read_text(encoding='utf-8'))
        product=db.execute("INSERT INTO retail.products(sku) VALUES ('TEST-LEGACY') RETURNING id").fetchone()['id']
        customer=db.execute("INSERT INTO retail.customers(email,password_salt,password_hash) VALUES ('test@example.invalid','test','test') RETURNING id").fetchone()['id']
        live=db.execute("INSERT INTO retail.orders(customer_id,checkout_key,fingerprint,total_vnd) VALUES (%s,%s,'TEST',10000) RETURNING id",(customer,uuid4())).fetchone()['id']
        db.execute("INSERT INTO retail.order_items(order_id,product_id,sku,name,price_vnd,quantity) VALUES (%s,%s,'TEST-LEGACY','TEST',10000,3)",(live,product))
        db.execute("INSERT INTO retail.stock_movements(product_id,kind,quantity,evidence,actor) VALUES (%s,'receipt',10,'TEST-receipt','test')",(product,))
        db.execute("INSERT INTO retail.stock_movements(product_id,kind,quantity,evidence,actor,order_id) VALUES (%s,'reserve',-3,'TEST-hold','test',%s)",(product,live))
        with pytest.raises(RuntimeError):
            with db.transaction():
                db.execute((root/'010_inventory.sql').read_text(encoding='utf-8'))
                raise RuntimeError('TEST interrupted upgrade')
        assert db.execute("SELECT to_regclass('retail.batches') AS name").fetchone()['name'] is None
        for _ in range(2): db.execute((root/'010_inventory.sql').read_text(encoding='utf-8'))
        row=db.execute('SELECT * FROM retail.inventory_balances').fetchone()
        assert (row['on_hand'],row['reserved'],row['available'],row['sellable'])==(10,3,7,7)
        assert row['verified_value_vnd'] is None and row['uncosted_quantity']==10
        assert db.execute('SELECT count(*) AS n FROM retail.stock_movements').fetchone()['n']==2
        assert db.execute('SELECT quantity FROM retail.reservations').fetchone()['quantity']==3
        with pytest.raises(CheckViolation),db.transaction():
            db.execute('UPDATE retail.batches SET on_hand=100')
        with pytest.raises(CheckViolation),db.transaction():
            db.execute('UPDATE retail.stock_movements SET quantity=1')
