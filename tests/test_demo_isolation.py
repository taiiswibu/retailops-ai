"""Demo isolation must fail before opening an operational database."""
import os
import subprocess
import sys

import pytest

from retailops.load import connect


def test_demo_rejects_live_database(monkeypatch):
    monkeypatch.setenv("RETAILOPS_DEMO", "1")
    monkeypatch.setenv("PGDATABASE", "retailops")
    with pytest.raises(RuntimeError, match="dedicated"):
        connect()


def test_demo_sessions_have_distinct_cookie_names():
    code = "from retailops.staff import COOKIE; from retailops.commerce.auth import STORE_AUTH; print(COOKIE,STORE_AUTH[1])"
    names = []
    for demo in ("0", "1"):
        output = subprocess.check_output([sys.executable, "-c", code], env={**os.environ, "RETAILOPS_DEMO": demo}, text=True)
        names.append(output.strip().split())
    assert set(names[0]).isdisjoint(names[1])
    assert all(name.endswith("_demo") for name in names[1])
