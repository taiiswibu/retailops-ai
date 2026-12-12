import pytest
from fastapi import HTTPException
from retailops.automation.delivery import destination
from retailops.store.report_delivery import message_parts


def test_portfolio_telegram_opt_in(monkeypatch):
    monkeypatch.setenv("RETAILOPS_PORTFOLIO_MODE", "1")
    monkeypatch.setenv("RETAILOPS_DELIVERY", "telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fixture")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1234")
    monkeypatch.delenv("RETAILOPS_PORTFOLIO_TELEGRAM_ENABLED", raising=False)
    with pytest.raises(HTTPException):
        destination()
    monkeypatch.setenv("RETAILOPS_PORTFOLIO_TELEGRAM_ENABLED", "1")
    assert "PORTFOLIO" in message_parts("Báo cáo", destination())[0]
    assert "PORTFOLIO" not in message_parts("Báo cáo", ("mock", "", "local-test"))[0]
