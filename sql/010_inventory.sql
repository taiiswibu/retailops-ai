ALTER TABLE retail.products ADD COLUMN IF NOT EXISTS expiry_required boolean NOT NULL DEFAULT false;
ALTER TABLE retail.products ADD COLUMN IF NOT EXISTS expiry_policy_confirmed boolean NOT NULL DEFAULT false;
ALTER TABLE retail.products ADD COLUMN IF NOT EXISTS stock_unit text NOT NULL DEFAULT 'pack';
ALTER TABLE retail.products ADD COLUMN IF NOT EXISTS minimum_stock integer NOT NULL DEFAULT 0 CHECK(minimum_stock>=0);
CREATE TABLE IF NOT EXISTS retail.inventory_policy (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
 hold_minutes integer NOT NULL DEFAULT 15 CHECK(hold_minutes BETWEEN 1 AND 1440),
 expiry_days integer NOT NULL DEFAULT 15 CHECK(expiry_days IN (7,15,30)),
 version integer NOT NULL DEFAULT 1
);
INSERT INTO retail.inventory_policy(singleton) VALUES(true) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS retail.purchase_orders (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text UNIQUE NOT NULL,
 supplier_id uuid NOT NULL REFERENCES retail.suppliers,
 status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','submitted','approved','partially_received','received','cancelled','rejected')),
 expected_on date, notes text NOT NULL DEFAULT '', document text NOT NULL,
 created_by text NOT NULL, approved_by text, version integer NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS retail_po_status ON retail.purchase_orders(status,created_at);
CREATE TABLE IF NOT EXISTS retail.purchase_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), purchase_id uuid NOT NULL REFERENCES retail.purchase_orders,
 product_id uuid NOT NULL REFERENCES retail.products,
 ordered integer NOT NULL CHECK(ordered BETWEEN 1 AND 1000000),
 unit_cost_vnd bigint NOT NULL CHECK(unit_cost_vnd BETWEEN 1 AND 9999999999),
 received integer NOT NULL DEFAULT 0 CHECK(received>=0 AND received<=ordered),
 UNIQUE(purchase_id,product_id), UNIQUE(id,product_id)
);
CREATE TABLE IF NOT EXISTS retail.goods_receipts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), purchase_id uuid NOT NULL REFERENCES retail.purchase_orders,
 request_key uuid UNIQUE NOT NULL, fingerprint text NOT NULL, document text NOT NULL,
 actor text NOT NULL, received_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS retail_receipt_purchase ON retail.goods_receipts(purchase_id,received_at);
CREATE TABLE IF NOT EXISTS retail.receipt_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), receipt_id uuid NOT NULL REFERENCES retail.goods_receipts,
 purchase_item_id uuid NOT NULL REFERENCES retail.purchase_items,
 received integer NOT NULL CHECK(received>0), accepted integer NOT NULL CHECK(accepted>=0),
 rejected integer NOT NULL CHECK(rejected>=0), CHECK(received=accepted+rejected),
 UNIQUE(receipt_id,purchase_item_id)
);
CREATE TABLE IF NOT EXISTS retail.batches (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), product_id uuid NOT NULL REFERENCES retail.products,
 supplier_lot text NOT NULL, receipt_item_id uuid UNIQUE REFERENCES retail.receipt_items,
 source_evidence text NOT NULL, received_at timestamptz NOT NULL DEFAULT now(),
 manufactured_on date, expires_on date, unit_cost_vnd bigint CHECK(unit_cost_vnd>0),
 on_hand integer NOT NULL DEFAULT 0 CHECK(on_hand>=0), reserved integer NOT NULL DEFAULT 0 CHECK(reserved>=0 AND reserved<=on_hand),
 status text NOT NULL DEFAULT 'active' CHECK(status IN ('active','blocked')),
 version integer NOT NULL DEFAULT 1, legacy boolean NOT NULL DEFAULT false,
 CHECK(expires_on IS NULL OR manufactured_on IS NULL OR expires_on>=manufactured_on),
 UNIQUE(id,product_id)
);
CREATE INDEX IF NOT EXISTS retail_batch_fefo ON retail.batches(product_id,expires_on,received_at,id);
CREATE UNIQUE INDEX IF NOT EXISTS retail_batch_legacy ON retail.batches(product_id) WHERE legacy;
ALTER TABLE retail.orders ADD COLUMN IF NOT EXISTS expires_at timestamptz;
ALTER TABLE retail.orders DROP CONSTRAINT IF EXISTS orders_status_check;
ALTER TABLE retail.orders ADD CONSTRAINT orders_status_check CHECK(status IN ('reserved','cancelled','expired','confirmed'));
UPDATE retail.orders SET expires_at=created_at+interval '15 minutes' WHERE expires_at IS NULL;
CREATE INDEX IF NOT EXISTS retail_order_expiration ON retail.orders(expires_at,id) WHERE status='reserved';
CREATE TABLE IF NOT EXISTS retail.reservations (
 order_id uuid NOT NULL REFERENCES retail.orders, batch_id uuid NOT NULL REFERENCES retail.batches,
 quantity integer NOT NULL CHECK(quantity>0),
 state text NOT NULL DEFAULT 'held' CHECK(state IN ('held','released','consumed')),
 PRIMARY KEY(order_id,batch_id)
);
ALTER TABLE retail.stock_movements ADD COLUMN IF NOT EXISTS batch_id uuid;
ALTER TABLE retail.stock_movements DROP CONSTRAINT IF EXISTS stock_movements_kind_check;
ALTER TABLE retail.stock_movements ADD CONSTRAINT stock_movements_kind_check
 CHECK(kind IN ('receipt','reserve','release','sale','customer_return','supplier_return','damage','adjustment'));
ALTER TABLE retail.stock_movements DROP CONSTRAINT IF EXISTS stock_movements_check;
ALTER TABLE retail.stock_movements ADD CONSTRAINT stock_movements_check CHECK(
 (kind IN ('reserve','sale','supplier_return','damage') AND quantity<0)
 OR (kind IN ('receipt','release','customer_return') AND quantity>0) OR (kind='adjustment' AND quantity<>0));
ALTER TABLE retail.stock_movements DROP CONSTRAINT IF EXISTS stock_movements_check1;
ALTER TABLE retail.stock_movements ADD CONSTRAINT stock_movements_check1 CHECK(
 (kind IN ('reserve','release','sale') AND order_id IS NOT NULL)
 OR (kind NOT IN ('reserve','release','sale') AND order_id IS NULL));
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_constraint WHERE conname='retail_movement_batch_product') THEN
  ALTER TABLE retail.stock_movements ADD CONSTRAINT retail_movement_batch_product
   FOREIGN KEY(batch_id,product_id) REFERENCES retail.batches(id,product_id);
 END IF;
END $$;

-- Legacy signed movements already encode available. Preserve identity and unknown cost/expiry.
-- Run only once per product, before installing append-only protections.
DO $$
DECLARE p record; b uuid;
BEGIN
 FOR p IN SELECT product_id,sum(quantity) FILTER(WHERE kind='receipt') AS physical,
   -coalesce(sum(quantity) FILTER(WHERE kind IN ('reserve','release')),0) AS held
   FROM retail.stock_movements WHERE batch_id IS NULL GROUP BY product_id
 LOOP
  INSERT INTO retail.batches(product_id,supplier_lot,source_evidence,on_hand,reserved,legacy)
   VALUES(p.product_id,'legacy-unclassified','Original stock movement evidence; cost/expiry unknown',p.physical,p.held,true)
   ON CONFLICT(product_id) WHERE legacy DO NOTHING RETURNING id INTO b;
  IF b IS NOT NULL THEN
   UPDATE retail.stock_movements SET batch_id=b WHERE product_id=p.product_id AND batch_id IS NULL;
   INSERT INTO retail.reservations(order_id,batch_id,quantity)
    SELECT i.order_id,b,i.quantity FROM retail.order_items i JOIN retail.orders o ON o.id=i.order_id
    WHERE i.product_id=p.product_id AND o.status='reserved' ON CONFLICT DO NOTHING;
  END IF;
 END LOOP;
END $$;

CREATE OR REPLACE FUNCTION retail.guard_ledger() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'Append-only inventory ledger' USING ERRCODE='23514';
END $$;
DROP TRIGGER IF EXISTS retail_ledger_immutable ON retail.stock_movements;
CREATE TRIGGER retail_ledger_immutable BEFORE UPDATE OR DELETE ON retail.stock_movements
 FOR EACH ROW EXECUTE FUNCTION retail.guard_ledger();

CREATE OR REPLACE FUNCTION retail.apply_movement() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE lot retail.batches; needs_expiry boolean;
BEGIN
 IF NEW.batch_id IS NULL THEN RAISE EXCEPTION 'Batch is required' USING ERRCODE='23514'; END IF;
 SELECT expiry_required INTO needs_expiry FROM retail.products WHERE id=NEW.product_id FOR UPDATE;
 SELECT * INTO lot FROM retail.batches WHERE id=NEW.batch_id AND product_id=NEW.product_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Batch mismatch' USING ERRCODE='23514'; END IF;
 IF NEW.kind IN ('reserve','sale') AND (lot.status<>'active'
  OR lot.expires_on < (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
  OR (needs_expiry AND lot.expires_on IS NULL)) THEN
  RAISE EXCEPTION 'Batch not sellable' USING ERRCODE='23514';
 END IF;
 UPDATE retail.batches SET
  on_hand=on_hand+CASE WHEN NEW.kind IN ('reserve','release') THEN 0 ELSE NEW.quantity END,
  reserved=reserved+CASE WHEN NEW.kind IN ('reserve','release','sale') THEN -abs(NEW.quantity)
    * CASE WHEN NEW.kind='reserve' THEN -1 ELSE 1 END ELSE 0 END,
  version=version+1 WHERE id=NEW.batch_id;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS retail_movement_projection ON retail.stock_movements;
CREATE TRIGGER retail_movement_projection BEFORE INSERT ON retail.stock_movements
 FOR EACH ROW EXECUTE FUNCTION retail.apply_movement();

CREATE OR REPLACE VIEW retail.inventory_balances AS
 SELECT p.id AS product_id,p.sku,p.stock_unit,p.minimum_stock,p.expiry_required,
  coalesce(sum(b.on_hand),0)::bigint AS on_hand,coalesce(sum(b.reserved),0)::bigint AS reserved,
  coalesce(sum(b.on_hand-b.reserved),0)::bigint AS available,
  coalesce(sum(b.on_hand-b.reserved) FILTER(WHERE b.status='active'
    AND (b.expires_on IS NULL OR b.expires_on >= (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date)
    AND (NOT p.expiry_required OR b.expires_on IS NOT NULL)),0)::bigint AS sellable,
  sum(b.on_hand::numeric*b.unit_cost_vnd) FILTER(WHERE b.unit_cost_vnd IS NOT NULL) AS verified_value_vnd,
  coalesce(sum(b.on_hand) FILTER(WHERE b.unit_cost_vnd IS NULL),0)::bigint AS uncosted_quantity
 FROM retail.products p LEFT JOIN retail.batches b ON b.product_id=p.id
 GROUP BY p.id;

CREATE OR REPLACE FUNCTION retail.guard_batch_balance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (TG_OP='INSERT' AND (NEW.on_hand<>0 OR NEW.reserved<>0))
 OR (TG_OP='UPDATE' AND pg_trigger_depth()<2 AND (NEW.on_hand<>OLD.on_hand OR NEW.reserved<>OLD.reserved)) THEN
  RAISE EXCEPTION 'Write a stock movement instead of editing balances' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS retail_balance_projection_only ON retail.batches;
CREATE TRIGGER retail_balance_projection_only BEFORE INSERT OR UPDATE ON retail.batches
 FOR EACH ROW EXECUTE FUNCTION retail.guard_batch_balance();
