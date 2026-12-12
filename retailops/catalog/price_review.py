"""Stage reviewed price facts in the existing collection/review pipeline.

Network observations never approve sale prices. Existing prices/references are
protected; publication goes through automation.review with bound digests.
"""
from datetime import datetime, timezone
from hashlib import sha256
import re
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from retailops.catalog.collect import stable_hash, barcode
from retailops.catalog.retail_prices import checked_url, vnd
from retailops.catalog.automation import Decision, event, review
from retailops.store.catalog import Revision, locked_product


def observation_amount(observation, basis):
    if basis not in ('displayed','regular'):
        raise ValueError('Price basis must be explicit')
    return vnd(observation.get('regular_vnd') if basis=='regular' else observation.get('reference_vnd'))


def validate_plan(plan):
    proof = plan['observation']
    checked_url(proof['url'])
    if (proof['status'] != 'candidate' or proof.get('currency') != 'VND' or proof.get('market') != 'VN'
        or barcode(proof['barcode']) != proof['barcode']):
        raise ValueError('Only exact validated GTIN/VND/VN observations can be reviewed')
    for key in ('page_sha256','robots_sha256'):
        if not re.fullmatch('[0-9a-f]{64}',proof.get(key,'')):
            raise ValueError('Missing source bytes/policy evidence')
    captured = datetime.fromisoformat(proof['fetched_at'])
    if captured.tzinfo is None or not 0 <= (datetime.now(timezone.utc)-captured).total_seconds() <= 86400:
        raise ValueError('Price observation stale or in the future')
    if not re.fullmatch('[0-9a-f]{64}',plan.get('source_use_review_sha256','')):
        raise ValueError('Source-use review must be bound to this proposal')
    if not plan.get('package') or not plan.get('match_method'):
        raise ValueError('Missing physical package or identity review')
    return observation_amount(proof,plan['price_basis'])


def stage_prices(db, plans, actor):
    if not 1 <= len(plans) <= 118 or len({p['product_id'] for p in plans}) != len(plans):
        raise ValueError('Need 1–118 unique existing SKU plans')
    digest = stable_hash(plans)
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(702)')
        prior=db.execute('''SELECT id FROM open_catalog.crawl_runs WHERE actor=%s
            AND review_note=%s ORDER BY created_at DESC LIMIT 1''',(actor,'price-plan:'+digest)).fetchone()
        if prior:
            return {'run_id':str(prior['id']),'digest':digest,'replayed':True}
        run=db.execute('''INSERT INTO open_catalog.crawl_runs(state,actor,source_selection,automation,review_note,finished_at)
            VALUES ('ready',%s,'vn',true,%s,now()) RETURNING id''',(actor,'price-plan:'+digest)).fetchone()['id']
        for plan in sorted(plans,key=lambda p:p['product_id']):
            amount=validate_plan(plan)
            pid=UUID(plan['product_id']);product=locked_product(db,pid)
            if (not product['active'] or product['current_version']!=plan['base_version']
                or product['published_version']!=product['current_version']):
                raise HTTPException(409,'Catalog changed; collect/review again')
            if db.execute('SELECT 1 FROM retail.sale_prices WHERE product_id=%s LIMIT 1',(pid,)).fetchone():
                raise HTTPException(409,'Existing approved sale price is protected')
            old=db.execute('''SELECT r.*,b.name AS brand,c.name AS category FROM retail.revisions r
                LEFT JOIN retail.brands b ON b.id=r.brand_id LEFT JOIN retail.categories c ON c.id=r.category_id
                WHERE product_id=%s AND version=%s''',(pid,plan['base_version'])).fetchone()
            if old['reference_vnd'] is not None or product['barcode']!=plan['observation']['barcode']:
                raise HTTPException(409,'Existing reference or identity is protected')
            observation=plan['observation'];host=checked_url(observation['url']).hostname
            source='retailer:'+host
            db.execute('''INSERT INTO open_catalog.data_sources(id,name,url,license) VALUES (%s,%s,%s,%s)
                ON CONFLICT DO NOTHING''',(source,host,'https://'+host,
                'Public price facts; no source text/image/database redistribution licence'))
            raw={'observation':observation,'match_method':plan['match_method'],'package':plan['package'],
                 'price_basis':plan['price_basis'],'sale_unit':plan.get('sale_unit'),'package_evidence':plan.get('package_evidence'),
                 'source_use_review_sha256':plan['source_use_review_sha256']}
            raw_sha=stable_hash(raw)
            db.execute('''INSERT INTO open_catalog.raw_pages(run_id,source,page,content_hash,payload)
                VALUES (%s,%s,%s,%s,%s)''',(run,source,product['barcode'],raw_sha,Jsonb(raw)))
            brand=old['brand'] or plan.get('resolved_brand')
            payload=Revision(**{key:old[key] for key in Revision.model_fields} | {
                'package':plan['package'],'reference_vnd':amount,
                'reference_url':observation['url'],
                'price_observed_on':datetime.fromisoformat(observation['fetched_at']).astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date()
            }).model_dump(mode='json') | {'brand':brand,'category':old['category']}
            db.execute('''INSERT INTO open_catalog.product_sources
                (run_id,barcode,source_id,name,name_vi,brand,category,package,unit,source_url,content_hash)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                (run,product['barcode'],source,old['name'],old['name_vi'],brand,old['category'],plan['package'],plan.get('sale_unit'),observation['url'],raw_sha))
            price_id=int.from_bytes(sha256((host+product['barcode']+observation['url']).encode()).digest()[:8],'big') & ((1<<63)-1)
            db.execute('''INSERT INTO open_catalog.price_observations
                (run_id,source_price_id,barcode,amount,original_amount,currency,observed_on,market,source_url)
                VALUES (%s,%s,%s,%s,%s,'VND',%s,'VN',%s)''',
                (run,price_id,product['barcode'],observation['reference_vnd'],observation.get('regular_vnd'),payload['price_observed_on'],observation['url']))
            for extra in plan.get('other_observations', []):
                validate_plan({**plan,'observation':extra,'price_basis':'displayed'})
                if extra['barcode'] != product['barcode'] or extra['url'] == observation['url']:
                    raise ValueError('Other observations must have the same GTIN and a distinct URL')
                extra_host=checked_url(extra['url']).hostname
                extra_source='retailer:'+extra_host
                db.execute('''INSERT INTO open_catalog.data_sources(id,name,url,license) VALUES (%s,%s,%s,%s)
                    ON CONFLICT DO NOTHING''',(extra_source,extra_host,'https://'+extra_host,
                    'Public price facts; no source text/image/database redistribution licence'))
                db.execute('''INSERT INTO open_catalog.raw_pages(run_id,source,page,content_hash,payload)
                    VALUES (%s,%s,%s,%s,%s)''',(run,extra_source,product['barcode']+':'+stable_hash(extra['url'])[:16],
                    stable_hash(extra),Jsonb(extra)))
                extra_id=int.from_bytes(sha256((extra_host+product['barcode']+extra['url']).encode()).digest()[:8],'big') & ((1<<63)-1)
                db.execute('''INSERT INTO open_catalog.price_observations
                    (run_id,source_price_id,barcode,amount,original_amount,currency,observed_on,market,source_url)
                    VALUES (%s,%s,%s,%s,%s,'VND',%s,'VN',%s)''',
                    (run,extra_id,product['barcode'],extra['reference_vnd'],extra.get('regular_vnd'),
                     datetime.fromisoformat(extra['fetched_at']).astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date(),extra['url']))
            image=None
            if old['image_url']:
                if not old['image_sha256'] or not old['image_checked_at']:
                    raise HTTPException(409,'Existing image needs byte proof before metadata publication')
                image={'url':old['image_url'],'sha256':old['image_sha256'],'width':old['image_width'],
                       'height':old['image_height'],'checked_at':old['image_checked_at'].isoformat()}
            warnings=['Price reference only; Admin must explicitly approve sale price']
            bound={'payload':payload,'base_version':plan['base_version'],'source_sha256':raw_sha,'image':image,'warnings':warnings}
            db.execute('''INSERT INTO open_catalog.catalog_proposals
                (run_id,barcode,base_product,base_version,kind,payload,digest,image_proof,warnings)
                VALUES (%s,%s,%s,%s,'updated',%s,%s,%s,%s)''',
                (run,product['barcode'],pid,plan['base_version'],Jsonb(payload),stable_hash(bound),Jsonb(image) if image else None,Jsonb(warnings)))
            event(db,run,'staged',f"{product['barcode']};price-plan={digest};source-sha={raw_sha}")
        db.execute('''INSERT INTO open_catalog.data_quality_results(run_id,received,captured_prices,changed_products)
            VALUES (%s,%s,%s,%s)''',(run,len(plans),sum(1+len(p.get('other_observations',[])) for p in plans),len(plans)))
    return {'run_id':str(run),'digest':digest,'replayed':False}


def publish_prices(db, run_id, plans, expected_digest, actor):
    if stable_hash(plans)!=expected_digest:
        raise HTTPException(409,'Reviewed plan digest changed')
    with db.transaction():
        # Match automation.review/staging lock order before locking a run.
        db.execute('SELECT pg_advisory_xact_lock(702)')
        run=db.execute('SELECT review_note FROM open_catalog.crawl_runs WHERE id=%s FOR UPDATE',(run_id,)).fetchone()
        if not run or run['review_note']!='price-plan:'+expected_digest:
            raise HTTPException(409,'Wrong staged run')
        published=0
        for plan in sorted(plans,key=lambda p:p['product_id']):
            code=plan['observation']['barcode']
            item=db.execute('SELECT digest,state FROM open_catalog.catalog_proposals WHERE run_id=%s AND barcode=%s',(run_id,code)).fetchone()
            if not item:
                raise HTTPException(409,'Missing staged product')
            if item['state']=='approved':
                continue
            validate_plan(plan)
            review(run_id,code,Decision(digest=item['digest'],action='approve',
                note='Exact identity and sale unit reviewed; reference only, no sale-price approval'),db,actor)
            # Keep earlier quality provenance and append the new price review.
            pid=UUID(plan['product_id'])
            old=db.execute('SELECT quality_evidence FROM retail.revisions WHERE product_id=%s AND version=%s',
                           (pid,plan['base_version'])).fetchone()['quality_evidence'] or {}
            evidence=dict(old)
            evidence['reference_price_evidence']={**plan['observation'],'selected_basis':plan['price_basis'],
                'selected_amount_vnd':observation_amount(plan['observation'],plan['price_basis']),
                'match_method':plan['match_method'],'source_use_review_sha256':plan['source_use_review_sha256'],
                'package_evidence':plan.get('package_evidence'),
                'sale_unit':plan.get('sale_unit'),
                'run_id':str(run_id),'plan_digest':expected_digest,'reviewed_by':actor}
            db.execute('UPDATE retail.revisions SET quality_evidence=%s WHERE product_id=%s AND version=%s',
                       (Jsonb(evidence),pid,plan['base_version']+1))
            published+=1
        if not published:
            return {'published':0,'digest':expected_digest,'replayed':True}
        db.execute("UPDATE open_catalog.crawl_runs SET state='published',published_at=coalesce(published_at,now()),published_by=%s WHERE id=%s",(actor,run_id))
        event(db,run_id,'published',f'price-plan={expected_digest};published={published};sale-prices-unchanged')
    return {'published':published,'digest':expected_digest}
