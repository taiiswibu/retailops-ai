from uuid import uuid4

import pytest

from test_load import database, pytestmark
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_operating_catalog import operating, client, SOURCE, ITEM

ROOT = "/api/v1/store/staff/inventory/"


@pytest.mark.anyio
async def test_supplier_crud_permissions_and_evidence(operating):
    async with client() as c:
        assert (await c.get(ROOT+"suppliers")).status_code == 401
        assert (await c.post(ROOT+"suppliers",headers=SERVICE,json={"code":"TEST","name":"TEST only"})).status_code == 403
        payload = {"code":"TEST","name":"TEST nhà cung cấp","contact":"test@example.invalid"}
        r = await c.post(ROOT+"suppliers",headers=ADMIN,json=payload)
        assert r.status_code == 201, r.text
        supplier = r.json()
        assert (await c.post(ROOT+"suppliers",headers=ADMIN,json=payload)).status_code == 409
        assert len((await c.get(ROOT+"suppliers?q=TEST&active=true&limit=1",headers=MANAGER)).json()["items"]) == 1
        changed = await c.put(ROOT+f"suppliers/{supplier['id']}",headers=MANAGER,json={**payload,"active":False})
        assert changed.json()["version"] == 2
        assert (await c.put(ROOT+f"suppliers/{supplier['id']}",headers=MANAGER,json=payload)).status_code == 409
        assert not (await c.get(ROOT+"suppliers?active=true",headers=ADMIN)).json()["items"]
        await c.post("/api/v1/store/staff/import",headers=ADMIN,json={"source":SOURCE,"items":[ITEM]})
        product = (await c.get("/api/v1/store/staff/products",headers=ADMIN)).json()["items"][0]
        link = {"product_id":product["id"],"evidence":"TEST confirmed supplier contract"}
        assert (await c.post(ROOT+f"suppliers/{supplier['id']}/products",headers=ADMIN,json=link)).status_code == 409
        await c.put(ROOT+f"suppliers/{supplier['id']}",headers=ADMIN,json={**payload,"expected_version":2})
        assert (await c.post(ROOT+f"suppliers/{supplier['id']}/products",headers=ADMIN,json=link)).status_code == 200
        d = (await c.get(ROOT+f"suppliers/{supplier['id']}",headers=ADMIN)).json()
        assert len(d["products"]) == 1 and len(d["audit"]) >= 3
        assert (await c.get(ROOT+f"suppliers/{uuid4()}",headers=ADMIN)).status_code == 404
