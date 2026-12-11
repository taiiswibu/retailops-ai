"""Review exact-GTIN Vietnamese retailer labels for missing LIVE metadata.

An explicit allowlist excludes multipacks and unclear variants. Dry run first;
--apply stages and publishes one digest-bound metadata review, no prices/stock.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from psycopg.rows import dict_row

from retailops.catalog.collect import stable_hash
from retailops.catalog.vn_retail import BASE, package_compatible, quantity
from retailops.load import connect
from retailops.store.catalog_quality import stage, approve, approved_price_binding


# Brand spellings appear in the exact barcode retailer title or vendor.
BRANDS = {
    '8934588870552': 'TEA+',
    '8934680025973': 'AFC',
    '8934822201210': 'Heineken',
    '8934841901863': 'Dutch Lady',
    '8935012413321': 'Bia Sài Gòn',
    '8935012413338': '333',
    '8935049500131': 'Nutriboost',
    '8935049501527': 'Coca Cola',
    '8935049501596': 'Schweppes',
    '8935049501718': 'Sprite',
    '8935049511021': 'Nutriboost',
    '8935118306312': 'Golden Farm',
    '8935217467242': 'TH True Milk',
}

SOURCE_NAMES = {
    '8934588870552', '8934680025973', '8934822201210',
    '8934841901863', '8935049500131', '8935049511021',
    '8935118306312',
}


def select(db, audit, source):
    by_code = {r['barcode']: r for r in audit['products']}
    evidence = {r['barcode']: r for r in source['products']}
    proposals = []
    for code, brand in BRANDS.items():
        fact, proof = evidence[code], by_code[code]
        current = db.execute('''SELECT p.id,p.sku,p.barcode,p.current_version,p.published_version,
            p.active,r.*,b.name AS brand,c.name AS category
            FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
            LEFT JOIN retail.brands b ON b.id=r.brand_id
            LEFT JOIN retail.categories c ON c.id=r.category_id WHERE p.barcode=%s''', (code,)).fetchone()
        if (not current or not current['active'] or current['current_version'] != current['published_version']
                or current['reference_vnd'] is not None or approved_price_binding(db,current['id'],current['current_version'])):
            raise RuntimeError(f'{code}: revision/price gate changed')
        if (fact['status'] != 'candidate' or fact['url'] != f'{BASE}/products/{code}'
                or brand.casefold() not in (fact['title'] + ' ' + fact['brand']).casefold()
                or not package_compatible(current['package'], fact['title'])):
            raise RuntimeError(f'{code}: retailer brand/package/identity gate failed')
        captured = datetime.fromisoformat(fact['fetched_at'])
        if captured.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-captured).total_seconds() <= 86400:
            raise RuntimeError(f'{code}: evidence stale')
        image = proof['image_check']
        if current['image_url'] and (not image or image['status'] != 'ok' or
                                     not image['matches_saved_sha'] or image['sha256'] != current['image_sha256']):
            raise RuntimeError(f'{code}: published image has changed')
        size, unit = quantity(fact['title'])
        package = current['package'] or f'{size:g} {unit}'
        name_vi = fact['title'] if code in SOURCE_NAMES or not current['name_vi'] else current['name_vi']
        origin = 'source' if name_vi == fact['title'] else current['name_vi_origin']
        detail = dict(current['quality_evidence'] or {})
        detail.update({'name_vi_origin': origin,
                       'reviewed_at': datetime.now(timezone.utc).isoformat(),
                       'source_item_url': current['source_item_url'],
                       'source_observed_at': str(current['observed_at']),
                       'image': {'url': current['image_url'], 'sha256': image['sha256'],
                                 'width': image['width'], 'height': image['height'],
                                 'checked_at': audit['audited_at']} if image else None,
                       'vn_retail_label': {'url': fact['url'], 'fetched_at': fact['fetched_at'],
                                           'page_sha256': fact['page_sha256'], 'barcode': code,
                                           'title': fact['title'], 'vendor': fact['brand'],
                                           'package': fact['package_in_title']},
                       'limitations': ['Retailer page is a public observation, not manufacturer certification.'],
                       'warnings': []})
        proposals.append({'id': str(current['id']), 'base_version': current['current_version'],
                          'changes': {'name_vi': name_vi, 'brand': brand,
                                      'category': current['category'], 'package': package,
                                      'image_url': current['image_url']},
                          'evidence': detail})
    return proposals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    audit = json.loads(Path('output/live-catalog-audit/per-sku.json').read_text(encoding='utf-8'))
    source = json.loads(Path('output/live-catalog-audit/genshai-evidence.json').read_text(encoding='utf-8'))
    with connect() as db:
        db.row_factory = dict_row
        if db.execute('SELECT current_database() AS name').fetchone()['name'] != 'retailops':
            raise RuntimeError('Expected LIVE retailops')
        proposals = select(db,audit,source)
        print(json.dumps({'selected': len(proposals), 'codes': list(BRANDS),
                          'digest': stable_hash(proposals)}, ensure_ascii=False))
        if args.apply:
            review = stage(db,proposals,'local-vn-metadata-review')
            print(json.dumps({'review': str(review['id']),
                              'result': approve(db,review['id'],review['digest'],'local-vn-metadata-review')},
                             default=str,ensure_ascii=False))


if __name__ == '__main__':
    main()
