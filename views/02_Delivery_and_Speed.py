"""Page 2 — Delivery & Speed Performance."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.kpi_cards import render_simple_cards
from components.navigation import empty_guard, page_header
from components.tables import metric_table
from components.theme import section
from src import cache
from src import visualizations as V
from src.semantic_layer import AGGREGATIONS, DIMENSIONS, METRICS, MEASURES, metric, stat_key
from src.session_manager import get_filters

page_header("Delivery & Speed Performance", "Reliability, delays and X2X speed")
f = get_filters()
k = cache.kpis(("shipments", "dea", "dea_miss_rate", "on_time_delivery_rate", "latest_pdd_compliance",
                "ead_compliance", "avg_delivery_delay", "avg_late_days", "reschedule_rate", "delivered_rate"), f)
if empty_guard(k["shipments"]):
    st.stop()
render_simple_cards({x: k[x] for x in ("dea", "dea_miss_rate", "on_time_delivery_rate", "latest_pdd_compliance",
                                        "ead_compliance", "avg_delivery_delay", "avg_late_days", "reschedule_rate",
                                        "delivered_rate", "shipments")})
st.caption("DEA ≠ On-time delivery: DEA uses the last scan (clockstop) against the latest promised date "
           "(customer reschedules honoured); On-time delivery compares the actual delivery date with the original PDD.")

gran = f["granularity"]
BREAK_DIMS = ["carrier", "country", "warehouse_type", "network_type", "volume_type", "sd_flag", "origin_node",
              "postal_area"]
tabs = st.tabs(["Reliability", "Speed (X2X)", "Promise vs actual", "Rescheduling", "Scheduled vs unscheduled",
                "Comparison table"])

# ------------------------------------------------------------------ reliability
with tabs[0]:
    ts = cache.grouped(("dea", "on_time_delivery_rate", "latest_pdd_compliance", "late_delivery_rate"), f, (), gran)
    ts["period"] = pd.to_datetime(ts["period"])
    c1, c2 = st.columns(2)
    with c1:
        V.show(V.line_chart(ts, "period", ["dea", "on_time_delivery_rate", "latest_pdd_compliance"],
                            title="DEA vs on-time delivery evolution"), "del_ts")
    with c2:
        miss = cache.reason_pareto("dea_miss", f)
        if miss.empty:
            st.info("No DEA misses under the current filters.")
        else:
            V.show(V.pareto(miss, title="DEA miss reasons (Pareto)", value_label="DEA misses"), "del_miss")
    c3, c4 = st.columns(2)
    with c3:
        dim = st.selectbox("Trend split by", ["carrier", "country", "warehouse_type", "volume_type"], key="del_split")
        tsd = cache.grouped(("dea",), f, (dim,), gran, 50)
        tsd["period"] = pd.to_datetime(tsd["period"])
        V.show(V.line_chart(tsd, "period", ["dea"], color=dim, title=f"DEA by {DIMENSIONS[dim].label}"), "del_ts_dim")
    with c4:
        hx = st.selectbox("Heatmap columns", ["country", "warehouse_type", "volume_type", "sd_flag"], key="del_hx")
        hm = cache.grouped(("dea",), f, ("carrier", hx), None, 30)
        V.show(V.heatmap(hm, hx, "carrier", "dea", title=f"DEA: carrier × {DIMENSIONS[hx].label} (groups ≥30 units)"),
               "del_hm")
    section("Delivery delay vs PDD")
    d1, d2 = st.columns(2)
    with d1:
        h = cache.histogram("delivery_delay_days", f, (-10, 20))
        V.show(V.histogram_from_counts(h, "Actual delivery − PDD (days, clipped to [−10, 20])",
                                       title="Delivery delay distribution"), "del_hist")
    with d2:
        bucket = cache.grouped(("shipments",), f, ("carrier", "delay_bucket"))
        order = cache.ordered_categories("delay_bucket", f)
        bucket["share"] = bucket["n_units"] / bucket.groupby("carrier")["n_units"].transform("sum")
        import plotly.express as px
        fig = px.bar(bucket, x="carrier", y="share", color="delay_bucket", barmode="stack",
                     category_orders={"delay_bucket": order}, title="Delay buckets by carrier (share of units)",
                     color_discrete_sequence=["#1E9E5A", "#5FC4BF", "#F2A541", "#E07B39", "#D64545", "#9AA5B1"])
        fig.update_yaxes(tickformat=".0%", title_text="Share of units")
        V.show(fig, "del_bucket", filter_key="carrier")

# ------------------------------------------------------------------ speed
with tabs[1]:
    speed_cols = ["c2d_days", "c2p_days", "c2s_days", "s2d_days", "c2slam_days", "s2p_days"]
    s1, s2, s3 = st.columns(3)
    col = s1.selectbox("Speed metric", speed_cols, format_func=lambda c: MEASURES[c][0], key="spd_col")
    by = s2.selectbox("Compare by", BREAK_DIMS, key="spd_by")
    agg = s3.selectbox("Trend statistic", ["mean", "median", "p90", "p95"], format_func=lambda a: AGGREGATIONS[a][0],
                       key="spd_agg")
    st.caption("All speed metrics are in calendar days (dates have no time component). "
               "Values are NULL when a date is missing or the sequence is impossible (e.g. delivered before shipped).")
    stats = cache.distribution_stats(col, f)
    if stats.empty or not stats.at[0, "n"]:
        st.info("No valid values for this metric under the current filters.")
    else:
        r = stats.iloc[0]
        cs = st.columns(8)
        for c, (lbl, v) in zip(cs, [("Mean", r["mean"]), ("Median", r["median"]), ("Min", r["min"]), ("Max", r["max"]),
                                    ("Std dev", r["std"]), ("P90", r["p90"]), ("P95", r["p95"]), ("Units", r["n"])]):
            c.metric(lbl, f"{v:,.0f}" if lbl == "Units" else f"{v:.2f} d")
        g1, g2 = st.columns(2)
        with g1:
            V.show(V.histogram_from_counts(cache.histogram(col, f, (0, 30)), f"{MEASURES[col][0]} (clipped at 30)",
                                           title=f"{MEASURES[col][0]} distribution"), "spd_hist")
        with g2:
            V.show(V.box_from_stats(cache.box_stats(col, f, by), MEASURES[col][0],
                                    title=f"{MEASURES[col][0]} by {DIMENSIONS[by].label}"), "spd_box")
        sk = stat_key(col, agg)
        trend = cache.grouped((sk,), f, (), gran)
        trend["period"] = pd.to_datetime(trend["period"])
        V.show(V.line_chart(trend, "period", [sk], title=f"{metric(sk).label} over time"), "spd_trend")
        section(f"{MEASURES[col][0]} statistics by {DIMENSIONS[by].label}")
        tbl = cache.distribution_stats(col, f, by)
        st.dataframe(tbl, hide_index=True, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                    ("mean", "median", "min", "max", "std", "p90", "p95")})
        st.download_button("⬇ Export CSV", tbl.to_csv(index=False).encode(), "speed_stats.csv", key="dl_spd")
    section("All speed metrics side by side (mean days)")
    sm = cache.grouped(tuple(f"{c}_avg" for c in ("c2d", "c2p", "c2s", "s2d", "c2slam", "s2p")), f, (by,), None, 100)
    metric_table(sm, key="spd_all", export_name="speed_by_dimension")

# ------------------------------------------------------------------ promise vs actual
with tabs[2]:
    p1, p2 = st.columns(2)
    with p1:
        h = cache.histogram("ead_error_days", f, (-10, 15))
        V.show(V.histogram_from_counts(h, "Actual delivery − EAD (days)", title="Estimated (EAD) vs actual delivery"),
               "pva_ead")
    with p2:
        h2 = cache.histogram("delay_vs_latest_pdd_days", f, (-10, 15))
        V.show(V.histogram_from_counts(h2, "Actual delivery − latest PDD (days)",
                                       title="Latest promised date vs actual delivery"), "pva_lpdd")
    pdim = st.selectbox("Compliance by", BREAK_DIMS, key="pva_dim")
    comp = cache.grouped(("on_time_delivery_rate", "latest_pdd_compliance", "ead_compliance", "ead_within_pdd_rate",
                          "avg_delivery_delay"), f, (pdim,), None, 100)
    long = comp.melt(id_vars=[pdim, "n_units"], value_vars=["on_time_delivery_rate", "latest_pdd_compliance",
                                                             "ead_compliance", "ead_within_pdd_rate"])
    long["variable"] = long["variable"].map(V.label_of)
    import plotly.express as px
    fig = px.bar(long, x=pdim, y="value", color="variable", barmode="group", title="Promise compliance rates")
    fig.update_yaxes(tickformat=".0%", title_text="Rate")
    fig.update_xaxes(type="category")
    V.show(fig, "pva_bar", filter_key=pdim)
    metric_table(comp, key="pva_tbl", export_name="promise_compliance")

# ------------------------------------------------------------------ rescheduling
with tabs[3]:
    rk = cache.kpis(("reschedule_rate", "avg_reschedules", "avg_reschedules_rescheduled", "x41_rate", "x42_rate"), f)
    render_simple_cards(rk)
    r1, r2 = st.columns(2)
    with r1:
        rts = cache.grouped(("reschedule_rate", "x41_rate", "x42_rate"), f, (), gran)
        rts["period"] = pd.to_datetime(rts["period"])
        V.show(V.line_chart(rts, "period", ["reschedule_rate", "x41_rate", "x42_rate"],
                            title="Rescheduling evolution (X41 carrier / X42 customer)"), "rs_ts")
    with r2:
        dist = cache.grouped(("dea", "on_time_delivery_rate", "cpu"), f, ("reschedules",), None, 30)
        dist["r"] = dist["reschedules"].astype(int)
        dist = dist.sort_values("r")
        V.show(V.dual_axis_chart(dist, "reschedules", "n_units", "dea",
                                 title="Units and DEA by number of reschedules"), "rs_dist")
    rdim = st.selectbox("Rescheduling by", BREAK_DIMS, key="rs_dim")
    metric_table(cache.grouped(("reschedule_rate", "avg_reschedules", "x41_rate", "x42_rate", "dea"), f, (rdim,), None, 100),
                 key="rs_tbl", export_name="rescheduling")

# ------------------------------------------------------------------ scheduled vs unscheduled
with tabs[4]:
    sdm = ("shipments", "dea", "on_time_delivery_rate", "avg_delivery_delay", "c2d_avg", "s2d_avg", "cpu", "kpu",
           "dnr_rate", "reschedule_rate")
    metric_table(cache.grouped(sdm, f, ("sd_flag",)), key="sd_tbl", export_name="scheduled_unscheduled")
    sdt = cache.grouped(("dea", "on_time_delivery_rate"), f, ("sd_flag",), gran, 20)
    sdt["period"] = pd.to_datetime(sdt["period"])
    q1, q2 = st.columns(2)
    with q1:
        V.show(V.line_chart(sdt, "period", ["dea"], color="sd_flag", title="DEA: scheduled vs unscheduled"), "sd_dea")
    with q2:
        sdc = cache.grouped(("shipments",), f, ("country", "sd_flag"))
        V.show(V.bar_chart(sdc, "country", "shipments", color="sd_flag", barmode="stack",
                           title="Scheduled vs unscheduled volume by country"), "sd_ctry", filter_key="country")

# ------------------------------------------------------------------ comparison table
with tabs[5]:
    t1, t2 = st.columns([1, 1])
    tdim = t1.multiselect("Group by (1–2 dimensions)", BREAK_DIMS, default=["carrier", "country"], max_selections=2,
                          key="del_tbl_dims")
    min_n = t2.number_input("Minimum units per group", 0, 100000, 100, key="del_tbl_min")
    cols = ("shipments", "dea", "dea_miss_rate", "on_time_delivery_rate", "avg_delivery_delay", "c2d_avg", "c2d_median",
            "c2d_p90", "s2d_avg", "reschedule_rate")
    if tdim:
        metric_table(cache.grouped(cols, f, tuple(tdim), None, int(min_n)), key="del_tbl", export_name="delivery_table",
                     height=480)
