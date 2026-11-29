# Performance benchmark (measured)

Run: 2026-11-28 12:38 · machine: 8 logical CPUs, DuckDB threads=2, memory_limit=700MB · dataset: 955,828 shipments (complete, no sampling).

- **Initial load** (Python imports + DuckDB connection + Parquet views + first KPI query): **1.51 s**
- **Memory**: process RSS 17 MB at start → 112 MB after init → 120 MB after all queries (Parquet is scanned on demand; the dataset is never loaded into pandas).
- **AI response time** (real Gemini API, 34-question evaluation, 2026-11-28): median ≈4–5 s per question (1.4–15 s) once a working model is known; first questions took 37–82 s while the newest models were overloaded (fixed by skipping overloaded models after ≤25 s).

| Query | Median | Max (5 runs) |
|---|---:|---:|
| Standard KPI set (10 KPIs), no filters | 264 ms | 329 ms |
| Standard KPI set, 6 combined filters | 176 ms | 202 ms |
| Filter options (dependent carrier list) | 15 ms | 18 ms |
| Weekly trend (4 rates) | 109 ms | 133 ms |
| Carrier × country heatmap | 58 ms | 61 ms |
| Origin node ranking (632 nodes, min 1000) | 70 ms | 73 ms |
| Postal code ranking (27k codes) | 75 ms | 96 ms |
| C2D distribution stats (median, P90, P95) | 121 ms | 128 ms |
| Contact reason Pareto (bridge join) | 63 ms | 88 ms |
| MoM comparison (10 KPIs × 2 periods) | 117 ms | 145 ms |
| Complex: monthly DEA by carrier & country | 106 ms | 119 ms |

These are raw engine timings without Streamlit caching. In the app, repeated queries are served from `st.cache_data` (≈0 ms). A cold page render additionally includes Plotly figure building and browser rendering. Streamlit Community Cloud CPUs are slower than a laptop; expect roughly 1.5–3× these timings.
