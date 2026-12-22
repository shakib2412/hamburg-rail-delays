"""Filter the additive aggregates and turn counts into rates (used by the dashboard).

The aggregates hold counts, so any filter can be applied first and the rates computed after,
from summed counts. Averaging rates of groups of different size would be wrong.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

COUNT_COLUMNS = [
    "planned_stops",
    "cancelled_stops",
    "punctuality_stops",
    "on_time_stops",
    "delayed_15_stops",
    "sum_arrival_delay_min",
]


@dataclass(frozen=True)
class Filters:
    start: date
    end: date  # inclusive
    stations: tuple[str, ...] = ()  # empty means all
    train_types: tuple[str, ...] = ()  # empty means all


def apply_filters(df: pd.DataFrame, f: Filters) -> pd.DataFrame:
    dates = pd.to_datetime(df["service_date"]).dt.date
    mask = (dates >= f.start) & (dates <= f.end)
    if f.stations:
        mask &= df["station_id"].isin(f.stations)
    if f.train_types:
        mask &= df["train_type"].isin(f.train_types)
    return df.loc[mask]


def add_rates(df: pd.DataFrame) -> pd.DataFrame:
    """Add punctuality, cancellation and delay columns computed from the counts."""
    out = df.copy()
    base = out["punctuality_stops"].where(out["punctuality_stops"] > 0)
    planned = out["planned_stops"].where(out["planned_stops"] > 0)
    out["punctuality_rate"] = out["on_time_stops"] / base
    out["cancellation_rate"] = out["cancelled_stops"] / planned
    out["late_share"] = 1 - out["punctuality_rate"]
    out["avg_arrival_delay_min"] = out["sum_arrival_delay_min"] / base
    return out


def group_rates(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sum the counts per group, then compute the rates."""
    grouped = df.groupby(by, as_index=False, observed=True)[COUNT_COLUMNS].sum()
    return add_rates(grouped)


def totals(df: pd.DataFrame) -> dict[str, float]:
    """Counts and rates over all rows."""
    summed = df[COUNT_COLUMNS].sum().to_frame().T
    return add_rates(summed).iloc[0].to_dict()


def rank_groups(df: pd.DataFrame, by: str, min_stops: int) -> pd.DataFrame:
    """Rates per group, worst punctuality first. Small groups are kept but not ranked."""
    g = group_rates(df, [by])
    g["ranked"] = g["punctuality_stops"] >= min_stops
    g["rank"] = g.loc[g["ranked"], "punctuality_rate"].rank(method="min").astype("Int64")
    return g.sort_values(["ranked", "punctuality_rate"], ascending=[False, True])


def monthly_summary_text(monthly: pd.DataFrame) -> list[str]:
    """A few plain sentences generated from monthly rates (no LLM involved)."""
    m = monthly.dropna(subset=["punctuality_rate"]).sort_values("year_month")
    if m.empty:
        return []
    best = m.loc[m["punctuality_rate"].idxmax()]
    worst = m.loc[m["punctuality_rate"].idxmin()]
    lines = [
        f"Best month: {best['year_month']} with {best['punctuality_rate']:.1%} of arrivals "
        f"on time ({int(best['punctuality_stops']):,} stops).",
        f"Weakest month: {worst['year_month']} with {worst['punctuality_rate']:.1%} "
        f"({int(worst['punctuality_stops']):,} stops).",
    ]
    if len(m) >= 6:
        first, last = m.head(3), m.tail(3)
        first_rate = first["on_time_stops"].sum() / first["punctuality_stops"].sum()
        last_rate = last["on_time_stops"].sum() / last["punctuality_stops"].sum()
        change = 100 * (last_rate - first_rate)
        direction = "higher" if change > 0 else "lower"
        lines.append(
            f"The last three months ({last_rate:.1%}) are {abs(change):.1f} percentage points "
            f"{direction} than the first three ({first_rate:.1%})."
        )
    top_cancel = m.loc[m["cancellation_rate"].idxmax()]
    lines.append(
        f"Most cancellations: {top_cancel['year_month']}, {top_cancel['cancellation_rate']:.1%} "
        f"of planned stops."
    )
    return lines
