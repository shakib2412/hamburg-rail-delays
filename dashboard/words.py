"""Sentences for the dashboard. Every number and every name in them comes from the data."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_NAMES = [
    "Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays",
]  # fmt: skip
NUMBER_WORDS = {
    3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten",
    11: "eleven", 12: "twelve",
}  # fmt: skip


def pct(value: float) -> str:
    return "–" if pd.isna(value) else f"{value:.1%}"


def day_name(day: date) -> str:
    """'5 March 2026'."""
    return f"{day.day} {day:%B %Y}"


def _whole_months(start: date, end: date) -> bool:
    return start.day == 1 and (end + timedelta(days=1)).day == 1


def period_words(start: date, end: date) -> str:
    """'March 2026', 'December 2025 to November 2026', '5 March 2026', '3 March 2026 to ...'."""
    if start == end:
        return day_name(start)
    if _whole_months(start, end):
        first, last = f"{start:%B %Y}", f"{end:%B %Y}"
        return first if first == last else f"{first} to {last}"
    return f"{day_name(start)} to {day_name(end)}"


def short_station(name: str) -> str:
    """'Hamburg-Altona' -> 'Altona', the way people in the city say it."""
    short = name.removeprefix("Hamburg-").removeprefix("Hamburg ")
    return {"Hbf": "Hauptbahnhof", "Airport (Flughafen)": "Airport"}.get(short, short)


def some(names: list[str], noun: str, everything: str) -> str:
    """The chosen names, a count when there are many, or `everything` when none is chosen."""
    if not names:
        return everything
    return ", ".join(names) if len(names) <= 3 else f"{len(names)} {noun}"


def train_noun(category: str, types: list[str]) -> str:
    """How to call the trains of a category. `types` are the train types picked by hand."""
    if len(types) == 1:
        return types[0]
    noun = category if category == "S-Bahn" else category.lower()
    return f"chosen {noun}" if types else noun


def late_headline(share: float, noun: str, place: str, start: date, end: date, whole: bool) -> str:
    """The first sentence of the Overview, for example 'Almost half of all long-distance
    arrivals in Hamburg are late'. `whole` is true when the full period is selected."""
    many, one, when = "are", "is", ""
    if not whole:
        many, one = "were", "was"
        if start == end:
            when = f" on {period_words(start, end)}"
        elif _whole_months(start, end) and start.month == end.month and start.year == end.year:
            when = f" in {period_words(start, end)}"
    arrivals = f"{noun} arrivals {place}"
    if share == 0:
        return f"No {noun} arrival {place} {one} late{when}"
    if 0.45 <= share < 0.49:
        return f"Almost half of all {arrivals} {many} late{when}"
    if 0.49 <= share <= 0.51:
        return f"Half of all {arrivals} {many} late{when}"
    if 0.51 < share < 0.6:
        return f"More than half of all {arrivals} {many} late{when}"
    n = round(1 / share)
    # Only say "one in five" when that is within 4 % of the real share.
    if n in NUMBER_WORDS and abs(1 / n - share) <= 0.04 * share:
        return f"About one in {NUMBER_WORDS[n]} {arrivals} {one} late{when}"
    return f"{share:.1%} of all {arrivals} {many} late{when}"


def slot_words(weekday: int, hour: int, several_weekdays: bool) -> str:
    """'on Wednesdays at 18:00', or 'at 18:00' when the selection has one weekday only."""
    day = f"on {WEEKDAY_NAMES[weekday - 1]} " if several_weekdays else ""
    return f"{day}at {hour:02d}:00"


def delay_words(minutes: float) -> str:
    """'1.8 minutes late' or '0.4 minutes early'."""
    return f"{abs(minutes):.1f} minutes {'early' if minutes < 0 else 'late'}"
