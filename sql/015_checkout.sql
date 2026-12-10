CREATE TABLE IF NOT EXISTS retail.addresses (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), customer_id uuid NOT NULL REFERENCES retail.customers,
 recipient text NOT NULL, phone text NOT NULL, address_line text NOT NULL, locality text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS recipient jsonb;
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS fulfillment text NOT NULL DEFAULT 'pickup' CHECK (fulfillment IN ('pickup','delivery'));
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS order_state text NOT NULL DEFAULT 'held' CHECK (order_state IN ('held','pending_payment','confirmed','preparing','shipping','completed','cancelled','expired'));
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS payment_state text NOT NULL DEFAULT 'unpaid' CHECK (payment_state IN ('unpaid','pending','paid','failed','refunded'));
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS shipping_state text NOT NULL DEFAULT 'not_started' CHECK (shipping_state IN ('not_started','preparing','in_transit','delivered','cancelled'));
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS managed boolean NOT NULL DEFAULT false;
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS shipping_fee_vnd bigint CHECK (shipping_fee_vnd>=0 AND shipping_fee_vnd<=9999999999);
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS fee_accepted boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS retail.order_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, order_id uuid NOT NULL REFERENCES retail.orders,
 state text NOT NULL, actor text NOT NULL, evidence text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION retail.checkout_hold_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.status IS DISTINCT FROM NEW.status AND NEW.status IN ('cancelled','expired') THEN
  NEW.order_state=NEW.status; NEW.shipping_state='cancelled'; NEW.version=OLD.version+1;
  INSERT INTO retail.order_events(order_id,state,actor,evidence) VALUES (NEW.id,NEW.status,coalesce(current_setting('retailops.actor',true),'inventory-expiration'),'reservation closed');
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS checkout_hold_event ON retail.orders;
CREATE TRIGGER checkout_hold_event BEFORE INSERT OR UPDATE ON retail.orders FOR EACH ROW EXECUTE FUNCTION retail.checkout_hold_event();

UPDATE retail.orders SET order_state=CASE WHEN status='confirmed' THEN 'shipping' ELSE status END WHERE NOT managed AND order_state='held' AND status IN ('confirmed','cancelled','expired');
