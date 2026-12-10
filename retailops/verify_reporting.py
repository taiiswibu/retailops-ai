"""Independently reconcile the latest three retail reporting drafts; no writes."""
import argparse
import json
from datetime import datetime
from pathlib import Path

from psycopg.rows import dict_row

from retailops.demo_runtime import configure
from retailops.load import connect


def reconcile(db, e):
    """Separate queries/formulas from the report builder, using persisted scope."""
    p=e['period'];m=e['metrics'];checks={}
    def match(key,value):
        expected=m[key]
        assert (str(expected)==str(value)) or expected==value,(e['agent'],key,expected,value)
        checks[key]=value
    def rows(query,args=()):return db.execute(query,args).fetchall()
    def one(query,args=()):return rows(query,args)[0]['value']
    dates=(p['start'],p['end'],p['as_of'])
    scope="(created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date BETWEEN %s AND %s AND created_at<=%s"
    if e['agent']=='sales':
        orders=rows('SELECT * FROM retail.orders WHERE '+scope,dates)
        receipts=rows('SELECT amount_vnd,review_required FROM retail.payment_receipts WHERE '+scope,dates)
        match('orders',len(orders));match('collected_vnd',sum(r['amount_vnd'] for r in receipts))
        match('receipts',len(receipts));match('cancelled',sum(o['order_state']=='cancelled' for o in orders))
        match('expired',sum(o['order_state']=='expired' for o in orders))
        match('pending',sum(o['order_state'] not in ('completed','cancelled','expired') for o in orders))
        unpaid=[o for o in orders if o['payment_state']!='paid' and o['order_state'] not in ('cancelled','expired')]
        match('outstanding_vnd',sum(o['total_vnd']+o['shipping_fee_vnd'] for o in unpaid if o['fee_accepted']))
        match('awaiting_fee_orders',sum(not o['fee_accepted'] for o in unpaid))
        match('review_required',sum(r['review_required'] for r in receipts))
        counts={};days={}
        for o in orders:
            counts[o['order_state']]=counts.get(o['order_state'],0)+1
        for r in rows("SELECT (created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS day FROM retail.orders WHERE "+scope,dates):
            d=str(r['day']);days[d]=days.get(d,0)+1
        assert counts=={r['state']:r['orders'] for r in m['by_status']}
        assert days=={r['day']:r['orders'] for r in m['by_day']}
        top=rows("""SELECT i.sku,sum(i.quantity) units,sum(i.quantity*i.price_vnd) value
            FROM retail.order_items i WHERE i.order_id IN (SELECT id FROM retail.orders WHERE """+scope+" AND order_state='completed') GROUP BY i.sku ORDER BY units DESC,i.sku LIMIT 5",dates)
        assert [(r['sku'],r['units'],str(r['value'])) for r in top]==[(r['sku'],r['units'],str(r['item_value_vnd'])) for r in m['top_products']]
        checks['status_day_top_products']='matched'
    elif e['agent']=='admin':
        match('total',one('SELECT count(*) value FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version'))
        match('missing_price',one('''SELECT count(*) value FROM retail.products p WHERE active AND NOT EXISTS
            (SELECT 1 FROM retail.sale_prices s WHERE s.product_id=p.id AND s.version=p.published_version)'''))
        match('missing_image',one('SELECT count(*) value FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version WHERE image_url IS NULL'))
        match('pending_orders',one("SELECT count(*) value FROM retail.orders WHERE order_state NOT IN ('completed','cancelled','expired')"))
        match('unknown_expiry_batches',one('SELECT count(*) value FROM retail.batches WHERE on_hand>0 AND expires_on IS NULL'))
        # Physical balances are derived independently from append-only movement signs.
        totals=rows("""SELECT p.stock_unit,coalesce(sum(CASE WHEN m.kind IN ('reserve','release') THEN 0 ELSE m.quantity END),0)::bigint AS value
            FROM retail.products p LEFT JOIN retail.stock_movements m ON m.product_id=p.id GROUP BY p.stock_unit ORDER BY p.stock_unit""")
        assert [(r['stock_unit'],r['value']) for r in totals]==[(r['stock_unit'],r['on_hand']) for r in m['units']]
        checks['on_hand_by_unit']='ledger matched'
        for k,q in [('out_skus',"SELECT count(*) value FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id WHERE p.active AND p.published_version IS NOT NULL AND i.sellable=0"),
                    ('low_skus','SELECT count(*) value FROM retail.inventory_balances i JOIN retail.products p ON p.id=i.product_id WHERE p.active AND i.sellable<i.minimum_stock'),
                    ('expired_batches',"SELECT count(*) value FROM retail.batches WHERE on_hand>0 AND expires_on<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"),
                    ('near_batches',"SELECT count(*) value FROM retail.batches WHERE on_hand>0 AND expires_on BETWEEN (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AND (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date+(SELECT expiry_days FROM retail.inventory_policy)")]:
            match(k,one(q))
    else:
        runs=rows("SELECT * FROM retail.agent_runs WHERE (started_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date BETWEEN %s AND %s AND started_at<=%s",dates)
        # A run started before its own evidence timestamp is intentionally running in that snapshot.
        match('runs',len(runs));match('chatbot_runs',sum(r['agent']=='support' for r in runs))
        completed=[r for r in runs if r['finished_at'] is not None and r['finished_at']<=datetime.fromisoformat(p['as_of'])]
        match('fallback_runs',sum(r['fallback'] is not None for r in completed))
        attempts=[a for r in completed if r['result'] for a in r['result'].get('attempts',[])]
        match('api_errors',sum(a['outcome']!='ok' for a in attempts))
        tokens=[r['tokens'] for r in completed if r['tokens'] is not None]
        match('tokens',sum(tokens) if tokens else None)
        assert sum(x['calls'] for x in m['providers'])==len(attempts)
        for group in m['providers']:
            a=[x for x in attempts if (x['provider'],x['model'])==(group['provider'],group['model'])]
            for key in ('input_tokens','output_tokens'):
                values=[x[key] for x in a if x[key] is not None]
                assert str(group[key])==str(sum(values) if values else None)
        checks['provider_calls_usage']='matched'
    return checks


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();configure(args.root)
    with connect() as db:
        db.row_factory=dict_row
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        results={}
        for agent in ('sales','admin','ai-ops'):
            r=db.execute("""SELECT v.evidence FROM retail.report_versions v JOIN retail.reports r ON r.id=v.report_id
                WHERE v.version=1 AND v.evidence->>'agent'=%s ORDER BY r.created_at DESC LIMIT 1""",(agent,)).fetchone()
            if not r:raise RuntimeError('Run '+agent+' before verification')
            results[agent]=reconcile(db,r['evidence'])
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(results,default=str,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(results,default=str,ensure_ascii=False))


if __name__=='__main__': main()
