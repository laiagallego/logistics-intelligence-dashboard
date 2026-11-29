"""Page 5 — Geographic Analysis.

Country-level maps use Plotly's built-in country geometries (ISO-3). Postal codes have no
coordinates in the data and paid geocoding is not allowed, so postal analysis uses postal
AREAS (first digits / outward letters) in tables, treemaps and heatmaps — no invented points.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components.navigation import empty_guard, page_header
from components.tables import metric_table
from components.theme import section
from src import cache
from src import visualizations as V
from src.semantic_layer import METRICS, metric
from src.session_manager import get_filters

page_header("Geographic Analysis", "Country map, postal areas and delivery hotspots")
f = get_filters()
if empty_guard(cache.kpis(("shipments",), f)["shipments"]):
    st.stop()

GEO_METRICS = ["shipments", "dea", "dea_miss_rate", "on_time_delivery_rate", "avg_delivery_delay", "c2d_avg",
               "c2d_median", "s2d_avg", "cpu", "kpu", "dnr_rate", "reschedule_rate", "mbf"]
m1, m2 = st.columns([2, 3])
gm = m1.selectbox("Map metric", GEO_METRICS, index=1, format_func=lambda k: METRICS[k].label, key="geo_metric")
m2.caption("Select a row in the country table to filter the whole dashboard by that country. Portugal has no postal codes in the data "
           "(13,272 units); Luxembourg has only ~140 units — interpret with care.")

ctry = cache.grouped(tuple(dict.fromkeys([gm, "shipments", "dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu",
                                          "dnr_rate"])), f, ("country", "country_name"))
from src.data_cleaning import COUNTRY_ISO3  # noqa: E402
ctry["country_iso3"] = ctry["country"].map(COUNTRY_ISO3)
g1, g2 = st.columns([3, 2])
with g1:
    V.show(V.choropleth(ctry, gm, title=f"{metric(gm).label} by destination country"), "geo_map")
with g2:
    ranked = ctry.sort_values(gm, ascending=metric(gm).higher_is_better is False).drop(columns=["country_iso3"])
    ranked = ranked.reset_index(drop=True)
    from components.tables import column_config
    ev = st.dataframe(ranked, hide_index=True, width="stretch", column_config=column_config(ranked), height=420,
                      on_select="rerun", selection_mode="single-row", key="geo_ctry_sel")
    rows = ev.selection.rows if ev and ev.selection else []
    if not rows:
        st.session_state._selection_seen.pop("geo_ctry_sel", None)
    elif rows[0] < len(ranked):
        chosen = ranked.at[rows[0], "country"]
        if st.session_state._selection_seen.get("geo_ctry_sel") != chosen:
            st.session_state._selection_seen["geo_ctry_sel"] = chosen
            from src.session_manager import update_filters
            update_filters(country=[chosen])
            st.rerun()
    st.download_button("⬇ Export CSV", ranked.to_csv(index=False).encode(), "countries.csv", key="dl_geo_ctry")

# ------------------------------------------------------------------ postal areas
section("Postal areas", "Postal area = first 2 digits (DE/ES/FR/IT), first digit (AT/LU) or outward letters (UK). "
        "Choose a country in the sidebar to drill down.")
p1, p2, p3 = st.columns(3)
pm = p1.selectbox("Metric", GEO_METRICS, index=GEO_METRICS.index("avg_delivery_delay"),
                  format_func=lambda k: METRICS[k].label, key="geo_pm")
pmin = p2.number_input("Min units per area", 0, 100000, 300, step=50, key="geo_pmin")
ptop = p3.slider("Top N hotspots", 5, 50, 20, key="geo_ptop")
mm = metric(pm)
areas = cache.grouped(tuple(dict.fromkeys([pm, "shipments", "dea", "avg_delivery_delay", "cpu", "kpu", "dnr_rate"])),
                      f, ("country", "postal_area"), None, int(pmin))
areas = areas.dropna(subset=["postal_area"])
if areas.empty:
    st.info("No postal area reaches the minimum sample size.")
else:
    t1, t2 = st.columns([3, 2])
    with t1:
        V.show(V.treemap(areas, ["country", "postal_area"], "n_units", pm,
                         title=f"Shipment density (size) and {mm.label} (colour) by postal area"), "geo_tree", height=520)
    with t2:
        worst = areas.sort_values(pm, ascending=mm.higher_is_better is True).head(ptop)
        V.show(V.bar_chart(worst, "postal_area", pm, horizontal=True, color_by_value=True,
                           reference=cache.kpis((pm,), f)[pm],
                           title=f"{ptop} {'worst' if mm.higher_is_better is not None else 'highest'} postal areas — {mm.label}"),
               "geo_hot", filter_key="postal_area", axis="y", height=520)
    metric_table(areas.sort_values("n_units", ascending=False), key="geo_areas", export_name="postal_areas", height=360)

# ------------------------------------------------------------------ hotspots over time
section("Delay hotspots over time", "Average delivery delay vs PDD (days) per postal area and month — "
        "top areas by volume within the current filters.")
hm_metric = st.selectbox("Heatmap metric", ["avg_delivery_delay", "late_delivery_rate", "dea_miss_rate", "cpu"],
                         format_func=lambda k: METRICS[k].label, key="geo_hm_m")
top_areas = cache.grouped(("shipments",), f, ("postal_area",), None, 0, "n_units", False, 25)["postal_area"].dropna().tolist()
if top_areas:
    hm = cache.grouped((hm_metric,), {**f, "postal_area": top_areas}, ("postal_area",), "month", 30)
    hm["period"] = pd.to_datetime(hm["period"]).dt.strftime("%Y-%m")
    V.show(V.heatmap(hm, "period", "postal_area", hm_metric,
                     title=f"{metric(hm_metric).label}: 25 largest postal areas × month"), "geo_hm", height=640)

# ------------------------------------------------------------------ postal codes
section("Postal code ranking", "Individual destination postal codes (no coordinates available — table view).")
q1, q2, q3, q4 = st.columns(4)
qm = q1.selectbox("Rank by", GEO_METRICS, index=GEO_METRICS.index("dnr_rate"),
                  format_func=lambda k: METRICS[k].label, key="geo_qm")
qmin = q2.number_input("Min units per code", 1, 10000, 30, key="geo_qmin")
qn = q3.slider("Rows", 10, 200, 25, key="geo_qn")
qworst = q4.toggle("Worst first", True, key="geo_qworst")
qmm = metric(qm)
asc = (qmm.higher_is_better is True) if qworst else (qmm.higher_is_better is False)
codes = cache.grouped(tuple(dict.fromkeys([qm, "shipments", "dea", "cpu", "kpu", "dnr_rate", "avg_delivery_delay"])),
                      f, ("country", "dest_postal_code"), None, int(qmin), qm, asc, int(qn))
metric_table(codes, key="geo_codes", export_name="postal_codes", height=420)
st.caption("Small samples make rates volatile: a code with 30 units and 1 DNR already shows 3.3%. Raise the minimum "
           "units to focus on robust hotspots.")
