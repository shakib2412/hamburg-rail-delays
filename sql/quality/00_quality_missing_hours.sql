-- Hours that probably have missing data. Every local hour that exists in Europe/Berlin is
-- generated from a timestamptz series, so the hour skipped at the spring DST change
-- (02:00 on the last Sunday of March) is never expected, and the repeated autumn hour is
-- one local hour. An hour is flagged when its rail stops fall below a share of the median
-- for the same weekday and hour, and that median is large enough to judge.
CREATE OR REPLACE TABLE quality_missing_hours AS
WITH expected AS (
    SELECT DISTINCT date_trunc('hour', ts AT TIME ZONE 'Europe/Berlin') AS local_hour
    FROM (
        SELECT unnest(generate_series(
            timezone('Europe/Berlin', getvariable('period_start')::TIMESTAMP),
            timezone('Europe/Berlin', getvariable('period_end')::TIMESTAMP) - INTERVAL 1 HOUR,
            INTERVAL 1 HOUR
        )) AS ts
    )
),
observed AS (
    SELECT date_trunc('hour', planned_time) AS local_hour, count(*) AS n_stops
    FROM fact_train_stop
    WHERE in_cancellation_base
    GROUP BY 1
),
hours AS (
    SELECT
        e.local_hour,
        isodow(e.local_hour) AS iso_weekday,
        hour(e.local_hour) AS hour_of_day,
        coalesce(o.n_stops, 0) AS n_stops
    FROM expected AS e
    LEFT JOIN observed AS o USING (local_hour)
),
scored AS (
    SELECT
        *,
        median(n_stops) OVER (PARTITION BY iso_weekday, hour_of_day) AS median_stops
    FROM hours
)
SELECT
    local_hour,
    strftime(local_hour, '%Y-%m') AS year_month,
    n_stops,
    median_stops
FROM scored
WHERE median_stops >= getvariable('missing_hour_min_median_stops')
  AND n_stops < getvariable('missing_hour_share') * median_stops
ORDER BY local_hour;
