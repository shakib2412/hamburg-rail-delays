"""Transformations and metric rules in sql/marts, tested on tiny hand-made rows."""

from __future__ import annotations

from datetime import datetime

from conftest import ALTONA, HBF_MAINLINE, HBF_SBAHN, stop

T = datetime(2026, 1, 5, 8, 0)


def at(minutes: int) -> datetime:
    return T.replace(minute=minutes)


def fact(con, stop_id: str) -> dict:
    cur = con.execute("SELECT * FROM fact_train_stop WHERE stop_id = ?", [stop_id])
    names = [d[0] for d in cur.description]
    return dict(zip(names, cur.fetchone(), strict=True))


def test_arrival_delay_uses_arrival_not_source_delay(build) -> None:
    # Source delay_in_min uses departure first; DB punctuality is measured on arrival.
    con = build([stop(arrival_change_time=at(4), departure_change_time=at(9), delay_in_min=8)])
    row = fact(con, "stop-1")
    assert row["arrival_delay_min"] == 4
    assert row["departure_delay_min"] == 8
    assert row["is_on_time"] is True


def test_on_time_threshold_is_below_six_minutes(build) -> None:
    con = build(
        [
            stop(id="five", arrival_change_time=at(5)),
            stop(id="six", arrival_change_time=at(6)),
        ]
    )
    assert fact(con, "five")["is_on_time"] is True
    assert fact(con, "six")["is_on_time"] is False


def test_cancellation_flags(build) -> None:
    con = build(
        [
            stop(id="both", arrival_is_canceled=True, departure_is_canceled=True),
            stop(id="dep_only", departure_is_canceled=True),
            stop(
                id="first_stop",
                arrival_planned_time=None,
                arrival_change_time=None,
                departure_is_canceled=True,
            ),
        ]
    )
    both, dep_only, first = fact(con, "both"), fact(con, "dep_only"), fact(con, "first_stop")
    assert both["is_cancelled"] and both["is_fully_cancelled"]
    assert dep_only["is_cancelled"] and not dep_only["is_fully_cancelled"]
    assert first["is_fully_cancelled"]  # no arrival planned, departure cancelled
    # A cancelled arrival has no delay and is not in the punctuality base.
    assert both["arrival_delay_min"] is None and not both["in_punctuality_base"]
    assert dep_only["in_punctuality_base"]  # the arrival still happened


def test_bases_exclude_buses_additional_stops_and_rows_without_plan(build) -> None:
    con = build(
        [
            stop(id="train"),
            stop(id="bus", train_type="Bus", line_number="RB81"),
            stop(id="extra", is_additional_stop=True),
            stop(
                id="no_plan",
                train_type=None,
                arrival_planned_time=None,
                departure_planned_time=None,
            ),
        ]
    )
    assert fact(con, "train")["in_cancellation_base"]
    assert not fact(con, "bus")["in_cancellation_base"]
    assert fact(con, "bus")["line_id"] == "Bus RB81"
    assert not fact(con, "extra")["in_cancellation_base"]
    assert (
        con.execute("SELECT count(*) FROM fact_train_stop WHERE stop_id = 'no_plan'").fetchone()[0]
        == 0
    )


def test_line_id_rules(build) -> None:
    con = build(
        [
            stop(id="num_only", line_number="3"),
            stop(id="lower", train_type="RE", line_number="re6x"),
            stop(id="ice", train_type="ice", line_number=None),
            stop(id="empty", train_type="IC", line_number=""),
        ]
    )
    assert fact(con, "num_only")["line_id"] == "S3"
    assert fact(con, "lower")["line_id"] == "RE6X"
    assert fact(con, "ice")["line_id"] == "ICE"  # case fixed via config/train_types.csv
    assert fact(con, "ice")["train_category"] == "Long-distance"
    assert fact(con, "empty")["line_id"] == "IC"


def test_two_eva_numbers_map_to_one_station(build) -> None:
    con = build(
        [stop(id="a", eva=HBF_MAINLINE), stop(id="b", eva=HBF_SBAHN), stop(id="c", eva=ALTONA)]
    )
    rows = con.execute(
        "SELECT station_id, count(*) FROM fact_train_stop GROUP BY 1 ORDER BY 1"
    ).fetchall()
    assert rows == [("altona", 1), ("hbf", 2)]


def test_duplicate_ids_keep_the_row_from_the_matching_month(build, settings) -> None:
    from conftest import write_month

    # The same stop appears in the December file (stale) and the January file (current).
    write_month(settings.interim_dir, "2025-12", [stop(arrival_change_time=at(30))])
    con = build([stop(arrival_change_time=at(2))])
    assert con.execute("SELECT count(*) FROM fact_train_stop").fetchone()[0] == 1
    assert fact(con, "stop-1")["arrival_delay_min"] == 2


def test_rows_outside_the_period_are_dropped(build) -> None:
    con = build(
        [
            stop(
                id="dec",
                arrival_planned_time=datetime(2025, 12, 31, 23, 50),
                departure_planned_time=datetime(2025, 12, 31, 23, 51),
            )
        ]
    )
    assert con.execute("SELECT count(*) FROM fact_train_stop").fetchone()[0] == 0


def test_daily_mart_rates_and_totals(build) -> None:
    con = build(
        [
            stop(id="on_time", arrival_change_time=at(1)),
            stop(id="late", arrival_change_time=at(20)),
            stop(id="cancelled", arrival_is_canceled=True, departure_is_canceled=True),
            stop(id="bus", train_type="Bus"),
        ]
    )
    row = con.execute(
        "SELECT planned_stops, cancelled_stops, punctuality_stops, on_time_stops, "
        "punctuality_rate, cancellation_rate, avg_arrival_delay_min "
        "FROM mart_daily_performance WHERE service_date = '2026-01-05'"
    ).fetchone()
    assert row == (3, 1, 2, 1, 0.5, 1 / 3, 10.5)
    # Every day of the period has a row, even without data.
    assert con.execute("SELECT count(*) FROM mart_daily_performance").fetchone()[0] == 31
