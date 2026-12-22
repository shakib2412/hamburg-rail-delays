"""Shared dashboard pieces: data loading, sidebar filters, colours and the footer."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from hamburg_rail.metrics import Filters, apply_filters

AGG_DIR = Path(__file__).resolve().parents[1] / "data" / "aggregates"

# Validated categorical order (blue, orange, aqua) and a one-hue blue ramp for magnitudes.
# Checked with the dataviz palette validator: all pairs pass colour-blind separation.
CATEGORY_COLORS = {"S-Bahn": "#257de0", "Regional": "#f47230", "Long-distance": "#00b894"}
CATEGORY_ORDER = list(CATEGORY_COLORS)
MAIN_COLOR = "#257de0"
SECOND_COLOR = "#f47230"
SEQUENTIAL_BLUE = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

ON_TIME_HELP = (
    "Share of arrivals less than 6 minutes after the planned arrival time "
    "(Deutsche Bahn's threshold). Cancelled arrivals and first stops are not counted."
)
CANCEL_HELP = "Share of planned stops where the arrival or the departure was cancelled."
DELAY_HELP = (
    "Mean arrival delay in minutes over non-cancelled arrivals; early arrivals count negative."
)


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


def sidebar_filters() -> Filters:
    """Date range, station and train type filters, shared by all pages."""
    agg = load("agg_station_hour_daily")
    stations = load("dim_station").sort_values("station_name")
    first, last = agg["service_date"].min(), agg["service_date"].max()

    st.sidebar.header("Filters")
    picked = st.sidebar.date_input(
        "Date range", value=(first, last), min_value=first, max_value=last, key="dates"
    )
    start, end = (
        (picked if len(picked) == 2 else (picked[0], picked[0])) if picked else (first, last)
    )

    names = dict(zip(stations["station_id"], stations["station_name"], strict=True))
    chosen = st.sidebar.multiselect(
        "Stations",
        options=list(names),
        format_func=names.get,
        key="stations",
        placeholder="All stations",
    )

    categories = st.sidebar.multiselect(
        "Train category", options=CATEGORY_ORDER, key="categories", placeholder="All categories"
    )
    types_in_scope = agg if not categories else agg[agg["train_category"].isin(categories)]
    type_options = sorted(types_in_scope["train_type"].unique())
    types = st.sidebar.multiselect(
        "Train type",
        options=type_options,
        key="types",
        placeholder="All types in category",
        help="For example S, RE, ICE. Buses and freight are never counted.",
    )
    if categories and not types:
        types = type_options
    return Filters(start=start, end=end, stations=tuple(chosen), train_types=tuple(types))


def filtered(name: str, f: Filters) -> pd.DataFrame:
    """Filtered aggregate; stops the page with a clear message when nothing matches."""
    df = apply_filters(load(name), f)
    if df.empty or df["planned_stops"].sum() == 0:
        st.info(
            "No train stops match these filters. Try a longer date range, more stations, "
            "or another train type."
        )
        footer()
        st.stop()
    return df


def pct(value: float) -> str:
    return "–" if pd.isna(value) else f"{value:.1%}"


def footer() -> None:
    meta = metadata()
    st.divider()
    st.caption(
        "Independent student project, not affiliated with Deutsche Bahn. "
        "Data: Deutsche Bahn, via the "
        "[piebro/deutsche-bahn-data](https://github.com/piebro/deutsche-bahn-data) project, "
        "licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
        "Filtered to Hamburg stations and aggregated for this dashboard. "
        f"Period {meta['first_month']} to {meta['last_month']}, built {meta['built_at'][:10]}. "
        "The data contains no reasons for delays."
    )
