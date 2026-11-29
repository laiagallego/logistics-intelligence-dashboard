"""Streamlit-cached wrappers around the query engine.

Cache keys are the (JSON-serialisable) arguments, i.e. metric keys + filters, so identical
requests from the dashboard and the AI assistant share results.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import streamlit as st

from . import metrics as M
from . import time_analysis as T

TTL = 3600


@st.cache_data(ttl=TTL, max_entries=2000, show_spinner=False)
def kpis(keys: tuple[str, ...], filters: dict[str, Any], date_range: tuple[date, date] | None = None) -> dict:
    return M.kpis(list(keys), filters, date_range)


@st.cache_data(ttl=TTL, max_entries=2000, show_spinner=False)
def grouped(keys: tuple[str, ...], filters: dict[str, Any], dims: tuple[str, ...] = (), granularity: str | None = None,
            min_sample: int = 0, order_by: str | None = None, ascending: bool = False,
            top_n: int | None = None) -> pd.DataFrame:
    return M.grouped(list(keys), filters, list(dims), granularity=granularity, min_sample=min_sample,
                     order_by=order_by, ascending=ascending, top_n=top_n)


@st.cache_data(ttl=TTL, max_entries=500, show_spinner=False)
def distribution_stats(column: str, filters: dict[str, Any], by: str | None = None) -> pd.DataFrame:
    return M.distribution_stats(column, filters, by)


@st.cache_data(ttl=TTL, max_entries=500, show_spinner=False)
def histogram(column: str, filters: dict[str, Any], clip: tuple[float, float] | None = None,
              by: str | None = None) -> pd.DataFrame:
    return M.histogram(column, filters, clip=clip, by=by)


@st.cache_data(ttl=TTL, max_entries=500, show_spinner=False)
def box_stats(column: str, filters: dict[str, Any], by: str) -> pd.DataFrame:
    return M.box_stats(column, filters, by)


@st.cache_data(ttl=TTL, max_entries=500, show_spinner=False)
def reason_pareto(kind: str, filters: dict[str, Any]) -> pd.DataFrame:
    return M.reason_pareto(kind, filters)


@st.cache_data(ttl=TTL, max_entries=200, show_spinner=False)
def date_bounds(date_col: str, filters: dict[str, Any] | None = None) -> dict:
    return M.date_bounds(date_col, filters)


@st.cache_data(ttl=TTL, max_entries=2000, show_spinner=False)
def distinct_values(column: str, filters: dict[str, Any] | None = None, ignore_key: str | None = None,
                    search: str | None = None, limit: int = 500) -> list[str]:
    return M.distinct_values(column, filters, ignore_key=ignore_key, search=search, limit=limit)


@st.cache_data(ttl=TTL, max_entries=500, show_spinner=False)
def compare(keys: tuple[str, ...], filters: dict[str, Any], mode: str, anchor: date | None = None,
            current: tuple[date, date] | None = None, previous: tuple[date, date] | None = None) -> dict:
    return T.compare(list(keys), filters, mode, anchor=anchor, current=current, previous=previous)


@st.cache_data(ttl=TTL, max_entries=50, show_spinner=False)
def ordered_categories(dim: str, filters: dict[str, Any]) -> list[str]:
    return M.ordered_categories(dim, filters)
