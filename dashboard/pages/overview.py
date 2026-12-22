"""Overview: key figures, monthly trend and a short summary generated from the data."""

import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates, monthly_summary_text, totals

from common import (
    CANCEL_HELP,
    DELAY_HELP,
    MAIN_COLOR,
    ON_TIME_HELP,
    SECOND_COLOR,
    filtered,
    footer,
    load,
    pct,
    sidebar_filters,
)

st.title("How punctual are trains at Hamburg stations?")
f = sidebar_filters()
df = filtered("agg_station_hour_daily", f)
t = totals(df)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Arrivals on time", pct(t["punctuality_rate"]), help=ON_TIME_HELP, border=True)
c2.metric("Stops cancelled", pct(t["cancellation_rate"]), help=CANCEL_HELP, border=True)
c3.metric(
    "Avg arrival delay", f"{t['avg_arrival_delay_min']:.1f} min", help=DELAY_HELP, border=True
)
c4.metric(
    "Planned stops",
    f"{int(t['planned_stops']):,}",
    border=True,
    help=f"{int(t['punctuality_stops']):,} arrivals in the punctuality base",
)

df = df.assign(year_month=df["service_date"].astype(str).str[:7])
monthly = group_rates(df, ["year_month"])
missing = load("quality_missing_hours").groupby("year_month").size().rename("missing_hours")
monthly = monthly.merge(missing, on="year_month", how="left").fillna({"missing_hours": 0})

st.subheader("Summary")
for line in monthly_summary_text(monthly):
    st.markdown(f"- {line}")
st.caption("Generated from the filtered data with fixed rules, not by an AI model.")


def month_chart(column: str, title: str, color: str, axis_title: str) -> go.Figure:
    hover = (
        "%{x}<br>" + axis_title + ": %{y:.1%}<br>Stops: %{customdata[0]:,}"
        "<br>Missing source hours: %{customdata[1]:.0f}<extra></extra>"
    )
    base = "punctuality_stops" if column == "punctuality_rate" else "planned_stops"
    fig = go.Figure(
        go.Scatter(
            x=monthly["year_month"],
            y=monthly[column],
            mode="lines+markers+text",
            line={"color": color, "width": 2},
            marker={"size": 8, "color": color},
            text=[pct(v) for v in monthly[column]],
            textposition="top center",
            customdata=monthly[[base, "missing_hours"]],
            hovertemplate=hover,
        )
    )
    fig.update_layout(
        title=title,
        height=340,
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        yaxis={"title": axis_title, "tickformat": ".0%", "rangemode": "tozero"},
        xaxis={"title": None, "type": "category"},
        showlegend=False,
    )
    return fig


left, right = st.columns(2)
left.plotly_chart(
    month_chart("punctuality_rate", "Arrivals on time per month", MAIN_COLOR, "On time"),
    width="stretch",
)
right.plotly_chart(
    month_chart("cancellation_rate", "Cancelled stops per month", SECOND_COLOR, "Cancelled"),
    width="stretch",
)

with st.expander("Monthly table"):
    table = monthly[
        [
            "year_month",
            "planned_stops",
            "punctuality_stops",
            "punctuality_rate",
            "cancellation_rate",
            "avg_arrival_delay_min",
            "missing_hours",
        ]
    ]
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "year_month": "Month",
            "planned_stops": st.column_config.NumberColumn("Planned stops", format="localized"),
            "punctuality_stops": st.column_config.NumberColumn(
                "Arrivals counted", format="localized"
            ),
            "punctuality_rate": st.column_config.NumberColumn("On time", format="percent"),
            "cancellation_rate": st.column_config.NumberColumn("Cancelled", format="percent"),
            "avg_arrival_delay_min": st.column_config.NumberColumn(
                "Avg delay (min)", format="%.2f"
            ),
            "missing_hours": st.column_config.NumberColumn("Missing source hours"),
        },
    )

st.caption(
    "Months with missing source hours have fewer stops than usual; see the Data quality page."
)
footer()
