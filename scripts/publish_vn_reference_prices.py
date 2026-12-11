"""Publish verified public VND price facts, never approve sale prices.

Reads the ignored Genshai evidence file. Dry run by default; --apply publishes
reference-only revisions after exact barcode, unit, brand and version checks.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import unicodedata

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from retailops.catalog.collect import stable_hash
from retailops.load import connect
from retailops.store.catalog import Revision, Release, locked_product, save_revision, publish_release, record_audit
from retailops.store.catalog_quality import approved_price_binding
from retailops.catalog.vn_retail import BASE, quantity


EVIDENCE = Path('output/live-catalog-audit/genshai-evidence.json')


def plain(value):
    value = unicodedata.normalize('NFKD', value or '')
    return re.sub(r'[^a-z0-9]', '', ''.join(c for c in value if not unicodedata.combining(c)).lower())


def assess(db, item):
    code = item['barcode']
    row = db.execute('''SELECT p.id,p.active,p.barcode,p.current_version,p.published_version,
        r.*,b.name AS brand FROM retail.products p
        JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
        LEFT JOIN retail.brands b ON b.id=r.brand_id WHERE p.barcode=%s''', (code,)).fetchone()
    if not row or not row['active'] or row['current_version'] != row['published_version']:
        return None, 'Product absent, inactive or unpublished draft'
    if row['reference_vnd'] is not None:
        return None, 'Already has reference price'
    if approved_price_binding(db, row['id'], row['current_version']):
        return None, 'Approved sale price requires separate revision review'
    if item['status'] != 'candidate' or code == '6940188813181':
        return None, 'Collector identity/package gate or Chinese product exclusion'
    if item['url'] != f'{BASE}/products/{code}' or not re.fullmatch(r'[a-f0-9]{64}', item['page_sha256']):
        return None, 'Missing exact URL/content evidence'
    captured = datetime.fromisoformat(item['fetched_at'])
    if (captured.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-captured).total_seconds() <= 86400):
        return None, 'Price observation stale or future dated'
    catalog_unit = quantity(row['package'])
    source_unit = tuple(item['package_in_title']) if item['package_in_title'] else None
    if not source_unit or (catalog_unit and catalog_unit != source_unit):
        return None, 'Catalog and retailer package differ or no physical unit'
    brand = plain(row['brand'])
    retail_identity = plain(item['title'] + ' ' + item['brand'])
    if not brand or brand not in retail_identity:
        return None, 'Current brand not corroborated by retailer title/vendor'
    price = item['reference_vnd']
    if not isinstance(price, int) or not 0 < price <= 9999999999:
        return None, 'Invalid positive integer VND price'
    return row, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    data = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    candidates = [item for item in data['products'] if item['status'] == 'candidate']
    if len({item['barcode'] for item in candidates}) != len(candidates):
        raise RuntimeError('Duplicate GTIN in evidence')
    with connect() as db:
        db.row_factory = dict_row
        if db.execute('SELECT current_database() AS name').fetchone()['name'] != 'retailops':
            raise RuntimeError('Expected LIVE retailops database')
        accepted, skipped = [], []
        for item in candidates:
            row, reason = assess(db, item)
            if reason:
                skipped.append({'barcode': item['barcode'], 'reason': reason})
            else:
                accepted.append({'barcode': item['barcode'], 'price': item['reference_vnd'],
                                 'version': row['current_version'], 'url': item['url']})
        print(json.dumps({'accepted': accepted, 'skipped': skipped,
                          'evidence_sha256': stable_hash(data)}, ensure_ascii=False))
        if not args.apply or not accepted:
            return
        with db.transaction():
            release = []
            for item in candidates:
                if item['barcode'] not in {x['barcode'] for x in accepted}:
                    continue
                product = db.execute('SELECT id FROM retail.products WHERE barcode=%s',
                                     (item['barcode'],)).fetchone()
                locked_product(db, product['id'])
                old, reason = assess(db, item)
                if reason:
                    raise RuntimeError(f"LIVE changed for {item['barcode']}: {reason}")
                version = old['current_version'] + 1
                body = Revision(**{key: old[key] for key in Revision.model_fields} | {
                    'reference_vnd': item['reference_vnd'],
                    'price_observed_on': datetime.fromisoformat(item['fetched_at']).date(),
                    'reference_url': item['url']})
                save_revision(db, old['id'], version, body, 'local-vn-price-collector')
                quality = dict(old['quality_evidence'] or {})
                quality['reference_price_evidence'] = {
                    'source': 'Genshai public product page', 'url': item['url'],
                    'fetched_at': item['fetched_at'], 'page_sha256': item['page_sha256'],
                    'retailer_title': item['title'], 'retailer_brand': item['brand'],
                    'package_in_title': item['package_in_title'],
                    'currency': 'VND', 'amount': item['reference_vnd'],
                    'method': 'Exact page handle and variant SKU; physical package and brand cross-check'}
                db.execute('''UPDATE retail.revisions SET quality_evidence=%s,
                    image_checked_at=%s,image_sha256=%s,image_width=%s,image_height=%s
                    WHERE product_id=%s AND version=%s''',
                    (Jsonb(quality), old['image_checked_at'], old['image_sha256'],
                     old['image_width'], old['image_height'], old['id'], version))
                db.execute('UPDATE retail.products SET current_version=%s WHERE id=%s',
                           (version, old['id']))
                record_audit(db, 'local-vn-price-collector', 'reference_collected',
                             old['id'], version, f"{item['url']};sha256={item['page_sha256']}")
                release.append({'id': old['id'], 'version': version})
            result = publish_release(Release(items=release,
                evidence=f"Verified VN public price references; sha256={stable_hash(data)}"),
                db, 'local-vn-price-collector')
            print(json.dumps({'published_reference_prices': result['published']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
