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
| `impossible_time_order` | warning | warn | 21,938 | Actual departure before actual arrival, median gap 3 minutes |
| `extreme_delays` | warning | warn | 46 | Arrivals over 300 minutes late, maximum 488 |
| `negative_delays` | warning | warn | 3,706 | Arrivals over 5 minutes early, minimum -611 |
| `missing_hours` | warning | warn | 186 | Hours with far fewer stops than usual, see below |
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
[dataset README](https://github.com/piebro/deutsche-bahn-data#missing-data)). Missing hours
show up as hours with almost no stops.

| Month | Detected here | Reported by the dataset |
|---|---:|---:|
| 2025-12 | 0 | 0 |
| 2026-01 | 0 | 0 |
| 2026-02 | 7 | 7 |
| 2026-03 | 10 | 10 |
| 2026-04 | 32 | 34 |
| 2026-05 | 31 | 30 |
| 2026-06 | 8 | 6 |
| 2026-07 | 78 | 102 |
| 2026-08 | 5 | 5 |
| 2026-09 | 0 | 0 |
| 2026-10 | 1 | 0 |
| 2026-11 | 14 | 23 |

Source: `sql/analysis/09_data_trust.sql`. The method is in `docs/decisions.md`. It does not judge
deep-night hours with fewer than 30 stops in a typical week, which explains most of the gap in
July and November.

**Effect:** stop counts in these months are too low. Rates are less affected, because the
missing hours are missing completely, not filled with wrong values. They could still be biased
if punctuality in the missing hours was different from the rest.

## Limitations

- **No reasons.** The data says that a train was late or cancelled, never why. This project
  makes no claim about causes.
- **Hamburg stations only.** A train counts once per Hamburg station it stops at. An S1 that
  stops at 20 Hamburg stations counts 20 times. This is why S-Bahn lines dominate the totals.
- **Not the official figure.** See the last section of `docs/metrics.md`.
- **Station coverage before November 2025.** Before 2025-11-03 the source covers only about
  100 large stations. This project starts in December 2025 and never compares across that date.
- **Daylight saving.** See `docs/decisions.md`.
