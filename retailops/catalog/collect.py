"""Collect only documented, explicitly configured open-data API endpoints."""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx
import psycopg
from psycopg.types.json import Jsonb

from retailops.commerce.auth import database
from retailops.catalog import vn_retail

OFF = "https://world.openfoodfacts.org"
PRICES = "https://prices.openfoodfacts.org"
PRODUCT_FIELDS = ("code", "product_name", "product_name_vi", "brands", "categories_tags",
                  "generic_name_vi", "quantity", "product_quantity_unit", "image_front_url",
                  "countries_tags", "origins_tags", "packagings", "images")
RATE_SECONDS = 7
PAGE_SIZE = 28
PAGES = 6
MAX_BYTES = 2 * 1024 * 1024
JOB_LOCK = 410141
logger = logging.getLogger(__name__)


class CollectionError(Exception):
    pass


def stable_hash(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def text(value, limit=240):
    if not isinstance(value, str):
        return None
    clean = " ".join(unicodedata.normalize("NFC", value).split())
    return clean[:limit] or None


def barcode(value):
    if not isinstance(value, str) or len(value) not in {8, 12, 13, 14} or not re.fullmatch(r"[0-9]+", value):
        return None
    check = sum(int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(reversed(value)))
    return value if check % 10 == 0 else None


CATEGORY_MAP = (
    ("dairies", "Sữa và sản phẩm từ sữa"), ("beverages", "Đồ uống"),
    ("instant-noodles", "Thực phẩm ăn liền"), ("noodles", "Thực phẩm ăn liền"),
    ("snacks", "Bánh kẹo và đồ ăn nhẹ"),
    ("sauces", "Gia vị và nước xốt"), ("condiments", "Gia vị và nước xốt"),
)


def normalize(row):
    code = barcode(row.get("code"))
    original = text(row.get("product_name"))
    vi = text(row.get("product_name_vi"))
    if not code or not (original or vi):
        return None
    tags = row.get("categories_tags")
    tags = [tag.removeprefix("en:") for tag in tags if isinstance(tag, str) and tag.startswith("en:")] if isinstance(tags, list) else []
    category = next((label for key, label in CATEGORY_MAP if key in tags), None)
    image = row.get("image_front_url")
    image_pattern = r"https://images\.openfoodfacts\.org/images/products/[0-9/]+/(?:front(?:_[a-z-]+)?\.[0-9]+\.[0-9]+|[0-9]+\.[0-9]+)\.jpg"
    if not isinstance(image, str) or not re.fullmatch(image_pattern, image):
        image = None
    elif "".join(urlsplit(image).path.split("/")[3:-1]).zfill(14) != code.zfill(14):
        image = None
    return {
        "barcode": code, "name": original or vi, "name_vi": vi, "brand": text(row.get("brands")),
        "category": category, "description": text(row.get("generic_name_vi"), 600),
        "package": text(row.get("quantity"), 80), "unit": text(row.get("product_quantity_unit"), 24),
        "image_url": image, "source_url": f"{OFF}/product/{code}", "content_hash": stable_hash(row),
    }


def public_price(row):
    location = row.get("location")
    return {key: row.get(key) for key in ("id", "type", "product_code", "price", "price_without_discount",
                                          "currency", "date", "duplicate_of", "price_per")} | {
        "market": location.get("osm_address_country_code") if isinstance(location, dict) else None
    }


def parse_price(row):
    code = barcode(row["product_code"])
    if (not code or not isinstance(row["id"], int) or row["id"] <= 0 or row["type"] != "PRODUCT"
            or row["currency"] != "VND" or row["market"] != "VN" or row["duplicate_of"] is not None
            or row["price_per"] not in (None, "UNIT")):
        return None
    try:
        amount = Decimal(str(row["price"]))
        original = Decimal(str(row["price_without_discount"])) if row["price_without_discount"] is not None else None
        observed_on = date.fromisoformat(row["date"])
        if not 0 < amount < 10**13 or amount != amount.to_integral_value() or observed_on > date.today():
            return None
        if original is not None and (not amount <= original < 10**13 or original != original.to_integral_value()):
            original = None
    except (InvalidOperation, TypeError, ValueError):
        return None
    return (row["id"], code, amount, original, observed_on, f"{PRICES}/api/v1/prices/{row['id']}")


class Collector:
    def __init__(self, db, run_id, client, selection='both', automation=False):
        self.db, self.run_id, self.client = db, run_id, client
        self.selection, self.automation = selection, automation
        self.last_request = 0.0

    def fetch(self, source, endpoint, params):
        host, paths = {
            "off": (OFF, {"/api/v2/search"}),
            "prices": (PRICES, {"/api/v1/prices"}),
        }[source]
        # Product lookup is built only from checked GTINs, never from API-supplied URLs.
        is_product = source == "off" and re.fullmatch(r"/api/v2/product/[0-9]{8,14}", endpoint)
        if endpoint not in paths and not is_product:
            raise CollectionError("endpoint_forbidden")
        for attempt in range(3):
            time.sleep(max(0, RATE_SECONDS - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            self.db.execute("UPDATE open_catalog.crawl_runs SET requests = requests + 1 WHERE id = %s", (self.run_id,))
            retry_after = None
            try:
                with self.client.stream("GET", host + endpoint, params=params) as response:
                    status = response.status_code
                    if self.automation:
                        from retailops.catalog.automation import event
                        event(self.db, self.run_id, 'request', f'{source} {endpoint}; attempt={attempt + 1}; HTTP {status}')
                    if status in (429, 502, 503, 504):
                        retry_after = response.headers.get("Retry-After")
                    elif status != 200:
                        raise CollectionError(f"{source}_http_{status}")
                    else:
                        if "application/json" not in response.headers.get("Content-Type", ""):
                            raise CollectionError(f"{source}_content_type")
                        raw = bytearray()
                        for chunk in response.iter_bytes(chunk_size=32768):
                            raw.extend(chunk)
                            if len(raw) > MAX_BYTES:
                                raise CollectionError(f"{source}_response_too_large")
                        try:
                            payload = json.loads(raw)
                        except ValueError as exc:
                            raise CollectionError(f"{source}_invalid_json") from exc
                        if not isinstance(payload, dict):
                            raise CollectionError(f"{source}_schema")
                        return payload
            except httpx.TransportError:
                pass
            if retry_after and (not retry_after.isdecimal() or int(retry_after) > 60):
                raise CollectionError(f"{source}_retry_after")
            if attempt < 2:
                time.sleep(max(2**attempt, int(retry_after or 0)))
        raise CollectionError(f"{source}_retry_exhausted")

    def save_raw(self, source, page, rows):
        self.db.execute("""
            INSERT INTO open_catalog.raw_pages(run_id, source, page, content_hash, payload)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, (self.run_id, source, page, stable_hash(rows), Jsonb(rows)))

    def save_products(self, page, rows, checkpoint):
        clean = [{key: row[key] for key in PRODUCT_FIELDS if key in row} for row in rows if isinstance(row, dict)]
        with self.db.transaction():
            self.save_raw("off", page, clean)
            rejected = duplicates = 0
            for row in clean:
                item = normalize(row)
                if not item:
                    rejected += 1
                    continue
                result = self.db.execute("""
                    INSERT INTO open_catalog.product_sources
                        (run_id, barcode, source_id, name, name_vi, brand, category, description, package, unit,
                         image_url, source_url, content_hash)
                    VALUES (%(run_id)s,%(barcode)s,'off',%(name)s,%(name_vi)s,%(brand)s,%(category)s,%(description)s,
                            %(package)s,%(unit)s,%(image_url)s,%(source_url)s,%(content_hash)s)
                    ON CONFLICT DO NOTHING
                """, {"run_id": self.run_id, **item})
                duplicates += not result.rowcount
            self.db.execute("""
                UPDATE open_catalog.data_quality_results SET received = received + %s,
                    rejected = rejected + %s, duplicates = duplicates + %s WHERE run_id = %s
            """, (len(rows), rejected + len(rows) - len(clean), duplicates, self.run_id))
            self.db.execute("UPDATE open_catalog.crawl_runs SET next_page = %s WHERE id = %s", (checkpoint, self.run_id))

    def collect(self, start):
        selection = self.db.execute("""SELECT payload FROM open_catalog.raw_pages
            WHERE run_id=%s AND source='off' AND page='selection'""", (self.run_id,)).fetchone()
        if selection:
            return self.collect_targets(selection['payload']['barcodes'])
        for page in range(start, PAGES + 1) if self.selection != 'prices' else ():
            payload = self.fetch("off", "/api/v2/search", {"countries_tags": "vietnam", "page_size": PAGE_SIZE,
                                                          "page": page, "fields": ",".join(PRODUCT_FIELDS)})
            rows = payload.get("products")
            if not isinstance(rows, list) or payload.get("page") not in (page, str(page)):
                raise CollectionError("off_search_schema")
            self.save_products(str(page), rows, page + 1 if rows else PAGES + 1)
            if not rows:
                break

        rows = self.collect_price_pages() if self.selection != 'off' else []
        # Enrich exact VND matches absent from the Vietnam-tagged food search.
        for code in dict.fromkeys(parsed[1] for row in rows if (parsed := parse_price(row)) is not None):
            saved = self.db.execute("""
                SELECT 1 FROM open_catalog.product_sources WHERE run_id = %s AND barcode = %s
                UNION ALL SELECT 1 FROM open_catalog.raw_pages WHERE run_id = %s AND source='off' AND page=%s
            """, (self.run_id, code, self.run_id, code)).fetchone()
            if saved:
                continue
            try:
                result = self.fetch("off", f"/api/v2/product/{code}", {"fields": ",".join(PRODUCT_FIELDS)})
            except CollectionError as error:
                if str(error) != "off_http_404":
                    raise
                result = {}
            product = result.get("product")
            found = [product] if isinstance(product, dict) and product.get("code") == code else []
            self.save_products(code, found, PAGES + 1)

        self.finish(rows)

    def collect_targets(self, codes):
        """Exact-GTIN bulk lookup using the same fetch, checkpoints and proposal queue."""
        if self.selection == 'vn':
            return self.collect_vn_targets(codes)
        for index in range(0, len(codes), PAGE_SIZE):
            group = codes[index:index + PAGE_SIZE]
            key = 'gtins:' + stable_hash(group)
            if self.db.execute("SELECT 1 FROM open_catalog.raw_pages WHERE run_id=%s AND source='off' AND page=%s",
                               (self.run_id, key)).fetchone():
                continue
            payload = self.fetch('off', '/api/v2/search', {'code': ','.join(group), 'page_size': len(group),
                                                         'fields': ','.join(PRODUCT_FIELDS)})
            rows = payload.get('products')
            if not isinstance(rows, list) or any(not isinstance(row, dict) or row.get('code') not in group for row in rows):
                raise CollectionError('off_target_identity_mismatch')
            if len({row['code'] for row in rows}) != len(rows):
                raise CollectionError('off_target_duplicate_gtin')
            self.save_products(key, rows, index // PAGE_SIZE + 2)
        # Exact metadata lookup never invents prices. In the explicit LIVE
        # `both` mode, retain the same GTIN scope while adding only exact
        # VND/VN observations from the documented Open Prices pages.
        rows = self.collect_price_pages() if self.selection == 'both' else []
        self.finish(rows)

    def collect_vn_targets(self, codes):
        """Master's existing job/checkpoint/review path for Vietnamese retailer facts."""
        try:
            policy, robots_hash = vn_retail.robots(self.client)
        except httpx.TransportError as error:
            raise CollectionError('vn_robots_transport') from error
        self.db.execute('UPDATE open_catalog.crawl_runs SET requests=requests+1 WHERE id=%s', (self.run_id,))
        rows = []
        unqualified = 0
        for code in codes:
            source = self.db.execute('''SELECT * FROM open_catalog.product_sources
                WHERE barcode=%s ORDER BY collected_at DESC LIMIT 1''', (code,)).fetchone()
            if source:
                self.db.execute('''INSERT INTO open_catalog.product_sources
                    (run_id,barcode,source_id,name,name_vi,brand,category,description,package,unit,
                     image_url,source_url,content_hash,collected_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                    (self.run_id,code,source['source_id'],source['name'],source['name_vi'],source['brand'],
                     source['category'],source['description'],source['package'],source['unit'],
                     source['image_url'],source['source_url'],source['content_hash'],source['collected_at']))
            saved = self.db.execute("""SELECT payload FROM open_catalog.raw_pages
                WHERE run_id=%s AND source='genshai' AND page=%s""", (self.run_id,code)).fetchone()
            if saved:
                observation = saved['payload']
            else:
                time.sleep(max(0, 0.6 - (time.monotonic() - self.last_request)))
                self.last_request = time.monotonic()
                self.db.execute('UPDATE open_catalog.crawl_runs SET requests=requests+1 WHERE id=%s', (self.run_id,))
                try:
                    observation = vn_retail.product(self.client, code, policy)
                except httpx.TransportError as error:
                    raise CollectionError('vn_product_transport') from error
                observation['robots_sha256'] = robots_hash
                self.save_raw('genshai', code, observation)
            if observation['status'] != 'candidate':
                continue
            if not source:
                unqualified += 1
                continue
            live = self.db.execute('''SELECT r.package,b.name AS brand FROM retail.products p
                JOIN retail.revisions r ON r.product_id=p.id AND r.version=p.published_version
                LEFT JOIN retail.brands b ON b.id=r.brand_id WHERE p.barcode=%s AND p.active''', (code,)).fetchone()
            if not live or code == '6940188813181':
                unqualified += 1
                continue
            unit = vn_retail.quantity(live['package'])
            source_unit = observation['package_in_title']
            brand = re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD', live['brand'] or '').lower())
            identity = re.sub(r'[^a-z0-9]', '', unicodedata.normalize('NFKD',
                              observation['title'] + ' ' + observation['brand']).lower())
            if not source_unit or (unit and tuple(source_unit) != unit) or not brand or brand not in identity:
                unqualified += 1
                continue
            price_id = int.from_bytes(hashlib.sha256(code.encode()).digest()[:8], 'big') & ((1 << 63) - 1)
            observed_on = date.fromisoformat(observation['fetched_at'][:10])
            rows.append((price_id,code,Decimal(observation['reference_vnd']),None,observed_on,observation['url']))
        self.finish(rows)
        self.db.execute('UPDATE open_catalog.data_quality_results SET unqualified_prices=%s WHERE run_id=%s',
                        (unqualified, self.run_id))

    def collect_price_pages(self):
        rows = []
        for page in range(1, 6):
            saved = self.db.execute("""
                SELECT payload FROM open_catalog.raw_pages WHERE run_id=%s AND source='prices' AND page=%s
            """, (self.run_id, str(page))).fetchone()
            if saved:
                batch = saved["payload"]
            else:
                raw = self.fetch("prices", "/api/v1/prices", {"currency": "VND", "size": 50, "page": page})
                if not isinstance(raw.get("items"), list) or not isinstance(raw.get("pages"), int):
                    raise CollectionError("prices_schema")
                if not 0 <= raw["pages"] <= 5:
                    raise CollectionError("prices_page_limit")
                batch = {"pages": raw["pages"], "items": [public_price(row) for row in raw["items"]
                                                           if isinstance(row, dict)]}
                self.save_raw("prices", str(page), batch)
            rows.extend(batch["items"])
            if page >= batch["pages"]:
                break
        return rows

    def finish(self, rows):
        with self.db.transaction():
            matched = unmatched = rejected = 0
            for row in rows:
                parsed = row if self.selection == 'vn' else parse_price(row)
                if parsed is None:
                    rejected += 1
                    continue
                self.db.execute("""
                    INSERT INTO open_catalog.price_observations
                    (run_id, source_price_id, barcode, amount, original_amount, currency, observed_on, market, source_url)
                    SELECT %s, %s, %s, %s, %s, 'VND', %s, 'VN', %s WHERE EXISTS (
                        SELECT 1 FROM open_catalog.product_sources WHERE run_id=%s AND barcode=%s
                    ) ON CONFLICT DO NOTHING
                """, (self.run_id, *parsed, self.run_id, parsed[1]))
                exists = self.db.execute('SELECT 1 FROM open_catalog.price_observations WHERE run_id=%s AND source_price_id=%s',
                                         (self.run_id, parsed[0])).fetchone()
                matched += bool(exists)
                unmatched += not exists
            matched = self.db.execute('SELECT count(*) AS n FROM open_catalog.price_observations WHERE run_id=%s',
                                      (self.run_id,)).fetchone()['n']
            self.db.execute("""
                UPDATE open_catalog.data_quality_results q SET captured_prices=%s, unmatched_prices=%s,
                    unqualified_prices=%s, new_products=counts.new, changed_products=counts.changed
                FROM (
                    SELECT count(*) FILTER (WHERE old.barcode IS NULL) AS new,
                           count(*) FILTER (WHERE old.content_hash <> p.content_hash) AS changed
                    FROM open_catalog.product_sources p
                    LEFT JOIN open_catalog.publication pub ON pub.singleton
                    LEFT JOIN open_catalog.product_sources old ON old.run_id=pub.run_id AND old.barcode=p.barcode
                    WHERE p.run_id=%s
                ) AS counts WHERE q.run_id=%s
            """, (matched, unmatched, rejected, self.run_id, self.run_id))
            if not self.automation:
                self.db.execute("""
                    UPDATE open_catalog.crawl_runs SET state='ready', finished_at=now(), error=NULL WHERE id=%s
                """, (self.run_id,))
        if self.automation:
            from retailops.catalog.automation import prepare, event
            prepare(self.db, self.run_id, self.client)
            with self.db.transaction():
                self.db.execute("UPDATE open_catalog.crawl_runs SET state='ready',finished_at=now(),error=NULL WHERE id=%s", (self.run_id,))
                event(self.db, self.run_id, 'ready', 'Staging hoàn tất; chờ quản lý duyệt từng digest')


def process():
    context = database()
    db = next(context)
    try:
        if not db.execute("SELECT pg_try_advisory_lock(%s) AS locked", (JOB_LOCK,)).fetchone()["locked"]:
            return
        run = db.execute("""
            UPDATE open_catalog.crawl_runs SET state='running'
            WHERE state IN ('queued', 'running') RETURNING id, next_page, source_selection, automation
        """).fetchone()
        if not run:
            return
        db.execute("INSERT INTO open_catalog.data_quality_results(run_id) VALUES (%s) ON CONFLICT DO NOTHING", (run["id"],))
        try:
            with httpx.Client(timeout=8, trust_env=False, follow_redirects=False,
                              headers={"User-Agent": "RetailOpsAI/0.4.1 (https://github.com/taiiswibu/retailops-ai)",
                                       "Accept": "application/json"}) as client:
                Collector(db, run["id"], client, run['source_selection'], run['automation']).collect(run["next_page"])
        except (CollectionError, ValueError, TypeError, KeyError) as error:
            message = str(error) if isinstance(error, CollectionError) else f'validation_{type(error).__name__}'
            db.execute("UPDATE open_catalog.crawl_runs SET state='failed', error=%s, finished_at=now() WHERE id=%s",
                       (message, run["id"]))
            if run['automation']:
                from retailops.catalog.automation import event
                event(db, run['id'], 'failed', message)
    finally:
        context.close()


async def worker(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(process)
        except psycopg.Error as error:
            logger.warning("Catalog job database unavailable (%s)", error.sqlstate or type(error).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=3)
        except TimeoutError:
            pass
