"""Page 7 — Data Quality & KPI Documentation (generated from the pipeline report and semantic layer)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from components.navigation import page_header
from components.theme import section
from src.data_dictionary import DICTIONARY
from src.semantic_layer import METRICS, UNAVAILABLE_METRICS

page_header("Data Quality & KPI Documentation", "Transparency: how the data was cleaned and how every KPI is computed")
report_path = Path(__file__).resolve().parents[1] / "data" / "processed" / "quality_report.json"
rep = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
chk = rep.get("checks", {})

c = st.columns(5)
c[0].metric("Original records (raw rows)", f"{rep.get('raw_rows', 0):,}")
c[1].metric("Processed shipments (units)", f"{rep.get('shipments', 0):,}")
c[2].metric("Orders", f"{rep.get('orders', 0):,}")
c[3].metric("Contact records", f"{rep.get('contact_records', 0):,}")
c[4].metric("Concession records", f"{rep.get('concession_records', 0):,}")

tabs = st.tabs(["Granularity", "Cleaning decisions", "Missing values", "Validation checks", "Data dictionary",
                "KPI definitions", "Unavailable metrics & limitations"])
with tabs[0]:
    st.markdown(f"""
**Raw grain.** The CSV has {rep.get('raw_rows', 0):,} rows and {rep.get('raw_columns', 0)} columns, but a row is
**not** a shipment. Rows are a cartesian fan-out: *shipment × contact record (reason, number of contacts) ×
concession record*. A shipment with 2 contact reasons and 3 concession reasons appears 6 times. Summing or
counting raw rows would therefore inflate shipments, packages, contacts and every rate.

**Analytical model.**
- `shipments` – one row per fulfillment shipment (= unit/item, documentation). {rep.get('shipments', 0):,} rows.
- `contacts` – one row per (unit, contact reason, number of contacts). {rep.get('contact_records', 0):,} rows.
- `concessions` – one row per (unit, concession reason). {rep.get('concession_records', 0):,} rows.

**Identifying a shipment.** `fulfillment_shipment_id` was exported in scientific notation (e.g. `2.34043E+14`)
and lost its precision (~11k distinct values for ~956k units), so it cannot identify shipments. A unit is
identified by its full set of shipment-level attributes (all columns except contact reason, number of contacts
and concession reason). Only **{rep.get('exact_duplicate_rows', 0)}** raw rows were exact duplicates, which
supports this approach; a residual risk remains that two genuinely identical units in the same order merge.

**Orders vs shipments.** {rep.get('orders', 0):,} orders contain {rep.get('shipments', 0):,} units
(≈{rep.get('shipments', 0) / max(rep.get('orders', 1), 1):.3f} units per order). Order counts are not additive
across carriers (an order can use several carriers).
""")
    st.markdown("**Raw rows per shipment (fan-out)**")
    fo = rep.get("fanout_rows_per_shipment", {})
    st.dataframe(pd.DataFrame({"Raw rows per unit": list(fo), "Units": list(fo.values())}), hide_index=True)

with tabs[1]:
    imp = rep.get("impossible_dates_set_to_null", {})
    st.markdown(f"""
| # | Issue found | Handling |
|---|---|---|
| 1 | Fan-out of rows by contact / concession reason | Split into `shipments`, `contacts`, `concessions` (no double counting) |
| 2 | {rep.get('exact_duplicate_rows', 0)} exact duplicate raw rows | Removed by the de-duplication of the fan-out |
| 3 | `fulfillment_shipment_id` precision lost (scientific notation) | Not used as key; dropped from the published data |
| 4 | Raw `order_id` is an identifier | Replaced by an integer surrogate `order_key` (privacy) |
| 5 | Postal codes lost leading zeros (Excel) – {chk.get('postal_code_zero_padded', 0):,} units | Left-padded to the national length (DE/ES/FR/IT 5, AT/LU 4); kept as text |
| 6 | Portugal has no postal codes ({chk.get('postal_code_missing_PT', 0):,} units) | Kept as NULL; PT analysed at country level only |
| 7 | `dea_week (pdd week)` corrupted by Excel for weeks 1–12 ({rep.get('dea_week_excel_corrupted', 0):,} raw rows show 'Feb-24', 'Mar-24'…) | Column ignored; weeks derived from the PDD date |
| 8 | Impossible dates (outside 2023-10-01…2025-06-30): {', '.join(f'{k}: {v}' for k, v in imp.items() if v) or 'none'} | Set to NULL for that field only (row kept) |
| 9 | Date sequence violations: ship before order {chk.get('dq_ship_before_order', 0)}, delivery before ship {chk.get('dq_delivery_before_ship', 0):,}, delivery before order {chk.get('dq_delivery_before_order', 0)} | Rows kept and flagged (`dq_*`); the affected speed metric is NULL (no negative durations) |
| 10 | Numeric text such as `1.0` for counts | Cast to INTEGER |
| 11 | `dea_miss_type` = 'Misc' also for DEA successes | Exposed as `dea_miss_reason` only when `dea_success = N` |
| 12 | `c2d`/`c2p` provided but NULL for undelivered units | Recomputed from dates; validated: C2D matches the source for {chk.get('c2d_source_matches_derived', 0):,} units ({chk.get('c2d_source_mismatch', 0)} mismatches); C2P matches `external_pdd − order_day` for {chk.get('c2p_source_matches_external_pdd', 0):,}/{chk.get('c2p_source_non_null', 0):,} |
| 13 | Network labels ('In network') | Standardised to 'IN (Internal)' / 'ON (Outsourced)'; categorical values trimmed and upper-cased |

Missing values are **never replaced by zero** unless the business meaning is "none" (a unit without contact
records has 0 contacts). Rows with missing values are never deleted.
""")

with tabs[2]:
    miss = rep.get("missing_values_raw", {})
    total = rep.get("raw_rows", 1)
    md = pd.DataFrame({"Raw column": list(miss), "Missing (raw rows)": list(miss.values())})
    md["% missing"] = md["Missing (raw rows)"] / total
    md["Business meaning"] = md["Raw column"].map({
        "actual_delivery_day": "Not delivered (yet) — excluded from delivery-based KPIs",
        "dea_success": "DEA not measured — excluded from DEA denominator",
        "contact_cs_bucket": "No customer contact (fan-out base row)",
        "concession_bucket_l1": "No concession",
        "last_pdd_made": "Never rescheduled by the customer",
        "clockstop": "No last scan recorded",
        "dest_postal_code": "Portugal: postal codes not provided",
        "internal_ead": "Internal EAD not available",
        "dea_miss_type": "No miss type recorded",
        "c2d": "Undelivered → recomputed from dates",
        "c2p": "Provided only for delivered units → recomputed from dates",
    }).fillna("")
    st.dataframe(md, hide_index=True, width="stretch",
                 column_config={"% missing": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)})

with tabs[3]:
    agree = chk.get("dea_rule_clockstop_le_latest_pdd_agree", 0)
    ev = chk.get("dea_rule_evaluable", 1)
    st.markdown(f"""
- **DEA definition check:** `dea_success = Y` ⇔ `clockstop ≤ COALESCE(last_pdd_made, pdd)` for **{agree:,} of {ev:,}**
  evaluable units (**{agree / max(ev, 1):.2%}**). DEA therefore measures arrival (last scan) against the latest promise
  and is different from On-Time Delivery vs the original PDD.
- **Warehouse ↔ network consistency:** {chk.get('warehouse_network_inconsistent', 0)} inconsistencies (IN warehouse ⇔ internal network).
- **Rescheduling ↔ scans:** {chk.get('reschedule_without_x41_x42', 0)} rescheduled units without X41/X42; {chk.get('x41_or_x42_without_reschedule', 0)} X41/X42 units without reschedule.
- **DNR:** {chk.get('dnr_shipments', 0):,} DNR-flagged units, of which {chk.get('dnr_shipments_not_delivered', 0)} have no delivery date (excluded from DNR rate denominator logic).
- **PDD internal vs external:** differ for {chk.get('pdd_internal_differs_from_external', 0):,} units (0.4%); external PDD used.
- **Contact records with a reason but 0 contacts:** {rep.get('contact_records_with_zero_contacts', 0):,} (counted in reason
  analysis as records, contribute 0 to CPU).
- **Not delivered units:** {chk.get('not_delivered', 0):,}. **DEA not measured:** {chk.get('dea_not_measured', 0):,}.
""")
    dr = rep.get("date_ranges", {})
    st.dataframe(pd.DataFrame([{"Date": k, "Min": v[0], "Max": v[1]} for k, v in dr.items()]), hide_index=True)
    st.caption("Automated tests (tests/) re-verify record counts, key uniqueness, KPI formulas against independent SQL "
               "on the raw file, filter logic and SQL security.")

with tabs[4]:
    st.dataframe(pd.DataFrame(DICTIONARY, columns=["Column", "Type", "Description", "Source / derivation"]),
                 hide_index=True, width="stretch", height=620)

with tabs[5]:
    kd = pd.DataFrame([{"Key": k, "KPI": m.label, "Category": m.category, "Unit": m.unit,
                        "Better": {True: "Higher", False: "Lower", None: "–"}[m.higher_is_better],
                        "Definition": m.definition, "Formula": m.formula, "Numerator": m.numerator or "",
                        "Denominator": m.denominator or "", "Missing values": m.missing, "SQL": m.sql}
                       for k, m in METRICS.items()])
    cat = st.multiselect("Category", sorted(kd["Category"].unique()), key="dq_cat", placeholder="All")
    st.dataframe(kd[kd["Category"].isin(cat)] if cat else kd, hide_index=True, width="stretch", height=620)
    st.download_button("⬇ Export KPI catalogue (CSV)", kd.to_csv(index=False).encode(), "kpi_catalogue.csv")

with tabs[6]:
    for name, why in UNAVAILABLE_METRICS.items():
        st.markdown(f"- **{name}** — {why}")
    st.markdown("""
**Other limitations**
- All dates are day-level, so every X2X speed metric is in calendar days (no hours, no business-day calendar).
- Data covers 2024 only; volumes in the last days of the PDD/EAD timelines (after ~22 Nov 2024) are a thin tail
  because orders stop on 14 Nov 2024. The dashboard flags comparisons that use this tail.
- Carriers are country-specific (e.g. Spain is served only by ANNAES), so carrier differences are confounded with
  country; use the country-mix adjusted benchmark on *Network & Carriers*.
- Relationships between delays and contacts/concessions are correlations, not causal effects.
""")
