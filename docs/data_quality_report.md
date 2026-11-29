# Data quality report (generated from `data/processed/quality_report.json`)

- Raw file: `raw_data_logistics_dashboard_clean.csv` — **971,618 rows × 33 columns**
- Exact duplicate rows: **13**
- Processed: **955,828 shipments (units)**, **947,788 orders**, 41,213 contact records, 32,469 concession records
- Output sizes (MB): {'concessions.parquet': 0.05, 'contacts.parquet': 0.07, 'shipments.parquet': 21.37}

## Granularity

Raw rows are a fan-out *shipment × contact record × concession record*. Raw rows per unit: 1 rows → 942,934 units, 2 rows → 10,530 units, 3 rows → 1,939 units, 4 rows → 362 units, 5 rows → 31 units, 6 rows → 27 units, 8 rows → 4 units, 10 rows → 1 units. Units are identified by all shipment-level attributes because `fulfillment_shipment_id` lost its precision.

## Issues and handling

| Issue | Count | Handling |
|---|---:|---|
| Fan-out rows (contact / concession reasons) | 15,790 extra rows | Split into shipments / contacts / concessions |
| Exact duplicates | 13 | Removed |
| Postal codes missing leading zeros | 62,010 | Left-padded (DE/ES/FR/IT 5 digits, AT/LU 4) |
| Postal code missing | 13,274 (PT 13,272) | Kept NULL |
| `dea_week` corrupted by Excel (e.g. 'Feb-24') | 204,818 raw rows | Ignored; week derived from PDD |
| Impossible `internal_pdd` (outside 2023-10-01…2025-06-30) | 2 | Set NULL for that field, row kept |
| Impossible `last_pdd_made` (outside 2023-10-01…2025-06-30) | 2 | Set NULL for that field, row kept |
| Ship / SLAM before order | 98 | Flag `dq_ship_before_order`; C2S NULL |
| Delivery before ship | 1,022 | Flag; S2D NULL |
| Delivery before order | 173 | Flag; C2D NULL |
| DEA not measured | 33,134 | Excluded from DEA denominator |
| Not delivered | 63,754 | Excluded from delivery-date KPIs |
| PDD internal ≠ external | 3,867 | External PDD used (matches source c2p) |
| Rescheduled without X41/X42 scan | 29 | Kept |
| DNR flagged but not delivered | 213 | Not in DNR rate (requires a delivery) |
| Source c2d/c2p only for promise windows of 1-8 days | 1,179 delivered units with atypical windows | Recomputed from dates; filter 'Atypical promise window' allows exclusion |

## Validations

- DEA rule `dea_success = Y ⇔ clockstop ≤ COALESCE(last_pdd_made, pdd)` holds for 897,739 / 898,546 evaluable units (99.91%).
- Recomputed C2D equals source c2d for 890,809 units (4 mismatches).
- Source c2p = external PDD − order date for 890,809 / 890,817 units.
- Warehouse type ⇔ network type inconsistencies: 0.
- KPI values are re-verified against independent SQL on the raw CSV by `tests/test_metrics.py`.

## Date ranges (processed)

| Date | Min | Max |
|---|---|---|
| order_date | 2024-01-01 | 2024-11-14 |
| ship_date | 2024-01-02 | 2024-11-15 |
| slam_date | 2024-01-01 | 2024-11-14 |
| delivery_date | 2023-12-30 | 2024-11-15 |
| pdd | 2024-01-03 | 2024-12-31 |
| ead | 2024-01-04 | 2024-12-30 |
| last_pdd | 2024-01-03 | 2025-05-31 |
| clockstop_date | 2023-12-30 | 2024-11-14 |

## Missing values (raw rows)

| Column | Missing | % of raw rows |
|---|---:|---:|
| dest_postal_code | 13,459 | 1.39% |
| dea_miss_type | 17,402 | 1.79% |
| dea_success | 34,485 | 3.55% |
| actual_delivery_day | 69,824 | 7.19% |
| internal_ead | 12,635 | 1.30% |
| last_pdd_made | 404,363 | 41.62% |
| clockstop | 59,290 | 6.10% |
| contact_cs_bucket | 930,211 | 95.74% |
| concession_bucket_l1 | 934,382 | 96.17% |
| c2d | 71,123 | 7.32% |
| c2p | 71,123 | 7.32% |
