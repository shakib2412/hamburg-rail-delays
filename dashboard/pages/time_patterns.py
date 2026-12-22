"""Time patterns: when are delays worst? Weekday-by-hour heatmap."""

import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates

from common import (
    SEQUENTIAL,
    as_percent,
    filtered,
    footer,
    metadata,
    page_style,
    pct,
    percent_column,
    sidebar_filters,
    style,
)

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

page_style()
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
cells.loc[cells[base] < min_cell, column] = float("nan")  # too few stops to show a rate

grid = cells.pivot(index="iso_weekday", columns="planned_hour", values=column)
stops = cells.pivot(index="iso_weekday", columns="planned_hour", values=base)
grid = grid.reindex(index=range(1, 8), columns=range(24))
stops = stops.reindex(index=range(1, 8), columns=range(24)).fillna(0)

fig = go.Figure(
    go.Heatmap(
        z=grid.values,
        x=[f"{h:02d}" for h in range(24)],
        y=WEEKDAYS,
        colorscale=[[i / (len(SEQUENTIAL) - 1), c] for i, c in enumerate(SEQUENTIAL)],
        zmin=0,
        xgap=2,
        ygap=2,
        customdata=stops.values,
        colorbar={"title": {"text": metric}, "tickformat": ".0%", "thickness": 12},
        hovertemplate="%{y} %{x}:00<br>" + metric + ": %{z:.1%}"
        "<br>Stops: %{customdata:,}<extra></extra>",
    )
)
worst = cells.dropna(subset=[column]).nlargest(5, column)
if not worst.empty:
    # Write the value into the worst cell of the current selection; computed, never fixed.
    # That cell is the darkest one, so the text is white (8.7:1 on the accent).
    top = worst.iloc[0]
    fig.add_annotation(
        x=f"{int(top['planned_hour']):02d}", y=WEEKDAYS[int(top["iso_weekday"]) - 1],
        text=f"<b>{pct(top[column])}</b>", showarrow=False, font={"color": "white", "size": 10},
    )  # fmt: skip
style(fig, 360, f"{metric} by weekday and planned hour (local time)")
fig.update_yaxes(autorange="reversed", title=None, showgrid=False)
fig.update_xaxes(title="Planned hour", dtick=1, showgrid=False)
st.plotly_chart(fig, width="stretch")
st.caption(
    f"Empty cells have fewer than {min_cell:,} stops in the selection. "
    "Hours follow German local time; the hour skipped in spring is simply absent."
)

if not worst.empty:
    st.subheader("Worst five slots")
    st.markdown(
        "\n".join(
            f"- **{WEEKDAYS[int(row['iso_weekday']) - 1]} {int(row['planned_hour']):02d}:00**: "
            f"{pct(row[column])} ({int(row[base]):,} stops)"
            for _, row in worst.iterrows()
        )
    )
    st.caption("The chart shows the value of the first slot in this list.")

with st.expander("Table view"):
    table = as_percent(cells, ["punctuality_rate", "cancellation_rate"])
    table = table.assign(weekday=table["iso_weekday"].map(lambda d: WEEKDAYS[int(d) - 1]))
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
            "punctuality_rate": percent_column("On time"),
            "cancellation_rate": percent_column("Cancelled"),
            "avg_arrival_delay_min": st.column_config.NumberColumn(
                "Avg delay (min)", format="%.1f"
            ),
        },
    )

footer()
