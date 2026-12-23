"""Times: at which hours and weekdays are trains late or cancelled?"""

import streamlit as st

from charts import heat
from common import (
    as_percent,
    bridge,
    filter_line,
    filtered,
    footer,
    heat_cells,
    percent_column,
    title,
)
from words import WEEKDAYS, pct, slot_words

bridge()
with st.container(key="board"):
    headline = st.container()
    f = filter_line()
    choice = st.segmented_control(
        "Show",
        ["Late arrivals", "Cancelled stops"],
        default="Late arrivals",
        label_visibility="collapsed",
        key="metric",
    )
late = choice != "Cancelled stops"
column, base = (
    ("late_share", "punctuality_stops") if late else ("cancellation_rate", "planned_stops")
)
noun, unit = ("late", "arrivals") if late else ("cancelled", "planned stops")

df = filtered("agg_station_hour_daily", f)
cells, limit = heat_cells(df, column, base)
worst = cells.dropna(subset=[column]).nlargest(5, column)
several = cells["iso_weekday"].nunique() > 1
with headline:
    if worst.empty:
        title("Too few trains to compare hours")
    elif worst[column].iloc[0] == 0:
        title(f"No {'late arrivals' if late else 'cancelled stops'} at any hour")
    else:
        top = worst.iloc[0]
        when = slot_words(int(top["iso_weekday"]), int(top["planned_hour"]), several)
        what = "Trains are late" if late else "Stops are cancelled"
        title(f"{what} most often {when}")

if late:
    meaning = "The numbers are the percentage of arrivals that are six minutes late or more."
else:
    meaning = "The numbers are the percentage of planned stops that were cancelled."
slots = "".join(
    f"<li><b>{WEEKDAYS[int(r.iso_weekday) - 1]} {int(r.planned_hour):02d}:00</b>, "
    f"{pct(getattr(r, column))} of {int(getattr(r, base)):,} {unit}</li>"
    for r in worst.itertuples()
)
with st.container(key="main"):
    st.html(
        f'<p>{meaning} Darker means more. <span class="only-small">Tap a field for its number. '
        f"</span>White: fewer than {limit:,} {unit}.</p>{heat(cells, column, base, numbers=True)}"
    )
    if not worst.empty:
        st.html(
            f'<h2>The five hours with the largest share {noun}</h2><ol class="slots">{slots}</ol>'
            "<p>Hours are the planned time in Germany. The hour skipped in spring is absent.</p>"
        )
    with st.expander("All hours as a table"):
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
                base: st.column_config.NumberColumn(unit.capitalize(), format="localized"),
                "punctuality_rate": percent_column("On time"),
                "cancellation_rate": percent_column("Cancelled"),
                "avg_arrival_delay_min": st.column_config.NumberColumn(
                    "Average delay (min)", format="%.1f"
                ),
            },
        )

footer()
