from __future__ import annotations

from datetime import date

from src import metrics as M
from src.filters import active_filters, build_where, default_filters, normalise, with_changes

ALL = default_filters()


def test_empty_filters():
    where, params = build_where(ALL)
    assert where == "TRUE" and params == []


def test_combined_filters_and_params():
    f = with_changes(ALL, country=["DE", "AT"], carrier=["SEMRE"], is_rescheduled=True, months=[3],
                     date_from="2024-03-01", date_to="2024-03-31")
    where, params = build_where(f)
    assert "list_contains" in where and "is_rescheduled = ?" in where and "pdd >= ?" in where
    assert date(2024, 3, 1) in params and ["AT", "DE"] in params
    n = M.kpis(["shipments"], f)["shipments"]
    assert n > 0
    assert n < M.kpis(["shipments"], with_changes(ALL, country=["DE", "AT"]))["shipments"]


def test_injection_is_parameterised():
    f = with_changes(ALL, country=["DE'); DROP TABLE shipments; --"])
    assert M.kpis(["shipments"], f)["shipments"] == 0
    assert M.kpis(["shipments"], ALL)["shipments"] == 955_828


def test_dependent_values():
    assert M.distinct_values("carrier", with_changes(ALL, country=["ES"])) == ["ANNAES"]
    codes = M.distinct_values("dest_postal_code", with_changes(ALL, country=["ES"]), search="080", limit=10)
    assert codes and all("080" in c for c in codes)


def test_reason_filters():
    n = M.kpis(["shipments", "contacts"], with_changes(ALL, contact_reason=["DNR"]))
    assert 0 < n["shipments"] < 2000


def test_date_dimension_switch():
    f = with_changes(ALL, date_dim="order_date", date_from="2024-07-16", date_to="2024-07-16")
    assert M.kpis(["shipments"], f)["shipments"] > 10_000  # Prime-day like peak on order date


def test_empty_selection_and_invalid_range():
    f = with_changes(ALL, date_from="2030-01-01", date_to="2030-12-31")
    assert M.kpis(["shipments"], f)["shipments"] == 0
    swapped = normalise({"date_from": "2024-05-01", "date_to": "2024-04-01"})
    assert swapped["date_from"] < swapped["date_to"]


def test_unknown_keys_ignored_and_summary():
    f = normalise({"country": ["DE"], "evil": "x", "is_delivered": False})
    assert "evil" not in f
    s = active_filters(f)
    assert s["Country"] == "DE" and s["Delivered"] == "No"
