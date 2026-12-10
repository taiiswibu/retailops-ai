"""Prepare a DEMO copy of Master without loading any LIVE credentials."""
import argparse
import json
from pathlib import Path


def prepare():
    root = Path(__file__).resolve().parents[2]
    workflow = json.loads((root / 'workflows/MASTER.json').read_text(encoding='utf-8'))
    workflow['name'] = 'DEMO · Master retail reporting and collection'
    workflow['active'] = False
    enabled = {'Queue catalog collection manually', 'Enqueue catalog job and return ID',
        'Generate drafts', 'Generate reporting drafts manually', 'Reporting agents', 'Loop reporting agents',
        'Retail report evidence', 'Gemini allowed and evidence ready', 'Groq allowed and evidence ready',
        'Use local report evidence', 'Validate report checkpoint', 'Save drafts to backend', 'Three drafts awaiting approval',
        'Validate Gemini selection', 'Validate Groq selection', 'Gemini evidence accepted', 'Groq evidence accepted',
        'Resume after manager queues','Read report ID and version','Deliver version via FastAPI',
        'Classify delivery outcome','Audit delivery','Master error monitor','Record retail execution failure','Groq prepared checkpoint'}
    enabled.update({'Request Browser QA manually','Run fixed Browser QA','QA observed failure',
                    'Propose incident for manager','QA evidence receipt'})
    enabled.update(n['name'] for n in workflow['nodes'] if n['name'].startswith('Inventory ') or n['name']=='Release expired holds')
    enabled.update(n['name'] for n in workflow['nodes'] if n['name'].startswith(('Reporting Agent', 'Decision_Center', 'KPI_'))
                   or n['name'] in ('Gemini Chat Model','Groq Chat Model','Gemini Structured IDs','Groq Structured IDs'))
    for node in workflow['nodes']:
        if node['name'] not in enabled:
            if node['type'] != 'n8n-nodes-base.stickyNote':
                node['disabled'] = True
            node.pop('credentials', None)
        if node['name'] in enabled:
            node.pop('disabled', None)
        # No model credential references from LIVE in the isolated DEMO copy.
        if node['name']=='Gemini Chat Model':
            node['credentials']={'googlePalmApi':{'id':'RetailOpsDemoGeminiGateway','name':'DEMO Gemini gateway'}}
        if node['name']=='Groq Chat Model':
            node['credentials']={'openAiApi':{'id':'RetailOpsDemoGroqGateway','name':'DEMO Groq gateway'}}
        # Redirect all HTTP/read tools in this isolated copy, never the LIVE workflow.
        if 'url' in node['parameters']:
            node['parameters']['url'] = node['parameters']['url'].replace('http://automation-api:8000', 'http://host.docker.internal:8016')
        options=node['parameters'].get('options',{})
        if 'baseURL' in options:
            options['baseURL']=options['baseURL'].replace('http://automation-api:8000','http://host.docker.internal:8016')
        if 'jsCode' in node['parameters']:
            node['parameters']['jsCode']=node['parameters']['jsCode'].replace('http://127.0.0.1:4173','http://127.0.0.1:4180')
        if node['type']=='n8n-nodes-base.scheduleTrigger':
            node['disabled']=True
    return workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'MASTER-demo.json').write_text(json.dumps(prepare(), ensure_ascii=False, indent=2), encoding='utf-8')
    # Public isolated DEMO credential, already defined in demo_runtime.py. Never use for LIVE.
    credential = [{'id':'RetailOpsHeader01','name':'RetailOps service','type':'httpHeaderAuth',
                   'data':{'name':'Authorization','value':'Bearer demo-local-service-only'}},
        {'id':'RetailOpsDemoGeminiGateway','name':'DEMO Gemini gateway','type':'googlePalmApi',
         'data':{'apiKey':'demo-local-service-only','host':'http://host.docker.internal:8016/api/v1/store/service/native/gemini'}},
        {'id':'RetailOpsDemoGroqGateway','name':'DEMO Groq gateway','type':'openAiApi',
         'data':{'apiKey':'demo-local-service-only','url':'http://host.docker.internal:8016/api/v1/store/service/native/groq/v1'}}]
    (args.output / 'demo-credential.json').write_text(json.dumps(credential), encoding='utf-8')
    print('Prepared DEMO Master: native model gateways, retail delivery, collection/inventory; schedules disabled; no LIVE credentials')


if __name__ == '__main__':
    main()
