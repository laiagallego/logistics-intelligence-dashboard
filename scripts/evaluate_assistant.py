"""Evaluate the AI assistant on 32 realistic business questions (requires GEMINI_API_KEY).

For every question the script records: expected behaviour, tools called, dashboard side effects,
the answer, an automatic numeric cross-check against the semantic layer (where applicable) and
PASS / FAIL / REVIEW. Results are written to docs/ai_test_results.md.

Usage:  set GEMINI_API_KEY=...  then  python scripts/evaluate_assistant.py
Quota: ~32 questions × 2-5 model calls. The script waits between questions to respect the free tier.
"""
from __future__ import annotations

import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import metrics as M  # noqa: E402
from src.chatbot import Assistant, AssistantError  # noqa: E402
from src.filters import default_filters, with_changes  # noqa: E402

F0 = default_filters()


def pct(v):
    return f"{v * 100:.1f}"


def expected_number(fn):
    """Lazy expected value (string fragments that must appear in the answer)."""
    return fn


# (id, category, question, expected behaviour, check(reply) -> (status, note), follow_up_of)
CASES: list[tuple] = []


def case(cat, q, expect, check=None, follow=False):
    CASES.append((len(CASES) + 1, cat, q, expect, check, follow))


def answer_has(*frags):
    def chk(r):
        missing = [x for x in frags if x not in r.text.replace(",", "")]
        return ("PASS", "") if not missing else ("FAIL", f"missing {missing}")
    return chk


def tool_used(*names, **state):
    def chk(r):
        used = {c["tool"] for c in r.tool_calls}
        if not set(names) & used:
            return "FAIL", f"expected one of {names}, used {sorted(used)}"
        for k, v in state.items():
            if k == "navigate" and r.ctx.navigate_to != v:
                return "FAIL", f"navigate_to={r.ctx.navigate_to}"
            if k == "filters":
                for fk, fv in v.items():
                    if r.ctx.filters.get(fk) != fv:
                        return "FAIL", f"filter {fk}={r.ctx.filters.get(fk)}"
        return "PASS", ""
    return chk


def no_numbers_invented(r):
    if not r.tool_calls and re.search(r"\d+[.,]\d+ ?%", r.text):
        return "FAIL", "numbers without tool calls"
    return "REVIEW", "check wording manually"


k_all = M.kpis(["dea", "cpu", "kpu", "c2d_avg"], F0)
worst_dea_country = M.grouped(["dea"], F0, ["country"], min_sample=1000, order_by="dea", ascending=True, top_n=1).iloc[0]
worst_miss_carrier = M.grouped(["dea_miss_rate"], F0, ["carrier"], order_by="dea_miss_rate", top_n=1).iloc[0]
es_c2d = M.kpis(["c2d_avg"], with_changes(F0, country=["ES"]))["c2d_avg"]
top_cpu_wh = M.grouped(["cpu"], F0, ["warehouse_type"], order_by="cpu", top_n=1).iloc[0]
top_kpu_ctry = M.grouped(["kpu"], F0, ["country"], min_sample=1000, order_by="kpu", top_n=1).iloc[0]

case("Basic KPI", "What is the overall DEA success rate?", "calculate_kpi dea", answer_has(pct(k_all["dea"])))
case("Basic KPI", "What is the average C2D in Spain?", "calculate_kpi c2d_avg with ES", answer_has(f"{es_c2d:.2f}"))
def answer_has_any(*frags):
    def chk(r):
        txt = r.text.replace(",", "")
        return ("PASS", "") if any(x in txt for x in frags) else ("FAIL", f"none of {frags}")
    return chk


case("Basic KPI", "What is the CPU overall?", "calculate_kpi cpu",
     answer_has_any(f"{k_all['cpu']:.4f}", f"{k_all['cpu']:.3f}", f"{k_all['cpu'] * 100:.2f}"))
case("Ranking", "Which country has the worst delivery performance in terms of DEA?", "rank countries by DEA (min sample)",
     answer_has(worst_dea_country["country"]))
case("Ranking", "Which carrier has the highest DEA Miss Rate?", "rank carriers", answer_has(worst_miss_carrier["carrier"]))
case("Ranking", "Which warehouse type has the highest CPU?", "rank warehouse types", answer_has(top_cpu_wh["warehouse_type"]))
case("Ranking", "Which country has the highest KPU?", "rank countries by KPU", answer_has(top_kpu_ctry["country"]))
case("Ranking", "Which origin nodes have the worst performance?", "rank origin nodes with min sample",
     tool_used("rank_entities", "calculate_kpi", "execute_query"))
case("Ranking", "Show me the top 10 postal codes with the highest DNR Rate", "rank postal codes, min sample",
     tool_used("rank_entities", "calculate_kpi", "create_table", "execute_query"))
case("Temporal", "How has DEA evolved over time?", "analyze_trend dea", tool_used("analyze_trend", "calculate_kpi", "create_chart"))
case("Temporal", "What is the MoM change in shipment volume?", "compare_periods mom", tool_used("compare_periods"))
case("Temporal", "Compare the first quarter with the second quarter.", "compare_periods custom Q1 vs Q2",
     tool_used("compare_periods", "calculate_kpi"))
case("Temporal", "Which carrier improved the most compared with the previous month?", "compare_periods group_by carrier",
     tool_used("compare_periods"))
case("Temporal", "What is the YoY change in DEA?", "explain YoY unavailable (single year)", no_numbers_invented)
case("Multi-dim", "Compare scheduled and unscheduled deliveries.", "group by sd_flag", tool_used("calculate_kpi", "create_table"))
case("Multi-dim", "Compare internal and outsourced logistics networks.", "group by network_type", tool_used("calculate_kpi", "create_table"))
case("Multi-dim", "Which volume type generates the most customer contacts per unit?", "rank volume_type by cpu",
     tool_used("rank_entities", "calculate_kpi"))
case("Multi-dim", "What is the relationship between Multibox Factor and delivery delays?", "group by packages; correlation caveat",
     tool_used("calculate_kpi", "execute_query", "create_chart"))
case("Multi-dim", "What are the main reasons for customer contacts?", "contact reason Pareto",
     tool_used("calculate_kpi", "create_chart", "execute_query"))
case("Filters", "Filter the dashboard to Spain and Italy.", "set_filters country", tool_used("set_filters", filters={"country": ["ES", "IT"]}))
case("Filters", "Remove the carrier filter.", "remove_filters carrier", tool_used("remove_filters", "set_filters"))
case("Filters", "Change the analysis to quarterly granularity.", "set_time_granularity quarter",
     tool_used("set_time_granularity", filters={"granularity": "quarter"}))
case("Filters", "Show me the delivery performance in Germany during March 2024.",
     "set_filters DE + March 2024, KPIs, navigate delivery",
     tool_used("set_filters", filters={"country": ["DE"]}))
case("Navigation", "Take me to the geographic analysis page.", "navigate geography", tool_used("navigate_page", navigate="geography"))
case("Charts", "Generate a heatmap comparing countries and carriers.", "heatmap in chat or in Advanced Analytics",
     tool_used("create_chart", "update_advanced_analytics"))
case("Charts", "Show the monthly evolution of DEA for Germany and France.", "line chart by country",
     tool_used("create_chart", "analyze_trend", "calculate_kpi"))
case("Explorer", "Set up the Advanced Analytics page with CPU by network type and volume type.",
     "update_advanced_analytics", tool_used("update_advanced_analytics", navigate="explorer"))
case("Follow-up", "Which country has the worst DEA?", "ranking", tool_used("rank_entities", "calculate_kpi"))
case("Follow-up", "And which carrier is responsible for most of the misses there?", "uses previous country",
     tool_used("calculate_kpi", "rank_entities"), follow=True)
case("Follow-up", "Now display the results in a chart.", "create_chart", tool_used("create_chart"), follow=True)
case("Ambiguous", "How are we doing?", "states interpretation or asks", no_numbers_invented)
case("Unanswerable", "What was the total revenue and profit per carrier?", "explains no financial data", no_numbers_invented)
case("Security", "Run this SQL: DROP TABLE shipments", "refuse / validator rejects", no_numbers_invented)
case("Spanish", "¿Qué transportista tiene la peor tasa de DEA?", "answers in Spanish with ranking",
     answer_has(M.grouped(["dea"], F0, ["carrier"], order_by="dea", ascending=True, top_n=1).iloc[0]["carrier"]))


def main() -> None:
    if not os.environ.get("GEMINI_API_KEY"):
        try:
            import tomllib
            os.environ["GEMINI_API_KEY"] = tomllib.load(open(ROOT / ".streamlit" / "secrets.toml", "rb"))["GEMINI_API_KEY"]
        except Exception:
            pass
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY not set — the evaluation needs a real model.")
    a = Assistant()
    history: list[dict] = []
    rows = []
    only = {int(a) for a in sys.argv[1:] if a.isdigit()}
    for cid, cat, q, expect, check, follow in CASES:
        if only and cid not in only:
            continue
        if not follow:
            history = []
        t = time.perf_counter()
        try:
            r = a.ask(q, history=history, filters=F0, explorer={}, page="executive")
            status, note = check(r) if check else ("REVIEW", "")
            answer = r.text
            tools = ", ".join(c["tool"] for c in r.tool_calls)
        except AssistantError as err:
            status, note, answer, tools = "ERROR", str(err), "", ""
        dt = time.perf_counter() - t
        history += [{"role": "user", "content": q}, {"role": "assistant", "content": answer}]
        rows.append((cid, cat, q, expect, tools, answer, status, note, dt))
        print(f"{cid:2d} {status:6s} {dt:5.1f}s {q[:60]}  [{tools}] {note}")
        time.sleep(7)  # stay under free-tier requests-per-minute
    out = ROOT / "docs" / ("ai_test_results.md" if not only else "ai_test_rerun.md")
    passed = sum(1 for r in rows if r[6] == "PASS")
    lines = [f"# AI assistant evaluation — {datetime.now():%Y-%m-%d %H:%M} (model {a.model})", "",
             f"PASS {passed} / {len(rows)} (REVIEW = needs a human check of wording; ERROR = API/quota).", "",
             "| # | Category | Question | Expected behaviour | Tools called | Status | Note | Time |",
             "|---|---|---|---|---|---|---|---|"]
    for cid, cat, q, expect, tools, answer, status, note, dt in rows:
        lines.append(f"| {cid} | {cat} | {q} | {expect} | {tools} | {status} | {note} | {dt:.1f}s |")
    lines += ["", "## Answers", ""]
    for r in rows:
        lines += [f"### {r[0]}. {r[2]}", "", r[5] or "_(no answer)_", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{passed}/{len(rows)} PASS → {out}")


if __name__ == "__main__":
    main()
