-- Additive and repeatable. Existing orders remain legacy/unspecified, never assumed COD.
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS payment_method text NOT NULL DEFAULT 'unspecified'
 CHECK (payment_method IN ('unspecified','cod','vnpay'));
CREATE TABLE IF NOT EXISTS retail.payment_attempts (
 id uuid PRIMARY KEY, order_id uuid NOT NULL UNIQUE REFERENCES retail.orders,
 amount_vnd bigint NOT NULL CHECK (amount_vnd>0), merchant text NOT NULL,
 environment text NOT NULL CHECK (environment IN ('DEMO','LIVE')),
 created_code text NOT NULL, expires_at timestamptz NOT NULL, payment_url text NOT NULL,
 state text NOT NULL DEFAULT 'pending' CHECK (state IN ('pending','failed','paid')),
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS retail.payment_receipts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), order_id uuid NOT NULL UNIQUE REFERENCES retail.orders,
 request_key uuid NOT NULL UNIQUE, method text NOT NULL CHECK (method IN ('cod','vnpay')),
 amount_vnd bigint NOT NULL CHECK (amount_vnd>0), reference text NOT NULL,
 actor text NOT NULL, evidence text NOT NULL, order_version integer NOT NULL,
 review_required boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(method,reference)
);
CREATE TABLE IF NOT EXISTS retail.payment_checks (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, order_id uuid NOT NULL REFERENCES retail.orders,
 source text NOT NULL, result text NOT NULL, actor text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION retail.payment_review_when_closed() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.order_state IS DISTINCT FROM NEW.order_state AND NEW.order_state IN ('cancelled','expired') THEN
  UPDATE retail.payment_receipts SET review_required=true WHERE order_id=NEW.id;
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS payment_review_when_closed ON retail.orders;
CREATE TRIGGER payment_review_when_closed AFTER UPDATE ON retail.orders
 FOR EACH ROW EXECUTE FUNCTION retail.payment_review_when_closed();
