-- Q2. Station ranking by punctuality (only stations with enough stops are ranked)
WITH station AS (
    SELECT
        station_name,
        sum(punctuality_stops)::BIGINT AS punctuality_stops,
        sum(on_time_stops) / sum(punctuality_stops) AS punctuality_rate,
        sum(cancelled_stops) / sum(planned_stops) AS cancellation_rate,
        sum(sum_arrival_delay_min) / sum(punctuality_stops) AS avg_arrival_delay_min
    FROM mart_station_performance
    GROUP BY station_name
    HAVING sum(punctuality_stops) >= getvariable('min_stops_for_ranking')
)
SELECT
    rank() OVER (ORDER BY punctuality_rate) AS worst_rank,
    station_name,
    punctuality_stops,
    round(punctuality_rate, 4) AS punctuality_rate,
    round(cancellation_rate, 4) AS cancellation_rate,
    round(avg_arrival_delay_min, 2) AS avg_arrival_delay_min
FROM station
ORDER BY worst_rank
LIMIT 10;
