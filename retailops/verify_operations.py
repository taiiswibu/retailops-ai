"""Run the requested, bounded TEST incident drill via the existing n8n Master."""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
from psycopg.rows import dict_row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('fault-run','retest'))
    parser.add_argument('--root',required=True)
    args=parser.parse_args()
    from retailops.demo_runtime import configure
    configure(args.root)
    from retailops.load import connect
    tree=Path(__file__).resolve().parents[1]
    out=tree/'output/playwright/openclaw'
    fault=tree/'output/playwright/quality-fixture/fault.json'
    fault.parent.mkdir(parents=True,exist_ok=True)
    with httpx.Client(trust_env=False,timeout=200) as client:
        mode=client.get('http://127.0.0.1:4181/api/v1/store/status').json()
        if mode.get('environment')!='TEST' or not mode.get('test_environment'):
            raise RuntimeError('Refusing drill outside isolated TEST')
        body={'key':str(uuid4()),'suite':'fixture'}
        if args.action=='retest':
            first=json.loads((out/'incident-drill-fail.json').read_text(encoding='utf-8'))
            report=first['incident']['result']['report_id']
            with connect() as db:
                db.row_factory=dict_row
                approved=db.execute('SELECT state,version FROM retail.reports WHERE id=%s',(report,)).fetchone()
            if approved!={'state':'approved','version':1}:
                raise RuntimeError('Manager must approve the exact incident report v1 before fixture repair')
            body['retest_of']=first['id']
        fault.write_text(json.dumps({'catalog_503':args.action=='fault-run','label':'TEST browser-local simulation'}),encoding='utf-8')
        response=client.post('http://127.0.0.1:5683/webhook/retailops-master-qa',
            headers={'X-RetailOps-Operations':os.environ['RETAILOPS_OPERATIONS_TOKEN']},json=body)
        if response.status_code!=200:
            raise RuntimeError(f'Master HTTP {response.status_code}; inspect results before retry')
        result=response.json()
        name='incident-drill-fail.json' if args.action=='fault-run' else 'incident-drill-retest.json'
        (out/name).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'action':args.action,'execution_id':result.get('execution_id'),'run_id':result.get('id'),
            'status':result.get('result',{}).get('status'),'simulated':result.get('result',{}).get('simulated'),
            'incident_report':result.get('incident',{}).get('result',{}).get('report_id') if result.get('incident') else None}))


if __name__=='__main__':main()
