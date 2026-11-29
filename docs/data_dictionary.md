# Data dictionary

Processed tables in `data/processed/`: `shipments.parquet` (1 row per unit), `contacts.parquet`, `concessions.parquet`.

| Column | Type | Description | Source / derivation |
|---|---|---|---|
| `shipment_key` | BIGINT | Surrogate key of a shipment (unit). Not shown to users or the AI. | Hash of all shipment-level raw columns → row number |
| `order_key` | BIGINT | Surrogate key of the customer order (replaces raw order_id). | order_id → row number |
| `packages` | INTEGER | Boxes for this unit (MBF numerator). | packages |
| `carrier` | VARCHAR | Last-mile carrier (SEMRE, ATTOL, ANNAES, IAK, KOLA, PALCE). | carrier |
| `warehouse_type` | VARCHAR | IN = company owned; SF = seller; DF = dropshipping; VF = vendor. | warehouse_type |
| `network_type` | VARCHAR | IN (Internal) = company-owned origin; ON (Outsourced). | network_type (In/Out of network) |
| `origin_node` | VARCHAR | Origin node (warehouse id) where the shipment comes from. | origin_node |
| `country` | VARCHAR | Customer country code (DE, UK, ES, IT, AT, FR, PT, LU). | country |
| `country_name / country_iso3` | VARCHAR | Country name and ISO-3 code (for maps). | Derived from country |
| `dest_postal_code` | VARCHAR | Customer postal code, kept as text. Leading zeros restored for numeric codes (DE/ES/FR/IT 5 digits, AT/LU 4). | dest_postal_code |
| `postal_area` | VARCHAR | Postal area: country + first 2 digits (DE/ES/FR/IT), first digit (AT/LU) or outward letters (UK). | Derived |
| `sd_flag` | VARCHAR | Scheduled vs Unscheduled delivery (main indicator). | sd_flag |
| `volume_type` | VARCHAR | Size class from biggest to smallest: SB, B, M, S, SS. | volume_type |
| `order_date` | DATE | Day the customer placed the order. | order_day |
| `slam_date` | DATE | SLAM (label/manifest) date at the fulfillment centre. | slam_date |
| `ship_date` | DATE | Day the unit was shipped from the middle mile to the customer. | ship_day |
| `delivery_date` | DATE | Actual delivery day (NULL = not delivered). | actual_delivery_day |
| `pdd` | DATE | Promised delivery date — MAIN DASHBOARD TIMELINE. | external_pdd (matches the dataset's own c2p) |
| `pdd_internal` | DATE | Internal PDD (differs from pdd for 0.4% of units). | internal_pdd |
| `ead / ead_internal` | DATE | Estimated arrival date (algorithm) / internal EAD. | external_ead / internal_ead |
| `last_pdd` | DATE | Latest PDD after customer reschedule (NULL if never rescheduled). | last_pdd_made |
| `latest_pdd` | DATE | COALESCE(last_pdd, pdd). | Derived |
| `clockstop_date` | DATE | Last tracking scan. | clockstop |
| `dea_success` | VARCHAR | Y / N / NULL (not measured). | dea_success |
| `dea_status` | VARCHAR | Success / Miss / Not measured. | Derived |
| `dea_miss_reason` | VARCHAR | Miss type, only for DEA misses (Planning Systems, 3P, Misc, External Fulfillment, Vendor, FC). | dea_miss_type where dea_success = N |
| `reschedules` | INTEGER | Number of reschedules. | number_of_reschedules |
| `is_rescheduled` | BOOLEAN | reschedules > 0. | Derived |
| `x41_scan / x42_scan` | BOOLEAN | X41 carrier-initiated / X42 customer-initiated schedule change. | scan_X41 / scan_X42 |
| `contacts_total` | INTEGER | Customer contacts for the unit (sum over distinct contact records). | number_of_contacts per (unit, contact reason) |
| `contact_reasons` | VARCHAR[] | Distinct contact reasons of the unit. | contact_cs_bucket |
| `concession_records / concession_reasons` | INTEGER / VARCHAR[] | Distinct concession reasons of the unit. | concession_bucket_l1 |
| `has_contact / has_concession` | BOOLEAN | At least one contact / concession. | Derived |
| `dnr_flag` | BOOLEAN | Contact reason 'DNR' or concession 'Delivered Not Received'. | Derived |
| `damage_contact_flag / delivery_contact_flag` | BOOLEAN | Has a Damages contact / a delivery-related contact. | Derived |
| `c2d_days, c2p_days, c2s_days, s2d_days, c2slam_days, s2p_days` | INTEGER | Speed metrics in calendar days; NULL if a date is missing or negative duration. | Date differences |
| `delivery_delay_days` | INTEGER | delivery_date − pdd (negative = early). | Derived |
| `delay_vs_latest_pdd_days / ead_error_days` | INTEGER | delivery − latest PDD / delivery − EAD. | Derived |
| `on_time_delivery / on_time_latest_pdd / on_time_vs_ead / ead_within_pdd` | BOOLEAN | Compliance flags (NULL when not evaluable). | Derived |
| `dq_* flags` | BOOLEAN | Data-quality flags (ship before order, delivery before ship/order, PDD before order). | Derived |
| `contacts (table)` | shipment_key, contact_reason, contacts | One row per distinct (unit, contact reason, count) record. | Fan-out rows of the raw file |
| `concessions (table)` | shipment_key, concession_reason | One row per distinct (unit, concession reason). | Fan-out rows of the raw file |

## Raw columns (source CSV)

| Raw column | Meaning |
|---|---|
| `fulfillment_shipment_id` | Every single item in an order (exported in scientific notation: precision lost) |
| `shipments` | Always 1 (one shipment per row) |
| `packages` | Boxes (MBF numerator) |
| `order_id` | Customer order |
| `carrier` | Last-mile carrier |
| `warehouse_type` | IN / SF (seller) / DF (dropship) / VF (vendor) |
| `network_type` | In network (company-owned origin) / Out of network (outsourced) |
| `origin_node` | Origin warehouse id |
| `dest_postal_code` | Customer postal code |
| `country` | Customer country |
| `sd_flag` | Scheduled vs unscheduled |
| `order_day` | Order date |
| `ship_day` | Shipped from the middle mile to the customer |
| `slam_date` | SLAM (label / manifest) date |
| `dea_miss_type` | Miss category (Misc also for successes) |
| `dea_success` | Y / N |
| `actual_delivery_day` | Actual delivery date |
| `external_ead / internal_ead` | Estimated arrival (algorithm / internal) |
| `dea_week (pdd week)` | PDD week (Excel-corrupted for weeks 1-12; not used) |
| `external_pdd / internal_pdd` | Promised delivery date (dashboard timeline) |
| `last_pdd_made` | Rescheduled PDD (customer reschedule) |
| `clockstop` | Last scan |
| `volume_type` | SB, B, M, S, SS |
| `number_of_reschedules` | Number of reschedules |
| `scan_X41 / scan_X42` | Carrier-initiated / customer-initiated schedule change |
| `number_of_contacts` | Contacts for the contact reason of the row |
| `contact_cs_bucket` | Contact reason |
| `concession_bucket_l1` | Concession reason |
| `c2d / c2p` | Source speed metrics (only filled for promise windows of 1-8 days) |
