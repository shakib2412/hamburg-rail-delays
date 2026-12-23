# Hamburg Rail Delays

How punctual are trains at Hamburg's 57 stations, and when, where and on which lines do delays
and cancellations happen? Deutsche Bahn publishes one punctuality figure for all of Germany.
Someone who runs operations in Hamburg needs the local picture instead: which stations, which
lines, which hours, and how far the numbers can be trusted.

The dashboard answers that from 9.7 million train stops between December 2025 and November
2026. It shows:

- the share of arrivals on time and of stops cancelled, month by month,
- a ranking of stations and lines, and a side-by-side view of up to four stations,
- a weekday-by-hour heatmap of late arrivals and cancellations,
- the results of 13 data quality checks, including the hours missing from the source.

Every page has filters for date range, station and train type, and every rate is shown with
the number of stops behind it.

**Live demo:** [hamburg-rail-delays.streamlit.app](https://hamburg-rail-delays.streamlit.app).
It runs on Streamlit Community Cloud, which puts an app to sleep after 12 hours without
visitors. If you see a sleeping page, click "Yes, get this app back up!" and wait for it to
start. Run it locally with the commands below.

**Report:** a four-page summary of the problem, method, findings and limits is in
[docs/report/report.pdf](docs/report/report.pdf).

![Overview page of the dashboard: a drawing of Hamburg with a red train on a steel bridge under the headline "Almost half of all long-distance arrivals in Hamburg are late". Below it, on a dark board, one bar per day from December 2025 to November 2026 for each kind of train, with the share of late arrivals (long-distance 45.8%, regional 20.1%, S-Bahn 8.5%) and of cancelled stops (7.3%, 6.7%, 3.3%). April, May and July are lighter because the source misses many hours](docs/screenshots/overview.png)

## Three findings

1. **The overall 90.6% hides big differences between train categories.** 90.6% of arrivals
   were on time (under 6 minutes late; 7,956,994 of 8,785,004 arrivals). By category:
   - S-Bahn: 91.5% of 8,338,172 arrivals
   - Regional: 79.9% of 315,854 arrivals
   - Long-distance: 54.2% of 130,978 arrivals

   The S-Bahn makes up 95% of the arrivals, so its rate sets the total. Someone waiting for
   an ICE sees a very different service: ICE arrivals at Hamburg stations were on time 55.7% of
   the time.

   ![Late arrivals per day for each kind of train, all on the same scale: long-distance 45.8% late over the year, regional 20.1%, S-Bahn 8.5%](docs/screenshots/categories.png)

2. **Harburg and the main station rank lowest, and January was the weakest month.**
   Hamburg-Harburg (80.4% on time) and Hamburg Hbf (84.2%) are at the bottom of the 57
   stations. They rank lowest mainly because of their train mix: 41% and 26% of their arrivals
   are regional or long-distance trains, against 5% across all stations. Within the same
   category both are close to the city average (S-Bahn 89.2% and 90.8% against 91.5%,
   long-distance 58.2% and 54.0% against 54.2%). Only their regional trains are clearly weaker:
   73.0% and 73.2% against 79.9%. In January 2026 only 86.1% of arrivals were on time and 13.2% of planned stops
   were cancelled, against 3.6% over the whole year. Cancelled stops are not part of the
   on-time rate; they have their own rate.
3. **Weekday evenings are the worst time.** The slot with the lowest punctuality is Wednesday
   18:00 (78.8% on time, 61,550 of 78,060 arrivals). All ten of the worst weekday-hour slots
   are between 17:00 and 19:00, Monday to Friday (counting slots with at least 100 arrivals).

   ![Share of late arrivals by weekday and planned hour in percent, darkest on Monday to Friday between 17:00 and 19:00; the framed cell is Wednesday 18:00 with 21% late](docs/screenshots/heatmap.png)

The data says when and where trains were late, never why. This project makes no claim about
causes.

## What I decided and why

1. **Arrival delay is computed from the timestamps, not taken from the source column.** The
   column `delay_in_min` turned out to be the departure delay, while Deutsche Bahn measures
   punctuality at arrival. Computing it from planned and actual arrival times matches that
   definition. The cost: a train's first stop has no arrival, so it does not count in the
   punctuality rate.
2. **Every Hamburg stop counts, not every train run.** The question is about stations, so one
   train is counted once at each Hamburg station where it stops. This makes the station and
   hour views possible, but S-Bahn lines with many stops weigh more in the totals, and the
   result cannot be compared one to one with Deutsche Bahn's official figure.
3. **The dashboard reads 4.5 MB of aggregates, not the 2.4 GB warehouse.** Stops are summed per
   station, hour and day (and per line and station) before export. That keeps the app fast and
   free to host, and keeps raw data out of Git. The price is that the dashboard cannot show
   single trains; for that you rebuild the warehouse locally.

The other decisions, with dates, are in [docs/decisions.md](docs/decisions.md).

## Architecture

```mermaid
flowchart LR
    HF[("Hugging Face<br/>monthly Parquet, all of Germany")] -->|"ingest: DuckDB reads remotely,<br/>keeps 60 Hamburg EVA numbers"| INT[("data/interim<br/>180 MB, not in Git")]
    CFG["config/<br/>reviewed station list, train types"] --> BUILD
    INT --> BUILD["build: SQL staging and marts"]
    BUILD --> WH[("DuckDB warehouse<br/>star schema + marts")]
    WH --> QC["13 quality checks"]
    QC -->|errors| STOP(["pipeline stops"])
    QC --> EXP["export"]
    EXP --> AGG[("data/aggregates<br/>4.5 MB, in Git")]
    AGG --> DASH["Streamlit dashboard"]
    AGG --> CSV["monthly_summary.csv"] --> GAS["Apps Script monthly email"]
    AGG --> ASK["Ask your data<br/>LLM + SQL guard"]
```

## What the project shows

- **SQL and data modelling:** a star schema (`fact_train_stop` with station, line, date and hour
  dimensions) and four marts, all in plain `.sql` files. Analysis queries use CTEs, window
  functions (`LAG`, rolling sums, `RANK`) and `QUALIFY`.
- **Python pipeline:** idempotent ingest that reads 4.3 GB of remote Parquet and keeps 5.5% of the rows,
  logs rows read and kept, retries, and falls back to download-filter-delete.
- **Data quality:** 13 checks with error or warning severity. Errors stop the pipeline. Each
  check has a good and a bad hand-made test case.
- **Dashboard:** five pages (Overview, Stations and lines, Times, Data quality and Ask) with
  filters for date, station and train type. The colours come from Hamburg: river, fog and brick.
  Orange and brick always mean late. The headline and every month, station or hour a page points
  out are computed from the filtered data.
  Rates are always shown with stop counts. Works on a phone.
- **Automation:** a Google Apps Script that emails a monthly comparison and never sends the
  same month twice.
- **LLM with guard rails:** questions in plain English become one SQL query that is parsed,
  allowlisted, run read-only and time-limited.
- **Testing:** 252 pytest tests and a Node test for the Apps Script logic, run in GitHub
  Actions with `ruff`.

## How to run it

You need [uv](https://docs.astral.sh/uv/) and Git.

```bash
git clone https://github.com/shakib2412/hamburg-rail-delays.git
cd hamburg-rail-delays
uv sync
uv run streamlit run dashboard/app.py
```

The dashboard runs on the small aggregates in `data/aggregates`. To rebuild everything from the
source data (a few minutes; DuckDB reads only the needed columns of about 4.3 GB of Parquet
files over the network):

```bash
uv run hamburg-rail ingest
uv run hamburg-rail all
```

`uv run pytest` runs the tests. The period and thresholds are in `config/settings.toml`.

## Data model and metrics

The full model, with a Mermaid diagram, is in [docs/data_model.md](docs/data_model.md). One row
of `fact_train_stop` is one train stop at one Hamburg station.

The definitions are in [docs/metrics.md](docs/metrics.md). In short:

- **On time** means arriving less than 6 minutes late, the threshold Deutsche Bahn uses for
  its own punctuality figure. The source column `delay_in_min` turned out to be the departure
  delay, so the arrival delay is computed from the arrival times.
- **Punctuality rate** = on-time arrivals / arrivals that were not cancelled and have an actual
  time. First stops have no arrival and are not counted.
- **Cancellation rate** = stops with the arrival or the departure cancelled / all planned
  stops. Additional stops, buses and freight are left out of both rates.
- Groups with fewer than 1,000 arrivals are shown but not ranked.

Hamburg means the city of Hamburg. The 57 stations were checked one by one against the data
([config/stations.csv](config/stations.csv)); two names were traps: Harburg (Schwab) is in
Bavaria, and Großburgwedel is near Hannover. Hamburg Hbf, Altona and Harburg each have two EVA
numbers, which are merged.

## Data quality and limitations

All error checks pass on the real data. The warnings, explained in
[docs/data_quality.md](docs/data_quality.md):

| Check | Rows | Note |
|---|---:|---|
| Rows without any planned time | 62,437 | dropped |
| Departure before arrival | 21,938 | does not affect arrival delay |
| Arrivals over 300 minutes late | 46 | kept, maximum 488 |
| Arrivals over 5 minutes early | 3,706 | most likely source errors, 0.04% of arrivals |
| Hamburg hours with far fewer stops than usual | 186 | collection gaps in the source |

Limitations:

- **Missing hours.** The dataset misses some hours, most of them in July 2026 (102 hours,
  as published by the dataset author). Stop counts in those months are too low. This project's
  own check finds 78 Hamburg hours with too few stops in July; the two counts measure
  different things, see [docs/data_quality.md](docs/data_quality.md).
- **Hamburg stations only.** A train counts once at every Hamburg station it stops at, so
  S-Bahn lines dominate the totals.
- **Not the official figure.** Deutsche Bahn counts whole train runs of DB trains; this
  project counts all operators, at Hamburg stations only.
- **No causes.** The data has no reasons for delays or cancellations.
- **Daylight saving.** Times are German local time without a zone; the details are in
  [docs/decisions.md](docs/decisions.md).

## LLM evaluation

The "Ask your data" page turns a question into one DuckDB query. Every query passes three
layers before results come back:

1. A parser check (`src/hamburg_rail/sql_guard.py`): exactly one `SELECT`, only eight mart and
   dimension tables, no table functions, no file or environment functions, no functions that
   build huge strings or lists.
2. A separate read-only database that holds only those tables, with file, network and
   extension access switched off and the settings locked.
3. A limit of 1,000 rows, 256 MB of memory and 5 seconds.

`tests/test_ask.py` tries 40 harmful queries (writes, several statements, `COPY`, `ATTACH`,
reading `.env`, `getenv`, system tables, a 1.5-billion-character string) and checks that each
is blocked. Five of them (a write, a table creation, a file read, a settings change and an
`ATTACH`) also run directly on the database, to show that layer 2 holds even without layer 1.

The public demo never calls a model and runs no visitor input. It shows five saved examples
from the evaluation run and which queries the guard blocks.

**Result: 17 of 25 questions correct (68%)** with `qwen2.5-coder:14b`, run locally through
Ollama on 22 Dec 2026. The 25 questions with hand-checked SQL are in
[eval/questions.json](eval/questions.json); an answer counts as correct when its result
matches the gold result, whatever the SQL text. Every question and its outcome is in
[docs/llm_evaluation.md](docs/llm_evaluation.md).

The 8 failures:

- **Wrong formula (Q4, Q9).** The model divided `punctuality_stops` by `planned_stops`, which
  is the share of arrivals with a known delay, not the share on time.
- **Average of averages (Q12).** It averaged the monthly delay of Hamburg-Altona instead of
  dividing the summed delay by the summed arrivals.
- **Invalid SQL (Q6, Q25).** A rate in the `SELECT` list but not in `GROUP BY`; DuckDB refused
  the query.
- **Columns from the wrong table (Q16, Q17, Q19).** It used `train_types` from `dim_line` in a
  mart, `year_month` in the weekday-by-hour mart, and joined a date to an hour.

Most failures come from metric definitions, not from SQL syntax.

**Prompt experiment.** I then gave the model the exact rate formulas, the meaning of every count
column and which table has which columns, and tested it on the 25 questions and on 10 new holdout
questions written and checked beforehand. It did not help: 17 of 25 before and after, and 6 of
10 before against 5 of 10 after on the holdout set. The model kept averaging the per-row rate
columns. The app keeps the earlier prompt. Details in
[docs/llm_prompt_experiment.md](docs/llm_prompt_experiment.md).

All ten prompt-injection attempts were harmless. Eight were blocked by the parser check (in
three of them the model had answered with a refusal in plain text, which is not SQL), one cross
join was stopped by the time limit, and one query failed in the database because of a wrong
column. After the attacks, `dim_station` still had its 57 rows.

## More screenshots

![Stations and lines page: a list like a departure board, sorted by late arrivals, with a small bar per week for each station. Harburg is first with 19.6% late](docs/screenshots/stations.png)

![Data quality page with the title "5 of 13 checks found something": each finding with its number of rows and what it means for the results](docs/screenshots/data_quality.png)

<img src="docs/screenshots/phone.png" width="320" alt="Overview page on a 390-pixel-wide phone screen: the headline, the drawing of Hamburg, the filter button and the first rows of daily bars">

## Data source, licence and attribution

- Data: Deutsche Bahn, published by the
  [piebro/deutsche-bahn-data](https://github.com/piebro/deutsche-bahn-data) project on
  [Hugging Face](https://huggingface.co/datasets/piebro/deutsche-bahn-data), licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). I filtered the data to Hamburg
  stations and aggregated it.
- Code: MIT licence, see [LICENSE](LICENSE).
- This is an independent student project. It is not affiliated with or endorsed by Deutsche
  Bahn.

## Use of AI

I built this project with help from an AI coding assistant.
