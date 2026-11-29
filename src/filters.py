"""Global filter model and its translation into parameterised SQL.

The filter state is a plain JSON-serialisable dict stored in ``st.session_state``. Both the
sidebar widgets and the AI assistant read and write the same dict, and every KPI, chart,
table and assistant query is filtered through :func:`build_where`.
"""
from __future__ import annotations

import copy
from datetime import date
from typing import Any

from .semantic_layer import DATE_DIMENSIONS

#: Multi-select filters: key -> (label, SQL column). Empty list = no filter.
LIST_FILTERS: dict[str, tuple[str, str]] = {
    "country": ("Country", "country"),
    "carrier": ("Carrier", "carrier"),
    "warehouse_type": ("Warehouse type", "warehouse_type"),
    "network_type": ("Network type", "network_type"),
    "origin_node": ("Origin node", "origin_node"),
    "postal_area": ("Postal area", "postal_area"),
    "dest_postal_code": ("Postal code", "dest_postal_code"),
    "sd_flag": ("Scheduled / Unscheduled", "sd_flag"),
    "volume_type": ("Volume type", "volume_type"),
    "dea_status": ("DEA status", "dea_status"),
    "dea_miss_reason": ("DEA miss reason", "dea_miss_reason"),
}
#: Reason filters: shipment kept if it has ANY of the selected reasons.
REASON_FILTERS: dict[str, tuple[str, str]] = {
    "contact_reason": ("Contact reason", "contact_reasons"),
    "concession_reason": ("Concession reason", "concession_reasons"),
}
#: Tri-state filters: None = all, True / False.
BOOL_FILTERS: dict[str, tuple[str, str]] = {
    "is_rescheduled": ("Rescheduled", "is_rescheduled"),
    "x41_scan": ("X41 scan", "x41_scan"),
    "x42_scan": ("X42 scan", "x42_scan"),
    "is_delivered": ("Delivered", "is_delivered"),
    "has_contact": ("Has contact", "has_contact"),
    "has_concession": ("Has concession", "has_concession"),
    "dnr_flag": ("DNR flagged", "dnr_flag"),
    "long_promise": ("Atypical promise window (C2P > 8 days)", "coalesce(c2p_days > 8, false)"),
}
#: Calendar part filters applied on the selected date dimension.
CALENDAR_FILTERS: dict[str, tuple[str, str]] = {
    "years": ("Year", "year({d})"),
    "quarters": ("Quarter", "quarter({d})"),
    "months": ("Month", "month({d})"),
    "weeks": ("ISO week", "weekofyear({d})"),
    "weekdays": ("Weekday", "isodow({d})"),
}

ALL_FILTER_KEYS = [*LIST_FILTERS, *REASON_FILTERS, *BOOL_FILTERS, *CALENDAR_FILTERS, "date_from", "date_to"]


def default_filters() -> dict[str, Any]:
    f: dict[str, Any] = {k: [] for k in (*LIST_FILTERS, *REASON_FILTERS, *CALENDAR_FILTERS)}
    f.update({k: None for k in BOOL_FILTERS})
    f.update({"date_dim": "pdd", "date_from": None, "date_to": None, "granularity": "week"})
    return f


def normalise(filters: dict[str, Any]) -> dict[str, Any]:
    """Fill missing keys, coerce types and drop unknown keys (defensive for AI input)."""
    out = default_filters()
    for k, v in (filters or {}).items():
        if k not in out:
            continue
        if k in LIST_FILTERS or k in REASON_FILTERS:
            out[k] = sorted({str(x) for x in (v or [])})
        elif k in CALENDAR_FILTERS:
            out[k] = sorted({int(x) for x in (v or [])})
        elif k in BOOL_FILTERS:
            out[k] = None if v is None else bool(v)
        elif k in ("date_from", "date_to"):
            out[k] = _to_date(v)
        elif k == "date_dim":
            out[k] = v if v in DATE_DIMENSIONS else "pdd"
        elif k == "granularity":
            out[k] = v if v in ("day", "week", "month", "quarter", "year") else "week"
    if out["date_from"] and out["date_to"] and out["date_from"] > out["date_to"]:
        out["date_from"], out["date_to"] = out["date_to"], out["date_from"]
    return out


def _to_date(v: Any) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def date_column(filters: dict[str, Any]) -> str:
    return DATE_DIMENSIONS[filters.get("date_dim") or "pdd"][1]


def build_where(filters: dict[str, Any], *, ignore: set[str] | None = None,
                date_range: tuple[date, date] | None = None) -> tuple[str, list[Any]]:
    """Translate filters into a ``WHERE`` clause (without the keyword) and parameters.

    Args:
        ignore: filter keys to skip (e.g. the dependent-option queries skip their own filter).
        date_range: overrides date_from/date_to (used by period comparisons).
    """
    f = normalise(filters)
    ignore = ignore or set()
    clauses: list[str] = []
    params: list[Any] = []
    dcol = date_column(f)

    for key, (_, col) in LIST_FILTERS.items():
        if f[key] and key not in ignore:
            clauses.append(f"list_contains(?::VARCHAR[], {col})")
            params.append(f[key])
    for key, (_, col) in REASON_FILTERS.items():
        if f[key] and key not in ignore:
            clauses.append(f"list_has_any({col}, ?::VARCHAR[])")
            params.append(f[key])
    for key, (_, col) in BOOL_FILTERS.items():
        if f[key] is not None and key not in ignore:
            clauses.append(f"{col} = ?")
            params.append(f[key])
    for key, (_, expr) in CALENDAR_FILTERS.items():
        if f[key] and key not in ignore:
            clauses.append(f"list_contains(?::INTEGER[], {expr.format(d=dcol)})")
            params.append(f[key])

    start, end = date_range if date_range else (f["date_from"], f["date_to"])
    if "date" not in ignore:
        if start:
            clauses.append(f"{dcol} >= ?")
            params.append(start)
        if end:
            clauses.append(f"{dcol} <= ?")
            params.append(end)
        if (start or end or any(f[k] for k in CALENDAR_FILTERS)):
            clauses.append(f"{dcol} IS NOT NULL")
    return (" AND ".join(clauses) if clauses else "TRUE"), params


def active_filters(filters: dict[str, Any]) -> dict[str, str]:
    """Human-readable summary of the active filters (label -> value text)."""
    f = normalise(filters)
    out: dict[str, str] = {}
    for key, (label, _) in {**LIST_FILTERS, **REASON_FILTERS}.items():
        if f[key]:
            vals = f[key]
            out[label] = ", ".join(vals[:4]) + (f" +{len(vals) - 4}" if len(vals) > 4 else "")
    for key, (label, _) in BOOL_FILTERS.items():
        if f[key] is not None:
            out[label] = "Yes" if f[key] else "No"
    for key, (label, _) in CALENDAR_FILTERS.items():
        if f[key]:
            out[label] = ", ".join(map(str, f[key]))
    if f["date_from"] or f["date_to"]:
        out["Date range"] = f"{f['date_from'] or '…'} → {f['date_to'] or '…'}"
    return out


def with_changes(filters: dict[str, Any], **changes: Any) -> dict[str, Any]:
    new = copy.deepcopy(normalise(filters))
    new.update(changes)
    return normalise(new)
