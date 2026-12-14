import asyncio
from uuid import uuid4

import httpx
import pytest

from retailops.api.app import app
from retailops.automation import delivery
from retailops.store.migrate import migrate
from test_commerce import ADMIN, MANAGER, SERVICE, sandbox
from test_load import database, pytestmark

ACTION = {"X-RetailOps-Action": "store"}
SOURCE = {"name": "Fixture catalog", "url": "https://supplier.example/catalog",
          "license": "Fixture", "evidence": "Authorization fixture"}
ACCOUNT = {"email": "store-customer@example.invalid", "password": "operating-catalog-fixture"}
ITEM = {"sku": "TEST-001", "barcode": "8076809513739", "name": "Fixture food",
        "name_vi": "Thực phẩm kiểm thử", "brand": "Fixture", "category": ["Thực phẩm", "Đóng gói"],
        "reference_vnd": 10000, "price_observed_on": "2026-12-01"}
ITEM_2 = {"sku": "TEST-002", "barcode": "8853301742504", "name": "Fixture drink",
          "name_vi": "Đồ uống kiểm thử", "brand": "Fixture", "category": ["Đồ uống"],
          "reference_vnd": 11000, "price_observed_on": "2026-12-01"}


@pytest.fixture
def operating(sandbox, monkeypatch):
    with sandbox() as db:
        migrate(db)
        migrate(db)
        db.execute("""
            INSERT INTO sandbox.customers(email,password_salt,password_hash)
            VALUES ('archive-only@example.invalid','test','test')
        """)
    monkeypatch.setenv("RETAILOPS_OPERATING_STORE", "1")
    monkeypatch.setenv("RETAILOPS_DELIVERY", "mock")
    # Explicit compatibility fixture; operational receipts must use an approved PO.
    monkeypatch.setenv("RETAILOPS_ALLOW_UNCLASSIFIED_RECEIPT", "1")
    return sandbox


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers=ACTION)


@pytest.mark.anyio
async def test_isolation_import_release_checkout_and_rollback(operating, monkeypatch):
    root = "/api/v1/store/"
    async with client() as manager, client() as buyer, client() as stranger:
        for legacy in ("commerce/products", "commerce/staff/orders", "customers/summary",
                       "sales/kpis", "ml/forecast", "automation/master/analysis/sales"):
            assert (await manager.get("/api/v1/" + legacy, headers=ADMIN)).status_code == 404
        assert (await buyer.get(root + "products")).json() == {"items": [], "has_more": False}
        assert (await buyer.get(root + "session")).json() is None
        assert (await buyer.get(root + "staff/summary")).status_code == 401
        assert (await manager.get(root + "staff/summary", headers=ADMIN)).json()["customers"] == 0
        assert (await buyer.post(root + "login", json={**ACCOUNT, "email": "archive-only@example.invalid"})).status_code == 401
        assert (await buyer.post(root + "register", json=ACCOUNT)).status_code == 201
        assert (await stranger.post(root + "register", json={**ACCOUNT, "email": "other@example.invalid"})).status_code == 201

        imported = await manager.post(root + "staff/import", headers=MANAGER, json={"source": SOURCE, "items": [ITEM]})
        assert imported.status_code == 201, imported.text
        assert imported.json()["imported"] == 1
        repeated = await manager.post(root + "staff/import", headers=MANAGER, json={"source": SOURCE, "items": [ITEM]})
        assert repeated.json() == {"imported": 0, "duplicates": 1}
        assert (await buyer.get(root + "products")).json()["items"] == []
        row = (await manager.get(root + "staff/products?state=draft", headers=MANAGER)).json()["items"][0]
        product = row["id"]
        assert row["brand"] == "Fixture" and row["category"] == "Đóng gói"
        assert (await buyer.get(root + "facets")).json()["categories"] == []
        category = (await manager.get(root + "staff/facets", headers=MANAGER)).json()["categories"]
        parent = next(term for term in category if term["parent_id"] is None)["id"]
        cycle = await manager.put(root + f"staff/categories/{parent}", headers=MANAGER,
                                  json={"name": "Thực phẩm", "parent_id": row["category_id"]})
        assert cycle.status_code == 409
        release = {"items": [{"id": product, "version": 1}], "evidence": "Đối chiếu chứng từ fixture"}
        assert (await buyer.post(root + "staff/release", json=release)).status_code == 401
        assert (await manager.post(root + "staff/release", headers=SERVICE, json=release)).status_code == 403
        assert (await manager.post(root + "staff/release", headers=MANAGER, json=release)).json()["published"] == 1
        visible = (await buyer.get(root + f"products?category={parent}")).json()["items"][0]
        assert visible["reference_vnd"] == 10000 and visible["sale_vnd"] is None and not visible["can_order"]
        payload = {"key": str(uuid4()), "items": [{"product_id": product, "quantity": 1}]}
        assert (await buyer.post(root + "orders", json=payload)).status_code == 409

        staff = root + f"staff/products/{product}/"
        price = {"version": 1, "amount_vnd": 12000, "evidence": "Bảng giá fixture được duyệt"}
        receipt = {"quantity": 1, "evidence": "Fixture chứng từ nhập 01"}
        assert (await manager.post(staff + "price", headers=MANAGER, json=price)).status_code == 201
        assert (await buyer.post(root + "orders", json=payload)).status_code == 409
        assert (await manager.post(staff + "receipt", headers=MANAGER, json=receipt)).status_code == 201
        assert (await manager.post(staff + "receipt", headers=MANAGER, json=receipt)).status_code == 409
        result, other = await asyncio.gather(buyer.post(root + "orders", json=payload),
                                            stranger.post(root + "orders", json={**payload, "key": str(uuid4())}))
        assert sorted((result.status_code, other.status_code)) == [201, 409]
        winner, loser, won = (buyer, stranger, result) if result.status_code == 201 else (stranger, buyer, other)
        order = won.json()
        assert order["total_vnd"] == 12000
        assert (await loser.post(root + f"orders/{order['id']}/cancel")).status_code == 404
        assert (await winner.post(root + f"orders/{order['id']}/cancel")).json()["status"] == "cancelled"
        assert (await winner.post(root + f"orders/{order['id']}/cancel")).json()["status"] == "cancelled"
        assert (await buyer.get(root + f"products/{product}")).json()["available"] == 1

        old = (await buyer.get(root + f"products/{product}")).json()
        edit = {key: old[key] for key in ("name", "source_id", "brand_id", "category_id", "reference_vnd", "price_observed_on")}
        edit.update(name_vi="Tên chỉnh sửa fixture", expected_version=1)
        assert (await manager.put(root + f"staff/products/{product}", headers=MANAGER, json=edit)).status_code == 200
        assert (await buyer.get(root + f"products/{product}")).json()["name_vi"] == ITEM["name_vi"]
        assert (await manager.post(root + "staff/release", headers=MANAGER, json=release)).status_code == 409
        assert (await manager.post(staff + "publish", headers=MANAGER, json={"version": 2, "evidence": "Đã kiểm"})).status_code == 200
        current = (await buyer.get(root + f"products/{product}")).json()
        assert current["name_vi"] == "Tên chỉnh sửa fixture" and current["sale_vnd"] is None
        answer = (await buyer.post(root + "support", json={"message": "Tìm TEST-001"})).json()
        assert answer["items"][0]["id"] == product
        assert not (await buyer.post(root + "support", json={"message": "Gift"})).json()["items"]
        assert (await manager.post(staff + "retire", headers=MANAGER, json={"version": 2, "evidence": "Ngừng"})).status_code == 200
        assert (await buyer.get(root + f"products/{product}")).status_code == 404

        monkeypatch.setenv("RETAILOPS_OPERATING_STORE", "0")
        assert (await buyer.get("/api/v1/commerce/products")).json()["items"][0]["sku"] == "00001"
        assert (await manager.get(root + "staff/products?state=retired", headers=MANAGER)).json()["items"][0]["id"] == product
        with operating() as db:
            assert db.execute("SELECT count(*) FROM sandbox.customers").fetchone()[0] == 1
            assert db.execute("SELECT count(*) FROM retail.customers").fetchone()[0] == 2


@pytest.mark.anyio
async def test_admin_bulk_sale_price_approval_is_atomic_and_replay_safe(operating):
    root = "/api/v1/store/"
    async with client() as api:
        imported = await api.post(root + "staff/import", headers=MANAGER,
                                  json={"source": SOURCE, "items": [ITEM, ITEM_2]})
        assert imported.status_code == 201 and imported.json()["imported"] == 2
        rows = (await api.get(root + "staff/products?state=draft", headers=MANAGER)).json()["items"]
        by_sku = {row["sku"]: row for row in rows}
        release = {"items": [{"id": row["id"], "version": 1} for row in rows],
                   "evidence": "Đối chiếu catalog fixture"}
        assert (await api.post(root + "staff/release", headers=MANAGER, json=release)).status_code == 200
        missing = (await api.get(root + "staff/products?sale_missing=true", headers=ADMIN)).json()['items']
        assert len(missing) == 2
        items = [{"product_id": by_sku[ITEM["sku"]]["id"], "version": 1, "amount_vnd": 15000},
                 {"product_id": by_sku[ITEM_2["sku"]]["id"], "version": 2, "amount_vnd": 16000}]
        denied = await api.post(root + "staff/prices/bulk", headers=MANAGER,
                                json={"items": items, "evidence": "Bảng giá fixture"})
        assert denied.status_code == 403
        stale = await api.post(root + "staff/prices/bulk", headers=ADMIN,
                               json={"items": items, "evidence": "Bảng giá fixture"})
        assert stale.status_code == 409
        with operating() as db:
            assert db.execute("SELECT count(*) FROM retail.sale_prices").fetchone()[0] == 0
        items[1]["version"] = 1
        approved = await api.post(root + "staff/prices/bulk", headers=ADMIN,
                                  json={"items": items, "evidence": "Bảng giá fixture"})
        assert approved.status_code == 201 and approved.json()["approved"] == 2
        assert (await api.get(root + "staff/products?sale_missing=true", headers=ADMIN)).json()['items'] == []
        replay = await api.post(root + "staff/prices/bulk", headers=ADMIN,
                                json={"items": items, "evidence": "Bảng giá fixture"})
        assert replay.status_code == 201 and replay.json()["approved"] == 0 and replay.json()["replayed"] == 2
        for sku, amount in ((ITEM["sku"], 15000), (ITEM_2["sku"], 16000)):
            visible = (await api.get(root + "products", params={"q": sku})).json()["items"]
            assert visible[0]["sale_vnd"] == amount and not visible[0]["can_order"]
        newer = await api.post(root + "staff/prices/bulk", headers=ADMIN,
                               json={"items": [items[0] | {"amount_vnd": 17000}], "evidence": "Bảng giá mới"})
        assert newer.status_code == 201 and newer.json()["approved"] == 1
        delayed = await api.post(root + "staff/prices/bulk", headers=ADMIN,
                                 json={"items": list(reversed(items)), "evidence": "Bảng giá fixture"})
        assert delayed.status_code == 201 and delayed.json()["replayed"] == 2 and delayed.json()["approved"] == 0
        assert (await api.get(root + "products", params={"q": ITEM["sku"]})).json()["items"][0]["sale_vnd"] == 17000
        with operating() as db:
            assert db.execute("SELECT count(*) FROM retail.sale_prices").fetchone()[0] == 3


@pytest.mark.anyio
async def test_operating_report_fences_telegram(operating, monkeypatch):
    sent = []
    def mock_send(target, body):
        sent.append(body)
        return "sent", "fixture-message", None
    monkeypatch.setattr(delivery, "send", mock_send)
    root = "/api/v1/store/"
    async with client() as browser:
        assert (await browser.post(root + "service/report", headers=MANAGER)).status_code == 403
        report = (await browser.post(root + "service/report", headers=SERVICE)).json()
        assert report["state"] == "draft"
        send = root + f"staff/reports/{report['id']}/send?expected_version=1"
        assert (await browser.post(send, headers=MANAGER)).status_code == 409
        assert (await browser.post(root + f"staff/reports/{report['id']}/review/submit", headers=MANAGER, json={"version":1})).status_code == 200
        assert (await browser.post(root + f"staff/reports/{report['id']}/review/approve", headers=MANAGER, json={"version":1})).status_code == 200
        queued=(await browser.post(send,headers=MANAGER)).json()
        assert queued['state']=='queued'
        assert (await browser.post(root+'service/reporting/delivery',headers=SERVICE,json={k:v for k,v in {**queued,'execution_id':'789'}.items() if k!='state'})).json()['state']=='sent'
        assert (await browser.post(send, headers=MANAGER)).status_code == 409
        assert len(sent) == 1 and "Tiền đã thu trong kỳ: 0 VND" in sent[0] and "GBP" not in sent[0]
