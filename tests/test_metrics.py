from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from hamburg_rail.metrics import (
    Filters,
    apply_filters,
    category_headline,
    group_rates,
    monthly_summary_text,
    rank_groups,
    totals,
    weakest_numbered_lines,
)


@pytest.fixture
def agg() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "service_date": [date(2026, 1, 1), date(2026, 1, 1), date(2026, 1, 2)],
            "station_id": ["hbf", "altona", "hbf"],
            "train_type": ["S", "ICE", "S"],
            "planned_stops": [100, 10, 900],
            "cancelled_stops": [0, 1, 9],
            "punctuality_stops": [100, 9, 891],
            "on_time_stops": [90, 3, 801],
            "delayed_15_stops": [1, 3, 10],
            "sum_arrival_delay_min": [200, 90, 891],
        }
    )


def test_rates_come_from_summed_counts_not_averaged_rates(agg) -> None:
    t = totals(agg)
    # (90 + 3 + 801) / (100 + 9 + 891); the mean of the three rates would be 0.737
    assert t["punctuality_rate"] == pytest.approx(894 / 1000)
    assert t["cancellation_rate"] == pytest.approx(10 / 1010)


def test_filters(agg) -> None:
    f = Filters(start=date(2026, 1, 1), end=date(2026, 1, 1), stations=("hbf",))
    assert len(apply_filters(agg, f)) == 1
    f = Filters(start=date(2026, 1, 1), end=date(2026, 1, 2), train_types=("ICE",))
    assert apply_filters(agg, f)["station_id"].tolist() == ["altona"]


def test_empty_group_gives_no_rate_instead_of_an_error() -> None:
    df = pd.DataFrame({"g": ["a"], "planned_stops": [0], "cancelled_stops": [0],
                       "punctuality_stops": [0], "on_time_stops": [0],
                       "delayed_15_stops": [0], "sum_arrival_delay_min": [0]})  # fmt: skip
    assert pd.isna(group_rates(df, ["g"])["punctuality_rate"].iloc[0])


def test_small_groups_are_not_ranked(agg) -> None:
    ranked = rank_groups(agg, "station_id", min_stops=50)
    hbf = ranked.set_index("station_id").loc["hbf"]
    altona = ranked.set_index("station_id").loc["altona"]
    assert hbf["rank"] == 1 and hbf["ranked"]
    assert not altona["ranked"] and pd.isna(altona["rank"])


def test_summary_text_names_best_and_worst_month() -> None:
    monthly = pd.DataFrame(
        {
            "year_month": ["2026-01", "2026-02"],
            "punctuality_rate": [0.80, 0.90],
            "punctuality_stops": [1000, 2000],
            "on_time_stops": [800, 1800],
            "cancellation_rate": [0.05, 0.01],
        }
    )
    text = " ".join(monthly_summary_text(monthly))
    assert "Best month: Feb 2026 with 90.0%" in text
    assert "Weakest month: Jan 2026 with 80.0%" in text
    assert "Most cancellations: Jan 2026, 5.0%" in text


def six_months(missing: list[int]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "year_month": [f"2026-0{i}" for i in range(1, 7)],
            "punctuality_rate": [0.80, 0.85, 0.86, 0.87, 0.88, 0.95],
            "punctuality_stops": [1000] * 6,
            "on_time_stops": [800, 850, 860, 870, 880, 950],
            "cancellation_rate": [0.05, 0.01, 0.01, 0.01, 0.01, 0.01],
            "missing_hours": missing,
        }
    )


def test_summary_warns_when_best_or_weakest_month_has_many_missing_hours() -> None:
    text = " ".join(monthly_summary_text(six_months([30, 0, 0, 0, 0, 102]), many_missing=24))
    assert (
        "Weakest month: Jan 2026 with 80.0% (1,000 stops; 30 hours of source data missing)" in text
    )
    assert "(1,000 stops; 102 hours of source data missing)" in text


def test_summary_has_no_missing_note_for_complete_months() -> None:
    text = " ".join(monthly_summary_text(six_months([0, 0, 0, 0, 0, 5]), many_missing=24))
    assert "missing" not in text


def test_summary_does_not_call_two_seasons_a_trend() -> None:
    text = " ".join(monthly_summary_text(six_months([0] * 6), many_missing=24))
    assert "not proof of a trend" in text


def test_weakest_numbered_lines_include_long_distance_lines_with_a_number() -> None:
    lines = pd.DataFrame(
        {
            "line_id": ["ICE", "FLX10", "RB31", "RE6"],
            "planned_stops": [100, 100, 100, 100],
            "cancelled_stops": [0, 0, 0, 0],
            "punctuality_stops": [100, 100, 100, 100],
            "on_time_stops": [10, 30, 60, 70],
            "delayed_15_stops": [0, 0, 0, 0],
            "sum_arrival_delay_min": [0, 0, 0, 0],
        }
    )
    dim_line = pd.DataFrame(
        {
            "line_id": ["ICE", "FLX10", "RB31", "RE6"],
            "train_category": ["Long-distance", "Long-distance", "Regional", "Regional"],
            "has_line_number": [False, True, True, True],
        }
    )
    out = weakest_numbered_lines(lines, dim_line, min_stops=50, n=2)
    assert out["line_id"].tolist() == ["FLX10", "RB31"]


def test_real_data_weakest_numbered_line_is_flx10() -> None:
    from pathlib import Path

    agg = Path(__file__).resolve().parents[1] / "data" / "aggregates"
    lines = pd.read_parquet(agg / "mart_line_performance.parquet")
    dim_line = pd.read_parquet(agg / "dim_line.parquet")
    worst = weakest_numbered_lines(lines, dim_line, min_stops=1000).iloc[0]
    assert worst["line_id"] == "FLX10"
    assert worst["train_category"] == "Long-distance"
    assert int(worst["punctuality_stops"]) == 1313
    assert round(100 * worst["punctuality_rate"], 1) == 35.6


def _categories(rows):
    return pd.DataFrame(rows, columns=["train_category", "punctuality_rate", "punctuality_stops"])


def test_category_headline_lists_every_category_in_order():
    df = _categories(
        [("S-Bahn", 0.915, 100), ("Regional", 0.799, 50), ("Long-distance", 0.542, 10)]
    )
    assert category_headline(df) == "S-Bahn 91.5% on time, regional 79.9%, long-distance 54.2%."


def test_category_headline_with_one_category_names_the_arrivals():
    df = _categories([("Long-distance", 0.542, 130978)])
    assert category_headline(df) == "Long-distance: 54.2% of 130,978 arrivals on time."


def test_category_headline_skips_missing_rates_and_handles_empty():
    df = _categories([("S-Bahn", None, 0), ("Regional", 0.5, 4)])
    assert category_headline(df) == "Regional: 50.0% of 4 arrivals on time."
    assert category_headline(_categories([])) == ""


def test_real_data_category_headline():
    agg_dir = Path(__file__).resolve().parents[1] / "data" / "aggregates"
    a = pd.read_parquet(agg_dir / "agg_station_hour_daily.parquet")
    by = group_rates(a, ["train_category"]).set_index("train_category")
    by = by.reindex(["S-Bahn", "Regional", "Long-distance"]).reset_index()
    assert category_headline(by) == "S-Bahn 91.5% on time, regional 79.9%, long-distance 54.2%."
