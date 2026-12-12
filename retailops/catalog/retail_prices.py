"""Bounded public price observations from reviewed Vietnamese retailer pages.

Only facts are retained. No retailer descriptions, images, accounts or checkout.
Source access review and exact physical-unit review remain publication gates.
"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser

import httpx

from retailops.catalog.vn_retail import quantity

UA = 'RetailOpsAI/1.0 (bounded public price evidence; local research)'
MAX_BYTES = 2_000_000
HOSTS = frozenset({'www.lottemart.vn', 'lsplace.com.vn', 'satrafoods.com.vn',
    'www.satrafoods.com.vn', '7-eleven.vn', 'minhcaumart.vn', 'satomart.vn',
    'prolife.com.vn', 'sieuthisakura.com', 'goldenfarm.com.vn', 'cooponline.vn', 'genshai.com.vn', 'cloudmart.vn', 'tteokbokki.vn'})


class AccessStopped(ValueError):
    pass


class PublicRedirect(ValueError):
    def __init__(self, url):
        super().__init__('public_redirect')
        self.url = url


class FactPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts, self.texts, self.meta = [], [], {}
        self.title, self.heading = '', False
        self.in_script, self.in_style, self.script = False, False, ''
        self.attrs = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script':
            self.in_script, self.script, self.attrs = True, '', attrs
        elif tag == 'style':
            self.in_style = True
        elif tag == 'h1':
            self.heading = True
        elif tag == 'meta':
            self.meta[attrs.get('property', attrs.get('name', ''))] = attrs.get('content', '')

    def handle_endtag(self, tag):
        if tag == 'script':
            self.scripts.append((self.attrs, self.script))
            self.in_script = False
        elif tag == 'style':
            self.in_style = False
        elif tag == 'h1':
            self.heading = False

    def handle_data(self, data):
        if self.in_script:
            self.script += data
        elif not self.in_style and data.strip():
            clean = ' '.join(data.split())
            self.texts.append(clean)
            if self.heading:
                self.title += clean + ' '


def vnd(value):
    if isinstance(value, bool):
        raise ValueError('invalid_vnd')
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('invalid_vnd') from None
    if not number.is_finite() or number != number.to_integral_value() or not 0 < number <= 9999999999:
        raise ValueError('invalid_vnd')
    return int(number)


def visible_vnd(value):
    match = re.fullmatch(r'\s*([0-9]+(?:[.,][0-9]{3})*)\s*[₫đ�]?\s*', value)
    if not match:
        raise ValueError('invalid_displayed_vnd')
    return vnd(re.sub(r'[.,]', '', match.group(1)))


def checked_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname not in HOSTS or parsed.port not in (None, 443)
        or parsed.username or parsed.password or parsed.fragment):
        raise ValueError('retailer_url_not_allowlisted')
    return parsed


def bounded_get(client, url, *, accept='text/html'):
    checked_url(url)
    with client.stream('GET', url, headers={'User-Agent': UA, 'Accept': accept}) as response:
        if response.status_code in (401, 403, 429):
            raise AccessStopped(f'access_stopped_{response.status_code}')
        if response.status_code in (301,302,303,307,308):
            target=urljoin(url,response.headers.get('location',''))
            checked_url(target)
            if urlsplit(target).hostname != urlsplit(url).hostname or target == url:
                raise ValueError('cross_host_or_empty_redirect')
            raise PublicRedirect(target)
        if response.status_code != 200 or str(response.url) != url:
            raise ValueError(f'http_{response.status_code}_or_redirect')
        data = bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError('retailer_response_too_large')
        return bytes(data)


def robots(client, base):
    data = bounded_get(client, base+'/robots.txt', accept='text/plain')
    policy = RobotFileParser()
    policy.parse(data.decode('utf8', errors='replace').splitlines())
    return policy, sha256(data).hexdigest()


def product_documents(page):
    for attrs, script in page.scripts:
        if attrs.get('type') != 'application/ld+json':
            continue
        try:
            value = json.loads(script)
        except (ValueError, TypeError):
            continue
        values = value if isinstance(value, list) else value.get('@graph', [value]) if isinstance(value, dict) else []
        for item in values:
            if isinstance(item, dict) and item.get('@type') == 'Product':
                yield item


def parse(data, url, code):
    page = FactPage()
    page.feed(data.decode('utf8', errors='replace'))
    products = list(product_documents(page))
    host = urlsplit(url).hostname
    result = {'barcode': code, 'url': url, 'fetched_at': datetime.now(timezone.utc).isoformat(),
              'page_sha256': sha256(data).hexdigest(), 'currency': 'VND', 'market': 'VN',
              'source_host': host, 'status': 'review_required', 'price_type': 'public_displayed_price'}
    if any('Sản phẩm giới hạn độ tuổi' in text for text in page.texts):
        return result | {'reason':'age_restricted_display'}
    if host == 'sieuthisakura.com':
        labelled=any(text==code and i>0 and page.texts[i-1]=='Barcode:' for i,text in enumerate(page.texts))
        price_indices=[i for i,text in enumerate(page.texts[:-1]) if text=='Giá:']
        if labelled and len(price_indices)==1 and page.meta.get('og:price:currency')=='VND':
            try:
                amount=visible_vnd(page.texts[price_indices[0]+1])
                if visible_vnd(page.meta.get('og:price:amount',''))==amount:
                    return result | {'status':'candidate','title':page.title.strip(),'brand':'Kameda',
                        'reference_vnd':amount,'package_in_title':quantity(page.title),
                        'price_type':'public_sale_price_regular_unconfirmed',
                        'identity_method':'labelled primary Barcode + adjacent VND price + matching VND metadata'}
            except ValueError:
                pass
    if host == 'tteokbokki.vn' and len(products)==2:
        # This storefront emits two equivalent schemas for its single variant.
        # Require both identities, titles, offers and visible price to agree.
        try:
            normalized=[]
            for item in products:
                offers=item['offers']
                if not isinstance(offers,list) or len(offers)!=1:
                    raise ValueError('variant_not_single')
                offer=offers[0]
                if (str(item.get('gtin13') or item.get('sku'))!=code
                    or item['name']!=page.title.strip() or offer['priceCurrency']!='VND'):
                    raise ValueError('variant_identity_mismatch')
                normalized.append(vnd(offer['price']))
            visible=[visible_vnd(t) for t in page.texts if re.fullmatch(r'[0-9]+(?:[.,][0-9]{3})*\s*[₫đ]',t)]
            if normalized[0]==normalized[1] and normalized[0] in visible and code in page.texts:
                products=[{**products[0],'offers':products[0]['offers'][0]}]
        except (ValueError,KeyError,TypeError):
            pass
    if products:
        # A related/recommended product must never stand in for the primary item.
        if len(products) != 1:
            return result | {'reason': 'multiple_primary_products'}
        item = products[0]
        gtins = [str(item[k]) for k in ('gtin13','gtin') if item.get(k)]
        labelled_upc = host == '7-eleven.vn' and any(
            re.fullmatch(r'UPC\s*:\s*'+re.escape(code),text,re.I)
            or (text==code and i>0 and re.fullmatch(r'UPC\s*:',page.texts[i-1],re.I))
            for i,text in enumerate(page.texts))
        identities = gtins or ([code] if labelled_upc else [str(item['sku'])] if item.get('sku') else [])
        if not identities or any(identity != code for identity in identities):
            return result | {'reason': 'structured_identity_mismatch'}
        offers = item.get('offers')
        if not isinstance(offers, dict) or offers.get('priceCurrency') != 'VND':
            return result | {'reason': 'missing_single_vnd_offer'}
        title = item.get('name') or ''
        brand = item.get('brand') or ''
        if isinstance(brand, dict):
            brand = brand.get('name', '')
        try:
            amount = vnd(offers.get('price'))
        except ValueError:
            return result | {'reason': 'invalid_price'}
        # LOTTE's public SSR state confirms which price is discounted/current.
        regular, promo = None, None
        if host == 'www.lottemart.vn':
            states = [s for a,s in page.scripts if a.get('id') == '__NEXT_DATA__']
            try:
                content = json.loads(states[0])['props']['pageProps']['content']
                price = content['price']['VND']
                if str(content['sku']) != code or vnd(price['default']) != amount:
                    return result | {'reason': 'ssr_price_or_identity_mismatch', 'title':title,
                        'jsonld_price':amount,'ssr_price':price.get('price'),'ssr_default':price.get('default'),
                        'ssr_sku':str(content['sku'])}
                regular = vnd(price['price'])
                promo = amount if amount < regular else None
                # In this public SSR format `default` is the current price;
                # `price` is regular. Both must be visible in the primary block.
                block=page.texts[:20]
                displayed=[]
                for text in block:
                    if not re.search(r'[₫đ]',text):
                        continue
                    try:displayed.append(visible_vnd(text))
                    except ValueError:pass
                if amount not in displayed or regular not in displayed:
                    return result | {'reason':'primary_visible_price_missing'}
            except (ValueError, KeyError, IndexError, TypeError):
                return result | {'reason': 'ssr_confirmation_missing'}
        return result | {'status':'candidate', 'title':title[:240], 'brand':str(brand)[:100],
            'reference_vnd':amount, 'regular_vnd':regular, 'promotion_vnd':promo,
            'package_in_title':quantity(title), 'availability':offers.get('availability'),
            'price_type':'public_promotional_price' if promo is not None else 'public_displayed_price',
            'identity_method':'primary JSON-LD GTIN/SKU + single VND offer; public SSR cross-check when present'}
    # Haravan exposes the selected variant in its page (same wire format as Genshai).
    for _, script in page.scripts:
        match = re.search(r'var meta\s*=\s*(\{.*?\});\s*for\s*\(var attr in meta\)', script, re.S)
        if not match:
            continue
        try:
            product = json.loads(match.group(1))['product']
            variant = product['selected_or_first_available_variant']
            visible_code = any(re.fullmatch(r'(?:SKU|Barcode)\s*:\s*'+re.escape(code), text, re.I)
                or (text == code and i > 0 and re.fullmatch(r'(?:SKU|Barcode)\s*:', page.texts[i-1], re.I))
                for i,text in enumerate(page.texts))
            labelled_gtin = host == 'lsplace.com.vn' and visible_code
            if (str(variant.get('sku')) != code and not labelled_gtin) or product['price'] != variant['price']:
                return result | {'reason':'selected_variant_mismatch'}
            amount = vnd(Decimal(str(variant['price']))/100)
            if page.meta.get('og:price:currency') not in ('',None,'VND'):
                return result | {'reason':'non_vnd_selected_variant'}
            if labelled_gtin and (page.meta.get('og:price:currency') != 'VND'
                                 or visible_vnd(page.meta.get('og:price:amount','')) != amount):
                return result | {'reason':'displayed_price_mismatch'}
            title = page.title.strip() or product['title']
            sale_units=[page.texts[i+1] for i,text in enumerate(page.texts[:-1]) if text.lower().startswith('đơn vị tính')]
            return result | {'status':'candidate','title':title[:240],'brand':str(product.get('vendor',''))[:100],
                'reference_vnd':amount,'package_in_title':quantity(title),
                'sale_unit':sale_units[0] if sale_units else None,
                'identity_method':('labelled visible GTIN + single selected internal variant + VND meta price'
                                   if labelled_gtin else 'selected Haravan variant SKU and matching displayed product price'),
                'package_label_candidates':[' '.join(page.texts[i:i+3])[:240] for i,text in enumerate(page.texts)
                    if any(w in text.lower() for w in ('khối lượng','đóng gói','dung tích','net weight'))][:6]}
        except (ValueError, KeyError, TypeError):
            if host != 'satomart.vn':
                return result | {'reason':'invalid_selected_variant'}
    if host in {'satrafoods.com.vn','www.satrafoods.com.vn','minhcaumart.vn','satomart.vn'}:
        code_indices = [i for i,text in enumerate(page.texts) if
            re.fullmatch(r'Mã sản phẩm\s*:\s*'+re.escape(code)+r'(?:\s*/\s*[0-9]+)?', text, re.I)
            or (text == code and i > 0 and re.fullmatch(r'Mã sản phẩm\s*:',page.texts[i-1],re.I))]
        visible_code = bool(code_indices)
        if host == 'satomart.vn' and visible_code:
            block=page.texts[code_indices[0]+1:code_indices[0]+5]
            displayed=[t for t in block if re.fullmatch(r'[0-9]+(?:[.,][0-9]{3})*\s*[₫đ]',t)]
            if len(displayed)==1 and page.title:
                return result | {'status':'candidate','title':page.title.strip(), 'brand':'',
                    'reference_vnd':visible_vnd(displayed[0]),'package_in_title':quantity(page.title),
                    'identity_method':'labelled primary product code + adjacent displayed VND price'}
        prices = []
        for i,text in enumerate(page.texts):
            if text.startswith('Giá:'):
                values = ' '.join([text[4:].strip()] + page.texts[i+1:i+4])
                prices = [values]
                break
        if host=='minhcaumart.vn' and visible_code and not prices:
            index=code_indices[0]
            prices=[' '.join(page.texts[index+1:index+9])]
        if visible_code and len(prices) == 1:
            match = re.search(r'(?<![0-9.,])([0-9]+(?:[.,][0-9]{3})*)\s*[đ₫]\s*/\s*(Gói|Ly|Chai|Bịch|Hộp|Lon|Chiếc|Cái)(?!\w)', prices[0], re.I)
            if match:
                title=page.title.strip()
                return result | {'status':'candidate','title':title[:240],'brand':'',
                    'reference_vnd':visible_vnd(match.group(1)),'sale_unit':match.group(2).strip(),
                    'package_in_title':quantity(title),'identity_method':'labelled primary product code + explicit VND price per sale unit'}
    return result | {'reason':'no_supported_primary_structured_product'}


def collect(client, url, code, policy, policy_sha):
    original=url
    for _ in range(4):
        checked_url(url)
        if not policy.can_fetch(UA, url):
            raise AccessStopped('robots_disallow')
        try:
            data=bounded_get(client,url)
        except PublicRedirect as redirect:
            url=redirect.url
            continue
        result = parse(data, url, code)
        result['robots_sha256'] = policy_sha
        if url != original:
            result['requested_url']=original
        return result
    raise ValueError('too_many_public_redirects')
