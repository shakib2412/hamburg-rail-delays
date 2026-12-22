# Data model

The warehouse is one DuckDB file (`data/warehouse.duckdb`, not in Git) built by
`uv run hamburg-rail build` from plain SQL files. The files run in name order:
`sql/staging/*.sql`, then `sql/marts/*.sql`.

## Layers

| Layer | Tables | Grain |
|---|---|---|
| Seeds (from `config/`) | `seed_station`, `seed_train_type`, `seed_holiday`, `seed_source_missing_hours` | one row per reviewed item |
| Staging | `stg_train_stop` | one row per ingested source row, unchanged |
| | `stg_station_candidate` | one row per Hamburg-like station name per month |
| Star schema | `fact_train_stop` | one train stop at one Hamburg station |
| | `dim_station`, `dim_line`, `dim_date`, `dim_hour` | one row per station, line, day, hour |
| Marts | `mart_daily_performance` | day |
| | `mart_station_performance` | station x month |
| | `mart_line_performance` | line x month |
| | `mart_weekday_hour` | weekday x planned hour |
| Dashboard aggregates | `agg_station_hour_daily` | day x station x train type x hour |
| | `agg_line_station_daily` | day x line x station x train type |
| Quality | `quality_results`, `quality_missing_hours` | one row per check / per flagged hour |

The marts and aggregates store the counts behind every rate (planned, cancelled, punctuality
base, on time), because counts can be summed after filtering and rates cannot.

## Star schema

```mermaid
erDiagram
    fact_train_stop }o--|| dim_station : station_id
    fact_train_stop }o--|| dim_line : line_id
    fact_train_stop }o--|| dim_date : service_date
    fact_train_stop }o--|| dim_hour : planned_hour

    fact_train_stop {
        varchar stop_id PK "source id, unique after dedup"
        varchar station_id FK
        varchar line_id FK
        date service_date FK "day of the planned time"
        int planned_hour FK "0-23, local time"
        varchar eva "source station number"
        varchar train_type
        varchar train_category "S-Bahn, Regional, Long-distance, Bus, Non-passenger"
        timestamp arrival_planned_time
        timestamp arrival_actual_time
        int arrival_delay_min
        boolean is_cancelled "arrival or departure cancelled"
        boolean is_fully_cancelled
        boolean in_cancellation_base
        boolean in_punctuality_base
        boolean is_on_time "arrival_delay_min below 6"
    }
    dim_station {
        varchar station_id PK
        varchar station_name
        int n_eva "EVA numbers merged into this station"
    }
    dim_line {
        varchar line_id PK "S1, RE7, FLX20, or the train type (ICE) for long-distance"
        varchar train_category
        varchar train_types
    }
    dim_date {
        date service_date PK
        varchar year_month
        int iso_weekday
        boolean is_public_holiday "Hamburg"
        varchar day_type "Weekday, Saturday, Sunday/holiday"
    }
    dim_hour {
        int hour_of_day PK
        varchar hour_label
        varchar time_band "Morning peak, Daytime, ..."
    }
```

## Keys and mapping rules

- **Station**: several EVA numbers can belong to one station. Hamburg Hbf, Hamburg-Altona and
  Hamburg-Harburg each have one EVA number for the mainline platforms and one for the S-Bahn.
  `config/stations.csv` maps every EVA number to a `station_id`.
- **Line**: `line_number` is null for long-distance trains, so their line is the train type
  (`ICE`, `IC`, ...). Some S-Bahn rows have only the number (`3`), which becomes `S3`. Buses get
  a `Bus ` prefix so `Bus RB81` is not mixed with the train `RB81`.
- **Date and hour**: taken from the planned time (arrival, or departure for first stops), in
  German local time as delivered. See `docs/decisions.md` for daylight saving.
- **Duplicates**: the fact table keeps one row per `id`. If an id appears in two month files,
  the row from the file of the stop's planned month wins, otherwise the newer file. In the real
  data no id appeared twice, so the rule is a safety net; the check `duplicate_ids` proves the
  result is unique.

## Pipeline

```mermaid
flowchart LR
    HF[("Hugging Face<br/>monthly Parquet<br/>~15M rows each")] -->|"ingest: DuckDB reads remotely,<br/>keeps 60 Hamburg EVA numbers"| INT[("data/interim<br/>12 files, 180 MB")]
    CFG["config/*.csv<br/>reviewed seeds"] --> BUILD
    INT --> BUILD["build: sql/staging, sql/marts"]
    BUILD --> WH[("warehouse.duckdb<br/>fact + dims + marts")]
    WH --> QC["quality: sql/quality"]
    QC -->|"errors stop"| STOP(["pipeline stops"])
    QC --> EXP["export"]
    EXP --> AGG[("data/aggregates<br/>4.6 MB, in Git")]
    AGG --> DASH["Streamlit dashboard"]
    AGG --> CSV["monthly_summary.csv"] --> GAS["Apps Script email"]
    AGG --> ASK["Ask your data (LLM)"]
```
