"""Write one actionable row per LIVE product; no source records enter Git."""

import csv
import json
from pathlib import Path


ROOT = Path('output/live-catalog-audit')
EXACT_PRICE_BLOCKERS = {
    '8934680025980': 'Catalog ghi lốc 2 × 200 g + 64 g; trang retailer ghi gói 200 g, không dùng giá cho đơn vị khác',
    '8935217400058': 'Catalog ghi lốc 4 × 180 ml; trang retailer ghi hộp 180 ml, không dùng giá cho đơn vị khác',
    '8935217413409': 'Nhãn LIVE ghi sữa chua không đường, retailer ghi vị tự nhiên; cần đối chiếu nhãn và barcode',
}
OTHER_RETAIL_CANDIDATES = {
    '0070074127309': (
        'https://www.lottemart.vn/vi-nsg/product/ensure-237ml-0070074127309-p83375',
        'Lotte Mart có mã và quy cách 237 ml. Chưa xác nhận quyền sử dụng dữ liệu nguồn.'),
    '8934563122201': (
        'https://www.lottemart.vn/en-vtu/product/hao-hao-big-hot-sour-shrimp-flavor-instant-noodle-100g-8934563122201-p91130',
        'Lotte Mart ghi Hảo Hảo Big 100 g. Cần ảnh nhãn xác nhận quy cách và kiểm quyền sử dụng.'),
    '8934673500944': (
        'https://moonmilk.vn/products/dy-blueberry-collagen-less-sugar-yogurt-vinamilk-100g',
        'Moonmilk hiển thị hết hàng và tên có (12). Chưa xác minh được đơn vị tính giá và quyền sử dụng.'),
}


def main():
    audit = json.loads((ROOT / 'per-sku.json').read_text(encoding='utf-8'))
    retailer = json.loads((ROOT / 'genshai-evidence.json').read_text(encoding='utf-8'))
    found = {p['barcode']: p for p in retailer['products']}
    rows = []
    for item in audit['products']:
        reasons = [reason.replace('nguồn mở đã thu', 'Open Prices staging')
                   for reason in item['blockers']]
        source = found.get(item['barcode'])
        other_url, other_reason = OTHER_RETAIL_CANDIDATES.get(item['barcode'], ('', ''))
        if item['reference_vnd'] is None:
            if item['barcode'] == '6940188813181':
                reasons.append('Loại nguồn Trung Quốc theo yêu cầu')
            elif not source:
                reasons.append('Chưa có quan sát giá từ Genshai')
            elif source['status'] == 'candidate':
                reasons.append(EXACT_PRICE_BLOCKERS.get(item['barcode'],
                    'Ứng viên Genshai cần đối chiếu thương hiệu/phiên bản trước khi công bố'))
            elif source['status'] == 'not_found':
                reasons.append('Genshai không có trang cho barcode này')
            elif source['status'] == 'identity_mismatch':
                reasons.append('Trang Genshai trả sản phẩm/variant khác barcode')
            elif source['status'] == 'review_package':
                reasons.append('Quy cách Genshai thiếu hoặc lệch catalog')
            else:
                reasons.append(f"Genshai: {source['status']}")
            if other_reason:
                reasons.append(other_reason)
        rows.append({'barcode': item['barcode'], 'sku': item['sku'],
                     'name': item['name_vi'] or item['name'],
                     'missing': ', '.join(item['missing']),
                     'blockers': '; '.join(dict.fromkeys(reasons)),
                     'source_url': (source or {}).get('url') or item['candidate_url'] or '',
                     'source_title': (source or {}).get('title') or '',
                     'additional_candidate_url': other_url,
                     'image_url': item['image_url'] or '',
                     'package': item['package'] or '',
                     'reference_vnd': item['reference_vnd'] or ''})
    path = ROOT / 'blockers-by-sku.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'products': len(rows), 'missing_price': sum('reference_vnd' in p['missing'] for p in audit['products']),
                      'missing_image': sum('image_url' in p['missing'] for p in audit['products']),
                      'missing_package': sum('package' in p['missing'] for p in audit['products']),
                      'file': str(path)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
