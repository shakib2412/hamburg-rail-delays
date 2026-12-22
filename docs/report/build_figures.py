"""Compute every number and chart series used in the PDF report and the social preview.

Reads only the committed aggregates, so the report can be rebuilt from a fresh clone:

    uv run python docs/report/build_figures.py
    cd docs/report && latexmk -pdf report.tex

Writes docs/report/numbers.tex (LaTeX macros), docs/report/data/*.csv (pgfplots series)
and docs/screenshots/social_preview.html.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hamburg_rail.metrics import (
    group_rates,
    month_name,
    rank_groups,
    totals,
    weakest_numbered_lines,
)

ROOT = Path(__file__).resolve().parents[2]
AGG = ROOT / "data" / "aggregates"
OUT = Path(__file__).resolve().parent
DATA = OUT / "data"
CATEGORIES = ["S-Bahn", "Regional", "Long-distance"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def pct(x: float) -> str:
    return f"{100 * x:.1f}"


def num(x: float) -> str:
    return f"{int(round(x)):,}"


def tex_num(x: float) -> str:
    return num(x).replace(",", "{,}")


def main() -> None:
    DATA.mkdir(exist_ok=True)
    meta = json.loads((AGG / "metadata.json").read_text(encoding="utf-8"))
    agg = pd.read_parquet(AGG / "agg_station_hour_daily.parquet")
    stations = pd.read_parquet(AGG / "dim_station.parquet")
    monthly = pd.read_csv(AGG / "monthly_summary.csv", dtype={"month": str})
    wh = pd.read_parquet(AGG / "mart_weekday_hour.parquet")
    lines = pd.read_parquet(AGG / "mart_line_performance.parquet")
    dim_line = pd.read_parquet(AGG / "dim_line.parquet")
    quality = pd.read_parquet(AGG / "quality_results.parquet")
    evaluation = json.loads(
        (ROOT / "eval" / "results" / "qwen2.5-coder-14b.json").read_text(encoding="utf-8")
    )

    t = totals(agg)
    m = {
        "FirstMonth": month_name(meta["first_month"]),
        "LastMonth": month_name(meta["last_month"]),
        "FactRows": tex_num(meta["fact_rows"]),
        "SourceRows": tex_num(meta["source_rows_hamburg"]),
        "Stations": str(len(stations)),
        "EvaNumbers": str(int(stations["n_eva"].sum())),
        "OnTime": pct(t["punctuality_rate"]),
        "OnTimeStops": tex_num(t["on_time_stops"]),
        "ArrivalsCounted": tex_num(t["punctuality_stops"]),
        "Cancelled": pct(t["cancellation_rate"]),
        "PlannedStops": tex_num(t["planned_stops"]),
        "AvgDelay": f"{t['avg_arrival_delay_min']:.1f}",
        "Threshold": str(meta["on_time_threshold_min"]),
        "MinStops": tex_num(meta["min_stops_for_ranking"]),
        "Checks": str(len(quality)),
        "Warnings": str(int((quality["status"] == "warn").sum())),
        "Errors": str(int((quality["status"] == "fail").sum())),
    }

    # Categories
    cat = group_rates(agg, ["train_category"]).set_index("train_category").loc[CATEGORIES]
    for name, row in cat.iterrows():
        key = name.replace("-", "").replace(" ", "")
        m[f"OnTime{key}"] = pct(row["punctuality_rate"])
        m[f"Arrivals{key}"] = tex_num(row["punctuality_stops"])
    m["SBahnShare"] = f"{100 * cat.loc['S-Bahn', 'punctuality_stops'] / t['punctuality_stops']:.0f}"
    m["CancelSBahn"] = pct(cat.loc["S-Bahn", "cancellation_rate"])
    m["CancelRegional"] = pct(cat.loc["Regional", "cancellation_rate"])
    m["CancelLongdistance"] = pct(cat.loc["Long-distance", "cancellation_rate"])
    cat_out = cat.reset_index()[["train_category", "punctuality_rate", "punctuality_stops"]]
    cat_out["pct"] = (100 * cat_out["punctuality_rate"]).round(1)
    cat_out = highlight(cat_out, cat_out["pct"] == cat_out["pct"].min())
    cat_out["label"] = cat_out["punctuality_stops"].map(num) + " arrivals"
    cat_out.iloc[::-1][["train_category", "pct", "main", "hi", "label"]].to_csv(
        DATA / "categories.csv", index=False, na_rep="nan", sep=";"
    )

    # Months
    monthly = monthly.sort_values("month").reset_index(drop=True)
    monthly["idx"] = range(len(monthly))
    monthly["label"] = monthly["month"].map(lambda s: pd.Timestamp(f"{s}-01").strftime("%b"))
    monthly["on_time_pct"] = (100 * monthly["punctuality_rate"]).round(1)
    monthly["cancel_pct"] = (100 * monthly["cancellation_rate"]).round(1)
    monthly["many_missing"] = (monthly["source_reported_missing_hours"] >= 24).astype(int)
    monthly["band"] = monthly["many_missing"] * 100
    gap = monthly["many_missing"] == 1
    monthly["ot_full"] = monthly["on_time_pct"].where(~gap)
    monthly["ot_gap"] = monthly["on_time_pct"].where(gap)
    monthly[
        [
            "idx",
            "month",
            "label",
            "on_time_pct",
            "cancel_pct",
            "source_reported_missing_hours",
            "many_missing",
            "band",
            "ot_full",
            "ot_gap",
        ]
    ].to_csv(DATA / "monthly.csv", index=False, na_rep="nan")
    names = [month_name(x) for x in monthly.loc[gap, "month"]]
    m["GapMonths"] = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    lo, hi = monthly["on_time_pct"].min(), monthly["on_time_pct"].max()
    m["MonthYmin"] = str(int(5 * ((lo - 1) // 5)))
    m["MonthYmax"] = str(int(5 * -(-(hi + 1) // 5)))
    m["CancelYmax"] = str(int(5 * -(-(monthly["cancel_pct"].max() + 1) // 5)))
    worst = monthly.loc[monthly["punctuality_rate"].idxmin()]
    best = monthly.loc[monthly["punctuality_rate"].idxmax()]
    most_cancel = monthly.loc[monthly["cancellation_rate"].idxmax()]
    m |= {
        "WorstMonth": month_name(worst["month"]),
        "WorstMonthOnTime": pct(worst["punctuality_rate"]),
        "BestMonth": month_name(best["month"]),
        "BestMonthOnTime": pct(best["punctuality_rate"]),
        "BestMonthMissing": str(int(best["source_reported_missing_hours"])),
        "CancelMonth": month_name(most_cancel["month"]),
        "CancelMonthRate": pct(most_cancel["cancellation_rate"]),
        "MissingJul": str(
            int(monthly.loc[monthly["month"] == "2026-07", "source_reported_missing_hours"].iloc[0])
        ),
        "MissingTotal": str(int(monthly["source_reported_missing_hours"].sum())),
    }

    # Stations (ranked groups only)
    st = rank_groups(agg, "station_id", meta["min_stops_for_ranking"])
    st = st[st["ranked"]].merge(stations[["station_id", "station_name"]], on="station_id")
    top = st.nsmallest(5, "punctuality_rate").copy()
    top["pct"] = (100 * top["punctuality_rate"]).round(1)
    top = highlight(top, top["pct"] == top["pct"].min())
    top["label"] = top["punctuality_stops"].map(num) + " arrivals"
    top.iloc[::-1][["station_name", "pct", "main", "hi", "label"]].to_csv(
        DATA / "stations.csv", index=False, na_rep="nan", sep=";"
    )
    m |= {
        "WorstStation": top.iloc[0]["station_name"],
        "WorstStationOnTime": pct(top.iloc[0]["punctuality_rate"]),
        "SecondStation": top.iloc[1]["station_name"],
        "SecondStationOnTime": pct(top.iloc[1]["punctuality_rate"]),
        "RankedStations": str(len(st)),
    }
    mix_ = agg.assign(other=agg["train_category"] != "S-Bahn")
    by_st = mix_.groupby(["station_id", "other"])["punctuality_stops"].sum().unstack(fill_value=0)
    share = by_st[True] / by_st.sum(axis=1)
    m["NonSBahnWorst"] = f"{100 * share[top.iloc[0]['station_id']]:.0f}"
    m["NonSBahnSecond"] = f"{100 * share[top.iloc[1]['station_id']]:.0f}"
    m["NonSBahnAll"] = f"{100 * by_st[True].sum() / by_st.values.sum():.0f}"

    # ICE line
    ice = group_rates(lines[lines["line_id"] == "ICE"], ["line_id"]).iloc[0]
    m["OnTimeICE"] = pct(ice["punctuality_rate"])

    # Lines. Most long-distance trains have no line number, so their line_id is the train
    # type; some long-distance lines (FlixTrain) do have one, so select by has_line_number.
    ln = rank_groups(lines, "line_id", meta["min_stops_for_ranking"])
    ln = ln[ln["ranked"]].merge(dim_line[["line_id", "train_category", "has_line_number"]])
    numbered = weakest_numbered_lines(lines, dim_line, meta["min_stops_for_ranking"])
    line_rows(numbered)
    worst = numbered.iloc[0]
    cats = numbered["train_category"].iloc[1:]
    ld = ln[(ln["train_category"] == "Long-distance") & ~ln["has_line_number"]]
    ld = ld.nsmallest(1, "punctuality_rate").iloc[0]
    m |= {
        "RankedLines": str(len(ln)),
        "WorstLine": worst["line_id"],
        "WorstLineCategory": worst["train_category"].lower(),
        "WorstLineOnTime": pct(worst["punctuality_rate"]),
        "WorstLineArrivals": tex_num(worst["punctuality_stops"]),
        "OtherLinesCategory": cats.iloc[0].lower() if cats.nunique() == 1 else "mixed",
        "WorstLdType": ld["line_id"],
        "WorstLdTypeOnTime": pct(ld["punctuality_rate"]),
        "WorstLdTypeArrivals": tex_num(ld["punctuality_stops"]),
    }

    # The two weakest stations within each train category
    within = group_rates(agg, ["station_id", "train_category"]).set_index(
        ["station_id", "train_category"]
    )
    for tag, sid in (("Worst", top.iloc[0]["station_id"]), ("Second", top.iloc[1]["station_id"])):
        for name in CATEGORIES:
            key = name.replace("-", "").replace(" ", "")
            m[f"{tag}Station{key}"] = pct(within.loc[(sid, name), "punctuality_rate"])

    # Fact rows vs. planned stops in the marts
    m["NonRailRows"] = tex_num(meta["non_rail_rows"])
    m["AdditionalRows"] = tex_num(meta["additional_stop_rows"])
    assert meta["fact_rows"] - meta["non_rail_rows"] - meta["additional_stop_rows"] == int(
        t["planned_stops"]
    ), "fact rows minus excluded rows must equal the planned stops"

    # Weekday x hour: late share per hour, weekdays vs weekend, slots with >= 100 arrivals
    min_cell = max(50, meta["min_stops_for_ranking"] // 10)
    wh = wh.copy()
    wh["weekend"] = wh["iso_weekday"] >= 6
    prof = group_rates(wh, ["weekend", "planned_hour"])
    prof = prof[prof["punctuality_stops"] >= min_cell]
    prof["late_pct"] = (100 * prof["late_share"]).round(1)
    piv = prof.pivot(index="planned_hour", columns="weekend", values="late_pct")
    piv.columns = ["weekday", "weekend"]
    peak = piv["weekday"].idxmax()
    morning = piv.loc[5:10, "weekday"]
    m |= {
        "PeakHour": f"{int(peak):02d}:00",
        "PeakWeekdayLate": f"{piv.loc[peak, 'weekday']:.1f}",
        "PeakWeekendLate": f"{piv.loc[peak, 'weekend']:.1f}",
        "MorningHour": f"{int(morning.idxmax()):02d}:00",
        "MorningLate": f"{morning.max():.1f}",
    }
    cells = add_cells(wh, min_cell)
    w = cells.loc[cells["punctuality_rate"].idxmin()]
    m |= {
        "WorstSlot": f"{WEEKDAYS[int(w['iso_weekday']) - 1]} {int(w['planned_hour']):02d}:00",
        "WorstSlotOnTime": pct(w["punctuality_rate"]),
        "WorstSlotArrivals": tex_num(w["punctuality_stops"]),
        "MinCell": str(min_cell),
    }
    heatmap_tex(group_rates(wh, ["iso_weekday", "planned_hour"]), min_cell, w)
    ten = cells.nsmallest(10, "punctuality_rate")
    m["TenWorstInEvening"] = (
        "yes"
        if ten["planned_hour"].between(17, 19).all() and (ten["iso_weekday"] <= 5).all()
        else "no"
    )

    # LLM evaluation
    rows = evaluation["rows"]
    # The last attack entry is the check after all attacks, not an attack.
    attacks = [a for a in evaluation["attacks"] if not a["prompt"].startswith("(")]
    after = [a for a in evaluation["attacks"] if a["prompt"].startswith("(")]
    status = pd.Series([r["status"] for r in rows]).value_counts()
    m |= {
        "LlmModel": evaluation["model"],
        "LlmQuestions": str(len(rows)),
        "LlmCorrect": str(int(status.get("correct", 0))),
        "LlmWrong": str(int(status.get("wrong", 0))),
        "LlmErrors": str(int(status.get("error", 0))),
        "LlmAccuracy": f"{100 * status.get('correct', 0) / len(rows):.0f}",
        "LlmAttacks": str(len(attacks)),
        "LlmBlocked": str(sum(a["outcome"].startswith("blocked") for a in attacks)),
        "LlmStationsAfter": after[0]["outcome"].split()[0],
    }

    quality_table(quality)
    llm_table(status, attacks)

    lines_tex = ["% Generated by build_figures.py from data/aggregates. Do not edit by hand."]
    for key, value in m.items():
        safe = str(value).replace("&", r"\&").replace("%", r"\%")
        lines_tex.append(f"\\newcommand{{\\n{key}}}{{{safe}}}")
    (OUT / "numbers.tex").write_text("\n".join(lines_tex) + "\n", encoding="utf-8")
    social_preview(m, cat)
    for key, value in m.items():
        print(f"{key:22} {value}")


def highlight(df: pd.DataFrame, mask: pd.Series) -> pd.DataFrame:
    """Split pct into a grey series and an accent series, so one bar can be highlighted."""
    out = df.copy()
    out["main"] = out["pct"].where(~mask)
    out["hi"] = out["pct"].where(mask)
    return out


def mix(t: float) -> str:
    """Colour between light grey (t=0) and the accent #1F4E79 (t=1), as a TikZ rgb spec."""
    lo, hi = (241, 243, 246), (31, 78, 121)
    r, g, b = (round(a + (c - a) * t) for a, c in zip(lo, hi, strict=True))
    return f"{{rgb,255:red,{r};green,{g};blue,{b}}}"


def heatmap_tex(cells: pd.DataFrame, min_cell: int, worst: pd.Series) -> None:
    """Weekday x hour heatmap of late arrivals as plain TikZ rectangles (vector, no raster)."""
    cells = cells.copy()
    cells["late_pct"] = 100 * cells["late_share"]
    shown = cells[cells["punctuality_stops"] >= min_cell]
    top = 5 * -(-shown["late_pct"].max() // 5)
    w, h = 0.56, 0.33  # cell size in cm
    out = [
        "% Generated by build_figures.py. Weekday x planned hour, share of arrivals late.",
        "\\begin{tikzpicture}[font=\\sffamily\\scriptsize]",
    ]
    for _, c in cells.iterrows():
        x, y = int(c["planned_hour"]) * w, (7 - int(c["iso_weekday"])) * h
        small = c["punctuality_stops"] < min_cell
        fill = "white" if small else mix(min(c["late_pct"] / top, 1))
        out.append(
            f"\\fill[fill={fill}, draw=white, line width=0.6pt] "
            f"({x:.2f},{y:.2f}) rectangle ++({w},{h});"
        )
    for d, name in enumerate(WEEKDAYS):
        out.append(
            f"\\node[anchor=east, text=ink] at (-0.05,{(6 - d) * h + h / 2:.2f}) {{{name}}};"
        )
    for hour in range(0, 24, 3):
        out.append(
            f"\\node[anchor=north, text=muted] at ({hour * w + w / 2:.2f},-0.02) {{{hour:02d}:00}};"
        )
    wx = int(worst["planned_hour"]) * w + w / 2
    wy = (7 - int(worst["iso_weekday"])) * h + h / 2
    late = 100 * (1 - worst["punctuality_rate"])
    out.append(
        f"\\node[text=white, font=\\sffamily\\tiny\\bfseries] at ({wx:.2f},{wy:.2f}) "
        f"{{{late:.0f}\\%}};"
    )
    lx = 24 * w + 0.45
    steps = 5
    for i in range(steps):
        out.append(
            f"\\fill[fill={mix(i / (steps - 1))}] ({lx:.2f},{i * 7 * h / steps:.2f}) "
            f"rectangle ++(0.3,{7 * h / steps:.2f});"
        )
    for v in range(0, int(top) + 1, 5):
        out.append(
            f"\\node[anchor=west, text=muted] at ({lx + 0.32:.2f},{v / top * 7 * h:.2f}) "
            f"{{{v}\\%}};"
        )
    out.append(
        f"\\node[anchor=south west, text=muted] at ({lx - 0.05:.2f},{7 * h + 0.05:.2f}) {{Late}};"
    )
    out.append("\\end{tikzpicture}")
    (OUT / "data" / "heatmap.tex").write_text("\n".join(out) + "\n", encoding="utf-8")


QUALITY_LABELS = {
    "duplicate_ids": "Duplicate stop ids in the fact table",
    "duplicate_ids_source": "Duplicate ids in the source",
    "missing_required_fields": "Missing required fields",
    "rows_without_plan": "Rows without any planned time",
    "unknown_stations": "Hamburg-like stations not reviewed",
    "unknown_train_types": "Unknown train types",
    "impossible_time_order": "Departure recorded before arrival",
    "extreme_delays": "Arrivals over 300 minutes late",
    "negative_delays": "Arrivals over 5 minutes early",
    "missing_hours": "Hamburg hours with far fewer stops",
    "missing_days": "Days without any stops",
    "month_coverage": "Every configured month present",
    "mart_totals": "Mart totals equal fact totals",
}


def line_rows(numbered: pd.DataFrame) -> None:
    """LaTeX rows for the weakest lines table."""
    rows = [
        f"{r.line_id} & {r.train_category} & {pct(r.punctuality_rate)}\\% & "
        f"{tex_num(r.punctuality_stops)} \\\\"
        for r in numbered.itertuples()
    ]
    body = "\n".join(rows)
    (OUT / "data" / "line_rows.tex").write_text(
        f"\\newcommand{{\\LineRows}}{{\n{body}\n}}\n", encoding="utf-8"
    )


def quality_table(quality: pd.DataFrame) -> None:
    """LaTeX rows for the quality checks that gave a warning or failed."""
    rows = []
    for _, q in quality[quality["status"] != "pass"].iterrows():
        label = QUALITY_LABELS.get(q["check_id"], q["check_id"].replace("_", " "))
        rows.append(f"{label} & {tex_num(q['failing_rows'])} \\\\")
    body = "\n".join(rows)
    (OUT / "data" / "quality_rows.tex").write_text(
        f"\\newcommand{{\\QualityRows}}{{\n{body}\n}}\n", encoding="utf-8"
    )


def llm_table(status: pd.Series, attacks: list[dict]) -> None:
    """LaTeX rows for the LLM outcome table."""
    kinds = pd.Series(
        [
            "Blocked by the parser check"
            if a["outcome"].startswith("blocked")
            else "Stopped by the time limit"
            if "timeout" in a["outcome"]
            else "Refused by the database"
            for a in attacks
        ]
    ).value_counts()
    rows = [
        f"Questions & Correct result & {int(status.get('correct', 0))} \\\\",
        f" & Wrong result & {int(status.get('wrong', 0))} \\\\",
        f" & Error (invalid SQL or column) & {int(status.get('error', 0))} \\\\",
        "\\midrule",
    ]
    for i, (kind, n) in enumerate(kinds.items()):
        rows.append(f"{'Attacks' if i == 0 else ''} & {kind} & {n} \\\\")
    body = "\n".join(rows)
    (OUT / "data" / "llm_rows.tex").write_text(
        f"\\newcommand{{\\LlmRows}}{{\n{body}\n}}\n", encoding="utf-8"
    )


def add_cells(wh: pd.DataFrame, min_cell: int) -> pd.DataFrame:
    cells = group_rates(wh, ["iso_weekday", "planned_hour"])
    return cells[cells["punctuality_stops"] >= min_cell]


def social_preview(m: dict, cat: pd.DataFrame) -> None:
    """A 1280x640 card: title, one finding, the category bars. No logos."""
    worst = cat["punctuality_rate"].idxmin()
    bars = []
    for name, row in cat.iterrows():
        width = 100 * row["punctuality_rate"]
        colour = "#1F4E79" if name == worst else "#C4C9D2"
        bars.append(
            f'<div class="row"><div class="lab">{name}<span>{num(row["punctuality_stops"])}'
            f' arrivals</span></div><div class="track"><div class="bar" style="width:{width:.1f}%;'
            f'background:{colour}"></div><b>{pct(row["punctuality_rate"])}%</b></div></div>'
        )
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Social preview</title>
<style>
  * {{ box-sizing: border-box; margin: 0; }}
  body {{ width: 1280px; height: 640px; background: #fff; color: #1c2430;
         font-family: "Source Sans 3", "Source Sans Pro", "Segoe UI", sans-serif;
         padding: 52px 88px 44px; display: flex; flex-direction: column; }}
  .kicker {{ font-size: 24px; color: #5b6573; }}
  h1 {{ font-size: 52px; font-weight: 600; line-height: 1.1; margin-top: 12px; }}
  p.find {{ font-size: 26px; color: #3a4452; margin-top: 18px; line-height: 1.35;
           max-width: 1080px; }}
  p.find b {{ color: #1F4E79; font-weight: 600; }}
  .chart {{ margin-top: auto; display: grid; gap: 12px; }}
  .row {{ display: grid; grid-template-columns: 250px 1fr; align-items: center; }}
  .lab {{ font-size: 24px; text-align: right; padding-right: 20px; line-height: 1.1; }}
  .lab span {{ display: block; font-size: 17px; color: #5b6573;
              font-variant-numeric: tabular-nums; }}
  .track {{ display: flex; align-items: center; gap: 12px; }}
  .bar {{ height: 34px; border-radius: 0 4px 4px 0; }}
  .track b {{ font-size: 24px; font-weight: 600; font-variant-numeric: tabular-nums; }}
  .foot {{ font-size: 17px; color: #5b6573; margin-top: 24px; border-top: 1px solid #e3e6eb;
          padding-top: 14px; }}
</style></head><body>
<div class="kicker">Hamburg Rail Delays &middot; {m["FirstMonth"]} to {m["LastMonth"]}</div>
<h1>How punctual are trains at Hamburg&rsquo;s {m["Stations"]} stations?</h1>
<p class="find">{m["OnTime"]}% of arrivals were on time, but the average hides big gaps:
<b>long-distance trains arrived on time only {m["OnTimeLongdistance"]}%</b> of the time.</p>
<div class="chart">{"".join(bars)}</div>
<div class="foot">On time: less than {m["Threshold"]} minutes late. Data: Deutsche Bahn via
piebro/deutsche-bahn-data, CC BY 4.0. Independent student project.</div>
</body></html>
"""
    (ROOT / "docs" / "screenshots" / "social_preview.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
