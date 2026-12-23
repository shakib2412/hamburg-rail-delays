"""Sentences and pictures of the dashboard, without Streamlit."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))

from charts import day_bars, heat, main_line, month_marks, text_on  # noqa: E402
from words import late_headline, period_words, short_station, slot_words  # noqa: E402

YEAR = (date(2025, 12, 1), date(2026, 11, 30))


@pytest.mark.parametrize(
    ("share", "start"),
    [
        (0.0, "No regional arrival in Hamburg is late"),
        (0.458, "Almost half of all"),
        (0.5, "Half of all"),
        (0.55, "More than half of all"),
        (0.201, "About one in five"),
        (0.29, "29.0% of all"),  # neither 1 in 3 nor 1 in 4
        (0.7, "70.0% of all"),
        (1.0, "100.0% of all"),
        (0.001, "0.1% of all"),
    ],
)
def test_headline_matches_the_share(share: float, start: str) -> None:
    assert late_headline(share, "regional", "in Hamburg", *YEAR, whole=True).startswith(start)


def test_period_words() -> None:
    assert period_words(*YEAR) == "December 2025 to November 2026"
    assert period_words(date(2026, 2, 1), date(2026, 2, 28)) == "February 2026"
    assert period_words(date(2026, 3, 5), date(2026, 3, 5)) == "5 March 2026"
    assert period_words(date(2026, 3, 5), date(2026, 4, 1)) == "5 March 2026 to 1 April 2026"


def test_short_station_names() -> None:
    assert short_station("Hamburg Hbf") == "Hauptbahnhof"
    assert short_station("Hamburg-Harburg Rathaus") == "Harburg Rathaus"


def test_slot_words_with_one_weekday() -> None:
    assert slot_words(3, 18, several_weekdays=True) == "on Wednesdays at 18:00"
    assert slot_words(3, 8, several_weekdays=False) == "at 08:00"


def test_month_marks() -> None:
    assert [m for _, m in month_marks(*YEAR)] == (
        ["Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov"]
    )
    assert month_marks(date(2026, 3, 5), date(2026, 3, 5)) == [(0.0, "5 Mar")]


def test_day_without_arrivals_is_not_a_late_day() -> None:
    daily = pd.DataFrame(
        {"service_date": [date(2026, 3, 1)], "late_share": [0.25], "punctuality_stops": [8]}
    )
    picture = day_bars(daily, date(2026, 3, 1), date(2026, 3, 2), set(), "test")
    assert "Sun 1 Mar 2026: 25.0% late of 8 arrivals" in picture
    assert "Mon 2 Mar 2026: no arrivals" in picture


def test_heat_without_any_rate_and_with_equal_rates() -> None:
    cells = pd.DataFrame(
        {
            "iso_weekday": [1, 1],
            "planned_hour": [8, 9],
            "late_share": [float("nan")] * 2,
            "punctuality_stops": [1, 2],
        }
    )
    assert " top" not in heat(cells, "late_share", "punctuality_stops")
    same = cells.assign(late_share=[0.1, 0.1])
    assert heat(same, "late_share", "punctuality_stops").count(" top") == 1


def test_main_line_without_trains_shows_dashes() -> None:
    empty = pd.DataFrame({"late_share": []}, index=pd.Index([], name="station_id"))
    assert main_line(empty.astype(float), ()).count("<em>–</em>") == 5


@pytest.mark.parametrize("rgb", [(x, x, x) for x in range(0, 256, 5)])
def test_numbers_in_cells_are_readable(rgb: tuple) -> None:
    def luminance(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    back = luminance(rgb[0]) + 0.05
    contrast = back / 0.05 if text_on(rgb) == "#000" else 1.05 / back
    assert contrast >= 4.5
