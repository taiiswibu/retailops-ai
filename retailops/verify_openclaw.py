"""Inspect the real pinned Gateway without exposing tokens or arbitrary CLI input."""
import argparse
import json
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import httpx


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('agent','tools'))
    p.add_argument('--root',required=True)
    p.add_argument('--provider',choices=('groq','gemini'),default='groq')
    args=p.parse_args()
    tree=Path(__file__).resolve().parents[1]
    out=tree/'output/playwright/openclaw'
    state=out/'state'
    env={k:v for k,v in os.environ.items() if k.upper() in {'PATH','SYSTEMROOT','WINDIR','TEMP','TMP','LOCALAPPDATA','USERPROFILE','PROGRAMFILES','PROGRAMFILES(X86)'}}
    env.update(OPENCLAW_STATE_DIR=str(state),OPENCLAW_CONFIG_PATH=str(state/'openclaw.json'),OPENCLAW_LOAD_SHELL_ENV='0')
    for f in [state/'.env.gateway',Path(args.root)/'.env.demo-operations']:
        for line in f.read_text(encoding='utf-8').splitlines():
            key,sep,value=line.partition('=')
            if sep and key in {'OPENCLAW_GATEWAY_TOKEN','RETAILOPS_OPERATIONS_TOKEN'}:env[key]=value
    if args.action=='agent':
        config=json.loads((state/'openclaw.json').read_text(encoding='utf-8'))
        provider='retailops-'+args.provider
        model=provider+'/'+config['models']['providers'][provider]['models'][0]['id']
        command=['node',str(out/'runtime/node_modules/openclaw/openclaw.mjs'),'agent','--session-id','retailops-acceptance-'+uuid4().hex,
                 '--model',model,'--message','Call retailops_health exactly once. Then state the observed DEMO status and revision. Use no other tools.',
                 '--json','--timeout','60']
        try:
            result=subprocess.run(command,cwd=tree,env=env,capture_output=True,text=True,encoding='utf-8',timeout=100,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except subprocess.TimeoutExpired:
            (out/f'agent-{args.provider}.json').write_text(json.dumps({'status':'BLOCKED','code':'cli_deadline','provider':args.provider}),encoding='utf-8')
            print('OpenClaw agent BLOCKED: deadline; inspect reservations before retry. No automatic retry.')
            return
        (out/f'agent-{args.provider}.json').write_text(result.stdout,encoding='utf-8')
        (out/f'agent-{args.provider}-error.txt').write_text(result.stderr,encoding='utf-8')
        print('OpenClaw agent',args.provider,'exit',result.returncode,'artifact',f'agent-{args.provider}.json')
        try:
            document=json.loads(result.stdout)
            print(json.dumps({'status':document.get('status'), 'error':document.get('error'),
                              'meta':document.get('result',{}).get('meta',{}).get('agentMeta')},ensure_ascii=True))
        except ValueError:
            print('CLI did not return a JSON document; inspect local artifact.')
        return
    evidence={}
    with httpx.Client(base_url='http://127.0.0.1:18789',trust_env=False,timeout=230,
                      headers={'Authorization':'Bearer '+env['OPENCLAW_GATEWAY_TOKEN']}) as client:
        for tool in ['retailops_health','retailops_n8n','retailops_reports','retailops_results','retailops_propose_incident','retailops_request_qa']:
            arguments={}
            if tool=='retailops_propose_incident':arguments={'run_id':json.loads((out/'incident-drill-fail.json').read_text())['id']}
            if tool=='retailops_request_qa':arguments={'key':str(uuid4())}
            response=client.post('/tools/invoke',json={'tool':tool,'args':arguments})
            evidence[tool]={'http_status':response.status_code,'body':response.json()}
            print(tool,response.status_code)
        for tool in ['exec','read','write','edit','browser','web_fetch','cron','gateway','nodes','message','sessions_spawn']:
            response=client.post('/tools/invoke',json={'tool':tool,'args':{}})
            evidence[tool]={'http_status':response.status_code}
            print('denied',tool,response.status_code)
    (out/'tool-calls.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
