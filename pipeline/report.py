"""Build the weekly Excel report and an email-ready HTML summary from the warehouse views."""
import sqlite3
from pathlib import Path

import pandas as pd
from jinja2 import Template
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

NAVY, LIGHT, WHITE, GREY = "1E3A8A", "EFF6FF", "FFFFFF", "6B7280"
GREEN, RED = "16A34A", "DC2626"
thin = Side(style="thin", color="D1D5DB")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
USD = '"$"#,##0'


def fetch(con: sqlite3.Connection):
    q = lambda s: pd.read_sql_query(s, con)  # noqa: E731
    weekly = q("SELECT * FROM v_weekly_kpis ORDER BY week_start")
    latest = weekly.week_start.iloc[-1]
    prev = weekly.week_start.iloc[-2] if len(weekly) > 1 else None
    cat = q(f"SELECT category, revenue, units FROM v_category_week WHERE week_start = '{latest}' ORDER BY revenue DESC")
    if prev:
        cat_prev = q(f"SELECT category, revenue AS prev_revenue FROM v_category_week WHERE week_start = '{prev}'")
        cat = cat.merge(cat_prev, on="category", how="left")
    reg = q(f"SELECT region, revenue, orders FROM v_region_week WHERE week_start = '{latest}' ORDER BY revenue DESC")
    prod = q(f"SELECT product, category, revenue, units FROM v_product_week WHERE week_start = '{latest}' "
             "ORDER BY revenue DESC")
    dq = q("SELECT file_name, loaded_at, rows_loaded, rows_rejected, reject_reasons FROM load_log ORDER BY file_name")
    return weekly, latest, prev, cat, reg, prod, dq


def _header(ws, row, col, labels):
    for i, lab in enumerate(labels):
        c = ws.cell(row, col + i, lab)
        c.fill, c.font, c.border = PatternFill("solid", fgColor=NAVY), Font(bold=True, color=WHITE), BOX
        c.alignment = Alignment(horizontal="center")


def _table(ws, row, col, df, formats):
    _header(ws, row, col, list(df.columns))
    for r, rec in enumerate(df.itertuples(index=False), start=row + 1):
        for c, (name, val) in enumerate(zip(df.columns, rec), start=col):
            cell = ws.cell(r, c, None if pd.isna(val) else val)
            cell.border = BOX
            if name in formats:
                cell.number_format = formats[name]
    return row + len(df)


def build_excel(con: sqlite3.Connection, out_dir: Path, company: str, top_n: int) -> Path:
    weekly, latest, prev, cat, reg, prod, dq = fetch(con)
    cur = weekly.iloc[-1]
    before = weekly.iloc[-2] if prev else None
    wb = Workbook()

    # ---------------- Summary ----------------
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    for c, w in zip("ABCDEFGHI", [2, 20, 16, 16, 16, 3, 22, 16, 16]):
        ws.column_dimensions[c].width = w
    ws["B1"] = f"{company} - Weekly Sales Report"
    ws["B1"].font = Font(size=18, bold=True, color=NAVY)
    ws["B2"] = f"Week starting {latest}  |  generated automatically by the reporting pipeline"
    ws["B2"].font = Font(italic=True, color=GREY)

    kpis = [("Revenue", "revenue", USD), ("Orders", "orders", "#,##0"),
            ("Avg order value", "avg_order_value", '"$"#,##0.00'), ("Units sold", "units", "#,##0")]
    _header(ws, 4, 2, ["KPI", "This week", "Last week", "Change"])
    for i, (label, key, fmt) in enumerate(kpis, start=5):
        ws.cell(i, 2, label).font = Font(bold=True)
        ws.cell(i, 3, float(cur[key])).number_format = fmt
        if before is not None:
            ws.cell(i, 4, float(before[key])).number_format = fmt
            ws.cell(i, 5, f"=IFERROR(C{i}/D{i}-1,0)").number_format = '+0.0%;-0.0%;0.0%'
            up = cur[key] >= before[key]
            ws.cell(i, 5).font = Font(bold=True, color=GREEN if up else RED)
        for c in range(2, 6):
            ws.cell(i, c).border = BOX

    ws["B10"] = "Revenue by category (this week)"
    ws["B10"].font = Font(bold=True, size=12, color=NAVY)
    cat_tbl = cat.rename(columns={"category": "Category", "revenue": "Revenue", "units": "Units",
                                  "prev_revenue": "Last week"})
    end = _table(ws, 11, 2, cat_tbl, {"Revenue": USD, "Last week": USD, "Units": "#,##0"})
    ws.conditional_formatting.add(f"C12:C{end}", DataBarRule(start_type="min", end_type="max", color="93C5FD"))

    ws.cell(end + 2, 2, "Revenue by region (this week)").font = Font(bold=True, size=12, color=NAVY)
    reg_tbl = reg.rename(columns={"region": "Region", "revenue": "Revenue", "orders": "Orders"})
    _table(ws, end + 3, 2, reg_tbl, {"Revenue": USD, "Orders": "#,##0"})

    ws["G4"] = f"Top {top_n} products (this week)"
    ws["G4"].font = Font(bold=True, size=12, color=NAVY)
    top = prod.head(top_n)[["product", "revenue", "units"]].rename(
        columns={"product": "Product", "revenue": "Revenue", "units": "Units"})
    _table(ws, 5, 7, top, {"Revenue": USD, "Units": "#,##0"})

    # ---------------- Trend ----------------
    wt = wb.create_sheet("Weekly trend")
    trend = weekly.rename(columns={"week_start": "Week", "revenue": "Revenue", "orders": "Orders", "units": "Units",
                                   "avg_order_value": "AOV", "avg_discount": "Avg discount"})
    _table(wt, 1, 1, trend, {"Revenue": USD, "AOV": '"$"#,##0.00', "Avg discount": "0.0%", "Orders": "#,##0",
                             "Units": "#,##0"})
    for c, w in zip("ABCDEF", [13, 14, 10, 10, 11, 13]):
        wt.column_dimensions[c].width = w
    line = LineChart()
    line.title, line.height, line.width = "Weekly revenue", 8, 18
    line.add_data(Reference(wt, min_col=2, min_row=1, max_row=len(trend) + 1), titles_from_data=True)
    line.set_categories(Reference(wt, min_col=1, min_row=2, max_row=len(trend) + 1))
    line.legend = None
    line.x_axis.delete = line.y_axis.delete = False
    line.y_axis.numFmt = '"$"#,##0'
    wt.add_chart(line, "H2")

    bar = BarChart()
    bar.type, bar.title, bar.height, bar.width = "bar", "Revenue by category (this week)", 7, 14
    bar.add_data(Reference(ws, min_col=3, min_row=11, max_row=end), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=2, min_row=12, max_row=end))
    bar.legend = None
    bar.x_axis.delete = bar.y_axis.delete = False
    ws.add_chart(bar, f"G{top_n + 8}")

    # ---------------- Data quality ----------------
    wd = wb.create_sheet("Data quality")
    dq_tbl = dq.rename(columns={"file_name": "File", "loaded_at": "Loaded (UTC)", "rows_loaded": "Rows loaded",
                                "rows_rejected": "Rows rejected", "reject_reasons": "Reject reasons"})
    _table(wd, 1, 1, dq_tbl, {"Rows loaded": "#,##0", "Rows rejected": "#,##0"})
    for c, w in zip("ABCDE", [30, 22, 13, 14, 90]):
        wd.column_dimensions[c].width = w

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"Weekly_Sales_Report_{latest}.xlsx"
    wb.save(path)
    return path


EMAIL = Template("""<!doctype html><html><body style="font-family:Segoe UI,Arial,sans-serif;color:#111;max-width:640px">
<h2 style="color:#1e3a8a;margin-bottom:4px">{{ company }} - weekly sales</h2>
<p style="color:#6b7280;margin-top:0">Week starting {{ latest }}</p>
<table cellpadding="8" style="border-collapse:collapse;width:100%">
{% for k in kpis %}<tr style="border-bottom:1px solid #e5e7eb"><td><b>{{ k.label }}</b></td><td>{{ k.value }}</td>
<td style="color:{{ '#16a34a' if k.up else '#dc2626' }}">{{ k.change }}</td></tr>{% endfor %}
</table>
<p><b>Top category:</b> {{ top_cat }} &middot; <b>Top region:</b> {{ top_region }} &middot; <b>Top product:</b> {{ top_product }}</p>
<p style="color:#6b7280;font-size:13px">Data quality: {{ rejected }} row(s) rejected this run - details in the attached workbook.</p>
</body></html>""")


def build_email(con: sqlite3.Connection, out_dir: Path, company: str, rejected_this_run: int) -> Path:
    weekly, latest, prev, cat, reg, prod, _ = fetch(con)
    cur, before = weekly.iloc[-1], (weekly.iloc[-2] if prev else None)
    fmt = {"revenue": "${:,.0f}", "orders": "{:,.0f}", "avg_order_value": "${:,.2f}"}
    kpis = []
    for key, label in [("revenue", "Revenue"), ("orders", "Orders"), ("avg_order_value", "Avg order value")]:
        ch = (cur[key] / before[key] - 1) if before is not None else 0
        kpis.append({"label": label, "value": fmt[key].format(cur[key]), "change": f"{ch:+.1%} vs last week",
                     "up": ch >= 0})
    html = EMAIL.render(company=company, latest=latest, kpis=kpis, top_cat=cat.category.iloc[0],
                        top_region=reg.region.iloc[0], top_product=prod["product"].iloc[0],
                        rejected=rejected_this_run)
    path = out_dir / f"email_summary_{latest}.html"
    path.write_text(html, encoding="utf-8")
    return path
