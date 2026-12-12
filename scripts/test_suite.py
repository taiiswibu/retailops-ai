"""Run regressions on temporary PostgreSQL TEST; retain only by explicit opt-in."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    # Credentials come from the caller's environment, never a command argument.
    name = os.environ.get('PGDATABASE', '')
    if not name.startswith('retailops_test_'):
        raise SystemExit('PGDATABASE must explicitly select retailops_test_*')
    if os.environ.get('PGHOST', '') not in {'127.0.0.1', 'localhost'}:
        raise SystemExit('Tests require loopback PostgreSQL')
    os.environ.update(RETAILOPS_TEST_POSTGRES='1', RETAILOPS_DEMO='0',
                      RETAILOPS_OPERATING_STORE='0', RETAILOPS_REQUIRE_STAFF='0',
                      RETAILOPS_DELIVERY='mock',
                      OPENBLAS_NUM_THREADS='1')
    os.environ.setdefault('RETAILOPS_TEST_KEEP_DATABASES', '0')
    # A fresh TEST baseline also supports rollback-only operations tests.
    import psycopg
    from psycopg import sql
    with psycopg.connect(dbname='postgres', autocommit=True) as admin:
        if admin.execute('SELECT 1 FROM pg_database WHERE datname=%s', (name,)).fetchone():
            raise SystemExit('Choose a fresh TEST database; existing databases are preserved')
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
    with psycopg.connect() as db:
        for migration in sorted((ROOT / 'sql').glob('[0-9]*.sql')):
            db.execute(migration.read_text(encoding='utf-8-sig'))
    import pytest
    os.chdir(ROOT)
    try:
        return pytest.main(['tests', '-q', '--tb=short', '-p', 'no:cacheprovider', *sys.argv[1:]])
    finally:
        if os.environ['RETAILOPS_TEST_KEEP_DATABASES'] != '1':
            # Drop only this invocation's freshly created baseline, never old TEST/LIVE.
            with psycopg.connect(dbname='postgres', autocommit=True) as admin:
                admin.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))


if __name__ == '__main__':
    raise SystemExit(main())
