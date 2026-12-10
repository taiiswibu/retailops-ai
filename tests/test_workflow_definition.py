"""The single Master stays passive until the owner explicitly enables schedules."""
import json
from pathlib import Path


def test_master_schedule_and_timeout_contract():
    workflow=json.loads((Path(__file__).resolve().parents[1]/'workflows/MASTER.json').read_text(encoding='utf-8-sig'))
    assert workflow['id']=='RetailOpsDay3Master'
    schedules=[n for n in workflow['nodes'] if n['type']=='n8n-nodes-base.scheduleTrigger']
    assert len(schedules)==4 and all(n.get('disabled') is True for n in schedules)
    assert workflow['settings']['timezone']=='Asia/Ho_Chi_Minh'
    qa=next(n for n in workflow['nodes'] if n['name']=='Run fixed Browser QA')
    assert workflow['settings']['executionTimeout']*1000>qa['parameters']['options']['timeout']>=180000
    assert workflow['connections']['Browser QA schedule (disabled)']['main'][0][0]['node']=='Browser QA scheduled identity'
    identity=next(n for n in workflow['nodes'] if n['name']=='Browser QA scheduled identity')
    assert "suite:'read_only'" in identity['parameters']['jsCode']
    assert 'fixture' not in identity['parameters']['jsCode']
