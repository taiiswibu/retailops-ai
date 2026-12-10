ALTER TABLE open_catalog.crawl_runs ADD COLUMN IF NOT EXISTS source_selection text NOT NULL DEFAULT 'both'
    CHECK (source_selection IN ('both','off','prices'));
ALTER TABLE open_catalog.crawl_runs ADD COLUMN IF NOT EXISTS automation boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS open_catalog.collection_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES open_catalog.crawl_runs,
    created_at timestamptz NOT NULL DEFAULT now(), stage text NOT NULL, detail text NOT NULL
);
CREATE TABLE IF NOT EXISTS open_catalog.catalog_proposals (
    run_id uuid NOT NULL REFERENCES open_catalog.crawl_runs, barcode text NOT NULL,
    base_product uuid REFERENCES retail.products, base_version integer,
    kind text NOT NULL CHECK (kind IN ('new','updated','unchanged')),
    payload jsonb NOT NULL, digest text NOT NULL, image_proof jsonb,
    warnings jsonb NOT NULL, state text NOT NULL DEFAULT 'pending'
        CHECK (state IN ('pending','approved','rejected')),
    reviewed_by text, reviewed_at timestamptz, result_product uuid REFERENCES retail.products,
    PRIMARY KEY (run_id,barcode)
);
