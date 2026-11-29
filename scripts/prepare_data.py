"""Run the data preparation pipeline.

Usage:
    python scripts/prepare_data.py [path/to/raw.csv]

Writes data/processed/{shipments,contacts,concessions}.parquet and quality_report.json.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data_cleaning import build  # noqa: E402


def main() -> None:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "raw" / "raw_data_logistics_dashboard_clean.csv"
    t0 = time.perf_counter()
    report = build(raw, ROOT / "data" / "processed")
    print(json.dumps({k: report[k] for k in ("raw_rows", "exact_duplicate_rows", "shipments", "orders",
                                             "contact_records", "concession_records", "output_files_mb")}, indent=2))
    print(json.dumps(report["checks"], indent=2))
    print(f"done in {time.perf_counter() - t0:.1f}s")


if __name__ == "__main__":
    main()
