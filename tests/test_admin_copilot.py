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
    assert propose("Các dịch vụ còn ổn chứ?") == (None, "fixed_intent")
