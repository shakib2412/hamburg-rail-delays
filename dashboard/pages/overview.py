"""Overview: key figures, monthly trend and a short summary generated from the data."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import (
    category_headline,
    group_rates,
    month_name,
    monthly_summary_text,
    totals,
)

from common import (
    ACCENT,
    BAND,
    CANCEL_HELP,
    CATEGORY_ORDER,
    DELAY_HELP,
    GREY_FILL,
    GREY_LINE,
    INK,
    MANY_MISSING_HOURS,
    MUTED,
    ON_TIME_HELP,
    as_percent,
    filtered,
    footer,
    month_axis,
    month_mid,
    monthly_summary,
    page_style,
    pct,
    percent_column,
    sidebar_filters,
    style,
    with_month_names,
)

page_style()
st.title("How punctual are trains at Hamburg stations?")
f = sidebar_filters()
df = filtered("agg_station_hour_daily", f)
t = totals(df)
by_category = group_rates(df, ["train_category"])
by_category = by_category[by_category["train_category"].isin(CATEGORY_ORDER)]
by_category = (
    by_category.set_index("train_category")
    .reindex(CATEGORY_ORDER)
    .dropna(subset=["punctuality_rate"])
    .reset_index()
)
headline = category_headline(by_category)
if headline:
    # Non-breaking hyphens keep "long-distance" and "S-Bahn" on one line on a phone.
    headline = headline.replace("-", "\u2011")
    st.markdown(f'<p class="headline">{headline}</p>', unsafe_allow_html=True)

with st.container(key="kpis"):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Arrivals on time", pct(t["punctuality_rate"]), help=ON_TIME_HELP, border=True)
    c2.metric("Stops cancelled", pct(t["cancellation_rate"]), help=CANCEL_HELP, border=True)
    delay = t["avg_arrival_delay_min"]
    delay_text = "–" if pd.isna(delay) else f"{delay:.1f} min"
    c3.metric("Avg delay", delay_text, help=DELAY_HELP, border=True)
    c4.metric(
        "Planned stops",
        f"{int(t['planned_stops']):,}",
        border=True,
        help=f"{int(t['punctuality_stops']):,} arrivals in the punctuality base",
    )
st.caption(
    "Cancelled stops are not part of the on-time rate: it counts only arrivals that ran. "
    "Cancellations have their own rate."
)

df = df.assign(year_month=df["service_date"].astype(str).str[:7])
monthly = group_rates(df, ["year_month"])
# Missing hours as published by the dataset author (whole collection, all of Germany). See
# docs/data_quality.md for why this project's own Hamburg count differs.
missing = monthly_summary()[["month", "source_reported_missing_hours"]].rename(
    columns={"month": "year_month", "source_reported_missing_hours": "missing_hours"}
)
monthly = monthly.merge(missing, on="year_month", how="left").fillna({"missing_hours": 0})
monthly["month_name"] = monthly["year_month"].map(month_name)
monthly["label"] = monthly["year_month"].map(month_mid)


def month_chart(column: str, title: str, axis_title: str, worst: str, main: bool) -> go.Figure:
    """Monthly line. The worst month and the latest month are labelled; both are computed
    from the filtered data. Months with many missing source hours get an open marker."""
    base = "punctuality_stops" if column == "punctuality_rate" else "planned_stops"
    data = monthly.dropna(subset=[column])
    gappy = data["missing_hours"] >= MANY_MISSING_HOURS
    hover = (
        "%{customdata[2]}<br>" + axis_title + ": %{y:.1%}<br>Stops: %{customdata[0]:,}"
        "<br>Hours missing in the source: %{customdata[1]:.0f}<extra></extra>"
    )
    color = ACCENT if main else GREY_LINE
    fig = go.Figure(
        go.Scatter(
            x=data["label"],
            y=data[column],
            mode="lines+markers",
            line={"color": color, "width": 2},
            marker={
                "size": 8,
                "color": ["white" if g else color for g in gappy],
                "line": {"color": color, "width": 2},
            },
            customdata=data[[base, "missing_hours", "month_name"]],
            hovertemplate=hover,
        )
    )
    if data.empty:
        return style(fig, 300, title)
    pick = data[column].idxmin() if worst == "min" else data[column].idxmax()
    if worst == "max":
        fig.add_trace(go.Scatter(
            x=[data.loc[pick, "label"]], y=[data.loc[pick, column]], mode="markers",
            marker={"size": 10, "color": ACCENT}, hoverinfo="skip",
        ))  # fmt: skip
    values = list(data[column])
    labelled = {pick: ACCENT, data.index[-1]: INK}
    for pos, (idx, row) in enumerate(data.iterrows()):
        if idx in labelled:
            # Text on the side away from the line: below a dip, above a peak.
            near = values[max(pos - 1, 0) : pos + 2]
            sign = -1 if row[column] < sum(near) / len(near) else 1
            fig.add_annotation(
                x=row["label"], y=row[column], text=f"<b>{pct(row[column])}</b>",
                showarrow=False, yshift=sign * 16, font={"color": labelled[idx], "size": 13},
            )  # fmt: skip
        if gappy.loc[idx]:
            # A light band behind the month, with the number of missing hours on top.
            start = pd.Timestamp(row["year_month"] + "-01")
            fig.add_vrect(
                x0=start, x1=start + pd.offsets.MonthBegin(1), fillcolor=BAND,
                line_width=0, layer="below",
            )  # fmt: skip
            fig.add_annotation(
                x=row["label"], y=1, yref="paper", yanchor="top", showarrow=False,
                text=f"{row['missing_hours']:.0f} h", font={"color": MUTED, "size": 10},
            )  # fmt: skip
    low, high = data[column].min(), data[column].max()
    pad = max((high - low) * 0.45, 0.01)
    yrange = [max(0, low - pad), min(1, high + pad)] if main else [0, high + pad]
    fig.update_yaxes(tickformat=".0%", range=yrange, title=None, nticks=5)
    month_axis(fig)
    return style(fig, 320 if main else 240, title)


st.plotly_chart(
    month_chart("punctuality_rate", "Arrivals on time per month", "On time", "min", main=True),
    width="stretch",
)
st.caption(
    f"Grey band: the source misses {MANY_MISSING_HOURS} or more hours that month (number on "
    "top, as published by the dataset); its point is hollow and its stop count is too low."
)
with st.container(key="summary"):
    st.subheader("Summary")
    lines = monthly_summary_text(monthly, many_missing=MANY_MISSING_HOURS)
    st.markdown("\n".join(f"- {line}" for line in lines))
    st.caption("Generated from the filtered data with fixed rules, not by an AI model.")


def category_chart(by_category) -> go.Figure:
    """On-time rate per train category, with the number of arrivals behind each rate."""
    data = by_category.iloc[::-1]  # Plotly draws the first bar at the bottom
    worst = data["punctuality_rate"].idxmin()
    fig = go.Figure(
        go.Bar(
            x=data["punctuality_rate"],
            # Category and arrival count on the left, so the bar label stays short on a phone.
            y=[
                f"{c}<br><span style='font-size:11px'>{int(n):,} arrivals</span>"
                for c, n in zip(data["train_category"], data["punctuality_stops"], strict=True)
            ],
            orientation="h",
            marker={"color": [ACCENT if i == worst else GREY_FILL for i in data.index]},
            text=[pct(r) for r in data["punctuality_rate"]],
            textposition="outside",
            textfont={"color": MUTED},
            cliponaxis=False,
            hovertemplate="On time: %{x:.1%}<extra></extra>",
        )
    )
    fig.update_xaxes(tickformat=".0%", range=[0, 1.15], showgrid=False, showticklabels=False)
    fig.update_yaxes(showgrid=False, title=None)
    return style(fig, 64 + 48 * len(data), "Arrivals on time by train category")


if not by_category.empty:
    st.plotly_chart(category_chart(by_category), width="stretch")

st.plotly_chart(
    month_chart("cancellation_rate", "Stops cancelled per month", "Cancelled", "max", main=False),
    width="stretch",
)
st.caption(
    "Labels show the weakest month in the current selection (fewest on time, most "
    "cancelled) and the latest month. How missing hours are counted: Data quality page."
)

with st.expander("Monthly table"):
    table = with_month_names(as_percent(monthly, ["punctuality_rate", "cancellation_rate"]))[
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
            "punctuality_rate": percent_column("On time"),
            "cancellation_rate": percent_column("Cancelled"),
            "avg_arrival_delay_min": st.column_config.NumberColumn(
                "Avg delay (min)", format="%.1f"
            ),
            "missing_hours": st.column_config.NumberColumn("Hours missing in the source"),
        },
    )

footer()
