-- Personalization is opt-in; deleting settings removes all personal references.
CREATE TABLE IF NOT EXISTS retail.shopping_memory_settings (
    customer_id uuid PRIMARY KEY REFERENCES retail.customers(id) ON DELETE CASCADE,
    enabled_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS retail.shopping_preferences (
    customer_id uuid NOT NULL REFERENCES retail.shopping_memory_settings(customer_id) ON DELETE CASCADE,
    product_id uuid NOT NULL REFERENCES retail.products(id) ON DELETE CASCADE,
    saved_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (customer_id, product_id)
);
CREATE INDEX IF NOT EXISTS shopping_preferences_recent
    ON retail.shopping_preferences(customer_id, saved_at DESC, product_id);
-- Shared public catalog embeddings, never account or chat embeddings.
-- real[] works on the existing PostgreSQL image; pgvector is an optional search engine.
CREATE TABLE IF NOT EXISTS retail.shopping_product_embeddings (
    product_id uuid PRIMARY KEY REFERENCES retail.products(id) ON DELETE CASCADE,
    model_key text NOT NULL,
    content_hash text NOT NULL CHECK (length(content_hash)=64),
    embedding real[] NOT NULL CHECK (array_ndims(embedding)=1 AND array_lower(embedding,1)=1
        AND cardinality(embedding)=384 AND array_position(embedding,NULL::real) IS NULL),
    updated_at timestamptz NOT NULL DEFAULT now()
);
