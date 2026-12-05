CREATE SCHEMA IF NOT EXISTS open_catalog;
CREATE TABLE IF NOT EXISTS open_catalog.data_sources (
    id text PRIMARY KEY, name text NOT NULL, url text NOT NULL, license text NOT NULL
);
INSERT INTO open_catalog.data_sources VALUES
    ('off','Open Food Facts','https://world.openfoodfacts.org','ODbL-1.0'),
    ('prices','Open Prices','https://prices.openfoodfacts.org','ODbL-1.0')
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS open_catalog.crawl_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued','running','failed','ready','published')),
    created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
    actor text NOT NULL, next_page integer NOT NULL DEFAULT 1, requests integer NOT NULL DEFAULT 0,
    error text, published_at timestamptz, published_by text
);
ALTER TABLE open_catalog.crawl_runs ADD COLUMN IF NOT EXISTS reviewed_count integer;
ALTER TABLE open_catalog.crawl_runs ADD COLUMN IF NOT EXISTS review_note text;
CREATE UNIQUE INDEX IF NOT EXISTS open_catalog_one_job ON open_catalog.crawl_runs((true))
WHERE state IN ('queued','running');

CREATE TABLE IF NOT EXISTS open_catalog.raw_pages (
    run_id uuid NOT NULL REFERENCES open_catalog.crawl_runs,
    source text NOT NULL REFERENCES open_catalog.data_sources,
    page text NOT NULL, fetched_at timestamptz NOT NULL DEFAULT now(),
    content_hash text NOT NULL, payload jsonb NOT NULL,
    PRIMARY KEY (run_id, source, page)
);
CREATE TABLE IF NOT EXISTS open_catalog.product_sources (
    run_id uuid NOT NULL REFERENCES open_catalog.crawl_runs,
    barcode text NOT NULL, source_id text NOT NULL REFERENCES open_catalog.data_sources,
    name text NOT NULL, name_vi text, brand text, category text, description text, package text, unit text,
    image_url text, source_url text NOT NULL, content_hash text NOT NULL,
    collected_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, barcode),
    CHECK (barcode ~ '^[0-9]{8,14}$')
);
CREATE TABLE IF NOT EXISTS open_catalog.price_observations (
    run_id uuid NOT NULL REFERENCES open_catalog.crawl_runs, source_price_id bigint NOT NULL,
    barcode text NOT NULL, amount numeric(13,0) NOT NULL CHECK (amount > 0),
    original_amount numeric(13,0), currency text NOT NULL CHECK (currency = 'VND'),
    observed_on date NOT NULL, market text NOT NULL CHECK (market = 'VN'), source_url text NOT NULL,
    PRIMARY KEY (run_id, source_price_id),
    FOREIGN KEY (run_id, barcode) REFERENCES open_catalog.product_sources
);
CREATE INDEX IF NOT EXISTS open_catalog_price_lookup
ON open_catalog.price_observations (run_id, barcode, observed_on DESC, source_price_id DESC);

CREATE TABLE IF NOT EXISTS open_catalog.data_quality_results (
    run_id uuid PRIMARY KEY REFERENCES open_catalog.crawl_runs,
    received integer NOT NULL DEFAULT 0, rejected integer NOT NULL DEFAULT 0,
    duplicates integer NOT NULL DEFAULT 0, captured_prices integer NOT NULL DEFAULT 0,
    unmatched_prices integer NOT NULL DEFAULT 0, unqualified_prices integer NOT NULL DEFAULT 0,
    new_products integer NOT NULL DEFAULT 0, changed_products integer NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS open_catalog.publication (
    singleton boolean PRIMARY KEY CHECK (singleton),
    run_id uuid REFERENCES open_catalog.crawl_runs,
    changed_by text NOT NULL, changed_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE sandbox.orders ADD COLUMN IF NOT EXISTS total_vnd numeric(16,0) CHECK (total_vnd > 0);
ALTER TABLE sandbox.orders ALTER COLUMN total_gbp DROP NOT NULL;
ALTER TABLE sandbox.order_items ADD COLUMN IF NOT EXISTS price_vnd numeric(13,0) CHECK (price_vnd > 0);
ALTER TABLE sandbox.order_items ALTER COLUMN price_gbp DROP NOT NULL;
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sandbox_order_currency_exclusive'
                   AND conrelid = 'sandbox.orders'::regclass) THEN
        ALTER TABLE sandbox.orders ADD CONSTRAINT sandbox_order_currency_exclusive
            CHECK ((total_gbp IS NULL) <> (total_vnd IS NULL));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'sandbox_item_currency_exclusive'
                   AND conrelid = 'sandbox.order_items'::regclass) THEN
        ALTER TABLE sandbox.order_items ADD CONSTRAINT sandbox_item_currency_exclusive
            CHECK ((price_gbp IS NULL) <> (price_vnd IS NULL));
    END IF;
END $$;
