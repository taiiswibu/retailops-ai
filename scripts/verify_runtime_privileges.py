"""Rehearse a runtime-role proposal on existing TEST, rolling back all changes.

No password, LOGIN role, LIVE grants or application configuration are changed.
This is a grant rehearsal, not a production deployment or migration.
"""
import argparse
import asyncio
from datetime import date, timedelta
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from retailops.demo_runtime import configure
from scripts.accept_price_batch import fingerprint


def grants(role, database):
    statements = [sql.SQL('CREATE ROLE {} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS').format(sql.Identifier(role)),
                  sql.SQL('GRANT CONNECT, TEMPORARY ON DATABASE {} TO {}').format(sql.Identifier(database), sql.Identifier(role))]
    for schema in ('retail', 'auth', 'open_catalog', 'automation'):
        statements.extend([
            sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema), sql.Identifier(role)),
            sql.SQL('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {} TO {}').format(sql.Identifier(schema), sql.Identifier(role)),
            sql.SQL('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {} TO {}').format(sql.Identifier(schema), sql.Identifier(role)),
        ])
    statements.extend([
        sql.SQL('GRANT USAGE ON SCHEMA historical TO {}').format(sql.Identifier(role)),
        sql.SQL('GRANT SELECT ON ALL TABLES IN SCHEMA historical TO {}').format(sql.Identifier(role)),
    ])
    return statements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.database.startswith('retailops_test_'):
        parser.error('Only an existing isolated TEST database may be rehearsed')
    if not args.output.resolve().is_relative_to((Path.cwd()/'output').resolve()):
        parser.error('Evidence must remain under ignored output/')
    configure(Path.cwd())
    os.environ.update(PGDATABASE=args.database, RETAILOPS_DEMO='0', APP_ENV='test',
                      RETAILOPS_REQUIRE_STAFF='1', RETAILOPS_CATALOG_WORKER='0',
                      RETAILOPS_EXPIRATION_WORKER='0', RETAILOPS_DELIVERY='mock')
    from retailops.api.app import app
    from retailops.commerce.auth import database as dependency
    role = 'retailops_test_runtime_' + uuid4().hex[:12]
    checks = []
    with psycopg.connect(row_factory=dict_row) as db:
        db.autocommit = True
        assert db.info.dbname == args.database
        tables = ['retail.'+r['tablename'] for r in db.execute("SELECT tablename FROM pg_tables WHERE schemaname='retail'")]
        before = fingerprint(db, tables)
        with db.transaction(force_rollback=True):
            for statement in grants(role, args.database):
                db.execute(statement)
            db.execute(sql.SQL('SET LOCAL ROLE {}').format(sql.Identifier(role)))
            flags = db.execute('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user').fetchone()
            assert not any(flags.values())
            checks.append('runtime has no superuser/createdb/createrole/replication/bypassrls')
            for name in ('pg_execute_server_program', 'pg_read_server_files', 'pg_write_server_files'):
                assert not db.execute('SELECT pg_has_role(current_user,%s,\'USAGE\') AS allowed', (name,)).fetchone()['allowed']
            checks.append('no server program/file roles')
            db.execute('SELECT count(*) FROM historical.active_snapshot')
            for query in ('UPDATE historical.active_snapshot SET singleton=singleton WHERE false',
                          'CREATE TABLE retail.runtime_role_forbidden (id integer)'):
                try:
                    with db.transaction():
                        db.execute(query)
                except psycopg.errors.InsufficientPrivilege:
                    pass
                else:
                    raise AssertionError('Runtime could mutate historical or create business tables')
            checks.append('historical SELECT allowed; historical UPDATE and retail DDL denied')

            async def smoke():
                app.dependency_overrides[dependency] = lambda: db
                try:
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test', headers={'X-RetailOps-Action':'store'}) as c:
                        r = await c.post('/api/v1/store/staff/login', json={'username':'admin', 'password':'staff-fixture-password'})
                        assert r.status_code == 200
                        root = '/api/v1/store/'
                        for path in ('products', 'staff/products', 'staff/inventory/balances'):
                            assert (await c.get(root+path)).status_code == 200
                        product = (await c.get(root+'staff/products', params={'q':'TEST-001'})).json()['items'][0]
                        code = uuid4().hex[:10].upper()
                        async def post(path, body):
                            response = await c.post(root+path, json=body)
                            assert response.status_code in (200,201), (path,response.status_code)
                            return response.json()
                        supplier = await post('staff/inventory/suppliers', {'code':'TEST-ROLE-'+code,'name':'TEST runtime privilege rehearsal'})
                        await post(f"staff/inventory/suppliers/{supplier['id']}/products", {'product_id':product['id'],'evidence':'TEST rollback-only mapping'})
                        po = await post('staff/inventory/purchases', {'code':'TEST-ROLE-'+code,'supplier_id':supplier['id'],'document':'TEST rollback-only PO','items':[{'product_id':product['id'],'ordered':1,'unit_cost_vnd':10000}]})
                        for action in ('submit','approve'):
                            po = await post(f"staff/inventory/purchases/{po['id']}/actions/{action}", {'version':po['version']})
                        await post(f"staff/inventory/purchases/{po['id']}/receipts", {'key':str(uuid4()),'document':'TEST role receipt '+code,'items':[{'purchase_item_id':po['items'][0]['id'],'received':1,'accepted':1,'rejected':0,'supplier_lot':'TEST-ROLE','expires_on':(date.today()+timedelta(days=30)).isoformat(),'unit_cost_vnd':10000}]})
                        assert (await c.get(root+'staff/inventory/reconciliation')).json() == []
                        checks.append('real ASGI staff login/catalog/supplier/PO approval/receipt/ledger work with limited role')
                finally:
                    app.dependency_overrides.pop(dependency, None)
            asyncio.run(smoke())
        assert fingerprint(db, tables) == before
        assert not db.execute('SELECT 1 FROM pg_roles WHERE rolname=%s', (role,)).fetchone()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    proposal = grants('retailops_app', 'retailops')
    args.output.with_suffix('.sql').write_text('-- REVIEW ONLY: no LOGIN/password; migrations stay with operator. Not applied to LIVE.\n' + '\n'.join(s.as_string()+';' for s in proposal), encoding='utf-8')
    result = {'status':'PASS','database':args.database,'checks':checks,'test_business_unchanged':True,'temporary_role_rolled_back':True,'live_privileges_changed':False,
              'limitations':'Bounded grant/API rehearsal only; startup migration split, new login/password delivery and full suite under runtime identity still required before LIVE rollout'}
    args.output.write_text(json.dumps(result,indent=2), encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
