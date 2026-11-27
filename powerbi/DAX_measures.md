# DAX measures for the AdoptIQ Power BI model

Tables: `dim_account`, `fact_daily_usage`, `fact_weekly_usage`, `fact_feature_adoption`, `fact_tickets`
(see BUILD_STEPS.md). Each measure mirrors a number the Python pipeline writes to `metrics.json`, so the
report can be checked against it.

```DAX
Accounts = COUNTROWS ( dim_account )

Green Accounts = CALCULATE ( [Accounts], dim_account[health_band] = "Green" )
Amber Accounts = CALCULATE ( [Accounts], dim_account[health_band] = "Amber" )
Red Accounts   = CALCULATE ( [Accounts], dim_account[health_band] = "Red" )

Avg Health Score = AVERAGE ( dim_account[health_score] )

Licensed Seats = SUM ( dim_account[licensed_seats] )
Active Users (MAU) = SUM ( dim_account[mau] )

-- portfolio-level utilisation (seat-weighted)
Seat Utilisation = DIVIDE ( [Active Users (MAU)], [Licensed Seats] )

-- matches metrics.json adoption.median_seat_utilisation
Median Seat Utilisation = MEDIAN ( dim_account[seat_utilisation] )

Stickiness (DAU/MAU) = DIVIDE ( SUM ( dim_account[dau] ), SUM ( dim_account[mau] ) )

Renewals Next 90d = CALCULATE ( [Accounts], dim_account[renewal_in_window] = TRUE () )
Renewals At Risk 90d = CALCULATE ( [Accounts], dim_account[renewal_at_risk] = TRUE () )
Seats At Risk 90d = CALCULATE ( [Licensed Seats], dim_account[renewal_at_risk] = TRUE () )

-- usage
Events = SUM ( fact_daily_usage[events] )
Avg Daily Active Users = AVERAGEX ( VALUES ( fact_daily_usage[event_date] ),
                                    CALCULATE ( SUM ( fact_daily_usage[active_users] ) ) )
Weekly Active Users = SUM ( fact_weekly_usage[wau] )

Feature Adoption % = DIVIDE ( SUM ( fact_feature_adoption[users_using] ),
                              SUM ( fact_feature_adoption[eligible_users] ) )

-- tickets / SLA
Tickets = COUNTROWS ( fact_tickets )
Open Tickets = CALCULATE ( [Tickets], fact_tickets[is_open] = TRUE () )
SLA Breaches = CALCULATE ( [Tickets], fact_tickets[sla_breached] = TRUE () )
SLA Breach Rate = DIVIDE ( [SLA Breaches], [Tickets] )
Open Past SLA = CALCULATE ( [Tickets], fact_tickets[is_open] = TRUE (), fact_tickets[sla_breached] = TRUE () )
Escalated Open = CALCULATE ( [Tickets], fact_tickets[escalated] = TRUE () )
Median Resolution Hours = CALCULATE ( MEDIAN ( fact_tickets[hours_open] ), fact_tickets[is_open] = FALSE () )
```
