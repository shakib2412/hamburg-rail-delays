from datetime import date

import pandas as pd
import pytest

from hamburg_rail.metrics import (
    Filters,
    apply_filters,
    group_rates,
    monthly_summary_text,
    rank_groups,
    totals,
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
    assert "Best month: 2026-02 with 90.0%" in text
    assert "Weakest month: 2026-01 with 80.0%" in text
    assert "Most cancellations: 2026-01, 5.0%" in text
