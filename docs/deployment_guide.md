# Deployment guide (€0)

> ⚠️ **Before publishing:** confirm with your professor / data owner that this dataset may be hosted on GitHub
> and Streamlit Community Cloud and processed (in aggregated form) by Google's Gemini API. Keep the repository
> **private** and the app **private** (viewer allow-list) unless sharing is explicitly allowed.

## 1. GitHub repository

1. Create a free account at github.com (one per student; one owns the repo, the others are collaborators).
2. **New repository** → name `logistics-intelligence-dashboard` → **Private** → do *not* add a README.
3. In the project folder:

```powershell
git init
git add .
git commit -m "Logistics intelligence dashboard"
git branch -M main
git remote add origin https://github.com/<owner>/logistics-intelligence-dashboard.git
git push -u origin main
```

`.gitignore` already excludes `data/raw/` (220 MB raw CSV), `.venv/`, and `.streamlit/secrets.toml`.
Committed data: `data/processed/shipments.parquet` (21 MB), `contacts.parquet`, `concessions.parquet`,
`quality_report.json` — all below GitHub's 100 MB per-file limit, so no Git LFS is needed.
Check before pushing: `git status` must not list `secrets.toml` or anything in `data/raw/`.

4. Settings → Collaborators → invite the other two students.

## 2. Gemini API key (free tier)

1. Go to https://aistudio.google.com and sign in with a Google account.
2. **Get API key → Create API key** (a new Google Cloud project is created automatically). Do **not** enable billing.
3. Model: the app uses `gemini-3.6-flash` by default (verified working on 2026-11-28; older 2.x models are no
   longer offered to new keys). If a model is unavailable (404), overloaded (503/timeout) or out of free quota (429),
   it automatically tries `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`,
   `gemini-3.1-flash-lite`, skips a failing model for 60 s and remembers the last one that worked. Free-tier quotas
   are per model, so the fallback also stretches the daily budget. To change the default set `GEMINI_MODEL`.
4. Local use: copy `.streamlit/secrets.toml.example` → `.streamlit/secrets.toml` and paste the key
   (or set the environment variable `GEMINI_API_KEY`). Never commit this file.
5. **Data handling:** on the free tier Google may use prompts and responses to improve its products. The app
   only sends the schema, KPI definitions, category values (carrier codes, countries, reasons…) and aggregated
   results — never rows or identifiers. If even that is not allowed, simply do not configure a key: the
   dashboard, explorer and SQL Lab work fully without AI.

Measured response time (2026-11-28, free tier): typically 2–15 s per question once a working model is known; the
first question can take up to ~1 min when the newest models are overloaded (each overloaded model is skipped after
at most 25 s). Each question has a 120 s budget, after which a "congested, retry" message is shown.

Quota protection built in: ≥3 s between questions and ≤40 questions per session per hour, answer cache for
repeated questions, compact prompts (last 6 turns, tool payloads ≤50 rows), friendly messages on 429/5xx errors.

## 3. Streamlit Community Cloud

1. Go to https://share.streamlit.io → sign in with GitHub → authorise access to private repositories.
2. **Create app → Deploy a public app from GitHub** → Repository `<owner>/logistics-intelligence-dashboard`,
   Branch `main`, Main file path `app.py`, choose a URL (e.g. `logistics-intelligence`).
3. **Advanced settings:** Python version **3.12**; Secrets:

```toml
GEMINI_API_KEY = "your-key"
GEMINI_MODEL = "gemini-3.6-flash"
```

4. **Deploy.** The first build installs `requirements.txt` (≈2–4 min). First page load ≈10–20 s (cold start).
5. **Verify:** Executive Overview shows 955,828 units with no filters; change a filter and navigate pages (filters
   persist); Data Quality page loads; AI Assistant answers "What is the overall DEA success rate?" (≈90.4%).
6. **Private access for the professor:** apps from private repos are private by default. App → **Share** →
   invite the professor's e-mail as a viewer. They open the URL and sign in with that e-mail (Google or e-mail
   link); no Python, key or installation needed. (Community Cloud allows one private app per workspace.)
7. **Updates:** `git push` to `main` redeploys automatically. Secrets can be edited in App settings → Secrets.
8. **Sleeping:** apps sleep after a period without traffic; the first visitor clicks "Yes, get this app back up".
   Open the app ~5 minutes before the presentation.

## 4. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| "Dataset not available … run prepare_data" | `data/processed/*.parquet` not committed. Run `python scripts/prepare_data.py` locally and commit the outputs |
| Build fails installing packages | Python version ≠ 3.12 in Advanced settings; redeploy with 3.12 |
| App restarts / "resource limits" | Too many simultaneous users or a huge explorer query; reduce Top N / remove time dimension. Measured RSS ≈120 MB on the full data |
| Assistant says "No Gemini API key" | Secret missing or misspelt (`GEMINI_API_KEY`); edit Secrets and reboot the app |
| "quota or rate limit reached" | Free tier limit; wait a minute or until the daily reset (midnight Pacific). Use manual filters/explorer meanwhile |
| "model not found" | Model removed from free tier; set `GEMINI_MODEL` to a current free model listed in AI Studio |
| Professor cannot open the app | Not invited, or signs in with another e-mail; re-invite in Share settings |
| Map is empty | Browser blocks cdn.plot.ly (country shapes are loaded by Plotly from its CDN); tables still work |
| Very slow first load | Cold start after sleep; subsequent interactions are cached |

## 5. Local run

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://localhost:8501.
