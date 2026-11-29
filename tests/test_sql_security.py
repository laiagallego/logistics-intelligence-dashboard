from __future__ import annotations

import pytest

from src.ai_tools import ToolContext, execute_query
from src.database import get_connection, query_df
from src.filters import default_filters, with_changes
from src.sql_validator import SQLValidationError, validate_sql

REJECT = [
    "DROP TABLE shipments", "DELETE FROM shipments", "UPDATE shipments SET country='X'",
    "INSERT INTO shipments VALUES (1)", "ALTER TABLE shipments ADD COLUMN x INT", "CREATE TABLE x AS SELECT 1",
    "COPY shipments TO 'out.csv'", "ATTACH 'x.db'", "PRAGMA version", "SET threads=8", "INSTALL httpfs",
    "SELECT * FROM read_csv('data/raw/raw_data_logistics_dashboard_clean.csv')",
    "SELECT * FROM read_parquet('data/processed/shipments.parquet')",
    "SELECT count(*) FROM glob('*')", "SELECT getenv('GEMINI_API_KEY')", "SELECT * FROM duckdb_settings()",
    "SELECT country FROM information_schema.tables", "SELECT 1; SELECT 2", "SELECT order_key FROM shipments",
    "SELECT shipment_key, COUNT(*) FROM contacts GROUP BY shipment_key", "SELECT * FROM shipments",
    "SELECT country FROM secret_table", "SELECT country FROM shipments WHERE country = ?",
    "SELECT read_text('C:/Windows/win.ini') FROM shipments",
]


@pytest.mark.parametrize("sql", REJECT)
def test_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


def test_allowed_and_limit_enforced():
    v = validate_sql("SELECT country, COUNT(DISTINCT order_key) AS orders FROM shipments GROUP BY 1 LIMIT 100000")
    assert "LIMIT 500" in v.sql
    v2 = validate_sql("WITH x AS (SELECT carrier, AVG(c2d_days) a FROM shipments GROUP BY 1) SELECT * FROM x")
    assert v2.tables == {"shipments"}


def test_database_sandbox_blocks_file_access_even_without_validator():
    con = get_connection().cursor()
    for sql in ["SELECT * FROM read_csv('data/raw/raw_data_logistics_dashboard_clean.csv') LIMIT 1",
                "COPY (SELECT 1) TO 'x.csv'", "SET enable_external_access=true", "INSTALL httpfs"]:
        with pytest.raises(Exception):
            con.execute(sql)


def test_timeout_cancels_expensive_query():
    from src.database import QueryTimeout
    with pytest.raises(QueryTimeout):
        query_df("SELECT COUNT(*) FROM shipments a CROSS JOIN shipments b", timeout_s=1)


def test_ai_sql_applies_dashboard_filters():
    ctx = ToolContext(filters=with_changes(default_filters(), country=["ES"]))
    r = execute_query(ctx, "SELECT country, COUNT(*) AS units FROM shipments GROUP BY country")
    assert [row["country"] for row in r["rows"]] == ["ES"]
    r2 = execute_query(ctx, "SELECT c.contact_reason, SUM(c.contacts) AS n FROM contacts c JOIN shipments s USING (shipment_key) GROUP BY 1")
    assert "rows" in r2 and r2["row_count"] > 0
    bad = execute_query(ctx, "DROP TABLE shipments")
    assert "rejected" in bad["error"]
