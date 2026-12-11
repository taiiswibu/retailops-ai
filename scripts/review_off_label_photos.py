"""Publish reviewed missing fields from exact product label photos in Open Food Facts."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from psycopg.rows import dict_row
from retailops.load import connect
from retailops.store.catalog_quality import stage, approve
from retailops.store.images import decode_image

# Front and label photos linked under the identical GTIN in OFF.
OFF_IMAGES = 'https://images.openfoodfacts.org/images/products'
REVIEWS = {
    '4897036695289': (
        {'image_url': f'{OFF_IMAGES}/489/703/669/5289/2.400.jpg',
         'name_vi': 'Nước tăng lực Monster Pipeline Punch', 'category': 'Đồ uống'},
        [f'{OFF_IMAGES}/489/703/669/5289/1.400.jpg']),
    '4901313216347': (
        {'image_url': f'{OFF_IMAGES}/490/131/321/6347/1.400.jpg',
         'name_vi': 'Bánh gạo rau củ Haihain 40 g', 'brand': 'Kameda Seika', 'package': '40 g'},
        [f'{OFF_IMAGES}/490/131/321/6347/{n}.400.jpg' for n in (2, 4)]),
    '8801043005814': (
        {'package': '60 g'}, [f'{OFF_IMAGES}/880/104/300/5814/2.400.jpg']),
    '8934673500944': (
        {'package': '100 g'}, [f'{OFF_IMAGES}/893/467/350/0944/1.400.jpg']),
    '8934673736916': ({'category': 'Sữa và sản phẩm từ sữa'}, []),
    '8934760122226': ({'category': 'Bánh kẹo và đồ ăn nhẹ'}, []),
    '8934760219278': ({'category': 'Bánh kẹo và đồ ăn nhẹ', 'brand': 'Tipo', 'package': '39 g'}, []),
    '8934822201210': ({'category': 'Đồ uống'}, []),
    '8935049500131': ({'category': 'Đồ uống'}, []),
    '8935049511021': ({'category': 'Đồ uống'}, []),
    '8936017368111': ({'category': 'Thực phẩm ăn liền', 'brand': 'Omachi'}, []),
    '8936035100403': ({'category': 'Thực phẩm chế biến'}, []),
    '8936193070075': ({'category': 'Đồ uống', 'brand': 'Number 1'}, []),
    '8936214081325': ({'category': 'Thực phẩm ăn liền', 'brand': 'Hảo Hảo'}, []),
    '8936221043071': ({'category': 'Thực phẩm ăn liền'}, []),
}
PHOTO_HASHES = {
    '4897036695289-1.jpg': 'e6eeae74a80a200292f4084bd5e7badb2e93fd87d34d4dd61c5c3778184e4368',
    '4897036695289-2.jpg': '383934a7c197acf896a34c0cb1336694cc1d41915e60a9f3148d72a477e478cb',
    '4901313216347-1.jpg': '9e7389bde6fdc7475c80b59d08ddfe94ee89e84bd3f1c2180f3dc68ac93fd1d0',
    '4901313216347-2.jpg': 'a63789517341318676f8c4bf6d5b3fa668ed02f601db29bc090a974a37cf2fa1',
    '4901313216347-4.jpg': '2a1e1b9849730138224ff75b7b31d1abc4725ec1f5af617328a6477725646ccf',
    '8801043005814-2.jpg': 'dc78ea5057b1364b40edc9a5691ffee0a967806669fff7857d934d0f7f2b0a61',
    '8934673500944-1.jpg': 'f2ba266c338b65904d437c445e9c77fc81fcf39eba3d4ed0fcd730c67afedc79',
}


def photo_proof(folder, barcode, url):
    photo_id = url.rsplit('/', 1)[1].split('.', 1)[0]
    name = f'{barcode}-{photo_id}.jpg'
    path = folder / name
    proof = decode_image(path.read_bytes(), 'image/jpeg')
    if proof['sha256'] != PHOTO_HASHES[name]:
        raise RuntimeError(f'{name}: reviewed photo checksum changed')
    return proof | {'url': url, 'checked_at': datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--photos', type=Path, default=Path('output/live-catalog-audit'))
    args = parser.parse_args()
    actor = 'local-off-label-review'
    with connect() as db:
        db.row_factory = dict_row
        if db.execute('SELECT current_database() AS name').fetchone()['name'] != 'retailops':
            raise RuntimeError('Expected LIVE retailops')
        proposals = []
        for barcode, (additions, labels) in REVIEWS.items():
            row = db.execute("""SELECT p.id,p.current_version,p.published_version,r.*,b.name AS brand,c.name AS category
                FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
                LEFT JOIN retail.brands b ON b.id=r.brand_id LEFT JOIN retail.categories c ON c.id=r.category_id
                WHERE p.active AND p.barcode=%s""", (barcode,)).fetchone()
            if not row or row['current_version'] != row['published_version']:
                raise RuntimeError(f'{barcode}: missing or unpublished revision')
            changes = {field: row[field] for field in ('name_vi','brand','category','package','image_url')}
            additions = {field: value for field, value in additions.items() if changes[field] is None}
            if not additions:
                continue
            changes.update(additions)
            now = datetime.now(timezone.utc).isoformat()
            proof = photo_proof(args.photos, barcode, additions['image_url']) if 'image_url' in additions else None
            if changes['image_url'] and not proof:
                path = args.photos / f'{barcode}-catalog.jpg'
                proof = decode_image(path.read_bytes(), 'image/jpeg')
                if proof['sha256'] != row['image_sha256']:
                    raise RuntimeError(f'{barcode}: existing image changed since review')
                proof.update(url=changes['image_url'],
                             checked_at=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat())
            evidence = dict(row['quality_evidence'] or {})
            evidence.update({
                'reviewed_at': now, 'name_vi_origin': 'editorial_translation' if 'name_vi' in additions else row['name_vi_origin'],
                'source_item_url': f'https://world.openfoodfacts.org/product/{barcode}',
                'image': proof, 'image_license': 'CC-BY-SA-3.0' if proof else None,
                'off_label_evidence': {'barcode': barcode, 'observed_at': now,
                                       'label_photos': [photo_proof(args.photos, barcode, url) for url in labels],
                                       'fields': additions},
            })
            proposals.append({'id': str(row['id']), 'base_version': row['current_version'],
                              'changes': changes, 'evidence': evidence})
        print(json.dumps({'eligible': len(proposals)}, ensure_ascii=False))
        if args.apply and proposals:
            review = stage(db, proposals, actor)
            print(json.dumps({'review': str(review['id'])} | approve(db, review['id'], review['digest'], actor)))

if __name__ == '__main__':
    main()
