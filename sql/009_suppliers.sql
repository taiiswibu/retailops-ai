CREATE TABLE IF NOT EXISTS retail.suppliers (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text UNIQUE NOT NULL,
 name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 240),
 contact text NOT NULL DEFAULT '', address text NOT NULL DEFAULT '', tax_code text NOT NULL DEFAULT '',
 website text, terms text NOT NULL DEFAULT '', active boolean NOT NULL DEFAULT true,
 version integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS retail_supplier_active ON retail.suppliers(active,code);
CREATE TABLE IF NOT EXISTS retail.supplier_products (
 supplier_id uuid NOT NULL REFERENCES retail.suppliers,
 product_id uuid NOT NULL REFERENCES retail.products,
 evidence text NOT NULL CHECK(length(trim(evidence))>0), actor text NOT NULL,
 confirmed_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(supplier_id,product_id)
);
