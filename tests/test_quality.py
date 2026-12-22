"""Every quality check, each with a small good and a small bad example."""

from __future__ import annotations

from datetime import datetime, timedelta

import duckdb
import pytest

from conftest import stop
from hamburg_rail.quality import CHECKS, QUALITY_DIR, QualityError, run_check, run_checks

CHECK_BY_ID = {c.check_id: c for c in CHECKS}


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET VARIABLE extreme_delay_min = 300")
    con.execute("SET VARIABLE negative_delay_min = -5")
    con.execute("SET VARIABLE missing_hour_share = 0.2")
    con.execute("SET VARIABLE missing_hour_min_median_stops = 30")
    return con


def failing(con: duckdb.DuckDBPyConnection, check_id: str) -> int:
    return run_check(con, CHECK_BY_ID[check_id])["failing_rows"]


def make_fact(con, rows: list[dict]) -> None:
    """A fact table with only the columns the checks need; missing values default to good."""
    defaults = {
        "stop_id": "s",
        "station_id": "hbf",
        "service_date": datetime(2026, 1, 5).date(),
        "planned_hour": 8,
        "train_type": "S",
        "train_category": "S-Bahn",
        "planned_time": datetime(2026, 1, 5, 8),
        "arrival_planned_time": datetime(2026, 1, 5, 8, 0),
        "departure_planned_time": datetime(2026, 1, 5, 8, 1),
        "arrival_actual_time": datetime(2026, 1, 5, 8, 0),
        "departure_actual_time": datetime(2026, 1, 5, 8, 1),
        "arrival_delay_min": 0,
        "in_punctuality_base": True,
        "in_cancellation_base": True,
    }
    con.execute(
        """
        CREATE OR REPLACE TABLE fact_train_stop (
            stop_id VARCHAR, station_id VARCHAR, service_date DATE, planned_hour INTEGER,
            train_type VARCHAR, train_category VARCHAR, planned_time TIMESTAMP,
            arrival_planned_time TIMESTAMP, departure_planned_time TIMESTAMP,
            arrival_actual_time TIMESTAMP, departure_actual_time TIMESTAMP,
            arrival_delay_min INTEGER, in_punctuality_base BOOLEAN, in_cancellation_base BOOLEAN
        )
        """
    )
    con.executemany(
        f"INSERT INTO fact_train_stop VALUES ({', '.join('?' * len(defaults))})",
        [list({**defaults, **r}.values()) for r in rows],
    )


@pytest.mark.parametrize(
    ("rows", "expected"),
    [([{"stop_id": "a"}, {"stop_id": "b"}], 0), ([{"stop_id": "a"}, {"stop_id": "a"}], 1)],
)
def test_duplicate_ids(con, rows, expected) -> None:
    make_fact(con, rows)
    assert failing(con, "duplicate_ids") == expected


def test_duplicate_ids_source(con) -> None:
    con.execute("CREATE TABLE stg_train_stop (id VARCHAR, planned_time TIMESTAMP)")
    con.execute("INSERT INTO stg_train_stop VALUES ('a', '2026-01-05'), ('b', '2026-01-05')")
    assert failing(con, "duplicate_ids_source") == 0
    con.execute("INSERT INTO stg_train_stop VALUES ('a', TIMESTAMP '2026-01-05')")
    assert failing(con, "duplicate_ids_source") == 1


@pytest.mark.parametrize(
    ("override", "expected"),
    [({}, 0), ({"station_id": None}, 1), ({"train_type": None}, 1), ({"service_date": None}, 1)],
)
def test_missing_required_fields(con, override, expected) -> None:
    make_fact(con, [override])
    assert failing(con, "missing_required_fields") == expected


def test_rows_without_plan(con) -> None:
    con.execute("CREATE TABLE stg_train_stop (id VARCHAR, planned_time TIMESTAMP)")
    con.execute("INSERT INTO stg_train_stop VALUES ('a', TIMESTAMP '2026-01-05 08:00')")
    assert failing(con, "rows_without_plan") == 0
    con.execute("INSERT INTO stg_train_stop VALUES ('b', NULL)")
    assert failing(con, "rows_without_plan") == 1


def test_unknown_stations(con) -> None:
    con.execute("CREATE TABLE seed_station AS SELECT '08002549' AS eva, TRUE AS include")
    con.execute(
        "CREATE TABLE stg_station_candidate AS "
        "SELECT '08002549' AS eva, 'Hamburg Hbf' AS xml_station_name"
    )
    assert failing(con, "unknown_stations") == 0
    con.execute("INSERT INTO stg_station_candidate VALUES ('08000001', 'Hamburg Neu')")
    result = run_check(con, CHECK_BY_ID["unknown_stations"])
    assert result["failing_rows"] == 1 and "Hamburg Neu" in result["details"]
    assert result["status"] == "warn"


def test_unknown_train_types(con) -> None:
    make_fact(con, [{}])
    assert failing(con, "unknown_train_types") == 0
    make_fact(con, [{}, {"stop_id": "x", "train_type": "ZZZ", "train_category": "Other"}])
    assert failing(con, "unknown_train_types") == 1


def test_impossible_time_order(con) -> None:
    make_fact(con, [{}])
    assert failing(con, "impossible_time_order") == 0
    make_fact(con, [{"departure_actual_time": datetime(2026, 1, 5, 7, 55)}])
    assert failing(con, "impossible_time_order") == 1


@pytest.mark.parametrize(
    ("delay", "extreme", "negative"),
    [(0, 0, 0), (300, 0, 0), (301, 1, 0), (-5, 0, 0), (-6, 0, 1)],
)
def test_extreme_and_negative_delays(con, delay, extreme, negative) -> None:
    make_fact(con, [{"arrival_delay_min": delay}])
    assert failing(con, "extreme_delays") == extreme
    assert failing(con, "negative_delays") == negative


def build_hours(con, start: str, end: str, hours: dict[datetime, int]) -> None:
    """Fact rows: the given number of stops at each given local hour; prepare missing hours."""
    con.execute(f"SET VARIABLE period_start = '{start}'")
    con.execute(f"SET VARIABLE period_end = '{end}'")
    rows = [{"stop_id": f"{h}-{i}", "planned_time": h} for h, n in hours.items() for i in range(n)]
    make_fact(con, rows)
    con.execute((QUALITY_DIR / "00_quality_missing_hours.sql").read_text(encoding="utf-8"))


def test_missing_hours_flags_a_quiet_hour(con) -> None:
    mondays = [datetime(2026, 1, 5, 8) + timedelta(weeks=w) for w in range(4)]
    build_hours(con, "2026-01-01", "2026-02-01", {m: 100 for m in mondays})
    assert failing(con, "missing_hours") == 0

    build_hours(con, "2026-01-01", "2026-02-01", {**{m: 100 for m in mondays[:3]}, mondays[3]: 5})
    assert failing(con, "missing_hours") == 1
    flagged = con.execute("SELECT local_hour FROM quality_missing_hours").fetchall()
    assert flagged == [(mondays[3],)]


def test_missing_hours_ignores_the_hour_skipped_by_daylight_saving(con) -> None:
    # 02:00 does not exist on 2026-03-29 (clocks jump from 02:00 to 03:00).
    # If it were expected, its zero stops would be flagged against the other Sundays.
    sundays = [datetime(2026, 3, d, 2) for d in (1, 8, 15, 22)]
    build_hours(con, "2026-03-01", "2026-04-01", {s: 100 for s in sundays})
    assert failing(con, "missing_hours") == 0


def test_missing_days(con) -> None:
    con.execute("CREATE TABLE mart_daily_performance (service_date DATE, planned_stops INTEGER)")
    con.execute("INSERT INTO mart_daily_performance VALUES ('2026-01-01', 10), ('2026-01-02', 7)")
    assert failing(con, "missing_days") == 0
    con.execute("INSERT INTO mart_daily_performance VALUES (DATE '2026-01-03', 0)")
    assert failing(con, "missing_days") == 1


def test_month_coverage(con) -> None:
    con.execute("SET VARIABLE expected_months = ['2026-01', '2026-02']")
    con.execute("CREATE TABLE stg_train_stop AS SELECT '2026-01' AS source_month")
    assert failing(con, "month_coverage") == 1
    con.execute("INSERT INTO stg_train_stop VALUES ('2026-02')")
    assert failing(con, "month_coverage") == 0


def test_mart_totals_on_a_real_build_and_after_tampering(build) -> None:
    con = build([stop(id="a"), stop(id="b", arrival_is_canceled=True, departure_is_canceled=True)])
    assert failing(con, "mart_totals") == 0
    con.execute("UPDATE mart_station_performance SET planned_stops = planned_stops + 1")
    assert failing(con, "mart_totals") == 1


def test_run_checks_stores_results_and_errors_stop_the_pipeline(build, settings) -> None:
    from hamburg_rail.quality import run_quality

    con = build([stop()])  # one stop in a 31-day month: missing_days must fail
    results = {r["check_id"]: r for r in run_checks(con)}
    con.close()
    assert results["missing_days"]["status"] == "fail"
    assert results["duplicate_ids"]["status"] == "pass"
    with pytest.raises(QualityError, match="missing_days"):
        run_quality(settings)
