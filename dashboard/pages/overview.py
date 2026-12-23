"""Overview: one year of late trains, the worst hour, the main line and the monthly numbers."""

from html import escape

import pandas as pd
import streamlit as st

from hamburg_rail.metrics import (
    apply_filters,
    category_headline,
    group_rates,
    month_name,
    monthly_summary_text,
    rank_groups,
    totals,
)

from charts import MAIN_LINE, axis, day_bars, heat, main_line, table
from common import (
    CATEGORY_ORDER,
    CATEGORY_TYPES,
    MANY_MISSING_HOURS,
    MIN_ARRIVALS,
    filter_line,
    footer,
    full_period,
    heat_cells,
    load,
    metadata,
    monthly_summary,
    no_stops,
    picked_types,
    sky,
    station_names,
    stop_empty,
)
from words import (
    delay_words,
    late_headline,
    pct,
    period_words,
    slot_words,
    train_noun,
)

LEAD = "Late means six minutes or more."
top = st.container(key="top")  # filled last: its headline needs the filters
board = st.container(key="board")
with board:
    f = filter_line()

names = station_names()
agg = load("agg_station_hour_daily")
df = apply_filters(agg, f)
if no_stops(df):
    with top:
        sky("No trains match this filter", LEAD)
    stop_empty()

# ---- The sky: the headline is about the category with the largest share of late arrivals.
types = picked_types()
by_category = group_rates(df, ["train_category"]).set_index("train_category")
by_category = by_category.reindex(CATEGORY_ORDER).dropna(subset=["planned_stops"])
judged = by_category.dropna(subset=["late_share"])
enough = judged[judged["punctuality_stops"] >= MIN_ARRIVALS]
with top:
    if judged.empty:
        sky("No arrival in this selection has a known delay", LEAD)
    else:
        worst = (judged if enough.empty else enough)["late_share"].idxmax()
        in_category = sorted(df.loc[df["train_category"] == worst, "train_type"].unique())
        place = "in Hamburg"
        if len(f.stations) == 1:
            place = f"at {names[f.stations[0]]}"
        elif f.stations:
            place = f"at {len(f.stations)} chosen stations"
        sky(
            late_headline(
                judged.loc[worst, "late_share"],
                train_noun(worst, [t for t in types if t in in_category]),
                place,
                f.start,
                f.end,
                whole=full_period(f),
            ),
            LEAD,
        )

# ---- The board: one bar per day for each kind of train.
df = df.assign(year_month=df["service_date"].astype(str).str[:7])
monthly = group_rates(df, ["year_month"])
# Missing hours as published by the dataset author (whole collection, all of Germany). See
# docs/data_quality.md for why this project's own Hamburg count differs.
missing = monthly_summary()[["month", "source_reported_missing_hours"]].rename(
    columns={"month": "year_month", "source_reported_missing_hours": "missing_hours"}
)
monthly = monthly.merge(missing, on="year_month", how="left").fillna({"missing_hours": 0})
gaps = list(monthly.loc[monthly["missing_hours"] >= MANY_MISSING_HOURS, "year_month"])
daily = group_rates(df, ["train_category", "service_date"])

with board:
    period = period_words(f.start, f.end)
    if f.start == f.end:
        lead = f"The bar shows {period}."
    else:
        lead = f"Each bar is one day {'from' if ' to ' in period else 'in'} {period}."
    lead += " Taller means more late arrivals."
    if gaps and len(monthly) > 1:
        lead += " In the lighter months the source misses many hours."
    elif gaps:
        lead += " The source misses many hours in this month."
    html = [
        f'<p class="lead">{lead}</p>',
        '<div class="head"><div>Train</div><div></div><div>Late</div><div>Cancelled</div></div>',
    ]
    for category, row in by_category.iterrows():
        own = [t for t in types if t in set(df.loc[df["train_category"] == category, "train_type"])]
        sub = ", ".join(own) if own else CATEGORY_TYPES[category]
        label = f"Late arrivals per day, {category}: {pct(row['late_share'])} over the selection"
        bars = day_bars(
            daily[daily["train_category"] == category], f.start, f.end, set(gaps), label
        )
        html.append(
            f'<div class="row"><div class="to"><b>{category}</b><span>{escape(sub)}</span></div>'
            f'{bars}<div class="late">{pct(row["late_share"])}</div>'
            f'<div class="cx">{pct(row["cancellation_rate"])}</div></div>'
        )
    html.append(
        f'<div class="head foot"><div></div>{axis(f.start, f.end)}<div></div><div></div></div>'
    )
    st.html("".join(html))

# ---- Below: worst hour on the left, main line on the right.
cells, limit = heat_cells(df, "late_share", "punctuality_stops")
known = cells.dropna(subset=["late_share"])
if known.empty:
    hour_title = "Too few trains to compare hours"
    hour_text = f"An hour needs at least {limit:,} arrivals in the selection."
elif known["late_share"].max() == 0:
    hour_title = "No late arrivals at any hour"
    hour_text = f"White: fewer than {limit:,} arrivals."
else:
    slot = known.loc[known["late_share"].idxmax()]
    several = cells["iso_weekday"].nunique() > 1
    where = slot_words(int(slot["iso_weekday"]), int(slot["planned_hour"]), several)
    hour_title = f"Worst {where}"
    hour_text = (
        f"{pct(slot['late_share'])} of arrivals in that hour are late. "
        "Darker means more late arrivals. White: too few trains."
    )

everywhere = apply_filters(agg, type(f)(f.start, f.end, (), f.train_types))
stations = rank_groups(everywhere, "station_id", metadata()["min_stops_for_ranking"])
on_line = [s for s, _ in MAIN_LINE if s]
line_text = (
    "Late arrivals along the main line, from Altona across the Elbe to Harburg. "
    "Each station has its own mix of trains."
)
if stations["ranked"].any():
    weakest = stations.iloc[0]
    line_title = f"{names[weakest['station_id']]} is the weakest station"
    if weakest["station_id"] not in on_line:
        line_text += f" {names[weakest['station_id']]} is on another line: "
        line_text += f"{pct(weakest['late_share'])} late."
else:
    line_title = "Along the main line"
rates = stations.set_index("station_id")
rates.loc[rates["punctuality_stops"] < MIN_ARRIVALS, "late_share"] = float("nan")

# ---- Then the months and the totals.
t = totals(df)
facts = []
if not judged.empty:
    facts.append(category_headline(judged.iloc[::-1].reset_index()))
    facts.append(
        f"All together: {pct(t['punctuality_rate'])} of {int(t['punctuality_stops']):,} arrivals "
        f"were on time. On average a train arrived {delay_words(t['avg_arrival_delay_min'])}."
    )
facts.append(
    f"{pct(t['cancellation_rate'])} of {int(t['planned_stops']):,} planned stops were cancelled. "
    "Cancelled stops are not part of the on-time rate: it counts only arrivals that ran."
)
with_rate = monthly.dropna(subset=["punctuality_rate"])
if len(with_rate) > 1:
    weak = with_rate.loc[with_rate["punctuality_rate"].idxmin(), "year_month"]
    month_title = f"{pd.Timestamp(weak + '-01'):%B %Y} was the weakest month"
    facts += monthly_summary_text(monthly, many_missing=MANY_MISSING_HOURS)
else:
    month_title = f"{period_words(f.start, f.end)} in numbers"
rows = [
    [
        month_name(m.year_month),
        f"{int(m.planned_stops):,}",
        f"{int(m.punctuality_stops):,}",
        pct(m.punctuality_rate),
        pct(m.cancellation_rate),
        "–" if pd.isna(m.avg_arrival_delay_min) else f"{m.avg_arrival_delay_min:.1f}",
        f"{m.missing_hours:.0f}",
    ]
    for m in monthly.itertuples()
]
header = [
    "Month", "Planned stops", "Arrivals counted", "On time", "Cancelled", "Average delay (min)",
    "Hours missing in the source",
]  # fmt: skip
rule = (
    f"Lighter months on the board miss {MANY_MISSING_HOURS} or more hours in the source, as "
    "published by the dataset. Their stop counts are too low. Data quality explains how missing "
    "hours are counted."
)
fact_list = "".join(f"<li>{escape(line)}</li>" for line in facts)

with st.container(key="main"):
    st.html(
        f'<div class="two"><section><h2>{hour_title}</h2><p>{hour_text}</p>'
        f"{heat(cells, 'late_share', 'punctuality_stops')}</section>"
        f"<section><h2>{escape(line_title)}</h2><p>{escape(line_text)}</p>"
        f"{main_line(rates, f.stations)}</section></div>"
        f'<div class="two"><section><h2>{month_title}</h2><p>{rule}</p>'
        f"{table(header, rows, small_screen_hides=(1, 2))}</section>"
        f'<section><h2>The selection in numbers</h2><ul class="lines">{fact_list}</ul>'
        "<p>Written from the filtered data with fixed rules, not by an AI model.</p>"
        "</section></div>"
    )

footer()
