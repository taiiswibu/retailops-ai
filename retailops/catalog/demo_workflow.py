"""Prepare a DEMO copy of Master without loading any LIVE credentials."""
import argparse
import json
from pathlib import Path


def prepare():
    root = Path(__file__).resolve().parents[2]
    workflow = json.loads((root / 'workflows/MASTER.json').read_text(encoding='utf-8'))
    workflow['name'] = 'DEMO · Master data automation acceptance'
    workflow['active'] = False
    workflow['settings'].pop('errorWorkflow', None)
    for node in workflow['nodes']:
        if node['name'] not in ('Queue catalog collection manually', 'Enqueue catalog job and return ID'):
            if node['type'] != 'n8n-nodes-base.stickyNote':
                node['disabled'] = True
            node.pop('credentials', None)
        if node['name'] == 'Enqueue catalog job and return ID':
            node['parameters']['url'] = 'http://host.docker.internal:8016/api/v1/store/service/collection/runs'
    return workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'MASTER-demo.json').write_text(json.dumps(prepare(), ensure_ascii=False, indent=2), encoding='utf-8')
    # Public isolated DEMO credential, already defined in demo_runtime.py. Never use for LIVE.
    credential = [{'id':'RetailOpsHeader01','name':'RetailOps service','type':'httpHeaderAuth',
                   'data':{'name':'Authorization','value':'Bearer demo-local-service-only'}}]
    (args.output / 'demo-credential.json').write_text(json.dumps(credential), encoding='utf-8')
    print('Prepared DEMO Master; unrelated branches disabled; LIVE credentials not accessed')


if __name__ == '__main__':
    main()
