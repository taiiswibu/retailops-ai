from staff_fixtures import headers as staff_headers, seed_staff
import asyncio
from decimal import Decimal

import httpx

from retailops.api.app import app
from retailops.automation import delivery, providers
from retailops.load import load
from test_load import database, processed_workbook, pytestmark


def test_approval_workflow(database, tmp_path, monkeypatch):
    _, processed = processed_workbook(tmp_path, "automation", 4.2)
    with database() as connection:
        snapshot = load(connection, processed)["source_sha256"]
        seed_staff(connection)
        monkeypatch.setenv("PGDATABASE", connection.info.dbname)

    for role in ("manager", "service", "admin"):
        monkeypatch.setenv(f"RETAILOPS_{role.upper()}_TOKEN", "fixture-" + role)
    monkeypatch.setenv("RETAILOPS_DELIVERY", "mock")
    monkeypatch.setenv("RETAILOPS_PROCESSED", str(processed))
    monkeypatch.setenv("RETAILOPS_FORECAST_DIR", str(tmp_path))
    deliveries = []

    def record(target, text):
        deliveries.append(text)
        if "test unknown" in text:
            return "unknown", None, "test_timeout"
        return "sent", "mock-1", None

    monkeypatch.setattr(delivery, "send", record)

    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://test/api/v1/automation/") as client:
            async def request(method, route, body=None, actor="manager", code=200):
                headers = staff_headers(actor)
                response = await client.request(method, route, json=body, headers=headers)
                assert response.status_code == code, response.text
                return response.json()

            await request("GET", "reports", actor=None, code=401)
            await request("GET", "reports", actor="service", code=403)
            assert len(await request("GET", "agents", actor="admin")) == 3
            filters = {"start": "2010-01-01", "end": "2010-01-02", "country": "United Kingdom"}
            payload = {"intent": "report-test", "filters": filters}
            run = await request("POST", "agents/sales/runs", payload)
            assert run == await request("POST", "agents/sales/runs", payload)
            await request("POST", "agents/sales/runs", {**payload, "filters": {}}, code=409)
            report_id = run["report_id"]
            path = "reports/" + report_id
            initial = await request("GET", path)
            content = initial["content"]
            assert content["snapshot"]["source_sha256"] == snapshot
            assert Decimal(content["comparison"]["current"]["net_gbp"]) == Decimal("12.6")
            assert content["comparison"]["comparable"] is False
            assert content["narration"] == "local-template"
            assert "12345" not in str(content)
            one, two = {"version": 1}, {"version": 2}
            await request("POST", path + "/send", one, code=409)
            await request("POST", path + "/submit", one)
            await request("POST", path + "/approve", one, actor="service", code=403)
            await request("POST", path + "/approve", one)
            await request("PATCH", path, {**one, "note": "Kiểm tra mã hủy"})
            await request("POST", path + "/send", one, code=409)
            await request("POST", path + "/send", two, code=409)
            await request("POST", path + "/submit", two)
            await request("POST", path + "/approve", two)

            async def enqueue():
                return await client.post(path + "/send", json=two, headers=staff_headers("manager"))

            received = await asyncio.gather(enqueue(), enqueue())
            assert sorted(item.status_code for item in received) == [200, 409]

            async def worker(execution):
                return await request("POST", "workflows/WF08", {"execution_id": execution}, actor="service")

            await asyncio.gather(worker("one"), worker("two"))
            await worker("one")
            assert deliveries and len(deliveries) == 1 and "Kiểm tra mã hủy" in deliveries[0]
            sent = await request("GET", path)
            assert sent["state"] == "sent"
            assert sent["deliveries"] == [{"version": 2, "mode": "mock", "status": "sent",
                                            "message_id": "mock-1", "error_code": None}]
            assert len(sent["versions"]) == len(sent["decisions"]) == 2
            empty = await request("POST", "agents/sales/runs",
                                  {"intent": "missing-data", "filters": {**filters, "country": "France"}})
            empty_report = (await request("GET", "reports/" + empty["report_id"]))["content"]
            assert empty_report["comparison"]["current"]["lines"] == 0
            assert empty_report["comparison"]["current"]["aov_gbp"] is None
            assert empty_report["comparison"]["comparable"] is False
            assert [row["action"] for row in sent["audit"]][-3:] == ["queued", "sending", "sent"]

            workflow = await request("POST", "workflows/WF05", {"execution_id": "daily-a", "slot": "2026-12-04"},
                                     actor="service")
            duplicate = await request("POST", "workflows/WF05", {"execution_id": "daily-b", "slot": "2026-12-04"},
                                      actor="service")
            assert duplicate["report_id"] == workflow["report_id"]
            pending = "reports/" + workflow["report_id"]
            await request("POST", pending + "/submit", one)
            await request("POST", pending + "/reject", {**one, "reason": "Thiếu chú thích"})
            await request("POST", pending + "/send", one, code=409)
            await request("PATCH", pending, {**one, "note": "test unknown"})
            await request("POST", pending + "/submit", two)
            await request("POST", pending + "/approve", two)
            await request("POST", pending + "/send", two)
            assert (await worker("attempt"))["status"] == "unknown"
            await worker("another")
            assert len(deliveries) == 2
            assert (await request("GET", pending))["state"] == "unknown"
            await request("PATCH", pending, {**two, "note": "test"}, code=409)
            redirected = await request("POST", "agents/sales/runs", {"intent": "changed-target"})
            redirected_path = "reports/" + redirected["report_id"]
            await request("POST", redirected_path + "/submit", one)
            await request("POST", redirected_path + "/approve", one)
            await request("POST", redirected_path + "/send", one)
            monkeypatch.setenv("RETAILOPS_DELIVERY", "telegram")
            monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fixture-token")
            monkeypatch.setenv("TELEGRAM_CHAT_ID", "123")
            assert (await worker("changed-target"))["status"] == "failed"
            assert (await request("GET", redirected_path))["deliveries"][0]["error_code"] == "approval_target_changed"
            assert len(deliveries) == 2
            monkeypatch.setenv("RETAILOPS_DELIVERY", "mock")

            for workflow_id in ("WF04", "WF06", "WF07"):
                result = await request("POST", f"workflows/{workflow_id}",
                                       {"execution_id": "fixture"}, actor="service")
                assert result["status"] == "succeeded", result



            check = await request("POST", "workflows/WF10", {"execution_id": "check:fixture"}, actor="service")
            assert check["status"] == "succeeded" and check["error_code"] == "manual_check"
            incident = await request("POST", "workflows/WF10",
                                     {"execution_id": "error:fixture", "trigger_error": True}, actor="service")
            assert incident["status"] == "failed" and incident["error_code"] == "n8n_execution_failed"

    asyncio.run(verify())
