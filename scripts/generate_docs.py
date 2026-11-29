"""Generate docs/kpi_definitions.md, docs/data_dictionary.md and docs/data_quality_report.md
from the semantic layer, the data dictionary and the pipeline report (single source of truth).

Usage:  python scripts/generate_docs.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data_dictionary import DICTIONARY  # noqa: E402
from src.semantic_layer import AGGREGATIONS, DIMENSIONS, MEASURES, METRICS, UNAVAILABLE_METRICS  # noqa: E402

DOCS = ROOT / "docs"


def esc(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def kpis() -> None:
    lines = ["# KPI definitions (generated from `src/semantic_layer.py`)", "",
             "Grain: every KPI is an aggregate over the `shipments` table (one row per shipment = unit). "
             "Rates are stored as fractions and shown as %. Speed metrics are in calendar days.", ""]
    for cat in dict.fromkeys(m.category for m in METRICS.values()):
        lines += [f"## {cat}", "", "| Key | KPI | Unit | Better | Definition | Formula | Missing values | SQL |",
                  "|---|---|---|---|---|---|---|---|"]
        for k, m in METRICS.items():
            if m.category != cat:
                continue
            better = {True: "Higher", False: "Lower", None: "–"}[m.higher_is_better]
            lines.append(f"| `{k}` | {esc(m.label)} | {m.unit} | {better} | {esc(m.definition)} | {esc(m.formula)} | "
                         f"{esc(m.missing)} | `{esc(m.sql)}` |")
        lines.append("")
    lines += ["## Dynamic measures", "",
              "Any measure can be aggregated with any statistic using the key `stat:<measure>:<aggregation>` "
              "(Advanced Analytics and AI assistant).", "",
              "Measures: " + ", ".join(f"`{k}` ({v[0]})" for k, v in MEASURES.items()), "",
              "Aggregations: " + ", ".join(f"`{k}`" for k in AGGREGATIONS), "",
              "## Dimensions", "", *[f"- `{k}` — {d.label}" for k, d in DIMENSIONS.items()], "",
              "## Unavailable or limited metrics", "", *[f"- **{k}** — {v}" for k, v in UNAVAILABLE_METRICS.items()], ""]
    (DOCS / "kpi_definitions.md").write_text("\n".join(lines), encoding="utf-8")


RAW_COLUMNS = {
    "fulfillment_shipment_id": "Every single item in an order (exported in scientific notation: precision lost)",
    "shipments": "Always 1 (one shipment per row)",
    "packages": "Boxes (MBF numerator)",
    "order_id": "Customer order",
    "carrier": "Last-mile carrier",
    "warehouse_type": "IN / SF (seller) / DF (dropship) / VF (vendor)",
    "network_type": "In network (company-owned origin) / Out of network (outsourced)",
    "origin_node": "Origin warehouse id",
    "dest_postal_code": "Customer postal code",
    "country": "Customer country",
    "sd_flag": "Scheduled vs unscheduled",
    "order_day": "Order date",
    "ship_day": "Shipped from the middle mile to the customer",
    "slam_date": "SLAM (label / manifest) date",
    "dea_miss_type": "Miss category (Misc also for successes)",
    "dea_success": "Y / N",
    "actual_delivery_day": "Actual delivery date",
    "external_ead / internal_ead": "Estimated arrival (algorithm / internal)",
    "dea_week (pdd week)": "PDD week (Excel-corrupted for weeks 1-12; not used)",
    "external_pdd / internal_pdd": "Promised delivery date (dashboard timeline)",
    "last_pdd_made": "Rescheduled PDD (customer reschedule)",
    "clockstop": "Last scan",
    "volume_type": "SB, B, M, S, SS",
    "number_of_reschedules": "Number of reschedules",
    "scan_X41 / scan_X42": "Carrier-initiated / customer-initiated schedule change",
    "number_of_contacts": "Contacts for the contact reason of the row",
    "contact_cs_bucket": "Contact reason",
    "concession_bucket_l1": "Concession reason",
    "c2d / c2p": "Source speed metrics (only filled for promise windows of 1-8 days)",
}


def dictionary() -> None:
    lines = ["# Data dictionary", "",
             "Processed tables in `data/processed/`: `shipments.parquet` (1 row per unit), `contacts.parquet`, "
             "`concessions.parquet`.", "", "| Column | Type | Description | Source / derivation |", "|---|---|---|---|"]
    lines += [f"| `{esc(c)}` | {esc(t)} | {esc(d)} | {esc(s)} |" for c, t, d, s in DICTIONARY]
    lines += ["", "## Raw columns (source CSV)", "", "| Raw column | Meaning |", "|---|---|"]
    lines += [f"| `{k}` | {v} |" for k, v in RAW_COLUMNS.items()]
    (DOCS / "data_dictionary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def quality() -> None:
    rep = json.loads((ROOT / "data" / "processed" / "quality_report.json").read_text(encoding="utf-8"))
    c = rep["checks"]
    miss = rep["missing_values_raw"]
    fan = ", ".join(f"{k} rows → {v:,} units" for k, v in rep["fanout_rows_per_shipment"].items())
    imp = [f"| Impossible `{k}` (outside 2023-10-01…2025-06-30) | {v} | Set NULL for that field, row kept |"
           for k, v in rep["impossible_dates_set_to_null"].items() if v]
    lines = [
        "# Data quality report (generated from `data/processed/quality_report.json`)", "",
        f"- Raw file: `{rep['source_file']}` — **{rep['raw_rows']:,} rows × {rep['raw_columns']} columns**",
        f"- Exact duplicate rows: **{rep['exact_duplicate_rows']}**",
        f"- Processed: **{rep['shipments']:,} shipments (units)**, **{rep['orders']:,} orders**, "
        f"{rep['contact_records']:,} contact records, {rep['concession_records']:,} concession records",
        f"- Output sizes (MB): {rep['output_files_mb']}", "",
        "## Granularity", "",
        f"Raw rows are a fan-out *shipment × contact record × concession record*. Raw rows per unit: {fan}. "
        "Units are identified by all shipment-level attributes because `fulfillment_shipment_id` lost its precision.", "",
        "## Issues and handling", "", "| Issue | Count | Handling |", "|---|---:|---|",
        f"| Fan-out rows (contact / concession reasons) | {rep['raw_rows'] - rep['shipments']:,} extra rows | Split into shipments / contacts / concessions |",
        f"| Exact duplicates | {rep['exact_duplicate_rows']} | Removed |",
        f"| Postal codes missing leading zeros | {c['postal_code_zero_padded']:,} | Left-padded (DE/ES/FR/IT 5 digits, AT/LU 4) |",
        f"| Postal code missing | {c['postal_code_missing']:,} (PT {c['postal_code_missing_PT']:,}) | Kept NULL |",
        f"| `dea_week` corrupted by Excel (e.g. 'Feb-24') | {rep['dea_week_excel_corrupted']:,} raw rows | Ignored; week derived from PDD |",
        *imp,
        f"| Ship / SLAM before order | {c['dq_ship_before_order']} | Flag `dq_ship_before_order`; C2S NULL |",
        f"| Delivery before ship | {c['dq_delivery_before_ship']:,} | Flag; S2D NULL |",
        f"| Delivery before order | {c['dq_delivery_before_order']} | Flag; C2D NULL |",
        f"| DEA not measured | {c['dea_not_measured']:,} | Excluded from DEA denominator |",
        f"| Not delivered | {c['not_delivered']:,} | Excluded from delivery-date KPIs |",
        f"| PDD internal ≠ external | {c['pdd_internal_differs_from_external']:,} | External PDD used (matches source c2p) |",
        f"| Rescheduled without X41/X42 scan | {c['reschedule_without_x41_x42']} | Kept |",
        f"| DNR flagged but not delivered | {c['dnr_shipments_not_delivered']} | Not in DNR rate (requires a delivery) |",
        "| Source c2d/c2p only for promise windows of 1-8 days | 1,179 delivered units with atypical windows | "
        "Recomputed from dates; filter 'Atypical promise window' allows exclusion |",
        "", "## Validations", "",
        f"- DEA rule `dea_success = Y ⇔ clockstop ≤ COALESCE(last_pdd_made, pdd)` holds for "
        f"{c['dea_rule_clockstop_le_latest_pdd_agree']:,} / {c['dea_rule_evaluable']:,} evaluable units "
        f"({c['dea_rule_clockstop_le_latest_pdd_agree'] / c['dea_rule_evaluable']:.2%}).",
        f"- Recomputed C2D equals source c2d for {c['c2d_source_matches_derived']:,} units ({c['c2d_source_mismatch']} mismatches).",
        f"- Source c2p = external PDD − order date for {c['c2p_source_matches_external_pdd']:,} / {c['c2p_source_non_null']:,} units.",
        f"- Warehouse type ⇔ network type inconsistencies: {c['warehouse_network_inconsistent']}.",
        "- KPI values are re-verified against independent SQL on the raw CSV by `tests/test_metrics.py`.",
        "", "## Date ranges (processed)", "", "| Date | Min | Max |", "|---|---|---|",
        *[f"| {k} | {v[0]} | {v[1]} |" for k, v in rep["date_ranges"].items()],
        "", "## Missing values (raw rows)", "", "| Column | Missing | % of raw rows |", "|---|---:|---:|",
        *[f"| {k} | {v:,} | {v / rep['raw_rows']:.2%} |" for k, v in miss.items() if v],
    ]
    (DOCS / "data_quality_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    kpis()
    dictionary()
    quality()
    print("docs generated")
