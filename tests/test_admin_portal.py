import httpx
import pytest
from uuid import uuid4

from test_operating_catalog import operating, client
from test_commerce import sandbox, ADMIN, MANAGER, SERVICE
from test_load import database, pytestmark

ROOT="/api/v1/store/"


@pytest.mark.anyio
async def test_retail_bi_permissions_and_report_versions(operating, monkeypatch):
    monkeypatch.setenv("RETAILOPS_DELIVERY","mock")
    async with client() as c:
        for path in ("staff/bi","staff/agents","staff/workflows","staff/system","staff/records/customers"):
            assert (await c.get(ROOT+path)).status_code==401
            assert (await c.get(ROOT+path,headers=SERVICE)).status_code==403
        first=(await c.get(ROOT+"staff/bi",headers=MANAGER)).json()
        assert first["catalog"]["total"]==0 and first["business"]["customers"]==0
        assert first["business"]["revenue_vnd"] is None and first["trend"]==[]
        with operating() as db:
            db.execute("INSERT INTO retail.sources(name,url,license,evidence) VALUES ('fixture','https://fixture.invalid','fixture','fixture')")
            source=db.execute("SELECT id FROM retail.sources").fetchone()[0]
            product=db.execute("INSERT INTO retail.products(sku) VALUES ('ADMIN-TEST') RETURNING id").fetchone()[0]
            db.execute("""INSERT INTO retail.revisions(product_id,version,name,source_id,actor)
                          VALUES (%s,1,'Thử quản trị',%s,'fixture')""",(product,source))
        result=(await c.get(ROOT+"staff/bi",headers=ADMIN)).json()
        assert result["catalog"]["total"]==1 and result["catalog"]["missing_price"]==1
        with operating() as db:
            assert result["catalog"]["total"]==db.execute("SELECT count(*) FROM retail.products").fetchone()[0]
        decisions=(await c.get(ROOT+"staff/decisions",headers=MANAGER)).json()
        assert all(d["count"]==1 for d in decisions)
        assert len((await c.get(ROOT+"staff/records/products?issue=missing_price",headers=ADMIN)).json()["items"])==1
        key=str(uuid4())
        run=(await c.post(ROOT+"staff/agents/sales/run",headers=MANAGER,json={"key":key})).json()
        assert run["state"]=="succeeded" and run["duration_ms"]>=0 and run["tokens"] is None
        again=(await c.post(ROOT+"staff/agents/sales/run",headers=MANAGER,json={"key":key})).json()
        assert again["id"]==run["id"]
        assert (await c.post(ROOT+"staff/agents/admin/run",headers=MANAGER,json={"key":key})).status_code==409
        report_id=run["result"]["report_id"]
        path=ROOT+f"staff/reports/{report_id}"
        assert (await c.post(path+"/review/approve",headers=ADMIN,json={"version":1})).status_code==409
        edited=await c.patch(path,headers=MANAGER,json={"version":1,"content":"Báo cáo được quản lý kiểm tra từ retail."})
        assert edited.json()["version"]==2
        assert (await c.post(path+"/review/submit",headers=MANAGER,json={"version":1})).status_code==409
        assert (await c.post(path+"/review/submit",headers=MANAGER,json={"version":2})).status_code==200
        assert (await c.patch(path,headers=MANAGER,json={"version":2,"content":"Không thể sửa khi đang chờ."})).status_code==409
        assert (await c.post(path+"/review/reject",headers=MANAGER,json={"version":2,"reason":"Cần soát lại"})).status_code==200
        assert (await c.post(path+"/review/submit",headers=MANAGER,json={"version":2})).status_code==200
        assert (await c.post(path+"/review/approve",headers=MANAGER,json={"version":2})).status_code==200
        assert (await c.post(path+"/review/send",headers=MANAGER,json={"version":1})).status_code==409
        queued=(await c.post(path+"/review/send",headers=MANAGER,json={"version":2})).json()
        assert queued['state']=='queued'
        sent=await c.post('/api/v1/store/service/reporting/delivery',headers=SERVICE,json={k:v for k,v in {**queued,'execution_id':'123'}.items() if k!='state'})
        assert sent.status_code==200,sent.text
        assert sent.json()['state']=='sent'
        assert (await c.post(path+"/review/send",headers=MANAGER,json={"version":2})).status_code==409
        detail=(await c.get(path,headers=MANAGER)).json()
        assert len(detail["versions"])==2 and detail["delivery_mode"]=="mock"
        assert detail["versions"][-1]["evidence"]["metrics"]["customers"]==0
        assert (await c.get("/api/v1/sales/kpis",headers=ADMIN)).status_code==404
        assert (await c.get("/api/v1/commerce/staff/customers",headers=ADMIN)).status_code==404
