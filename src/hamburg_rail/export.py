"""Export the small aggregates that the dashboard, the report and the LLM feature use.

Only these files are committed to Git. The fact table stays local.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from hamburg_rail.build import SQL_DIR, connect
from hamburg_rail.config import REPO_ROOT, Settings

log = logging.getLogger(__name__)

EXPORT_TABLES = [
    "dim_station",
    "dim_line",
    "dim_date",
    "dim_hour",
    "mart_daily_performance",
    "mart_station_performance",
    "mart_line_performance",
    "mart_weekday_hour",
    "agg_station_hour_daily",
    "agg_line_station_daily",
    "quality_results",
    "quality_missing_hours",
]
MONTHLY_SUMMARY_SQL = SQL_DIR / "report" / "monthly_summary.sql"
MAX_COMMITTED_MB = 25


def run_export(settings: Settings) -> None:
    out = settings.aggregates_dir
    out.mkdir(parents=True, exist_ok=True)
    with connect(settings, read_only=True) as con:
        for table in EXPORT_TABLES:
            target = (out / f"{table}.parquet").as_posix()
            con.execute(f"COPY {table} TO '{target}' (FORMAT parquet, COMPRESSION zstd)")

        summary = con.execute(MONTHLY_SUMMARY_SQL.read_text(encoding="utf-8")).df()
        summary.to_csv(out / "monthly_summary.csv", index=False, lineterminator="\n")

        meta = {
            "built_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
            "first_month": settings.first_month,
            "last_month": settings.last_month,
            "on_time_threshold_min": settings.on_time_threshold_min,
            "min_stops_for_ranking": settings.min_stops_for_ranking,
            "fact_rows": con.execute("SELECT count(*) FROM fact_train_stop").fetchone()[0],
            "source_rows_hamburg": con.execute("SELECT count(*) FROM stg_train_stop").fetchone()[0],
            # Fact rows left out of every rate: bus and other non-rail stops, and stops that
            # are not in the timetable. Explains fact_rows vs. the planned stops in the marts.
            "non_rail_rows": con.execute(
                "SELECT count(*) FROM fact_train_stop WHERE NOT is_rail"
            ).fetchone()[0],
            "additional_stop_rows": con.execute(
                "SELECT count(*) FROM fact_train_stop WHERE is_rail AND is_additional_stop"
            ).fetchone()[0],
        }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8", newline="\n")

    total_mb = sum(p.stat().st_size for p in out.iterdir() if p.is_file()) / 1e6
    log.info("exported to %s: %.1f MB in total", out.relative_to(REPO_ROOT), total_mb)
    if total_mb > MAX_COMMITTED_MB:
        raise RuntimeError(f"aggregates are {total_mb:.1f} MB, limit is {MAX_COMMITTED_MB} MB")
