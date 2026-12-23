"""Stations and lines: one sorted list like a departure board, and a comparison of stations."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates, month_name, rank_groups

from charts import departure_board, strip
from common import (
    BOARD,
    BOARD_LINE,
    BOARD_TEXT,
    CATEGORY_ORDER,
    LATE,
    MIN_ARRIVALS,
    bridge,
    filter_line,
    filtered,
    footer,
    load,
    metadata,
    station_names,
    title,
)

bridge()
board = st.container(key="board")
with board:
    headline = st.container()  # filled when the data of the chosen view is known
    f = filter_line()
    # A segmented control instead of tabs: only the chosen view runs, so charts never get drawn
    # inside a hidden tab with zero width (that left the compare charts blank).
    view = (
        st.segmented_control(
            "View", ["Stations", "Lines", "Compare stations"], default="Stations",
            label_visibility="collapsed", key="view",
        )
        or "Stations"
    )  # fmt: skip
names = station_names()
min_stops = metadata()["min_stops_for_ranking"]


def show_list(df: pd.DataFrame, key: str, label: dict, note: dict, what: str) -> None:
    """The departure board for stations or lines, worst first."""
    ranked = rank_groups(df, key, min_stops)
    by_day = pd.to_datetime(df["service_date"])
    df = df.assign(year_month=by_day.dt.strftime("%Y-%m"))
    monthly = group_rates(df, [key, "year_month"])
    # One bar per week, or per day when the selection is short.
    days = (f.end - f.start).days + 1
    step = 7 if days > 60 else 1
    df["bucket"] = (by_day - pd.Timestamp(f.start)).dt.days // step
    buckets = group_rates(df, [key, "bucket"])
    solid = buckets[
        buckets[key].isin(ranked.loc[ranked["ranked"], key])
        & (buckets["punctuality_stops"] >= MIN_ARRIVALS)
    ]
    high = solid["late_share"].max()
    top = max(-(-high * 10 // 1) / 10, 0.1) if pd.notna(high) else 1.0  # up to the next 10 %
    count = (days - 1) // step + 1
    strips = {
        k: strip(g.set_index("bucket")["late_share"].reindex(range(count)), top)
        for k, g in buckets.groupby(key)
    }
    months = {k: g.sort_values("year_month") for k, g in monthly.groupby(key)}
    rows = ranked.assign(
        key=ranked[key],
        name=ranked[key].map(label),
        note=ranked[key].map(lambda k: note.get(k, "")),
    )
    with headline:
        if ranked["ranked"].any():
            title(f"{rows.iloc[0]['name']} is the weakest {what}")
        else:
            title(f"No {what} has enough arrivals to be ranked")
    small = int((~ranked["ranked"]).sum())
    text = f"Sorted by late arrivals, {len(ranked)} {what}s. Select a row to see its months. "
    bar = "week" if step == 7 else "day"
    text += f"Each small bar is one {bar}; full height is {top:.0%} late"
    text += ", the same for all rows."
    if small:
        text += (
            f" Without a number: fewer than {min_stops:,} arrivals, too few for a rank "
            f"({small} of {len(ranked)})."
        )
    if key == "line_id":
        text += (
            " Most long-distance trains have no line number in the data, so they are grouped by "
            "train type. A line is measured only at its Hamburg stops."
        )
    st.html(f'<p class="lead">{text}</p>' + departure_board(rows, strips, months, what, bar))


def compare() -> None:
    """Small multiples: one chart per station, all with the same y-axis."""
    with headline:
        title("Compare stations month by month")
    default = [s for s in ("hbf", "altona", "harburg") if s in names]
    picked = st.multiselect(
        "Stations to compare (up to 4)",
        list(names),
        default=default,
        format_func=names.get,
        max_selections=4,
    )
    if not picked:
        st.html('<p class="lead">Pick at least one station to compare.</p>')
        return
    df = filtered("agg_station_hour_daily", f)
    df = df[df["station_id"].isin(picked)]
    if df.empty:
        st.html('<p class="lead">The picked stations have no stops with the current filters.</p>')
        return
    df = df.assign(year_month=df["service_date"].astype(str).str[:7])
    monthly = group_rates(df, ["station_id", "year_month"])
    high = monthly["late_share"].max()
    yrange = [0, 1.0 if pd.isna(high) else max(high * 1.1, 0.02)]
    monthly["x"] = pd.to_datetime(monthly["year_month"] + "-15")
    monthly["month_name"] = monthly["year_month"].map(month_name)
    cols = st.columns(min(len(picked), 2) if len(picked) == 4 else len(picked))
    for i, station_id in enumerate(picked):
        fig = go.Figure()
        # The station's own line is drawn last, on top of the pale context lines.
        for other in sorted(picked, key=lambda s: s == station_id):
            one = monthly[monthly["station_id"] == other]
            main = other == station_id
            fig.add_scatter(
                x=one["x"],
                y=one["late_share"],
                mode="lines+markers" if main else "lines",
                name=names[other],
                line={"color": LATE if main else "#8FAAAD", "width": 3 if main else 1},
                marker={"size": 7, "color": LATE},
                customdata=one[["punctuality_stops", "month_name"]],
                hovertemplate="%{customdata[1]}<br>Late: %{y:.1%}"
                "<br>Arrivals: %{customdata[0]:,}<extra>%{fullData.name}</extra>",
            )
        fig.update_layout(
            height=280,
            title={"text": names[station_id], "font": {"size": 20, "color": "#fff"}, "x": 0},
            font={"family": "Overpass, sans-serif", "color": BOARD_TEXT, "size": 15},
            paper_bgcolor=BOARD,
            plot_bgcolor=BOARD,
            margin={"l": 8, "r": 16, "t": 48, "b": 8},
            hoverlabel={"bgcolor": "#fff", "font": {"color": "#14292E"}},
            showlegend=False,
        )
        fig.update_yaxes(
            title=None, tickformat=".0%", nticks=5, range=yrange, gridcolor=BOARD_LINE,
            zeroline=False, automargin=True,
        )  # fmt: skip
        # No fixed tick step, so Plotly shows fewer month labels on a phone.
        fig.update_xaxes(
            type="date", tickformat="%b", ticklabelmode="period", tickangle=0, showgrid=False,
            linecolor=BOARD_LINE, automargin=True,
        )  # fmt: skip
        cols[i % len(cols)].plotly_chart(
            fig, width="stretch", theme=None, config={"displayModeBar": False}
        )
    st.html(
        '<p class="lead">Share of late arrivals per month. Each chart shows one station in '
        "yellow; the other picked stations are the thin pale lines. All charts use the same "
        "scale. The numbers behind the lines are in the list under Stations.</p>"
    )


with board:
    if view == "Stations":
        show_list(filtered("agg_station_hour_daily", f), "station_id", names, {}, "station")
    elif view == "Lines":
        lines = filtered("agg_line_station_daily", f)
        lines = lines[lines["train_category"].isin(CATEGORY_ORDER)]
        dim = load("dim_line").set_index("line_id")["train_category"]
        show_list(lines, "line_id", {i: i for i in dim.index}, dim.to_dict(), "line")
    else:
        compare()

footer()
