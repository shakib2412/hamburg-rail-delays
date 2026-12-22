-- The hour attribute: 24 rows, one per local hour of the planned stop time.
CREATE OR REPLACE TABLE dim_hour AS
SELECT
    hour_of_day,
    lpad(hour_of_day::VARCHAR, 2, '0') || ':00' AS hour_label,
    CASE
        WHEN hour_of_day BETWEEN 6 AND 8 THEN 'Morning peak'
        WHEN hour_of_day BETWEEN 9 AND 15 THEN 'Daytime'
        WHEN hour_of_day BETWEEN 16 AND 18 THEN 'Evening peak'
        WHEN hour_of_day BETWEEN 19 AND 22 THEN 'Evening'
        ELSE 'Night'
    END AS time_band
FROM range(24) AS t(hour_of_day);
