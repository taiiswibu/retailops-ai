from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row

from retailops.automation import delivery
from retailops.store import native_reporting as native, report_delivery as outbox
from test_operating_catalog import operating, client
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_load import database, pytestmark

ROOT='/api/v1/store/'


@pytest.mark.anyio
async def test_native_quota_retry_telemetry_replay_and_local_fallback(operating,monkeypatch):
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    monkeypatch.setattr(native,'settings',lambda:{'gemini':('fixture','fixture-key'),'groq':('fixture','fixture-key')})
    transport=httpx.Client
    calls=[]
    def respond(req):
        calls.append(req)
        if 'googleapis' in req.url.host:
            return httpx.Response(503,json={'error':{'message':'fixture'}})
        return httpx.Response(200,json={'choices':[],'usage':{'prompt_tokens':17,'completion_tokens':4}})
    monkeypatch.setattr(native.httpx,'Client',lambda **kw:transport(transport=httpx.MockTransport(respond)))
    async with client() as c:
        prepared=(await c.post(ROOT+'service/reporting/admin/prepare',headers=SERVICE,json={'execution_id':'845321'})).json()
        assert set(prepared['models'])=={'gemini','groq'}
        forbidden=await c.post(ROOT+'service/native/gemini/v1beta/models/'+prepared['models']['gemini']+':generateContent',headers=SERVICE,json={'tools':[{'googleSearch':{}}]})
        assert forbidden.status_code==422 and not calls
        for _ in range(2):
            r=await c.post(ROOT+'service/native/gemini/v1beta/models/'+prepared['models']['gemini']+':generateContent',headers=SERVICE,json={})
            assert r.status_code==503
        assert (await c.post(ROOT+'service/native/gemini/v1beta/models/'+prepared['models']['gemini']+':generateContent',headers=SERVICE,json={})).status_code==429
        model=prepared['models']['groq']
        assert (await c.post(ROOT+'service/native/groq/v1/chat/completions',headers=MANAGER,json={'model':model})).status_code==401
        assert (await c.post(ROOT+'service/native/groq/v1/chat/completions',headers=SERVICE,json={'model':model})).status_code==200
        draft={'run_id':prepared['run_id'],'fingerprint':prepared['fingerprint'],'ids':['review'],'provider':'groq'}
        result=(await c.post(ROOT+'service/reporting/draft',headers=SERVICE,json=draft)).json()
        assert [a['outcome'] for a in result['attempts']]==['http_503','http_503','ok']
        assert result['attempts'][-1]['input_tokens']==17
        assert result['attempts'][0]['input_tokens'] is None
        replay=(await c.post(ROOT+'service/reporting/admin/prepare',headers=SERVICE,json={'execution_id':'845321'})).json()
        assert replay['fingerprint']==prepared['fingerprint'] and replay['models']=={}
        assert (await c.post(ROOT+'service/reporting/draft',headers=SERVICE,json=draft)).json()==result
        assert (await c.post(ROOT+'service/native/groq/v1/chat/completions',headers=SERVICE,json={'model':model})).status_code==409
    assert len(calls)==3
    with operating() as db:
        assert db.execute('SELECT count(*) FROM retail.reports').fetchone()[0]==1


@pytest.mark.anyio
async def test_outbox_digest_destination_timeout_parts_and_recovery(operating,monkeypatch):
    monkeypatch.delenv('RETAILOPS_REPORT_DELIVERY_WEBHOOK',raising=False)
    calls=[]
    def send(target,text):
        calls.append(text)
        return ('sent','fixture',None) if len(calls)==1 else ('unknown',None,'telegram_outcome_unknown')
    monkeypatch.setattr(delivery,'send',send)
    async with client() as c:
        report=(await c.post(ROOT+'service/report',headers=SERVICE)).json()
        path=ROOT+'staff/reports/'+report['id']
        assert (await c.patch(path,headers=MANAGER,json={'version':1,'content':'DEMO '+('🛒'*5000)})).status_code==200
        for action in ('submit','approve'):
            assert (await c.post(path+'/review/'+action,headers=MANAGER,json={'version':2})).status_code==200
        queued=(await c.post(path+'/review/send',headers=MANAGER,json={'version':2})).json()
        request={k:v for k,v in {**queued,'execution_id':'845322'}.items() if k!='state'}
        service=ROOT+'service/reporting/delivery'
        assert (await c.post(service,headers=MANAGER,json=request)).status_code==403
        for change in ({'version':1},{'digest':'0'*64}):
            assert (await c.post(service,headers=SERVICE,json={**request,**change})).status_code==409
        target=delivery.destination()
        monkeypatch.setattr(delivery,'destination',lambda:('mock','','changed'))
        assert (await c.post(service,headers=SERVICE,json=request)).status_code==409
        monkeypatch.setattr(delivery,'destination',lambda:target)
        assert (await c.post(service,headers=SERVICE,json=request)).json()['state']=='unknown'
        assert (await c.post(service,headers=SERVICE,json=request)).status_code==409
        assert len(calls)==2 and all(len(s.encode('utf-16-le'))//2<=4096 for s in calls)
        with operating() as db:
            db.row_factory=dict_row
            assert db.execute('SELECT state FROM retail.delivery_parts ORDER BY part').fetchall()==[{'state':'sent'},{'state':'unknown'},{'state':'pending'}]
            # Simulate process death after durable claim, before result checkpoint.
            db.execute("UPDATE retail.delivery_outbox SET state='sending',claimed_at=now()-interval '3 minutes'")
            db.execute("UPDATE retail.reports SET state='sending'")
        with operating() as db:
            db.row_factory=dict_row
            assert outbox.recover(db)==1
            assert outbox.recover(db)==0
            assert db.execute('SELECT state FROM retail.reports').fetchone()['state']=='unknown'


def test_native_concurrent_reservations_cannot_exceed_budget(operating):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi import HTTPException
    with operating() as db:
        run=db.execute("INSERT INTO retail.agent_runs(agent,state,result) VALUES ('sales','running','{\"orchestrator\":\"n8n\"}') RETURNING id").fetchone()[0]
    def reserve(_):
        with operating() as db:
            db.autocommit=True;db.row_factory=dict_row
            try: native.reserve(db,run,'gemini','fixture');return True
            except HTTPException as e: assert e.status_code==429;return False
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(reserve,range(6)))==2


@pytest.mark.anyio
async def test_error_workflow_preserves_interrupted_native_telemetry(operating):
    async with client() as c:
        prepared=(await c.post(ROOT+'service/reporting/admin/prepare',headers=SERVICE,json={'execution_id':'845323'})).json()
        with operating() as db:
            db.row_factory=dict_row
            native.reserve(db,prepared['run_id'],'gemini','fixture')
            db.execute("UPDATE retail.native_attempts SET outcome='ok',input_tokens=13,output_tokens=3,latency_ms=20,finished_at=now()")
        body={'execution_id':'error:845323','trigger_error':True}
        assert (await c.post(ROOT+'service/workflow-errors',headers=SERVICE,json=body)).json()['recorded']
        assert not (await c.post(ROOT+'service/workflow-errors',headers=SERVICE,json=body)).json()['recorded']
        with operating() as db:
            db.row_factory=dict_row
            row=db.execute('SELECT * FROM retail.agent_runs').fetchone()
            assert row['state']=='failed' and row['tokens']==16 and len(row['result']['attempts'])==1
            assert db.execute('SELECT count(*) n FROM retail.reports').fetchone()['n']==0
        assert (await c.post(ROOT+'service/reporting/draft',headers=SERVICE,json={'run_id':prepared['run_id'],'fingerprint':prepared['fingerprint']})).status_code==409
