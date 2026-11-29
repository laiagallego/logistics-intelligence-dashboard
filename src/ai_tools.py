"""Structured tools exposed to the AI assistant (Gemini function calling).

Every numeric answer comes from these tools, which use the same semantic layer and filter
engine as the dashboard. Tools never return row-level identifiers: only schema metadata,
allowed category values and aggregated results (max ``MAX_ROWS_TO_MODEL`` rows).

Dashboard-control tools (set_filters, navigate_page, …) mutate a :class:`ToolContext`;
the chat panel applies the resulting state to ``st.session_state`` after the turn, so the
assistant and the manual controls always share one state.
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

import numpy as np
import pandas as pd
import sqlglot
from sqlglot import exp

from . import metrics as M
from . import time_analysis as T
from .database import QueryTimeout, query_df
from .filters import (BOOL_FILTERS, CALENDAR_FILTERS, LIST_FILTERS, REASON_FILTERS, active_filters, build_where,
                      default_filters, normalise)
from .semantic_layer import (AGGREGATIONS, DATE_DIMENSIONS, DIMENSIONS, GRANULARITIES, MEASURES, METRICS,
                             UNAVAILABLE_METRICS, metric)
from .sql_validator import SQLValidationError, validate_sql

MAX_ROWS_TO_MODEL = 50
PAGE_KEYS = ["executive", "delivery", "network", "customer", "geography", "explorer", "quality", "assistant"]
CHART_TYPES = ["line", "bar", "stacked_bar", "grouped_bar", "area", "scatter", "heatmap", "treemap", "pareto",
               "histogram", "box", "table"]
FILTER_KEYS = [*LIST_FILTERS, *REASON_FILTERS, *BOOL_FILTERS, *CALENDAR_FILTERS, "date_from", "date_to"]


@dataclass
class ToolContext:
    filters: dict[str, Any]
    explorer: dict[str, Any] | None = None
    filters_changed: bool = False
    navigate_to: str | None = None
    explorer_changed: bool = False
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)


# ------------------------------------------------------------------------------ helpers
def _clean(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if math.isnan(v) else round(float(v), 6)
    if isinstance(v, (pd.Timestamp, date)):
        return str(v)[:10]
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_clean(x) for x in v]
    return v


def _records(df: pd.DataFrame, limit: int = MAX_ROWS_TO_MODEL) -> list[dict[str, Any]]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.head(limit).to_dict("records")]


def _merge_filters(base: dict[str, Any], extra: dict[str, Any] | None) -> dict[str, Any]:
    f = copy.deepcopy(normalise(base))
    for k, v in (extra or {}).items():
        if k in f:
            f[k] = v
    return normalise(f)


def _validate_filter_values(changes: dict[str, Any]) -> list[str]:
    """Return warnings for unknown keys/values (values are checked against the data)."""
    warnings = []
    for k, v in changes.items():
        if k not in FILTER_KEYS and k not in ("date_dim", "granularity"):
            warnings.append(f"Unknown filter '{k}' ignored. Valid: {', '.join(FILTER_KEYS)}")
            continue
        if k in LIST_FILTERS or k in REASON_FILTERS:
            known = set(M.distinct_values(k, {}, limit=50000))
            bad = [x for x in (v or []) if str(x) not in known]
            if bad:
                warnings.append(f"Values not found for {k}: {bad}. Use get_available_values('{k}').")
    return warnings


def _filters_summary(f: dict[str, Any]) -> dict[str, Any]:
    s = active_filters(f)
    s["Date perspective"] = DATE_DIMENSIONS[f["date_dim"]][0]
    return s


def _metric_meta(keys: list[str]) -> dict[str, dict[str, Any]]:
    return {k: {"label": metric(k).label, "unit": metric(k).unit,
                "higher_is_better": metric(k).higher_is_better} for k in keys}


# ------------------------------------------------------------------------------ tools
def get_dataset_schema(ctx: ToolContext) -> dict:
    return {
        "grain": "Table 'shipments' has ONE ROW PER SHIPMENT (= unit/item). 955,828 units, 947,788 orders, 2024 data. "
                 "'contacts' = one row per (shipment_key, contact_reason) with column contacts (count). "
                 "'concessions' = one row per (shipment_key, concession_reason). Join on shipment_key.",
        "date_dimensions": {k: v[0] for k, v in DATE_DIMENSIONS.items()},
        "metrics": {k: f"{m.label} [{m.unit}]" for k, m in METRICS.items()},
        "measure_keys": "stat:<measure>:<agg> with measures " + ", ".join(MEASURES) + " and aggs " + ", ".join(AGGREGATIONS),
        "dimensions": {k: d.label for k, d in DIMENSIONS.items()},
        "filters": {**{k: f"list of {v[0]} values" for k, v in {**LIST_FILTERS, **REASON_FILTERS}.items()},
                    **{k: f"true/false/null ({v[0]})" for k, v in BOOL_FILTERS.items()},
                    **{k: f"list of ints ({v[0]})" for k, v in CALENDAR_FILTERS.items()},
                    "date_from": "YYYY-MM-DD", "date_to": "YYYY-MM-DD"},
        "unavailable_metrics": UNAVAILABLE_METRICS,
    }


def get_available_values(ctx: ToolContext, field_name: str, search: str | None = None) -> dict:
    if field_name not in LIST_FILTERS and field_name not in REASON_FILTERS:
        return {"error": f"'{field_name}' has no value list. Use one of: {', '.join([*LIST_FILTERS, *REASON_FILTERS])}"}
    vals = M.distinct_values(field_name, {}, search=search, limit=60)
    return {"field": field_name, "values_by_volume": vals, "truncated": len(vals) >= 60}


def get_current_filters(ctx: ToolContext) -> dict:
    return {"active_filters": _filters_summary(ctx.filters),
            "raw": {k: _clean(v) for k, v in normalise(ctx.filters).items() if v not in (None, [])}}


def set_filters(ctx: ToolContext, filters: dict[str, Any], replace: bool = False) -> dict:
    warnings = _validate_filter_values(filters)
    base = default_filters() if replace else ctx.filters
    if replace:
        base["date_dim"] = ctx.filters.get("date_dim", "pdd")
    new = _merge_filters(base, {k: v for k, v in filters.items() if k in FILTER_KEYS or k in ("date_dim", "granularity")})
    ctx.filters = new
    ctx.filters_changed = True
    n = M.kpis(["shipments"], new)["shipments"]
    return {"applied": True, "active_filters": _filters_summary(new), "matching_units": _clean(n), "warnings": warnings}


def remove_filters(ctx: ToolContext, keys: list[str]) -> dict:
    f = copy.deepcopy(ctx.filters)
    for k in keys:
        if k in ("date", "date_range"):
            f["date_from"] = f["date_to"] = None
        elif k in BOOL_FILTERS:
            f[k] = None
        elif k in f:
            f[k] = None if k in ("date_from", "date_to") else []
    ctx.filters = normalise(f)
    ctx.filters_changed = True
    return {"removed": keys, "active_filters": _filters_summary(ctx.filters)}


def clear_filters(ctx: ToolContext) -> dict:
    keep = {k: ctx.filters.get(k) for k in ("date_dim", "granularity")}
    ctx.filters = normalise({**default_filters(), **keep})
    ctx.filters_changed = True
    return {"cleared": True}


def set_date_range(ctx: ToolContext, start: str | None, end: str | None) -> dict:
    col = DATE_DIMENSIONS[ctx.filters["date_dim"]][1]
    b = M.date_bounds(col)
    out = set_filters(ctx, {"date_from": start, "date_to": end})
    f = ctx.filters
    if f["date_from"] and b["max"] and f["date_from"] > b["max"] or f["date_to"] and b["min"] and f["date_to"] < b["min"]:
        out["warning"] = f"No data in this range. Available {DATE_DIMENSIONS[f['date_dim']][0]}: {b['min']} → {b['max']}."
    out["available_range"] = [str(b["min"]), str(b["max"])]
    return out


def set_date_dimension(ctx: ToolContext, date_dimension: str) -> dict:
    if date_dimension not in DATE_DIMENSIONS:
        return {"error": f"Use one of {list(DATE_DIMENSIONS)}"}
    ctx.filters = _merge_filters(ctx.filters, {"date_dim": date_dimension})
    ctx.filters_changed = True
    return {"date_dimension": DATE_DIMENSIONS[date_dimension][0]}


def set_time_granularity(ctx: ToolContext, granularity: str) -> dict:
    if granularity not in GRANULARITIES:
        return {"error": f"Use one of {list(GRANULARITIES)}"}
    ctx.filters = _merge_filters(ctx.filters, {"granularity": granularity})
    ctx.filters_changed = True
    if ctx.explorer is not None:
        ctx.explorer["granularity"] = granularity
        ctx.explorer_changed = True
    return {"granularity": granularity}


def navigate_page(ctx: ToolContext, page: str) -> dict:
    if page not in PAGE_KEYS:
        return {"error": f"Unknown page. Use one of {PAGE_KEYS}"}
    ctx.navigate_to = page
    return {"navigating_to": page}


def calculate_kpi(ctx: ToolContext, metrics: list[str], group_by: list[str] | None = None,
                  granularity: str | None = None, extra_filters: dict | None = None,
                  use_dashboard_filters: bool = True, order_by: str | None = None, ascending: bool = False,
                  top_n: int | None = None, min_sample: int = 0) -> dict:
    for k in metrics:
        metric(k)  # raises a helpful KeyError
    base = ctx.filters if use_dashboard_filters else {**default_filters(), "date_dim": ctx.filters["date_dim"]}
    f = _merge_filters(base, extra_filters)
    if not group_by and not granularity:
        vals = M.kpis(metrics, f)
        n = M.kpis(["shipments"], f)["shipments"]
        return {"values": {k: _clean(v) for k, v in vals.items()}, "units_in_scope": _clean(n),
                "metrics": _metric_meta(metrics), "filters_used": _filters_summary(f)}
    df = M.grouped(metrics, f, group_by or [], granularity=granularity, min_sample=min_sample,
                   order_by=order_by, ascending=ascending, top_n=top_n or (None if granularity else 50))
    return {"rows": _records(df), "row_count": len(df), "truncated": len(df) > MAX_ROWS_TO_MODEL,
            "metrics": _metric_meta(metrics), "filters_used": _filters_summary(f),
            "note": "n_units = sample size (units) of each group."}


def rank_entities(ctx: ToolContext, metric_key: str, dimension: str, top_n: int = 10, ascending: bool = False,
                  min_sample: int = 100, extra_filters: dict | None = None) -> dict:
    m = metric(metric_key)
    f = _merge_filters(ctx.filters, extra_filters)
    df = M.grouped([metric_key, "shipments"], f, [dimension], min_sample=min_sample, order_by=metric_key,
                   ascending=ascending, top_n=top_n)
    overall = M.kpis([metric_key], f)[metric_key]
    direction = ("best" if (not ascending) == bool(m.higher_is_better) else "worst") if m.higher_is_better is not None else ""
    return {"ranking": _records(df), "overall_value": _clean(overall), "metric": _metric_meta([metric_key]),
            "order": "ascending" if ascending else "descending", "interpretation": direction,
            "min_sample_units": min_sample, "filters_used": _filters_summary(f)}


def compare_periods(ctx: ToolContext, metrics: list[str], mode: str = "mom", current_start: str | None = None,
                    current_end: str | None = None, previous_start: str | None = None,
                    previous_end: str | None = None, extra_filters: dict | None = None,
                    group_by: str | None = None) -> dict:
    if mode not in T.COMPARISONS:
        return {"error": f"mode must be one of {list(T.COMPARISONS)}"}
    f = _merge_filters(ctx.filters, extra_filters)
    d = lambda s: date.fromisoformat(s) if s else None  # noqa: E731
    cur = (d(current_start), d(current_end)) if current_start and current_end else None
    prev = (d(previous_start), d(previous_end)) if previous_start and previous_end else None
    anchor = cur[1] if cur and mode != "custom" else None
    if group_by:
        if group_by not in DIMENSIONS:
            return {"error": f"Unknown dimension {group_by}"}
        res = T.compare(metrics, f, mode, anchor=anchor, current=cur, previous=prev)
        p = res.get("periods")
        if p is None:
            return {"error": res.get("error")}
        out_rows = []
        if p.available:
            fc = {**f}
            g_cur = M.grouped(metrics, {**fc, "date_from": p.current[0], "date_to": p.current[1]}, [group_by], min_sample=30)
            g_prev = M.grouped(metrics, {**fc, "date_from": p.previous[0], "date_to": p.previous[1]}, [group_by], min_sample=30)
            mg = g_cur.merge(g_prev, on=group_by, how="outer", suffixes=("_current", "_previous"))
            for k in metrics:
                mg[f"{k}_change"] = mg[f"{k}_current"] - mg[f"{k}_previous"]
            out_rows = _records(mg.sort_values(f"{metrics[0]}_change", ascending=False))
        return {"current_period": p.label_current, "previous_period": p.label_previous, "available": p.available,
                "notes": p.notes, "rows": out_rows, "metrics": _metric_meta(metrics),
                "note": "*_change for pct metrics is in fraction units (0.01 = 1 percentage point).",
                "filters_used": _filters_summary(f)}
    res = T.compare(metrics, f, mode, anchor=anchor, current=cur, previous=prev)
    p = res.get("periods")
    if p is None:
        return {"error": res.get("error")}
    return {"mode": T.COMPARISONS[mode], "current_period": p.label_current, "previous_period": p.label_previous,
            "available": p.available, "notes": p.notes,
            "rows": [{k: _clean(v) for k, v in r.items()} for r in res["rows"]],
            "filters_used": _filters_summary(f)}


def analyze_trend(ctx: ToolContext, metric_key: str, granularity: str = "week", dimension: str | None = None,
                  extra_filters: dict | None = None) -> dict:
    f = _merge_filters(ctx.filters, extra_filters)
    df = M.grouped([metric_key], f, [dimension] if dimension else [], granularity=granularity)
    if df.empty:
        return {"error": "No data for these filters."}
    b = M.date_bounds(DATE_DIMENSIONS[f["date_dim"]][1], f)
    out: dict[str, Any] = {"metric": _metric_meta([metric_key]), "granularity": granularity,
                           "filters_used": _filters_summary(f), "reliable_end": str(b["reliable_end"])}
    def summarise(sub: pd.DataFrame) -> dict:
        sub = sub[sub["n_units"] >= max(30, sub["n_units"].median() * 0.1)].dropna(subset=[metric_key])
        if len(sub) < 2:
            return {"points": _records(sub)}
        y = sub[metric_key].astype(float).values
        x = np.arange(len(y))
        slope = float(np.polyfit(x, y, 1)[0])
        z = (y - y.mean()) / (y.std() or 1)
        anomalies = sub.loc[np.abs(z) > 2, ["period", metric_key, "n_units"]]
        return {"first": _clean(y[0]), "last": _clean(y[-1]), "mean": _clean(y.mean()),
                "slope_per_period": _clean(slope),
                "best_period": _records(sub.loc[[sub[metric_key].idxmax()], ["period", metric_key]])[0],
                "worst_period": _records(sub.loc[[sub[metric_key].idxmin()], ["period", metric_key]])[0],
                "anomalies_abs_z_gt_2": _records(anomalies, 10), "points": _records(sub, 60),
                "excluded_low_volume_periods": int(len(df) - len(sub)) if not dimension else None}
    if dimension:
        out["by_group"] = {str(g): summarise(sub.drop(columns=[dimension]))
                           for g, sub in list(df.groupby(dimension))[:8]}
    else:
        out.update(summarise(df))
    return out


def _filtered_sql(sql: str, f: dict[str, Any]) -> tuple[str, list[Any]]:
    """Rewrite table references so the query runs on the dashboard-filtered population."""
    where, params = build_where(f)
    tree = sqlglot.parse_one(sql, read="duckdb")
    for t in tree.find_all(exp.Table):
        name = t.name.lower()
        if name in ("shipments", "contacts", "concessions"):
            alias = t.alias or name
            t.set("this", exp.to_identifier(f"__f_{name}"))
            t.set("alias", exp.TableAlias(this=exp.to_identifier(alias)))
    body = tree.sql(dialect="duckdb")
    prefix = (f"WITH __f_shipments AS (SELECT * FROM shipments WHERE {where}), "
              "__f_contacts AS (SELECT * FROM contacts WHERE shipment_key IN (SELECT shipment_key FROM __f_shipments)), "
              "__f_concessions AS (SELECT * FROM concessions WHERE shipment_key IN (SELECT shipment_key FROM __f_shipments)) ")
    if body.upper().startswith("WITH "):
        body = ", " + body[5:]
        return prefix.rstrip() + body, params
    return prefix + body, params


def execute_query(ctx: ToolContext, sql: str, apply_dashboard_filters: bool = True, purpose: str = "") -> dict:
    """Validated, read-only Text-to-SQL over shipments/contacts/concessions."""
    try:
        v = validate_sql(sql, limit=200)
        if apply_dashboard_filters:
            final_sql, params = _filtered_sql(v.sql, ctx.filters)
        else:
            final_sql, params = v.sql, []
        df = query_df(final_sql, params, timeout_s=15)
    except SQLValidationError as err:
        return {"error": f"Query rejected by the SQL validator: {err}"}
    except QueryTimeout as err:
        return {"error": str(err)}
    except Exception as err:  # duckdb errors: return message without internals
        return {"error": f"Query failed: {str(err).splitlines()[0][:300]}"}
    ctx.artifacts.append({"kind": "sql_table", "title": purpose or "Query result", "sql": v.sql,
                          "data": _records(df, 200), "filters_applied": apply_dashboard_filters})
    return {"rows": _records(df), "row_count": len(df), "columns": list(df.columns),
            "dashboard_filters_applied": apply_dashboard_filters,
            "filters_used": _filters_summary(ctx.filters) if apply_dashboard_filters else "none"}


def create_chart(ctx: ToolContext, chart_type: str, metrics: list[str], dimension: str | None = None,
                 secondary_dimension: str | None = None, granularity: str | None = None, title: str | None = None,
                 extra_filters: dict | None = None, top_n: int | None = None, min_sample: int = 0) -> dict:
    if chart_type not in CHART_TYPES:
        return {"error": f"chart_type must be one of {CHART_TYPES}"}
    for k in metrics:
        metric(k)
    for d in (dimension, secondary_dimension):
        if d and d not in DIMENSIONS:
            return {"error": f"Unknown dimension {d}"}
    if chart_type in ("line", "area") and not granularity:
        granularity = ctx.filters.get("granularity") or "week"
    if chart_type == "heatmap" and not (dimension and (secondary_dimension or granularity)):
        return {"error": "heatmap needs dimension plus secondary_dimension or granularity"}
    f = _merge_filters(ctx.filters, extra_filters)
    spec = {"kind": "chart", "chart_type": chart_type, "metrics": metrics, "dimension": dimension,
            "secondary_dimension": secondary_dimension, "granularity": granularity,
            "title": title or "", "filters": json.loads(json.dumps(f, default=str)), "top_n": top_n,
            "min_sample": min_sample}
    # Compute the data now so the model can describe it (same query the chart will use).
    dims = [d for d in (dimension, secondary_dimension) if d]
    if chart_type == "pareto":
        kind = {"contact_reason": "contact", "concession_reason": "concession"}.get(dimension or "", "dea_miss")
        df = M.reason_pareto(kind, f)
        spec["pareto_kind"] = kind
    elif chart_type in ("histogram", "box"):
        m = metric(metrics[0])
        if not m.measure_column:
            return {"error": "histogram/box need a day-based measure metric (e.g. c2d_avg, s2d_avg, avg_delivery_delay)"}
        df = M.distribution_stats(m.measure_column, f, dimension)
    else:
        df = M.grouped(metrics, f, dims, granularity=granularity, min_sample=min_sample,
                       order_by=metrics[0] if (top_n and not granularity) else None, top_n=top_n)
    ctx.artifacts.append(spec)
    return {"chart_created": True, "data_preview": _records(df, 30), "rows": len(df),
            "filters_used": _filters_summary(f)}


def create_table(ctx: ToolContext, metrics: list[str], group_by: list[str], granularity: str | None = None,
                 title: str | None = None, extra_filters: dict | None = None, order_by: str | None = None,
                 ascending: bool = False, top_n: int | None = 50, min_sample: int = 0) -> dict:
    res = calculate_kpi(ctx, metrics, group_by, granularity, extra_filters, True, order_by, ascending, top_n, min_sample)
    f = _merge_filters(ctx.filters, extra_filters)
    df = M.grouped(metrics, f, group_by, granularity=granularity, min_sample=min_sample, order_by=order_by,
                   ascending=ascending, top_n=top_n)
    ctx.artifacts.append({"kind": "table", "title": title or "", "metrics": metrics, "data": _records(df, 200)})
    return res


def update_advanced_analytics(ctx: ToolContext, metrics: list[str], primary_dim: str | None = None,
                              secondary_dim: str | None = None, use_time: bool = False, granularity: str = "month",
                              chart_type: str = "Bar chart", top_n: int = 20, min_sample: int = 0,
                              sort_by: str | None = None, ascending: bool = False, navigate: bool = True) -> dict:
    for k in metrics:
        metric(k)
    cfg = {"metrics": metrics, "primary_dim": primary_dim, "secondary_dim": secondary_dim, "use_time": use_time,
           "granularity": granularity, "chart_type": chart_type, "top_n": top_n, "min_sample": min_sample,
           "sort_by": sort_by, "ascending": ascending}
    ctx.explorer = {**(ctx.explorer or {}), **cfg}
    ctx.explorer_changed = True
    if navigate:
        ctx.navigate_to = "explorer"
    return {"advanced_analytics_updated": cfg, "navigating": navigate}


def get_app_help(ctx: ToolContext, question: str) -> dict:
    """Guide entries about how to use the website (pages, filters, exports, KPIs, data, AI…)."""
    from .app_guide import GUIDE, search
    hits = search(question, 3)
    return {"matches": [{"title": e.title, "content": e.content} for e in hits],
            "all_topics": [e.title for e in GUIDE]}


def explain_kpi(ctx: ToolContext, metric_key: str) -> dict:
    if metric_key in UNAVAILABLE_METRICS:
        return {"unavailable": UNAVAILABLE_METRICS[metric_key]}
    m = metric(metric_key)
    return {"label": m.label, "definition": m.definition, "formula": m.formula, "unit": m.unit,
            "higher_is_better": m.higher_is_better, "numerator": m.numerator, "denominator": m.denominator,
            "missing_values": m.missing, "interpretation": m.interpretation, "sql": m.sql}


# ------------------------------------------------------------------------------ declarations
_F = {"type": "object", "description": "Filter overrides, same keys as set_filters.filters", "properties": {
    **{k: {"type": "array", "items": {"type": "string"}} for k in [*LIST_FILTERS, *REASON_FILTERS]},
    **{k: {"type": "boolean"} for k in BOOL_FILTERS},
    **{k: {"type": "array", "items": {"type": "integer"}} for k in CALENDAR_FILTERS},
    "date_from": {"type": "string", "description": "YYYY-MM-DD"},
    "date_to": {"type": "string", "description": "YYYY-MM-DD"},
}}
_METRICS = {"type": "array", "items": {"type": "string"},
            "description": "Metric keys from the semantic layer (see system prompt) or stat:<measure>:<agg>"}
_DIM = {"type": "string", "enum": list(DIMENSIONS)}

TOOL_SPECS: dict[str, tuple[Callable[..., dict], str, dict]] = {
    "get_dataset_schema": (get_dataset_schema, "Grain, metrics, dimensions, filters and unavailable metrics.",
                           {"type": "object", "properties": {}}),
    "get_available_values": (get_available_values, "Valid values of a categorical field (by volume). Use before filtering when unsure of spelling.",
                             {"type": "object", "properties": {"field_name": {"type": "string", "enum": [*LIST_FILTERS, *REASON_FILTERS]},
                                                               "search": {"type": "string"}}, "required": ["field_name"]}),
    "get_current_filters": (get_current_filters, "Current dashboard filters.", {"type": "object", "properties": {}}),
    "set_filters": (set_filters, "APPLY filters to the real dashboard (all pages). Merges with current filters unless replace=true. Country codes: DE, UK, ES, IT, AT, FR, PT, LU.",
                    {"type": "object", "properties": {"filters": _F, "replace": {"type": "boolean"}}, "required": ["filters"]}),
    "remove_filters": (remove_filters, "Remove specific dashboard filters (use 'date' for the date range).",
                       {"type": "object", "properties": {"keys": {"type": "array", "items": {"type": "string"}}}, "required": ["keys"]}),
    "clear_filters": (clear_filters, "Reset all dashboard filters.", {"type": "object", "properties": {}}),
    "set_date_range": (set_date_range, "Set the dashboard date range on the current date perspective.",
                       {"type": "object", "properties": {"start": {"type": "string"}, "end": {"type": "string"}}}),
    "set_date_dimension": (set_date_dimension, "Change the date perspective (timeline).",
                           {"type": "object", "properties": {"date_dimension": {"type": "string", "enum": list(DATE_DIMENSIONS)}},
                            "required": ["date_dimension"]}),
    "set_time_granularity": (set_time_granularity, "Change dashboard time granularity.",
                             {"type": "object", "properties": {"granularity": {"type": "string", "enum": list(GRANULARITIES)}},
                              "required": ["granularity"]}),
    "navigate_page": (navigate_page, "Navigate the dashboard to a page after answering.",
                      {"type": "object", "properties": {"page": {"type": "string", "enum": PAGE_KEYS}}, "required": ["page"]}),
    "calculate_kpi": (calculate_kpi, "Compute KPIs (optionally grouped by dimensions and/or time) under the dashboard filters plus optional extra_filters (query-only).",
                      {"type": "object", "properties": {
                          "metrics": _METRICS, "group_by": {"type": "array", "items": _DIM},
                          "granularity": {"type": "string", "enum": list(GRANULARITIES)}, "extra_filters": _F,
                          "use_dashboard_filters": {"type": "boolean"}, "order_by": {"type": "string"},
                          "ascending": {"type": "boolean"}, "top_n": {"type": "integer"}, "min_sample": {"type": "integer"}},
                       "required": ["metrics"]}),
    "rank_entities": (rank_entities, "Rank entities of a dimension by a metric (ascending=false gives highest values first). Applies min_sample (units) to avoid tiny groups.",
                      {"type": "object", "properties": {"metric_key": {"type": "string"}, "dimension": _DIM,
                                                        "top_n": {"type": "integer"}, "ascending": {"type": "boolean"},
                                                        "min_sample": {"type": "integer"}, "extra_filters": _F},
                       "required": ["metric_key", "dimension"]}),
    "compare_periods": (compare_periods, "Period-over-period comparison (equivalent periods, pp for rates). Optional group_by to find which entity improved/deteriorated most.",
                        {"type": "object", "properties": {"metrics": _METRICS, "mode": {"type": "string", "enum": list(T.COMPARISONS)},
                                                          "current_start": {"type": "string"}, "current_end": {"type": "string"},
                                                          "previous_start": {"type": "string"}, "previous_end": {"type": "string"},
                                                          "extra_filters": _F, "group_by": _DIM},
                         "required": ["metrics", "mode"]}),
    "analyze_trend": (analyze_trend, "Trend statistics (slope, best/worst period, anomalies) of a metric over time.",
                      {"type": "object", "properties": {"metric_key": {"type": "string"},
                                                        "granularity": {"type": "string", "enum": list(GRANULARITIES)},
                                                        "dimension": _DIM, "extra_filters": _F}, "required": ["metric_key"]}),
    "execute_query": (execute_query, "Validated read-only DuckDB SELECT for questions the other tools cannot answer. Tables: shipments, contacts, concessions. No SELECT *, no identifiers, max 200 rows. Dashboard filters are applied automatically unless apply_dashboard_filters=false.",
                      {"type": "object", "properties": {"sql": {"type": "string"}, "apply_dashboard_filters": {"type": "boolean"},
                                                        "purpose": {"type": "string"}}, "required": ["sql"]}),
    "create_chart": (create_chart, "Create a chart shown in the chat (same data engine as the dashboard).",
                     {"type": "object", "properties": {"chart_type": {"type": "string", "enum": CHART_TYPES}, "metrics": _METRICS,
                                                       "dimension": _DIM, "secondary_dimension": _DIM,
                                                       "granularity": {"type": "string", "enum": list(GRANULARITIES)},
                                                       "title": {"type": "string"}, "extra_filters": _F,
                                                       "top_n": {"type": "integer"}, "min_sample": {"type": "integer"}},
                      "required": ["chart_type", "metrics"]}),
    "create_table": (create_table, "Create a table shown in the chat.",
                     {"type": "object", "properties": {"metrics": _METRICS, "group_by": {"type": "array", "items": _DIM},
                                                       "granularity": {"type": "string", "enum": list(GRANULARITIES)},
                                                       "title": {"type": "string"}, "extra_filters": _F, "order_by": {"type": "string"},
                                                       "ascending": {"type": "boolean"}, "top_n": {"type": "integer"},
                                                       "min_sample": {"type": "integer"}}, "required": ["metrics", "group_by"]}),
    "update_advanced_analytics": (update_advanced_analytics, "Configure the Advanced Analytics page and open it. chart_type: Line chart, Bar chart, Stacked bar chart, Grouped bar chart, Area chart, Scatter plot, Heatmap, Treemap, Pivot table, Detailed data table.",
                                  {"type": "object", "properties": {"metrics": _METRICS, "primary_dim": _DIM, "secondary_dim": _DIM,
                                                                    "use_time": {"type": "boolean"},
                                                                    "granularity": {"type": "string", "enum": list(GRANULARITIES)},
                                                                    "chart_type": {"type": "string"}, "top_n": {"type": "integer"},
                                                                    "min_sample": {"type": "integer"}, "sort_by": {"type": "string"},
                                                                    "ascending": {"type": "boolean"}, "navigate": {"type": "boolean"}},
                                   "required": ["metrics"]}),
    "get_app_help": (get_app_help, "Answers questions about the WEBSITE itself: pages, how to filter/reset, dates, comparisons, "
                     "click-to-filter, exporting, Advanced Analytics, SQL Lab, AI limits, data cleaning, KPI meaning, mobile, access.",
                     {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}),
    "explain_kpi": (explain_kpi, "Definition, formula and caveats of a KPI.",
                    {"type": "object", "properties": {"metric_key": {"type": "string"}}, "required": ["metric_key"]}),
}


def run_tool(ctx: ToolContext, name: str, args: dict[str, Any]) -> dict:
    """Execute a tool by name with JSON args; errors are returned (not raised) to the model."""
    if name not in TOOL_SPECS:
        return {"error": f"Unknown tool {name}"}
    fn = TOOL_SPECS[name][0]
    try:
        result = fn(ctx, **(args or {}))
    except (KeyError, ValueError, TypeError) as err:
        result = {"error": str(err).strip("'\"")[:400]}
    except QueryTimeout as err:
        result = {"error": str(err)}
    ctx.log.append({"tool": name, "args": args, "ok": "error" not in result})
    return result
