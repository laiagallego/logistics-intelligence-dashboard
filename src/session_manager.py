"""Shared application state (Streamlit session_state).

The dashboard widgets and the AI assistant read and write the SAME objects:

* ``filters``   – global filter dict (see ``src/filters.py``)
* ``explorer``  – Advanced Analytics configuration
* ``chat``      – assistant conversation (messages + rendered artefacts)

Programmatic changes (AI, chip removal, reset) set ``_sync_widgets`` so the sidebar widgets
are re-seeded from the filter dict on the next run (widget values cannot be changed after
the widget has been instantiated in the same run).
"""
from __future__ import annotations

import copy
from typing import Any

import streamlit as st

from .filters import default_filters, normalise

PAGES: dict[str, dict[str, str]] = {
    "executive": {"file": "views/01_Executive_Overview.py", "title": "Executive Overview", "icon": ":material/dashboard:"},
    "delivery": {"file": "views/02_Delivery_and_Speed.py", "title": "Delivery & Speed", "icon": ":material/local_shipping:"},
    "network": {"file": "views/03_Network_and_Carriers.py", "title": "Network & Carriers", "icon": ":material/hub:"},
    "customer": {"file": "views/04_Customer_Experience.py", "title": "Customer Experience", "icon": ":material/support_agent:"},
    "geography": {"file": "views/05_Geographic_Analysis.py", "title": "Geographic Analysis", "icon": ":material/public:"},
    "explorer": {"file": "views/06_Advanced_Analytics.py", "title": "Advanced Analytics", "icon": ":material/query_stats:"},
    "quality": {"file": "views/07_Data_Quality.py", "title": "Data Quality & KPIs", "icon": ":material/fact_check:"},
    "assistant": {"file": "views/08_AI_Assistant.py", "title": "AI Assistant", "icon": ":material/smart_toy:"},
}

DEFAULT_EXPLORER: dict[str, Any] = {
    "metrics": ["dea"],
    "primary_dim": "carrier",
    "secondary_dim": None,
    "use_time": False,
    "granularity": "month",
    "chart_type": "Bar chart",
    "sort_by": None,
    "ascending": False,
    "top_n": 20,
    "min_sample": 0,
    "comparison": "None",
    "measure": None,
    "aggregation": "mean",
}


def init_state() -> None:
    ss = st.session_state
    if "filters" not in ss:
        ss.filters = default_filters()
        ss._sync_widgets = True
    if "explorer" not in ss:
        ss.explorer = copy.deepcopy(DEFAULT_EXPLORER)
    ss.setdefault("chat", [])
    ss.setdefault("comparison_mode", "mom")
    ss.setdefault("_selection_seen", {})
    ss.setdefault("ai_calls", [])


def get_filters() -> dict[str, Any]:
    return st.session_state.filters


def set_filters(new_filters: dict[str, Any], *, sync: bool = True) -> None:
    st.session_state.filters = normalise(new_filters)
    if sync:
        st.session_state._sync_widgets = True


def update_filters(**changes: Any) -> None:
    f = copy.deepcopy(get_filters())
    f.update(changes)
    set_filters(f)


def reset_filters() -> None:
    keep = {k: st.session_state.filters.get(k) for k in ("date_dim", "granularity")}
    f = default_filters()
    f.update(keep)
    set_filters(f)


def request_navigation(page_key: str) -> None:
    if page_key in PAGES:
        st.session_state._nav_target = page_key


def set_explorer(config: dict[str, Any]) -> None:
    cfg = copy.deepcopy(DEFAULT_EXPLORER)
    cfg.update({k: v for k, v in config.items() if k in DEFAULT_EXPLORER})
    st.session_state.explorer = cfg
    st.session_state._sync_explorer = True
