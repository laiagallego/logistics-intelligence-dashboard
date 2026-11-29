"""KPI validation: semantic-layer results vs independent SQL on the RAW csv."""
from __future__ import annotations

import math

import pytest

from src import metrics as M
from src.filters import default_filters, with_changes

ALL = default_filters()


def close(a, b, tol=1e-9):
    return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)


@pytest.fixture(scope="module")
def k():
    return M.kpis(["shipments", "orders", "packages", "mbf", "dea", "dea_miss_rate", "cpu", "contacts", "kpu",
                   "dnr_rate", "c2d_avg", "c2d_median", "c2p_avg", "s2d_avg", "reschedule_rate", "avg_reschedules",
                   "on_time_delivery_rate", "scheduled_rate", "x41_rate", "x42_rate"], ALL)


def test_volume(k, raw_con):
    assert k["shipments"] == raw_con.execute("SELECT COUNT(*) FROM ship").fetchone()[0]
    assert k["orders"] == raw_con.execute("SELECT COUNT(DISTINCT order_id) FROM raw").fetchone()[0]
    pk = raw_con.execute("SELECT SUM(try_cast(packages AS INT)) FROM ship").fetchone()[0]
    assert k["packages"] == pk
    assert close(k["mbf"], pk / k["shipments"])
    # naive raw-row sum would double count — guard that the fan-out is real
    naive = raw_con.execute("SELECT SUM(try_cast(packages AS INT)) FROM raw").fetchone()[0]
    assert naive > pk


def test_dea(k, raw_con):
    y, n = raw_con.execute("SELECT COUNT(*) FILTER (WHERE dea_success='Y'), COUNT(*) FILTER (WHERE dea_success='N') FROM ship").fetchone()
    assert close(k["dea"], y / (y + n))
    assert close(k["dea_miss_rate"], n / (y + n))
    assert close(k["dea"] + k["dea_miss_rate"], 1)


def test_cpu_kpu_dnr(k, raw_con):
    contacts = raw_con.execute("SELECT SUM(n) FROM contact_rec").fetchone()[0]
    units = k["shipments"]
    assert k["contacts"] == contacts
    assert close(k["cpu"], contacts / units)
    conceded = raw_con.execute(f"SELECT COUNT(*) FROM (SELECT DISTINCT * EXCLUDE (concession_bucket_l1) FROM conc_rec)").fetchone()[0]
    assert close(k["kpu"], conceded / units)
    dnr = raw_con.execute("""
        SELECT COUNT(*) FROM ship s WHERE actual_delivery_day IS NOT NULL AND (
          EXISTS (SELECT 1 FROM contact_rec c WHERE c.contact_cs_bucket='DNR' AND c.order_id=s.order_id AND c.fulfillment_shipment_id=s.fulfillment_shipment_id
                  AND c.carrier IS NOT DISTINCT FROM s.carrier AND c.ship_day IS NOT DISTINCT FROM s.ship_day AND c.actual_delivery_day IS NOT DISTINCT FROM s.actual_delivery_day
                  AND c.packages=s.packages AND c.clockstop IS NOT DISTINCT FROM s.clockstop AND c.last_pdd_made IS NOT DISTINCT FROM s.last_pdd_made
                  AND c.origin_node=s.origin_node AND c.number_of_reschedules=s.number_of_reschedules AND c.external_pdd=s.external_pdd
                  AND c.dea_success IS NOT DISTINCT FROM s.dea_success AND c.c2d IS NOT DISTINCT FROM s.c2d AND c.volume_type=s.volume_type)
          OR EXISTS (SELECT 1 FROM conc_rec c WHERE c.concession_bucket_l1='Delivered Not Received' AND c.order_id=s.order_id AND c.fulfillment_shipment_id=s.fulfillment_shipment_id
                  AND c.carrier IS NOT DISTINCT FROM s.carrier AND c.ship_day IS NOT DISTINCT FROM s.ship_day AND c.actual_delivery_day IS NOT DISTINCT FROM s.actual_delivery_day
                  AND c.packages=s.packages AND c.clockstop IS NOT DISTINCT FROM s.clockstop AND c.last_pdd_made IS NOT DISTINCT FROM s.last_pdd_made
                  AND c.origin_node=s.origin_node AND c.number_of_reschedules=s.number_of_reschedules AND c.external_pdd=s.external_pdd
                  AND c.dea_success IS NOT DISTINCT FROM s.dea_success AND c.c2d IS NOT DISTINCT FROM s.c2d AND c.volume_type=s.volume_type))
    """).fetchone()[0]
    delivered = raw_con.execute("SELECT COUNT(*) FROM ship WHERE actual_delivery_day IS NOT NULL").fetchone()[0]
    assert abs(k["dnr_rate"] - dnr / delivered) < 2e-5  # tolerance for DQ-nulled impossible delivery dates


def test_speed_matches_source_columns(k, raw_con):
    # The source c2d/c2p are only populated for promise windows of 1-8 days; compare on that population.
    src_c2d = raw_con.execute("SELECT AVG(try_cast(c2d AS DOUBLE)) FROM ship WHERE try_cast(c2d AS DOUBLE) >= 0").fetchone()[0]
    std = M.kpis(["c2d_avg", "c2d_median"], with_changes(ALL, long_promise=False))
    assert abs(std["c2d_avg"] - src_c2d) < 0.01  # 82 standard-window units also lack a source value
    assert std["c2d_median"] == k["c2d_median"]  # median unaffected by the atypical units
    assert 0 < k["c2d_avg"] - std["c2d_avg"] < 0.1
    s2d = raw_con.execute("""SELECT AVG(d) FROM (SELECT try_cast(actual_delivery_day AS DATE) - try_cast(ship_day AS DATE) d FROM ship) WHERE d >= 0""").fetchone()[0]
    assert abs(k["s2d_avg"] - s2d) < 0.01


def test_rescheduling_and_scans(k, raw_con):
    r = raw_con.execute("""SELECT AVG((try_cast(number_of_reschedules AS DOUBLE) > 0)::INT), AVG(try_cast(number_of_reschedules AS DOUBLE)),
                                  AVG((scan_X41='Y')::INT), AVG((scan_X42='Y')::INT), AVG((sd_flag='Scheduled')::INT) FROM ship""").fetchone()
    assert close(k["reschedule_rate"], r[0], 1e-9)
    assert close(k["avg_reschedules"], r[1], 1e-9)
    assert close(k["x41_rate"], r[2]) and close(k["x42_rate"], r[3]) and close(k["scheduled_rate"], r[4])


def test_grouped_sums_equal_total():
    g = M.grouped(["shipments", "contacts", "packages"], ALL, ["carrier"])
    tot = M.kpis(["shipments", "contacts", "packages"], ALL)
    assert g["shipments"].sum() == tot["shipments"]
    assert g["contacts"].sum() == tot["contacts"]
    assert g["packages"].sum() == tot["packages"]


def test_filtered_kpi_equals_manual_subset(raw_con):
    f = with_changes(ALL, country=["ES"], date_from="2024-03-01", date_to="2024-03-31")
    v = M.kpis(["shipments", "dea"], f)
    y, n, tot = raw_con.execute("""SELECT COUNT(*) FILTER (WHERE dea_success='Y'), COUNT(*) FILTER (WHERE dea_success='N'), COUNT(*)
                                   FROM ship WHERE country='ES' AND try_cast(external_pdd AS DATE) BETWEEN '2024-03-01' AND '2024-03-31'""").fetchone()
    assert v["shipments"] == tot
    assert close(v["dea"], y / (y + n))


def test_contact_reason_breakdown_consistent():
    p = M.reason_pareto("contact", ALL)
    assert p["value"].sum() == M.kpis(["contacts"], ALL)["contacts"]
    assert abs(p["cumulative_share"].iloc[-1] - 1) < 1e-9


def test_dynamic_stat_metric():
    v = M.kpis(["stat:c2d_days:median", "c2d_median", "stat:c2d_days:mean", "c2d_avg"], ALL)
    assert v["stat:c2d_days:median"] == v["c2d_median"]
    assert close(v["stat:c2d_days:mean"], v["c2d_avg"])
