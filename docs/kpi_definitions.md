# KPI definitions (generated from `src/semantic_layer.py`)

Grain: every KPI is an aggregate over the `shipments` table (one row per shipment = unit). Rates are stored as fractions and shown as %. Speed metrics are in calendar days.

## Volume

| Key | KPI | Unit | Better | Definition | Formula | Missing values | SQL |
|---|---|---|---|---|---|---|---|
| `shipments` | Total Shipments (Units) | count | – | Number of fulfillment shipments. Each fulfillment shipment is one item/unit (documentation). | COUNT(shipments) | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*)` |
| `orders` | Total Orders | count | – | Number of distinct customer orders. | COUNT(DISTINCT order_id) | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(DISTINCT order_key)` |
| `packages` | Total Packages | count | – | Number of physical boxes shipped. | SUM(packages) | Rows with NULL inputs are excluded from numerator and denominator. | `SUM(packages)` |
| `mbf` | Multibox Factor (MBF) | ratio | Lower | Boxes needed per item (documentation: 1 item can need 2 boxes, e.g. a table). | SUM(packages) / COUNT(shipments) | Rows with NULL inputs are excluded from numerator and denominator. | `SUM(packages)::DOUBLE / NULLIF(COUNT(*), 0)` |
| `packages_per_order` | Avg Packages per Order | ratio | – | Average number of boxes per customer order. | SUM(packages) / COUNT(DISTINCT order_id) | Rows with NULL inputs are excluded from numerator and denominator. | `SUM(packages)::DOUBLE / NULLIF(COUNT(DISTINCT order_key), 0)` |
| `shipments_per_order` | Avg Shipments per Order | ratio | – | Average number of units (fulfillment shipments) per order. | COUNT(shipments) / COUNT(DISTINCT order_id) | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*)::DOUBLE / NULLIF(COUNT(DISTINCT order_key), 0)` |
| `scheduled_shipments` | Scheduled Deliveries | count | – | Shipments with a scheduled delivery (sd_flag = Scheduled). | COUNT(sd_flag = 'Scheduled') | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*) FILTER (WHERE sd_flag = 'Scheduled')` |
| `unscheduled_shipments` | Unscheduled Deliveries | count | – | Shipments without a scheduled delivery slot. | COUNT(sd_flag = 'Unscheduled') | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*) FILTER (WHERE sd_flag = 'Unscheduled')` |
| `scheduled_rate` | Scheduled Delivery Rate | pct | – | Share of shipments delivered with a scheduled slot. | Scheduled / All shipments | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE sd_flag = 'Scheduled'))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE sd_flag IS NOT NULL), 0)` |

## Delivery

| Key | KPI | Unit | Better | Definition | Formula | Missing values | SQL |
|---|---|---|---|---|---|---|---|
| `dea` | DEA Success Rate | pct | Higher | Delivery Estimated Arrival: units delivered on time / shipped units measured for DEA (documentation). Uses the dataset's dea_success flag. Profiling shows the flag equals 'clockstop (last scan) on or before the latest promised date (rescheduled PDD if any, else PDD)' in 99.9% of evaluable shipments. | COUNT(dea_success='Y') / COUNT(dea_success IN ('Y','N')) | Shipments with dea_success = NULL (not measured, 3.5%) are excluded from the denominator. | `(COUNT(*) FILTER (WHERE dea_success = 'Y'))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE dea_success IN ('Y','N')), 0)` |
| `dea_miss_rate` | DEA Miss Rate | pct | Lower | Share of DEA-measured units that missed the estimated arrival. | COUNT(dea_success='N') / COUNT(dea_success IN ('Y','N')) | NULL dea_success excluded. | `(COUNT(*) FILTER (WHERE dea_success = 'N'))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE dea_success IN ('Y','N')), 0)` |
| `dea_misses` | DEA Misses | count | Lower | Number of units that missed DEA. | COUNT(dea_success = 'N') | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*) FILTER (WHERE dea_success = 'N')` |
| `on_time_delivery_rate` | On-Time Delivery Rate (vs PDD) | pct | Higher | Delivered units whose actual delivery date is on or before the ORIGINAL promised delivery date (PDD). | COUNT(delivery_date <= PDD) / COUNT(delivered with PDD) | Undelivered units (no actual delivery date) are excluded. | `(COUNT(*) FILTER (WHERE on_time_delivery))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE on_time_delivery IS NOT NULL), 0)` |
| `late_delivery_rate` | Late Delivery Rate (vs PDD) | pct | Lower | Delivered units delivered after the original PDD. | COUNT(delivery_date > PDD) / COUNT(delivered) | Undelivered units excluded. | `(COUNT(*) FILTER (WHERE NOT on_time_delivery))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE on_time_delivery IS NOT NULL), 0)` |
| `latest_pdd_compliance` | Latest-PDD Compliance | pct | Higher | Delivered units delivered on or before the latest promised date (last_pdd_made if rescheduled, else PDD). | COUNT(delivery_date <= COALESCE(last_pdd, PDD)) / COUNT(delivered) | Undelivered units excluded. | `(COUNT(*) FILTER (WHERE on_time_latest_pdd))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE on_time_latest_pdd IS NOT NULL), 0)` |
| `ead_compliance` | EAD Compliance (delivered by EAD) | pct | Higher | Delivered units delivered on or before the estimated arrival date (external EAD). | COUNT(delivery_date <= EAD) / COUNT(delivered with EAD) | Undelivered units excluded. | `(COUNT(*) FILTER (WHERE on_time_vs_ead))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE on_time_vs_ead IS NOT NULL), 0)` |
| `ead_within_pdd_rate` | Promise Fit (EAD ≤ PDD) | pct | Higher | Share of units whose estimated arrival date is on or before the promised date. Closest available proxy for 'shipping on time' (no planned ship date exists in the data). | COUNT(EAD <= PDD) / COUNT(units with EAD and PDD) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE ead_within_pdd))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE ead_within_pdd IS NOT NULL), 0)` |
| `delivered_rate` | Delivered Rate | pct | Higher | Share of units with an actual delivery date. | COUNT(delivery_date NOT NULL) / COUNT(units) | Units without a delivery date count as not delivered (in transit, lost or returned). | `(COUNT(*) FILTER (WHERE is_delivered))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |
| `avg_delivery_delay` | Avg Delivery Delay vs PDD (days) | days | Lower | Average (actual delivery date − PDD) in days. Negative = early. | AVG(delivery_date − pdd) | Undelivered units excluded. | `AVG(delivery_delay_days)` |
| `avg_late_days` | Avg Days Late (late units only) | days | Lower | Average lateness of units delivered after the PDD. | AVG(delivery_date − pdd \| late) | Rows with NULL inputs are excluded from numerator and denominator. | `AVG(delivery_delay_days) FILTER (WHERE delivery_delay_days > 0)` |
| `reschedule_rate` | Rescheduling Rate | pct | Lower | Share of units rescheduled at least once. | COUNT(reschedules > 0) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE is_rescheduled))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE reschedules IS NOT NULL), 0)` |
| `avg_reschedules` | Avg Reschedules per Unit | ratio | Lower | Average number of reschedules per unit (documentation: the more, the worse). | SUM(reschedules) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `AVG(reschedules)` |
| `avg_reschedules_rescheduled` | Avg Reschedules (rescheduled units) | ratio | Lower | Average reschedules among units rescheduled at least once. | AVG(reschedules \| reschedules > 0) | Rows with NULL inputs are excluded from numerator and denominator. | `AVG(reschedules) FILTER (WHERE reschedules > 0)` |
| `x41_rate` | X41 Rate (carrier-initiated reschedule) | pct | Lower | Share of units with an X41 scan: the logistics company called the customer to change the schedule. | COUNT(X41 = Y) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE x41_scan))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE x41_scan IS NOT NULL), 0)` |
| `x42_rate` | X42 Rate (customer-initiated reschedule) | pct | Lower | Share of units with an X42 scan: the schedule change was triggered by the customer (pull). | COUNT(X42 = Y) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE x42_scan))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE x42_scan IS NOT NULL), 0)` |
| `clockstop_coverage` | Clockstop Scan Coverage | pct | Higher | Share of units with a clockstop (last tracking scan) recorded. | COUNT(clockstop NOT NULL) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE has_clockstop))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |

## Speed

| Key | KPI | Unit | Better | Definition | Formula | Missing values | SQL |
|---|---|---|---|---|---|---|---|
| `c2d_avg` | Click-to-Delivery (C2D) – Avg (days) | days | Lower | Order date → actual delivery date. Mean in calendar days. | AVG(c2d_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(c2d_days)` |
| `c2d_median` | Click-to-Delivery (C2D) – Median (days) | days | Lower | Order date → actual delivery date. Median in calendar days. | MEDIAN(c2d_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(c2d_days)` |
| `c2d_p90` | Click-to-Delivery (C2D) – P90 (days) | days | Lower | Order date → actual delivery date. 90th percentile in calendar days. | P90(c2d_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(c2d_days, 0.9)` |
| `c2p_avg` | Click-to-Promise (C2P) – Avg (days) | days | Lower | Order date → promised delivery date (PDD). Mean in calendar days. | AVG(c2p_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(c2p_days)` |
| `c2p_median` | Click-to-Promise (C2P) – Median (days) | days | Lower | Order date → promised delivery date (PDD). Median in calendar days. | MEDIAN(c2p_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(c2p_days)` |
| `c2p_p90` | Click-to-Promise (C2P) – P90 (days) | days | Lower | Order date → promised delivery date (PDD). 90th percentile in calendar days. | P90(c2p_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(c2p_days, 0.9)` |
| `c2s_avg` | Click-to-Ship (C2S) – Avg (days) | days | Lower | Order date → ship date. Mean in calendar days. | AVG(c2s_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(c2s_days)` |
| `c2s_median` | Click-to-Ship (C2S) – Median (days) | days | Lower | Order date → ship date. Median in calendar days. | MEDIAN(c2s_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(c2s_days)` |
| `c2s_p90` | Click-to-Ship (C2S) – P90 (days) | days | Lower | Order date → ship date. 90th percentile in calendar days. | P90(c2s_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(c2s_days, 0.9)` |
| `s2d_avg` | Ship-to-Delivery (S2D) – Avg (days) | days | Lower | Ship date → actual delivery date (network/last-mile time). Mean in calendar days. | AVG(s2d_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(s2d_days)` |
| `s2d_median` | Ship-to-Delivery (S2D) – Median (days) | days | Lower | Ship date → actual delivery date (network/last-mile time). Median in calendar days. | MEDIAN(s2d_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(s2d_days)` |
| `s2d_p90` | Ship-to-Delivery (S2D) – P90 (days) | days | Lower | Ship date → actual delivery date (network/last-mile time). 90th percentile in calendar days. | P90(s2d_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(s2d_days, 0.9)` |
| `c2slam_avg` | Click-to-SLAM – Avg (days) | days | Lower | Order date → SLAM (label/manifest) date. Mean in calendar days. | AVG(c2slam_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(c2slam_days)` |
| `c2slam_median` | Click-to-SLAM – Median (days) | days | Lower | Order date → SLAM (label/manifest) date. Median in calendar days. | MEDIAN(c2slam_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(c2slam_days)` |
| `c2slam_p90` | Click-to-SLAM – P90 (days) | days | Lower | Order date → SLAM (label/manifest) date. 90th percentile in calendar days. | P90(c2slam_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(c2slam_days, 0.9)` |
| `s2p_avg` | Ship-to-Promise (S2P) – Avg (days) | days | – | Ship date → PDD (time buffer left at shipping). Mean in calendar days. | AVG(s2p_days) | NULL when a date is missing or the sequence is invalid (negative duration). | `AVG(s2p_days)` |
| `s2p_median` | Ship-to-Promise (S2P) – Median (days) | days | – | Ship date → PDD (time buffer left at shipping). Median in calendar days. | MEDIAN(s2p_days) | Rows with NULL inputs are excluded from numerator and denominator. | `MEDIAN(s2p_days)` |
| `s2p_p90` | Ship-to-Promise (S2P) – P90 (days) | days | – | Ship date → PDD (time buffer left at shipping). 90th percentile in calendar days. | P90(s2p_days) | Rows with NULL inputs are excluded from numerator and denominator. | `QUANTILE_CONT(s2p_days, 0.9)` |

## Customer

| Key | KPI | Unit | Better | Definition | Formula | Missing values | SQL |
|---|---|---|---|---|---|---|---|
| `contacts` | Total Customer Contacts | count | Lower | Number of customer contacts (sum of number_of_contacts over the distinct contact records of each unit). | SUM(number_of_contacts) per distinct (unit, contact reason) | Units without contact records count as 0 contacts. | `SUM(contacts_total)` |
| `cpu` | Contacts per Unit (CPU) | ratio | Lower | Customer contacts / shipped units (documentation; the lower the better). | SUM(contacts) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `SUM(contacts_total)::DOUBLE / NULLIF(COUNT(*), 0)` |
| `contact_rate` | Units with Contact (%) | pct | Lower | Share of units that generated at least one customer contact. | COUNT(contacts > 0) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE has_contact))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |
| `conceded_units` | Conceded Units | count | Lower | Units with at least one concession (coupon, refund, …). | COUNT(units with concession) | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*) FILTER (WHERE has_concession)` |
| `concessions` | Total Concessions (records) | count | Lower | Number of distinct (unit, concession reason) records. | SUM(concession records) | Rows with NULL inputs are excluded from numerator and denominator. | `SUM(concession_records)` |
| `kpu` | Concessions per Unit (KPU) | pct | Lower | Units conceded / shipped units (documentation: how many units have been conceded). A concession does not require a contact. | COUNT(conceded units) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE has_concession))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |
| `dnr_rate` | DNR Rate (Delivered Not Received) | pct | Lower | Delivered units the customer reports as not received (contact reason 'DNR' or concession 'Delivered Not Received') / delivered units. | COUNT(DNR flag AND delivered) / COUNT(delivered) | Undelivered units excluded (DNR presupposes a delivery scan). 213 DNR-flagged units have no delivery date. | `(COUNT(*) FILTER (WHERE dnr_flag AND is_delivered))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE is_delivered), 0)` |
| `dnr_count` | DNR Units | count | Lower | Units flagged Delivered-Not-Received (contact or concession). | COUNT(dnr_flag) | Rows with NULL inputs are excluded from numerator and denominator. | `COUNT(*) FILTER (WHERE dnr_flag)` |
| `damage_contact_rate` | Damage Contacts per Unit | pct | Lower | Share of units with a 'Damages' contact. | COUNT(Damages contact) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE damage_contact_flag))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |
| `delivery_contact_rate` | Delivery-related Contact Rate | pct | Lower | Share of units with a delivery-related contact (WMS, Late Shipment, Undelivered, DNR, Stuck Order, Driver Escalations, Cancel – Shipping Delay, Customs, Other – Delivery Related). | COUNT(delivery-related contact) / COUNT(units) | Rows with NULL inputs are excluded from numerator and denominator. | `(COUNT(*) FILTER (WHERE delivery_contact_flag))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE TRUE), 0)` |

## Dynamic measures

Any measure can be aggregated with any statistic using the key `stat:<measure>:<aggregation>` (Advanced Analytics and AI assistant).

Measures: `c2d_days` (C2D (days)), `c2p_days` (C2P (days)), `c2s_days` (C2S (days)), `s2d_days` (S2D (days)), `c2slam_days` (Click-to-SLAM (days)), `s2p_days` (Ship-to-Promise (days)), `delivery_delay_days` (Delivery delay vs PDD (days)), `delay_vs_latest_pdd_days` (Delay vs latest PDD (days)), `ead_error_days` (Delivery − EAD (days)), `packages` (Packages per unit), `reschedules` (Reschedules per unit), `contacts_total` (Contacts per unit)

Aggregations: `mean`, `median`, `min`, `max`, `std`, `p90`, `p95`, `sum`

## Dimensions

- `country` — Country
- `country_name` — Country name
- `carrier` — Carrier
- `warehouse_type` — Warehouse type
- `network_type` — Network type
- `origin_node` — Origin node
- `postal_area` — Postal area (prefix)
- `dest_postal_code` — Destination postal code
- `sd_flag` — Scheduled / Unscheduled
- `volume_type` — Volume type
- `dea_status` — DEA status
- `dea_miss_reason` — DEA miss reason
- `is_rescheduled` — Rescheduled
- `reschedules` — Number of reschedules
- `x41_scan` — X41 scan
- `x42_scan` — X42 scan
- `is_delivered` — Delivered
- `has_contact` — Has contact
- `has_concession` — Has concession
- `packages` — Packages per unit
- `delay_bucket` — Delivery delay bucket
- `contact_reason` — Contact reason
- `concession_reason` — Concession reason

## Unavailable or limited metrics

- **On-Time / Late Shipment Rate** — No planned (expected) ship date exists in the dataset, so shipment punctuality cannot be measured directly. 'Promise Fit (EAD ≤ PDD)' is provided as the closest proxy.
- **X07 scan metrics** — The documentation says 'DELETE IT' and no X07 column exists in the file.
- **Revenue, cost, profit, cost savings** — No financial variables exist in the dataset.
- **Exact fulfillment shipment identifiers** — fulfillment_shipment_id was exported in scientific notation (e.g. 2.34043E+14) and lost its precision; units are identified by their full attribute set instead.
- **Year-over-Year (YoY)** — The dataset covers a single year (2024); YoY comparisons display an 'insufficient history' message.
- **Postal-code coordinates / point maps** — No coordinates are provided and paid geocoding is not allowed; postal codes are analysed via postal areas (prefixes), tables and treemaps; maps are country level.
- **Source c2d / c2p columns as-is** — The provided c2d/c2p are only filled for promise windows of 1-8 days. Speed metrics are recomputed from dates for every valid unit; 1,179 delivered units with atypical promise windows (mostly ~130-199 days) raise average C2D by ~0.06 days (median unchanged). Use the filter 'Atypical promise window (C2P > 8 days) = No' to reproduce the source population.
- **Time-of-day speed metrics (hours)** — All dates are day-level; every X2X metric is in calendar days.
