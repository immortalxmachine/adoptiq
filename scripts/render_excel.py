"""Render the REAL weekly Excel report (Summary sheet + first at-risk account sheet) to a PNG.

How: openpyxl reads the cell values from reports/weekly_status_<as_of>.xlsx exactly as the pipeline
wrote them, and matplotlib draws them as tables (band cells keep their Excel fill colour).
No LibreOffice is installed, so this is a faithful data rendering, not an Excel UI screenshot.
"""
import sys
from pathlib import Path

import matplotlib
from openpyxl import load_workbook

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from adoptiq.config import settings  # noqa: E402

FILL = {"Green": "#C6EFCE", "Amber": "#FFEB9C", "Red": "#FFC7CE"}


def blocks(ws):
    """Split a sheet into (title, rows) blocks separated by empty rows."""
    out, cur, title = [], [], None
    for row in ws.iter_rows(values_only=True):
        vals = [v for v in row]
        while vals and vals[-1] is None:
            vals.pop()
        if not vals:
            if cur:
                out.append((title, cur))
            cur, title = [], None
        elif len(vals) == 1 and not cur:
            title = vals[0]
        else:
            cur.append(vals)
    if cur:
        out.append((title, cur))
    return out


def fmt(v):
    if isinstance(v, float):
        return f"{v:.2f}"
    return "" if v is None else str(v)


def draw(ax, title, rows, max_cols=11):
    ax.axis("off")
    width = min(max(len(r) for r in rows), max_cols)
    cells = [[fmt(v) for v in (r + [None] * width)[:width]] for r in rows]
    t = ax.table(cellText=cells[1:], colLabels=cells[0], loc="upper left", cellLoc="left")
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    t.auto_set_column_width(list(range(width)))
    for (r, _c), cell in t.get_celld().items():
        if r == 0:
            cell.set_facecolor("#1F3864")
            cell.get_text().set_color("white")
        elif cell.get_text().get_text() in FILL:
            cell.set_facecolor(FILL[cell.get_text().get_text()])
    if title:
        ax.set_title(str(title), loc="left", fontsize=10, fontweight="bold")


def main():
    as_of = settings()["as_of_date"]
    path = ROOT / "reports" / f"weekly_status_{as_of}.xlsx"
    wb = load_workbook(path)
    summary = wb["Summary"]
    acct = wb[wb.sheetnames[2]]  # first per-account sheet (lowest health)
    sum_blocks = blocks(summary)
    acct_blocks = [b for b in blocks(acct) if len(b[1]) > 1][:2]  # components + usage trend tables

    panels = [(f"{summary['A1'].value}  [Summary sheet]", sum_blocks[0][1])] + sum_blocks[1:3] + \
        [(f"Sheet {acct.title}: {acct['A1'].value} - {acct['A3'].value}", acct_blocks[0][1])] + acct_blocks[1:]
    heights = [len(rows) + 2 for _, rows in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(15, sum(heights) * 0.26),
                             gridspec_kw={"height_ratios": heights})
    for ax, (title, rows) in zip(axes, panels, strict=True):
        draw(ax, title, rows)
    fig.text(0.01, 0.003, f"Rendered from {path.relative_to(ROOT).as_posix()} with openpyxl + matplotlib "
             "(SYNTHETIC data)", fontsize=7, color="grey")
    out = ROOT / "docs" / "screenshots" / "05-excel-report.png"
    fig.savefig(out, dpi=90, bbox_inches="tight")
    print("saved", out)


if __name__ == "__main__":
    main()
