"""Patch only catalog nodes in the exported LIVE Master; preserve other 75-node state.

Read-only generator. Import the generated JSON through n8n CLI only after reviewing
the printed diff and keeping an untouched export for rollback.
"""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path


MASTER_ID = 'RetailOpsDay3Master'
JOB = 'Enqueue catalog job and return ID'
NOTE = 'Catalog · Collect, validate and review'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, default=Path('output/live-catalog-audit/n8n-workflows-runtime.json'))
    parser.add_argument('--template', type=Path, default=Path('workflows/MASTER.json'))
    parser.add_argument('--out', type=Path, default=Path('output/live-catalog-audit/master-catalog-patched.json'))
    args = parser.parse_args()
    old = next(w for w in json.loads(args.export.read_text(encoding='utf-8')) if w['id'] == MASTER_ID)
    new = json.loads(args.template.read_text(encoding='utf-8'))
    if old['id'] != new['id'] or not old['active']:
        raise RuntimeError('Wrong/inactive Master')
    result = deepcopy(old)
    changed = []
    for name in (JOB, NOTE):
        current = next(n for n in result['nodes'] if n['name'] == name)
        template = next(n for n in new['nodes'] if n['name'] == name)
        if current['id'] != template['id'] or current['type'] != template['type']:
            raise RuntimeError(f'Node identity changed: {name}')
        if current.get('credentials') != template.get('credentials'):
            raise RuntimeError(f'Credential binding changed: {name}')
        current['parameters'] = deepcopy(template['parameters'])
        changed.append(name)
    if any(not n.get('disabled') for n in result['nodes'] if n['type'].endswith('scheduleTrigger')):
        raise RuntimeError('A schedule is enabled; stop before import')
    if len(result['nodes']) != len(old['nodes']) or result['connections'] != old['connections']:
        raise RuntimeError('Topology changed unexpectedly')
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'id': result['id'], 'nodes': len(result['nodes']), 'active': result['active'],
                      'changed': changed, 'sha256': sha256(args.out.read_bytes()).hexdigest(),
                      'file': str(args.out)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
