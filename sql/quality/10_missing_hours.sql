-- Warning: hours that probably have missing source data (see quality_missing_hours).
SELECT
    coalesce(sum(n), 0) AS failing_rows,
    coalesce(
        'by month: ' || string_agg(year_month || '=' || n, ', ' ORDER BY year_month),
        'no hours look missing'
    ) AS details
FROM (
    SELECT year_month, count(*) AS n
    FROM quality_missing_hours
    GROUP BY year_month
);
