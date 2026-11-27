"""Adoption SQL on a tiny hand-checked fixture.

Runs on SQLite always, and on PostgreSQL too when TEST_DATABASE_URL is set (CI does this).
as_of = 2026-11-20 -> last 7 days start 11-14, last 28 days start 10-24,
previous 28 days = 09-26 .. 10-23.
"""
import os

import pandas as pd
import pytest

from adoptiq.adoption import build_dims, compute_adoption, window_params
from adoptiq.db import get_engine, write_table

AS_OF = "2026-11-20"
FEATURES = {"order_capture": ["sales_rep"], "outlet_visit": ["sales_rep"], "reports": ["supervisor", "admin"],
            "scheme_management": ["sales_rep", "admin"], "route_planning": ["sales_rep", "supervisor"]}

ENGINE_URLS = ["sqlite"] + (["postgres"] if os.getenv("TEST_DATABASE_URL") else [])


@pytest.fixture(params=ENGINE_URLS)
def engine(request, tmp_path):
    if request.param == "sqlite":
        return get_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    return get_engine(os.environ["TEST_DATABASE_URL"])


def ev(acc, user, day, etype, feature=None):
    return {"event_id": f"{user}-{day}-{etype}", "account_id": acc, "user_id": user,
            "event_ts": f"{day} 10:00:00", "event_date": day, "event_type": etype, "feature": feature}


def load_fixture(engine):
    write_table(pd.DataFrame({"account_id": ["A", "B"], "licensed_seats": [4, 10]}), "stg_accounts", engine)
    write_table(pd.DataFrame({"user_id": ["A1", "A2", "A3", "B1"], "account_id": ["A", "A", "A", "B"],
                              "role": ["sales_rep", "sales_rep", "supervisor", "sales_rep"]}), "stg_users", engine)
    events = [
        ev("A", "A1", "2026-11-20", "login"), ev("A", "A1", "2026-11-20", "order_captured", "order_capture"),
        ev("A", "A1", "2026-11-19", "login"), ev("A", "A1", "2026-11-01", "login"),
        ev("A", "A2", "2026-11-05", "login"), ev("A", "A2", "2026-11-05", "outlet_visit_logged", "outlet_visit"),
        ev("A", "A3", "2026-11-20", "report_viewed", "reports"),
        # previous 4-week window: 4 events for A, 2 for B
        *[ev("A", "A1", f"2026-10-1{i}", "login") for i in range(4)],
        ev("B", "B1", "2026-10-01", "login"), ev("B", "B1", "2026-10-02", "login"),
        # older than both windows -> ignored by 28-day metrics
        ev("A", "A2", "2026-09-01", "login"),
    ]
    write_table(pd.DataFrame(events), "stg_usage_events", engine)


def test_window_params():
    p = window_params(AS_OF)
    assert (p["start7"], p["start28"], p["prev_start"], p["prev_end"]) == \
        ("2026-11-14", "2026-10-24", "2026-09-26", "2026-10-23")


def test_adoption_metrics_hand_checked(engine):
    load_fixture(engine)
    build_dims(engine, AS_OF, 90, FEATURES)
    out = compute_adoption(engine, AS_OF, FEATURES, adopted_threshold=0.3)
    a = out["adoption"].set_index("account_id")

    # Account A: active user-days = A1 x3 (11-20, 11-19, 11-01) + A2 x1 + A3 x1 = 5
    assert a.loc["A", "dau"] == pytest.approx(5 / 28)
    assert a.loc["A", "wau"] == 2            # A1 and A3 active since 11-14
    assert a.loc["A", "mau"] == 3
    assert a.loc["A", "seat_utilisation"] == pytest.approx(3 / 4)
    assert a.loc["A", "stickiness"] == pytest.approx((5 / 28) / 3)
    assert a.loc["A", "events_last_4w"] == 7 and a.loc["A", "events_prev_4w"] == 4
    assert a.loc["A", "usage_trend"] == pytest.approx(0.75)   # (7 - 4) / 4

    # Account B: no recent activity at all
    assert a.loc["B", "mau"] == 0 and a.loc["B", "seat_utilisation"] == 0 and a.loc["B", "stickiness"] == 0
    assert a.loc["B", "usage_trend"] == pytest.approx(-1.0)

    f = out["features"].set_index(["account_id", "feature"]).adoption_pct
    assert f[("A", "order_capture")] == pytest.approx(0.5)    # 1 of 2 reps
    assert f[("A", "reports")] == pytest.approx(1.0)          # 1 of 1 supervisor/admin
    assert f[("A", "route_planning")] == 0                    # 0 of 3 reps+supervisors
    # adopted (>= 30%): order_capture, outlet_visit, reports -> 3 of 5 features
    assert a.loc["A", "feature_breadth"] == pytest.approx(0.6)


def test_weekly_buckets_end_on_as_of(engine):
    load_fixture(engine)
    build_dims(engine, AS_OF, 90, FEATURES)
    w = compute_adoption(engine, AS_OF, FEATURES, 0.3)["weekly"]
    latest = w[w.account_id == "A"].sort_values("week_start").iloc[-1]
    assert latest.week_start == "2026-11-14"   # 11-14 .. 11-20
    assert latest.wau == 2 and latest.events == 4
