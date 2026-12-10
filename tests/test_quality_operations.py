"""Integration tests use the persistent TEST database and roll back every change."""
import json
import os
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row
from fastapi import HTTPException

from retailops.api.app import app
from retailops.commerce.auth import database as dependency
from retailops.load import connect
from retailops.store import quality

pytestmark = pytest.mark.skipif(os.getenv('RETAILOPS_TEST_POSTGRES') != '1', reason='Requires persistent TEST fixture')


@pytest.fixture
def db(monkeypatch):
    assert os.environ['PGDATABASE'].startswith('retailops_test_')
    monkeypatch.setenv('RETAILOPS_DEMO','1')
    monkeypatch.setenv('RETAILOPS_OPERATIONS_TOKEN','fixture-operations')
    # Open the dedicated TEST connection before enabling DEMO endpoint policy.
    monkeypatch.setenv('RETAILOPS_DEMO','0')
    connection = connect()
    connection.row_factory = dict_row
    monkeypatch.setenv('RETAILOPS_DEMO','1')
    with connection, connection.transaction(force_rollback=True):
        app.dependency_overrides[dependency] = lambda: connection
        try: yield connection
        finally: app.dependency_overrides.pop(dependency,None)


@pytest.mark.anyio
async def test_operations_auth_is_separate_and_does_not_grant_staff(db,monkeypatch):
    monkeypatch.setattr(quality,'probe',lambda url:{'status':'PASS','http_status':200})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        base='/api/v1/store/'
        for headers in ({},{'Authorization':'Bearer fixture-service'}):
            assert (await c.get(base+'service/operations/n8n',headers=headers)).status_code==401
        headers={'X-RetailOps-Operations':'fixture-operations'}
        assert (await c.get(base+'service/operations/n8n',headers=headers)).status_code==200
        assert (await c.get(base+'staff/quality',headers=headers)).status_code==401
        assert (await c.get(base+'staff/quality/operations',headers=headers)).status_code==401
        monkeypatch.setenv('RETAILOPS_DEMO','0')
        assert (await c.get(base+'service/operations/n8n',headers=headers)).status_code==403


def test_qa_replay_incident_evidence_and_child_secret_boundary(db,monkeypatch,tmp_path):
    monkeypatch.setattr(quality,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('GROQ_API_KEY','must-not-reach-child')
    monkeypatch.setenv('PGPASSWORD','must-not-reach-child')
    monkeypatch.setenv('RETAILOPS_REVISION','test-revision')
    calls=[]
    def runner(command,**kw):
        calls.append(command)
        env=kw['env']
        assert all(k not in env for k in ('PGPASSWORD','GROQ_API_KEY','RETAILOPS_OPERATIONS_TOKEN','OPENCLAW_GATEWAY_TOKEN'))
        assert kw['shell'] is False
        run_id=env['QA_RUN_ID']
        payload={'run_id':run_id,'suite':'fixture','environment':'TEST','status':'FAIL','simulated':True,'revision':'test-revision',
                 'logs':[{'kind':'http_error','status':503,'path':'/api/v1/store/products'}],
                 'checks':[{'name':'catalog','status':'FAIL','steps':['Search TEST SKU'],'url':'http://127.0.0.1:4181/#/store'}]}
        (tmp_path/run_id/'result.json').write_text(json.dumps(payload),encoding='utf-8')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(quality.subprocess,'run',runner)
    body=quality.QARequest(key=uuid4(),suite='fixture',execution_id='999999')
    result=quality.browser_run(db,body)
    assert quality.browser_run(db,body)['result']==result['result']
    assert len(calls)==1
    first=quality.create_incident(db,result['id'],'fixture-operator')
    second=quality.create_incident(db,result['id'],'fixture-operator')
    assert first==second
    assert first['result']['classification']=='test_simulation'
    assert first['result']['logs'][0]['status']==503
    report=db.execute('SELECT state,version FROM retail.reports WHERE id=%s',(first['result']['report_id'],)).fetchone()
    assert report=={'state':'draft','version':1}
    with pytest.raises(HTTPException) as error:
        quality.browser_run(db,body.model_copy(update={'suite':'read_only'}))
    assert error.value.status_code==409
    manual = quality.browser_run(db, body.model_copy(update={'key':uuid4(),'execution_id':None}))
    assert manual['result']['orchestrator'] == 'manual'
    assert result['result']['orchestrator'] == 'n8n'


@pytest.mark.anyio
async def test_model_budget_and_hosted_tool_denial_before_network(db,monkeypatch):
    from retailops.store import native_reporting
    monkeypatch.setattr(native_reporting,'settings',lambda:{'groq':('fixture','never-sent')})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as c:
        path='/api/v1/store/service/operations/model/groq/v1/chat/completions'
        headers={'X-RetailOps-Operations':'fixture-operations'}
        body={'model':'fixture','messages':[{'role':'user','content':'TEST'}],'tools':[{'type':'web_search'}]}
        assert (await c.post(path,headers=headers,json=body)).status_code==422
        for _ in range(4):db.execute("INSERT INTO retail.agent_runs(agent,state) VALUES ('openclaw-model','running')")
        assert (await c.post(path,headers=headers,json={**body,'tools':[]})).status_code==429


def test_native_and_openclaw_share_the_same_hard_budget(db):
    from psycopg.types.json import Jsonb
    from retailops.store import native_reporting
    run=db.execute("INSERT INTO retail.agent_runs(agent,state,result) VALUES ('sales','running',%s) RETURNING id",
                   (Jsonb({'orchestrator':'n8n'}),)).fetchone()['id']
    for _ in range(8):
        db.execute("INSERT INTO retail.native_attempts(run_id,provider,model) VALUES (%s,'gemini','fixture')",(run,))
    for _ in range(4):db.execute("INSERT INTO retail.agent_runs(agent,state) VALUES ('openclaw-model','running')")
    assert native_reporting.models(db,run)=={}
    with pytest.raises(HTTPException) as error:
        native_reporting.reserve(db,run,'groq','fixture')
    assert error.value.status_code==429


@pytest.mark.anyio
async def test_provider_error_arrays_are_filtered_and_reservations_close(db,monkeypatch):
    from starlette.requests import Request
    from retailops.store import native_reporting
    monkeypatch.setattr(native_reporting,'settings',lambda:{'gemini':('fixture','never-logged')})
    class Provider:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,*args,**kwargs):return httpx.Response(400,json=[{'error':{'message':'untrusted provider body'}}])
    monkeypatch.setattr(quality.httpx,'AsyncClient',lambda **kwargs:Provider())
    payload=json.dumps({'model':'fixture','messages':[{'role':'user','content':'TEST'}]}).encode()
    async def receive():return {'type':'http.request','body':payload}
    response=await quality.operations_model('gemini',Request({'type':'http'},receive),db,None)
    assert response.status_code==400 and b'untrusted provider' not in response.body
    row=db.execute("SELECT state,error,tokens FROM retail.agent_runs WHERE agent='openclaw-model' ORDER BY started_at DESC LIMIT 1").fetchone()
    assert row=={'state':'failed','error':'http_400','tokens':None}
    metadata=db.execute("SELECT result FROM retail.agent_runs WHERE agent='openclaw-model' ORDER BY started_at DESC LIMIT 1").fetchone()['result']['attempts'][0]
    assert metadata['upstream_http_status']==400 and metadata['response_content_type']=='application/json'


@pytest.mark.anyio
@pytest.mark.parametrize('kind,expected,upstream', [('html','http_429',429),('shape','invalid_schema',200),('network','network',None),('timeout','timeout',None)])
async def test_operations_transport_decode_and_schema_have_distinct_metadata(db,monkeypatch,kind,expected,upstream):
    from starlette.requests import Request
    from retailops.store import native_reporting
    monkeypatch.setattr(native_reporting,'settings',lambda:{'gemini':('fixture','never-logged')})
    class Provider:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,*args,**kwargs):
            if kind=='network':raise httpx.ConnectError('private transport details')
            if kind=='timeout':raise httpx.ReadTimeout('private transport details')
            if kind=='html':return httpx.Response(429,text='private provider body',headers={'content-type':'text/html'})
            return httpx.Response(200,json={'choices':[42]})
    monkeypatch.setattr(quality.httpx,'AsyncClient',lambda **kwargs:Provider())
    payload=json.dumps({'model':'fixture','messages':[{'role':'user','content':'private TEST prompt'}]}).encode()
    async def receive():return {'type':'http.request','body':payload}
    response=await quality.operations_model('gemini',Request({'type':'http'},receive),db,None)
    assert response.status_code == (429 if kind=='html' else 504 if kind=='timeout' else 502)
    assert b'private' not in response.body
    row=db.execute("SELECT state,error,result FROM retail.agent_runs WHERE agent='openclaw-model' ORDER BY started_at DESC LIMIT 1").fetchone()
    assert row['state']=='failed' and row['error']==expected
    assert row['result']['attempts'][0]['upstream_http_status']==upstream
    assert 'private' not in json.dumps(row['result']) and 'never-logged' not in json.dumps(row['result'])


def test_interrupted_qa_and_model_reservations_are_not_retried(db):
    for agent in ('browser-qa','openclaw-model'):
        db.execute("INSERT INTO retail.agent_runs(agent,state,started_at) VALUES (%s,'running',now()-interval '6 minutes')",(agent,))
    quality.recover(db)
    rows=db.execute("SELECT state,error,result FROM retail.agent_runs WHERE agent IN ('browser-qa','openclaw-model')").fetchall()
    assert len(rows)==2 and all(r['state']=='failed' and r['error']=='operations_outcome_unknown' and r['result']['reconciliation_required'] for r in rows)
