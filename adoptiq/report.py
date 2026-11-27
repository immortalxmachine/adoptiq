"""Step 5: weekly account status report as ONE Excel workbook (openpyxl).

Sheets:
  Summary        - KPIs, accounts by health band, renewals in the next 90 days that are at risk
  All Accounts   - one row per account with score and key metrics (filterable)
  <account id>   - one sheet per at-risk account: health components, 8-week usage trend (+ chart),
                   open issues and next actions
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from adoptiq.health import next_actions

BAND_FILL = {"Green": "C6EFCE", "Amber": "FFEB9C", "Red": "FFC7CE"}
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14)


def _write_table(ws, top_row: int, df: pd.DataFrame, number_formats: dict | None = None) -> int:
    """Write a DataFrame as a styled table starting at top_row. Returns the next free row."""
    number_formats = number_formats or {}
    for j, col in enumerate(df.columns, start=1):
        c = ws.cell(row=top_row, column=j, value=col)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    for i, rec in enumerate(df.itertuples(index=False), start=top_row + 1):
        for j, (col, val) in enumerate(zip(df.columns, rec, strict=True), start=1):
            c = ws.cell(row=i, column=j, value=None if pd.isna(val) else val)
            if col in number_formats:
                c.number_format = number_formats[col]
            if col == "Band" and val in BAND_FILL:
                c.fill = PatternFill("solid", fgColor=BAND_FILL[val])
    return top_row + len(df) + 2


def _autosize(ws, max_width: int = 60) -> None:
    for col_cells in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col_cells)
        ws.column_dimensions[get_column_letter(col_cells[0].column)].width = min(max(10, width + 2), max_width)


def _account_table(df: pd.DataFrame) -> pd.DataFrame:
    """Friendly column names for account lists."""
    return pd.DataFrame({
        "Account": df.account_id, "Name": df.account_name, "Industry": df.industry, "Plan": df.plan,
        "Renewal date": df.renewal_date, "Days to renewal": df.days_to_renewal,
        "Health score": df.health_score, "Band": df.health_band, "Seat utilisation": df.seat_utilisation,
        "Usage trend (4w)": df.usage_trend, "Open P1/P2": df.open_high_priority_tickets,
    })


PCT = {"Seat utilisation": "0%", "Usage trend (4w)": "0%"}


def at_risk_accounts(health: pd.DataFrame) -> pd.DataFrame:
    """Accounts that get their own sheet: renewal at risk OR health Red."""
    return health[health.renewal_at_risk | (health.health_band == "Red")].sort_values("health_score")


def build_report(health: pd.DataFrame, weekly: pd.DataFrame, tickets: pd.DataFrame, as_of: str,
                 out_path: Path) -> dict:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"AdoptIQ weekly account status - week ending {as_of}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "SYNTHETIC DATA - generated for a portfolio project, not real customers."
    ws["A2"].font = Font(italic=True, color="C00000")

    open_t = tickets[tickets.is_open]
    kpis = pd.DataFrame({
        "KPI": ["Accounts", "Green", "Amber", "Red", "Renewals in next 90 days", "  of which at risk",
                "Open tickets", "Open tickets past SLA", "Open escalations"],
        "Value": [len(health), (health.health_band == "Green").sum(), (health.health_band == "Amber").sum(),
                  (health.health_band == "Red").sum(), int(health.renewal_in_window.sum()),
                  int(health.renewal_at_risk.sum()), len(open_t), int(open_t.sla_breached.sum()),
                  int(open_t.escalated.sum())],
    })
    row = _write_table(ws, 4, kpis)

    ws.cell(row=row, column=1, value="Accounts by health band").font = Font(bold=True)
    by_band = (health.groupby("health_band")
               .agg(Accounts=("account_id", "count"), Avg_score=("health_score", "mean"),
                    Seats=("licensed_seats", "sum"))
               .reindex(["Green", "Amber", "Red"]).fillna(0).reset_index()
               .rename(columns={"health_band": "Band", "Avg_score": "Avg score"}))
    row = _write_table(ws, row + 1, by_band, {"Avg score": "0.0"})

    ws.cell(row=row, column=1, value="Renewals in next 90 days at risk (Amber/Red)").font = Font(bold=True)
    risky = health[health.renewal_at_risk].sort_values("days_to_renewal")
    row = _write_table(ws, row + 1, _account_table(risky), PCT)
    _autosize(ws, 40)

    ws_all = wb.create_sheet("All Accounts")
    _write_table(ws_all, 1, _account_table(health.sort_values("health_score")), PCT)
    ws_all.auto_filter.ref = ws_all.dimensions
    _autosize(ws_all, 40)

    sheets = at_risk_accounts(health)
    for acc in sheets.itertuples():
        _account_sheet(wb, health.loc[health.account_id == acc.account_id].iloc[0], weekly, tickets)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return {"path": str(out_path), "account_sheets": len(sheets)}


def _account_sheet(wb, acc: pd.Series, weekly: pd.DataFrame, tickets: pd.DataFrame) -> None:
    ws = wb.create_sheet(acc.account_id)  # account ids are short, valid sheet names
    ws["A1"] = f"{acc.account_id} - {acc.account_name}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = (f"{acc.industry} | {acc.region} | {acc.plan} plan | {acc.licensed_seats} seats | "
                f"renewal {acc.renewal_date} ({acc.days_to_renewal} days)")
    ws["A3"] = f"Health score {acc.health_score} - {acc.health_band}"
    ws["A3"].font = Font(bold=True)
    ws["A3"].fill = PatternFill("solid", fgColor=BAND_FILL[acc.health_band])

    comps = pd.DataFrame({
        "Component": ["Seat utilisation", "Usage trend (4w)", "Feature breadth", "Open P1/P2 tickets",
                      "Days to renewal"],
        "Value": [round(acc.seat_utilisation, 3), None if pd.isna(acc.usage_trend) else round(acc.usage_trend, 3),
                  round(acc.feature_breadth, 2), acc.open_high_priority_tickets, acc.days_to_renewal],
        "Points (0-100)": [acc.seat_utilisation_pts, acc.usage_trend_pts, acc.feature_breadth_pts,
                           acc.open_high_priority_tickets_pts, acc.days_to_renewal_pts],
    })
    row = _write_table(ws, 5, comps)

    ws.cell(row=row, column=1, value="Usage trend - last 8 weeks").font = Font(bold=True)
    w = weekly[weekly.account_id == acc.account_id].sort_values("week_start").tail(8)
    trend = pd.DataFrame({"Week starting": w.week_start, "Weekly active users": w.wau, "Events": w.events})
    top = row + 1
    row = _write_table(ws, top, trend)
    if len(trend):
        chart = LineChart()
        chart.title, chart.y_axis.title, chart.height, chart.width = "Weekly active users", "Users", 6, 14
        chart.add_data(Reference(ws, min_col=2, min_row=top, max_row=top + len(trend)), titles_from_data=True)
        chart.set_categories(Reference(ws, min_col=1, min_row=top + 1, max_row=top + len(trend)))
        ws.add_chart(chart, "F5")

    ws.cell(row=row, column=1, value="Open issues").font = Font(bold=True)
    t = tickets[(tickets.account_id == acc.account_id) & tickets.is_open].sort_values("priority")
    issues = pd.DataFrame({"Ticket": t.ticket_id, "Priority": t.priority, "Category": t.category,
                           "Subject": t.subject, "Opened": t.opened_ts, "Hours open": t.hours_open,
                           "SLA (h)": t.sla_target_hours, "SLA breached": t.sla_breached.map({True: "YES",
                                                                                                False: "no"}),
                           "Escalation": t.escalation_reason.fillna("")})
    if issues.empty:
        ws.cell(row=row + 1, column=1, value="No open tickets.")
        row += 3
    else:
        row = _write_table(ws, row + 1, issues)

    ws.cell(row=row, column=1, value="Next actions").font = Font(bold=True)
    for k, a in enumerate(next_actions(acc, int(t.escalated.sum())), start=1):
        c = ws.cell(row=row + k, column=1, value=f"{k}. {a}")
        c.alignment = Alignment(wrap_text=False)
    _autosize(ws, 28)
    ws.column_dimensions["A"].width = 22
