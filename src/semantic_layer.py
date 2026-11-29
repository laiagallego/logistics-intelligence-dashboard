"""Centralised semantic layer: the single source of truth for every KPI and dimension.

Every page, comparison table, explorer chart and the AI assistant builds its SQL from
these definitions, so a KPI always returns the same value for the same filters.

All metric expressions are aggregate SQL over the ``shipments`` view (alias-free),
whose grain is ONE ROW PER SHIPMENT (= unit). This grain prevents double counting
caused by the contact/concession fan-out in the raw file.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Unit = Literal["count", "pct", "days", "ratio"]


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    category: str
    sql: str                      # aggregate SQL over shipments
    unit: Unit
    definition: str
    formula: str
    higher_is_better: bool | None = None
    numerator: str | None = None
    denominator: str | None = None
    missing: str = "Rows with NULL inputs are excluded from numerator and denominator."
    interpretation: str = ""
    additive: bool = False        # True for counts/sums (stackable)
    measure_column: str | None = None   # for distribution metrics (speed)


def _rate(num: str, den: str) -> str:
    return f"(COUNT(*) FILTER (WHERE {num}))::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE {den}), 0)"


METRICS: dict[str, Metric] = {}


def _add(m: Metric) -> None:
    METRICS[m.key] = m


# ---------------------------------------------------------------- Volume & operations
_add(Metric("shipments", "Total Shipments (Units)", "Volume", "COUNT(*)", "count",
            "Number of fulfillment shipments. Each fulfillment shipment is one item/unit (documentation).",
            "COUNT(shipments)", None, additive=True,
            interpretation="Volume handled. Not a performance indicator by itself."))
_add(Metric("orders", "Total Orders", "Volume", "COUNT(DISTINCT order_key)", "count",
            "Number of distinct customer orders.", "COUNT(DISTINCT order_id)", None,
            interpretation="Orders are not additive across groups: one order can span several carriers."))
_add(Metric("packages", "Total Packages", "Volume", "SUM(packages)", "count",
            "Number of physical boxes shipped.", "SUM(packages)", None, additive=True))
_add(Metric("mbf", "Multibox Factor (MBF)", "Volume", "SUM(packages)::DOUBLE / NULLIF(COUNT(*), 0)", "ratio",
            "Boxes needed per item (documentation: 1 item can need 2 boxes, e.g. a table).",
            "SUM(packages) / COUNT(shipments)", False, "SUM(packages)", "COUNT(shipments)",
            interpretation="1.00 = one box per unit. Higher MBF means more handling and more failure points."))
_add(Metric("packages_per_order", "Avg Packages per Order", "Volume",
            "SUM(packages)::DOUBLE / NULLIF(COUNT(DISTINCT order_key), 0)", "ratio",
            "Average number of boxes per customer order.", "SUM(packages) / COUNT(DISTINCT order_id)", None,
            "SUM(packages)", "COUNT(DISTINCT order_id)"))
_add(Metric("shipments_per_order", "Avg Shipments per Order", "Volume",
            "COUNT(*)::DOUBLE / NULLIF(COUNT(DISTINCT order_key), 0)", "ratio",
            "Average number of units (fulfillment shipments) per order.",
            "COUNT(shipments) / COUNT(DISTINCT order_id)", None, "COUNT(shipments)", "COUNT(DISTINCT order_id)"))
_add(Metric("scheduled_shipments", "Scheduled Deliveries", "Volume",
            "COUNT(*) FILTER (WHERE sd_flag = 'Scheduled')", "count",
            "Shipments with a scheduled delivery (sd_flag = Scheduled).", "COUNT(sd_flag = 'Scheduled')", None,
            additive=True))
_add(Metric("unscheduled_shipments", "Unscheduled Deliveries", "Volume",
            "COUNT(*) FILTER (WHERE sd_flag = 'Unscheduled')", "count",
            "Shipments without a scheduled delivery slot.", "COUNT(sd_flag = 'Unscheduled')", None, additive=True))
_add(Metric("scheduled_rate", "Scheduled Delivery Rate", "Volume",
            _rate("sd_flag = 'Scheduled'", "sd_flag IS NOT NULL"), "pct",
            "Share of shipments delivered with a scheduled slot.", "Scheduled / All shipments", None,
            "COUNT(Scheduled)", "COUNT(shipments)"))

# ---------------------------------------------------------------- Delivery performance
_add(Metric("dea", "DEA Success Rate", "Delivery", _rate("dea_success = 'Y'", "dea_success IN ('Y','N')"), "pct",
            "Delivery Estimated Arrival: units delivered on time / shipped units measured for DEA "
            "(documentation). Uses the dataset's dea_success flag. Profiling shows the flag equals "
            "'clockstop (last scan) on or before the latest promised date (rescheduled PDD if any, else PDD)' "
            "in 99.9% of evaluable shipments.",
            "COUNT(dea_success='Y') / COUNT(dea_success IN ('Y','N'))", True,
            "COUNT(dea_success = 'Y')", "COUNT(dea_success IN ('Y','N'))",
            "Shipments with dea_success = NULL (not measured, 3.5%) are excluded from the denominator.",
            "Higher is better. DEA is NOT the same as On-Time Delivery vs the original PDD: DEA honours "
            "customer reschedules and is measured on the last carrier scan."))
_add(Metric("dea_miss_rate", "DEA Miss Rate", "Delivery", _rate("dea_success = 'N'", "dea_success IN ('Y','N')"),
            "pct", "Share of DEA-measured units that missed the estimated arrival.",
            "COUNT(dea_success='N') / COUNT(dea_success IN ('Y','N'))", False,
            "COUNT(dea_success = 'N')", "COUNT(dea_success IN ('Y','N'))",
            "NULL dea_success excluded.", "Lower is better."))
_add(Metric("dea_misses", "DEA Misses", "Delivery", "COUNT(*) FILTER (WHERE dea_success = 'N')", "count",
            "Number of units that missed DEA.", "COUNT(dea_success = 'N')", False, additive=True))
_add(Metric("on_time_delivery_rate", "On-Time Delivery Rate (vs PDD)", "Delivery",
            _rate("on_time_delivery", "on_time_delivery IS NOT NULL"), "pct",
            "Delivered units whose actual delivery date is on or before the ORIGINAL promised delivery date (PDD).",
            "COUNT(delivery_date <= PDD) / COUNT(delivered with PDD)", True,
            "COUNT(delivery_date <= pdd)", "COUNT(delivered units)",
            "Undelivered units (no actual delivery date) are excluded.",
            "Customer-promise view; ignores reschedules (see Latest-PDD Compliance)."))
_add(Metric("late_delivery_rate", "Late Delivery Rate (vs PDD)", "Delivery",
            _rate("NOT on_time_delivery", "on_time_delivery IS NOT NULL"), "pct",
            "Delivered units delivered after the original PDD.", "COUNT(delivery_date > PDD) / COUNT(delivered)",
            False, "COUNT(delivery_date > pdd)", "COUNT(delivered units)", "Undelivered units excluded."))
_add(Metric("latest_pdd_compliance", "Latest-PDD Compliance", "Delivery",
            _rate("on_time_latest_pdd", "on_time_latest_pdd IS NOT NULL"), "pct",
            "Delivered units delivered on or before the latest promised date (last_pdd_made if rescheduled, else PDD).",
            "COUNT(delivery_date <= COALESCE(last_pdd, PDD)) / COUNT(delivered)", True,
            missing="Undelivered units excluded."))
_add(Metric("ead_compliance", "EAD Compliance (delivered by EAD)", "Delivery",
            _rate("on_time_vs_ead", "on_time_vs_ead IS NOT NULL"), "pct",
            "Delivered units delivered on or before the estimated arrival date (external EAD).",
            "COUNT(delivery_date <= EAD) / COUNT(delivered with EAD)", True,
            missing="Undelivered units excluded."))
_add(Metric("ead_within_pdd_rate", "Promise Fit (EAD ≤ PDD)", "Delivery",
            _rate("ead_within_pdd", "ead_within_pdd IS NOT NULL"), "pct",
            "Share of units whose estimated arrival date is on or before the promised date. Closest available "
            "proxy for 'shipping on time' (no planned ship date exists in the data).",
            "COUNT(EAD <= PDD) / COUNT(units with EAD and PDD)", True))
_add(Metric("delivered_rate", "Delivered Rate", "Delivery", _rate("is_delivered", "TRUE"), "pct",
            "Share of units with an actual delivery date.", "COUNT(delivery_date NOT NULL) / COUNT(units)", True,
            missing="Units without a delivery date count as not delivered (in transit, lost or returned)."))
_add(Metric("avg_delivery_delay", "Avg Delivery Delay vs PDD (days)", "Delivery", "AVG(delivery_delay_days)",
            "days", "Average (actual delivery date − PDD) in days. Negative = early.",
            "AVG(delivery_date − pdd)", False, missing="Undelivered units excluded.",
            measure_column="delivery_delay_days"))
_add(Metric("avg_late_days", "Avg Days Late (late units only)", "Delivery",
            "AVG(delivery_delay_days) FILTER (WHERE delivery_delay_days > 0)", "days",
            "Average lateness of units delivered after the PDD.", "AVG(delivery_date − pdd | late)", False))
_add(Metric("reschedule_rate", "Rescheduling Rate", "Delivery", _rate("is_rescheduled", "reschedules IS NOT NULL"),
            "pct", "Share of units rescheduled at least once.", "COUNT(reschedules > 0) / COUNT(units)", False))
_add(Metric("avg_reschedules", "Avg Reschedules per Unit", "Delivery", "AVG(reschedules)", "ratio",
            "Average number of reschedules per unit (documentation: the more, the worse).",
            "SUM(reschedules) / COUNT(units)", False))
_add(Metric("avg_reschedules_rescheduled", "Avg Reschedules (rescheduled units)", "Delivery",
            "AVG(reschedules) FILTER (WHERE reschedules > 0)", "ratio",
            "Average reschedules among units rescheduled at least once.", "AVG(reschedules | reschedules > 0)", False))
_add(Metric("x41_rate", "X41 Rate (carrier-initiated reschedule)", "Delivery", _rate("x41_scan", "x41_scan IS NOT NULL"),
            "pct", "Share of units with an X41 scan: the logistics company called the customer to change the schedule.",
            "COUNT(X41 = Y) / COUNT(units)", False))
_add(Metric("x42_rate", "X42 Rate (customer-initiated reschedule)", "Delivery", _rate("x42_scan", "x42_scan IS NOT NULL"),
            "pct", "Share of units with an X42 scan: the schedule change was triggered by the customer (pull).",
            "COUNT(X42 = Y) / COUNT(units)", False))
_add(Metric("clockstop_coverage", "Clockstop Scan Coverage", "Delivery", _rate("has_clockstop", "TRUE"), "pct",
            "Share of units with a clockstop (last tracking scan) recorded.", "COUNT(clockstop NOT NULL) / COUNT(units)",
            True, interpretation="Tracking completeness. Units without a last scan cannot be evaluated by tracking."))

# ---------------------------------------------------------------- Speed (days)
_SPEED = {
    "c2d": ("Click-to-Delivery (C2D)", "c2d_days", "Order date → actual delivery date."),
    "c2p": ("Click-to-Promise (C2P)", "c2p_days", "Order date → promised delivery date (PDD)."),
    "c2s": ("Click-to-Ship (C2S)", "c2s_days", "Order date → ship date."),
    "s2d": ("Ship-to-Delivery (S2D)", "s2d_days", "Ship date → actual delivery date (network/last-mile time)."),
    "c2slam": ("Click-to-SLAM", "c2slam_days", "Order date → SLAM (label/manifest) date."),
    "s2p": ("Ship-to-Promise (S2P)", "s2p_days", "Ship date → PDD (time buffer left at shipping)."),
}
for _k, (_label, _col, _desc) in _SPEED.items():
    _add(Metric(f"{_k}_avg", f"{_label} – Avg (days)", "Speed", f"AVG({_col})", "days",
                f"{_desc} Mean in calendar days.", f"AVG({_col})", None if _k == "s2p" else False,
                missing="NULL when a date is missing or the sequence is invalid (negative duration).",
                measure_column=_col))
    _add(Metric(f"{_k}_median", f"{_label} – Median (days)", "Speed", f"MEDIAN({_col})", "days",
                f"{_desc} Median in calendar days.", f"MEDIAN({_col})", None if _k == "s2p" else False,
                measure_column=_col))
    _add(Metric(f"{_k}_p90", f"{_label} – P90 (days)", "Speed", f"QUANTILE_CONT({_col}, 0.9)", "days",
                f"{_desc} 90th percentile in calendar days.", f"P90({_col})", None if _k == "s2p" else False,
                measure_column=_col))

# ---------------------------------------------------------------- Customer experience
_add(Metric("contacts", "Total Customer Contacts", "Customer", "SUM(contacts_total)", "count",
            "Number of customer contacts (sum of number_of_contacts over the distinct contact records of each unit).",
            "SUM(number_of_contacts) per distinct (unit, contact reason)", False, additive=True,
            missing="Units without contact records count as 0 contacts."))
_add(Metric("cpu", "Contacts per Unit (CPU)", "Customer", "SUM(contacts_total)::DOUBLE / NULLIF(COUNT(*), 0)", "ratio",
            "Customer contacts / shipped units (documentation; the lower the better).",
            "SUM(contacts) / COUNT(units)", False, "SUM(contacts)", "COUNT(units)"))
_add(Metric("contact_rate", "Units with Contact (%)", "Customer", _rate("has_contact", "TRUE"), "pct",
            "Share of units that generated at least one customer contact.", "COUNT(contacts > 0) / COUNT(units)", False))
_add(Metric("conceded_units", "Conceded Units", "Customer", "COUNT(*) FILTER (WHERE has_concession)", "count",
            "Units with at least one concession (coupon, refund, …).", "COUNT(units with concession)", False,
            additive=True))
_add(Metric("concessions", "Total Concessions (records)", "Customer", "SUM(concession_records)", "count",
            "Number of distinct (unit, concession reason) records.", "SUM(concession records)", False, additive=True))
_add(Metric("kpu", "Concessions per Unit (KPU)", "Customer", _rate("has_concession", "TRUE"), "pct",
            "Units conceded / shipped units (documentation: how many units have been conceded). A concession "
            "does not require a contact.", "COUNT(conceded units) / COUNT(units)", False,
            "COUNT(conceded units)", "COUNT(units)"))
_add(Metric("dnr_rate", "DNR Rate (Delivered Not Received)", "Customer", _rate("dnr_flag AND is_delivered", "is_delivered"),
            "pct", "Delivered units the customer reports as not received (contact reason 'DNR' or concession "
            "'Delivered Not Received') / delivered units.",
            "COUNT(DNR flag AND delivered) / COUNT(delivered)", False,
            "COUNT(DNR & delivered)", "COUNT(delivered)",
            "Undelivered units excluded (DNR presupposes a delivery scan). 213 DNR-flagged units have no delivery date."))
_add(Metric("dnr_count", "DNR Units", "Customer", "COUNT(*) FILTER (WHERE dnr_flag)", "count",
            "Units flagged Delivered-Not-Received (contact or concession).", "COUNT(dnr_flag)", False, additive=True))
_add(Metric("damage_contact_rate", "Damage Contacts per Unit", "Customer", _rate("damage_contact_flag", "TRUE"), "pct",
            "Share of units with a 'Damages' contact.", "COUNT(Damages contact) / COUNT(units)", False))
_add(Metric("delivery_contact_rate", "Delivery-related Contact Rate", "Customer",
            _rate("delivery_contact_flag", "TRUE"), "pct",
            "Share of units with a delivery-related contact (WMS, Late Shipment, Undelivered, DNR, Stuck Order, "
            "Driver Escalations, Cancel – Shipping Delay, Customs, Other – Delivery Related).",
            "COUNT(delivery-related contact) / COUNT(units)", False))

# ---------------------------------------------------------------- unavailable metrics
UNAVAILABLE_METRICS: dict[str, str] = {
    "On-Time / Late Shipment Rate": "No planned (expected) ship date exists in the dataset, so shipment "
        "punctuality cannot be measured directly. 'Promise Fit (EAD ≤ PDD)' is provided as the closest proxy.",
    "X07 scan metrics": "The documentation says 'DELETE IT' and no X07 column exists in the file.",
    "Revenue, cost, profit, cost savings": "No financial variables exist in the dataset.",
    "Exact fulfillment shipment identifiers": "fulfillment_shipment_id was exported in scientific notation "
        "(e.g. 2.34043E+14) and lost its precision; units are identified by their full attribute set instead.",
    "Year-over-Year (YoY)": "The dataset covers a single year (2024); YoY comparisons display an "
        "'insufficient history' message.",
    "Postal-code coordinates / point maps": "No coordinates are provided and paid geocoding is not allowed; "
        "postal codes are analysed via postal areas (prefixes), tables and treemaps; maps are country level.",
    "Source c2d / c2p columns as-is": "The provided c2d/c2p are only filled for promise windows of 1-8 days. "
        "Speed metrics are recomputed from dates for every valid unit; 1,179 delivered units with atypical promise "
        "windows (mostly ~130-199 days) raise average C2D by ~0.06 days (median unchanged). Use the filter "
        "'Atypical promise window (C2P > 8 days) = No' to reproduce the source population.",
    "Time-of-day speed metrics (hours)": "All dates are day-level; every X2X metric is in calendar days.",
}


# ---------------------------------------------------------------- dimensions
@dataclass(frozen=True)
class Dimension:
    key: str
    label: str
    sql: str
    kind: Literal["categorical", "temporal", "list", "boolean"] = "categorical"
    high_cardinality: bool = False
    order_sql: str | None = None


DIMENSIONS: dict[str, Dimension] = {d.key: d for d in [
    Dimension("country", "Country", "country"),
    Dimension("country_name", "Country name", "country_name"),
    Dimension("carrier", "Carrier", "carrier"),
    Dimension("warehouse_type", "Warehouse type", "warehouse_type"),
    Dimension("network_type", "Network type", "network_type"),
    Dimension("origin_node", "Origin node", "origin_node", high_cardinality=True),
    Dimension("postal_area", "Postal area (prefix)", "postal_area", high_cardinality=True),
    Dimension("dest_postal_code", "Destination postal code", "dest_postal_code", high_cardinality=True),
    Dimension("sd_flag", "Scheduled / Unscheduled", "sd_flag"),
    Dimension("volume_type", "Volume type", "volume_type", order_sql="min(volume_type_rank)"),
    Dimension("dea_status", "DEA status", "dea_status"),
    Dimension("dea_miss_reason", "DEA miss reason", "coalesce(dea_miss_reason, '(not a miss)')"),
    Dimension("is_rescheduled", "Rescheduled", "CASE WHEN is_rescheduled THEN 'Rescheduled' ELSE 'Not rescheduled' END", "boolean"),
    Dimension("reschedules", "Number of reschedules", "CAST(reschedules AS VARCHAR)", order_sql="min(reschedules)"),
    Dimension("x41_scan", "X41 scan", "CASE WHEN x41_scan THEN 'X41 = Y' ELSE 'X41 = N' END", "boolean"),
    Dimension("x42_scan", "X42 scan", "CASE WHEN x42_scan THEN 'X42 = Y' ELSE 'X42 = N' END", "boolean"),
    Dimension("is_delivered", "Delivered", "CASE WHEN is_delivered THEN 'Delivered' ELSE 'Not delivered' END", "boolean"),
    Dimension("has_contact", "Has contact", "CASE WHEN has_contact THEN 'With contact' ELSE 'No contact' END", "boolean"),
    Dimension("has_concession", "Has concession", "CASE WHEN has_concession THEN 'Conceded' ELSE 'Not conceded' END", "boolean"),
    Dimension("packages", "Packages per unit", "CAST(packages AS VARCHAR)", order_sql="min(packages)"),
    Dimension("delay_bucket", "Delivery delay bucket",
              "CASE WHEN delivery_delay_days IS NULL THEN 'Not delivered' WHEN delivery_delay_days < 0 THEN 'Early' "
              "WHEN delivery_delay_days = 0 THEN 'On PDD' WHEN delivery_delay_days <= 2 THEN '1-2 days late' "
              "WHEN delivery_delay_days <= 5 THEN '3-5 days late' ELSE '6+ days late' END",
              order_sql="min(coalesce(delivery_delay_days, 999))"),
    Dimension("contact_reason", "Contact reason", "contact_reason", "list"),
    Dimension("concession_reason", "Concession reason", "concession_reason", "list"),
]}

#: Date perspectives. PDD (external_pdd) is the main timeline per documentation.
DATE_DIMENSIONS: dict[str, tuple[str, str]] = {
    "pdd": ("Promised Delivery Date (PDD)", "pdd"),
    "order_date": ("Order Date", "order_date"),
    "ship_date": ("Ship Date", "ship_date"),
    "delivery_date": ("Actual Delivery Date", "delivery_date"),
    "ead": ("Estimated Arrival Date (EAD)", "ead"),
}
GRANULARITIES: dict[str, str] = {"day": "Daily", "week": "Weekly", "month": "Monthly",
                                 "quarter": "Quarterly", "year": "Yearly"}


#: Numeric measures (one value per unit) usable with any aggregation via ``stat:<column>:<agg>`` keys.
MEASURES: dict[str, tuple[str, str]] = {
    "c2d_days": ("C2D (days)", "days"), "c2p_days": ("C2P (days)", "days"), "c2s_days": ("C2S (days)", "days"),
    "s2d_days": ("S2D (days)", "days"), "c2slam_days": ("Click-to-SLAM (days)", "days"),
    "s2p_days": ("Ship-to-Promise (days)", "days"), "delivery_delay_days": ("Delivery delay vs PDD (days)", "days"),
    "delay_vs_latest_pdd_days": ("Delay vs latest PDD (days)", "days"), "ead_error_days": ("Delivery − EAD (days)", "days"),
    "packages": ("Packages per unit", "ratio"), "reschedules": ("Reschedules per unit", "ratio"),
    "contacts_total": ("Contacts per unit", "ratio"),
}
AGGREGATIONS: dict[str, tuple[str, str]] = {
    "mean": ("Mean", "AVG({c})"), "median": ("Median", "MEDIAN({c})"), "min": ("Min", "MIN({c})"),
    "max": ("Max", "MAX({c})"), "std": ("Std dev", "STDDEV_SAMP({c})"), "p90": ("P90", "QUANTILE_CONT({c}, 0.9)"),
    "p95": ("P95", "QUANTILE_CONT({c}, 0.95)"), "sum": ("Sum", "SUM({c})"),
}


def stat_key(column: str, agg: str) -> str:
    return f"stat:{column}:{agg}"


def metric(key: str) -> Metric:
    """Look up a metric. Supports dynamic ``stat:<measure>:<aggregation>`` keys."""
    if key in METRICS:
        return METRICS[key]
    if key.startswith("stat:"):
        try:
            _, col, agg = key.split(":")
            label, unit = MEASURES[col]
            agg_label, tmpl = AGGREGATIONS[agg]
        except (ValueError, KeyError):
            raise KeyError(f"Invalid measure key '{key}'. Measures: {', '.join(MEASURES)}; "
                           f"aggregations: {', '.join(AGGREGATIONS)}") from None
        return Metric(key, f"{label} – {agg_label}", "Measure", tmpl.format(c=col),
                      "count" if agg == "sum" and unit != "days" else unit,
                      f"{agg_label} of {label} over units with a valid value.", tmpl.format(c=col),
                      None if col == "s2p_days" else False, measure_column=col, additive=agg == "sum")
    raise KeyError(f"Unknown metric '{key}'. Available: {', '.join(METRICS)} or stat:<measure>:<aggregation>")


def metric_options(category: str | None = None) -> list[str]:
    return [k for k, m in METRICS.items() if category is None or m.category == category]


def format_value(value, unit: Unit, *, digits: int | None = None) -> str:
    """Consistent number formatting across the app."""
    if value is None or (isinstance(value, float) and value != value):
        return "–"
    if unit == "pct":
        return f"{value * 100:.{1 if digits is None else digits}f}%"
    if unit == "days":
        return f"{value:.{2 if digits is None else digits}f} d"
    if unit == "ratio":
        d = digits if digits is not None else (4 if abs(value) < 1 else 3)
        return f"{value:.{d}f}"
    if abs(value) >= 1e6:
        return f"{value / 1e6:.2f}M"
    if abs(value) >= 1e4:
        return f"{value / 1e3:.1f}K"
    return f"{value:,.0f}"


def plotly_format(unit: Unit) -> str:
    return {"pct": ".1%", "days": ".2f", "ratio": ".4f", "count": ",.0f"}[unit]
