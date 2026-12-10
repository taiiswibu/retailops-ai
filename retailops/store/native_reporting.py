"""Allowlisted native n8n model gateway: hard budgets include SDK retries/Agent loops."""
import json
import os
import re
from secrets import compare_digest
from time import perf_counter
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from retailops.automation import providers
from retailops.commerce.auth import DB

router = APIRouter(prefix='/api/v1/store/service/native', tags=['native n8n accounting'])


def settings():
    prefix = 'RETAILOPS_DEMO_SHOPPING_' if os.getenv('RETAILOPS_DEMO') == '1' else 'RETAILOPS_REPORTING_'
    if any(os.getenv(prefix+k) != '1' for k in ('ENABLED','FREE_TIER_CONFIRMED')):
        return {}
    return {p:(m,k) for p,m,k in providers.settings(prefix)
            if k and re.fullmatch(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?',m)}


def models(db, run_id):
    # Completed replay never consumes additional model requests.
    saved = db.execute('SELECT state FROM retail.agent_runs WHERE id=%s',(run_id,)).fetchone()
    if not saved or saved['state'] != 'running':
        return {}
    if db.execute("""SELECT (SELECT count(*) FROM retail.native_attempts WHERE started_at>now()-interval '1 hour')
        +(SELECT count(*) FROM retail.agent_runs WHERE agent='openclaw-model' AND started_at>now()-interval '1 hour') n""").fetchone()['n']>=12:
        return {}
    return {p:m+'__'+str(run_id) for p,(m,_) in settings().items()}


def attempts(db, run_id, selected=None):
    rows = db.execute('''SELECT provider,model,outcome,latency_ms,input_tokens,output_tokens
        FROM retail.native_attempts WHERE run_id=%s ORDER BY started_at,id''',(run_id,)).fetchall()
    return [{**r,'selected':r['provider']==selected and r['outcome']=='ok'} for r in rows]


def reserve(db, run_id, provider, model):
    # One global lock serializes reservations, so concurrent runs cannot overspend.
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(718)')
        run = db.execute("SELECT state FROM retail.agent_runs WHERE id=%s AND result->>'orchestrator'='n8n' FOR UPDATE",(run_id,)).fetchone()
        if not run or run['state'] != 'running':
            raise HTTPException(409,'Reporting run không còn nhận model request')
        counts = db.execute('''SELECT count(*) FILTER(WHERE started_at>now()-interval '1 hour') hourly,
            count(*) FILTER(WHERE run_id=%s) per_run,
            count(*) FILTER(WHERE run_id=%s AND provider=%s) per_provider,
            count(*) FILTER(WHERE provider=%s AND started_at>now()-interval '1 minute') per_minute
            FROM retail.native_attempts''',(run_id,run_id,provider,provider)).fetchone()
        operations = db.execute("SELECT count(*) n FROM retail.agent_runs WHERE agent='openclaw-model' AND started_at>now()-interval '1 hour'").fetchone()['n']
        operations_minute = db.execute("SELECT count(*) n FROM retail.agent_runs WHERE agent='openclaw-model' AND provider=%s AND started_at>now()-interval '1 minute'", (provider,)).fetchone()['n']
        if counts['hourly']+operations>=12 or counts['per_run']>=4 or counts['per_provider']>=2 or counts['per_minute']+operations_minute>=6:
            raise HTTPException(429,'Native reporting request budget exhausted')
        return db.execute('INSERT INTO retail.native_attempts(run_id,provider,model) VALUES (%s,%s,%s) RETURNING id',
                          (run_id,provider,model)).fetchone()['id']


def forward(db, run_id, provider, model, payload):
    config = settings().get(provider)
    if not config or config[0] != model:
        raise HTTPException(403,'Model/free-tier gate blocked')
    if payload.get('stream'):
        raise HTTPException(422,'Native reporting uses bounded non-streaming requests')
    allowed={'decision_center_gemini','decision_center_groq','format_final_json_response'}
    for tool in payload.get('tools',[]):
        if provider=='gemini':
            if set(tool)-{'functionDeclarations','function_declarations'}:
                raise HTTPException(422,'Hosted tools are not allowed')
            names=[f.get('name','').lower() for f in tool.get('functionDeclarations',tool.get('function_declarations',[]))]
        else:
            if tool.get('type')!='function': raise HTTPException(422,'Hosted tools are not allowed')
            names=[tool.get('function',{}).get('name','').lower()]
        if any(name not in allowed for name in names):
            raise HTTPException(422,'Tool outside reporting allowlist')
    if provider == 'gemini':
        payload.pop('model',None)
        payload['generationConfig'] = {**payload.get('generationConfig',{}),'maxOutputTokens':512,'candidateCount':1}
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
        headers = {'x-goog-api-key':config[1]}
    else:
        payload.update(model=model,max_tokens=512,n=1,stream=False)
        payload.pop('max_completion_tokens',None)
        url = 'https://api.groq.com/openai/v1/chat/completions'
        headers = {'Authorization':'Bearer '+config[1]}
    attempt = reserve(db,run_id,provider,model)
    start = perf_counter()
    outcome, data, status, incoming, outgoing = 'network',{},502,None,None
    try:
        with httpx.Client(timeout=15,trust_env=False,follow_redirects=False) as client:
            response = client.post(url,headers=headers,json=payload)
        status = response.status_code
        data = response.json()
        outcome = 'ok' if response.is_success else 'http_'+str(status)
        usage = data.get('usageMetadata',{}) if provider=='gemini' else data.get('usage',{})
        incoming = usage.get('promptTokenCount' if provider=='gemini' else 'prompt_tokens')
        outgoing = usage.get('candidatesTokenCount' if provider=='gemini' else 'completion_tokens')
    except httpx.TimeoutException:
        outcome,status = 'timeout',504
    except (httpx.RequestError,ValueError):
        outcome,status = 'network',502
    finally:
        db.execute('''UPDATE retail.native_attempts SET finished_at=now(),outcome=%s,latency_ms=%s,
            input_tokens=%s,output_tokens=%s WHERE id=%s''',
            (outcome,round((perf_counter()-start)*1000),incoming,outgoing,attempt))
    # Error bodies may contain request details; expose a fixed code only.
    return JSONResponse(data if outcome=='ok' else {'error':{'message':outcome,'type':'provider_error'}},status_code=status)


async def request_body(request):
    expected = os.getenv('RETAILOPS_SERVICE_TOKEN','')
    supplied = request.headers.get('x-goog-api-key') or request.headers.get('authorization','').removeprefix('Bearer ') or request.query_params.get('key','')
    if not expected or not compare_digest(supplied,expected):
        raise HTTPException(401,'Native gateway authentication required')
    raw = await request.body()
    if len(raw)>65536:
        raise HTTPException(413,'Native request too large')
    try:
        body = json.loads(raw)
        if not isinstance(body,dict): raise ValueError()
        return body
    except ValueError:
        raise HTTPException(422,'Invalid native request') from None


def identity(value):
    try:
        model,run_id = value.rsplit('__',1)
        return model,UUID(run_id)
    except (ValueError,AttributeError):
        raise HTTPException(422,'Missing prepared run identity') from None


@router.post('/gemini/v1beta/models/{operation:path}')
async def gemini(operation: str, request: Request, db: DB):
    body = await request_body(request)
    if not operation.endswith(':generateContent'):
        raise HTTPException(422,'Only non-streaming generateContent is allowed')
    model,run_id = identity(operation.removesuffix(':generateContent'))
    return forward(db,run_id,'gemini',model,body)


@router.post('/groq/v1/chat/completions')
async def groq(request: Request, db: DB):
    body = await request_body(request)
    model,run_id = identity(body.get('model',''))
    return forward(db,run_id,'groq',model,body)
