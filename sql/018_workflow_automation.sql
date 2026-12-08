-- Durable request accounting; never stores prompts, credentials or raw responses.
CREATE TABLE IF NOT EXISTS retail.native_attempts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_id uuid NOT NULL REFERENCES retail.agent_runs,
 provider text NOT NULL CHECK(provider IN ('gemini','groq')), model text NOT NULL,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 outcome text NOT NULL DEFAULT 'interrupted', latency_ms integer,
 input_tokens integer, output_tokens integer
);
CREATE INDEX IF NOT EXISTS native_attempts_window ON retail.native_attempts(started_at);
CREATE TABLE IF NOT EXISTS retail.delivery_outbox (
 report_id uuid NOT NULL REFERENCES retail.reports, version integer NOT NULL,
 digest text NOT NULL, destination_hash text NOT NULL,
 state text NOT NULL CHECK(state IN ('queued','sending','sent','failed','unknown')),
 execution_id text, queued_at timestamptz NOT NULL DEFAULT now(), claimed_at timestamptz,
 finished_at timestamptz, error text, PRIMARY KEY(report_id,version)
);
CREATE TABLE IF NOT EXISTS retail.delivery_parts (
 report_id uuid NOT NULL, version integer NOT NULL, part integer NOT NULL,
 payload_hash text NOT NULL, state text NOT NULL CHECK(state IN ('pending','sending','sent','failed','unknown')),
 message_id text, PRIMARY KEY(report_id,version,part),
 FOREIGN KEY(report_id,version) REFERENCES retail.delivery_outbox(report_id,version)
);
