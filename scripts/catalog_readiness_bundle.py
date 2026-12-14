"""Read-only LIVE SQL/API comparison, document checklist and Admin price drafts.

Run audit_live_catalog first. Outputs are local/ignored; no business writes.
"""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import httpx


def write_csv(path, rows, fields):
    # Prefix formula-leading values in human-facing CSV exports.
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "'"+value if isinstance(value, str) and value.startswith(('=', '+', '-', '@')) else value
                             for key, value in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit-dir', type=Path, default=Path('output/live-catalog-audit'))
    args = parser.parse_args()
    audit = json.loads((args.audit_dir / 'per-sku.json').read_text(encoding='utf-8'))
    products = audit['products']
    public = []
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=15, trust_env=False) as client:
        for offset in range(0, len(products)+1, 100):
            result = client.get('/api/v1/store/products', params={'limit':100,'offset':offset})
            result.raise_for_status()
            page = result.json()
            public.extend(page['items'])
            if not page['has_more']:
                break
    by_id = {p['id']:p for p in public}
    errors = []
    for row in products:
        api = by_id.get(row['id'])
        if api is None:
            errors.append({'sku':row['sku'], 'field':'missing_api_product'})
            continue
        for field in ('published_version','package','reference_vnd','sale_vnd','can_order','name_vi','brand','category','image_url'):
            if row[field] != api[field]:
                errors.append({'sku':row['sku'], 'field':field})
        if row['sellable'] != api['available']:
            errors.append({'sku':row['sku'], 'field':'sellable/available'})
    if len(by_id) != len(products):
        errors.append({'field':'cardinality'})
    check = {'environment':'LIVE','database':'retailops','audited_at':audit['audited_at'],
             'compared_at':datetime.now(timezone.utc).isoformat(), 'sql_products':len(products),
             'api_products':len(public),'matches':not errors,'errors':errors}
    (args.audit_dir / 'sql-api-comparison.json').write_text(json.dumps(check, indent=2),encoding='utf-8')
    fields = ['sku','barcode','published_version','stock_unit','package','supplier_code','supplier_evidence',
              'expiry_required_confirmed','purchase_document','purchase_code','receipt_document','supplier_lot',
              'received','accepted','rejected','unit_cost_vnd','manufactured_on','expires_on','owner']
    rows = [{key: (p.get(key) if key in p else 'Kho / Mua hàng' if key=='owner' else '') for key in fields}
            for p in products if p['sellable'] == 0]
    write_csv(args.audit_dir / 'receipt-documents-needed.csv', rows, fields)
    drafts = [{'product_id':p['id'],'sku':p['sku'],'barcode':p['barcode'],'version':p['published_version'],
               'package':p['package'],'stock_unit':p['stock_unit'],'reference_vnd':p['reference_vnd'],
               'reference_url':p['reference_url'],'price_observed_on':p['price_observed_on'],
               'draft_sale_vnd':None,'status':'needs_admin_decision'}
              for p in products if p['sale_vnd'] is None and p['reference_vnd'] is not None]
    payload = {'environment':'LIVE','status':'draft_only','items':drafts,'owner':'Admin giá',
               'limitations':'Giá tham chiếu là căn cứ; Admin phải nhập giá, bằng chứng và lý do rồi xác nhận preview.'}
    (args.audit_dir / 'admin-price-drafts.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    proposals_file = Path('output/live-catalog-audit/priced-package-review-proposals.json')
    proposals = json.loads(proposals_file.read_text(encoding='utf-8')) if proposals_file.exists() else []
    pending = {'environment':'LIVE target; TEST validated only','status':'prepared_only',
        'items': [{'barcode':p['evidence']['standardization']['gtin'],'base_version':p['base_version'],
                   'package':p['changes']['package'],'approved_price_binding':p['evidence']['standardization']['price_binding'],
                   'source':p['evidence']['vn_retail_label']} for p in proposals],
        'owner':'Admin catalog / Admin giá',
        'guardrail':'Không tự chuyển phê duyệt giá sang revision metadata mới. Chưa stage/publish LIVE.'}
    (args.audit_dir / 'admin-metadata-price-review.json').write_text(json.dumps(pending,ensure_ascii=False,indent=2),encoding='utf-8')
    hashes = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in args.audit_dir.iterdir()
              if p.is_file() and p.name != 'manifest.json'}
    (args.audit_dir / 'manifest.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    print(json.dumps({**check, 'receipt_checklist':len(rows),'price_drafts':len(drafts),'metadata_price_review_drafts':len(proposals)}))
    if errors:
        raise SystemExit('SQL/API mismatch; inspect local comparison')


if __name__ == '__main__':
    main()
