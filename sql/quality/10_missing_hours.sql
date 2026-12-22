-- Warning: Hamburg hours with far fewer stops than usual (see quality_missing_hours). This is
-- not the same count as the missing hours the dataset author publishes; see
-- docs/data_quality.md.
SELECT
    coalesce(sum(n), 0) AS failing_rows,
    coalesce(
        'by month: ' || string_agg(
            strftime(strptime(year_month, '%Y-%m'), '%b %Y') || ' ' || n, ', ' ORDER BY year_month
        ),
        'no hours look missing'
    ) AS details
FROM (
    SELECT year_month, count(*) AS n
    FROM quality_missing_hours
    GROUP BY year_month
);
