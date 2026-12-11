from io import BytesIO

import httpx
import pytest
from PIL import Image
from psycopg.rows import dict_row

from retailops.catalog import automation, collect
from test_operating_catalog import operating, client as base_client, ADMIN, MANAGER, SERVICE
from test_commerce import sandbox
from test_load import database, pytestmark
from test_real_catalog import product, observation, CODE


def test_demo_master_is_manual_and_uses_only_demo_credential():
    from retailops.catalog.demo_workflow import prepare
    workflow=prepare()
    for node in workflow['nodes']:
        if node['type']=='n8n-nodes-base.scheduleTrigger':
            assert node['disabled']
        if node.get('credentials'):
            assert all(c['id'] in {'RetailOpsHeader01','RetailOpsDemoGeminiGateway','RetailOpsDemoGroqGateway','RetailOpsOperations01'} for c in node['credentials'].values())
        if node['name'].startswith('Reporting Agent') or node['name'] in {'Gemini Chat Model','Groq Chat Model','Gemini Structured IDs','Groq Structured IDs'}:
            assert not node.get('disabled')
    target=next(n for n in workflow['nodes'] if n['name']=='Enqueue catalog job and return ID')
    assert target['parameters']['url']=='http://host.docker.internal:8016/api/v1/store/service/collection/runs'


def client():
    api = base_client()
    api.base_url = 'http://test/api/v1/store/'
    return api


def stage(db, monkeypatch, *, image_status=200, name='Source food'):
    monkeypatch.setattr(automation.time, 'sleep', lambda _: None)
    run = db.execute("INSERT INTO open_catalog.crawl_runs(actor,automation,state) VALUES ('fixture',true,'running') RETURNING id").fetchone()['id']
    db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)',(run,))
    body = BytesIO()
    Image.new('RGB',(4,4)).save(body,format='JPEG')
    with httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(image_status,content=body.getvalue(),
                        headers={'Content-Type':'image/jpeg'}))) as image_client:
        crawler = collect.Collector(db,run,image_client,automation=True)
        crawler.save_products('1',[product(name=name),product(name=name)],7)
        crawler.finish([observation()])
    return run


@pytest.mark.anyio
async def test_source_proposals_review_idempotency_and_guards(operating, monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        run=stage(db,monkeypatch)
        item=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(run,)).fetchone()
        assert item['kind']=='new' and item['image_proof']['width']==4
        assert db.execute('SELECT count(*) AS n FROM retail.products').fetchone()['n']==0
        assert db.execute('SELECT duplicates FROM open_catalog.data_quality_results WHERE run_id=%s',(run,)).fetchone()['duplicates']==1
    path=f'staff/collection/runs/{run}/items/{CODE}/review'
    request={'digest':item['digest'],'action':'approve','note':'Đối chiếu nguồn fixture'}
    async with client() as api:
        assert (await api.get('staff/collection')).status_code==401
        assert (await api.post('staff/collection/runs',headers=ADMIN,json={'source':'prices'})).status_code==409
        assert (await api.post('service/collection/runs',headers=SERVICE,json={'source':'arbitrary'})).status_code==422
        assert (await api.post(path,headers=MANAGER,json=request)).status_code==403
        assert (await api.post(path,headers=ADMIN,json={**request,'digest':'0'*64})).status_code==409
        result=await api.post(path,headers=ADMIN,json=request)
        assert result.status_code==200,result.text
        assert (await api.post(path,headers=ADMIN,json=request)).json()['replayed']
        assert (await api.post(path,headers=ADMIN,json={**request,'action':'reject'})).status_code==409
        public=(await api.get('products')).json()['items'][0]
        assert public['barcode']==CODE and public['reference_vnd']==99000
        assert public['sale_vnd'] is None and not public['can_order'] and public['available']==0
    with operating() as db:
        db.row_factory=dict_row
        run2=stage(db,monkeypatch)
        same=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(run2,)).fetchone()
        assert same['kind']=='unchanged'
        run3=stage(db,monkeypatch,name='Changed source food')
        changed=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(run3,)).fetchone()
        assert changed['kind']=='updated'
        db.execute('UPDATE retail.products SET current_version=current_version+1 WHERE id=%s',(public['id'],))
    async with client() as api:
        assert (await api.post(f'staff/collection/runs/{run3}/items/{CODE}/review',headers=ADMIN,
            json={**request,'digest':changed['digest']})).status_code==409
        rejected=await api.post(f'staff/collection/runs/{run2}/items/{CODE}/review',headers=ADMIN,
            json={**request,'digest':same['digest'],'action':'reject'})
        assert rejected.json()['state']=='rejected'


@pytest.mark.anyio
async def test_service_can_resume_only_failed_master_staging(operating):
    with operating() as db:
        run = db.execute("INSERT INTO open_catalog.crawl_runs(actor,automation,state) VALUES ('n8n-master',true,'failed') RETURNING id").fetchone()[0]
    async with client() as api:
        result = await api.post(f'service/collection/runs/{run}/resume', headers=SERVICE)
        assert result.status_code == 202
        assert result.json()['id'] == str(run)
    with operating() as db:
        assert db.execute('SELECT state FROM open_catalog.crawl_runs WHERE id=%s', (run,)).fetchone()[0] == 'queued'


def test_image_access_block_preserves_product_checkpoint(operating,monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        with pytest.raises(collect.CollectionError,match='image_http_429'):
            stage(db,monkeypatch,image_status=429)
        run=db.execute('SELECT id FROM open_catalog.crawl_runs ORDER BY created_at DESC LIMIT 1').fetchone()['id']
        assert not db.execute('SELECT 1 FROM open_catalog.catalog_proposals').fetchone()
        assert not db.execute('SELECT 1 FROM retail.products').fetchone()
        assert db.execute('SELECT next_page FROM open_catalog.crawl_runs WHERE id=%s',(run,)).fetchone()['next_page']==7


def test_exact_gtin_both_scope_keeps_price_capture(operating, monkeypatch):
    with operating() as db:
        db.row_factory = dict_row
        monkeypatch.setattr(collect.time, 'sleep', lambda _: None)
        run = db.execute("INSERT INTO open_catalog.crawl_runs(actor,automation,state,source_selection) VALUES ('fixture',false,'running','both') RETURNING id").fetchone()['id']
        db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)', (run,))
        body = BytesIO()
        Image.new('RGB', (4, 4)).save(body, format='JPEG')
        crawler = collect.Collector(db, run, httpx.Client(transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=body.getvalue(), headers={'Content-Type': 'image/jpeg'}))),
            selection='both', automation=False)

        def fake_fetch(source, endpoint, params):
            if source == 'off':
                return {'products': [product()]}
            price = observation()
            price['location'] = {'osm_address_country_code': 'VN'}
            return {'pages': 1, 'items': [price]}

        monkeypatch.setattr(crawler, 'fetch', fake_fetch)
        crawler.collect_targets([CODE])
        assert db.execute('SELECT count(*) AS n FROM open_catalog.product_sources WHERE run_id=%s', (run,)).fetchone()['n'] == 1
        assert db.execute('SELECT count(*) AS n FROM open_catalog.price_observations WHERE run_id=%s', (run,)).fetchone()['n'] == 1
        assert db.execute('SELECT state FROM open_catalog.crawl_runs WHERE id=%s', (run,)).fetchone()['state'] == 'ready'
        crawler.client.close()


@pytest.mark.anyio
async def test_updates_apply_once_without_stock_or_sale_price(operating,monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        first=stage(db,monkeypatch)
        item=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(first,)).fetchone()
    async with client() as api:
        path=f'staff/collection/runs/{first}/items/{CODE}/review'
        assert (await api.post(path,headers=ADMIN,json={'digest':item['digest'],'action':'approve','note':'Fixture initial'})).status_code==200
    with operating() as db:
        db.row_factory=dict_row
        second=stage(db,monkeypatch,name='Updated from source')
        item=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(second,)).fetchone()
    async with client() as api:
        path=f'staff/collection/runs/{second}/items/{CODE}/review'
        body={'digest':item['digest'],'action':'approve','note':'Fixture update'}
        result=await api.post(path,headers=ADMIN,json=body)
        assert result.status_code==200,result.text
        assert (await api.post(path,headers=ADMIN,json=body)).json()['replayed']
        public=(await api.get('products')).json()['items'][0]
        assert public['name']=='Updated from source' and public['version']==2
    with operating() as db:
        assert db.execute('SELECT count(*) FROM retail.products').fetchone()[0]==1
        assert db.execute('SELECT count(*) FROM retail.revisions').fetchone()[0]==2
        assert db.execute('SELECT count(*) FROM retail.sale_prices').fetchone()[0]==0
        assert db.execute('SELECT count(*) FROM retail.stock_movements').fetchone()[0]==0


@pytest.mark.anyio
async def test_priced_sku_update_is_blocked_and_no_image_cannot_publish(operating,monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        first=stage(db,monkeypatch)
        item=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(first,)).fetchone()
        result=automation.review(first,CODE,automation.Decision(digest=item['digest'],action='approve',note='Fixture initial'),db,'fixture-admin')
        db.execute("INSERT INTO retail.sale_prices(product_id,version,amount_vnd,evidence,actor) VALUES (%s,1,10000,'Fixture price','fixture-admin')",(result['product_id'],))
        second=stage(db,monkeypatch,name='Changed priced SKU')
        change=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(second,)).fetchone()
    async with client() as api:
        path=f'staff/collection/runs/{second}/items/{CODE}/review'
        blocked=await api.post(path,headers=ADMIN,json={'digest':change['digest'],'action':'approve','note':'Fixture price protection'})
        assert blocked.status_code==409 and 'giá bán' in blocked.json()['detail']
    with operating() as db:
        db.row_factory=dict_row
        third=stage(db,monkeypatch,image_status=404)
        bad=db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s',(third,)).fetchone()
        assert bad['image_proof'] is None and bad['warnings']
    async with client() as api:
        blocked=await api.post(f'staff/collection/runs/{third}/items/{CODE}/review',headers=ADMIN,
            json={'digest':bad['digest'],'action':'approve','note':'Fixture missing image'})
        assert blocked.status_code==409 and 'Ảnh' in blocked.json()['detail']


def test_prepare_resume_reuses_verified_proposal(operating,monkeypatch):
    with operating() as db:
        db.row_factory=dict_row
        run=stage(db,monkeypatch)
        def forbidden(*args,**kwargs):
            raise AssertionError('Checkpoint must not redownload a verified proposal')
        monkeypatch.setattr(automation,'check_image',forbidden)
        automation.prepare(db,run,None)
        crawler=collect.Collector(db,run,None,automation=True)
        crawler.finish([observation()])
        assert db.execute('SELECT count(*) AS n FROM open_catalog.catalog_proposals WHERE run_id=%s',(run,)).fetchone()['n']==1
        quality=db.execute('SELECT captured_prices,unmatched_prices FROM open_catalog.data_quality_results WHERE run_id=%s',(run,)).fetchone()
        assert quality=={'captured_prices':1,'unmatched_prices':0}
