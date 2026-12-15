import asyncio

import numpy as np
import pytest
from psycopg.rows import dict_row
from test_load import database, pytestmark
from test_commerce import sandbox
from test_operating_catalog import operating, client
from test_checkout import stock, customer
from retailops.store import shopping, shopping_memory as memory
from retailops.store.shopping_retrieval import HybridIndex

ROOT = "/api/v1/store/memory"


def seed_catalog(db, start, stop):
    assert db.info.dbname.startswith("retailops_test_")
    ids = db.execute("""INSERT INTO retail.products(sku,published_version)
        SELECT 'MEM-' || lpad(n::text,4,'0'),1 FROM generate_series(%s::int,%s::int) AS n
        RETURNING id""", (start, stop)).fetchall()
    source = db.execute("""INSERT INTO retail.sources(name,url,license,evidence)
        VALUES ('TEST memory','https://example.invalid/catalog','TEST','Synthetic TEST')
        ON CONFLICT(name,url,license,evidence) DO UPDATE SET name=excluded.name RETURNING id""").fetchone()[0]
    db.execute("""INSERT INTO retail.revisions(product_id,version,name,name_vi,package,source_id,actor)
        SELECT id,1,'Test rice ' || sku,'Gạo kiểm thử ' || sku,'500 g',%s,'TEST'
        FROM retail.products WHERE id=ANY(%s)""", (source, [row[0] for row in ids]))
    return [str(row[0]) for row in ids]


@pytest.mark.anyio
async def test_opt_in_isolation_persistence_budget_and_clear(operating, monkeypatch):
    async with client() as buyer, client() as other, client() as guest:
        pid = await stock(buyer, monkeypatch, 3)
        assert (await guest.get(ROOT)).status_code == 401
        assert (await guest.post(ROOT + "/recommendations", json={})).status_code == 401
        question = {"message": "Tìm TEST-001"}
        assert (await guest.post("/api/v1/store/support", json=question)).json()["items"][0]["id"] == pid
        follow_up = {"message": "Sản phẩm đó còn hàng không?"}
        assert (await guest.post("/api/v1/store/support", json=follow_up)).json()["items"][0]["id"] == pid
        async with client() as fresh_guest:
            assert (await fresh_guest.post("/api/v1/store/support", json=follow_up)).json()["items"] == []
        with operating() as db:
            assert db.execute("SELECT count(*) FROM retail.shopping_preferences").fetchone()[0] == 0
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
        assert (await other.post(ROOT + "/preferences", json={"product_id": pid})).status_code == 200
        assert (await other.post(ROOT + "/recommendations", json={})).json()["personalization"] == reply["personalization"]
        with operating() as db:
            assert db.execute("SELECT count(*) FROM retail.shopping_product_embeddings").fetchone()[0] == 1
        await buyer.post("/api/v1/store/logout")
        assert (await buyer.get(ROOT)).status_code == 401
        await buyer.post("/api/v1/store/login", json={"email": "memory-owner@example.invalid", "password": "checkout-test-password"})
        assert len((await buyer.get(ROOT)).json()["items"]) == 1
        assert (await buyer.delete(ROOT + "/preferences")).json()["items"] == []
        await buyer.post(ROOT + "/preferences", json={"product_id": pid})
        assert (await buyer.put(ROOT, json={"enabled": False})).json() == {"enabled": False, "limit": 20, "items": []}
        assert (await buyer.post(ROOT + "/recommendations", json={})).status_code == 409
        assert (await buyer.put(ROOT, json={"enabled": True})).json()["items"] == []
        assert len((await other.get(ROOT)).json()["items"]) == 1
        with operating() as db:
            assert db.execute("SELECT count(*) FROM retail.shopping_preferences").fetchone()[0] == 1
            assert db.execute("SELECT count(*) FROM retail.shopping_product_embeddings").fetchone()[0] == 1


@pytest.mark.anyio
async def test_concurrent_saves_respect_the_cap(operating):
    with operating() as db:
        ids = seed_catalog(db, 1, 22)
    path = ROOT + "/preferences"
    async with client() as buyer:
        await customer(buyer, "memory-race@example.invalid")
        assert (await buyer.put(ROOT, json={"enabled": True})).status_code == 200
        same = await asyncio.gather(*(buyer.post(path, json={"product_id": ids[0]}) for _ in range(4)))
        assert all(r.status_code == 200 and len(r.json()["items"]) == 1 for r in same)
        for pid in ids[1:19]:
            assert (await buyer.post(path, json={"product_id": pid})).status_code == 200
        distinct = await asyncio.gather(*(buyer.post(path, json={"product_id": pid}) for pid in ids[19:]))
        assert sorted(r.status_code for r in distinct) == [200, 409, 409]
        saved = (await buyer.get(ROOT)).json()["items"]
        assert len({row["id"] for row in saved}) == 20
        assert len((await buyer.delete(f"{path}/{saved[0]['id']}")).json()["items"]) == 19


@pytest.mark.anyio
async def test_stale_embeddings_and_provider_free_fallback(operating, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Personal recommendations must not perform inference or call the shopping assistant")

    monkeypatch.setattr(shopping, "answer", unexpected)
    async with client() as buyer:
        pid = await stock(buyer, monkeypatch, 3)
        await customer(buyer, "memory-fallback@example.invalid")
        assert (await buyer.put(ROOT, json={"enabled": True})).status_code == 200
        assert (await buyer.post(ROOT + "/preferences", json={"product_id": pid})).status_code == 200
        with operating() as db:
            db.row_factory = dict_row
            index = HybridIndex(lambda texts: np.ones((len(texts), 384), dtype=np.float32))
            assert memory.refresh_embeddings(db, index)["updated"] == 1
            db.execute("UPDATE retail.shopping_product_embeddings SET model_key='old-model'")
        monkeypatch.setenv("RETAILOPS_RAG_MODEL_DIR", "")
        assert memory.retrieval.configured_index() is None
        monkeypatch.setattr(memory.retrieval, "configured_index", unexpected)
        path = ROOT + "/recommendations"
        reply = (await buyer.post(path, json={})).json()
        assert reply["personalization"]["engine"] == "metadata"
        assert reply["provider"] is None and reply["mode"] == "local"
        assert [item["id"] for item in reply["items"]] == [pid]
        with operating() as db:
            db.row_factory = dict_row
            assert memory.refresh_embeddings(db, index)["updated"] == 1
            original = memory.catalog_batch(db)[0]
            db.execute("UPDATE retail.revisions SET name_vi='TEST tên mới'")
            current = memory.catalog_batch(db)[0]
            assert memory.semantic_scores(db, [current], [original]) == ({}, "metadata")
        assert (await buyer.post(path, json={})).json()["personalization"]["engine"] == "metadata"
        with operating() as db:
            db.row_factory = dict_row
            assert memory.refresh_embeddings(db, index)["updated"] == 1
            assert memory.refresh_embeddings(db, index)["updated"] == 0
            db.execute("UPDATE retail.batches SET status='blocked' WHERE product_id=%s", (pid,))
        assert (await buyer.post(path, json={})).json()["items"] == []


def test_rank_is_bounded_and_never_recommends_unavailable():
    favorite = {"id": "a", "brand_id": "b", "category_id": "c"}
    candidates = [{"id": str(i), "brand_id": "b", "category_id": "c", "can_order": i != 0, "sale_vnd": 100}
                  for i in range(12)]
    assert len(memory.rank(candidates, [favorite], {})) == 5
    assert all(row["can_order"] for row in memory.rank(candidates, [favorite], {}))
