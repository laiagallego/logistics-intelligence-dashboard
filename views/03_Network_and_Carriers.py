"""Page 3 — Network & Carrier Performance."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from components.navigation import empty_guard, page_header
from components.tables import metric_table
from components.theme import section
from src import cache
from src import visualizations as V
from src.semantic_layer import DIMENSIONS, METRICS, format_value, metric
from src.session_manager import get_filters

page_header("Network & Carrier Performance", "Normalised comparisons — volume alone never defines under-performance")
f = get_filters()
if empty_guard(cache.kpis(("shipments",), f)["shipments"]):
    st.stop()

CARRIER_METRICS = ("shipments", "dea", "on_time_delivery_rate", "avg_delivery_delay", "c2d_avg", "s2d_avg", "cpu",
                   "kpu", "dnr_rate", "reschedule_rate", "mbf")

# ------------------------------------------------------------------ ranking
section("Carrier ranking", "Rates and averages are normalised per unit; rank 1 = best for each KPI.")
car = cache.grouped(CARRIER_METRICS, f, ("carrier",))
total = car["n_units"].sum()
car.insert(2, "volume_share", car["n_units"] / total if total else 0)
rank_cols = {}
for k in CARRIER_METRICS[1:]:
    m = metric(k)
    if m.higher_is_better is not None:
        rank_cols[f"rank_{k}"] = car[k].rank(ascending=not m.higher_is_better, method="min")
ranked = car.assign(**rank_cols)
ranked["avg_rank"] = ranked[list(rank_cols)].mean(axis=1)
ranked = ranked.sort_values("avg_rank")
cfg = {"volume_share": st.column_config.ProgressColumn("Volume share", format="percent", min_value=0, max_value=1),
       "avg_rank": st.column_config.NumberColumn("Avg rank", format="%.1f")}
from components.tables import column_config  # noqa: E402
st.dataframe(ranked.drop(columns=list(rank_cols)), hide_index=True, width="stretch",
             column_config={**column_config(ranked), **cfg})
st.download_button("⬇ Export CSV", ranked.to_csv(index=False).encode(), "carrier_ranking.csv", key="dl_car_rank")

c1, c2 = st.columns(2)
with c1:
    ym = st.selectbox("Y metric (bubble chart)", [k for k in METRICS if METRICS[k].unit != "count"],
                      index=[k for k in METRICS if METRICS[k].unit != "count"].index("dea"),
                      format_func=lambda k: METRICS[k].label, key="net_bub_y")
    bub = cache.grouped(("shipments", ym), f, ("carrier",))
    fig = V.scatter(bub, "shipments", ym, label="carrier", color="carrier",
                    title=f"Volume vs {metric(ym).label} — is performance volume-driven?")
    V.show(fig, "net_bubble")
with c2:
    vol = cache.grouped(("shipments",), f, ("carrier", "country"))
    V.show(V.bar_chart(vol, "carrier", "shipments", color="country", barmode="stack",
                       title="Shipment volume by carrier and destination country"), "net_vol", filter_key="carrier")

# ------------------------------------------------------------------ carrier focus
section("Carrier focus", "Compare one carrier with the others and the overall average — including a "
        "country-mix adjusted (like-for-like) benchmark, because carriers serve different countries.")
carriers = car["carrier"].tolist()
fc1, fc2 = st.columns([1, 2])
focus = fc1.selectbox("Carrier", carriers, key="net_focus")
fm = fc2.multiselect("KPIs", [k for k in CARRIER_METRICS if k != "shipments"],
                     default=["dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu", "reschedule_rate"],
                     format_func=lambda k: METRICS[k].label, key="net_focus_m")
if focus and fm:
    overall = cache.kpis(tuple(fm), f)
    others = cache.kpis(tuple(fm), {**f, "carrier": [c for c in carriers if c != focus]})
    mine = cache.kpis(tuple(fm), {**f, "carrier": [focus]})
    # country-mix expected value: what the carrier would score with each country's overall rate
    cc = cache.grouped(tuple(fm), f, ("carrier", "country"))
    ctry = cache.grouped(tuple(fm), f, ("country",)).set_index("country")
    sub = cc[cc["carrier"] == focus]
    rows = []
    for k in fm:
        m = metric(k)
        exp_val = None
        if not sub.empty and k in ctry.columns:
            w = sub["n_units"]
            vals = sub["country"].map(ctry[k])
            if w.sum() and vals.notna().all():
                exp_val = float((w * vals).sum() / w.sum())
        gap = (mine[k] - exp_val) if (mine[k] is not None and exp_val is not None) else None
        verdict = "–"
        if gap is not None and m.higher_is_better is not None and abs(gap) > 1e-9:
            verdict = "better than expected" if (gap > 0) == m.higher_is_better else "worse than expected"
        rows.append({"KPI": m.label, focus: format_value(mine[k], m.unit),
                     "Other carriers": format_value(others[k], m.unit), "Overall": format_value(overall[k], m.unit),
                     "Expected for its country mix": format_value(exp_val, m.unit),
                     "Gap vs expected": (f"{gap * 100:+.2f} pp" if m.unit == "pct" else f"{gap:+.3f}") if gap is not None else "–",
                     "Verdict": verdict})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Expected = Σ(carrier units in country × country average) / carrier units. A carrier operating only in "
               "difficult countries is not penalised for its country mix.")
    long = pd.DataFrame([{"KPI": metric(k).label, "Group": g, "value": v[k]} for k in fm if metric(k).unit == "pct"
                         for g, v in ((focus, mine), ("Other carriers", others), ("Overall", overall))])
    if not long.empty:
        fig = px.bar(long, x="KPI", y="value", color="Group", barmode="group", title=f"{focus} vs others (rates)")
        fig.update_yaxes(tickformat=".0%", title_text="Rate")
        V.show(fig, "net_focus_bar")

# ------------------------------------------------------------------ network & warehouse
section("Internal vs outsourced network and warehouse types")
n1, n2 = st.columns(2)
with n1:
    metric_table(cache.grouped(CARRIER_METRICS, f, ("network_type",)), key="net_nt", export_name="network_type")
with n2:
    metric_table(cache.grouped(CARRIER_METRICS, f, ("warehouse_type",)), key="net_wh", export_name="warehouse_type")
wm = st.selectbox("Metric", ["dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu", "reschedule_rate"],
                  format_func=lambda k: METRICS[k].label, key="net_wh_metric")
wt = cache.grouped((wm,), f, ("warehouse_type",), f["granularity"], 30)
wt["period"] = pd.to_datetime(wt["period"])
V.show(V.line_chart(wt, "period", [wm], color="warehouse_type", title=f"{metric(wm).label} by warehouse type"), "net_wh_ts")

# ------------------------------------------------------------------ origin nodes
section("Origin node performance", "632 origin nodes — use the minimum sample size to focus on relevant nodes.")
o1, o2, o3, o4 = st.columns(4)
om = o1.selectbox("Rank by", ["dea", "on_time_delivery_rate", "avg_delivery_delay", "c2s_avg", "c2d_avg", "cpu", "kpu",
                              "reschedule_rate"], format_func=lambda k: METRICS[k].label, key="net_node_m")
omin = o2.number_input("Min units", 0, 100000, 1000, step=100, key="net_node_min")
otop = o3.slider("Top / bottom N", 5, 50, 15, key="net_node_n")
worst_first = o4.toggle("Worst first", True, key="net_node_worst")
mm = metric(om)
asc = (mm.higher_is_better is True) if worst_first else (mm.higher_is_better is False)
nodes = cache.grouped((om, "shipments", "dea", "c2d_avg", "cpu"), f, ("origin_node",), None, int(omin), om, asc, int(otop))
V.show(V.bar_chart(nodes, "origin_node", om, horizontal=True, color_by_value=True,
                   reference=cache.kpis((om,), f)[om],
                   title=f"{'Worst' if worst_first else 'Best'} {otop} origin nodes by {mm.label} (≥{omin} units)"),
       "net_nodes", filter_key="origin_node", axis="y", height=max(320, 24 * len(nodes) + 80))
metric_table(nodes, key="net_nodes_tbl", export_name="origin_nodes")

# ------------------------------------------------------------------ MBF and volume type
section("Multibox factor and volume type")
m1, m2 = st.columns(2)
with m1:
    mbf = cache.grouped(("mbf", "packages_per_order", "shipments_per_order"), f, ("carrier",))
    V.show(V.bar_chart(mbf, "carrier", "mbf", title="Multibox factor by carrier", color_by_value=True,
                       reference=cache.kpis(("mbf",), f)["mbf"]), "net_mbf", filter_key="carrier")
with m2:
    pk = cache.grouped(("dea", "avg_delivery_delay", "cpu"), f, ("packages",), None, 30)
    pk["p"] = pk["packages"].astype(int)
    pk = pk.sort_values("p")
    V.show(V.dual_axis_chart(pk, "packages", "n_units", "dea", title="Units and DEA by packages per unit (≥30 units)"),
           "net_pk")
vt = cache.grouped(("shipments", "mbf", "dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu", "dnr_rate"), f,
                   ("volume_type",))
order = cache.ordered_categories("volume_type", f)
vt["volume_type"] = pd.Categorical(vt["volume_type"], order, ordered=True)
metric_table(vt.sort_values("volume_type"), key="net_vt", export_name="volume_type")
st.caption("Volume type from biggest to smallest: SB (super big) > B > M > S > SS (super small).")

# ------------------------------------------------------------------ cross-dimensional
section("Cross-dimensional heatmap")
x1, x2, x3, x4 = st.columns(4)
dims = ["carrier", "country", "warehouse_type", "network_type", "volume_type", "sd_flag", "dea_miss_reason"]
hx = x1.selectbox("Rows", dims, index=0, key="net_hx")
hy = x2.selectbox("Columns", [d for d in dims if d != hx], index=0, key="net_hy")
hm_m = x3.selectbox("Metric", [k for k in METRICS], index=list(METRICS).index("dea"),
                    format_func=lambda k: METRICS[k].label, key="net_hm")
hmin = x4.number_input("Min units per cell", 0, 10000, 30, key="net_hmin")
hm = cache.grouped((hm_m,), f, (hx, hy), None, int(hmin))
if hm.empty:
    st.info("No cell reaches the minimum sample size.")
else:
    V.show(V.heatmap(hm, hy, hx, hm_m, title=f"{metric(hm_m).label}: {DIMENSIONS[hx].label} × {DIMENSIONS[hy].label}"),
           "net_heat")
