"""Fill README's metrics table and RESUME_BULLETS.md from metrics.json (numbers are never hand-typed).

    python scripts/update_docs.py
README: replaces the text between <!-- METRICS:START --> and <!-- METRICS:END -->.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
m = json.loads((ROOT / "metrics.json").read_text(encoding="utf-8"))
p, h, t, a, dq = m["portfolio"], m["health"], m["tickets"], m["adoption"], m["data_quality"]
bands = h["band_counts"]

rows = [
    ("Data", f"{m['data_label']} (seeded generator), as of {m['as_of_date']}"),
    ("Accounts / users / licensed seats", f"{p['accounts']} / {p['users']:,} / {p['licensed_seats']:,}"),
    ("Usage events staged", f"{p['usage_events']:,}"),
    ("Rows quarantined by DQ checks", f"{dq['quarantined_rows']:,}"),
    ("Median seat utilisation (MAU / seats)", f"{a['median_seat_utilisation']:.0%}"),
    ("Median stickiness (DAU / MAU)", f"{a['median_stickiness_dau_mau']:.0%}"),
    ("Accounts with usage down >15% (4w vs prior 4w)", f"{a['accounts_usage_declining_15pct']}"),
    ("Health bands Green / Amber / Red", f"{bands['Green']} / {bands['Amber']} / {bands['Red']}"),
    ("Mean health score", f"{h['mean_score']}"),
    ("Renewals in next 90 days / at risk", f"{h['renewals_next_90d']} / {h['renewals_at_risk_90d']} "
                                          f"({h['seats_at_risk_90d']} seats)"),
    ("Support tickets / SLA breach rate", f"{t['total']} / {t['sla_breach_rate']:.0%}"),
    ("Open tickets / past SLA / escalated", f"{t['open']} / {t['open_past_sla']} / {t['escalated_open']}"),
    ("At-risk account sheets in weekly Excel report", f"{m['report']['at_risk_account_sheets']}"),
]
table = "| Metric | Value |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in rows)
table += "\n\n_Generated from `metrics.json` by `scripts/update_docs.py`._"

readme = ROOT / "README.md"
text = readme.read_text(encoding="utf-8")
text = re.sub(r"<!-- METRICS:START -->.*<!-- METRICS:END -->",
              f"<!-- METRICS:START -->\n{table}\n<!-- METRICS:END -->", text, flags=re.S)
readme.write_text(text, encoding="utf-8")

bullets = [
    f"Built a Python/SQL customer-success pipeline scoring {p['accounts']} synthetic SaaS accounts from "
    f"{p['usage_events']:,} usage events into health bands: {bands['Green']} Green, {bands['Amber']} Amber, "
    f"{bands['Red']} Red.",
    f"Flagged {h['renewals_at_risk_90d']} of {h['renewals_next_90d']} renewals due within 90 days as at-risk "
    f"({h['seats_at_risk_90d']} seats) using a weighted, YAML-configurable account health score.",
    f"Automated SLA tracking for {t['total']} support tickets ({t['sla_breach_rate']:.0%} breach rate), aging "
    f"buckets, rule-based escalations and a weekly openpyxl account status workbook.",
    f"Quarantined {dq['quarantined_rows']:,} bad rows (missing IDs, duplicates) with data-quality checks; "
    "pytest suite and GitHub Actions CI on SQLite and PostgreSQL.",
]
for b in bullets:
    assert len(b.split()) <= 25, (len(b.split()), b)
out = "# Resume bullets - AdoptIQ\n\n" \
      "Numbers come from `metrics.json` (SYNTHETIC data - say so if asked). " \
      "Regenerate with `python scripts/update_docs.py`.\n\n" + "\n".join(f"- {b}" for b in bullets) + "\n"
(ROOT / "RESUME_BULLETS.md").write_text(out, encoding="utf-8")
print(out)
