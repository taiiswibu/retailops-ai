CREATE SCHEMA IF NOT EXISTS historical;
CREATE TABLE IF NOT EXISTS historical.transaction_lines (
 source_sha256 char(64) NOT NULL, source_sheet text NOT NULL, source_row integer NOT NULL,
 invoice_no text NOT NULL, stock_code text NOT NULL, description text,
 quantity integer NOT NULL CHECK(quantity <> 0), invoice_date timestamp NOT NULL,
 unit_price numeric NOT NULL CHECK(unit_price >= 0), customer_id text, country text NOT NULL,
 event_kind text NOT NULL CHECK(event_kind IN ('sale','cancellation','adjustment')),
 line_value_gbp numeric NOT NULL CHECK(line_value_gbp = quantity * unit_price),
 PRIMARY KEY(source_sha256,source_sheet,source_row)
);
CREATE INDEX IF NOT EXISTS idx_hist_date ON historical.transaction_lines(invoice_date);
CREATE INDEX IF NOT EXISTS idx_hist_customer ON historical.transaction_lines(customer_id);
-- Import via a temporary table and ON CONFLICT DO NOTHING. Filter by active source_sha256
-- in every analytics query; do not aggregate across multiple versions of one workbook.
