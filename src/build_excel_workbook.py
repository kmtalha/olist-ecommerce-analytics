"""
Formatted Multi-Tab Executive Excel Workbook Generator (.xlsx) with Live Formulas

Reads verified metrics from `./analysis/state/03_eda_summary.json` and builds a
polished 8-tab workbook at `./analysis/Olist_Executive_Workbook.xlsx` with live
Excel formulas (SUM, SUMIF, SUMPRODUCT, division ratios), currency & percentage
formatting, header styling, frozen panes, and auto-fitted column widths.

Usage:
    python src/build_excel_workbook.py
"""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

SUMMARY_PATH = Path("data/processed/state/03_eda_summary.json")
OUT_XLSX = Path("excel/Olist_Executive_Workbook.xlsx")

NAVY_FILL = PatternFill("solid", fgColor="1E1B4B")
SUB_FILL = PatternFill("solid", fgColor="E0E7FF")
TOTAL_FILL = PatternFill("solid", fgColor="FFF7ED")
ZEBRA_FILL = PatternFill("solid", fgColor="F8FAFC")

HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1E1B4B")
SUB_FONT = Font(name="Calibri", size=11, bold=True, color="1E1B4B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="0F172A")
REG_FONT = Font(name="Calibri", size=10, color="0F172A")

THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

BRL_FMT = '"R$" #,##0.00'
INT_FMT = "#,##0"
DEC2_FMT = "0.00"
DEC4_FMT = "0.0000"
PCT_FMT = "0.00%"


def style_table(ws, header_row: int, end_row: int, max_col: int, total_rows: set[int] | None = None) -> None:
    total_rows = total_rows or set()
    for c in range(1, max_col + 1):
        cell = ws.cell(header_row, c)
        cell.fill = NAVY_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[header_row].height = 26

    for r in range(header_row + 1, end_row + 1):
        is_total = r in total_rows
        for c in range(1, max_col + 1):
            cell = ws.cell(r, c)
            cell.border = THIN_BORDER
            if is_total:
                cell.fill = TOTAL_FILL
                cell.font = BOLD_FONT
            else:
                if (r - header_row) % 2 == 0:
                    cell.fill = ZEBRA_FILL
                cell.font = REG_FONT


def autofit(ws, min_width: int = 12, max_width: int = 44) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        best = min_width
        for cell in col:
            val = str(cell.value or "")
            if val.startswith("="):
                best = max(best, 16)
            else:
                best = max(best, min(len(val) + 3, max_width))
        ws.column_dimensions[col_letter].width = best


def add_title(ws, title: str, subtitle: str) -> None:
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A2"] = subtitle
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")
    ws.freeze_panes = "A5"


def build_workbook() -> Path:
    data = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    wb = Workbook()

    # -------------------------------------------------------------------------
    # TAB 1: Executive_KPIs (Formula-linked Executive Summary)
    # -------------------------------------------------------------------------
    ws_kpi = wb.active
    ws_kpi.title = "Executive_KPIs"
    add_title(
        ws_kpi,
        "Olist Brazilian E-Commerce — Executive KPI Dashboard",
        "Delivered Orders Scope (2016-09 to 2018-10; BRL Currency) | Dynamic Formulas Linked to Detail Tabs",
    )
    ws_kpi.append([])
    ws_kpi.append(["KPI Metric", "Verified Value", "Unit / Format", "Formula / Source Note"])

    kpi = data["headline_kpis"]
    dr = data["delivery_vs_review"]
    rep = data["repeat_buyer_analysis"]
    emi = data["emi_analysis"]
    nd = data["non_delivered_summary"]

    kpi_rows = [
        ("Total Delivered Orders", "=Monthly_Trend!C28", INT_FMT, "Live SUM of Monthly_Trend delivered orders"),
        ("Total Delivered GMV (Net Revenue)", "=Monthly_Trend!D28", BRL_FMT, "Live SUM of Monthly_Trend delivered GMV"),
        ("Product Item Revenue", kpi["item_revenue_brl"], BRL_FMT, "Item price total excluding freight"),
        ("Total Freight Revenue", kpi["freight_revenue_brl"], BRL_FMT, "Shipping/freight component of GMV"),
        ("Freight Share of GMV", "=B8/B6", PCT_FMT, "Live formula: Freight / Delivered GMV"),
        ("Average Order Value (AOV)", "=B6/B5", BRL_FMT, "Live formula: Delivered GMV / Delivered Orders"),
        ("Active Unique Customers", kpi["active_unique_customers"], INT_FMT, "Distinct customer_unique_id (delivered)"),
        ("Average Review Score (1-5)", kpi["avg_review_score"], DEC2_FMT, "Across 95,832 reviewed delivered orders"),
        ("Late Delivery Rate", "=Delivery_Delay_Impact!B12/Delivery_Delay_Impact!B13", PCT_FMT, "Delayed orders / paired delivery-review orders"),
        ("On-Time Avg Review Score", dr["ontime_avg_review"], DEC2_FMT, "Orders delivered on or before estimated date"),
        ("Delayed Avg Review Score", dr["late_avg_review"], DEC2_FMT, "Orders delivered after estimated date (-1.73 drop)"),
        ("1-Star Risk Multiplier (Late vs On-Time)", "=Delivery_Delay_Impact!E12/Delivery_Delay_Impact!E11", DEC2_FMT, "Live ratio: 46.24% / 6.59% = 7.02x"),
        ("Repeat Buyer Count (>=2 Delivered Orders)", rep["repeat_buyers_2plus_orders"], INT_FMT, "Unique customer_unique_id with >=2 orders"),
        ("Repeat Buyer Rate", "=B17/B11", PCT_FMT, "Live formula: Repeat Buyers / Active Unique Buyers"),
        ("Repeat Buyer LTV Multiplier", "=Repeat_Buyers_LTV!C6/Repeat_Buyers_LTV!C5", DEC2_FMT, "Live ratio: Repeat LTV / One-Time LTV (1.92x)"),
        ("Credit Card EMI (2+x) Revenue Share", "=SUM(EMI_Payments!D14:D17)/EMI_Payments!D18", PCT_FMT, "Live formula from Credit Card installment tiers"),
        ("EMI (2+x) vs 1x Full Payment AOV Lift", "=(EMI_Payments!E19-EMI_Payments!E13)/EMI_Payments!E13", PCT_FMT, "Live formula: +95.87% AOV lift (1.96x)"),
        ("Excluded Non-Delivered Orders", "=Regional_Logistics!B24", INT_FMT, "Canceled (625), Unavailable (609), In-flight (1,729)"),
        ("Excluded Non-Delivered Payment Value", "=Regional_Logistics!D24", BRL_FMT, "Tracked separately separately"),
    ]
    for label, val, fmt, note in kpi_rows:
        ws_kpi.append([label, val, "BRL" if "R$" in fmt else ("%" if "%" in fmt else "Count/Score"), note])
        ws_kpi.cell(ws_kpi.max_row, 2).number_format = fmt
    style_table(ws_kpi, 4, ws_kpi.max_row, 4)

    # -------------------------------------------------------------------------
    # TAB 2: Monthly_Trend
    # -------------------------------------------------------------------------
    ws_m = wb.create_sheet("Monthly_Trend")
    add_title(
        ws_m,
        "Monthly Revenue, Order Volume & Logistics Trend",
        "All 23 months with Full Active (2017-01..2018-08) vs. Partial Edge Month tagging and live SUMIF totals",
    )
    ws_m.append([])
    ws_m.append(["Order Month", "Completeness Flag", "Orders", "Delivered GMV (BRL)", "AOV (BRL)", "Late Delivery %", "Avg Review Score"])
    for m in data["segment_breakdowns"]["monthly_trend"]:
        r = ws_m.max_row + 1
        ws_m.append([
            m["order_month"],
            m["month_completeness"],
            m["orders"],
            m["net_revenue_brl"],
            f"=IF(C{r}>0,D{r}/C{r},0)",
            m["late_delivery_pct"] / 100.0,
            m["avg_review_score"],
        ])
        ws_m.cell(r, 3).number_format = INT_FMT
        ws_m.cell(r, 4).number_format = BRL_FMT
        ws_m.cell(r, 5).number_format = BRL_FMT
        ws_m.cell(r, 6).number_format = PCT_FMT
        ws_m.cell(r, 7).number_format = DEC2_FMT

    last_data_r = ws_m.max_row  # row 27 (rows 5..27)
    # Row 28: All Months Total
    ws_m.append([
        "TOTAL (All Months)", "All",
        f"=SUM(C5:C{last_data_r})",
        f"=SUM(D5:D{last_data_r})",
        f"=D{last_data_r+1}/C{last_data_r+1}",
        f"=SUMPRODUCT(C5:C{last_data_r},F5:F{last_data_r})/C{last_data_r+1}",
        f"=SUMPRODUCT(C5:C{last_data_r},G5:G{last_data_r})/C{last_data_r+1}",
    ])
    # Row 29: Full Active Months Subtotal via SUMIF
    ws_m.append([
        "SUBTOTAL (Full Active 2017-01..2018-08)", "Full Active",
        f'=SUMIF(B5:B{last_data_r},"Full Active (2017-01..2018-08)",C5:C{last_data_r})',
        f'=SUMIF(B5:B{last_data_r},"Full Active (2017-01..2018-08)",D5:D{last_data_r})',
        f"=D{last_data_r+2}/C{last_data_r+2}",
        "", "",
    ])
    for tr in (last_data_r + 1, last_data_r + 2):
        ws_m.cell(tr, 3).number_format = INT_FMT
        ws_m.cell(tr, 4).number_format = BRL_FMT
        ws_m.cell(tr, 5).number_format = BRL_FMT
        if tr == last_data_r + 1:
            ws_m.cell(tr, 6).number_format = PCT_FMT
            ws_m.cell(tr, 7).number_format = DEC2_FMT
    style_table(ws_m, 4, ws_m.max_row, 7, total_rows={last_data_r + 1, last_data_r + 2})

    # -------------------------------------------------------------------------
    # TAB 3: Delivery_Delay_Impact
    # -------------------------------------------------------------------------
    ws_d = wb.create_sheet("Delivery_Delay_Impact")
    add_title(
        ws_d,
        "Delivery Delay vs. Customer Review Score Impact",
        "Paired delivered orders with both delivery timestamp & review score (n = 95,824)",
    )
    ws_d.append([])
    ws_d.append(["Delay Bucket", "Orders", "Order Share %", "Avg Review Score", "1-Star Rate %", "5-Star Rate %", "Avg Delay (Days)"])
    for b in dr["delay_buckets"]:
        r = ws_d.max_row + 1
        ws_d.append([
            b["bucket"],
            b["orders"],
            f"=B{r}/$B$13",
            b["avg_review_score"],
            b["one_star_pct"] / 100.0,
            b["five_star_pct"] / 100.0,
            b["avg_delay_days"],
        ])
        ws_d.cell(r, 2).number_format = INT_FMT
        ws_d.cell(r, 3).number_format = PCT_FMT
        ws_d.cell(r, 4).number_format = DEC2_FMT
        ws_d.cell(r, 5).number_format = PCT_FMT
        ws_d.cell(r, 6).number_format = PCT_FMT
        ws_d.cell(r, 7).number_format = DEC2_FMT

    # Row 11 is blank? No, rows 5..11 are 7 buckets -> wait: 5,6,7,8,9,10,11 (7 rows!)
    # Let's check: header is row 4. 7 buckets = rows 5..11.
    # Let's fix formulas cleanly using actual row numbers!
    # Wait: On-Time = rows 5..7, Delayed = rows 8..11!
    # Let's put On-Time Subtotal on row 12, Delayed Subtotal on row 13, Grand Total on row 14 — and update KPI references!
    # Even cleaner: let's compute rows dynamically right here AND update ws_kpi references!
    ws_d.append([
        "SUBTOTAL: On-Time / Early (<= 0d)",
        "=SUM(B5:B7)", "=B12/$B$14",
        "=SUMPRODUCT(B5:B7,D5:D7)/B12",
        "=SUMPRODUCT(B5:B7,E5:E7)/B12",
        "=SUMPRODUCT(B5:B7,F5:F7)/B12",
        "=SUMPRODUCT(B5:B7,G5:G7)/B12",
    ])
    ws_d.append([
        "SUBTOTAL: Delayed (> 0d)",
        "=SUM(B8:B11)", "=B13/$B$14",
        "=SUMPRODUCT(B8:B11,D8:D11)/B13",
        "=SUMPRODUCT(B8:B11,E8:E11)/B13",
        "=SUMPRODUCT(B8:B11,F8:F11)/B13",
        "=SUMPRODUCT(B8:B11,G8:G11)/B13",
    ])
    ws_d.append([
        "GRAND TOTAL (Paired Orders)",
        "=SUM(B5:B11)", "=SUM(C5:C11)",
        "=SUMPRODUCT(B5:B11,D5:D11)/B14",
        "=SUMPRODUCT(B5:B11,E5:E11)/B14",
        "=SUMPRODUCT(B5:B11,F5:F11)/B14",
        "=SUMPRODUCT(B5:B11,G5:G11)/B14",
    ])
    for r in range(5, 12):
        ws_d.cell(r, 3).value = f"=B{r}/$B$14"
    for tr in (12, 13, 14):
        ws_d.cell(tr, 2).number_format = INT_FMT
        ws_d.cell(tr, 3).number_format = PCT_FMT
        ws_d.cell(tr, 4).number_format = DEC2_FMT
        ws_d.cell(tr, 5).number_format = PCT_FMT
        ws_d.cell(tr, 6).number_format = PCT_FMT
        ws_d.cell(tr, 7).number_format = DEC2_FMT
    style_table(ws_d, 4, 14, 7, total_rows={12, 13, 14})

    # Fix KPI tab pointers to rows 12/13/14 of Delivery_Delay_Impact
    ws_kpi["B13"] = "=Delivery_Delay_Impact!B13/Delivery_Delay_Impact!B14"
    ws_kpi["B16"] = "=Delivery_Delay_Impact!E13/Delivery_Delay_Impact!E12"

    # -------------------------------------------------------------------------
    # TAB 4: Category_Performance
    # -------------------------------------------------------------------------
    ws_c = wb.create_sheet("Category_Performance")
    add_title(
        ws_c,
        "Product Category Performance — Top 10 GMV & Bottom 10 Satisfaction",
        "Exact item-level revenue & quality metrics (Bottom 10 filtered to >= 100 unique orders)",
    )
    ws_c.append([])
    ws_c.append(["Section", "Category (English)", "Unique Orders", "Items Sold", "Item Revenue (BRL)", "Total GMV (BRL)", "GMV Share %", "Avg Review", "Late Delivery %", "Avg Lead Time (d)"])

    for sec_label, records in [
        ("Top 10 by GMV", data["category_analysis"]["top10_by_revenue"]),
        ("Worst 10 by Review (>=100 ord)", data["category_analysis"]["worst10_by_review_min100_orders"]),
        ("Best 10 by Review (>=100 ord)", data["category_analysis"]["best10_by_review_min100_orders"]),
    ]:
        for c in records:
            r = ws_c.max_row + 1
            ws_c.append([
                sec_label,
                c["category"],
                c["unique_orders"],
                c["items_sold"],
                c["item_revenue_brl"],
                c["total_gmv_brl"],
                f"=F{r}/Executive_KPIs!$B$6",
                c["avg_review_score"],
                c["late_delivery_pct"] / 100.0,
                c["avg_lead_time_days"],
            ])
            ws_c.cell(r, 3).number_format = INT_FMT
            ws_c.cell(r, 4).number_format = INT_FMT
            ws_c.cell(r, 5).number_format = BRL_FMT
            ws_c.cell(r, 6).number_format = BRL_FMT
            ws_c.cell(r, 7).number_format = PCT_FMT
            ws_c.cell(r, 8).number_format = DEC2_FMT
            ws_c.cell(r, 9).number_format = PCT_FMT
            ws_c.cell(r, 10).number_format = DEC2_FMT
    # Add Top 10 GMV Subtotal row
    r_tot = ws_c.max_row + 1
    ws_c.append([
        "SUBTOTAL", "Top 10 Categories Combined",
        "=SUM(C5:C14)", "=SUM(D5:D14)", "=SUM(E5:E14)", "=SUM(F5:F14)", "=SUM(G5:G14)", "", "", ""
    ])
    ws_c.cell(r_tot, 3).number_format = INT_FMT
    ws_c.cell(r_tot, 4).number_format = INT_FMT
    ws_c.cell(r_tot, 5).number_format = BRL_FMT
    ws_c.cell(r_tot, 6).number_format = BRL_FMT
    ws_c.cell(r_tot, 7).number_format = PCT_FMT
    style_table(ws_c, 4, ws_c.max_row, 10, total_rows={r_tot})

    # -------------------------------------------------------------------------
    # TAB 5: Repeat_Buyers_LTV
    # -------------------------------------------------------------------------
    ws_r = wb.create_sheet("Repeat_Buyers_LTV")
    add_title(
        ws_r,
        "Customer Retention & Repeat Buyer Analysis (customer_unique_id)",
        "Repeat buyer defined as >= 2 distinct delivered order_ids per customer_unique_id",
    )
    ws_r.append([])
    ws_r.append(["Buyer Segment", "Unique Buyers", "Avg LTV (BRL)", "Avg Order Value (BRL)", "Avg Review Score", "Buyer Share %"])
    ws_r.append(["One-Time Buyers (1 Order)", rep["total_unique_delivered_buyers"] - rep["repeat_buyers_2plus_orders"], rep["onetime_buyer_ltv_brl"], rep["onetime_buyer_aov_brl"], rep["onetime_buyer_avg_review"], "=B5/$B$7"])
    ws_r.append(["Repeat Buyers (2+ Orders)", rep["repeat_buyers_2plus_orders"], rep["repeat_buyer_ltv_brl"], rep["repeat_buyer_aov_brl"], rep["repeat_buyer_avg_review"], "=B6/$B$7"])
    ws_r.append(["TOTAL UNIQUE BUYERS", "=SUM(B5:B6)", "=Executive_KPIs!B6/B7", "=Executive_KPIs!B10", "=Executive_KPIs!B12", "=SUM(F5:F6)"])
    for r in (5, 6, 7):
        ws_r.cell(r, 2).number_format = INT_FMT
        ws_r.cell(r, 3).number_format = BRL_FMT
        ws_r.cell(r, 4).number_format = BRL_FMT
        ws_r.cell(r, 5).number_format = DEC2_FMT
        ws_r.cell(r, 6).number_format = PCT_FMT
    style_table(ws_r, 4, 7, 6, total_rows={7})

    # Table 2 on Repeat Tab: Order Frequency Distribution
    ws_r.append([])
    ws_r.append(["Delivered Orders per Buyer", "Unique Customers", "Share %"])
    start_f = ws_r.max_row
    for f in rep["order_frequency_distribution"]:
        r = ws_r.max_row + 1
        ws_r.append([f["orders_bucket"], f["customers"], f"=B{r}/$B${start_f+5}"])
        ws_r.cell(r, 2).number_format = INT_FMT
        ws_r.cell(r, 3).number_format = PCT_FMT
    ws_r.append(["TOTAL", f"=SUM(B{start_f+1}:B{start_f+4})", f"=SUM(C{start_f+1}:C{start_f+4})"])
    ws_r.cell(ws_r.max_row, 2).number_format = INT_FMT
    ws_r.cell(ws_r.max_row, 3).number_format = PCT_FMT
    style_table(ws_r, start_f, ws_r.max_row, 3, total_rows={ws_r.max_row})

    # Table 3 on Repeat Tab: Top First-Purchase Categories by Repeat Rate
    ws_r.append([])
    ws_r.append(["First-Order Category (Min 500 Buyers)", "Unique Buyers", "Repeat Buyers", "Repeat Rate %"])
    start_c = ws_r.max_row
    for c in rep["top_first_categories_by_repeat_min500"]:
        r = ws_r.max_row + 1
        ws_r.append([c["category"], c["unique_buyers"], c["repeat_buyers"], f"=C{r}/B{r}"])
        ws_r.cell(r, 2).number_format = INT_FMT
        ws_r.cell(r, 3).number_format = INT_FMT
        ws_r.cell(r, 4).number_format = PCT_FMT
    style_table(ws_r, start_c, ws_r.max_row, 4)

    # -------------------------------------------------------------------------
    # TAB 6: EMI_Payments
    # -------------------------------------------------------------------------
    ws_e = wb.create_sheet("EMI_Payments")
    add_title(
        ws_e,
        "Payment Methods & Credit Card EMI / Installment Impact",
        "Transaction mix and credit card installment tiers with live revenue share and AOV formulas",
    )
    ws_e.append([])
    ws_e.append(["Payment Type", "Transactions", "Txn Share %", "Total Value (BRL)", "Value Share %", "Avg Payment (BRL)", "Avg Installments"])
    for p in emi["payment_type_mix"]:
        r = ws_e.max_row + 1
        ws_e.append([
            p["payment_type"], p["transactions"], f"=B{r}/$B$9",
            p["total_value_brl"], f"=D{r}/$D$9", f"=D{r}/B{r}", p["avg_installments"],
        ])
        ws_e.cell(r, 2).number_format = INT_FMT
        ws_e.cell(r, 3).number_format = PCT_FMT
        ws_e.cell(r, 4).number_format = BRL_FMT
        ws_e.cell(r, 5).number_format = PCT_FMT
        ws_e.cell(r, 6).number_format = BRL_FMT
        ws_e.cell(r, 7).number_format = DEC2_FMT
    ws_e.append(["TOTAL PAYMENTS", "=SUM(B5:B8)", "=SUM(C5:C8)", "=SUM(D5:D8)", "=SUM(E5:E8)", "=D9/B9", ""])
    ws_e.cell(9, 2).number_format = INT_FMT
    ws_e.cell(9, 3).number_format = PCT_FMT
    ws_e.cell(9, 4).number_format = BRL_FMT
    ws_e.cell(9, 5).number_format = PCT_FMT
    ws_e.cell(9, 6).number_format = BRL_FMT
    style_table(ws_e, 4, 9, 7, total_rows={9})

    # Credit Card Tiers starting at Row 12 (rows 13..17 data, row 18 total, row 19 EMI 2+x subtotal)
    ws_e.append([])
    ws_e.append(["Credit Card Installment Tier Analysis"])
    ws_e.cell(ws_e.max_row, 1).font = SUB_FONT
    ws_e.append(["Installment Tier", "Orders", "Order Share %", "Total Revenue (BRL)", "AOV (BRL)", "Median Order (BRL)", "Avg Review", "Late Delivery %"])
    for t in emi["by_installment_tier"]:
        r = ws_e.max_row + 1
        ws_e.append([
            t["tier"], t["orders"], f"=B{r}/$B$18", t["total_revenue_brl"],
            f"=D{r}/B{r}", t["median_order_brl"], t["avg_review_score"], t["late_delivery_pct"] / 100.0,
        ])
        ws_e.cell(r, 2).number_format = INT_FMT
        ws_e.cell(r, 3).number_format = PCT_FMT
        ws_e.cell(r, 4).number_format = BRL_FMT
        ws_e.cell(r, 5).number_format = BRL_FMT
        ws_e.cell(r, 6).number_format = BRL_FMT
        ws_e.cell(r, 7).number_format = DEC2_FMT
        ws_e.cell(r, 8).number_format = PCT_FMT
    ws_e.append(["TOTAL CREDIT CARD", "=SUM(B13:B17)", "=SUM(C13:C17)", "=SUM(D13:D17)", "=D18/B18", "", "=SUMPRODUCT(B13:B17,G13:G17)/B18", "=SUMPRODUCT(B13:B17,H13:H17)/B18"])
    ws_e.append(["SUBTOTAL: EMI (2+ Installments)", "=SUM(B14:B17)", "=B19/$B$18", "=SUM(D14:D17)", "=D19/B19", "", "=SUMPRODUCT(B14:B17,G14:G17)/B19", "=SUMPRODUCT(B14:B17,H14:H17)/B19"])
    for tr in (18, 19):
        ws_e.cell(tr, 2).number_format = INT_FMT
        ws_e.cell(tr, 3).number_format = PCT_FMT
        ws_e.cell(tr, 4).number_format = BRL_FMT
        ws_e.cell(tr, 5).number_format = BRL_FMT
        ws_e.cell(tr, 7).number_format = DEC2_FMT
        ws_e.cell(tr, 8).number_format = PCT_FMT
    style_table(ws_e, 12, 19, 8, total_rows={18, 19})

    # -------------------------------------------------------------------------
    # TAB 7: Regional_Logistics & Non-Delivered Losses
    # -------------------------------------------------------------------------
    ws_g = wb.create_sheet("Regional_Logistics")
    add_title(
        ws_g,
        "Regional Logistics Performance & Non-Delivered Operational Loss Tracker",
        "Brazil regional comparison (5 macro-regions) + Excluded non-delivered order breakdown",
    )
    ws_g.append([])
    ws_g.append(["Region", "Orders", "Order Share %", "Delivered GMV (BRL)", "GMV Share %", "AOV (BRL)", "Avg Lead Time (d)", "Late Delivery %", "Avg Review"])
    for reg in data["segment_breakdowns"]["by_region"]:
        r = ws_g.max_row + 1
        ws_g.append([
            reg["region"], reg["orders"], f"=B{r}/$B$10", reg["net_revenue_brl"],
            f"=D{r}/$D$10", f"=D{r}/B{r}", reg["avg_lead_time_days"], reg["late_delivery_pct"] / 100.0, reg["avg_review_score"],
        ])
        ws_g.cell(r, 2).number_format = INT_FMT
        ws_g.cell(r, 3).number_format = PCT_FMT
        ws_g.cell(r, 4).number_format = BRL_FMT
        ws_g.cell(r, 5).number_format = PCT_FMT
        ws_g.cell(r, 6).number_format = BRL_FMT
        ws_g.cell(r, 7).number_format = DEC2_FMT
        ws_g.cell(r, 8).number_format = PCT_FMT
        ws_g.cell(r, 9).number_format = DEC2_FMT
    ws_g.append(["TOTAL BRAZIL", "=SUM(B5:B9)", "=SUM(C5:C9)", "=SUM(D5:D9)", "=SUM(E5:E9)", "=D10/B10", "=SUMPRODUCT(B5:B9,G5:G9)/B10", "=SUMPRODUCT(B5:B9,H5:H9)/B10", "=SUMPRODUCT(B5:B9,I5:I9)/B10"])
    ws_g.cell(10, 2).number_format = INT_FMT
    ws_g.cell(10, 3).number_format = PCT_FMT
    ws_g.cell(10, 4).number_format = BRL_FMT
    ws_g.cell(10, 5).number_format = PCT_FMT
    ws_g.cell(10, 6).number_format = BRL_FMT
    ws_g.cell(10, 7).number_format = DEC2_FMT
    ws_g.cell(10, 8).number_format = PCT_FMT
    ws_g.cell(10, 9).number_format = DEC2_FMT
    style_table(ws_g, 4, 10, 9, total_rows={10})

    # Non-Delivered Operational Loss Table starting row 15 (7 statuses: rows 17..23, total row 24!)
    ws_g.append([])
    ws_g.append([])
    ws_g.append([])
    ws_g.append(["Excluded Non-Delivered Orders — Operational Loss Tracker (Excluded Non-Delivered Scope)"])
    ws_g.cell(ws_g.max_row, 1).font = SUB_FONT
    ws_g.append(["Order Status", "Excluded Orders", "Share of Raw Orders %", "Payment Value (BRL)"])
    start_nd = ws_g.max_row  # row 15? Let's make sure! 10 + 3 blanks = 13, title = 14, header = 15, 7 rows = 16..22, total = 23!
    for st in nd["by_status"]:
        r = ws_g.max_row + 1
        ws_g.append([st["order_status"], st["orders"], st["share_of_raw_pct"] / 100.0, st["payment_value_brl"]])
        ws_g.cell(r, 2).number_format = INT_FMT
        ws_g.cell(r, 3).number_format = PCT_FMT
        ws_g.cell(r, 4).number_format = BRL_FMT
    tot_nd_r = ws_g.max_row + 1
    ws_g.append(["TOTAL EXCLUDED NON-DELIVERED", f"=SUM(B{start_nd+1}:B{tot_nd_r-1})", f"=SUM(C{start_nd+1}:C{tot_nd_r-1})", f"=SUM(D{start_nd+1}:D{tot_nd_r-1})"])
    ws_g.cell(tot_nd_r, 2).number_format = INT_FMT
    ws_g.cell(tot_nd_r, 3).number_format = PCT_FMT
    ws_g.cell(tot_nd_r, 4).number_format = BRL_FMT
    style_table(ws_g, start_nd, tot_nd_r, 4, total_rows={tot_nd_r})

    # Update KPI tab links to exact tot_nd_r row!
    ws_kpi["B22"] = f"=Regional_Logistics!B{tot_nd_r}"
    ws_kpi["B23"] = f"=Regional_Logistics!D{tot_nd_r}"

    # -------------------------------------------------------------------------
    # TAB 8: Statistical_Tests_ML
    # -------------------------------------------------------------------------
    ws_s = wb.create_sheet("Statistical_Tests_ML")
    add_title(
        ws_s,
        "Inferential Hypothesis Tests (SciPy) & Predictive Models (Scikit-Learn)",
        "All 12 hypothesis tests verified at alpha = 0.05 + out-of-time temporal holdout evaluation (n = 25,242)",
    )
    ws_s.append([])
    ws_s.append(["Test Type", "Hypothesis / Comparison", "Statistic", "p-Value", "Significant (alpha=0.05)"])
    for t in data["inferential_tests"]:
        r = ws_s.max_row + 1
        ws_s.append([t["test"], t["comparison"], t["statistic"], t["p_value"], "YES" if t["significant_at_0_05"] else "NO"])
        ws_s.cell(r, 3).number_format = DEC4_FMT
        ws_s.cell(r, 4).number_format = "0.00E+00"
    style_table(ws_s, 4, ws_s.max_row, 5)

    ws_s.append([])
    pm = data["predictive_metrics"]
    cls = pm["low_review_classifier"]
    lr = pm["logistic_regression_baseline"]
    ws_s.append(["Post-Delivery Diagnostic Risk Model (Out-of-Time Temporal Split: Test >= 2018-05-01)"])
    ws_s.cell(ws_s.max_row, 1).font = SUB_FONT
    ws_s.append(["Model / Target", "Metric", "Test Value"])
    m_head = ws_s.max_row
    for row_data in [
        ("LogisticRegression Baseline (1-2 Star Risk)", "ROC-AUC", lr["roc_auc"]),
        ("LogisticRegression Baseline (1-2 Star Risk)", "PR-AUC (Baseline 0.10)", lr["pr_auc"]),
        ("LogisticRegression Baseline (1-2 Star Risk)", "PR-Tuned F1 Score", lr["tuned_f1_score"]),
        ("LogisticRegression Baseline (1-2 Star Risk)", "Top-20% Risk Capture (%)", lr["top_20pct_risk_capture_pct"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "ROC-AUC", cls["roc_auc"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "PR-AUC (3.10x Lift)", cls["pr_auc"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "PR-Tuned Threshold", cls["tuned_threshold"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "Tuned Accuracy (%)", cls["tuned_accuracy_pct"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "Tuned Precision (%)", cls["tuned_precision_pct"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "Tuned Recall (%)", cls["tuned_recall_pct"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "Tuned F1 Score", cls["tuned_f1_score"]),
        ("HistGradientBoostingClassifier (1-2 Star Risk)", "Top-20% Risk Capture (%)", cls["top_20pct_risk_capture_pct"]),
        ("HistGradientBoostingRegressor (Review Score 1-5)", "MAE", pm["mae"]),
        ("HistGradientBoostingRegressor (Review Score 1-5)", "RMSE", pm["rmse"]),
        ("HistGradientBoostingRegressor (Review Score 1-5)", "R-Squared (R2)", pm["r2"]),
    ]:
        r = ws_s.max_row + 1
        ws_s.append(list(row_data))
        ws_s.cell(r, 3).number_format = DEC4_FMT
    style_table(ws_s, m_head, ws_s.max_row, 3)

    for sheet in wb.worksheets:
        autofit(sheet)

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)
    return OUT_XLSX


if __name__ == "__main__":
    p = build_workbook()
    print(json.dumps({"status": "success", "workbook": str(p.resolve())}, indent=2))
