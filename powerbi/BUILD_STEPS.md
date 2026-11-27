# Power BI - build steps (manual)

> **Status: PENDING.** The `.pbix` file and its screenshot have to be built by hand in Power BI Desktop
> (Windows). Nothing in this repo pretends to be a Power BI screenshot.

The pipeline exports the model as CSV files in this folder (`python -m adoptiq.pipeline`). All data is SYNTHETIC.

| File | Role | Grain | Key |
|---|---|---|---|
| `dim_account.csv` | dimension (+ account-level metrics and health score) | 1 row per account | account_id |
| `fact_daily_usage.csv` | fact | account x day | account_id, event_date |
| `fact_weekly_usage.csv` | fact | account x week (weeks end on the as-of date) | account_id, week_start |
| `fact_feature_adoption.csv` | fact | account x key feature (last 28 days) | account_id, feature |
| `fact_tickets.csv` | fact (issue log) | 1 row per ticket | ticket_id |

## Steps

1. **Get data -> Text/CSV**, load all five files. In Power Query set types:
   - dates: `contract_start`, `renewal_date`, `event_date`, `week_start` -> Date; `opened_ts`, `closed_ts` -> Date/Time
   - `seat_utilisation`, `stickiness`, `usage_trend`, `feature_breadth`, `adoption_pct` -> Decimal (format as %)
   - `renewal_in_window`, `renewal_at_risk`, `is_open`, `sla_breached`, `escalated`, `adopted` -> True/False
2. **Model view**: relate `dim_account[account_id]` 1 -> * to `account_id` in each fact table
   (single direction, dimension filters facts).
3. Add a **Date table**: `Date = CALENDAR(MIN(fact_daily_usage[event_date]), MAX(fact_daily_usage[event_date]))`,
   mark as date table, relate `Date[Date]` 1 -> * `fact_daily_usage[event_date]`.
4. Create the measures in [DAX_measures.md](DAX_measures.md) in a `_Measures` table.
5. **Page 1 - Portfolio**: cards (Accounts, Green/Amber/Red counts, Median Seat Utilisation, Renewals At Risk 90d);
   stacked column `industry` x `[Accounts]` legend `health_band` (colours Green #2E7D32, Amber #F9A825, Red #C62828);
   scatter `seat_utilisation` vs `health_score` by account.
6. **Page 2 - Account**: slicer `account_name`; line chart `fact_weekly_usage[week_start]` x `wau`;
   bar `fact_feature_adoption[feature]` x `adoption_pct`; table of open tickets.
7. **Page 3 - Renewals**: table filtered `renewal_in_window = TRUE`, sorted by `days_to_renewal`,
   conditional formatting on `health_band`.
8. **Page 4 - SLA**: cards (Open Tickets, SLA Breach Rate, Escalated Open); column chart breach rate by `priority`;
   column chart open tickets by `aging_bucket`.
9. Add a text box on every page: "SYNTHETIC data - portfolio project".
10. Save as `powerbi/adoptiq.pbix`, export page 1 as PNG to `docs/screenshots/08-powerbi.png`,
    and replace the "Power BI screenshot pending" TODO in the README.
