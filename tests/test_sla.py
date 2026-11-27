"""SLA breach, aging bucket and escalation logic on hand-made tickets."""
from datetime import datetime

import pandas as pd

from adoptiq.config import sla_rules
from adoptiq.issues import add_sla_fields, aging_bucket, apply_escalation, open_high_priority_counts

SLA = sla_rules()  # P1 8h, P2 24h, P3 72h, P4 120h ; P1 escalates after 4h
NOW = datetime(2026, 11, 20, 23, 59, 59)


def make_tickets():
    return pd.DataFrame([
        # id, account, priority, opened, closed
        ("T1", "A", "P1", "2026-11-20 20:00:00", None),                   # open 4.0h -> not yet escalated
        ("T2", "A", "P1", "2026-11-20 18:00:00", None),                   # open 6h  -> P1 > 4h escalate
        ("T3", "B", "P2", "2026-11-18 12:00:00", "2026-11-19 11:00:00"),  # closed in 23h -> within SLA
        ("T4", "B", "P2", "2026-11-18 12:00:00", "2026-11-19 13:00:00"),  # closed in 25h -> breached
        ("T5", "C", "P3", "2026-11-10 00:00:00", None),                   # open ~11 days -> breached, 7-14d
        ("T6", "D", "P4", "2026-11-20 10:00:00", None),                   # open, healthy account
    ], columns=["ticket_id", "account_id", "priority", "opened_ts", "closed_ts"])


def test_sla_breach_flags():
    t = add_sla_fields(make_tickets(), SLA, NOW).set_index("ticket_id")
    assert t.loc["T3", "hours_open"] == 23.0 and not t.loc["T3", "sla_breached"]
    assert t.loc["T4", "hours_open"] == 25.0 and t.loc["T4", "sla_breached"]
    assert t.loc["T5", "sla_breached"]
    assert not t.loc["T6", "sla_breached"]


def test_aging_buckets():
    assert aging_bucket(0.5, SLA["aging_buckets"]) == "0-1d"
    assert aging_bucket(1, SLA["aging_buckets"]) == "1-3d"
    assert aging_bucket(10, SLA["aging_buckets"]) == "7-14d"
    assert aging_bucket(40, SLA["aging_buckets"]) == ">14d"
    t = add_sla_fields(make_tickets(), SLA, NOW).set_index("ticket_id")
    assert t.loc["T5", "aging_bucket"] == "7-14d"
    assert pd.isna(t.loc["T3", "aging_bucket"])  # closed tickets have no aging bucket


def test_escalation_rules():
    t = add_sla_fields(make_tickets(), SLA, NOW)
    bands = {"A": "Green", "B": "Green", "C": "Amber", "D": "Red"}
    t = apply_escalation(t, bands, SLA).set_index("ticket_id")
    assert not t.loc["T1", "escalated"]                        # P1 open exactly 4h: rule is "> 4h"
    assert t.loc["T2", "escalation_reason"] == "P1 open > 4h"
    assert not t.loc["T4", "escalated"]                        # closed tickets never escalate
    assert not t.loc["T5", "escalated"]                        # P3 breach is not in breached_priorities
    assert t.loc["T6", "escalation_reason"] == "Account health Red"


def test_open_high_priority_counts():
    t = add_sla_fields(make_tickets(), SLA, NOW)
    assert open_high_priority_counts(t).to_dict() == {"A": 2}
