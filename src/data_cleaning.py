"""Reproducible cleaning pipeline: raw CSV -> analytical Parquet tables.

Grain discovered during profiling (see docs/data_quality_report.md):

    raw row = shipment  x  contact record (reason, n_contacts)  x  concession record

i.e. a shipment with 2 contact reasons and 3 concession reasons appears 6 times.
Summing columns over raw rows therefore double counts. The pipeline produces:

* ``shipments.parquet``   – one row per shipment (unit). All operational KPIs.
* ``contacts.parquet``    – one row per (shipment, contact reason) record.
* ``concessions.parquet`` – one row per (shipment, concession reason) record.

The raw ``fulfillment_shipment_id`` was exported in scientific notation
(e.g. ``2.34043E+14``) and lost its precision, so it cannot identify shipments.
A shipment is identified by the full set of shipment-level attributes
(everything except contact reason, number of contacts and concession reason).
Raw identifiers are replaced by integer surrogate keys before export.

Everything is executed in DuckDB SQL so the 1M-row file is processed out of core.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

#: Shipment-level raw columns (everything that is constant across the fan-out).
SHIPMENT_RAW_COLUMNS: list[str] = [
    "fulfillment_shipment_id", "shipments", "packages", "order_id", "carrier", "warehouse_type",
    "network_type", "origin_node", "dest_postal_code", "country", "sd_flag", "order_day", "ship_day",
    "slam_date", "dea_miss_type", "dea_success", "actual_delivery_day", "external_ead", "internal_ead",
    "dea_week (pdd week)", "external_pdd", "internal_pdd", "last_pdd_made", "clockstop", "volume_type",
    "number_of_reschedules", "scan_X41", "scan_X42", "c2d", "c2p",
]
FANOUT_COLUMNS: list[str] = ["contact_cs_bucket", "number_of_contacts", "concession_bucket_l1"]

#: Dates outside this window are physically impossible for a 2024 dataset and are set to NULL
#: (the count is reported in the data-quality report; the shipment row is kept).
VALID_DATE_MIN = "2023-10-01"
VALID_DATE_MAX = "2025-06-30"

COUNTRY_NAMES = {"DE": "Germany", "UK": "United Kingdom", "ES": "Spain", "IT": "Italy",
                 "AT": "Austria", "FR": "France", "PT": "Portugal", "LU": "Luxembourg"}
COUNTRY_ISO3 = {"DE": "DEU", "UK": "GBR", "ES": "ESP", "IT": "ITA", "AT": "AUT",
                "FR": "FRA", "PT": "PRT", "LU": "LUX"}

#: Contact reasons considered delivery related (everything except Services and Damages,
#: which are tracked separately).
DELIVERY_CONTACT_REASONS = [
    "WMS", "Late Shipment", "Undelivered", "Other - Delivery Related", "Cancel Order - Shipping Delay",
    "DNR", "Stuck Order", "Driver Escalations", "Customs Issue",
]


def _q(col: str) -> str:
    return '"' + col.replace('"', '""') + '"'


def _date(col: str) -> str:
    """Parse a raw text date, nulling impossible values."""
    return (f"CASE WHEN try_cast({_q(col)} AS DATE) BETWEEN DATE '{VALID_DATE_MIN}' AND DATE '{VALID_DATE_MAX}' "
            f"THEN try_cast({_q(col)} AS DATE) END")


def _sql_map(mapping: dict[str, str], col: str) -> str:
    whens = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in mapping.items())
    return f"CASE {col} {whens} END"


def build(raw_csv: Path, out_dir: Path, *, threads: int = 4) -> dict:
    """Run the full pipeline and return the data-quality report as a dict."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET threads={threads}")
    report: dict = {"source_file": raw_csv.name}

    # ------------------------------------------------------------------ 1. load as text
    # all_varchar keeps postal codes / identifiers exactly as exported (no numeric coercion).
    con.execute(f"""
        CREATE TABLE raw AS
        SELECT * FROM read_csv('{raw_csv.as_posix()}', all_varchar=true, header=true)
    """)
    cols = [r[0] for r in con.execute("DESCRIBE raw").fetchall()]
    report["raw_rows"] = con.execute("SELECT count(*) FROM raw").fetchone()[0]
    report["raw_columns"] = len(cols)
    report["raw_column_names"] = cols
    missing_cols = set(SHIPMENT_RAW_COLUMNS + FANOUT_COLUMNS) - set(cols)
    if missing_cols:
        raise ValueError(f"Raw file is missing expected columns: {sorted(missing_cols)}")

    report["missing_values_raw"] = {
        c: con.execute(f"SELECT count(*) - count({_q(c)}) FROM raw").fetchone()[0] for c in cols
    }
    report["exact_duplicate_rows"] = report["raw_rows"] - con.execute(
        "SELECT count(*) FROM (SELECT DISTINCT * FROM raw)").fetchone()[0]

    # ------------------------------------------------------------------ 2. shipment key
    key_expr = ", ".join(f"coalesce({_q(c)}, chr(0))" for c in SHIPMENT_RAW_COLUMNS)
    con.execute(f"""
        CREATE TABLE raw_k AS
        SELECT md5(concat_ws('|', {key_expr})) AS sk_hash, * FROM raw
    """)
    con.execute("""
        CREATE TABLE keys AS
        SELECT sk_hash, row_number() OVER (ORDER BY sk_hash) AS shipment_key
        FROM (SELECT DISTINCT sk_hash FROM raw_k)
    """)
    con.execute("""
        CREATE TABLE okeys AS
        SELECT order_id, row_number() OVER (ORDER BY md5(order_id)) AS order_key
        FROM (SELECT DISTINCT order_id FROM raw)
    """)
    report["fanout_rows_per_shipment"] = dict(con.execute("""
        SELECT n::VARCHAR, count(*) FROM (SELECT sk_hash, count(*) n FROM raw_k GROUP BY 1) GROUP BY n ORDER BY n
    """).fetchall())

    # ------------------------------------------------------------------ 3. bridge tables
    con.execute("""
        CREATE TABLE contacts AS
        SELECT DISTINCT k.shipment_key,
               trim(r.contact_cs_bucket) AS contact_reason,
               CAST(round(try_cast(r.number_of_contacts AS DOUBLE)) AS INTEGER) AS contacts
        FROM raw_k r JOIN keys k USING (sk_hash)
        WHERE r.contact_cs_bucket IS NOT NULL
    """)
    con.execute("""
        CREATE TABLE concessions AS
        SELECT DISTINCT k.shipment_key, trim(r.concession_bucket_l1) AS concession_reason
        FROM raw_k r JOIN keys k USING (sk_hash)
        WHERE r.concession_bucket_l1 IS NOT NULL
    """)
    report["contact_records_with_zero_contacts"] = con.execute(
        "SELECT count(*) FROM contacts WHERE contacts = 0").fetchone()[0]
    report["contact_rows_count_without_reason"] = con.execute(
        "SELECT count(*) FROM raw WHERE contact_cs_bucket IS NULL AND try_cast(number_of_contacts AS DOUBLE) > 0"
    ).fetchone()[0]

    # ------------------------------------------------------------------ 4. shipments
    dist_cols = ", ".join(_q(c) for c in SHIPMENT_RAW_COLUMNS)
    con.execute(f"CREATE TABLE s_raw AS SELECT DISTINCT sk_hash, {dist_cols} FROM raw_k")

    impossible = {}
    for c in ["order_day", "ship_day", "slam_date", "actual_delivery_day", "external_ead", "internal_ead",
              "external_pdd", "internal_pdd", "last_pdd_made", "clockstop"]:
        impossible[c] = con.execute(
            f"SELECT count(*) FROM s_raw WHERE {_q(c)} IS NOT NULL AND ({_date(c)}) IS NULL").fetchone()[0]
    report["impossible_dates_set_to_null"] = impossible

    country_name = _sql_map(COUNTRY_NAMES, "country")
    country_iso3 = _sql_map(COUNTRY_ISO3, "country")
    delivery_reasons = ", ".join(f"'{r}'" for r in DELIVERY_CONTACT_REASONS)

    con.execute(f"""
        CREATE TABLE s1 AS
        SELECT
            k.shipment_key,
            o.order_key,
            CAST(try_cast(s.packages AS DOUBLE) AS INTEGER)              AS packages,
            upper(trim(s.carrier))                                       AS carrier,
            upper(trim(s.warehouse_type))                                AS warehouse_type,
            CASE trim(s.network_type) WHEN 'In network' THEN 'IN (Internal)'
                                      WHEN 'Out of network' THEN 'ON (Outsourced)' END AS network_type,
            upper(trim(s.origin_node))                                   AS origin_node,
            upper(trim(s.country))                                       AS country,
            {country_name}                                               AS country_name,
            {country_iso3}                                               AS country_iso3,
            -- postal codes: Excel dropped leading zeros of numeric codes; restore fixed widths
            CASE
              WHEN s.dest_postal_code IS NULL THEN NULL
              WHEN upper(s.country) IN ('DE','ES','FR','IT') AND regexp_full_match(trim(s.dest_postal_code), '[0-9]{{1,5}}')
                   THEN lpad(trim(s.dest_postal_code), 5, '0')
              WHEN upper(s.country) IN ('AT','LU') AND regexp_full_match(trim(s.dest_postal_code), '[0-9]{{1,4}}')
                   THEN lpad(trim(s.dest_postal_code), 4, '0')
              ELSE upper(trim(s.dest_postal_code))
            END                                                          AS dest_postal_code,
            trim(s.dest_postal_code)                                     AS dest_postal_code_raw,
            trim(s.sd_flag)                                              AS sd_flag,
            upper(trim(s.volume_type))                                   AS volume_type,
            {_date('order_day')}            AS order_date,
            {_date('slam_date')}            AS slam_date,
            {_date('ship_day')}             AS ship_date,
            {_date('actual_delivery_day')}  AS delivery_date,
            {_date('external_pdd')}         AS pdd,
            {_date('internal_pdd')}         AS pdd_internal,
            {_date('external_ead')}         AS ead,
            {_date('internal_ead')}         AS ead_internal,
            {_date('last_pdd_made')}        AS last_pdd,
            {_date('clockstop')}            AS clockstop_date,
            upper(trim(s.dea_success))      AS dea_success,
            trim(s.dea_miss_type)           AS dea_miss_type_raw,
            CAST(round(try_cast(s.number_of_reschedules AS DOUBLE)) AS INTEGER) AS reschedules,
            upper(trim(s.scan_X41)) = 'Y'   AS x41_scan,
            upper(trim(s.scan_X42)) = 'Y'   AS x42_scan,
            try_cast(s.c2d AS DOUBLE)       AS c2d_source,
            try_cast(s.c2p AS DOUBLE)       AS c2p_source
        FROM s_raw s
        JOIN keys k USING (sk_hash)
        JOIN okeys o USING (order_id)
    """)

    con.execute(f"""
        CREATE TABLE shipments AS
        WITH c AS (
            SELECT shipment_key, sum(contacts) AS contacts_total,
                   list_sort(list(DISTINCT contact_reason)) AS contact_reasons
            FROM contacts GROUP BY 1
        ), k AS (
            SELECT shipment_key, count(*) AS concession_records,
                   list_sort(list(DISTINCT concession_reason)) AS concession_reasons
            FROM concessions GROUP BY 1
        )
        SELECT
            s.*,
            coalesce(s.last_pdd, s.pdd)                                   AS latest_pdd,
            CASE s.dea_success WHEN 'Y' THEN 'Success' WHEN 'N' THEN 'Miss' ELSE 'Not measured' END AS dea_status,
            CASE WHEN s.dea_success = 'N' THEN s.dea_miss_type_raw END   AS dea_miss_reason,
            s.reschedules > 0                                             AS is_rescheduled,
            s.delivery_date IS NOT NULL                                   AS is_delivered,
            CASE WHEN s.volume_type='SB' THEN 1 WHEN s.volume_type='B' THEN 2 WHEN s.volume_type='M' THEN 3
                 WHEN s.volume_type='S' THEN 4 WHEN s.volume_type='SS' THEN 5 END AS volume_type_rank,
            CASE WHEN s.country IN ('DE','ES','FR','IT') AND s.dest_postal_code IS NOT NULL THEN s.country || '-' || left(s.dest_postal_code, 2)
                 WHEN s.country IN ('AT','LU') AND s.dest_postal_code IS NOT NULL THEN s.country || '-' || left(s.dest_postal_code, 1)
                 WHEN s.country = 'UK' AND s.dest_postal_code IS NOT NULL THEN 'UK-' || regexp_extract(s.dest_postal_code, '^[A-Z]+')
            END                                                           AS postal_area,
            coalesce(c.contacts_total, 0)                                 AS contacts_total,
            coalesce(c.contacts_total, 0) > 0                             AS has_contact,
            coalesce(c.contact_reasons, []::VARCHAR[])                    AS contact_reasons,
            coalesce(k.concession_records, 0)                             AS concession_records,
            coalesce(k.concession_records, 0) > 0                         AS has_concession,
            coalesce(k.concession_reasons, []::VARCHAR[])                 AS concession_reasons,
            list_contains(coalesce(c.contact_reasons, []), 'DNR')
              OR list_contains(coalesce(k.concession_reasons, []), 'Delivered Not Received') AS dnr_flag,
            list_contains(coalesce(c.contact_reasons, []), 'Damages')     AS damage_contact_flag,
            list_has_any(coalesce(c.contact_reasons, []), [{delivery_reasons}]) AS delivery_contact_flag,
            -- speed metrics in days; NULL when the date sequence is invalid (negative duration)
            CASE WHEN s.delivery_date - s.order_date >= 0 THEN s.delivery_date - s.order_date END AS c2d_days,
            CASE WHEN s.pdd - s.order_date >= 0 THEN s.pdd - s.order_date END                     AS c2p_days,
            CASE WHEN s.ship_date - s.order_date >= 0 THEN s.ship_date - s.order_date END         AS c2s_days,
            CASE WHEN s.delivery_date - s.ship_date >= 0 THEN s.delivery_date - s.ship_date END   AS s2d_days,
            CASE WHEN s.slam_date - s.order_date >= 0 THEN s.slam_date - s.order_date END         AS c2slam_days,
            CASE WHEN s.pdd - s.ship_date >= 0 THEN s.pdd - s.ship_date END                       AS s2p_days,
            s.delivery_date - s.pdd                                       AS delivery_delay_days,
            s.delivery_date - coalesce(s.last_pdd, s.pdd)                 AS delay_vs_latest_pdd_days,
            s.delivery_date - s.ead                                       AS ead_error_days,
            CASE WHEN s.delivery_date IS NOT NULL AND s.pdd IS NOT NULL THEN s.delivery_date <= s.pdd END AS on_time_delivery,
            CASE WHEN s.delivery_date IS NOT NULL AND s.pdd IS NOT NULL THEN s.delivery_date <= coalesce(s.last_pdd, s.pdd) END AS on_time_latest_pdd,
            CASE WHEN s.delivery_date IS NOT NULL AND s.ead IS NOT NULL THEN s.delivery_date <= s.ead END AS on_time_vs_ead,
            CASE WHEN s.ead IS NOT NULL AND s.pdd IS NOT NULL THEN s.ead <= s.pdd END AS ead_within_pdd,
            s.clockstop_date IS NOT NULL                                  AS has_clockstop,
            -- data-quality flags (row kept, flag exposed)
            s.ship_date < s.order_date OR s.slam_date < s.order_date      AS dq_ship_before_order,
            s.delivery_date < s.ship_date                                 AS dq_delivery_before_ship,
            s.delivery_date < s.order_date                                AS dq_delivery_before_order,
            s.pdd < s.order_date                                          AS dq_pdd_before_order
        FROM s1 s
        LEFT JOIN c USING (shipment_key)
        LEFT JOIN k USING (shipment_key)
        ORDER BY s.pdd, s.country, s.carrier
    """)
    report["shipments"] = con.execute("SELECT count(*) FROM shipments").fetchone()[0]
    report["orders"] = con.execute("SELECT count(DISTINCT order_key) FROM shipments").fetchone()[0]
    report["contact_records"] = con.execute("SELECT count(*) FROM contacts").fetchone()[0]
    report["concession_records"] = con.execute("SELECT count(*) FROM concessions").fetchone()[0]

    # ------------------------------------------------------------------ 5. quality checks
    def one(sql: str):
        return con.execute(sql).fetchone()[0]

    report["checks"] = {
        "dq_ship_before_order": one("SELECT count(*) FROM shipments WHERE dq_ship_before_order"),
        "dq_delivery_before_ship": one("SELECT count(*) FROM shipments WHERE dq_delivery_before_ship"),
        "dq_delivery_before_order": one("SELECT count(*) FROM shipments WHERE dq_delivery_before_order"),
        "dq_pdd_before_order": one("SELECT count(*) FROM shipments WHERE dq_pdd_before_order"),
        "postal_code_missing": one("SELECT count(*) FROM shipments WHERE dest_postal_code IS NULL"),
        "postal_code_missing_PT": one("SELECT count(*) FROM shipments WHERE dest_postal_code IS NULL AND country='PT'"),
        "postal_code_zero_padded": one("SELECT count(*) FROM shipments WHERE dest_postal_code <> dest_postal_code_raw"),
        "dea_not_measured": one("SELECT count(*) FROM shipments WHERE dea_success IS NULL"),
        "not_delivered": one("SELECT count(*) FROM shipments WHERE NOT is_delivered"),
        "pdd_internal_differs_from_external": one("SELECT count(*) FROM shipments WHERE pdd <> pdd_internal"),
        "c2d_source_matches_derived": one("SELECT count(*) FROM shipments WHERE c2d_source = c2d_days"),
        "c2d_source_mismatch": one("SELECT count(*) FROM shipments WHERE c2d_source <> (delivery_date - order_date)"),
        "c2p_source_matches_external_pdd": one("SELECT count(*) FROM shipments WHERE c2p_source = (pdd - order_date)"),
        "c2p_source_non_null": one("SELECT count(*) FROM shipments WHERE c2p_source IS NOT NULL"),
        "dea_rule_clockstop_le_latest_pdd_agree": one(
            "SELECT count(*) FROM shipments WHERE dea_success IS NOT NULL AND clockstop_date IS NOT NULL "
            "AND (clockstop_date <= latest_pdd) = (dea_success = 'Y')"),
        "dea_rule_evaluable": one(
            "SELECT count(*) FROM shipments WHERE dea_success IS NOT NULL AND clockstop_date IS NOT NULL AND latest_pdd IS NOT NULL"),
        "reschedule_without_x41_x42": one("SELECT count(*) FROM shipments WHERE is_rescheduled AND NOT x41_scan AND NOT x42_scan"),
        "x41_or_x42_without_reschedule": one("SELECT count(*) FROM shipments WHERE NOT is_rescheduled AND (x41_scan OR x42_scan)"),
        "dnr_shipments": one("SELECT count(*) FROM shipments WHERE dnr_flag"),
        "dnr_shipments_not_delivered": one("SELECT count(*) FROM shipments WHERE dnr_flag AND NOT is_delivered"),
        "warehouse_network_inconsistent": one(
            "SELECT count(*) FROM shipments WHERE (warehouse_type='IN') <> (network_type='IN (Internal)')"),
    }
    report["date_ranges"] = {
        c: [str(v) for v in con.execute(f"SELECT min({c}), max({c}) FROM shipments").fetchone()]
        for c in ["order_date", "ship_date", "slam_date", "delivery_date", "pdd", "ead", "last_pdd", "clockstop_date"]
    }
    report["dea_week_excel_corrupted"] = one(
        f"SELECT count(*) FROM raw WHERE {_q('dea_week (pdd week)')} SIMILAR TO '[A-Za-z]{{3}}-[0-9]{{2}}'")

    # ------------------------------------------------------------------ 6. export
    con.execute("ALTER TABLE shipments DROP COLUMN dest_postal_code_raw")
    opts = "(FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 122880)"
    con.execute(f"COPY shipments TO '{(out_dir / 'shipments.parquet').as_posix()}' {opts}")
    con.execute(f"COPY (SELECT * FROM contacts ORDER BY shipment_key) TO '{(out_dir / 'contacts.parquet').as_posix()}' {opts}")
    con.execute(f"COPY (SELECT * FROM concessions ORDER BY shipment_key) TO '{(out_dir / 'concessions.parquet').as_posix()}' {opts}")
    report["output_files_mb"] = {
        p.name: round(p.stat().st_size / 1e6, 2) for p in sorted(out_dir.glob("*.parquet"))
    }
    (out_dir / "quality_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    con.close()
    return report
