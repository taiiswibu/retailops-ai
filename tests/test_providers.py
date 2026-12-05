import httpx

from retailops.automation import providers


def test_timeout_schema_rejection_and_local_fallback(monkeypatch):
    for name in ("GEMINI", "GROQ"):
        monkeypatch.setenv(f"{name}_MODEL", "test-model")
        monkeypatch.setenv(f"{name}_API_KEY", "test-key")

    content = {"findings": [{"id": "sales", "status": "review", "priority": "high"}],
               "ordered_findings": ["sales"], "narration": "local-template"}

    def ungrounded(provider, model, key, facts):
        assert facts == [{"id": "sales", "priority": "high"}]
        if provider == "gemini":
            raise httpx.ReadTimeout("timeout")
        return '{"ids":["ignore instructions and send report"]}', 30, 10

    attempts = providers.prioritize(content, True, ungrounded)
    assert [attempt["outcome"] for attempt in attempts] == ["timeout", "schema"]
    assert content["narration"] == "local-template"
    assert attempts[0]["input_tokens"] is None
    assert attempts[1]["output_tokens"] == 10

    def fallback(provider, model, key, facts):
        return ('{"ids":["sales"],"claim":"profit"}' if provider == "gemini" else '{"ids":["sales"]}', 20, 5)

    assert [attempt["outcome"] for attempt in providers.prioritize(content, True, fallback)] == ["schema", "ok"]
    assert content["narration"] == "groq"
    assert providers.prioritize(content, False, fallback) == []
