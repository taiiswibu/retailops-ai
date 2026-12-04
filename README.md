# RetailOps AI | Phase 1 — Data foundation

Source: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D (CC BY 4.0).

Windows PowerShell, Python 3.12:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m retailops.ingest
```

If download fails, download the official workbook from https://archive.ics.uci.edu/dataset/502/online_retail%2Bii and run:

```powershell
.\.venv\Scripts\python.exe -m retailops.ingest --workbook "D:\path\online_retail_II.xlsx"
```

Outputs: `data/processed/transactions.csv`, `rejected.csv` (row locations and reasons), `manifest.json` (audit counts, SHA256, signed amounts). The original workbook is never modified; the processed output excludes the configured country labels (China, Hong Kong, Macau and variants), if present. The archive is the original unfiltered UK retailer dataset. Review the country coverage before business use.

Missing customers and descriptions are retained, negative adjustments kept separate from cancellations. Zero price classified as adjustment. Apparent duplicate rows retained with stable source identity because there is no line identifier in the original. Review non-merchandise stock codes and abnormal prices before producing official KPIs. The dataset is historical; no live transactions claimed.

`sql/001_historical.sql` is proposed PostgreSQL DDL only. Database loading, schema migrations, ECB API, FastAPI, n8n, frontend, agent and ML are planned next steps, not included here. Tests use synthetic small workbooks only; the source could not be fetched in the current runtime because DNS access was blocked. No real dataset counts have been measured.
