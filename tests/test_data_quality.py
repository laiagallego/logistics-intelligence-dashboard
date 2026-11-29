"""Data validation of the processed Parquet tables."""
from __future__ import annotations

import json

from src.database import DATA_DIR, query_one


def test_record_counts_match_report():
    rep = json.loads((DATA_DIR / "quality_report.json").read_text(encoding="utf-8"))
    assert query_one("SELECT COUNT(*) FROM shipments") == rep["shipments"] == 955_828
    assert query_one("SELECT COUNT(DISTINCT order_key) FROM shipments") == rep["orders"]
    assert query_one("SELECT COUNT(*) FROM contacts") == rep["contact_records"]
    assert query_one("SELECT COUNT(*) FROM concessions") == rep["concession_records"]
    assert rep["raw_rows"] == 971_618


def test_shipment_key_unique_and_bridges_valid():
    assert query_one("SELECT COUNT(*) - COUNT(DISTINCT shipment_key) FROM shipments") == 0
    assert query_one("SELECT COUNT(*) FROM contacts WHERE shipment_key NOT IN (SELECT shipment_key FROM shipments)") == 0
    assert query_one("SELECT COUNT(*) FROM concessions WHERE shipment_key NOT IN (SELECT shipment_key FROM shipments)") == 0


def test_types_and_identifier_preservation():
    from src.database import table_columns
    types = dict(table_columns("shipments"))
    assert types["dest_postal_code"] == "VARCHAR"
    assert types["pdd"] == "DATE" and types["order_date"] == "DATE"
    assert types["shipment_key"] == "BIGINT"
    assert "order_id" not in types and "fulfillment_shipment_id" not in types  # raw identifiers not published
    # leading zeros restored on numeric postal codes
    assert query_one("SELECT COUNT(*) FROM shipments WHERE country IN ('DE','ES','FR','IT') AND length(dest_postal_code) <> 5") == 0
    assert query_one("SELECT COUNT(*) FROM shipments WHERE dest_postal_code = '08025'") > 0


def test_missing_values_not_zero_filled():
    # undelivered units keep NULL delivery date and NULL C2D (not 0)
    assert query_one("SELECT COUNT(*) FROM shipments WHERE NOT is_delivered AND c2d_days IS NOT NULL") == 0
    assert query_one("SELECT COUNT(*) FROM shipments WHERE NOT is_delivered") > 60_000
    # DEA not measured stays NULL
    assert query_one("SELECT COUNT(*) FROM shipments WHERE dea_success IS NULL") == 33_134


def test_no_negative_speed_metrics_and_dates_in_range():
    for c in ("c2d_days", "c2p_days", "c2s_days", "s2d_days", "c2slam_days", "s2p_days"):
        assert query_one(f"SELECT COUNT(*) FROM shipments WHERE {c} < 0") == 0, c
    assert query_one("SELECT MIN(pdd) FROM shipments").year >= 2023
    assert query_one("SELECT MAX(last_pdd) FROM shipments").year <= 2025


def test_categorical_standardisation():
    assert set(query_one("SELECT list(DISTINCT network_type) FROM shipments")) == {"IN (Internal)", "ON (Outsourced)"}
    assert set(query_one("SELECT list(DISTINCT volume_type) FROM shipments")) == {"SB", "B", "M", "S", "SS"}
    assert query_one("SELECT COUNT(*) FROM shipments WHERE (warehouse_type = 'IN') <> (network_type = 'IN (Internal)')") == 0


def test_dea_miss_reason_only_for_misses():
    assert query_one("SELECT COUNT(*) FROM shipments WHERE dea_miss_reason IS NOT NULL AND dea_success <> 'N'") == 0
