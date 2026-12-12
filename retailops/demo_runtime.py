"""Persistent, loopback-only Demo runtime. Never imports operational credentials except DB access."""
import argparse
import os
import subprocess
from pathlib import Path

import psycopg
from psycopg import sql

DATABASE = "retailops_demo"


def configure(root):
    # Deliberately allowlist two local DB settings; no LLM/Telegram/n8n secrets.
    settings = {}
    for line in (Path(root) / '.env').read_text(encoding='utf-8-sig').splitlines():
        key, sep, value = line.partition('=')
        if sep and key in {'POSTGRES_PASSWORD', 'PGPORT'}:
            settings[key] = value.strip().strip('"').strip("'")
    if not settings.get('POSTGRES_PASSWORD'):
        raise RuntimeError('Missing local DB password')
    for key in tuple(os.environ):
        if key.startswith(('GEMINI_', 'GROQ_', 'TELEGRAM_', 'N8N_')) or key in {
            'RETAILOPS_ADMIN_TOKEN', 'RETAILOPS_MANAGER_TOKEN', 'RETAILOPS_ORDER_WEBHOOK_URL'}:
            os.environ.pop(key, None)
    os.environ.update(PGHOST='127.0.0.1', PGPORT=settings.get('PGPORT', '55432'),
                      PGUSER='retailops', PGPASSWORD=settings['POSTGRES_PASSWORD'],
                      PGDATABASE=DATABASE, RETAILOPS_DEMO='1', RETAILOPS_OPERATING_STORE='1',
                      RETAILOPS_DELIVERY='mock', RETAILOPS_REQUIRE_STAFF='1',
                      RETAILOPS_CATALOG_WORKER='1', RETAILOPS_EXPIRATION_WORKER='1',
                      RETAILOPS_SERVICE_TOKEN='demo-local-service-only', APP_ENV='demo')
    # Historical UCI files remain in the main workspace; the V2 worktree has
    # no copied raw/processed dataset. These paths are read-only API inputs.
    processed = (Path(root) / 'data/processed').resolve()
    os.environ['RETAILOPS_PROCESSED'] = str(processed)
    os.environ['RETAILOPS_FORECAST_DIR'] = str(processed / 'forecasts')
    os.environ.update(RETAILOPS_REPORT_DELIVERY_WEBHOOK='http://127.0.0.1:5683/webhook/retailops-master-delivery',
                      RETAILOPS_N8N_HEALTH_URL='http://127.0.0.1:5683/healthz/readiness')
    os.environ['RETAILOPS_REVISION'] = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=Path(__file__).resolve().parents[1], text=True).strip()
    # Separate explicit shopping config, never reuse operational report credentials.
    prefix = 'RETAILOPS_DEMO_SHOPPING_'
    allowed = {prefix + k for k in ('ENABLED','FREE_TIER_CONFIRMED','GEMINI_API_KEY','GEMINI_MODEL','GROQ_API_KEY','GROQ_MODEL')}
    for key in allowed:
        os.environ.pop(key, None)
    shopping = Path(root) / '.env.demo-shopping'
    if shopping.exists():
        for line in shopping.read_text(encoding='utf-8-sig').splitlines():
            key, sep, value = line.partition('=')
            if sep and key in allowed:
                os.environ[key] = value.strip().strip('"').strip("'")
    operations_keys = {'RETAILOPS_OPERATIONS_TOKEN', 'RETAILOPS_QA_STAFF_CREDENTIAL', 'RETAILOPS_QA_FIXTURE_ENABLED'}
    for key in operations_keys:
        os.environ.pop(key, None)
    operations = Path(root) / '.env.demo-operations'
    if operations.exists():
        for line in operations.read_text(encoding='utf-8-sig').splitlines():
            key, sep, value = line.partition('=')
            if sep and key in operations_keys:
                os.environ[key] = value.strip().strip('"').strip("'")


def verify():
    from retailops.load import connect
    with connect() as db:
        if db.execute('SELECT current_database()').fetchone()[0] != DATABASE:
            raise RuntimeError('Demo database mismatch')
        if db.execute("SELECT to_regclass('auth.users')").fetchone()[0] is None:
            raise RuntimeError('Run Demo init first')


def initialize():
    from retailops.load import connect
    with psycopg.connect(dbname='postgres', autocommit=True) as admin:
        if not admin.execute('SELECT 1 FROM pg_database WHERE datname=%s', (DATABASE,)).fetchone():
            admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(DATABASE)))
    with connect() as db:
        if db.info.dbname != DATABASE:
            raise RuntimeError('Refusing migration outside Demo')
        for path in sorted((Path(__file__).resolve().parents[1] / 'sql').glob('[0-9]*.sql')):
            db.execute(path.read_text(encoding='utf-8-sig'))
    print('Demo schema ready: retailops_demo; no LIVE business writes')


def main():
    raise SystemExit('DEMO runtime retired: use LIVE start.ps1; use isolated TEST for fixtures')

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('init', 'serve', 'bootstrap', 'verify', 'seed'))
    parser.add_argument('--root', required=True, help='Main workspace containing local .env')
    parser.add_argument('--username', default='demo-admin')
    args = parser.parse_args()
    configure(args.root)
    if args.action == 'init':
        initialize()
        return
    verify()
    if args.action == 'serve':
        import uvicorn
        uvicorn.run('retailops.api.app:app', host='127.0.0.1', port=8016)
    elif args.action == 'seed':
        import sys
        from psycopg.conninfo import make_conninfo
        from retailops.demo_seed import main as seed
        os.environ['RETAILOPS_DEMO_SOURCE_DSN'] = make_conninfo(
            host=os.environ['PGHOST'], port=os.environ['PGPORT'], user=os.environ['PGUSER'],
            password=os.environ['PGPASSWORD'], dbname='retailops')
        sys.argv = ['demo_seed', '--username', args.username]
        seed()
    elif args.action == 'bootstrap':
        import sys
        from retailops.staff import main as bootstrap
        sys.argv = ['staff', args.username, '--name', 'Quản trị DEMO']
        bootstrap()
    else:
        print('Verified isolated Demo database')


if __name__ == '__main__':
    main()
