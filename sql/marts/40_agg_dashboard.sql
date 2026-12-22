-- Small additive aggregates for the dashboard. They hold counts, not rates, so the app can
-- filter by date, station and train type and then compute rates from the summed counts.

-- Grain: day x station x train type x planned hour.
CREATE OR REPLACE TABLE agg_station_hour_daily AS
SELECT
    service_date,
    station_id,
    train_category,
    train_type,
    planned_hour,
    count(*)::INTEGER AS planned_stops,
    count_if(is_cancelled)::INTEGER AS cancelled_stops,
    count_if(in_punctuality_base)::INTEGER AS punctuality_stops,
    count_if(in_punctuality_base AND is_on_time)::INTEGER AS on_time_stops,
    count_if(in_punctuality_base AND arrival_delay_min >= 15)::INTEGER AS delayed_15_stops,
    coalesce(sum(arrival_delay_min) FILTER (WHERE in_punctuality_base), 0)::INTEGER
        AS sum_arrival_delay_min
FROM fact_train_stop
WHERE in_cancellation_base
GROUP BY ALL;

-- Grain: day x line x station x train type.
CREATE OR REPLACE TABLE agg_line_station_daily AS
SELECT
    service_date,
    line_id,
    station_id,
    train_category,
    train_type,
    count(*)::INTEGER AS planned_stops,
    count_if(is_cancelled)::INTEGER AS cancelled_stops,
    count_if(in_punctuality_base)::INTEGER AS punctuality_stops,
    count_if(in_punctuality_base AND is_on_time)::INTEGER AS on_time_stops,
    count_if(in_punctuality_base AND arrival_delay_min >= 15)::INTEGER AS delayed_15_stops,
    coalesce(sum(arrival_delay_min) FILTER (WHERE in_punctuality_base), 0)::INTEGER
        AS sum_arrival_delay_min
FROM fact_train_stop
WHERE in_cancellation_base
GROUP BY ALL;
