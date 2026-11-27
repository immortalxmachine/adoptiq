-- Daily active users and events per account (used by the Power BI model and the dashboard).
SELECT
    account_id,
    event_date,
    COUNT(DISTINCT user_id) AS active_users,
    COUNT(*)                AS events
FROM stg_usage_events
GROUP BY account_id, event_date
ORDER BY account_id, event_date
