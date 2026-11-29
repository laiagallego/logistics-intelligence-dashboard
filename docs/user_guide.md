# User guide · Presentation guide · Limitations · Checklist

## 1. For the professor (no installation needed)

1. Open the URL you received and sign in with the invited e-mail.
2. **Sidebar = global filters.** They apply to every page, every chart and the AI assistant, and stay active when
   you change page. Empty multi-select = all values. Options depend on the other filters (choose *ES* and the
   carrier list only shows ANNAES; postal codes only Spanish ones). Postal codes: type part of a code in the
   search box. Tri-state switches (All / Yes / No) filter delivered, rescheduled, X41, X42, contacts, concessions,
   DNR and atypical promise windows.
3. **Time:** pick the *date perspective* (PDD is the default timeline), a date range, granularity, or calendar
   parts (year, quarter, month, ISO week, weekday).
4. **Active filters** appear as chips under the page title — click ✕ to remove one; *Reset all* clears them.
5. **Click a bar** on most charts (or select a row in the Geographic country table) to filter the whole dashboard by it.
6. **Hover** any KPI card to read its definition and formula. All tables can be sorted and exported (⬇ CSV).
7. **Advanced Analytics** builds any analysis without code (KPIs × dimensions × time, any statistic,
   Top/Bottom N, minimum sample, comparisons, 13 chart types, pivot) — and has an SQL Lab.
8. **AI assistant (LogiBot):** click the round 💬 button at the bottom-right of any page to open/close the chat (or use the full *AI Assistant* page). Quick-reply chips suggest questions for the current page. It also answers any question about using the website (pages, filters, exports, KPIs…), even when the AI quota is exhausted. Ask in
   English or Spanish. It computes with the same KPIs, can change filters, open pages, draw charts and configure
   the explorer. Expand *How this was computed* under an answer to see the exact tool calls.

## 2. Presentation guide (≈12 minutes)

| Min | Show | Say |
|---|---|---|
| 0–1 | Data Quality → Granularity | 971,618 raw rows are *not* shipments: the file fans out by contact and concession reason. We model 955,828 units and 947,788 orders → no double counting. Excel had broken IDs, postal codes and week labels; we documented and fixed or flagged each issue |
| 1–3 | Executive Overview | DEA 90.4% vs on-time delivery 61.4%: different KPIs (DEA honours reschedules and uses the last scan). Switch comparison to QoQ; note equivalent periods and the incomplete-period warning |
| 3–5 | Delivery & Speed | DEA miss Pareto: *Planning Systems* 55% + *3P* 26% = 81% of misses. Speed tab: C2D mean 5.3 d, median 5, P95 by carrier; box plot by carrier |
| 5–7 | Network & Carriers | IAK DEA 41.9% vs 98.4% SEMRE. Carrier focus → IAK: "expected for its country mix" shows the gap is not explained by geography. Outsourced network DEA 82.3% vs internal 92.5%; DF/SF warehouses weakest |
| 7–8 | Customer Experience | Contact Pareto (Late Shipment + WMS ≈ half of contacts); CPU by delay bucket; correlation ≠ causation note |
| 8–9 | Geographic | Map by CPU: Italy (0.246) and France (0.216) highest. Select Italy in the country table → whole dashboard filters; postal-area hotspots |
| 9–10 | Advanced Analytics | Build live: *CPU by network type and volume type*, heatmap; export CSV |
| 10–12 | AI assistant (💬 button, bottom-right) | Run the demo questions below; show that filters really change and numbers match the cards |

### Demonstration questions

**Manual filtering:** Spain + Scheduled only → Executive Overview; then click *UK* on the country bar chart.

**Temporal comparisons:** Comparison = *Quarter-over-Quarter*; then *Rolling 30 days*; custom range March 2024 with
date perspective *Order Date*.

**Advanced Analytics:** "Monthly DEA by carrier and country" (metrics DEA, primary carrier, secondary country,
time on, monthly, line chart); "Top 10 postal codes with the highest DNR rate" (primary postal code, sort DNR,
Top N 10, min units 30).

**Geographic:** Map metric = Avg delivery delay; drill into Germany → postal-area treemap.

**AI analysis:**
- "Which carrier has the highest DEA Miss Rate?" → IAK (58.1%).
- "Compare internal and outsourced logistics networks."
- "What are the main reasons for customer contacts?"
- "¿Qué país tiene el mayor KPU?"

**Natural-language dashboard control:**
- "Show me the delivery performance in Germany during March 2024." (filters DE + March, opens Delivery page)
- "Remove the country filter and change to quarterly granularity."
- "Generate a heatmap comparing countries and carriers by DEA."
- "Set up Advanced Analytics with CPU by network type and volume type."

**Unexpected professor questions — how to answer fast:**
- *"Is carrier X bad or just busy?"* → Network & Carriers → Carrier focus (country-mix benchmark), bubble chart.
- *"What happens on Prime-day-like peaks?"* → date perspective Order Date, daily granularity, 16 Jul / 8 Oct peaks.
- *"Do bigger items cause more contacts?"* → Advanced Analytics: CPU by volume type (SB → SS order) or ask the AI.
- *"Why is on-time delivery so much lower than DEA?"* → explain reschedules + last-scan vs original PDD; show
  Promise vs actual tab (Latest-PDD compliance).
- *"How did you avoid double counting?"* → Data Quality → Granularity + fan-out table; KPI tests vs raw SQL.
- Anything else → AI assistant or SQL Lab.

## 3. Known limitations

- Single year (2024): YoY/YTD-vs-previous-year comparisons show "insufficient history".
- Day-level dates: X2X metrics are calendar days, not hours or business days.
- No coordinates: postal analysis uses postal areas, tables and treemaps; maps are country level (Plotly shapes
  loaded from its public CDN).
- Shipment identity is inferred from attributes because `fulfillment_shipment_id` lost precision; two genuinely
  identical units of the same order would be merged (only 13 exact duplicate raw rows exist).
- Carriers are country-specific, so carrier rankings are confounded with geography; use the mix-adjusted view.
- No planned ship date: On-time *shipment* rate is not computable (EAD ≤ PDD "promise fit" shown as a proxy).
- No financial fields: no revenue/cost metrics. X07 scans do not exist in the file.
- Luxembourg (132 units) and the PDD tail after 22 Nov 2024 are small samples.
- AI: depends on Gemini free-tier quota and availability; numbers are always computed by tools, but wording
  should still be read critically. Without a key, everything else works.

## 4. Final project completion checklist

| Deliverable | Status |
|---|---|
| Streamlit application, 7 analytical pages + AI page | ✅ implemented, all pages load (AppTest smoke test) |
| Reproducible cleaning pipeline | ✅ `scripts/prepare_data.py` (≈60 s) |
| Optimised Parquet dataset (no sampling) | ✅ 21 MB, 955,828 units |
| DuckDB query layer (sandboxed) | ✅ `src/database.py` |
| Central semantic layer | ✅ `src/semantic_layer.py` (54 KPIs + dynamic measures) |
| Global filters (persistent, dependent, chips, reset) | ✅ |
| Interactive charts, click-to-filter, CSV export | ✅ |
| Advanced Analytics + SQL Lab | ✅ |
| AI chatbot with dashboard control (19 tools) | ✅ live evaluation on the real Gemini API: **34/34** questions passed (27 automatic, 3 after re-run of a transient 503 / over-strict checks, 4 confirmed by manual review) — see `docs/ai_test_results.md`. Dashboard control verified in the browser (chat request → filters ES+IT applied and page changed) |
| Secure Text-to-SQL | ✅ validator + DB sandbox + timeout (tests) |
| Data dictionary, KPI docs, quality report | ✅ generated (`scripts/generate_docs.py`) |
| Architecture, deployment, user/presentation guide | ✅ |
| Automated tests | ✅ 90 passing (incl. headless dashboard UI tests, chat widget and website-guide tests) |
| Benchmark | ✅ measured locally (`docs/benchmark_results.md`) |
| GitHub repository | ⏳ to do by the team (instructions in deployment_guide.md) |
| Streamlit Cloud deployment + professor access | ⏳ to do by the team (needs your accounts) |
| Data-sharing permission confirmed | ⏳ confirm with the professor before publishing |
