"""Step 4: issue log — SLA targets, SLA breach flag, aging buckets and escalation rules.

Rules come from config/sla.yaml. All times are compared with the END of the as-of day.
"""
from datetime import datetime

import pandas as pd


def as_of_end(as_of: str) -> datetime:
    """The 'now' of the report: 23:59:59 on the as-of date."""
    return datetime.fromisoformat(as_of).replace(hour=23, minute=59, second=59)


def aging_bucket(age_days: float, buckets: list) -> str:
    """Return the first bucket label whose upper bound (days) is above the age."""
    for upper, label in buckets:
        if age_days < upper:
            return label
    return buckets[-1][1]


def add_sla_fields(tickets: pd.DataFrame, sla: dict, now: datetime) -> pd.DataFrame:
    """Add is_open, hours_open (resolution time if closed, age if open), sla_target_hours,
    sla_breached and aging_bucket (open tickets only)."""
    t = tickets.copy()
    opened = pd.to_datetime(t.opened_ts)
    closed = pd.to_datetime(t.closed_ts)
    t["is_open"] = t.closed_ts.isna()
    end = closed.where(~t.is_open, now)  # open tickets are measured up to "now"
    t["hours_open"] = ((end - opened).dt.total_seconds() / 3600).round(1)
    t["sla_target_hours"] = t.priority.map(sla["sla_hours"])
    t["sla_breached"] = t.hours_open > t.sla_target_hours
    t["aging_bucket"] = [
        aging_bucket(h / 24, sla["aging_buckets"]) if o else None
        for h, o in zip(t.hours_open, t.is_open, strict=True)
    ]
    return t


def escalation_reason(row: pd.Series, band: str | None, rules: dict) -> str | None:
    """Return why an OPEN ticket must be escalated, or None. First matching rule wins."""
    if not row.is_open:
        return None
    if row.priority == "P1" and row.hours_open > rules["p1_open_hours"]:
        return f"P1 open > {rules['p1_open_hours']}h"
    if row.sla_breached and row.priority in rules["breached_priorities"]:
        return f"{row.priority} SLA breached"
    if rules["escalate_red_accounts"] and band == "Red":
        return "Account health Red"
    return None


def apply_escalation(tickets: pd.DataFrame, bands: dict, sla: dict) -> pd.DataFrame:
    """Add escalation_reason and escalated columns. `bands` maps account_id -> health band."""
    t = tickets.copy()
    rules = sla["escalation"]
    t["escalation_reason"] = [escalation_reason(r, bands.get(r.account_id), rules) for r in t.itertuples()]
    t["escalated"] = t.escalation_reason.notna()
    return t


def open_high_priority_counts(tickets: pd.DataFrame) -> pd.Series:
    """Open P1 + P2 tickets per account (input to the health score)."""
    m = tickets.is_open & tickets.priority.isin(["P1", "P2"])
    return tickets[m].groupby("account_id").size()
