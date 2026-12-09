"""Persistent TEST browser fixture, never DEMO/LIVE. No database/volume deletion."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import psycopg
from psycopg import sql

NAME = 'retailops_test_quality_20261208'


def configure(root):
    from retailops.demo_runtime import configure as demo
    demo(root)
    os.environ.update(PGDATABASE=NAME, RETAILOPS_DEMO='0', APP_ENV='test',
        RETAILOPS_REQUIRE_STAFF='1', RETAILOPS_CATALOG_WORKER='0', RETAILOPS_EXPIRATION_WORKER='0',
        RETAILOPS_DELIVERY='mock', RETAILOPS_ALLOW_UNCLASSIFIED_RECEIPT='1',
        RETAILOPS_SERVICE_TOKEN='fixture-service', RETAILOPS_REPORT_DELIVERY_WEBHOOK='')
    # A TEST approval must never dispatch to the DEMO Master inherited from demo().
    # Queue locally; an explicit TEST service call verifies mock delivery/replay.
    for key in tuple(os.environ):
        if key.startswith(('RETAILOPS_DEMO_SHOPPING_', 'RETAILOPS_REPORTING_', 'RETAILOPS_OPERATIONS_')):
            os.environ.pop(key, None)


def initialize():
    tree = Path(__file__).resolve().parents[1]
    with psycopg.connect(dbname='postgres', autocommit=True) as db:
        if not db.execute('SELECT 1 FROM pg_database WHERE datname=%s', (NAME,)).fetchone():
            db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(NAME)))
    from retailops.load import connect
    with connect() as db:
        assert db.info.dbname == NAME
        if not db.execute("SELECT to_regclass('auth.users')").fetchone()[0]:
            for p in sorted((tree / 'sql').glob('[0-9]*.sql')):
                db.execute(p.read_text(encoding='utf-8-sig'))
            sys.path.insert(0, str(tree / 'tests'))
            from staff_fixtures import seed_staff
            seed_staff(db)
    print('Persistent TEST schema ready; no database or volume deleted.')


def seed():
    with httpx.Client(base_url='http://127.0.0.1:8017/api/v1/store/', trust_env=False,
                      headers={'X-RetailOps-Action':'store'}, timeout=20) as client:
        mode = client.get('status').json()
        if not mode['test_environment']:
            raise RuntimeError('Refusing fixture outside TEST')
        client.cookies.set('retailops_staff_session','fixture-admin-session')
        if not client.get('products').json()['items']:
            source={'name':'TEST Browser QA','url':'https://supplier.example/qa','license':'Synthetic TEST fixture','evidence':'TEST only, no commercial records'}
            item={'sku':'TEST-QA-001','name':'TEST Browser QA product','name_vi':'TEST Sản phẩm kiểm thử',
                  'brand':'TEST','category':['TEST'],'reference_vnd':10000,'price_observed_on':'2026-12-08'}
            client.post('staff/import',json={'source':source,'items':[item]}).raise_for_status()
            product = client.get('staff/products?state=draft').json()['items'][0]['id']
            for endpoint, body in [('publish',{'version':1,'evidence':'TEST fixture publication'}),
                ('price',{'version':1,'amount_vnd':12000,'evidence':'TEST synthetic price'}),
                ('receipt',{'quantity':100,'evidence':'TEST synthetic QA stock 01'})]:
                client.post(f'staff/products/{product}/'+endpoint,json=body).raise_for_status()
        if client.post('login',json={'email':'qa-test@example.invalid','password':'customer-test-password'}).status_code != 200:
            client.post('register',json={'email':'qa-test@example.invalid','password':'customer-test-password'}).raise_for_status()
    print('TEST product/customer ready; only isolated fixture records.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('init','serve','seed','inject','repair'))
    p.add_argument('--root',required=True)
    args=p.parse_args()
    configure(args.root)
    if args.action=='init': initialize()
    elif args.action=='seed': seed()
    elif args.action=='serve':
        import uvicorn
        uvicorn.run('retailops.api.app:app',host='127.0.0.1',port=8017)
    else:
        folder=Path(__file__).resolve().parents[1]/'output/playwright/quality-fixture'
        folder.mkdir(parents=True,exist_ok=True)
        (folder/'fault.json').write_text(json.dumps({'catalog_503':args.action=='inject','label':'TEST browser-local simulation'}),encoding='utf-8')
        print('TEST browser fault '+('enabled' if args.action=='inject' else 'removed; retest required'))


if __name__=='__main__': main()
