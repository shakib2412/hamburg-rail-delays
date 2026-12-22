"""Stations and lines: ranking, comparison and filters."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates, month_name, rank_groups

from common import (
    ACCENT,
    CATEGORY_ORDER,
    GREY_FILL,
    GREY_LINE,
    MUTED,
    ON_TIME_HELP,
    as_percent,
    filtered,
    footer,
    load,
    metadata,
    month_axis,
    month_mid,
    page_style,
    pct,
    percent_column,
    sidebar_filters,
    style,
    with_month_names,
)

page_style()

st.title("Which stations and lines perform worst?")
f = sidebar_filters()
min_stops = metadata()["min_stops_for_ranking"]
st.caption(
    f"Groups with fewer than {min_stops:,} counted arrivals are listed in the tables "
    "but not ranked. Every rate is shown with its number of stops."
)

RATES = ["punctuality_rate", "cancellation_rate"]
RATE_COLUMNS = {
    "punctuality_stops": st.column_config.NumberColumn("Arrivals counted", format="localized"),
    "punctuality_rate": percent_column("On time", help=ON_TIME_HELP),
    "cancellation_rate": percent_column("Cancelled"),
    "avg_arrival_delay_min": st.column_config.NumberColumn("Avg delay (min)", format="%.1f"),
    "rank": st.column_config.NumberColumn("Worst rank"),
}


def ranking_chart(ranked, label_col: str, title: str) -> go.Figure:
    """Horizontal bars, grey; the worst ranked group (computed from the data) in the accent."""
    data = ranked[ranked["ranked"]].sort_values("punctuality_rate", ascending=False)
    worst = data["punctuality_rate"].idxmin()
    colors = [ACCENT if i == worst else GREY_FILL for i in data.index]
    fig = go.Figure(
        go.Bar(
            x=data["punctuality_rate"],
            y=data[label_col],
            orientation="h",
            marker={"color": colors, "line": {"width": 0}},
            text=[pct(v) for v in data["punctuality_rate"]],
            textposition="outside",
            textfont={"color": MUTED},
            customdata=data[["punctuality_stops", "cancellation_rate"]],
            hovertemplate="%{y}<br>On time: %{x:.1%}<br>Arrivals counted: %{customdata[0]:,}"
            "<br>Cancelled: %{customdata[1]:.1%}<extra></extra>",
        )
    )
    fig.update_layout(bargap=0.3)
    fig.update_xaxes(title="Arrivals on time", tickformat=".0%", range=[0, 1.1])
    fig.update_yaxes(
        title=None, categoryorder="array", categoryarray=list(data[label_col]), showgrid=False
    )
    return style(fig, max(300, 26 * len(data) + 90), title)


# A segmented control instead of tabs: only the chosen view runs, so charts never get drawn
# inside a hidden tab with zero width (that left the compare charts blank).
view = (
    st.segmented_control(
        "View", ["Stations", "Lines", "Compare stations"], default="Stations",
        label_visibility="collapsed", key="view",
    )
    or "Stations"
)  # fmt: skip

if view == "Stations":
    df = filtered("agg_station_hour_daily", f)
    ranked = rank_groups(df, "station_id", min_stops)
    ranked = ranked.merge(load("dim_station")[["station_id", "station_name"]], on="station_id")
    if not ranked["ranked"].any():
        st.info("No station has enough stops in this selection to be ranked.")
    else:
        st.plotly_chart(
            ranking_chart(ranked, "station_name", "Arrivals on time by station"), width="stretch"
        )
    st.dataframe(
        as_percent(ranked, RATES)[
            [
                "rank",
                "station_name",
                "punctuality_stops",
                "punctuality_rate",
                "cancellation_rate",
                "avg_arrival_delay_min",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={"station_name": "Station", **RATE_COLUMNS},
    )

elif view == "Lines":
    lines = filtered("agg_line_station_daily", f)
    lines = lines[lines["train_category"].isin(CATEGORY_ORDER)]
    ranked = rank_groups(lines, "line_id", min_stops)
    ranked = ranked.merge(load("dim_line")[["line_id", "train_category"]], on="line_id")
    ranked["line_label"] = ranked["line_id"] + " · " + ranked["train_category"]
    st.caption(
        "Most long-distance trains (ICE, IC, EC and others) have no line number in the data, "
        "so they are grouped by train type. Long-distance lines that do have a number, such "
        "as FlixTrain lines, keep it. A line is measured only at its Hamburg stops."
    )
    if not ranked["ranked"].any():
        st.info("No line has enough stops in this selection to be ranked.")
    else:
        st.plotly_chart(
            ranking_chart(ranked, "line_label", "Arrivals on time by line"),
            width="stretch",
        )
    st.dataframe(
        as_percent(ranked, RATES)[
            [
                "rank",
                "line_id",
                "train_category",
                "punctuality_stops",
                "punctuality_rate",
                "cancellation_rate",
                "avg_arrival_delay_min",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={"line_id": "Line", "train_category": "Category", **RATE_COLUMNS},
    )

else:
    stations = load("dim_station").sort_values("station_name")
    names = dict(zip(stations["station_id"], stations["station_name"], strict=True))
    default = [s for s in ("hbf", "altona", "harburg") if s in names]
    picked = st.multiselect(
        "Stations to compare (up to 4)",
        list(names),
        default=default,
        format_func=names.get,
        max_selections=4,
    )
    if not picked:
        st.info("Pick at least one station to compare.")
    else:
        df = filtered("agg_station_hour_daily", f)
        df = df[df["station_id"].isin(picked)]
        if df.empty:
            st.info("The picked stations have no stops with the current filters.")
        else:
            df = df.assign(year_month=df["service_date"].astype(str).str[:7])
            monthly = group_rates(df, ["station_id", "year_month"])
            monthly["station_name"] = monthly["station_id"].map(names)
            # Small multiples: one chart per station, all with the same y-axis. The station
            # is the accent line; the other picked stations stay as thin grey context.
            low, high = monthly["punctuality_rate"].min(), monthly["punctuality_rate"].max()
            if pd.isna(low):  # no arrivals with a known delay, only cancellations
                low, high = 0.0, 1.0
            pad = max((high - low) * 0.1, 0.01)
            yrange = [max(0, low - pad), min(1, high + pad)]
            monthly["x"] = monthly["year_month"].map(month_mid)
            monthly["month_name"] = monthly["year_month"].map(month_name)
            cols = st.columns(min(len(picked), 2) if len(picked) == 4 else len(picked))
            for i, station_id in enumerate(picked):
                fig = go.Figure()
                for other in picked:
                    one = monthly[monthly["station_id"] == other]
                    main = other == station_id
                    fig.add_scatter(
                        x=one["x"],
                        y=one["punctuality_rate"],
                        mode="lines+markers" if main else "lines",
                        name=names[other],
                        line={"color": ACCENT if main else GREY_LINE, "width": 2 if main else 1},
                        marker={"size": 6, "color": ACCENT},
                        customdata=one[["punctuality_stops", "month_name"]],
                        hovertemplate="%{customdata[1]}<br>On time: %{y:.1%}"
                        "<br>Arrivals: %{customdata[0]:,}<extra>%{fullData.name}</extra>",
                    )
                # Draw the station's own line last, on top of the grey context lines.
                fig.data = tuple(sorted(fig.data, key=lambda t: t.name == names[station_id]))
                fig.update_yaxes(title=None, tickformat=".0%", nticks=5, range=yrange)
                month_axis(fig)
                style(fig, 260, names[station_id])
                cols[i % len(cols)].plotly_chart(fig, width="stretch")
            st.caption(
                "Each chart shows one station in dark blue; the other picked stations are "
                "the thin grey lines. All charts use the same y-axis."
            )
            st.dataframe(
                with_month_names(as_percent(monthly, RATES))[
                    [
                        "station_name",
                        "year_month",
                        "punctuality_stops",
                        "punctuality_rate",
                        "cancellation_rate",
                    ]
                ],
                hide_index=True,
                width="stretch",
                column_config={"station_name": "Station", "year_month": "Month", **RATE_COLUMNS},
            )

footer()
