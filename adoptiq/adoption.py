"""Step 2: adoption metrics in SQL (DAU/WAU/MAU, seat utilisation, stickiness, feature adoption,
4-week usage trend, weekly and daily usage series)."""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

from adoptiq.db import read_sql, write_table

SQL_DIR = Path(__file__).parent / "sql"


def load_sql(name: str) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


def window_params(as_of: str) -> dict:
    """Date boundaries (ISO strings) for the 7-day, 28-day and previous 28-day windows."""
    d = date.fromisoformat(as_of)
    return {
        "as_of": as_of,
        "start7": (d - timedelta(days=6)).isoformat(),        # last 7 days incl. today
        "start28": (d - timedelta(days=27)).isoformat(),      # last 28 days incl. today
        "prev_end": (d - timedelta(days=28)).isoformat(),     # the 28 days before that
        "prev_start": (d - timedelta(days=55)).isoformat(),
    }


def build_dims(engine: Engine, as_of: str, history_days: int, key_features: dict) -> None:
    """Write two small helper tables used by the SQL: dim_date and dim_feature_roles."""
    end = date.fromisoformat(as_of)
    rows = []
    for k in range(history_days + 7):
        d = end - timedelta(days=k)
        week_start = d - timedelta(days=(6 - (end - d).days % 7))  # weeks end on the as-of date
        rows.append({"date_key": d.isoformat(), "week_start": week_start.isoformat()})
    write_table(pd.DataFrame(rows).sort_values("date_key"), "dim_date", engine)

    fr = [{"feature": f, "role": r} for f, roles in key_features.items() for r in roles]
    write_table(pd.DataFrame(fr), "dim_feature_roles", engine)


def compute_adoption(engine: Engine, as_of: str, key_features: dict, adopted_threshold: float) -> dict:
    """Run the adoption SQL, add feature breadth, and save mart tables. Returns the DataFrames."""
    params = window_params(as_of)
    adoption = read_sql(load_sql("adoption_metrics"), engine, params)
    features = read_sql(load_sql("feature_adoption"), engine, params)
    weekly = read_sql(load_sql("weekly_usage"), engine)
    daily = read_sql(load_sql("daily_usage"), engine)

    # Feature breadth = share of key features "adopted" by the account
    # (adopted = at least `adopted_threshold` of eligible users used it in 28 days).
    features["adopted"] = features.adoption_pct >= adopted_threshold
    breadth = (features.groupby("account_id").adopted.sum() / len(key_features)).rename("feature_breadth")
    adoption = adoption.merge(breadth, on="account_id", how="left")
    adoption["feature_breadth"] = adoption.feature_breadth.fillna(0.0)

    write_table(adoption, "mart_adoption", engine)
    write_table(features, "mart_feature_adoption", engine)
    write_table(weekly, "mart_weekly_usage", engine)
    write_table(daily, "mart_daily_usage", engine)
    return {"adoption": adoption, "features": features, "weekly": weekly, "daily": daily}
