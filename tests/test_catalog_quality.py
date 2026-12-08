from io import BytesIO
from uuid import UUID

import httpx
import pytest
from fastapi import HTTPException
from PIL import Image
from psycopg.rows import dict_row

from retailops.catalog.collect import normalize
from retailops.store.catalog import Revision, EditProduct, edit
from retailops.store.catalog_normalize import editorial, package
from retailops.store.catalog_quality import stage, approve, current_rows
from retailops.store.images import check_image, decode_image, ImageCheckError, MAX_BYTES


def jpeg():
    buffer = BytesIO()
    Image.new('RGB',(8,6)).save(buffer,format='JPEG')
    return buffer.getvalue()


def test_image_requires_get_full_decode_and_correct_media_type():
    calls = []
    def response(request):
        calls.append(request.method)
        return httpx.Response(200,headers={'Content-Type':'image/jpeg'},content=jpeg())
    with httpx.Client(transport=httpx.MockTransport(response)) as client:
        proof = check_image('https://images.openfoodfacts.org/test.jpg',client=client)
    assert calls == ['GET'] and (proof['width'],proof['height']) == (8,6)
    assert len(proof['sha256']) == 64
    for content,mime in ((b'<html>not an image</html>','image/jpeg'),(jpeg()[:100],'image/jpeg'),(jpeg(),'text/html')):
        with pytest.raises(ImageCheckError):
            decode_image(content,mime)
    with pytest.raises(ImageCheckError):
        decode_image(b'x'*(MAX_BYTES+1),'image/jpeg')


@pytest.mark.parametrize('status',[302,403,404,429])
def test_image_rejects_redirects_access_errors_and_private_hosts(status):
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(status,headers={'Location':'http://127.0.0.1/'}))) as client:
        with pytest.raises(ImageCheckError) as error:
            check_image('https://images.openfoodfacts.org/test.jpg',client=client)
        assert error.value.status == status
        with pytest.raises(ImageCheckError):
            check_image('http://127.0.0.1/secrets',client=client)


def test_conservative_translation_units_and_gtin_padding():
    row = {'name':'Sliced Kimchi','name_vi':'Sliced Kimchi','brand':"  CHIN-SU ",'category':None,'package':'100g'}
    result,origin = editorial(row)
    assert result['name_vi']=='Kim chi cắt lát' and origin=='editorial_translation'
    assert result['category']=='Thực phẩm chế biến' and row['name']=='Sliced Kimchi'
    assert package('135','Cosy') is None
    assert package(None,'Nước uống 5L') == '5 l'
    assert package('4 x 180ML','Milk') == '4 × 180 ml'
    assert editorial({'name':'Plant Milk 9 Seeds','brand':None,'package':None})[0]['category']=='Đồ uống thực vật'
    assert editorial({'name':'Wavy texas tenderloin steak favor','brand':"Lay's",'package':None})[0]['category']=='Bánh kẹo và đồ ăn nhẹ'
    edited={'name':'Tea +','name_vi':'Trà ô long Tea+','name_vi_origin':'editorial_translation','brand':None,'package':None}
    assert editorial(edited)[1]=='editorial_translation'
    assert normalize({'code':'19345888','product_name':'Tea +','image_front_url':
        'https://images.openfoodfacts.org/images/products/000/001/934/5888/front_fr.3.400.jpg'})['image_url']
    assert normalize({'code':'19345888','product_name':'Tea +','image_front_url':
        'https://images.openfoodfacts.org/images/products/000/001/934/5889/front_fr.3.400.jpg'})['image_url'] is None


# PostgreSQL tests use isolated fixtures, never the operational catalog.
from test_load import database
from test_commerce import sandbox, ADMIN
from test_operating_catalog import operating, client, SOURCE, ITEM
import os


@pytest.mark.anyio
@pytest.mark.skipif(os.getenv('RETAILOPS_TEST_POSTGRES')!='1',reason='Requires isolated PostgreSQL fixtures')
async def test_staging_digest_approval_and_stale_review(operating):
    async with client() as c:
        imported = await c.post('/api/v1/store/staff/import',headers=ADMIN,json={'source':SOURCE,'items':[ITEM]})
        assert imported.status_code==201
        product=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items'][0]
        await c.post(f"/api/v1/store/staff/products/{product['id']}/publish",headers=ADMIN,json={'version':1,'evidence':'TEST initial release'})
    with operating() as db:
        db.row_factory=dict_row
        row=current_rows(db)[0]
        assert row['name_vi_origin']=='source'
        proposal={'id':str(row['id']),'base_version':1,'changes':{'name_vi':'Tên Việt biên tập TEST',
            'brand':row['brand'],'category':row['category'],'package':'100 g','image_url':None},
            'evidence':{'name_vi_origin':'editorial_translation','image':None}}
        review=stage(db,[proposal],'test-operator')
        assert stage(db,[proposal],'test-operator')['id']==review['id']
        assert db.execute('SELECT published_version,current_version FROM retail.products').fetchone()=={'published_version':1,'current_version':2}
        with pytest.raises(HTTPException):
            approve(db,review['id'],'wrong-digest','test-reviewer')
        assert approve(db,review['id'],review['digest'],'test-reviewer')['published']==1
        assert approve(db,review['id'],review['digest'],'test-reviewer')['already_approved']
        current=current_rows(db)[0]
        assert current['name']==ITEM['name'] and current['name_vi_origin']=='editorial_translation'
        assert db.execute('SELECT count(*) AS n FROM retail.sale_prices').fetchone()['n']==0
        proposal['base_version']=2
        proposal['changes']['name_vi']='Tên Việt TEST phiên 3'
        next_review=stage(db,[proposal],'test-operator')
        old=current_rows(db)[0]
        body=EditProduct(**{k:old[k] for k in Revision.model_fields if k!='name_vi_origin'},expected_version=3)
        edit(old['id'],body,db,'test-other-editor')
        with pytest.raises(HTTPException) as stale:
            approve(db,next_review['id'],next_review['digest'],'test-reviewer')
        assert stale.value.status_code==409
        assert db.execute('SELECT state FROM retail.quality_reviews WHERE id=%s',(next_review['id'],)).fetchone()['state']=='draft'
        assert current_rows(db)[0]['name_vi_origin']=='editorial_translation'
        db.execute('UPDATE retail.products SET published_version=current_version WHERE id=%s',(old['id'],))
        db.execute("""INSERT INTO retail.sale_prices(product_id,version,amount_vnd,evidence,actor)
            VALUES (%s,4,10000,'TEST approved price','test')""",(old['id'],))
        proposal['base_version']=4
        with pytest.raises(HTTPException) as priced:
            stage(db,[proposal],'test-operator')
        assert priced.value.status_code==409 and current_rows(db)[0]['version']==4


@pytest.mark.anyio
@pytest.mark.skipif(os.getenv('RETAILOPS_TEST_POSTGRES')!='1',reason='Requires isolated PostgreSQL fixtures')
async def test_image_verification_endpoint_persists_and_revokes_proof(operating,monkeypatch):
    from retailops.store import images
    async with client() as c:
        await c.post('/api/v1/store/staff/import',headers=ADMIN,json={'source':SOURCE,'items':[{**ITEM,'image_url':'https://images.openfoodfacts.org/images/products/807/680/951/3739/front_en.88.400.jpg'}]})
        product=(await c.get('/api/v1/store/staff/products',headers=ADMIN)).json()['items'][0]
        path=f"/api/v1/store/staff/products/{product['id']}/verify-image"
        monkeypatch.setattr(images,'check_image',lambda url:decode_image(jpeg(),'image/jpeg'))
        response=await c.post(path,headers=ADMIN,json={'version':1,'evidence':'TEST decode'})
        assert response.status_code==200 and response.json()['width']==8
        assert (await c.get('/api/v1/store/staff/quality',headers=ADMIN)).json()['verified_images']==1
        from retailops.store import quality as operations_quality
        monkeypatch.setattr(operations_quality, 'probe', lambda url: {'status':'PASS','http_status':200})
        operations=(await c.get('/api/v1/store/staff/quality/operations',headers=ADMIN)).json()
        assert {'runs','n8n','openclaw'} <= operations.keys()
        assert 'verified_images' not in operations
        def corrupt(url):raise ImageCheckError('TEST corrupt image')
        monkeypatch.setattr(images,'check_image',corrupt)
        assert (await c.post(path,headers=ADMIN,json={'version':1,'evidence':'TEST recheck'})).status_code==422
        assert (await c.get('/api/v1/store/staff/quality',headers=ADMIN)).json()['verified_images']==0
