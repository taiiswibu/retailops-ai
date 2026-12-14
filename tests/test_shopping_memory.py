import numpy as np
import pytest
from psycopg.rows import dict_row
from test_load import database, pytestmark
from test_commerce import sandbox
from test_operating_catalog import operating, client
from test_checkout import stock, customer
from retailops.store import shopping_memory as memory
from retailops.store.shopping_retrieval import HybridIndex

ROOT = "/api/v1/store/memory"


@pytest.mark.anyio
async def test_opt_in_isolation_persistence_budget_and_clear(operating, monkeypatch):
    async with client() as buyer, client() as other, client() as guest:
        pid = await stock(buyer, monkeypatch, 3)
        assert (await guest.get(ROOT)).status_code == 401
        assert (await guest.post(ROOT + "/recommendations", json={})).status_code == 401
        await customer(buyer, "memory-owner@example.invalid")
        await customer(other, "memory-other@example.invalid")
        assert (await buyer.get(ROOT)).json()["enabled"] is False
        assert (await buyer.post(ROOT + "/preferences", json={"product_id": pid})).status_code == 409
        assert (await buyer.put(ROOT, headers={"X-RetailOps-Action": "other"}, json={"enabled": True})).status_code == 403
        assert (await buyer.put(ROOT, json={"enabled": True})).status_code == 200
        assert (await buyer.post(ROOT + "/preferences", json={"product_id": pid})).status_code == 200
        assert len((await buyer.post(ROOT + "/preferences", json={"product_id": pid})).json()["items"]) == 1
        assert (await other.get(ROOT)).json()["items"] == []
        assert (await other.put(ROOT, json={"enabled": True})).status_code == 200
        assert (await other.delete(ROOT + "/preferences/" + pid)).status_code == 200
        assert len((await buyer.get(ROOT)).json()["items"]) == 1
        assert (await buyer.post(ROOT + "/recommendations", json={"max_vnd": 1000})).json()["items"] == []
        assert (await buyer.post(ROOT + "/recommendations", json={"max_vnd": 20000})).json()["items"][0]["id"] == pid
        with operating() as db:
            db.row_factory = dict_row
            fake = HybridIndex(lambda texts: np.tile(np.ones(384, dtype=np.float32), (len(texts), 1)))
            assert memory.refresh_embeddings(db, fake)["updated"] == 1
            assert memory.refresh_embeddings(db, fake)["updated"] == 0
            assert db.execute("SELECT count(*) AS n FROM retail.shopping_product_embeddings").fetchone()["n"] == 1
        reply = (await buyer.post(ROOT + "/recommendations", json={})).json()
        assert reply["personalization"]["engine"] in ("numpy", "pgvector")
        assert reply["items"][0]["id"] == pid
        await buyer.post("/api/v1/store/logout")
        assert (await buyer.get(ROOT)).status_code == 401
        await buyer.post("/api/v1/store/login", json={"email": "memory-owner@example.invalid", "password": "checkout-test-password"})
        assert len((await buyer.get(ROOT)).json()["items"]) == 1
        assert (await buyer.delete(ROOT + "/preferences")).json()["items"] == []
        await buyer.post(ROOT + "/preferences", json={"product_id": pid})
        assert (await buyer.put(ROOT, json={"enabled": False})).json() == {"enabled": False, "limit": 20, "items": []}
        assert (await buyer.post(ROOT + "/recommendations", json={})).status_code == 409


def test_rank_is_bounded_and_never_recommends_unavailable():
    favorite = {"id": "a", "brand_id": "b", "category_id": "c"}
    candidates = [{"id": str(i), "brand_id": "b", "category_id": "c", "can_order": i != 0, "sale_vnd": 100}
                  for i in range(12)]
    assert len(memory.rank(candidates, [favorite], {})) == 5
    assert all(row["can_order"] for row in memory.rank(candidates, [favorite], {}))
