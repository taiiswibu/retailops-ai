"""Bridge existing Windows worker to private OpenClaw. No new process or listener."""
import json
from pathlib import Path
from uuid import UUID

import httpx

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / "output/playwright/openclaw/state/.env.gateway"
PREFIX = "/api/v1/store/service/operations/copilot-jobs"


def step(name, status, detail=""):
    return {"name": name, "status": status, "detail": detail}


def gateway_token():
    for line in GATEWAY.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        if sep and key == "OPENCLAW_GATEWAY_TOKEN":
            return value.strip().strip('"').strip("'")
    raise ValueError("Gateway credential unavailable")


def details(document):
    if not isinstance(document, dict) or document.get("ok") is False:
        raise ValueError("Gateway rejected invocation")
    result = document.get("result", document)
    if not isinstance(result, dict) or result.get("isError"):
        raise ValueError("Tool failed")
    if "details" in result:
        return result["details"]
    parts = result.get("content", [])
    if len(parts) == 1 and parts[0].get("type") == "text":
        return json.loads(parts[0]["text"])
    raise ValueError("No structured tool result")


def invoke(client, tool, args=None):
    response = client.post("/tools/invoke", json={"tool": tool, "args": args or {}})
    response.raise_for_status()
    return details(response.json())


def observed_status(value):
    return value if value in ("PASS", "FAIL", "BLOCKED") else "BLOCKED"


def execute(job):
    run_id = str(UUID(job["id"]))
    task = job["task"]
    if task not in ("health", "qa", "recent", "reporting"):
        raise ValueError("Unknown fixed task")
    result = {"status": "failed", "steps": [], "reports": []}
    steps = result["steps"]
    try:
        token = gateway_token()
        if not token:
            raise ValueError("Gateway credential unavailable")
        with httpx.Client(base_url="http://127.0.0.1:18789", timeout=235,
                          trust_env=False, follow_redirects=False,
                          headers={"Authorization": "Bearer " + token}) as gateway:
            gateway.get("/readyz").raise_for_status()
            steps.append(step("OpenClaw Gateway", "PASS", "Loopback readiness"))
            if task == "health":
                data = invoke(gateway, "retailops_health")
                n8n = invoke(gateway, "retailops_n8n")
                steps.extend([step("FastAPI", observed_status(data["api"]["status"])),
                              step("Storefront", observed_status(data["frontend"]["status"])),
                              step("PostgreSQL", "PASS" if data.get("database_ok") is True else "BLOCKED"),
                              step("n8n readiness", observed_status(n8n["status"]),
                                   "Không xác nhận workflow đã publish")])
                result["status"] = "succeeded"
            elif task == "reporting":
                data = invoke(gateway, "retailops_copilot_reporting", {"key": run_id})
                if data.get("state") != "draft" or len(data["reports"]) != 3:
                    raise ValueError("Incomplete workflow")
                result["reports"] = [{"agent": item["agent"], "report_id": str(UUID(item["report_id"]))}
                                     for item in data["reports"]]
                result["execution_id"] = str(data["execution_id"])
                steps.append(step("n8n Master · Reporting", "DONE", "Đã nhận 3 mã báo cáo nháp"))
                steps.append(step("Approval Center", "DONE", "Chờ quản lý duyệt; chưa gửi Telegram"))
                result["status"] = "succeeded"
            elif task == "qa":
                data = invoke(gateway, "retailops_request_qa", {"key": run_id})
                result["qa_run_id"] = str(UUID(data["id"]))
                if data.get("execution_id"):
                    result["execution_id"] = str(data["execution_id"])
                qa = data.get("result") or {}
                scope = observed_status(qa.get("scope_status", qa.get("status")))
                steps.append(step("n8n Master · Browser QA", scope, "Xem bằng chứng trong Browser QA"))
                for check in qa.get("checks", [])[:15]:
                    steps.append(step(str(check.get("name", "check"))[:100], observed_status(check.get("status"))))
                result["status"] = "succeeded" if scope == "PASS" else "failed"
            else:
                rows = invoke(gateway, "retailops_reports")
                if not isinstance(rows, list):
                    raise ValueError("Invalid report metadata")
                for item in rows[:10]:
                    state = item.get("state")
                    steps.append(step(str(item.get("agent", "Agent"))[:100],
                                      "DONE" if state == "succeeded" else "FAIL" if state == "failed" else "BLOCKED",
                                      str(item.get("started_at", ""))[:80]))
                if not rows:
                    steps.append(step("Lịch sử Agent", "DONE", "Chưa có lượt chạy"))
                result["status"] = "succeeded"
    except (OSError, httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        steps.append(step("Tác vụ chưa xác nhận", "BLOCKED", "Kiểm tra Gateway/n8n và lịch sử trước khi thử lại"))
        result.pop("execution_id", None)
        result.pop("qa_run_id", None)
        result["reports"] = []
    return result


def loop(token, stop):
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15, trust_env=False, follow_redirects=False,
                      headers={"X-RetailOps-Operations": token}) as client:
        while not stop.is_set():
            try:
                mode = client.get("/api/v1/store/status").json()
                if mode.get("environment") != "LIVE" or not mode.get("operating"):
                    raise ValueError("LIVE required")
                response = client.post(PREFIX + "/claim")
                response.raise_for_status()
                job = response.json()
                if job:
                    result = execute(job)
                    path = PREFIX + "/" + str(UUID(job["id"])) + "/complete"
                    for attempt in range(2):
                        try:
                            client.post(path, json=result).raise_for_status()
                            break
                        except httpx.RequestError:
                            if attempt:
                                raise
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                pass
            stop.wait(3)
