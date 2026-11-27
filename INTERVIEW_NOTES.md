# AdoptIQ - interview notes (20 Q&As)

Numbers quoted here live in `metrics.json` (SYNTHETIC data). File and function names point to where each
answer is implemented, so you can open the code while answering.

---

**1. What is customer success, and how is it different from support or sales?**
Customer success is the team that makes sure a customer actually gets value from the product after they buy
it, so they renew and expand. Support reacts to individual problems (tickets); sales wins the contract;
CS is proactive and account-level: onboarding, adoption, health monitoring, business reviews, renewals.
AdoptIQ is the CSM's data toolkit for exactly that (`adoptiq/pipeline.py` runs it end to end).

**2. Usage vs adoption - what is the difference?**
Usage is raw activity: events, logins (`stg_usage_events`). Adoption is whether the *right people* use the
*right features* regularly enough to change how they work. That is why AdoptIQ measures feature adoption
against **eligible users only** (`adoptiq/sql/feature_adoption.sql`, `dim_feature_roles` from
`config/settings.yaml`): a supervisor not capturing orders is normal, a sales rep not capturing orders is an
adoption gap.

**3. How do you calculate DAU, WAU and MAU here?**
`adoptiq/sql/adoption_metrics.sql`. First a CTE `active_days` = one row per user per day with any event.
DAU = rows in the last 28 days / 28 (average daily active users). WAU = distinct users in the last 7 days.
MAU = distinct users in the last 28 days. Windows come from `window_params()` in `adoptiq/adoption.py`.
The fixture test `tests/test_adoption_sql.py` checks each one by hand.

**4. What is stickiness (DAU/MAU) and what is a good value?**
Out of everyone who used the product this month, what share uses it on a typical day. For a daily field-sales
tool you want it high (reps should open it every working day); 40-60% is decent given Sundays. The
portfolio median here is in `metrics.json -> adoption.median_stickiness_dau_mau`. A low value with high MAU
means people log in occasionally but it is not part of the daily routine.

**5. What is seat utilisation and why does it matter for renewals?**
MAU / licensed seats (`seat_utilisation` in the SQL). The customer pays per seat; at renewal, procurement
asks "how many seats did we actually use?". Low utilisation = the customer will cut seats or churn. That is
why it has the biggest weight (30) in `config/health_rules.yaml`.

**6. How does the health score work?**
`adoptiq/health.py`. Five components (seat utilisation, 4-week usage trend, feature breadth, open P1/P2
tickets, days to renewal) are each turned into 0-100 points by `component_points()` - a straight line
between a `worst` and `best` value, clipped. The score is the weighted average (`score_accounts()`), and
`health_band()` maps >= 70 to Green, >= 45 to Amber, else Red. All numbers are in YAML so CS leadership can
change them without a developer.

**7. Why those weights?**
See `docs/health_score.md`. Seat utilisation 30 (direct renewal signal), usage trend 25 (early warning),
feature breadth 20 (embedded workflows = harder to switch), open high-priority tickets 15 (trust damage, but
tickets also mean engagement), days to renewal 10 (urgency, not health). They are expert judgement.

**8. What are the weaknesses of a rule-based health score?**
Weights are not validated against real outcomes; linear scales; cliff edges at band thresholds; activity is
not business value; zero tickets is ambiguous; seasonality (Diwali, agri lean season) lowers the trend for
non-risk reasons; small accounts are noisy. With real renewal history I would back-test the bands and tune
the weights or fit a logistic regression.

**9. Why did you skip the logistic regression?**
The data is SYNTHETIC and has no real churned/renewed labels. Any label I generated would come from the
same rules that generate usage, so a model would just rediscover my generator and the accuracy would be
meaningless. `metrics.json -> logistic_regression` records that decision.

**10. How do you define "renewal at risk"?**
`flag_renewal_risk()` in `adoptiq/health.py`: renewal date within 90 days (`renewal_risk.window_days`) AND
band Amber or Red. 90 days because a renewal needs time: value review, fixing issues, commercial
negotiation. The dashboard "Renewal risk" view and the Excel summary sheet list these accounts.

**11. Walk me through the renewal cycle and where this tool helps.**
~120-90 days out: check health, fix adoption gaps (training, re-activation). ~90-60: business review with
the sponsor showing value (orders captured, visits logged). ~60-30: commercial proposal with the account
manager, resolve escalations. ~30-0: sign. AdoptIQ flags the account at the start of that window and
`next_actions()` suggests concrete steps.

**12. How do SLAs work in your issue log?**
`adoptiq/issues.py -> add_sla_fields()`. Each priority has a resolution target in `config/sla.yaml`
(P1 8h, P2 24h, P3 72h, P4 120h). `hours_open` = resolution time for closed tickets, or age up to the
end of the as-of day for open ones. `sla_breached` = hours_open > target. Open tickets also get an aging
bucket (0-1d ... >14d) via `aging_bucket()`.

**13. What are your escalation rules and why?**
`escalation_reason()`: an open ticket escalates if (a) it is P1 and open > 4h - half the 8h SLA, so there is
time to act before the breach; (b) it is P1/P2 and has already breached SLA; or (c) the account is Red -
any open issue on a fragile account is a churn risk. First matching rule wins and the reason is stored, so
the escalation meeting knows *why*. Tested in `tests/test_sla.py`.

**14. What data-quality problems did you handle?**
`adoptiq/load.py`: events with missing or unknown account IDs, exact duplicate events, events after the
as-of date, duplicate tickets (same account/subject/category/opened time), tickets closed before opened,
invalid priority. Bad rows go to one `dq_quarantine` table with `source_table`, `reason` and the original
record as JSON, so nothing disappears silently and counts appear in `metrics.json`.

**15. Why quarantine instead of just dropping bad rows?**
Audit and feedback. A CSM or data engineer can see what was excluded, report the bug (e.g. the mobile app
not sending account_id), and re-process rows once fixed. Silent drops make metrics drift without anyone
knowing why.

**16. How would a CSM use the weekly Excel report?**
`adoptiq/report.py -> build_report()`. Monday morning: the Summary sheet shows band counts and the
renewals-at-risk list for the team meeting; each at-risk account has its own sheet with health components,
8-week usage trend (with chart), open issues and next actions - ready to paste into a customer email or a
QBR deck. Excel because managers and customers can open it without dashboard access.

**17. Why both Streamlit and Power BI?**
Streamlit (`app/dashboard.py`) is code I control and can test end to end; Power BI is what many companies
use for standard reporting. The pipeline exports a clean star-schema-like model (`powerbi/*.csv`) and
`powerbi/DAX_measures.md` mirrors the Python metrics so both tools give the same numbers.

**18. How does this map to a real SaaS product's telemetry?**
In production the events would come from the mobile/web app's analytics stream (e.g. Segment, Mixpanel,
or app logs into a warehouse) with a tenant/account ID on every event, users from the admin/identity
service, tickets from Zendesk/Freshdesk/Jira, and contracts from the CRM (Salesforce/HubSpot). The same
layers apply: raw -> DQ -> staging -> metrics marts -> health -> reports, scheduled daily (Airflow/dbt).

**19. How do you make SQL run on both SQLite and PostgreSQL?**
Dates are stored as ISO text so `BETWEEN '2026-10-24' AND '2026-11-20'` works identically; integer
division is avoided with `CAST(... AS FLOAT)`; week bucketing is done with a `dim_date` table instead of
engine-specific date functions. CI (`.github/workflows/ci.yml`) runs the tests and the full pipeline on a
PostgreSQL service container and asserts both engines produce identical `metrics.json`.

**20. If you joined us, what would you improve first?**
Back-test the health score against real renewals; add outcome metrics (order value growth through the app,
outlet coverage) next to activity; add a "score change week over week" alert; automate the weekly report
email; and capture CSM actions taken per account so we can measure which playbooks actually save renewals.
