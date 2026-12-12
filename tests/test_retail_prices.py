"""Primary product identity, sale units and bounded retailer access."""
import json
import httpx
import pytest

from retailops.catalog.retail_prices import parse, bounded_get, collect, AccessStopped, vnd
from urllib.robotparser import RobotFileParser

CODE='0070074127309'
URL='https://www.lottemart.vn/vi-nsg/product/ensure-237ml-0070074127309-p83375'


def lotte(*, code=CODE, price=69000, currency='VND', ssr_price=None, title='Ensure 237ml'):
    item={'@type':'Product','name':title,'sku':code,'gtin13':code,
          'offers':{'price':price,'priceCurrency':currency}}
    content={'sku':code,'price':{'VND':{'default':price if ssr_price is None else ssr_price,'price':69000}}}
    state={'props':{'pageProps':{'content':content}}}
    return (f'<h1>{title}</h1><span>69.000 ₫</span><span>{price:,} ₫</span><script type="application/ld+json">{json.dumps(item)}</script>'
            f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>').encode()


def test_primary_offer_currency_identity_promotion_and_current_price():
    good=parse(lotte(price=65000),URL,CODE)
    assert good['status']=='candidate' and good['reference_vnd']==65000
    assert good['promotion_vnd']==65000 and good['regular_vnd']==69000
    assert good['package_in_title']==(237,'ml')
    for data,reason in [(lotte(code='8934563138165'),'structured_identity_mismatch'),
        (lotte(currency='USD'),'missing_single_vnd_offer'),(lotte(price=0),'invalid_price'),
        (lotte(price=68000,ssr_price=69000),'ssr_price_or_identity_mismatch')]:
        result=parse(data,URL,CODE)
        assert result['status']=='review_required' and result['reason']==reason
    # Each observation carries bytes SHA and time; related products never satisfy identity.
    assert len(good['page_sha256'])==64 and good['fetched_at']
    data=lotte()+b'<script type="application/ld+json">'+json.dumps({'@type':'Product','sku':CODE}).encode()+b'</script>'
    assert parse(data,URL,CODE)['reason']=='multiple_primary_products'


def test_haravan_labelled_gtin_is_distinct_from_internal_sku():
    product={'title':'TEST strawberry ice cream','vendor':'TEST','price':31500000,
             'selected_or_first_available_variant':{'sku':'00138666','price':31500000}}
    def page(code):
        return (f'<h1>TEST strawberry ice cream</h1><span>SKU:</span><span>{code}</span>'
            '<meta property="og:price:currency" content="VND"><meta property="og:price:amount" content="315,000₫">'
            '<p>Khối lượng &amp; Đóng gói:</p><p>473ml, hộp giấy</p>'
            f'<script>var meta = {json.dumps({"product":product})}; for (var attr in meta) {{}}</script>').encode()
    url='https://lsplace.com.vn/products/fixture-ice-cream'
    result=parse(page('0074570022052'),url,'0074570022052')
    assert result['status']=='candidate' and result['reference_vnd']==315000
    assert any('473ml' in value for value in result['package_label_candidates'])
    assert parse(page('OTHER'),url,'0074570022052')['reason']=='selected_variant_mismatch'


def test_access_stops_at_denial_redirect_and_response_limit():
    def handler(request):
        return httpx.Response(429)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AccessStopped):bounded_get(client,URL)
        with pytest.raises(ValueError):bounded_get(client,'http://127.0.0.1/private')
    with httpx.Client(transport=httpx.MockTransport(lambda request:httpx.Response(200,content=b'x'*2000001))) as client:
        with pytest.raises(ValueError,match='too_large'):bounded_get(client,URL)
    for value in (0,-1,True,'NaN','Infinity','1.5','1e20'):
        with pytest.raises(ValueError):vnd(value)


def test_public_redirect_obeys_robots_before_requesting_target():
    policy=RobotFileParser();policy.parse(['User-agent: *','Disallow: /private'])
    seen=[]
    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(307,headers={'location':'/private'})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AccessStopped,match='robots_disallow'):
            collect(client,URL,CODE,policy,'a'*64)
    assert seen==[URL]


@pytest.mark.parametrize('unit', ['Chiếc', 'Cái'])
def test_labelled_code_and_price_per_unit_on_minhcau(unit):
    url='https://minhcaumart.vn/san-pham/test.html'
    data=('<h1>TEST Celano 66g</h1><p>Mã sản phẩm:</p><p>8936011771177</p>'
          f'<p>19,600 đ</p><p>/{unit}</p>').encode()
    result=parse(data,url,'8936011771177')
    assert result['status']=='candidate' and result['reference_vnd']==19600 and result['sale_unit']==unit
    assert parse(data,url,'8934563138165')['status']=='review_required'


def test_equivalent_primary_variant_schemas_require_visible_identity_and_price():
    code='8801043005814';title='TEST Nongshim 60g'
    offer={'price':35000,'priceCurrency':'VND'}
    items=[{'@type':'Product','name':title,'gtin13':code,'offers':[offer]},
           {'@type':'Product','name':title,'sku':code,'offers':[offer]}]
    def document():
        return (f'<h1>{title}</h1><p>{code}</p><p>35.000₫</p>'
            f'<script type="application/ld+json">{json.dumps(items)}</script>').encode()
    url='https://tteokbokki.vn/products/test-60g'
    assert parse(document(),url,code)['reference_vnd']==35000
    items[1]['offers']=[{**offer,'price':45000}]
    assert parse(document(),url,code)['reason']=='multiple_primary_products'
