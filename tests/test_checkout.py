import asyncio
from uuid import uuid4
import pytest
from psycopg.rows import dict_row
from test_load import database,pytestmark
from test_commerce import sandbox,ADMIN,MANAGER,SERVICE
from test_operating_catalog import operating,client,ITEM
from test_inventory import setup_purchase,approve_po,receipt_body,ROOT

ADDRESS={'recipient':'TEST Người nhận','phone':'0900000000','address_line':'TEST 123 đường thử nghiệm','locality':'TEST Thành phố'}


async def stock(c,monkeypatch,units=3):
    # Metadata from the licensed operational reference; prices/stock/docs are TEST only.
    for k,v in {'name':'BASILICO','name_vi':'Xốt cà chua húng quế Basilico','brand':'Barilla','package':'400 g',
                'source_item_url':'https://world.openfoodfacts.org/product/8076809513739'}.items():monkeypatch.setitem(ITEM,k,v)
    pid,po=await setup_purchase(c,units)
    po=await approve_po(c,po)
    assert (await c.post(ROOT+f"purchases/{po['id']}/receipts",headers=ADMIN,json=receipt_body(po,units))).status_code==201
    return pid


async def customer(c,email):
    assert (await c.post('/api/v1/store/register',json={'email':email,'password':'checkout-test-password'})).status_code==201


@pytest.mark.anyio
async def test_address_snapshot_quote_ownership_and_staff_lifecycle(operating,monkeypatch):
    async with client() as c,client() as other:
        pid=await stock(c,monkeypatch)
        await customer(c,'checkout@example.invalid');await customer(other,'other-checkout@example.invalid')
        a=(await c.post('/api/v1/store/addresses',json=ADDRESS)).json()
        assert (await other.put('/api/v1/store/addresses/'+a['id'],json=ADDRESS)).status_code==404
        payload={'key':str(uuid4()),'items':[{'product_id':pid,'quantity':1}],'address_id':a['id'],'fulfillment':'delivery','expected_total_vnd':15000}
        assert (await other.post('/api/v1/store/orders',json=payload)).status_code==404
        order=await c.post('/api/v1/store/orders',json=payload);assert order.status_code==201,order.text
        oid=order.json()['id'];path='/api/v1/store/orders/'+oid
        own = (await c.get('/api/v1/store/orders')).json()
        assert own[0]['id'] == oid and own[0]['created_at']
        assert own[0]['items'] == [{'name': 'Xốt cà chua húng quế Basilico', 'quantity': 1}]
        assert (await other.get('/api/v1/store/orders')).json() == []
        short_code = oid[:13].upper()
        matching = (await c.get('/api/v1/store/staff/order-management', headers=ADMIN, params={'q': short_code})).json()
        assert [row['id'] for row in matching] == [oid]
        assert (await c.post('/api/v1/store/orders',json=payload)).json()['id']==oid
        assert (await c.post('/api/v1/store/orders',json={**payload,'fulfillment':'pickup'})).status_code==409
        assert (await other.get(path)).status_code==404
        assert (await other.post(path+'/payment')).status_code==404
        assert (await c.post(path+'/payment')).status_code==503
        assert (await c.put('/api/v1/store/addresses/'+a['id'],json={**ADDRESS,'recipient':'TEST Changed'})).status_code==200
        assert (await c.delete('/api/v1/store/addresses/'+a['id'])).status_code==204
        detail=(await c.get(path)).json();assert detail['recipient']==ADDRESS
        admin='/api/v1/store/staff/order-management/'+oid
        assert (await c.get(admin,headers=SERVICE)).status_code==403
        async def act(action,body=None,code=200):
            d=(await c.get(path)).json()
            r=await c.post(admin+'/'+action,headers=MANAGER,json={'version':d['version'],'evidence':'TEST staff processing',**(body or {})})
            assert r.status_code==code,r.text
            return r
        await act('shipping',code=409)
        await act('confirmed',code=409)
        await act('quote',{'shipping_fee_vnd':20000})
        d=(await c.get(path)).json()
        assert (await c.post(path+'/accept-fee',json={'version':d['version'],'evidence':'TEST customer approves'})).status_code==200
        await act('confirmed');await act('preparing');await act('shipping');await act('completed')
        assert (await c.post(path+'/cancel')).status_code==409
        d=(await c.get(path)).json()
        assert (d['order_state'],d['payment_state'],d['shipping_state'])==('completed','unpaid','delivered')
        assert any(e['actor'].startswith('staff:') for e in d['events'])
        assert len((await c.get('/api/v1/store/staff/order-management?state=completed&q=checkout',headers=ADMIN)).json())==1
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]


@pytest.mark.anyio
async def test_concurrent_duplicate_price_refresh_and_expiry(operating,monkeypatch):
    async with client() as c,client() as other:
        pid=await stock(c,monkeypatch,1)
        await customer(c,'race-checkout@example.invalid');await customer(other,'race-other@example.invalid')
        body={'key':str(uuid4()),'items':[{'product_id':pid,'quantity':1}],'recipient':ADDRESS,'expected_total_vnd':1}
        assert (await c.post('/api/v1/store/orders',json=body)).status_code==409
        body['expected_total_vnd']=15000
        a,b=await asyncio.gather(c.post('/api/v1/store/orders',json=body),c.post('/api/v1/store/orders',json=body))
        assert a.status_code==b.status_code==201 and a.json()['id']==b.json()['id']
        assert (await other.post('/api/v1/store/orders',json={**body,'key':str(uuid4())})).status_code==409
        oid=a.json()['id']
        with operating() as db:
            db.execute("UPDATE retail.orders SET expires_at=now()-interval '1 second' WHERE id=%s",(oid,))
        r=await c.post('/api/v1/store/staff/order-management/'+oid+'/confirmed',headers=ADMIN,json={'version':1,'evidence':'TEST late confirm'})
        assert r.status_code==200 and r.json()['order_state']=='expired'
        assert (await other.post('/api/v1/store/orders',json={**body,'key':str(uuid4())})).status_code==201
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]


@pytest.mark.anyio
async def test_public_catalog_prioritizes_buyable_across_pages(operating, monkeypatch):
    from test_operating_catalog import SOURCE
    async with client() as c:
        pid = await stock(c, monkeypatch)
        unavailable = {**ITEM, 'sku': 'AAA-UNAVAILABLE', 'barcode': None, 'name': 'Unavailable fixture'}
        assert (await c.post('/api/v1/store/staff/import', headers=MANAGER,
                             json={'source': SOURCE, 'items': [unavailable]})).status_code == 201
        draft = (await c.get('/api/v1/store/staff/products?q=AAA-UNAVAILABLE', headers=MANAGER)).json()['items'][0]
        assert (await c.post('/api/v1/store/staff/release', headers=MANAGER, json={
            'items': [{'id': draft['id'], 'version': 1}], 'evidence': 'TEST release without stock'})).status_code == 200
        first = (await c.get('/api/v1/store/products?limit=1')).json()
        assert first['items'][0]['id'] == pid and first['items'][0]['can_order'] and first['has_more']
        second = (await c.get('/api/v1/store/products?limit=1&offset=1')).json()
        assert second['items'][0]['id'] == draft['id'] and not second['items'][0]['can_order']
        exact = (await c.get('/api/v1/store/products?q=AAA-UNAVAILABLE')).json()
        assert exact['items'][0]['id'] == draft['id']
