"""Conservative, source-bound plans for the existing quality review workflow.

No network, price calculation, publication or stock conversion happens here.
Raw captures and operator label annotations remain outside source control.
"""
from decimal import Decimal, InvalidOperation
from collections import Counter
import os
import re
from urllib.parse import urlsplit

from retailops.catalog.collect import barcode, stable_hash, normalize
from retailops.store.catalog_normalize import clean
from retailops.store.images import cached_image_proof

TRANSFORM_VERSION = 'catalog-standardization-1'
FIELDS = {'name_vi', 'brand', 'category', 'package', 'image_url'}
FACTORS = {'ml': ('ml', Decimal(1)), 'cl': ('ml', Decimal(10)), 'l': ('ml', Decimal(1000)),
           'g': ('g', Decimal(1)), 'kg': ('g', Decimal(1000))}


def review_database(db):
    name = db.info.dbname
    return ((os.getenv('RETAILOPS_DEMO') == '1' and name == 'retailops_demo')
            or (os.getenv('RETAILOPS_TEST_POSTGRES') == '1' and name.startswith('retailops_test_')))


def profile_products(products):
    """One product/GTIN, published API snapshot; completeness is not accuracy."""
    fields = ['name_vi', 'brand', 'package', 'category', 'image_url', 'barcode']
    counts = Counter(row.get('barcode') for row in products)
    def segment(rows):
        return {'count': len(rows), 'missing': {field: sum(not row.get(field) for row in rows) for field in fields},
                'with_explicit_physical_unit': sum(bool(re.search(r'\b(?:ml|cl|l|kg|g)\b', row.get('package') or '', re.I)) for row in rows)}
    return {'all': segment(products), 'buyable': segment([row for row in products if row.get('can_order')]),
            'invalid_gtin': sum(barcode(row.get('barcode')) is None for row in products),
            'duplicate_gtin': {key: value for key, value in counts.items() if value > 1}}


def canonical_package(value, source_unit=None):
    """Convert only an explicitly supplied physical unit; never guess pack size."""
    value = clean(value)
    if not value:
        return None
    if re.fullmatch(r'\d+(?:[.,]\d+)?', value):
        if source_unit not in FACTORS:
            return None
        value += ' ' + source_unit
    match = re.fullmatch(r'(?:(\d+)\s*[xX×]\s*)?(\d+(?:[.,]\d+)?)\s*(ml|cl|l|kg|g|gr|grams?)', value, re.I)
    if not match:
        return value  # Preserve a real, nonnumeric source specification for review.
    count, number, unit = match.groups()
    unit = 'g' if unit.lower() in {'gr', 'gram', 'grams'} else unit.lower()
    canonical, factor = FACTORS[unit]
    try:
        amount = Decimal(number.replace(',', '.')) * factor
    except InvalidOperation:
        raise ValueError('Invalid source quantity') from None
    if amount <= 0 or (count and int(count) <= 0):
        raise ValueError('Source quantity must be positive')
    amount = format(amount, 'f').rstrip('0').rstrip('.') if '.' in format(amount, 'f') else format(amount, 'f')
    return (str(int(count)) + ' × ' if count else '') + amount + ' ' + canonical


def image_identity(url, code):
    if not url:
        return True
    parsed = urlsplit(url)
    return (parsed.scheme == 'https' and parsed.hostname == 'images.openfoodfacts.org'
            and not parsed.username and not parsed.password and parsed.port in (None, 443)
            and not parsed.query and not parsed.fragment
            and re.fullmatch(r'/images/products/[0-9/]+/(?:front(?:_[a-z-]+)?\.[0-9]+\.(?:[0-9]+|full)|[0-9]+\.[0-9]+)\.jpg', parsed.path) is not None
            and ''.join(parsed.path.split('/')[3:-1]).zfill(14) == code.zfill(14))


def build_plan(rows, captures, annotations):
    """rows are current revisions; captures are exact-GTIN licensed API snapshots."""
    if len({row['barcode'] for row in rows}) != len(rows):
        raise ValueError('Duplicate catalog GTIN')
    unknown = set(annotations) - {row['barcode'] for row in rows}
    if unknown:
        raise ValueError('Annotation does not belong to the catalog')
    proposals, coverage = [], []
    for row in rows:
        code = row['barcode']
        if barcode(code) != code:
            raise ValueError('Invalid catalog GTIN')
        capture = captures.get(code)
        if not capture or capture['product'].get('code') != code:
            coverage.append({'barcode': code, 'status': 'missing_exact_source'})
            continue
        source = capture['product']
        if capture['url'] != f'https://world.openfoodfacts.org/product/{code}':
            raise ValueError('Unapproved catalog source')
        normalized = normalize(source)
        if normalized is None or (normalized['name'].isdigit() and normalized['name'].zfill(14) == code.zfill(14)):
            coverage.append({'barcode': code, 'status': 'source_identity_incomplete'})
            continue
        changes = {key: clean(row.get(key)) for key in FIELDS}
        changes['package'] = canonical_package(row.get('package') or source.get('quantity'),
                                               source.get('product_quantity_unit'))
        if not changes['category']:
            changes['category'] = 'Thực phẩm ăn liền' if 'vi:Mì ly' in (source.get('categories_tags') or []) else normalized['category']
        annotation = annotations.get(code, {})
        supplied = annotation.get('changes', {})
        if set(supplied) - FIELDS:
            raise ValueError('Annotation cannot change identity, source, price or stock')
        if supplied and (not annotation.get('basis') or not re.fullmatch(r'[a-f0-9]{64}', annotation.get('image_sha256') or '')):
            raise ValueError('Label correction requires inspectable evidence')
        changes.update({key: clean(value) for key, value in supplied.items()})
        changes['package'] = canonical_package(changes['package'])
        if not image_identity(changes['image_url'], code):
            raise ValueError('Image belongs to another GTIN or an unapproved host')
        proof = annotation.get('image_proof') or cached_image_proof(row, changes['image_url'])
        if proof and proof['url'] != changes['image_url']:
            raise ValueError('Image proof belongs to another URL')
        if changes['image_url'] and not proof:
            raise ValueError('Image needs a byte proof before staging')
        delta = {key: {'before': row.get(key), 'after': value} for key, value in changes.items() if row.get(key) != value}
        coverage.append({'barcode': code, 'status': 'label_corroborated' if annotation.get('label_reviewed') else 'source_matched',
                         'changed_fields': sorted(delta), 'missing': sorted(key for key in FIELDS if not changes[key]),
                         'source_sha256': stable_hash(source)})
        if not delta:
            continue
        origin = 'editorial_translation' if 'name_vi' in supplied else row.get('name_vi_origin')
        evidence = {'name_vi_origin': origin, 'image': proof,
                    'source_item_url': row['source_item_url'], 'source_observed_at': str(row.get('observed_at')),
                    'source_license': row['source_license'],
                    'standardization': {'transform_version': TRANSFORM_VERSION, 'gtin': code,
                        'source_url': capture['url'], 'source_sha256': stable_hash(source),
                        'captured_at': capture['captured_at'], 'delta': delta,
                        'basis': annotation.get('basis', ['Whitespace/physical-unit normalization; existing reviewed catalog']),
                        'label_image_sha256': annotation.get('image_sha256'),
                        'source_fields': {'quantity': source.get('quantity'), 'quantity_unit': source.get('product_quantity_unit'),
                                          'categories_tags': source.get('categories_tags')},
                        'stock_unit_policy': 'Unchanged. Physical ml/g are not stock units; DEMO stock/prices remain simulated.'},
                    'warnings': ['Community data is not manufacturer certification; missing fields remain unknown.']}
        proposals.append({'id': str(row['id']), 'base_version': row['version'], 'changes': changes, 'evidence': evidence})
    return {'transform_version': TRANSFORM_VERSION, 'proposals': proposals, 'coverage': coverage,
            'digest': stable_hash(proposals)}


def main():
    import argparse
    import json
    from pathlib import Path
    from uuid import UUID
    import httpx
    from psycopg.rows import dict_row
    from retailops.load import connect
    from retailops.store.catalog_quality import current_rows, approved_price_binding

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['profile', 'plan'])
    parser.add_argument('--run', type=UUID, action='append', default=[])
    parser.add_argument('--annotations', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'profile':
        with httpx.Client(base_url='http://127.0.0.1:4180', timeout=10, trust_env=False) as client:
            status = client.get('/api/v1/store/status'); status.raise_for_status()
            if status.json().get('environment') != 'DEMO' or status.json().get('database') != 'retailops_demo':
                raise ValueError('Refusing profile against another runtime')
            products = []
            for offset in range(0, 1000, 100):
                response = client.get('/api/v1/store/products', params={'limit':100, 'offset':offset}); response.raise_for_status()
                batch = response.json(); products.extend(batch['items'])
                if not batch['has_more']:
                    break
            result = profile_products(products)
            result['runtime_revision'] = status.json()['revision']
    else:
        if not args.run or not args.annotations:
            parser.error('plan requires --run and --annotations')
        annotations = json.loads(args.annotations.read_text(encoding='utf-8'))
        with connect() as db:
            db.row_factory = dict_row
            if not review_database(db):
                raise ValueError('Planning is limited to explicit DEMO/TEST')
            captures = {}
            batches = db.execute("""SELECT p.payload,p.fetched_at FROM open_catalog.raw_pages p
                JOIN open_catalog.crawl_runs r ON r.id=p.run_id
                WHERE p.run_id=ANY(%s) AND p.source='off' AND p.page LIKE 'gtins:%%'
                    AND r.state IN ('ready','published') ORDER BY p.fetched_at""", (args.run,)).fetchall()
            for batch in batches:
                for product in batch['payload']:
                    code = product['code']
                    captures[code] = {'product':product, 'captured_at':str(batch['fetched_at']),
                                      'url':f'https://world.openfoodfacts.org/product/{code}'}
            rows = current_rows(db)
            result = build_plan(rows, captures, annotations)
            for proposal in result['proposals']:
                price = approved_price_binding(db, UUID(proposal['id']), proposal['base_version'])
                if price:
                    proposal['evidence']['standardization']['price_binding'] = price
            result['digest'] = stable_hash(result['proposals'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, default=str, indent=2), encoding='utf-8')
    print(json.dumps({'action':args.action, 'digest':result.get('digest'), 'proposals':len(result.get('proposals', []))}))


if __name__ == '__main__':
    main()
