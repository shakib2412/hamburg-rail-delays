-- Q4. How often stops are cancelled, by train category, split into full and partial
SELECT
    train_category,
    count(*) AS planned_stops,
    count_if(is_cancelled) AS cancelled_stops,
    round(count_if(is_cancelled) / count(*), 4) AS cancellation_rate,
    round(count_if(is_fully_cancelled) / count(*), 4) AS fully_cancelled_rate,
    round(count_if(is_cancelled AND NOT is_fully_cancelled) / count(*), 4) AS partly_cancelled_rate,
    round(count_if(is_cancelled) / sum(count_if(is_cancelled)) OVER (), 4)
        AS share_of_all_cancelled_stops
FROM fact_train_stop
WHERE in_cancellation_base
GROUP BY train_category
ORDER BY cancellation_rate DESC;
