"""Step 3: rule-based account health score (0-100) and Green / Amber / Red band.

Rules live in config/health_rules.yaml so the CS team can change weights without touching code.
Each component is mapped to 0-100 points by a straight line between `worst` and `best`.
"""
from datetime import date

import pandas as pd


def component_points(value: float, worst: float, best: float) -> float:
    """Linear 0-100 points: `worst` -> 0, `best` -> 100, clipped. Works if best < worst too."""
    if pd.isna(value):
        return 50.0  # unknown -> neutral (documented in docs/health_score.md)
    share = (value - worst) / (best - worst)
    return float(min(max(share, 0.0), 1.0) * 100)


def health_band(score: float, bands: dict) -> str:
    """Green if score >= green threshold, Amber if >= amber threshold, else Red."""
    if score >= bands["green"]:
        return "Green"
    if score >= bands["amber"]:
        return "Amber"
    return "Red"


def score_accounts(df: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """Add <component>_pts, health_score and health_band columns.

    `df` must have one column per component name in rules["components"].
    """
    out = df.copy()
    comps = rules["components"]
    total_weight = sum(c["weight"] for c in comps.values())
    out["health_score"] = 0.0
    for name, c in comps.items():
        pts = out[name].apply(lambda v, c=c: component_points(v, c["worst"], c["best"]))
        out[f"{name}_pts"] = pts.round(1)
        out["health_score"] += pts * c["weight"] / total_weight  # weighted average
    out["health_score"] = out.health_score.round(1)
    out["health_band"] = out.health_score.apply(lambda s: health_band(s, rules["bands"]))
    return out


def build_health_inputs(accounts: pd.DataFrame, adoption: pd.DataFrame, open_high_prio: pd.Series,
                        as_of: str) -> pd.DataFrame:
    """Join everything the score needs into one row per account."""
    df = accounts.merge(adoption.drop(columns=["licensed_seats"]), on="account_id", how="left")
    df["open_high_priority_tickets"] = df.account_id.map(open_high_prio).fillna(0).astype(int)
    as_of_d = date.fromisoformat(as_of)
    df["days_to_renewal"] = df.renewal_date.apply(lambda r: (date.fromisoformat(r) - as_of_d).days)
    return df


def flag_renewal_risk(df: pd.DataFrame, rules: dict) -> pd.DataFrame:
    """Renewal at risk = renewal inside the window (e.g. 90 days) AND band is Amber or Red."""
    rr = rules["renewal_risk"]
    out = df.copy()
    out["renewal_in_window"] = out.days_to_renewal.between(0, rr["window_days"])
    out["renewal_at_risk"] = out.renewal_in_window & out.health_band.isin(rr["risky_bands"])
    return out


def next_actions(row: pd.Series, escalated_tickets: int = 0) -> list[str]:
    """Plain-English next steps a CSM would take for this account (used in report + dashboard)."""
    actions = []
    if row.seat_utilisation < 0.4:
        actions.append(f"Seat utilisation only {row.seat_utilisation:.0%}: share inactive-user list with the "
                       "admin and book a refresher training for field reps.")
    if pd.notna(row.usage_trend) and row.usage_trend < -0.15:
        actions.append(f"Usage down {abs(row.usage_trend):.0%} vs previous 4 weeks: schedule a check-in call "
                       "with the sales head to find the cause.")
    if row.feature_breadth < 0.6:
        actions.append("Low feature breadth: demo unused features (scheme management, route planning) "
                       "to supervisors.")
    if row.open_high_priority_tickets > 0:
        actions.append(f"{row.open_high_priority_tickets} open P1/P2 ticket(s): chase Support for ETA and "
                       "update the customer.")
    if escalated_tickets > 0:
        actions.append(f"{escalated_tickets} escalated ticket(s): raise in the weekly escalation review.")
    if 0 <= row.days_to_renewal <= 90:
        actions.append(f"Renewal in {row.days_to_renewal} days: prepare a value summary (orders captured, "
                       "outlet visits) and align with the Account Manager.")
    if not actions:
        actions.append("Healthy: keep the regular monthly check-in; look for expansion (more seats).")
    return actions
