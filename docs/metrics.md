# Metric definitions

All metrics are computed in SQL (`sql/marts/20_fact_train_stop.sql` sets the flags, the marts
count them). One row in `fact_train_stop` is one train stop at one Hamburg station.

## On time

A stop is on time when the train arrives **less than 6 minutes** after its planned arrival time
(up to 5:59). Arrivals that are early count as on time.

This is the threshold Deutsche Bahn uses for its operational punctuality figure
("Betriebliche Pünktlichkeit"). Its explanation page says a stop counts as punctual "wenn Züge
ihre planmäßige Ankunftszeit um weniger als 6 Minuten überschritten haben", and that the figure
covers all intermediate and terminal stops ("alle Unterwegs- und Endhalte"):
<https://www.deutschebahn.com/de/konzern/konzernprofil/zahlen_fakten/puenktlichkeitswerte-6878476>
(checked 2026-12-22).

Times in the source have whole minutes, so the rule is `arrival_delay_min < 6`.

### Arrival delay, not `delay_in_min`

`arrival_delay_min = date_diff('minute', arrival_planned_time, arrival_change_time)`.

The source column `delay_in_min` is the departure delay when the stop has a departure and the
arrival delay only otherwise (it matched the departure difference on 100% of July 2026 rows
that have a departure). Deutsche Bahn measures punctuality on arrival, so this project computes
the arrival delay itself and keeps `delay_in_min` only as `source_delay_min`.

## Punctuality rate

```
punctuality_rate = on-time stops / stops in the punctuality base
```

A stop is in the punctuality base when all of these hold:

- it is a passenger rail service (`is_rail` in `config/train_types.csv`; buses and freight are out)
- it is not an additional stop (`is_additional_stop = false`)
- it has a planned arrival, the arrival was not cancelled, and the actual arrival time is known

First stops of a train have no arrival, so they are not in the base. This matches Deutsche Bahn,
which counts intermediate and terminal stops.

## Cancellation rate

```
cancellation_rate = cancelled stops / stops in the cancellation base
```

The cancellation base is every planned passenger rail stop: `is_rail` and not an additional stop.

A stop counts as cancelled when its arrival **or** its departure is cancelled. A passenger who
wanted to board or leave the train at that station was affected either way.

The fact table also has `is_fully_cancelled`: every event the stop had planned is cancelled
(for example a through stop with both arrival and departure cancelled, or a first stop with its
departure cancelled). `sql/analysis/08_cancellations.sql` shows both numbers. In the real data
most cancelled stops are fully cancelled (S-Bahn: 3.15% fully, 0.19% only partly).

## Special rows

| Rows | How they are treated | Why |
|---|---|---|
| Additional stops (`is_additional_stop`) | In the fact table, excluded from both bases | Not in the timetable, so they cannot be "on time" or "cancelled" against a plan |
| Replacement trains (`is_replacement_train`) | Included like any other train | They are real trains with their own timetable at the station |
| No plan record (`has_plan_record = false`) but planned times present | Included | The change data still gives planned and actual times |
| No planned time at all | Dropped from the fact table, counted by the quality check `rows_without_plan` | No day, hour, train type or delay can be assigned (62,437 rows) |
| Buses (`Bus`, `SEV`) | In the fact table with `is_rail = false`, excluded from both bases | The question is about trains |
| Freight and light engines (`GV`, `LPFT`) | Same as buses | Not passenger trains |
| No train type | Kept as `UNKNOWN`, excluded from both bases, reported by `unknown_train_types` | It could be a bus or a train (0 rows in the real data) |
| Train type not in `config/train_types.csv` | Counted as rail, reported by `unknown_train_types` | New types are usually new rail products; the warning asks for a review |

## Other metrics

- **Average arrival delay** (`avg_arrival_delay_min`): mean of `arrival_delay_min` over the
  punctuality base. Early arrivals count as negative values.
- **Share 15+ minutes late** (`delayed_15_stops / punctuality_stops`).
- **Seven-day punctuality**: rolling sums of on-time stops and base stops over seven days,
  then divided. This weights each stop equally, unlike an average of seven daily rates.

## Small groups

Every rate in the dashboard and in the analysis is shown with its number of stops. Stations,
lines and weekday-hour cells with fewer than **1,000** stops in the punctuality base
(`min_stops_for_ranking` in `config/settings.toml`) are shown but never ranked.

## Differences from Deutsche Bahn's official figure

The numbers here are not comparable one to one with Deutsche Bahn's monthly figure:

- Only Hamburg stations are counted, not whole train runs across Germany.
- All operators in the data are included, for example metronom, nordbahn, AKN and Flixtrain.
  The official figure covers DB passenger trains.
- Some hours are missing in the source data (see `docs/data_quality.md`).
