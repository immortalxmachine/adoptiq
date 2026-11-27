"""Data-quality rules send bad rows to quarantine with a reason."""
import pandas as pd

from adoptiq.load import check_events, check_tickets

ACCOUNTS = pd.DataFrame({"account_id": ["A"]})
USERS = pd.DataFrame({"user_id": ["A1"]})


def test_event_rules():
    events = pd.DataFrame({
        "event_id": ["E1", "E2", "E3", "E4", "E1"],
        "account_id": ["A", None, "ZZZ", "A", "A"],
        "user_id": ["A1", "A1", "A1", "A1", "A1"],
        "event_date": ["2026-11-01", "2026-11-01", "2026-11-01", "2026-12-25", "2026-11-01"],
    })
    clean, q = check_events(events, ACCOUNTS, USERS, "2026-11-20")
    assert clean.event_id.tolist() == ["E1"]
    assert sorted(q.reason) == sorted(["missing account_id", "unknown account_id", "event after as-of date",
                                       "exact duplicate event"])


def test_ticket_rules():
    t = pd.DataFrame({
        "ticket_id": ["T1", "T2", "T3"],
        "account_id": ["A", "A", "A"],
        "priority": ["P1", "P1", "P3"],
        "category": ["data_sync", "data_sync", "billing"],
        "subject": ["x", "x", "y"],
        "opened_ts": ["2026-11-01 10:00:00", "2026-11-01 10:00:00", "2026-11-02 10:00:00"],
        "closed_ts": [None, None, "2026-11-02 05:00:00"],
    })
    clean, q = check_tickets(t, ACCOUNTS)
    assert clean.ticket_id.tolist() == ["T1"]
    assert set(q.reason) == {"duplicate ticket (same account/subject/time)", "closed before opened"}
