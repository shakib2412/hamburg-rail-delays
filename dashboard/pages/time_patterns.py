"""Time patterns: when are delays worst? Weekday-by-hour heatmap."""

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates

from common import SEQUENTIAL_BLUE, filtered, footer, metadata, pct, sidebar_filters

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

st.title("At which hours and weekdays are delays worst?")
f = sidebar_filters()
df = filtered("agg_station_hour_daily", f)
min_cell = max(50, metadata()["min_stops_for_ranking"] // 10)

metric = st.segmented_control(
    "Show",
    ["Late arrivals", "Cancelled stops"],
    default="Late arrivals",
    help="Late: 6 minutes or more after the planned arrival. Darker means worse.",
)
metric = metric or "Late arrivals"
column, base = (
    ("late_share", "punctuality_stops")
    if metric == "Late arrivals"
    else ("cancellation_rate", "planned_stops")
)

weekday = df["service_date"].map(lambda d: d.isoweekday())
cells = group_rates(df.assign(iso_weekday=weekday), ["iso_weekday", "planned_hour"])
cells.loc[cells[base] < min_cell, column] = np.nan  # too few stops to show a rate

grid = cells.pivot(index="iso_weekday", columns="planned_hour", values=column)
stops = cells.pivot(index="iso_weekday", columns="planned_hour", values=base)
grid = grid.reindex(index=range(1, 8), columns=range(24))
stops = stops.reindex(index=range(1, 8), columns=range(24)).fillna(0)

fig = go.Figure(
    go.Heatmap(
        z=grid.values,
        x=[f"{h:02d}" for h in range(24)],
        y=WEEKDAYS,
        colorscale=[[i / (len(SEQUENTIAL_BLUE) - 1), c] for i, c in enumerate(SEQUENTIAL_BLUE)],
        zmin=0,
        xgap=2,
        ygap=2,
        customdata=stops.values,
        colorbar={"title": metric, "tickformat": ".0%"},
        hovertemplate="%{y} %{x}:00<br>" + metric + ": %{z:.1%}"
        "<br>Stops: %{customdata:,}<extra></extra>",
    )
)
fig.update_layout(
    title=f"{metric} by weekday and planned hour (local time)",
    height=360,
    yaxis={"autorange": "reversed", "title": None},
    xaxis={"title": "Planned hour", "dtick": 1},
    margin={"l": 10, "r": 10, "t": 50, "b": 10},
)
st.plotly_chart(fig, width="stretch")
st.caption(
    f"Empty cells have fewer than {min_cell:,} stops in the selection. "
    "Hours follow German local time; the hour skipped in spring is simply absent."
)

worst = cells.dropna(subset=[column]).nlargest(5, column)
if not worst.empty:
    st.subheader("Worst five slots")
    for _, row in worst.iterrows():
        st.markdown(
            f"- **{WEEKDAYS[int(row['iso_weekday']) - 1]} {int(row['planned_hour']):02d}:00**: "
            f"{pct(row[column])} ({int(row[base]):,} stops)"
        )

with st.expander("Table view"):
    table = cells.assign(weekday=cells["iso_weekday"].map(lambda d: WEEKDAYS[int(d) - 1]))
    st.dataframe(
        table[
            [
                "weekday",
                "planned_hour",
                base,
                "punctuality_rate",
                "cancellation_rate",
                "avg_arrival_delay_min",
            ]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "weekday": "Weekday",
            "planned_hour": "Hour",
            base: st.column_config.NumberColumn("Stops", format="localized"),
            "punctuality_rate": st.column_config.NumberColumn("On time", format="percent"),
            "cancellation_rate": st.column_config.NumberColumn("Cancelled", format="percent"),
            "avg_arrival_delay_min": st.column_config.NumberColumn(
                "Avg delay (min)", format="%.2f"
            ),
        },
    )

footer()
