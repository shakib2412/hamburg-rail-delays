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


def weakest_numbered_lines(
    lines: pd.DataFrame, dim_line: pd.DataFrame, min_stops: int, n: int = 5
) -> pd.DataFrame:
    """The n weakest ranked lines that have a real line number, from any train category.

    Most long-distance trains have no line number, so their line_id is the train type
    (ICE, IC, ...). Some long-distance lines, such as FlixTrain, do carry a number.
    """
    ranked = rank_groups(lines, "line_id", min_stops)
    ranked = ranked[ranked["ranked"]].merge(
        dim_line[["line_id", "train_category", "has_line_number"]], on="line_id"
    )
    return ranked[ranked["has_line_number"]].nsmallest(n, "punctuality_rate")


def month_name(year_month: str) -> str:
    """'2026-04' -> 'Apr 2026', the one month format used in the dashboard."""
    return pd.Timestamp(f"{year_month}-01").strftime("%b %Y")


def _span(months: pd.DataFrame) -> str:
    """'Sep 2026 to Nov 2026' for the first and last month of a sorted frame."""
    first, last = months["year_month"].iloc[0], months["year_month"].iloc[-1]
    return f"{month_name(first)} to {month_name(last)}"


def _month_note(row: pd.Series, many_missing: int | None) -> str:
    """'(702,369 stops)', plus a warning when the source misses many hours that month."""
    note = f"{int(row['punctuality_stops']):,} stops"
    hours = row.get("missing_hours", 0)
    if many_missing is not None and pd.notna(hours) and hours >= many_missing:
        note += f"; {int(hours)} hours of source data missing"
    return f"({note})"


def monthly_summary_text(monthly: pd.DataFrame, many_missing: int | None = None) -> list[str]:
    """A few plain sentences generated from monthly rates (no LLM involved).

    With `many_missing`, the best and the weakest month say so when the source misses at least
    that many hours in them (needs a `missing_hours` column).
    """
    m = monthly.dropna(subset=["punctuality_rate"]).sort_values("year_month")
    if m.empty:
        return []
    best = m.loc[m["punctuality_rate"].idxmax()]
    worst = m.loc[m["punctuality_rate"].idxmin()]
    lines = [
        f"Best month: {month_name(best['year_month'])} with {best['punctuality_rate']:.1%} of "
        f"arrivals on time {_month_note(best, many_missing)}.",
        f"Weakest month: {month_name(worst['year_month'])} with "
        f"{worst['punctuality_rate']:.1%} {_month_note(worst, many_missing)}.",
    ]
    if len(m) >= 6:
        first, last = m.head(3), m.tail(3)
        first_rate = first["on_time_stops"].sum() / first["punctuality_stops"].sum()
        last_rate = last["on_time_stops"].sum() / last["punctuality_stops"].sum()
        lines.append(
            f"{_span(last)}: {last_rate:.1%} on time; {_span(first)}: {first_rate:.1%}. These are "
            "different seasons, so the difference is not proof of a trend."
        )
    top_cancel = m.loc[m["cancellation_rate"].idxmax()]
    lines.append(
        f"Most cancellations: {month_name(top_cancel['year_month'])}, "
        f"{top_cancel['cancellation_rate']:.1%} of planned stops."
    )
    return lines


def category_headline(by_category: pd.DataFrame) -> str:
    """One sentence with the on-time rate per train category, in the given row order.

    Needs `train_category`, `punctuality_rate` and `punctuality_stops`. Rows without a rate are
    skipped. With one category the sentence names the number of arrivals instead.
    """
    rows = by_category.dropna(subset=["punctuality_rate"])
    if rows.empty:
        return ""
    if len(rows) == 1:
        row = rows.iloc[0]
        return (
            f"{row['train_category']}: {row['punctuality_rate']:.1%} of "
            f"{int(row['punctuality_stops']):,} arrivals on time."
        )
    parts = []
    for i, row in enumerate(rows.itertuples()):
        name = (
            row.train_category
            if i == 0 or row.train_category == "S-Bahn"
            else row.train_category.lower()
        )
        parts.append(f"{name} {row.punctuality_rate:.1%}" + (" on time" if i == 0 else ""))
    return ", ".join(parts) + "."
