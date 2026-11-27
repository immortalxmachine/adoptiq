# Account health score - design notes

Code: `adoptiq/health.py` | Rules: `config/health_rules.yaml` (edit weights there, no code change needed).

## How a score is built

1. Each of five **components** is measured per account (from `mart_adoption` and the issue log).
2. Each component becomes **0-100 points** with a straight line between a `worst` value (0 points) and a
   `best` value (100 points); anything beyond is clipped (`component_points`).
   Example: seat utilisation worst 0.20, best 0.80 -> 0.50 gives 50 points.
3. **Score = weighted average of the points** = sum(points x weight) / sum(weights). Weights sum to 100.
4. **Band**: score >= 70 Green, >= 45 Amber, otherwise Red (`health_band`).
5. **Renewal at risk** = renewal date within 90 days AND band Amber or Red (`flag_renewal_risk`).

## The components and why each weight

| Component | Measure | Worst -> Best | Weight | Why this weight |
|---|---|---|---|---|
| Seat utilisation | MAU / licensed seats | 20% -> 80% | **30** | The customer pays per seat. Unused seats are the first thing procurement cuts at renewal ("shelfware"), so it is the strongest single renewal signal. 80% is "best" because some seats are always spare (leave, vacancies). |
| Usage trend | events last 4 weeks vs previous 4 weeks | -30% -> +10% | **25** | Direction matters as much as level: a well-adopted account that is falling is an early warning months before seats drop. A 30% fall gets 0 points. |
| Feature breadth | share of 5 key features used by >= 30% of eligible users | 0 -> 1 | **20** | Customers who only use order capture can switch vendors easily; accounts using schemes, route planning and reports are embedded in their workflow ("stickier"). |
| Open high-priority tickets | open P1 + P2 tickets | 3 -> 0 | **15** | Unresolved serious problems damage trust quickly, but tickets also show engagement, so the weight is moderate. 3+ open P1/P2 = 0 points. |
| Days to renewal | renewal date - as-of date | 30 -> 180 days | **10** | Not health in itself but **urgency**: the same weak account is more dangerous 30 days before renewal than 300. Low weight so it nudges, not dominates. |

Missing values (e.g. no usage in the previous 4 weeks for a brand-new account, so no trend) get a neutral
50 points instead of being punished.

Feature adoption uses only **eligible users** as the denominator (e.g. reports are for supervisors and
admins, order capture for sales reps; mapping in `config/settings.yaml`), otherwise role-specific features
would look artificially low.

## Weaknesses (say these in an interview)

- **Weights are judgement, not learned.** With real renewal/churn outcomes you would back-test: do Red
  accounts actually churn more? Tune weights (or fit a logistic regression) on history. This repo skips the
  model because the SYNTHETIC data has no real labels - a model would just learn the generator.
- **Linear scales** treat 20%->30% the same as 70%->80% seat utilisation; reality is probably not linear.
- **Thresholds create cliffs**: 69.9 is Amber, 70 is Green. CSMs should look at the trend of the score too.
- **Activity is not value.** Logins and events do not prove the customer gets business results (orders
  growth, distributor coverage). Real health scores add outcome metrics, NPS/CSAT and sponsor engagement.
- **Ticket count is ambiguous**: zero tickets can mean "happy" or "disengaged".
- **Seasonality**: festival weeks (Diwali) and agri lean seasons depress the 4-week trend for reasons that
  are not risk; compare with the same period last year when history exists.
- **Small accounts are noisy**: in an 8-seat account one user leaving moves utilisation by 12 points.
