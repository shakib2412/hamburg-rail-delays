"""Shared dashboard pieces: data loading, sidebar filters, colours and the footer."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from hamburg_rail.metrics import Filters, apply_filters, month_name

AGG_DIR = Path(__file__).resolve().parents[1] / "data" / "aggregates"

# Design rules: white, greys and one accent. No category colours: the accent marks the one
# thing that matters in a chart (computed from the data), everything else is grey.
# Contrast on white, measured: ACCENT 8.66:1, INK 15.80:1, SECONDARY 7.85:1, MUTED 5.80:1,
# GREY_LINE 3.43:1 (lines only, above the 3:1 rule for graphics). GRID is decoration.
ACCENT = "#1F4E79"
INK = "#1F2328"
SECONDARY = "#4B5260"
MUTED = "#5F6670"
GREY_LINE = "#858B94"
GREY_FILL = "#C5CAD1"
GRID = "#E3E6EA"
BAND = "#F0F2F4"  # background band for months with missing data; MUTED text on it 5.2:1
CATEGORY_ORDER = ["S-Bahn", "Regional", "Long-distance"]
# One-hue ramp from light grey to the accent, for magnitudes (heatmap).
SEQUENTIAL = ["#EEF1F4", "#C9D3DE", "#9DB0C5", "#6F8CAA", "#466B90", "#1F4E79"]
# Months with at least this many missing source hours are marked in the monthly charts.
MANY_MISSING_HOURS = 24
FONT = "Source Sans, sans-serif"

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


def sidebar_filters() -> Filters:
    """Date range, station and train type filters, shared by all pages."""
    agg = load("agg_station_hour_daily")
    stations = load("dim_station").sort_values("station_name")
    first, last = agg["service_date"].min(), agg["service_date"].max()

    st.sidebar.header("Filters")
    picked = st.sidebar.date_input(
        "Date range", min_value=first, max_value=last, **_restore("dates", (first, last))
    )
    start, end = (
        (picked if len(picked) == 2 else (picked[0], picked[0])) if picked else (first, last)
    )

    names = dict(zip(stations["station_id"], stations["station_name"], strict=True))
    chosen = st.sidebar.multiselect(
        "Stations",
        options=list(names),
        format_func=names.get,
        placeholder="All stations",
        **_restore("stations"),
    )

    categories = st.sidebar.multiselect(
        "Train category",
        options=CATEGORY_ORDER,
        placeholder="All categories",
        **_restore("categories"),
    )
    types_in_scope = agg if not categories else agg[agg["train_category"].isin(categories)]
    type_options = sorted(types_in_scope["train_type"].unique())
    restore_types = _restore("types")
    # A kept train type that the new category no longer offers would make Streamlit fail.
    st.session_state["types"] = [t for t in st.session_state.get("types", []) if t in type_options]
    types = st.sidebar.multiselect(
        "Train type",
        options=type_options,
        **restore_types,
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


def style(fig, height: int, title: str | None = None):
    """Shared chart look: quiet grid, muted labels, no legend unless asked."""
    fig.update_layout(
        height=height,
        title={"text": title, "font": {"size": 16, "color": INK}} if title else None,
        font={"family": FONT, "color": SECONDARY, "size": 13},
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin={"l": 8, "r": 16, "t": 48 if title else 8, "b": 8},
        hoverlabel={"bgcolor": "white", "bordercolor": GRID, "font": {"color": INK}},
        showlegend=False,
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=GRID, tickfont={"color": MUTED}, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, linecolor=GRID, tickfont={"color": MUTED}, zeroline=False)
    return fig


def month_mid(year_month: str) -> pd.Timestamp:
    """Middle of the month, so a monthly point sits under its centred month label."""
    return pd.Timestamp(f"{year_month}-01") + pd.Timedelta(days=14)


def month_axis(fig) -> None:
    """Date x-axis with labels centred on each month. No fixed tick step, so Plotly shows
    every month on a laptop and every second or third month on a phone."""
    fig.update_xaxes(
        type="date", tickformat="%b %Y", ticklabelmode="period", tickangle=0,
        title=None, showgrid=False,
    )  # fmt: skip


def percent_column(label: str, help: str | None = None):
    """Table column for a rate, always with one decimal place ('90.6%').

    Use with `as_percent`, which turns the 0-1 rate into a 0-100 number for display.
    """
    return st.column_config.NumberColumn(label, format="%.1f%%", help=help)


def as_percent(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Copy of `df` with the rate columns scaled to 0-100, for tables only."""
    return df.assign(**{c: df[c] * 100 for c in columns if c in df})


def with_month_names(df: pd.DataFrame, column: str = "year_month") -> pd.DataFrame:
    """Copy of `df` with '2026-04' shown as 'Apr 2026'."""
    return df.assign(**{column: df[column].map(month_name)})


def page_style() -> None:
    """Small CSS: tabular figures, and a 2 x 2 KPI grid on phones instead of 4 stacked cards."""
    st.html(
        """<style>
        [data-testid="stMetricValue"], [data-testid="stDataFrame"], .tabular
            { font-variant-numeric: tabular-nums; }
        [data-testid="stMainBlockContainer"] { padding-top: 3.5rem; }
        h1 { padding-bottom: 0.25rem; }
        .stMarkdown p.headline { font-size: 1.125rem !important; line-height: 1.5; color: #3C4043;
            margin: 0 0 0.5rem 0; }
        @media (max-width: 640px) {
          [data-testid="stMainBlockContainer"] { padding-top: 3.5rem !important; }
          h1 { font-size: 1.5rem !important; line-height: 1.2 !important; padding-bottom: 4px; }
          .stMarkdown p.headline { font-size: 1rem !important; line-height: 1.4; }
          /* Plotly shows its toolbar all the time on touch screens, over the chart title. */
          .modebar-container { display: none !important; }
          .st-key-kpis [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: 8px; }
          .st-key-kpis [data-testid="stColumn"] {
            flex: 1 1 calc(50% - 4px) !important; min-width: calc(50% - 4px) !important; }
          .st-key-kpis [data-testid="stMetric"] { padding: 8px 12px; }
          .st-key-kpis [data-testid="stMetricValue"] { font-size: 1.375rem; }
          .st-key-kpis [data-testid="stMetricLabel"] { margin-bottom: 0; }
          .st-key-summary h3 { padding-top: 0; }
          .st-key-summary li { margin-bottom: 0; font-size: 0.9375rem; line-height: 1.4; }
        }
        </style>"""
    )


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
        f"Period {month_name(meta['first_month'])} to {month_name(meta['last_month'])}, "
        f"built {pd.Timestamp(meta['built_at']).strftime('%d %b %Y')}. "
        "The data contains no reasons for delays."
    )
