ALTER TABLE retail.reports DROP CONSTRAINT IF EXISTS reports_state_check;
ALTER TABLE retail.reports ADD CONSTRAINT reports_state_check
CHECK(state IN ('draft','pending','rejected','approved','sending','sent','failed','unknown'));
ALTER TABLE retail.reports ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
CREATE TABLE IF NOT EXISTS retail.report_versions (
 report_id uuid NOT NULL REFERENCES retail.reports, version integer NOT NULL,
 content text NOT NULL, evidence jsonb NOT NULL DEFAULT '{}', actor text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(report_id,version)
);
INSERT INTO retail.report_versions(report_id,version,content,actor)
SELECT id,version,content,generated_by FROM retail.reports ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS retail.agent_runs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), agent text NOT NULL,
 mode text NOT NULL DEFAULT 'local', provider text, model text, tokens integer, cost numeric,
 state text NOT NULL CHECK(state IN ('running','succeeded','failed')),
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 duration_ms integer, result jsonb, error text, request_key uuid UNIQUE,
 retry_count integer NOT NULL DEFAULT 0, fallback text
);
CREATE INDEX IF NOT EXISTS retail_agent_latest ON retail.agent_runs(started_at DESC);
CREATE TABLE IF NOT EXISTS retail.support_requests (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), customer_id uuid NOT NULL REFERENCES retail.customers,
 message text NOT NULL, state text NOT NULL DEFAULT 'open' CHECK(state IN ('open','resolved')),
 created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz
);
