# Progress / handoff — 2026-12-04

## Verified on GitHub at handoff
main contains Phase 1 retailops/ingest.py, sql/001_historical.sql and README; merge commit 5d60a5f890eaf5d4a8cb5d2492e19d5d5f823dad. Ingestion downloads UCI zip, reads workbook streams, normalizes, separates accepted/rejected and writes manifest. SQL is DDL only. No claim that PostgreSQL, API, agents, ML, UI, n8n or Docker are implemented. Earlier starter tests reported 3 passing synthetic-workbook tests; rerun on local.

## User-reported successful local real-data manifest
2026-12-04T13:39:51.412465+00:00; workbook SHA256 bcbe73b35f5b7babf197fb0cb983a11f5d9ff929078d4aa53d171b1f2df2e980.
Raw 1,067,371; accepted 1,067,001; rejected 370 = excluded country 364 + invalid numeric 5 + unexpected cancellation sign 1.
Sheets: 525,461 and 541,910. Accepted sale 1,041,312; cancellation 19,487; adjustment 6,202.
Signed GBP sale 20948700.248; cancellation -1517186.41; adjustment 0; provisional net 19431513.838.
Missing customer 242,637; missing description 4,382 (retained). Full workbook not independently inspected here. The code hashes the workbook despite manifest field name source_sha256.
Local path D:\Code\project_AI\RetailOps_AI; expected outputs data/processed/transactions.csv, rejected.csv, manifest.json. Do not re-download if available and valid. GitHub source and local data are separate.

## Next task (Day 1, P0)
Inspect current repo and git status. Run existing tests. Check local manifest/CSV availability and reconcile. Implement minimal PostgreSQL Compose + loader, schema and integration tests with idempotent staging/COPY and active source filter. Add compact EDA/DQ notebook or script and SQL cross-check; if needed split DB and EDA into separate tasks. Use fixtures if full dataset unavailable; never claim full load unless actually verified. Confirm raw data and secrets are ignored.
Windows: .\.venv\Scripts\python.exe -m pytest -q
Existing ingestion: .\.venv\Scripts\python.exe -m retailops.ingest (only rerun when necessary).
Next after gate: KPI API and dashboard. Update this file with actual results, commit, blockers and next task.
