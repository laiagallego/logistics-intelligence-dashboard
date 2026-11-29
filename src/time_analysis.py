"""Period resolution and period-over-period comparisons.

Rules:
* Comparisons always use EQUIVALENT periods. If the current period is incomplete (e.g. the
  anchor date is the 12th of a month) the previous period is truncated to the same number of
  elapsed days (MTD-vs-same-days-of-previous-month) and a note says so.
* If the previous period is not (fully) covered by the data, the comparison is marked
  unavailable (or partial) instead of returning a misleading number.
* Rates are compared in percentage points (pp); counts/averages in absolute and % change.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from . import metrics as M
from .filters import date_column, normalise
from .semantic_layer import metric

COMPARISONS: dict[str, str] = {
    "previous_period": "Previous period (same length)",
    "dod": "Day-over-Day (DoD)",
    "wow": "Week-over-Week (WoW)",
    "mom": "Month-over-Month (MoM)",
    "qoq": "Quarter-over-Quarter (QoQ)",
    "yoy": "Year-over-Year (YoY)",
    "mtd": "Month-to-Date vs previous MTD",
    "qtd": "Quarter-to-Date vs previous QTD",
    "ytd": "Year-to-Date vs previous YTD",
    "rolling_7": "Rolling 7 days vs previous 7",
    "rolling_30": "Rolling 30 days vs previous 30",
    "rolling_90": "Rolling 90 days vs previous 90",
    "rolling_365": "Rolling 12 months vs previous 12",
    "custom": "Custom periods",
}


@dataclass
class Periods:
    current: tuple[date, date]
    previous: tuple[date, date] | None
    label_current: str
    label_previous: str
    notes: list[str] = field(default_factory=list)
    available: bool = True


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _quarter_start(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


def _shift_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + n, day=28)


def resolve_periods(mode: str, anchor: date, *, data_min: date, data_max: date,
                    current: tuple[date, date] | None = None,
                    previous: tuple[date, date] | None = None) -> Periods:
    """Return current and previous date ranges for a comparison mode."""
    notes: list[str] = []
    if mode == "custom":
        if not current or not previous:
            raise ValueError("Custom comparison needs both periods.")
        cur, prev = current, previous
        if (cur[1] - cur[0]) != (prev[1] - prev[0]):
            notes.append("The two custom periods have different lengths; compare rates/averages rather than counts.")
    elif mode == "previous_period":
        cur = current or (data_min, anchor)
        length = (cur[1] - cur[0]).days + 1
        prev = (cur[0] - timedelta(days=length), cur[0] - timedelta(days=1))
    elif mode == "dod":
        cur = (anchor, anchor)
        prev = (anchor - timedelta(days=1),) * 2
    elif mode in ("wow",):
        start = anchor - timedelta(days=anchor.weekday())
        cur = (start, anchor)
        prev = (start - timedelta(days=7), anchor - timedelta(days=7))
        if anchor.weekday() < 6:
            notes.append(f"Current ISO week is incomplete ({anchor.weekday() + 1}/7 days); "
                         "the previous week is truncated to the same weekdays.")
    elif mode in ("mom", "mtd"):
        start = anchor.replace(day=1)
        cur = (start, anchor)
        p_start = _add_months(start, -1)
        p_end = min(_add_months(anchor, -1), start - timedelta(days=1))
        prev = (p_start, p_end)
        if anchor.day < calendar.monthrange(anchor.year, anchor.month)[1]:
            notes.append(f"{anchor:%B %Y} is incomplete (to day {anchor.day}); compared with the same days of "
                         f"{p_start:%B %Y}.")
    elif mode in ("qoq", "qtd"):
        start = _quarter_start(anchor)
        cur = (start, anchor)
        elapsed = (anchor - start).days
        p_start = _add_months(start, -3)
        prev = (p_start, min(p_start + timedelta(days=elapsed), start - timedelta(days=1)))
        q_end = _add_months(start, 3) - timedelta(days=1)
        if anchor < q_end:
            notes.append(f"Q{(start.month - 1) // 3 + 1} {start.year} is incomplete; compared with the same "
                         "number of days of the previous quarter.")
    elif mode in ("yoy", "ytd"):
        start = date(anchor.year, 1, 1) if mode == "ytd" else (current[0] if current else date(anchor.year, 1, 1))
        end = anchor if mode == "ytd" else (current[1] if current else anchor)
        cur = (start, end)
        prev = (_shift_years(start, -1), _shift_years(end, -1))
    elif mode.startswith("rolling_"):
        n = int(mode.split("_")[1])
        cur = (anchor - timedelta(days=n - 1), anchor)
        prev = (anchor - timedelta(days=2 * n - 1), anchor - timedelta(days=n))
    else:
        raise ValueError(f"Unknown comparison mode '{mode}'.")

    available = True
    if prev[1] < data_min:
        available = False
        notes.append(f"Not enough history: the comparison period ({prev[0]} → {prev[1]}) is before the first "
                     f"available date ({data_min}).")
    elif prev[0] < data_min:
        notes.append(f"The comparison period is only partly covered by data (data starts {data_min}).")
    if cur[0] < data_min:
        notes.append(f"Current period starts before the data ({data_min}).")
    if cur[1] > data_max:
        notes.append(f"Current period extends beyond the last available date ({data_max}).")
    return Periods(cur, prev, f"{cur[0]} → {cur[1]}", f"{prev[0]} → {prev[1]}", notes, available)


def compare(keys: list[str], filters: dict[str, Any], mode: str, *, anchor: date | None = None,
            current: tuple[date, date] | None = None, previous: tuple[date, date] | None = None) -> dict[str, Any]:
    """Compute metric values for the current and previous periods.

    Returns {"periods": Periods, "rows": [ {metric, current, previous, abs_change, pct_change, pp_change,
    direction} ]}. Date filters inside ``filters`` are replaced by the comparison periods; all
    other filters remain active.
    """
    f = normalise(filters)
    from .filters import CALENDAR_FILTERS
    dropped = [k for k in CALENDAR_FILTERS if f[k]]
    for k in dropped:
        f[k] = []
    bounds = M.date_bounds(date_column(f), f)
    if bounds["min"] is None:
        return {"periods": None, "rows": [], "error": "No data for the selected filters."}
    anchor = anchor or (f["date_to"] if f["date_to"] else bounds["reliable_end"] or bounds["max"])
    p = resolve_periods(mode, anchor, data_min=bounds["min"], data_max=bounds["max"],
                        current=current or ((f["date_from"], f["date_to"]) if f["date_from"] and f["date_to"] else None),
                        previous=previous)
    if dropped:
        p.notes.append("Calendar-part filters (" + ", ".join(dropped) + ") are ignored in period comparisons.")
    if bounds["reliable_end"] and anchor > bounds["reliable_end"]:
        p.notes.append(f"Volumes after {bounds['reliable_end']} are very low (data tail); results may be unstable.")
    cur_vals = M.kpis(keys, f, date_range=p.current)
    prev_vals = M.kpis(keys, f, date_range=p.previous) if p.available else {k: None for k in keys}
    rows = []
    for k in keys:
        m = metric(k)
        c, pv = cur_vals.get(k), prev_vals.get(k)
        row = {"metric": k, "label": m.label, "unit": m.unit, "current": c, "previous": pv,
               "abs_change": None, "pct_change": None, "pp_change": None, "direction": "n/a"}
        if c is not None and pv is not None:
            diff = float(c) - float(pv)
            row["abs_change"] = diff
            row["pct_change"] = (diff / float(pv)) if pv else None
            if m.unit == "pct":
                row["pp_change"] = diff * 100
            if m.higher_is_better is None or abs(diff) < 1e-12:
                row["direction"] = "neutral" if abs(diff) < 1e-12 else ("up" if diff > 0 else "down")
            else:
                row["direction"] = "better" if (diff > 0) == m.higher_is_better else "worse"
        rows.append(row)
    return {"periods": p, "rows": rows, "anchor": anchor, "bounds": bounds}
