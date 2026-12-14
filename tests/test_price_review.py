from datetime import datetime, timezone
from uuid import UUID
import pytest
from fastapi import HTTPException
from psycopg.rows import dict_row

from test_load import database, pytestmark
from test_commerce import sandbox, ADMIN
from test_operating_catalog import operating, client, ITEM, ITEM_2, SOURCE
from retailops.catalog.price_review import stage_prices, publish_prices


def plan(row, amount=12000):
    return {'product_id':row['id'],'base_version':row['published_version'],'package':'75 g',
        'match_method':'TEST exact source GTIN and physical sale-unit label',
        'price_basis':'displayed','source_use_review_sha256':'c'*64,
        'observation':{'barcode':row['barcode'],'status':'candidate','url':'https://www.lottemart.vn/vi-nsg/product/'+row['barcode'],
            'currency':'VND','market':'VN','reference_vnd':amount,'regular_vnd':None,
            'fetched_at':datetime.now(timezone.utc).isoformat(),'page_sha256':'a'*64,'robots_sha256':'b'*64,
            'title':'TEST published price 75g','identity_method':'TEST exact GTIN'}}


@pytest.mark.anyio
async def test_price_pipeline_stage_publication_replay_and_no_sale_approval(operating):
    async with client() as c:
        assert (await c.post('/api/v1/store/staff/import',headers=ADMIN,json={'source':SOURCE,'items':[ITEM,ITEM_2]})).status_code==201
        rows=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items']
        assert (await c.post('/api/v1/store/staff/release',headers=ADMIN,json={'items':[{'id':r['id'],'version':1} for r in rows],'evidence':'TEST release'})).status_code==200
        rows=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items']
        # These fixture imports have references. Protect them until explicitly
        # selecting fixture rows that truly lack references.
        with operating() as db:
            db.row_factory=dict_row
            with pytest.raises(HTTPException,match='protected'):
                stage_prices(db,[plan(rows[0])],'test-review')
            db.execute('UPDATE retail.revisions SET reference_vnd=NULL,price_observed_on=NULL')
        plans=[plan(r) for r in rows]
        plans[0]['other_observations']=[{**plans[0]['observation'],
            'url':'https://lsplace.com.vn/products/test-75g','reference_vnd':13000}]
        with operating() as db:
            db.row_factory=dict_row
            staged=stage_prices(db,plans,'test-review')
            assert db.execute('SELECT count(*) n FROM open_catalog.catalog_proposals').fetchone()['n']==2
            assert db.execute('SELECT count(*) n FROM open_catalog.price_observations').fetchone()['n']==3
            assert db.execute('SELECT count(*) n FROM retail.revisions WHERE reference_vnd IS NOT NULL').fetchone()['n']==0
            assert stage_prices(db,plans,'test-review')['replayed']
        with operating() as db:
            db.row_factory=dict_row
            result=publish_prices(db,UUID(staged['run_id']),plans,staged['digest'],'test-review')
            assert result['published']==2
            assert db.execute('SELECT count(*) n FROM retail.sale_prices').fetchone()['n']==0
            count=db.execute('SELECT count(*) n FROM open_catalog.collection_events').fetchone()['n']
            assert publish_prices(db,UUID(staged['run_id']),plans,staged['digest'],'test-review')['replayed']
            assert db.execute('SELECT count(*) n FROM open_catalog.collection_events').fetchone()['n']==count
        public=(await c.get('/api/v1/store/products')).json()['items']
        assert all(r['reference_vnd']==12000 and r['sale_vnd'] is None and r['package']=='75 g' for r in public)


@pytest.mark.anyio
async def test_price_pipeline_preserves_approved_price_and_rolls_back_stale_batch(operating):
    async with client() as c:
        await c.post('/api/v1/store/staff/import',headers=ADMIN,json={'source':SOURCE,'items':[{**ITEM,'reference_vnd':None,'price_observed_on':None}, {**ITEM_2,'reference_vnd':None,'price_observed_on':None}]})
        rows=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items']
        for row in rows:await c.post(f"/api/v1/store/staff/products/{row['id']}/publish",headers=ADMIN,json={'version':1,'evidence':'TEST release'})
        rows=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items']
        plans=[plan(r) for r in rows]
        with operating() as db:
            db.row_factory=dict_row
            staged=stage_prices(db,plans,'test-review')
        # An Admin price decision after staging invalidates the whole publish.
        priced=max(rows,key=lambda row:row['id'])
        await c.post(f"/api/v1/store/staff/products/{priced['id']}/price",headers=ADMIN,json={'version':1,'amount_vnd':9900,'evidence':'TEST actual Admin decision'})
        with operating() as db:
            db.row_factory=dict_row
            with pytest.raises(HTTPException):publish_prices(db,UUID(staged['run_id']),plans,staged['digest'],'test-review')
            assert db.execute('SELECT count(*) n FROM retail.revisions').fetchone()['n']==2
            assert db.execute("SELECT count(*) n FROM open_catalog.catalog_proposals WHERE state='pending'").fetchone()['n']==2
            assert db.execute('SELECT amount_vnd FROM retail.sale_prices').fetchone()['amount_vnd']==9900
