# Data quality and limitations

`uv run hamburg-rail quality` runs every check in `sql/quality/` and stores the result in the
table `quality_results` (exported to `data/aggregates/quality_results.parquet`, shown on the
dashboard page "Data quality"). A check with severity **error** stops the pipeline. A check
with severity **warning** only goes into the report.

Each check has tests with a small good and a small bad example in `tests/test_quality.py`.

## Checks and the result on the real data

Run on 2026-12-22 over 2025-12 to 2026-11 (9,776,092 ingested rows, 9,713,626 fact rows).

| Check | Severity | Result | Rows | What it found |
|---|---|---|---:|---|
| `duplicate_ids` | error | pass | 0 | Every stop id is unique in the fact table |
| `duplicate_ids_source` | warning | pass | 0 | No id appeared twice in the source either |
| `missing_required_fields` | error | pass | 0 | |
| `rows_without_plan` | warning | warn | 62,437 | Rows with no planned time, no train type and no delay; dropped |
| `unknown_stations` | warning | pass | 0 | Every Hamburg-like station name is in the reviewed list |
| `unknown_train_types` | warning | pass | 0 | After adding 8 rare types found by this check (`DB`, `GV`, `ic`, ...) |
| `impossible_time_order` | warning | warn | 21,938 | Planned or actual departure before arrival (21,929 by actual times, 63 by planned times), median actual gap 3 minutes |
| `extreme_delays` | warning | warn | 46 | Arrivals over 300 minutes late, maximum 488 |
| `negative_delays` | warning | warn | 3,706 | Arrivals over 5 minutes early, minimum -611 |
| `missing_hours` | warning | warn | 186 | Hamburg hours with far fewer stops than usual, see below |
| `missing_days` | error | pass | 0 | Every day has stops |
| `month_coverage` | error | pass | 0 | All 12 months ingested |
| `mart_totals` | error | pass | 0 | All marts and dashboard aggregates add up to the fact table |

In addition, 29 rows had a planned time outside the period (late on 30 November 2025) and were
dropped by the period filter.

### Notes on the warnings

- **Early arrivals.** The −611 minute values are a group of S-Bahn stops on 2026-02-05 whose
  actual time is about ten hours before the planned time. No train runs ten hours early, so this
  is most likely a source error. These rows count as on time. Together with all other arrivals more than
  5 minutes early they are 0.04% of the punctuality base, so the effect on the rates is small.
- **Departure before arrival.** About a third of these stops are cancelled. For the rest the
  gap is a few minutes, which looks like a forecast that was updated for one event and not the
  other. Arrival delay is computed only from arrival times, so this does not change the
  punctuality rate.

## Missing hours

Some hours are missing in the source because the collection job did not run (see the
[dataset README](https://github.com/piebro/deutsche-bahn-data#missing-data)). Two different
counts appear in this project:

- **Published by the dataset:** hours without a raw API response, counted by the dataset
  author for all of Germany. The Overview uses this count for its lighter months and in the
  summary, because it describes the gap itself. It comes from `config/source_missing_hours.csv`,
  copied by hand from the dataset README.
- **Hamburg hours with too few stops (this project):** planned hours whose Hamburg stop count is
  below 20% of the median for the same weekday and hour. Hours whose median is under 30 stops
  are not judged. This is the `missing_hours` quality check
  (`sql/quality/00_quality_missing_hours.sql`); it shows how far the gap reached the Hamburg
  data.

| Month | Published by the dataset | Hamburg hours with too few stops |
|---|---:|---:|
| Dec 2025 | 0 | 0 |
| Jan 2026 | 0 | 0 |
| Feb 2026 | 7 | 7 |
| Mar 2026 | 10 | 10 |
| Apr 2026 | 34 | 32 |
| May 2026 | 30 | 31 |
| Jun 2026 | 6 | 8 |
| Jul 2026 | 102 | 78 |
| Aug 2026 | 5 | 5 |
| Sep 2026 | 0 | 0 |
| Oct 2026 | 0 | 1 |
| Nov 2026 | 23 | 14 |

### Why the counts differ (checked on 22 Dec 2026)

The counts measure different things, so neither is a mistake in itself. The mistake was that an
earlier version of the dashboard labelled the Hamburg count "h missing", as if it were the
published number. What was checked:

1. **The processed files do not show the gaps.** Across all of Germany, every planned hour in
   April, May and July 2026 has stops (the quietest hour has 85), and every stop has a change
   time. The `time` column and the change-time columns of `monthly_processed_data` were read
   for this; the gaps can only be counted from the raw API data, which this project does not
   download.
2. **Collection runs are not hourly.** `snapshot_timestamp` in `monthly_processed_data_change`
   has about 130 distinct hours per month, roughly one run every six hours. One run brings
   timetable data for several hours, so a skipped run does not always remove the stops of
   the hours it covers.
3. **The July nights.** The dataset says most of July's 102 hours are 23:00 to 04:00 between
   18 and 25 July. Those are 48 hours. In the Hamburg data, 20 of them have too few stops and
   are flagged, 10 are too quiet to judge (fewer than 30 stops in a usual week, mostly the
   nights from Sunday to Monday), and 18 look normal because their stops arrived with another
   run.

Small differences in the other direction (May 31 vs 30, June 8 vs 6, October 1 vs 0) are
Hamburg hours with few stops that the dataset does not list, for example a local disruption.

**Effect:** stop counts in months with many missing hours are too low. Rates are less
affected, because missing hours are missing completely, not filled with wrong values. They
could still be biased if punctuality in the missing hours differed from the rest.

## Limitations

- **No reasons.** The data says that a train was late or cancelled, never why. This project
  makes no claim about causes.
- **Hamburg stations only.** A train counts once per Hamburg station it stops at. An S1 that
  stops at 20 Hamburg stations counts 20 times. This is why S-Bahn lines dominate the totals.
- **Not the official figure.** See the last section of `docs/metrics.md`.
- **Station coverage before November 2025.** Before 2025-11-03 the source covers only about
  100 large stations. This project starts in December 2025 and never compares across that date.
- **Daylight saving.** See `docs/decisions.md`.
