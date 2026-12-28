"""
Professional Excel (openpyxl) & PDF (reportlab) Export Generators for Ampack Rigid Pro.
"""
import io
import sys
from datetime import datetime

# Guard against orphan/incomplete numpy directories breaking openpyxl
try:
    import numpy as _np_check
    if not hasattr(_np_check, "short"):
        sys.modules["numpy"] = None
except Exception:
    sys.modules["numpy"] = None

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


# Shared Excel Styles
NAVY_FILL = PatternFill("solid", fgColor="1E3A8A")
SUB_FILL = PatternFill("solid", fgColor="DBEAFE")
LIGHT_FILL = PatternFill("solid", fgColor="F8FAFC")
GREEN_FILL = PatternFill("solid", fgColor="DCFCE7")
AMBER_FILL = PatternFill("solid", fgColor="FEF3C7")

THIN_SIDE = Side(style="thin", color="CBD5E1")
GRID_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _auto_fit_columns(ws, min_width=12, max_width=38):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = str(cell.value or "")
            if len(val) > max_len:
                max_len = len(val)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, min_width), max_width)


def _inr(val, decimals=2):
    try:
        v = float(val or 0.0)
    except Exception:
        v = 0.0
    return f"Rs {v:,.{decimals}f}"


def generate_costing_excel(metrics, title_suffix=""):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Costing Sheet"

    # Banner
    ws.merge_cells("A1:G1")
    ws["A1"] = f"AMPACK RIGID PRO — MANUFACTURING COSTING & ROI REPORT{(' (' + title_suffix + ')') if title_suffix else ''}"
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    ws["A1"].fill = NAVY_FILL
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:G2")
    ws["A2"] = (
        f"Product: {metrics['name']} ({metrics['color']})  |  Weight: {metrics['piece_weight_gm']} gm  |  "
        f"Machines in Plant: {metrics['no_of_machines']}  |  Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}"
    )
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="1E293B")
    ws["A2"].fill = SUB_FILL
    ws.row_dimensions[2].height = 20

    # Side-by-side summary sections
    left_rows = [
        ("PRODUCT & DANA RECIPE", None, True),
        ("Item Name", f"{metrics['name']} ({metrics['color']})", False),
        ("Piece Weight (gm)", metrics["piece_weight_gm"], False),
        (f"Virgin Dana ({metrics['virgin_dana_name']})", f"{metrics['virgin_qty_kg']} kg @ Rs {metrics['virgin_rate_kg']}/kg = Rs {metrics['virgin_amount']:,.2f}", False),
        (f"Semi Dana ({metrics['semi_dana_name']})", f"{metrics['semi_qty_kg']} kg @ Rs {metrics['semi_rate_kg']}/kg = Rs {metrics['semi_amount']:,.2f}", False),
        ("Blended Dana Rate (Rs/kg)", metrics["blended_dana_rate_kg"], False),
        ("PRODUCTION & PACKING (1 MACHINE)", None, True),
        ("Mould Cavity / Strokes per Min", f"{metrics['mould_cavity']} cav  |  {metrics['strokes_per_min']} str/min", False),
        ("Shift Hours / Shifts per Day", f"{metrics['shift_hours']} hrs × {metrics['shifts_per_day']} = {metrics['hours_per_day']} hrs/day", False),
        ("Working Days / Month", metrics["working_days_month"], False),
        ("Daily Production (Pcs)", f"{metrics['total_pcs_per_day']:,}", False),
        ("Monthly Production (Pcs)", f"{metrics['total_pcs_per_month']:,}", False),
        ("Daily / Monthly Dana Req (kg)", f"{metrics['daily_dana_kg']:,.2f} kg/day  |  {metrics['monthly_dana_kg']:,.2f} kg/mo", False),
        ("Packing Config", f"{metrics['pcs_per_packet']} pcs/pkt × {metrics['packets_per_bag']} pkts/bori = {metrics['pcs_per_bag']:,} pcs/bori", False),
        ("Bori Net Weight (kg)", metrics["bori_weight_kg"], False),
        ("Daily / Monthly Bags (Bori)", f"{metrics['daily_bags']} /day  |  {metrics['monthly_bags']:,.1f} /mo", False),
        ("Monthly Pouches Required", f"{metrics['monthly_pouches']:,} ({metrics['pouch_size']} @ {metrics['pouch_weight_gm']}g = {metrics['monthly_pouch_kg']} kg)", False),
    ]

    right_rows = [
        ("MONTHLY EXPENSES (PER MACHINE)", None, True),
    ]
    for exp in metrics["expense_breakdown"]:
        right_rows.append((exp["label"], exp["amount"], False))
    right_rows.extend([
        ("Total Manufacturing Expenses / Mo", metrics["total_mfg_expenses_month"], True),
        ("Mfg Expenses per kg (Rs/kg)", metrics["mfg_expenses_per_kg"], False),
        ("Monthly Plastic Raw Material Cost", metrics["monthly_raw_material_cost"], False),
        ("GRAND TOTAL COST / MONTH", metrics["grand_total_cost"], True),
        ("UNIT ECONOMICS & PRICING", None, True),
        ("Per Packet Base Cost (Ex-GST)", round(metrics["per_packet_base_cost"], 2), False),
        (f"GST ({metrics['gst_pct']}%)", round(metrics["per_packet_gst"], 2), False),
        ("Per Packet Cost To Us (Incl. GST)", round(metrics["per_packet_cost_to_us"], 2), True),
        ("Selected Sale Price / Packet", metrics["selling_price"], True),
        ("Selected Sale Price / Bori", metrics["per_bori_selling_price"], False),
        ("Net Profit / Packet", round(metrics["per_packet_profit"], 2), False),
        ("Monthly Net Profit (1 Machine)", metrics["monthly_profit"], True),
        (f"Plant Monthly Profit ({metrics['no_of_machines']} Machines)", metrics["plant"]["monthly_profit"], True),
        ("Total Investment (Machine + 1 Mo RM)", metrics["total_investment"], False),
        ("Monthly ROI % / Annual ROI %", f"{metrics['monthly_roi_pct']}% / mo  ({metrics['annual_roi_pct']}% / yr)", False),
    ])

    start_row = 4
    max_r = max(len(left_rows), len(right_rows))
    for i in range(max_r):
        r = start_row + i
        if i < len(left_rows):
            lbl, val, is_hdr = left_rows[i]
            c1, c2 = ws.cell(r, 1, lbl), ws.cell(r, 2, val if val is not None else "")
            c1.border = c2.border = GRID_BORDER
            if is_hdr:
                c1.fill = c2.fill = SUB_FILL
                c1.font = c2.font = Font(bold=True, color="1E3A8A")
            else:
                c1.font = Font(bold=True, color="334155")
                c2.alignment = Alignment(horizontal="right")

        if i < len(right_rows):
            lbl, val, is_hdr = right_rows[i]
            c4, c5 = ws.cell(r, 4, lbl), ws.cell(r, 5, val if val is not None else "")
            c4.border = c5.border = GRID_BORDER
            if is_hdr and val is None:
                c4.fill = c5.fill = SUB_FILL
                c4.font = c5.font = Font(bold=True, color="1E3A8A")
            elif is_hdr:
                c4.fill = c5.fill = GREEN_FILL
                c4.font = c5.font = Font(bold=True, color="14532D")
                if isinstance(val, (int, float)):
                    c5.number_format = "#,##0.00"
            else:
                c4.font = Font(bold=True, color="334155")
                if isinstance(val, (int, float)):
                    c5.number_format = "#,##0.00"
                c5.alignment = Alignment(horizontal="right")

    # Profit & ROI Sensitivity Matrix
    mat_start = start_row + max_r + 2
    ws.merge_cells(start_row=mat_start, start_column=1, end_row=mat_start, end_column=7)
    hdr_cell = ws.cell(mat_start, 1, "PROFIT TARGET & ROI SENSITIVITY MATRIX (PER MACHINE)")
    hdr_cell.font = Font(bold=True, size=11, color="FFFFFF")
    hdr_cell.fill = NAVY_FILL

    headers = [
        "Target Profit / Mo (Rs)",
        "Profit / Packet (Rs)",
        "Sale Price / Packet (Rs)",
        "Sale Price / Bori (Rs)",
        "Net Margin (%)",
        "Monthly ROI (%)",
        "Annual ROI (%)",
    ]
    for idx, h in enumerate(headers, 1):
        c = ws.cell(mat_start + 1, idx, h)
        c.font = Font(bold=True, color="0F172A")
        c.fill = SUB_FILL
        c.alignment = Alignment(horizontal="center")
        c.border = GRID_BORDER

    row_ptr = mat_start + 2
    for t in metrics["profit_tiers"]:
        if t.get("is_hidden"):
            continue
        vals = [
            t["target_profit"],
            round(t["per_packet_profit"], 2),
            t["sale_price_packet"],
            t["sale_price_bori"],
            t["net_margin_pct"],
            t["monthly_roi_pct"],
            t["annual_roi_pct"],
        ]
        for idx, v in enumerate(vals, 1):
            c = ws.cell(row_ptr, idx, v)
            c.border = GRID_BORDER
            c.alignment = Alignment(horizontal="right" if idx > 1 else "center")
            if idx in (1, 2, 3, 4):
                c.number_format = "#,##0.00"
            else:
                c.number_format = "0.00"
        row_ptr += 1

    _auto_fit_columns(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def generate_costing_pdf(metrics, title_suffix=""):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        rightMargin=28,
        leftMargin=28,
        topMargin=28,
        bottomMargin=28,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "RigidTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#1E3A8A"), spaceAfter=4
    )
    sub_style = ParagraphStyle(
        "RigidSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=10
    )
    sec_style = ParagraphStyle(
        "RigidSec", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#0F172A"), spaceBefore=10, spaceAfter=5
    )

    elements = [
        Paragraph(f"Ampack Rigid Pro — Costing Report{(' (' + title_suffix + ')') if title_suffix else ''}", title_style),
        Paragraph(
            f"<b>Product:</b> {metrics['name']} ({metrics['color']}) &nbsp;|&nbsp; "
            f"<b>Weight:</b> {metrics['piece_weight_gm']} gm &nbsp;|&nbsp; "
            f"<b>Blend Rate:</b> {_inr(metrics['blended_dana_rate_kg'])}/kg &nbsp;|&nbsp; "
            f"<b>Date:</b> {datetime.now().strftime('%d-%b-%Y %H:%M')}",
            sub_style,
        ),
    ]

    # Executive Summary Table
    kpi_data = [
        ["Per Packet Base Cost", f"GST ({metrics['gst_pct']}%)", "Cost To Us / Pkt", "Selling Price / Pkt", "Monthly Profit (1M)", "Monthly / Annual ROI"],
        [
            _inr(metrics["per_packet_base_cost"]),
            _inr(metrics["per_packet_gst"]),
            _inr(metrics["per_packet_cost_to_us"]),
            _inr(metrics["selling_price"]),
            _inr(metrics["monthly_profit"]),
            f"{metrics['monthly_roi_pct']}% / {metrics['annual_roi_pct']}%",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[88, 72, 92, 92, 102, 92])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#EFF6FF")),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(kpi_tbl)

    # Specs & Expenses Table
    elements.append(Paragraph("Production Specifications & Monthly Expenses (Per Machine)", sec_style))
    spec_rows = [
        ["Parameter", "Value", "Monthly Expense Head", "Amount (Rs)"],
        ["Virgin / Semi Mix", f"{metrics['virgin_qty_kg']}kg @ {metrics['virgin_rate_kg']} + {metrics['semi_qty_kg']}kg @ {metrics['semi_rate_kg']}", "Plastic Raw Material", _inr(metrics["monthly_raw_material_cost"])],
        ["Cavity / Strokes/Min", f"{metrics['mould_cavity']} cav / {metrics['strokes_per_min']} spm", "Electricity / Machine", _inr(metrics["electricity_cost"])],
        ["Shift Schedule", f"{metrics['shift_hours']} hrs x {metrics['shifts_per_day']} x {metrics['working_days_month']} days", f"Packing Helpers ({metrics['packing_helpers_count']})", _inr(metrics["monthly_helpers_cost"])],
        ["Daily / Monthly Pcs", f"{metrics['total_pcs_per_day']:,} / {metrics['total_pcs_per_month']:,}", f"Pouch ({metrics['monthly_pouch_kg']} kg)", _inr(metrics["monthly_pouch_cost"])],
        ["Monthly Dana (kg)", f"{metrics['monthly_dana_kg']:,.2f} kg", "Freight + Bori Cost", _inr(metrics["monthly_freight_cost"] + metrics["monthly_bori_cost"])],
        ["Packing (Pcs/Pkt x Pkt/Bag)", f"{metrics['pcs_per_packet']} x {metrics['packets_per_bag']} = {metrics['pcs_per_bag']:,}", "Operator + Sealing Labour", _inr(metrics["operator_cost"] + metrics["sealing_loading_cost"])],
        ["Monthly Bags / Pouches", f"{metrics['monthly_bags']:,.1f} bags / {metrics['monthly_pouches']:,} pkts", "Rent + CC Int + Misc", _inr(metrics["rent_cost"] + metrics["interest_cc_cost"] + metrics["misc_overheads_cost"])],
        ["Total Investment (1M)", _inr(metrics["total_investment"]), "GRAND TOTAL COST / MO", _inr(metrics["grand_total_cost"])],
    ]
    spec_tbl = Table(spec_rows, colWidths=[125, 145, 145, 123])
    spec_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (2, -1), (3, -1), "Helvetica-Bold"),
        ("BACKGROUND", (2, -1), (3, -1), colors.HexColor("#DCFCE7")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ALIGN", (3, 1), (3, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(spec_tbl)

    # Profit Matrix
    elements.append(Paragraph("Profit Target & ROI Sensitivity Matrix", sec_style))
    mat_rows = [["Target Profit/Mo", "Profit/Pkt", "Sale Price/Pkt", "Sale Price/Bori", "Margin %", "Mo ROI %", "Annual ROI %"]]
    for t in metrics["profit_tiers"]:
        if t.get("is_hidden"):
            continue
        mat_rows.append([
            _inr(t["target_profit"], 0),
            _inr(t["per_packet_profit"], 2),
            _inr(t["sale_price_packet"], 2),
            _inr(t["sale_price_bori"], 2),
            f"{t['net_margin_pct']:.2f}%",
            f"{t['monthly_roi_pct']:.2f}%",
            f"{t['annual_roi_pct']:.1f}%",
        ])
    mat_tbl = Table(mat_rows, colWidths=[90, 68, 82, 86, 65, 68, 79])
    mat_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(mat_tbl)

    doc.build(elements)
    buf.seek(0)
    return buf


def generate_generic_table_excel(sheet_title, report_title, headers, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]

    col_count = max(1, len(headers))
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_count)
    ws.cell(1, 1, f"AMPACK RIGID PRO — {report_title.upper()}").font = Font(size=13, bold=True, color="FFFFFF")
    ws.cell(1, 1).fill = NAVY_FILL
    ws.row_dimensions[1].height = 26

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=col_count)
    ws.cell(2, 1, f"Generated on {datetime.now().strftime('%d-%b-%Y %H:%M')}  |  Total Records: {len(rows)}").font = Font(size=9, italic=True)
    ws.cell(2, 1).fill = SUB_FILL

    for idx, h in enumerate(headers, 1):
        c = ws.cell(4, idx, h)
        c.font = Font(bold=True, color="0F172A")
        c.fill = SUB_FILL
        c.border = GRID_BORDER
        c.alignment = Alignment(horizontal="center")

    for r_idx, row in enumerate(rows, 5):
        for c_idx, val in enumerate(row, 1):
            c = ws.cell(r_idx, c_idx, val)
            c.border = GRID_BORDER
            if isinstance(val, (int, float)):
                c.alignment = Alignment(horizontal="right")

    _auto_fit_columns(ws)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def generate_generic_table_pdf(report_title, headers, rows, landscape_mode=True):
    buf = io.BytesIO()
    page_size = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(buf, pagesize=page_size, rightMargin=22, leftMargin=22, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TblTitle", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#1E3A8A"), spaceAfter=4)
    sub_style = ParagraphStyle("TblSub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#475569"), spaceAfter=10)

    elements = [
        Paragraph(f"Ampack Rigid Pro — {report_title}", title_style),
        Paragraph(f"Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}  |  Records: {len(rows)}", sub_style),
    ]

    data = [headers] + [[str(v) for v in row] for row in rows]
    tbl = Table(data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(tbl)
    doc.build(elements)
    buf.seek(0)
    return buf
