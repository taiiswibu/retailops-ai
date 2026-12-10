"""Local operator review: prepare evidence, stage revisions, approve an exact digest.

Uses workstation DB privileges, never creates a browser session or impersonates staff.
Payloads and downloaded images stay outside Git. No stock or sale-price writes.
"""
import argparse
from datetime import datetime, timezone
import json
import httpx
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from retailops.catalog.collect import stable_hash, normalize
from retailops.load import connect
from retailops.store.catalog import (Revision, Release, locked_product, catalog_term, save_revision,
                                     publish_release, record_audit, approve_price, SalePrice)
from retailops.store.catalog_normalize import editorial
from retailops.store.images import check_image, ImageCheckError


def current_rows(db):
    return db.execute("""SELECT p.id,p.sku,p.barcode,p.current_version,p.published_version,r.*,
        b.name AS brand,c.name AS category,s.license AS source_license
        FROM retail.products p JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
        LEFT JOIN retail.brands b ON b.id=r.brand_id LEFT JOIN retail.categories c ON c.id=r.category_id
        JOIN retail.sources s ON s.id=r.source_id WHERE p.active ORDER BY p.id""").fetchall()


def prepare(db, fresh):
    with httpx.Client(timeout=10,follow_redirects=False,trust_env=False,
                      headers={'User-Agent':'RetailOpsAI-Portfolio/0.5 image-quality'}) as client:
        return prepare_rows(current_rows(db),fresh,client)


def prepare_rows(rows, fresh, client):
    proposals = []
    for row in rows:
        changes, origin = editorial(row)
        candidate = fresh.get(row['barcode'])
        image_url = row['image_url']
        if candidate and candidate.get('code') == row['barcode']:
            normalized = normalize(candidate)
            if normalized and not image_url:
                image_url = normalized['image_url']
        proof, problem = None, None
        if image_url:
            try:
                proof = check_image(image_url,client=client)
            except ImageCheckError as error:
                if error.status in (403,429):
                    raise  # Respect access/rate controls; never switch hosts to evade them.
                problem = str(error)
        evidence = {
            'reviewed_at': datetime.now(timezone.utc).isoformat(),
            'original_name': row['name'], 'original_brand': row['brand'], 'original_package': row['package'],
            'original_image_url': row['image_url'],
            'source_item_url': row['source_item_url'], 'source_observed_at': str(row['observed_at']),
            'source_license': row['source_license'], 'image_license': 'CC-BY-SA-3.0' if image_url and
                image_url.startswith('https://images.openfoodfacts.org/') else None,
            'name_vi_origin': origin, 'image': proof, 'image_problem': problem,
            'limitations': ['Editorial labels are not manufacturer validation; missing identity/units stay unknown.'],
            'warnings': [],
        }
        if row['name'].isdigit():
            evidence['warnings'].append('Tên nguồn chỉ có mã vạch; cần đối chiếu nhãn để nhận diện sản phẩm.')
        if row['package'] and changes['package'] is None:
            evidence['warnings'].append('Quy cách nguồn thiếu đơn vị; chưa suy đoán khối lượng hoặc thể tích.')
        if candidate:
            evidence['fresh_source_sha256'] = stable_hash(candidate)
        proposals.append({'id': str(row['id']), 'base_version': row['version'],
                          'changes': changes | {'image_url': image_url}, 'evidence': evidence})
    return proposals


def revision_digest(db, product_id, version):
    row = db.execute('SELECT to_jsonb(r) AS payload FROM retail.revisions r WHERE product_id=%s AND version=%s',
                     (product_id, version)).fetchone()
    return stable_hash(row['payload'])


def approved_price_binding(db, product_id, version):
    row = db.execute('''SELECT id,amount_vnd FROM retail.sale_prices
        WHERE product_id=%s AND version=%s ORDER BY approved_at DESC,id DESC LIMIT 1''', (product_id, version)).fetchone()
    return {'id': str(row['id']), 'amount_vnd': str(row['amount_vnd']), 'version': version} if row else None


def price_history_digest(db, product_id, version):
    rows = db.execute('''SELECT to_jsonb(p) AS payload FROM retail.sale_prices p
        WHERE product_id=%s AND version=%s ORDER BY id''', (product_id, version)).fetchall()
    return stable_hash([row['payload'] for row in rows])


def stage(db, proposals, actor, *, include_priced_demo=False):
    from retailops.store.catalog_standardization import review_database
    if include_priced_demo and not review_database(db):
        raise HTTPException(409, 'Duyệt metadata có giá chỉ được chuẩn bị trên DEMO/TEST riêng')
    if not 1 <= len(proposals) <= 500 or len({p['id'] for p in proposals}) != len(proposals):
        raise ValueError('A review needs 1–500 unique existing products')
    digest = stable_hash(proposals)
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(714)')
        prior = db.execute('SELECT id,digest,state FROM retail.quality_reviews WHERE digest=%s', (digest,)).fetchone()
        if prior:
            return prior
        manifest = []
        for proposal in sorted(proposals, key=lambda p:p['id']):
            product_id = UUID(proposal['id'])
            product = locked_product(db, product_id)
            if (not product['active'] or product['current_version'] != proposal['base_version']
                    or product['published_version'] != product['current_version']):
                raise HTTPException(409, 'Đã có bản nháp hoặc phiên bản nguồn thay đổi')
            price = approved_price_binding(db, product_id, product['current_version'])
            if price and not include_priced_demo:
                raise HTTPException(409,'SKU có giá bán duyệt cần quy trình duyệt giá riêng khi đổi revision')
            old = db.execute('SELECT * FROM retail.revisions WHERE product_id=%s AND version=%s',
                             (product_id, product['current_version'])).fetchone()
            changes = proposal['changes']
            if set(changes) != {'name_vi','brand','category','package','image_url'}:
                raise ValueError('Quality review cannot change stock, prices, identity or original names')
            evidence = proposal['evidence']
            if price and evidence.get('standardization', {}).get('price_binding') != price:
                raise HTTPException(409, 'Giá DEMO phải nằm trong payload được kiểm tra và digest phê duyệt')
            proof = evidence.get('image')
            # Network proofs are generated by prepare(). Binding URL + bytes prevents accidental reuse.
            if changes['image_url'] and proof and proof.get('url') != changes['image_url']:
                raise ValueError('Image proof belongs to a different URL')
            body = Revision(**{k:old[k] for k in Revision.model_fields} | {
                'name_vi': changes['name_vi'], 'brand_id': catalog_term(db,'brands',changes['brand']),
                'category_id': catalog_term(db,'categories',changes['category']),
                'package': changes['package'], 'image_url': changes['image_url']})
            version = product['current_version'] + 1
            save_revision(db, product_id, version, body, actor)
            db.execute('UPDATE retail.products SET current_version=%s WHERE id=%s', (version,product_id))
            db.execute("""UPDATE retail.revisions SET name_vi_origin=%s,quality_evidence=%s,
                image_checked_at=CASE WHEN %s THEN COALESCE(%s::timestamptz,now()) ELSE NULL END,
                image_sha256=%s,image_width=%s,image_height=%s WHERE product_id=%s AND version=%s""",
                (evidence['name_vi_origin'],Jsonb(evidence),bool(proof),proof.get('checked_at') if proof else None,proof['sha256'] if proof else None,
                 proof['width'] if proof else None,proof['height'] if proof else None,product_id,version))
            manifest.append({'id':str(product_id),'version':version,'base_version':proposal['base_version'],
                             'price_binding':price,'price_history_digest':price_history_digest(db,product_id,proposal['base_version']),
                             'revision_digest':revision_digest(db,product_id,version)})
        review = db.execute("""INSERT INTO retail.quality_reviews(digest,manifest,staged_by)
            VALUES (%s,%s,%s) RETURNING id,digest,state""", (digest,Jsonb(manifest),actor)).fetchone()
        record_audit(db, actor, 'quality_staged', detail=f"{review['id']};sha256={digest};items={len(manifest)}")
        return review


def approve(db, review_id, digest, actor, *, preserve_demo_prices=False):
    from retailops.store.catalog_standardization import review_database
    if preserve_demo_prices and not review_database(db):
        raise HTTPException(409, 'Không chuyển phê duyệt giá metadata sang LIVE')
    with db.transaction():
        review = db.execute('SELECT * FROM retail.quality_reviews WHERE id=%s FOR UPDATE', (review_id,)).fetchone()
        if not review or review['digest'] != digest:
            raise HTTPException(409, 'Không khớp digest đã kiểm tra')
        if review['state'] == 'approved':
            return {'published':len(review['manifest']), 'already_approved':True}
        for item in sorted(review['manifest'], key=lambda item:item['id']):
            product_id = UUID(item['id'])
            product = locked_product(db, product_id)
            if item.get('revision_digest') and revision_digest(db,product_id,item['version']) != item['revision_digest']:
                raise HTTPException(409, 'Nội dung revision khác bản đã kiểm tra')
            if 'base_version' in item:
                if product['published_version'] != item['base_version']:
                    raise HTTPException(409, 'Phiên bản đang công bố đã đổi')
                if approved_price_binding(db,product_id,item['base_version']) != item['price_binding']:
                    raise HTTPException(409, 'Giá được duyệt đã đổi; cần kiểm tra lại')
                if item.get('price_history_digest') and price_history_digest(db,product_id,item['base_version']) != item['price_history_digest']:
                    raise HTTPException(409, 'Lịch sử phê duyệt giá đã đổi; cần kiểm tra lại')
            if item.get('price_binding') and not preserve_demo_prices:
                raise HTTPException(409, 'Cần duyệt riêng việc giữ nguyên giá DEMO cho revision metadata mới')
        result = publish_release(Release(items=[{'id':item['id'],'version':item['version']} for item in review['manifest']],
            evidence=f"Quality review {review_id}; {digest}"),db,actor)
        for item in review['manifest']:
            if item.get('price_binding'):
                approve_price(UUID(item['id']),SalePrice(version=item['version'],amount_vnd=int(item['price_binding']['amount_vnd']),
                    evidence=f"DEMO unchanged amount; prior approval {item['price_binding']['id']}; explicit metadata review {review_id}; {digest}"),db,actor)
        db.execute("UPDATE retail.quality_reviews SET state='approved',reviewed_by=%s,reviewed_at=now() WHERE id=%s", (actor,review_id))
        record_audit(db, actor, 'quality_approved', detail=f'{review_id};sha256={digest}')
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare','stage','approve'])
    parser.add_argument('--include-priced-demo', action='store_true', help='Stage only; separate explicit price approval is still required')
    parser.add_argument('--preserve-demo-prices', action='store_true', help='Explicitly approve the bound unchanged DEMO prices')
    parser.add_argument('--file', type=Path)
    parser.add_argument('--fresh', type=Path)
    parser.add_argument('--review')
    parser.add_argument('--digest')
    parser.add_argument('--actor', default='local-catalog-quality')
    args = parser.parse_args()
    with connect() as db:
        db.row_factory = dict_row
        if args.action == 'prepare':
            if not args.file:
                parser.error('--file is required')
            fresh = json.loads(args.fresh.read_text(encoding='utf-8'))['products'] if args.fresh else {}
            proposals = prepare(db,fresh)
            args.file.write_text(json.dumps(proposals,ensure_ascii=False,default=str,indent=2),encoding='utf-8')
            print(json.dumps({'proposals':len(proposals),'digest':stable_hash(proposals)}))
        elif args.action == 'stage':
            if not args.file:
                parser.error('--file is required')
            print(json.dumps(stage(db,json.loads(args.file.read_text(encoding='utf-8')),args.actor,include_priced_demo=args.include_priced_demo),default=str))
        else:
            if not args.review or not args.digest:
                parser.error('--review and --digest are required')
            print(json.dumps(approve(db,UUID(args.review),args.digest,args.actor,preserve_demo_prices=args.preserve_demo_prices),default=str))


if __name__ == '__main__':
    main()
