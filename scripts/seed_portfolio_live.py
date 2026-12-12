"""One authorized, atomic portfolio seed through existing retail business functions."""

import hashlib
import os
import statistics
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

from psycopg.rows import dict_row

from retailops.load import connect
from retailops.store.catalog import BulkSalePriceApproval, approve_prices_bulk, search
from retailops.store.inventory import (Supplier, SupplierProduct, ProductPolicy, Purchase,
    Version, GoodsReceipt, ReceiptLine, add_supplier, link_supplier, product_policy,
    add_purchase, transition_purchase, receive_goods)

ROOT = Path(__file__).resolve().parents[1]
ACTOR = 'portfolio:Võ Văn Tài-authorized-2026-12-12'
SUPPLIER = 'PORTFOLIO-SUPPLIER'
DOCUMENT = 'PORTFOLIO SIMULATED RECEIPT 2026-12-12 · không phải chứng từ thật'


def configure():
    settings = {}
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        key, separator, value = line.partition('=')
        if separator and key in {'POSTGRES_PASSWORD', 'PGPORT'}:
            settings[key] = value.strip().strip('"').strip("'")
    os.environ.update(PGHOST='127.0.0.1', PGPORT=settings.get('PGPORT','55432'),
                      PGUSER='retailops', PGPASSWORD=settings['POSTGRES_PASSWORD'],
                      PGDATABASE='retailops', RETAILOPS_DEMO='0')


def catalog(db):
    return sorted([item for offset in (0, 100) for item in search(db, limit=100, offset=offset)],
                  key=lambda item: item['sku'])


def fingerprint(db, table):
    rows = sorted(row['data'] for row in db.execute(f'SELECT row_to_json(t)::text AS data FROM {table} t'))
    return hashlib.sha256('\n'.join(rows).encode()).hexdigest()


def main():
    configure()
    with connect() as db:
        db.row_factory = dict_row
        db.autocommit = True
        assert db.info.dbname == 'retailops'
        with db.transaction():
            before = catalog(db)
            assert len(before) == 118
            existing = db.execute("SELECT count(*) AS n FROM retail.purchase_orders WHERE code LIKE 'PORTFOLIO-20261212-%'").fetchone()['n']
            if existing:
                assert existing == 2 and all(item['sale_vnd'] is not None and item['available'] >= 100
                                             and item['can_order'] for item in before)
                print({'replayed': True, 'priced': len(before), 'sellable': len(before),
                       'stock_units': sum(item['available'] for item in before)})
                return
            old_prices = {item['id']: item['sale_vnd'] for item in before if item['sale_vnd'] is not None}
            assert len(old_prices) == 98
            protected = {table: fingerprint(db, table) for table in ('auth.users','retail.customers')}
            assert db.execute("SELECT count(*) FROM retail.purchase_orders WHERE code LIKE 'PORTFOLIO-20261212-%'").fetchone()['count'] == 0
            assert db.execute('SELECT count(*) FROM retail.goods_receipts').fetchone()['count'] == 0
            assert all(item['available'] == 0 for item in before)
            by_category = {}
            for item in before:
                if item['sale_vnd'] is not None:
                    by_category.setdefault(item['category'] or '', []).append(item['sale_vnd'])
            overall = statistics.median(old_prices.values())
            missing = [item for item in before if item['sale_vnd'] is None]
            proposals = []
            for item in missing:
                median = statistics.median(by_category.get(item['category'] or '', []) or [overall])
                amount = max(1000, round(median / 1000) * 1000)
                proposals.append({'product_id': item['id'], 'version': item['published_version'],
                                  'amount_vnd': amount})
            assert len(proposals) == 20
            approval = BulkSalePriceApproval(items=proposals,
                evidence='PORTFOLIO SIMULATED ASSUMPTION · category median of 98 approved LIVE prices; '
                         'not a sourced reference price; owner authorized 2026-12-12')
            price_result = approve_prices_bulk(approval, db, ACTOR)
            assert price_result['approved'] == 20
            after_price = catalog(db)
            assert len(after_price) == 118 and all(item['sale_vnd'] is not None for item in after_price)
            assert all(next(row for row in after_price if row['id'] == pid)['sale_vnd'] == amount
                       for pid, amount in old_prices.items())
            supplier = add_supplier(Supplier(code=SUPPLIER, name='Nhà cung cấp mô phỏng PORTFOLIO',
                terms='Dữ liệu phục vụ portfolio, không có giao dịch hay giao hàng thật'), db, ACTOR)
            for item in after_price:
                link_supplier(supplier['id'], SupplierProduct(product_id=item['id'],
                    evidence='PORTFOLIO SIMULATED supplier linkage · owner authorized 2026-12-12'), db, ACTOR)
                product_policy(item['id'], ProductPolicy(expiry_required=True,
                    stock_unit=item['stock_unit'], minimum_stock=0,
                    evidence='PORTFOLIO SIMULATED expiry policy; all seeded lots have +365 day expiry'), db, ACTOR)
            expiry = date.today() + timedelta(days=365)
            po_ids = []
            for part, start in enumerate((0, 100), 1):
                group = after_price[start:start+100]
                po = add_purchase(Purchase(code=f'PORTFOLIO-20261212-{part:02d}', supplier_id=supplier['id'],
                    document=DOCUMENT, notes='PORTFOLIO SIMULATED · 100 units per SKU; cost ~70% of sale price',
                    items=[{'product_id':item['id'], 'ordered':100,
                            'unit_cost_vnd':max(1,round(item['sale_vnd']*0.7))} for item in group]), db, ACTOR)
                for action in ('submit','approve'):
                    po = transition_purchase(po['id'], action, Version(version=po['version']), db, ACTOR)
                lines = []
                by_id = {item['id']:item for item in group}
                for line in po['items']:
                    product = by_id[line['product_id']]
                    lines.append(ReceiptLine(purchase_item_id=line['id'], received=100, accepted=100,
                        rejected=0, supplier_lot='PORTFOLIO-'+product['sku'], expires_on=expiry,
                        unit_cost_vnd=line['unit_cost_vnd']))
                receipt = receive_goods(po['id'], GoodsReceipt(
                    key=uuid5(NAMESPACE_URL, f'portfolio-2026-12-12-{part}'),
                    document=DOCUMENT, items=lines), db, ACTOR)
                assert not receipt['replayed']
                po_ids.append(str(po['id']))
            final = catalog(db)
            assert len(final) == 118 and all(item['sale_vnd'] is not None and item['available'] >= 100
                                             and item['can_order'] for item in final)
            assert all(fingerprint(db, table) == value for table, value in protected.items())
            print({'priced':len(final), 'new_assumed_prices':len(proposals), 'sellable':sum(i['can_order'] for i in final),
                   'po_count':len(po_ids), 'receipt_count':2, 'stock_units':sum(i['available'] for i in final),
                   'price_digest':price_result['digest']})


if __name__ == '__main__':
    main()
