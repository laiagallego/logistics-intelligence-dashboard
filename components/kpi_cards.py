"""KPI cards with period comparison deltas (colour = better/worse, not up/down)."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

from src.semantic_layer import format_value, metric


def _delta_text(row: dict[str, Any]) -> tuple[str, str]:
    if row.get("previous") is None or row.get("current") is None:
        return "no comparison", "na"
    unit = row["unit"]
    arrow = "▲" if (row["abs_change"] or 0) > 0 else ("▼" if (row["abs_change"] or 0) < 0 else "■")
    if unit == "pct":
        txt = f"{arrow} {row['pp_change']:+.2f} pp"
    elif unit == "days":
        txt = f"{arrow} {row['abs_change']:+.2f} d"
        if row.get("pct_change") is not None:
            txt += f" ({row['pct_change'] * 100:+.1f}%)"
    else:
        txt = f"{arrow} {row['pct_change'] * 100:+.1f}%" if row.get("pct_change") is not None else f"{arrow}"
    cls = {"better": "better", "worse": "worse"}.get(row["direction"], "neutral")
    return txt, cls


def kpi_card(label: str, value: str, delta: str = "", cls: str = "na", prev: str = "", help_text: str = "") -> str:
    return (f'<div class="kpi-card" title="{html.escape(help_text)}"><div class="lbl">{html.escape(label)}</div>'
            f'<div class="val">{html.escape(value)}</div>'
            f'<div class="dl {cls}">{html.escape(delta)}</div><div class="prev">{html.escape(prev)}</div></div>')


def _per_row(per_row: int) -> int:
    return per_row


def render_cards(rows: list[dict[str, Any]], per_row: int = 5) -> None:
    """Render comparison rows from ``time_analysis.compare`` as cards."""
    per_row = _per_row(per_row)
    for i in range(0, len(rows), per_row):
        cols = st.columns(per_row)
        for col, row in zip(cols, rows[i:i + per_row]):
            m = metric(row["metric"])
            delta, cls = _delta_text(row)
            prev = f"prev: {format_value(row['previous'], m.unit)}" if row.get("previous") is not None else ""
            col.markdown(kpi_card(m.label, format_value(row["current"], m.unit), delta, cls, prev,
                                  f"{m.definition} Formula: {m.formula}"), unsafe_allow_html=True)


def render_simple_cards(values: dict[str, Any], per_row: int = 5) -> None:
    per_row = _per_row(per_row)
    keys = list(values)
    for i in range(0, len(keys), per_row):
        cols = st.columns(per_row)
        for col, k in zip(cols, keys[i:i + per_row]):
            m = metric(k)
            col.markdown(kpi_card(m.label, format_value(values[k], m.unit), "", "na", "",
                                  f"{m.definition} Formula: {m.formula}"), unsafe_allow_html=True)
