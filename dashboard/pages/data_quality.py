"""Data quality: check results, missing hours and limitations."""

import plotly.graph_objects as go
import streamlit as st

from common import MAIN_COLOR, SECOND_COLOR, footer, load, metadata, monthly_summary

# Icon plus word, so the status never depends on colour alone.
STATUS_LABEL = {"pass": "✅ Pass", "warn": "⚠️ Warning", "fail": "❌ Failed"}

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
        "description": "What it checks",
        "details": "Details",
    },
)

st.subheader("Missing hours in the source data")
st.markdown(
    "The data collection skipped some hours. Those hours have almost no stops, so stop counts "
    "in these months are too low. This project detects them by comparing each hour with the "
    "median of the same weekday and hour, and compares the result with the list published by "
    "the dataset author."
)
missing = load("quality_missing_hours")
summary = monthly_summary()
fig = go.Figure()
fig.add_bar(
    x=summary["month"],
    y=summary["detected_missing_hours"],
    name="Detected here",
    marker_color=MAIN_COLOR,
    text=summary["detected_missing_hours"],
)
fig.add_bar(
    x=summary["month"],
    y=summary["source_reported_missing_hours"],
    name="Reported by dataset",
    marker_color=SECOND_COLOR,
    text=summary["source_reported_missing_hours"],
)
fig.update_traces(
    textposition="outside",
    marker_line_width=0,
    hovertemplate="%{x}<br>%{fullData.name}: %{y} hours<extra></extra>",
)
fig.update_layout(
    title="Missing hours per month",
    barmode="group",
    bargap=0.3,
    bargroupgap=0.1,
    height=360,
    yaxis={"title": "Hours"},
    xaxis={"title": None, "type": "category"},
    legend={"orientation": "h", "y": -0.15},
    margin={"l": 10, "r": 10, "t": 50, "b": 10},
)
st.plotly_chart(fig, width="stretch")

with st.expander(f"All {len(missing)} detected hours"):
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

st.subheader("Limitations")
st.markdown(
    """
- **No reasons.** The data says that a train was late or cancelled, never why.
- **Hamburg stations only.** A train counts once per Hamburg station it stops at, so S-Bahn
  lines with many stops dominate the totals.
- **Not Deutsche Bahn's official figure.** All operators are included and only Hamburg stops
  are counted.
- **Arrival delay** is computed from planned and actual arrival times. Some source rows have
  impossible values (for example an S-Bahn group on 2026-02-05 arriving about ten hours
  "early"); they are 0.04% of counted arrivals.
- **Daylight saving.** Times are German local time. On 2026-10-25 the hour 02:00 happened
  twice and both are counted in one hour.
- **Station list.** Only stations inside Hamburg's city limits; 57 stations from 60 station
  numbers, reviewed by hand. AKN stops such as Schnelsen are not in the source data.
"""
)
footer()
