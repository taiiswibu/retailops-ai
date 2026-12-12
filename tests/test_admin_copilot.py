from uuid import uuid4
import pytest
from pydantic import ValidationError
from retailops.store.copilot import route, RequestTask, Completion
from retailops.copilot_worker import details

@pytest.mark.parametrize("text,expected", [
    ("Kiểm tra hệ thống giúp tôi", "health"),
    ("Kiểm thử website", "qa"),
    ("Tạo báo cáo quản trị", "reporting"),
    ("Kiểm tra tồn kho", "reporting"),
    ("Xem lịch sử Agent", "recent"),
    ("Gửi báo cáo Telegram", "approval"),
    ("Không chạy kiểm thử website", None),
    ("Xóa dữ liệu", None),
    ("Xin chào", None),
    ("Thử xem trang mua sắm có hoạt động bình thường không", "qa"),
    ("Thử xem trang mua sắm có hoạt động bình thường không?", "qa"),
    ("Các dịch vụ của cửa hàng còn ổn chứ?", "health"),
    ("Cho tôi biết tình hình kinh doanh hiện tại", "reporting"),
    ("Không kiểm tra trang mua sắm có hoạt động bình thường không", None),
    ("Có xóa dữ liệu không?", None),
    ("Có gửi báo cáo Telegram không?", "approval"),
])
def test_route(text, expected):
    assert route(text) == expected

def test_closed_schema():
    with pytest.raises(ValidationError):
        RequestTask(message="Kiểm tra hệ thống", key=uuid4(), url="https://example.com")
    with pytest.raises(ValidationError):
        Completion(status="succeeded", steps=[{"name":"x","status":"PASS"}], token="unexpected")

def test_gateway_result():
    assert details({"ok": True, "result": {"details": {"state":"draft"}}}) == {"state":"draft"}
    with pytest.raises(ValueError):
        details({"ok":False})


def test_model_enum_and_restricted_text():
    from retailops.store.copilot import parse_model_choice, safe_model_text, restricted
    def reply(value):
        return {"choices": [{"message": {"content": value}}]}
    assert parse_model_choice(reply("health")) == "health"
    assert parse_model_choice(reply("none")) is None
    for value in ("health reporting", "send_telegram", '{"task":"health"}'):
        with pytest.raises(ValueError):
            parse_model_choice(reply(value))
    assert restricted("Gửi báo cáo Telegram") == "approval"
    assert restricted("Xóa dữ liệu") == "blocked"
    assert not safe_model_text("Kiểm tra API key abc")
    assert not safe_model_text("Kiểm tra email name@example.invalid")
    assert safe_model_text("Các dịch vụ còn ổn chứ?")


def test_signed_plan_is_bound_to_task_key_actor():
    from fastapi import HTTPException
    from retailops.store.copilot import sign_plan, verify_plan
    key = uuid4()
    token = sign_plan("health", "llm_groq", key, "manager", "local-test-secret")
    assert verify_plan(token, "health", key, "manager", "local-test-secret") == "llm_groq"
    for task, k, actor in (("reporting", key, "manager"), ("health", uuid4(), "manager"), ("health", key, "admin")):
        with pytest.raises(HTTPException):
            verify_plan(token, task, k, actor, "local-test-secret")


def test_planner_disabled_uses_fixed_intent(monkeypatch):
    from retailops.store.copilot import propose
    monkeypatch.setenv("RETAILOPS_COPILOT_LLM_ENABLED", "0")
    assert propose("Kiểm tra hệ thống") == ("health", "fixed_intent")
    assert propose("Các dịch vụ còn ổn chứ?") == ("health", "fixed_intent")
    assert propose("Thử xem trang mua sắm có hoạt động bình thường không") == ("qa", "fixed_intent")


def test_interrogative_reaches_model_gateway(monkeypatch):
    import httpx
    from retailops.store import copilot, native_reporting
    monkeypatch.setenv("RETAILOPS_COPILOT_LLM_ENABLED", "1")
    monkeypatch.setenv("RETAILOPS_OPERATIONS_TOKEN", "local-test-token")
    monkeypatch.setattr(native_reporting, "settings", lambda: {"groq": ("test-model", "unused")})
    calls = []
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, url, **kwargs):
            calls.append(url)
            return httpx.Response(200, request=httpx.Request("POST", url),
                                  json={"choices": [{"message": {"content": "qa"}}]})
    monkeypatch.setattr(copilot.httpx, "Client", Client)
    question = "Thử xem trang mua sắm có hoạt động bình thường không"
    assert copilot.safe_model_text(question)
    assert copilot.propose(question) == ("qa", "llm_groq")
    assert copilot.propose("Không chạy kiểm thử website") == (None, "fixed_intent")
    assert copilot.propose("Có xóa dữ liệu không?") == (None, "fixed_intent")
    assert len(calls) == 1
