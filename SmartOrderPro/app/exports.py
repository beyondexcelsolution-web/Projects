import io
from datetime import datetime
from typing import List, Sequence, Any, Optional

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer


def build_excel_bytes(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    subtitle: str = "",
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title[:31] if title else "Export"

    header_fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=14, bold=True, color="1E3A5F")
    sub_font = Font(name="Calibri", size=10, italic=True, color="475569")
    zebra_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    total_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    start_row = 1
    ws.cell(1, 1, title).font = title_font
    ws.cell(2, 1, subtitle or f"Generated on {datetime.now().strftime('%d-%b-%Y %I:%M %p')}").font = sub_font
    start_row = 4

    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(start_row, c_idx, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin_border
    ws.row_dimensions[start_row].height = 24

    numeric_cols = set()
    for r_offset, row in enumerate(rows, start=1):
        r_idx = start_row + r_offset
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(r_idx, c_idx, val)
            cell.border = thin_border
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                numeric_cols.add(c_idx)
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
            if r_offset % 2 == 0:
                cell.fill = zebra_fill

    # Auto-sum numeric columns if rows exist (skip ID / Packing / % columns heuristically)
    if rows:
        tot_row = start_row + len(rows) + 1
        ws.cell(tot_row, 1, "TOTAL").font = Font(bold=True, color="1E3A5F")
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(tot_row, c_idx)
            cell.fill = total_fill
            cell.border = thin_border
            h_upper = str(headers[c_idx - 1]).upper()
            if (
                c_idx in numeric_cols
                and "ID" not in h_upper
                and "PACK" not in h_upper
                and "%" not in h_upper
                and "PCT" not in h_upper
            ):
                col_l = get_column_letter(c_idx)
                cell.value = f"=SUM({col_l}{start_row+1}:{col_l}{tot_row-1})"
                cell.font = Font(bold=True, color="1E3A5F")
                cell.alignment = Alignment(horizontal="right", vertical="center")

    # Auto-fit column widths
    for c_idx in range(1, len(headers) + 1):
        max_len = len(str(headers[c_idx - 1]))
        for row in rows:
            v = row[c_idx - 1] if c_idx - 1 < len(row) else ""
            max_len = max(max_len, len(str(v or "")))
        ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 4, 10), 42)

    ws.freeze_panes = f"A{start_row + 1}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_bytes(
    title: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    subtitle: str = "",
    landscape_mode: bool = True,
) -> bytes:
    buf = io.BytesIO()
    page_size = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=title,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "PdfTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=3,
    )
    sub_style = ParagraphStyle(
        "PdfSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    cell_style = ParagraphStyle(
        "PdfCell",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1E293B"),
    )
    header_cell_style = ParagraphStyle(
        "PdfHeaderCell",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )

    story = [
        Paragraph(title, title_style),
        Paragraph(
            subtitle or f"Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')} | Total Records: {len(rows)}",
            sub_style,
        ),
    ]

    if not rows:
        story.append(Paragraph("No records to display.", styles["Normal"]))
    else:
        avail_w = page_size[0] - 24 * mm
        num_cols = len(headers)

        # Heuristic proportional widths based on content lengths
        weights = []
        for idx, h in enumerate(headers):
            w = max(len(str(h)), 6)
            sample_max = max((len(str(r[idx] or "")) for r in rows[:50]), default=6)
            weights.append(min(max(w, sample_max * 0.85), 34))
        total_w = sum(weights) or 1
        col_widths = [avail_w * (w / total_w) for w in weights]

        table_data = [[Paragraph(str(h), header_cell_style) for h in headers]]
        for row in rows:
            table_data.append([Paragraph(str("" if v is None else v), cell_style) for v in row])

        tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(tbl)

    def _add_footer(canvas_obj, doc_obj):
        canvas_obj.saveState()
        canvas_obj.setFont("Helvetica", 8)
        canvas_obj.setFillColor(colors.HexColor("#64748B"))
        canvas_obj.drawString(
            12 * mm,
            8 * mm,
            f"Smart Order Decider & Dispatch System  |  {datetime.now().strftime('%d-%b-%Y %H:%M')}",
        )
        canvas_obj.drawRightString(page_size[0] - 12 * mm, 8 * mm, f"Page {doc_obj.page}")
        canvas_obj.restoreState()

    doc.build(story, onFirstPage=_add_footer, onLaterPages=_add_footer)
    return buf.getvalue()


def build_challan_pdf(dispatch_data: dict, party_label: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Dispatch Challan {dispatch_data['challan_no']}",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ChallanTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "ChallanMeta",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=14,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_style = ParagraphStyle("Cell", parent=styles["Normal"], fontSize=9, leading=11)
    hdr_style = ParagraphStyle(
        "Hdr", parent=styles["Normal"], fontSize=9.5, textColor=colors.white, fontName="Helvetica-Bold"
    )

    story = [
        Paragraph(f"DISPATCH CHALLAN — {dispatch_data['challan_no']}", title_style),
        Spacer(1, 4),
    ]

    meta_table = Table(
        [
            [
                Paragraph(f"<b>Party Code:</b> {party_label}", meta_style),
                Paragraph(f"<b>Dispatch Date:</b> {dispatch_data['dispatch_date']}", meta_style),
            ],
            [
                Paragraph(f"<b>Status:</b> {dispatch_data['status']}", meta_style),
                Paragraph(f"<b>Vehicle No:</b> {dispatch_data.get('vehicle_no') or '-'}", meta_style),
            ],
            [
                Paragraph(f"<b>Transporter:</b> {dispatch_data.get('transporter') or '-'}", meta_style),
                Paragraph(f"<b>LR No:</b> {dispatch_data.get('lr_no') or '-'}", meta_style),
            ],
            [
                Paragraph(f"<b>Driver:</b> {dispatch_data.get('driver_name') or '-'} ({dispatch_data.get('driver_phone') or '-'})", meta_style),
                Paragraph(f"<b>Remarks:</b> {dispatch_data.get('remarks') or '-'}", meta_style),
            ],
        ],
        colWidths=[90 * mm, 90 * mm],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#94A3B8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 10))

    items = dispatch_data.get("items", [])
    rows = [[
        Paragraph("#", hdr_style),
        Paragraph("ITEM NAME", hdr_style),
        Paragraph("DEPT", hdr_style),
        Paragraph("PACKING", hdr_style),
        Paragraph("DISPATCHED BOXES", hdr_style),
    ]]
    total_boxes = 0
    for idx, it in enumerate(items, start=1):
        q = int(it["qty"])
        total_boxes += q
        rows.append([
            Paragraph(str(idx), cell_style),
            Paragraph(it["item_name"], cell_style),
            Paragraph(it["dept"], cell_style),
            Paragraph(str(it["packing"]), cell_style),
            Paragraph(f"<b>{q}</b>", cell_style),
        ])
    rows.append([
        Paragraph("", cell_style),
        Paragraph("<b>TOTAL BOXES</b>", cell_style),
        Paragraph("", cell_style),
        Paragraph("", cell_style),
        Paragraph(f"<b>{total_boxes}</b>", cell_style),
    ])

    item_tbl = Table(rows, colWidths=[12 * mm, 88 * mm, 28 * mm, 24 * mm, 28 * mm], repeatRows=1)
    item_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DBEAFE")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(item_tbl)
    doc.build(story)
    return buf.getvalue()
