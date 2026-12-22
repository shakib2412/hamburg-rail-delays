"""Ask your data: a question in plain English becomes a DuckDB query on the marts.

Safety layers, in order:
1. `sql_guard.validate_sql`: one SELECT, allowlisted tables, no table functions or file access.
2. The query runs on a separate read-only database file that holds only the allowlisted tables,
   with external access (files, network, extensions) switched off and the settings locked.
3. A row limit and a timeout.

The LLM is reached through any OpenAI-compatible chat API (Ollama, OpenAI, Gemini, ...), set by
environment variables. Without them the feature is off and the app still works.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from hamburg_rail.sql_guard import ALLOWED_TABLES, UnsafeQueryError, validate_sql

MAX_ROWS = 1000
TIMEOUT_SECONDS = 5.0
# Free hosting has about 1 GB of RAM; one query must never take most of it.
MEMORY_LIMIT = "256MB"

TABLE_NOTES = {
    "mart_daily_performance": (
        "one row per day, all Hamburg stations and lines together; join dim_date on "
        "service_date for holidays or weekday names"
    ),
    "mart_station_performance": "one row per station and month; no line or hour columns",
    "mart_line_performance": (
        "one row per line and month; no station or hour columns. For long-distance trains "
        "line_id is mostly the train type (ICE, IC, RJ, ...), so 'train type' questions use "
        "line_id here with train_category = 'Long-distance'"
    ),
    "mart_weekday_hour": (
        "one row per ISO weekday (1 = Monday) and planned hour, summed over the whole period; "
        "it has no year_month, station or line. For time bands join dim_hour on "
        "planned_hour = hour_of_day"
    ),
    "dim_station": "one row per station; n_eva > 1 means several EVA numbers were merged",
    "dim_line": (
        "one row per line with train_category, has_line_number and train_types; it has no "
        "counts, so never use it for rates"
    ),
    "dim_date": "one row per day with weekday, Hamburg public holidays and day_type",
    "dim_hour": "one row per hour of day (hour_of_day) with its time_band",
}

COUNT_NOTES = """Count columns, the same in every mart:
- planned_stops: all planned rail stops. Base of the cancellation rate only.
- cancelled_stops: planned stops whose arrival or departure was cancelled.
- punctuality_stops: arrivals that ran and have a known delay. Base of every arrival metric.
  It is NOT the number of on-time arrivals.
- on_time_stops: arrivals less than 6 minutes late.
- delayed_15_stops: arrivals 15 or more minutes late.
- sum_arrival_delay_min: summed arrival delay in minutes.
The columns punctuality_rate, cancellation_rate and avg_arrival_delay_min hold the rate of one
row only. Never average or sum them; recompute from the summed counts."""

FORMULAS = """Formulas (always on summed counts over the rows you need):
- punctuality rate = sum(on_time_stops) / sum(punctuality_stops)
- cancellation rate = sum(cancelled_stops) / sum(planned_stops)
- average arrival delay in minutes = sum(sum_arrival_delay_min) / sum(punctuality_stops)
- share 15+ minutes late = sum(delayed_15_stops) / sum(punctuality_stops)
- share late (6+ minutes) = 1 - sum(on_time_stops) / sum(punctuality_stops)
Never divide punctuality_stops by planned_stops, and never use a rate column inside avg()."""


# ---------------------------------------------------------------- database


def build_ask_db(agg_dir: Path, path: Path) -> Path:
    """Copy the allowlisted tables from the exported Parquet files into one DuckDB file."""
    path.unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    try:
        for table in sorted(ALLOWED_TABLES):
            source = agg_dir / f"{table}.parquet"
            if not source.exists():
                raise FileNotFoundError(f"{source} is missing. Run `uv run hamburg-rail export`.")
            con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_parquet(?)", [str(source)])
    finally:
        con.close()
    return path


def open_readonly(path: Path) -> duckdb.DuckDBPyConnection:
    """Open the ask database read-only, without file, network or extension access."""
    return duckdb.connect(
        str(path),
        read_only=True,
        config={
            "enable_external_access": False,
            "autoload_known_extensions": False,
            "autoinstall_known_extensions": False,
            "memory_limit": MEMORY_LIMIT,
            "threads": 2,
            "lock_configuration": True,
        },
    )


def default_connection(agg_dir: Path) -> duckdb.DuckDBPyConnection:
    path = Path(tempfile.gettempdir()) / f"hamburg_rail_ask_{os.getpid()}.duckdb"
    return open_readonly(build_ask_db(agg_dir, path))


# ---------------------------------------------------------------- running queries


@dataclass
class QueryResult:
    sql: str
    data: pd.DataFrame
    truncated: bool
    seconds: float


def run_query(
    con: duckdb.DuckDBPyConnection,
    sql: str,
    max_rows: int = MAX_ROWS,
    timeout: float = TIMEOUT_SECONDS,
) -> QueryResult:
    """Validate and run one query. Raises UnsafeQueryError or TimeoutError."""
    safe_sql = validate_sql(sql)
    cursor = con.cursor()
    timer = threading.Timer(timeout, cursor.interrupt)
    start = time.perf_counter()
    timer.start()
    try:
        cursor.execute(safe_sql)
        rows = cursor.fetchmany(max_rows + 1)
        columns = [d[0] for d in cursor.description]
    except duckdb.InterruptException as error:
        raise TimeoutError(f"The query took longer than {timeout:g} seconds.") from error
    finally:
        timer.cancel()
        cursor.close()
    data = pd.DataFrame(rows[:max_rows], columns=columns)
    return QueryResult(safe_sql, data, len(rows) > max_rows, time.perf_counter() - start)


# ---------------------------------------------------------------- LLM


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    api_key: str | None = None


def config_from_env() -> LLMConfig | None:
    """LLM settings from LLM_BASE_URL, LLM_MODEL and optional LLM_API_KEY; None if unset."""
    base_url = os.environ.get("LLM_BASE_URL", "").strip()
    model = os.environ.get("LLM_MODEL", "").strip()
    if not base_url or not model:
        return None
    return LLMConfig(base_url.rstrip("/"), model, os.environ.get("LLM_API_KEY") or None)


def chat(config: LLMConfig, messages: list[dict], timeout: float = 180) -> str:
    """One call to an OpenAI-compatible /chat/completions endpoint, temperature 0."""
    body = json.dumps({"model": config.model, "messages": messages, "temperature": 0}).encode()
    headers = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    request = urllib.request.Request(
        f"{config.base_url}/chat/completions", data=body, headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except urllib.error.URLError as error:
        raise ConnectionError(f"Could not reach the LLM at {config.base_url}: {error}") from error
    return payload["choices"][0]["message"]["content"]


def schema_text(con: duckdb.DuckDBPyConnection) -> str:
    """Describe the allowlisted tables and their columns for the prompt."""
    lines = []
    for table in sorted(ALLOWED_TABLES):
        columns = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = ? ORDER BY ordinal_position",
            [table],
        ).fetchall()
        cols = ", ".join(f"{name} {dtype}" for name, dtype in columns)
        lines.append(f"- {table} ({TABLE_NOTES[table]}): {cols}")
    stations = [
        r[0] for r in con.execute("SELECT station_name FROM dim_station ORDER BY 1").fetchall()
    ]
    lines.append("Station names: " + "; ".join(stations))
    lines.append(
        "Train categories: S-Bahn, Regional, Long-distance. "
        "Line ids look like S1, S3, RE7, RB31, ICE, IC."
    )
    return "\n".join(lines)


SYSTEM_PROMPT = """You write one DuckDB SQL query that answers a question about train \
punctuality at Hamburg stations from December 2025 to November 2026.

Tables:
{schema}

{counts}

{formulas}

Rules:
- Write exactly one SELECT statement. Use only the tables above, and only columns that the
  table you select from really has.
- Every column in the SELECT list that is not inside an aggregate must be in GROUP BY. To
  compare months (for example a change from the month before), aggregate per month in a CTE
  first, then use a window function such as LAG on the result.
- When ranking stations, lines or time slots, ignore groups with fewer than 1,000 stops in
  sum(punctuality_stops) unless the question says otherwise.
- year_month is text like '2026-01'. Weekdays: iso_weekday 1 = Monday ... 7 = Sunday.
- Return only the columns the question asks for, and name them clearly.
- Answer with the SQL in one ```sql code block and nothing else."""

ANSWER_PROMPT = """Question: {question}

SQL that was run:
{sql}

Result (first rows, CSV):
{table}

Answer the question in one or two plain sentences using only numbers from the result. Show \
rates as percentages with one decimal. The data has no information on why trains were late; \
do not guess causes."""


def extract_sql(text: str) -> str:
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    return (match.group(1) if match else text).strip()


def generate_sql(config: LLMConfig, con: duckdb.DuckDBPyConnection, question: str) -> str:
    messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT.format(
                schema=schema_text(con), counts=COUNT_NOTES, formulas=FORMULAS
            ),
        },
        {"role": "user", "content": question},
    ]
    return extract_sql(chat(config, messages))


@dataclass
class AskResult:
    question: str
    sql: str
    result: QueryResult | None = None
    answer: str | None = None
    error: str | None = None


def ask(config: LLMConfig, con: duckdb.DuckDBPyConnection, question: str) -> AskResult:
    """Question -> SQL -> checked result -> short answer. Errors are returned, not raised."""
    sql = generate_sql(config, con, question)
    outcome = AskResult(question, sql)
    try:
        outcome.result = run_query(con, sql)
    except (UnsafeQueryError, TimeoutError, duckdb.Error) as error:
        outcome.error = str(error)
        return outcome
    table = outcome.result.data.head(20).to_csv(index=False)
    prompt = ANSWER_PROMPT.format(question=question, sql=outcome.result.sql, table=table)
    outcome.answer = chat(config, [{"role": "user", "content": prompt}]).strip()
    return outcome
