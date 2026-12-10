CREATE SCHEMA IF NOT EXISTS retail;

CREATE TABLE IF NOT EXISTS retail.categories (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_id uuid REFERENCES retail.categories,
    name text NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 120),
    UNIQUE NULLS NOT DISTINCT (parent_id, name)
);
CREATE TABLE IF NOT EXISTS retail.brands (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS retail.sources (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL, url text NOT NULL, license text NOT NULL, evidence text NOT NULL,
    UNIQUE (name, url, license, evidence)
);
CREATE TABLE IF NOT EXISTS retail.products (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), sku text UNIQUE NOT NULL,
    barcode text UNIQUE, current_version integer NOT NULL DEFAULT 1,
    published_version integer, active boolean NOT NULL DEFAULT true,
    CHECK (published_version <= current_version)
);
CREATE TABLE IF NOT EXISTS retail.revisions (
    product_id uuid NOT NULL REFERENCES retail.products,
    version integer NOT NULL, name text NOT NULL, name_vi text,
    brand_id uuid REFERENCES retail.brands, category_id uuid REFERENCES retail.categories,
    package text, description text, image_url text, image_checked_at timestamptz,
    source_id uuid NOT NULL REFERENCES retail.sources, source_item_url text,
    observed_at timestamptz NOT NULL DEFAULT now(), price_observed_on date,
    reference_vnd bigint CHECK (reference_vnd > 0),
    reference_url text, created_at timestamptz NOT NULL DEFAULT now(),
    actor text NOT NULL,
    PRIMARY KEY (product_id, version)
);
CREATE INDEX IF NOT EXISTS retail_revision_facets ON retail.revisions(category_id, brand_id);
CREATE TABLE IF NOT EXISTS retail.sale_prices (
    product_id uuid NOT NULL, version integer NOT NULL, id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    amount_vnd bigint NOT NULL CHECK (amount_vnd BETWEEN 1 AND 9999999999),
    evidence text NOT NULL, actor text NOT NULL, approved_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (product_id, version) REFERENCES retail.revisions
);
CREATE INDEX IF NOT EXISTS retail_price_lookup ON retail.sale_prices(product_id,version,approved_at DESC,id DESC);
CREATE TABLE IF NOT EXISTS retail.catalog_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, product_id uuid REFERENCES retail.products,
    action text NOT NULL, version integer, actor text NOT NULL, detail text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS retail.customers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), email text UNIQUE NOT NULL,
    password_salt bytea NOT NULL, password_hash bytea NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS retail.sessions (
    token_hash bytea PRIMARY KEY, customer_id uuid NOT NULL REFERENCES retail.customers,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS retail_session_expiry ON retail.sessions(expires_at);
CREATE TABLE IF NOT EXISTS retail.rate_limits (
    bucket text PRIMARY KEY, window_start timestamptz NOT NULL, attempts integer NOT NULL
);
CREATE TABLE IF NOT EXISTS retail.orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), customer_id uuid NOT NULL REFERENCES retail.customers,
    checkout_key uuid NOT NULL, fingerprint text NOT NULL, total_vnd bigint NOT NULL CHECK (total_vnd > 0),
    status text NOT NULL DEFAULT 'reserved' CHECK (status IN ('reserved','cancelled')),
    created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(customer_id,checkout_key)
);
CREATE TABLE IF NOT EXISTS retail.order_items (
    order_id uuid NOT NULL REFERENCES retail.orders, product_id uuid NOT NULL REFERENCES retail.products,
    sku text NOT NULL, name text NOT NULL, price_vnd bigint NOT NULL CHECK (price_vnd > 0),
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99), PRIMARY KEY(order_id,product_id)
);
CREATE TABLE IF NOT EXISTS retail.stock_movements (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, product_id uuid NOT NULL REFERENCES retail.products,
    kind text NOT NULL CHECK (kind IN ('receipt','reserve','release')),
    quantity integer NOT NULL, evidence text NOT NULL, actor text NOT NULL,
    order_id uuid REFERENCES retail.orders, created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((kind='reserve' AND quantity<0) OR (kind IN ('receipt','release') AND quantity>0)),
    CHECK ((kind='receipt' AND order_id IS NULL) OR (kind<>'receipt' AND order_id IS NOT NULL)),
    UNIQUE(product_id, kind, evidence)
);
CREATE INDEX IF NOT EXISTS retail_stock_lookup ON retail.stock_movements(product_id);
CREATE TABLE IF NOT EXISTS retail.reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), content text NOT NULL, generated_by text NOT NULL,
    approved_by text, delivery_digest text,
    state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','approved','sending','sent','failed','unknown')),
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE retail.reports ADD COLUMN IF NOT EXISTS delivery_mode text;
ALTER TABLE retail.reports ADD COLUMN IF NOT EXISTS message_id text;
