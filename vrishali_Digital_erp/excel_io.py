import io
import json
from datetime import datetime, date
import openpyxl
from openpyxl.styles import Font, PatternFill
from models import (
    db, Customer, Order, FlexOrderItem, DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, StockItem, Expense, Supplier, Purchase, ImportLog
)
from calculations import to_dec, round2, calc_sqft
import services
import backup_manager


def _norm_header(h):
    return str(h or "").strip().lower().replace(" ", "_").replace("-", "_")


def _read_sheet_dicts(wb, possible_names):
    target_ws = None
    for name in wb.sheetnames:
        if name.strip().lower() in [n.lower() for n in possible_names]:
            target_ws = wb[name]
            break
    if not target_ws:
        return []

    rows = list(target_ws.iter_rows(values_only=True))
    if len(rows) < 2:
        return []

    headers = [_norm_header(h) for h in rows[0]]
    result = []
    for idx, row in enumerate(rows[1:], start=2):
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        d = {"_row_num": idx}
        for c_i, h in enumerate(headers):
            if h:
                d[h] = row[c_i] if c_i < len(row) else None
        result.append(d)
    return result


def generate_blank_template_bytes() -> bytes:
    wb = openpyxl.Workbook()

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")

    def style_headers(ws, cols):
        ws.append(cols)
        for col_idx in range(1, len(cols) + 1):
            c = ws.cell(row=1, column=col_idx)
            c.font = header_font
            c.fill = header_fill

    # Sheet 1: Import_Invoices
    ws1 = wb.active
    ws1.title = "Import_Invoices"
    style_headers(ws1, [
        "Document_No", "Document_Date", "Customer_Name", "Customer_Mobile",
        "Customer_Address", "Customer_Email", "Subtotal", "Design_Charges",
        "Discount", "GST_Percent", "GST_Amount", "Grand_Total",
        "Deposit_Received", "Invoice_Paid_Status", "Notes"
    ])
    ws1.append([
        "JOB-2026-9001", date.today().strftime("%Y-%m-%d"), "Sample Print Client", "9999988888",
        "Industrial Estate, Demo City", "sample@example.com", 1200, 100,
        50, 0, 0, 1250, 500, "PARTIAL", "Imported sample order"
    ])

    # Sheet 2: Import_Items
    ws2 = wb.create_sheet("Import_Items")
    style_headers(ws2, [
        "Document_No", "Line_No", "Description", "Width_ft", "Height_ft",
        "Quantity", "Area_SqFt_Per_Unit", "Total_Area_SqFt", "Rate",
        "Unit", "Amount", "Item_Category"
    ])
    ws2.append([
        "JOB-2026-9001", 1, "Star Flex (340 GSM)", 10, 5, 2, 50, 100, 12, "sqft", 1200, "flex"
    ])

    # Sheet 3: Customers
    ws3 = wb.create_sheet("Customers")
    style_headers(ws3, [
        "Customer_Name", "Company_Name", "Mobile", "Email", "Address", "PAN", "State", "GSTIN", "Opening_Balance"
    ])
    ws3.append([
        "Sample Print Client", "Sample Enterprises", "9999988888", "sample@example.com",
        "Industrial Estate, Demo City", "ABCDE1234F", "Maharashtra", "27XXXXX0000X1Z0", 0
    ])

    # Sheet 4: Import_Guide
    ws4 = wb.create_sheet("Import_Guide")
    style_headers(ws4, ["Sheet", "Instructions"])
    ws4.append(["Import_Invoices", "One row per order/job card. Missing customers are auto-created."])
    ws4.append(["Import_Items", "Link items via Document_No. Categories: flex, digital, offset, other."])
    ws4.append(["Customers", "Optional customer master sheet. Merges missing details without overwriting."])
    ws4.append(["Safety", "Always runs 2-step Preview first, and creates an automatic SQLite safety backup before Commit."])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def preview_excel_workbook(file_bytes: bytes) -> dict:
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    invoices = _read_sheet_dicts(wb, ["Import_Invoices", "Invoices", "Orders"])
    items = _read_sheet_dicts(wb, ["Import_Items", "Items"])
    customers = _read_sheet_dicts(wb, ["Customers"])

    items_by_doc = {}
    for it in items:
        doc_no = str(it.get("document_no") or "").strip()
        if doc_no:
            items_by_doc.setdefault(doc_no, []).append(it)

    existing_docs = {o.job_number for o in Order.query.with_entities(Order.job_number).all()}
    warnings = []
    duplicates = []
    preview_rows = []

    for inv in invoices:
        doc_no = str(inv.get("document_no") or "").strip()
        cust_name = str(inv.get("customer_name") or "").strip()
        if not doc_no or not cust_name:
            warnings.append(f"Row {inv['_row_num']}: Missing Document_No or Customer_Name (will be skipped).")
            continue

        is_dup = doc_no in existing_docs
        if is_dup:
            duplicates.append(doc_no)

        doc_items = items_by_doc.get(doc_no, [])
        item_sum = sum((to_dec(i.get("amount")) for i in doc_items), to_dec(0))
        inv_sub = to_dec(inv.get("subtotal"))
        if doc_items and abs(item_sum - inv_sub) > to_dec("0.50"):
            warnings.append(f"{doc_no}: Sum of item amounts (Rs.{item_sum}) differs from Subtotal (Rs.{inv_sub}).")

        preview_rows.append({
            "document_no": doc_no,
            "date": str(inv.get("document_date") or ""),
            "customer_name": cust_name,
            "items_count": len(doc_items),
            "subtotal": float(round2(inv_sub)),
            "grand_total": float(round2(inv.get("grand_total") or inv_sub)),
            "deposit": float(round2(inv.get("deposit_received") or 0)),
            "is_duplicate": is_dup
        })

    return {
        "sheets_found": wb.sheetnames,
        "invoices_count": len(preview_rows),
        "items_count": len(items),
        "customers_count": len(customers),
        "duplicates_count": len(duplicates),
        "duplicates": duplicates[:20],
        "warnings": warnings[:30],
        "preview_rows": preview_rows[:50]
    }


def _parse_date_val(val):
    if isinstance(val, datetime):
        return val
    if isinstance(val, date):
        return datetime.combine(val, datetime.min.time())
    s = str(val or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(s[:10], fmt)
        except Exception:
            continue
    return datetime.utcnow()


def commit_excel_import(file_bytes: bytes, filename: str, db_path: str, options: dict = None) -> dict:
    options = options or {}
    duplicate_policy = options.get("duplicate_policy", "SKIP").upper()  # SKIP or OVERWRITE
    default_unpaid_status = options.get("default_unpaid_status", "UNPAID").upper()  # UNPAID or PAID

    # Automatic pre-import SQLite safety backup
    if db_path:
        backup_manager.create_sqlite_backup(db_path, label="pre_excel_import")

    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    invoices = _read_sheet_dicts(wb, ["Import_Invoices", "Invoices", "Orders"])
    items = _read_sheet_dicts(wb, ["Import_Items", "Items"])
    customers = _read_sheet_dicts(wb, ["Customers"])

    items_by_doc = {}
    for it in items:
        doc_no = str(it.get("document_no") or "").strip()
        if doc_no:
            items_by_doc.setdefault(doc_no, []).append(it)

    warnings = []
    imported_count = 0
    skipped_count = 0

    try:
        # 1. Merge Customers sheet first
        for c_row in customers:
            cname = str(c_row.get("customer_name") or "").strip()
            if not cname:
                continue
            existing = Customer.query.filter(db.func.lower(Customer.name) == cname.lower()).first()
            if not existing:
                ob = float(round2(c_row.get("opening_balance") or 0))
                existing = Customer(
                    name=cname,
                    company_name=str(c_row.get("company_name") or ""),
                    phone=str(c_row.get("mobile") or c_row.get("phone") or "9999900000"),
                    email=str(c_row.get("email") or ""),
                    address=str(c_row.get("address") or ""),
                    pan=str(c_row.get("pan") or ""),
                    state=str(c_row.get("state") or ""),
                    gstin=str(c_row.get("gstin") or ""),
                    opening_balance=ob,
                    current_balance=ob
                )
                db.session.add(existing)
                db.session.flush()
            else:
                if not existing.address and c_row.get("address"):
                    existing.address = str(c_row.get("address"))
                if not existing.email and c_row.get("email"):
                    existing.email = str(c_row.get("email"))
                if not existing.gstin and c_row.get("gstin"):
                    existing.gstin = str(c_row.get("gstin"))
                if not existing.pan and c_row.get("pan"):
                    existing.pan = str(c_row.get("pan"))

        affected_customer_ids = set()

        # 2. Import Invoices / Orders
        for inv in invoices:
            doc_no = str(inv.get("document_no") or "").strip()
            cust_name = str(inv.get("customer_name") or "").strip()
            if not doc_no or not cust_name:
                skipped_count += 1
                continue

            existing_order = Order.query.filter_by(job_number=doc_no).first()
            if existing_order:
                if duplicate_policy == "OVERWRITE":
                    db.session.delete(existing_order)
                    db.session.flush()
                else:
                    skipped_count += 1
                    continue

            cust = Customer.query.filter(db.func.lower(Customer.name) == cust_name.lower()).first()
            if not cust:
                cust = Customer(
                    name=cust_name,
                    phone=str(inv.get("customer_mobile") or "9999900000"),
                    email=str(inv.get("customer_email") or ""),
                    address=str(inv.get("customer_address") or "")
                )
                db.session.add(cust)
                db.session.flush()

            affected_customer_ids.add(cust.id)

            subtotal = float(round2(inv.get("subtotal") or 0))
            design_chg = float(round2(inv.get("design_charges") or 0))
            discount = float(round2(inv.get("discount") or 0))
            gst_pct = float(round2(inv.get("gst_percent") or 0))
            gst_amt = float(round2(inv.get("gst_amount") or 0))
            grand_total = float(round2(inv.get("grand_total") or (subtotal + design_chg - discount + gst_amt)))
            deposit = float(round2(inv.get("deposit_received") or 0))

            status_raw = str(inv.get("invoice_paid_status") or "").strip().upper()
            if status_raw == "PAID" or (not status_raw and default_unpaid_status == "PAID"):
                deposit = grand_total

            balance = float(round2(max(to_dec(0), to_dec(grand_total) - to_dec(deposit))))
            if balance <= 0 and grand_total > 0:
                p_status = "PAID"
            elif deposit > 0:
                p_status = "PARTIALLY_PAID"
            else:
                p_status = "UNPAID"

            order = Order(
                job_number=doc_no,
                customer_id=cust.id,
                order_date=_parse_date_val(inv.get("document_date")),
                subtotal=subtotal,
                bill_design_charges=design_chg,
                discount=discount,
                gst_percent=gst_pct,
                gst_amount=gst_amt,
                grand_total=grand_total,
                direct_paid=deposit,
                advance_paid=deposit,
                balance_amount=balance,
                payment_mode="Cash",
                payment_status=p_status,
                job_status="DELIVERED" if p_status == "PAID" else "PENDING",
                source_type="EXCEL_IMPORT",
                notes=str(inv.get("notes") or "Imported from Excel")
            )
            db.session.add(order)
            db.session.flush()

            # Attach line items
            flex_t = digital_t = offset_t = other_t = 0.0
            for it in items_by_doc.get(doc_no, []):
                cat = str(it.get("item_category") or "flex").strip().lower()
                desc = str(it.get("description") or "Item").strip()
                w = float(to_dec(it.get("width_ft") or 0))
                h = float(to_dec(it.get("height_ft") or 0))
                qty = int(float(to_dec(it.get("quantity") or 1)))
                rate = float(round2(it.get("rate") or 0))
                amt = float(round2(it.get("amount") or 0))

                if "flex" in cat or (w > 0 and h > 0):
                    _, t_sqft = calc_sqft(w, h, "ft", qty)
                    fi = FlexOrderItem(
                        order_id=order.id, media_name=desc, job_name=desc,
                        width=w, height=h, unit="ft", quantity=qty,
                        total_sqft=float(round2(t_sqft)), rate_per_sqft=rate,
                        base_amount=amt, total_amount=amt
                    )
                    flex_t += amt
                    db.session.add(fi)
                elif "digital" in cat:
                    di = DigitalOrderItem(
                        order_id=order.id, media_name=desc, job_name=desc,
                        quantity=qty, machine_impressions=qty,
                        rate_per_unit=rate, total_amount=amt
                    )
                    digital_t += amt
                    db.session.add(di)
                elif "offset" in cat:
                    oi = OffsetOrderItem(
                        order_id=order.id, item_name=desc, job_name=desc,
                        quantity=qty, total_amount=amt
                    )
                    offset_t += amt
                    db.session.add(oi)
                else:
                    oth = OtherOrderItem(
                        order_id=order.id, item_name=desc, job_name=desc,
                        quantity=qty, rate_per_unit=rate, total_amount=amt
                    )
                    other_t += amt
                    db.session.add(oth)

            order.flex_total = flex_t
            order.digital_total = digital_t
            order.offset_total = offset_t
            order.other_total = other_t

            if deposit > 0:
                db.session.add(PaymentReceipt(
                    order_id=order.id,
                    amount=deposit,
                    payment_mode="Cash",
                    notes="Imported initial payment"
                ))

            imported_count += 1

        for cid in affected_customer_ids:
            services.sync_customer_balance(cid)

        ilog = ImportLog(
            filename=filename,
            import_type="EXCEL",
            rows_imported=imported_count,
            rows_skipped=skipped_count,
            warnings_json=json.dumps(warnings)
        )
        db.session.add(ilog)
        services.log_audit("EXCEL_IMPORT", "ImportLog", filename, f"Imported {imported_count}, Skipped {skipped_count}")
        db.session.commit()

        return {
            "success": True,
            "imported": imported_count,
            "skipped": skipped_count,
            "warnings": warnings
        }
    except Exception as e:
        db.session.rollback()
        return {"success": False, "error": str(e)}


def export_all_erp_excel_bytes() -> bytes:
    wb = openpyxl.Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")

    def make_sheet(title, headers, rows_data, is_first=False):
        ws = wb.active if is_first else wb.create_sheet(title)
        ws.title = title
        ws.append(headers)
        for idx in range(1, len(headers) + 1):
            c = ws.cell(row=1, column=idx)
            c.font = header_font
            c.fill = header_fill
        for r in rows_data:
            ws.append(r)

    # 1. Orders
    orders = Order.query.order_by(Order.id.desc()).all()
    make_sheet("Orders", [
        "Job No", "Date", "Customer", "Phone", "Subtotal", "Discount", "GST %", "GST Amt",
        "Grand Total", "Paid", "Balance", "Payment Status", "Job Status", "Source"
    ], [
        [
            o.job_number, o.order_date.strftime("%Y-%m-%d") if o.order_date else "",
            o.customer.name if o.customer else "", o.customer.phone if o.customer else "",
            o.subtotal, o.discount, o.gst_percent, o.gst_amount,
            o.grand_total, o.advance_paid, o.balance_amount,
            o.payment_status, o.job_status, o.source_type or "ORDER"
        ] for o in orders
    ], is_first=True)

    # 2. Customers
    custs = Customer.query.order_by(Customer.name.asc()).all()
    make_sheet("Customers", [
        "Name", "Company", "Phone", "Email", "GSTIN", "PAN", "State",
        "Opening Balance", "Type", "Current Pending Balance"
    ], [
        [c.name, c.company_name, c.phone, c.email, c.gstin, c.pan, c.state,
         c.opening_balance, c.opening_balance_type, c.current_balance]
        for c in custs
    ])

    # 3. Customer Payments
    pays = CustomerPayment.query.order_by(CustomerPayment.id.desc()).all()
    make_sheet("Payments", [
        "Receipt No", "Date", "Customer", "Type", "Amount", "Applied", "Remaining Advance", "Mode", "Ref"
    ], [
        [p.receipt_no, str(p.payment_date), p.customer.name if p.customer else "",
         p.payment_type, p.amount, p.applied_amount, p.remaining_advance, p.payment_mode, p.reference_no]
        for p in pays
    ])

    # 4. Stock Items
    stocks = StockItem.query.all()
    make_sheet("Stock_Items", [
        "Item Name", "Category", "Unit", "Opening Qty", "Current Balance", "Weighted Avg Cost", "Valuation", "Min Stock"
    ], [
        [s.name, s.category, s.unit, s.opening_qty,
         services.get_stock_item_metrics(s)["balance"],
         services.get_stock_item_metrics(s)["weighted_avg_cost"],
         services.get_stock_item_metrics(s)["valuation"], s.min_stock]
        for s in stocks
    ])

    # 5. Expenses
    exps = Expense.query.order_by(Expense.expense_date.desc()).all()
    make_sheet("Expenses", [
        "Date", "Category", "Description", "Amount", "Mode", "Ref"
    ], [
        [str(e.expense_date), e.category, e.description, e.amount, e.payment_mode, e.reference_no]
        for e in exps
    ])

    # 6. Suppliers & Purchases
    purs = Purchase.query.order_by(Purchase.id.desc()).all()
    make_sheet("Purchases", [
        "Purchase No", "Date", "Supplier", "Bill Ref", "Description", "Total", "Paid", "Due"
    ], [
        [p.purchase_no, str(p.purchase_date), p.supplier.name if p.supplier else "",
         p.bill_ref, p.description, p.grand_total, p.paid_amount, p.due_amount]
        for p in purs
    ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_orders_excel_bytes(orders_list) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Job_Cards_Orders"
    headers = [
        "Job No", "Date", "Customer", "Phone", "Subtotal", "Discount", "GST %", "GST Amt",
        "Grand Total", "Paid", "Balance", "Payment Status", "Job Status"
    ]
    ws.append(headers)
    for idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=idx)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill(start_color="DB2777", end_color="DB2777", fill_type="solid")

    for o in orders_list:
        ws.append([
            o.job_number, o.order_date.strftime("%Y-%m-%d") if o.order_date else "",
            o.customer.name if o.customer else "", o.customer.phone if o.customer else "",
            o.subtotal, o.discount, o.gst_percent, o.gst_amount,
            o.grand_total, o.advance_paid, o.balance_amount,
            o.payment_status, o.job_status
        ])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
