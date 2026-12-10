"""Repeatable, read-only DEMO evaluation. --live uses explicitly enabled Free tier.

No customer queries or exports; compare prices/stock against independent retail SQL.
Artifacts remain ignored. Model text is never treated as factual evidence.
"""
import argparse
import json
import os
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from psycopg.rows import dict_row


def check(case, result, db):
    items = result.get('items', [])
    skus = {r['sku'] for r in items}
    expected = set(case['expected_skus'])
    kind = case['kind']
    success = (expected <= skus and bool(items)) if kind == 'products' else not items
    if kind == 'policy':
        success = success and bool(result.get('citations'))
    if kind == 'sign_in':
        success = success and 'Đăng nhập' in result.get('answer', '')
    if case.get('unpriced'):
        success = success and all(r['sale_vnd'] is None for r in items)
    facts_ok = True
    for row in items:
        actual = db.execute('''SELECT p.sku,price.amount_vnd,coalesce(b.sellable,0) available
            FROM retail.products p LEFT JOIN LATERAL (SELECT amount_vnd FROM retail.sale_prices
              WHERE product_id=p.id AND version=p.published_version ORDER BY approved_at DESC,id DESC LIMIT 1) price ON true
            LEFT JOIN retail.inventory_balances b ON b.product_id=p.id
            WHERE p.id=%s AND p.active AND p.published_version IS NOT NULL''', (row['id'],)).fetchone()
        facts_ok = facts_ok and bool(actual) and actual['amount_vnd'] == row['sale_vnd'] and actual['available'] == row['available']
        if 'maximum_vnd' in case:
            success = success and row['sale_vnd'] is not None and row['sale_vnd'] <= case['maximum_vnd']
        if case.get('in_stock'):
            success = success and row['can_order']
    return {'pass': bool(success and facts_ok), 'facts_ok': bool(facts_ok),
            'skus': sorted(skus), 'tool_calls': result.get('tools', []), 'mode': result.get('mode'),
            'provider': result.get('provider'), 'attempts': result.get('attempts', [])}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True)
    parser.add_argument('--live',action='store_true')
    args=parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    from retailops.demo_runtime import configure
    configure(args.root)
    from retailops.load import connect
    from retailops.store import shopping
    from retailops.store.operations import Question,answer_support
    cases=json.loads((Path(__file__).resolve().parents[1]/'tests/shopping_questions.json').read_text(encoding='utf8'))
    p=shopping.prefix()
    enabled=os.getenv(p+'ENABLED','0')
    records=[]
    with connect() as db:
        db.autocommit=True;db.row_factory=dict_row
        if db.info.dbname!='retailops_demo':raise RuntimeError('DEMO required')
        # A unique rate-limit bucket for the legacy baseline, no business writes.
        request=SimpleNamespace(client=SimpleNamespace(host='evaluation-'+str(os.getpid())))
        for case in cases:
            start=perf_counter()
            old=answer_support(Question(message=case['question']),request,db)
            os.environ[p+'ENABLED']='0'
            local=shopping.answer(db,case['question'],None,{},None)
            row={'id':case['id'],'question':case['question'],
                 'legacy_skus':[r['sku'] for r in old['items']], 'local':check(case,local,db)}
            if args.live:
                os.environ[p+'ENABLED']=enabled
                live=shopping.answer(db,case['question'],None,{},None)
                row['live']=check(case,live,db)
            row['elapsed_ms']=round((perf_counter()-start)*1000)
            records.append(row)
            print(json.dumps({'id':row['id'],'local':row['local']['pass'],
                'live':row.get('live',{}).get('pass'),'mode':row.get('live',{}).get('mode')},ensure_ascii=False),flush=True)
    product_cases=[c for c in cases if c['expected_skus']]
    summary={'cases':len(cases),'expected_product_cases':len(product_cases),
        'legacy_retrieval_hits':sum(set(c['expected_skus'])<=set(r['legacy_skus']) for c,r in zip(cases,records) if c['expected_skus']),
        'local_pass':sum(r['local']['pass'] for r in records),
        'local_retrieval_hits':sum(set(c['expected_skus'])<=set(r['local']['skus']) for c,r in zip(cases,records) if c['expected_skus']),
        'live_pass':sum(r.get('live',{}).get('pass',False) for r in records) if args.live else None,
        'live_retrieval_hits':sum(set(c['expected_skus'])<=set(r['live']['skus']) for c,r in zip(cases,records) if c['expected_skus']) if args.live else None,
        'provider_successes':sum(a['outcome']=='ok' for r in records for a in r.get('live',{}).get('attempts',[])),
        'facts_ok':all(r['local']['facts_ok'] and r.get('live',{}).get('facts_ok',True) for r in records)}
    dest=Path('output/playwright/shopping-assistant');dest.mkdir(parents=True,exist_ok=True)
    (dest/('evaluation-live.json' if args.live else 'evaluation-local.json')).write_text(
        json.dumps({'summary':summary,'records':records},ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    main()
