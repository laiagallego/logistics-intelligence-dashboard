"""Dashboard tests with Streamlit's AppTest (headless): pages load, filters persist and sync,
chips remove filters, explorer configurations render, edge cases do not crash."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")
PAGES = ["views/01_Executive_Overview.py", "views/02_Delivery_and_Speed.py", "views/03_Network_and_Carriers.py",
         "views/04_Customer_Experience.py", "views/05_Geographic_Analysis.py", "views/06_Advanced_Analytics.py",
         "views/07_Data_Quality.py", "views/08_AI_Assistant.py"]


@pytest.fixture(scope="module")
def at():
    app = AppTest.from_file(APP, default_timeout=300)
    app.run()
    return app


def _ok(app):
    assert not app.exception, [e.value for e in app.exception]


def test_all_pages_load(at):
    for p in PAGES:
        at.switch_page(p)
        at.run()
        _ok(at)


def test_filters_persist_and_sync(at):
    at.switch_page(PAGES[0])
    at.session_state["filters"] = {**at.session_state["filters"], "country": ["ES", "IT"]}
    at.session_state["_sync_widgets"] = True
    at.run()
    _ok(at)
    assert at.multiselect(key="w_country").value == ["ES", "IT"]
    at.switch_page(PAGES[2])
    at.run()
    _ok(at)
    assert at.session_state["filters"]["country"] == ["ES", "IT"]  # persisted across pages
    chip = [b for b in at.button if b.label.startswith("✕ Country")][0]
    chip.click().run()
    assert at.session_state["filters"]["country"] == []


@pytest.mark.parametrize("cfg", [
    {"metrics": ["dea", "cpu"], "primary_dim": "carrier", "secondary_dim": "country", "chart_type": "Heatmap"},
    {"metrics": ["dea"], "primary_dim": "carrier", "use_time": True, "granularity": "month", "chart_type": "Line chart"},
    {"metrics": ["stat:c2d_days:p95"], "primary_dim": "warehouse_type", "chart_type": "Box plot"},
    {"metrics": ["contacts"], "primary_dim": "contact_reason", "chart_type": "Pareto chart"},
    {"metrics": ["mbf"], "primary_dim": "carrier", "use_time": True, "granularity": "quarter", "chart_type": "Pivot table"},
])
def test_explorer_configs(at, cfg):
    from src.session_manager import DEFAULT_EXPLORER
    at.switch_page(PAGES[5])
    at.session_state["explorer"] = {**DEFAULT_EXPLORER, **cfg}
    at.session_state["_sync_explorer"] = True
    at.run()
    _ok(at)
    assert at.session_state["ex_chart"] == cfg["chart_type"]


def test_empty_and_tiny_populations(at):
    for scen in ({"date_from": "2030-01-01", "date_to": "2030-02-01"}, {"country": ["LU"]},
                 {"contact_reason": ["Customs Issue"]}):
        base = {**at.session_state["filters"], "country": [], "date_from": None, "date_to": None, "contact_reason": []}
        at.session_state["filters"] = {**base, **scen}
        at.session_state["_sync_widgets"] = True
        for p in PAGES[:6]:
            at.switch_page(p)
            at.run()
            _ok(at)


def test_floating_chat_widget_opens_and_closes(at):
    at.switch_page(PAGES[0])
    at.run()
    fab = [b for b in at.button if b.key == "chat_fab_btn"][0]
    if at.session_state["chat_widget_open"]:
        fab.click().run()
    assert at.session_state["chat_widget_open"] is False
    [b for b in at.button if b.key == "chat_fab_btn"][0].click().run()
    _ok(at)
    assert at.session_state["chat_widget_open"] is True
    assert [c.key for c in at.chat_input] == ["chat_input_widget"]
    assert at.pills  # quick-reply chips rendered
    [b for b in at.button if b.key == "chat_close_btn"][0].click().run()
    assert at.session_state["chat_widget_open"] is False
    at.switch_page(PAGES[7])  # full-page assistant: no floating widget
    at.run()
    _ok(at)
    assert not [b for b in at.button if b.key == "chat_fab_btn"]
