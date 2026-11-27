-- Weekly active users and events per account. Weeks are 7-day blocks ending on the as-of date
-- (dim_date maps every date to its week_start), so the latest week is always complete.
SELECT
    e.account_id,
    d.week_start,
    COUNT(DISTINCT e.user_id) AS wau,
    COUNT(*)                  AS events
FROM stg_usage_events e
JOIN dim_date d ON d.date_key = e.event_date
GROUP BY e.account_id, d.week_start
ORDER BY e.account_id, d.week_start
