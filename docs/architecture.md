# Architecture

```text
             ┌──────────────── offline (once) ────────────────┐
 raw CSV ──► │ scripts/prepare_data.py → src/data_cleaning.py │ ──► data/processed/*.parquet + quality_report.json
 (gitignored)│ DuckDB SQL, out-of-core, reproducible           │      (committed, 21 MB)
             └─────────────────────────────────────────────────┘

 Browser ──► Streamlit (app.py)
              ├─ components/filter_panel.py ─┐  (sidebar, rendered every run → persists across pages)
              ├─ views/01..08                 │
              ├─ components/chat_panel.py ────┤  all read/write st.session_state
              │                               ▼
              │                 src/session_manager.py  (filters · explorer · chat · navigation)
              │                               │
              ▼                               ▼
         src/cache.py (st.cache_data) ──► src/metrics.py / time_analysis.py
                                              │  uses
                                              ▼
                                   src/semantic_layer.py  (KPI + dimension definitions)
                                   src/filters.py         (filters → parameterised WHERE)
                                              │
                                              ▼
                                   src/database.py  DuckDB in-memory catalog
                                   views over Parquet · allowed_directories = data/processed
                                   enable_external_access=false · lock_configuration · timeouts

 AI: chat_panel → src/chatbot.py (Gemini function calling, ≤8 rounds)
                  → src/ai_tools.py (19 tools) → metrics / time_analysis / sql_validator → DuckDB
                  ← aggregated JSON only (≤50 rows) → model → answer + tool-driven state changes
```

## Data model

| Table | Grain | Rows | Purpose |
|---|---|---:|---|
| `shipments` | 1 row per fulfillment shipment (unit) | 955,828 | All operational, speed and customer KPIs |
| `contacts` | 1 row per (unit, contact reason, n contacts) | 41,213 | Contact-reason analysis, Pareto |
| `concessions` | 1 row per (unit, concession reason) | 32,469 | Concession-reason analysis |

Dimensions (carrier, country, warehouse, network, volume type, calendar…) are low-cardinality attributes kept
denormalised on `shipments`: with columnar Parquet + DuckDB this is faster and simpler than star-schema joins,
and every dimension is described in the semantic layer. Contact/concession reasons are also stored as list
columns on `shipments` so reason filters (`list_has_any`) need no join.

## Why these choices

- **Parquet + DuckDB, no in-memory copy:** querying Parquet directly uses ≈25 MB instead of ≈435 MB for a
  DuckDB table copy (measured), which matters on Streamlit Community Cloud. Column pruning and min/max row-group
  statistics (file sorted by PDD) keep queries at 30–700 ms on the full dataset (see benchmark_results.md).
- **Semantic layer:** a KPI is defined once (SQL aggregate + metadata). Cards, charts, tables, comparisons,
  the explorer and every AI tool call the same function, so values are identical everywhere (tested).
- **Shared state:** filters are a JSON-serialisable dict in `st.session_state`. Widgets are re-seeded from it
  when something other than the widget changes it (AI, chip removal, reset), so manual controls and the
  assistant always show the same state.
- **Cross-filtering:** Plotly selection events (`on_select="rerun"`) write the clicked category into the global
  filters (bar charts, ranking bars). On the Geographic page a row selection in the country table filters by country (Streamlit does not emit selection events for choropleth areas).
- **Security in depth for Text-to-SQL:** (1) sqlglot AST validation (single SELECT, allow-listed tables, no
  file/network/system functions, no identifier projection, enforced LIMIT); (2) dashboard filters injected as
  CTEs with bound parameters; (3) DuckDB sandbox (no external access, locked config, restricted directory,
  memory limit); (4) per-query timeout via `interrupt()`.
- **Privacy:** raw `order_id` / `fulfillment_shipment_id` are not published (surrogate integer keys only);
  the model receives schema, KPI metadata, allowed category values and aggregated results — never rows.

## Collaboration (3 students)

Each area is an independent module with its own tests: data pipeline (`src/data_cleaning.py`,
`tests/test_data_quality.py`), BI layer (`semantic_layer.py`, `metrics.py`, `filters.py`, `time_analysis.py` +
tests), UI (`views/`, `components/`), AI (`chatbot.py`, `ai_tools.py`, `sql_validator.py` + tests). Adding a KPI
= one `_add(Metric(...))` call; it appears automatically in all selectors, the explorer, the docs generator and
the AI catalogue.
