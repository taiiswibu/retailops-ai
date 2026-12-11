"""Source-bound catalog proposals. Network collection never publishes business data."""
import os
import time
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator, model_validator
from psycopg.types.json import Jsonb
from psycopg.errors import UniqueViolation

from retailops.catalog.collect import CollectionError, OFF, stable_hash, barcode
from retailops.catalog.api import enqueue
from retailops.commerce.auth import DB, Input
from retailops.store.catalog import (Admin, Staff, Service, Revision, Source, CreateProduct,
    save_source, catalog_term, create_product, save_revision, locked_product, record_audit)
from retailops.store.images import check_image, cached_image_proof, ImageCheckError

router = APIRouter(prefix='/api/v1/store', tags=['data automation'])


def event(db, run_id, stage, detail):
    db.execute('INSERT INTO open_catalog.collection_events(run_id,stage,detail) VALUES (%s,%s,%s)',
               (run_id, stage, detail))


class CollectionRequest(Input):
    source: Literal['both', 'off', 'prices', 'vn'] = 'both'
    barcodes: list[str] | None = Field(default=None, min_length=1, max_length=500)
    key: UUID | None = None

    @field_validator('barcodes')
    @classmethod
    def checked_barcodes(cls, values):
        if values is not None and (len(values) != len(set(values)) or any(barcode(value) != value for value in values)):
            raise ValueError('Danh sách phải gồm các GTIN hợp lệ, không trùng')
        return values

    @model_validator(mode='after')
    def key_requires_target_scope(self):
        if self.key is not None and self.barcodes is None:
            raise ValueError('Idempotency key phải gắn với danh sách GTIN cụ thể')
        return self


def queue(db, actor, body):
    # Collection writes only open_catalog staging/provenance. Publishing remains an
    # explicit Admin review, so LIVE may enqueue a source-bound staging run too.
    from retailops.store.catalog_standardization import review_database
    demo = os.getenv('RETAILOPS_DEMO') == '1' and db.info.dbname == 'retailops_demo'
    live_staging = os.getenv('RETAILOPS_OPERATING_STORE') == '1' and db.info.dbname == 'retailops'
    targeted_test = body.barcodes is not None and db.info.dbname.startswith('retailops_test_') and review_database(db)
    if not (demo or live_staging or targeted_test):
        raise HTTPException(409, 'Pipeline chỉ chạy trên DEMO, LIVE staging hoặc TEST có kiểm soát')
    # LIVE Master/UI defaults to the current catalog scope. This prevents a broad
    # country search from silently missing the 118 published GTINs.
    if live_staging and body.barcodes is None and body.source in ('off', 'both', 'vn'):
        codes = [row['barcode'] for row in db.execute(
            "SELECT barcode FROM retail.products WHERE active AND barcode IS NOT NULL ORDER BY barcode"
        ).fetchall()]
        if not codes:
            raise HTTPException(409, 'LIVE chưa có barcode hoạt động để đối chiếu')
        body = body.model_copy(update={'barcodes': codes})
    with db.transaction():
        if body.barcodes is not None:
            if body.source not in ('off', 'both', 'vn'):
                raise HTTPException(422, 'Đối chiếu GTIN chỉ dùng OFF, Open Prices hoặc nguồn giá VN')
            db.execute('SELECT pg_advisory_xact_lock(410142)')
            selection = {'purpose': 'catalog_standardization', 'barcodes': body.barcodes,
                         'request_key': str(body.key) if body.key else None}
            if body.key:
                prior = db.execute("""SELECT r.id,r.state,p.payload FROM open_catalog.raw_pages p
                    JOIN open_catalog.crawl_runs r ON r.id=p.run_id
                    WHERE p.source='off' AND p.page='selection' AND p.payload->>'request_key'=%s""", (str(body.key),)).fetchone()
                if prior:
                    if prior['payload'] != selection:
                        raise HTTPException(409, 'Idempotency key đã gắn với danh sách khác')
                    return {'id': prior['id'], 'state': prior['state'], 'replayed': True}
            existing = db.execute('SELECT barcode FROM retail.products WHERE active AND barcode=ANY(%s)', (body.barcodes,)).fetchall()
            if len(existing) != len(body.barcodes):
                raise HTTPException(422, 'Chỉ đối chiếu SKU đang có; không tạo thêm sản phẩm')
        row = enqueue(db, actor)
        db.execute('UPDATE open_catalog.crawl_runs SET source_selection=%s,automation=true WHERE id=%s',
                   (body.source, row['id']))
        if body.barcodes is not None:
            db.execute("""INSERT INTO open_catalog.raw_pages(run_id,source,page,content_hash,payload)
                VALUES (%s,'off','selection',%s,%s)""", (row['id'], stable_hash(selection), Jsonb(selection)))
        event(db, row['id'], 'queued', body.source)
    return row


@router.post('/staff/collection/runs', status_code=202)
def start(body: CollectionRequest, db: DB, role: Admin):
    return queue(db, role, body)


@router.post('/service/collection/runs', status_code=202)
def service_start(body: CollectionRequest, db: DB, role: Service):
    return queue(db, 'n8n-master', body)


@router.post('/staff/collection/runs/{run_id}/resume', status_code=202)
def resume(run_id: UUID, db: DB, role: Admin):
    with db.transaction():
        run = db.execute('SELECT automation FROM open_catalog.crawl_runs WHERE id=%s FOR UPDATE', (run_id,)).fetchone()
        if not run or not run['automation']:
            raise HTTPException(404, 'Không tìm thấy job')
        result = enqueue(db, role, run_id)
        event(db, run_id, 'resume', 'Tiếp tục checkpoint; không tải lại trang đã lưu')
        return result


@router.post('/service/collection/runs/{run_id}/resume', status_code=202)
def service_resume(run_id: UUID, db: DB, role: Service):
    """Allow Master to retry a failed staging checkpoint without publish rights."""
    with db.transaction():
        run = db.execute('SELECT automation FROM open_catalog.crawl_runs WHERE id=%s FOR UPDATE', (run_id,)).fetchone()
        if not run or not run['automation']:
            raise HTTPException(404, 'Không tìm thấy job staging của Master')
        result = enqueue(db, 'n8n-master', run_id)
        event(db, run_id, 'resume', 'Master tiếp tục checkpoint; không tải lại trang đã lưu')
        return result


@router.get('/staff/collection')
def monitoring(db: DB, role: Staff):
    return db.execute("""SELECT r.*,q.received,q.rejected,q.duplicates,q.captured_prices,
        (SELECT count(*) FROM open_catalog.catalog_proposals p WHERE p.run_id=r.id AND kind='new') AS new_products,
        (SELECT count(*) FROM open_catalog.catalog_proposals p WHERE p.run_id=r.id AND kind='updated') AS updated_products,
        (SELECT count(*) FROM open_catalog.catalog_proposals p WHERE p.run_id=r.id AND state='pending') AS pending,
        (SELECT count(*) FROM open_catalog.catalog_proposals p WHERE p.run_id=r.id AND image_proof IS NOT NULL) AS images_verified
        FROM open_catalog.crawl_runs r LEFT JOIN open_catalog.data_quality_results q ON q.run_id=r.id
        WHERE r.automation ORDER BY r.created_at DESC LIMIT 20"""
    ).fetchall()


@router.get('/staff/collection/runs/{run_id}')
def detail(run_id: UUID, db: DB, role: Staff):
    return {'items': db.execute('''SELECT p.*,s.content_hash AS source_sha256,s.collected_at AS source_collected_at
                                FROM open_catalog.catalog_proposals p JOIN open_catalog.product_sources s
                                ON s.run_id=p.run_id AND s.barcode=p.barcode WHERE p.run_id=%s ORDER BY p.barcode''',
                               (run_id,)).fetchall(),
            'events': db.execute('SELECT stage,detail,created_at FROM open_catalog.collection_events WHERE run_id=%s ORDER BY id DESC LIMIT 100',
                                 (run_id,)).fetchall()}


def prepare(db, run_id, client):
    """Checkpoint each proposal after bounded pixel verification, before ready state."""
    standardization = db.execute("""SELECT 1 FROM open_catalog.raw_pages
        WHERE run_id=%s AND source='off' AND page='selection'""", (run_id,)).fetchone() is not None
    rows = db.execute("""SELECT p.*,a.amount,a.observed_on,a.source_url AS reference_url
        FROM open_catalog.product_sources p LEFT JOIN LATERAL (
          SELECT amount,observed_on,source_url FROM open_catalog.price_observations a
          WHERE a.run_id=p.run_id AND a.barcode=p.barcode AND a.amount<=9999999999
          ORDER BY observed_on DESC,source_price_id DESC LIMIT 1) a ON true
        WHERE p.run_id=%s ORDER BY p.barcode""", (run_id,)).fetchall()
    for row in rows:
        if db.execute('SELECT 1 FROM open_catalog.catalog_proposals WHERE run_id=%s AND barcode=%s',
                      (run_id, row['barcode'])).fetchone():
            continue
        old = db.execute("""SELECT p.id,p.current_version,p.active,r.* FROM retail.products p
            JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.current_version
            WHERE p.barcode=%s""", (row['barcode'],)).fetchone()
        # Preserve editorial metadata and missing values; do not infer identity or units.
        payload = {key: old[key] for key in Revision.model_fields} if old else {}
        payload.update(name=row['name'], source_item_url=row['source_url'],
                       observed_at=row['collected_at'], source_id=old['source_id'] if old else None)
        for key in ('package', 'image_url'):
            if row[key]:
                payload[key] = row[key]
        if row['name_vi'] and (not old or old['name_vi_origin'] != 'editorial_translation'):
            payload.update(name_vi=row['name_vi'], name_vi_origin='source')
        if row['amount'] and (not old or not old['price_observed_on'] or row['observed_on'] >= old['price_observed_on']):
            payload.update(reference_vnd=int(row['amount']), price_observed_on=row['observed_on'], reference_url=row['reference_url'])
        # Taxonomy is resolved only on approval; staging itself adds no retail records.
        payload['brand'] = row['brand'] if not old or not old['brand_id'] else None
        payload['category'] = row['category'] if not old or not old['category_id'] else None
        proof = cached_image_proof(old, payload.get('image_url')) if old and standardization else None
        warnings = [f'Thiếu {key}' for key in ('name_vi','package','image_url') if not payload.get(key)]
        if payload['name'].isdigit() and payload['name'].zfill(14) == row['barcode'].zfill(14) and not payload.get('name_vi'):
            warnings.append('Tên nguồn chỉ là GTIN; chưa đủ căn cứ nhận diện sản phẩm')
        if not payload.get('reference_vnd'):
            warnings.append('Chưa có giá tham chiếu đúng GTIN/VND/VN')
        if proof:
            event(db, run_id, 'image_cached', f"{row['barcode']}; checked_at={proof['checked_at']}; sha256={proof['sha256']}")
        if payload.get('image_url') and not proof:
            for attempt in range(3):
                time.sleep(1 if attempt == 0 else 2**attempt)
                try:
                    proof = check_image(payload['image_url'], client=client)
                    event(db,run_id,'image_verified',f"{row['barcode']}; attempt={attempt+1}; sha256={proof['sha256']}; {proof['width']}x{proof['height']}")
                    break
                except ImageCheckError as error:
                    event(db,run_id,'image_failed',f"{row['barcode']}; attempt={attempt+1}; status={error.status}; {error}")
                    if error.status in (403, 429):
                        raise CollectionError(f'image_http_{error.status}; dừng, không đổi host') from None
                    if error.status not in (502, 503, 504):
                        warnings.append(str(error))
                        break
                    if attempt == 2:
                        raise CollectionError('image_retry_exhausted') from None
                except httpx.TransportError:
                    event(db,run_id,'image_failed',f"{row['barcode']}; attempt={attempt+1}; transport_error")
                    if attempt == 2:
                        raise CollectionError('image_transport_exhausted') from None
        values = {k:v for k,v in payload.items() if k not in ('brand','category','source_id','observed_at')}
        kind = 'new' if not old else ('updated' if any(old[k] != v for k,v in values.items()) else 'unchanged')
        payload = {k:(int(v) if isinstance(v, Decimal) else str(v) if hasattr(v, 'isoformat') or isinstance(v, UUID) else v)
                   for k,v in payload.items()}
        # Digest binds review to payload, base version, raw source SHA and downloaded image SHA.
        evidence = {'payload':payload, 'base_version':old['current_version'] if old else None,
                    'source_sha256':row['content_hash'], 'image':proof, 'warnings':warnings}
        digest = stable_hash(evidence)
        with db.transaction():
            db.execute("""INSERT INTO open_catalog.catalog_proposals
                (run_id,barcode,base_product,base_version,kind,payload,digest,image_proof,warnings)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (run_id,row['barcode'],old['id'] if old else None,old['current_version'] if old else None,
                 kind,Jsonb(payload),digest,Jsonb(proof) if proof else None,Jsonb(warnings)))
            event(db, run_id, 'staged', f"{row['barcode']}; {kind}; sha256={digest}")


class Decision(Input):
    digest: Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]
    action: Literal['approve','reject']
    note: Annotated[str, Field(min_length=5, max_length=220)]


@router.post('/staff/collection/runs/{run_id}/items/{code}/review')
def review(run_id: UUID, code: str, body: Decision, db: DB, role: Admin):
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(702)')
        item = db.execute('SELECT * FROM open_catalog.catalog_proposals WHERE run_id=%s AND barcode=%s FOR UPDATE',
                          (run_id,code)).fetchone()
        run = db.execute('SELECT state FROM open_catalog.crawl_runs WHERE id=%s', (run_id,)).fetchone()
        if not item or not run or run['state'] not in ('ready','published') or item['digest'] != body.digest:
            raise HTTPException(409, 'Job chưa sẵn sàng hoặc digest không khớp')
        desired = 'approved' if body.action == 'approve' else 'rejected'
        if item['state'] != 'pending':
            if item['state'] != desired:
                raise HTTPException(409, 'Đề xuất đã được quyết định')
            return {'state':item['state'], 'replayed':True}
        product_id = item['base_product']
        if body.action == 'approve':
            current = locked_product(db, product_id) if product_id else None
            if current and (current['current_version'] != item['base_version'] or not current['active']
                            or current['published_version'] != current['current_version']):
                raise HTTPException(409, 'Catalog đã thay đổi hoặc có nháp; thu thập lại để duyệt')
            if not current and db.execute('SELECT 1 FROM retail.products WHERE barcode=%s OR sku=%s', (code,f'OFF-{code}')).fetchone():
                raise HTTPException(409, 'SKU đã được tạo; thu thập lại')
            data = item['payload'].copy()
            if data['name'].isdigit() and data['name'].zfill(14) == code.zfill(14) and not data.get('name_vi'):
                raise HTTPException(409, 'Chưa đủ tên/nhãn để nhận diện đúng SKU; không công bố ảnh mã vạch thay ảnh sản phẩm')
            if data.get('image_url') and not item['image_proof']:
                raise HTTPException(409, 'Ảnh chưa kiểm được; không phát hành')
            if item['kind'] == 'updated' and db.execute('SELECT 1 FROM retail.sale_prices WHERE product_id=%s AND version=%s',
                                                       (product_id,item['base_version'])).fetchone():
                raise HTTPException(409, 'SKU có giá bán: cần quy trình duyệt giá riêng khi đổi revision')
            if item['kind'] != 'unchanged':
                brand, category = data.pop('brand'), data.pop('category')
                if not data.get('source_id'):
                    data['source_id'] = save_source(db, Source(name='Open Food Facts và Open Prices',url=OFF,
                        license='ODbL-1.0; ảnh CC BY-SA', evidence='API công bố; nguồn chi tiết trong collection run'))
                if brand:
                    data['brand_id'] = catalog_term(db,'brands',brand)
                if category:
                    data['category_id'] = catalog_term(db,'categories',category)
                version = item['base_version'] + 1 if current else 1
                if current:
                    save_revision(db,product_id,version,Revision(**data),role)
                else:
                    try:
                        with db.transaction():
                            product_id = create_product(db,CreateProduct(**data,sku=f'OFF-{code}',barcode=code),role)
                    except UniqueViolation:
                        raise HTTPException(409, 'SKU vừa được tạo; thu thập lại') from None
                db.execute('UPDATE retail.products SET current_version=%s,published_version=%s WHERE id=%s',
                           (version,version,product_id))
            else:
                version = item['base_version']
            proof = item['image_proof']
            if proof:
                db.execute('''UPDATE retail.revisions SET image_checked_at=COALESCE(%s::timestamptz,now()),image_sha256=%s,image_width=%s,image_height=%s
                    WHERE product_id=%s AND version=%s AND image_url=%s''',
                    (proof.get('checked_at'),proof['sha256'],proof['width'],proof['height'],product_id,version,proof['url']))
            record_audit(db,role,'collection_approved',product_id,version,f'{run_id};{body.digest};{body.note}')
        db.execute('''UPDATE open_catalog.catalog_proposals SET state=%s,reviewed_by=%s,reviewed_at=now(),result_product=%s
            WHERE run_id=%s AND barcode=%s''',(desired,role,product_id,run_id,code))
        event(db,run_id,desired,f'{code};sha256={body.digest};{body.note}')
        return {'state':desired,'product_id':product_id}
