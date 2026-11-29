from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RAW = ROOT / "data" / "raw" / "raw_data_logistics_dashboard_clean.csv"
SHIPMENT_COLS = [
    "fulfillment_shipment_id", "shipments", "packages", "order_id", "carrier", "warehouse_type", "network_type",
    "origin_node", "dest_postal_code", "country", "sd_flag", "order_day", "ship_day", "slam_date", "dea_miss_type",
    "dea_success", "actual_delivery_day", "external_ead", "internal_ead", "dea_week (pdd week)", "external_pdd",
    "internal_pdd", "last_pdd_made", "clockstop", "volume_type", "number_of_reschedules", "scan_X41", "scan_X42",
    "c2d", "c2p",
]


@pytest.fixture(scope="session")
def raw_con():
    """Independent DuckDB connection on the RAW csv (skipped when the raw file is not present)."""
    if not RAW.exists():
        pytest.skip("raw CSV not available (only processed data is deployed)")
    con = duckdb.connect()
    con.execute(f"CREATE TABLE raw AS SELECT * FROM read_csv('{RAW.as_posix()}', all_varchar=true, header=true)")
    cols = ", ".join('"' + c + '"' for c in SHIPMENT_COLS)
    # Independent shipment grain: distinct shipment-level attributes
    con.execute(f"CREATE TABLE ship AS SELECT DISTINCT {cols} FROM raw")
    con.execute(f"""CREATE TABLE contact_rec AS SELECT DISTINCT {cols}, contact_cs_bucket,
                   try_cast(number_of_contacts AS DOUBLE) AS n FROM raw WHERE contact_cs_bucket IS NOT NULL""")
    con.execute(f"""CREATE TABLE conc_rec AS SELECT DISTINCT {cols}, concession_bucket_l1
                   FROM raw WHERE concession_bucket_l1 IS NOT NULL""")
    yield con
    con.close()
