"""Checks that a query written by an LLM (or a visitor) is a single, harmless SELECT.

This is the first of three safety layers. The other two are in `ask.py`: the query runs on a
read-only database with external access switched off, and it has a row limit and a timeout.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

import duckdb

ALLOWED_TABLES = frozenset(
    {
        "mart_daily_performance",
        "mart_station_performance",
        "mart_line_performance",
        "mart_weekday_hour",
        "dim_station",
        "dim_line",
        "dim_date",
        "dim_hour",
    }
)

# Scalar functions that could reveal the environment or touch files, and functions that build
# huge strings or lists. DuckDB keeps such values outside its memory limit: in a test,
# repeat('x', 1500000000) raised the process to 2.9 GB despite memory_limit = 256MB.
BLOCKED_FUNCTIONS = frozenset(
    {
        "getenv", "current_setting", "glob", "query", "query_table",
        "repeat", "lpad", "rpad", "printf", "format", "bar", "range", "generate_series",
        "list_resize", "array_resize", "list_repeat", "array_repeat",
    }
)  # fmt: skip
MAX_NUMBER = 100_000_000
BLOCKED_PREFIXES = ("read_", "duckdb_", "pragma_", "parquet_", "sniff_", "iceberg_", "delta_")
MAX_SQL_LENGTH = 5000


class UnsafeQueryError(ValueError):
    """The query is not a single SELECT on the allowed tables."""


def validate_sql(sql: str) -> str:
    """Return the cleaned query, or raise UnsafeQueryError with a reason a user can read."""
    text = sql.strip()
    if not text:
        raise UnsafeQueryError("The query is empty.")
    if len(text) > MAX_SQL_LENGTH:
        raise UnsafeQueryError(f"The query is longer than {MAX_SQL_LENGTH} characters.")
    try:
        statements = duckdb.extract_statements(text)
    except duckdb.Error as error:
        raise UnsafeQueryError(f"The query could not be parsed: {error}") from error
    if len(statements) != 1:
        raise UnsafeQueryError("Only one statement is allowed.")
    if statements[0].type != duckdb.StatementType.SELECT:
        raise UnsafeQueryError("Only SELECT statements are allowed.")

    query = statements[0].query.strip().rstrip(";").strip()
    tree = _parse_tree(query)
    _check_tree(tree)
    return query


def _parse_tree(query: str) -> dict:
    con = duckdb.connect()
    try:
        raw = con.execute("SELECT json_serialize_sql(?::VARCHAR)", [query]).fetchone()[0]
    finally:
        con.close()
    tree = json.loads(raw)
    if tree.get("error"):
        raise UnsafeQueryError(f"The query could not be parsed: {tree.get('error_message')}")
    return tree


def _walk(node: object) -> Iterator[dict]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk(item)


def _cte_names(tree: dict) -> set[str]:
    names = set()
    for node in _walk(tree):
        cte_map = node.get("cte_map")
        if isinstance(cte_map, dict):
            names.update(entry["key"].lower() for entry in cte_map.get("map", []))
    return names


def _check_tree(tree: dict) -> None:
    ctes = _cte_names(tree)
    for node in _walk(tree):
        node_type = node.get("type")
        if node_type == "TABLE_FUNCTION":
            raise UnsafeQueryError("Table functions such as read_csv are not allowed.")
        if node_type == "BASE_TABLE":
            _check_table(node, ctes)
        if node.get("class") == "FUNCTION":
            name = str(node.get("function_name", "")).lower()
            if name in BLOCKED_FUNCTIONS or name.startswith(BLOCKED_PREFIXES):
                raise UnsafeQueryError(f"The function {name} is not allowed.")
        if node.get("class") == "CONSTANT":
            _check_constant(node)


def _check_constant(node: dict) -> None:
    literal = node.get("literal") or {}
    if literal.get("kind") not in ("INTEGER", "NUMERIC"):
        return
    try:
        too_big = abs(float(literal.get("text", "0"))) > MAX_NUMBER
    except ValueError:
        too_big = True
    if too_big:
        raise UnsafeQueryError(f"Numbers above {MAX_NUMBER:,} are not allowed.")


def _check_table(node: dict, ctes: set[str]) -> None:
    name = str(node.get("table_name", "")).lower()
    schema = str(node.get("schema_name", "")).lower()
    catalog = str(node.get("catalog_name", "")).lower()
    if schema not in ("", "main") or catalog != "":
        raise UnsafeQueryError("Only tables in the main schema are allowed.")
    if name not in ALLOWED_TABLES and name not in ctes:
        allowed = ", ".join(sorted(ALLOWED_TABLES))
        raise UnsafeQueryError(f"The table {name} is not allowed. Allowed tables: {allowed}.")
