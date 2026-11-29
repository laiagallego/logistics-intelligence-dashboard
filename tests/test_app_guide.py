"""The assistant's website knowledge base (also used offline, without the AI)."""
from __future__ import annotations

import pytest

from src.ai_tools import ToolContext, get_app_help
from src.app_guide import GUIDE, offline_answer, search
from src.filters import default_filters


@pytest.mark.parametrize("question,expected", [
    ("How do I export to Excel?", "export"),
    ("como quito los filtros", "reset"),
    ("¿Qué es el DEA?", "dea"),
    ("what pages are there", "pages"),
    ("funciona en el móvil?", "mobile"),
    ("como comparo con el mes anterior", "comparisons"),
    ("what can you do", "assistant"),
    ("donde veo los codigos postales", "geography"),
    ("Can I run SQL queries?", "sql"),
    ("What is CPU and KPU?", "customer_kpis"),
])
def test_search_routes_questions(question, expected):
    assert search(question)[0].key == expected


def test_offline_answer_and_tool():
    assert "CSV" in offline_answer("how do I download data")
    assert offline_answer("zzzz qqqq") is None
    r = get_app_help(ToolContext(filters=default_filters()), "how do filters work")
    assert r["matches"] and len(r["all_topics"]) == len(GUIDE)
