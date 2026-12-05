import asyncio
from datetime import date
from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row

from retailops.catalog import collect
from test_commerce import ADMIN, MANAGER, SERVICE, browser, register, sandbox
from test_load import database, pytestmark

CODE = "8076809513739"
OTHER = "8853301742504"


def product(code=CODE, name="Sauce"):
    return {"code": code, "product_name": name, "product_name_vi": "Xốt thử",
            "brands": "Fixture", "categories_tags": ["en:sauces"], "quantity": "400 g",
            "image_front_url": "https://images.openfoodfacts.org/images/products/807/680/951/3739/front_es.152.400.jpg"}


def observation(code=CODE):
    return {"product_code": code, "id": 4, "type": "PRODUCT", "currency": "VND", "price": 99000,
            "price_without_discount": 115000, "price_per": None, "date": date.today().isoformat(),
            "duplicate_of": None, "market": "VN"}


@pytest.mark.anyio
async def test_review_release_checkout_and_rollback(sandbox):
    async with browser() as client:
        await register(client, "market@example.invalid")
        old_product = (await client.get("products")).json()["items"][0]
        placed = await client.post("orders", json={"key": str(uuid4()), "items": [{"sku": old_product["sku"], "quantity": 1}]})
        old_order = placed.json()
        assert old_order["currency"] == "GBP"
        assert (await client.post("staff/catalog/runs")).status_code == 401
        assert (await client.post("staff/catalog/runs", headers=MANAGER)).status_code == 403
        created = await client.post("service/catalog/runs", headers=SERVICE)
        assert created.status_code == 202
        run = created.json()["id"]
        assert (await client.post("staff/catalog/runs", headers=ADMIN)).status_code == 409
        approval = {"reviewed_count": 2, "note": "review fixture samples"}
        assert (await client.post(f"staff/catalog/runs/{run}/publish", headers=ADMIN, json=approval)).status_code == 409

        with sandbox() as db:
            db.row_factory = dict_row
            db.execute("INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)", (run,))
            crawler = collect.Collector(db, run, None)
            crawler.save_products("1", [product(), product(), product(OTHER, "Unpriced")], 2)
            crawler.finish([observation()])
        assert (await client.get("catalog")).json()["mode"] == "uci"
        denied = await client.post(f"staff/catalog/runs/{run}/publish", headers=MANAGER, json=approval)
        assert denied.status_code == 403
        assert (await client.get("products/OFF-" + CODE)).status_code == 404
        assert (await client.post(f"staff/catalog/runs/{run}/publish", headers=ADMIN, json=approval)).status_code == 200
        catalog = (await client.get("catalog")).json()
        assert catalog["currency"] == "VND" and catalog["categories"] == ["Gia vị và nước xốt"]
        listing = (await client.get("products", params={"brand": "Fixture", "max_vnd": "99000"})).json()
        assert len(listing["items"]) == 1 and listing["items"][0]["barcode"] == CODE
        assert (await client.get("products", params={"max_gbp": "10"})).status_code == 422
        assert (await client.get(f"catalog/prices/{CODE}")).json()[0]["amount"] == "99000"

        for invalid_sku in (f"OFF-{OTHER}", old_product["sku"]):
            denied = await client.post("orders", json={"key": str(uuid4()), "items": [{"sku": invalid_sku, "quantity": 1}]})
            assert denied.status_code == 422
        cart = {"key": str(uuid4()), "items": [{"sku": f"OFF-{CODE}", "quantity": 2}]}
        attempts = await asyncio.gather(client.post("orders", json=cart), client.post("orders", json=cart))
        assert all(attempt.status_code == 201 for attempt in attempts)
        order, replay = (attempt.json() for attempt in attempts)
        assert order["currency"] == "VND" and order["total_gbp"] is None and order["total_vnd"] == "198000"
        assert order["id"] == replay["id"] and order["items"][0]["price_vnd"] == "99000"
        old_detail = (await client.get(f"orders/{old_order['id']}")).json()
        assert old_detail["total_gbp"] == old_order["total_gbp"] and old_detail["items"] == old_order["items"]
        analytics = (await client.get("staff/analytics", headers=MANAGER)).json()
        assert analytics["ordered_gbp"] == old_order["total_gbp"] and analytics["ordered_vnd"] == "198000"

        support = (await client.post("support/ask", json={"message": f"giá {CODE} bao nhiêu?"})).json()
        assert support["status"] == "answered" and "99.000 VND" in support["text"]
        assert {source["id"] for source in support["citations"]} == {f"OFF-{CODE}", f"OFF-{CODE}-price"}
        assert (await client.post("support/ask", json={"message": "gợi ý sản phẩm dưới 100.000 VND"})).json()["status"] == "answered"
        next_run = (await client.post("staff/catalog/runs", headers=ADMIN)).json()["id"]
        with sandbox() as db:
            db.row_factory = dict_row
            db.execute("INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)", (next_run,))
            crawler = collect.Collector(db, next_run, None)
            crawler.save_products("1", [{**product(), "product_name_vi": "Xốt mới"}], 2)
            crawler.finish([{**observation(), "id": 5, "price": 105000}])
        assert (await client.post(f"staff/catalog/runs/{next_run}/publish", headers=ADMIN,
                                  json={**approval, "reviewed_count": 1})).status_code == 200
        updated = (await client.get(f"products/OFF-{CODE}")).json()
        assert updated["description"] == "Xốt mới" and updated["price_amount"] == "105000"
        assert (await client.get(f"orders/{order['id']}")).json() == order
        archived = (await client.get("catalog/open-data", params={"release": run})).json()
        assert archived["items"][0]["price_amount"] == "99000"
        assert (await client.post("staff/catalog/rollback", headers=ADMIN)).json()["active"] is None
        assert (await client.get("catalog")).json()["mode"] == "uci"
        assert (await client.post("orders", json=cart)).json()["total_vnd"] == "198000"
        assert (await client.get(f"orders/{order['id']}")).json()["items"] == order["items"]


def test_transport_resume_and_schema(sandbox, monkeypatch):
    monkeypatch.setattr(collect.time, "sleep", lambda _: None)
    transport_requests = []
    def serve(request):
        transport_requests.append(str(request.url))
        if len(transport_requests) == 1:
            return httpx.Response(503)
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"page": 6, "products": [product()]})
        return httpx.Response(200, json={"items": [], "pages": 0})

    with sandbox() as db:
        db.autocommit = True
        db.row_factory = dict_row
        run = db.execute("INSERT INTO open_catalog.crawl_runs(actor) VALUES ('test') RETURNING id").fetchone()["id"]
        db.execute("INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)", (run,))
        db.execute("UPDATE open_catalog.crawl_runs SET next_page=6 WHERE id=%s", (run,))
        with httpx.Client(transport=httpx.MockTransport(serve), follow_redirects=False) as client:
            crawler = collect.Collector(db, run, client)
            with pytest.raises(collect.CollectionError, match="endpoint_forbidden"):
                crawler.fetch("off", "https://not-allowed.invalid", {})
            crawler.collect(6)
        assert len(transport_requests) == 3 and "page=6" in transport_requests[0]
        current = db.execute("SELECT next_page, state, requests FROM open_catalog.crawl_runs").fetchone()
        assert current == {"next_page": 7, "state": "ready", "requests": 3}
        assert db.execute("SELECT count(*) AS n FROM open_catalog.raw_pages").fetchone()["n"] == 2
        with httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(302, headers={"Location": "http://127.0.0.1:5432/"})), follow_redirects=False) as client:
            with pytest.raises(collect.CollectionError, match="off_http_302"):
                collect.Collector(db, run, client).fetch("off", "/api/v2/search", {})


def test_normalization_validates_gtin_price_and_image():
    assert collect.normalize(product("8076809513738")) is None
    assert collect.normalize(product(OTHER))["image_url"] is None
    assert collect.normalize({**product(), "image_front_url": "https://images.openfoodfacts.org.evil.example/x"})["image_url"] is None
    assert collect.parse_price({**observation(), "market": "GB"}) is None
    assert collect.parse_price({**observation(), "price": "1.20"}) is None
    assert collect.parse_price({**observation(), "price_per": "KG"}) is None
