"""Global sidebar filter panel (rendered once per run from app.py, so it persists across pages).

Widgets are seeded from ``st.session_state.filters`` whenever ``_sync_widgets`` is set (AI
changes, chip removal, reset) and written back to it after rendering. Options of each
multi-select are DEPENDENT on the other active filters (e.g. selecting Spain limits carriers,
postal areas and postal codes to those present in Spain).
"""
from __future__ import annotations

import calendar
from datetime import date

import streamlit as st

from src import cache
from src.filters import BOOL_FILTERS, LIST_FILTERS, REASON_FILTERS, normalise
from src.semantic_layer import DATE_DIMENSIONS, GRANULARITIES
from src.session_manager import reset_filters, set_filters

TRI = ["All", "Yes", "No"]
GROUPS = {
    "Geography": ["country", "postal_area", "dest_postal_code"],
    "Network & carrier": ["carrier", "network_type", "warehouse_type", "origin_node"],
    "Delivery": ["sd_flag", "volume_type", "dea_status", "dea_miss_reason"],
    "Customer": ["contact_reason", "concession_reason"],
}
BOOL_GROUPS = {
    "Delivery": ["is_delivered", "is_rescheduled", "x41_scan", "x42_scan", "long_promise"],
    "Customer": ["has_contact", "has_concession", "dnr_flag"],
}
HIGH_CARD = {"dest_postal_code"}


def _seed(f: dict) -> None:
    ss = st.session_state
    for k in [*LIST_FILTERS, *REASON_FILTERS]:
        ss[f"w_{k}"] = list(f[k])
    for k in BOOL_FILTERS:
        ss[f"w_{k}"] = "All" if f[k] is None else ("Yes" if f[k] else "No")
    for k in ("years", "quarters", "months", "weeks", "weekdays"):
        ss[f"w_{k}"] = list(f[k])
    ss["w_date_dim"] = f["date_dim"]
    ss["w_granularity"] = f["granularity"]
    ss["w_date_range"] = tuple(d for d in (f["date_from"], f["date_to"]) if d) or ()
    ss._sync_widgets = False


def render_filter_panel() -> dict:
    ss = st.session_state
    f = normalise(ss.filters)
    if ss.get("_sync_widgets") or "w_country" not in ss:
        _seed(f)

    sb = st.sidebar
    sb.markdown("### 🎛️ Global filters")
    c1, c2 = sb.columns(2)
    if c1.button("Reset all", width="stretch", help="Clear every filter (date perspective is kept)"):
        reset_filters()
        st.rerun()
    c2.caption(f"{sum(1 for _ in _active(f))} active")

    new = dict(f)
    # ---------------------------------------------------------------- time
    with sb.expander("📅 Time", expanded=True):
        new["date_dim"] = st.selectbox("Date perspective", list(DATE_DIMENSIONS),
                                       format_func=lambda k: DATE_DIMENSIONS[k][0], key="w_date_dim",
                                       help="Timeline used by all date filters, trends and comparisons. "
                                            "PDD is the main dashboard timeline (documentation).")
        bounds = cache.date_bounds(DATE_DIMENSIONS[new["date_dim"]][1])
        dmin, dmax = bounds["min"] or date(2024, 1, 1), bounds["max"] or date(2024, 12, 31)
        rng = st.date_input("Date range", key="w_date_range", min_value=date(2000, 1, 1),
                            max_value=date(2100, 12, 31), format="YYYY-MM-DD",
                            help=f"Data available {dmin} → {dmax}. Leave empty for all dates.")
        if isinstance(rng, (tuple, list)) and len(rng) == 2:
            new["date_from"], new["date_to"] = rng[0], rng[1]
        elif isinstance(rng, (tuple, list)) and len(rng) == 1:
            new["date_from"], new["date_to"] = rng[0], None
        else:
            new["date_from"] = new["date_to"] = None
        new["granularity"] = st.selectbox("Time granularity", list(GRANULARITIES),
                                          format_func=GRANULARITIES.get, key="w_granularity")
        cc1, cc2 = st.columns(2)
        new["years"] = cc1.multiselect("Year", [2023, 2024, 2025], key="w_years", placeholder="All")
        new["quarters"] = cc2.multiselect("Quarter", [1, 2, 3, 4], key="w_quarters", placeholder="All",
                                          format_func=lambda q: f"Q{q}")
        new["months"] = st.multiselect("Month", list(range(1, 13)), key="w_months", placeholder="All",
                                       format_func=lambda m: calendar.month_abbr[m])
        cc3, cc4 = st.columns(2)
        new["weeks"] = cc3.multiselect("ISO week", list(range(1, 54)), key="w_weeks", placeholder="All")
        new["weekdays"] = cc4.multiselect("Weekday", list(range(1, 8)), key="w_weekdays", placeholder="All",
                                          format_func=lambda d: calendar.day_abbr[d - 1])

    # ---------------------------------------------------------------- categorical groups
    labels = {**LIST_FILTERS, **REASON_FILTERS}
    for group, keys in GROUPS.items():
        n_active = sum(1 for k in keys if f[k]) + sum(1 for k in BOOL_GROUPS.get(group, []) if f[k] is not None)
        with sb.expander(f"{group}{f'  ·  {n_active} active' if n_active else ''}", expanded=bool(n_active)):
            for k in keys:
                label = labels[k][0]
                selected = st.session_state.get(f"w_{k}", [])
                if k in HIGH_CARD:
                    search = st.text_input(f"Search {label.lower()}", key=f"s_{k}", placeholder="e.g. 080, SW1, 101")
                    opts = cache.distinct_values(k, new, k, search or None, 200)
                    help_txt = "Top 200 codes by volume matching your search (and the other filters)."
                else:
                    opts = cache.distinct_values(k, new, k, None, 1000)
                    help_txt = "Options depend on the other active filters. Empty = all."
                options = list(dict.fromkeys([*selected, *opts]))
                new[k] = st.multiselect(label, options, key=f"w_{k}", placeholder="All", help=help_txt)
            for k in BOOL_GROUPS.get(group, []):
                choice = st.segmented_control(BOOL_FILTERS[k][0], TRI, key=f"w_{k}") or "All"
                new[k] = None if choice == "All" else choice == "Yes"

    new = normalise(new)
    if new != f:
        set_filters(new, sync=False)
    return new


def _active(f: dict):
    for k in [*LIST_FILTERS, *REASON_FILTERS, "years", "quarters", "months", "weeks", "weekdays"]:
        if f.get(k):
            yield k
    for k in BOOL_FILTERS:
        if f.get(k) is not None:
            yield k
    if f.get("date_from") or f.get("date_to"):
        yield "date"
