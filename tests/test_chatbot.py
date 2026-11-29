"""Assistant tests that do not need an API key: tool layer, consistency with the dashboard,
dashboard-control side effects, rate limiting and the function-calling loop with a fake Gemini client."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from src import ai_tools as A
from src import metrics as M
from src.chatbot import Assistant, AssistantError, RateLimiter
from src.filters import default_filters, with_changes


def ctx(**f):
    return A.ToolContext(filters=with_changes(default_filters(), **f), explorer={})


def test_calculate_kpi_matches_dashboard():
    c = ctx(country=["DE"])
    r = A.calculate_kpi(c, ["dea", "cpu", "c2d_avg"])
    d = M.kpis(["dea", "cpu", "c2d_avg"], c.filters)
    for k in d:
        assert abs(r["values"][k] - d[k]) < 1e-6
    assert c.filters_changed is False  # questions do not change the dashboard


def test_set_and_remove_filters_change_shared_state():
    c = ctx()
    r = A.set_filters(c, {"country": ["ES", "IT"], "date_from": "2024-03-01", "date_to": "2024-03-31"})
    assert c.filters_changed and c.filters["country"] == ["ES", "IT"] and r["matching_units"] > 0
    A.remove_filters(c, ["country"])
    assert c.filters["country"] == [] and c.filters["date_from"] is not None
    A.clear_filters(c)
    assert c.filters["date_from"] is None


def test_unknown_values_reported():
    r = A.set_filters(ctx(), {"country": ["Germany"]})
    assert r["warnings"]


def test_navigation_granularity_explorer():
    c = ctx()
    A.navigate_page(c, "geography")
    assert c.navigate_to == "geography"
    assert "error" in A.navigate_page(c, "nowhere")
    A.set_time_granularity(c, "quarter")
    assert c.filters["granularity"] == "quarter"
    A.update_advanced_analytics(c, ["cpu"], "network_type", "volume_type")
    assert c.explorer_changed and c.navigate_to == "explorer" and c.explorer["primary_dim"] == "network_type"


def test_rank_compare_trend_chart():
    c = ctx()
    r = A.rank_entities(c, "dea_miss_rate", "carrier", top_n=3)
    assert r["ranking"][0]["carrier"] == "IAK"
    p = A.compare_periods(c, ["dea", "shipments"], "custom", "2024-04-01", "2024-06-30", "2024-01-01", "2024-03-31")
    assert p["available"] and len(p["rows"]) == 2
    t = A.analyze_trend(c, "dea", "month")
    assert "slope_per_period" in t
    ch = A.create_chart(c, "heatmap", ["dea"], "country", "carrier")
    assert ch["chart_created"] and c.artifacts[-1]["kind"] == "chart"
    assert "error" in A.create_chart(c, "heatmap", ["dea"], "country")


def test_errors_are_returned_not_raised():
    c = ctx()
    assert "error" in A.run_tool(c, "calculate_kpi", {"metrics": ["revenue"]})
    assert "error" in A.run_tool(c, "unknown_tool", {})
    assert "error" in A.run_tool(c, "execute_query", {"sql": "DELETE FROM shipments"})


def test_tool_results_contain_no_identifiers():
    c = ctx()
    r = A.calculate_kpi(c, ["shipments"], ["origin_node"], top_n=5)
    assert all("order_key" not in row and "shipment_key" not in row for row in r["rows"])


def test_rate_limiter():
    store: list[float] = []
    RateLimiter(store).check()
    with pytest.raises(AssistantError):
        RateLimiter(store).check()  # too fast


def test_no_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr("src.chatbot.get_api_key", lambda: None)
    with pytest.raises(AssistantError):
        Assistant()


class _FakeModels:
    """Simulates Gemini: first asks for set_filters + calculate_kpi, then answers with text."""

    def __init__(self):
        self.calls = 0

    def generate_content(self, model, contents, config):
        from google.genai import types
        self.calls += 1
        if self.calls == 1:
            parts = [types.Part(function_call=types.FunctionCall(name="set_filters", args={"filters": {"country": ["DE"]}})),
                     types.Part(function_call=types.FunctionCall(name="calculate_kpi", args={"metrics": ["dea"]}))]
        else:
            # the model must have received the tool results
            last = contents[-1]
            assert last.parts[0].function_response is not None
            parts = [types.Part(text="DEA in Germany is computed.")]
        return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role="model", parts=parts))])


def test_function_calling_loop_with_fake_client(monkeypatch):
    a = Assistant.__new__(Assistant)
    from google.genai import types
    a._types, a.model, a.api_key = types, "fake", "x"
    a._client = SimpleNamespace(models=_FakeModels())
    reply = a.ask("Show DEA in Germany", history=[], filters=default_filters(), explorer={}, page="executive")
    assert reply.ctx.filters["country"] == ["DE"] and reply.ctx.filters_changed
    assert [c["tool"] for c in reply.tool_calls] == ["set_filters", "calculate_kpi"]
    assert "Germany" in reply.text


def test_quota_error_message(monkeypatch):
    from src.chatbot import _friendly_api_error
    err = Exception("429 RESOURCE_EXHAUSTED")
    assert "quota" in _friendly_api_error(err).lower()
