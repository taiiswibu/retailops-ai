"""Read-only, per-barcode LIVE catalog audit. Evidence stays in ignored output/.

Run from the repository root: .venv/Scripts/python.exe -m scripts.audit_live_catalog
Add --verify-images to fetch and decode every published image with the existing policy.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import httpx

from retailops.store.images import check_image, ImageCheckError


SQL = """
SELECT row_to_json(x) FROM (
 SELECT p.sku,p.barcode,p.id,p.published_version,p.current_version,p.stock_unit,
        p.expiry_required,p.expiry_policy_confirmed,r.name,r.name_vi,r.package,
        sale.amount_vnd AS sale_vnd,coalesce(inv.on_hand,0) AS on_hand,
        coalesce(inv.reserved,0) AS reserved,coalesce(inv.sellable,0) AS sellable,
        (sale.amount_vnd IS NOT NULL AND coalesce(inv.sellable,0)>0) AS can_order,
        (SELECT count(*) FROM retail.supplier_products sp WHERE sp.product_id=p.id) AS suppliers,
        b.name AS brand,c.name AS category,r.image_url,r.image_sha256,
        r.image_checked_at,r.reference_vnd,r.price_observed_on,r.reference_url,
        r.source_item_url,r.observed_at,
        s.name AS source_name,s.license AS source_license,
        candidate.name_vi AS candidate_name_vi,candidate.brand AS candidate_brand,
        candidate.category AS candidate_category,candidate.package AS candidate_package,
        candidate.image_url AS candidate_image_url,
        candidate.source_url AS candidate_url,candidate.collected_at AS candidate_collected_at,
        candidate.content_hash AS candidate_hash,
        price.amount AS candidate_reference_vnd,price.observed_on AS candidate_price_on,
        price.source_url AS candidate_price_url
 FROM retail.products p
 JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
 LEFT JOIN retail.brands b ON b.id=r.brand_id
 LEFT JOIN retail.categories c ON c.id=r.category_id
 LEFT JOIN retail.sources s ON s.id=r.source_id
 LEFT JOIN retail.inventory_balances inv ON inv.product_id=p.id
 LEFT JOIN LATERAL (
   SELECT amount_vnd FROM retail.sale_prices WHERE product_id=p.id AND version=p.published_version
   ORDER BY approved_at DESC,id DESC LIMIT 1
 ) sale ON true
 LEFT JOIN LATERAL (
   SELECT ps.* FROM open_catalog.product_sources ps
   WHERE ps.barcode=p.barcode ORDER BY ps.collected_at DESC LIMIT 1
 ) candidate ON true
 LEFT JOIN LATERAL (
   SELECT po.* FROM open_catalog.price_observations po
   WHERE po.barcode=p.barcode AND po.currency='VND' AND po.market='VN'
   ORDER BY po.observed_on DESC,po.source_price_id DESC LIMIT 1
 ) price ON true
 WHERE p.active ORDER BY p.barcode
) x
"""


def query_live():
    command = ['docker', 'compose', 'exec', '-T', 'db', 'psql', '-X', '-q', '-A', '-t',
               '-v', 'ON_ERROR_STOP=1', '-U', 'retailops', '-d', 'retailops', '-c']
    name = subprocess.run(command + ['SELECT current_database()'], check=True,
                          capture_output=True, text=True).stdout.strip()
    if name != 'retailops':
        raise RuntimeError('Audit requires retailops LIVE')
    result = subprocess.run(command + [SQL], check=True, capture_output=True,
                            text=True, encoding='utf-8')
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def verify_image(row):
    try:
        proof = check_image(row['image_url'])
        return {'status': 'ok', 'sha256': proof['sha256'],
                'matches_saved_sha': proof['sha256'] == row['image_sha256'],
                'width': proof['width'], 'height': proof['height']}
    except (ImageCheckError, OSError, httpx.TransportError) as error:
        return {'status': 'failed', 'reason': str(error)[:180]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-images', action='store_true')
    parser.add_argument('--out', type=Path, default=Path('output/live-catalog-audit'))
    args = parser.parse_args()
    rows = query_live()
    if not rows or len({row['sku'] for row in rows}) != len(rows):
        raise RuntimeError('LIVE is empty or has duplicate SKU: inspect before reporting')
    checks = {}
    if args.verify_images:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(verify_image, row): row['barcode']
                       for row in rows if row['image_url']}
            for future in as_completed(futures):
                checks[futures[future]] = future.result()
    for row in rows:
        missing = [field for field in ('reference_vnd', 'image_url', 'package',
                   'name_vi', 'brand', 'category') if row[field] is None]
        row['missing'] = missing
        row['image_check'] = checks.get(row['barcode'])
        row['blockers'] = []
        if 'reference_vnd' in missing and row['candidate_reference_vnd'] is None:
            row['blockers'].append('Chưa có giá VND/VN cùng barcode trong nguồn mở đã thu')
        if 'image_url' in missing and row['candidate_image_url'] is None:
            row['blockers'].append('Chưa có URL ảnh cùng barcode trong staging')
        if 'package' in missing and row['candidate_package'] is None:
            row['blockers'].append('Chưa có quy cách có đơn vị trong staging')
        if 'package' in missing and row['candidate_package'] is not None:
            row['blockers'].append('Quy cách staging chỉ có số hoặc chưa đối chiếu nhãn/đơn vị')
        for field, candidate in (('name_vi', 'candidate_name_vi'), ('brand', 'candidate_brand'),
                                 ('category', 'candidate_category')):
            if field in missing and not row[candidate]:
                row['blockers'].append(f'Thiếu {field} có nguồn trong staging')
        if row['barcode'] == '4901313216347' and 'image_url' in missing and row['candidate_image_url']:
            row['blockers'].append('Ảnh staging là mặt sau; chưa đủ làm ảnh đại diện')
        if row['image_check'] and row['image_check']['status'] == 'failed':
            row['blockers'].append('Ảnh hiện hành không tải/giải mã được')
        if row['candidate_reference_vnd'] is not None and 'reference_vnd' in missing:
            row['blockers'].append('Có giá cùng barcode trong staging, cần duyệt và công bố')
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / 'per-sku.json'
    path.write_text(json.dumps({'audited_at': datetime.now(timezone.utc).isoformat(),
                                'database': 'retailops', 'products': rows},
                               ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {'total': len(rows),
               'database': 'retailops', 'environment': 'LIVE',
               'sale_prices': sum(r['sale_vnd'] is not None for r in rows),
               'sellable_skus': sum(r['sellable'] > 0 for r in rows),
               'can_order': sum(r['can_order'] for r in rows),
               'with_name_vi': sum(bool(r['name_vi']) for r in rows),
               'with_brand': sum(bool(r['brand']) for r in rows),
               'with_category': sum(bool(r['category']) for r in rows),
               'missing_evidence_skus': sum(bool(r['missing']) for r in rows),
               'pending_admin_price': sum(r['reference_vnd'] is not None and r['sale_vnd'] is None for r in rows),
               'pending_receipt_documents': sum(r['sellable'] == 0 for r in rows),
               'reference_prices': sum(r['reference_vnd'] is not None for r in rows),
               'with_images': sum(r['image_url'] is not None for r in rows),
               'with_package': sum(r['package'] is not None for r in rows),
               'staging_price_candidates': sum(r['candidate_reference_vnd'] is not None for r in rows),
               'staging_image_candidates_for_missing': sum(not r['image_url'] and bool(r['candidate_image_url']) for r in rows),
               'staging_package_candidates_for_missing': sum(not r['package'] and bool(r['candidate_package']) for r in rows),
               'images_checked': len(checks),
               'images_ok': sum(v['status'] == 'ok' for v in checks.values()),
               'images_failed': sum(v['status'] == 'failed' for v in checks.values())}
    (args.out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))
    print(path)


if __name__ == '__main__':
    main()
