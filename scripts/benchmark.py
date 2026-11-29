"""Performance benchmark on the complete processed dataset.

Usage:  python scripts/benchmark.py  [--ai]   (writes docs/benchmark_results.md)
"""
from __future__ import annotations

import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def timed(fn, repeat: int = 5) -> tuple[float, float]:
    runs = []
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        runs.append(time.perf_counter() - t)
    return statistics.median(runs), max(runs)


def main() -> None:
    proc = psutil.Process()
    rss0 = proc.memory_info().rss / 1e6
    t0 = time.perf_counter()
    from src import database, metrics as M, time_analysis as T
    from src.filters import default_filters, with_changes
    database.get_connection()
    first = M.kpis(["shipments", "dea"], default_filters())
    init_s = time.perf_counter() - t0
    rss_init = proc.memory_info().rss / 1e6

    f_all = default_filters()
    f_combo = with_changes(f_all, country=["DE", "UK"], carrier=["SEMRE", "ATTOL"], sd_flag=["Unscheduled"],
                           date_from="2024-03-01", date_to="2024-09-30", contact_reason=["WMS", "Late Shipment"])
    card_keys = ["shipments", "orders", "dea", "on_time_delivery_rate", "c2d_avg", "cpu", "kpu", "dnr_rate",
                 "reschedule_rate", "mbf"]
    rows = [
        ("Standard KPI set (10 KPIs), no filters", lambda: M.kpis(card_keys, f_all)),
        ("Standard KPI set, 6 combined filters", lambda: M.kpis(card_keys, f_combo)),
        ("Filter options (dependent carrier list)", lambda: M.distinct_values("carrier", with_changes(f_all, country=["ES"]))),
        ("Weekly trend (4 rates)", lambda: M.grouped(["dea", "on_time_delivery_rate", "cpu", "kpu"], f_all, [], granularity="week")),
        ("Carrier × country heatmap", lambda: M.grouped(["dea"], f_all, ["carrier", "country"])),
        ("Origin node ranking (632 nodes, min 1000)", lambda: M.grouped(["dea", "c2d_avg", "cpu"], f_all, ["origin_node"], min_sample=1000)),
        ("Postal code ranking (27k codes)", lambda: M.grouped(["dnr_rate", "shipments"], f_all, ["country", "dest_postal_code"], min_sample=30, order_by="dnr_rate", top_n=50)),
        ("C2D distribution stats (median, P90, P95)", lambda: M.distribution_stats("c2d_days", f_all, "carrier")),
        ("Contact reason Pareto (bridge join)", lambda: M.reason_pareto("contact", f_all)),
        ("MoM comparison (10 KPIs × 2 periods)", lambda: T.compare(card_keys, f_all, "mom")),
        ("Complex: monthly DEA by carrier & country", lambda: M.grouped(["dea", "cpu"], f_all, ["carrier", "country"], granularity="month")),
    ]
    results = []
    for name, fn in rows:
        med, mx = timed(fn)
        results.append((name, med, mx))
        print(f"{name:55s} median {med * 1000:7.0f} ms  max {mx * 1000:7.0f} ms")
    rss_peak = proc.memory_info().rss / 1e6

    ai_line = "Not measured (no GEMINI_API_KEY in this environment)."
    if "--ai" in sys.argv and os.environ.get("GEMINI_API_KEY"):
        from src.chatbot import Assistant
        a = Assistant()
        t = time.perf_counter()
        r = a.ask("What is the DEA success rate by carrier?", history=[], filters=f_all, explorer={}, page="bench")
        ai_line = f"{time.perf_counter() - t:.1f} s end-to-end ({len(r.tool_calls)} tool calls, model {r.model})."

    cpu = psutil.cpu_count(logical=True)
    out = ROOT / "docs" / "benchmark_results.md"
    lines = [
        "# Performance benchmark (measured)",
        "",
        f"Run: {datetime.now():%Y-%m-%d %H:%M} · machine: {cpu} logical CPUs, DuckDB threads=2, memory_limit=700MB · "
        f"dataset: {int(first['shipments']):,} shipments (complete, no sampling).",
        "",
        f"- **Initial load** (Python imports + DuckDB connection + Parquet views + first KPI query): **{init_s:.2f} s**",
        f"- **Memory**: process RSS {rss0:.0f} MB at start → {rss_init:.0f} MB after init → {rss_peak:.0f} MB after all queries "
        "(Parquet is scanned on demand; the dataset is never loaded into pandas).",
        f"- **AI response time**: {ai_line}",
        "",
        "| Query | Median | Max (5 runs) |",
        "|---|---:|---:|",
        *[f"| {n} | {m * 1000:.0f} ms | {x * 1000:.0f} ms |" for n, m, x in results],
        "",
        "These are raw engine timings without Streamlit caching. In the app, repeated queries are served from "
        "`st.cache_data` (≈0 ms). A cold page render additionally includes Plotly figure building and browser "
        "rendering. Streamlit Community Cloud CPUs are slower than a laptop; expect roughly 1.5–3× these timings.",
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nInitial load {init_s:.2f}s · RSS {rss_peak:.0f} MB · written to {out}")


if __name__ == "__main__":
    main()
