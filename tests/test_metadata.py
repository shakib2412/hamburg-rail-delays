"""The exported metadata explains the gap between fact rows and planned stops."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

AGG = Path(__file__).resolve().parents[1] / "data" / "aggregates"
pytestmark = pytest.mark.skipif(
    not (AGG / "metadata.json").exists(), reason="aggregates not exported"
)


def test_fact_rows_minus_excluded_rows_equal_planned_stops() -> None:
    meta = json.loads((AGG / "metadata.json").read_text(encoding="utf-8"))
    planned = pd.read_parquet(AGG / "agg_station_hour_daily.parquet")["planned_stops"].sum()
    excluded = meta["non_rail_rows"] + meta["additional_stop_rows"]
    assert meta["fact_rows"] - excluded == planned
