"""Data quality: the checks and what they mean, missing hours and limitations."""

from html import escape

import pandas as pd
import streamlit as st

from hamburg_rail.metrics import month_name

from common import bridge, footer, load, metadata, monthly_summary, title

# Words, not colours, carry the status.
STATUS_LABEL = {"pass": "Passed", "warn": "Finding", "fail": "Failed"}

meta = metadata()
results = load("quality_results")
arrivals = int(load("agg_station_hour_daily")["punctuality_stops"].sum())
rows = results.set_index("check_id")["failing_rows"]


def share(count: float, total: float) -> str:
    """'0.64%', or 'less than 0.01%' for very small shares."""
    value = count / total
    return "less than 0.01%" if 0 < value < 0.0001 else f"{value:.2%}"


# One sentence per check that can report a finding: what it means for the numbers.
MEANING = {
    "rows_without_plan": "They have no planned time to compare with, so they are left out: "
    f"{share(rows['rows_without_plan'], meta['source_rows_hamburg'])} of the source rows.",
    "impossible_time_order": "The delay uses arrival times only, so this does not change the "
    "share of late arrivals.",
    "extreme_delays": "They are kept and count as late: "
    f"{share(rows['extreme_delays'], arrivals)} of all arrivals.",
    "negative_delays": "They are kept and count as on time: "
    f"{share(rows['negative_delays'], arrivals)} of all arrivals.",
    "missing_hours": "The number of stops is too low in these months. The rates change less, "
    "because missing hours are left out and not filled in.",
}


def details(row) -> str:
    """The recorded details, unless they only repeat the description."""
    same = row.details.lower() == row.description.lower()
    return "" if same else f": {escape(row.details)}"


found = results[results["status"] != "pass"].sort_values("status")  # fail before warn
passed = results[results["status"] == "pass"]
failed = int((results["status"] == "fail").sum())

bridge()
with st.container(key="board"):
    title(
        f"{len(found)} of {len(results)} checks found something",
        f"The checks ran on {meta['source_rows_hamburg']:,} source rows; "
        f"{meta['fact_rows']:,} train stops remain after cleaning. "
        + (
            f"{failed} of the findings should have stopped the pipeline."
            if failed
            else "None of the findings is serious enough to stop the pipeline."
        ),
    )
    items = "".join(
        f"<li><b>{escape(r.description)}</b><strong>{r.failing_rows:,}</strong>"
        f"<p>{MEANING.get(r.check_id, 'See the details of this check.')}</p>"
        f"<small>{STATUS_LABEL[r.status]}{details(r)}</small></li>"
        for r in found.itertuples()
    )
    st.html(f'<ul class="findings">{items}</ul>')

summary = monthly_summary()
high = max(
    summary["detected_missing_hours"].max(), summary["source_reported_missing_hours"].max(), 1
)


def hours_bar(value: int, kind: str) -> str:
    return (
        f'<span class="{kind}"><u style="width:{100 * value / high:.0f}%"></u>'
        f"<em>{value:.0f}</em></span>"
    )


hours = "".join(
    f"<li><b>{month_name(m.month)}</b>{hours_bar(m.source_reported_missing_hours, 'pub')}"
    f"{hours_bar(m.detected_missing_hours, 'own')}</li>"
    for m in summary.itertuples()
)
gap = summary.loc[summary["source_reported_missing_hours"].idxmax()]
gap_hours = int(gap["source_reported_missing_hours"])
gap_title = (
    f"{pd.Timestamp(gap['month'] + '-01'):%B %Y} misses {gap_hours} hours"
    if gap_hours
    else "No missing hours"
)
passed_items = "".join(f"<li>{escape(r.description)}</li>" for r in passed.itertuples())
stations = load("dim_station")

with st.container(key="main"):
    st.html(
        f'<div class="two"><section><h2>{gap_title}</h2>'
        "<p>Dark: hours missing in the source, counted by the dataset author for all of Germany. "
        "The Overview uses this number. Light: Hamburg hours with fewer than 20% of the usual "
        f'stops, counted by this project.</p><ul class="hours">{hours}</ul>'
        "<p>The two counts measure different things. When a collection run is skipped, the "
        "timetable for that hour often still arrives with another run, so the Hamburg stops are "
        "there. Very quiet night hours (fewer than 30 stops in a usual week) cannot be judged."
        "</p></section>"
        f"<section><h2>{len(passed)} checks passed</h2>"
        f'<ul class="lines ruled">{passed_items}</ul></section></div>'
    )
    missing = load("quality_missing_hours")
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
    st.html(
        '<h2>What the data cannot say</h2><ul class="lines limits">'
        "<li><b>No reasons.</b> The data says that a train was late or cancelled, never why.</li>"
        "<li><b>Hamburg stations only.</b> A train counts once per Hamburg station it stops at, "
        "so S-Bahn lines with many stops dominate the totals.</li>"
        "<li><b>Not Deutsche Bahn's official figure.</b> All operators are included and only "
        "Hamburg stops are counted.</li>"
        "<li><b>Impossible times.</b> Some source rows cannot be right, for example an S-Bahn "
        'group on 2026-02-05 that arrives about ten hours "early".</li>'
        "<li><b>Daylight saving.</b> Times are German local time. On 2026-10-25 the hour 02:00 "
        "happened twice and both are counted in one hour.</li>"
        f"<li><b>Station list.</b> Only stations inside Hamburg's city limits: {len(stations)} "
        f"stations from {int(stations['n_eva'].sum())} station numbers, reviewed by hand. AKN "
        "stops such as Schnelsen are not in the source data.</li></ul>"
    )
footer()
