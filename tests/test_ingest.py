"""Ingest: schema check, Hamburg filter and safe re-runs (all on local files)."""

from __future__ import annotations

import duckdb
import pytest

from conftest import ALTONA, HARBURG_BAVARIA, HBF_SBAHN, stop, write_month
from hamburg_rail.ingest import SchemaError, check_schema, filter_month, included_evas


def test_included_evas_excludes_reviewed_traps(settings) -> None:
    evas = included_evas(settings.stations_csv)
    assert HBF_SBAHN in evas
    assert HARBURG_BAVARIA not in evas  # Harburg in Bavaria is not Hamburg-Harburg


def test_check_schema_names_the_missing_column(tmp_path) -> None:
    source = (tmp_path / "old.parquet").as_posix()
    con = duckdb.connect()
    con.execute(f"COPY (SELECT 'x' AS id, '1' AS eva) TO '{source}'")
    with pytest.raises(SchemaError, match="arrival_planned_time"):
        check_schema(con, source)


def test_filter_month_keeps_only_listed_stations_and_is_repeatable(tmp_path) -> None:
    source_dir = tmp_path / "source"
    write_month(
        source_dir,
        "2026-01",
        [stop(id="a", eva=HBF_SBAHN), stop(id="b", eva=ALTONA), stop(id="c", eva="09999999")],
    )
    source = (source_dir / "stops_2026-01.parquet").as_posix()
    out = tmp_path / "out"
    out.mkdir()
    con = duckdb.connect()

    first = filter_month(con, source, [HBF_SBAHN, ALTONA], out, "2026-01")
    second = filter_month(con, source, [HBF_SBAHN, ALTONA], out, "2026-01")

    assert first == second == (3, 2)
    kept = con.execute(f"SELECT id FROM '{(out / 'stops_2026-01.parquet').as_posix()}' ORDER BY id")
    assert kept.fetchall() == [("a",), ("b",)]
    assert not list(out.glob("*.tmp"))
