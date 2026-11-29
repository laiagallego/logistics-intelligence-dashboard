from __future__ import annotations

from datetime import date

import pytest

from src.filters import default_filters
from src.time_analysis import compare, resolve_periods

DMIN, DMAX = date(2024, 1, 1), date(2024, 12, 31)


def test_mom_incomplete_month_uses_same_days():
    p = resolve_periods("mom", date(2024, 11, 22), data_min=DMIN, data_max=DMAX)
    assert p.current == (date(2024, 11, 1), date(2024, 11, 22))
    assert p.previous == (date(2024, 10, 1), date(2024, 10, 22))
    assert any("incomplete" in n for n in p.notes)


def test_mom_end_of_month_clamped():
    p = resolve_periods("mom", date(2024, 3, 31), data_min=DMIN, data_max=DMAX)
    assert p.previous == (date(2024, 2, 1), date(2024, 2, 29))


def test_qoq_and_wow():
    p = resolve_periods("qoq", date(2024, 6, 30), data_min=DMIN, data_max=DMAX)
    assert p.current == (date(2024, 4, 1), date(2024, 6, 30)) and p.previous[0] == date(2024, 1, 1)
    w = resolve_periods("wow", date(2024, 5, 15), data_min=DMIN, data_max=DMAX)  # Wednesday
    assert w.current == (date(2024, 5, 13), date(2024, 5, 15))
    assert w.previous == (date(2024, 5, 6), date(2024, 5, 8))


def test_yoy_unavailable_single_year():
    p = resolve_periods("ytd", date(2024, 11, 14), data_min=DMIN, data_max=DMAX)
    assert not p.available and any("history" in n for n in p.notes)


def test_rolling_and_dod():
    p = resolve_periods("rolling_30", date(2024, 6, 30), data_min=DMIN, data_max=DMAX)
    assert (p.current[1] - p.current[0]).days == 29 and p.previous[1] == date(2024, 5, 31)
    d = resolve_periods("dod", date(2024, 6, 30), data_min=DMIN, data_max=DMAX)
    assert d.previous == (date(2024, 6, 29), date(2024, 6, 29))


def test_custom_requires_periods():
    with pytest.raises(ValueError):
        resolve_periods("custom", date(2024, 6, 30), data_min=DMIN, data_max=DMAX)


def test_compare_pp_and_direction():
    res = compare(["dea", "cpu", "shipments"], default_filters(), "custom",
                  current=(date(2024, 4, 1), date(2024, 6, 30)), previous=(date(2024, 1, 1), date(2024, 3, 31)))
    rows = {r["metric"]: r for r in res["rows"]}
    dea = rows["dea"]
    assert abs(dea["pp_change"] - (dea["current"] - dea["previous"]) * 100) < 1e-9
    assert dea["direction"] in ("better", "worse")
    cpu = rows["cpu"]
    if cpu["abs_change"] > 0:
        assert cpu["direction"] == "worse"  # higher CPU is worse
    assert rows["shipments"]["direction"] in ("up", "down", "neutral")  # counts have no good/bad direction
