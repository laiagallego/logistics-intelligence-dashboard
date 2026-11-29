"""KPI query engine built on the semantic layer.

All functions return pandas DataFrames / dicts of aggregated values only (never raw rows
with identifiers). Results are cached by Streamlit in ``src/cache.py`` wrappers.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable

import pandas as pd

from .database import query_df
from .filters import build_where, date_column, normalise
from .semantic_layer import DATE_DIMENSIONS, DIMENSIONS, METRICS, metric

MAX_GROUPS = 2000


def _metric_select(keys: Iterable[str], overrides: dict[str, str] | None = None) -> str:
    overrides = overrides or {}
    parts = []
    for k in keys:
        m = metric(k)
        parts.append(f"{overrides.get(k, m.sql)} AS \"{k}\"")
    return ", ".join(parts)


def _source_for(dims: list[str]) -> tuple[str, dict[str, str]]:
    """FROM clause and metric overrides; reason dimensions join the bridge tables."""
    list_dims = [d for d in dims if DIMENSIONS[d].kind == "list"]
    if len(list_dims) > 1:
        raise ValueError("Only one reason dimension (contact or concession reason) can be used at a time.")
    if not list_dims:
        return "shipments", {}
    if list_dims[0] == "contact_reason":
        src = ("(SELECT s.*, c.contact_reason, c.reason_contacts FROM shipments s JOIN "
               "(SELECT shipment_key, contact_reason, SUM(contacts) AS reason_contacts FROM contacts GROUP BY ALL) c "
               "USING (shipment_key))")
        return src, {"contacts": "SUM(reason_contacts)",
                     "cpu": "SUM(reason_contacts)::DOUBLE / NULLIF(COUNT(*), 0)"}
    src = "(SELECT s.*, k.concession_reason FROM shipments s JOIN concessions k USING (shipment_key))"
    return src, {"concessions": "COUNT(*)"}


def kpis(keys: list[str], filters: dict[str, Any], date_range: tuple[date, date] | None = None) -> dict[str, Any]:
    """Scalar KPI values for the filtered population."""
    where, params = build_where(filters, date_range=date_range)
    # DISTINCT aggregates disable DuckDB's parallel aggregation for the whole query; run them separately.
    distinct = [k for k in keys if "DISTINCT" in metric(k).sql]
    plain = [k for k in keys if k not in distinct]
    out: dict[str, Any] = {}
    for group in (plain, distinct):
        if group:
            df = query_df(f"SELECT {_metric_select(group)} FROM shipments WHERE {where}", params)
            out.update({k: (None if pd.isna(df.at[0, k]) else df.at[0, k]) for k in group})
    return {k: out[k] for k in keys}


def time_bucket_sql(granularity: str, col: str) -> str:
    if granularity not in ("day", "week", "month", "quarter", "year"):
        raise ValueError(granularity)
    return f"CAST(date_trunc('{granularity}', {col}) AS DATE)"


def grouped(keys: list[str], filters: dict[str, Any], dims: list[str] | None = None, *,
            granularity: str | None = None, min_sample: int = 0, order_by: str | None = None,
            ascending: bool = False, top_n: int | None = None) -> pd.DataFrame:
    """Metrics grouped by dimensions and/or a time bucket.

    Columns: [period?] + dims + ``n_units`` + metric keys.
    """
    dims = list(dims or [])
    for d in dims:
        if d not in DIMENSIONS:
            raise KeyError(f"Unknown dimension '{d}'. Available: {', '.join(DIMENSIONS)}")
    f = normalise(filters)
    src, overrides = _source_for(dims)
    where, params = build_where(f)
    group_exprs, select_exprs = [], []
    if granularity:
        dcol = date_column(f)
        select_exprs.append(f"{time_bucket_sql(granularity, dcol)} AS period")
        group_exprs.append("period")
        where = f"({where}) AND {dcol} IS NOT NULL"
    for d in dims:
        select_exprs.append(f"{DIMENSIONS[d].sql} AS \"{d}\"")
        group_exprs.append(f'"{d}"')
    metric_sql = _metric_select([k for k in keys if k != "n_units"], overrides)
    sel = ", ".join(select_exprs + ["COUNT(*) AS n_units"] + ([metric_sql] if metric_sql else []))
    sql = f"SELECT {sel} FROM {src} WHERE {where}"
    if group_exprs:
        sql += " GROUP BY " + ", ".join(group_exprs)
    if min_sample:
        sql += f" HAVING COUNT(*) >= {int(min_sample)}"
    if order_by:
        parts = order_by.strip().replace('"', "").split()
        if len(parts) == 2 and parts[1].upper() in ("ASC", "DESC"):  # tolerate SQL-style "metric DESC"
            order_by, ascending = parts[0], parts[1].upper() == "ASC"
        if order_by not in keys and order_by not in ("n_units", "period", *dims):
            raise ValueError(order_by)
        sql += f' ORDER BY "{order_by}" {"ASC" if ascending else "DESC"} NULLS LAST'
    elif granularity:
        sql += " ORDER BY period"
    else:
        sql += " ORDER BY n_units DESC"
    sql += f" LIMIT {int(top_n) if top_n else MAX_GROUPS}"
    return query_df(sql, params)


def ordered_categories(dim: str, filters: dict[str, Any]) -> list[str]:
    """Natural ordering for ordinal dimensions (volume type, delay bucket, …)."""
    d = DIMENSIONS[dim]
    if not d.order_sql:
        return []
    src, _ = _source_for([dim])
    where, params = build_where(filters)
    df = query_df(f"SELECT {d.sql} AS v FROM {src} WHERE {where} GROUP BY 1 ORDER BY {d.order_sql}", params)
    return df["v"].astype(str).tolist()


MEASURE_COLUMNS: set[str] = {m.measure_column for m in METRICS.values() if m.measure_column} | {
    "packages", "reschedules", "contacts_total", "ead_error_days", "delay_vs_latest_pdd_days"}


def _check_measure(column: str) -> None:
    if column not in MEASURE_COLUMNS:
        raise ValueError(f"Column '{column}' is not a numeric measure. Available: {', '.join(sorted(MEASURE_COLUMNS))}")


def distribution_stats(column: str, filters: dict[str, Any], by: str | None = None) -> pd.DataFrame:
    """Mean/median/min/max/std/P90/P95 of a numeric measure (days)."""
    _check_measure(column)
    where, params = build_where(filters)
    by_sel = f"{DIMENSIONS[by].sql} AS \"{by}\", " if by else ""
    sql = f"""
        SELECT {by_sel}
            COUNT({column}) AS n, AVG({column}) AS mean, MEDIAN({column}) AS median,
            MIN({column}) AS min, MAX({column}) AS max, STDDEV_SAMP({column}) AS std,
            QUANTILE_CONT({column}, 0.9) AS p90, QUANTILE_CONT({column}, 0.95) AS p95
        FROM shipments WHERE {where} AND {column} IS NOT NULL
        {'GROUP BY 1 ORDER BY n DESC' if by else ''}
    """
    return query_df(sql, params)


def histogram(column: str, filters: dict[str, Any], *, clip: tuple[float, float] | None = None,
              by: str | None = None) -> pd.DataFrame:
    """Value counts of an integer-day measure (pre-aggregated: never ships raw rows to the browser)."""
    _check_measure(column)
    where, params = build_where(filters)
    lo, hi = clip if clip else (-30, 60)
    by_sel = f", {DIMENSIONS[by].sql} AS \"{by}\"" if by else ""
    sql = f"""
        SELECT greatest(least({column}, {hi}), {lo}) AS value{by_sel}, COUNT(*) AS n
        FROM shipments WHERE {where} AND {column} IS NOT NULL
        GROUP BY ALL ORDER BY 1
    """
    return query_df(sql, params)


def box_stats(column: str, filters: dict[str, Any], by: str) -> pd.DataFrame:
    """Quartiles per group for server-side box plots (q1, median, q3, whiskers at P5/P95)."""
    _check_measure(column)
    where, params = build_where(filters)
    sql = f"""
        SELECT {DIMENSIONS[by].sql} AS grp, COUNT({column}) AS n,
               QUANTILE_CONT({column}, 0.05) AS lower, QUANTILE_CONT({column}, 0.25) AS q1,
               MEDIAN({column}) AS median, QUANTILE_CONT({column}, 0.75) AS q3,
               QUANTILE_CONT({column}, 0.95) AS upper, AVG({column}) AS mean
        FROM shipments WHERE {where} AND {column} IS NOT NULL
        GROUP BY 1 HAVING COUNT({column}) >= 30 ORDER BY n DESC LIMIT 40
    """
    return query_df(sql, params)


def reason_pareto(kind: str, filters: dict[str, Any]) -> pd.DataFrame:
    """Contacts (or concession records) by reason with share and cumulative share."""
    where, params = build_where(filters)
    if kind == "contact":
        sql = f"""
            SELECT c.contact_reason AS reason, SUM(c.contacts) AS value, COUNT(DISTINCT c.shipment_key) AS units
            FROM contacts c JOIN (SELECT shipment_key FROM shipments WHERE {where}) s USING (shipment_key)
            GROUP BY 1 ORDER BY value DESC
        """
    elif kind == "concession":
        sql = f"""
            SELECT k.concession_reason AS reason, COUNT(*) AS value, COUNT(DISTINCT k.shipment_key) AS units
            FROM concessions k JOIN (SELECT shipment_key FROM shipments WHERE {where}) s USING (shipment_key)
            GROUP BY 1 ORDER BY value DESC
        """
    elif kind == "dea_miss":
        sql = f"""
            SELECT dea_miss_reason AS reason, COUNT(*) AS value, COUNT(*) AS units
            FROM shipments WHERE {where} AND dea_success = 'N' GROUP BY 1 ORDER BY value DESC
        """
    else:
        raise ValueError(kind)
    df = query_df(sql, params)
    if not df.empty:
        total = df["value"].sum()
        df["share"] = df["value"] / total if total else 0
        df["cumulative_share"] = df["share"].cumsum()
    return df


def date_bounds(date_col: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Min/max of a date column plus the last 'reliable' date.

    The reliable end is the last date whose daily volume is at least 20% of the median daily
    volume, so trailing days with only a handful of units (orders stop on 2024-11-14 while PDDs
    run into December) are not used as the default comparison anchor.
    """
    f = normalise(filters or {})
    f["date_dim"] = next((k for k, v in DATE_DIMENSIONS.items() if v[1] == date_col), "pdd")
    where, params = build_where(f, ignore={"date"})
    df = query_df(f"""
        WITH d AS (SELECT {date_col} AS d, COUNT(*) n FROM shipments WHERE {where} AND {date_col} IS NOT NULL GROUP BY 1),
             m AS (SELECT MEDIAN(n) med FROM d)
        SELECT (SELECT min(d) FROM d) AS min_d, (SELECT max(d) FROM d) AS max_d,
               (SELECT max(d) FROM d, m WHERE n >= 0.2 * med) AS reliable_end,
               (SELECT min(d) FROM d, m WHERE n >= 0.2 * med) AS reliable_start
    """, params)
    row = df.iloc[0]
    conv = lambda v: None if pd.isna(v) else pd.Timestamp(v).date()  # noqa: E731
    return {"min": conv(row.min_d), "max": conv(row.max_d),
            "reliable_end": conv(row.reliable_end), "reliable_start": conv(row.reliable_start)}


def distinct_values(column: str, filters: dict[str, Any] | None = None, *, ignore_key: str | None = None,
                    search: str | None = None, limit: int = 500) -> list[str]:
    """Values available for a filter given the OTHER active filters (dependent filters)."""
    from .filters import LIST_FILTERS, REASON_FILTERS
    if column in REASON_FILTERS:
        table, col = ("contacts", "contact_reason") if column == "contact_reason" else ("concessions", "concession_reason")
        where, params = build_where(filters or {}, ignore={ignore_key or column})
        sql = (f"SELECT {col} AS v FROM {table} WHERE shipment_key IN (SELECT shipment_key FROM shipments WHERE {where}) "
               f"GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT {int(limit)}")
        return [str(v) for v in query_df(sql, params)["v"].tolist()]
    if column not in LIST_FILTERS:
        raise ValueError(column)
    col = LIST_FILTERS[column][1]
    where, params = build_where(filters or {}, ignore={ignore_key or column})
    if search:
        where += f" AND {col} ILIKE ?"
        params = [*params, f"%{search}%"]
    sql = (f"SELECT {col} AS v FROM shipments WHERE {where} AND {col} IS NOT NULL "
           f"GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT {int(limit)}")
    return [str(v) for v in query_df(sql, params)["v"].tolist()]
