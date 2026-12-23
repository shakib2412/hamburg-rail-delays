"""Run every dashboard page headless on the committed aggregates, with and without filters."""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
PAGES = ["overview", "stations_lines", "time_patterns", "data_quality", "ask"]
pytestmark = pytest.mark.skipif(
    not (DASHBOARD.parent / "data" / "aggregates" / "metadata.json").exists(),
    reason="aggregates not exported",
)


@pytest.fixture(autouse=True)
def dashboard_on_path(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(DASHBOARD))
    sys.modules.pop("common", None)


def run(page: str, **state) -> AppTest:
    at = AppTest.from_file(str(DASHBOARD / "views" / f"{page}.py"), default_timeout=60)
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


def html(at: AppTest) -> str:
    """All HTML of the page. The pictures are HTML, so the tests read them there."""
    return "\n".join(e.proto.body for e in at.get("html"))


def board_rows(at: AppTest) -> dict[str, tuple[str, str]]:
    """{'Regional': ('20.1%', '6.7%')} from the dark board of the Overview."""
    return {
        name: (late, cancelled)
        for name, late, cancelled in re.findall(
            r'<div class="to"><b>(.*?)</b>.*?<div class="late">(.*?)</div>'
            r'<div class="cx">(.*?)</div>',
            html(at),
            re.S,
        )
    }


def headline(at: AppTest) -> str:
    return re.search(r"<h1>(.*?)</h1>", html(at)).group(1)


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_without_errors(page: str) -> None:
    at = run(page)
    assert not at.exception, at.exception


@pytest.mark.parametrize("page", PAGES[:3])
def test_filters_work(page: str) -> None:
    at = run(
        page,
        stations=["hbf"],
        categories=["Long-distance"],
        dates=(date(2026, 3, 1), date(2026, 3, 31)),
    )
    assert not at.exception, at.exception
    assert not any("No train stops match" in i.value for i in at.info)


@pytest.mark.parametrize("page", PAGES[:3])
def test_empty_filter_shows_a_message(page: str) -> None:
    # Hamburg Rübenkamp is served only by the S-Bahn: no long-distance stops at all.
    at = run(page, stations=["ruebenkamp"], categories=["Long-distance"])
    assert not at.exception, at.exception
    assert any("No train stops match" in i.value for i in at.info)


def test_overview_numbers_match_the_analysis_query() -> None:
    text = html(run("overview"))
    assert "90.6% of 8,785,004 arrivals were on time" in text  # sql/analysis/01: 0.9057
    assert "3.6% of 9,643,010 planned stops were cancelled" in text
    assert "On average a train arrived 1.8 minutes late" in text


def test_ask_page_runs_no_input_without_llm(monkeypatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    at = run("ask")
    assert not at.exception
    assert len(at.text_input) == 0  # nothing a visitor types can reach the database
    verdicts = at.dataframe[-1].value["Result"].tolist()
    assert verdicts and "allowed" not in verdicts


@pytest.mark.parametrize("view", ["Stations", "Lines", "Compare stations"])
def test_every_stations_view_runs(view: str) -> None:
    at = run("stations_lines", view=view, dates=(date(2026, 3, 1), date(2026, 5, 31)))
    assert not at.exception, at.exception


def test_highlights_follow_the_filter() -> None:
    # Over all twelve months the weakest month is January 2026 (86.1 %).
    assert "January 2026 was the weakest month" in html(run("overview"))
    # Without January the title must move to another month, not stay hard-coded.
    text = html(run("overview", dates=(date(2026, 2, 1), date(2026, 11, 30))))
    assert "January 2026" not in text
    assert "November 2026 was the weakest month" in text


def test_board_follows_the_category_filter() -> None:
    assert list(board_rows(run("overview"))) == ["Long-distance", "Regional", "S-Bahn"]
    assert list(board_rows(run("overview", categories=["S-Bahn"]))) == ["S-Bahn"]


def test_light_months_use_the_published_missing_hours() -> None:
    text = html(run("overview"))
    # Apr, May and Jul 2026 are light in each of the three rows.
    assert len(re.findall(r'<b style="left:', text)) == 9
    for month, hours in (("Apr 2026", 34), ("May 2026", 30), ("Jul 2026", 102)):
        assert re.search(rf"<td>{month}</td>(<td[^>]*>[^<]*</td>){{5}}<td>{hours}</td>", text)


def test_overview_says_cancelled_stops_are_not_in_the_on_time_rate() -> None:
    assert "Cancelled stops are not part of the on-time rate" in html(run("overview"))


FILTERS = {
    "everything": ({}, "TRUE"),
    "only S-Bahn": ({"categories": ["S-Bahn"]}, "train_category = 'S-Bahn'"),
    "one station": ({"stations": ["altona"]}, "station_id = 'altona'"),
    "one day": (
        {"dates": (date(2026, 3, 5), date(2026, 3, 5))},
        "service_date = DATE '2026-03-05'",
    ),
    "month with missing hours": (
        {"dates": (date(2026, 7, 1), date(2026, 7, 31))},
        "service_date BETWEEN DATE '2026-07-01' AND DATE '2026-07-31'",
    ),
    "no cancellations": (
        {"categories": ["Long-distance"], "types": ["ES"]},
        "train_type = 'ES'",
    ),
}


@pytest.mark.parametrize("name", FILTERS)
def test_every_overview_number_matches_separate_sql(name: str) -> None:
    """The board and the totals against SQL that shares no code with the dashboard."""
    state, where = FILTERS[name]
    at = run("overview", **state)
    assert not at.exception, at.exception
    parquet = (DASHBOARD.parent / "data/aggregates/agg_station_hour_daily.parquet").as_posix()
    rates = (
        "sum(punctuality_stops - on_time_stops) / nullif(sum(punctuality_stops), 0), "
        "sum(cancelled_stops) / sum(planned_stops), sum(punctuality_stops), sum(planned_stops)"
    )
    source = f"FROM '{parquet}' WHERE {where}"
    per_category = duckdb.sql(f"SELECT train_category, {rates} {source} GROUP BY 1").fetchall()
    expected = {c: (f"{late:.1%}", f"{gone:.1%}") for c, late, gone, _, _ in per_category}
    assert board_rows(at) == expected
    late, gone, arrivals, planned = duckdb.sql(f"SELECT {rates} {source}").fetchall()[0]
    assert f"{1 - late:.1%} of {int(arrivals):,} arrivals were on time" in html(at)
    assert f"{gone:.1%} of {int(planned):,} planned stops were cancelled" in html(at)


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ({}, "Almost half of all long-distance arrivals in Hamburg are late"),
        ({"categories": ["S-Bahn"]}, "About one in twelve S-Bahn arrivals in Hamburg is late"),
        (
            {"stations": ["altona"], "dates": (date(2026, 3, 1), date(2026, 3, 31))},
            "long-distance arrivals at Altona were late in March 2026",
        ),
        ({"dates": (date(2026, 3, 5), date(2026, 3, 5))}, "were late on 5 March 2026"),
        ({"stations": ["ruebenkamp"], "categories": ["Long-distance"]}, "No trains match"),
        ({"_kept_categories": ["Regional"], "_kept_types": ["R"]}, "No arrival in this selection"),
        ({"categories": ["Long-distance"], "types": ["ICE"]}, " ICE arrivals in Hamburg are late"),
    ],
)
def test_headline_stays_true_with_filters(state: dict, expected: str) -> None:
    assert expected in headline(run("overview", **state))


def test_chosen_words_name_the_filter() -> None:
    at = run(
        "overview",
        categories=["S-Bahn"],
        stations=["altona"],
        dates=(date(2026, 3, 1), date(2026, 3, 31)),
    )
    assert '<p class="choice">S-Bahn, Altona, March 2026</p>' in html(at)


def test_station_filter_makes_the_other_stations_pale() -> None:
    text = html(run("overview", stations=["altona"]))
    assert text.count('<li class="pale">') == 4
    assert "Harburg is the weakest station" in text  # over all ranked stations


def test_whole_app_starts_with_navigation() -> None:
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.get("page_link")) == 5


def test_ask_page_shows_the_evaluation_result() -> None:
    assert "17 of 25 questions answered correctly" in html(run("ask"))


def test_times_page_switches_to_cancelled_stops() -> None:
    assert headline(run("time_patterns")) == "Trains are late most often on Wednesdays at 18:00"
    at = run("time_patterns", metric="Cancelled stops")
    assert headline(at).startswith("Stops are cancelled most often on ")


def test_filters_kept_from_another_page_are_applied() -> None:
    """Streamlit clears widget state on a page switch; the kept copy must win."""
    everything = board_rows(run("overview"))
    harburg = board_rows(run("overview", _kept_stations=["harburg"]))
    assert harburg != everything


def test_kept_train_type_outside_the_category_does_not_crash() -> None:
    at = run("overview", _kept_categories=["S-Bahn"], _kept_types=["ICE"])
    assert not at.exception, at.exception
    assert at.session_state["types"] == []


def test_filter_with_only_cancelled_stops_shows_no_nan() -> None:
    """Train type R has one planned stop and no arrival with a known delay."""
    at = run("overview", _kept_categories=["Regional"], _kept_types=["R"])
    assert not at.exception, at.exception
    assert "nan" not in html(at)


def test_compare_with_only_cancelled_stops_runs() -> None:
    at = run(
        "stations_lines",
        _kept_categories=["Regional"],
        _kept_types=["R"],
        view="Compare stations",
    )
    assert not at.exception, at.exception


def test_pages_always_open_through_the_app() -> None:
    """A folder named "pages" makes Streamlit skip app.py for direct links after a restart."""
    assert not (DASHBOARD / "pages").exists()
