"""Stage the schedule-only changes into the existing local Master (no publish)."""
import argparse
from copy import deepcopy
from getpass import getpass
import json
import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
MASTER = "RetailOpsDay3Master"
URL = "http://127.0.0.1:5678/api/v1/workflows/" + MASTER
NEW_NODES = ["Scheduled Sales scope","Morning stock report 08h","Scheduled stock scope","Evening AI operations 21h","Scheduled AI Ops scope","Daily system health 12h","Scheduled LIVE health","Scheduled health receipt"]
CHANGED_CODE = {
    "Reporting agents": "const b=$input.first().json.body??{}; if(Object.keys(b).some(k=>!['start','end'].includes(k))) throw new Error('Only start/end allowed'); return ['sales','admin','ai-ops'].map(agent=>({json:{agent,start:b.start??null,end:b.end??null,execution_id:String($execution.id)}}));",
    "Three drafts awaiting approval": "const reports=$input.all().map(i=>({agent:i.json.evidence.agent,report_id:i.json.report_id})); if(reports.length!==3||reports.some(r=>!r.report_id)) throw new Error('Expected three saved drafts');return [{json:{execution_id:String($execution.id),state:'draft',reports,delivery:'requires_version_approval_queue'}}];",
}
DAILY = "Daily retail reports (disabled)"


def patch(current, target):
    if current.get("id") != MASTER or target.get("id") != MASTER:
        raise ValueError("Master ID mismatch")
    if current.get("settings", {}).get("timezone") != "Asia/Ho_Chi_Minh":
        raise ValueError("Check workflow timezone before update")
    result = deepcopy(current)
    live = {n["name"]: n for n in result["nodes"]}
    desired = {n["name"]: n for n in target["nodes"]}
    if len(live) != len(result["nodes"]):
        raise ValueError("Duplicate node names")
    if DAILY not in live or live[DAILY].get("disabled") is not True:
        raise ValueError("Existing daily schedule must be disabled first")
    if any(n.get("disabled") is not True for n in live.values()
           if n.get("type") == "n8n-nodes-base.scheduleTrigger"):
        raise ValueError("Existing schedules must remain disabled during staging")
    for name, old_code in CHANGED_CODE.items():
        if name not in live or live[name]["id"] != desired[name]["id"]:
            raise ValueError("Expected node missing: " + name)
        code = live[name]["parameters"]["jsCode"]
        if code not in (old_code, desired[name]["parameters"]["jsCode"]):
            raise ValueError("Local code differs; preserve it: " + name)
        live[name]["parameters"]["jsCode"] = desired[name]["parameters"]["jsCode"]
    old_link = {"main": [[{"node": "Reporting agents", "type": "main", "index": 0}]]}
    if result["connections"].get(DAILY) not in (old_link, target["connections"][DAILY]):
        raise ValueError("Daily schedule connection differs; preserve it")
    result["connections"][DAILY] = deepcopy(target["connections"][DAILY])
    qa = live.get("Run fixed Browser QA", {})
    cred = qa.get("credentials")
    if not cred:
        raise ValueError("Existing operations credential missing")
    for name in NEW_NODES:
        wanted = deepcopy(desired[name])
        if name == "Scheduled LIVE health":
            wanted["credentials"] = deepcopy(cred)
        existing = live.get(name)
        if existing is not None:
            if existing != wanted:
                raise ValueError("Existing schedule node differs: " + name)
        else:
            if any(n["id"] == wanted["id"] for n in result["nodes"]):
                raise ValueError("New node ID collision")
            result["nodes"].append(wanted)
        expected_link = target["connections"].get(name)
        if name in result["connections"] and result["connections"][name] != expected_link:
            raise ValueError("Schedule connection differs: " + name)
        if expected_link is not None:
            result["connections"][name] = deepcopy(expected_link)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Stage changes; does not publish or activate")
    args = parser.parse_args()
    key = os.getenv("N8N_API_KEY", "").strip() or getpass("n8n API key (local, hidden): ").strip()
    if not key:
        raise SystemExit("No API key; no change")
    target = json.loads((ROOT / "workflows/MASTER.json").read_text(encoding="utf-8-sig"))
    try:
        with httpx.Client(timeout=20, trust_env=False, follow_redirects=False,
                          headers={"X-N8N-API-KEY": key}) as client:
            response = client.get(URL)
            response.raise_for_status()
            current = response.json()
            updated = patch(current, target)
            print("Master:", MASTER, "| nodes:", len(current["nodes"]), "->", len(updated["nodes"]))
            print("08h stock; 12h health; 18h sales; 21h AI Ops. All disabled until owner enables and publishes.")
            if not args.apply:
                print("PREVIEW ONLY — no change")
                return
            if current["nodes"] == updated["nodes"] and current["connections"] == updated["connections"]:
                print("Already staged; no change")
                return
            if input("Type STAGE to update this existing Master only: ").strip() != "STAGE":
                print("Cancelled")
                return
            latest = client.get(URL)
            latest.raise_for_status()
            if latest.json() != current:
                raise ValueError("Workflow changed; reopen and inspect")
            # Existing name/settings and credentials preserved. Never create a workflow.
            payload = {k: updated[k] for k in ("name", "nodes", "connections", "settings")}
            # n8n 2.x may republish an active workflow on PUT by default.
            # Stage only; do not request publish permission or change live triggers.
            response = client.put(URL, params={"publishIfActive": "false"}, json=payload)
            response.raise_for_status()
            check = client.get(URL)
            check.raise_for_status()
            verified = check.json()
            names = {n["name"]: n for n in verified["nodes"]}
            if any(name not in names for name in NEW_NODES) or any(
                n.get("disabled") is not True for n in verified["nodes"]
                if n.get("type") == "n8n-nodes-base.scheduleTrigger"
            ):
                raise ValueError("Staged workflow verification failed; inspect UI")
            if any(names[name]["parameters"]["jsCode"] != updated_node["parameters"]["jsCode"]
                   for name in CHANGED_CODE for updated_node in updated["nodes"] if updated_node["name"] == name):
                raise ValueError("Reporting code verification failed; inspect UI")
            print("SCHEDULES STAGED — review and publish manually in n8n")
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 403:
            # A previous PUT may have saved a draft even if publication was refused.
            print("HTTP 403: check workflow:update scope and project edit permission.")
            print("The draft may already be saved. Reopen the existing Master or run preview; do not recreate or republish blindly.")
        raise SystemExit(f"n8n HTTP {error.response.status_code}; inspect Master/API permission before retry") from None
    except (httpx.RequestError, ValueError, KeyError, TypeError) as error:
        print("Stopped; inspect current Master before retry. No automatic retry.")
        if isinstance(error, ValueError) and not isinstance(error, json.JSONDecodeError):
            print(str(error))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
