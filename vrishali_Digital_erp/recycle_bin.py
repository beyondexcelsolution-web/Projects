import json
from datetime import datetime, date
from flask import session
from models import (
    db, Customer, CustomerMediaRate, Order, FlexOrderItem, DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, PaymentAllocation, CreditWorkEntry, Quotation, QuotationItem,
    StockItem, StockTransaction, PhysicalRoll, RollMediaMapping, MediaMaster, MediaRecipeItem,
    Supplier, Purchase, SupplierPayment, Expense,
    Employee, Attendance, SalaryPayout, EmployeeAdvance,
    DigitalSlabRate, OffsetBulkRate, MachineCounterLog, ProductPriceItem, DeletedRecord
)
from calculations import D_ZERO, to_dec, round2


def _current_username() -> str:
    try:
        return session.get("username") or "admin"
    except Exception:
        return "admin"


def serialize_row(obj) -> dict:
    """Serializes all SQLAlchemy column attributes of a row to a JSON-compatible dict."""
    out = {}
    for col in obj.__table__.columns:
        val = getattr(obj, col.name, None)
        if isinstance(val, datetime):
            out[col.name] = val.isoformat()
        elif isinstance(val, date):
            out[col.name] = val.isoformat()
        else:
            out[col.name] = val
    return out


def _coerce_col_value(col, val):
    if val is None:
        return None
    try:
        py_t = col.type.python_type
    except Exception:
        return val
    if py_t is datetime and isinstance(val, str):
        try:
            return datetime.fromisoformat(val)
        except Exception:
            return None
    if py_t is date and isinstance(val, str):
        try:
            return date.fromisoformat(val[:10])
        except Exception:
            return None
    return val


def build_model_from_dict(model_cls, data: dict, overrides: dict = None, skip_cols=None):
    skip = set(skip_cols or ("id",))
    ovr = overrides or {}
    kwargs = {}
    for col in model_cls.__table__.columns:
        if col.name in skip:
            continue
        if col.name in ovr:
            kwargs[col.name] = ovr[col.name]
        elif col.name in data:
            kwargs[col.name] = _coerce_col_value(col, data[col.name])
    return model_cls(**kwargs)


def archive_deleted_record(
    entity_type: str,
    obj,
    title: str,
    summary_info: str = "",
    amount: float = 0.0,
    company_id: str = "CASH",
    extra_children: dict = None,
) -> DeletedRecord:
    """Persists a full JSON snapshot of `obj` (and child records) into DeletedRecord before physical deletion."""
    payload = {
        "row": serialize_row(obj),
        "children": extra_children or {},
    }
    rec = DeletedRecord(
        entity_type=entity_type,
        original_id=getattr(obj, "id", None),
        company_id=(company_id or getattr(obj, "company_id", None) or "CASH").upper(),
        title=(title or f"{entity_type} #{getattr(obj, 'id', '')}")[:200],
        summary_info=(summary_info or "")[:300],
        amount=float(round2(amount or 0.0)),
        payload_json=json.dumps(payload),
        deleted_by=_current_username(),
        deleted_at=datetime.utcnow(),
    )
    db.session.add(rec)
    return rec


def snapshot_order_children(order: Order) -> dict:
    return {
        "customer_name": order.customer.name if order.customer else "",
        "flex_items": [serialize_row(x) for x in order.flex_items],
        "digital_items": [serialize_row(x) for x in order.digital_items],
        "offset_items": [serialize_row(x) for x in order.offset_items],
        "other_items": [serialize_row(x) for x in order.other_items],
        "payments": [serialize_row(x) for x in order.payments],
        "credit_work_ids": [cw.id for cw in CreditWorkEntry.query.filter_by(billed_order_id=order.id).all()],
    }


def snapshot_purchase_children(pur: Purchase) -> dict:
    pur_txns = StockTransaction.query.filter(
        StockTransaction.ref_id == pur.id,
        StockTransaction.source.in_(["PURCHASE", "PURCHASE_ROLL_BILL"]),
    ).all()
    txns_ser = []
    for t in pur_txns:
        d = serialize_row(t)
        d["_stock_item_name"] = t.stock_item.name if t.stock_item else ""
        txns_ser.append(d)
    return {
        "supplier_name": pur.supplier.name if pur.supplier else "",
        "stock_txns": txns_ser,
    }


def snapshot_customer_children(cust: Customer) -> dict:
    orders_ser = []
    for o in cust.orders:
        orders_ser.append({
            "row": serialize_row(o),
            "children": snapshot_order_children(o),
        })
    payments_ser = []
    for cp in cust.customer_payments:
        payments_ser.append({
            "row": serialize_row(cp),
            "allocations": [serialize_row(a) for a in cp.allocations],
        })
    return {
        "media_rates": [serialize_row(r) for r in cust.media_rates],
        "orders": orders_ser,
        "customer_payments": payments_ser,
        "credit_works": [serialize_row(cw) for cw in CreditWorkEntry.query.filter_by(customer_id=cust.id).all()],
        "quotations": [
            {"row": serialize_row(qt), "items": [serialize_row(it) for it in (qt.items or [])]}
            for qt in Quotation.query.filter_by(customer_id=cust.id).all()
        ],
    }


def snapshot_supplier_children(sup: Supplier) -> dict:
    purchases_ser = []
    for p in sup.purchases:
        purchases_ser.append({
            "row": serialize_row(p),
            "children": snapshot_purchase_children(p),
        })
    return {
        "purchases": purchases_ser,
        "payments": [serialize_row(sp) for sp in sup.payments],
    }


def snapshot_stock_item_children(it: StockItem) -> dict:
    return {
        "transactions": [serialize_row(t) for t in it.transactions],
        "physical_rolls": [serialize_row(pr) for pr in it.physical_rolls],
        "mappings": [serialize_row(m) for m in it.mappings],
    }


def snapshot_employee_children(emp: Employee) -> dict:
    return {
        "attendances": [serialize_row(a) for a in emp.attendances],
        "advances": [serialize_row(a) for a in emp.advances],
        "salaries": [serialize_row(s) for s in emp.salaries],
    }


def _unique_code(model_cls, col_attr, base_val: str, suffix_id: int) -> str:
    val = (base_val or "").strip()
    if not val:
        return f"REC-R{suffix_id}"
    exists = model_cls.query.filter(col_attr == val).first()
    if not exists:
        return val
    candidate = f"{val}-R{suffix_id}"
    n = 1
    while model_cls.query.filter(col_attr == candidate).first():
        n += 1
        candidate = f"{val}-R{suffix_id}-{n}"
    return candidate


def _restore_order_tree(row_data: dict, children: dict, customer_id: int, rec_id: int) -> Order:
    import services
    job_no = _unique_code(Order, Order.job_number, row_data.get("job_number") or "JOB-R", rec_id)
    direct_sum = sum((to_dec(p.get("amount") or 0) for p in children.get("payments", [])), D_ZERO)
    grand_d = to_dec(row_data.get("grand_total") or 0)
    adv_paid = round2(min(grand_d, direct_sum)) if grand_d > D_ZERO else round2(direct_sum)
    bal_d = round2(max(D_ZERO, grand_d - adv_paid))
    if bal_d <= D_ZERO and grand_d > D_ZERO:
        p_status = "PAID"
    elif adv_paid > D_ZERO:
        p_status = "PARTIALLY_PAID"
    else:
        p_status = "UNPAID"

    order = build_model_from_dict(Order, row_data, overrides={
        "job_number": job_no,
        "customer_id": customer_id,
        "deposit_adjusted": 0.0,
        "allocated_paid": 0.0,
        "direct_paid": float(round2(direct_sum)),
        "advance_paid": float(adv_paid),
        "balance_amount": float(bal_d),
        "payment_status": p_status if row_data.get("payment_status") != "CANCELLED" else "CANCELLED",
    })
    db.session.add(order)
    db.session.flush()

    for fi_d in children.get("flex_items", []):
        sid = fi_d.get("stock_item_id")
        if sid and not db.session.get(StockItem, sid):
            sid = None
        db.session.add(build_model_from_dict(FlexOrderItem, fi_d, overrides={"order_id": order.id, "stock_item_id": sid}))
    for di_d in children.get("digital_items", []):
        db.session.add(build_model_from_dict(DigitalOrderItem, di_d, overrides={"order_id": order.id}))
    for oi_d in children.get("offset_items", []):
        db.session.add(build_model_from_dict(OffsetOrderItem, oi_d, overrides={"order_id": order.id}))
    for oth_d in children.get("other_items", []):
        sid = oth_d.get("stock_item_id")
        if sid and not db.session.get(StockItem, sid):
            sid = None
        db.session.add(build_model_from_dict(OtherOrderItem, oth_d, overrides={"order_id": order.id, "stock_item_id": sid}))
    for pay_d in children.get("payments", []):
        db.session.add(build_model_from_dict(PaymentReceipt, pay_d, overrides={"order_id": order.id}))

    for cw_id in children.get("credit_work_ids", []):
        cw = db.session.get(CreditWorkEntry, cw_id)
        if cw and cw.status == "UNBILLED":
            services.clear_credit_work_stock(cw.id, sync_rolls=False)
            cw.status = "BILLED"
            cw.billed_order_id = order.id

    db.session.flush()
    if order.payment_status != "CANCELLED":
        services.auto_consume_roll_stock(order)
    return order


def _restore_purchase_tree(row_data: dict, children: dict, supplier_id: int, rec_id: int) -> Purchase:
    import services
    p_no = _unique_code(Purchase, Purchase.purchase_no, row_data.get("purchase_no") or "PUR-R", rec_id)
    sid_main = row_data.get("stock_item_id")
    if sid_main and not db.session.get(StockItem, sid_main):
        sid_main = None
    pur = build_model_from_dict(Purchase, row_data, overrides={
        "purchase_no": p_no,
        "supplier_id": supplier_id,
        "stock_item_id": sid_main,
    })
    db.session.add(pur)
    db.session.flush()

    affected = set()
    for tx_d in children.get("stock_txns", []):
        sid = tx_d.get("stock_item_id")
        st = db.session.get(StockItem, sid) if sid else None
        if not st and tx_d.get("_stock_item_name"):
            st = StockItem.query.filter(
                db.func.lower(StockItem.name) == tx_d["_stock_item_name"].strip().lower(),
                StockItem.is_active == True,
            ).first()
        if st:
            db.session.add(build_model_from_dict(StockTransaction, tx_d, overrides={
                "stock_item_id": st.id,
                "ref_id": pur.id,
            }))
            affected.add(st.id)
    db.session.flush()
    for aid in affected:
        services.sync_physical_rolls_remaining(aid)
    return pur


def _restore_customer_payment_tree(row_data: dict, allocs: list, customer_id: int, rec_id: int, order_id_map: dict = None) -> CustomerPayment:
    rno = _unique_code(CustomerPayment, CustomerPayment.receipt_no, row_data.get("receipt_no") or "PAY-R", rec_id)
    cp = build_model_from_dict(CustomerPayment, row_data, overrides={
        "receipt_no": rno,
        "customer_id": customer_id,
        "applied_amount": 0.0,
        "remaining_advance": float(row_data.get("amount") or 0.0),
    })
    db.session.add(cp)
    db.session.flush()

    applied_tot = D_ZERO
    for al_d in allocs or []:
        target = al_d.get("allocation_target")
        orig_oid = al_d.get("order_id")
        new_oid = order_id_map.get(orig_oid) if (order_id_map and orig_oid in order_id_map) else orig_oid
        amt_d = to_dec(al_d.get("amount") or 0)
        if amt_d <= D_ZERO:
            continue
        if target == "ORDER" and new_oid:
            ord_obj = db.session.get(Order, new_oid)
            if not ord_obj or ord_obj.payment_status == "CANCELLED":
                continue
            db.session.add(build_model_from_dict(PaymentAllocation, al_d, overrides={
                "payment_id": cp.id,
                "customer_id": customer_id,
                "order_id": ord_obj.id,
            }))
            if al_d.get("allocation_kind") == "ORDER_ADJUST":
                ord_obj.deposit_adjusted = float(round2(to_dec(ord_obj.deposit_adjusted or 0) + amt_d))
            else:
                ord_obj.allocated_paid = float(round2(to_dec(ord_obj.allocated_paid or 0) + amt_d))
            ord_obj.advance_paid = float(round2(to_dec(ord_obj.advance_paid or 0) + amt_d))
            new_bal = round2(max(D_ZERO, to_dec(ord_obj.grand_total) - to_dec(ord_obj.advance_paid)))
            ord_obj.balance_amount = float(new_bal)
            if new_bal <= D_ZERO and to_dec(ord_obj.grand_total) > D_ZERO:
                ord_obj.payment_status = "PAID"
            elif to_dec(ord_obj.advance_paid) > D_ZERO:
                ord_obj.payment_status = "PARTIALLY_PAID"
            applied_tot += amt_d
        elif target == "OPENING_BALANCE":
            db.session.add(build_model_from_dict(PaymentAllocation, al_d, overrides={
                "payment_id": cp.id,
                "customer_id": customer_id,
                "order_id": None,
            }))
            applied_tot += amt_d

    cp.applied_amount = float(round2(applied_tot))
    cp.remaining_advance = float(round2(max(D_ZERO, to_dec(cp.amount) - applied_tot)))
    return cp


def restore_deleted_record(rec_id: int) -> DeletedRecord:
    """Restores a DeletedRecord snapshot back into active ERP tables with full ledger & stock sync."""
    import services

    rec = db.session.get(DeletedRecord, rec_id)
    if not rec:
        raise ValueError("Deleted log entry not found.")
    if rec.restored_at is not None:
        raise ValueError(f"'{rec.title}' was already restored.")

    payload = json.loads(rec.payload_json or "{}")
    row = payload.get("row") or {}
    children = payload.get("children") or {}
    etype = rec.entity_type
    new_id = None

    if etype == "Order":
        cid = row.get("customer_id")
        if not cid or not db.session.get(Customer, cid):
            raise ValueError("Original customer does not exist (deleted). Restore the Customer first.")
        order = _restore_order_tree(row, children, cid, rec.id)
        services.sync_customer_balance(cid)
        new_id = order.id

    elif etype == "Customer":
        cust = build_model_from_dict(Customer, row, overrides={"current_balance": 0.0})
        db.session.add(cust)
        db.session.flush()
        for mr_d in children.get("media_rates", []):
            db.session.add(build_model_from_dict(CustomerMediaRate, mr_d, overrides={"customer_id": cust.id}))
        for qt_pack in children.get("quotations", []):
            qt_d = qt_pack.get("row", qt_pack)
            qno = _unique_code(Quotation, Quotation.quote_number, qt_d.get("quote_number") or "QT-R", rec.id)
            qt_obj = build_model_from_dict(Quotation, qt_d, overrides={
                "quote_number": qno, "customer_id": cust.id, "converted_order_id": None,
            })
            db.session.add(qt_obj)
            db.session.flush()
            for qti_d in (qt_pack.get("items", []) if isinstance(qt_pack, dict) else []):
                db.session.add(build_model_from_dict(QuotationItem, qti_d, overrides={"quotation_id": qt_obj.id}))
        order_id_map = {}
        for o_pack in children.get("orders", []):
            o_row = o_pack.get("row") or {}
            orig_oid = o_row.get("id")
            o_obj = _restore_order_tree(o_row, o_pack.get("children") or {}, cust.id, rec.id)
            if orig_oid:
                order_id_map[orig_oid] = o_obj.id
        for cw_d in children.get("credit_works", []):
            sid = cw_d.get("stock_item_id")
            if sid and not db.session.get(StockItem, sid):
                sid = None
            orig_boid = cw_d.get("billed_order_id")
            new_boid = order_id_map.get(orig_boid) if orig_boid in order_id_map else None
            cw = build_model_from_dict(CreditWorkEntry, cw_d, overrides={
                "customer_id": cust.id, "stock_item_id": sid, "billed_order_id": new_boid,
            })
            db.session.add(cw)
            db.session.flush()
            if cw.status == "UNBILLED":
                services.auto_consume_credit_work_stock(cw)
        for cp_pack in children.get("customer_payments", []):
            _restore_customer_payment_tree(
                cp_pack.get("row") or {}, cp_pack.get("allocations") or [], cust.id, rec.id, order_id_map
            )
        db.session.flush()
        services.sync_customer_balance(cust.id)
        new_id = cust.id

    elif etype == "CustomerPayment":
        cid = row.get("customer_id")
        if not cid or not db.session.get(Customer, cid):
            raise ValueError("Original customer does not exist. Restore the Customer first.")
        cp = _restore_customer_payment_tree(row, children.get("allocations") or [], cid, rec.id)
        db.session.flush()
        services.sync_customer_balance(cid)
        new_id = cp.id

    elif etype == "Quotation":
        cid = row.get("customer_id")
        if cid and not db.session.get(Customer, cid):
            raise ValueError("Original customer does not exist. Restore the Customer first.")
        qno = _unique_code(Quotation, Quotation.quote_number, row.get("quote_number") or "QT-R", rec.id)
        conv_oid = row.get("converted_order_id")
        if conv_oid and not db.session.get(Order, conv_oid):
            conv_oid = None
        qt = build_model_from_dict(Quotation, row, overrides={
            "quote_number": qno,
            "converted_order_id": conv_oid,
            "status": row.get("status") if (conv_oid or row.get("status") != "CONVERTED") else "OPEN",
        })
        db.session.add(qt)
        db.session.flush()
        for qti_d in children.get("items", []):
            db.session.add(build_model_from_dict(QuotationItem, qti_d, overrides={"quotation_id": qt.id}))
        db.session.flush()
        new_id = qt.id

    elif etype == "CreditWorkEntry":
        cid = row.get("customer_id")
        if not cid or not db.session.get(Customer, cid):
            raise ValueError("Original customer does not exist. Restore the Customer first.")
        sid = row.get("stock_item_id")
        if sid and not db.session.get(StockItem, sid):
            sid = None
        boid = row.get("billed_order_id")
        if boid and not db.session.get(Order, boid):
            boid = None
        cw = build_model_from_dict(CreditWorkEntry, row, overrides={
            "stock_item_id": sid,
            "billed_order_id": boid,
            "status": row.get("status") if (boid or row.get("status") != "BILLED") else "UNBILLED",
        })
        db.session.add(cw)
        db.session.flush()
        if cw.status == "UNBILLED":
            services.auto_consume_credit_work_stock(cw)
        new_id = cw.id

    elif etype == "Purchase":
        sup_id = row.get("supplier_id")
        if not sup_id or not db.session.get(Supplier, sup_id):
            raise ValueError("Original supplier does not exist. Restore the Supplier first.")
        pur = _restore_purchase_tree(row, children, sup_id, rec.id)
        new_id = pur.id

    elif etype == "Supplier":
        sup = build_model_from_dict(Supplier, row)
        db.session.add(sup)
        db.session.flush()
        pur_map = {}
        for p_pack in children.get("purchases", []):
            p_row = p_pack.get("row") or {}
            orig_pid = p_row.get("id")
            pur_obj = _restore_purchase_tree(p_row, p_pack.get("children") or {}, sup.id, rec.id)
            if orig_pid:
                pur_map[orig_pid] = pur_obj.id
        for sp_d in children.get("payments", []):
            orig_pid = sp_d.get("purchase_id")
            new_pid = pur_map.get(orig_pid) if orig_pid in pur_map else None
            db.session.add(build_model_from_dict(SupplierPayment, sp_d, overrides={
                "supplier_id": sup.id, "purchase_id": new_pid,
            }))
        db.session.flush()
        new_id = sup.id

    elif etype == "SupplierPayment":
        sup_id = row.get("supplier_id")
        if not sup_id or not db.session.get(Supplier, sup_id):
            raise ValueError("Original supplier does not exist. Restore the Supplier first.")
        pid = row.get("purchase_id")
        if pid and not db.session.get(Purchase, pid):
            pid = None
        sp = build_model_from_dict(SupplierPayment, row, overrides={"purchase_id": pid})
        db.session.add(sp)
        db.session.flush()
        new_id = sp.id

    elif etype == "StockItem":
        it = build_model_from_dict(StockItem, row)
        db.session.add(it)
        db.session.flush()
        for tx_d in children.get("transactions", []):
            db.session.add(build_model_from_dict(StockTransaction, tx_d, overrides={"stock_item_id": it.id}))
        for pr_d in children.get("physical_rolls", []):
            db.session.add(build_model_from_dict(PhysicalRoll, pr_d, overrides={"stock_item_id": it.id}))
        for mp_d in children.get("mappings", []):
            db.session.add(build_model_from_dict(RollMediaMapping, mp_d, overrides={"stock_item_id": it.id}))
        db.session.flush()
        services.sync_physical_rolls_remaining(it.id)
        new_id = it.id

    elif etype == "StockTransaction":
        sid = row.get("stock_item_id")
        if not sid or not db.session.get(StockItem, sid):
            raise ValueError("Original Stock Item does not exist. Restore the Stock Item first.")
        txn = build_model_from_dict(StockTransaction, row)
        db.session.add(txn)
        db.session.flush()
        services.sync_physical_rolls_remaining(sid)
        new_id = txn.id

    elif etype == "Expense":
        ex = build_model_from_dict(Expense, row)
        db.session.add(ex)
        db.session.flush()
        new_id = ex.id

    elif etype == "MediaMaster":
        med = build_model_from_dict(MediaMaster, row)
        db.session.add(med)
        db.session.flush()
        for r_d in children.get("recipe_items", []):
            sid = r_d.get("stock_item_id")
            if sid and not db.session.get(StockItem, sid):
                sid = None
            if sid or r_d.get("media_cost_override") is not None or (r_d.get("print_charge") or 0) > 0 or (r_d.get("ink_cost_rate") or 0) > 0:
                db.session.add(build_model_from_dict(MediaRecipeItem, r_d, overrides={
                    "media_id": med.id, "stock_item_id": sid,
                }))
        db.session.flush()
        new_id = med.id

    elif etype == "Employee":
        emp = build_model_from_dict(Employee, row)
        db.session.add(emp)
        db.session.flush()
        for a_d in children.get("attendances", []):
            db.session.add(build_model_from_dict(Attendance, a_d, overrides={"employee_id": emp.id}))
        for adv_d in children.get("advances", []):
            db.session.add(build_model_from_dict(EmployeeAdvance, adv_d, overrides={"employee_id": emp.id}))
        for s_d in children.get("salaries", []):
            db.session.add(build_model_from_dict(SalaryPayout, s_d, overrides={"employee_id": emp.id}))
        db.session.flush()
        new_id = emp.id

    elif etype == "SalaryPayout":
        emp_id = row.get("employee_id")
        if not emp_id or not db.session.get(Employee, emp_id):
            raise ValueError("Original employee does not exist. Restore the Employee first.")
        sp = build_model_from_dict(SalaryPayout, row)
        db.session.add(sp)
        adv_adj = round(float(sp.advance_adjusted or 0), 2)
        if adv_adj > 0:
            rem = adv_adj
            advs = EmployeeAdvance.query.filter(
                EmployeeAdvance.employee_id == emp_id,
                EmployeeAdvance.status != "SETTLED",
            ).order_by(EmployeeAdvance.advance_date.asc(), EmployeeAdvance.id.asc()).all()
            for a in advs:
                if rem <= 0.005:
                    break
                pend = round(max(0.0, float(a.amount or 0) - float(a.recovered_amount or 0)), 2)
                if pend <= 0.005:
                    continue
                take = round(min(rem, pend), 2)
                a.recovered_amount = round(float(a.recovered_amount or 0) + take, 2)
                a.status = "SETTLED" if a.recovered_amount >= float(a.amount or 0) - 0.005 else "PARTIAL"
                rem = round(rem - take, 2)
        db.session.flush()
        new_id = sp.id

    elif etype == "EmployeeAdvance":
        emp_id = row.get("employee_id")
        if not emp_id or not db.session.get(Employee, emp_id):
            raise ValueError("Original employee does not exist. Restore the Employee first.")
        adv = build_model_from_dict(EmployeeAdvance, row)
        db.session.add(adv)
        db.session.flush()
        new_id = adv.id

    elif etype == "Attendance":
        emp_id = row.get("employee_id")
        if not emp_id or not db.session.get(Employee, emp_id):
            raise ValueError("Original employee does not exist. Restore the Employee first.")
        att_dt_str = row.get("att_date")
        att_dt = date.fromisoformat(att_dt_str[:10]) if isinstance(att_dt_str, str) else date.today()
        existing = Attendance.query.filter_by(employee_id=emp_id, att_date=att_dt).first()
        if existing:
            existing.status = row.get("status", "PRESENT")
            existing.notes = row.get("notes", "")
            new_id = existing.id
        else:
            att = build_model_from_dict(Attendance, row)
            db.session.add(att)
            db.session.flush()
            new_id = att.id

    elif etype == "MachineCounterLog":
        ml = build_model_from_dict(MachineCounterLog, row)
        db.session.add(ml)
        db.session.flush()
        new_id = ml.id

    elif etype == "ProductPriceItem":
        pi = build_model_from_dict(ProductPriceItem, row)
        db.session.add(pi)
        db.session.flush()
        new_id = pi.id

    elif etype == "DigitalSlabRate":
        ds = build_model_from_dict(DigitalSlabRate, row)
        db.session.add(ds)
        db.session.flush()
        new_id = ds.id

    elif etype == "OffsetBulkRate":
        ob = build_model_from_dict(OffsetBulkRate, row)
        db.session.add(ob)
        db.session.flush()
        new_id = ob.id

    else:
        raise ValueError(f"Unsupported restore entity type: {etype}")

    rec.restored_at = datetime.utcnow()
    rec.restored_by = _current_username()
    rec.restored_new_id = new_id
    services.log_audit("RESTORE_DELETED", etype, str(new_id or rec.original_id or ""), f"Restored '{rec.title}' from Deleted Logs (#{rec.id})")
    return rec
