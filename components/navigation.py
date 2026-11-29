"""Page header: title, date perspective, period and removable active-filter chips."""
from __future__ import annotations

import html

import streamlit as st

from src import cache
from src.filters import BOOL_FILTERS, CALENDAR_FILTERS, LIST_FILTERS, REASON_FILTERS, normalise
from src.semantic_layer import DATE_DIMENSIONS
from src.session_manager import get_filters, set_filters


def page_header(title: str, subtitle: str = "") -> None:
    f = normalise(get_filters())
    dim_label, col = DATE_DIMENSIONS[f["date_dim"]]
    b = cache.date_bounds(col)
    start = f["date_from"] or b["min"]
    end = f["date_to"] or b["max"]
    st.markdown(
        f'<div class="lid-header"><h1>{html.escape(title)}</h1>'
        f'<div class="sub">{html.escape(subtitle)}{" · " if subtitle else ""}'
        f'Timeline: <b>{html.escape(dim_label)}</b> · Period: <b>{start} → {end}</b></div></div>',
        unsafe_allow_html=True,
    )
    _filter_chips(f)


def _filter_chips(f: dict) -> None:
    chips: list[tuple[str, str, str]] = []
    for k, (label, _) in {**LIST_FILTERS, **REASON_FILTERS}.items():
        if f[k]:
            v = ", ".join(f[k][:3]) + (f" +{len(f[k]) - 3}" if len(f[k]) > 3 else "")
            chips.append((k, label, v))
    for k, (label, _) in CALENDAR_FILTERS.items():
        if f[k]:
            chips.append((k, label, ", ".join(map(str, f[k]))))
    for k, (label, _) in BOOL_FILTERS.items():
        if f[k] is not None:
            chips.append((k, label, "Yes" if f[k] else "No"))
    if f["date_from"] or f["date_to"]:
        chips.append(("date", "Dates", f"{f['date_from'] or '…'} → {f['date_to'] or '…'}"))
    if not chips:
        st.caption("No filters active — showing all 955,828 shipments (units). Use the sidebar or ask the assistant.")
        return
    st.caption("Active filters (click ✕ to remove):")
    cols = st.columns(min(len(chips), 6))
    for i, (k, label, v) in enumerate(chips):
        if cols[i % len(cols)].button(f"✕ {label}: {v}", key=f"chip_{k}", width="stretch"):
            new = dict(f)
            if k == "date":
                new["date_from"] = new["date_to"] = None
            elif k in BOOL_FILTERS:
                new[k] = None
            else:
                new[k] = []
            set_filters(new)
            st.rerun()


def empty_guard(n_units: int | float | None) -> bool:
    """Show an informative message and return True when the filtered population is empty."""
    if not n_units:
        st.info("No shipments match the current filters. Remove a filter (chips above) or press **Reset all**.")
        return True
    return False
