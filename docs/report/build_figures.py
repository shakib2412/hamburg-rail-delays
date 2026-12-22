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

from hamburg_rail.metrics import group_rates, month_name, rank_groups, totals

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

    # ICE line
    ice = group_rates(lines[lines["line_id"] == "ICE"], ["line_id"]).iloc[0]
    m["OnTimeICE"] = pct(ice["punctuality_rate"])

    # Weekday x hour: late share per hour, weekdays vs weekend, slots with >= 100 arrivals
    min_cell = max(50, meta["min_stops_for_ranking"] // 10)
    wh = wh.copy()
    wh["weekend"] = wh["iso_weekday"] >= 6
    prof = group_rates(wh, ["weekend", "planned_hour"])
    prof = prof[prof["punctuality_stops"] >= min_cell]
    prof["late_pct"] = (100 * prof["late_share"]).round(1)
    piv = prof.pivot(index="planned_hour", columns="weekend", values="late_pct")
    piv.columns = ["weekday", "weekend"]
    piv.reset_index().to_csv(DATA / "hours.csv", index=False, na_rep="nan")
    cells = add_cells(wh, min_cell)
    w = cells.loc[cells["punctuality_rate"].idxmin()]
    m |= {
        "WorstSlot": f"{WEEKDAYS[int(w['iso_weekday']) - 1]} {int(w['planned_hour']):02d}:00",
        "WorstSlotOnTime": pct(w["punctuality_rate"]),
        "WorstSlotArrivals": tex_num(w["punctuality_stops"]),
        "MinCell": str(min_cell),
    }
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
