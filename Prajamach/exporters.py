"""
PDF and Excel (.xlsx) Export Generators for Prajamach ERP.
- Excel exports use openpyxl with professional Light Theme styling.
- PDF exports use ReportLab if installed, with a built-in pure-Python PDF 1.4 engine
  as a zero-dependency fallback so PDF downloads work out-of-the-box on any PC.
"""

import io
from datetime import datetime
from typing import List, Dict, Any, Optional, Sequence
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


# ---------------------------------------------------------------------------
# EXCEL EXPORT (openpyxl)
# ---------------------------------------------------------------------------

def build_excel_report(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    numeric_cols: Optional[Sequence[int]] = None,
    totals_row: Optional[Sequence[Any]] = None,
) -> io.BytesIO:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] if title else "Report"

    numeric_set = set(numeric_cols or [])

    # Clean Royal Blue Light Theme palette
    primary_fill = PatternFill("solid", fgColor="1E40AF")
    sub_fill = PatternFill("solid", fgColor="EFF6FF")
    header_fill = PatternFill("solid", fgColor="E2E8F0")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    total_fill = PatternFill("solid", fgColor="DBEAFE")

    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    col_count = max(1, len(headers))
    last_col = get_column_letter(col_count)

    # Title Banner
    ws.merge_cells(f"A1:{last_col}1")
    ws["A1"] = title
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    ws["A1"].fill = primary_fill
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    # Subtitle Banner
    ws.merge_cells(f"A2:{last_col}2")
    ws["A2"] = f"{subtitle}  |  Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}"
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="1E3A8A")
    ws["A2"].fill = sub_fill
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20

    # Blank spacer row 3
    ws.row_dimensions[3].height = 8

    # Table headers (row 4)
    header_row_idx = 4
    ws.row_dimensions[header_row_idx].height = 22
    for idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row_idx, column=idx, value=h)
        cell.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(
            horizontal="right" if (idx - 1) in numeric_set else "left",
            vertical="center",
        )

    # Data rows
    row_idx = header_row_idx + 1
    for r_i, row in enumerate(rows):
        ws.row_dimensions[row_idx].height = 19
        is_zebra = (r_i % 2 == 1)
        for c_i, val in enumerate(row, start=1):
            cell = ws.cell(row=row_idx, column=c_i, value=val)
            cell.font = Font(name="Calibri", size=10, color="1E293B")
            cell.border = border
            if is_zebra:
                cell.fill = zebra_fill
            if (c_i - 1) in numeric_set:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if isinstance(val, (int, float)):
                    cell.number_format = "#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")
        row_idx += 1

    # Totals row
    if totals_row:
        ws.row_dimensions[row_idx].height = 22
        for c_i, val in enumerate(totals_row, start=1):
            cell = ws.cell(row=row_idx, column=c_i, value=val)
            cell.font = Font(name="Calibri", size=10, bold=True, color="0F172A")
            cell.fill = total_fill
            cell.border = border
            if (c_i - 1) in numeric_set:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if isinstance(val, (int, float)):
                    cell.number_format = "#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-fit column widths
    for col_i in range(1, col_count + 1):
        max_len = len(str(headers[col_i - 1])) if col_i - 1 < len(headers) else 10
        for row in rows:
            if col_i - 1 < len(row) and row[col_i - 1] is not None:
                max_len = max(max_len, len(str(row[col_i - 1])))
        if totals_row and col_i - 1 < len(totals_row) and totals_row[col_i - 1] is not None:
            max_len = max(max_len, len(str(totals_row[col_i - 1])))
        ws.column_dimensions[get_column_letter(col_i)].width = min(max(max_len + 4, 12), 42)

    ws.freeze_panes = "A5"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


# ---------------------------------------------------------------------------
# PURE-PYTHON PDF 1.4 ENGINE (Zero external dependencies, crisp Light Theme)
# ---------------------------------------------------------------------------

def _pdf_escape(text: str) -> str:
    s = str(text if text is not None else "")
    # Replace non-ASCII rupee symbol safely for built-in Helvetica WinAnsiEncoding
    s = s.replace("\u20b9", "Rs.").replace("\u2013", "-").replace("\u2014", "-")
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _truncate(text: str, max_chars: int) -> str:
    s = str(text if text is not None else "").strip()
    if len(s) <= max_chars:
        return s
    return s[: max(1, max_chars - 2)] + ".."


class _SimplePDF:
    """Minimal, reliable multi-page PDF 1.4 document builder (Helvetica & Helvetica-Bold)."""

    def __init__(self, width: float = 595.28, height: float = 841.89):
        self.width = width
        self.height = height
        self.pages: List[List[str]] = []
        self.current: List[str] = []
        self.new_page()

    def new_page(self):
        self.current = []
        self.pages.append(self.current)

    def rect(self, x: float, y: float, w: float, h: float, fill_rgb=None, stroke_rgb=None, line_w: float = 0.6):
        cmds = ["q"]
        if fill_rgb:
            cmds.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
        if stroke_rgb:
            cmds.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
            cmds.append(f"{line_w:.2f} w")
        op = "B" if (fill_rgb and stroke_rgb) else ("f" if fill_rgb else "S")
        cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}")
        cmds.append("Q")
        self.current.append("\n".join(cmds))

    def line(self, x1: float, y1: float, x2: float, y2: float, rgb=(0.8, 0.84, 0.88), line_w: float = 0.6):
        self.current.append(
            f"q {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} RG {line_w:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S Q"
        )

    def text(self, x: float, y: float, txt: str, size: float = 9.0, bold: bool = False, rgb=(0.06, 0.09, 0.16), align: str = "left"):
        esc = _pdf_escape(txt)
        font = "/F2" if bold else "/F1"
        draw_x = x
        if align == "right":
            approx_w = len(str(txt)) * size * 0.50
            draw_x = x - approx_w
        elif align == "center":
            approx_w = len(str(txt)) * size * 0.50
            draw_x = x - (approx_w / 2.0)
        self.current.append(
            f"q {rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg BT {font} {size:.1f} Tf 1 0 0 1 {draw_x:.2f} {y:.2f} Tm ({esc}) Tj ET Q"
        )

    def to_bytes(self) -> io.BytesIO:
        # Build PDF objects
        objects: List[bytes] = []

        def add_obj(body: str) -> int:
            objects.append(body.encode("latin-1"))
            return len(objects)

        # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
        add_obj("")  # placeholder 1
        add_obj("")  # placeholder 2
        f1_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_id = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

        page_ids = []
        total_pages = len(self.pages)
        for idx, page_cmds in enumerate(self.pages, start=1):
            # Footer page number
            footer = f"Page {idx} of {total_pages}  |  Generated on {datetime.now().strftime('%d-%b-%Y %I:%M %p')}"
            page_cmds.append(
                f"q 0.45 0.50 0.58 rg BT /F1 7.5 Tf 1 0 0 1 32 18 Tm ({_pdf_escape(footer)}) Tj ET Q"
            )
            stream_data = "\n".join(page_cmds).encode("latin-1")
            content_id = add_obj(
                f"<< /Length {len(stream_data)} >>\nstream\n" + stream_data.decode("latin-1") + "\nendstream"
            )
            page_id = add_obj(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.width:.2f} {self.height:.2f}] "
                f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >> >> /Contents {content_id} 0 R >>"
            )
            page_ids.append(page_id)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")

        out = io.BytesIO()
        out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for i, obj in enumerate(objects, start=1):
            offsets.append(out.tell())
            out.write(f"{i} 0 obj\n".encode("latin-1"))
            out.write(obj)
            out.write(b"\nendobj\n")

        xref_pos = out.tell()
        out.write(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
        out.write(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            out.write(f"{off:010d} 00000 n \n".encode("latin-1"))

        out.write(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        out.seek(0)
        return out


def build_pdf_table_report(
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    col_weights: Optional[Sequence[float]] = None,
    numeric_cols: Optional[Sequence[int]] = None,
    totals_row: Optional[Sequence[Any]] = None,
    landscape: bool = True,
) -> io.BytesIO:
    """Generate a clean Light-Theme multi-page PDF report table."""
    w, h = (841.89, 595.28) if landscape else (595.28, 841.89)
    pdf = _SimplePDF(w, h)
    margin = 32.0
    usable_w = w - 2 * margin
    numeric_set = set(numeric_cols or [])

    weights = list(col_weights) if col_weights else [1.0] * len(headers)
    w_sum = sum(weights) or 1.0
    col_widths = [usable_w * (cw / w_sum) for cw in weights]

    def draw_header():
        # Top royal blue banner
        pdf.rect(margin, h - 78, usable_w, 46, fill_rgb=(0.12, 0.25, 0.68))
        pdf.text(margin + 12, h - 50, title, size=14, bold=True, rgb=(1, 1, 1))
        pdf.text(margin + 12, h - 67, subtitle, size=8.5, bold=False, rgb=(0.86, 0.92, 1.0))

        # Table header strip
        y_hdr = h - 104
        pdf.rect(margin, y_hdr, usable_w, 20, fill_rgb=(0.90, 0.93, 0.97), stroke_rgb=(0.80, 0.84, 0.89))
        cx = margin
        for idx, hdr in enumerate(headers):
            cw = col_widths[idx]
            max_ch = max(4, int(cw / 5.2))
            if idx in numeric_set:
                pdf.text(cx + cw - 5, y_hdr + 6.5, _truncate(hdr, max_ch), size=8.0, bold=True, align="right")
            else:
                pdf.text(cx + 5, y_hdr + 6.5, _truncate(hdr, max_ch), size=8.0, bold=True)
            cx += cw
        return y_hdr

    y = draw_header()
    row_h = 18.0

    for r_i, row in enumerate(rows):
        if y - row_h < 42:
            pdf.new_page()
            y = draw_header()
        y -= row_h
        bg = (0.975, 0.985, 0.995) if (r_i % 2 == 1) else (1.0, 1.0, 1.0)
        pdf.rect(margin, y, usable_w, row_h, fill_rgb=bg, stroke_rgb=(0.88, 0.90, 0.93), line_w=0.4)
        cx = margin
        for idx, val in enumerate(row):
            cw = col_widths[idx]
            max_ch = max(4, int(cw / 4.8))
            if isinstance(val, float):
                txt = f"{val:,.2f}"
            else:
                txt = str(val if val is not None else "")
            if idx in numeric_set:
                pdf.text(cx + cw - 5, y + 5.5, _truncate(txt, max_ch), size=7.8, align="right")
            else:
                pdf.text(cx + 5, y + 5.5, _truncate(txt, max_ch), size=7.8)
            cx += cw

    if totals_row:
        if y - (row_h + 2) < 42:
            pdf.new_page()
            y = draw_header()
        y -= (row_h + 2)
        pdf.rect(margin, y, usable_w, row_h + 2, fill_rgb=(0.86, 0.92, 1.0), stroke_rgb=(0.55, 0.70, 0.90), line_w=0.7)
        cx = margin
        for idx, val in enumerate(totals_row):
            cw = col_widths[idx]
            max_ch = max(4, int(cw / 4.8))
            txt = f"{val:,.2f}" if isinstance(val, float) else str(val if val is not None else "")
            if idx in numeric_set:
                pdf.text(cx + cw - 5, y + 6.0, _truncate(txt, max_ch), size=8.2, bold=True, align="right")
            else:
                pdf.text(cx + 5, y + 6.0, _truncate(txt, max_ch), size=8.2, bold=True)
            cx += cw

    return pdf.to_bytes()


def build_invoice_pdf(
    doc_type: str,
    company_name: str,
    branch: Dict[str, Any],
    bill: Dict[str, Any],
    party: Dict[str, Any],
    items: Sequence[Dict[str, Any]],
) -> io.BytesIO:
    """Generate a crisp A4 Portrait Tax Invoice / Purchase Bill PDF."""
    w, h = 595.28, 841.89
    pdf = _SimplePDF(w, h)
    m = 34.0
    uw = w - 2 * m

    # Top Header Banner
    pdf.rect(m, h - 98, uw, 64, fill_rgb=(0.12, 0.25, 0.68))
    pdf.text(m + 14, h - 55, company_name, size=16, bold=True, rgb=(1, 1, 1))
    pdf.text(m + 14, h - 71, f"{branch.get('name', '')}  |  {branch.get('address', '')} {branch.get('city', '')}", size=8.5, rgb=(0.88, 0.93, 1.0))
    pdf.text(m + 14, h - 85, f"Phone: {branch.get('phone', '-')}   |   GSTIN: {branch.get('gstin', '-')}", size=8.5, rgb=(0.88, 0.93, 1.0))
    pdf.text(m + uw - 14, h - 62, doc_type.upper(), size=13, bold=True, rgb=(1, 1, 1), align="right")
    pdf.text(m + uw - 14, h - 78, f"Bill No: {bill.get('bill_no', '')}", size=9.0, bold=True, rgb=(0.95, 0.97, 1.0), align="right")

    # Party & Bill Meta Boxes
    box_y = h - 186
    half = (uw - 12) / 2.0
    pdf.rect(m, box_y, half, 76, fill_rgb=(0.975, 0.985, 0.998), stroke_rgb=(0.82, 0.86, 0.91))
    party_label = "BILLED TO (CUSTOMER)" if "SALE" in doc_type.upper() else "SUPPLIER / VENDOR"
    pdf.text(m + 10, box_y + 60, party_label, size=8.0, bold=True, rgb=(0.12, 0.25, 0.68))
    pdf.text(m + 10, box_y + 46, _truncate(party.get("name", ""), 38), size=10.0, bold=True)
    pdf.text(m + 10, box_y + 32, _truncate(f"{party.get('address', '')} {party.get('city', '')}", 44), size=8.2)
    pdf.text(m + 10, box_y + 19, f"Phone: {party.get('phone', '-')}  |  GSTIN: {party.get('gstin', '-')}", size=8.0)

    rx = m + half + 12
    pdf.rect(rx, box_y, half, 76, fill_rgb=(0.975, 0.985, 0.998), stroke_rgb=(0.82, 0.86, 0.91))
    pdf.text(rx + 10, box_y + 60, "INVOICE DETAILS", size=8.0, bold=True, rgb=(0.12, 0.25, 0.68))
    pdf.text(rx + 10, box_y + 46, f"Bill No: {bill.get('bill_no', '')}", size=8.8, bold=True)
    pdf.text(rx + 10, box_y + 33, f"Date: {bill.get('bill_date', '')}", size=8.5)
    pdf.text(rx + 10, box_y + 20, f"Payment: {bill.get('payment_status', '')} ({bill.get('payment_mode', '')})", size=8.5)
    if bill.get("vendor_bill_no"):
        pdf.text(rx + 10, box_y + 8, f"Vendor Ref: {bill.get('vendor_bill_no')}", size=8.0)

    # Items Table Header
    y = box_y - 28
    cols = [("#", 26, False), ("Product / Item", 172, False), ("HSN", 52, False), ("Qty", 46, True), ("Rate", 66, True), ("GST%", 42, True), ("Tax", 56, True), ("Amount", 67.28, True)]
    pdf.rect(m, y, uw, 20, fill_rgb=(0.90, 0.93, 0.97), stroke_rgb=(0.78, 0.83, 0.89))
    cx = m
    for title_c, cw, is_num in cols:
        if is_num:
            pdf.text(cx + cw - 5, y + 6.5, title_c, size=8.0, bold=True, align="right")
        else:
            pdf.text(cx + 5, y + 6.5, title_c, size=8.0, bold=True)
        cx += cw

    row_h = 19.0
    for i, it in enumerate(items, start=1):
        if y - row_h < 155:
            pdf.new_page()
            y = h - 60
        y -= row_h
        bg = (0.985, 0.99, 0.998) if i % 2 == 0 else (1, 1, 1)
        pdf.rect(m, y, uw, row_h, fill_rgb=bg, stroke_rgb=(0.88, 0.90, 0.93), line_w=0.4)
        vals = [
            str(i),
            _truncate(it.get("product_name", ""), 34),
            str(it.get("hsn_code", "") or "-"),
            f"{float(it.get('quantity', 0)):g} {it.get('unit_name', '')}".strip(),
            f"{float(it.get('unit_price', 0)):,.2f}",
            f"{float(it.get('gst_rate', 0)):g}%",
            f"{float(it.get('tax_amount', 0)):,.2f}",
            f"{float(it.get('line_total', 0)):,.2f}",
        ]
        cx = m
        for (_, cw, is_num), val in zip(cols, vals):
            if is_num:
                pdf.text(cx + cw - 5, y + 6.0, val, size=8.0, align="right")
            else:
                pdf.text(cx + 5, y + 6.0, val, size=8.0)
            cx += cw

    # Totals Summary Box (Right aligned)
    y_sum = y - 16
    sum_w = 210.0
    sx = m + uw - sum_w
    summary_rows = [
        ("Subtotal", f"Rs. {float(bill.get('subtotal', 0)):,.2f}", False),
        ("GST / Tax", f"Rs. {float(bill.get('tax_amount', 0)):,.2f}", False),
        ("Discount", f"- Rs. {float(bill.get('discount', 0)):,.2f}", False),
        ("Grand Total", f"Rs. {float(bill.get('total_amount', 0)):,.2f}", True),
        ("Paid Amount", f"Rs. {float(bill.get('paid_amount', 0)):,.2f}", False),
        ("Balance Due", f"Rs. {max(0.0, float(bill.get('total_amount', 0)) - float(bill.get('paid_amount', 0))):,.2f}", True),
    ]
    for label, val, is_bold in summary_rows:
        y_sum -= 18
        bg = (0.88, 0.93, 1.0) if label == "Grand Total" else (0.98, 0.99, 1.0)
        pdf.rect(sx, y_sum, sum_w, 18, fill_rgb=bg, stroke_rgb=(0.82, 0.86, 0.91), line_w=0.5)
        pdf.text(sx + 8, y_sum + 5.5, label, size=8.5, bold=is_bold)
        pdf.text(sx + sum_w - 8, y_sum + 5.5, val, size=8.5, bold=is_bold, align="right")

    # Notes & Signatory Box on left
    if bill.get("notes"):
        pdf.text(m + 4, y - 30, "Notes:", size=8.5, bold=True)
        pdf.text(m + 4, y - 44, _truncate(bill.get("notes", ""), 56), size=8.2)

    pdf.line(m + uw - 160, 66, m + uw, 66, rgb=(0.45, 0.50, 0.58), line_w=0.8)
    pdf.text(m + uw - 80, 52, f"Authorized Signatory ({branch.get('code', '')})", size=8.0, bold=True, align="center")

    return pdf.to_bytes()


def build_payslip_pdf(
    company_name: str,
    branch: Dict[str, Any],
    employee: Dict[str, Any],
    slip: Dict[str, Any],
) -> io.BytesIO:
    """Generate a clean A4 Portrait Monthly Salary & Sales Incentive Payslip PDF."""
    w, h = 595.28, 841.89
    pdf = _SimplePDF(w, h)
    m = 36.0
    uw = w - 2 * m

    # Royal Blue Header
    pdf.rect(m, h - 98, uw, 64, fill_rgb=(0.12, 0.25, 0.68))
    pdf.text(m + 14, h - 55, company_name, size=16, bold=True, rgb=(1, 1, 1))
    pdf.text(m + 14, h - 71, f"{branch.get('name', '')} ({branch.get('code', '')})  |  {branch.get('city', '')}", size=8.5, rgb=(0.88, 0.93, 1.0))
    pdf.text(m + 14, h - 85, f"Phone: {branch.get('phone', '-')}", size=8.5, rgb=(0.88, 0.93, 1.0))
    pdf.text(m + uw - 14, h - 60, "SALARY PAYSLIP", size=14, bold=True, rgb=(1, 1, 1), align="right")
    pdf.text(m + uw - 14, h - 78, f"Month: {slip.get('pay_month', '')}  |  {slip.get('payslip_no', '')}", size=8.8, bold=True, rgb=(0.95, 0.97, 1.0), align="right")

    # Employee Details Box
    by = h - 186
    pdf.rect(m, by, uw, 74, fill_rgb=(0.975, 0.985, 0.998), stroke_rgb=(0.82, 0.86, 0.91))
    pdf.text(m + 12, by + 57, "EMPLOYEE DETAILS", size=8.0, bold=True, rgb=(0.12, 0.25, 0.68))
    pdf.text(m + 12, by + 42, f"Name: {employee.get('full_name', '')}  ({employee.get('emp_code', '')})", size=9.5, bold=True)
    pdf.text(m + 12, by + 27, f"Designation: {employee.get('designation', '')}   |   Branch: {branch.get('code', '')}", size=8.5)
    pdf.text(m + 12, by + 13, f"Phone: {employee.get('phone', '-')}   |   Company SIM: {employee.get('assigned_sim_number', '-') or '-'}", size=8.5)

    pdf.text(m + uw - 12, by + 42, f"Working Days: {slip.get('working_days', 26)}", size=8.5, align="right")
    pdf.text(m + uw - 12, by + 27, f"Present Days: {slip.get('present_days', 0)}   (Half Days: {slip.get('half_days', 0)})", size=8.5, bold=True, align="right")
    pdf.text(m + uw - 12, by + 13, f"Status: {slip.get('status', 'Generated')}", size=8.5, bold=True, rgb=(0.02, 0.58, 0.41), align="right")

    # Earnings & Deductions Table
    y = by - 28
    pdf.rect(m, y, uw, 22, fill_rgb=(0.90, 0.93, 0.97), stroke_rgb=(0.78, 0.83, 0.89))
    pdf.text(m + 12, y + 7, "EARNINGS / COMPONENT", size=8.5, bold=True)
    pdf.text(m + uw - 12, y + 7, "AMOUNT (Rs.)", size=8.5, bold=True, align="right")

    rows = [
        ("Monthly Base Salary", f"{float(slip.get('base_salary', 0)):,.2f}", False),
        (f"Earned Basic Salary ({slip.get('present_days', 0)}/{slip.get('working_days', 26)} days)", f"{float(slip.get('earned_salary', 0)):,.2f}", False),
        (f"Sales Achieved in {slip.get('pay_month', '')}: Rs. {float(slip.get('total_sales', 0)):,.2f}", "", False),
        (f"Sales Incentive Earned ({float(slip.get('incentive_percent', 0)):g}% of Sales)", f"+ {float(slip.get('incentive_amount', 0)):,.2f}", True),
        ("Approved Expense Reimbursement / Bonus", f"+ {float(slip.get('reimbursement', 0)):,.2f}", False),
        ("Deductions / Advance Recovery", f"- {float(slip.get('deductions', 0)):,.2f}", False),
    ]
    for label, val, is_bold in rows:
        y -= 24
        pdf.rect(m, y, uw, 24, fill_rgb=(1, 1, 1), stroke_rgb=(0.88, 0.90, 0.93), line_w=0.5)
        pdf.text(m + 12, y + 8, label, size=9.0, bold=is_bold)
        if val:
            pdf.text(m + uw - 12, y + 8, val, size=9.0, bold=is_bold, align="right")

    # Net Payable Highlight Box
    y -= 32
    pdf.rect(m, y, uw, 30, fill_rgb=(0.86, 0.92, 1.0), stroke_rgb=(0.12, 0.25, 0.68), line_w=1.0)
    pdf.text(m + 14, y + 10, "NET PAYABLE SALARY (INCLUDING SALES INCENTIVE)", size=10.0, bold=True, rgb=(0.12, 0.25, 0.68))
    pdf.text(m + uw - 14, y + 10, f"Rs. {float(slip.get('net_salary', 0)):,.2f}", size=12.0, bold=True, rgb=(0.12, 0.25, 0.68), align="right")

    # Signatures
    pdf.line(m, 95, m + 165, 95, rgb=(0.45, 0.50, 0.58), line_w=0.8)
    pdf.text(m + 82, 80, "Employee Signature", size=8.5, align="center")
    pdf.line(m + uw - 175, 95, m + uw, 95, rgb=(0.45, 0.50, 0.58), line_w=0.8)
    pdf.text(m + uw - 87, 80, f"Authorized Signatory ({company_name})", size=8.5, bold=True, align="center")

    return pdf.to_bytes()

