"""Verify a reviewed price batch on a fresh isolated restore; never publish LIVE.

Business backup excludes the two bulk historical tables. Keep output outside Git.
Credentials are read by the existing local runtime helper and never printed.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from retailops.catalog.collect import stable_hash
from retailops.catalog.price_review import stage_prices, publish_prices, validate_plan
from retailops.demo_runtime import configure
from scripts.audit_live_catalog import SQL


def fingerprint(db, tables):
    result = {}
    for table in tables:
        schema, name = table.split('.')
        rows = sorted(row['value'] for row in db.execute(sql.SQL(
            'SELECT row_to_json(t)::text AS value FROM {}.{} t'
        ).format(sql.Identifier(schema), sql.Identifier(name))))
        result[table] = {'count': len(rows), 'sha256': stable_hash(rows)}
    return result


def metrics(db):
    rows = [row['row_to_json'] for row in db.execute(SQL)]
    return {'products': len(rows), 'references': sum(r['reference_vnd'] is not None for r in rows),
            'sale_prices': sum(r['sale_vnd'] is not None for r in rows),
            'packages': sum(bool(r['package']) for r in rows),
            'can_order': sum(r['can_order'] for r in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--source-review', type=Path, required=True)
    parser.add_argument('--database', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not args.database.startswith('retailops_test_'):
        parser.error('Fresh retailops_test_* target required')
    if not args.output.resolve().is_relative_to((Path.cwd() / 'output').resolve()):
        parser.error('Backups and evidence must stay under ignored output/')
    configure(Path.cwd())
    os.environ.update(PGDATABASE=args.database, RETAILOPS_DEMO='0', APP_ENV='test',
                      RETAILOPS_OPERATING_STORE='0', RETAILOPS_DELIVERY='mock',
                      RETAILOPS_CATALOG_WORKER='0', RETAILOPS_EXPIRATION_WORKER='0')
    plans = json.loads(args.plan.read_text(encoding='utf-8-sig'))
    source_digest = sha256(args.source_review.read_bytes()).hexdigest()
    approved_hosts = set(json.loads(args.source_review.read_text(encoding='utf-8-sig'))['allowed_hosts'])
    from urllib.parse import urlsplit
    for plan in plans:
        if plan['source_use_review_sha256'] != source_digest:
            parser.error('Plan must bind the supplied source-use review')
        validate_plan(plan)
        for observation in [plan['observation'], *plan.get('other_observations', [])]:
            if urlsplit(observation['url']).hostname not in approved_hosts:
                parser.error('Observation outside the reviewed source scope')
            validate_plan({**plan, 'observation': observation, 'price_basis': 'displayed'})
    args.output.mkdir(parents=True, exist_ok=True)
    backup = args.output / 'business-before.dump'
    if backup.exists():
        parser.error('Choose a new output directory; existing backups are preserved')
    with psycopg.connect(dbname='postgres', autocommit=True) as admin:
        if admin.execute('SELECT 1 FROM pg_database WHERE datname=%s', (args.database,)).fetchone():
            parser.error('Target already exists; choose a fresh TEST database')
    with psycopg.connect(dbname='retailops', row_factory=dict_row) as live:
        live.read_only = True
        tables = ['retail.' + row['tablename'] for row in live.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='retail' ORDER BY tablename")]
        before = fingerprint(live, tables)
        baseline = metrics(live)
    command = ['docker', 'exec', 'retailops_ai-db-1', 'pg_dump', '-U', 'retailops',
               '-d', 'retailops', '-Fc', '--no-owner', '--no-acl',
               '--exclude-table-data=historical.transaction_lines',
               '--exclude-table-data=historical.rejected_rows']
    for schema in ('retail', 'auth', 'open_catalog', 'automation', 'historical'):
        command.extend(['-n', schema])
    with backup.open('xb') as handle:
        subprocess.run(command, stdout=handle, check=True, timeout=120)
    with psycopg.connect(dbname='postgres', autocommit=True) as admin:
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(args.database)))
    with backup.open('rb') as handle:
        subprocess.run(['docker', 'exec', '-i', 'retailops_ai-db-1', 'pg_restore',
                        '-U', 'retailops', '-d', args.database, '--no-owner', '--no-acl',
                        '--exit-on-error'], stdin=handle, check=True, timeout=120)
    digest = stable_hash(plans)
    actor = 'test-price-acceptance'
    with psycopg.connect(dbname=args.database, row_factory=dict_row) as db:
        assert fingerprint(db, tables) == before, 'Restored business data mismatch'
        assert metrics(db) == baseline
        revisions = list(db.execute('SELECT product_id,version,row_to_json(r)::text AS value FROM retail.revisions r'))
        revision_keys = {(r['product_id'], r['version']): r['value'] for r in revisions}
        protected = ['retail.sale_prices', 'retail.stock_movements', 'retail.inventory_balances',
                     'retail.orders', 'retail.goods_receipts', 'retail.purchase_orders']
        protected_before = fingerprint(db, protected)
        # A complete publish inside an aborted transaction must leave no changes.
        class RollbackProbe(Exception):
            pass
        rollback_tables = tables + ['open_catalog.crawl_runs', 'open_catalog.catalog_proposals',
                                   'open_catalog.collection_events', 'open_catalog.price_observations']
        rollback_before = fingerprint(db, rollback_tables)
        try:
            with db.transaction():
                staged = stage_prices(db, plans, actor)
                result = publish_prices(db, UUID(staged['run_id']), plans, digest, actor)
                assert result['published'] == len(plans)
                raise RollbackProbe()
        except RollbackProbe:
            pass
        assert fingerprint(db, rollback_tables) == rollback_before, 'Rollback changed data'
        staged = stage_prices(db, plans, actor)
        assert stage_prices(db, plans, actor)['replayed']
        result = publish_prices(db, UUID(staged['run_id']), plans, digest, actor)
        assert result['published'] == len(plans)
        after_publish = fingerprint(db, rollback_tables)
        assert publish_prices(db, UUID(staged['run_id']), plans, digest, actor)['replayed']
        assert fingerprint(db, rollback_tables) == after_publish, 'Replay changed data'
        assert fingerprint(db, protected) == protected_before, 'Protected business data changed'
        now_revisions = {(r['product_id'], r['version']): r['value'] for r in db.execute(
            'SELECT product_id,version,row_to_json(r)::text AS value FROM retail.revisions r')}
        assert all(now_revisions[key] == value for key, value in revision_keys.items())
        assert len(now_revisions) == len(revision_keys) + len(plans)
        audit = db.execute('SELECT count(*) AS n FROM retail.catalog_audit').fetchone()['n']
        assert audit > before['retail.catalog_audit']['count']
        after = metrics(db)
        assert after['references'] == baseline['references'] + len(plans)
        assert after['sale_prices'] == baseline['sale_prices']
        assert after['can_order'] == baseline['can_order']
    with psycopg.connect(dbname='retailops', row_factory=dict_row) as live:
        live.read_only = True
        assert fingerprint(live, tables) == before, 'LIVE changed during acceptance'
    evidence = {'verified_at': datetime.now(timezone.utc).isoformat(), 'database': args.database,
                'backup_sha256': sha256(backup.read_bytes()).hexdigest(), 'restore_verified': True,
                'plan_digest': digest, 'plans': len(plans), 'observations': sum(
                    1 + len(p.get('other_observations', [])) for p in plans),
                'before': baseline, 'after_test': after, 'staged': staged, 'publication': result,
                'rollback_verified': True, 'replay_verified': True, 'old_revisions_preserved': True,
                'live_unchanged': True, 'protected_tables': protected_before,
                'limitations': 'TEST only; excludes bulk historical data and n8n; no LIVE approval'}
    (args.output / 'acceptance.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
    print(json.dumps(evidence))


if __name__ == '__main__':
    main()
