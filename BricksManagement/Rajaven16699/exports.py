import io
import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

# Register Unicode font (Nirmala UI on Windows) so Hindi names & Rupee symbol render cleanly
FONT_REG = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

try:
    nirmala_reg = r"C:\Windows\Fonts\Nirmala.ttf"
    nirmala_bold = r"C:\Windows\Fonts\NirmalaB.ttf"
    if os.path.exists(nirmala_reg):
        pdfmetrics.registerFont(TTFont("NirmalaUI", nirmala_reg))
        FONT_REG = "NirmalaUI"
        if os.path.exists(nirmala_bold):
            pdfmetrics.registerFont(TTFont("NirmalaUI-Bold", nirmala_bold))
            FONT_BOLD = "NirmalaUI-Bold"
        else:
            FONT_BOLD = "NirmalaUI"
except Exception:
    FONT_REG = "Helvetica"
    FONT_BOLD = "Helvetica-Bold"

BRICK_HEX = "C2410C"
BRICK_SOFT_HEX = "FFF7ED"
HEADER_TEXT_HEX = "FFFFFF"
ZEBRA_HEX = "F8FAFC"
BORDER_HEX = "CBD5E1"
TOTAL_BG_HEX = "FFEDD5"

BRICK_COLOR = colors.HexColor("#C2410C")
BRICK_LIGHT = colors.HexColor("#FFF7ED")
ZEBRA_COLOR = colors.HexColor("#F8FAFC")
BORDER_COLOR = colors.HexColor("#CBD5E1")
DARK_TEXT = colors.HexColor("#1E293B")
MUTED_TEXT = colors.HexColor("#475569")
TOTAL_BG = colors.HexColor("#FFEDD5")


def fmt_rs(val):
    try:
        v = float(val or 0)
        return f"Rs. {v:,.0f}" if v == int(v) else f"Rs. {v:,.2f}"
    except (TypeError, ValueError):
        return "Rs. 0"


def fmt_int(val):
    try:
        return f"{int(val or 0):,}"
    except (TypeError, ValueError):
        return "0"


def fmt_num(val):
    try:
        v = float(val or 0)
        return f"{int(v):,}" if v == int(v) else f"{v:,.2f}"
    except (TypeError, ValueError):
        return "0"


def _style_sheet(ws, title, subtitle, headers, rows, totals_row=None, col_widths=None):
    thin = Side(border_style="thin", color=BORDER_HEX)
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    num_cols = max(len(headers), 1)
    last_col_letter = get_column_letter(num_cols)

    ws.merge_cells(f"A1:{last_col_letter}1")
    ws["A1"] = title
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color=HEADER_TEXT_HEX)
    ws["A1"].fill = PatternFill("solid", fgColor=BRICK_HEX)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 26

    ws.merge_cells(f"A2:{last_col_letter}2")
    ws["A2"] = subtitle
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")
    ws["A2"].fill = PatternFill("solid", fgColor=BRICK_SOFT_HEX)
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 19

    ws.row_dimensions[3].height = 7

    header_fill = PatternFill("solid", fgColor="334155")
    header_font = Font(name="Calibri", size=10.5, bold=True, color=HEADER_TEXT_HEX)
    ws.row_dimensions[4].height = 23
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    zebra_fill = PatternFill("solid", fgColor=ZEBRA_HEX)
    white_fill = PatternFill("solid", fgColor="FFFFFF")
    data_font = Font(name="Calibri", size=10, color="0F172A")

    for r_idx, row_vals in enumerate(rows, start=5):
        ws.row_dimensions[r_idx].height = 20
        fill = zebra_fill if r_idx % 2 == 0 else white_fill
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = data_font
            cell.fill = fill
            cell.border = border
            if isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00" if isinstance(val, float) and val != int(val) else "#,##0"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    if totals_row:
        t_row = len(rows) + 5
        ws.row_dimensions[t_row].height = 23
        tot_fill = PatternFill("solid", fgColor=TOTAL_BG_HEX)
        tot_font = Font(name="Calibri", size=10.5, bold=True, color="7C2D12")
        for c_idx, val in enumerate(totals_row, start=1):
            cell = ws.cell(row=t_row, column=c_idx, value=val)
            cell.font = tot_font
            cell.fill = tot_fill
            cell.border = border
            if isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "#,##0.00" if isinstance(val, float) and val != int(val) else "#,##0"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    for c_idx in range(1, num_cols + 1):
        col_letter = get_column_letter(c_idx)
        if col_widths and c_idx - 1 < len(col_widths):
            ws.column_dimensions[col_letter].width = col_widths[c_idx - 1]
        else:
            max_len = len(str(headers[c_idx - 1]))
            for r in rows:
                if c_idx - 1 < len(r):
                    max_len = max(max_len, len(str(r[c_idx - 1])))
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 36)

    ws.freeze_panes = "A5"


def build_excel_single(sheet_name, title, subtitle, headers, rows, totals_row=None, col_widths=None):
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    _style_sheet(ws, title, subtitle, headers, rows, totals_row, col_widths)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def build_excel_multi(sheets_spec):
    wb = Workbook()
    for idx, spec in enumerate(sheets_spec):
        ws = wb.active if idx == 0 else wb.create_sheet()
        ws.title = spec["sheet_name"][:31]
        _style_sheet(
            ws,
            spec["title"],
            spec["subtitle"],
            spec["headers"],
            spec["rows"],
            spec.get("totals_row"),
            spec.get("col_widths"),
        )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _escape_xml(text):
    return (
        str(text if text is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def build_pdf_report(
    business_name,
    report_title,
    subtitle,
    headers,
    rows,
    totals_row=None,
    summary_pairs=None,
    is_landscape=False,
    col_weights=None,
):
    buf = io.BytesIO()
    pagesize = landscape(A4) if is_landscape else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=pagesize,
        leftMargin=11 * mm,
        rightMargin=11 * mm,
        topMargin=11 * mm,
        bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BizTitle",
        parent=styles["Heading1"],
        fontName=FONT_BOLD,
        fontSize=15,
        textColor=BRICK_COLOR,
        spaceAfter=2,
    )
    sub_style = ParagraphStyle(
        "RepTitle",
        parent=styles["Normal"],
        fontName=FONT_BOLD,
        fontSize=11,
        textColor=DARK_TEXT,
        spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "RepMeta",
        parent=styles["Normal"],
        fontName=FONT_REG,
        fontSize=8.5,
        textColor=MUTED_TEXT,
        spaceAfter=8,
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontName=FONT_REG,
        fontSize=8.5,
        textColor=DARK_TEXT,
        leading=10.5,
    )
    header_cell_style = ParagraphStyle(
        "HCell",
        parent=styles["Normal"],
        fontName=FONT_BOLD,
        fontSize=8.5,
        textColor=colors.white,
        leading=10.5,
    )
    tot_cell_style = ParagraphStyle(
        "TCell",
        parent=cell_style,
        fontName=FONT_BOLD,
        textColor=colors.HexColor("#7C2D12"),
    )

    elements = []
    elements.append(Paragraph(_escape_xml(business_name), title_style))
    elements.append(Paragraph(_escape_xml(report_title), sub_style))
    gen_time = datetime.now().strftime("%d %b %Y, %I:%M %p")
    elements.append(Paragraph(f"{_escape_xml(subtitle)}  |  Generated: {gen_time}", meta_style))

    usable_w = pagesize[0] - 22 * mm

    if summary_pairs:
        sum_rows = []
        chunk = []
        for label, val in summary_pairs:
            chunk.append(Paragraph(f"<b>{_escape_xml(label)}</b><br/>{_escape_xml(val)}", cell_style))
            if len(chunk) == 4:
                sum_rows.append(chunk)
                chunk = []
        if chunk:
            while len(chunk) < 4:
                chunk.append("")
            sum_rows.append(chunk)

        sum_tbl = Table(sum_rows, colWidths=[usable_w / 4.0] * 4)
        sum_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), BRICK_LIGHT),
                    ("BOX", (0, 0), (-1, -1), 0.75, BRICK_COLOR),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER_COLOR),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        elements.append(sum_tbl)
        elements.append(Spacer(1, 8))

    table_data = [[Paragraph(_escape_xml(h), header_cell_style) for h in headers]]
    for r in rows:
        table_data.append([Paragraph(_escape_xml(v), cell_style) for v in r])
    if totals_row:
        table_data.append([Paragraph(_escape_xml(v), tot_cell_style) for v in totals_row])

    if col_weights and len(col_weights) == len(headers):
        tot_w = sum(col_weights)
        col_widths = [usable_w * (w / tot_w) for w in col_weights]
    else:
        col_widths = [usable_w / max(len(headers), 1)] * len(headers)

    tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
    t_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER_COLOR),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    for idx in range(1, len(table_data)):
        if totals_row and idx == len(table_data) - 1:
            t_style.append(("BACKGROUND", (0, idx), (-1, idx), TOTAL_BG))
        elif idx % 2 == 0:
            t_style.append(("BACKGROUND", (0, idx), (-1, idx), ZEBRA_COLOR))

    tbl.setStyle(TableStyle(t_style))
    elements.append(tbl)

    doc.build(elements)
    buf.seek(0)
    return buf
