"""Safety boundary: a seed invocation must fail before contacting LIVE."""
from types import SimpleNamespace

import pytest

from retailops import demo_seed


def test_rejects_live_database_before_source_is_contacted(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Source must not be contacted with unsafe destination")
    monkeypatch.setattr(demo_seed.psycopg, "connect", forbidden)
    with pytest.raises(RuntimeError, match="retailops_demo"):
        demo_seed.copy_catalog(SimpleNamespace(info=SimpleNamespace(dbname="retailops")), "unused")


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000", "http://example.org:8016"])
def test_rejects_live_or_remote_api_before_database_access(monkeypatch, url):
    monkeypatch.setattr("sys.argv", ["demo_seed", "--api", url])
    def forbidden():
        pytest.fail("Database must not be contacted for an unsafe API")
    monkeypatch.setattr(demo_seed, "connect", forbidden)
    with pytest.raises(SystemExit):
        demo_seed.main()
