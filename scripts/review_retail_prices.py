"""Explicit local reference-price review. Does not approve selling prices.

Use authenticated operator environment for PostgreSQL. Plans and backup evidence
stay outside Git. Publication requires the exact staged plan digest and run ID.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import UUID

from psycopg.rows import dict_row

from retailops.catalog.collect import stable_hash
from retailops.catalog.price_review import stage_prices, publish_prices
from retailops.load import connect


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['stage','publish'])
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--database',required=True)
    parser.add_argument('--actor',required=True)
    parser.add_argument('--digest',required=True)
    parser.add_argument('--run-id',type=UUID)
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--restore-evidence',type=Path)
    args=parser.parse_args()
    if os.getenv('PGHOST','127.0.0.1') not in ('127.0.0.1','localhost'):
        parser.error('Loopback PostgreSQL only')
    if os.getenv('PGDATABASE','retailops')!=args.database:
        parser.error('Explicit database must match operator environment')
    if not (args.database=='retailops' or args.database.startswith('retailops_test_')):
        parser.error('Use LIVE retailops or an isolated TEST database')
    plans=json.loads(args.plan.read_text(encoding='utf-8-sig'))
    if stable_hash(plans)!=args.digest:
        parser.error('Plan digest mismatch')
    if args.database=='retailops':
        if not args.backup or not args.restore_evidence:
            parser.error('LIVE requires backup and isolated restore evidence')
        digest=sha256(args.backup.read_bytes()).hexdigest()
        evidence=json.loads(args.restore_evidence.read_text(encoding='utf8'))
        if (evidence.get('backup_sha256','').lower()!=digest
            or not evidence.get('restore_verified')
            or not evidence.get('database','').startswith('retailops_test_')):
            parser.error('Backup/restore evidence mismatch')
    with connect() as db:
        db.row_factory=dict_row
        if db.execute('SELECT current_database() n').fetchone()['n']!=args.database:
            parser.error('Connected database mismatch')
        if args.action=='stage':
            result=stage_prices(db,plans,args.actor)
        else:
            if not args.run_id:
                parser.error('Publication requires staged run ID')
            result=publish_prices(db,args.run_id,plans,args.digest,args.actor)
    print(json.dumps(result))


if __name__=='__main__':
    main()
