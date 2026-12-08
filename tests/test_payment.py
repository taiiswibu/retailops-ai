"""Real PostgreSQL transactions; provider transport is explicitly mocked."""
import asyncio
import hashlib
import hmac
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
import requests
from fastapi import HTTPException
from psycopg.rows import dict_row

from test_load import database, pytestmark
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_operating_catalog import operating, client
from test_checkout import stock, customer, ADDRESS
from test_inventory import ROOT
from retailops.store.payment import VnpaySandbox, QUERY_REQUEST, QUERY_RESPONSE, configured_provider, UnavailableProvider

BASE='/api/v1/store/'


def merchant(monkeypatch):
    for key,value in {'SANDBOX':'1','TMN_CODE':'TESTONLY','HASH_SECRET':'fixture-secret-only',
                      'RETURN_URL':'https://merchant.example/return','IPN_URL':'https://merchant.example/ipn'}.items():
        monkeypatch.setenv('RETAILOPS_TEST_VNPAY_'+key,value)
    return configured_provider()


async def order(c,pid,method='cod',fulfillment='pickup'):
    body={'key':str(uuid4()),'items':[{'product_id':pid,'quantity':1}],'recipient':ADDRESS,
          'expected_total_vnd':15000,'payment_method':method,'fulfillment':fulfillment}
    r=await c.post(BASE+'orders',json=body);assert r.status_code==201,r.text
    oid=r.json()['id']
    return (await c.get(BASE+'orders/'+oid)).json()


async def move(c,o,state):
    r=await c.post(BASE+f"staff/order-management/{o['id']}/{state}",headers=MANAGER,
                   json={'version':o['version'],'evidence':'TEST documented handover'})
    assert r.status_code==200,r.text
    return r.json()


def notification(provider,aid,**changes):
    data={'vnp_TmnCode':provider.merchant,'vnp_TxnRef':aid.replace('-',''),'vnp_Amount':'1500000',
          'vnp_TransactionNo':'123456789','vnp_ResponseCode':'00','vnp_TransactionStatus':'00',**changes}
    return {**data,'vnp_SecureHash':provider.signature(data)}


@pytest.mark.anyio
async def test_cod_receipt_concurrency_permissions_totals_and_inventory(operating,monkeypatch):
    async with client() as c,client() as stranger:
        pid=await stock(c,monkeypatch,4);await customer(c,'cod@example.invalid')
        o=await order(c,pid);path=BASE+f"staff/payments/orders/{o['id']}/cod"
        body={'key':str(uuid4()),'version':o['version'],'amount_vnd':15000,'reference':'TEST-COD-001','evidence':'TEST signed cash receipt'}
        assert (await stranger.post(path,json=body)).status_code==401
        assert (await c.post(path,headers=SERVICE,json=body)).status_code==403
        assert (await c.post(path,headers=MANAGER,json=body)).status_code==409
        for state in ('confirmed','preparing','shipping','completed'):o=await move(c,o,state)
        assert o['payment_state']=='unpaid' and o['payments']==[]
        summary=(await c.get(BASE+'staff/payments/summary',headers=ADMIN)).json()
        assert summary['collected_vnd']==0 and summary['outstanding_vnd']==15000
        body['version']=o['version']
        assert (await c.post(path,headers=MANAGER,json={**body,'amount_vnd':14999})).status_code==409
        a,b=await asyncio.gather(c.post(path,headers=MANAGER,json=body),c.post(path,headers=MANAGER,json=body))
        assert a.status_code==b.status_code==200,(a.text,b.text)
        assert len(a.json()['payments'])==1 and a.json()['payment_state']=='paid' and a.json()['order_state']=='completed'
        assert a.json()['payments'][0]['actor'].startswith('staff:')
        assert (await c.post(path,headers=MANAGER,json={**body,'evidence':'changed evidence'})).status_code==409
        assert (await c.post(path,headers=MANAGER,json={**body,'key':str(uuid4())})).status_code==409
        summary=(await c.get(BASE+'staff/payments/summary',headers=ADMIN)).json()
        assert summary['collected_vnd']==15000 and summary['outstanding_vnd']==0
        cancelled=await order(c,pid)
        assert (await c.post(BASE+f"orders/{cancelled['id']}/cancel")).status_code==200
        assert (await c.post(BASE+f"orders/{cancelled['id']}/cancel")).status_code==200
        assert (await c.post(BASE+f"staff/payments/orders/{cancelled['id']}/cod",headers=ADMIN,json={**body,'key':str(uuid4()),'version':2})).status_code==409
        unknown_fee=await order(c,pid,fulfillment='delivery')
        summary=(await c.get(BASE+'staff/payments/summary',headers=ADMIN)).json()
        assert summary['awaiting_fee_orders']==1 and summary['outstanding_vnd']==0
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
        with operating() as db:
            assert db.execute('SELECT sum(amount_vnd),count(*) FROM retail.payment_receipts').fetchone()==(15000,1)


@pytest.mark.anyio
async def test_vnpay_signed_ipn_return_duplicate_failed_late_and_reconcile(operating,monkeypatch):
    provider=merchant(monkeypatch)
    async with client() as c,client() as other:
        pid=await stock(c,monkeypatch,8);await customer(c,'vnpay@example.invalid');await customer(other,'vnpay-other@example.invalid')
        o=await order(c,pid,'vnpay');path=BASE+f"orders/{o['id']}/payment"
        assert (await other.post(path)).status_code==404
        a,b=await asyncio.gather(c.post(path),c.post(path));assert a.status_code==b.status_code==200
        assert a.json()==b.json();aid=a.json()['attempt_id']
        args=parse_qs(urlparse(a.json()['payment_url']).query)
        assert args['vnp_Amount']==['1500000'] and args['vnp_CurrCode']==['VND'] and args['vnp_TxnRef']==[aid.replace('-','')]
        data=notification(provider,aid)
        assert (await c.get(BASE+'payments/vnpay/return',params=data)).json()['settled'] is False
        assert (await c.get(BASE+f"orders/{o['id']}")).json()['payment_state']=='pending'
        ipn=BASE+'payments/vnpay/ipn'
        assert (await c.get(ipn,params={**data,'vnp_Amount':'1'})).json()['RspCode']=='97'
        assert (await c.get(ipn,params=notification(provider,aid,vnp_Amount='100'))).json()['RspCode']=='04'
        assert (await c.get(ipn,params=notification(provider,aid,vnp_TransactionNo='0'))).json()['RspCode']=='99'
        assert (await c.get(ipn,params=notification(provider,uuid4().hex))).json()['RspCode']=='01'
        dup=list(data.items())+[('vnp_Amount','1500000')]
        assert (await c.get(ipn,params=dup)).json()['RspCode']=='97'
        assert (await c.get(ipn,params=notification(provider,aid,vnp_ResponseCode='24',vnp_TransactionStatus='02'))).json()['RspCode']=='00'
        assert (await c.get(BASE+f"orders/{o['id']}")).json()['payment_state']=='failed'
        assert (await c.post(path)).status_code==409
        a,b=await asyncio.gather(c.get(ipn,params=data),c.get(ipn,params=data))
        assert sorted([a.json()['RspCode'],b.json()['RspCode']])==['00','02']
        paid=(await c.get(BASE+f"orders/{o['id']}")).json()
        assert paid['order_state']=='held' and paid['payment_state']=='paid' and len(paid['payments'])==1
        assert (await c.get(ipn,params=notification(provider,aid,vnp_TransactionNo='987654'))).json()['RspCode']=='99'
        assert (await c.get(ipn,params=notification(provider,aid,vnp_ResponseCode='24',vnp_TransactionStatus='02'))).json()['RspCode']=='99'
        late=await order(c,pid,'vnpay');attempt=(await c.post(BASE+f"orders/{late['id']}/payment")).json()['attempt_id']
        await c.post(BASE+f"orders/{late['id']}/cancel")
        assert (await c.get(ipn,params=notification(provider,attempt))).json()['RspCode']=='99' # transaction already belongs to first order
        assert (await c.get(ipn,params=notification(provider,attempt,vnp_TransactionNo='222222'))).json()['RspCode']=='00'
        d=(await c.get(BASE+f"orders/{late['id']}")).json()
        assert d['order_state']=='cancelled' and d['payment_state']=='paid' and d['payments'][0]['review_required']
        q=await order(c,pid,'vnpay');qa=(await c.post(BASE+f"orders/{q['id']}/payment")).json()['attempt_id']
        reconcile=BASE+f"staff/payments/orders/{q['id']}/reconcile"
        assert (await c.post(reconcile,headers=SERVICE)).status_code==403
        result={'vnp_'+k:'' for k in QUERY_RESPONSE}
        result.update(vnp_ResponseId='fixture-response',vnp_Command='querydr',vnp_TmnCode=provider.merchant,
                      vnp_TxnRef=qa.replace('-',''),vnp_ResponseCode='00',vnp_Amount='1500000',vnp_TransactionStatus='00',vnp_TransactionNo='333333')
        result['vnp_SecureHash']=provider.sign('|'.join(['fixture-response','querydr','00','',provider.merchant,qa.replace('-',''),'1500000','','','333333','','00','','','']))
        class Response:
            def raise_for_status(self):pass
            def json(self):return result
        def transport(url,**kwargs):
            assert url=='https://sandbox.vnpayment.vn/merchant_webapi/api/transaction'
            body=kwargs['json'];assert body['vnp_SecureHash']==provider.sign('|'.join([body['vnp_RequestId'],'2.1.0','querydr',provider.merchant,qa.replace('-',''),body['vnp_TransactionDate'],body['vnp_CreateDate'],'127.0.0.1','Doi soat '+qa.replace('-','')]))
            assert kwargs['timeout']==15 and kwargs['allow_redirects'] is False
            return Response()
        monkeypatch.setattr(requests,'post',transport)
        assert (await c.post(reconcile,headers=ADMIN)).json()['payment_state']=='paid'
        assert (await c.post(reconcile,headers=ADMIN)).status_code==200
        result['vnp_Amount']='1'
        assert (await c.post(reconcile,headers=ADMIN)).status_code==502
        def timeout(*args,**kwargs):raise requests.Timeout()
        monkeypatch.setattr(requests,'post',timeout)
        assert (await c.post(reconcile,headers=ADMIN)).status_code==502
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
        summary=(await c.get(BASE+'staff/payments/summary',headers=ADMIN)).json()
        assert summary['collected_vnd']==45000 and summary['review_required']==1


def test_encoding_signature_and_demo_configuration_isolation(monkeypatch):
    p=VnpaySandbox('TESTONLY','fixture-secret-only','https://merchant.example/return')
    payload={'vnp_OrderInfo':'Thanh toan A + B','vnp_Amount':'1500000','vnp_TmnCode':'TESTONLY'}
    canonical='vnp_Amount=1500000&vnp_OrderInfo=Thanh+toan+A+%2B+B&vnp_TmnCode=TESTONLY'
    expected=hmac.new(b'fixture-secret-only',canonical.encode(),hashlib.sha512).hexdigest()
    assert p.signature(payload)==expected
    assert p.verify_notification({**payload,'vnp_SecureHash':expected})['vnp_Amount']=='1500000'
    merchant(monkeypatch);monkeypatch.setenv('RETAILOPS_DEMO','1')
    assert isinstance(configured_provider(),UnavailableProvider)


def test_live_never_enables_sandbox_even_with_merchant_in_environment(monkeypatch):
    merchant(monkeypatch)
    monkeypatch.setenv('PGDATABASE','retailops')
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    assert isinstance(configured_provider(),UnavailableProvider)


@pytest.mark.anyio
async def test_fee_snapshot_cod_reference_reuse_and_csrf(operating,monkeypatch):
    async with client() as c:
        pid=await stock(c,monkeypatch,3);await customer(c,'fee-cod@example.invalid')
        for index in range(2):
            o=await order(c,pid,fulfillment='delivery')
            quote=await c.post(BASE+f"staff/order-management/{o['id']}/quote",headers=MANAGER,
                               json={'version':o['version'],'shipping_fee_vnd':20000,'evidence':'TEST shipping quote'})
            assert quote.status_code==200
            o=quote.json()
            assert (await c.post(BASE+f"orders/{o['id']}/accept-fee",json={'version':o['version'],'evidence':'TEST accepted fee'})).status_code==200
            o=(await c.get(BASE+f"orders/{o['id']}")).json()
            for state in ('confirmed','preparing','shipping'):o=await move(c,o,state)
            body={'key':str(uuid4()),'version':o['version'],'amount_vnd':35000,'reference':'TEST-SAME-RECEIPT','evidence':'TEST cashier counted funds'}
            path=BASE+f"staff/payments/orders/{o['id']}/cod"
            assert (await c.post(path,headers={**MANAGER,'X-RetailOps-Action':'wrong'},json=body)).status_code==403
            assert (await c.post(path,headers=MANAGER,json={**body,'amount_vnd':15000})).status_code==409
            receipt=await c.post(path,headers=MANAGER,json=body)
            assert receipt.status_code==(200 if index==0 else 409),receipt.text
        summary=(await c.get(BASE+'staff/payments/summary',headers=ADMIN)).json()
        assert summary['collected_vnd']==35000 and summary['outstanding_vnd']==35000
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]


@pytest.mark.anyio
async def test_expired_attempt_and_cancellation_after_verified_payment(operating,monkeypatch):
    provider=merchant(monkeypatch)
    async with client() as c:
        pid=await stock(c,monkeypatch,3);await customer(c,'late-vnpay@example.invalid')
        for index in range(2):
            o=await order(c,pid,'vnpay')
            path=BASE+f"orders/{o['id']}/payment"
            a=(await c.post(path)).json()
            if index==0:
                with operating() as db:
                    db.execute("UPDATE retail.payment_attempts SET expires_at=now()-interval '1 minute' WHERE order_id=%s",(o['id'],))
                    db.execute("UPDATE retail.orders SET expires_at=now()-interval '1 minute' WHERE id=%s",(o['id'],))
                assert (await c.post(path)).status_code==409
            payload=notification(provider,a['attempt_id'],vnp_TransactionNo=str(999001+index))
            assert (await c.get(BASE+'payments/vnpay/ipn',params=payload)).json()['RspCode']=='00'
            if index==1:
                assert (await c.post(BASE+f"orders/{o['id']}/cancel")).status_code==200
            else:
                with operating() as db:
                    from retailops.store.stock import expire_holds
                    # Use the existing expiry implementation, never reopen a paid reservation.
                    db.row_factory=dict_row
                    expire_holds(db)
            d=(await c.get(BASE+f"orders/{o['id']}")).json()
            assert d['order_state']==('expired' if index==0 else 'cancelled')
            assert d['payment_state']=='paid' and d['payments'][0]['review_required']
        assert (await c.get(ROOT+'reconciliation',headers=ADMIN)).json()==[]
