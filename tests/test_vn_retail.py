"""Retailer barcode, unit, access and price gates without external requests."""

import json
import os

import httpx
import pytest

from retailops.catalog import vn_retail
from retailops.catalog.collect import Collector
from retailops.catalog.automation import CollectionRequest, queue
from retailops.store.catalog import (Source, CreateProduct, Review, catalog_term,
                                     create_product, publish, save_source)
from test_load import database
from psycopg.rows import dict_row


CODE = '8934637011523'


def client_for(price=1420000, sku=CODE, status=200):
    meta = {'product': {'handle': CODE, 'title': 'Tương ớt Cholimex 270g',
                        'vendor': 'Cholimex', 'price': price,
                        'selected_or_first_available_variant': {'sku': sku, 'price': price}}}
    page = f'<script>var meta = {json.dumps(meta)}; for (var attr in meta) {{}}</script>'

    def respond(request):
        if request.url.path == '/robots.txt':
            return httpx.Response(200, text='User-agent: *\nDisallow: /checkout\n')
        return httpx.Response(status, text=page)

    return httpx.Client(transport=httpx.MockTransport(respond), follow_redirects=False)


def test_exact_gtin_price_and_units():
    with client_for() as client:
        policy, digest = vn_retail.robots(client)
        item = vn_retail.product(client, CODE, policy)
    assert len(digest) == 64
    assert item['status'] == 'candidate'
    assert item['reference_vnd'] == 14200
    assert item['package_in_title'] == (270, 'g')
    assert vn_retail.quantity('1 l') == (1000, 'ml')
    assert vn_retail.quantity('220 ml') != vn_retail.quantity('270 g')
    assert not vn_retail.package_compatible('4 × 180 ml', 'Sữa hộp 180ml')
    assert not vn_retail.package_compatible(None, 'Lốc 4 x 180ml')
    assert vn_retail.package_compatible(None, 'Bia 333 lon 330ml')
    assert vn_retail.package_compatible('270 g', 'Tương ớt 270g')


def test_wrong_variant_and_rate_control_stop():
    with client_for(sku='8934637011524') as client:
        policy, _ = vn_retail.robots(client)
        assert vn_retail.product(client, CODE, policy)['status'] == 'identity_mismatch'
    with client_for(status=429) as client:
        policy, _ = vn_retail.robots(client)
        with pytest.raises(ValueError, match='vn_access_429'):
            vn_retail.product(client, CODE, policy)


@pytest.mark.skipif(os.getenv('RETAILOPS_TEST_POSTGRES') != '1', reason='Isolated PostgreSQL TEST required')
def test_master_vn_mode_stages_price_without_sale_price(database):
    with database() as db, client_for() as client:
        db.row_factory = dict_row
        source_id = save_source(db, Source(name='TEST OFF', url='https://world.openfoodfacts.org',
                                           license='ODbL-1.0; ảnh CC BY-SA', evidence='TEST only'))
        brand_id = catalog_term(db, 'brands', 'Cholimex')
        product_id = create_product(db, CreateProduct(sku='VN-TEST-1', barcode=CODE,
            name='Cholimex', package='270 g', source_id=source_id, brand_id=brand_id,
            source_item_url=f'https://world.openfoodfacts.org/product/{CODE}'), 'test')
        publish(product_id, Review(version=1, evidence='TEST release'), db, 'test')
        run = queue(db, 'test', CollectionRequest(source='vn', barcodes=[CODE]))['id']
        db.execute("UPDATE open_catalog.crawl_runs SET state='running' WHERE id=%s", (run,))
        db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)', (run,))
        db.execute("""INSERT INTO open_catalog.product_sources
            (run_id,barcode,source_id,name,brand,package,source_url,content_hash)
            VALUES (%s,%s,'off','Cholimex','Cholimex','270 g',%s,%s)""",
            (run,CODE,f'https://world.openfoodfacts.org/product/{CODE}','a'*64))
        Collector(db, run, client, 'vn', True).collect_vn_targets([CODE])
        price = db.execute('SELECT amount,source_url FROM open_catalog.price_observations WHERE run_id=%s',
                           (run,)).fetchone()
        assert int(price['amount']) == 14200
        assert price['source_url'] == f'https://genshai.com.vn/products/{CODE}'
        assert db.execute('SELECT count(*) AS n FROM retail.sale_prices').fetchone()['n'] == 0
        assert db.execute('SELECT count(*) AS n FROM open_catalog.catalog_proposals WHERE run_id=%s',
                          (run,)).fetchone()['n'] == 1
        db.execute("UPDATE retail.revisions SET package='500 g' WHERE product_id=%s AND version=1", (product_id,))
        second = queue(db, 'test', CollectionRequest(source='vn', barcodes=[CODE]))['id']
        db.execute("UPDATE open_catalog.crawl_runs SET state='running' WHERE id=%s", (second,))
        db.execute('INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s)', (second,))
        Collector(db, second, client, 'vn', True).collect_vn_targets([CODE])
        assert db.execute('SELECT count(*) AS n FROM open_catalog.price_observations WHERE run_id=%s',
                          (second,)).fetchone()['n'] == 0
        assert db.execute('SELECT unqualified_prices FROM open_catalog.data_quality_results WHERE run_id=%s',
                          (second,)).fetchone()['unqualified_prices'] == 1
