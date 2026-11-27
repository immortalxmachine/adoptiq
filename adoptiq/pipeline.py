"""Run the whole AdoptIQ pipeline end to end and write metrics.json.

    python -m adoptiq.pipeline              # uses data/raw if present, else generates it
    python -m adoptiq.pipeline --regenerate # always regenerate the SYNTHETIC raw data

Database: PostgreSQL if DATABASE_URL is set, otherwise SQLite (data/adoptiq.db).
"""
import argparse
import json
import time

import pandas as pd

from adoptiq import adoption, health, issues, load, report
from adoptiq.config import METRICS_PATH, POWERBI_DIR, RAW_DIR, REPORTS_DIR, health_rules, settings, sla_rules
from adoptiq.db import fix_bools, get_engine, read_sql, write_table
from adoptiq.generate_data import generate


def step(msg: str) -> float:
    print(f"\n==> {msg}", flush=True)
    return time.perf_counter()


def done(t0: float, detail: str) -> None:
    print(f"    {detail}  ({time.perf_counter() - t0:.1f}s)", flush=True)


def export_powerbi(engine, out_dir=POWERBI_DIR) -> list[str]:
    """Export the star-schema-style model as CSVs for Power BI (see powerbi/BUILD_STEPS.md)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = {
        "dim_account": "SELECT * FROM mart_account_health",
        "fact_daily_usage": "SELECT * FROM mart_daily_usage",
        "fact_weekly_usage": "SELECT * FROM mart_weekly_usage",
        "fact_feature_adoption": "SELECT * FROM mart_feature_adoption",
        "fact_tickets": "SELECT * FROM mart_issue_log",
    }
    for name, sql in tables.items():
        fix_bools(read_sql(sql, engine)).to_csv(out_dir / f"{name}.csv", index=False)
    return list(tables)


def run(regenerate: bool = False) -> dict:
    cfg, rules, sla = settings(), health_rules(), sla_rules()
    as_of = cfg["as_of_date"]
    engine = get_engine()
    print(f"AdoptIQ pipeline | as-of {as_of} | database: {engine.dialect.name} | data: SYNTHETIC")

    t0 = step("0. Raw data")
    if regenerate or not (RAW_DIR / "usage_events.csv").exists():
        counts = generate()
        done(t0, f"generated SYNTHETIC raw CSVs: {counts}")
    else:
        done(t0, "using existing data/raw CSVs")

    t0 = step("1. Load raw -> staging with data-quality checks")
    dq = load.load_and_check(engine)
    for r in dq["quarantine_by_reason"]:
        print(f"    quarantined {r['rows']:>5} {r['source_table']}: {r['reason']}")
    done(t0, f"staged {dq['staged_rows']} | quarantined {dq['quarantined_rows']} rows")

    t0 = step("2. Adoption metrics (SQL)")
    adoption.build_dims(engine, as_of, cfg["history_days"], cfg["key_features"])
    ad = adoption.compute_adoption(engine, as_of, cfg["key_features"], cfg["feature_adopted_threshold"])
    a = ad["adoption"]
    done(t0, f"{len(a)} accounts | median seat utilisation {a.seat_utilisation.median():.0%} | "
             f"median stickiness {a.stickiness.median():.0%}")

    t0 = step("3. Issue log: SLA + aging")
    tickets = read_sql("SELECT * FROM stg_support_tickets", engine)
    tickets = issues.add_sla_fields(tickets, sla, issues.as_of_end(as_of))
    done(t0, f"{len(tickets)} tickets | {int(tickets.is_open.sum())} open | "
             f"{int(tickets.sla_breached.sum())} SLA breaches")

    t0 = step("4. Health score + renewal risk")
    accounts = read_sql("SELECT * FROM stg_accounts", engine)
    hin = health.build_health_inputs(accounts, a, issues.open_high_priority_counts(tickets), as_of)
    hs = health.flag_renewal_risk(health.score_accounts(hin, rules), rules)
    write_table(hs, "mart_account_health", engine)
    bands = hs.health_band.value_counts().to_dict()
    done(t0, f"bands {bands} | renewals at risk (90d): {int(hs.renewal_at_risk.sum())}")

    t0 = step("5. Escalations")
    tickets = issues.apply_escalation(tickets, dict(zip(hs.account_id, hs.health_band, strict=True)), sla)
    write_table(tickets, "mart_issue_log", engine)
    done(t0, f"{int(tickets.escalated.sum())} open tickets escalated")

    t0 = step("6. Weekly Excel status report")
    out = REPORTS_DIR / f"weekly_status_{as_of}.xlsx"
    rep = report.build_report(hs, ad["weekly"], tickets, as_of, out)
    done(t0, f"{out.relative_to(REPORTS_DIR.parent).as_posix()} | {rep['account_sheets']} at-risk account sheets")

    t0 = step("7. Power BI export")
    exported = export_powerbi(engine)
    done(t0, f"powerbi/*.csv: {', '.join(exported)}")

    metrics = build_metrics(as_of, engine.dialect.name, dq, hs, ad, tickets, rep, cfg)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(f"\nmetrics.json written: {metrics['health']['band_counts']} | "
          f"SLA breach rate {metrics['tickets']['sla_breach_rate']:.0%}")
    return metrics


def build_metrics(as_of, dialect, dq, hs, ad, tickets, rep, cfg) -> dict:
    """Everything quoted in README / RESUME_BULLETS comes from here (never hand-typed)."""
    a, f = ad["adoption"], ad["features"]
    open_t = tickets[tickets.is_open]
    closed_t = tickets[~tickets.is_open]
    band_counts = {b: int((hs.health_band == b).sum()) for b in ["Green", "Amber", "Red"]}
    return {
        "data_label": "SYNTHETIC",
        "as_of_date": as_of,
        "database": dialect,
        "data_quality": {
            "raw_rows": dq["raw_rows"], "staged_rows": dq["staged_rows"],
            "quarantined_rows": dq["quarantined_rows"], "quarantine_by_reason": dq["quarantine_by_reason"],
        },
        "portfolio": {
            "accounts": len(hs), "users": dq["staged_rows"]["users"],
            "licensed_seats": int(hs.licensed_seats.sum()),
            "usage_events": dq["staged_rows"]["usage_events"],
            "industries": hs.industry.value_counts().to_dict(),
        },
        "adoption": {
            "median_seat_utilisation": round(float(a.seat_utilisation.median()), 3),
            "median_stickiness_dau_mau": round(float(a.stickiness.median()), 3),
            "portfolio_mau": int(a.mau.sum()),
            "accounts_usage_declining_15pct": int((a.usage_trend < -0.15).sum()),
            "feature_adoption_median_pct": {
                k: round(float(v), 3) for k, v in f.groupby("feature").adoption_pct.median().items()},
        },
        "health": {
            "band_counts": band_counts,
            "mean_score": round(float(hs.health_score.mean()), 1),
            "renewals_next_90d": int(hs.renewal_in_window.sum()),
            "renewals_at_risk_90d": int(hs.renewal_at_risk.sum()),
            "seats_at_risk_90d": int(hs.loc[hs.renewal_at_risk, "licensed_seats"].sum()),
        },
        "tickets": {
            "total": len(tickets), "open": len(open_t),
            "sla_breaches_total": int(tickets.sla_breached.sum()),
            "sla_breach_rate": round(float(tickets.sla_breached.mean()), 3),
            "open_past_sla": int(open_t.sla_breached.sum()),
            "escalated_open": int(tickets.escalated.sum()),
            "escalations_by_reason": tickets.escalation_reason.value_counts().to_dict(),
            "median_resolution_hours_by_priority": {
                k: round(float(v), 1) for k, v in closed_t.groupby("priority").hours_open.median().items()},
            "open_by_aging_bucket": open_t.aging_bucket.value_counts().to_dict(),
        },
        "report": {"file": f"reports/weekly_status_{as_of}.xlsx", "at_risk_account_sheets": rep["account_sheets"]},
        "logistic_regression": "skipped: SYNTHETIC data has no real churn/renewal labels",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--regenerate", action="store_true", help="regenerate SYNTHETIC raw data")
    run(p.parse_args().regenerate)


if __name__ == "__main__":
    pd.set_option("display.width", 120)
    main()
