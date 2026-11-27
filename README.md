# AdoptIQ - customer-success analytics for a B2B SaaS platform

![AdoptIQ dashboard demo](docs/screenshots/demo.gif)

[![CI](https://github.com/immortalxmachine/adoptiq/actions/workflows/ci.yml/badge.svg)](https://github.com/immortalxmachine/adoptiq/actions/workflows/ci.yml)

> **SYNTHETIC DATA.** Every account, user, event and ticket in this repo comes from a seeded generator
> (`adoptiq/generate_data.py`). They are not real customers. See [data/README.md](data/README.md) for why
> and what was searched first.

AdoptIQ shows what a **Customer Success Manager (CSM)** does with product data at a SaaS company that sells
a sales-force app to retail distribution teams (FMCG, pharma, agri-inputs). It:

1. **Monitors product usage** per account: DAU / WAU / MAU, seat utilisation, stickiness, feature adoption, 4-week trend (all in SQL).
2. **Scores account health** 0-100 with business-editable weights (`config/health_rules.yaml`) and bands accounts Green / Amber / Red.
3. **Spots renewal risk early**: renewals in the next 90 days whose account is Amber or Red.
4. **Logs and escalates issues**: SLA target per priority, breach flag, aging buckets, escalation rules (`config/sla.yaml`).
5. **Reports weekly**: one Excel workbook with a summary sheet and a sheet per at-risk account with next actions.
6. **Dashboards it**: Streamlit CSM dashboard + a Power BI model export.

## Results (from `metrics.json`)

<!-- METRICS:START -->
| Metric | Value |
|---|---|
| Data | SYNTHETIC (seeded generator), as of 2026-11-20 |
| Accounts / users / licensed seats | 48 / 1,317 / 1,595 |
| Usage events staged | 347,756 |
| Rows quarantined by DQ checks | 1,476 |
| Median seat utilisation (MAU / seats) | 63% |
| Median stickiness (DAU / MAU) | 44% |
| Accounts with usage down >15% (4w vs prior 4w) | 11 |
| Health bands Green / Amber / Red | 31 / 13 / 4 |
| Mean health score | 70.8 |
| Renewals in next 90 days / at risk | 16 / 10 (282 seats) |
| Support tickets / SLA breach rate | 768 / 24% |
| Open tickets / past SLA / escalated | 24 / 7 / 5 |
| At-risk account sheets in weekly Excel report | 11 |

_Generated from `metrics.json` by `scripts/update_docs.py`._
<!-- METRICS:END -->

## Screenshots

All images are real captures of this code running locally (Playwright for the dashboard).

| | |
|---|---|
| ![Portfolio overview](docs/screenshots/01-overview.png) **Portfolio overview** - accounts by band and industry, seat utilisation vs health score, all accounts lowest-health first. | ![Account drill-down](docs/screenshots/02-account.png) **Account drill-down** - DAU/WAU/MAU, 26-week active-user trend, feature adoption, score components, open tickets and next actions. |
| ![Renewal risk](docs/screenshots/03-renewal-risk.png) **Renewal risk** - renewals in the next 90 days coloured by health band; seats at risk. | ![Tickets and SLA](docs/screenshots/04-sla.png) **Tickets & SLA** - breach rate by priority, open tickets by age, escalated tickets first. |
| ![Excel status report](docs/screenshots/05-excel-report.png) **Weekly Excel report** - cell values read from the real `reports/weekly_status_2026-11-20.xlsx` with openpyxl and drawn with matplotlib (`scripts/render_excel.py`); LibreOffice is not installed, so this is a data rendering, not an Excel window. | ![Pipeline run](docs/screenshots/06-pipeline-run.png) **Pipeline run** - real stdout of `python -m adoptiq.pipeline --regenerate`, drawn as an image by `scripts/render_terminal.py`. |
| ![CI passing](docs/screenshots/07-ci-passing.png) **GitHub Actions** - lint, tests and the pipeline on SQLite and a PostgreSQL service container. | **Power BI report** - _TODO: Power BI screenshot pending (the .pbix must be built by hand from `powerbi/`, see [BUILD_STEPS](powerbi/BUILD_STEPS.md))._ |

## How it works

```mermaid
flowchart LR
    G[generate_data.py<br/>SYNTHETIC CSVs] --> R[(raw_* tables)]
    R --> DQ{load.py<br/>data-quality checks}
    DQ -->|bad rows + reason| Q[(dq_quarantine)]
    DQ -->|clean rows| S[(stg_* tables)]
    S --> A[adoption.py + sql/*.sql<br/>DAU/WAU/MAU, seat util,<br/>stickiness, feature adoption, trend]
    S --> I[issues.py<br/>SLA, aging buckets]
    A --> H[health.py<br/>health_rules.yaml -> score 0-100<br/>Green/Amber/Red + renewal risk]
    I --> H
    H --> E[issues.py<br/>escalation rules]
    H --> X[report.py<br/>weekly Excel workbook]
    E --> X
    H --> M[(mart_* tables)]
    E --> M
    M --> D[Streamlit dashboard]
    M --> P[powerbi/*.csv<br/>Power BI model]
    H --> J[metrics.json<br/>README + resume numbers]
```

| File | What it does |
|---|---|
| `adoptiq/generate_data.py` | Seeded SYNTHETIC accounts, users (rep / supervisor / admin), daily usage events, tickets; injects DQ issues |
| `adoptiq/load.py` | Raw CSV -> `raw_*`; DQ rules -> `stg_*` + one `dq_quarantine` table with reasons |
| `adoptiq/sql/*.sql` + `adoptiq/adoption.py` | Adoption metrics in plain SQL that runs on SQLite and PostgreSQL |
| `adoptiq/health.py` | Health score, bands, renewal-risk flag, next-action suggestions |
| `adoptiq/issues.py` | SLA breach, aging buckets, escalation rules |
| `adoptiq/report.py` | Weekly Excel status workbook (openpyxl) |
| `adoptiq/pipeline.py` | Runs everything in order, exports Power BI CSVs, writes `metrics.json` |
| `app/dashboard.py` | Streamlit CSM dashboard |
| `config/*.yaml` | Business-editable settings, health rules, SLA rules |

Docs: [health score design](docs/health_score.md) | [data notes](data/README.md) | [Power BI](powerbi/BUILD_STEPS.md) | [interview notes](INTERVIEW_NOTES.md) | [resume bullets](RESUME_BULLETS.md)

## How to run

Python 3.11+ (developed on 3.13, CI uses 3.11). No database server needed: SQLite is the fallback.

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows (Linux/macOS: source .venv/bin/activate)
pip install -r requirements-dev.txt

python -m adoptiq.pipeline --regenerate          # data -> metrics.json, reports/*.xlsx, powerbi/*.csv
pytest -q && ruff check .
streamlit run app/dashboard.py --server.port 8560  # http://localhost:8560
```

PostgreSQL instead of SQLite: copy `.env.example` to `.env` and set
`DATABASE_URL=postgresql+psycopg2://adoptiq:<password>@localhost:5460/adoptiq`.

Docker (not run locally by the author - Docker was not installed; CI tests the Postgres path instead):

```bash
docker compose up --build   # Postgres on localhost:5460, dashboard on http://localhost:8560
```

Refresh screenshots / docs: `python scripts/capture_screenshots.py --account ACC-035`,
`python scripts/capture_screenshots.py --video && sh scripts/make_gif.sh`, `python scripts/render_excel.py`,
`python scripts/render_terminal.py`, `python scripts/update_docs.py`.

## CI

`.github/workflows/ci.yml` runs ruff, pytest (the adoption-SQL fixture test runs on SQLite **and** a
PostgreSQL 16 service container), the full pipeline on SQLite, the full pipeline on PostgreSQL, and asserts
both engines produce identical `metrics.json`. The Excel report is uploaded as a build artifact.

## Limitations (be honest in interviews)

- Data is SYNTHETIC, so patterns are the ones I designed; real telemetry is messier.
- No churn/renewal outcome labels exist, so the optional logistic-regression comparison was **skipped**
  (fitting a model to labels I invented would only learn my generator).
- The health score weights are expert judgement, not fitted - see the weaknesses section in
  [docs/health_score.md](docs/health_score.md).
- Power BI `.pbix` and its screenshot are **pending** (must be built by hand in Power BI Desktop).
