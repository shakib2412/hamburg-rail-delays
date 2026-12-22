"""Shared helpers: tiny hand-made source rows and a pipeline that runs on them."""

from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from hamburg_rail.build import run_build, set_variables
from hamburg_rail.config import Settings, load_settings
from hamburg_rail.ingest import REQUIRED_COLUMNS

HBF_MAINLINE = "08002549"
HBF_SBAHN = "08098549"
ALTONA = "08002553"
HARBURG_BAVARIA = "08002593"  # excluded on purpose in config/stations.csv


def stop(**overrides: object) -> dict:
    """One source row with sensible defaults: an S-Bahn arriving on time at Hamburg Hbf."""
    row = {column: None for column in REQUIRED_COLUMNS}
    row.update(
        id="stop-1",
        eva=HBF_SBAHN,
        station_name="Hamburg Hbf",
        xml_station_name="Hamburg Hbf (S-Bahn)",
        train_type="S",
        train_number="1234",
        line_number="S1",
        train_line_ride_id="ride-1",
        train_line_station_num=5,
        arrival_planned_time=datetime(2026, 1, 5, 8, 0),
        arrival_change_time=datetime(2026, 1, 5, 8, 0),
        departure_planned_time=datetime(2026, 1, 5, 8, 1),
        departure_change_time=datetime(2026, 1, 5, 8, 1),
        arrival_is_canceled=False,
        departure_is_canceled=False,
        is_additional_stop=False,
        is_replacement_train=False,
        has_plan_record=True,
    )
    row.update(overrides)
    return row


def write_month(interim: Path, month: str, rows: list[dict]) -> None:
    """Write rows the way ingest does: stops and station candidates for one month."""
    interim.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows, columns=REQUIRED_COLUMNS)
    for col in ("delay_in_min", "train_line_station_num"):
        df[col] = df[col].astype("Int32")
    for col in REQUIRED_COLUMNS:
        if col.endswith("_time") or col == "time":
            df[col] = pd.to_datetime(df[col])
        elif df[col].dtype == object and col.startswith(
            ("arrival_is", "departure_is", "is_", "has")
        ):
            df[col] = df[col].astype("boolean")
    con = duckdb.connect()
    con.register("df", df)
    con.execute(f"COPY df TO '{(interim / f'stops_{month}.parquet').as_posix()}'")
    con.execute(
        "COPY (SELECT eva, station_name, xml_station_name, count(*) AS n_rows FROM df "
        f"GROUP BY ALL) TO '{(interim / f'candidates_{month}.parquet').as_posix()}'"
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Real config, one-month period (2026-01), all output in a temporary folder."""
    return dataclasses.replace(
        load_settings(),
        first_month="2026-01",
        last_month="2026-01",
        interim_dir=tmp_path / "interim",
        raw_dir=tmp_path / "raw",
        warehouse=tmp_path / "warehouse.duckdb",
        aggregates_dir=tmp_path / "aggregates",
    )


@pytest.fixture
def build(settings: Settings):
    """Return a function that builds the warehouse from rows and opens it."""

    def _build(rows: list[dict], month: str = "2026-01") -> duckdb.DuckDBPyConnection:
        write_month(settings.interim_dir, month, rows)
        run_build(settings)
        con = duckdb.connect(settings.warehouse.as_posix())
        set_variables(con, settings)
        return con

    return _build
