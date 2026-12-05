CREATE TABLE IF NOT EXISTS retail.stocktakes (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text UNIQUE NOT NULL,
 state text NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','submitted','approved','rejected')),
 version integer NOT NULL DEFAULT 1, created_by text NOT NULL, approved_by text,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS retail.stocktake_items (
 stocktake_id uuid NOT NULL REFERENCES retail.stocktakes, batch_id uuid NOT NULL REFERENCES retail.batches,
 system_quantity integer NOT NULL CHECK(system_quantity>=0), batch_version integer NOT NULL,
 counted integer CHECK(counted>=0), reason text,
 PRIMARY KEY(stocktake_id,batch_id)
);
