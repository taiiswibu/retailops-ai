"""PostgreSQL fixtures only; no additional DEMO business transactions."""
from datetime import date
from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row

from retailops.store import reporting
from test_operating_catalog import operating, client
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_load import database, pytestmark

ROOT='/api/v1/store/'


@pytest.mark.anyio
async def test_three_agents_evidence_empty_permissions_and_atomicity(operating, monkeypatch):
    monkeypatch.delenv('RETAILOPS_SHOPPING_ENABLED',raising=False)
    async with client() as c:
        for agent in ('sales','admin','ai-ops'):
            path=ROOT+f'staff/agents/{agent}/run'
            body={'key':str(uuid4()),'start':'2000-01-01','end':'2000-01-31'}
            assert (await c.post(path,json=body)).status_code==401
            assert (await c.post(path,json=body,headers=SERVICE)).status_code==403
            response=await c.post(path,json=body,headers=MANAGER)
            assert response.status_code==200,response.text
            run=response.json()
            assert run['state']=='succeeded' and run['provider'] is None
            e=run['result']['evidence']
            detail=(await c.get(ROOT+'staff/reports/'+run['result']['report_id'],headers=MANAGER)).json()
            assert detail['state']=='draft' and detail['audit'][0]['action']=='report_draft'
            assert detail['versions'][0]['evidence']==e
            assert e['environment'] in ('LIVE','DEMO') and e['currency']=='VND'
            assert e['sources'] and e['limitations'] and e['selected_ids']
            if agent=='sales': assert e['metrics']['orders']==0 and e['metrics']['revenue_vnd'] is None
            if agent=='admin': assert e['metrics']['total']==0 and e['metrics']['stock_issues']==[]
            if agent=='ai-ops': assert e['metrics']['chatbot_runs']==0 and e['metrics']['tokens'] is None
            assert (await c.post(path,json=body,headers=MANAGER)).json()['id']==run['id']
            assert (await c.post(path,json={**body,'start':'2001-01-01','end':'2001-01-02'},headers=MANAGER)).status_code==409
        with operating() as db:
            before=db.execute('SELECT count(*) FROM retail.reports').fetchone()[0]
        original=reporting.persist
        def fail_after_insert(*args,**kwargs):
            original(*args,**kwargs)
            raise RuntimeError('controlled failure')
        monkeypatch.setattr(reporting,'persist',fail_after_insert)
        with pytest.raises(RuntimeError):
            await c.post(ROOT+'staff/agents/sales/run',headers=MANAGER,json={'key':str(uuid4())})
        with operating() as db:
            assert db.execute('SELECT count(*) FROM retail.reports').fetchone()[0]==before
            assert db.execute("SELECT count(*) FROM retail.agent_runs WHERE state='failed'").fetchone()[0]==1


@pytest.mark.anyio
async def test_sql_metrics_periods_inventory_and_runtime(operating,monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        source=db.execute("INSERT INTO retail.sources(name,url,license,evidence) VALUES ('fixture','https://fixture.invalid','fixture','fixture') RETURNING id").fetchone()['id']
        product=db.execute("INSERT INTO retail.products(sku,published_version,minimum_stock) VALUES ('REPORT-TEST',1,5) RETURNING id").fetchone()['id']
        db.execute("INSERT INTO retail.revisions(product_id,version,name,source_id,actor) VALUES (%s,1,'Fixture product',%s,'fixture')",(product,source))
        customer=db.execute("INSERT INTO retail.customers(email,password_salt,password_hash) VALUES ('fixture-report@example.invalid','fixture','fixture') RETURNING id").fetchone()['id']
        orders=[]
        for state,paid,fee in [('completed','paid',True),('completed','unpaid',True),('cancelled','unpaid',True),('held','unpaid',False)]:
            row=db.execute("""INSERT INTO retail.orders(customer_id,checkout_key,fingerprint,total_vnd,order_state,payment_state,fee_accepted,shipping_fee_vnd,managed,created_at)
                VALUES (%s,%s,'fixture',15000,%s,%s,%s,0,true,'2026-12-01T17:30:00Z') RETURNING id""",(customer,uuid4(),state,paid,fee)).fetchone()
            orders.append(row['id'])
            db.execute("INSERT INTO retail.order_items(order_id,product_id,sku,name,price_vnd,quantity) VALUES (%s,%s,'REPORT-TEST','Fixture',15000,1)",(row['id'],product))
        db.execute("""INSERT INTO retail.payment_receipts(order_id,request_key,method,amount_vnd,reference,actor,evidence,order_version,created_at)
            VALUES (%s,%s,'cod',15000,'fixture-report','fixture','fixture',1,'2026-12-02T01:00:00Z')""",(orders[0],uuid4()))
        for expiry in [None,'2026-12-07','2026-12-09']:
            lot=db.execute("INSERT INTO retail.batches(product_id,supplier_lot,source_evidence,expires_on) VALUES (%s,%s,'fixture',%s) RETURNING id",(product,str(uuid4()),expiry)).fetchone()['id']
            db.execute("INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor) VALUES (%s,%s,'receipt',2,%s,'fixture')",(product,lot,str(lot)))
        attempts=[dict(provider='gemini',model='fixture',outcome='timeout',latency_ms=80,input_tokens=None,output_tokens=None),
                  dict(provider='groq',model='fixture',outcome='ok',latency_ms=40,input_tokens=100,output_tokens=20)]
        from psycopg.types.json import Jsonb
        db.execute("""INSERT INTO retail.agent_runs(agent,state,started_at,duration_ms,mode,provider,model,tokens,fallback,result)
            VALUES ('support','succeeded','2026-12-02T01:00:00Z',120,'llm_tools','groq','fixture',120,'timeout',%s)""",(Jsonb({'attempts':attempts}),))
        e=reporting.collect(db,'sales',date(2026,12,2),date(2026,12,2))
        m=e['metrics']
        assert m['orders']==db.execute("SELECT count(*) n FROM retail.orders WHERE (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date='2026-12-02'").fetchone()['n']==4
        assert m['collected_vnd']==str(db.execute('SELECT sum(amount_vnd) n FROM retail.payment_receipts').fetchone()['n'])=='15000'
        assert m['outstanding_vnd']=='15000' and m['awaiting_fee_orders']==1
        assert m['top_products'][0]['units']==2 and m['top_products'][0]['item_value_vnd']=='30000'
        assert m['cancelled']==1 and m['pending']==1 and m['by_day'][0]['day']=='2026-12-02'
        assert reporting.collect(db,'sales',date(2026,12,1),date(2026,12,1))['metrics']['orders']==0
        admin=reporting.collect(db,'admin')['metrics']
        assert admin['missing_price']==1 and admin['unknown_expiry_batches']==1
        # Dates are derived from DB, making this test repeatable beyond acceptance day.
        for key,query in [('expired_batches',"SELECT count(*) n FROM retail.batches WHERE on_hand>0 AND expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"),
                          ('low_skus','SELECT count(*) n FROM retail.inventory_balances WHERE sellable<minimum_stock')]:
            assert admin[key]==db.execute(query).fetchone()['n']
        ops=reporting.collect(db,'ai-ops',date(2026,12,2),date(2026,12,2))['metrics']
        assert ops['chatbot_runs']==1 and ops['tokens']==120 and ops['fallback_runs']==1 and ops['api_errors']==1
        assert ops['providers'][0]['input_tokens'] is None
        assert ops['providers'][1]['input_tokens']==100 and ops['n8n_total_executions'] is None


def test_tool_schema_hallucination_and_provider_fallback(monkeypatch):
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    p='RETAILOPS_REPORTING_'
    monkeypatch.setenv(p+'ENABLED','1');monkeypatch.setenv(p+'FREE_TIER_CONFIRMED','1')
    for name in ('GEMINI','GROQ'):
        monkeypatch.setenv(p+name+'_MODEL','fixture');monkeypatch.setenv(p+name+'_API_KEY','fixture')
    monkeypatch.setattr(reporting,'rate_limit',lambda *a,**k:None)
    monkeypatch.setattr(reporting,'used_requests',lambda *a:0)
    e={'agent':'sales','findings':[reporting.finding('pending','Đơn',3,'Sales','Xem đơn','Có 3 đơn chờ.')]}
    def bad_then_good(provider,*args):
        return ([{'name':'read_report_findings','arguments':{'ids':['pending'],**({'revenue_vnd':999999} if provider=='gemini' else {})}}],20,5)
    chosen,attempts=reporting.select(None,e,bad_then_good)
    assert chosen==e['findings'] and [a['outcome'] for a in attempts]==['schema','ok']
    def timeout_bad(provider,*args):
        if provider=='gemini': raise httpx.ReadTimeout('fixture')
        return ([{'name':'read_report_findings','arguments':{'ids':['invented']}}],10,2)
    assert [a['outcome'] for a in reporting.select(None,e,timeout_bad)[1]]==['timeout','schema']
    def api_error(*args):
        response=httpx.Response(503,request=httpx.Request('POST','https://fixture.invalid'))
        raise httpx.HTTPStatusError('controlled failure',request=response.request,response=response)
    assert [a['outcome'] for a in reporting.select(None,e,api_error)[1]]==['http_503','http_503']
    monkeypatch.setattr(reporting,'used_requests',lambda *a:12)
    assert reporting.select(None,e,lambda *a:pytest.fail('quota must block HTTP'))[1]==[]
    monkeypatch.setattr(reporting,'used_requests',lambda *a:0)
    for args in ({'ids':['pending','pending']},{'ids':['pending'],'profit':100},{'ids':['invented']}):
        with pytest.raises(ValueError): reporting.read_report_findings(e,args)
    monkeypatch.setenv(p+'FREE_TIER_CONFIRMED','0')
    assert reporting.select(None,e,lambda *a:pytest.fail('must not call'))[1]==[]


@pytest.mark.anyio
async def test_n8n_read_allowlist_digest_idempotency_and_no_delivery(operating):
    async with client() as c:
        prepare=ROOT+'service/reporting/admin/prepare'
        body={'execution_id':'987654321','start':'2000-01-01','end':'2000-01-02'}
        assert (await c.post(prepare,json=body)).status_code==401
        assert (await c.post(prepare,json=body,headers=MANAGER)).status_code==403
        r=await c.post(prepare,json=body,headers=SERVICE)
        assert r.status_code==200,r.text
        e=r.json()
        assert (await c.post(prepare,json=body,headers=SERVICE)).json()==e
        assert (await c.get(ROOT+'service/reporting/evidence/'+e['run_id'],headers=SERVICE)).json()==e['evidence']
        path=ROOT+'service/reporting/draft'
        draft={'run_id':e['run_id'],'fingerprint':e['fingerprint'],'ids':['review']}
        assert (await c.post(path,json={**draft,'fingerprint':'x'*64},headers=SERVICE)).status_code==409
        assert (await c.post(path,json={**draft,'ids':['invented']},headers=SERVICE)).status_code==422
        assert (await c.post(path,json={**draft,'collected_vnd':99999},headers=SERVICE)).status_code==422
        result=(await c.post(path,json=draft,headers=SERVICE)).json()
        assert result['execution_id']==body['execution_id']
        assert (await c.post(path,json=draft,headers=SERVICE)).json()==result
        again=(await c.post(prepare,json=body,headers=SERVICE)).json()
        assert again['fingerprint']==e['fingerprint'] and again['evidence']==e['evidence']
        assert (await c.post(path,json={**draft,'fingerprint':again['fingerprint']},headers=SERVICE)).json()==result
        assert (await c.post(prepare,json={**body,'end':'2000-01-03'},headers=SERVICE)).status_code==409
        report=(await c.get(ROOT+'staff/reports/'+result['report_id'],headers=MANAGER)).json()
        assert report['state']=='draft' and report['delivery_mode'] is None
        assert (await c.post(ROOT+'staff/agents/sales/run',json={'key':str(uuid4()),'start':'2026-12-03','end':'2026-12-02'},headers=ADMIN)).status_code==422
