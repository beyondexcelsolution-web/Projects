import io
from datetime import datetime, date
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image


def _make_pdf_banner(kind: str, max_w_mm: float, max_h_mm: float, light_wash: float = 0.0):
    """Returns a proportional ReportLab Image for brand header/footer banners (full color by default for PDF sharing)."""
    try:
        path = services.get_brand_banner_path(kind)
        if not path:
            return None
        source = path
        if light_wash and light_wash > 0:
            try:
                from PIL import Image as PILImage
                with PILImage.open(path) as im:
                    rgb = im.convert("RGB")
                    white_bg = PILImage.new("RGB", rgb.size, (255, 255, 255))
                    blended = PILImage.blend(rgb, white_bg, min(0.75, max(0.0, float(light_wash))))
                    img_buf = io.BytesIO()
                    blended.save(img_buf, format="JPEG", quality=85, optimize=True)
                    img_buf.seek(0)
                    source = img_buf
            except Exception:
                source = path

        ir = ImageReader(source)
        iw, ih = ir.getSize()
        if iw <= 0 or ih <= 0:
            return None
        w_pt = max_w_mm * mm
        h_pt = w_pt * (float(ih) / float(iw))
        max_h_pt = max_h_mm * mm
        if h_pt > max_h_pt:
            scale = max_h_pt / h_pt
            h_pt = max_h_pt
            w_pt = w_pt * scale
        if hasattr(source, "seek"):
            source.seek(0)
        img = Image(source, width=w_pt, height=h_pt)
        img.hAlign = "LEFT" if kind == "header" else "CENTER"
        return img
    except Exception:
        return None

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
        headers = ["Doc No", "Date", "Type", "Customer (CA Name)", "Job Name", "Taxable", "GST", "Grand Total", "Paid", "Due", "Status"]
        rows = [[
            o.job_number, o.order_date.strftime("%d-%b-%Y") if o.order_date else "",
            o.document_type or ("Tax Invoice" if o.company_id == "GST" else "Non-GST Invoice"),
            services.get_order_customer_display(o, for_ca=True)["name"], o.job_name or "-",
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
        headers = ["Date", "Customer", "Category", "Media / Item", "Description", "Size", "Qty", "Rate", "Design", "Amount", "Paid (Bill)", "Status"]
        rows = []
        tot_design = 0.0
        tot_amount = 0.0
        tot_paid = 0.0
        unbilled_tot = 0.0
        cust_ids_seen = set()
        for e in entries:
            if e.customer_id:
                cust_ids_seen.add(e.customer_id)
            des_v = float(e.design_charge or 0.0)
            amt_v = float(e.amount or 0.0)
            paid_v = float(e.billed_order.advance_paid or 0.0) if (e.status == "BILLED" and e.billed_order) else 0.0
            tot_design += des_v
            tot_amount += amt_v
            tot_paid += paid_v
            if e.status != "BILLED":
                unbilled_tot += amt_v
            status_lbl = f"BILLED ({e.billed_order.job_number})" if (e.status == "BILLED" and e.billed_order) else (e.status or "UNBILLED")
            size_val = f"{e.width}x{e.height} {e.unit} ({e.total_sqft} sqft)" if (e.total_sqft or 0) > 0 else (e.size_text or "-")
            rows.append([
                e.work_date.strftime("%d-%b-%Y") if e.work_date else "",
                e.customer.name if e.customer else "", e.category.upper(),
                e.media_name, e.description or "-",
                size_val, str(e.quantity or 1),
                f"{e.rate:,.2f}", f"{des_v:,.2f}", f"{amt_v:,.2f}",
                f"{paid_v:,.2f}", status_lbl
            ])
        if entries:
            rows.append([
                "TOTAL", f"{len(entries)} Entries", "", "", "", "", "", "",
                f"{tot_design:,.2f}", f"{tot_amount:,.2f}", f"{tot_paid:,.2f}",
                f"Pending: {unbilled_tot:,.2f}"
            ])
        sub_parts = [
            f"Total Entries: {len(entries)}",
            f"Total Amount: Rs. {tot_amount:,.2f}",
            f"Design: Rs. {tot_design:,.2f}",
            f"Unbilled Pending: Rs. {unbilled_tot:,.2f}",
            f"Paid (Billed): Rs. {tot_paid:,.2f}",
        ]
        if len(cust_ids_seen) == 1:
            only_cid = next(iter(cust_ids_seen))
            csum = services.get_customer_ledger_summary(only_cid)
            if csum:
                sub_parts.append(f"Account Pending Due: Rs. {csum.get('total_pending', 0):,.2f}")
                if csum.get('advance_balance', 0) > 0:
                    sub_parts.append(f"Advance Credit: Rs. {csum.get('advance_balance', 0):,.2f}")
        return "Credit Work Register", headers, rows, " | ".join(sub_parts)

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

    if entity == "purchases":
        q = Purchase.query.filter_by(company_id=co)
        if id_set:
            q = q.filter(Purchase.id.in_(id_set))
        purs = q.order_by(Purchase.id.desc()).all()
        headers = ["Pur No", "Date", "Supplier", "Bill Ref", "Items", "Stock Added", "Taxable", "GST", "Grand Total", "Paid", "Due"]
        rows = [[
            p.purchase_no, p.purchase_date.strftime("%d-%b-%Y") if p.purchase_date else "",
            p.supplier.name if p.supplier else "-", p.bill_ref or "-", p.description or "-",
            f"{p.stock_qty or 0:,.2f}", f"{p.subtotal or 0:,.2f}", f"{p.gst_amount or 0:,.2f}",
            f"{p.grand_total or 0:,.2f}", f"{p.paid_amount or 0:,.2f}", f"{p.due_amount or 0:,.2f}"
        ] for p in purs]
        return f"Purchase Entries ({co} Book)", headers, rows, f"Total Purchases: {len(rows)}"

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

    if entity in ("gst_sales", "gst_purchases"):
        gst_reg = services.compute_gst_registers(args.get("date_from") or None, args.get("date_to") or None)
        is_sales = entity == "gst_sales"
        reg_rows = gst_reg["sales_register"] if is_sales else gst_reg["purchase_register"]
        headers = services.GST_REGISTER_HEADERS
        rows = [[
            r["invoice_no"], r["customer_name"], r["gstin"], r["hsn"],
            f"{r['quantity']:g}", f"{r['rate']:,.2f}", r["invoice_date"],
            f"{r['invoice_value']:,.2f}", f"{r['tax_rate']:g}%", f"{r['taxable_value']:,.2f}",
            f"{r['igst']:,.2f}", f"{r['central_tax']:,.2f}", f"{r['state_tax']:,.2f}",
            f"{r['cess']:,.2f}", r["state_of_supply"]
        ] for r in reg_rows]
        title = "GST Sales Register (Output Tax)" if is_sales else "GST Purchase Register (Input ITC)"
        period = f"Period: {args.get('date_from') or 'All'} to {args.get('date_to') or 'Today'}"
        return title, headers, rows, f"{period} | Total Bills: {len(rows)}"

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
    hdr_style = ParagraphStyle("ERPHdr", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#0F172A"), fontName="Helvetica-Bold")

    elements = []
    if profile is None or getattr(profile, "show_brand_banner", True):
        hdr_banner = _make_pdf_banner("header", 180 if len(headers) < 7 else 255, 34, light_wash=0.0)
        if hdr_banner is not None:
            elements.append(hdr_banner)
            elements.append(Spacer(1, 3 * mm))
    elements.extend([
        Paragraph(f"<b>{company_name}</b> — {title}", title_style),
        Paragraph(f"{subtitle} &nbsp;&nbsp;|&nbsp;&nbsp; Exported: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}", sub_style),
    ])

    table_data = [[Paragraph(str(h), hdr_style) for h in headers]]
    total_row_idx = None
    if rows:
        for r_idx, r in enumerate(rows, start=1):
            is_tot = len(r) > 0 and str(r[0]).strip().upper() == "TOTAL"
            if is_tot:
                total_row_idx = r_idx
            st = hdr_style if is_tot else cell_style
            table_data.append([Paragraph(str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), st) for v in r])
    else:
        table_data.append([Paragraph("No records found.", cell_style)] + [""] * (len(headers) - 1))

    avail_width = page_size[0] - (24 * mm)
    col_w = avail_width / max(1, len(headers))

    tbl_styles = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#94A3B8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if total_row_idx is not None:
        tbl_styles.append(("BACKGROUND", (0, total_row_idx), (-1, total_row_idx), colors.HexColor("#EEF2FF")))
        tbl_styles.append(("LINEABOVE", (0, total_row_idx), (-1, total_row_idx), 1.0, colors.HexColor("#6366F1")))

    tbl = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    tbl.setStyle(TableStyle(tbl_styles))
    elements.append(tbl)
    elements.append(Spacer(1, 6 * mm))
    elements.append(Paragraph(f"Generated by {APP_DISPLAY_NAME} — Offline Desktop Printing ERP", sub_style))

    doc.build(elements)
    return buf.getvalue()


def _esc_pdf(val) -> str:
    return str(val if val is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_order_invoice_pdf_bytes(order, company=None, book=None, net_only: bool = False) -> bytes:
    """Builds a clean, ink-saving light A4 Invoice PDF with optional Net Price Only mode."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("InvTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0F172A"), spaceAfter=2)
    meta_s = ParagraphStyle("InvMeta", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#334155"))
    cell_s = ParagraphStyle("InvCell", parent=styles["Normal"], fontSize=8, leading=10.5, textColor=colors.HexColor("#0F172A"))
    hdr_s = ParagraphStyle("InvHdr", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#0F172A"), fontName="Helvetica-Bold")
    right_s = ParagraphStyle("InvRight", parent=styles["Normal"], fontSize=8, leading=10.5, alignment=2, textColor=colors.HexColor("#0F172A"))

    comp_name = (book or {}).get("name") or (company.company_name if company else APP_DISPLAY_NAME)
    comp_addr = (book or {}).get("address") or (company.address if company else "")
    comp_phone = (book or {}).get("phone") or (company.phone if company else "")
    comp_gstin = (book or {}).get("gstin") or (company.gstin if company else "")
    is_gst_inv = (order.company_id == "GST" or (order.gst_amount or 0) > 0)
    non_gst_lbl = (company.non_gst_heading if company and getattr(company, "non_gst_heading", None) else "ESTIMATE")
    doc_label = "TAX INVOICE" if is_gst_inv else non_gst_lbl

    buyer = services.get_order_customer_display(order, for_ca=False)
    cust_name = buyer["name"] or "Walk-in Customer"
    cust_phone = buyer["phone"] or ""
    cust_addr = buyer["address"] or ""
    cust_gst = buyer["gstin"] or ""

    show_banner = (company is None) or getattr(company, "show_brand_banner", True)
    hdr_img = _make_pdf_banner("header", 186, 44) if show_banner else None
    meta_right_txt = (
        f"<font size=8.5 color='#334155'>Date: <b>{order.order_date.strftime('%d-%b-%Y') if order.order_date else ''}</b>"
        + (f" &nbsp;|&nbsp; Due: <b>{order.due_date.strftime('%d-%b-%Y')}</b>" if (not is_gst_inv and order.due_date) else "")
        + (f"<br/>Job: <b>{_esc_pdf(order.job_name)}</b>" if order.job_name else "")
        + f" &nbsp;|&nbsp; Status: <b>{_esc_pdf(order.payment_status)}</b></font>"
    )
    if hdr_img:
        inv_meta_strip = Table([[
            Paragraph(
                f"<font size=9.5 color='#0F172A'><b>{_esc_pdf(doc_label)}</b></font> &nbsp; "
                f"<font size=10.5 color='#3730A3'><b>{_esc_pdf(order.job_number)}</b></font>"
                + (f"<br/><font size=8 color='#475569'>GSTIN: <b>{_esc_pdf(comp_gstin)}</b></font>" if comp_gstin else ""),
                meta_s
            ),
            Paragraph(meta_right_txt, ParagraphStyle("HdrRight", parent=meta_s, alignment=2))
        ]], colWidths=[100 * mm, 86 * mm])
        inv_meta_strip.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        header_tbl = [hdr_img, Spacer(1, 2.5 * mm), inv_meta_strip]
    else:
        ht = Table([[
            Paragraph(
                f"<b>{_esc_pdf(comp_name)}</b><br/>"
                f"<font size=8 color='#475569'>{_esc_pdf(comp_addr)}<br/>"
                f"Phone: {_esc_pdf(comp_phone)}"
                + (f" | GSTIN: {_esc_pdf(comp_gstin)}" if comp_gstin else "")
                + "</font>",
                title_s
            ),
            Paragraph(
                f"<b>{_esc_pdf(doc_label)}</b><br/>"
                f"<font size=10 color='#4338CA'><b>{_esc_pdf(order.job_number)}</b></font><br/>"
                + meta_right_txt,
                ParagraphStyle("HdrRight", parent=meta_s, alignment=2)
            )
        ]], colWidths=[116 * mm, 70 * mm])
        ht.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#CBD5E1")),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ]))
        header_tbl = [ht]

    bill_to = Table([[
        Paragraph(
            f"<font size=7.5 color='#64748B'><b>BILLED TO:</b></font><br/>"
            f"<b>{_esc_pdf(cust_name)}</b><br/>"
            + (f"{_esc_pdf(cust_addr)}<br/>" if cust_addr else "")
            + f"Phone: {_esc_pdf(cust_phone)}"
            + (f" &nbsp;|&nbsp; GSTIN: <b>{_esc_pdf(cust_gst)}</b>" if cust_gst else ""),
            meta_s
        ),
        Paragraph(
            f"<font size=7.5 color='#64748B'><b>PAYMENT SUMMARY:</b></font><br/>"
            f"Grand Total: <b>Rs.{order.grand_total:,.2f}</b><br/>"
            f"Paid: <font color='#047857'><b>Rs.{order.advance_paid:,.2f}</b></font><br/>"
            f"Balance Due: <font color='#BE123C'><b>Rs.{order.balance_amount:,.2f}</b></font>",
            ParagraphStyle("PayRight", parent=meta_s, alignment=2)
        )
    ]], colWidths=[110 * mm, 76 * mm])
    bill_to.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    if net_only:
        rows = [[
            Paragraph("#", hdr_s),
            Paragraph("Description &amp; Size", hdr_s),
            Paragraph("Qty", hdr_s),
            Paragraph("Amount (Rs.)", hdr_s),
        ]]
        idx = 1
        for f in order.flex_items:
            desc = f"<b>{_esc_pdf(f.media_name)}</b>"
            if f.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(f.job_name)}</font>"
            desc += f"<br/><font size=7.5 color='#334155'>Size: {f.width:g} x {f.height:g} {_esc_pdf(f.unit)} ({f.total_sqft:g} sqft)</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(f.quantity), cell_s),
                Paragraph(f"<b>{f.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1
        for d in order.digital_items:
            desc = f"<b>{_esc_pdf(d.media_name)}</b>"
            if d.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(d.job_name)}</font>"
            desc += f"<br/><font size=7 color='#334155'>{_esc_pdf(d.paper_size)} | {_esc_pdf(d.print_side).title()} Side</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(d.quantity), cell_s),
                Paragraph(f"<b>{d.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1
        for o in order.offset_items:
            desc = f"<b>{_esc_pdf(o.item_name)}</b>"
            if o.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(o.job_name)}</font>"
            desc += f"<br/><font size=7 color='#334155'>{_esc_pdf(o.paper_gsm)} | {_esc_pdf(o.size)}</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(f"{o.quantity} pcs", cell_s),
                Paragraph(f"<b>{o.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1
        for oth in order.other_items:
            has_dims = ((getattr(oth, "width", 0) or 0) > 0 and (getattr(oth, "height", 0) or 0) > 0)
            desc = f"<b>{_esc_pdf(oth.item_name)}</b>"
            if oth.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(oth.job_name)}</font>"
            if has_dims:
                desc += f"<br/><font size=7.5 color='#334155'>Size: {oth.width:g} x {oth.height:g} {_esc_pdf(oth.unit or 'ft')} ({(oth.total_sqft or 0):g} sqft)</font>"
            elif oth.specification:
                desc += f"<br/><font size=7.5 color='#334155'>{_esc_pdf(oth.specification)}</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(oth.quantity), cell_s),
                Paragraph(f"<b>{oth.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1
        col_widths = [10 * mm, 126 * mm, 20 * mm, 30 * mm]
    else:
        rows = [[
            Paragraph("#", hdr_s),
            Paragraph("Description &amp; Size", hdr_s),
            Paragraph("Qty", hdr_s),
            Paragraph("Rate", hdr_s),
            Paragraph("Design", hdr_s),
            Paragraph("Extra", hdr_s),
            Paragraph("Amount (Rs.)", hdr_s),
        ]]
        idx = 1
        for f in order.flex_items:
            extras = (f.rivet_charges or 0) + (f.framing_charges or 0) + (f.other_charges or 0)
            desc = f"<b>{_esc_pdf(f.media_name)}</b>"
            if f.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(f.job_name)}</font>"
            desc += f"<br/><font size=7 color='#334155'>{f.width:g} x {f.height:g} {_esc_pdf(f.unit)} ({f.total_sqft:g} sqft)</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(f.quantity), cell_s),
                Paragraph(f"{f.rate_per_sqft:,.2f}", right_s),
                Paragraph(f"{(f.design_charges or 0):,.2f}", right_s),
                Paragraph(f"{extras:,.2f}", right_s),
                Paragraph(f"<b>{f.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1

        for d in order.digital_items:
            desc = f"<b>{_esc_pdf(d.media_name)}</b>"
            if d.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(d.job_name)}</font>"
            desc += f"<br/><font size=7 color='#334155'>{_esc_pdf(d.paper_size)} | {_esc_pdf(d.print_side).title()} Side</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(d.quantity), cell_s),
                Paragraph(f"{d.rate_per_unit:,.2f}", right_s),
                Paragraph(f"{(d.design_charges or 0):,.2f}", right_s),
                Paragraph("-", right_s),
                Paragraph(f"<b>{d.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1

        for o in order.offset_items:
            desc = f"<b>{_esc_pdf(o.item_name)}</b>"
            if o.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(o.job_name)}</font>"
            desc += f"<br/><font size=7 color='#334155'>{_esc_pdf(o.paper_gsm)} | {_esc_pdf(o.size)}</font>"
            off_rate = (o.rate_per_unit or 0) if (getattr(o, "rate_per_unit", 0) or 0) > 0 else max(0.0, (o.total_amount or 0) - (o.design_charges or 0))
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(f"{o.quantity} pcs", cell_s),
                Paragraph(f"{off_rate:,.2f}" if off_rate > 0 else "Bulk", right_s),
                Paragraph(f"{(o.design_charges or 0):,.2f}", right_s),
                Paragraph("-", right_s),
                Paragraph(f"<b>{o.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1

        for oth in order.other_items:
            has_dims = ((getattr(oth, "width", 0) or 0) > 0 and (getattr(oth, "height", 0) or 0) > 0)
            desc = f"<b>{_esc_pdf(oth.item_name)}</b>"
            if oth.job_name:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(oth.job_name)}</font>"
            if has_dims:
                desc += f"<br/><font size=7 color='#334155'>Size: {oth.width:g} x {oth.height:g} {_esc_pdf(oth.unit or 'ft')} ({(oth.total_sqft or 0):g} sqft)</font>"
            elif oth.specification:
                desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(oth.specification)}</font>"
            rows.append([
                Paragraph(str(idx), cell_s),
                Paragraph(desc, cell_s),
                Paragraph(str(oth.quantity), cell_s),
                Paragraph(f"{oth.rate_per_unit:,.2f}", right_s),
                Paragraph(f"{(oth.design_charges or 0):,.2f}", right_s),
                Paragraph(f"-{oth.discount:,.2f}" if (getattr(oth, "discount", 0) or 0) > 0 else "-", right_s),
                Paragraph(f"<b>{oth.total_amount:,.2f}</b>", right_s),
            ])
            idx += 1
        col_widths = [9 * mm, 76 * mm, 16 * mm, 21 * mm, 21 * mm, 18 * mm, 25 * mm]

    items_tbl = Table(rows, colWidths=col_widths, repeatRows=1)
    items_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#94A3B8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFA")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    summary_rows = [["Subtotal:", f"Rs. {order.subtotal:,.2f}"]]
    if (order.bill_design_charges or 0) > 0:
        summary_rows.append(["Bill Design Charges:", f"Rs. {order.bill_design_charges:,.2f}"])
    if (order.discount or 0) > 0:
        summary_rows.append(["Discount:", f"- Rs. {order.discount:,.2f}"])
    if (order.gst_amount or 0) > 0:
        summary_rows.append([f"GST ({order.gst_percent}%):", f"Rs. {order.gst_amount:,.2f}"])
    ro_val = float(getattr(order, "round_off", 0) or 0)
    if abs(ro_val) >= 0.005:
        summary_rows.append(["Round Off:", f"{'+' if ro_val > 0 else '-'} Rs. {abs(ro_val):,.2f}"])
    summary_rows.append(["Grand Total:", f"Rs. {order.grand_total:,.2f}"])
    summary_rows.append(["Paid:", f"Rs. {order.advance_paid:,.2f}"])
    summary_rows.append(["Balance Due:", f"Rs. {order.balance_amount:,.2f}"])

    sum_tbl = Table(summary_rows, colWidths=[45 * mm, 35 * mm], hAlign="RIGHT")
    sum_tbl.setStyle(TableStyle([
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, -3), (-1, -3), "Helvetica-Bold"),
        ("LINEABOVE", (0, -3), (-1, -3), 1.0, colors.HexColor("#0F172A")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    upi_line = f"UPI ID: {_esc_pdf(company.upi_id)}" if company and company.upi_id else ""
    terms_html = _esc_pdf((company.terms or "") if company else "").replace("\n", "<br/>")
    ftr_img = _make_pdf_banner("footer", 186, 42) if show_banner else None
    elements = [
        *header_tbl,
        Spacer(1, 3.5 * mm),
        bill_to,
        Spacer(1, 5 * mm),
        items_tbl,
        Spacer(1, 5 * mm),
        sum_tbl,
        Spacer(1, 5 * mm),
        Paragraph(f"<font size=8 color='#475569'>{upi_line}" + ("<br/>" if upi_line and terms_html else "") + f"{terms_html}</font>", meta_s),
    ]
    if ftr_img:
        elements.extend([Spacer(1, 4 * mm), ftr_img])
    doc.build(elements)
    return buf.getvalue()


def build_quotation_pdf_bytes(qt, company=None) -> bytes:
    """Builds a clean A4 Quotation / Estimate PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("QtTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0F172A"), spaceAfter=2)
    meta_s = ParagraphStyle("QtMeta", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#334155"))
    cell_s = ParagraphStyle("QtCell", parent=styles["Normal"], fontSize=8, leading=10.5, textColor=colors.HexColor("#0F172A"))
    hdr_s = ParagraphStyle("QtHdr", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.HexColor("#0F172A"), fontName="Helvetica-Bold")
    right_s = ParagraphStyle("QtRight", parent=styles["Normal"], fontSize=8, leading=10.5, alignment=2, textColor=colors.HexColor("#0F172A"))

    comp_name = company.company_name if company else APP_DISPLAY_NAME
    heading = (company.quote_heading if company and company.quote_heading else "QUOTATION / ESTIMATE")
    cust_name = qt.customer.name if qt.customer else "Customer"
    cust_company = qt.customer.company_name if qt.customer and qt.customer.company_name else ""
    cust_addr = qt.customer.address if qt.customer and qt.customer.address else ""
    cust_phone = qt.customer.phone if qt.customer else ""
    cust_gst = qt.customer.gstin if qt.customer and qt.customer.gstin else ""

    show_banner = (company is None) or getattr(company, "show_brand_banner", True)
    q_hdr_img = _make_pdf_banner("header", 186, 44) if show_banner else None
    comp_gst = (company.gstin if company and company.gstin else "")
    q_meta_right = (
        f"<font size=8.5 color='#334155'>Date: <b>{qt.quote_date.strftime('%d-%b-%Y') if qt.quote_date else ''}</b>"
        + f" &nbsp;|&nbsp; Valid Until: <b>{qt.valid_until.strftime('%d-%b-%Y') if qt.valid_until else '-'}</b>"
        + (f"<br/>Job: <b>{_esc_pdf(qt.job_name)}</b>" if qt.job_name else "")
        + "</font>"
    )
    if q_hdr_img:
        qt_meta_strip = Table([[
            Paragraph(
                f"<font size=9.5 color='#0F172A'><b>{_esc_pdf(heading)}</b></font> &nbsp; "
                f"<font size=10.5 color='#3730A3'><b>{_esc_pdf(qt.quote_number)}</b></font>"
                + (f"<br/><font size=8 color='#475569'>GSTIN: <b>{_esc_pdf(comp_gst)}</b></font>" if comp_gst else ""),
                meta_s
            ),
            Paragraph(q_meta_right, ParagraphStyle("QtHdrRight", parent=meta_s, alignment=2))
        ]], colWidths=[96 * mm, 90 * mm])
        qt_meta_strip.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        q_header_blocks = [q_hdr_img, Spacer(1, 2.5 * mm), qt_meta_strip]
    else:
        ht_q = Table([[
            Paragraph(
                f"<b>{_esc_pdf(comp_name)}</b><br/>"
                f"<font size=8 color='#475569'>{_esc_pdf(company.address if company else '')}<br/>"
                f"Phone: {_esc_pdf(company.phone if company else '')}</font>",
                title_s
            ),
            Paragraph(
                f"<b>{_esc_pdf(heading)}</b><br/>"
                f"<font size=10 color='#3730A3'><b>{_esc_pdf(qt.quote_number)}</b></font><br/>"
                + q_meta_right,
                ParagraphStyle("QtHdrRight", parent=meta_s, alignment=2)
            )
        ]], colWidths=[116 * mm, 70 * mm])
        ht_q.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#CBD5E1")),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ]))
        q_header_blocks = [ht_q]

    cust_box = Table([[
        Paragraph(
            f"<font size=7.5 color='#64748B'><b>QUOTATION FOR:</b></font><br/>"
            f"<b>{_esc_pdf(cust_name)}</b>"
            + (f"<br/>{_esc_pdf(cust_company)}" if cust_company else "")
            + (f"<br/>{_esc_pdf(cust_addr)}" if cust_addr else "")
            + f"<br/>Phone: {_esc_pdf(cust_phone)}"
            + (f" &nbsp;|&nbsp; GSTIN: <b>{_esc_pdf(cust_gst)}</b>" if cust_gst else ""),
            meta_s
        )
    ]], colWidths=[186 * mm])
    cust_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    rows = [[
        Paragraph("#", hdr_s),
        Paragraph("Item / Specification", hdr_s),
        Paragraph("Size / SqFt", hdr_s),
        Paragraph("Qty", hdr_s),
        Paragraph("Rate", hdr_s),
        Paragraph("Design", hdr_s),
        Paragraph("Amount (Rs.)", hdr_s),
    ]]
    for idx, it in enumerate(qt.items, start=1):
        if (it.total_sqft or 0) > 0:
            size_html = (
                f"<b>{it.width:g} x {it.height:g} { _esc_pdf(it.unit) }</b><br/>"
                f"<font size=7.5 color='#4338CA'><b>{it.total_sqft:g} sq.ft</b></font>"
            )
        else:
            size_html = "-"
        desc = f"<b>{_esc_pdf(it.media_name)}</b>"
        if it.description:
            desc += f"<br/><font size=7 color='#475569'>{_esc_pdf(it.description)}</font>"
        rows.append([
            Paragraph(str(idx), cell_s),
            Paragraph(desc, cell_s),
            Paragraph(size_html, cell_s),
            Paragraph(str(it.quantity), cell_s),
            Paragraph(f"{it.rate:,.2f}", right_s),
            Paragraph(f"{(getattr(it, 'design_charges', 0) or 0):,.2f}", right_s),
            Paragraph(f"<b>{it.total_amount:,.2f}</b>", right_s),
        ])

    items_tbl = Table(rows, colWidths=[9 * mm, 69 * mm, 32 * mm, 14 * mm, 19 * mm, 19 * mm, 24 * mm], repeatRows=1)
    items_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#94A3B8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFA")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))

    sum_rows = [["Subtotal:", f"Rs. {qt.subtotal:,.2f}"]]
    if (qt.design_charges or 0) > 0:
        sum_rows.append(["Design Charges:", f"Rs. {qt.design_charges:,.2f}"])
    if (qt.discount or 0) > 0:
        sum_rows.append(["Discount:", f"- Rs. {qt.discount:,.2f}"])
    if (qt.gst_amount or 0) > 0:
        sum_rows.append([f"GST ({qt.gst_percent}%):", f"Rs. {qt.gst_amount:,.2f}"])
    sum_rows.append(["Estimated Total:", f"Rs. {qt.grand_total:,.2f}"])

    sum_tbl = Table(sum_rows, colWidths=[45 * mm, 35 * mm], hAlign="RIGHT")
    sum_tbl.setStyle(TableStyle([
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.HexColor("#94A3B8")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#E2E8F0")),
    ]))

    terms_parts = []
    if qt.notes and qt.notes.strip():
        terms_parts.append(f"<b>Notes:</b> {_esc_pdf(qt.notes.strip()).replace(chr(10), '<br/>')}")
    terms_raw = ((company.terms if company and company.terms else "") or "").strip() or (
        "1. 50% Advance with order confirmation.\n"
        "2. Design proof approval is customer responsibility.\n"
        "3. Goods delivery subject to full balance clearance."
    )
    terms_parts.append(f"<b>Terms &amp; Conditions:</b><br/>{_esc_pdf(terms_raw).replace(chr(10), '<br/>')}")
    footer_note = (company.quote_footer if company and company.quote_footer else "").strip()
    if footer_note:
        terms_parts.append(f"<i>{_esc_pdf(footer_note)}</i>")

    q_ftr_img = _make_pdf_banner("footer", 186, 42) if show_banner else None
    elements = [
        *q_header_blocks,
        Spacer(1, 3.5 * mm),
        cust_box,
        Spacer(1, 4 * mm),
        items_tbl,
        Spacer(1, 5 * mm),
        sum_tbl,
        Spacer(1, 5 * mm),
        Paragraph("<font size=8 color='#475569'>" + "<br/><br/>".join(terms_parts) + "</font>", meta_s),
    ]
    if q_ftr_img:
        elements.extend([Spacer(1, 4 * mm), q_ftr_img])
    doc.build(elements)
    return buf.getvalue()


def build_payment_receipt_pdf_bytes(cp, company=None, summary=None) -> bytes:
    """Builds a clean ink-saving A4 Payment / Advance Deposit Receipt PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("RcTitle", parent=styles["Heading1"], fontSize=15, textColor=colors.HexColor("#0F172A"), spaceAfter=2)
    meta_s = ParagraphStyle("RcMeta", parent=styles["Normal"], fontSize=8.5, leading=12, textColor=colors.HexColor("#334155"))
    cell_s = ParagraphStyle("RcCell", parent=styles["Normal"], fontSize=8.5, leading=11, textColor=colors.HexColor("#0F172A"))
    hdr_s = ParagraphStyle("RcHdr", parent=styles["Normal"], fontSize=8.5, leading=11, textColor=colors.HexColor("#0F172A"), fontName="Helvetica-Bold")
    right_s = ParagraphStyle("RcRight", parent=styles["Normal"], fontSize=8.5, leading=11, alignment=2, textColor=colors.HexColor("#0F172A"))

    comp_name = company.company_name if company else APP_DISPLAY_NAME
    comp_addr = company.address if company else ""
    comp_phone = company.phone if company else ""
    badge = "ADVANCE DEPOSIT RECEIPT" if getattr(cp, "payment_type", "") == "DEPOSIT" else "PAYMENT RECEIPT"
    p_date_str = cp.payment_date.strftime("%d-%b-%Y") if cp.payment_date else date.today().strftime("%d-%b-%Y")

    show_banner = (company is None) or getattr(company, "show_brand_banner", True)
    hdr_img = _make_pdf_banner("header", 182, 42) if show_banner else None
    if hdr_img:
        meta_strip = Table([[
            Paragraph(f"<font size=9.5 color='#0F172A'><b>{_esc_pdf(badge)}</b></font> &nbsp; <font size=10.5 color='#3730A3'><b>{_esc_pdf(cp.receipt_no)}</b></font>", meta_s),
            Paragraph(f"<font size=8.5 color='#334155'>Date: <b>{p_date_str}</b></font>", ParagraphStyle("RcHdrR", parent=meta_s, alignment=2))
        ]], colWidths=[96 * mm, 86 * mm])
        meta_strip.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        header_blocks = [hdr_img, Spacer(1, 2.5 * mm), meta_strip]
    else:
        ht = Table([[
            Paragraph(f"<b>{_esc_pdf(comp_name)}</b><br/><font size=8 color='#475569'>{_esc_pdf(comp_addr)}<br/>Phone: {_esc_pdf(comp_phone)}</font>", title_s),
            Paragraph(f"<b>{_esc_pdf(badge)}</b><br/><font size=11 color='#3730A3'><b>{_esc_pdf(cp.receipt_no)}</b></font><br/><font size=8 color='#475569'>Date: {p_date_str}</font>", ParagraphStyle("RcRightTop", parent=meta_s, alignment=2))
        ]], colWidths=[106 * mm, 76 * mm])
        ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.8, colors.HexColor("#CBD5E1"))]))
        header_blocks = [ht]

    cust_name = cp.customer.name if cp.customer else "Customer"
    cust_phone = cp.customer.phone if cp.customer else ""
    details_tbl = Table([
        [Paragraph("<b>Received From:</b>", hdr_s), Paragraph(f"<b>{_esc_pdf(cust_name)}</b>" + (f" ({_esc_pdf(cust_phone)})" if cust_phone else ""), cell_s)],
        [Paragraph("<b>Amount Received:</b>", hdr_s), Paragraph(f"<font size=12 color='#047857'><b>Rs. {float(cp.amount or 0):,.2f}</b></font>", cell_s)],
        [Paragraph("<b>Payment Mode:</b>", hdr_s), Paragraph(_esc_pdf(cp.payment_mode or "Cash"), cell_s)],
        [Paragraph("<b>Reference / UTR:</b>", hdr_s), Paragraph(_esc_pdf(cp.reference_no or "-"), cell_s)],
    ], colWidths=[52 * mm, 130 * mm])
    details_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#ECFDF5")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    elements = [*header_blocks, Spacer(1, 5 * mm), details_tbl]

    allocs = list(getattr(cp, "allocations", None) or [])
    if allocs:
        alloc_rows = [[Paragraph("Adjusted Against Bill / Account", hdr_s), Paragraph("Amount Adjusted", ParagraphStyle("RcAR", parent=hdr_s, alignment=2))]]
        for a in allocs:
            lbl = a.order.job_number if a.order else "Opening Balance"
            alloc_rows.append([Paragraph(_esc_pdf(lbl), cell_s), Paragraph(f"Rs. {float(a.amount or 0):,.2f}", right_s)])
        alloc_tbl = Table(alloc_rows, colWidths=[122 * mm, 60 * mm])
        alloc_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ]))
        elements.extend([Spacer(1, 4 * mm), Paragraph("<b>Allocation Breakdown:</b>", meta_s), Spacer(1, 1.5 * mm), alloc_tbl])

    rem_due = float((summary or {}).get("total_pending", 0) or 0)
    adv_held = float((summary or {}).get("advance_balance", 0) or 0)
    bal_tbl = Table([[
        Paragraph(f"Remaining Pending Due: <font color='#B91C1C'><b>Rs. {rem_due:,.2f}</b></font><br/>Advance Credit Held: <font color='#047857'><b>Rs. {adv_held:,.2f}</b></font>", meta_s),
        Paragraph("Authorized Signatory", ParagraphStyle("RcSig", parent=meta_s, alignment=2))
    ]], colWidths=[112 * mm, 70 * mm])
    bal_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("TOPPADDING", (0, 0), (-1, -1), 10)]))
    elements.extend([Spacer(1, 5 * mm), bal_tbl])

    ftr_img = _make_pdf_banner("footer", 182, 36) if show_banner else None
    if ftr_img:
        elements.extend([Spacer(1, 4 * mm), ftr_img])
    doc.build(elements)
    return buf.getvalue()


def build_customer_ledger_pdf_bytes(summary: dict, company=None) -> bytes:
    """Builds a clean A4 Customer Account Statement & Pending Due Reminder PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=12 * mm
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("LdTitle", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#0F172A"), spaceAfter=2)
    meta_s = ParagraphStyle("LdMeta", parent=styles["Normal"], fontSize=8.5, leading=11.5, textColor=colors.HexColor("#334155"))
    cell_s = ParagraphStyle("LdCell", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#0F172A"))
    hdr_s = ParagraphStyle("LdHdr", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#0F172A"), fontName="Helvetica-Bold")
    right_s = ParagraphStyle("LdRight", parent=styles["Normal"], fontSize=7.5, leading=10, alignment=2, textColor=colors.HexColor("#0F172A"))

    cust = summary["customer"]
    comp_name = company.company_name if company else APP_DISPLAY_NAME
    show_banner = (company is None) or getattr(company, "show_brand_banner", True)
    hdr_img = _make_pdf_banner("header", 186, 40) if show_banner else None
    elements = []
    if hdr_img:
        elements.extend([hdr_img, Spacer(1, 2.5 * mm)])
    else:
        elements.append(Paragraph(f"<b>{_esc_pdf(comp_name)}</b>", title_s))

    hdr_box = Table([[
        Paragraph(f"<b>CUSTOMER ACCOUNT STATEMENT</b><br/>Customer: <b>{_esc_pdf(cust.name)}</b>" + (f" ({_esc_pdf(cust.phone)})" if cust.phone else ""), meta_s),
        Paragraph(f"As on: <b>{date.today().strftime('%d-%b-%Y')}</b><br/>Total Pending Due: <font color='#B91C1C'><b>Rs. {summary.get('total_pending', 0):,.2f}</b></font>", ParagraphStyle("LdRTop", parent=meta_s, alignment=2))
    ]], colWidths=[106 * mm, 80 * mm])
    hdr_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.extend([hdr_box, Spacer(1, 3.5 * mm)])

    sum_cards = Table([[
        Paragraph(f"Opening Due<br/><b>Rs. {summary.get('opening_remaining', 0):,.2f}</b>", cell_s),
        Paragraph(f"Orders Due<br/><b>Rs. {summary.get('order_due', 0):,.2f}</b>", cell_s),
        Paragraph(f"Advance Held<br/><b>Rs. {summary.get('advance_balance', 0):,.2f}</b>", cell_s),
        Paragraph(f"Net Balance<br/><b>Rs. {summary.get('net_balance', 0):,.2f}</b>", cell_s),
    ]], colWidths=[46.5 * mm] * 4)
    sum_cards.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.extend([sum_cards, Spacer(1, 4 * mm)])

    rows_data = [[
        Paragraph("Date", hdr_s),
        Paragraph("Ref / Doc", hdr_s),
        Paragraph("Particulars", hdr_s),
        Paragraph("Debit", ParagraphStyle("LdDH", parent=hdr_s, alignment=2)),
        Paragraph("Credit", ParagraphStyle("LdCH", parent=hdr_s, alignment=2)),
        Paragraph("Balance", ParagraphStyle("LdBH", parent=hdr_s, alignment=2)),
    ]]
    for r in (summary.get("ledger_rows") or [])[-80:]:
        dt = r["date"].strftime("%d-%b-%Y") if hasattr(r.get("date"), "strftime") else str(r.get("date", ""))
        rows_data.append([
            Paragraph(_esc_pdf(dt), cell_s),
            Paragraph(_esc_pdf(r.get("ref", "")), cell_s),
            Paragraph(_esc_pdf(r.get("particulars", "")), cell_s),
            Paragraph(f"{r.get('debit', 0):,.2f}" if r.get("debit") else "-", right_s),
            Paragraph(f"{r.get('credit', 0):,.2f}" if r.get("credit") else "-", right_s),
            Paragraph(f"{r.get('running_balance', 0):,.2f}", right_s),
        ])
    if len(rows_data) == 1:
        rows_data.append([Paragraph("-", cell_s), Paragraph("-", cell_s), Paragraph("No transactions recorded.", cell_s), Paragraph("-", right_s), Paragraph("-", right_s), Paragraph("0.00", right_s)])

    tbl = Table(rows_data, colWidths=[22 * mm, 28 * mm, 64 * mm, 24 * mm, 24 * mm, 24 * mm], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#94A3B8")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    elements.append(tbl)
    ftr_img = _make_pdf_banner("footer", 186, 36) if show_banner else None
    if ftr_img:
        elements.extend([Spacer(1, 4 * mm), ftr_img])
    doc.build(elements)
    return buf.getvalue()
