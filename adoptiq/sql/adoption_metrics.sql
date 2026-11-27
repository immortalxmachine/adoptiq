-- Adoption metrics per account. Window = last 28 days ending on the as-of date (inclusive).
-- Runs unchanged on SQLite and PostgreSQL (dates are ISO text, so BETWEEN works on both).
WITH active_days AS (          -- one row per user per day on which they did anything
    SELECT DISTINCT account_id, user_id, event_date
    FROM stg_usage_events
    WHERE event_date BETWEEN :start28 AND :as_of
),
dau AS (                       -- DAU = average daily active users over the 28 days
    SELECT account_id, CAST(COUNT(*) AS FLOAT) / 28 AS dau
    FROM active_days
    GROUP BY account_id
),
wau AS (                       -- WAU = distinct active users in the last 7 days
    SELECT account_id, COUNT(DISTINCT user_id) AS wau
    FROM active_days
    WHERE event_date >= :start7
    GROUP BY account_id
),
mau AS (                       -- MAU = distinct active users in the last 28 days
    SELECT account_id, COUNT(DISTINCT user_id) AS mau
    FROM active_days
    GROUP BY account_id
),
events_now AS (                -- total events in the last 4 weeks
    SELECT account_id, COUNT(*) AS events_last_4w
    FROM stg_usage_events
    WHERE event_date BETWEEN :start28 AND :as_of
    GROUP BY account_id
),
events_prev AS (               -- total events in the 4 weeks before that
    SELECT account_id, COUNT(*) AS events_prev_4w
    FROM stg_usage_events
    WHERE event_date BETWEEN :prev_start AND :prev_end
    GROUP BY account_id
),
provisioned AS (
    SELECT account_id, COUNT(*) AS provisioned_users
    FROM stg_users
    GROUP BY account_id
)
SELECT
    a.account_id,
    a.licensed_seats,
    COALESCE(p.provisioned_users, 0)                         AS provisioned_users,
    COALESCE(d.dau, 0)                                       AS dau,
    COALESCE(w.wau, 0)                                       AS wau,
    COALESCE(m.mau, 0)                                       AS mau,
    -- seat utilisation = active users / seats the customer pays for
    CAST(COALESCE(m.mau, 0) AS FLOAT) / a.licensed_seats     AS seat_utilisation,
    -- stickiness = DAU / MAU (how many of the monthly users come back on a typical day)
    CASE WHEN COALESCE(m.mau, 0) = 0 THEN 0
         ELSE COALESCE(d.dau, 0) / m.mau END                 AS stickiness,
    COALESCE(n.events_last_4w, 0)                            AS events_last_4w,
    COALESCE(e.events_prev_4w, 0)                            AS events_prev_4w,
    -- 4-week usage trend = % change in events vs the previous 4 weeks (NULL if no history)
    CASE WHEN COALESCE(e.events_prev_4w, 0) = 0 THEN NULL
         ELSE CAST(COALESCE(n.events_last_4w, 0) - e.events_prev_4w AS FLOAT) / e.events_prev_4w
    END                                                      AS usage_trend
FROM stg_accounts a
LEFT JOIN provisioned p ON p.account_id = a.account_id
LEFT JOIN dau d         ON d.account_id = a.account_id
LEFT JOIN wau w         ON w.account_id = a.account_id
LEFT JOIN mau m         ON m.account_id = a.account_id
LEFT JOIN events_now n  ON n.account_id = a.account_id
LEFT JOIN events_prev e ON e.account_id = a.account_id
ORDER BY a.account_id
