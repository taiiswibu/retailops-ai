DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'automation.workflow_runs'::regclass AND conname = 'workflow_runs_workflow_check'
          AND pg_get_constraintdef(oid) NOT LIKE '%MASTER%'
    ) THEN
        ALTER TABLE automation.workflow_runs DROP CONSTRAINT workflow_runs_workflow_check;
        ALTER TABLE automation.workflow_runs ADD CONSTRAINT workflow_runs_workflow_check
            CHECK (workflow IN ('WF04','WF05','WF06','WF07','WF08','WF10','MASTER'));
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS automation.master_tool_reads (
    execution_id text NOT NULL,
    tool text NOT NULL CHECK (tool IN ('kpi','products','customers','decisions','forecast')),
    snapshot_id char(64) NOT NULL REFERENCES historical.snapshots(source_sha256),
    result jsonb NOT NULL,
    PRIMARY KEY (execution_id, tool)
);
