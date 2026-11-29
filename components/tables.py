"""Consistent formatting of metric tables + CSV export."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import visualizations as V
from src.semantic_layer import DIMENSIONS, metric


def column_config(df: pd.DataFrame) -> dict:
    """Streamlit column configs that keep numbers sortable while displaying units."""
    cfg = {}
    for c in df.columns:
        if c in DIMENSIONS or c == "period":
            cfg[c] = st.column_config.TextColumn(V.label_of(c)) if c != "period" else st.column_config.DateColumn("Period")
            continue
        if c == "n_units":
            cfg[c] = st.column_config.NumberColumn("Units", format="%d")
            continue
        try:
            m = metric(c)
        except KeyError:
            continue
        fmt = {"pct": "percent", "days": "%.2f d", "ratio": "%.4f", "count": "localized"}[m.unit]
        cfg[c] = st.column_config.NumberColumn(m.label, format=fmt, help=m.definition[:300])
    return cfg


def metric_table(df: pd.DataFrame, *, key: str, height: int | None = None, export_name: str | None = None) -> None:
    st.dataframe(df, hide_index=True, width="stretch", column_config=column_config(df),
                 height=height or "auto")
    if export_name:
        st.download_button("⬇ Export CSV", df.to_csv(index=False).encode("utf-8"), file_name=f"{export_name}.csv",
                           mime="text/csv", key=f"dl_{key}")
