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
    "mart_daily_performance": "one row per day, all Hamburg stations together",
    "mart_station_performance": "one row per station and month",
    "mart_line_performance": "one row per line and month",
    "mart_weekday_hour": "one row per ISO weekday (1 = Monday) and planned hour, whole period",
    "dim_station": "one row per station; n_eva > 1 means several EVA numbers were merged",
    "dim_line": (
        "one row per line; most long-distance lines are named by train type (ICE, IC, ...), "
        "a few that have a line number keep it (FLX20)"
    ),
    "dim_date": "one row per day with weekday, Hamburg public holidays and day_type",
    "dim_hour": "one row per hour of day with its time_band",
}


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

Rules:
- Write exactly one SELECT statement. Use only the tables above.
- Rates are fractions between 0 and 1. Never average rates: compute them from summed counts,
  for example sum(on_time_stops) / sum(punctuality_stops) for punctuality,
  sum(cancelled_stops) / sum(planned_stops) for cancellations,
  sum(sum_arrival_delay_min) / sum(punctuality_stops) for the average arrival delay,
  sum(delayed_15_stops) / sum(punctuality_stops) for the share 15+ minutes late.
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
        {"role": "system", "content": SYSTEM_PROMPT.format(schema=schema_text(con))},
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
