CREATE SCHEMA IF NOT EXISTS sandbox;

CREATE TABLE IF NOT EXISTS sandbox.products (
    sku text PRIMARY KEY,
    description text NOT NULL,
    price_gbp numeric(10,2) NOT NULL CHECK (price_gbp > 0),
    source_sha256 char(64) NOT NULL,
    source_sheet text NOT NULL,
    source_row integer NOT NULL,
    observed_on date NOT NULL,
    search tsvector GENERATED ALWAYS AS (to_tsvector('english', description)) STORED,
    FOREIGN KEY (source_sha256, source_sheet, source_row)
        REFERENCES historical.transaction_lines (source_sha256, source_sheet, source_row)
);
CREATE INDEX IF NOT EXISTS sandbox_products_search ON sandbox.products USING gin(search);

CREATE TABLE IF NOT EXISTS sandbox.customers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text UNIQUE NOT NULL,
    password_salt bytea NOT NULL,
    password_hash bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS sandbox.sessions (
    token_hash bytea PRIMARY KEY,
    customer_id uuid NOT NULL REFERENCES sandbox.customers(id),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS sandbox_sessions_expiry ON sandbox.sessions(expires_at);
CREATE TABLE IF NOT EXISTS sandbox.rate_limits (
    bucket text PRIMARY KEY,
    window_start timestamptz NOT NULL,
    attempts integer NOT NULL
);

CREATE TABLE IF NOT EXISTS sandbox.orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id uuid NOT NULL REFERENCES sandbox.customers(id),
    checkout_key uuid NOT NULL,
    cart_hash text NOT NULL,
    status text NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending','confirmed','processing','completed','cancelled')),
    total_gbp numeric(14,2) NOT NULL CHECK (total_gbp > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (customer_id, checkout_key)
);
CREATE INDEX IF NOT EXISTS sandbox_orders_created ON sandbox.orders(created_at DESC, id);
CREATE TABLE IF NOT EXISTS sandbox.order_items (
    order_id uuid NOT NULL REFERENCES sandbox.orders(id),
    sku text NOT NULL,
    description text NOT NULL,
    price_gbp numeric(10,2) NOT NULL CHECK (price_gbp > 0),
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    PRIMARY KEY (order_id, sku)
);
CREATE TABLE IF NOT EXISTS sandbox.order_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id uuid NOT NULL REFERENCES sandbox.orders(id),
    event_type text NOT NULL CHECK (event_type IN ('order.created','order.status_changed')),
    previous_status text,
    status text NOT NULL,
    actor text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz
);
CREATE INDEX IF NOT EXISTS sandbox_events_order ON sandbox.order_events(order_id, created_at);
CREATE TABLE IF NOT EXISTS sandbox.order_outbox (
    event_id uuid PRIMARY KEY REFERENCES sandbox.order_events(id),
    attempts integer NOT NULL DEFAULT 0,
    next_attempt_at timestamptz NOT NULL DEFAULT now(),
    last_error text
);
CREATE INDEX IF NOT EXISTS sandbox_outbox_due ON sandbox.order_outbox(next_attempt_at);

CREATE TABLE IF NOT EXISTS sandbox.support_tickets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id uuid NOT NULL REFERENCES sandbox.customers(id),
    message text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz
);
CREATE INDEX IF NOT EXISTS sandbox_tickets_customer ON sandbox.support_tickets(customer_id, created_at);
CREATE TABLE IF NOT EXISTS sandbox.knowledge_documents (
    id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    title text NOT NULL,
    source text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id, version)
);
CREATE TABLE IF NOT EXISTS sandbox.knowledge_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id text NOT NULL,
    version integer NOT NULL,
    section integer NOT NULL,
    content text NOT NULL,
    keywords text NOT NULL,
    search tsvector GENERATED ALWAYS AS (to_tsvector('simple', keywords || ' ' || content)) STORED,
    FOREIGN KEY (document_id, version) REFERENCES sandbox.knowledge_documents(id, version),
    UNIQUE (document_id, version, section)
);
CREATE INDEX IF NOT EXISTS sandbox_chunks_search ON sandbox.knowledge_chunks USING gin(search);
