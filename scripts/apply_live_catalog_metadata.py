"""Publish only label-backed metadata from the old review, without DEMO prices.

Dry run: python -m scripts.apply_live_catalog_metadata
After inspecting the printed GTINs and taking a retail schema backup:
  python -m scripts.apply_live_catalog_metadata --apply

Requires the ignored per-SKU image audit from audit_live_catalog.py --verify-images.
No prices, stock, orders or source identity are copied. Approval is version/digest bound.
"""

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path

from psycopg.rows import dict_row

from retailops.catalog.collect import stable_hash
from retailops.load import connect
from retailops.store.catalog_quality import stage, approve, approved_price_binding


PLAN = Path('output/consolidated/catalog-standardization/plan.json')
AUDIT = Path('output/live-catalog-audit/per-sku.json')
EXCLUDE = {'6940188813181': 'Chinese product',
           '8934804025780': 'Milo label not corroborated in prior audit'}


def select(plan, audit, db):
    current = {r['barcode']: r for r in audit['products']}
    products = {str(r['id']): r for r in db.execute('''
        SELECT id,barcode,current_version,published_version FROM retail.products
        WHERE active''').fetchall()}
    proposals, skipped = [], []
    for old in plan['proposals']:
        p = deepcopy(old)
        evidence = p['evidence']
        standard = evidence['standardization']
        code = standard['gtin']
        row = current[code]
        live = products.get(p['id'])
        basis = ' '.join(standard['basis'])
        reason = EXCLUDE.get(code)
        if not reason and 'Operator read of product label:' not in basis:
            reason = 'No physical unit/identity label corroboration'
        if not reason and (not live or live['barcode'] != code or
                           live['current_version'] != live['published_version'] or
                           live['published_version'] != p['base_version']):
            reason = 'LIVE version or GTIN differs from prior review'
        if not reason and approved_price_binding(db, p['id'], p['base_version']):
            reason = 'Approved sale price requires separate revision review'
        check = row['image_check']
        if not reason and (not row['image_url'] or not check or check['status'] != 'ok'
                           or not check['matches_saved_sha']):
            reason = 'Current image has no matching byte proof'
        if not reason and (standard['source_url'] != row['source_item_url'] or
                           row['source_license'] != 'ODbL-1.0; ảnh CC BY-SA'):
            reason = 'Source URL/license changed'
        if reason:
            skipped.append({'barcode': code, 'reason': reason})
            continue
        # Preserve the current verified image; previous alternate photos are not
        # promoted without a fresh visual review of the intended storefront face.
        p['changes']['image_url'] = row['image_url']
        evidence['image'] = {'url': row['image_url'], 'sha256': check['sha256'],
                             'width': check['width'], 'height': check['height'],
                             'checked_at': audit['audited_at']}
        standard.pop('price_binding', None)
        standard['stock_unit_policy'] = 'Unchanged; physical package unit is not inventory quantity.'
        evidence['live_review'] = {'checked_at': datetime.now(timezone.utc).isoformat(),
                                   'current_image_sha256': check['sha256'],
                                   'previous_plan_digest': plan['digest'],
                                   'sale_price_handling': 'No sale prices copied or approved'}
        proposals.append(p)
    return proposals, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    audit = json.loads(AUDIT.read_text(encoding='utf-8'))
    if len(audit['products']) != 118 or any(r['image_check'] is None for r in audit['products'] if r['image_url']):
        raise RuntimeError('First run a complete LIVE image audit')
    with connect() as db:
        db.row_factory = dict_row
        if db.execute('SELECT current_database() AS name').fetchone()['name'] != 'retailops':
            raise RuntimeError('This operator command targets LIVE retailops only')
        proposals, skipped = select(plan, audit, db)
        report = {'selected': len(proposals), 'barcode': [p['evidence']['standardization']['gtin'] for p in proposals],
                  'skipped': skipped, 'digest': stable_hash(proposals)}
        print(json.dumps(report, ensure_ascii=False))
        if args.apply:
            if not proposals:
                raise RuntimeError('Nothing to publish')
            review = stage(db, proposals, 'local-catalog-quality')
            result = approve(db, review['id'], review['digest'], 'local-catalog-quality')
            print(json.dumps({'review': str(review['id']), 'result': result}, default=str, ensure_ascii=False))


if __name__ == '__main__':
    main()
