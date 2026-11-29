"""DuckDB access layer over the processed Parquet files.

* Views are defined directly on the Parquet files (column pruning + predicate pushdown,
  ~25 MB RAM instead of ~450 MB for an in-memory copy).
* The connection is sandboxed: file access is restricted to ``data/processed``,
  external access (httpfs, COPY, extensions) is disabled and the configuration is locked,
  so even a malicious query that slipped past the SQL validator cannot read other files.
* Every query runs on its own cursor (thread safe for concurrent Streamlit sessions) and
  is interrupted after a timeout.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Sequence

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed"
TABLE_FILES = {
    "shipments": "shipments.parquet",
    "contacts": "contacts.parquet",
    "concessions": "concessions.parquet",
}
DEFAULT_TIMEOUT_S = 20.0

_lock = threading.Lock()
_connection: duckdb.DuckDBPyConnection | None = None


class QueryTimeout(RuntimeError):
    """Raised when a query exceeds its time budget."""


def _create_connection(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    missing = [f for f in TABLE_FILES.values() if not (data_dir / f).exists()]
    if missing:
        raise FileNotFoundError(
            f"Processed data not found ({', '.join(missing)}). Run: python scripts/prepare_data.py"
        )
    con = duckdb.connect(database=":memory:")
    con.execute("SET threads=2")
    con.execute("SET memory_limit='700MB'")
    con.execute("SET preserve_insertion_order=false")
    con.execute(f"SET allowed_directories=['{data_dir.as_posix()}']")
    for view, fname in TABLE_FILES.items():
        con.execute(
            f"CREATE VIEW {view} AS SELECT * FROM read_parquet('{(data_dir / fname).as_posix()}')"
        )
    con.execute("SET enable_external_access=false")
    con.execute("SET autoinstall_known_extensions=false")
    con.execute("SET autoload_known_extensions=false")
    con.execute("SET lock_configuration=true")
    return con


def get_connection() -> duckdb.DuckDBPyConnection:
    """Process-wide sandboxed connection (created lazily, shared by all sessions)."""
    global _connection
    with _lock:
        if _connection is None:
            _connection = _create_connection()
        return _connection


def query_df(sql: str, params: Sequence[Any] | dict | None = None, *,
             timeout_s: float = DEFAULT_TIMEOUT_S) -> pd.DataFrame:
    """Execute a read query and return a DataFrame, interrupting it after ``timeout_s``."""
    cur = get_connection().cursor()
    timer = threading.Timer(timeout_s, cur.interrupt)
    timer.start()
    started = time.perf_counter()
    try:
        return cur.execute(sql, params or []).df()
    except duckdb.InterruptException as err:
        raise QueryTimeout(f"Query exceeded {timeout_s:.0f}s and was cancelled.") from err
    except duckdb.Error as err:
        if time.perf_counter() - started >= timeout_s * 0.98:
            raise QueryTimeout(f"Query exceeded {timeout_s:.0f}s and was cancelled.") from err
        raise
    finally:
        timer.cancel()
        cur.close()


def query_one(sql: str, params: Sequence[Any] | dict | None = None) -> Any:
    df = query_df(sql, params)
    return None if df.empty else df.iat[0, 0]


def table_columns(table: str) -> list[tuple[str, str]]:
    """(column, type) pairs of an analytical view."""
    if table not in TABLE_FILES:
        raise ValueError(table)
    df = query_df(f"DESCRIBE {table}")
    return list(zip(df["column_name"], df["column_type"]))
