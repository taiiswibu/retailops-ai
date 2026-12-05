"""Explicit isolated browser-test runtime. Never seeds operational inventory.

PGPASSWORD must be supplied by the caller. Create imports one real public catalog
reference read-only from the operational DB, with no price/stock/customer/order.
"""
import argparse
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from retailops.load import connect
from retailops.store.catalog import Feed, import_feed

TEST_DATABASE = 'retailops_test_inventory_browser'


def create():
    with connect() as source:
        source.row_factory = dict_row
        source.read_only = True
        item = source.execute("""SELECT p.sku,p.barcode,r.name,r.name_vi,r.package,r.image_url,
            r.source_item_url,r.reference_vnd,r.price_observed_on,r.reference_url,
            b.name AS brand,r.observed_at,s.name AS source_name,s.url AS source_url,s.license,s.evidence
            FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
            JOIN retail.sources s ON s.id=r.source_id LEFT JOIN retail.brands b ON b.id=r.brand_id
            WHERE p.barcode='8076809513739' AND p.active LIMIT 1""").fetchone()
        if not item:
            raise RuntimeError('Verified reference SKU unavailable; no synthetic substitute')
        dsn = source.info.dsn
    # The database name is a constant and creation fails if already present.
    with psycopg.connect(dsn,autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(TEST_DATABASE)))
    with psycopg.connect(dsn,dbname=TEST_DATABASE,row_factory=dict_row) as db:
        for path in sorted((Path(__file__).resolve().parents[2]/'sql').glob('[0-9]*.sql')):
            db.execute(path.read_text(encoding='utf-8'))
        source = {'name':item.pop('source_name'),'url':item.pop('source_url'),'license':item.pop('license'),'evidence':item.pop('evidence')}
        import_feed(Feed(source=source,items=[item]),db,'test-reference-import')
        db.execute('UPDATE retail.products SET published_version=current_version')
    print('Created isolated browser database; 1 real catalog reference; 0 suppliers/orders/stock/prices')


def serve():
    os.environ.update(PGDATABASE=TEST_DATABASE,RETAILOPS_OPERATING_STORE='1',RETAILOPS_DELIVERY='mock',
        RETAILOPS_ADMIN_TOKEN='fixture-admin',RETAILOPS_MANAGER_TOKEN='fixture-manager',RETAILOPS_SERVICE_TOKEN='fixture-service',
        RETAILOPS_REQUIRE_STAFF='1',RETAILOPS_CATALOG_WORKER='0',RETAILOPS_EXPIRATION_WORKER='1')
    import uvicorn
    uvicorn.run('retailops.api.app:app',host='127.0.0.1',port=8001)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('create','serve'))
    args = parser.parse_args()
    (create if args.action=='create' else serve)()
