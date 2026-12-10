CREATE TABLE IF NOT EXISTS retail.workflow_events (
 event_key text PRIMARY KEY, event_type text NOT NULL CHECK(event_type IN ('error','manual_check')),
 actor text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
