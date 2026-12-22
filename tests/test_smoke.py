"""Smoke tests: the package imports and the core tools are installed."""

import duckdb

import hamburg_rail


def test_package_has_version() -> None:
    assert hamburg_rail.__version__ == "0.1.0"


def test_duckdb_runs_sql() -> None:
    with duckdb.connect() as con:
        result = con.execute("SELECT 6 - 1 AS delay").fetchall()
    assert result == [(5,)]
