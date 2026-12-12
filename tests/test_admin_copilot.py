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
