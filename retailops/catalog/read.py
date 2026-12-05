PRODUCT = """
    'OFF-' || p.barcode AS sku, coalesce(p.name_vi, p.name) AS description,
    p.name AS original_name, p.name_vi, p.barcode, p.brand, p.category, p.description AS product_description,
    p.package, p.unit, p.image_url, p.source_url, p.collected_at, p.content_hash,
    'Open Food Facts' AS source_name, 'ODbL-1.0' AS data_license,
    'CC BY-SA' AS image_license, price.amount::text AS price_amount, price.original_amount::text AS original_amount,
    price.currency, price.observed_on AS price_observed_on, price.source_url AS price_source_url,
    coalesce(price.observed_on >= (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date - 90, false) AS orderable
"""

PRICE = """
    LEFT JOIN LATERAL (
        SELECT amount, original_amount, currency, observed_on, source_url
        FROM open_catalog.price_observations WHERE run_id = p.run_id AND barcode = p.barcode
        ORDER BY observed_on DESC, source_price_id DESC LIMIT 1
    ) price ON true
"""


def active_run(db):
    row = db.execute("SELECT run_id FROM open_catalog.publication WHERE singleton").fetchone()
    return row["run_id"] if row else None


def products(db, run_id, query="", maximum=None, limit=24, offset=0, category="", brand="", skus=None):
    return db.execute(f"""
        SELECT {PRODUCT} FROM open_catalog.product_sources p {PRICE}
        WHERE p.run_id = %(run)s
          AND (%(skus)s::text[] IS NULL OR ('OFF-' || p.barcode) = ANY(%(skus)s))
          AND (%(q)s = '' OR p.barcode = %(q)s OR ('OFF-' || p.barcode) = upper(%(q)s)
               OR to_tsvector('simple', concat_ws(' ', p.name, p.name_vi, p.brand, p.category, p.package))
                  @@ plainto_tsquery('simple', %(q)s))
          AND (%(maximum)s::numeric IS NULL OR
               (price.amount <= %(maximum)s AND price.observed_on >= (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date - 90))
          AND (%(category)s = '' OR p.category = %(category)s)
          AND (%(brand)s = '' OR p.brand = %(brand)s)
        ORDER BY (price.amount IS NOT NULL) DESC, (p.image_url IS NOT NULL) DESC,
                 (p.name_vi IS NOT NULL) DESC, p.barcode LIMIT %(limit)s OFFSET %(offset)s
    """, {"run": run_id, "q": query.strip(), "maximum": maximum, "limit": limit, "offset": offset,
          "category": category, "brand": brand, "skus": skus}).fetchall()


def facets(db, run_id):
    return db.execute("""
        SELECT array_agg(DISTINCT category ORDER BY category) FILTER (WHERE category IS NOT NULL) AS categories,
               array_agg(DISTINCT brand ORDER BY brand) FILTER (WHERE brand IS NOT NULL) AS brands
        FROM open_catalog.product_sources WHERE run_id=%s
    """, (run_id,)).fetchone()


def history(db, code):
    return db.execute("""
        SELECT * FROM (
            SELECT DISTINCT ON (p.source_price_id) p.amount::text AS amount,
                   p.original_amount::text AS original_amount,
                   p.currency, p.observed_on, p.market, p.source_url, p.source_price_id
            FROM open_catalog.price_observations p JOIN open_catalog.crawl_runs r ON r.id=p.run_id
            WHERE p.barcode=%s AND r.state='published'
            ORDER BY p.source_price_id, r.published_at DESC
        ) observations ORDER BY observed_on DESC, source_price_id DESC LIMIT 100
    """, (code,)).fetchall()
