# 📦 AI-Powered Logistics Intelligence Dashboard

**Live app:** https://logistics-intelligence-dashboard.streamlit.app

Interactive Business Intelligence platform for a 2024 European e-commerce logistics dataset
(971,618 raw rows → **955,828 shipments / 947,788 orders**), with a Gemini-powered analyst that
answers questions **and drives the dashboard** (filters, pages, charts, explorer).

**Stack (all free):** Python · Streamlit · DuckDB · Apache Parquet · Plotly · pandas · Google Gemini API
(free tier) · GitHub · Streamlit Community Cloud. Operating cost: **€0**.

## Features

| Page | What it answers |
|---|---|
| Executive Overview | KPI cards with period comparisons (MoM, QoQ, WoW, DoD, MTD/QTD/YTD, rolling 7/30/90/365), trends, breakdowns with click-to-filter, auto-detected problems, best/worst performers |
| Delivery & Speed | DEA vs on-time delivery, miss-reason Pareto, delay distributions, C2D/C2P/C2S/S2D/Click-to-SLAM/S2P stats (mean, median, min, max, std, P90, P95), box plots, promise vs actual, rescheduling, scheduled vs unscheduled |
| Network & Carriers | Carrier ranking, volume vs performance, **country-mix adjusted carrier benchmark**, internal vs outsourced, warehouse types, origin nodes, MBF, volume types, cross-dimensional heatmap |
| Customer Experience | CPU, KPU, DNR, contact & concession Pareto, reason × entity heatmaps, delays vs contacts (weighted correlation, with causation caveat), X41/X42 |
| Geographic Analysis | Europe choropleth (any KPI), country table (select a row to filter), postal-area treemap and hotspots, area × month heatmap, postal-code ranking |
| Advanced Analytics | No-code explorer: any KPIs × 2 dimensions × time, any aggregation (mean…P95), 13 chart types (only compatible ones offered), sort, top/bottom N, min sample, comparisons, CSV export, **SQL Lab** |
| AI Assistant (LogiBot) | Floating messenger-style chat (round button bottom-right on every page) + full page. Gemini function calling over 20 tools (KPIs, rankings, period comparison, trends, validated Text-to-SQL, charts, tables, filters, navigation, explorer, **website help**). Website questions are answered offline too |
| Data Quality & KPIs | Granularity, cleaning decisions, missing values, validation checks, data dictionary, KPI catalogue, limitations |

Global filters (sidebar, persistent across pages, dependent options): date perspective (PDD, order,
ship, delivery, EAD), date range, year/quarter/month/ISO week/weekday, country, postal area, postal
code (searchable), carrier, network, warehouse, origin node, scheduled flag, volume type, DEA status,
DEA miss reason, contact reason, concession reason, delivered, rescheduled, X41, X42, contact,
concession, DNR, atypical promise window. Active filters are shown as removable chips.

## Quick start (local)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# Only needed if data/processed/ is missing: put the raw CSV in data/raw/ and run
.\.venv\Scripts\python.exe scripts\prepare_data.py
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Optional AI assistant: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add your
`GEMINI_API_KEY` (see [docs/deployment_guide.md](docs/deployment_guide.md)). Everything except the
assistant works without a key.

Tests: `.\.venv\Scripts\python.exe -m pytest -q` (90 tests; KPI tests compare against independent SQL on the
raw CSV and are skipped if the raw file is absent).

## Project structure

```text
app.py                     entry point: theme, navigation, global filters, floating chat widget
views/                     01–08 dashboard pages (named views/, not pages/, so Streamlit does not
                           auto-generate a second, filter-less navigation during cold start)
components/                theme, KPI cards, filter panel, header/chips, tables, chat panel
src/
  data_cleaning.py         reproducible pipeline raw CSV → Parquet (+ quality_report.json)
  database.py              sandboxed DuckDB views over Parquet, timeouts
  semantic_layer.py        ALL KPI and dimension definitions (single source of truth)
  metrics.py               KPI query engine (grouping, distributions, Pareto, dependent filters)
  filters.py               global filter model → parameterised SQL
  time_analysis.py         equivalent-period comparisons (pp for rates)
  visualizations.py        Plotly builders + click-to-filter
  ai_tools.py              20 structured tools for the assistant
  chatbot.py               Gemini function-calling loop, rate limiting, fallbacks
  app_guide.py             knowledge base about the website (help answers, also offline)
  sql_validator.py         sqlglot-based read-only SQL validation
  session_manager.py       shared state (filters, explorer, chat, navigation)
scripts/                   prepare_data, benchmark, generate_docs, evaluate_assistant
tests/                     data quality, metrics, filters, time analysis, SQL security, chatbot
docs/                      data dictionary, KPI definitions, quality report, architecture,
                           deployment guide, user & presentation guide, benchmark results
data/processed/            shipments.parquet (21 MB), contacts.parquet, concessions.parquet
```

## Documentation

- [Architecture](docs/architecture.md)
- [Data quality report](docs/data_quality_report.md) · [Data dictionary](docs/data_dictionary.md) · [KPI definitions](docs/kpi_definitions.md)
- [Deployment guide (GitHub, Streamlit Cloud, Gemini, troubleshooting)](docs/deployment_guide.md)
- [User guide, presentation guide, limitations & checklist](docs/user_guide.md)
- [Benchmark results](docs/benchmark_results.md)

## Key analytical decisions

1. **Grain:** raw rows are a fan-out (shipment × contact reason × concession reason). KPIs are computed on one
   row per shipment; reasons live in bridge tables. Naively summing raw rows inflates every count.
2. **Timeline:** PDD = `external_pdd` (it reproduces the dataset's own `c2p` exactly).
3. **DEA** uses `dea_success`; verified to equal *clockstop ≤ latest promised date* for 99.91% of units.
   It is **not** On-Time Delivery (actual delivery ≤ original PDD), which is reported separately.
4. **CPU** = contacts / units, **KPU** = conceded units / units, **DNR** = delivered units reported not
   received / delivered units, **MBF** = packages / units.
5. Missing values are never zero-filled (except "no contact record" = 0 contacts); no rows are deleted.
