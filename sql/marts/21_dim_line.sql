-- One row per line. Most long-distance trains have no line number in the source, so their
-- "line" is the train type (for example ICE); the few that have one (FLX20) keep it.
-- Lines run by several operators or train types (RE1 runs as RB and RE) take the category
-- of the type with the most stops.
CREATE OR REPLACE TABLE dim_line AS
SELECT
    line_id,
    arg_max(train_category, n_stops) AS train_category,
    bool_or(line_number IS NOT NULL) AS has_line_number,
    string_agg(DISTINCT train_type, ', ' ORDER BY train_type) AS train_types,
    sum(n_stops)::BIGINT AS n_stops
FROM (
    SELECT line_id, line_number, train_type, train_category, count(*) AS n_stops
    FROM fact_train_stop
    GROUP BY ALL
)
GROUP BY line_id;
