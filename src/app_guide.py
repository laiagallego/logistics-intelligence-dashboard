"""Knowledge base about the web application itself (pages, features, how-tos, KPIs, data).

Used by the assistant's ``get_app_help`` tool so it can answer any question about the website,
and by the offline fallback (no API key / quota exhausted) via simple keyword retrieval.
Keywords include Spanish terms so Spanish questions also match offline.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class GuideEntry:
    key: str
    title: str
    keywords: tuple[str, ...]
    content: str


GUIDE: list[GuideEntry] = [
    GuideEntry("overview", "What is this website?", ("website", "web", "app", "about", "purpose", "sirve", "dashboard", "proyecto", "this website", "esta web"),
               "An AI-powered Logistics Intelligence Dashboard for a 2024 European e-commerce logistics dataset: "
               "955,828 shipments (units) in 947,788 orders, 8 countries (DE, UK, ES, IT, AT, FR, PT, LU), 6 carriers. "
               "It has 7 analytical pages, global filters, a no-code explorer and this AI assistant. Built with Streamlit, "
               "DuckDB, Parquet, Plotly and Google Gemini (free tier)."),
    GuideEntry("pages", "Which pages exist?", ("pages", "paginas", "sections", "secciones", "menu", "navigate", "navegar", "where", "donde"),
               "Pages (left sidebar): 1) Executive Overview – KPI cards with period comparisons, trends, breakdowns, "
               "main problems, best/worst performers. 2) Delivery & Speed – DEA, on-time delivery, delays, C2D/C2P/C2S/S2D "
               "speed statistics, promise vs actual, rescheduling, scheduled vs unscheduled. 3) Network & Carriers – carrier "
               "ranking, carrier focus with country-mix benchmark, internal vs outsourced, warehouses, origin nodes, MBF, "
               "volume types, heatmaps. 4) Customer Experience – CPU, KPU, DNR, contact/concession Pareto, delays vs contacts, "
               "X41/X42. 5) Geographic Analysis – Europe map, country table, postal areas, hotspots, postal codes. "
               "6) Advanced Analytics – build any analysis + SQL Lab. 7) Data Quality & KPIs – cleaning, dictionary, KPI "
               "definitions. 8) AI Assistant – full-screen chat. I can also open a page for you."),
    GuideEntry("filters", "How do the filters work?", ("filter", "filtro", "filtrar", "sidebar", "barra lateral", "select", "seleccionar", "multiple"),
               "Global filters are in the left sidebar and apply to EVERY page, chart, table and to me. They persist when you "
               "change page. Empty selection = all values. Options are dependent (choose Spain and the carrier list only shows "
               "carriers that serve Spain). Groups: Time, Geography, Network & carrier, Delivery, Customer. Tri-state switches "
               "(All/Yes/No) for delivered, rescheduled, X41, X42, contact, concession, DNR and atypical promise window. "
               "You can also ask me: 'filter to Spain and Italy'."),
    GuideEntry("reset", "How do I remove or reset filters?", ("reset", "remove", "clear", "quitar", "quito", "quita", "borrar", "borro", "eliminar", "limpiar", "chip", "remove filters", "quitar filtros", "quito los filtros"),
               "Active filters appear as chips under the page title: click ✕ on a chip to remove that filter. 'Reset all' in "
               "the sidebar clears every filter (the date perspective is kept). You can also ask me 'remove the carrier filter' "
               "or 'reset all filters'."),
    GuideEntry("dates", "How do dates, timeline and granularity work?", ("date", "fecha", "timeline", "period", "periodo", "granularity", "granularidad", "week", "month", "mes", "semana", "quarter", "trimestre", "pdd"),
               "Sidebar → Time: choose the date perspective (Promised Delivery Date PDD = main timeline, Order, Ship, Actual "
               "Delivery or Estimated Arrival date), a date range, the granularity (daily, weekly, monthly, quarterly, yearly) "
               "and calendar parts (year, quarter, month, ISO week, weekday). Data: orders 2024-01-01 → 2024-11-14; PDD runs into "
               "December with very low volume after ~22 Nov."),
    GuideEntry("comparisons", "How do period comparisons (MoM, QoQ, YoY…) work?", ("compare", "comparar", "comparison", "mom", "qoq", "wow", "yoy", "ytd", "mtd", "rolling", "previous", "anterior", "mes anterior", "previous month", "periodo anterior", "variacion", "change"),
               "Executive Overview → 'Comparison' selector: Previous period, DoD, WoW, MoM, QoQ, YoY, MTD, QTD, YTD, rolling "
               "7/30/90/365 days. Equivalent periods are always used (an incomplete month is compared with the same days of the "
               "previous month, with a note). Rates change in percentage points (pp). Green/red means better/worse depending on "
               "the KPI (higher CPU is worse). YoY is not available: the data covers only 2024."),
    GuideEntry("crossfilter", "Can I click charts to filter?", ("click", "clic", "pinchar", "chart", "grafico", "cross", "drill", "bar", "barra", "map", "mapa"),
               "Yes: click a bar in most bar charts (country, carrier, network, warehouse, origin node, postal area…) and the "
               "whole dashboard is filtered by it. On the Geographic page, select a row in the country table to filter by that "
               "country (map areas themselves are not clickable). Hover any chart for exact values; use the chart toolbar to zoom "
               "or download a PNG."),
    GuideEntry("export", "How do I export data?", ("export", "exportar", "download", "descargar", "download a chart", "descargar grafico", "csv", "excel", "png", "image", "imagen"),
               "Every analytical table has an '⬇ Export CSV' button. Advanced Analytics exports the full result (and pivot "
               "tables). Charts can be downloaded as PNG from their toolbar (camera icon). Tables I create in the chat also have "
               "a CSV button."),
    GuideEntry("explorer", "How do I use Advanced Analytics?", ("advanced", "analytics", "explorer", "explorador", "custom", "personalizado", "build", "crear", "analysis", "analisis", "pivot", "chart type", "tipo de grafico"),
               "Advanced Analytics: 1) pick KPIs (or add a custom measure with any aggregation: mean, median, min, max, std, "
               "P90, P95), 2) a primary and optional secondary dimension, 3) optionally the time dimension and granularity, "
               "4) chart type (only compatible types are listed: line, bar, stacked, grouped, area, scatter, histogram, box, "
               "heatmap, treemap, Pareto, pivot, table), 5) sort, Top/Bottom N, minimum units and a comparison (vs overall, "
               "index, % of total). Export with ⬇. I can configure it for you: 'set up Advanced Analytics with CPU by network type'."),
    GuideEntry("sql", "Can I run SQL?", ("sql", "query", "consulta", "lab", "database", "base de datos", "duckdb"),
               "Advanced Analytics → 'SQL Lab': read-only DuckDB SQL on tables shipments (1 row per unit), contacts and "
               "concessions. Only SELECT is allowed, identifiers cannot be returned, max 1,000 rows, 15 s timeout; dashboard "
               "filters can be applied automatically. Destructive commands are blocked."),
    GuideEntry("assistant", "What can the AI assistant do?", ("assistant", "asistente", "chatbot", "bot", "ai", "ia", "gemini", "ask", "preguntar", "puedes", "can you"),
               "I answer questions about the data (KPIs, rankings, trends, period comparisons, correlations) using the same "
               "KPI definitions as the dashboard, and I can control the dashboard: apply/remove filters, change dates or "
               "granularity, open pages, draw charts and tables, configure Advanced Analytics. I also answer questions about how "
               "to use this website. I speak English and Spanish. Expand 'How this was computed' to see my tool calls. I never "
               "invent numbers."),
    GuideEntry("assistant_limits", "AI limits, quota and privacy", ("quota", "cuota", "limit", "limite", "slow", "lento", "error", "privacy", "privacidad", "api", "key", "offline"),
               "I run on the free tier of Google Gemini: answers usually take 2–15 s, and when the service is congested or the "
               "free quota is used up I show a message — every dashboard page, filter and the explorer keep working without me. "
               "Max ~40 questions per hour per session. Only aggregated results and metadata are sent to Gemini, never "
               "individual rows or identifiers."),
    GuideEntry("dea", "What is DEA and how is it different from on-time delivery?", ("dea", "que es el dea", "what is dea", "delivery estimated arrival", "on time", "a tiempo", "puntualidad", "otd", "late", "tarde"),
               "DEA Success Rate = units with dea_success = Y / units measured for DEA (90.4% overall). It compares the last "
               "carrier scan (clockstop) with the LATEST promised date, so customer reschedules are honoured. On-Time Delivery "
               "Rate compares the actual delivery date with the ORIGINAL PDD (61.4% overall). DEA miss reasons: Planning Systems, "
               "3P, Misc, External Fulfillment, Vendor, FC."),
    GuideEntry("customer_kpis", "What are CPU, KPU and DNR?", ("cpu", "kpu", "dnr", "contacts", "contactos", "concession", "concesion", "not received", "no recibido", "customer", "cliente"),
               "CPU (Contacts per Unit) = customer contacts / shipped units (0.0456 overall, lower is better). KPU (Concessions "
               "per Unit) = units that received a concession (coupon, refund…) / units (3.36%). DNR (Delivered Not Received) = "
               "delivered units the customer reports as not received (contact 'DNR' or concession 'Delivered Not Received') / "
               "delivered units (0.20%)."),
    GuideEntry("speed", "What are C2D, C2P, C2S, S2D?", ("c2d", "c2p", "c2s", "s2d", "speed", "velocidad", "click", "days", "dias", "x2x", "lead time"),
               "Speed metrics in calendar days: C2D click-to-delivery (order → delivery, mean 5.32, median 5), C2P click-to-"
               "promise (order → PDD), C2S click-to-ship, S2D ship-to-delivery, Click-to-SLAM, S2P ship-to-promise. Delivery & "
               "Speed shows mean, median, min, max, std, P90, P95, distributions, box plots and trends."),
    GuideEntry("volume_kpis", "What are MBF, units, orders and volume types?", ("mbf", "multibox", "packages", "paquetes", "units", "unidades", "orders", "pedidos", "volume", "volumen", "sb", "ss"),
               "A unit = one fulfillment shipment (one item). Orders can contain several units. MBF (Multibox Factor) = packages "
               "/ units (1.079: some items need several boxes). Volume types from biggest to smallest: SB, B, M, S, SS."),
    GuideEntry("network", "What are warehouse and network types?", ("warehouse", "almacen", "network", "red", "internal", "interno", "outsourced", "externalizado", "sf", "df", "vf", "carrier", "transportista"),
               "Warehouse types: IN = company owned; SF = seller; DF = dropshipping; VF = vendor. Network: IN (Internal, company-"
               "owned origin) vs ON (Outsourced). Carriers: SEMRE, ATTOL, ANNAES, IAK, KOLA, PALCE — each serves specific "
               "countries, so compare them with the country-mix benchmark on Network & Carriers."),
    GuideEntry("data_quality", "How was the data cleaned? Why 955,828 and not 971,618?", ("data", "datos", "quality", "calidad", "clean", "limpieza", "rows", "filas", "duplicate", "duplicados", "971", "granularity", "granularidad", "missing", "nulos"),
               "The raw file has 971,618 rows, but rows repeat a shipment once per contact reason and concession reason. "
               "We model one row per shipment (955,828) plus separate contact and concession tables, so nothing is double "
               "counted. Excel had damaged IDs, postal codes (leading zeros, restored) and week labels (rebuilt from dates). "
               "Missing values are never replaced by zero and no rows are deleted. Details: page 'Data Quality & KPIs'."),
    GuideEntry("geography", "Postal codes and maps", ("postal", "postales", "codigo postal", "codigos postales", "zip", "geography", "geografia", "country", "pais", "region", "area"),
               "Geographic Analysis: Europe map by country for any KPI, a country table (select a row to filter), postal areas "
               "(first digits / UK outward letters) as treemap and hotspot bars, an area × month heatmap and a postal-code "
               "ranking with minimum sample size. Postal codes have no coordinates, so there is no point map. Portugal has no "
               "postal codes in the data. Search a postal code in Sidebar → Geography."),
    GuideEntry("mobile", "Does it work on mobile?", ("mobile", "movil", "phone", "telefono", "tablet", "responsive"),
               "Yes. On small screens the sidebar collapses (open it with the › arrow at the top left), columns stack vertically "
               "and this chat opens full-width. Charts can be scrolled and zoomed by touch."),
    GuideEntry("no_data", "Why do I see 'no data' or empty charts?", ("no data", "sin datos", "empty", "vacio", "nothing", "nada", "blank"),
               "The current filters match no shipments (or a group is below the minimum sample size). Remove a chip or press "
               "'Reset all'. Very recent PDD dates (after ~22 Nov 2024) have very little data."),
    GuideEntry("access", "How do I access or share the dashboard?", ("access", "acceso", "share", "compartir", "url", "login", "deploy", "professor", "profesor", "install"),
               "The dashboard runs online on Streamlit Community Cloud: open the URL and sign in with the invited e-mail. "
               "No installation, Python, API key or paid account is needed."),
]

_STOP = {"the", "a", "an", "is", "are", "of", "to", "in", "on", "for", "how", "do", "i", "can", "what", "el", "la", "los",
         "las", "de", "del", "en", "un", "una", "que", "como", "y", "o", "es", "se", "me", "mi", "por", "para", "con"}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def search(question: str, top_k: int = 3) -> list[GuideEntry]:
    """Keyword retrieval over the guide (accent-insensitive, English + Spanish keywords)."""
    q = _norm(question)
    tokens = {t for t in re.findall(r"[a-z0-9]+", q) if t not in _STOP}
    scored = []
    for e in GUIDE:
        score = 0.0
        for kw in e.keywords:
            k = _norm(kw)
            if " " in k:
                score += 3 if k in q else 0
            elif k in tokens:
                score += 2
            elif len(k) > 3 and any(t.startswith(k) or k.startswith(t) for t in tokens if len(t) > 3):
                score += 1
        title_tokens = set(re.findall(r"[a-z0-9]+", _norm(e.title))) - _STOP
        score += 0.5 * len(tokens & title_tokens)
        if score:
            scored.append((score, e))
    scored.sort(key=lambda x: -x[0])
    return [e for _, e in scored[:top_k]]


def offline_answer(question: str) -> str | None:
    """Best-effort answer from the guide when the AI is unavailable."""
    hits = search(question, 2)
    if not hits:
        return None
    parts = [f"**{hits[0].title}**\n\n{hits[0].content}"]
    if len(hits) > 1:
        parts.append(f"_Related:_ **{hits[1].title}** — {hits[1].content[:220]}…")
    return "\n\n".join(parts)
