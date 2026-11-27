-- Feature adoption % = share of ELIGIBLE users (users whose role the feature is meant for)
-- who used the feature at least once in the last 28 days.
-- dim_feature_roles (feature, role) is written from config/settings.yaml.
WITH feature_users AS (
    SELECT DISTINCT e.account_id, e.feature, e.user_id
    FROM stg_usage_events e
    JOIN stg_users u          ON u.user_id = e.user_id
    JOIN dim_feature_roles fr ON fr.feature = e.feature AND fr.role = u.role
    WHERE e.event_date BETWEEN :start28 AND :as_of
),
eligible AS (
    SELECT u.account_id, fr.feature, COUNT(*) AS eligible_users
    FROM stg_users u
    JOIN dim_feature_roles fr ON fr.role = u.role
    GROUP BY u.account_id, fr.feature
)
SELECT
    el.account_id,
    el.feature,
    el.eligible_users,
    COUNT(fu.user_id)                                        AS users_using,
    CAST(COUNT(fu.user_id) AS FLOAT) / el.eligible_users     AS adoption_pct
FROM eligible el
LEFT JOIN feature_users fu ON fu.account_id = el.account_id AND fu.feature = el.feature
GROUP BY el.account_id, el.feature, el.eligible_users
ORDER BY el.account_id, el.feature
