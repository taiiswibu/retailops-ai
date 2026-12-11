"""Bounded, read-only Vietnamese retailer price evidence by exact barcode.

This collects public Genshai product pages permitted by robots.txt. It never
copies retailer images or publishes prices. Results require identity review.
"""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

import httpx
from retailops.catalog import vn_retail

BASE, UA, quantity = vn_retail.BASE, vn_retail.UA, vn_retail.quantity


def collect(row, client, policy):
    item = vn_retail.product(client, row['barcode'], policy)
    if item['status'] != 'candidate':
        return item
    catalog_package = quantity(row['package'])
    source_package = item['package_in_title']
    item['catalog_package'] = catalog_package
    item['status'] = 'candidate' if source_package and (catalog_package is None or source_package == catalog_package) else 'review_package'
    item['currency'] = 'VND'
    item['price_type'] = 'retailer public reference; not cost or approved sale price'
    return item


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=118)
    parser.add_argument('--out', type=Path, default=Path('output/live-catalog-audit/genshai-evidence.json'))
    args = parser.parse_args()
    audit = json.loads(Path('output/live-catalog-audit/per-sku.json').read_text(encoding='utf-8'))
    rows = [r for r in audit['products'] if r['reference_vnd'] is None and
            r['barcode'] != '6940188813181'][:args.limit]
    with httpx.Client(timeout=12, follow_redirects=False, trust_env=False,
                      headers={'User-Agent': UA}) as client:
        policy, robots_hash = vn_retail.robots(client)
        evidence = []
        for row in rows:
            url = f"{BASE}/products/{row['barcode']}"
            if not policy.can_fetch(UA, url):
                raise RuntimeError(f'robots.txt disallows {url}')
            try:
                item = collect(row, client, policy)
            except httpx.HTTPError as error:
                item = {'barcode': row['barcode'], 'status': 'http_error',
                        'reason': str(error)[:150], 'url': url}
            evidence.append(item)
            time.sleep(0.6)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({'collected_at': datetime.now(timezone.utc).isoformat(),
                                    'source': BASE, 'robots_sha256': robots_hash,
                                    'products': evidence}, ensure_ascii=False, indent=2), encoding='utf-8')
    counts = {status: sum(x['status'] == status for x in evidence)
              for status in sorted({x['status'] for x in evidence})}
    print(json.dumps({'checked': len(evidence), 'status': counts, 'file': str(args.out)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
