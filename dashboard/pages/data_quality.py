"""Data quality: check results, missing hours and limitations."""

import plotly.graph_objects as go
import streamlit as st

from common import (
    ACCENT,
    GREY_FILL,
    MUTED,
    footer,
    load,
    metadata,
    month_axis,
    month_mid,
    monthly_summary,
    page_style,
    style,
)

# Words, not colours or emoji, carry the status.
STATUS_LABEL = {"pass": "Pass", "warn": "Warning", "fail": "Failed"}

page_style()
st.title("How much can I trust the data?")
meta = metadata()
st.markdown(
    f"The pipeline ran {len(load('quality_results'))} checks on {meta['source_rows_hamburg']:,} "
    f"Hamburg rows ({meta['fact_rows']:,} train stops after cleaning). Checks with severity "
    "**error** stop the pipeline; **warnings** are reported here."
)

results = load("quality_results")
results = results.assign(result=results["status"].map(STATUS_LABEL))
st.dataframe(
    results[["result", "check_id", "severity", "failing_rows", "description", "details"]],
    hide_index=True,
    width="stretch",
    column_config={
        "result": "Result",
        "check_id": "Check",
        "severity": "Severity",
        "failing_rows": st.column_config.NumberColumn("Rows", format="localized"),
        "description": st.column_config.TextColumn("What it checks", width="medium"),
        "details": st.column_config.TextColumn("Details", width="large"),
    },
)

st.subheader("Missing hours in the source data")
st.markdown(
    "The data collection skipped some hours. The dataset author publishes how many hours are "
    "missing per month, counted from the raw API responses for all of Germany. The Overview "
    "uses that number. This project also counts the Hamburg hours that have fewer than 20% of "
    "the usual stops for that weekday and hour. The two counts measure different things and "
    "do not have to match: when a collection run is skipped, the timetable for that hour often "
    "still arrives with another run, so Hamburg stops are still there; and very quiet night "
    "hours (fewer than 30 stops in a usual week) cannot be judged."
)
missing = load("quality_missing_hours")
summary = monthly_summary()
fig = go.Figure()
fig.add_bar(
    x=summary["month"].map(month_mid),
    y=summary["detected_missing_hours"],
    name="Hamburg hours with too few stops (this project)",
    marker_color=ACCENT,
    text=summary["detected_missing_hours"],
)
fig.add_bar(
    x=summary["month"].map(month_mid),
    y=summary["source_reported_missing_hours"],
    name="Missing hours published by the dataset",
    marker_color=GREY_FILL,
    text=summary["source_reported_missing_hours"],
)
fig.update_traces(
    textposition="outside",
    textfont={"color": MUTED},
    marker_line_width=0,
    hovertemplate="%{x|%b %Y}<br>%{fullData.name}: %{y} hours<extra></extra>",
)
style(fig, 360, "Missing hours per month")
fig.update_layout(
    barmode="group",
    bargap=0.3,
    bargroupgap=0.1,
    showlegend=True,
    legend={"orientation": "h", "y": -0.15, "font": {"color": MUTED}},
)
fig.update_yaxes(title="Hours")
month_axis(fig)
st.plotly_chart(fig, width="stretch")

with st.expander(f"All {len(missing)} Hamburg hours with too few stops"):
    st.dataframe(
        missing[["local_hour", "n_stops", "median_stops"]],
        hide_index=True,
        width="stretch",
        column_config={
            "local_hour": st.column_config.DatetimeColumn(
                "Hour (local)", format="YYYY-MM-DD HH:mm"
            ),
            "n_stops": "Stops in that hour",
            "median_stops": "Usual stops (median)",
        },
    )

early = int(results.set_index("check_id").loc["negative_delays", "failing_rows"])
arrivals = int(load("agg_station_hour_daily")["punctuality_stops"].sum())
stations = load("dim_station")
st.subheader("Limitations")
st.markdown(
    f"""
- **No reasons.** The data says that a train was late or cancelled, never why.
- **Hamburg stations only.** A train counts once per Hamburg station it stops at, so S-Bahn
  lines with many stops dominate the totals.
- **Not Deutsche Bahn's official figure.** All operators are included and only Hamburg stops
  are counted.
- **Arrival delay** is computed from planned and actual arrival times. Some source rows have
  impossible values (for example an S-Bahn group on 2026-02-05 arriving about ten hours
  "early"); they are {early / arrivals:.2%} of counted arrivals.
- **Daylight saving.** Times are German local time. On 2026-10-25 the hour 02:00 happened
  twice and both are counted in one hour.
- **Station list.** Only stations inside Hamburg's city limits; {len(stations)} stations from
  {int(stations["n_eva"].sum())} station numbers, reviewed by hand. AKN stops such as
  Schnelsen are not in the source data.
"""
)
footer()
