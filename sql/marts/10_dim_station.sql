-- One row per station. Several EVA numbers can map to one station
-- (for example Hamburg Hbf has separate EVA numbers for mainline and S-Bahn platforms).
CREATE OR REPLACE TABLE dim_station AS
SELECT
    station_id,
    any_value(station_name) AS station_name,
    count(*) AS n_eva,
    string_agg(eva, ', ' ORDER BY eva) AS eva_numbers
FROM seed_station
WHERE include
GROUP BY station_id;

-- Lookup used to map each source row to its station.
CREATE OR REPLACE TABLE map_eva_station AS
SELECT eva, station_id
FROM seed_station
WHERE include;
