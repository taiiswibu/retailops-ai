"""Catalog normalization and approval regression on isolated TEST fixtures."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from retailops.catalog import automation, collect
from retailops.store import catalog_quality
from retailops.store.catalog import Source, CreateProduct, Review, SalePrice, save_source, create_product, publish, approve_price
from retailops.store.catalog_quality import current_rows, stage, approve, approved_price_binding
from retailops.store.catalog_standardization import canonical_package, image_identity, build_plan, review_database
from retailops.store.images import cached_image_proof
from test_load import database, pytestmark
from test_commerce import sandbox
from test_operating_catalog import operating, client, MANAGER, SERVICE
from test_real_catalog import CODE, OTHER


@pytest.mark.parametrize(('value', 'unit', 'expected'), [
    ('1L', None, '1000 ml'), ('22 cl', None, '220 ml'), ('1,25 kg', None, '1250 g'),
    ('4 x 180ML', None, '4 × 180 ml'), ('270 gr', None, '270 g'),
    ('135', None, None), ('320', 'ml', '320 ml'), (None, 'ml', None),
])
def test_physical_units_need_explicit_source(value, unit, expected):
    assert canonical_package(value, unit) == expected


def test_image_and_source_identity_are_not_fuzzy():
    good = f'https://images.openfoodfacts.org/images/products/807/680/951/3739/front_en.1.400.jpg'
    assert image_identity(good, CODE)
    assert not image_identity(good, OTHER)
    assert not image_identity('https://unapproved.example/image.jpg', CODE)
    assert not image_identity(good + '?key=not-for-collection', CODE)
    row = {'id': uuid4(), 'barcode': CODE, 'version': 1, 'name': 'Fixture', 'name_vi': None,
           'brand': None, 'category': None, 'package': None, 'image_url': None,
           'source_item_url': f'https://world.openfoodfacts.org/product/{CODE}', 'source_license': 'ODbL', 'observed_at': None}
    captures = {CODE: {'product': {'code': OTHER, 'product_name': 'Fixture'}, 'url': row['source_item_url'], 'captured_at': '2026-12-09'}}
    assert not build_plan([row], captures, {})['proposals']
    captures[CODE]['product']['code'] = CODE
    captures[CODE]['url'] = 'https://source.example.cn/product/' + CODE
    with pytest.raises(ValueError, match='Unapproved'):
        build_plan([row], captures, {})
    captures[CODE]['url'] = row['source_item_url']
    with pytest.raises(ValueError, match='evidence'):
        build_plan([row], captures, {CODE: {'changes': {'brand': 'Fixture'}, 'basis': ['Fixture'], 'image_sha256': 'not-a-proof'}})


def test_cached_image_proof_cannot_change_url_or_refresh_time():
    now = datetime(2026, 12, 9, tzinfo=timezone.utc)
    checked = now - timedelta(days=2)
    row = {'image_url': 'https://images.openfoodfacts.org/test.jpg', 'image_checked_at': checked,
           'image_sha256': 'a' * 64, 'image_width': 8, 'image_height': 6}
    proof = cached_image_proof(row, row['image_url'], now=now)
    assert proof['checked_at'] == checked.isoformat() and proof['cached']
    assert cached_image_proof(row, 'https://images.openfoodfacts.org/different.jpg', now=now) is None
    assert cached_image_proof({**row, 'image_checked_at': now - timedelta(days=8)}, row['image_url'], now=now) is None
    assert cached_image_proof({**row, 'image_checked_at': now + timedelta(seconds=1)}, row['image_url'], now=now) is None


def test_collection_request_rejects_invalid_and_duplicate_gtins():
    for values in [[CODE, CODE], ['00000001'], ['https://source.example/']]:
        with pytest.raises(ValidationError):
            automation.CollectionRequest(source='off', barcodes=values)
    with pytest.raises(ValidationError):
        automation.CollectionRequest(source='off', key=uuid4())


def seed(db, priced=False):
    source = save_source(db, Source(name='TEST source', url='https://world.openfoodfacts.org',
                                   license='ODbL TEST', evidence='Synthetic fixture only'))
    product_id = create_product(db, CreateProduct(sku='STANDARD-TEST', barcode=CODE, name='TEST source food',
                                name_vi='Tên TEST', source_id=source), 'fixture-admin')
    publish(product_id, Review(version=1, evidence='TEST initial'), db, 'fixture-admin')
    if priced:
        approve_price(product_id, SalePrice(version=1, evidence='TEST price', amount_vnd=12345), db, 'fixture-admin')
    row = current_rows(db)[0]
    proposal = {'id': str(product_id), 'base_version': 1,
                'changes': {key: row[key] for key in ['name_vi', 'brand', 'category', 'package', 'image_url']},
                'evidence': {'name_vi_origin': 'editorial_translation', 'image': None, 'standardization': {}}}
    proposal['changes']['name_vi'] = 'Tên TEST đã biên tập'
    if priced:
        proposal['evidence']['standardization']['price_binding'] = approved_price_binding(db, product_id, 1)
    return product_id, proposal


def test_target_lookup_replay_uses_checkpoint_and_one_run(operating, monkeypatch):
    monkeypatch.setattr(collect, 'RATE_SECONDS', 0)
    monkeypatch.setattr(automation.time, 'sleep', lambda _: None)
    with operating() as db:
        db.row_factory = dict_row
        seed(db)
        request = automation.CollectionRequest(source='off', barcodes=[CODE], key=uuid4())
        run = automation.queue(db, 'fixture-admin', request)
        assert automation.queue(db, 'fixture-admin', request)['id'] == run['id']
        with pytest.raises(HTTPException) as changed:
            automation.queue(db, 'fixture-admin', automation.CollectionRequest(source='off', barcodes=[OTHER], key=request.key))
        assert changed.value.status_code == 409
        db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)', (run['id'],))
        calls = []
        def response(request):
            calls.append(str(request.url))
            assert request.url.params['code'] == CODE
            return httpx.Response(200, json={'products': [{'code': CODE, 'product_name': 'TEST source food', 'quantity': '100 g'}]})
        with httpx.Client(transport=httpx.MockTransport(response)) as client:
            crawler = collect.Collector(db, run['id'], client, 'off', True)
            crawler.collect(1); crawler.collect(1)
        assert len(calls) == 1
        assert db.execute('SELECT count(*) AS n FROM open_catalog.product_sources').fetchone()['n'] == 1
        assert db.execute('SELECT count(*) AS n FROM open_catalog.catalog_proposals').fetchone()['n'] == 1
        assert db.execute('SELECT count(*) AS n FROM retail.revisions').fetchone()['n'] == 1
        assert db.execute('SELECT count(*) AS n FROM retail.sale_prices').fetchone()['n'] == 0
        assert automation.queue(db, 'fixture-admin', request)['id'] == run['id']


def test_target_lookup_rejects_another_gtin_without_creating_records(operating, monkeypatch):
    monkeypatch.setattr(collect, 'RATE_SECONDS', 0)
    with operating() as db:
        db.row_factory = dict_row
        seed(db)
        run = automation.queue(db, 'fixture-admin', automation.CollectionRequest(source='off', barcodes=[CODE]))
        with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={'products': [{'code': OTHER}]}))) as client:
            with pytest.raises(collect.CollectionError, match='identity_mismatch'):
                collect.Collector(db, run['id'], client, 'off', True).collect(1)
        assert db.execute('SELECT count(*) AS n FROM open_catalog.product_sources').fetchone()['n'] == 0


def test_interrupted_target_batch_resumes_without_refetch_or_publication(operating, monkeypatch):
    monkeypatch.setattr(collect, 'PAGE_SIZE', 2)
    monkeypatch.setattr(collect, 'RATE_SECONDS', 0)
    monkeypatch.setattr(collect.time, 'sleep', lambda _: None)
    codes = [CODE, OTHER, '8934588063053']  # Synthetic source rows in TEST only.
    with operating() as db:
        db.row_factory = dict_row
        run = db.execute("INSERT INTO open_catalog.crawl_runs(actor,state,automation) VALUES ('TEST','running',true) RETURNING id").fetchone()['id']
        selection = {'barcodes': codes, 'purpose': 'catalog_standardization'}
        db.execute("INSERT INTO open_catalog.raw_pages(run_id,source,page,content_hash,payload) VALUES (%s,'off','selection',%s,%s)",
                   (run, collect.stable_hash(selection), Jsonb(selection)))
        db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)', (run,))
        calls, fail = [], [True]
        def response(request):
            group = request.url.params['code'].split(','); calls.append(group)
            if group == codes[2:] and fail[0]:
                return httpx.Response(503)
            return httpx.Response(200, json={'products': [{'code': code, 'product_name': 'TEST food'} for code in group]})
        with httpx.Client(transport=httpx.MockTransport(response)) as client:
            crawler = collect.Collector(db, run, client, 'off', True)
            with pytest.raises(collect.CollectionError):
                crawler.collect(1)
            assert db.execute('SELECT count(*) AS n FROM open_catalog.product_sources').fetchone()['n'] == 2
            fail[0] = False; crawler.collect(1)
        assert calls.count(codes[:2]) == 1
        assert db.execute('SELECT count(*) AS n FROM open_catalog.product_sources').fetchone()['n'] == 3
        assert db.execute('SELECT count(*) AS n FROM open_catalog.catalog_proposals').fetchone()['n'] == 3
        assert db.execute('SELECT count(*) AS n FROM retail.products').fetchone()['n'] == 0


@pytest.mark.anyio
async def test_existing_service_workflow_contract_and_roles(operating):
    with operating() as db:
        db.row_factory = dict_row
        seed(db)
    key = str(uuid4())
    body = {'source': 'off', 'barcodes': [CODE], 'key': key}
    async with client() as api:
        assert (await api.post('/api/v1/store/staff/collection/runs', headers=MANAGER, json=body)).status_code == 403
        first = await api.post('/api/v1/store/service/collection/runs', headers=SERVICE, json=body)
        assert first.status_code == 202
        replay = await api.post('/api/v1/store/service/collection/runs', headers=SERVICE, json=body)
        assert replay.status_code == 202 and replay.json()['id'] == first.json()['id']
        assert (await api.post('/api/v1/store/service/collection/runs', headers=SERVICE,
                               json={**body, 'barcodes': [OTHER]})).status_code == 409
    assert automation.CollectionRequest().source == 'both'  # Existing n8n bodies remain valid.


def test_priced_metadata_needs_separate_approval_and_replays_once(operating):
    with operating() as db:
        db.row_factory = dict_row
        product_id, proposal = seed(db, priced=True)
        with pytest.raises(HTTPException):
            stage(db, [proposal], 'fixture-operator')
        review = stage(db, [proposal], 'fixture-operator', include_priced_demo=True)
        assert stage(db, [proposal], 'fixture-operator', include_priced_demo=True)['id'] == review['id']
        with pytest.raises(HTTPException):
            approve(db, review['id'], review['digest'], 'fixture-reviewer')
        with pytest.raises(HTTPException):
            approve(db, review['id'], 'b' * 64, 'fixture-reviewer', preserve_demo_prices=True)
        assert db.execute('SELECT published_version FROM retail.products WHERE id=%s', (product_id,)).fetchone()['published_version'] == 1
        assert db.execute('SELECT count(*) AS n FROM retail.sale_prices').fetchone()['n'] == 1
        assert approve(db, review['id'], review['digest'], 'fixture-reviewer', preserve_demo_prices=True)['published'] == 1
        assert approve(db, review['id'], review['digest'], 'fixture-reviewer', preserve_demo_prices=True)['already_approved']
        prices = db.execute('SELECT amount_vnd,version FROM retail.sale_prices ORDER BY version').fetchall()
        assert prices == [{'amount_vnd': 12345, 'version': 1}, {'amount_vnd': 12345, 'version': 2}]
        assert db.execute('SELECT count(*) AS n FROM retail.stock_movements').fetchone()['n'] == 0


@pytest.mark.parametrize('changed', ['price', 'revision'])
def test_changed_price_or_revision_invalidates_exact_review(operating, changed):
    with operating() as db:
        db.row_factory = dict_row
        product_id, proposal = seed(db, priced=True)
        review = stage(db, [proposal], 'fixture-operator', include_priced_demo=True)
        if changed == 'price':
            approve_price(product_id, SalePrice(version=1, evidence='TEST concurrent price', amount_vnd=12346), db, 'fixture-admin')
        else:
            db.execute("UPDATE retail.revisions SET name_vi='TEST tamper' WHERE product_id=%s AND version=2", (product_id,))
        with pytest.raises(HTTPException) as stale:
            approve(db, review['id'], review['digest'], 'fixture-reviewer', preserve_demo_prices=True)
        assert stale.value.status_code == 409
        assert db.execute('SELECT published_version FROM retail.products WHERE id=%s', (product_id,)).fetchone()['published_version'] == 1


def test_live_is_refused_before_any_sql(monkeypatch):
    monkeypatch.setenv('RETAILOPS_DEMO', '1')
    db = SimpleNamespace(info=SimpleNamespace(dbname='retailops'))
    assert not review_database(db)
    with pytest.raises(HTTPException):
        stage(db, [], 'fixture', include_priced_demo=True)
    with pytest.raises(HTTPException):
        approve(db, uuid4(), 'a' * 64, 'fixture', preserve_demo_prices=True)


def test_barcode_only_name_cannot_be_published_as_identified_product(operating):
    with operating() as db:
        db.row_factory = dict_row
        run = db.execute("INSERT INTO open_catalog.crawl_runs(actor,state,automation) VALUES ('TEST','ready',true) RETURNING id").fetchone()['id']
        payload = {'name': CODE, 'name_vi': None, 'image_url': None}
        digest = collect.stable_hash(payload)
        db.execute("""INSERT INTO open_catalog.catalog_proposals(run_id,barcode,kind,payload,digest,warnings)
            VALUES (%s,%s,'new',%s,%s,'[]')""", (run, CODE, Jsonb(payload), digest))
        with pytest.raises(HTTPException) as unidentified:
            automation.review(run, CODE, automation.Decision(digest=digest, action='approve', note='TEST unknown identity'), db, 'fixture-admin')
        assert unidentified.value.status_code == 409
        assert db.execute('SELECT count(*) AS n FROM retail.products').fetchone()['n'] == 0


def test_partial_price_approval_rolls_back_the_entire_catalog_release(operating, monkeypatch):
    with operating() as db:
        db.row_factory = dict_row
        first_id, first = seed(db, priced=True)
        source_id = db.execute('SELECT source_id FROM retail.revisions WHERE product_id=%s', (first_id,)).fetchone()['source_id']
        second_id = create_product(db, CreateProduct(sku='STANDARD-OTHER-TEST', barcode=OTHER,
            name='Second TEST food', name_vi='Tên TEST thứ hai', source_id=source_id), 'fixture-admin')
        publish(second_id, Review(version=1, evidence='TEST initial'), db, 'fixture-admin')
        approve_price(second_id, SalePrice(version=1, evidence='TEST price', amount_vnd=22222), db, 'fixture-admin')
        second = {'id': str(second_id), 'base_version': 1, 'changes': {**first['changes'], 'name_vi': 'Tên TEST thứ hai đã biên tập'},
                  'evidence': {'name_vi_origin': 'editorial_translation', 'image': None,
                    'standardization': {'price_binding': approved_price_binding(db, second_id, 1)}}}
        review = stage(db, [first, second], 'fixture-operator', include_priced_demo=True)
        original = catalog_quality.approve_price
        calls = []
        def fail_second(product_id, *args):
            calls.append(product_id)
            if len(calls) == 2:
                raise HTTPException(409, 'TEST injected partial failure')
            return original(product_id, *args)
        monkeypatch.setattr(catalog_quality, 'approve_price', fail_second)
        with pytest.raises(HTTPException):
            approve(db, review['id'], review['digest'], 'fixture-reviewer', preserve_demo_prices=True)
        assert len(calls) == 2
        assert all(row['published_version'] == 1 for row in db.execute('SELECT published_version FROM retail.products'))
        assert db.execute('SELECT count(*) AS n FROM retail.sale_prices').fetchone()['n'] == 2
        assert db.execute('SELECT state FROM retail.quality_reviews WHERE id=%s', (review['id'],)).fetchone()['state'] == 'draft'
