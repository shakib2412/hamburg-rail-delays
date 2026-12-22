"""Overview: key figures, monthly trend and a short summary generated from the data."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from hamburg_rail.metrics import group_rates, monthly_summary_text, totals

from common import (
    ACCENT,
    BAND,
    CANCEL_HELP,
    DELAY_HELP,
    GREY_LINE,
    INK,
    MANY_MISSING_HOURS,
    MUTED,
    ON_TIME_HELP,
    filtered,
    footer,
    load,
    month_axis,
    month_mid,
    page_style,
    pct,
    sidebar_filters,
    style,
)

page_style()
st.title("How punctual are trains at Hamburg stations?")
f = sidebar_filters()
df = filtered("agg_station_hour_daily", f)
t = totals(df)

with st.container(key="kpis"):
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Arrivals on time", pct(t["punctuality_rate"]), help=ON_TIME_HELP, border=True)
    c2.metric("Stops cancelled", pct(t["cancellation_rate"]), help=CANCEL_HELP, border=True)
    c3.metric("Avg delay", f"{t['avg_arrival_delay_min']:.1f} min", help=DELAY_HELP, border=True)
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
monthly["label"] = monthly["year_month"].map(month_mid)


def month_chart(column: str, title: str, axis_title: str, worst: str, main: bool) -> go.Figure:
    """Monthly line. The worst month and the latest month are labelled; both are computed
    from the filtered data. Months with many missing source hours get an open marker."""
    base = "punctuality_stops" if column == "punctuality_rate" else "planned_stops"
    data = monthly.dropna(subset=[column])
    gappy = data["missing_hours"] >= MANY_MISSING_HOURS
    hover = (
        "%{customdata[2]}<br>" + axis_title + ": %{y:.1%}<br>Stops: %{customdata[0]:,}"
        "<br>Missing source hours: %{customdata[1]:.0f}<extra></extra>"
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
            customdata=data[[base, "missing_hours", "year_month"]],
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
with st.container(key="summary"):
    st.subheader("Summary")
    st.markdown("\n".join(f"- {line}" for line in monthly_summary_text(monthly)))
    st.caption("Generated from the filtered data with fixed rules, not by an AI model.")
st.plotly_chart(
    month_chart("cancellation_rate", "Stops cancelled per month", "Cancelled", "max", main=False),
    width="stretch",
)
st.caption(
    "Labels show the weakest month in the current selection (fewest on time, most "
    "cancelled) and the latest month. Grey bands with open markers: at least "
    f"{MANY_MISSING_HOURS} hours of source data were detected as missing that month (number "
    "on top), so its stop count is too low; the rate is less affected. Details on the Data "
    "quality page."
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

footer()
