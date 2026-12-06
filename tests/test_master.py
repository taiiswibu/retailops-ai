from staff_fixtures import headers as staff_headers, seed_staff
from asyncio import gather

import httpx
import pytest

from retailops.api.app import app
from retailops.automation import delivery, providers
from retailops.load import load
from test_load import database, processed_workbook, pytestmark


@pytest.mark.anyio
async def test_master_evidence_and_version_bound_delivery(database, tmp_path, monkeypatch):
    _, processed = processed_workbook(tmp_path, "master", 4.2)
    with database() as connection:
        snapshot = load(connection, processed)["source_sha256"]
        seed_staff(connection)
        monkeypatch.setenv("PGDATABASE", connection.info.dbname)
    monkeypatch.setenv("RETAILOPS_PROCESSED", str(processed))
    monkeypatch.setenv("RETAILOPS_FORECAST_DIR", str(tmp_path))
    monkeypatch.setenv("RETAILOPS_MANAGER_TOKEN", "fixture-manager")
    monkeypatch.setenv("RETAILOPS_SERVICE_TOKEN", "fixture-service")
    monkeypatch.setenv("RETAILOPS_DELIVERY", "mock")
    monkeypatch.setenv("RETAILOPS_N8N_LLM", "gemini")
    monkeypatch.setenv("GEMINI_MODEL", "fixture-model")
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-key")
    monkeypatch.delenv("RETAILOPS_MASTER_WEBHOOK_URL", raising=False)

    deliveries = []
    dispatches = []

    def send(target, text):
        deliveries.append(text)
        return "sent", "mock-master", None

    def notify(report_id, version):
        dispatches.append((str(report_id), version))
        return "accepted"

    def unexpected_provider(*args):
        pytest.fail("Master cannot use the legacy Python provider")

    monkeypatch.setattr(delivery, "send", send)
    monkeypatch.setattr(delivery, "notify_workflow", notify)
    monkeypatch.setattr(providers, "prioritize", unexpected_provider)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://test/api/v1/automation/") as client:
        async def call(method, path, body=None, role="service", status=200, params=None):
            response = await client.request(method, path, json=body, params=params,
                                            headers=staff_headers(role))
            assert response.status_code == status, response.text
            return response.json()

        context = await call("GET", "master/context")
        assert context["snapshot"] == snapshot and context["models"] == {"gemini": "fixture-model"}
        preview = await call("GET", "master/analysis/sales")
        ids = [row["id"] for row in preview["data"]["findings"] if row["status"] != "insufficient_data"]
        request = {"execution_id": "31", "snapshot": snapshot, "fingerprint": preview["fingerprint"],
                   "provider": "gemini", "ids": ids[:1]}
        await call("POST", "master/reports/sales", request, status=422)
        query = {"execution_id": "32", "provider": "gemini", "snapshot": snapshot}
        tools = ("kpi", "products", "customers", "decisions", "forecast")
        for tool in tools:
            evidence = await call("GET", f"master/tools/{tool}", params=query)
            assert evidence["snapshot"] == snapshot
        await call("GET", "master/tools/decisions", params=query, status=409)
        await call("GET", "master/tools/decisions", params=query, role="manager", status=403)
        await call("POST", "master/reports/sales", {**request, "execution_id": "32", "ids": ["invented"]}, status=422)
        await call("POST", "master/reports/sales",
                   {**request, "execution_id": "33", "fingerprint": "0" * 64}, status=409)

        query["execution_id"] = "34"
        await call("GET", "master/tools/decisions", params=query)
        body = {**request, "execution_id": "34"}
        created = await call("POST", "master/reports/sales", body)
        assert await call("POST", "master/reports/sales", body) == created
        report_id = created["report_id"]
        path = f"reports/{report_id}"
        draft = await call("GET", path, role="manager")
        assert draft["content"]["comparison"] == preview["data"]["comparison"]
        assert draft["content"]["narration"] == "n8n-gemini"
        assert draft["content"]["ordered_findings"][0] == ids[0]
        payload = {"report_id": report_id, "version": 1}
        no_approval = await call("POST", "master/delivery", payload)
        assert no_approval["status"] == "blocked"
        await call("POST", path + "/submit", {"version": 1}, role="manager")
        await call("POST", path + "/approve", {"version": 1}, role="manager")
        assert (await call("POST", path + "/send", {"version": 1}, role="manager"))["dispatch"] == "accepted"
        assert dispatches == [(report_id, 1)]
        assert (await call("POST", "master/delivery", {**payload, "version": 2}))["status"] == "blocked"
        await call("POST", "master/delivery", payload, role="manager", status=403)
        responses = await gather(*(call("POST", "master/delivery", payload) for _ in range(2)))
        assert sorted(result["status"] for result in responses) == ["blocked", "sent"]
        assert len(deliveries) == 1
        sent = await call("GET", path, role="manager")
        assert sent["deliveries"][0]["message_id"] == "mock-master"


@pytest.fixture
def anyio_backend():
    return "asyncio"
