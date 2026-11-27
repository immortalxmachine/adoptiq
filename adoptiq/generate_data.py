"""SYNTHETIC data generator for AdoptIQ.

No usable real public dataset with B2B SaaS accounts + users + daily usage events + support
tickets exists with a clear licence (see data/README.md), so we simulate one. Everything here is
SYNTHETIC and seeded, so every run produces exactly the same data.

The imaginary product: a SaaS platform for retail sales teams (FMCG, pharma, agri-inputs).
Field sales reps capture orders and log outlet visits, supervisors view reports and plan routes,
admins configure the account.

Patterns built in:
  * profiles per account: healthy, declining, ramping (new customer onboarding), low_adoption
  * weekly pattern: Sunday almost no field activity, Saturday reduced
  * seasonal dips: agri-inputs lean season (June-July) and a festival week (Diwali, early Nov)
  * documented data-quality issues for the DQ step (missing / unknown account IDs on events,
    exact duplicate events, duplicate tickets, tickets closed before they were opened)
"""
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from adoptiq.config import RAW_DIR, settings

INDUSTRIES = ["FMCG", "Pharma", "Agri-inputs"]
INDUSTRY_P = [0.5, 0.3, 0.2]
REGIONS = ["North", "South", "East", "West"]
# plan -> (min seats, max seats)
PLANS = {"Starter": (8, 20), "Growth": (20, 45), "Enterprise": (45, 90)}
PLAN_P = [0.35, 0.45, 0.20]
PROFILES = ["healthy", "declining", "ramping", "low_adoption"]
PROFILE_P = [0.50, 0.20, 0.15, 0.15]

NAME_A = ["Sunrise", "Kaveri", "Everfresh", "Greenleaf", "Apex", "Vardhan", "Nilgiri", "Medline",
          "Harvest", "Pioneer", "Shakti", "Lotus", "Coastal", "Deccan", "Himalaya", "Orbit"]
NAME_B = {"FMCG": ["Foods", "Consumer", "Beverages", "Distributors"],
          "Pharma": ["Pharma", "Healthcare", "Lifesciences", "Remedies"],
          "Agri-inputs": ["Agro", "Seeds", "Crop Care", "Fertilisers"]}

TICKET_CATEGORIES = ["data_sync", "login_access", "report_error", "configuration", "training", "billing"]
TICKET_SUBJECTS = {
    "data_sync": ["Orders not syncing from mobile", "Outlet master not updated", "Offline data lost"],
    "login_access": ["Rep cannot log in", "Password reset not received", "New user not activated"],
    "report_error": ["Sales report shows wrong totals", "Report export fails", "Dashboard not loading"],
    "configuration": ["Need new price list configured", "Territory mapping wrong", "Scheme setup help"],
    "training": ["Training needed for new reps", "How to use route planning", "Supervisor app walkthrough"],
    "billing": ["Invoice seat count query", "Renewal quote request", "Add more licences"],
}
PRIORITIES = ["P1", "P2", "P3", "P4"]
PRIORITY_P = [0.06, 0.20, 0.44, 0.30]
TYPICAL_HOURS = {"P1": 4.5, "P2": 13, "P3": 40, "P4": 70}  # typical time to resolve
# share of provisioned users who never use the product, by account profile
DORMANT_P = {"healthy": 0.08, "declining": 0.12, "ramping": 0.15, "low_adoption": 0.45}


def daily_multiplier(day: date, industry: str) -> float:
    """Weekday + seasonal pattern shared by all accounts of an industry."""
    m = {6: 0.12, 5: 0.7}.get(day.weekday(), 1.0)  # Sunday / Saturday
    if industry == "Agri-inputs" and (day.month == 6 or (day.month == 7 and day.day <= 15)):
        m *= 0.55  # lean season between rabi and kharif sales
    if date(2026, 11, 7) <= day <= date(2026, 11, 10):
        m *= 0.5  # Diwali festival week
    return m


def profile_curve(profile: str, n_days: int, rng: np.random.Generator, start_idx: int) -> np.ndarray:
    """Account-level activity level (0..1+) for each day of the history."""
    t = np.arange(n_days)
    if profile == "healthy":
        return np.full(n_days, 1.0) + 0.1 * t / n_days
    if profile == "declining":
        d0 = rng.integers(70, 130)  # day the decline starts
        return np.where(t < d0, 1.0, np.maximum(0.25, 1.0 - 0.75 * (t - d0) / (n_days - d0)))
    if profile == "ramping":
        # 0 before go-live, then ramps from 0.2 to 1.0 over 45 days
        ramp = np.clip(0.2 + 0.8 * (t - start_idx) / 45, 0.2, 1.0)
        return np.where(t < start_idx, 0.0, ramp)
    return np.full(n_days, 0.6)  # low_adoption (plus many dormant users)


def make_accounts(rng: np.random.Generator, n: int, as_of: date, n_days: int) -> pd.DataFrame:
    rows = []
    for i in range(1, n + 1):
        industry = rng.choice(INDUSTRIES, p=INDUSTRY_P)
        plan = rng.choice(list(PLANS), p=PLAN_P)
        lo, hi = PLANS[plan]
        profile = rng.choice(PROFILES, p=PROFILE_P)
        if profile == "ramping":
            start = as_of - timedelta(days=int(rng.integers(40, 130)))
            renewal = start + timedelta(days=365)
        else:
            # declining accounts are more often close to renewal -> a realistic renewal-risk story
            ahead = int(rng.integers(10, 90)) if (profile == "declining" and rng.random() < 0.5) \
                else int(rng.integers(5, 365))
            renewal = as_of + timedelta(days=ahead)
            start = renewal - timedelta(days=365 * int(rng.integers(1, 4)))
        name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B[industry])} {i:02d}"
        rows.append({
            "account_id": f"ACC-{i:03d}", "account_name": name, "industry": industry,
            "region": rng.choice(REGIONS), "plan": plan, "licensed_seats": int(rng.integers(lo, hi + 1)),
            "contract_start": start.isoformat(), "renewal_date": renewal.isoformat(),
            "sim_profile": profile,  # hidden helper column, dropped before saving
        })
    return pd.DataFrame(rows)


def make_users(rng: np.random.Generator, accounts: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a in accounts.itertuples():
        n_users = max(3, int(a.licensed_seats * rng.uniform(0.6, 1.0)))  # not every seat is provisioned
        n_admin = 1 if n_users < 30 else 2
        n_sup = max(1, n_users // 8)
        roles = ["admin"] * n_admin + ["supervisor"] * n_sup + ["sales_rep"] * (n_users - n_admin - n_sup)
        for j, role in enumerate(roles, start=1):
            rows.append({"user_id": f"{a.account_id}-U{j:03d}", "account_id": a.account_id, "role": role,
                         "created_date": a.contract_start})
    return pd.DataFrame(rows)


def make_events(rng: np.random.Generator, accounts: pd.DataFrame, users: pd.DataFrame,
                as_of: date, n_days: int) -> pd.DataFrame:
    days = [as_of - timedelta(days=n_days - 1 - k) for k in range(n_days)]
    chunks = []
    for a in accounts.itertuples():
        start_idx = max(0, (date.fromisoformat(a.contract_start) - days[0]).days)
        curve = profile_curve(a.sim_profile, n_days, rng, start_idx)
        season = np.array([daily_multiplier(d, a.industry) for d in days])
        # how likely each optional feature is used by a given user of this account
        feat_p = {"scheme_management": rng.uniform(0.05, 0.7), "route_planning": rng.uniform(0.1, 0.85)}
        decline_start = int(np.argmax(curve < 1.0)) if a.sim_profile == "declining" else n_days
        u = users[users.account_id == a.account_id]
        for usr in u.itertuples():
            # some provisioned users never really use the product ("dormant seats")
            if rng.random() < DORMANT_P[a.sim_profile]:
                continue
            engagement = rng.beta(4, 3)  # personal base activity probability
            p_active = np.clip(engagement * curve * season, 0, 0.97)
            if a.sim_profile == "declining" and rng.random() < 0.55:
                # during a decline many users stop using the app completely
                p_active[int(rng.integers(decline_start, n_days)):] = 0
            if a.sim_profile == "ramping":
                # users are activated gradually after go-live, not all on day one
                p_active[: start_idx + int(rng.exponential(15))] = 0
            active_days = np.flatnonzero(rng.random(n_days) < p_active)
            if len(active_days) == 0:
                continue
            uses_scheme = rng.random() < feat_p["scheme_management"]
            uses_route = rng.random() < feat_p["route_planning"]
            for di in active_days:
                d = days[di]
                evs = [("login", None)]
                if usr.role == "sales_rep":
                    evs += [("order_captured", "order_capture")] * rng.poisson(1.5)
                    evs += [("outlet_visit_logged", "outlet_visit")] * rng.poisson(1.5)
                    if uses_scheme and rng.random() < 0.4:
                        evs.append(("feature_used", "scheme_management"))
                    if uses_route and rng.random() < 0.3:
                        evs.append(("feature_used", "route_planning"))
                else:  # supervisor / admin
                    evs += [("report_viewed", "reports")] * (1 + rng.poisson(1))
                    if uses_route and rng.random() < 0.5:
                        evs.append(("feature_used", "route_planning"))
                    if usr.role == "admin" and uses_scheme and rng.random() < 0.5:
                        evs.append(("feature_used", "scheme_management"))
                hours = np.sort(rng.uniform(8, 20, len(evs)))
                for (etype, feat), h in zip(evs, hours, strict=True):
                    ts = datetime(d.year, d.month, d.day) + timedelta(hours=float(h))
                    chunks.append((a.account_id, usr.user_id, ts.strftime("%Y-%m-%d %H:%M:%S"),
                                   d.isoformat(), etype, feat))
    ev = pd.DataFrame(chunks, columns=["account_id", "user_id", "event_ts", "event_date", "event_type",
                                       "feature"])
    ev.insert(0, "event_id", [f"E{i:07d}" for i in range(1, len(ev) + 1)])
    return ev


def make_tickets(rng: np.random.Generator, accounts: pd.DataFrame, as_of: date, n_days: int) -> pd.DataFrame:
    end = datetime(as_of.year, as_of.month, as_of.day, 23, 59, 59)
    first = end - timedelta(days=n_days)
    rows = []
    for a in accounts.itertuples():
        weekly_rate = {"healthy": 0.35, "declining": 1.0, "ramping": 0.9, "low_adoption": 0.5}[a.sim_profile]
        n = rng.poisson(weekly_rate * n_days / 7)
        acct_start = max(first, datetime.fromisoformat(a.contract_start))
        span_h = (end - acct_start).total_seconds() / 3600
        # declining accounts get a burst of tickets in the last 3 weeks (frustration before churn)
        n_burst = rng.poisson(3) if a.sim_profile == "declining" else 0
        for k in range(n + n_burst):
            burst = k >= n
            if a.sim_profile == "ramping":
                cat = rng.choice(TICKET_CATEGORIES, p=[0.15, 0.15, 0.1, 0.35, 0.2, 0.05])
            elif a.sim_profile == "declining":
                cat = rng.choice(TICKET_CATEGORIES, p=[0.35, 0.1, 0.3, 0.1, 0.05, 0.1])
            else:
                cat = rng.choice(TICKET_CATEGORIES)
            prio = rng.choice(PRIORITIES, p=PRIORITY_P)
            # declining accounts' recent tickets skew to high priority
            opened = acct_start + timedelta(hours=float(rng.uniform(0, span_h)))
            if burst:
                opened = end - timedelta(hours=float(rng.uniform(1, 21 * 24)))
            if a.sim_profile == "declining" and (end - opened).days < 30 and rng.random() < 0.4:
                prio = rng.choice(["P1", "P2"])
            hours = float(rng.lognormal(np.log(TYPICAL_HOURS[prio]), 0.6))
            stuck_p = 0.35 if burst else (0.15 if a.sim_profile == "declining" else 0.06)
            if rng.random() < stuck_p:
                hours *= rng.uniform(3, 10)  # "waiting on customer" / stuck in engineering backlog
            closed = opened + timedelta(hours=hours)
            rows.append({
                "account_id": a.account_id, "category": cat, "priority": prio,
                "subject": rng.choice(TICKET_SUBJECTS[cat]),
                "opened_ts": opened.strftime("%Y-%m-%d %H:%M:%S"),
                # still open if the resolution would be after the as-of moment
                "closed_ts": closed.strftime("%Y-%m-%d %H:%M:%S") if closed <= end else None,
            })
    t = pd.DataFrame(rows).sort_values("opened_ts").reset_index(drop=True)
    t.insert(0, "ticket_id", [f"T{i:05d}" for i in range(1, len(t) + 1)])
    return t


def inject_dq_issues(rng: np.random.Generator, events: pd.DataFrame, tickets: pd.DataFrame):
    """Deliberately damage a few rows so the data-quality step has something real to catch."""
    events = events.copy()
    n = len(events)
    # 1) ~0.4% of events lose their account_id (mobile app bug in the story)
    missing = rng.choice(n, size=int(n * 0.004), replace=False)
    events.loc[missing, "account_id"] = None
    # 2) 40 events point to an account that does not exist (test tenant leaking into prod)
    unknown = rng.choice(np.setdiff1d(np.arange(n), missing), size=40, replace=False)
    events.loc[unknown, "account_id"] = "ACC-999"
    # 3) 25 exact duplicate events (client retried the upload)
    events = pd.concat([events, events.sample(25, random_state=1)], ignore_index=True)

    # 4) 12 duplicate tickets: same account/subject/opened time logged twice under new IDs
    dups = tickets.sample(12, random_state=2).copy()
    dups["ticket_id"] = [f"T{90000 + i}" for i in range(len(dups))]
    # 5) 3 tickets with closed_ts before opened_ts (bad timezone conversion in the story)
    tickets = tickets.copy()
    closed_idx = tickets.index[tickets.closed_ts.notna()][:3]
    tickets.loc[closed_idx, "closed_ts"] = (
        pd.to_datetime(tickets.loc[closed_idx, "opened_ts"]) - pd.Timedelta(hours=5)
    ).dt.strftime("%Y-%m-%d %H:%M:%S")
    tickets = pd.concat([tickets, dups], ignore_index=True)
    return events, tickets


def generate(out_dir=RAW_DIR) -> dict:
    """Generate all raw CSVs into data/raw. Returns row counts."""
    cfg = settings()
    rng = np.random.default_rng(cfg["random_seed"])
    as_of = date.fromisoformat(cfg["as_of_date"])
    n_days = cfg["history_days"]

    accounts = make_accounts(rng, cfg["n_accounts"], as_of, n_days)
    users = make_users(rng, accounts)
    events = make_events(rng, accounts, users, as_of, n_days)
    tickets = make_tickets(rng, accounts, as_of, n_days)
    events, tickets = inject_dq_issues(rng, events, tickets)

    out_dir.mkdir(parents=True, exist_ok=True)
    accounts.drop(columns="sim_profile").to_csv(out_dir / "accounts.csv", index=False)
    users.to_csv(out_dir / "users.csv", index=False)
    events.to_csv(out_dir / "usage_events.csv", index=False)
    tickets.to_csv(out_dir / "support_tickets.csv", index=False)
    return {"accounts": len(accounts), "users": len(users), "usage_events": len(events),
            "support_tickets": len(tickets)}


if __name__ == "__main__":
    print(generate())
