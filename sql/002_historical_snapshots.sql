CREATE TABLE IF NOT EXISTS historical.snapshots (
    source_sha256 char(64) PRIMARY KEY CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    processed_at timestamptz NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS historical.rejected_rows (
    source_sha256 char(64) NOT NULL,
    source_sheet text NOT NULL CHECK (source_sheet <> ''),
    source_row integer NOT NULL CHECK (source_row >= 2),
    reason text NOT NULL CHECK (reason <> ''),
    PRIMARY KEY (source_sha256, source_sheet, source_row)
);

CREATE TABLE IF NOT EXISTS historical.active_snapshot (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    source_sha256 char(64) NOT NULL REFERENCES historical.snapshots
);

CREATE OR REPLACE VIEW historical.active_transaction_lines AS
SELECT lines.*
FROM historical.transaction_lines AS lines
JOIN historical.active_snapshot AS active USING (source_sha256);

CREATE OR REPLACE VIEW historical.active_rejected_rows AS
SELECT rejected.*
FROM historical.rejected_rows AS rejected
JOIN historical.active_snapshot AS active USING (source_sha256);
