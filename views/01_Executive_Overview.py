"""Page 1 — Executive Overview."""
from __future__ import annotations

import html
import re

import pandas as pd
import streamlit as st

from components.kpi_cards import render_cards
from components.navigation import empty_guard, page_header
from components.tables import metric_table
from components.theme import section
from src import cache
from src import visualizations as V
from src.semantic_layer import METRICS, format_value, metric
from src.session_manager import get_filters
from src.time_analysis import COMPARISONS

page_header("Executive Overview", "Overall logistics performance at a glance")
f = get_filters()
base = cache.kpis(("shipments",), f)
if empty_guard(base["shipments"]):
    st.stop()

# ------------------------------------------------------------------ KPI cards with comparison
c1, c2 = st.columns([2, 3])
mode = c1.selectbox("Comparison", [m for m in COMPARISONS if m != "custom"], format_func=COMPARISONS.get,
                    key="comparison_mode")
CARD_METRICS = ("shipments", "orders", "dea", "on_time_delivery_rate", "c2d_avg",
                "cpu", "kpu", "dnr_rate", "reschedule_rate", "mbf")
res = cache.compare(CARD_METRICS, f, mode)
p = res.get("periods")
if p:
    c2.markdown(f"**Current:** {p.label_current} &nbsp;·&nbsp; **Previous:** {p.label_previous}")
    for n in p.notes:
        c2.caption(f"ℹ️ {n}")
render_cards(res["rows"])
st.caption("Card values are for the CURRENT comparison period; colours show better (green) / worse (red), "
           "taking each KPI's direction into account (e.g. higher CPU is worse).")

# ------------------------------------------------------------------ evolution
gran = f["granularity"]
section("Performance evolution", "Choose the KPIs to plot. Granularity follows the sidebar setting.")
rate_metrics = [k for k, m in METRICS.items() if m.unit == "pct"]
sel = st.multiselect("KPIs on the trend chart", rate_metrics, default=["dea", "on_time_delivery_rate"],
                     format_func=lambda k: METRICS[k].label, key="exec_trend_metrics", max_selections=5)
tcol1, tcol2 = st.columns(2)
if sel:
    ts = cache.grouped(tuple(sel), f, (), gran)
    ts["period"] = pd.to_datetime(ts["period"])
    with tcol1:
        V.show(V.line_chart(ts, "period", sel, title="Delivery performance trend"), "exec_trend")
vol = cache.grouped(("shipments", "orders", "dea"), f, (), gran)
vol["period"] = pd.to_datetime(vol["period"])
with tcol2:
    V.show(V.dual_axis_chart(vol, "period", "shipments", "dea", title="Shipment volume vs DEA"), "exec_vol")

cx = cache.grouped(("cpu", "kpu", "dnr_rate"), f, (), gran)
cx["period"] = pd.to_datetime(cx["period"])
e1, e2 = st.columns(2)
with e1:
    V.show(V.line_chart(cx, "period", ["cpu"], title="Customer contacts per unit (CPU)"), "exec_cpu")
with e2:
    V.show(V.line_chart(cx, "period", ["kpu", "dnr_rate"], title="KPU and DNR rate"), "exec_kpu")
st.caption("Periods at the edges of the data (very low volume) may look volatile — check the volume chart.")

# ------------------------------------------------------------------ breakdowns
section("Performance by entity", "Click a bar to filter the whole dashboard by that entity.")
bm = st.selectbox("Metric for breakdowns", list(METRICS), index=list(METRICS).index("dea"),
                  format_func=lambda k: METRICS[k].label, key="exec_break_metric")
overall = cache.kpis((bm,), f)[bm]
grid = [("country", "Country"), ("carrier", "Carrier"), ("network_type", "Network type"),
        ("warehouse_type", "Warehouse type")]
cols = st.columns(2)
for i, (dim, label) in enumerate(grid):
    df = cache.grouped((bm,), f, (dim,), None, 0, bm, False, 20)
    with cols[i % 2]:
        V.show(V.bar_chart(df, dim, bm, title=f"{metric(bm).label} by {label}", reference=overall,
                           color_by_value=True), f"exec_b_{dim}", filter_key=dim, height=330)

section("Scheduled vs unscheduled deliveries")
sd = cache.grouped(("shipments", "dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu", "reschedule_rate"), f,
                   ("sd_flag",))
metric_table(sd, key="exec_sd", export_name="scheduled_vs_unscheduled")

# ------------------------------------------------------------------ problems and best/worst
section("Main operational problems (computed from the current filters)")
insights: list[tuple[str, str]] = []
k_all = cache.kpis(("dea", "on_time_delivery_rate", "cpu", "kpu", "dnr_rate", "reschedule_rate"), f)
car = cache.grouped(("dea", "shipments"), f, ("carrier",), None, 500, "dea", True, 1)
if not car.empty and car.at[0, "dea"] is not None and k_all["dea"] and car.at[0, "dea"] < k_all["dea"] - 0.02:
    insights.append(("bad", f"Carrier **{car.at[0, 'carrier']}** has the lowest DEA "
                            f"({format_value(car.at[0, 'dea'], 'pct')} vs {format_value(k_all['dea'], 'pct')} overall, "
                            f"{int(car.at[0, 'n_units']):,} units)."))
ctry = cache.grouped(("on_time_delivery_rate",), f, ("country",), None, 500, "on_time_delivery_rate", True, 1)
if not ctry.empty:
    insights.append(("bad", f"Lowest on-time delivery vs PDD: **{ctry.at[0, 'country']}** "
                            f"({format_value(ctry.at[0, 'on_time_delivery_rate'], 'pct')}; overall "
                            f"{format_value(k_all['on_time_delivery_rate'], 'pct')})."))
miss = cache.reason_pareto("dea_miss", f)
if not miss.empty:
    insights.append(("bad", f"Top DEA miss reason: **{miss.at[0, 'reason']}** "
                            f"({format_value(miss.at[0, 'share'], 'pct')} of misses)."))
pc = cache.reason_pareto("contact", f)
if not pc.empty:
    top2 = pc.head(2)
    insights.append(("", "Main contact drivers: " + ", ".join(
        f"**{r.reason}** ({format_value(r.share, 'pct')})" for r in top2.itertuples()) + " of all contacts."))
nodes = cache.grouped(("dea",), f, ("origin_node",), None, 1000, "dea", True, 3)
if not nodes.empty:
    insights.append(("bad", "Weakest origin nodes by DEA (≥1,000 units): " + ", ".join(
        f"**{r.origin_node}** ({format_value(r.dea, 'pct')})" for r in nodes.itertuples())))
for cls, txt in insights:
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(txt))
    st.markdown(f'<div class="insight {cls}">{safe}</div>', unsafe_allow_html=True)
if not insights:
    st.caption("Not enough data under the current filters to derive insights.")

section("Best and worst performers", "Minimum sample size avoids ranking tiny groups.")
b1, b2, b3 = st.columns([2, 2, 1])
rk_metric = b1.selectbox("Metric", list(METRICS), index=list(METRICS).index("dea"),
                         format_func=lambda k: METRICS[k].label, key="exec_rank_metric")
rk_dim = b2.selectbox("Dimension", ["carrier", "country", "origin_node", "warehouse_type", "volume_type",
                                    "postal_area"], key="exec_rank_dim")
min_n = b3.number_input("Min units", 0, 100000, 500, step=100, key="exec_rank_min")
m = metric(rk_metric)
df = cache.grouped((rk_metric,), f, (rk_dim,), None, int(min_n), rk_metric, False, 2000).dropna(subset=[rk_metric])
n_show = max(1, min(5, len(df) // 2))  # never list the same entity as best and worst
if m.higher_is_better is False:
    best, worst = df.tail(n_show).iloc[::-1], df.head(n_show)
else:
    best, worst = df.head(n_show), df.tail(n_show).iloc[::-1]
w1, w2 = st.columns(2)
fmt = lambda d: d.assign(**{m.label: d[rk_metric].map(lambda v: format_value(v, m.unit))})[[rk_dim, m.label, "n_units"]]  # noqa: E731
w1.markdown("🟢 **Best**")
w1.dataframe(fmt(best).rename(columns={"n_units": "Units"}), hide_index=True, width="stretch")
w2.markdown("🔴 **Worst**")
w2.dataframe(fmt(worst).rename(columns={"n_units": "Units"}), hide_index=True, width="stretch")
if m.higher_is_better is None:
    st.caption("This metric has no good/bad direction; 'best' = highest values.")
