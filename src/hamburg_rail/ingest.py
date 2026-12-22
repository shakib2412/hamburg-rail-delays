"""Read monthly Deutsche Bahn files, keep only Hamburg rows, save small local Parquet files.

Safe to run twice: a month is skipped when its output exists and was built from the same
station list. Output is written to a temporary file first and then renamed, so an
interrupted run never leaves a half-written file behind.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import shutil
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

import duckdb

from hamburg_rail.config import Settings

log = logging.getLogger(__name__)

# Columns the pipeline needs. Ingest fails with a clear message if one is missing.
REQUIRED_COLUMNS = [
    "id",
    "eva",
    "station_name",
    "xml_station_name",
    "train_type",
    "train_number",
    "line_number",
    "final_destination_station",
    "train_line_ride_id",
    "train_line_station_num",
    "delay_in_min",
    "time",
    "arrival_planned_time",
    "arrival_change_time",
    "departure_planned_time",
    "departure_change_time",
    "arrival_is_canceled",
    "departure_is_canceled",
    "is_additional_stop",
    "is_replacement_train",
    "replaced_train_type",
    "replaced_train_number",
    "has_plan_record",
]

# Names that look like Hamburg. Used only to find candidates for the station review.
CANDIDATE_FILTER = "xml_station_name ILIKE '%hamburg%' OR station_name ILIKE '%hamburg%'"


class SchemaError(RuntimeError):
    """The source file does not have the columns the pipeline needs."""


@dataclass
class MonthResult:
    month: str
    rows_read: int
    rows_kept: int
    source: str
    station_list_hash: str
    seconds: float


def included_evas(stations_csv: Path) -> list[str]:
    """EVA numbers marked include=true in the reviewed station list."""
    with stations_csv.open(encoding="utf-8") as f:
        return sorted(row["eva"] for row in csv.DictReader(f) if row["include"] == "true")


def station_list_hash(evas: list[str]) -> str:
    return hashlib.sha256(",".join(evas).encode()).hexdigest()[:12]


def check_schema(con: duckdb.DuckDBPyConnection, source: str) -> None:
    """Raise SchemaError if a required column is missing from the source file."""
    rows = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [source]).fetchall()
    available = {row[0] for row in rows}
    missing = [c for c in REQUIRED_COLUMNS if c not in available]
    if missing:
        raise SchemaError(
            f"{source} is missing required columns {missing}. "
            f"Available columns: {sorted(available)}"
        )


def filter_month(
    con: duckdb.DuckDBPyConnection, source: str, evas: list[str], out_dir: Path, month: str
) -> tuple[int, int]:
    """Write Hamburg stops and station candidates for one month. Returns rows read and kept."""
    check_schema(con, source)
    rows_read = con.execute(
        "SELECT sum(num_rows)::BIGINT FROM parquet_file_metadata(?)", [source]
    ).fetchone()[0]

    stops_tmp = out_dir / f"stops_{month}.parquet.tmp"
    cand_tmp = out_dir / f"candidates_{month}.parquet.tmp"
    columns = ", ".join(REQUIRED_COLUMNS)
    con.execute(
        f"COPY (SELECT {columns} FROM read_parquet($src) WHERE eva IN (SELECT unnest($evas))) "
        f"TO '{stops_tmp.as_posix()}' (FORMAT parquet, COMPRESSION zstd)",
        {"src": source, "evas": evas},
    )
    con.execute(
        "COPY (SELECT eva, station_name, xml_station_name, count(*) AS n_rows "
        f"FROM read_parquet($src) WHERE {CANDIDATE_FILTER} GROUP BY ALL) "
        f"TO '{cand_tmp.as_posix()}' (FORMAT parquet)",
        {"src": source},
    )
    rows_kept = con.execute("SELECT count(*) FROM read_parquet(?)", [stops_tmp.as_posix()])
    rows_kept = rows_kept.fetchone()[0]
    os.replace(stops_tmp, out_dir / f"stops_{month}.parquet")
    os.replace(cand_tmp, out_dir / f"candidates_{month}.parquet")
    return rows_read, rows_kept


def download(url: str, target: Path) -> None:
    """Stream a file to disk (used only when remote reading keeps failing)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    request = urllib.request.Request(url, headers={"User-Agent": "hamburg-rail-delays"})
    with urllib.request.urlopen(request, timeout=120) as response, tmp.open("wb") as f:
        shutil.copyfileobj(response, f, length=1024 * 1024)
    os.replace(tmp, target)


def ingest_month(settings: Settings, month: str, evas: list[str]) -> MonthResult:
    """Ingest one month: try remote reading first, then download, filter and delete."""
    out_dir = settings.interim_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    url = settings.source_url(month)
    started = time.monotonic()
    con = duckdb.connect()

    for attempt in range(1, settings.remote_retries + 1):
        try:
            rows_read, rows_kept = filter_month(con, url, evas, out_dir, month)
            source = "remote"
            break
        except SchemaError:
            raise
        except duckdb.Error as error:
            log.warning("%s remote attempt %d failed: %s", month, attempt, error)
            time.sleep(settings.retry_wait_seconds * attempt)
    else:
        raw_file = settings.raw_dir / f"data-{month}.parquet"
        log.info("%s falling back to download: %s", month, url)
        try:
            download(url, raw_file)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise FileNotFoundError(f"{month} is not published yet: {url}") from error
            raise
        try:
            rows_read, rows_kept = filter_month(con, raw_file.as_posix(), evas, out_dir, month)
        finally:
            raw_file.unlink(missing_ok=True)
        source = "download"

    return MonthResult(
        month=month,
        rows_read=rows_read,
        rows_kept=rows_kept,
        source=source,
        station_list_hash=station_list_hash(evas),
        seconds=round(time.monotonic() - started, 1),
    )


def load_manifest(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def is_up_to_date(manifest: dict[str, dict], month: str, out_dir: Path, list_hash: str) -> bool:
    entry = manifest.get(month)
    return (
        entry is not None
        and entry["station_list_hash"] == list_hash
        and (out_dir / f"stops_{month}.parquet").exists()
        and (out_dir / f"candidates_{month}.parquet").exists()
    )


def run_ingest(settings: Settings, force: bool = False) -> list[MonthResult]:
    """Ingest every configured month. Skips months that are already up to date."""
    evas = included_evas(settings.stations_csv)
    list_hash = station_list_hash(evas)
    settings.interim_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = settings.interim_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    results = []

    for month in settings.months:
        if not force and is_up_to_date(manifest, month, settings.interim_dir, list_hash):
            log.info("%s up to date, skipped", month)
            continue
        result = ingest_month(settings, month, evas)
        log.info(
            "%s rows read %s, rows kept %s (%.2f%%), source %s, %.1fs",
            month,
            f"{result.rows_read:,}",
            f"{result.rows_kept:,}",
            100 * result.rows_kept / max(result.rows_read, 1),
            result.source,
            result.seconds,
        )
        manifest[month] = asdict(result)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        results.append(result)
    return results
