from datetime import datetime, date
from decimal import Decimal
from urllib.parse import quote
from flask import session
from models import (
    db, Customer, Order, FlexOrderItem, DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, PaymentAllocation, CreditWorkEntry,
    StockItem, StockTransaction, RollMediaMapping, Supplier, Purchase, SupplierPayment,
    Expense, CompanyProfile, WhatsAppTemplate, AuditLog
)
from calculations import (
    D_ZERO, to_dec, round2, round4, f2, calc_roll_consumption_sqft, calc_weighted_avg_cost
)


def log_audit(action, entity_type="", entity_id="", details="", username=None):
    try:
        uname = username or session.get("username", "admin")
        entry = AuditLog(
            username=uname,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            details=str(details)
        )
        db.session.add(entry)
    except Exception:
        pass


def get_next_sequence(prefix, model_cls, col_attr):
    year = datetime.now().year
    last = model_cls.query.order_by(model_cls.id.desc()).first()
    next_id = 1 if not last else last.id + 1
    return f"{prefix}-{year}-{next_id:04d}"


def get_next_receipt_no(payment_type="PAYMENT"):
    prefix = "DEP" if payment_type == "DEPOSIT" else ("REF" if payment_type == "CANCEL_REFUND" else "PAY")
    last = CustomerPayment.query.order_by(CustomerPayment.id.desc()).first()
    next_id = 1 if not last else last.id + 1
    return f"{prefix}-{next_id:05d}"


# ----------------- STOCK & ROLL COSTING -----------------
def get_stock_item_metrics(item: StockItem):
    txns = StockTransaction.query.filter_by(stock_item_id=item.id).order_by(StockTransaction.txn_date.asc(), StockTransaction.id.asc()).all()
    bal = to_dec(item.opening_qty)
    in_list = []
    for t in txns:
        q = to_dec(t.quantity)
        if t.txn_type == "IN":
            bal += q
            in_list.append((q, to_dec(t.cost_amount)))
        elif t.txn_type == "OUT":
            bal -= q
        elif t.txn_type == "ADJUST":
            bal += q

    wavg = calc_weighted_avg_cost(item.opening_qty, item.purchase_rate, in_list)
    valuation = round2(max(D_ZERO, bal) * wavg)
    is_low = float(bal) <= float(item.min_stock or 0)
    return {
        "balance": float(round2(bal)),
        "weighted_avg_cost": float(round2(wavg)),
        "valuation": float(valuation),
        "is_low": is_low,
    }


def auto_consume_roll_stock(order: Order):
    """Auto-consumes mapped Flex media rolls on order save and computes media_cost & printing_cost."""
    # Remove any prior auto transactions for this order (e.g. on edit)
    StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(["ORDER_AUTO", "WALKIN_RETAIL"])
    ).delete(synchronize_session=False)

    profile = CompanyProfile.query.first()
    print_cost_per_sqft = to_dec(profile.printing_cost_per_sqft if profile else 2.5)

    total_media_cost = D_ZERO
    total_printed_sqft = D_ZERO
    costing_complete = True

    for fi in order.flex_items:
        sqft = to_dec(fi.total_sqft)
        total_printed_sqft += sqft
        mapping = RollMediaMapping.query.filter_by(media_name=fi.media_name).first()
        if mapping and mapping.stock_item:
            st = mapping.stock_item
            metrics = get_stock_item_metrics(st)
            unit_cost = to_dec(metrics["weighted_avg_cost"])
            consumed = calc_roll_consumption_sqft(
                fi.width, fi.height, fi.unit, fi.quantity, st.roll_gap_inches or 0
            )
            cost_amt = round2(consumed * unit_cost)
            total_media_cost += cost_amt

            txn = StockTransaction(
                stock_item_id=st.id,
                txn_type="OUT",
                quantity=float(round2(consumed)),
                unit_cost=float(round2(unit_cost)),
                cost_amount=float(cost_amt),
                source="ORDER_AUTO",
                ref_id=order.id,
                notes=f"Auto roll usage for {order.job_number} ({fi.media_name})",
                txn_date=order.order_date.date() if order.order_date else date.today()
            )
            db.session.add(txn)
        else:
            costing_complete = False

    printing_cost = round2(total_printed_sqft * print_cost_per_sqft)
    total_cost = round2(total_media_cost + printing_cost)

    order.media_cost = float(round2(total_media_cost))
    order.printing_cost = float(printing_cost)
    order.total_cost = float(total_cost)
    order.costing_complete = costing_complete


# ----------------- CUSTOMER LEDGER & BALANCES -----------------
def get_customer_ledger_summary(customer_id: int) -> dict:
    cust = Customer.query.get(customer_id)
    if not cust:
        return {}

    ob = round2(cust.opening_balance or 0)
    ob_type = (cust.opening_balance_type or "COLLECT").upper()

    opening_due = ob if ob_type == "COLLECT" else D_ZERO
    opening_advance = ob if ob_type == "PAY" else D_ZERO

    # Allocations against opening balance
    ob_allocs = PaymentAllocation.query.filter_by(
        customer_id=cust.id,
        allocation_target="OPENING_BALANCE"
    ).all()
    ob_paid = sum((to_dec(a.amount) for a in ob_allocs), D_ZERO)
    opening_remaining = round2(max(D_ZERO, opening_due - ob_paid))

    # Active orders (non-cancelled)
    active_orders = Order.query.filter(
        Order.customer_id == cust.id,
        Order.payment_status != "CANCELLED"
    ).order_by(Order.order_date.asc(), Order.id.asc()).all()

    order_due = sum((to_dec(o.balance_amount) for o in active_orders), D_ZERO)
    total_pending = round2(opening_remaining + order_due)

    # Available Advance Balance
    opening_adv_used = to_dec(cust.opening_advance_used or 0)
    cust_payments = CustomerPayment.query.filter_by(customer_id=cust.id).all()
    rem_adv_from_payments = sum((to_dec(p.remaining_advance) for p in cust_payments), D_ZERO)
    advance_balance = round2(max(D_ZERO, opening_advance - opening_adv_used + rem_adv_from_payments))

    net_balance = round2(total_pending - advance_balance)

    # Build chronological ledger rows
    ledger_rows = []
    if opening_due > D_ZERO:
        ledger_rows.append({
            "date": cust.created_at.date() if cust.created_at else date.today(),
            "ref": "OPENING",
            "particulars": "Opening Receivable Balance",
            "debit": float(opening_due),
            "credit": 0.0,
            "type": "OPENING"
        })
    elif opening_advance > D_ZERO:
        ledger_rows.append({
            "date": cust.created_at.date() if cust.created_at else date.today(),
            "ref": "OPENING",
            "particulars": "Opening Advance Credit",
            "debit": 0.0,
            "credit": float(opening_advance),
            "type": "OPENING"
        })

    for o in active_orders:
        od = o.order_date.date() if o.order_date else date.today()
        ledger_rows.append({
            "date": od,
            "ref": o.job_number,
            "particulars": f"Job Card / Invoice ({o.source_type or 'ORDER'})",
            "debit": float(round2(o.grand_total)),
            "credit": 0.0,
            "type": "ORDER",
            "order_id": o.id
        })
        for r in o.payments:
            rd = r.created_at.date() if r.created_at else od
            ledger_rows.append({
                "date": rd,
                "ref": f"{o.job_number}-RCPT",
                "particulars": f"Payment ({r.payment_mode})" + (f" - {r.reference_no}" if r.reference_no else ""),
                "debit": 0.0,
                "credit": float(round2(r.amount)),
                "type": "RECEIPT",
                "order_id": o.id
            })

    for p in cust_payments:
        pd = p.payment_date or (p.created_at.date() if p.created_at else date.today())
        label = "Advance Deposit" if p.payment_type == "DEPOSIT" else (
            "Cancelled Order Refund -> Advance" if p.payment_type == "CANCEL_REFUND" else "Payment Received"
        )
        ledger_rows.append({
            "date": pd,
            "ref": p.receipt_no,
            "particulars": f"{label} ({p.payment_mode})" + (f" - {p.reference_no}" if p.reference_no else ""),
            "debit": 0.0,
            "credit": float(round2(p.amount)),
            "type": "PAYMENT",
            "payment_id": p.id
        })

    # Sort chronologically and compute running balance (Debit - Credit)
    ledger_rows.sort(key=lambda x: (x["date"], 0 if x["type"] == "OPENING" else (1 if x["type"] == "ORDER" else 2)))
    running = D_ZERO
    for row in ledger_rows:
        running = round2(running + to_dec(row["debit"]) - to_dec(row["credit"]))
        row["running_balance"] = float(running)

    return {
        "customer": cust,
        "opening_due": float(opening_due),
        "opening_remaining": float(opening_remaining),
        "opening_advance": float(opening_advance),
        "order_due": float(round2(order_due)),
        "total_pending": float(total_pending),
        "advance_balance": float(advance_balance),
        "net_balance": float(net_balance),
        "ledger_rows": ledger_rows
    }


def sync_customer_balance(customer_id: int):
    summary = get_customer_ledger_summary(customer_id)
    if summary and summary.get("customer"):
        cust = summary["customer"]
        cust.current_balance = summary["total_pending"]
    return summary


# ----------------- FIFO PAYMENT & ADVANCE ADJUSTMENT -----------------
def record_customer_payment(customer_id: int, amount, payment_mode="Cash", payment_type="PAYMENT",
                            apply_to_pending=True, reference_no="", notes="", payment_date=None):
    amt = round2(amount)
    if amt <= D_ZERO:
        raise ValueError("Payment amount must be greater than zero.")

    cust = Customer.query.get(customer_id)
    if not cust:
        raise ValueError("Customer not found.")

    receipt_no = get_next_receipt_no(payment_type)
    cp = CustomerPayment(
        receipt_no=receipt_no,
        customer_id=customer_id,
        payment_type=payment_type,
        amount=float(amt),
        applied_amount=0.0,
        remaining_advance=float(amt),
        payment_mode=payment_mode,
        reference_no=reference_no or "",
        notes=notes or "",
        payment_date=payment_date or date.today()
    )
    db.session.add(cp)
    db.session.flush()

    remaining = amt
    applied_total = D_ZERO

    if apply_to_pending:
        # 1. Settle opening_remaining first
        summary = get_customer_ledger_summary(customer_id)
        ob_rem = to_dec(summary.get("opening_remaining", 0))
        if ob_rem > D_ZERO and remaining > D_ZERO:
            take = min(ob_rem, remaining)
            alloc = PaymentAllocation(
                payment_id=cp.id,
                order_id=None,
                customer_id=customer_id,
                allocation_target="OPENING_BALANCE",
                allocation_kind="FIFO",
                amount=float(round2(take))
            )
            db.session.add(alloc)
            remaining = round2(remaining - take)
            applied_total = round2(applied_total + take)

        # 2. Settle active unpaid/partial orders oldest first (order_date ASC, id ASC)
        unpaid_orders = Order.query.filter(
            Order.customer_id == customer_id,
            Order.payment_status.in_(["UNPAID", "PARTIALLY_PAID"]),
            Order.balance_amount > 0
        ).order_by(Order.order_date.asc(), Order.id.asc()).all()

        for order in unpaid_orders:
            if remaining <= D_ZERO:
                break
            due = to_dec(order.balance_amount)
            if due <= D_ZERO:
                continue
            take = min(due, remaining)
            alloc = PaymentAllocation(
                payment_id=cp.id,
                order_id=order.id,
                customer_id=customer_id,
                allocation_target="ORDER",
                allocation_kind="FIFO",
                amount=float(round2(take))
            )
            db.session.add(alloc)

            order.allocated_paid = float(round2(to_dec(order.allocated_paid or 0) + take))
            order.advance_paid = float(round2(to_dec(order.advance_paid or 0) + take))
            new_bal = round2(max(D_ZERO, due - take))
            order.balance_amount = float(new_bal)
            order.payment_status = "PAID" if new_bal <= D_ZERO else "PARTIALLY_PAID"

            remaining = round2(remaining - take)
            applied_total = round2(applied_total + take)

    cp.applied_amount = float(applied_total)
    cp.remaining_advance = float(remaining)
    sync_customer_balance(customer_id)
    log_audit("RECORD_PAYMENT", "CustomerPayment", cp.receipt_no,
              f"Customer #{customer_id}, Amt: Rs.{amt}, Applied: Rs.{applied_total}, RemAdv: Rs.{remaining}")
    return cp


def reverse_customer_payment(payment_id: int):
    """Admin-only atomic reversal of a CustomerPayment and all its FIFO allocations."""
    cp = CustomerPayment.query.get(payment_id)
    if not cp:
        raise ValueError("Payment record not found.")

    cust_id = cp.customer_id
    rno = cp.receipt_no

    # Check if this payment was used as advance adjustment on an order
    order_adj_allocs = PaymentAllocation.query.filter_by(payment_id=cp.id, allocation_kind="ORDER_ADJUST").all()
    if order_adj_allocs:
        raise ValueError("This deposit was already adjusted against an order. Cancel that order first to reverse.")

    # Restore dues on allocated orders
    for alloc in list(cp.allocations):
        if alloc.allocation_target == "ORDER" and alloc.order_id:
            order = Order.query.get(alloc.order_id)
            if order and order.payment_status != "CANCELLED":
                amt = to_dec(alloc.amount)
                order.allocated_paid = float(round2(max(D_ZERO, to_dec(order.allocated_paid or 0) - amt)))
                order.advance_paid = float(round2(max(D_ZERO, to_dec(order.advance_paid or 0) - amt)))
                new_bal = round2(max(D_ZERO, to_dec(order.grand_total) - to_dec(order.advance_paid)))
                order.balance_amount = float(new_bal)
                if new_bal <= D_ZERO and to_dec(order.grand_total) > D_ZERO:
                    order.payment_status = "PAID"
                elif to_dec(order.advance_paid) > D_ZERO:
                    order.payment_status = "PARTIALLY_PAID"
                else:
                    order.payment_status = "UNPAID"
        db.session.delete(alloc)

    db.session.delete(cp)
    db.session.flush()
    sync_customer_balance(cust_id)
    log_audit("REVERSE_PAYMENT", "CustomerPayment", rno, f"Reversed payment {rno} for Customer #{cust_id}")


def apply_order_advance_adjustment(order: Order, adjust_requested):
    """Consumes opening_advance first, then oldest CustomerPayments with remaining_advance > 0."""
    req = round2(adjust_requested)
    if req <= D_ZERO:
        return D_ZERO

    cust = Customer.query.get(order.customer_id)
    if not cust:
        return D_ZERO

    summary = get_customer_ledger_summary(cust.id)
    avail = to_dec(summary.get("advance_balance", 0))
    to_consume = min(req, avail, to_dec(order.grand_total))
    if to_consume <= D_ZERO:
        return D_ZERO

    remaining = to_consume

    # 1. Opening advance first
    ob_type = (cust.opening_balance_type or "COLLECT").upper()
    if ob_type == "PAY":
        ob_avail = round2(max(D_ZERO, to_dec(cust.opening_balance or 0) - to_dec(cust.opening_advance_used or 0)))
        if ob_avail > D_ZERO and remaining > D_ZERO:
            take = min(ob_avail, remaining)
            cust.opening_advance_used = float(round2(to_dec(cust.opening_advance_used or 0) + take))
            alloc = PaymentAllocation(
                payment_id=None,
                order_id=order.id,
                customer_id=cust.id,
                allocation_target="ORDER",
                allocation_kind="ORDER_ADJUST",
                amount=float(round2(take))
            )
            db.session.add(alloc)
            remaining = round2(remaining - take)

    # 2. Oldest CustomerPayment records with remaining_advance > 0
    adv_payments = CustomerPayment.query.filter(
        CustomerPayment.customer_id == cust.id,
        CustomerPayment.remaining_advance > 0
    ).order_by(CustomerPayment.payment_date.asc(), CustomerPayment.id.asc()).all()

    for p in adv_payments:
        if remaining <= D_ZERO:
            break
        p_rem = to_dec(p.remaining_advance)
        take = min(p_rem, remaining)
        p.remaining_advance = float(round2(p_rem - take))
        p.applied_amount = float(round2(to_dec(p.applied_amount or 0) + take))
        alloc = PaymentAllocation(
            payment_id=p.id,
            order_id=order.id,
            customer_id=cust.id,
            allocation_target="ORDER",
            allocation_kind="ORDER_ADJUST",
            amount=float(round2(take))
        )
        db.session.add(alloc)
        remaining = round2(remaining - take)

    consumed = round2(to_consume - remaining)
    order.deposit_adjusted = float(consumed)
    return consumed


# ----------------- VOID / CANCEL ORDER (ATOMIC REVERSAL) -----------------
def void_cancel_order(order_id: int):
    """
    Atomically cancels/voids an order:
    (1) converts direct order receipts into customer advance payment record (CANCEL_REFUND)
    (2) deletes linked payment_allocations and restores payment remaining_advance / opening_advance_used
    (3) deletes ORDER_AUTO / WALKIN_RETAIL stock-out transactions
    (4) resets linked credit_work_entries back to UNBILLED
    (5) sets order payment_status='CANCELLED', job_status='CANCELLED', balance_amount=0
    """
    order = Order.query.get(order_id)
    if not order:
        raise ValueError("Order not found.")
    if order.payment_status == "CANCELLED":
        raise ValueError("Order is already cancelled.")

    cust = Customer.query.get(order.customer_id)

    # 1. Convert direct receipts into CANCEL_REFUND advance credit
    direct_total = sum((to_dec(r.amount) for r in order.payments), D_ZERO)
    if direct_total > D_ZERO:
        rno = get_next_receipt_no("CANCEL_REFUND")
        refund_cp = CustomerPayment(
            receipt_no=rno,
            customer_id=order.customer_id,
            payment_type="CANCEL_REFUND",
            amount=float(round2(direct_total)),
            applied_amount=0.0,
            remaining_advance=float(round2(direct_total)),
            payment_mode="Advance Credit",
            reference_no=order.job_number,
            notes=f"Auto-converted receipt from cancelled order {order.job_number}",
            payment_date=date.today()
        )
        db.session.add(refund_cp)
    for r in list(order.payments):
        db.session.delete(r)

    # 2. Delete linked PaymentAllocations & restore remaining_advance
    allocs = PaymentAllocation.query.filter_by(order_id=order.id).all()
    for a in allocs:
        amt = to_dec(a.amount)
        if a.payment_id:
            cp = CustomerPayment.query.get(a.payment_id)
            if cp:
                cp.remaining_advance = float(round2(to_dec(cp.remaining_advance or 0) + amt))
                cp.applied_amount = float(round2(max(D_ZERO, to_dec(cp.applied_amount or 0) - amt)))
        elif a.allocation_kind == "ORDER_ADJUST" and cust:
            # Restore opening_advance_used
            cust.opening_advance_used = float(round2(max(D_ZERO, to_dec(cust.opening_advance_used or 0) - amt)))
        db.session.delete(a)

    # 3. Delete auto stock-out transactions
    StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(["ORDER_AUTO", "WALKIN_RETAIL"])
    ).delete(synchronize_session=False)

    # 4. Reset linked credit work entries back to UNBILLED
    cw_entries = CreditWorkEntry.query.filter_by(billed_order_id=order.id).all()
    for cw in cw_entries:
        cw.status = "UNBILLED"
        cw.billed_order_id = None

    # 5. Mark order cancelled
    order.deposit_adjusted = 0.0
    order.direct_paid = 0.0
    order.allocated_paid = 0.0
    order.advance_paid = 0.0
    order.balance_amount = 0.0
    order.payment_status = "CANCELLED"
    order.job_status = "CANCELLED"

    db.session.flush()
    sync_customer_balance(order.customer_id)
    log_audit("VOID_ORDER", "Order", order.job_number, f"Cancelled order {order.job_number}; refunded Rs.{direct_total} to advance")
    return order


# ----------------- SUPPLIER LEDGER -----------------
def get_supplier_ledger(supplier_id: int) -> dict:
    sup = Supplier.query.get(supplier_id)
    if not sup:
        return {}

    opening = round2(sup.opening_payable or 0)
    purchases = Purchase.query.filter_by(supplier_id=sup.id).order_by(Purchase.purchase_date.asc(), Purchase.id.asc()).all()
    payments = SupplierPayment.query.filter_by(supplier_id=sup.id).order_by(SupplierPayment.payment_date.asc(), SupplierPayment.id.asc()).all()

    total_purchases = sum((to_dec(p.grand_total) for p in purchases), D_ZERO)
    total_paid_on_pur = sum((to_dec(p.paid_amount) for p in purchases), D_ZERO)
    total_sup_payments = sum((to_dec(sp.amount) for sp in payments), D_ZERO)
    payable_balance = round2(max(D_ZERO, opening + total_purchases - total_paid_on_pur - total_sup_payments))

    rows = []
    if opening > D_ZERO:
        rows.append({"date": sup.created_at.date() if sup.created_at else date.today(), "ref": "OPENING", "particulars": "Opening Payable", "credit": float(opening), "debit": 0.0})
    for p in purchases:
        rows.append({"date": p.purchase_date, "ref": p.purchase_no, "particulars": f"Purchase: {p.description or p.bill_ref or 'Material'}", "credit": float(round2(p.grand_total)), "debit": 0.0})
        if to_dec(p.paid_amount) > D_ZERO:
            rows.append({"date": p.purchase_date, "ref": f"{p.purchase_no}-INIT", "particulars": "Paid at Purchase", "credit": 0.0, "debit": float(round2(p.paid_amount))})
    for sp in payments:
        rows.append({"date": sp.payment_date, "ref": f"SPAY-{sp.id:04d}", "particulars": f"Payment ({sp.payment_mode}) {sp.reference_no}", "credit": 0.0, "debit": float(round2(sp.amount))})

    rows.sort(key=lambda r: r["date"])
    running = D_ZERO
    for r in rows:
        running = round2(running + to_dec(r["credit"]) - to_dec(r["debit"]))
        r["running_balance"] = float(running)

    return {
        "supplier": sup,
        "opening_payable": float(opening),
        "total_purchases": float(round2(total_purchases)),
        "total_paid": float(round2(total_paid_on_pur + total_sup_payments)),
        "payable_balance": float(payable_balance),
        "rows": rows
    }


# ----------------- OPERATIONAL PROFIT & LOSS (NO GST REGISTERS) -----------------
def compute_operational_pnl(start_date=None, end_date=None) -> dict:
    o_q = Order.query.filter(Order.payment_status != "CANCELLED")
    e_q = Expense.query
    p_q = Purchase.query

    if start_date:
        o_q = o_q.filter(db.func.date(Order.order_date) >= start_date)
        e_q = e_q.filter(Expense.expense_date >= start_date)
        p_q = p_q.filter(Purchase.purchase_date >= start_date)
    if end_date:
        o_q = o_q.filter(db.func.date(Order.order_date) <= end_date)
        e_q = e_q.filter(Expense.expense_date <= end_date)
        p_q = p_q.filter(Purchase.purchase_date <= end_date)

    orders = o_q.all()
    expenses = e_q.all()
    purchases = p_q.all()

    net_sales = D_ZERO
    consumed_media_cost = D_ZERO
    printing_cost = D_ZERO
    incomplete_orders = []

    for o in orders:
        taxable = round2(max(D_ZERO, to_dec(o.subtotal) + to_dec(o.bill_design_charges or 0) - to_dec(o.discount)))
        net_sales += taxable
        consumed_media_cost += to_dec(o.media_cost or 0)
        printing_cost += to_dec(o.printing_cost or 0)
        if not o.costing_complete and len(o.flex_items) > 0:
            incomplete_orders.append(o)

    gross_profit = round2(net_sales - consumed_media_cost - printing_cost)

    expense_breakdown = {}
    total_expenses = D_ZERO
    for ex in expenses:
        amt = to_dec(ex.amount)
        total_expenses += amt
        expense_breakdown[ex.category] = float(round2(to_dec(expense_breakdown.get(ex.category, 0)) + amt))

    # Non-inventory purchases (purchases NOT linked to stock_item_id, avoiding double-counting!)
    non_inv_purchases = sum((to_dec(p.grand_total) for p in purchases if not p.stock_item_id), D_ZERO)

    net_profit = round2(gross_profit - total_expenses - non_inv_purchases)

    return {
        "order_count": len(orders),
        "net_sales": float(round2(net_sales)),
        "consumed_media_cost": float(round2(consumed_media_cost)),
        "printing_cost": float(round2(printing_cost)),
        "gross_profit": float(gross_profit),
        "total_expenses": float(round2(total_expenses)),
        "non_inv_purchases": float(round2(non_inv_purchases)),
        "net_profit": float(net_profit),
        "expense_breakdown": expense_breakdown,
        "incomplete_orders": incomplete_orders
    }


# ----------------- WHATSAPP TEMPLATES -----------------
def render_whatsapp_url(template_key: str, phone: str, context: dict) -> str:
    tpl = WhatsAppTemplate.query.filter_by(template_key=template_key).first()
    profile = CompanyProfile.query.first()
    company_name = profile.company_name if profile else "PRINTER FLEX ERP"

    default_body = "Namaste {customer}! Update from {company}."
    body = tpl.body if tpl else default_body

    safe_ctx = {
        "customer": context.get("customer", "Customer"),
        "invoice_no": context.get("invoice_no", ""),
        "receipt_no": context.get("receipt_no", ""),
        "date": context.get("date", date.today().strftime("%d-%b-%Y")),
        "total": context.get("total", "0.00"),
        "amount": context.get("amount", "0.00"),
        "due": context.get("due", "0.00"),
        "mode": context.get("mode", "Cash"),
        "company": company_name
    }
    try:
        text = body.format(**safe_ctx)
    except Exception:
        text = body

    clean_phone = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(clean_phone) == 10:
        clean_phone = "91" + clean_phone
    return f"https://wa.me/{clean_phone}?text={quote(text)}"
