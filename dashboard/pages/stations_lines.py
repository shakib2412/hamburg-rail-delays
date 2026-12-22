"""Stations and lines: ranking, comparison and filters."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates, rank_groups

from common import (
    CATEGORY_COLORS,
    CATEGORY_ORDER,
    MAIN_COLOR,
    ON_TIME_HELP,
    filtered,
    footer,
    load,
    metadata,
    pct,
    sidebar_filters,
)

st.title("Which stations and lines perform worst?")
f = sidebar_filters()
min_stops = metadata()["min_stops_for_ranking"]
st.caption(
    f"Groups with fewer than {min_stops:,} counted arrivals are listed in the tables "
    "but not ranked. Every rate is shown with its number of stops."
)

RATE_COLUMNS = {
    "punctuality_stops": st.column_config.NumberColumn("Arrivals counted", format="localized"),
    "punctuality_rate": st.column_config.NumberColumn(
        "On time", format="percent", help=ON_TIME_HELP
    ),
    "cancellation_rate": st.column_config.NumberColumn("Cancelled", format="percent"),
    "avg_arrival_delay_min": st.column_config.NumberColumn("Avg delay (min)", format="%.2f"),
    "rank": st.column_config.NumberColumn("Worst rank"),
}


def ranking_chart(ranked, label_col: str, title: str, color_col: str | None = None) -> go.Figure:
    data = ranked[ranked["ranked"]].sort_values("punctuality_rate", ascending=False)
    fig = px.bar(
        data,
        x="punctuality_rate",
        y=label_col,
        orientation="h",
        color=color_col,
        color_discrete_map=CATEGORY_COLORS,
        category_orders={color_col: CATEGORY_ORDER} if color_col else None,
        text=[pct(v) for v in data["punctuality_rate"]],
        custom_data=["punctuality_stops", "cancellation_rate"],
    )
    if not color_col:
        fig.update_traces(marker_color=MAIN_COLOR)
    fig.update_traces(
        textposition="outside",
        marker_line_width=0,
        hovertemplate="%{y}<br>On time: %{x:.1%}<br>Arrivals counted: %{customdata[0]:,}"
        "<br>Cancelled: %{customdata[1]:.1%}<extra></extra>",
    )
    fig.update_layout(
        title=title,
        height=max(300, 26 * len(data) + 90),
        bargap=0.25,
        margin={"l": 10, "r": 40, "t": 50, "b": 10},
        legend_title_text=None,
        xaxis={"title": "Arrivals on time", "tickformat": ".0%", "range": [0, 1.08]},
        yaxis={"title": None, "categoryorder": "array", "categoryarray": list(data[label_col])},
        legend={"orientation": "h", "y": -0.12},
    )
    return fig


stations_tab, lines_tab, compare_tab = st.tabs(["Stations", "Lines", "Compare stations"])

with stations_tab:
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
        ranked[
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

with lines_tab:
    lines = filtered("agg_line_station_daily", f)
    lines = lines[lines["train_category"].isin(CATEGORY_ORDER)]
    ranked = rank_groups(lines, "line_id", min_stops)
    ranked = ranked.merge(load("dim_line")[["line_id", "train_category"]], on="line_id")
    st.caption(
        "Long-distance trains have no line number in the data, so they are grouped by train "
        "type (ICE, IC, ...). A line is measured only at its Hamburg stops."
    )
    if not ranked["ranked"].any():
        st.info("No line has enough stops in this selection to be ranked.")
    else:
        st.plotly_chart(
            ranking_chart(ranked, "line_id", "Arrivals on time by line", "train_category"),
            width="stretch",
        )
    st.dataframe(
        ranked[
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

with compare_tab:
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
            fig = px.line(
                monthly,
                x="year_month",
                y="punctuality_rate",
                color="station_name",
                markers=True,
                custom_data=["punctuality_stops"],
                category_orders={"station_name": [names[s] for s in picked]},
                color_discrete_sequence=["#257de0", "#f47230", "#00b894", "#f2a600"],
            )
            fig.update_traces(
                line_width=2,
                marker_size=8,
                hovertemplate="%{x}<br>On time: %{y:.1%}<br>Arrivals: %{customdata[0]:,}"
                "<extra>%{fullData.name}</extra>",
            )
            fig.update_layout(
                title="Arrivals on time per month",
                height=380,
                legend_title_text=None,
                yaxis={"title": "On time", "tickformat": ".0%"},
                xaxis={"title": None, "type": "category"},
                margin={"l": 10, "r": 10, "t": 50, "b": 10},
                legend={"orientation": "h", "y": -0.15},
            )
            st.plotly_chart(fig, width="stretch")
            st.dataframe(
                monthly[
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
