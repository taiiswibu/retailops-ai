ALTER TABLE retail.revisions ADD COLUMN IF NOT EXISTS name_vi_origin text;
ALTER TABLE retail.revisions ADD COLUMN IF NOT EXISTS quality_evidence jsonb NOT NULL DEFAULT '{}';
ALTER TABLE retail.revisions ADD COLUMN IF NOT EXISTS image_sha256 text;
ALTER TABLE retail.revisions ADD COLUMN IF NOT EXISTS image_width integer;
ALTER TABLE retail.revisions ADD COLUMN IF NOT EXISTS image_height integer;
UPDATE retail.revisions SET name_vi_origin='source' WHERE name_vi IS NOT NULL AND name_vi_origin IS NULL;
CREATE TABLE IF NOT EXISTS retail.quality_reviews (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), digest text UNIQUE NOT NULL,
    manifest jsonb NOT NULL, state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','approved')),
    staged_by text NOT NULL, reviewed_by text,
    created_at timestamptz NOT NULL DEFAULT now(), reviewed_at timestamptz
);
