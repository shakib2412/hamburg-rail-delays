-- Fact table: one row is one train stop at one Hamburg station.
-- Rules (see docs/metrics.md):
--   * rows without any planned time are dropped (they have no train type, no delay and
--     cannot be placed on a day or hour; the quality report counts them)
--   * only stops whose planned day is inside the analysis period are kept
--   * duplicate ids are resolved explicitly: keep the row from the month file that matches
--     the stop's planned month, otherwise the newest file
--   * line ids are normalised ('3' on an S train -> 'S3', 'RE6x' -> 'RE6X', '' -> null)
--   * train types are matched case-insensitively (the source has both 'ICE' and 'ice')
--     and take the spelling from config/train_types.csv
--   * arrival delay is computed from planned and actual arrival time, because Deutsche Bahn
--     measures punctuality on arrival; the source column delay_in_min uses departure first
CREATE OR REPLACE TABLE fact_train_stop AS
WITH typed AS (
    SELECT
        s.id AS stop_id,
        m.station_id,
        s.eva,
        -- A missing train type becomes UNKNOWN: kept and reported, but not counted as rail.
        coalesce(tt.train_type, upper(s.train_type), 'UNKNOWN') AS train_type,
        coalesce(tt.train_category, 'Other') AS train_category,
        CASE WHEN s.train_type IS NULL THEN FALSE ELSE coalesce(tt.is_rail, TRUE) END AS is_rail,
        s.train_number,
        -- Upper-case and trim; an empty string means no line.
        nullif(upper(replace(trim(s.line_number), ' ', '')), '') AS line_number,
        s.train_line_ride_id,
        s.train_line_station_num,
        s.final_destination_station,
        s.planned_time,
        s.planned_time::DATE AS service_date,
        hour(s.planned_time) AS planned_hour,
        s.arrival_planned_time,
        s.arrival_change_time AS arrival_actual_time,
        s.departure_planned_time,
        s.departure_change_time AS departure_actual_time,
        coalesce(s.arrival_is_canceled, FALSE) AS is_arrival_cancelled,
        coalesce(s.departure_is_canceled, FALSE) AS is_departure_cancelled,
        coalesce(s.is_additional_stop, FALSE) AS is_additional_stop,
        coalesce(s.is_replacement_train, FALSE) AS is_replacement_train,
        s.replaced_train_number,
        coalesce(s.has_plan_record, FALSE) AS has_plan_record,
        s.delay_in_min AS source_delay_min,
        s.source_month
    FROM stg_train_stop AS s
    INNER JOIN map_eva_station AS m ON m.eva = s.eva
    LEFT JOIN seed_train_type AS tt ON upper(tt.train_type) = upper(s.train_type)
    WHERE s.planned_time IS NOT NULL
      AND s.planned_time >= getvariable('period_start')::TIMESTAMP
      AND s.planned_time < getvariable('period_end')::TIMESTAMP
),

deduplicated AS (
    SELECT *
    FROM typed
    QUALIFY row_number() OVER (
        PARTITION BY stop_id
        ORDER BY (source_month = strftime(service_date, '%Y-%m')) DESC, source_month DESC
    ) = 1
),

with_metrics AS (
    SELECT
        *,
        CASE
            WHEN train_type IN ('Bus', 'SEV') THEN 'Bus ' || coalesce(line_number, train_type)
            WHEN line_number IS NULL THEN train_type
            -- Some rows carry only the number ('3' for S3): prefix the train type.
            WHEN regexp_matches(line_number, '^[0-9]+$') THEN upper(train_type) || line_number
            ELSE line_number
        END AS line_id,
        CASE
            WHEN arrival_planned_time IS NOT NULL
             AND arrival_actual_time IS NOT NULL
             AND NOT is_arrival_cancelled
            THEN date_diff('minute', arrival_planned_time, arrival_actual_time)
        END AS arrival_delay_min,
        CASE
            WHEN departure_planned_time IS NOT NULL
             AND departure_actual_time IS NOT NULL
             AND NOT is_departure_cancelled
            THEN date_diff('minute', departure_planned_time, departure_actual_time)
        END AS departure_delay_min,
        is_arrival_cancelled OR is_departure_cancelled AS is_cancelled,
        (arrival_planned_time IS NULL OR is_arrival_cancelled)
            AND (departure_planned_time IS NULL OR is_departure_cancelled) AS is_fully_cancelled
    FROM deduplicated
)

SELECT
    *,
    -- Cancellation base: every planned rail stop. Additional stops are not in the timetable.
    is_rail AND NOT is_additional_stop AS in_cancellation_base,
    -- Punctuality base: planned rail arrivals that happened and have a known delay.
    is_rail
        AND NOT is_additional_stop
        AND arrival_delay_min IS NOT NULL AS in_punctuality_base,
    arrival_delay_min < getvariable('on_time_threshold_min') AS is_on_time
FROM with_metrics;
