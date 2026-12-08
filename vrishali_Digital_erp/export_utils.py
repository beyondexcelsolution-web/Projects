import io
from datetime import datetime, date
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

from models import (
    Order, Customer, CustomerPayment, CreditWorkEntry, Quotation,
    Supplier, Purchase, StockItem, Expense, Employee, SalaryPayout,
    MachineCounterLog, AuditLog, User, CompanyProfile, MediaMaster
)
import services
from version import APP_DISPLAY_NAME


def _parse_id_set(ids_csv):
    if not ids_csv:
        return None
    out = set()
    for part in str(ids_csv).split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return out if out else None


def get_entity_export_dataset(entity: str, args: dict = None) -> tuple[str, list[str], list[list], str]:
    """
    Returns (report_title, headers, rows, subtitle) for any page/module in vrishali_Digital_erp.
    Supports optional `ids` comma-separated filter for selected-row export.
    """
    args = args or {}
    id_set = _parse_id_set(args.get("ids"))
    ref_id = args.get("ref_id")
    co = (args.get("company_id") or services.get_active_company_id() or "CASH").upper()

    if entity == "orders":
        q = Order.query.filter_by(company_id=co)
        if id_set:
            q = q.filter(Order.id.in_(id_set))
        else:
            st = args.get("status", "ALL")
            if st in ("PAID", "PARTIALLY_PAID", "UNPAID", "CANCELLED"):
                q = q.filter(Order.payment_status == st)
            df = args.get("date_from", "").strip()
            dt = args.get("date_to", "").strip()
            if df:
                q = q.filter(Order.order_date >= df)
            if dt:
                q = q.filter(Order.order_date <= dt + " 23:59:59")
        orders = q.order_by(Order.id.desc()).all()
        headers = ["Doc No", "Date", "Type", "Customer", "Job Name", "Taxable", "GST", "Grand Total", "Paid", "Due", "Status"]
        rows = [[
            o.job_number, o.order_date.strftime("%d-%b-%Y") if o.order_date else "",
            o.document_type or ("Tax Invoice" if o.company_id == "GST" else "Non-GST Invoice"),
            o.customer.name if o.customer else "", o.job_name or "-",
            f"{(o.taxable_amount or o.subtotal):,.2f}", f"{o.gst_amount:,.2f}",
            f"{o.grand_total:,.2f}", f"{o.advance_paid:,.2f}", f"{o.balance_amount:,.2f}",
            o.payment_status
        ] for o in orders]
        return f"Invoice History ({co} Book)", headers, rows, f"Total Records: {len(rows)}"

    if entity == "media":
        q = MediaMaster.query
        if id_set:
            q = q.filter(MediaMaster.id.in_(id_set))
        medias = q.order_by(MediaMaster.category.asc(), MediaMaster.name.asc()).all()
        headers = ["Category", "Name", "Rate", "Unit", "GST %", "HSN/SAC", "Status"]
        rows = [[
            m.category.upper(), m.name, f"{m.default_rate:,.2f}", m.unit,
            f"{m.gst_rate}%", m.hsn_sac or "-", "Active" if m.is_active else "Inactive"
        ] for m in medias]
        return "Media & Rate Master (Shared GST & Non-GST)", headers, rows, f"Total Media Items: {len(rows)}"

    if entity == "customers":
        q = Customer.query
        if id_set:
            q = q.filter(Customer.id.in_(id_set))
        custs = q.order_by(Customer.name.asc()).all()
        headers = ["Name", "Company", "Phone", "Email", "Group", "Custom Flex Rate", "GSTIN", "Pending Due", "Advance Credit"]
        rows = []
        for c in custs:
            s = services.get_customer_ledger_summary(c.id)
            rows.append([
                c.name, c.company_name or "-", c.phone, c.email or "-",
                c.group.name if c.group else "Standard",
                f"{c.custom_flex_rate:,.2f}" if c.custom_flex_rate else "-",
                c.gstin or "-", f"{s.get('total_pending', 0):,.2f}", f"{s.get('advance_balance', 0):,.2f}"
            ])
        return "Customers Directory & Balances", headers, rows, f"Total Customers: {len(rows)}"

    if entity == "customer_ledger" and ref_id:
        s = services.get_customer_ledger_summary(int(ref_id))
        c = s.get("customer")
        headers = ["Date", "Ref / Doc", "Particulars", "Debit (Billed)", "Credit (Paid)", "Running Balance"]
        rows = [[
            r["date"].strftime("%d-%b-%Y") if r.get("date") else "",
            r["ref"], r["particulars"],
            f"{r['debit']:,.2f}" if r["debit"] > 0 else "-",
            f"{r['credit']:,.2f}" if r["credit"] > 0 else "-",
            f"{r['running_balance']:,.2f} {'Dr' if r['running_balance'] >= 0 else 'Cr'}"
        ] for r in s.get("ledger_rows", [])]
        title = f"Customer Ledger - {c.name if c else ''}"
        sub = f"Pending Due: Rs.{s.get('total_pending', 0):,.2f} | Advance Credit: Rs.{s.get('advance_balance', 0):,.2f}"
        return title, headers, rows, sub

    if entity == "pending":
        q = Customer.query
        if id_set:
            q = q.filter(Customer.id.in_(id_set))
        headers = ["Customer", "Phone", "Opening Due", "Order Due", "Total Pending", "Advance Credit", "Net Balance"]
        rows = []
        for c in q.order_by(Customer.name.asc()).all():
            s = services.get_customer_ledger_summary(c.id)
            if s["total_pending"] > 0 or s["advance_balance"] > 0:
                rows.append([
                    c.name, c.phone,
                    f"{s['opening_remaining']:,.2f}", f"{s['order_due']:,.2f}",
                    f"{s['total_pending']:,.2f}", f"{s['advance_balance']:,.2f}",
                    f"{s['net_balance']:,.2f}"
                ])
        return "Pending Receivables & Advances", headers, rows, f"Total Accounts: {len(rows)}"

    if entity == "payments":
        q = CustomerPayment.query
        if id_set:
            q = q.filter(CustomerPayment.id.in_(id_set))
        pays = q.order_by(CustomerPayment.id.desc()).all()
        headers = ["Receipt No", "Date", "Customer", "Type", "Mode", "Ref", "Amount", "Applied", "Rem Advance"]
        rows = [[
            p.receipt_no, p.payment_date.strftime("%d-%b-%Y") if p.payment_date else "",
            p.customer.name if p.customer else "", p.payment_type, p.payment_mode,
            p.reference_no or "-", f"{p.amount:,.2f}", f"{p.applied_amount:,.2f}", f"{p.remaining_advance:,.2f}"
        ] for p in pays]
        return "Payment Receipts & Advance Deposits", headers, rows, f"Total Receipts: {len(rows)}"

    if entity == "credit_work":
        q = CreditWorkEntry.query
        if id_set:
            q = q.filter(CreditWorkEntry.id.in_(id_set))
        entries = q.order_by(CreditWorkEntry.work_date.desc(), CreditWorkEntry.id.desc()).all()
        headers = ["Date", "Customer", "Category", "Media / Item", "Description", "Size / Qty", "Rate", "Amount", "Status"]
        rows = [[
            e.work_date.strftime("%d-%b-%Y") if e.work_date else "",
            e.customer.name if e.customer else "", e.category.upper(),
            e.media_name, e.description or "-",
            f"{e.width}x{e.height} {e.unit} ({e.total_sqft} sqft) x{e.quantity}" if e.total_sqft > 0 else f"Qty {e.quantity}",
            f"{e.rate:,.2f}", f"{e.amount:,.2f}", e.status
        ] for e in entries]
        return "Credit Work Register", headers, rows, f"Total Entries: {len(rows)}"

    if entity == "quotations":
        q = Quotation.query
        if id_set:
            q = q.filter(Quotation.id.in_(id_set))
        quotes = q.order_by(Quotation.id.desc()).all()
        headers = ["Quote No", "Date", "Valid Until", "Customer", "Subtotal", "Discount", "GST Amt", "Estimated Total", "Status"]
        rows = [[
            qt.quote_number, qt.quote_date.strftime("%d-%b-%Y") if qt.quote_date else "",
            qt.valid_until.strftime("%d-%b-%Y") if qt.valid_until else "-",
            qt.customer.name if qt.customer else "", f"{qt.subtotal:,.2f}",
            f"{qt.discount:,.2f}", f"{qt.gst_amount:,.2f}", f"{qt.grand_total:,.2f}", qt.status
        ] for qt in quotes]
        return "Quotations & Estimates Register", headers, rows, f"Total Quotations: {len(rows)}"

    if entity == "suppliers":
        q = Supplier.query
        if id_set:
            q = q.filter(Supplier.id.in_(id_set))
        sups = q.order_by(Supplier.name.asc()).all()
        headers = ["Supplier Name", "Company", "Phone", "GSTIN", "Opening Payable", "Total Purchases", "Total Paid", "Balance Payable"]
        rows = []
        for s in sups:
            d = services.get_supplier_ledger(s.id)
            rows.append([
                s.name, s.company_name or "-", s.phone or "-", s.gstin or "-",
                f"{d['opening_payable']:,.2f}", f"{d['total_purchases']:,.2f}",
                f"{d['total_paid']:,.2f}", f"{d['payable_balance']:,.2f}"
            ])
        return "Suppliers & Payables Summary", headers, rows, f"Total Suppliers: {len(rows)}"

    if entity == "supplier_ledger" and ref_id:
        d = services.get_supplier_ledger(int(ref_id))
        s = d.get("supplier")
        headers = ["Date", "Ref", "Particulars", "Purchase (Cr)", "Paid (Dr)", "Running Payable"]
        rows = [[
            str(r["date"]), r["ref"], r["particulars"],
            f"{r['credit']:,.2f}" if r["credit"] > 0 else "-",
            f"{r['debit']:,.2f}" if r["debit"] > 0 else "-",
            f"{r['running_balance']:,.2f}"
        ] for r in d.get("rows", [])]
        return f"Supplier Ledger - {s.name if s else ''}", headers, rows, f"Net Payable: Rs.{d.get('payable_balance', 0):,.2f}"

    if entity == "stock":
        q = StockItem.query
        if id_set:
            q = q.filter(StockItem.id.in_(id_set))
        items = q.order_by(StockItem.name.asc()).all()
        headers = ["Item / Roll Name", "Category", "Unit", "Roll Gap (in)", "Live Balance", "Min Alert", "W.Avg Cost", "Valuation", "Status"]
        rows = []
        for it in items:
            m = services.get_stock_item_metrics(it)
            rows.append([
                it.name, it.category, it.unit, f"{it.roll_gap_inches}",
                f"{m['balance']:,.2f}", f"{it.min_stock:,.2f}",
                f"{m['weighted_avg_cost']:,.2f}", f"{m['valuation']:,.2f}",
                "LOW STOCK" if m["is_low"] else "OK"
            ])
        return "Stock & Roll Inventory Valuation", headers, rows, f"Total Stock Items: {len(rows)}"

    if entity == "expenses":
        q = Expense.query
        if id_set:
            q = q.filter(Expense.id.in_(id_set))
        exps = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
        headers = ["Date", "Category", "Description", "Payment Mode", "Ref No", "Amount (Rs)"]
        rows = [[
            ex.expense_date.strftime("%d-%b-%Y") if ex.expense_date else "",
            ex.category, ex.description or "-", ex.payment_mode, ex.reference_no or "-", f"{ex.amount:,.2f}"
        ] for ex in exps]
        tot = sum(ex.amount for ex in exps)
        return "Business Expenses Register", headers, rows, f"Total Expenses: Rs.{tot:,.2f} ({len(rows)} entries)"

    if entity == "reports":
        pnl = services.compute_operational_pnl(args.get("date_from") or None, args.get("date_to") or None)
        headers = ["Operational P&L Metric", "Amount (Rs)"]
        rows = [
            ["Total Active Orders", str(pnl["order_count"])],
            ["Net Sales (Excl. Tax)", f"{pnl['net_sales']:,.2f}"],
            ["(-) Consumed Roll / Media Cost", f"{pnl['consumed_media_cost']:,.2f}"],
            ["(-) Printing Cost (Per Sq.Ft)", f"{pnl['printing_cost']:,.2f}"],
            ["Gross Operational Profit", f"{pnl['gross_profit']:,.2f}"],
            ["(-) Operating Business Expenses", f"{pnl['total_expenses']:,.2f}"],
            ["(-) Non-Inventory Purchases", f"{pnl['non_inv_purchases']:,.2f}"],
            ["NET OPERATIONAL PROFIT / LOSS", f"{pnl['net_profit']:,.2f}"],
        ]
        for cat, amt in pnl["expense_breakdown"].items():
            rows.append([f"  Expense: {cat}", f"{amt:,.2f}"])
        return "Operational Profit & Loss Statement", headers, rows, f"Period: {args.get('date_from') or 'All'} to {args.get('date_to') or 'Today'}"

    if entity == "hr":
        q = Employee.query
        if id_set:
            q = q.filter(Employee.id.in_(id_set))
        emps = q.order_by(Employee.name.asc()).all()
        headers = ["Employee Name", "Role", "Phone", "Monthly Salary", "Status", "Joined Date"]
        rows = [[
            e.name, e.role, e.phone or "-", f"{e.monthly_salary:,.2f}",
            "Active" if e.is_active else "Inactive",
            e.joined_date.strftime("%d-%b-%Y") if e.joined_date else "-"
        ] for e in emps]
        return "HR Staff & Salary Directory", headers, rows, f"Total Staff: {len(rows)}"

    if entity == "machine_counter":
        q = MachineCounterLog.query
        if id_set:
            q = q.filter(MachineCounterLog.id.in_(id_set))
        logs = q.order_by(MachineCounterLog.id.desc()).all()
        headers = ["Date", "Machine", "Start Reading", "End Reading", "Actual Run", "Billed Clicks", "Wastage", "Notes"]
        rows = [[
            l.log_date.strftime("%d-%b-%Y") if l.log_date else "",
            l.machine_name, str(l.start_reading), str(l.end_reading),
            str(l.actual_run), str(l.billed_impressions), str(l.wastage_impressions), l.notes or "-"
        ] for l in logs]
        return "Machine Counter & Wastage Audit", headers, rows, f"Total Logs: {len(rows)}"

    if entity == "users":
        users = User.query.order_by(User.id.asc()).all()
        headers = ["Username", "Full Name", "Role", "Status", "Created"]
        rows = [[
            u.username, u.full_name, u.role, "Active" if u.is_active else "Disabled",
            u.created_at.strftime("%d-%b-%Y") if u.created_at else ""
        ] for u in users]
        return "Users & Role Access Control", headers, rows, f"Total Users: {len(rows)}"

    # Default / dashboard summary
    orders = Order.query.filter(Order.payment_status != "CANCELLED").order_by(Order.id.desc()).limit(50).all()
    headers = ["Job No", "Date", "Customer", "Grand Total", "Paid", "Balance", "Status"]
    rows = [[
        o.job_number, o.order_date.strftime("%d-%b-%Y") if o.order_date else "",
        o.customer.name if o.customer else "", f"{o.grand_total:,.2f}",
        f"{o.advance_paid:,.2f}", f"{o.balance_amount:,.2f}", o.payment_status
    ] for o in orders]
    return "Dashboard Operations Summary", headers, rows, f"Recent {len(rows)} Active Orders"


def build_excel_bytes(title: str, headers: list[str], rows: list[list], subtitle: str = "") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Report"

    profile = CompanyProfile.query.first()
    company_name = profile.company_name if profile else APP_DISPLAY_NAME

    # Title Row
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(headers)))
    c1 = ws.cell(row=1, column=1, value=f"{company_name} — {title}")
    c1.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    c1.fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    c1.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    # Subtitle Row
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max(1, len(headers)))
    c2 = ws.cell(row=2, column=1, value=f"{subtitle}   |   Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}")
    c2.font = Font(name="Calibri", size=10, italic=True, color="334155")
    c2.fill = PatternFill(start_color="EEF2FF", end_color="EEF2FF", fill_type="solid")
    ws.row_dimensions[2].height = 20

    # Header Row
    hdr_fill = PatternFill(start_color="DB2777", end_color="DB2777", fill_type="solid")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=h)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[4].height = 22

    # Data Rows
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    for r_idx, row in enumerate(rows, start=5):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = Font(name="Calibri", size=10, color="0F172A")
            cell.border = border
            if r_idx % 2 == 1:
                cell.fill = zebra_fill

    # Auto column widths
    for col_idx in range(1, len(headers) + 1):
        max_len = len(str(headers[col_idx - 1]))
        for r in rows[:200]:
            if col_idx - 1 < len(r):
                max_len = max(max_len, len(str(r[col_idx - 1])))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(42, max(12, max_len + 4))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf_bytes(title: str, headers: list[str], rows: list[list], subtitle: str = "") -> bytes:
    buf = io.BytesIO()
    page_size = landscape(A4) if len(headers) >= 7 else A4
    doc = SimpleDocTemplate(
        buf, pagesize=page_size,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm
    )

    profile = CompanyProfile.query.first()
    company_name = profile.company_name if profile else APP_DISPLAY_NAME

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ERPTitle", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#1E1B4B"), spaceAfter=2)
    sub_style = ParagraphStyle("ERPSub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#475569"), spaceAfter=10)
    cell_style = ParagraphStyle("ERPCell", parent=styles["Normal"], fontSize=7.8, leading=10, textColor=colors.HexColor("#0F172A"))
    hdr_style = ParagraphStyle("ERPHdr", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.white, fontName="Helvetica-Bold")

    elements = [
        Paragraph(f"<b>{company_name}</b> — {title}", title_style),
        Paragraph(f"{subtitle} &nbsp;&nbsp;|&nbsp;&nbsp; Exported: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}", sub_style),
    ]

    table_data = [[Paragraph(str(h), hdr_style) for h in headers]]
    if rows:
        for r in rows:
            table_data.append([Paragraph(str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), cell_style) for v in r])
    else:
        table_data.append([Paragraph("No records found.", cell_style)] + [""] * (len(headers) - 1))

    avail_width = page_size[0] - (24 * mm)
    col_w = avail_width / max(1, len(headers))

    tbl = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(tbl)
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph(f"Generated by {APP_DISPLAY_NAME} — Offline Desktop Printing ERP", sub_style))

    doc.build(elements)
    return buf.getvalue()
