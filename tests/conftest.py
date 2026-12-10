import pytest


@pytest.fixture(autouse=True)
def explicit_archive_baseline(monkeypatch):
    # The original regression suite deliberately exercises the archive.
    # Operating-store fixtures select the operational mode explicitly.
    monkeypatch.setenv("RETAILOPS_OPERATING_STORE", "0")
