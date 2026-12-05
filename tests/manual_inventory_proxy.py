"""Opt-in fault proxy for the isolated n8n inventory smoke test; never routes to live.

Run with the existing venv. Rewrite ONLY the isolated Master fixture's inventory
HTTP URLs to host.docker.internal:8002. First Agent run gets a simulated HTTP 503,
then requests reach the real test FastAPI/PostgreSQL. GET /evidence exposes counts.
"""
import httpx
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

app=FastAPI()
counts={'agent_requests':0,'simulated_503':0,'forwarded':0}
ALLOWED={'expire','run','delivery'}


@app.get('/evidence')
def evidence():
    return counts


@app.post('/api/v1/store/service/inventory/{operation}')
async def forward(operation: str, request: Request):
    if operation not in ALLOWED or request.headers.get('Authorization')!='Bearer fixture-service':
        return JSONResponse(status_code=403,content={'detail':'test scope only'})
    async with httpx.AsyncClient(timeout=15,trust_env=False) as client:
        status=await client.get('http://127.0.0.1:8001/api/v1/store/status')
        if not status.json().get('test_environment'):
            return JSONResponse(status_code=503,content={'detail':'Refuse non-test target'})
        if operation=='run':
            counts['agent_requests']+=1
            if counts['agent_requests']==1:
                counts['simulated_503']+=1
                return JSONResponse(status_code=503,content={'detail':'Simulated transient failure after expiration checkpoint'})
        result=await client.post('http://127.0.0.1:8001/api/v1/store/service/inventory/'+operation,
            headers={'Authorization':'Bearer fixture-service','Content-Type':'application/json'},content=await request.body())
        counts['forwarded']+=1
        return Response(status_code=result.status_code,content=result.content,media_type='application/json')


if __name__=='__main__':
    uvicorn.run(app,host='127.0.0.1',port=8002)
