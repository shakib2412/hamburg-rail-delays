"""Shared dashboard pieces: data loading, filters, the drawing on top and the footer."""

from __future__ import annotations

import base64
import json
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from hamburg_rail.metrics import Filters, apply_filters, group_rates, month_name

from words import period_words, short_station, some

ROOT = Path(__file__).resolve().parents[1]
AGG_DIR = ROOT / "data" / "aggregates"

# Late arrivals are always brick (#A5412D) on light and signal light on dark. Nothing else is.
# Contrast, measured: late on the board 7.1:1, brick on the page 5.2:1, soft text on the page
# 5.7:1, pale text on the board 8.8:1.
BOARD = "#143840"
BOARD_LINE = "#3A6068"
BOARD_TEXT = "#C9DBDC"
LATE = "#FFB44A"
CATEGORY_ORDER = ["Long-distance", "Regional", "S-Bahn"]
CATEGORY_TYPES = {
    "Long-distance": "ICE, IC, EC, FlixTrain",
    "Regional": "RE, RB and others",
    "S-Bahn": "all S-Bahn lines",
}
# Months with at least this many missing source hours are marked in the pictures.
MANY_MISSING_HOURS = 24
# Below this many arrivals a rate says more about chance than about trains.
MIN_ARRIVALS = 100


@st.cache_data
def load(name: str) -> pd.DataFrame:
    df = pd.read_parquet(AGG_DIR / f"{name}.parquet")
    if "service_date" in df.columns:
        df["service_date"] = pd.to_datetime(df["service_date"]).dt.date
    return df


@st.cache_data
def monthly_summary() -> pd.DataFrame:
    return pd.read_csv(AGG_DIR / "monthly_summary.csv", dtype={"month": str})


@st.cache_data
def metadata() -> dict:
    return json.loads((AGG_DIR / "metadata.json").read_text(encoding="utf-8"))


def _remember(key: str) -> None:
    """Copy a filter's value to a key Streamlit does not clear when the page changes."""
    st.session_state[f"_kept_{key}"] = st.session_state[key]


def _restore(key: str, default: object = None) -> dict:
    """Give a filter widget its value from another page, and keep it when it changes.

    Streamlit ties widget state to the page, so without this the filters reset on every page
    switch.
    """
    kept = f"_kept_{key}"
    if kept in st.session_state:
        st.session_state[key] = st.session_state[kept]
    elif key not in st.session_state and default is not None:
        st.session_state[key] = default
    return {"key": key, "on_change": _remember, "args": (key,)}


def picked_types() -> list[str]:
    """Train types chosen by hand (not the ones that follow from a category)."""
    return list(st.session_state.get("types", []))


def station_names() -> dict[str, str]:
    """station_id -> short name, sorted by name."""
    stations = load("dim_station")
    names = {
        i: short_station(n)
        for i, n in zip(stations["station_id"], stations["station_name"], strict=True)
    }
    return dict(sorted(names.items(), key=lambda item: item[1]))


def filter_line() -> Filters:
    """The button "Filter" and, next to it, the choice in words. Shared by all pages."""
    agg = load("agg_station_hour_daily")
    names = station_names()
    first, last = agg["service_date"].min(), agg["service_date"].max()

    with st.container(key="filterline", horizontal=True, vertical_alignment="center"):
        with st.popover("Filter"):
            picked = st.date_input(
                "Date range", min_value=first, max_value=last, **_restore("dates", (first, last))
            )
            start, end = (
                (picked if len(picked) == 2 else (picked[0], picked[0]))
                if picked
                else (first, last)
            )
            chosen = st.multiselect(
                "Stations",
                options=list(names),
                format_func=names.get,
                placeholder="All stations",
                **_restore("stations"),
            )
            categories = st.multiselect(
                "Train category",
                options=CATEGORY_ORDER,
                placeholder="All categories",
                **_restore("categories"),
            )
            in_scope = agg if not categories else agg[agg["train_category"].isin(categories)]
            type_options = sorted(in_scope["train_type"].unique())
            restore_types = _restore("types")
            # A kept train type that the new category no longer offers would make Streamlit fail.
            st.session_state["types"] = [t for t in picked_types() if t in type_options]
            types = st.multiselect(
                "Train type",
                options=type_options,
                **restore_types,
                placeholder="All types in category",
                help="For example S, RE, ICE. Buses and freight are never counted.",
            )
        trains = some(types or categories, "train types", "All trains")
        places = some([names[s] for s in chosen], "stations", "all stations")
        words = f"{trains}, {places}, {period_words(start, end)}"
        st.html(f'<p class="choice">{escape(words)}</p>', width="content")
    if categories and not types:
        types = type_options
    return Filters(start=start, end=end, stations=tuple(chosen), train_types=tuple(types))


def full_period(f: Filters) -> bool:
    dates = load("agg_station_hour_daily")["service_date"]
    return f.start == dates.min() and f.end == dates.max()


def no_stops(df: pd.DataFrame) -> bool:
    return df.empty or df["planned_stops"].sum() == 0


def stop_empty() -> None:
    """Clear message instead of a page without numbers."""
    with st.container(key="main"):
        st.info(
            "No train stops match these filters. Try a longer date range, more stations, "
            "or another train type."
        )
    footer()
    st.stop()


@st.cache_data
def _drawing(name: str) -> str:
    svg = (Path(__file__).parent / "assets" / f"{name}.svg").read_bytes()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode()


def _pictures(alt: str, wide: str, phone: str) -> str:
    return (
        f'<img class="wide" alt="{alt}" src="{_drawing(wide)}">'
        f'<img class="ph" alt="{alt}" src="{_drawing(phone)}">'
    )


def sky(headline: str, lead: str) -> None:
    """The full drawing with the headline in the sky. Only on the Overview."""
    alt = (
        "Hamburg from the Elbe: Michel, town hall, Elbphilharmonie and warehouses, "
        "in front a red S-Bahn on a steel bridge"
    )
    st.html(
        f'<div class="sky"><h1>{escape(headline)}</h1><p class="lead">{escape(lead)}</p>'
        f"{_pictures(alt, 'hamburg_wide', 'hamburg_phone')}</div>"
    )


def bridge() -> None:
    """A low bridge with the whole train above the dark board of the other pages."""
    pictures = _pictures("", "hamburg_strip", "hamburg_strip_phone")
    st.html(f'<div class="bridge">{pictures}</div>')


def title(text: str, lead: str = "") -> None:
    more = f'<p class="lead">{escape(lead)}</p>' if lead else ""
    st.html(f"<h1>{escape(text)}</h1>{more}")


def heat_cells(df: pd.DataFrame, column: str, base: str) -> tuple[pd.DataFrame, int]:
    """Rates per weekday and hour, and the number of stops below which a cell stays white.

    The limit is 5 % of an average cell, so the few trains in the quiet night hours do not
    decide which hour is the worst.
    """
    weekday = df["service_date"].map(lambda d: d.isoweekday())
    cells = group_rates(df.assign(iso_weekday=weekday), ["iso_weekday", "planned_hour"])
    limit = max(MIN_ARRIVALS, round(0.05 * cells[base].mean()))
    cells.loc[cells[base] < limit, column] = float("nan")
    return cells, limit


def filtered(name: str, f: Filters) -> pd.DataFrame:
    """Filtered aggregate; stops the page with a clear message when nothing matches."""
    df = apply_filters(load(name), f)
    if no_stops(df):
        stop_empty()
    return df


def as_percent(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Copy of `df` with the rate columns scaled to 0-100, for tables only."""
    return df.assign(**{c: df[c] * 100 for c in columns if c in df})


def percent_column(label: str, help: str | None = None):
    """Table column for a rate, always with one decimal place ('90.6%'). Use with `as_percent`."""
    return st.column_config.NumberColumn(label, format="%.1f%%", help=help)


def footer() -> None:
    meta = metadata()
    with st.container(key="footer"):
        st.caption(
            "Independent student project, not affiliated with Deutsche Bahn. "
            "Data: Deutsche Bahn, via the "
            "[piebro/deutsche-bahn-data](https://github.com/piebro/deutsche-bahn-data) project, "
            "licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
            "Filtered to Hamburg stations and aggregated for this dashboard. "
            f"Period {month_name(meta['first_month'])} to {month_name(meta['last_month'])}, "
            f"built {pd.Timestamp(meta['built_at']).strftime('%d %b %Y')}. "
            "The data contains no reasons for delays."
        )
