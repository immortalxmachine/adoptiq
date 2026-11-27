# Resume bullets - AdoptIQ

Numbers come from `metrics.json` (SYNTHETIC data - say so if asked). Regenerate with `python scripts/update_docs.py`.

- Built a Python/SQL customer-success pipeline scoring 48 synthetic SaaS accounts from 347,756 usage events into health bands: 31 Green, 13 Amber, 4 Red.
- Flagged 10 of 16 renewals due within 90 days as at-risk (282 seats) using a weighted, YAML-configurable account health score.
- Automated SLA tracking for 768 support tickets (24% breach rate), aging buckets, rule-based escalations and a weekly openpyxl account status workbook.
- Quarantined 1,476 bad rows (missing IDs, duplicates) with data-quality checks; pytest suite and GitHub Actions CI on SQLite and PostgreSQL.
