"""Page 4 — Customer Experience."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from components.kpi_cards import render_simple_cards
from components.navigation import empty_guard, page_header
from components.tables import metric_table
from components.theme import section
from src import cache
from src import visualizations as V
from src.semantic_layer import DIMENSIONS, METRICS, metric
from src.session_manager import get_filters

page_header("Customer Experience", "Contacts, concessions and DNR from the customer's perspective")
f = get_filters()
k = cache.kpis(("shipments", "contacts", "cpu", "contact_rate", "conceded_units", "concessions", "kpu", "dnr_rate",
                "dnr_count", "damage_contact_rate", "delivery_contact_rate"), f)
if empty_guard(k["shipments"]):
    st.stop()
render_simple_cards({x: k[x] for x in ("contacts", "cpu", "contact_rate", "delivery_contact_rate", "damage_contact_rate",
                                        "conceded_units", "kpu", "concessions", "dnr_rate", "dnr_count")})

gran = f["granularity"]
# ------------------------------------------------------------------ pareto
section("What drives customer contacts and concessions?", "Pareto: bars = volume, line = cumulative share; "
        "the reasons left of the 80% line explain most of the problem.")
p1, p2 = st.columns(2)
with p1:
    pc = cache.reason_pareto("contact", f)
    if pc.empty:
        st.info("No contacts under the current filters.")
    else:
        V.show(V.pareto(pc, title="Contact reasons (number of contacts)", value_label="Contacts"), "cx_par_c")
with p2:
    pk = cache.reason_pareto("concession", f)
    if pk.empty:
        st.info("No concessions under the current filters.")
    else:
        V.show(V.pareto(pk, title="Concession reasons (records)", value_label="Concessions"), "cx_par_k")

# ------------------------------------------------------------------ evolution
section("Customer experience evolution")
ts = cache.grouped(("cpu", "kpu", "dnr_rate", "contact_rate", "delivery_contact_rate"), f, (), gran)
ts["period"] = pd.to_datetime(ts["period"])
e1, e2 = st.columns(2)
with e1:
    V.show(V.line_chart(ts, "period", ["cpu"], title="Contacts per unit (CPU)"), "cx_ts_cpu")
with e2:
    V.show(V.line_chart(ts, "period", ["kpu", "dnr_rate", "delivery_contact_rate"], title="KPU, DNR and delivery contacts"),
           "cx_ts_rates")
rts = cache.grouped(("contacts",), f, ("contact_reason",), gran)
rts["period"] = pd.to_datetime(rts["period"])
V.show(V.line_chart(rts, "period", ["contacts"], color="contact_reason", title="Contacts by reason over time", area=True),
       "cx_ts_reason")

# ------------------------------------------------------------------ by dimension
section("Customer experience by entity", "Click a bar to filter the dashboard.")
d1, d2 = st.columns(2)
cx_dim = d1.selectbox("Dimension", ["country", "carrier", "warehouse_type", "network_type", "volume_type", "sd_flag",
                                    "origin_node", "postal_area"], key="cx_dim")
cx_m = d2.selectbox("Metric", ["cpu", "kpu", "dnr_rate", "contact_rate", "delivery_contact_rate", "damage_contact_rate"],
                    format_func=lambda x: METRICS[x].label, key="cx_m")
min_n = 500 if cx_dim in ("origin_node", "postal_area") else 0
bd = cache.grouped((cx_m, "cpu", "kpu", "dnr_rate", "contacts"), f, (cx_dim,), None, min_n, cx_m, False, 25)
V.show(V.bar_chart(bd, cx_dim, cx_m, color_by_value=True, reference=k[cx_m] if cx_m in k else None,
                   title=f"{metric(cx_m).label} by {DIMENSIONS[cx_dim].label}" + (f" (≥{min_n} units, top 25)" if min_n else "")),
       "cx_bd", filter_key=cx_dim)
metric_table(bd, key="cx_bd_tbl", export_name="customer_experience_by_entity")

hm_dim = st.selectbox("Contact reasons heatmap by", ["carrier", "country", "warehouse_type", "volume_type"], key="cx_hm_dim")
units = cache.grouped(("shipments",), f, (hm_dim,)).set_index(hm_dim)["n_units"]
rr = cache.grouped(("contacts",), f, (hm_dim, "contact_reason"))
if not rr.empty:
    rr["contacts_per_1000_units"] = rr["contacts"] / rr[hm_dim].map(units) * 1000
    pv = rr.pivot_table(index="contact_reason", columns=hm_dim, values="contacts_per_1000_units")
    fig = px.imshow(pv, text_auto=".1f", aspect="auto", color_continuous_scale=["#F5F7FA", "#F2A541", "#D64545"],
                    title=f"Contacts per 1,000 units: reason × {DIMENSIONS[hm_dim].label}")
    V.show(fig, "cx_hm")

# ------------------------------------------------------------------ delay vs contacts
section("Delivery performance vs customer experience",
        "Observed associations only — correlation does not prove causation (other factors such as country, "
        "carrier or product size may drive both).")
r1, r2 = st.columns(2)
with r1:
    db = cache.grouped(("cpu", "kpu", "dnr_rate"), f, ("delay_bucket",))
    order = cache.ordered_categories("delay_bucket", f)
    long = db.melt(id_vars=["delay_bucket", "n_units"], value_vars=["cpu", "kpu"])
    long["variable"] = long["variable"].map(V.label_of)
    fig = px.bar(long, x="delay_bucket", y="value", color="variable", barmode="group",
                 category_orders={"delay_bucket": order}, title="CPU and KPU by delivery delay bucket")
    fig.update_yaxes(title_text="Per unit")
    V.show(fig, "cx_delay")
with r2:
    ds = cache.grouped(("dea", "cpu", "kpu", "avg_delivery_delay"), f, ("dea_status",))
    metric_table(ds, key="cx_dea_tbl")
    st.caption("CPU/KPU for DEA success vs DEA miss units.")
sc_dim = st.selectbox("Scatter unit of analysis", ["origin_node", "postal_area", "carrier"], key="cx_sc_dim")
sc_x = st.selectbox("X axis", ["avg_delivery_delay", "late_delivery_rate", "dea_miss_rate", "c2d_avg"],
                    format_func=lambda x: METRICS[x].label, key="cx_sc_x")
sc = cache.grouped((sc_x, "cpu", "kpu"), f, (sc_dim,), None, 500 if sc_dim != "carrier" else 0)
if len(sc) >= 3:
    d = sc[[sc_x, "cpu", "n_units"]].dropna()
    w = d["n_units"].astype(float)
    def wcorr(a, b, w):
        ma, mb = np.average(a, weights=w), np.average(b, weights=w)
        cov = np.average((a - ma) * (b - mb), weights=w)
        return cov / np.sqrt(np.average((a - ma) ** 2, weights=w) * np.average((b - mb) ** 2, weights=w))
    r = wcorr(d[sc_x].astype(float), d["cpu"].astype(float), w) if len(d) >= 3 else float("nan")
    V.show(V.scatter(sc, sc_x, "cpu", label=sc_dim, trendline=True,
                     title=f"{metric(sc_x).label} vs CPU by {DIMENSIONS[sc_dim].label} (volume-weighted r = {r:.2f}, n = {len(d)})"),
           "cx_scatter")
    st.caption(f"Each bubble is a {DIMENSIONS[sc_dim].label.lower()} with ≥500 units (size = units). r is a "
               "volume-weighted Pearson correlation: it measures association, not causation.")

# ------------------------------------------------------------------ X41 / X42
section("X41 / X42 reschedule scans", "X41 = logistics company called the customer to change the schedule; "
        "X42 = schedule change triggered by the customer.")
x1, x2 = st.columns(2)
with x1:
    metric_table(cache.grouped(("shipments", "dea", "cpu", "kpu", "dnr_rate", "avg_delivery_delay"), f, ("x41_scan",)),
                 key="cx_x41")
with x2:
    metric_table(cache.grouped(("shipments", "dea", "cpu", "kpu", "dnr_rate", "avg_delivery_delay"), f, ("x42_scan",)),
                 key="cx_x42")
xc = cache.grouped(("x41_rate", "x42_rate"), f, ("carrier",))
long = xc.melt(id_vars=["carrier", "n_units"], value_vars=["x41_rate", "x42_rate"])
long["variable"] = long["variable"].map(V.label_of)
fig = px.bar(long, x="carrier", y="value", color="variable", barmode="group", title="X41 vs X42 rate by carrier")
fig.update_yaxes(tickformat=".1%", title_text="Share of units")
V.show(fig, "cx_x_car", filter_key="carrier")
