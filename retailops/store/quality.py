"""Bounded operations tools. n8n owns dispatch; browser execution never accepts code/URLs."""
import json
import logging
import os
import re
import shutil
import subprocess
from time import monotonic, sleep
from pathlib import Path
from secrets import compare_digest
from typing import Annotated, Literal
from uuid import UUID
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from psycopg.types.json import Jsonb
from pydantic import Field

from retailops.commerce.auth import DB, Input
from retailops.store.catalog import Staff, record_audit

router = APIRouter(prefix='/api/v1/store', tags=['quality operations'])
ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / 'output/playwright/quality'
TOOLS = ('health', 'n8n', 'reports', 'qa', 'results', 'incidents')


def recover(db):
    # Preserve interrupted reservations and unknown usage; never retry model/QA work blindly.
    db.execute("""UPDATE retail.agent_runs SET state='failed',finished_at=now(),error='operations_outcome_unknown',
        result=coalesce(result,'{}'::jsonb) || '{"reconciliation_required":true}'::jsonb
        WHERE agent IN ('openclaw-model','browser-qa') AND state='running'
        AND started_at<now()-interval '5 minutes'""")


def operations_auth(request: Request):
    expected = os.getenv('RETAILOPS_OPERATIONS_TOKEN', '')
    supplied = request.headers.get('X-RetailOps-Operations', '') or request.headers.get('Authorization', '').removeprefix('Bearer ')
    if not expected or not compare_digest(expected.encode(), supplied.encode()):
        raise HTTPException(401, 'Operations authentication required')


Operations = Annotated[None, Depends(operations_auth)]


def probe(url):
    try:
        with httpx.Client(timeout=3, trust_env=False, follow_redirects=False) as client:
            response = client.get(url)
        return {'status': 'PASS' if response.status_code == 200 else 'FAIL', 'http_status': response.status_code}
    except httpx.RequestError:
        return {'status': 'BLOCKED', 'code': 'connection_unavailable'}


def health(db=None):
    database_ok=None
    try:
        with httpx.Client(timeout=3, trust_env=False, follow_redirects=False) as client:
            response=client.get('http://127.0.0.1:8000/api/v1/store/status')
        if response.status_code==200:
            mode=response.json()
            database_ok=mode.get('environment')=='LIVE' and mode.get('operating') is True
    except (httpx.RequestError,ValueError):
        pass
    if db is not None:
        database_ok = db.info.dbname == 'retailops' and db.execute('SELECT 1').fetchone() is not None
    return {'environment': 'LIVE', 'database_ok': database_ok,
            'revision': os.getenv('RETAILOPS_REVISION'),
            'frontend': probe(os.getenv('RETAILOPS_FRONTEND_HEALTH_URL', 'http://127.0.0.1:4173/')),
            'api': probe('http://127.0.0.1:8000/api/v1/health')}


def n8n_status():
    return {**probe(os.getenv('RETAILOPS_N8N_HEALTH_URL', 'http://127.0.0.1:5678/healthz/readiness')),
            'url': 'http://127.0.0.1:5678/', 'schedule_policy': 'disabled',
            'limitation': 'Readiness does not verify owner login, workflow publication or schedule configuration.'}


def reports(db):
    # Deliberately exclude content, customer records, prompts and arbitrary logs.
    return db.execute('''SELECT r.id,r.agent,r.state,r.started_at,r.duration_ms,r.provider,r.model,
        r.tokens,r.error,r.result->>'report_id' report_id FROM retail.agent_runs r
        ORDER BY r.started_at DESC,r.id LIMIT 20''').fetchall()


def results(db):
    return db.execute("""SELECT id,agent,state,started_at,result FROM retail.agent_runs
        WHERE agent IN ('browser-qa','incident') ORDER BY started_at DESC,id LIMIT 10""").fetchall()


class QARequest(Input):
    key: UUID
    suite: Literal['read_only', 'fixture'] = 'read_only'
    execution_id: str | None = Field(default=None, pattern=r'^[1-9][0-9]{0,19}$')
    retest_of: UUID | None = None


class IncidentRequest(Input):
    run_id: UUID


def proposal(qa):
    failures = [c for c in qa.get('checks', []) if c['status'] != 'PASS' and c.get('code') != 'requires_isolated_test_fixture']
    return {'status': 'FAIL' if any(c['status'] == 'FAIL' for c in failures) else 'BLOCKED' if failures else 'PASS',
            'classification': 'test_simulation' if qa.get('simulated') else 'coverage_gap' if all(c['status']=='BLOCKED' for c in failures) else 'observed_browser_evidence',
            'owner': 'IT Operations', 'source_run_id': qa['run_id'],
            'revision': qa.get('revision'), 'environment': qa.get('environment'),
            'evidence': failures, 'logs': qa.get('logs', [])[:80],
            'next_steps': ['Reproduce the listed steps in the same environment.',
                           'Manager reviews the evidence and approves a scoped repair for this report version.',
                           'Codex implements the approved change in a feature branch; rerun the same checks.'],
            'limitations': ['Rule-based triage; severity/root cause require human confirmation.',
                            'No automatic repair, deployment, push, merge or notification.']}


def create_incident(db, run_id, actor):
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(719)')
        source = db.execute("SELECT result FROM retail.agent_runs WHERE id=%s AND agent='browser-qa' AND state<>'running'", (run_id,)).fetchone()
        if not source:
            raise HTTPException(404, 'Completed QA run required')
        existing = db.execute("SELECT id,result FROM retail.agent_runs WHERE agent='incident' AND result->>'source_run_id'=%s", (str(run_id),)).fetchone()
        if existing:
            return existing
        evidence = proposal(source['result'])
        if not evidence['evidence']:
            raise HTTPException(409, 'No observed failure or unexpected coverage gap')
        content = '\n'.join([source['result']['environment'] + ' · Incident',
            f"Result: {evidence['status']} · Owner: IT Operations · QA: {run_id}",
            *[f"{c['name']}: {c['status']} · {c['url']} · Steps: {' → '.join(c['steps'])} · {c.get('code', '')}" for c in evidence['evidence']],
            *evidence['next_steps'], *evidence['limitations']])
        report = db.execute('INSERT INTO retail.reports(content,generated_by) VALUES (%s,%s) RETURNING id', (content, actor)).fetchone()
        db.execute('INSERT INTO retail.report_versions(report_id,version,content,evidence,actor) VALUES (%s,1,%s,%s,%s)',
                   (report['id'], content, Jsonb(evidence), actor))
        evidence['report_id'] = str(report['id'])
        row = db.execute("""INSERT INTO retail.agent_runs(agent,state,finished_at,result)
            VALUES ('incident','succeeded',now(),%s) RETURNING id,result""", (Jsonb(evidence),)).fetchone()
        record_audit(db, actor, 'incident_proposed', detail=f"{report['id']};v1;qa={run_id}")
        return row


def browser_run(db, body):
    if body.suite == 'fixture' and not db.info.dbname.startswith('retailops_test_'):
        raise HTTPException(403, 'Fixture QA requires an isolated TEST database')
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(720)')
        saved = db.execute('SELECT id,agent,result FROM retail.agent_runs WHERE request_key=%s', (body.key,)).fetchone()
        if saved:
            if (saved['agent'] != 'browser-qa' or saved['result'].get('suite') != body.suite
                    or saved['result'].get('retest_of') != (str(body.retest_of) if body.retest_of else None)):
                raise HTTPException(409, 'QA key already used for another request')
            return saved
        if db.execute("SELECT 1 FROM retail.agent_runs WHERE agent='browser-qa' AND state='running'").fetchone():
            raise HTTPException(409, 'QA already running; inspect before retrying')
        if db.execute("SELECT count(*) n FROM retail.agent_runs WHERE agent='browser-qa' AND started_at>now()-interval '1 hour'").fetchone()['n'] >= 6:
            raise HTTPException(429, 'QA budget exhausted (6/hour)')
        result = {'suite': body.suite, 'status': 'BLOCKED', 'execution_id': body.execution_id,
                  'orchestrator': 'n8n' if body.execution_id else 'manual', 'environment': 'TEST' if body.suite == 'fixture' else 'LIVE',
                  'retest_of': str(body.retest_of) if body.retest_of else None}
        host_worker = os.getenv('RETAILOPS_QA_HOST_WORKER') == '1'
        if host_worker:
            if body.suite != 'read_only':
                raise HTTPException(403, 'Host worker accepts LIVE read-only QA only')
            result.update(runner='host_pending', revision=os.getenv('RETAILOPS_REVISION'))
        if body.retest_of:
            previous = db.execute("SELECT result FROM retail.agent_runs WHERE id=%s AND agent='browser-qa' AND state<>'running'", (body.retest_of,)).fetchone()
            if not previous or previous['result']['suite'] != body.suite:
                raise HTTPException(409, 'Retest requires a completed QA run in the same suite')
        row = db.execute("INSERT INTO retail.agent_runs(agent,state,request_key,result) VALUES ('browser-qa','running',%s,%s) RETURNING id", (body.key, Jsonb(result))).fetchone()
    run_id = str(row['id'])
    if host_worker:
        deadline = monotonic() + 180
        while monotonic() < deadline:
            current = db.execute('SELECT id,state,result FROM retail.agent_runs WHERE id=%s', (run_id,)).fetchone()
            if current['state'] != 'running':
                return {'id': run_id, 'result': current['result']}
            sleep(1)
        # Keep the reservation; late completion can be reconciled by run ID.
        return {'id': run_id, 'result': {**result, 'status': 'BLOCKED', 'code': 'host_worker_outcome_unknown'}}
    folder = ARTIFACTS / run_id
    folder.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'LOCALAPPDATA', 'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMW6432', 'COMSPEC'}}
    # The child receives no model, database, service, n8n or Telegram secrets.
    env.update(QA_RUN_ID=run_id, QA_SUITE=body.suite, QA_REVISION=os.getenv('RETAILOPS_REVISION', ''),
               QA_STAFF_CREDENTIAL=os.getenv('RETAILOPS_QA_STAFF_CREDENTIAL', ''),
               QA_OUTPUT=str(folder))
    if os.getenv('RETAILOPS_QA_FIXTURE_ENABLED') == '1':
        env['QA_FIXTURE_ENABLED'] = '1'
    try:
        completed = subprocess.run([shutil.which('node') or 'node', str(ROOT / 'qa/runner.mjs')],
                                   cwd=ROOT, env=env, timeout=180, capture_output=True, shell=False,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        # Never persist raw stdout/stderr; they could contain a browser session or page content.
        document = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
        if document.get('run_id') != run_id or document.get('suite') != body.suite:
            raise ValueError('Mismatched QA result')
        result.update(document, runner_exit_code=completed.returncode)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        result.update(run_id=run_id, status='BLOCKED', checks=[{'name': 'runner', 'status': 'BLOCKED',
            'url': 'http://127.0.0.1:4173/', 'steps': ['Start fixed Playwright runner'], 'code': 'runner_unavailable_or_timeout'}])
    in_scope = [c for c in result['checks'] if c.get('code') != 'requires_isolated_test_fixture']
    result['scope_status'] = 'FAIL' if any(c['status']=='FAIL' for c in in_scope) else 'BLOCKED' if any(c['status']=='BLOCKED' for c in in_scope) else 'PASS'
    with db.transaction():
        db.execute("""UPDATE retail.agent_runs SET state=%s,result=%s,finished_at=now(),
            duration_ms=greatest(0,round(extract(epoch FROM clock_timestamp()-started_at)*1000)::integer)
            WHERE id=%s""", ('succeeded' if result['scope_status'] == 'PASS' else 'failed', Jsonb(result), run_id))
    return {'id': run_id, 'result': result}


@router.post('/service/operations/qa-jobs/claim')
def claim_host_qa(db: DB, auth: Operations):
    with db.transaction():
        job = db.execute("""SELECT id,result FROM retail.agent_runs WHERE agent='browser-qa'
            AND state='running' AND result->>'runner'='host_pending'
            AND started_at>now()-interval '3 minutes'
            ORDER BY started_at FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
        if not job:
            return None
        if job['result'].get('suite') != 'read_only' or job['result'].get('environment') != 'LIVE':
            raise HTTPException(409, 'Invalid host QA job')
        db.execute("UPDATE retail.agent_runs SET result=result || '{\"runner\":\"host_claimed\"}'::jsonb WHERE id=%s", (job['id'],))
        return {'id': job['id'], 'revision': job['result'].get('revision'), 'suite': 'read_only', 'environment': 'LIVE'}


@router.post('/service/operations/qa-jobs/{run_id}/complete')
def complete_host_qa(run_id: UUID, db: DB, auth: Operations):
    # Read only the fixed runner's shared artifact; callers cannot submit logs/code/paths.
    path = ARTIFACTS / str(run_id) / 'result.json'
    try:
        if path.stat().st_size > 131072:
            raise ValueError()
        document = json.loads(path.read_text(encoding='utf-8'))
        if (document.get('run_id') != str(run_id) or document.get('suite') != 'read_only'
                or document.get('environment') != 'LIVE' or document.get('simulated') is not False
                or set(document) - {'run_id','suite','environment','revision','simulated','checks','logs','limitations','status'}):
            raise ValueError()
        checks = document['checks']
        if not isinstance(checks, list) or not 1 <= len(checks) <= 20:
            raise ValueError()
        names = {'api-health','storefront-search','product-cart','login-permissions',
                 'admin-dashboard-orders','agent-approval-center','chatbot','checkout-cod','browser-errors-mobile','runner'}
        seen = set()
        for check in checks:
            target = urlsplit(check['url'])
            if (check['name'] not in names or check['status'] not in {'PASS','FAIL','BLOCKED'}
                    or (target.scheme,target.netloc) != ('http','127.0.0.1:4173')
                    or check['name'] in seen
                    or set(check) - {'name','status','url','steps','code','duration_ms','screenshot','screenshot_unavailable','comparison'}):
                raise ValueError()
            seen.add(check['name'])
        if seen != names - {'runner'} and not (seen == {'runner'} and checks[0]['status'] == 'BLOCKED'):
            raise ValueError()
        if len(document.get('logs', [])) > 80:
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, 'Fixed host QA evidence unavailable or invalid') from None
    scope = [c for c in checks if c.get('code') != 'requires_isolated_test_fixture']
    status = 'FAIL' if any(c['status']=='FAIL' for c in scope) else 'BLOCKED' if any(c['status']=='BLOCKED' for c in scope) else 'PASS'
    with db.transaction():
        row = db.execute("SELECT state,result FROM retail.agent_runs WHERE id=%s AND agent='browser-qa' FOR UPDATE", (run_id,)).fetchone()
        if not row or row['result'].get('runner') not in {'host_claimed','host_completed'}:
            raise HTTPException(409, 'Claimed host QA job required')
        if row['state'] != 'running':
            return {'id': run_id, 'result': row['result']}
        if document.get('revision') != row['result'].get('revision'):
            raise HTTPException(409, 'QA revision changed')
        overall = 'FAIL' if any(c['status']=='FAIL' for c in checks) else 'BLOCKED' if any(c['status']=='BLOCKED' for c in checks) else 'PASS'
        result = {**row['result'], **document, 'status': overall, 'scope_status': status, 'runner': 'host_completed'}
        db.execute("""UPDATE retail.agent_runs SET state=%s,result=%s,finished_at=now(),
            duration_ms=greatest(0,round(extract(epoch FROM clock_timestamp()-started_at)*1000)::integer)
            WHERE id=%s""", ('succeeded' if status=='PASS' else 'failed',Jsonb(result),run_id))
    return {'id': run_id, 'result': result}


def dispatch(body):
    token = os.getenv('RETAILOPS_OPERATIONS_TOKEN', '')
    if not token:
        raise HTTPException(503, 'LIVE operations not configured')
    if body.suite != 'read_only':
        raise HTTPException(403, 'LIVE Master dispatch accepts read-only QA only')
    try:
        with httpx.Client(timeout=200, trust_env=False, follow_redirects=False) as client:
            response = client.post(os.getenv('RETAILOPS_QA_WEBHOOK_URL', 'http://127.0.0.1:5678/webhook/retailops-master-qa'),
                headers={'X-RetailOps-Operations': token}, json=body.model_dump(mode='json'))
        if response.status_code != 200:
            raise HTTPException(502, 'n8n QA dispatch unavailable; inspect results before retry')
        return response.json()
    except (httpx.RequestError, ValueError):
        raise HTTPException(502, 'n8n outcome unknown; inspect results before retry') from None


@router.get('/service/operations/health')
def health_tool(db: DB, auth: Operations):
    return health(db)


@router.get('/service/operations/n8n')
def n8n_tool(auth: Operations):
    return n8n_status()


@router.get('/service/operations/{tool}')
def tool_read(tool: Literal['reports', 'results'], db: DB, auth: Operations):
    return reports(db) if tool=='reports' else results(db)


@router.post('/service/operations/request-qa')
def request_qa(body: QARequest, auth: Operations):
    if body.suite != 'read_only':
        raise HTTPException(403, 'OpenClaw can request read-only QA only')
    return dispatch(body)


@router.post('/service/operations/qa')
def execute_qa(body: QARequest, db: DB, auth: Operations):
    return browser_run(db, body)


@router.post('/service/operations/incidents')
def incident(body: IncidentRequest, db: DB, auth: Operations):
    return create_incident(db, body.run_id, 'service:operations')


@router.get('/staff/quality/operations')
def staff_quality(db: DB, role: Staff):
    return {'runs': results(db), 'n8n': n8n_status(), 'tools': TOOLS,
            'openclaw': probe('http://127.0.0.1:18789/readyz')}


@router.post('/staff/quality/run')
def staff_run(body: QARequest, role: Staff):
    return dispatch(body)


@router.post('/staff/quality/incidents')
def staff_incident(body: IncidentRequest, db: DB, role: Staff):
    return create_incident(db, body.run_id, role)


@router.get('/staff/quality/artifacts/{run_id}/{name}')
def artifact(run_id: UUID, name: str, role: Staff):
    if not re.fullmatch(r'[a-z0-9-]{1,60}\.png', name):
        raise HTTPException(404, 'Unknown evidence file')
    path = ARTIFACTS / str(run_id) / name
    if not path.is_file():
        raise HTTPException(404, 'Evidence unavailable')
    return FileResponse(path, media_type='image/png')


@router.post('/service/operations/model/{provider}/v1/chat/completions')
async def operations_model(provider: Literal['groq', 'gemini'], request: Request, db: DB, auth: Operations):
    from retailops.store.native_reporting import settings
    config = settings().get(provider)
    if not config:
        raise HTTPException(403, 'Provider free-tier gate blocked')
    raw = await request.body()
    if len(raw) > 65536:
        raise HTTPException(413, 'Operations model context too large')
    schema_reason = 'invalid_json_or_object'
    try:
        body = json.loads(raw)
        schema_reason = 'model_or_messages'
        if body.get('model') != config[0] or not isinstance(body.get('messages'), list):
            raise ValueError()
        for tool in body.get('tools', []):
            schema_reason = 'tool_allowlist'
            if tool.get('type') != 'function' or tool.get('function', {}).get('name') not in {
                'retailops_health','retailops_n8n','retailops_reports','retailops_request_qa',
                'retailops_results','retailops_propose_incident','retailops_copilot_reporting'}:
                raise ValueError()
        for message in body['messages']:
            schema_reason = 'message_role_or_content'
            content = message.get('content', '')
            text_parts = isinstance(content, list) and all(isinstance(part, dict) and part.get('type')=='text' and isinstance(part.get('text'), str) for part in content)
            if message.get('role') not in {'system','developer','user','assistant','tool'} or not (isinstance(content, (str, type(None))) or text_parts):
                raise ValueError()
    except (ValueError, AttributeError, TypeError):
        names = [t.get('function',{}).get('name','') for t in body.get('tools', []) if isinstance(t,dict)] if isinstance(locals().get('body'),dict) else []
        # Identifiers only; never log prompts, arguments, credentials or response bodies.
        safe_names = [name for name in names if isinstance(name,str) and re.fullmatch(r'[a-z_]{1,60}',name)]
        logging.getLogger(__name__).warning('Operations model schema rejected: %s; tool identifiers=%s', schema_reason, safe_names)
        raise HTTPException(422, 'Model/tool schema outside operations allowlist') from None
    # Same lock as native n8n reservations. Bound the combined provider budget, including retries.
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(718)')
        native = db.execute("SELECT count(*) n FROM retail.native_attempts WHERE started_at>now()-interval '1 hour'").fetchone()['n']
        own = db.execute("SELECT count(*) n FROM retail.agent_runs WHERE agent='openclaw-model' AND started_at>now()-interval '1 hour'").fetchone()['n']
        minute = db.execute("""SELECT (SELECT count(*) FROM retail.native_attempts WHERE provider=%s AND started_at>now()-interval '1 minute')
            +(SELECT count(*) FROM retail.agent_runs WHERE agent='openclaw-model' AND provider=%s AND started_at>now()-interval '1 minute') n""", (provider,provider)).fetchone()['n']
        if own >= 4 or native + own >= 12 or minute >= 6:
            raise HTTPException(429, 'Operations budget exhausted (4/hour; combined 12/hour)')
        run = db.execute("""INSERT INTO retail.agent_runs(agent,state,mode,provider,model)
            VALUES ('openclaw-model','running','llm_tools',%s,%s) RETURNING id""", (provider, config[0])).fetchone()['id']
    payload = {k: body[k] for k in ('model','messages','tools','tool_choice','temperature') if k in body}
    if provider == 'gemini':
        # OpenClaw treats our loopback custom provider as a generic OpenAI route
        # and replays opaque signatures under provider_specific_fields. Google's
        # OpenAI endpoint requires the same bytes in extra_content.google instead.
        # Preserve signatures only; never fabricate them or persist/log their value.
        for message in payload['messages']:
            calls = message.get('tool_calls')
            if not isinstance(calls, list):
                continue
            for call in calls:
                if not isinstance(call, dict):
                    continue
                fields = call.get('provider_specific_fields')
                signature = fields.get('thought_signature') if isinstance(fields, dict) else None
                if not isinstance(signature, str) or not signature:
                    continue
                extra = call.get('extra_content')
                if extra is None:
                    extra = call['extra_content'] = {}
                if not isinstance(extra, dict):
                    continue
                google = extra.setdefault('google', {})
                if isinstance(google, dict):
                    google.setdefault('thought_signature', signature)
                # This generic-route envelope is not a Gemini API field.
                call.pop('provider_specific_fields', None)
    payload.update(max_tokens=512, stream=False, n=1)
    url = 'https://api.groq.com/openai/v1/chat/completions' if provider == 'groq' else 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions'
    outcome, status, data = 'network', 502, {}
    upstream_status, response_type, response_bytes = None, None, None
    try:
        async with httpx.AsyncClient(timeout=20, trust_env=False, follow_redirects=False) as client:
            response = await client.post(url, headers={'Authorization':'Bearer ' + config[1]}, json=payload)
        status = response.status_code
        upstream_status = status
        raw_type = response.headers.get('content-type','').split(';',1)[0].lower()
        response_type = raw_type if raw_type in {'application/json','text/html','text/plain'} else 'other'
        response_bytes = len(response.content)
        if not response.is_success:
            # Keep upstream 429/5xx even when its error body is HTML or malformed.
            outcome = 'http_' + str(status)
        else:
            data = response.json()
            if not isinstance(data,dict):
                outcome,status,data='invalid_schema',502,{}
            else:
                outcome = 'ok'
        if outcome == 'ok':
            choices = data.get('choices')
            valid_choice = (isinstance(choices,list) and bool(choices) and isinstance(choices[0],dict)
                            and isinstance(choices[0].get('message'),dict))
            calls = choices[0]['message'].get('tool_calls') if valid_choice else None
            if calls is not None and (not isinstance(calls,list) or any(not isinstance(call,dict) for call in calls)):
                valid_choice = False
            if outcome=='ok' and not valid_choice:
                outcome,status='invalid_schema',502
    except httpx.TimeoutException:
        outcome, status = 'timeout', 504
    except httpx.RequestError:
        outcome,status,data='network',502,{}
    except ValueError:
        outcome,status,data='invalid_json',502,{}
    except (AttributeError, TypeError):
        outcome,status,data='invalid_schema',502,{}
    usage = data.get('usage') or {}
    if not isinstance(usage,dict):
        usage={}
    def token_count(value):
        return value if isinstance(value,int) and not isinstance(value,bool) and value>=0 else None
    attempt = {'provider':provider,'model':config[0],'outcome':outcome,
               'upstream_http_status':upstream_status,'response_content_type':response_type,'response_bytes':response_bytes,
               'input_tokens':token_count(usage.get('prompt_tokens')),'output_tokens':token_count(usage.get('completion_tokens'))}
    tokens = [v for v in (attempt['input_tokens'], attempt['output_tokens']) if isinstance(v, int)]
    with db.transaction():
        db.execute("""UPDATE retail.agent_runs SET state=%s,finished_at=now(),result=%s,tokens=%s,error=%s,
            duration_ms=greatest(0,round(extract(epoch FROM clock_timestamp()-started_at)*1000)::integer)
            WHERE id=%s""", ('succeeded' if outcome == 'ok' else 'failed', Jsonb({'attempts':[attempt]}),
                            sum(tokens) if tokens else None, None if outcome == 'ok' else outcome, run))
    if outcome != 'ok':
        return JSONResponse({'error':{'message':outcome,'type':'provider_error'}}, status_code=status)
    if not body.get('stream'):
        return JSONResponse(data)
    # OpenClaw uses SSE; providers still receive one bounded non-streaming request.
    choice = data['choices'][0]
    if choice['message'].get('tool_calls'):
        choice['message']['tool_calls'] = [{**tool,'index':i} for i,tool in enumerate(choice['message']['tool_calls'])]
    chunk = {k: data[k] for k in ('id','created','model') if k in data}
    chunk.update(object='chat.completion.chunk', choices=[{'index':0,'delta':choice['message'],'finish_reason':None}])
    final = {**chunk,'choices':[{'index':0,'delta':{},'finish_reason':choice.get('finish_reason','stop')}], 'usage':usage}
    return Response('data: ' + json.dumps(chunk) + '\n\ndata: ' + json.dumps(final) + '\n\ndata: [DONE]\n\n', media_type='text/event-stream')
