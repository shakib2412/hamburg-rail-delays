-- One row per calendar day in the analysis period, with Hamburg public holidays.
CREATE OR REPLACE TABLE dim_date AS
WITH days AS (
    SELECT unnest(generate_series(
        getvariable('period_start')::DATE,
        getvariable('period_end')::DATE - INTERVAL 1 DAY,
        INTERVAL 1 DAY
    ))::DATE AS service_date
)
SELECT
    d.service_date,
    year(d.service_date) AS year_number,
    month(d.service_date) AS month_number,
    date_trunc('month', d.service_date)::DATE AS month_start,
    strftime(d.service_date, '%Y-%m') AS year_month,
    isodow(d.service_date) AS iso_weekday,
    strftime(d.service_date, '%a') AS weekday_short,
    isodow(d.service_date) >= 6 AS is_weekend,
    h.holiday_name IS NOT NULL AS is_public_holiday,
    h.holiday_name,
    CASE
        WHEN h.holiday_name IS NOT NULL OR isodow(d.service_date) = 7 THEN 'Sunday/holiday'
        WHEN isodow(d.service_date) = 6 THEN 'Saturday'
        ELSE 'Weekday'
    END AS day_type
FROM days AS d
LEFT JOIN seed_holiday AS h ON h.holiday_date = d.service_date;
