CREATE TABLE IF NOT EXISTS retail.shopping_conversation_preferences (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id uuid NOT NULL REFERENCES retail.shopping_memory_settings(customer_id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('topic', 'product', 'category', 'brand', 'budget')),
    subject text NOT NULL,
    max_vnd bigint CHECK (max_vnd BETWEEN 0 AND 9999999999),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (customer_id, kind, subject),
    CHECK ((kind = 'budget' AND subject = '' AND max_vnd IS NOT NULL)
        OR (kind = 'topic' AND subject = 'oolong')
        OR (kind IN ('product', 'category', 'brand')
            AND subject ~ '^[0-9a-f]{8}-([0-9a-f]{4}-){3}[0-9a-f]{12}$'))
);
