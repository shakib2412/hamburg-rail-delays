"""Bad input on purpose: missing files, empty months, nulls and unpublished months."""

from __future__ import annotations

import dataclasses
import urllib.error

import duckdb
import pytest

from conftest import stop, write_month
from hamburg_rail import ask, ingest
from hamburg_rail.build import run_build
from hamburg_rail.quality import QualityError, run_quality


def test_missing_month_file_stops_the_pipeline(settings):
    two_months = dataclasses.replace(settings, last_month="2026-02")
    write_month(two_months.interim_dir, "2026-01", [stop()])
    run_build(two_months)
    with pytest.raises(QualityError, match="month_coverage"):
        run_quality(two_months)


def test_no_ingested_files_gives_a_clear_error(settings):
    with pytest.raises(FileNotFoundError, match="Run ingest first"):
        run_build(settings)


def test_empty_month_stops_the_pipeline(settings):
    two_months = dataclasses.replace(settings, last_month="2026-02")
    write_month(two_months.interim_dir, "2026-01", [stop()])
    write_month(two_months.interim_dir, "2026-02", [])
    run_build(two_months)
    with pytest.raises(QualityError, match="month_coverage"):
        run_quality(two_months)


def test_null_train_type_does_not_stop_the_pipeline(build):
    con = build([stop(), stop(id="stop-2", train_type=None)])
    row = con.execute(
        "SELECT train_type, in_cancellation_base FROM fact_train_stop WHERE stop_id = 'stop-2'"
    ).fetchone()
    assert row == ("UNKNOWN", False)


def test_null_flags_count_as_false(build):
    con = build(
        [stop(arrival_is_canceled=None, departure_is_canceled=None, is_additional_stop=None)]
    )
    row = con.execute(
        "SELECT is_cancelled, in_punctuality_base, is_on_time FROM fact_train_stop"
    ).fetchone()
    assert row == (False, True, True)


def test_source_month_with_zero_rows_is_logged_not_crashed(settings, monkeypatch):
    monkeypatch.setattr(
        ingest,
        "ingest_month",
        lambda s, month, evas: ingest.MonthResult(month, 0, 0, "remote", "h", 0.1),
    )
    results = ingest.run_ingest(settings)
    assert results[0].rows_read == 0


def test_unpublished_month_gives_a_clear_error(settings, tmp_path, monkeypatch):
    url = "https://example.invalid/data-{month}.parquet"
    missing = dataclasses.replace(
        settings, url_template=url, remote_retries=1, retry_wait_seconds=0
    )

    def remote_fails(*args, **kwargs):
        raise duckdb.IOException("HTTP 404")

    def not_found(url, target):
        raise urllib.error.HTTPError(url, 404, "Not Found", None, None)

    monkeypatch.setattr(ingest, "filter_month", remote_fails)
    monkeypatch.setattr(ingest, "download", not_found)
    with pytest.raises(FileNotFoundError, match="2026-01 is not published yet"):
        ingest.ingest_month(missing, "2026-01", ["08002549"])


def test_ask_db_needs_the_exported_files(tmp_path):
    with pytest.raises(FileNotFoundError, match="hamburg-rail export"):
        ask.build_ask_db(tmp_path, tmp_path / "ask.duckdb")


def test_query_with_no_rows_returns_an_empty_table(tmp_path):
    from hamburg_rail.config import REPO_ROOT

    con = ask.open_readonly(ask.build_ask_db(REPO_ROOT / "data" / "aggregates", tmp_path / "a.db"))
    result = ask.run_query(con, "SELECT * FROM dim_station WHERE station_name = 'Berlin'")
    assert result.data.empty and list(result.data.columns)
    con.close()
    assert isinstance(con, duckdb.DuckDBPyConnection)


def test_null_train_type_is_reported_as_unknown(build, settings):
    from hamburg_rail.build import connect
    from hamburg_rail.quality import run_checks

    build([stop(), stop(id="stop-2", train_type=None)]).close()
    with connect(settings) as con:
        results = {r["check_id"]: r for r in run_checks(con)}
    assert results["unknown_train_types"]["status"] == "warn"
    assert "UNKNOWN" in results["unknown_train_types"]["details"]
