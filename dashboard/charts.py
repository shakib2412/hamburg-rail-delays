"""The pictures of the dashboard as HTML. The look is in style.css.

Every function takes a frame with rates and returns a string for `st.html`.
"""

from __future__ import annotations

import base64
from datetime import date
from html import escape

import pandas as pd

from hamburg_rail.metrics import month_name

from words import WEEKDAYS, pct

FOG, LATE_DEEP, ELBE, LATE_LIGHT = (231, 237, 236), (165, 52, 30), (20, 56, 64), "#FFB44A"
# The main line from north to south, with the water it crosses. This order is geography.
MAIN_LINE = [
    ("altona", "Altona"),
    ("dammtor", "Dammtor"),
    (None, "Alster"),
    ("hbf", "Hauptbahnhof"),
    (None, "Norderelbe"),
    ("wilhelmsburg", "Wilhelmsburg"),
    (None, "Süderelbe"),
    ("harburg", "Harburg"),
]


def month_marks(start: date, end: date) -> list[tuple[float, str]]:
    """(position in percent, label) for the axis below the day bars."""
    days = pd.date_range(start, end)
    if len(days) <= 62:
        step = 1 if len(days) <= 7 else 7
        return [
            (100 * i / len(days), f"{d.day} {d:%b}")
            for i, d in enumerate(days)
            if i % step == 0 and (i + step / 2 < len(days) or i == 0)
        ]
    marks = []
    for i, d in enumerate(days):
        # A month that is cut off by the filter gets a label only if there is room for it.
        if (i == 0 or d.day == 1) and min(d.days_in_month - d.day + 1, len(days) - i) >= 14:
            marks.append((100 * i / len(days), f"{d:%b}"))
    return marks


def axis(start: date, end: date) -> str:
    spans = "".join(f'<span style="left:{x:.2f}%">{t}</span>' for x, t in month_marks(start, end))
    return f'<div class="months">{spans}</div>'


def day_bars(daily: pd.DataFrame, start: date, end: date, gaps: set[str], label: str) -> str:
    """One bar per day, 0 to 100 % late. `gaps` are the months with many missing hours."""
    rows = {r.service_date: r for r in daily.itertuples()}
    days = [d.date() for d in pd.date_range(start, end)]
    n = len(days)
    bands, bars = [], []
    months = pd.Series([f"{d:%Y-%m}" for d in days])
    for month in sorted(gaps & set(months)):
        at = months.index[months == month]
        bands.append(f'<b style="left:{100 * at[0] / n:.2f}%;width:{100 * len(at) / n:.2f}%"></b>')
    for i, d in enumerate(days):
        row = rows.get(d)
        known = row is not None and pd.notna(row.late_share)
        text = (
            f"{pct(row.late_share)} late of {int(row.punctuality_stops):,} arrivals"
            if known
            else "no arrivals"
        )
        side = ' class="l"' if i < n * 0.2 else ' class="r"' if i > n * 0.8 else ""
        height = f"{100 * row.late_share:.1f}" if known else "0"
        bars.append(
            f'<i{side} style="--h:{height}%" data-t="{d:%a} {d.day} {d:%b %Y}: {text}"></i>'
        )
    return (
        f'<div class="bars" role="img" aria-label="{escape(label)}">'
        + "".join(bands)
        + "".join(bars)
        + "</div>"
    )


def _mix(low: tuple, high: tuple, t: float) -> tuple[int, int, int]:
    return tuple(round(a + (b - a) * t) for a, b in zip(low, high, strict=True))


def _luminance(rgb: tuple) -> float:
    parts = [c / 255 for c in rgb]
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def text_on(rgb: tuple) -> str:
    """Black or white, whichever reads better. One of them always reaches 4.5 to 1."""
    return "#000" if _luminance(rgb) > 0.179 else "#fff"


def heat(cells: pd.DataFrame, column: str, base: str, numbers: bool = False) -> str:
    """Weekday by hour. Cells without a rate are white. The highest cell gets a frame."""
    known = cells.dropna(subset=[column])
    low, high = known[column].min(), known[column].max()
    top = known[column].idxmax() if not known.empty and high > 0 else None
    deep = LATE_DEEP if column == "late_share" else ELBE
    noun = "late" if column == "late_share" else "cancelled"
    at = {(int(r.iso_weekday), int(r.planned_hour)): r for r in cells.itertuples()}
    out = ['<i class="corner"></i>']
    out += [f'<i class="h">{h if h % 3 == 0 else ""}</i>' for h in range(24)]
    for day in range(1, 8):
        out.append(f'<i class="d">{WEEKDAYS[day - 1]}</i>')
        for hour in range(24):
            row = at.get((day, hour))
            when = f"{WEEKDAYS[day - 1]} {hour:02d}:00"
            side = " l" if hour < 5 else " r" if hour > 18 else ""
            if row is None or pd.isna(getattr(row, column)):
                out.append(f'<i class="c none{side}" data-t="{when}: too few trains"></i>')
                continue
            value = getattr(row, column)
            color = _mix(FOG, deep, (value - low) / (high - low) if high > low else 0)
            mark = " top" if row.Index == top else ""
            number = f"{100 * value:.0f}" if numbers else ""
            stops = int(getattr(row, base))
            unit = "arrivals" if base == "punctuality_stops" else "planned stops"
            out.append(
                f'<i class="c{side}{mark}" style="background:rgb{color};color:{text_on(color)}" '
                f'data-t="{when}: {pct(value)} {noun} of {stops:,} {unit}">{number}</i>'
            )
    label = f"Share of {noun} stops by weekday and hour"
    size = " big" if numbers else ""
    return f'<div class="heat{size}" role="img" aria-label="{label}">{"".join(out)}</div>'


def main_line(rates: pd.DataFrame, chosen: tuple[str, ...]) -> str:
    """The stations of the main line as a line plan. With a station filter the others are pale.

    `rates` is indexed by station_id. A station without a rate shows a dash.
    """
    stations = [s for s, _ in MAIN_LINE if s]
    late = rates["late_share"].reindex(stations)
    high = late.max()
    items = []
    for station, name in MAIN_LINE:
        if station is None:
            items.append(f'<li class="water"><span></span><i>{name}</i></li>')
            continue
        value = late[station]
        width = 100 * value / high if pd.notna(value) and high > 0 else 0
        pale = ' class="pale"' if chosen and station not in chosen else ""
        items.append(
            f'<li{pale}><span class="stop"></span><b>{name}</b>'
            f'<s><u style="width:{width:.0f}%"></u></s><em>{pct(value)}</em></li>'
        )
    return f'<ol class="line">{"".join(items)}</ol>'


def strip(periods: pd.Series, top: float) -> str:
    """A small row of bars (late share per week) as an image. Full height is `top`."""
    n = max(len(periods), 1)
    path = "".join(
        f"M{i} 20V{20 - 20 * min(v / top, 1):.1f}h.9V20z"
        for i, v in enumerate(periods)
        if pd.notna(v) and v > 0
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} 20" '
        f'preserveAspectRatio="none"><path d="{path}" fill="{LATE_LIGHT}"/></svg>'
    )
    data = base64.b64encode(svg.encode()).decode()
    return f'<img class="strip" alt="" src="data:image/svg+xml;base64,{data}">'


def departure_board(rows: pd.DataFrame, strips: dict, months: dict, what: str, bar: str) -> str:
    """One sorted list. Every row is a <details>, so it opens by click, touch and keyboard.

    `rows` needs key, name, note, rank, late_share, cancellation_rate, punctuality_stops and
    avg_arrival_delay_min. `months` maps the key to a frame with monthly rates, `strips` to the
    small picture. `bar` is what one small bar stands for: week or day.
    """
    out = [
        '<div class="dep dephead"><span></span>'
        f"<span>{what.capitalize()}</span><span>Late, {bar} by {bar}</span><span>Late</span>"
        "<span>Cancelled</span><span>Arrivals</span></div>"
    ]
    for r in rows.itertuples():
        rank = "" if pd.isna(r.rank) else int(r.rank)
        note = f"<small>{escape(r.note)}</small>" if r.note else ""
        cells = "".join(
            f"<li><b>{month_name(m.year_month)}</b><strong>{pct(m.late_share)} late</strong>"
            f"<span>{pct(m.cancellation_rate)} cancelled</span>"
            f"<span>{int(m.punctuality_stops):,} arrivals</span>"
            f"<span>{_minutes(m.avg_arrival_delay_min)}</span></li>"
            for m in months[r.key].itertuples()
        )
        out.append(
            f'<details><summary class="dep"><span class="n">{rank}</span>'
            f'<span class="name">{escape(r.name)}{note}</span>{strips[r.key]}'
            f'<span class="late">{pct(r.late_share)}</span>'
            f"<span>{pct(r.cancellation_rate)}</span>"
            f"<span>{int(r.punctuality_stops):,}</span></summary>"
            f'<ul class="open">{cells}</ul></details>'
        )
    return f'<div class="departures">{"".join(out)}</div>'


def _minutes(value: float) -> str:
    return "–" if pd.isna(value) else f"{value:.1f} min on average"


def table(header: list[str], rows: list[list[str]], small_screen_hides: tuple = ()) -> str:
    """Plain table: first column is text, the others are numbers."""

    def cell(tag: str, i: int, text: str) -> str:
        hide = ' class="wide"' if i in small_screen_hides else ""
        return f"<{tag}{hide}>{escape(text)}</{tag}>"

    head = "".join(cell("th", i, t) for i, t in enumerate(header))
    body = "".join(
        "<tr>" + "".join(cell("td", i, t) for i, t in enumerate(row)) + "</tr>" for row in rows
    )
    return f'<table class="plain"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'
