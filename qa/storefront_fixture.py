"""Reuse the existing synthetic browser fixture in a dedicated Storefront TEST DB."""
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retailops import quality_fixture

name = os.environ.get("QA_STOREFRONT_DATABASE", "retailops_test_storefront_browser_20261209_a")
if not re.fullmatch(r"retailops_test_storefront_[a-z0-9_]+", name):
    raise SystemExit("Select an explicit retailops_test_storefront_* database")
quality_fixture.NAME = name

if __name__ == "__main__":
    quality_fixture.main()
