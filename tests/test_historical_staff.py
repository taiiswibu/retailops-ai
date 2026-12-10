"""Historical reports stay behind staff auth and use an isolated read dependency."""
import pytest

from retailops.api.app import app
from retailops.api.db import database as request_database
from staff_fixtures import ADMIN, MANAGER, SERVICE
from test_commerce import sandbox
from test_load import database, pytestmark
from test_operating_catalog import client, operating


@pytest.mark.anyio
async def test_historical_routes_require_staff_and_keep_legacy_closed(operating):
    def archive_fixture():
        with operating() as connection:
            connection.read_only = True
            yield connection

    app.dependency_overrides[request_database] = archive_fixture
    try:
        async with client() as browser:
            path = '/api/v1/store/staff/historical/data/snapshot'
            assert (await browser.get(path)).status_code == 401
            assert (await browser.get(path, headers=SERVICE)).status_code == 403
            for role in (ADMIN, MANAGER):
                response = await browser.get(path, headers=role)
                assert response.status_code == 200, response.text
                assert response.json()['mode'] == 'historical'
                assert response.json()['currency'] == 'GBP'
                assert (await browser.get('/api/v1/data/snapshot', headers=role)).status_code == 404
            assert (await browser.post(path, headers=ADMIN)).status_code == 405
    finally:
        app.dependency_overrides.pop(request_database, None)
