CREATE SCHEMA IF NOT EXISTS automation;

CREATE TABLE IF NOT EXISTS automation.agents (
    name text PRIMARY KEY,
    title text NOT NULL,
    purpose text NOT NULL
);
INSERT INTO automation.agents VALUES
    ('sales', 'Sales Reporting', 'Chọn biến động và mã giao dịch cần điều tra'),
    ('admin', 'Admin Reporting', 'Triage lỗi dữ liệu, workflow và báo cáo chờ xử lý'),
    ('ai-ops', 'AI Operations', 'Ưu tiên lỗi agent và đánh giá chất lượng, độ trễ')
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS automation.agent_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    agent text NOT NULL REFERENCES automation.agents,
    intent_key text NOT NULL,
    request_hash text NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    error_code text,
    attempts jsonb NOT NULL DEFAULT '[]',
    UNIQUE (agent, intent_key)
);
CREATE TABLE IF NOT EXISTS automation.reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id uuid NOT NULL UNIQUE REFERENCES automation.agent_runs,
    snapshot_id char(64) REFERENCES historical.snapshots(source_sha256),
    period_start date,
    period_end date,
    title text NOT NULL,
    state text NOT NULL DEFAULT 'draft'
        CHECK (state IN ('draft','pending','approved','queued','sending','sent','rejected','failed','unknown')),
    version integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (period_start IS NULL OR period_end > period_start)
);
CREATE TABLE IF NOT EXISTS automation.report_versions (
    report_id uuid NOT NULL REFERENCES automation.reports,
    version integer NOT NULL,
    content jsonb NOT NULL,
    author text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (report_id, version)
);
CREATE TABLE IF NOT EXISTS automation.approvals (
    report_id uuid NOT NULL,
    version integer NOT NULL,
    actor text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('approved','rejected')),
    reason text,
    payload_hash text NOT NULL,
    destination_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (report_id, version),
    FOREIGN KEY (report_id, version) REFERENCES automation.report_versions
);
CREATE TABLE IF NOT EXISTS automation.workflow_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workflow text NOT NULL CHECK (workflow IN ('WF04','WF05','WF06','WF07','WF08','WF10')),
    execution_id text NOT NULL,
    agent_run_id uuid REFERENCES automation.agent_runs,
    report_id uuid REFERENCES automation.reports,
    status text NOT NULL CHECK (status IN ('running','succeeded','failed','unknown')),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at timestamptz,
    error_code text,
    UNIQUE (workflow, execution_id)
);
CREATE TABLE IF NOT EXISTS automation.delivery_outbox (
    report_id uuid NOT NULL,
    version integer NOT NULL,
    status text NOT NULL CHECK (status IN ('queued','sending','sent','failed','unknown')),
    mode text NOT NULL CHECK (mode IN ('mock','telegram')),
    claimed_at timestamptz,
    finished_at timestamptz,
    message_id text,
    error_code text,
    queued_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (report_id, version),
    FOREIGN KEY (report_id, version) REFERENCES automation.approvals
);
CREATE TABLE IF NOT EXISTS automation.audit_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    report_id uuid NOT NULL REFERENCES automation.reports,
    version integer NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (report_id, version) REFERENCES automation.report_versions
);
