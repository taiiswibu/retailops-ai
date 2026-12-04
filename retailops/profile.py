"""Independently audit the processed CSVs and report historical KPI coverage."""

import argparse
import csv
import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from retailops.ingest import EXCLUDED, digest

EVENT_KINDS = ("sale", "cancellation", "adjustment")
COUNT_FIELDS = {"raw", "accepted", "missing_customer_accepted", "missing_description_accepted"}


def read_manifest(processed):
    manifest = json.loads((processed / "manifest.json").read_text(encoding="utf-8"))
    if not re.fullmatch(r"[0-9a-f]{64}", manifest["source_sha256"]):
        raise ValueError("Invalid manifest workbook SHA-256")
    if set(manifest["excluded_country_labels"]) != EXCLUDED:
        raise ValueError("Manifest country exclusions differ from ingestion")
    return manifest


def reconcile(manifest, observed):
    counts = manifest["counts"]
    expected = {
        "raw": counts.get("raw", 0),
        "accepted": counts.get("accepted", 0),
        "rejected": {key: value for key, value in counts.items() if key not in COUNT_FIELDS},
        "missing_customer_accepted": counts.get("missing_customer_accepted", 0),
        "missing_description_accepted": counts.get("missing_description_accepted", 0),
        "rows_by_sheet": manifest["rows_by_sheet"],
        "event_counts": manifest["event_counts"],
        "signed_value_gbp_by_kind": {
            key: Decimal(value) for key, value in manifest["signed_value_gbp_by_kind"].items()
        },
    }
    differences = [key for key, value in expected.items() if value != observed[key]]
    if differences:
        raise ValueError("Manifest reconciliation failed for " + ", ".join(differences))


def profile(processed, workbook):
    manifest = read_manifest(processed)
    source = manifest["source_sha256"]
    if workbook and digest(workbook) != source:
        raise ValueError("Workbook SHA-256 differs from the manifest")

    sheets = Counter({sheet: 0 for sheet in manifest["rows_by_sheet"]})
    kinds, reasons, values = Counter(), Counter(), Counter()
    sale_invoices, cancellation_invoices = set(), set()
    unusual_sale_codes = Counter()
    days_by_month = {}
    date_min = date_max = None
    max_sale_quantity = 0
    max_sale_value = Decimal(0)
    missing_customer = missing_description = known_sale_lines = 0

    with (processed / "transactions.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["source_sha256"] != source or row["country"].casefold() in EXCLUDED:
                raise ValueError("Accepted CSV contains a different source or an excluded country")
            kind, value = row["event_kind"], Decimal(row["line_value_gbp"])
            if kind not in EVENT_KINDS or not value.is_finite():
                raise ValueError("Accepted CSV contains an invalid event kind or GBP value")
            when, invoice = row["invoice_date"], row["invoice_no"]
            sheets[row["source_sheet"]] += 1
            kinds[kind] += 1
            values[kind] += value
            missing_customer += not row["customer_id"]
            missing_description += not row["description"]
            date_min, date_max = min(date_min or when, when), max(date_max or when, when)
            days_by_month.setdefault(when[:7], set()).add(when[:10])
            if kind == "sale":
                sale_invoices.add(invoice)
                known_sale_lines += bool(row["customer_id"])
                max_sale_quantity = max(max_sale_quantity, int(row["quantity"]))
                max_sale_value = max(max_sale_value, value)
                if not re.fullmatch(r"[0-9]{5}[A-Za-z]*", row["stock_code"]):
                    unusual_sale_codes[row["stock_code"]] += value
            elif kind == "cancellation":
                cancellation_invoices.add(invoice)

    with (processed / "rejected.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["source_sha256"] != source:
                raise ValueError("Rejected CSV contains a different source")
            sheets[row["source_sheet"]] += 1
            reasons[row["reason"]] += 1

    observed = {
        "raw": sheets.total(),
        "accepted": kinds.total(),
        "rejected": dict(reasons),
        "missing_customer_accepted": missing_customer,
        "missing_description_accepted": missing_description,
        "rows_by_sheet": dict(sheets),
        "event_counts": dict(kinds),
        "signed_value_gbp_by_kind": dict(values),
    }
    reconcile(manifest, observed)
    return {
        "source_sha256": source,
        "workbook_hash_verified": workbook is not None,
        **observed,
        "invoice_date_min": date_min,
        "invoice_date_max": date_max,
        "recorded_days_by_month": {month: len(days) for month, days in sorted(days_by_month.items())},
        "distinct_sale_invoices": len(sale_invoices),
        "distinct_cancellation_invoices": len(cancellation_invoices),
        "known_customer_sale_lines": known_sale_lines,
        "aov_gbp": Decimal(values["sale"]) / len(sale_invoices) if sale_invoices else None,
        "provisional_net_gbp": values["sale"] + values["cancellation"],
        "max_sale_quantity": max_sale_quantity,
        "max_sale_line_value_gbp": max_sale_value,
        "top_sale_codes_outside_product_pattern_gbp": dict(unusual_sale_codes.most_common(8)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--workbook", type=Path, default=Path("data/raw/online_retail_II.xlsx"))
    parser.add_argument("--skip-workbook-check", action="store_true")
    args = parser.parse_args()
    print(json.dumps(profile(args.processed, None if args.skip_workbook_check else args.workbook),
                     indent=2, default=str))


if __name__ == "__main__":
    main()
