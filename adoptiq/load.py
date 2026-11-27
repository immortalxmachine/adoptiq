"""Step 1: load raw CSVs -> raw_* tables, run data-quality checks -> stg_* tables + dq_quarantine.

Every rejected row goes to ONE quarantine table with the source table and a human-readable reason,
so a CSM / data person can see exactly what was dropped and why (nothing disappears silently).
"""
import json

import pandas as pd
from sqlalchemy.engine import Engine

from adoptiq.config import RAW_DIR, settings
from adoptiq.db import write_table

VALID_PRIORITIES = {"P1", "P2", "P3", "P4"}


def read_raw(raw_dir=RAW_DIR) -> dict[str, pd.DataFrame]:
    """Read the four raw CSVs as text (dtype=str) so nothing is silently converted."""
    names = ["accounts", "users", "usage_events", "support_tickets"]
    return {n: pd.read_csv(raw_dir / f"{n}.csv", dtype=str, keep_default_na=False).replace("", None)
            for n in names}


def _quarantine(df: pd.DataFrame, mask: pd.Series, source: str, reason: str) -> pd.DataFrame:
    """Return the flagged rows in quarantine format: source_table, reason, record (JSON)."""
    bad = df[mask]
    return pd.DataFrame({
        "source_table": source,
        "reason": reason,
        "record": [json.dumps(r, default=str) for r in bad.to_dict(orient="records")],
    })


def check_events(events: pd.DataFrame, accounts: pd.DataFrame, users: pd.DataFrame, as_of: str):
    """Data-quality rules for usage events. Returns (clean_df, quarantine_df)."""
    q = []
    rules = [
        (events.account_id.isna(), "missing account_id"),
        (events.account_id.notna() & ~events.account_id.isin(accounts.account_id), "unknown account_id"),
        (~events.user_id.isin(users.user_id), "unknown user_id"),
        (events.duplicated(keep="first"), "exact duplicate event"),
        (events.event_date > as_of, "event after as-of date"),
    ]
    bad_any = pd.Series(False, index=events.index)
    for mask, reason in rules:
        mask = mask & ~bad_any  # each row is quarantined once, with the first rule it failed
        q.append(_quarantine(events, mask, "usage_events", reason))
        bad_any |= mask
    return events[~bad_any].copy(), pd.concat(q, ignore_index=True)


def check_tickets(tickets: pd.DataFrame, accounts: pd.DataFrame):
    """Data-quality rules for support tickets. Returns (clean_df, quarantine_df)."""
    q = []
    # natural key of a ticket: same account + subject + category + opened time = same ticket
    natural_key = ["account_id", "subject", "category", "opened_ts"]
    rules = [
        (~tickets.account_id.isin(accounts.account_id), "unknown account_id"),
        (~tickets.priority.isin(VALID_PRIORITIES), "invalid priority"),
        (tickets.duplicated(subset=natural_key, keep="first"), "duplicate ticket (same account/subject/time)"),
        (tickets.closed_ts.notna() & (tickets.closed_ts < tickets.opened_ts), "closed before opened"),
    ]
    bad_any = pd.Series(False, index=tickets.index)
    for mask, reason in rules:
        mask = mask & ~bad_any
        q.append(_quarantine(tickets, mask, "support_tickets", reason))
        bad_any |= mask
    return tickets[~bad_any].copy(), pd.concat(q, ignore_index=True)


def load_and_check(engine: Engine, raw_dir=RAW_DIR) -> dict:
    """Run step 1 end to end and return counts for metrics.json."""
    as_of = settings()["as_of_date"]
    raw = read_raw(raw_dir)
    for name, df in raw.items():
        write_table(df, f"raw_{name}", engine)  # untouched copy, for audit

    accounts = raw["accounts"].copy()
    accounts["licensed_seats"] = accounts.licensed_seats.astype(int)
    users = raw["users"]
    events, q_ev = check_events(raw["usage_events"], accounts, users, as_of)
    tickets, q_tk = check_tickets(raw["support_tickets"], accounts)

    quarantine = pd.concat([q_ev, q_tk], ignore_index=True)
    write_table(accounts, "stg_accounts", engine)
    write_table(users, "stg_users", engine)
    write_table(events, "stg_usage_events", engine)
    write_table(tickets, "stg_support_tickets", engine)
    write_table(quarantine, "dq_quarantine", engine)

    return {
        "raw_rows": {k: len(v) for k, v in raw.items()},
        "staged_rows": {"accounts": len(accounts), "users": len(users), "usage_events": len(events),
                        "support_tickets": len(tickets)},
        "quarantined_rows": len(quarantine),
        "quarantine_by_reason": quarantine.groupby(["source_table", "reason"]).size()
        .reset_index(name="rows").to_dict(orient="records"),
    }
