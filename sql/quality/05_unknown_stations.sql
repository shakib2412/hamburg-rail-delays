-- Warning: stations whose name looks like Hamburg but are not in config/stations.csv.
-- Every reviewed EVA, included or excluded on purpose, counts as known.
SELECT
    count(DISTINCT c.eva) AS failing_rows,
    coalesce(
        'not reviewed: ' || string_agg(DISTINCT c.xml_station_name || ' (' || c.eva || ')', '; '),
        'all Hamburg-like station names are reviewed'
    ) AS details
FROM stg_station_candidate AS c
LEFT JOIN seed_station AS s USING (eva)
WHERE s.eva IS NULL;
