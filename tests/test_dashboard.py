"""Run every dashboard page headless on the committed aggregates, with and without filters."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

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
    at = AppTest.from_file(str(DASHBOARD / "pages" / f"{page}.py"), default_timeout=60)
    for key, value in state.items():
        at.session_state[key] = value
    return at.run()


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
    at = run("overview")
    values = {m.label: m.value for m in at.metric}
    assert values["Arrivals on time"] == "90.6%"  # sql/analysis/01_overall_kpis.sql: 0.9057
    assert values["Planned stops"] == "9,643,010"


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


def chart_labels(at: AppTest, index: int) -> list[str]:
    import json

    spec = json.loads(at.get("plotly_chart")[index].proto.spec)
    return [a["text"] for a in spec["layout"].get("annotations", [])]


def test_highlights_follow_the_filter() -> None:
    # Over all twelve months the weakest month is January 2026 (86.1 %).
    assert "<b>86.1%</b>" in chart_labels(run("overview"), 0)
    # Without January the label must move to another month, not stay hard-coded.
    labels = chart_labels(run("overview", dates=(date(2026, 2, 1), date(2026, 11, 30))), 0)
    assert "<b>86.1%</b>" not in labels
    assert any(text.startswith("<b>") for text in labels)


def chart_by_title(at: AppTest, title: str) -> dict:
    import json

    for chart in at.get("plotly_chart"):
        spec = json.loads(chart.proto.spec)
        if (spec["layout"].get("title") or {}).get("text") == title:
            return spec
    raise AssertionError(f"no chart titled {title!r}")


def test_category_chart_follows_the_filters() -> None:
    title = "Arrivals on time by train category"
    everything = [
        y.split("<br>")[0] for y in chart_by_title(run("overview"), title)["data"][0]["y"]
    ]
    assert sorted(everything) == ["Long-distance", "Regional", "S-Bahn"]
    only_long = chart_by_title(run("overview", categories=["Long-distance"]), title)["data"][0]
    assert len(only_long["y"]) == 1 and only_long["y"][0].startswith("Long-distance<br>")
    assert "arrivals" in only_long["y"][0] and only_long["text"][0].endswith("%")


def test_bands_use_the_published_missing_hours() -> None:
    labels = chart_labels(run("overview"), 0)
    for hours in ("34 h", "30 h", "102 h"):  # Apr, May, Jul 2026 in the dataset README
        assert hours in labels
    assert "32 h" not in labels and "78 h" not in labels


def test_kpis_say_cancelled_stops_are_not_in_the_on_time_rate() -> None:
    at = run("overview")
    assert any("Cancelled stops are not part of the on-time rate" in c.value for c in at.caption)


def test_filters_kept_from_another_page_are_applied() -> None:
    """Streamlit clears widget state on a page switch; the kept copy must win."""
    everything = run("overview").metric[0].value
    harburg = run("overview", _kept_stations=["harburg"]).metric[0].value
    assert harburg != everything


def test_kept_train_type_outside_the_category_does_not_crash() -> None:
    at = run("overview", _kept_categories=["S-Bahn"], _kept_types=["ICE"])
    assert not at.exception, at.exception
    assert at.session_state["types"] == []


def test_filter_with_only_cancelled_stops_shows_no_nan() -> None:
    """Train type R has one planned stop and no arrival with a known delay."""
    at = run("overview", _kept_categories=["Regional"], _kept_types=["R"])
    assert not at.exception, at.exception
    assert all("nan" not in m.value for m in at.metric)


def test_compare_with_only_cancelled_stops_runs() -> None:
    at = run(
        "stations_lines",
        _kept_categories=["Regional"],
        _kept_types=["R"],
        view="Compare stations",
    )
    assert not at.exception, at.exception
