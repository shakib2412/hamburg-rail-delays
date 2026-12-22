"""Data quality checks. Errors stop the pipeline; warnings go into the report.

Each check is one SQL file in sql/quality that returns a single row with
`failing_rows` and `details`. The severity lives here, next to the list of checks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import duckdb

from hamburg_rail.build import SQL_DIR, connect
from hamburg_rail.config import Settings

log = logging.getLogger(__name__)

QUALITY_DIR = SQL_DIR / "quality"
PREPARE_FILE = "00_quality_missing_hours.sql"


class QualityError(RuntimeError):
    """At least one check with severity 'error' failed."""


@dataclass(frozen=True)
class Check:
    check_id: str
    severity: str  # "error" or "warning"
    description: str
    sql_file: str


CHECKS = [
    Check("duplicate_ids", "error", "Each stop id appears once in the fact table",
          "01_duplicate_ids.sql"),
    Check("duplicate_ids_source", "warning", "Duplicate ids in the source, resolved by dedup",
          "02_duplicate_ids_source.sql"),
    Check("missing_required_fields", "error", "Fact rows have id, station, date, hour, type",
          "03_missing_required_fields.sql"),
    Check("rows_without_plan", "warning", "Source rows without any planned time (dropped)",
          "04_rows_without_plan.sql"),
    Check("unknown_stations", "warning", "Hamburg-like stations missing from the reviewed list",
          "05_unknown_stations.sql"),
    Check("unknown_train_types", "warning", "Train types missing from config/train_types.csv",
          "06_unknown_train_types.sql"),
    Check("impossible_time_order", "warning", "Departure before arrival at the same stop",
          "07_impossible_time_order.sql"),
    Check("extreme_delays", "warning", "Very large arrival delays",
          "08_extreme_delays.sql"),
    Check("negative_delays", "warning", "Arrivals much earlier than planned",
          "09_negative_delays.sql"),
    Check("missing_hours", "warning", "Hours with far fewer stops than usual (missing data)",
          "10_missing_hours.sql"),
    Check("missing_days", "error", "Every day of the period has stops",
          "11_missing_days.sql"),
    Check("month_coverage", "error", "Every configured month was ingested",
          "12_month_coverage.sql"),
    Check("mart_totals", "error", "Marts add up to the fact table totals",
          "13_mart_totals.sql"),
]  # fmt: skip


def check_status(failing_rows: int, severity: str) -> str:
    """pass when nothing fails; otherwise fail for errors and warn for warnings."""
    if failing_rows == 0:
        return "pass"
    return "fail" if severity == "error" else "warn"


def run_check(con: duckdb.DuckDBPyConnection, check: Check) -> dict:
    sql = (QUALITY_DIR / check.sql_file).read_text(encoding="utf-8")
    failing_rows, details = con.execute(sql).fetchone()
    failing_rows = int(failing_rows or 0)
    return {
        "check_id": check.check_id,
        "severity": check.severity,
        "status": check_status(failing_rows, check.severity),
        "failing_rows": failing_rows,
        "description": check.description,
        "details": details,
    }


def run_checks(con: duckdb.DuckDBPyConnection, checks: list[Check] = CHECKS) -> list[dict]:
    """Prepare helper tables, run all checks and store the results in quality_results."""
    con.execute((QUALITY_DIR / PREPARE_FILE).read_text(encoding="utf-8"))
    results = [run_check(con, check) for check in checks]
    checked_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    con.execute(
        "CREATE OR REPLACE TABLE quality_results (check_id VARCHAR, severity VARCHAR, "
        "status VARCHAR, failing_rows BIGINT, description VARCHAR, details VARCHAR, "
        "checked_at VARCHAR)"
    )
    con.executemany(
        "INSERT INTO quality_results VALUES (?, ?, ?, ?, ?, ?, ?)",
        [[*r.values(), checked_at] for r in results],
    )
    return results


def run_quality(settings: Settings) -> list[dict]:
    with connect(settings) as con:
        results = run_checks(con)
    for r in results:
        log.info("%-24s %-7s %-4s %10s  %s", r["check_id"], r["severity"], r["status"],
                 f"{r['failing_rows']:,}", r["details"])  # fmt: skip
    failed = [r["check_id"] for r in results if r["status"] == "fail"]
    if failed:
        raise QualityError(f"quality checks failed with severity error: {failed}")
    return results
