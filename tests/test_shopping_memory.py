import asyncio

import numpy as np
import pytest
from psycopg.errors import UndefinedTable
from psycopg.rows import dict_row
from test_load import database, pytestmark
from test_commerce import sandbox
from test_operating_catalog import operating, client
from test_checkout import stock, customer
from retailops.store import conversation_memory, shopping, shopping_memory as memory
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
        assert (await buyer.put(ROOT, json={"enabled": False})).json() == {
            "enabled": False, "limit": 20, "items": [], "conversation_limit": 20, "conversation_items": []}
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


@pytest.mark.anyio
async def test_conversation_confirm_recall_override_and_forget(operating, monkeypatch):
    async def ask(c, message):
        response = await c.post("/api/v1/store/support", json={"message": message})
        assert response.status_code == 200, response.text
        return response.json()

    def unexpected(*args, **kwargs):
        pytest.fail("Personal memory must never use the model")

    monkeypatch.setattr(shopping.providers, "shopping_call", unexpected)
    monkeypatch.setenv("RETAILOPS_SHOPPING_ENABLED", "0")
    statement = "Tôi thường mua trà ô long dưới 30.000đ, hãy nhớ"
    async with client() as buyer, client() as other:
        tea = await stock(buyer, monkeypatch)
        with operating() as db:
            coffee = seed_catalog(db, 1, 1)[0]
            db.execute("UPDATE retail.revisions SET name='Oolong tea',name_vi='Trà ô long' WHERE product_id=%s", (tea,))
            db.execute("UPDATE retail.revisions SET name='Coffee',name_vi='Cà phê' WHERE product_id=%s", (coffee,))
            db.execute("INSERT INTO retail.sale_prices(product_id,version,amount_vnd,evidence,actor) VALUES (%s,1,17000,'TEST','TEST')", (coffee,))
            lot = db.execute("INSERT INTO retail.batches(product_id,supplier_lot,source_evidence) VALUES (%s,'TEST','TEST') RETURNING id", (coffee,)).fetchone()[0]
            db.execute("INSERT INTO retail.stock_movements(product_id,batch_id,kind,quantity,evidence,actor) VALUES (%s,%s,'receipt',4,'TEST','TEST')", (coffee, lot))
        assert "memory_proposal" not in await ask(buyer, statement)
        await customer(buyer, "conversation-owner@example.invalid")
        await customer(other, "conversation-other@example.invalid")
        assert "memory_proposal" not in await ask(buyer, statement)
        for account in (buyer, other):
            assert (await account.put(ROOT, json={"enabled": True})).status_code == 200
        for message in ("Trà ô long còn hàng không?", "Tôi thích dùng địa chỉ 123, hãy nhớ",
                        "Tôi thường mua trà ô long cho người bị dị ứng, hãy nhớ"):
            assert "memory_proposal" not in await ask(buyer, message)

        proposal = (await ask(buyer, statement))["memory_proposal"]
        decision = f"{ROOT}/conversation/{proposal['id']}/decision"
        assert proposal["max_vnd"] == 30000
        assert not (await buyer.get(ROOT)).json()["conversation_items"]
        assert (await other.post(decision, json={"accepted": True})).status_code == 409
        assert (await buyer.post(decision, json={"accepted": True}, headers={"X-RetailOps-Action": "other"})).status_code == 403
        assert not (await buyer.post(decision, json={"accepted": False})).json()["conversation_items"]
        assert (await buyer.post(decision, json={"accepted": True})).status_code == 409
        proposal = (await ask(buyer, statement))["memory_proposal"]
        path = f"{ROOT}/conversation/{proposal['id']}/decision"
        item = (await buyer.post(path, json={"accepted": True})).json()["conversation_items"][0]
        assert item["label"] == "Trà ô long"
        assert (await buyer.post(path, json={"accepted": True})).status_code == 409
        await buyer.post("/api/v1/store/logout")
        assert (await buyer.get(ROOT)).status_code == 401
        await buyer.post("/api/v1/store/login", json={"email": "conversation-owner@example.invalid", "password": "checkout-test-password"})
        reply = await ask(buyer, "Gợi ý đồ uống")
        assert reply["provider"] is None and reply["attempts"] == []
        assert reply["personalization"]["sources"] == ["Trà ô long"]
        assert [line["id"] for line in reply["items"]] == [tea]
        reply = await ask(buyer, "Tìm cà phê dưới 20.000đ")
        assert reply["budget_vnd"] == 20000 and "personalization" not in reply
        assert [line["id"] for line in reply["items"]] == [coffee]
        reply = await ask(buyer, "Tìm cà phê dưới 10.000đ")
        assert not reply["items"] and "personalization" not in reply
        assert "cà phê" in reply["answer"] and "10.000" in reply["answer"] and not reply["attempts"]
        assert "personalization" not in await ask(buyer, "Gợi ý đồ uống dưới 10.000đ")
        assert "personalization" not in await ask(other, "Gợi ý đồ uống")
        assert "personalization" not in await ask(buyer, "Đơn của tôi")
        assert "personalization" not in await ask(buyer, "Chính sách thanh toán")
        with operating() as db:
            db.execute("UPDATE retail.batches SET status='blocked' WHERE product_id=%s", (tea,))
        assert "personalization" not in await ask(buyer, "Gợi ý đồ uống")

        def unavailable(*args, **kwargs):
            raise UndefinedTable("TEST")

        with monkeypatch.context() as patch:
            patch.setattr(conversation_memory, "saved", unavailable)
            assert [line["id"] for line in (await ask(buyer, "Tìm cà phê dưới 20.000đ"))["items"]] == [coffee]
            assert "personalization" not in await ask(buyer, "Gợi ý đồ uống")
        update = (await ask(buyer, "Tôi thường mua trà ô long dưới 20.000đ, hãy nhớ"))["memory_proposal"]
        assert (await buyer.get(ROOT)).json()["conversation_items"][0]["max_vnd"] == 30000
        changed = (await buyer.post(f"{ROOT}/conversation/{update['id']}/decision", json={"accepted": True})).json()["conversation_items"]
        assert [(x["id"], x["max_vnd"]) for x in changed] == [(item["id"], 20000)]
        await other.delete(f"{ROOT}/conversation/{item['id']}")
        assert len((await buyer.get(ROOT)).json()["conversation_items"]) == 1
        assert not (await buyer.delete(f"{ROOT}/conversation/{item['id']}")).json()["conversation_items"]
        pending = (await ask(buyer, statement))["memory_proposal"]
        assert not (await buyer.put(ROOT, json={"enabled": False})).json()["conversation_items"]
        await buyer.put(ROOT, json={"enabled": True})
        assert (await buyer.post(f"{ROOT}/conversation/{pending['id']}/decision", json={"accepted": True})).status_code == 409


@pytest.mark.anyio
async def test_concurrent_conversation_cap_and_clear(operating):
    email = "conversation-race@example.invalid"
    async with client() as buyer, client() as second:
        await customer(buyer, email)
        await buyer.put(ROOT, json={"enabled": True})
        await second.post("/api/v1/store/login", json={"email": email, "password": "checkout-test-password"})
        with operating() as db:
            ids = seed_catalog(db, 1, 21)
            uid = db.execute("SELECT id FROM retail.customers WHERE email=%s", (email,)).fetchone()[0]
            db.execute("""INSERT INTO retail.shopping_conversation_preferences(customer_id,kind,subject)
                       SELECT %s,'product',unnest(%s::text[])""", (uid, ids[:19]))

        async def confirm(c, number):
            reply = await c.post("/api/v1/store/support", json={"message": f"Tôi thường mua sản phẩm MEM-{number:04}, hãy nhớ"})
            proposal = reply.json()["memory_proposal"]["id"]
            return await c.post(f"{ROOT}/conversation/{proposal}/decision", json={"accepted": True})

        results = await asyncio.gather(confirm(buyer, 20), confirm(second, 21))
        assert sorted(result.status_code for result in results) == [200, 409]
        await buyer.post(ROOT + "/preferences", json={"product_id": ids[0]})
        assert len((await buyer.get(ROOT)).json()["conversation_items"]) == 20
        state = (await second.delete(ROOT + "/items")).json()
        assert state["enabled"] and state["items"] == state["conversation_items"] == []
