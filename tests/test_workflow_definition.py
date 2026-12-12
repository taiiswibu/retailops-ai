"""The single Master stays passive until the owner explicitly enables schedules."""
import json
from pathlib import Path


def test_master_schedule_and_timeout_contract():
    workflow=json.loads((Path(__file__).resolve().parents[1]/'workflows/MASTER.json').read_text(encoding='utf-8-sig'))
    assert workflow['id']=='RetailOpsDay3Master'
    schedules=[n for n in workflow['nodes'] if n['type']=='n8n-nodes-base.scheduleTrigger']
    assert len(schedules)==7 and all(n.get('disabled') is True for n in schedules)
    assert workflow['settings']['timezone']=='Asia/Ho_Chi_Minh'
    qa=next(n for n in workflow['nodes'] if n['name']=='Run fixed Browser QA')
    assert workflow['settings']['executionTimeout']*1000>qa['parameters']['options']['timeout']>=180000
    assert workflow['connections']['Browser QA schedule (disabled)']['main'][0][0]['node']=='Browser QA scheduled identity'
    identity=next(n for n in workflow['nodes'] if n['name']=='Browser QA scheduled identity')
    assert "suite:'read_only'" in identity['parameters']['jsCode']
    assert 'fixture' not in identity['parameters']['jsCode']

    expected = {"Morning stock report 08h": "0 8 * * *", "Daily system health 12h": "0 12 * * *",
                "Daily retail reports (disabled)": "0 18 * * *", "Evening AI operations 21h": "0 21 * * *"}
    for name, cron in expected.items():
        node = next(n for n in schedules if n["name"] == name)
        assert node["parameters"]["rule"]["interval"][0]["expression"] == cron
    for name in ("Scheduled stock scope", "Scheduled Sales scope", "Scheduled AI Ops scope"):
        assert workflow["connections"][name]["main"][0][0]["node"] == "Reporting agents"
    assert "Scheduled health receipt" not in workflow["connections"]


def test_schedule_patch_preserves_live_credentials_and_rejects_unexpected_edits():
    from copy import deepcopy
    from retailops.schedule_patch import patch, NEW_NODES, CHANGED_CODE, DAILY
    target = json.loads((Path(__file__).resolve().parents[1]/"workflows/MASTER.json").read_text(encoding="utf-8-sig"))
    live = deepcopy(target)
    live["nodes"] = [n for n in live["nodes"] if n["name"] not in NEW_NODES]
    live["connections"] = {k: v for k, v in live["connections"].items() if k not in NEW_NODES}
    live["connections"][DAILY] = {"main": [[{"node":"Reporting agents","type":"main","index":0}]]}
    for node in live["nodes"]:
        if node["name"] in CHANGED_CODE:
            node["parameters"]["jsCode"] = CHANGED_CODE[node["name"]]
        if node["name"] == "Run fixed Browser QA":
            node["credentials"] = {"httpHeaderAuth":{"id":"local-preserved","name":"Existing LIVE"}}
    patched = patch(live, target)
    health = next(n for n in patched["nodes"] if n["name"] == "Scheduled LIVE health")
    assert health["credentials"]["httpHeaderAuth"]["id"] == "local-preserved"
    assert patch(patched, target) == patched
    assert len(patched["nodes"]) == len(live["nodes"]) + len(NEW_NODES)
    import pytest
    changed = deepcopy(live)
    next(n for n in changed["nodes"] if n["name"] == "Reporting agents")["parameters"]["jsCode"] = "local edit"
    with pytest.raises(ValueError):
        patch(changed, target)
