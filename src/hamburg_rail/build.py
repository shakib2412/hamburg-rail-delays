"""Build the DuckDB warehouse: load seeds, then run the SQL files in sql/staging and sql/marts."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

from hamburg_rail.config import REPO_ROOT, Settings

log = logging.getLogger(__name__)

SQL_DIR = REPO_ROOT / "sql"
BUILD_LAYERS = ("staging", "marts")


def sql_files(layer: str) -> list[Path]:
    """SQL files of one layer, in name order (the number prefix sets the order)."""
    return sorted((SQL_DIR / layer).glob("*.sql"))


def set_variables(con: duckdb.DuckDBPyConnection, settings: Settings) -> None:
    """Expose settings to SQL through getvariable(), so SQL files need no string formatting."""
    interim = settings.interim_dir.as_posix()
    variables = {
        "stops_glob": f"{interim}/stops_*.parquet",
        "candidates_glob": f"{interim}/candidates_*.parquet",
        "period_start": settings.period_start.isoformat(),
        "period_end": settings.period_end.isoformat(),
        "on_time_threshold_min": settings.on_time_threshold_min,
        "min_stops_for_ranking": settings.min_stops_for_ranking,
        "extreme_delay_min": settings.extreme_delay_min,
        "negative_delay_min": settings.negative_delay_min,
        "missing_hour_share": settings.missing_hour_share,
        "missing_hour_min_median_stops": settings.missing_hour_min_median_stops,
        "expected_months": settings.months,
    }
    for name, value in variables.items():
        con.execute(f"SET VARIABLE {name} = $value", {"value": value})


def load_seeds(con: duckdb.DuckDBPyConnection, settings: Settings) -> None:
    """Load the reviewed CSV files from config/ as seed tables, with explicit types."""
    con.execute(
        "CREATE OR REPLACE TABLE seed_station AS SELECT * FROM read_csv(?, header = true, "
        "columns = {'eva': 'VARCHAR', 'station_id': 'VARCHAR', 'station_name': 'VARCHAR', "
        "'include': 'BOOLEAN', 'note': 'VARCHAR'})",
        [settings.stations_csv.as_posix()],
    )
    con.execute(
        "CREATE OR REPLACE TABLE seed_train_type AS SELECT * FROM read_csv(?, header = true, "
        "columns = {'train_type': 'VARCHAR', 'train_category': 'VARCHAR', "
        "'is_rail': 'BOOLEAN', 'description': 'VARCHAR'})",
        [settings.train_types_csv.as_posix()],
    )
    con.execute(
        "CREATE OR REPLACE TABLE seed_holiday AS SELECT * FROM read_csv(?, header = true, "
        "columns = {'holiday_date': 'DATE', 'holiday_name': 'VARCHAR'})",
        [settings.holidays_csv.as_posix()],
    )
    con.execute(
        "CREATE OR REPLACE TABLE seed_source_missing_hours AS SELECT * FROM read_csv(?, "
        "header = true, columns = {'year_month': 'VARCHAR', 'missing_hours': 'INTEGER', "
        "'note': 'VARCHAR'})",
        [settings.source_missing_hours_csv.as_posix()],
    )


def run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    log.info("running %s", path.relative_to(REPO_ROOT).as_posix())
    con.execute(path.read_text(encoding="utf-8"))


def connect(settings: Settings, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    settings.warehouse.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(settings.warehouse.as_posix(), read_only=read_only)
    set_variables(con, settings)
    return con


def run_build(settings: Settings) -> None:
    """Rebuild every table from the ingested Parquet files. Safe to run again."""
    if not list(settings.interim_dir.glob("stops_*.parquet")):
        raise FileNotFoundError(f"No ingested files in {settings.interim_dir}. Run ingest first.")
    with connect(settings) as con:
        load_seeds(con, settings)
        for layer in BUILD_LAYERS:
            for path in sql_files(layer):
                run_sql_file(con, path)
        facts = con.execute("SELECT count(*) FROM fact_train_stop").fetchone()[0]
        log.info("build done: fact_train_stop has %s rows", f"{facts:,}")
