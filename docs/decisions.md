# Decisions

Short records of important choices. Newest at the bottom.

## 2026-12-22: Tooling

- Python 3.12 managed with `uv`; dependencies locked in `uv.lock`.
- `ruff` for linting and formatting, `pytest` for tests, GitHub Actions runs both.
- Package uses a `src/` layout so tests import the installed package, not loose files.

## 2026-12-22: Scope of "Hamburg"

- Only stations inside the city limits of Hamburg (Freie und Hansestadt Hamburg) count.
  Stations in the wider HVV area outside the city (for example Pinneberg, Ahrensburg,
  Buxtehude) are excluded.
- Reason: the city boundary is clear and easy to check. The reviewed list is
  `config/stations.csv`.

## 2026-12-22: Raw file size differs from the brief

- The brief expected 70 to 200 MB per month. The Hugging Face listing shows 337 to 383 MB per
  month for 2025-12 to 2026-11, about 4.3 GB in total.
- Plan: read remotely with DuckDB, selecting only needed columns. If that is slow, download
  one month at a time, filter it, then delete the raw file.

## 2026-12-22: Remote reading works, no download needed

- DuckDB reads only the needed columns and row groups over HTTPS. All 12 months took about two
  minutes in total (178,831,920 rows read, 9,776,092 kept).
- Hugging Face sometimes times out. Ingest retries three times, then downloads the month to
  `data/raw/`, filters it and deletes the big file. In the real run every month worked remotely.

## 2026-12-22: Station review

- Started from every station whose `station_name` or `xml_station_name` contains "Hamburg"
  (61 EVA numbers, the same in all 12 months). `station_name` often lacks the word
  ("Barmbek"), `xml_station_name` has it ("Hamburg-Barmbek").
- A second search for nearby names without "Hamburg" found two traps, both excluded:
  `Harburg (Schwab)` is Harburg in Bavaria and `Großburgwedel` is near Hannover.
- Excluded `Hamburg-Wandsbek` (EVA 08002560): 9 rows in 12 months and once named
  "Betriebsstelle nicht bekannt", so it is an operational point, not a passenger stop.
- Hamburg Hbf, Altona and Harburg have separate EVA numbers for mainline and S-Bahn platforms.
  Both map to one station. No train ride appeared under both numbers of a station (checked for
  Hbf in July 2026), so merging does not count a stop twice.
- AKN stations inside Hamburg (for example Schnelsen) are not in the source data at all.
- Result: 57 stations from 60 EVA numbers in `config/stations.csv`, plus 13 reviewed exclusions
  (Hamburg-Wandsbek, the two traps above and 10 stations just outside the city limits).

## 2026-12-22: Arrival delay instead of the source delay column

- `delay_in_min` is the departure delay when there is a departure. Deutsche Bahn measures
  punctuality on arrival, so the fact table computes the arrival delay from the planned and
  actual arrival times. Details in `docs/metrics.md`.

## 2026-12-22: Cancelled means arrival or departure cancelled

- A stop counts as cancelled if either event is cancelled. This is what the dataset author
  suggests for rebuilding the old `is_canceled` column, and it is the passenger view. The
  stricter `is_fully_cancelled` is kept as a second column.

## 2026-12-22: Time zone and daylight saving

- Timestamps are German local time without a zone (the dataset README says so). They stay in
  local time, because the questions are about local hours ("trains at 18:00").
- Day and hour come from the planned time. On 2026-03-29 the hour 02:00 does not exist; on
  2026-10-25 the hour 02:00 happens twice and both are counted in one local hour bucket.
- The missing-hour check builds the list of expected hours from a `TIMESTAMPTZ` series in
  `Europe/Berlin`, so the skipped spring hour is never reported as missing. A test checks this.
- A delay across the autumn change could be off by 60 minutes, because naive local times are
  subtracted. This affects only trains between 02:00 and 03:00 on one night.

## 2026-12-22: Detecting missing hours

- Missing source hours show up as missing rows, not as rows without delays (every row has
  real-time times). The check compares each hour with the median of the same weekday and hour
  and flags it below 20%. Hours whose median is under 30 stops (deep night) are not judged.
- Result per month is close to the dataset README (for example February 7 = 7, March 10 = 10,
  August 5 = 5). It finds fewer in July (78 vs 102) and November (14 vs 23). The reason
  given here first, that most of those gaps are unjudged night hours, was only partly right;
  see "Two counts of missing hours" below.

## 2026-12-22: Train types and lines

- Train types are matched case-insensitively (`ice` and `ICE` both occur) against
  `config/train_types.csv`. Unknown types fail the `unknown_train_types` warning.
- Freight (`GV`) and light engine runs (`LPFT`) are not passenger trains and are excluded from
  the metrics like buses.
- Line ids are upper-cased; a bare number gets the train type as prefix (`3` on an S train is
  `S3`). Without this, `S3` showed up as two lines.

## 2026-12-22: DuckDB 2.0 details

- `relation.fetchone()` no longer exists; the code uses `con.execute(...).fetchall()`.
- Words such as `month` and `days` need `AS` when used as aliases, so every alias uses `AS`.
- `count_if` returns `HUGEINT`, which Parquet stores as `DOUBLE`. Mart counts are cast to
  `BIGINT`, and a test checks the exported types.
- Settings reach SQL through `SET VARIABLE` and `getvariable()`, so the `.sql` files have no
  Python string formatting.

## 2026-12-22: Dashboard look

- White, greys and one accent (`#1F4E79`). The accent marks one thing per chart: the main
  series, or the weakest month, station or slot. Those highlights are computed from the
  filtered data, and a test checks that the label moves when the filter excludes January.
- No category colours and no emoji. Status in the quality table is a word (Pass, Warning,
  Failed).
- Text colours have at least 4.5:1 contrast on white; thin grey lines have 3.4:1.
- Months with 24 or more missing source hours get a grey band and the number of hours in the
  monthly charts, so a low stop count is not misread.
- The station comparison uses one small chart per station with the same y-axis. One chart
  with three grey line styles was hard to read, and its end labels overlapped.
- The stations page uses a segmented control instead of tabs. Charts placed in columns inside
  a hidden tab were drawn with zero width and stayed blank after the tab was opened.
- On a phone the four key figures sit in a 2 x 2 grid and the summary comes after the main
  chart, so the chart starts on the first screen.

## 2026-12-22: Two counts of missing hours

- The dashboard showed this project's Hamburg count (32, 31, 78 hours for April, May, July)
  as "h missing", while the dataset publishes 34, 30 and 102. A check of the source files
  showed the two count different things: the dataset counts hours without a raw API response
  for all of Germany; this project counts Hamburg hours with too few stops. In the July nights
  that the dataset names, 18 of 48 hours look normal in Hamburg because their timetable came
  with another collection run, and only 10 are too quiet to judge. Details and numbers are in
  `docs/data_quality.md`.
- The Overview now uses the published count for its grey bands and the summary. The Hamburg
  count stays a quality check, renamed "Hamburg hours with far fewer stops than usual".
- The summary no longer presents "last three vs first three months" as a change: those are
  different seasons, so it says the difference is not proof of a trend.
- Months are written one way everywhere in the dashboard ("Apr 2026"), and rates and delays
  have one decimal place.

## 2026-12-22: Release review fixes

- **CTE names are scoped in the SQL guard.** A CTE named like a system view inside a subquery
  used to make the guard accept the real view elsewhere in the same query, for example
  `duckdb_databases`, which shows the database file path. The guard now lets a CTE name stand
  for a table only inside the query that defines it. Both cases are in the harmful-query tests.
- **Filters survive a page switch.** Streamlit ties widget state to the page, so the sidebar
  filters went back to "everything" when the user opened another page. Each filter now keeps a
  copy of its value in session state and gets it back on the next page. A kept train type
  that the chosen category does not offer is dropped instead of crashing the page.
- **Empty rates show a dash.** A filter with planned stops but no arrival with a known delay
  (train type R has one stop) showed "nan min"; it now shows "–", and the station comparison
  falls back to a 0-100% axis.

## 2026-12-23: New look

- **Hamburg instead of white and grey.** The Overview opens with a drawing of the city and a
  bridge; the dark water below it is the board with the data. The colours come from there. This
  replaces the look decided on 2026-12-22. The source of the drawing is `docs/design/hamburg.py`.
- **Late instead of on time.** The pages now show the share of late arrivals, which is 100%
  minus the on-time rate. The definition and the data did not change. The on-time rates are
  still in the text and in the monthly table.
- **HTML instead of Plotly** for the daily bars, the weekday-by-hour picture and the lists. Only
  the station comparison still uses Plotly. On a laptop with a local server the Overview now
  loads 2.9 MB instead of 9.9 MB, and appears after 2.7 instead of 4.5 seconds (median of five).
- **White cells in the weekday-by-hour picture** now have fewer than 5% of the stops of an
  average cell, and at least 100. Before, the limit was 100 alone, and night hours with a few
  hundred arrivals in a year were coloured.
