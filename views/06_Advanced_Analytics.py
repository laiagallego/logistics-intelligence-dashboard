"""Page 6 — Advanced Analytics & Data Explorer (self-service, no code).

Configuration lives in ``st.session_state.explorer`` so the AI assistant can set it up too.
Only chart types compatible with the selected metrics/dimensions are offered.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from components.navigation import empty_guard, page_header
from components.tables import column_config
from components.theme import section
from src import cache
from src import visualizations as V
from src.ai_tools import _filtered_sql
from src.database import QueryTimeout, query_df
from src.semantic_layer import AGGREGATIONS, DIMENSIONS, GRANULARITIES, MEASURES, METRICS, metric, stat_key
from src.session_manager import DEFAULT_EXPLORER, get_filters
from src.sql_validator import SQLValidationError, validate_sql

page_header("Advanced Analytics & Data Explorer", "Build any analysis: KPIs × dimensions × time")
f = get_filters()
if empty_guard(cache.kpis(("shipments",), f)["shipments"]):
    st.stop()

ss = st.session_state
cfg = {**DEFAULT_EXPLORER, **ss.explorer}
if ss.pop("_sync_explorer", False) or "ex_metrics" not in ss:
    ss.ex_metrics = [m for m in cfg["metrics"] if m in METRICS or m.startswith("stat:")]
    ss.ex_primary = cfg["primary_dim"] or "(none)"
    ss.ex_secondary = cfg["secondary_dim"] or "(none)"
    ss.ex_time = bool(cfg["use_time"])
    ss.ex_gran = cfg["granularity"]
    ss.ex_top = int(cfg["top_n"] or 20)
    ss.ex_min = int(cfg["min_sample"] or 0)
    ss.ex_chart_pref = cfg["chart_type"]
    ss.ex_sort = cfg["sort_by"] or "(default)"
    ss.ex_asc = bool(cfg["ascending"])
    ss._apply_chart_pref = True

DIM_OPTS = ["(none)", *DIMENSIONS]
dim_label = lambda d: "(none)" if d == "(none)" else DIMENSIONS[d].label  # noqa: E731

# ------------------------------------------------------------------ builder
with st.container(border=True):
    a1, a2 = st.columns([3, 2])
    with a2:
        st.markdown("**Custom measure** (any aggregation)")
        mc1, mc2, mc3 = st.columns([3, 2, 1])
        meas = mc1.selectbox("Measure", list(MEASURES), format_func=lambda c: MEASURES[c][0], key="ex_meas",
                             label_visibility="collapsed")
        agg = mc2.selectbox("Aggregation", list(AGGREGATIONS), format_func=lambda a: AGGREGATIONS[a][0], key="ex_agg",
                            label_visibility="collapsed")
        if mc3.button("Add", key="ex_add"):
            ss.ex_metrics = list(dict.fromkeys([*ss.ex_metrics, stat_key(meas, agg)]))
            st.rerun()
    metric_options = list(dict.fromkeys([*METRICS, *[m for m in ss.ex_metrics if m.startswith("stat:")]]))
    with a1:
        sel_metrics = st.multiselect("KPIs / measures", metric_options, key="ex_metrics",
                                     format_func=lambda k: metric(k).label, max_selections=6,
                                     help="Every KPI comes from the shared semantic layer (same values as all pages).")
    b1, b2, b3, b4 = st.columns(4)
    primary = b1.selectbox("Primary dimension", DIM_OPTS, key="ex_primary", format_func=dim_label)
    secondary = b2.selectbox("Secondary dimension", [d for d in DIM_OPTS if d != primary or d == "(none)"],
                             key="ex_secondary", format_func=dim_label)
    use_time = b3.toggle("Time dimension", key="ex_time",
                         help=f"Uses the sidebar date perspective ({f['date_dim']}).")
    gran = b4.selectbox("Time granularity", list(GRANULARITIES), format_func=GRANULARITIES.get, key="ex_gran",
                        disabled=not use_time)

dims = [d for d in (primary, secondary) if d != "(none)"]
list_dims = [d for d in dims if DIMENSIONS[d].kind == "list"]
if len(list_dims) > 1:
    st.warning("Only one reason dimension (contact or concession reason) can be used at a time.")
    st.stop()
if not sel_metrics:
    st.info("Select at least one KPI.")
    st.stop()

additive = all(metric(m).additive for m in sel_metrics)
has_measure = any(metric(m).measure_column for m in sel_metrics)
charts: list[str] = []
if use_time:
    charts += ["Line chart", "Area chart", "Bar chart"]
    if dims:
        charts += ["Stacked bar chart" if additive else None, "Heatmap"]
else:
    if dims:
        charts += ["Bar chart", "Grouped bar chart"]
        if additive and len(dims) == 2:
            charts.append("Stacked bar chart")
        if len(dims) == 2:
            charts.append("Heatmap")
        if additive or len(sel_metrics) >= 1:
            charts.append("Treemap")
        if additive and len(sel_metrics) == 1 and len(dims) == 1:
            charts.append("Pareto chart")
    if len(sel_metrics) >= 2 and dims:
        charts.append("Scatter plot")
    if has_measure:
        charts += ["Histogram", "Box plot" if dims else None]
charts += ["Pivot table", "Detailed data table"]
charts = [c for c in dict.fromkeys(charts) if c]
pref = ss.get("ex_chart_pref")
if ss.pop("_apply_chart_pref", False) or ss.get("ex_chart") not in charts:
    ss.ex_chart = pref if pref in charts else charts[0]

with st.container(border=True):
    c1, c2, c3, c4, c5, c6 = st.columns([2, 2, 1, 1, 1, 2])
    chart_type = c1.selectbox("Chart type", charts, key="ex_chart",
                              help="Only chart types compatible with the selected KPIs and dimensions are listed.")
    sort_opts = ["(default)", "n_units", *sel_metrics, *dims]
    if ss.get("ex_sort") not in sort_opts:
        ss.ex_sort = "(default)"
    sort_by = c2.selectbox("Sort by", sort_opts, format_func=lambda k: k if k == "(default)" else V.label_of(k),
                           key="ex_sort")
    ascending = c3.toggle("Ascending", key="ex_asc")
    top_n = c4.number_input("Top/Bottom N", 1, 2000, key="ex_top", help="With Ascending on, this gives the bottom N.")
    min_n = c5.number_input("Min units", 0, 1_000_000, key="ex_min", step=10)
    comparison = c6.selectbox("Comparison", ["None", "Difference vs overall", "Index (overall = 100)", "% of total"],
                              key="ex_cmp")

# ------------------------------------------------------------------ query
order_by = None if sort_by == "(default)" or sort_by in dims else sort_by
try:
    df = cache.grouped(tuple(sel_metrics), f, tuple(dims), gran if use_time else None, int(min_n), order_by,
                       bool(ascending), int(top_n) if (dims and not use_time) else None)
except ValueError as err:
    st.error(str(err))
    st.stop()
if sort_by in dims:
    df = df.sort_values(sort_by, ascending=bool(ascending))
if use_time and dims and not df.empty:
    keep = (df.groupby(dims[0])["n_units"].sum().sort_values(ascending=False).head(int(top_n)).index)
    df = df[df[dims[0]].isin(keep)]
if use_time:
    df["period"] = pd.to_datetime(df["period"])
overall = cache.kpis(tuple(sel_metrics), f)
if comparison != "None" and not df.empty:
    for m in sel_metrics:
        o = overall.get(m)
        if comparison == "Difference vs overall" and o is not None:
            df[f"{m} vs overall"] = df[m] - o
        elif comparison == "Index (overall = 100)" and o:
            df[f"{m} index"] = df[m] / o * 100
        elif comparison == "% of total" and metric(m).additive:
            df[f"{m} % of total"] = df[m] / df[m].sum()
if df.empty:
    st.info("No data for this configuration (check filters and minimum sample size).")
    st.stop()

st.caption(f"{len(df):,} rows · {int(df['n_units'].sum()):,} units in scope · Overall: " + " · ".join(
    f"{metric(m).label} = {V.format_ref(m, overall[m])}" for m in sel_metrics if overall.get(m) is not None))

# ------------------------------------------------------------------ render
m0 = sel_metrics[0]
x = "period" if use_time else (dims[0] if dims else None)
color = (dims[0] if use_time and dims else (dims[1] if len(dims) == 2 else None))
fig = None
title = f"{', '.join(metric(m).label for m in sel_metrics)}" + (f" by {', '.join(V.label_of(d) for d in dims)}" if dims else "") + \
        (f" ({GRANULARITIES[gran].lower()})" if use_time else "")
if chart_type in ("Line chart", "Area chart"):
    fig = V.line_chart(df, "period", sel_metrics if not color else [m0], color=color, title=title,
                       area=chart_type == "Area chart")
elif chart_type in ("Bar chart", "Grouped bar chart", "Stacked bar chart"):
    if len(sel_metrics) > 1 and not color:
        long = df.melt(id_vars=[x], value_vars=sel_metrics, var_name="metric", value_name="value")
        long["metric"] = long["metric"].map(V.label_of)
        fig = px.bar(long, x=x, y="value", color="metric", barmode="group", title=title)
        fig.update_xaxes(type="category" if not use_time else None)
    elif x is None:
        fig = None
    else:
        fig = V.bar_chart(df, x, m0, color=color, barmode="stack" if chart_type == "Stacked bar chart" else "group",
                          title=title, reference=None if color else overall.get(m0), color_by_value=not color and not use_time)
        if use_time:
            fig.update_xaxes(type="date")
elif chart_type == "Heatmap":
    hx, hy = ("period", dims[0]) if use_time else (dims[1], dims[0])
    d2 = df.copy()
    if use_time:
        d2["period"] = d2["period"].dt.strftime("%Y-%m-%d")
    fig = V.heatmap(d2, hx, hy, m0, title=title)
elif chart_type == "Treemap":
    fig = V.treemap(df.dropna(subset=dims), dims, "n_units", m0, title=f"{title} (size = units)")
elif chart_type == "Pareto chart":
    d2 = df.sort_values(m0, ascending=False).rename(columns={dims[0]: "reason", m0: "value"})
    d2["cumulative_share"] = d2["value"].cumsum() / d2["value"].sum()
    fig = V.pareto(d2, title=title, value_label=metric(m0).label)
elif chart_type == "Scatter plot":
    fig = V.scatter(df, sel_metrics[0], sel_metrics[1], label=dims[0], color=dims[1] if len(dims) == 2 else None,
                    title=f"{metric(sel_metrics[0]).label} vs {metric(sel_metrics[1]).label}", trendline=True)
elif chart_type == "Histogram":
    mcol = next(metric(m).measure_column for m in sel_metrics if metric(m).measure_column)
    h = cache.histogram(mcol, f, (-15, 40), dims[0] if dims else None)
    fig = V.histogram_from_counts(h.rename(columns={dims[0]: "group"}) if dims else h, MEASURES.get(mcol, (mcol,))[0],
                                  title=f"Distribution of {MEASURES.get(mcol, (mcol,))[0]} (clipped to [−15, 40])",
                                  color="group" if dims else None, normalise=bool(dims))
elif chart_type == "Box plot":
    mcol = next(metric(m).measure_column for m in sel_metrics if metric(m).measure_column)
    fig = V.box_from_stats(cache.box_stats(mcol, f, dims[0]), MEASURES.get(mcol, (mcol,))[0], title=title)

if fig is not None:
    V.show(fig, "ex_chart_fig", filter_key=dims[0] if (dims and not use_time and chart_type in
                                                         ("Bar chart", "Grouped bar chart") and
                                                         DIMENSIONS[dims[0]].kind == "categorical"
                                                         and dims[0] in f) else None, height=520)

if chart_type == "Pivot table" and dims:
    idx = dims[0]
    cols = "period" if use_time else (dims[1] if len(dims) == 2 else None)
    if cols:
        d2 = df.copy()
        if use_time:
            d2["period"] = d2["period"].dt.strftime("%Y-%m-%d")
        pv = d2.pivot_table(index=idx, columns=cols, values=m0, aggfunc="first")
        st.markdown(f"**{metric(m0).label}** — rows: {V.label_of(idx)}, columns: {V.label_of(cols)}")
        fmt = {"pct": "{:.1%}", "days": "{:.2f}", "ratio": "{:.4f}", "count": "{:,.0f}"}[metric(m0).unit]
        st.dataframe(pv.style.format(fmt, na_rep="–"), width="stretch")
        st.download_button("⬇ Export pivot CSV", pv.to_csv().encode(), "pivot.csv", key="dl_ex_pivot")

section("Result table")
st.dataframe(df, hide_index=True, width="stretch", column_config=column_config(df), height=min(38 * len(df) + 40, 520))
st.download_button("⬇ Export result as CSV", df.to_csv(index=False).encode("utf-8"), "analysis_result.csv",
                   mime="text/csv", key="dl_ex")
ss.explorer = {**cfg, "metrics": sel_metrics, "primary_dim": None if primary == "(none)" else primary,
               "secondary_dim": None if secondary == "(none)" else secondary, "use_time": use_time,
               "granularity": gran, "chart_type": chart_type, "top_n": int(top_n), "min_sample": int(min_n)}
ss.ex_chart_pref = chart_type

# ------------------------------------------------------------------ SQL lab
with st.expander("🧪 SQL Lab — validated read-only DuckDB SQL (works without the AI)"):
    st.caption("Tables: `shipments` (1 row per unit), `contacts` (shipment_key, contact_reason, contacts), "
               "`concessions` (shipment_key, concession_reason). Only SELECT; identifiers cannot be returned; "
               "max 1,000 rows; 15 s timeout. Column list: see Data Quality & KPIs → Data dictionary.")
    sql = st.text_area("SQL", "SELECT carrier, country, COUNT(*) AS units,\n"
                              "       AVG(CASE WHEN dea_success='Y' THEN 1 WHEN dea_success='N' THEN 0 END) AS dea\n"
                              "FROM shipments\nGROUP BY ALL\nORDER BY units DESC", height=150, key="ex_sql")
    apply_f = st.checkbox("Apply dashboard filters", True, key="ex_sql_f")
    if st.button("Run query", key="ex_sql_run"):
        try:
            v = validate_sql(sql, limit=1000)
            final, params = _filtered_sql(v.sql, f) if apply_f else (v.sql, [])
            res = query_df(final, params, timeout_s=15)
            st.success(f"{len(res):,} rows")
            st.dataframe(res, hide_index=True, width="stretch")
            st.download_button("⬇ CSV", res.to_csv(index=False).encode(), "sql_result.csv", key="dl_sql")
        except SQLValidationError as err:
            st.error(f"Rejected by validator: {err}")
        except QueryTimeout as err:
            st.error(str(err))
        except Exception as err:
            st.error(f"Query failed: {str(err).splitlines()[0][:300]}")
