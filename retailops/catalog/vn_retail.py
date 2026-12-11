"""Bounded public retailer facts. No HTML, photos or retailer catalog redistribution."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from urllib.robotparser import RobotFileParser

import httpx

BASE = 'https://genshai.com.vn'
UA = 'RetailOpsAI-Portfolio/0.5 catalog-reference (+local research)'
META = re.compile(r'var meta\s*=\s*(\{.*?\});\s*for\s*\(var attr in meta\)', re.S)
UNIT = re.compile(r'(?<!\w)(\d+(?:[.,]\d+)?)\s*(kg|ml|cl|l|g)(?!\w)', re.I)


def quantity(value):
    match = UNIT.search(value or '')
    if not match:
        return None
    number = float(match.group(1).replace(',', '.'))
    unit = match.group(2).lower()
    return (round(number * {'kg': 1000, 'l': 1000, 'cl': 10, 'ml': 1, 'g': 1}[unit], 3),
            'g' if unit in {'kg', 'g'} else 'ml')


def robots(client):
    response = client.get(BASE + '/robots.txt', headers={'User-Agent': UA, 'Accept': 'text/plain'})
    if response.status_code != 200 or response.url != httpx.URL(BASE + '/robots.txt'):
        raise ValueError('vn_robots_unavailable')
    policy = RobotFileParser()
    policy.parse(response.text.splitlines())
    return policy, sha256(response.content).hexdigest()


def product(client, code, policy):
    url = f'{BASE}/products/{code}'
    if not policy.can_fetch(UA, url):
        raise ValueError('vn_robots_disallow')
    with client.stream('GET', url, headers={'User-Agent': UA, 'Accept': 'text/html'}) as response:
        if response.status_code in (403, 429):
            raise ValueError(f'vn_access_{response.status_code}')
        if response.status_code == 404:
            return {'status': 'not_found', 'url': url, 'barcode': code}
        if response.status_code != 200 or response.url != httpx.URL(url):
            return {'status': 'unexpected_response', 'url': url, 'barcode': code}
        data = bytearray()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > 1_000_000:
                raise ValueError('vn_page_too_large')
    captured = datetime.now(timezone.utc)
    text = bytes(data).decode('utf-8', errors='replace')
    match = META.search(text)
    if not match:
        return {'status': 'no_structured_product', 'url': url, 'barcode': code}
    meta = json.loads(match.group(1))
    item = meta.get('product') or {}
    variant = item.get('selected_or_first_available_variant') or {}
    title = item.get('title') or ''
    if (str(item.get('handle')) != code or str(variant.get('sku')) != code
            or not title or item.get('price') != variant.get('price')):
        return {'status': 'identity_mismatch', 'url': url, 'barcode': code, 'title': title[:160]}
    cents = variant.get('price')
    if not isinstance(cents, (int, float)) or cents <= 0 or cents % 100:
        return {'status': 'invalid_price', 'url': url, 'barcode': code}
    return {'status': 'candidate', 'url': url, 'barcode': code,
            'page_sha256': sha256(data).hexdigest(), 'fetched_at': captured.isoformat(),
            'title': title[:160], 'brand': (item.get('vendor') or '')[:100],
            'package_in_title': quantity(title), 'reference_vnd': int(cents / 100)}
