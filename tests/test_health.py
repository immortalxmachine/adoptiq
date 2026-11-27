"""Health score rules: linear points, weights, bands and renewal-risk flag."""
import pandas as pd
import pytest

from adoptiq.config import health_rules
from adoptiq.health import component_points, flag_renewal_risk, health_band, next_actions, score_accounts

RULES = {
    "components": {
        "seat_utilisation": {"weight": 50, "worst": 0.2, "best": 0.8},
        "open_high_priority_tickets": {"weight": 50, "worst": 3, "best": 0},  # reversed scale
    },
    "bands": {"green": 70, "amber": 45},
    "renewal_risk": {"window_days": 90, "risky_bands": ["Amber", "Red"]},
}


def test_points_are_linear_and_clipped():
    assert component_points(0.2, 0.2, 0.8) == 0
    assert component_points(0.5, 0.2, 0.8) == pytest.approx(50)
    assert component_points(0.8, 0.2, 0.8) == 100
    assert component_points(1.5, 0.2, 0.8) == 100   # clipped above
    assert component_points(-1, 0.2, 0.8) == 0      # clipped below


def test_points_reversed_scale_fewer_tickets_is_better():
    assert component_points(0, 3, 0) == 100
    assert component_points(1, 3, 0) == pytest.approx(66.667, abs=0.01)
    assert component_points(5, 3, 0) == 0


def test_missing_value_is_neutral():
    assert component_points(float("nan"), -0.3, 0.1) == 50


@pytest.mark.parametrize("score,band", [(70, "Green"), (69.9, "Amber"), (45, "Amber"), (44.9, "Red")])
def test_band_thresholds(score, band):
    assert health_band(score, RULES["bands"]) == band


def test_weighted_score_hand_checked():
    df = pd.DataFrame({"seat_utilisation": [0.8, 0.5, 0.2], "open_high_priority_tickets": [0, 0, 3]})
    out = score_accounts(df, RULES)
    # (100*50 + 100*50)/100 = 100 ; (50*50 + 100*50)/100 = 75 ; (0 + 0)/100 = 0
    assert out.health_score.tolist() == [100.0, 75.0, 0.0]
    assert out.health_band.tolist() == ["Green", "Green", "Red"]


def test_renewal_at_risk_needs_window_and_bad_band():
    df = pd.DataFrame({"days_to_renewal": [30, 30, 200, -5], "health_band": ["Red", "Green", "Red", "Red"]})
    out = flag_renewal_risk(df, RULES)
    assert out.renewal_at_risk.tolist() == [True, False, False, False]


def test_project_rules_file_is_valid():
    rules = health_rules()
    assert sum(c["weight"] for c in rules["components"].values()) == 100
    assert rules["bands"]["green"] > rules["bands"]["amber"]
    for c in rules["components"].values():
        assert c["worst"] != c["best"]


def test_next_actions_flags_renewal_and_low_usage():
    row = pd.Series({"seat_utilisation": 0.3, "usage_trend": -0.4, "feature_breadth": 0.4,
                     "open_high_priority_tickets": 2, "days_to_renewal": 45})
    text = " ".join(next_actions(row, escalated_tickets=1))
    for word in ["Seat utilisation", "Usage down", "feature breadth", "P1/P2", "escalated", "Renewal in 45"]:
        assert word in text
