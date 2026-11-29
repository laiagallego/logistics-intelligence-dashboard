# AI assistant evaluation — 2026-11-28 13:43 (model gemini-3.5-flash-lite)

PASS 3 / 3 (REVIEW = needs a human check of wording; ERROR = API/quota).

| # | Category | Question | Expected behaviour | Tools called | Status | Note | Time |
|---|---|---|---|---|---|---|---|
| 3 | Basic KPI | What is the CPU overall? | calculate_kpi cpu | calculate_kpi | PASS |  | 15.0s |
| 24 | Navigation | Take me to the geographic analysis page. | navigate geography | navigate_page | PASS |  | 5.2s |
| 25 | Charts | Generate a heatmap comparing countries and carriers. | heatmap in chat or in Advanced Analytics | update_advanced_analytics | PASS |  | 10.1s |

## Answers

### 3. What is the CPU overall?

### Facts (Computed)
- **Result**: The overall Contacts per Unit (CPU) is **0.0456** (or ~4.56 contacts per 100 units).
- **KPI Used**: `cpu` (Contacts per Unit [ratio, lower=better]).
- **Filters Applied**: None (overall dataset scope).
- **Period**: 2024-01-01 to 2024-11-14 (Promised Delivery Date perspective).
- **Comparison Period**: None.

### Interpretation
- Out of 955,828 total shipments/units in scope, customers initiated contacts resulting in an overall ratio of approximately 0.046 contacts per unit.

### Limitations
- This metric represents an aggregate across all countries, carriers, and warehouse types. Segmenting by country or carrier (like-for-like) is recommended for operational benchmarking.

### 24. Take me to the geographic analysis page.

I have navigated the dashboard to the Geographic Analysis page.

### 25. Generate a heatmap comparing countries and carriers.

I have generated a heatmap comparing countries and carriers by total shipments (Units) and navigated to the Advanced Analytics page so you can view it.
