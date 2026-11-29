"""AI-Powered Logistics Intelligence Dashboard – entry point.

Run locally:  streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Logistics Intelligence Dashboard", page_icon="📦", layout="wide",
                   initial_sidebar_state="auto")

from components.chat_panel import render_chat_widget  # noqa: E402
from components.filter_panel import render_filter_panel  # noqa: E402
from components.theme import apply_theme  # noqa: E402
from src.database import get_connection  # noqa: E402
from src.session_manager import PAGES, init_state  # noqa: E402

apply_theme()
init_state()

try:
    get_connection()
except FileNotFoundError as err:
    st.error(f"Dataset not available: {err}")
    st.stop()

pages = {key: st.Page(p["file"], title=p["title"], icon=p["icon"], url_path=key, default=key == "executive")
         for key, p in PAGES.items()}
nav = st.navigation({
    "Dashboards": [pages[k] for k in ("executive", "delivery", "network", "customer", "geography")],
    "Self-service & reference": [pages[k] for k in ("explorer", "assistant", "quality")],
}, expanded=True)

# Navigation requested by the AI assistant (or any component) in the previous run.
target = st.session_state.pop("_nav_target", None)
if target and pages[target].url_path != nav.url_path:
    st.switch_page(pages[target])

on_assistant_page = nav.url_path == "assistant"
st.sidebar.markdown("## 📦 Logistics Intelligence")
render_filter_panel()
st.sidebar.caption("Data: 955,828 shipments · 2024 · Built with Streamlit, DuckDB, Parquet, Plotly & Gemini.")

nav.run()

# Floating assistant (launcher bottom-right) on every page except the full-page assistant.
if not on_assistant_page:
    render_chat_widget(nav.url_path or "executive")
