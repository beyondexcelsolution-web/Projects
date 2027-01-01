from datetime import datetime, date
from decimal import Decimal
from urllib.parse import quote
from flask import session
from models import (
    db, Customer, CustomerMediaRate, Order, FlexOrderItem, DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, PaymentAllocation, CreditWorkEntry, Quotation,
    StockItem, StockTransaction, PhysicalRoll, RollMediaMapping, MediaMaster, MediaRecipeItem,
    Supplier, Purchase, SupplierPayment, Expense, CompanyProfile, WhatsAppTemplate, AuditLog,
    Employee, Attendance, SalaryPayout, EmployeeAdvance,
    DigitalSlabRate, OffsetBulkRate, MachineCounterLog, ProductPriceItem, DeletedRecord
)
from calculations import (
    D_ZERO, to_dec, round2, round4, f2,
    calc_sqft, calc_roll_consumption_breakdown, calc_roll_consumption_sqft, calc_weighted_avg_cost
)
import recycle_bin


def get_active_company_id() -> str:
    """Returns client's chosen book ('CASH' for Cash/Non-GST, 'GST' for GST Tax Book)."""
    co = session.get("active_company")
    if co in ("CASH", "GST"):
        return co
    try:
        prof = CompanyProfile.query.first()
        if prof and prof.active_company in ("CASH", "GST"):
            return prof.active_company
    except Exception:
        pass
    return "CASH"


def get_walkin_ca_name(company=None) -> str:
    """Returns the user-configured common CA account name for Walk-in invoices."""
    prof = company or CompanyProfile.query.first()
    name = (getattr(prof, "walkin_ca_name", None) or "").strip()
    return name or "Walk-in Customer"


def get_or_create_walkin_ca_customer() -> Customer:
    """Returns the single shared Customer ledger account used to group all Walk-in invoices for CA."""
    ca_name = get_walkin_ca_name()
    walkin = Customer.query.filter(
        Customer.phone == "0000000000",
        Customer.company_name == "CA Walk-in Account"
    ).first()
    if not walkin:
        walkin = Customer.query.filter(
            db.func.lower(Customer.name).in_(["walk-in customer", ca_name.lower()])
        ).first()
    if not walkin:
        walkin = Customer(
            name=ca_name,
            company_name="CA Walk-in Account",
            client_type="CASH",
            phone="0000000000",
            opening_balance=0.0,
            current_balance=0.0,
            notes="Single grouped customer account for Walk-in counter sales (CA Report)."
        )
        db.session.add(walkin)
        db.session.flush()
    elif walkin.name != ca_name:
        walkin.name = ca_name
    return walkin


def get_order_customer_display(order, for_ca: bool = False) -> dict:
    """Returns customer display fields: proper individual buyer for Invoice Print/PDF, or common CA name for CA/Sales exports."""
    is_walkin = bool(getattr(order, "is_walkin", False) or (getattr(order, "source_type", "") == "WALKIN"))
    ca_name = get_walkin_ca_name()
    cust = order.customer if order else None
    if not is_walkin and cust and cust.phone == "0000000000" and (cust.company_name == "CA Walk-in Account" or cust.name.lower() == ca_name.lower()):
        is_walkin = True

    if for_ca and is_walkin:
        return {
            "is_walkin": True,
            "name": ca_name,
            "phone": cust.phone if cust else "0000000000",
            "address": "",
            "gstin": (getattr(order, "walkin_customer_gstin", "") or "").strip() or (cust.gstin if cust and cust.gstin else ""),
            "ca_name": ca_name,
            "buyer_name": (getattr(order, "walkin_customer_name", "") or "").strip(),
        }

    if is_walkin:
        w_name = (getattr(order, "walkin_customer_name", "") or "").strip()
        w_phone = (getattr(order, "walkin_customer_phone", "") or "").strip()
        w_addr = (getattr(order, "walkin_customer_address", "") or "").strip()
        w_gst = (getattr(order, "walkin_customer_gstin", "") or "").strip()
        return {
            "is_walkin": True,
            "name": w_name or (cust.name if cust else ca_name),
            "phone": w_phone or (cust.phone if cust and cust.phone != "0000000000" else ""),
            "address": w_addr or (cust.address if cust else ""),
            "gstin": w_gst or (cust.gstin if cust else ""),
            "ca_name": ca_name,
            "buyer_name": w_name,
        }

    return {
        "is_walkin": False,
        "name": cust.name if cust else ca_name,
        "phone": cust.phone if cust else "",
        "address": cust.address if cust else "",
        "gstin": cust.gstin if cust else "",
        "ca_name": cust.name if cust else ca_name,
        "buyer_name": cust.name if cust else "",
    }


def get_book_profile(company_id: str = None) -> dict:
    """Returns normalized firm name, prefix, address, state, gstin, bank, printing cost for CASH or GST book."""
    co = (company_id or get_active_company_id() or "CASH").upper()
    prof = CompanyProfile.query.first()
    if not prof:
        return {
            "company_id": co,
            "name": "Vrishali Digital (GST)" if co == "GST" else "Vrishali Digital",
            "tagline": "GST Tax Invoice Book" if co == "GST" else "Cash / Non-GST Book",
            "phone": "",
            "email": "",
            "address": "",
            "state": "Maharashtra",
            "gstin": "",
            "upi_id": "",
            "bank_details": "",
            "terms": "",
            "prefix": "VD-G" if co == "GST" else "VD-C",
            "printing_cost_per_sqft": 0.0,
            "ink_cost_per_sqft": 0.0,
            "default_gst_rate": 18.0,
        }
    cash_print_cost = float(prof.printing_cost_per_sqft) if prof.printing_cost_per_sqft is not None else 0.0
    gst_print_cost = float(prof.gst_printing_cost_per_sqft) if prof.gst_printing_cost_per_sqft is not None else cash_print_cost
    ink_cost = float(prof.ink_cost_per_sqft) if getattr(prof, "ink_cost_per_sqft", None) is not None else 0.0
    if co == "GST":
        return {
            "company_id": "GST",
            "name": prof.gst_company_name or (f"{prof.company_name} (GST)" if prof.company_name else "Vrishali Digital (GST)"),
            "tagline": "GST Tax Invoice Book",
            "phone": prof.gst_phone or prof.phone or "",
            "email": prof.email or "",
            "address": prof.gst_address or prof.address or "",
            "state": prof.gst_state or prof.state or "Maharashtra",
            "gstin": prof.gstin or "",
            "upi_id": prof.upi_id or "",
            "bank_details": prof.gst_bank_details or prof.bank_details or "",
            "terms": prof.terms or "",
            "prefix": (prof.gst_invoice_prefix or "VD-G").strip().upper(),
            "printing_cost_per_sqft": gst_print_cost,
            "ink_cost_per_sqft": ink_cost,
            "default_gst_rate": float(prof.default_gst_rate if prof.default_gst_rate is not None else 18.0),
        }
    return {
        "company_id": "CASH",
        "name": prof.company_name or "Vrishali Digital",
        "tagline": prof.tagline or "Cash / Non-GST Book",
        "phone": prof.phone or "",
        "email": prof.email or "",
        "address": prof.address or "",
        "state": prof.state or "Maharashtra",
        "gstin": prof.gstin or "",
        "upi_id": prof.upi_id or "",
        "bank_details": prof.bank_details or "",
        "terms": prof.terms or "",
        "prefix": (prof.invoice_prefix or "VD-C").strip().upper(),
        "printing_cost_per_sqft": cash_print_cost,
        "ink_cost_per_sqft": ink_cost,
        "default_gst_rate": 0.0,
    }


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
def infer_stock_type(item: StockItem) -> str:
    st = (getattr(item, "stock_type", "") or "").strip().title()
    if st in ("Roll", "Sheet", "Piece", "Liquid"):
        return st
    u = (item.unit or "").lower()
    cat = (item.category or "").lower()
    if "sheet" in u or "sheet" in cat or "board" in cat:
        return "Sheet"
    if "ltr" in u or "litre" in u or "liter" in u or "ink" in cat:
        return "Liquid"
    if "pc" in u or "piece" in u or "nos" in u:
        return "Piece"
    return "Roll"


def get_canonical_stock_unit(item: StockItem) -> str:
    stype = infer_stock_type(item)
    if stype == "Sheet":
        return "Sheet"
    if stype == "Piece":
        return "Piece"
    if stype == "Liquid":
        return "Litre"
    return "Sq.ft."


def get_stock_item_metrics(item: StockItem):
    txns = StockTransaction.query.filter_by(stock_item_id=item.id).order_by(StockTransaction.txn_date.asc(), StockTransaction.id.asc()).all()
    bal = to_dec(item.opening_qty)
    ins_total = D_ZERO
    outs_total = D_ZERO
    in_list = []
    for t in txns:
        q = to_dec(t.quantity)
        if t.txn_type == "IN":
            bal += q
            ins_total += q
            in_list.append((q, to_dec(t.cost_amount)))
        elif t.txn_type == "OUT":
            bal -= q
            outs_total += q
        elif t.txn_type == "ADJUST":
            bal += q
            if q >= D_ZERO:
                ins_total += q
            else:
                outs_total += abs(q)

    wavg = calc_weighted_avg_cost(item.opening_qty, item.purchase_rate, in_list)
    stype = infer_stock_type(item)
    canon_unit = get_canonical_stock_unit(item)
    area_per_sheet = float(to_dec(getattr(item, "sheet_width_ft", 0) or 0) * to_dec(getattr(item, "sheet_length_ft", 0) or 0))
    rw = getattr(item, "roll_width_m", 0) or 0
    rl = getattr(item, "roll_length_m", 0) or 0
    rw_ft = round(float(rw) * 3.28084, 2) if (rw > 0 and stype == "Roll") else 0.0

    # Fallback when opening stock / IN txns had no cost recorded yet, using stored purchase_rate or Roll/Sheet unit_price
    if wavg <= D_ZERO:
        pr_dec = max(D_ZERO, to_dec(getattr(item, "purchase_rate", 0) or 0))
        up_dec = max(D_ZERO, to_dec(getattr(item, "unit_price", 0) or 0))
        if pr_dec > D_ZERO:
            wavg = pr_dec
        elif up_dec > D_ZERO:
            if stype == "Roll":
                if canon_unit.lower() == "meter" and to_dec(rl) > D_ZERO:
                    wavg = round4(up_dec / to_dec(rl))
                elif rw_ft > 0 and rl > 0:
                    area_one = to_dec(rw_ft) * to_dec(rl) * Decimal("3.28084")
                    if area_one > D_ZERO:
                        wavg = round4(up_dec / area_one)
                elif to_dec(getattr(item, "opening_pack_qty", 0) or 0) > D_ZERO and to_dec(item.opening_qty or 0) > D_ZERO:
                    wavg = round4((up_dec * to_dec(item.opening_pack_qty)) / to_dec(item.opening_qty))
            elif stype == "Liquid":
                pack_l = max(Decimal("0.01"), to_dec(getattr(item, "pack_size_ltr", 1) or 1))
                wavg = round4(up_dec / pack_l)
            else:
                wavg = up_dec

    valuation = round2(max(D_ZERO, bal) * wavg)
    is_low = float(bal) <= float(item.min_stock or 0)
    if stype == "Sheet":
        avail_sqft = float(round2(max(D_ZERO, bal) * to_dec(area_per_sheet)))
        spec = f"{getattr(item, 'thickness_mm', 0) or 0:g}mm · {getattr(item, 'sheet_width_ft', 0) or 0:g}×{getattr(item, 'sheet_length_ft', 0) or 0:g} ft" if (item.sheet_width_ft and item.sheet_length_ft) else "Sheet"
    elif stype == "Roll":
        avail_sqft = float(round2(max(D_ZERO, bal)))
        spec = f"{rw_ft:g} ft × {rl:g} Mtr" if (rw_ft and rl) else f"Gap {item.roll_gap_inches or 0:g} in"
    else:
        avail_sqft = None
        spec = "—"

    gst_pct = float(item.gst_rate if getattr(item, "gst_rate", None) is not None else 18.0)
    landed_cost = float(round2(wavg * (Decimal("1") + to_dec(gst_pct) / Decimal("100"))))

    return {
        "opening": float(round2(item.opening_qty or 0)),
        "in_qty": float(round2(ins_total)),
        "out_qty": float(round2(outs_total)),
        "balance": float(round2(bal)),
        "weighted_avg_cost": float(round4(wavg)),
        "landed_cost_incl_gst": landed_cost,
        "gst_rate": gst_pct,
        "valuation": float(valuation),
        "is_low": is_low,
        "stock_type": stype,
        "stock_unit": canon_unit,
        "area_per_sheet": area_per_sheet,
        "roll_width_ft": rw_ft,
        "available_sqft": avail_sqft,
        "spec": spec,
    }


def get_stock_item_cost_per_sqft(item: StockItem, metrics: dict = None) -> tuple:
    """Returns (base_cost_per_sqft, landed_cost_per_sqft_incl_gst) normalized for Roll, Meter Roll & Sheet."""
    sm = metrics or get_stock_item_metrics(item)
    base = to_dec(sm.get("weighted_avg_cost") or 0)
    landed = to_dec(sm.get("landed_cost_incl_gst") or 0)
    stype = sm.get("stock_type")
    canon = (sm.get("stock_unit") or "").lower()
    if stype == "Sheet":
        area = to_dec(sm.get("area_per_sheet") or 0)
        if area > D_ZERO:
            return float(round4(base / area)), float(round4(landed / area))
    elif stype == "Roll" and canon == "meter":
        rw_m = to_dec(getattr(item, "roll_width_m", 0) or 0)
        if rw_m > D_ZERO:
            factor = rw_m * Decimal("3.28084")
            return float(round4(base / factor)), float(round4(landed / factor))
    return float(round4(base)), float(round4(landed))


def get_active_stock_rolls_list() -> list:
    """Shared JSON-serializable payload of active StockItems for billing screens (Orders, Quotes, Credit Work)."""
    out = []
    for st in StockItem.query.filter_by(is_active=True).order_by(StockItem.id.desc()).all():
        sm = get_stock_item_metrics(st)
        sqft_base, sqft_landed = get_stock_item_cost_per_sqft(st, sm)
        out.append({
            "id": st.id,
            "name": st.name,
            "category": st.category or "",
            "gap": float(st.roll_gap_inches or 0),
            "balance": sm["balance"],
            "cost": float(sm["weighted_avg_cost"] or 0),
            "landed_cost": float(sm["landed_cost_incl_gst"] or 0),
            "cost_per_sqft": sqft_base,
            "landed_per_sqft": sqft_landed,
            "gst_rate": float(sm["gst_rate"] or 0),
            "type": sm["stock_type"],
            "unit": sm["stock_unit"],
            "area_per_sheet": float(sm.get("area_per_sheet") or 0),
            "roll_width_m": float(st.roll_width_m or 0),
            "roll_width_ft": float(sm.get("roll_width_ft") or 0),
        })
    return out


def _find_media_master_by_name(media_name: str, category: str = None):
    """Finds matching MediaMaster by case-insensitive name (with Offset/Preset alias support)."""
    m_name = (media_name or "").strip()
    if not m_name:
        return None
    alias_map = {
        "visiting card box": "Visiting Card Premium (1000 pcs)",
        "visiting card premium": "Visiting Card Premium (1000 pcs)",
        "leaflet / pamphlet": "Pamphlet / Leaflet A4",
        "bill book": "Bill Book (Carbonless)",
    }
    candidates = [m_name]
    aliased = alias_map.get(m_name.lower())
    if aliased and aliased.lower() != m_name.lower():
        candidates.append(aliased)
    for cand in candidates:
        if category:
            med = MediaMaster.query.filter(
                db.func.lower(MediaMaster.name) == cand.lower(),
                MediaMaster.category == category
            ).order_by(MediaMaster.is_active.desc(), MediaMaster.id.desc()).first()
            if med:
                return med
        med = MediaMaster.query.filter(
            db.func.lower(MediaMaster.name) == cand.lower()
        ).order_by(MediaMaster.is_active.desc(), MediaMaster.id.desc()).first()
        if med:
            return med
    return None


def _find_stock_item_by_name(item_name: str, co: str = None):
    """Finds an active StockItem by case-insensitive exact name (for Custom/Other Piece/Sheet direct stock link)."""
    s_name = (item_name or "").strip()
    if not s_name:
        return None
    q = StockItem.query.filter(
        db.func.lower(StockItem.name) == s_name.lower(),
        StockItem.is_active == True
    )
    if co:
        match_co = q.filter(StockItem.company_id == co).order_by(StockItem.id.desc()).first()
        if match_co:
            return match_co
    return q.order_by(StockItem.id.desc()).first()


def _is_ink_recipe_item(st: StockItem, role_label: str = "") -> bool:
    if st and infer_stock_type(st) == "Liquid":
        return True
    return (role_label or "").strip().lower().startswith("ink")


def _parse_alt_stock_ids(alt_csv: str) -> list:
    out = []
    for part in str(alt_csv or "").split(","):
        s = part.strip()
        if s.isdigit():
            val = int(s)
            if val not in out:
                out.append(val)
    return out


def get_media_recipes_map() -> dict:
    """Returns {media_name: [recipe_item_dict, ...]} for all active MediaMaster entries with defined recipes."""
    out = {}
    for med in MediaMaster.query.filter_by(is_active=True).all():
        rows = []
        for r in (med.recipe_items or []):
            st = r.stock_item if (r.stock_item and r.stock_item.is_active) else None
            alt_ids = _parse_alt_stock_ids(getattr(r, "alt_stock_ids", ""))
            if not st and not alt_ids and getattr(r, "media_cost_override", None) is None and float(getattr(r, "print_charge", 0) or 0) <= 0 and float(getattr(r, "ink_cost_rate", 0) or 0) <= 0:
                continue
            if st:
                sm = get_stock_item_metrics(st)
                sqft_base, sqft_landed = get_stock_item_cost_per_sqft(st, sm)
                is_ink = _is_ink_recipe_item(st, r.role_label)
            else:
                sm = {"stock_type": "Roll", "stock_unit": "sqft", "weighted_avg_cost": 0.0, "gst_rate": 18.0, "area_per_sheet": 0.0, "roll_width_ft": 0.0}
                sqft_base, sqft_landed = 0.0, 0.0
                is_ink = (r.role_label or "").strip().lower().startswith("ink")
            rows.append({
                "stock_item_id": st.id if st else (alt_ids[0] if alt_ids else None),
                "alt_stock_ids": alt_ids,
                "stock_name": st.name if st else (r.role_label or med.name),
                "stock_type": sm["stock_type"],
                "unit": sm["stock_unit"],
                "role_label": r.role_label or "",
                "is_ink": is_ink,
                "basis": r.basis or "per_sqft",
                "qty_per_unit": float(r.qty_per_unit or 0),
                "waste_percent": float(r.waste_percent or 0.0),
                "print_charge": float(getattr(r, "print_charge", 0) or 0.0),
                "ink_cost_rate": float(getattr(r, "ink_cost_rate", 0) or 0.0),
                "media_cost_override": float(r.media_cost_override) if getattr(r, "media_cost_override", None) is not None else None,
                "cost_per_sqft": sqft_base,
                "landed_per_sqft": sqft_landed,
                "unit_cost": float(sm["weighted_avg_cost"] or 0),
                "gst_rate": float(sm["gst_rate"] or 0),
                "area_per_sheet": float(sm.get("area_per_sheet") or 0),
                "roll_width_m": float(st.roll_width_m or 0) if st else 0.0,
                "roll_width_ft": float(sm.get("roll_width_ft") or 0),
                "gap": float(st.roll_gap_inches or 0) if st else 0.0,
            })
        if rows:
            out[med.name] = rows
    return out


def convert_consumption_to_stock_units(item: StockItem, qty: float, unit: str, roll_gap_inches: float = 0.0) -> float:
    """Converts invoice/manual consumption quantity & unit into the item's native stock unit (matching client rules)."""
    q = to_dec(qty)
    u = (unit or "").strip().lower()
    stype = infer_stock_type(item)
    canon = get_canonical_stock_unit(item).lower()

    required = q
    if u and u != canon:
        if stype == "Sheet" and u in ("sq.ft.", "sqft", "sq.ft"):
            sheet_area = to_dec(getattr(item, "sheet_width_ft", 0) or 0) * to_dec(getattr(item, "sheet_length_ft", 0) or 0)
            if sheet_area <= D_ZERO:
                raise ValueError(f"Sheet dimensions not set on '{item.name}' to convert Sq.ft. to Sheet.")
            required = q / sheet_area
        elif stype == "Roll" and u in ("meter", "meters", "m"):
            rw_m = to_dec(getattr(item, "roll_width_m", 0) or 1)
            if rw_m <= D_ZERO:
                rw_m = Decimal("1")
            required = q * rw_m * Decimal("3.28084")
        elif stype == "Roll" and u in ("sq.ft.", "sqft", "sq.ft"):
            required = q
        else:
            raise ValueError(f"Unsupported unit conversion '{unit}' for {stype}. Use {get_canonical_stock_unit(item)}.")

    gap = to_dec(roll_gap_inches or 0)
    if stype == "Roll" and gap > D_ZERO:
        rw_m = to_dec(getattr(item, "roll_width_m", 0) or 1)
        if rw_m <= D_ZERO:
            rw_m = Decimal("1")
        gap_area = (gap / Decimal("12")) * (rw_m * Decimal("3.28084"))
        required += gap_area

    return float(round2(required))


def _pick_best_width_roll(candidates, w_ft: float, h_ft: float):
    """Selects the tightest in-stock roll width that fits (W x H) with minimum trim waste."""
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    with_bal = [c for c in candidates if get_stock_item_metrics(c)["balance"] > 0]
    pool = with_bal or candidates
    if not w_ft and not h_ft:
        return pool[0]

    # Classify fit: exact width (rw == w_ft) -> next larger fitting (rw >= w_ft) -> rotatable (rw >= h_ft) -> largest
    scored = []
    for st in pool:
        rw_ft = round(float(st.roll_width_m or 0) * 3.28084, 2) if (st.roll_width_m or 0) > 0 else 0.0
        if rw_ft <= 0:
            scored.append((2, 999.0, st.id, st))
        elif abs(rw_ft - w_ft) <= 0.05:
            scored.append((0, 0.0, st.id, st))
        elif rw_ft > w_ft:
            scored.append((1, rw_ft - w_ft, st.id, st))
        elif h_ft > 0 and rw_ft >= h_ft:
            scored.append((2, rw_ft - h_ft, st.id, st))
        else:
            scored.append((3, -rw_ft, st.id, st))
    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    return scored[0][3]


def _resolve_stock_item_for_flex(fi: FlexOrderItem, co: str):
    """Finds the best physical Roll/Sheet StockItem for a Flex order line (explicit selection -> mapping -> size-aware match)."""
    if getattr(fi, "stock_item_id", None):
        st = db.session.get(StockItem, fi.stock_item_id)
        if st and st.is_active:
            return st

    u = (fi.unit or "ft").strip().lower()
    w = float(fi.width or 0)
    h = float(fi.height or 0)
    w_ft = w / 12.0 if u in ("in", "inch", "inches") else (w / 30.48 if u in ("cm", "centimeter", "centimeters") else w)
    h_ft = h / 12.0 if u in ("in", "inch", "inches") else (h / 30.48 if u in ("cm", "centimeter", "centimeters") else h)

    m_name = (fi.media_name or "").strip().lower()
    if m_name:
        mapping = RollMediaMapping.query.filter(
            db.func.lower(RollMediaMapping.media_name) == m_name,
            RollMediaMapping.company_id == co
        ).first()
        if not mapping:
            mapping = RollMediaMapping.query.filter(
                db.func.lower(RollMediaMapping.media_name) == m_name
            ).first()
        if mapping and mapping.stock_item and mapping.stock_item.is_active:
            mapped_st = mapping.stock_item
            mapped_rw = round(float(mapped_st.roll_width_m or 0) * 3.28084, 2) if (mapped_st.roll_width_m or 0) > 0 else 0.0
            if mapped_rw <= 0 or (w_ft <= mapped_rw or h_ft <= mapped_rw):
                return mapped_st

        active_rolls = StockItem.query.filter_by(is_active=True).order_by(StockItem.id.asc()).all()
        clean_media = m_name.replace("(", " ").replace(")", " ")
        tokens = [t for t in clean_media.split() if len(t) >= 3 and t not in ("gsm", "print", "printing", "media", "sqft", "sq.ft")]
        exact_matches = [st for st in active_rolls if m_name in (st.name or "").lower() or (st.name or "").lower() in m_name]
        if exact_matches:
            return _pick_best_width_roll(exact_matches, w_ft, h_ft)

        token_matches = []
        best_score = 0
        for st in active_rolls:
            st_lower = (st.name or "").lower()
            score = sum(1 for t in tokens if t in st_lower)
            if score > best_score:
                best_score = score
                token_matches = [st]
            elif score > 0 and score == best_score:
                token_matches.append(st)
        if token_matches and best_score > 0:
            return _pick_best_width_roll(token_matches, w_ft, h_ft)

        sqft_rolls = [st for st in active_rolls if infer_stock_type(st) == "Roll" and "vinyl" not in (st.name or "").lower()]
        all_rolls = [st for st in active_rolls if infer_stock_type(st) == "Roll"]
        if len(sqft_rolls) == 1:
            return sqft_rolls[0]
        if any(k in m_name for k in ("flex", "regular", "hoarding", "banner", "frontlit", "backlit", "star")) and sqft_rolls:
            normal_rolls = [r for r in sqft_rolls if "normal" in (r.name or "").lower()]
            return _pick_best_width_roll(normal_rolls or sqft_rolls, w_ft, h_ft)
        if ("vinyl" in m_name or "sunboard" in m_name):
            v_rolls = [st for st in active_rolls if "vinyl" in (st.name or "").lower()]
            if v_rolls:
                return _pick_best_width_roll(v_rolls, w_ft, h_ft)
        if sqft_rolls:
            return _pick_best_width_roll(sqft_rolls, w_ft, h_ft)
        if all_rolls:
            return _pick_best_width_roll(all_rolls, w_ft, h_ft)
    return None


def sync_physical_rolls_remaining(stock_item_id: int):
    """Keeps PhysicalRoll.remaining_length_m synced FIFO with recorded stock consumption."""
    if not stock_item_id:
        return
    st = db.session.get(StockItem, stock_item_id)
    if not st:
        return
    rolls = PhysicalRoll.query.filter_by(stock_item_id=stock_item_id).order_by(
        PhysicalRoll.received_date.asc(), PhysicalRoll.id.asc()
    ).all()
    if not rolls:
        return

    txns = StockTransaction.query.filter_by(stock_item_id=stock_item_id).all()
    canon_unit = get_canonical_stock_unit(st).lower()
    rw_m = to_dec(getattr(st, "roll_width_m", 0) or 1)
    if rw_m <= D_ZERO:
        rw_m = Decimal("1")

    total_out_sqft = D_ZERO
    for t in txns:
        q = to_dec(t.quantity or 0)
        is_out = t.txn_type == "OUT" or (t.txn_type == "ADJUST" and q < D_ZERO)
        if not is_out:
            continue
        q_abs = abs(q)
        if canon_unit == "meter":
            total_out_sqft += q_abs * rw_m * Decimal("3.28084")
        else:
            total_out_sqft += q_abs

    # Opening stock before PhysicalRolls covers initial consumption first
    total_roll_area = sum((max(D_ZERO, to_dec(r.area_sqft or 0)) for r in rolls), D_ZERO)
    total_in_non_roll = D_ZERO
    for t in txns:
        if t.txn_type == "IN" and t.source != "PURCHASE_ROLL_BILL":
            q_in = max(D_ZERO, to_dec(t.quantity or 0))
            if canon_unit == "meter":
                total_in_non_roll += q_in * rw_m * Decimal("3.28084")
            else:
                total_in_non_roll += q_in
    op_sqft = max(D_ZERO, to_dec(st.opening_qty or 0))
    if canon_unit == "meter":
        op_sqft = op_sqft * rw_m * Decimal("3.28084")
    non_roll_buffer = op_sqft + total_in_non_roll
    rem_to_deduct = max(D_ZERO, total_out_sqft - non_roll_buffer)
    # If shop tracks rolls directly without separate opening buffer, deduct against physical rolls when buffer is 0 or exhausted
    if rem_to_deduct == D_ZERO and non_roll_buffer <= D_ZERO and total_roll_area > D_ZERO:
        rem_to_deduct = total_out_sqft

    for pr in rolls:
        area = max(D_ZERO, to_dec(pr.area_sqft or 0))
        orig_len = max(D_ZERO, to_dec(pr.original_length_m or 0))
        if area <= D_ZERO or orig_len <= D_ZERO:
            continue
        used = min(area, rem_to_deduct)
        rem_area = max(D_ZERO, area - used)
        rem_to_deduct = max(D_ZERO, rem_to_deduct - used)
        pr.remaining_length_m = float(round2(orig_len * (rem_area / area)))


def compute_stock_consumption_for_flex(
    fi, st: StockItem, qty_per_unit=1.0, waste_percent=0.0, basis="per_sqft",
    cut_w=None, cut_h=None, cut_unit=None, cost_override=None
) -> dict:
    """Computes native stock deduction & cost metrics for one order item + one material/ink (supports custom cut WxH per layer)."""
    metrics = get_stock_item_metrics(st)
    unit_cost = to_dec(metrics["weighted_avg_cost"])
    gst_pct = to_dec(metrics.get("gst_rate", 18.0))
    stype = metrics["stock_type"]
    canon_unit = metrics["stock_unit"]
    canon_lower = canon_unit.lower()
    rw_ft = metrics.get("roll_width_ft", 0.0) if stype == "Roll" else 0.0
    scale = max(Decimal("0.00001"), to_dec(qty_per_unit if qty_per_unit is not None else 1.0))
    extra_waste_pct = max(D_ZERO, to_dec(waste_percent or 0.0))
    extra_mult = Decimal("1") + (extra_waste_pct / Decimal("100"))

    item_w = getattr(fi, "width", 0) or 0
    item_h = getattr(fi, "height", 0) or 0
    item_u = getattr(fi, "unit", "ft") or "ft"
    item_q = getattr(fi, "quantity", 1) or 1
    eff_w = cut_w if (cut_w is not None and float(cut_w or 0) > 0) else item_w
    eff_h = cut_h if (cut_h is not None and float(cut_h or 0) > 0) else item_h
    eff_u = (cut_unit or item_u or "ft")
    has_area = float(eff_w) > 0 and float(eff_h) > 0
    has_cost_override = (cost_override is not None and to_dec(cost_override) > D_ZERO)
    override_rate_dec = to_dec(cost_override) if has_cost_override else D_ZERO

    if stype == "Liquid":
        if basis == "per_sqft" and has_area:
            brk = calc_roll_consumption_breakdown(eff_w, eff_h, eff_u, item_q, roll_gap_inches=0, roll_width_ft=0)
            area_sqft = brk["printed_sqft"]
            base_ltr = area_sqft * scale
            consumed_sqft = area_sqft
        else:
            base_ltr = to_dec(item_q) * scale
            consumed_sqft = D_ZERO
        deduct_qty = round4(base_ltr * extra_mult)
        waste_sqft = D_ZERO
        eff_rate = override_rate_dec if has_cost_override else unit_cost
        cost_amt = round2(deduct_qty * eff_rate)
        gap_cost_row = round2(base_ltr * (extra_waste_pct / Decimal("100")) * eff_rate)
        gst_amt = round2(cost_amt * gst_pct / Decimal("100"))
        ml_used = float(deduct_qty * Decimal("1000"))
        note_tag = f"{ml_used:g} ml ({float(deduct_qty):g} {canon_unit})"
        return {
            "deduct_qty": deduct_qty,
            "consumed_sqft": consumed_sqft,
            "waste_sqft": waste_sqft,
            "cost_amt": cost_amt,
            "gst_amt": gst_amt,
            "gap_cost_row": gap_cost_row,
            "unit_cost": eff_rate,
            "canon_unit": canon_unit,
            "consumption_unit": canon_unit,
            "note_tag": note_tag,
        }

    if basis == "per_qty" or not has_area:
        base_qty = to_dec(item_q) * scale
        deduct_qty = round2(base_qty * extra_mult)
        consumed_sqft = D_ZERO
        waste_sqft = D_ZERO
        eff_rate = override_rate_dec if has_cost_override else unit_cost
        cost_amt = round2(deduct_qty * eff_rate)
        gap_cost_row = round2(base_qty * (extra_waste_pct / Decimal("100")) * eff_rate)
        gst_amt = round2(cost_amt * gst_pct / Decimal("100"))
        note_tag = f"{float(deduct_qty):g} {canon_unit}"
        return {
            "deduct_qty": deduct_qty,
            "consumed_sqft": consumed_sqft,
            "waste_sqft": waste_sqft,
            "cost_amt": cost_amt,
            "gst_amt": gst_amt,
            "gap_cost_row": gap_cost_row,
            "unit_cost": eff_rate,
            "canon_unit": canon_unit,
            "consumption_unit": canon_unit,
            "note_tag": note_tag,
        }

    print_brk = calc_roll_consumption_breakdown(item_w, item_h, item_u, item_q, roll_gap_inches=0, roll_width_ft=0)
    print_sqft = print_brk["printed_sqft"]
    brk = calc_roll_consumption_breakdown(
        eff_w, eff_h, eff_u, item_q,
        roll_gap_inches=(st.roll_gap_inches or 0) if stype == "Roll" else 0,
        roll_width_ft=rw_ft
    )
    base_cons_sqft = brk["total_consumed_sqft"] * scale
    extra_waste_sqft = round2(base_cons_sqft * (extra_waste_pct / Decimal("100")))
    consumed_sqft = round2(base_cons_sqft + extra_waste_sqft)
    diff_waste = round2(max(D_ZERO, consumed_sqft - (print_sqft * scale if print_sqft > D_ZERO else brk["printed_sqft"] * scale)))
    waste_sqft = round2(max(diff_waste, ((brk["total_waste_sqft"] * scale) if stype == "Roll" else D_ZERO) + extra_waste_sqft))

    if stype == "Sheet":
        sheet_area = to_dec(metrics.get("area_per_sheet") or 0)
        if sheet_area > D_ZERO:
            deduct_qty = round4(consumed_sqft / sheet_area)
            gap_cost_row = round2(waste_sqft * override_rate_dec) if has_cost_override else round2((waste_sqft / sheet_area) * unit_cost)
        else:
            deduct_qty = round2(to_dec(fi.quantity or 1) * scale * extra_mult)
            gap_cost_row = round2(waste_sqft * override_rate_dec) if has_cost_override else D_ZERO
    elif stype == "Roll" and canon_lower == "meter":
        rw_m = to_dec(getattr(st, "roll_width_m", 0) or 1)
        if rw_m <= D_ZERO:
            rw_m = Decimal("1")
        factor = rw_m * Decimal("3.28084")
        deduct_qty = round2(consumed_sqft / factor)
        gap_cost_row = round2(waste_sqft * override_rate_dec) if has_cost_override else round2((waste_sqft / factor) * unit_cost)
    else:
        deduct_qty = round2(consumed_sqft)
        gap_cost_row = round2(waste_sqft * (override_rate_dec if has_cost_override else unit_cost))

    cost_amt = round2(consumed_sqft * override_rate_dec) if has_cost_override else round2(deduct_qty * unit_cost)
    eff_unit_cost_display = override_rate_dec if has_cost_override else round2(unit_cost)
    gst_amt = round2(cost_amt * gst_pct / Decimal("100"))
    waste_note = f", waste/gap {float(round2(waste_sqft)):g} sqft" if waste_sqft > D_ZERO else ""
    cut_note = f", cut {float(eff_w):g}x{float(eff_h):g}" if (float(eff_w) != float(item_w) or float(eff_h) != float(item_h)) else ""
    return {
        "deduct_qty": deduct_qty,
        "consumed_sqft": consumed_sqft,
        "waste_sqft": waste_sqft,
        "cost_amt": cost_amt,
        "gst_amt": gst_amt,
        "gap_cost_row": gap_cost_row,
        "unit_cost": eff_unit_cost_display,
        "canon_unit": canon_unit,
        "consumption_unit": "Sq.ft.",
        "note_tag": f"{cut_note}{waste_note}",
    }


def _pick_best_roll_from_candidates(primary_st, alt_csv: str, width_ft: float, height_ft: float):
    """Given primary stock + alternate roll widths (e.g. 3ft/4ft/5ft), silently picks the best-fitting roll with stock balance."""
    candidates = []
    seen = set()
    if primary_st and primary_st.is_active:
        candidates.append(primary_st)
        seen.add(primary_st.id)
    for sid in _parse_alt_stock_ids(alt_csv):
        if sid not in seen:
            s_obj = db.session.get(StockItem, sid)
            if s_obj and s_obj.is_active:
                candidates.append(s_obj)
                seen.add(sid)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    roll_cands = [c for c in candidates if infer_stock_type(c) == "Roll"]
    if not roll_cands:
        return candidates[0]

    min_side = min(width_ft, height_ft) if (width_ft > 0 and height_ft > 0) else max(width_ft, height_ft)
    scored = []
    for c in roll_cands:
        sm = get_stock_item_metrics(c)
        rw = float(sm.get("roll_width_ft") or 0)
        bal = float(sm.get("balance") or 0)
        fits = (rw <= 0) or (min_side <= 0) or (rw >= min_side - 0.02)
        scored.append((c, rw, bal, fits))

    fit_with_stock = [x for x in scored if x[3] and x[2] > 0]
    if fit_with_stock:
        fit_with_stock.sort(key=lambda x: (x[1] if x[1] > 0 else 9999.0))
        return fit_with_stock[0][0]
    fit_any = [x for x in scored if x[3]]
    if fit_any:
        fit_any.sort(key=lambda x: (x[1] if x[1] > 0 else 9999.0))
        return fit_any[0][0]
    with_stock = [x for x in scored if x[2] > 0]
    if with_stock:
        with_stock.sort(key=lambda x: -x[1])
        return with_stock[0][0]
    return candidates[0]


def _item_dims_ft(fi) -> tuple:
    w = float(getattr(fi, "width", 0) or 0)
    h = float(getattr(fi, "height", 0) or 0)
    u = (getattr(fi, "unit", "ft") or "ft").strip().lower()
    if u in ("in", "inch", "inches"):
        return w / 12.0, h / 12.0
    if u in ("cm", "centimeter", "centimeters"):
        return w / 30.48, h / 30.48
    return w, h


def _parse_explicit_flex_layers(fi: FlexOrderItem) -> list[dict]:
    """Parses billing-time per-layer materials & custom cut sizes from FlexOrderItem.recipe_rolls_json."""
    import json
    raw = (getattr(fi, "recipe_rolls_json", "") or "").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            return []
        out = []
        for item in parsed:
            if isinstance(item, dict):
                sid_raw = item.get("stock_item_id")
                sid = int(sid_raw) if str(sid_raw or "").strip().isdigit() else None
                ovr_raw = item.get("media_cost_override")
                try:
                    ovr_val = float(ovr_raw) if (ovr_raw is not None and str(ovr_raw).strip() != "") else None
                except Exception:
                    ovr_val = None
                out.append({
                    "stock_item_id": sid,
                    "cut_w": float(to_dec(item.get("cut_w") or 0)),
                    "cut_h": float(to_dec(item.get("cut_h") or 0)),
                    "unit": (item.get("unit") or getattr(fi, "unit", "ft") or "ft").strip(),
                    "print_rate": float(to_dec(item.get("print_rate") or 0)),
                    "ink_rate": float(to_dec(item.get("ink_rate") or 0)),
                    "media_cost_override": ovr_val,
                })
        return out
    except Exception:
        return []


def get_flex_execution_layers(fi: FlexOrderItem, co: str) -> list[dict]:
    """Unified per-layer material + cut-size + costing resolver for both Order Save deduction and View breakdown."""
    med = _find_media_master_by_name(fi.media_name, category="flex")
    all_recipe = list(med.recipe_items) if med else []
    explicit_layers = _parse_explicit_flex_layers(fi)

    if explicit_layers:
        resolved = []
        for idx, el in enumerate(explicit_layers):
            st = db.session.get(StockItem, el["stock_item_id"]) if el.get("stock_item_id") else None
            if st and not st.is_active:
                st = None
            if not st and idx < len(all_recipe):
                r_m = all_recipe[idx]
                w_ft, h_ft = _item_dims_ft(fi)
                st = _pick_best_roll_from_candidates(
                    r_m.stock_item if (r_m.stock_item and r_m.stock_item.is_active) else None,
                    getattr(r_m, "alt_stock_ids", ""), w_ft, h_ft
                )
            if not st:
                continue
            if idx == 0 and not getattr(fi, "stock_item_id", None):
                fi.stock_item_id = st.id
            r_meta = next((rm for rm in all_recipe if rm.stock_item_id == st.id), None)
            if not r_meta and idx < len(all_recipe):
                r_meta = all_recipe[idx]
            default_basis = "per_qty" if infer_stock_type(st) in ("Piece", "Liquid") else "per_sqft"
            m_ovr_val = el.get("media_cost_override")
            if m_ovr_val is None and r_meta:
                m_ovr_val = getattr(r_meta, "media_cost_override", None)
            resolved.append({
                "stock": st,
                "qty_per_unit": (r_meta.qty_per_unit or 1.0) if r_meta else 1.0,
                "waste_percent": (r_meta.waste_percent or 0.0) if r_meta else 0.0,
                "basis": (r_meta.basis or default_basis) if r_meta else default_basis,
                "cut_w": el["cut_w"],
                "cut_h": el["cut_h"],
                "cut_unit": el["unit"],
                "print_rate": el["print_rate"],
                "ink_rate": el["ink_rate"],
                "media_cost_override": m_ovr_val,
                "from_bill_layers": True,
            })
        if resolved:
            return resolved

    # Fallback: Master Recipe or Stock-Roll auto-resolution (legacy / API orders)
    mats = _resolve_recipe_materials_for_flex(fi, co)
    active_recipe = [r for r in all_recipe if (r.stock_item and r.stock_item.is_active) or _parse_alt_stock_ids(getattr(r, "alt_stock_ids", ""))]
    resolved = []
    for idx, (st, q_u, w_p, b_v) in enumerate(mats):
        r_meta = active_recipe[idx] if idx < len(active_recipe) else None
        resolved.append({
            "stock": st,
            "qty_per_unit": q_u,
            "waste_percent": w_p,
            "basis": b_v,
            "cut_w": None,
            "cut_h": None,
            "cut_unit": None,
            "print_rate": float(getattr(r_meta, "print_charge", 0) or 0) if r_meta else 0.0,
            "ink_rate": float(getattr(r_meta, "ink_cost_rate", 0) or 0) if r_meta else 0.0,
            "media_cost_override": getattr(r_meta, "media_cost_override", None) if r_meta else None,
            "from_bill_layers": False,
        })
    return resolved


def get_flex_usage_breakdown(fi: FlexOrderItem, co: str) -> dict | None:
    """Returns structured per-material consumption summary for Order View & Print badges."""
    layers = get_flex_execution_layers(fi, co)
    if not layers:
        return None
    mat_entries = []
    for l in layers:
        st = l["stock"]
        rw_ft = round(float(st.roll_width_m or 0) * 3.28084, 2) if (st.roll_width_m or 0) > 0 and infer_stock_type(st) == "Roll" else 0.0
        res = compute_stock_consumption_for_flex(
            fi, st, qty_per_unit=l["qty_per_unit"], waste_percent=l["waste_percent"], basis=l["basis"],
            cut_w=l["cut_w"], cut_h=l["cut_h"], cut_unit=l["cut_unit"], cost_override=l["media_cost_override"]
        )
        mat_entries.append({
            "name": st.name,
            "stock_type": infer_stock_type(st),
            "roll_width_ft": rw_ft,
            "cut_w": l["cut_w"] or fi.width,
            "cut_h": l["cut_h"] or fi.height,
            "deduct_qty": float(res["deduct_qty"]),
            "canon_unit": res["canon_unit"],
            "consumed_sqft": float(res["consumed_sqft"]),
            "waste_sqft": float(res["waste_sqft"]),
            "cost_amt": float(res["cost_amt"]),
        })
    first_m = mat_entries[0]
    return {
        "roll_name": first_m["name"],
        "roll_width_ft": first_m["roll_width_ft"],
        "consumed_sqft": first_m["consumed_sqft"],
        "waste_sqft": first_m["waste_sqft"],
        "materials": mat_entries,
    }


def _resolve_recipe_materials_for_flex(fi: FlexOrderItem, co: str) -> list:
    """Returns [(StockItem, qty_per_unit, waste_percent, basis), ...] with auto-picked fitting rolls across single/combo layers."""
    med = _find_media_master_by_name(fi.media_name, category="flex")
    all_recipe = list(med.recipe_items) if med else []
    active_recipe = []
    for r in all_recipe:
        has_alt = bool(_parse_alt_stock_ids(getattr(r, "alt_stock_ids", "")))
        if (r.stock_item and r.stock_item.is_active) or has_alt:
            active_recipe.append(r)

    if active_recipe:
        w_ft, h_ft = _item_dims_ft(fi)
        explicit_st = db.session.get(StockItem, fi.stock_item_id) if getattr(fi, "stock_item_id", None) else None
        if explicit_st and not explicit_st.is_active:
            explicit_st = None

        r0 = active_recipe[0]
        r0_cands = {r0.stock_item_id} | set(_parse_alt_stock_ids(getattr(r0, "alt_stock_ids", "")))
        if explicit_st:
            slot0_st = explicit_st
        else:
            slot0_st = _pick_best_roll_from_candidates(
                r0.stock_item if (r0.stock_item and r0.stock_item.is_active) else None,
                getattr(r0, "alt_stock_ids", ""), w_ft, h_ft
            ) or _resolve_stock_item_for_flex(fi, co)
            if slot0_st:
                fi.stock_item_id = slot0_st.id

        out = []
        seen_ids = set()
        if slot0_st:
            out.append((slot0_st, r0.qty_per_unit or 1.0, r0.waste_percent or 0.0, r0.basis or "per_sqft"))
            seen_ids.add(slot0_st.id)
        for r in active_recipe[1:]:
            chosen = _pick_best_roll_from_candidates(
                r.stock_item if (r.stock_item and r.stock_item.is_active) else None,
                getattr(r, "alt_stock_ids", ""), w_ft, h_ft
            )
            if chosen and chosen.id not in seen_ids:
                out.append((chosen, r.qty_per_unit or 1.0, r.waste_percent or 0.0, r.basis or "per_sqft"))
                seen_ids.add(chosen.id)
        return out

    st = _resolve_stock_item_for_flex(fi, co)
    if st:
        fi.stock_item_id = st.id
        return [(st, 1.0, 0.0, "per_sqft")]
    return []


def auto_consume_roll_stock(order: Order):
    """Auto-consumes mapped single/combo recipe stock materials + inks on order save and computes media_cost, ink_cost & printing_cost."""
    old_txns = StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(["ORDER_AUTO", "WALKIN_RETAIL"])
    ).all()
    affected_stock_ids = {t.stock_item_id for t in old_txns if t.stock_item_id}
    StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(["ORDER_AUTO", "WALKIN_RETAIL"])
    ).delete(synchronize_session=False)

    co = (order.company_id or "CASH").upper()
    book = get_book_profile(co)
    print_cost_per_sqft = to_dec(book["printing_cost_per_sqft"])
    ink_cost_per_sqft = to_dec(book.get("ink_cost_per_sqft", 0))

    total_media_cost = D_ZERO
    total_media_gst = D_ZERO
    total_gap_cost = D_ZERO
    explicit_print_cost = D_ZERO
    fallback_print_sqft = D_ZERO
    explicit_ink_cost = D_ZERO
    fallback_ink_cost = D_ZERO
    costing_complete = True

    def _record_line_recipe(item_obj, item_label: str, order_item_id: int, mat_entries: list) -> bool:
        nonlocal total_media_cost, total_media_gst, total_gap_cost, explicit_ink_cost
        item_used_liquid_ink = False
        for entry in mat_entries:
            if isinstance(entry, dict):
                st = entry["stock"]
                q_per_u = entry.get("qty_per_unit", 1.0)
                w_pct = entry.get("waste_percent", 0.0)
                basis_v = entry.get("basis", "per_sqft")
                c_w = entry.get("cut_w")
                c_h = entry.get("cut_h")
                c_u = entry.get("cut_unit")
                c_ovr = entry.get("media_cost_override")
            else:
                st, q_per_u, w_pct, basis_v = entry
                c_w = c_h = c_u = c_ovr = None
            affected_stock_ids.add(st.id)
            is_ink = _is_ink_recipe_item(st)
            res = compute_stock_consumption_for_flex(
                item_obj, st, qty_per_unit=q_per_u, waste_percent=w_pct, basis=basis_v,
                cut_w=c_w, cut_h=c_h, cut_unit=c_u, cost_override=c_ovr
            )
            if is_ink:
                explicit_ink_cost += res["cost_amt"]
                item_used_liquid_ink = True
            else:
                total_media_cost += res["cost_amt"]
                total_gap_cost += res["gap_cost_row"]
            total_media_gst += res["gst_amt"]
            note_extra = f" [{res['note_tag'].lstrip(', ')}]" if res["note_tag"] else ""
            txn = StockTransaction(
                company_id=st.company_id or co,
                stock_item_id=st.id,
                txn_type="OUT",
                quantity=float(res["deduct_qty"]),
                unit_cost=float(round2(res["unit_cost"])),
                cost_amount=float(res["cost_amt"]),
                source="ORDER_AUTO",
                ref_id=order.id,
                order_item_id=order_item_id,
                ref_no=order.job_number,
                consumption_qty=float(round4(res["consumed_sqft"] if res["consumed_sqft"] > D_ZERO else res["deduct_qty"])),
                consumption_unit=res["consumption_unit"],
                notes=f"Auto {'ink' if is_ink else 'stock'} deduction for {order.job_number} ({item_label} -> {st.name}{note_extra})",
                txn_date=order.order_date.date() if order.order_date else date.today()
            )
            db.session.add(txn)
        return item_used_liquid_ink

    def _accumulate_per_layer_rates(med, item_obj, area_dec: Decimal, used_liquid_ink: bool) -> tuple[bool, bool]:
        """Adds Excel-style per-layer Print/Pasting charge, direct Ink ₹/unit, and rate-only Media override if defined on recipe."""
        nonlocal explicit_print_cost, explicit_ink_cost, total_media_cost
        if not med or not (med.recipe_items or []):
            return False, False
        has_custom_rates = any(
            float(getattr(r, "print_charge", 0) or 0) > 0
            or float(getattr(r, "ink_cost_rate", 0) or 0) > 0
            or getattr(r, "media_cost_override", None) is not None
            for r in med.recipe_items
        )
        if not has_custom_rates:
            return False, False
        q_dec = to_dec(getattr(item_obj, "quantity", 1) or 1)
        has_explicit_print = False
        has_explicit_ink = False
        for r in med.recipe_items:
            units = area_dec if ((r.basis or "per_sqft") == "per_sqft" and area_dec > D_ZERO) else q_dec
            p_chg = to_dec(getattr(r, "print_charge", 0) or 0)
            i_chg = to_dec(getattr(r, "ink_cost_rate", 0) or 0)
            if p_chg > D_ZERO:
                explicit_print_cost += round2(units * p_chg)
                has_explicit_print = True
            if i_chg > D_ZERO:
                explicit_ink_cost += round2(units * i_chg)
                has_explicit_ink = True
            # If layer has no linked physical stock item at all, use media_cost_override
            if not (r.stock_item and r.stock_item.is_active) and not _parse_alt_stock_ids(getattr(r, "alt_stock_ids", "")):
                m_ovr = getattr(r, "media_cost_override", None)
                if m_ovr is not None and float(m_ovr) > 0:
                    total_media_cost += round2(units * to_dec(m_ovr))
        # When user intentionally configured Excel-style per-layer rates (e.g. Foam Pasting with Ink=0), don't inject global ink
        return has_explicit_print or has_custom_rates, has_explicit_ink or has_custom_rates or used_liquid_ink

    flex_items = FlexOrderItem.query.filter_by(order_id=order.id).all()
    for fi in flex_items:
        sqft = to_dec(fi.total_sqft)
        q_dec = to_dec(getattr(fi, "quantity", 1) or 1)
        med = _find_media_master_by_name(fi.media_name, category="flex")
        explicit_all = _parse_explicit_flex_layers(fi)
        unlinked_explicit = [el for el in explicit_all if not el.get("stock_item_id")]
        layers = get_flex_execution_layers(fi, co)
        has_liquid_ink = False
        has_rate_only_media = any((el.get("media_cost_override") or 0) > 0 for el in unlinked_explicit) or bool(
            med and any(getattr(r, "media_cost_override", None) is not None for r in (med.recipe_items or []))
        )
        if layers:
            has_liquid_ink = _record_line_recipe(fi, fi.media_name, fi.id, layers)
        elif not has_rate_only_media:
            costing_complete = False

        # Process any rate-only layers serialized directly on the invoice (no physical StockItem linked)
        has_unlinked_rates = False
        for el in unlinked_explicit:
            cw, ch, cu = el.get("cut_w") or 0, el.get("cut_h") or 0, el.get("unit") or getattr(fi, "unit", "ft") or "ft"
            if float(cw) > 0 and float(ch) > 0:
                _, u_area = calc_sqft(cw, ch, cu, float(q_dec))
                units = u_area
            else:
                units = sqft if sqft > D_ZERO else q_dec
            m_ovr = el.get("media_cost_override")
            if m_ovr is not None and float(m_ovr) > 0:
                total_media_cost += round2(units * to_dec(m_ovr))
                has_unlinked_rates = True
            p_r = to_dec(el.get("print_rate") or 0)
            i_r = to_dec(el.get("ink_rate") or 0)
            if p_r > D_ZERO:
                explicit_print_cost += round2((sqft if sqft > D_ZERO else q_dec) * p_r)
                has_unlinked_rates = True
            if i_r > D_ZERO:
                explicit_ink_cost += round2((sqft if sqft > D_ZERO else q_dec) * i_r)
                has_unlinked_rates = True

        if layers and layers[0].get("from_bill_layers"):
            bill_has_rates = any(float(l.get("print_rate") or 0) > 0 or float(l.get("ink_rate") or 0) > 0 for l in layers) or has_unlinked_rates
            if bill_has_rates:
                for l in layers:
                    units = sqft if (l.get("basis", "per_sqft") == "per_sqft" and sqft > D_ZERO) else q_dec
                    p_r = to_dec(l.get("print_rate") or 0)
                    i_r = to_dec(l.get("ink_rate") or 0)
                    if p_r > D_ZERO:
                        explicit_print_cost += round2(units * p_r)
                    if i_r > D_ZERO:
                        explicit_ink_cost += round2(units * i_r)
                # Still apply any unlinked media_cost_override from master recipe if bill layers didn't explicitly carry unlinked rows
                if med and not unlinked_explicit:
                    for r in (med.recipe_items or []):
                        if not (r.stock_item and r.stock_item.is_active) and not _parse_alt_stock_ids(getattr(r, "alt_stock_ids", "")):
                            m_ovr = getattr(r, "media_cost_override", None)
                            if m_ovr is not None and float(m_ovr) > 0:
                                u_m = sqft if ((r.basis or "per_sqft") == "per_sqft" and sqft > D_ZERO) else q_dec
                                total_media_cost += round2(u_m * to_dec(m_ovr))
                used_custom_print, used_custom_ink = True, True
            else:
                used_custom_print, used_custom_ink = _accumulate_per_layer_rates(med, fi, sqft, has_liquid_ink)
        else:
            used_custom_print, used_custom_ink = _accumulate_per_layer_rates(med, fi, sqft, has_liquid_ink)

        if not used_custom_print and not has_unlinked_rates:
            fallback_print_sqft += sqft
        if not used_custom_ink and not has_liquid_ink and not has_unlinked_rates:
            fallback_ink_cost += round2(sqft * ink_cost_per_sqft)

    # Also auto-consume recipe materials, print charges & inks for Digital, Offset & Other items (or direct StockItem on Other)
    non_flex_groups = [
        ("digital", DigitalOrderItem.query.filter_by(order_id=order.id).all(), "media_name"),
        ("offset", OffsetOrderItem.query.filter_by(order_id=order.id).all(), "item_name"),
        ("other", OtherOrderItem.query.filter_by(order_id=order.id).all(), "item_name"),
    ]
    for cat_key, rows, name_attr in non_flex_groups:
        for obj in rows:
            item_nm = getattr(obj, name_attr, "") or ""
            med = _find_media_master_by_name(item_nm, category=cat_key) or _find_media_master_by_name(item_nm)
            area_d = to_dec(getattr(obj, "total_sqft", 0) or 0) if cat_key == "other" else D_ZERO
            explicit_st = None
            if cat_key == "other":
                explicit_sid = getattr(obj, "stock_item_id", None)
                if explicit_sid:
                    explicit_st = db.session.get(StockItem, explicit_sid)
                    if explicit_st and not explicit_st.is_active:
                        explicit_st = None
            active_rec = [r for r in (med.recipe_items or []) if r.stock_item and r.stock_item.is_active] if med else []
            if not explicit_st and not active_rec and cat_key == "other":
                explicit_st = _find_stock_item_by_name(item_nm, co)
                if explicit_st:
                    obj.stock_item_id = explicit_st.id

            has_liq = False
            if active_rec:
                mat_tuples = []
                used_sids = set()
                for idx_r, r in enumerate(active_rec):
                    st_use = explicit_st if (idx_r == 0 and explicit_st) else r.stock_item
                    if st_use and st_use.id not in used_sids:
                        mat_tuples.append((st_use, r.qty_per_unit or 1.0, r.waste_percent or 0.0, r.basis or "per_qty"))
                        used_sids.add(st_use.id)
                if explicit_st and explicit_st.id not in used_sids:
                    ex_type = infer_stock_type(explicit_st)
                    ex_basis = "per_sqft" if (area_d > D_ZERO and ex_type in ("Roll", "Sheet")) else "per_qty"
                    mat_tuples.append((explicit_st, 1.0, 0.0, ex_basis))
                has_liq = _record_line_recipe(obj, item_nm, obj.id, mat_tuples)
            elif explicit_st:
                ex_type = infer_stock_type(explicit_st)
                ex_basis = "per_sqft" if (area_d > D_ZERO and ex_type in ("Roll", "Sheet")) else "per_qty"
                has_liq = _record_line_recipe(obj, item_nm, obj.id, [(explicit_st, 1.0, 0.0, ex_basis)])
            if med and (med.recipe_items or []):
                _accumulate_per_layer_rates(med, obj, area_d, has_liq)

    db.session.flush()
    for sid in affected_stock_ids:
        sync_physical_rolls_remaining(sid)

    printing_cost = round2(explicit_print_cost + (fallback_print_sqft * print_cost_per_sqft))
    ink_cost = round2(explicit_ink_cost + fallback_ink_cost)
    total_cost = round2(total_media_cost + printing_cost + ink_cost)

    order.media_cost = float(round2(total_media_cost))
    order.media_gst_cost = float(round2(total_media_gst))
    order.gap_cost = float(round2(total_gap_cost))
    order.ink_cost = float(ink_cost)
    order.printing_cost = float(printing_cost)
    order.total_cost = float(total_cost)
    order.costing_complete = costing_complete


def clear_credit_work_stock(cw_id: int, sync_rolls: bool = True) -> set:
    """Deletes stock consumption rows linked to a CreditWorkEntry and optionally resyncs physical rolls."""
    if not cw_id:
        return set()
    old_txns = StockTransaction.query.filter_by(
        ref_id=cw_id,
        source="CREDIT_WORK_AUTO"
    ).all()
    affected = {t.stock_item_id for t in old_txns if t.stock_item_id}
    if old_txns:
        for t in old_txns:
            db.session.delete(t)
        db.session.flush()
        if sync_rolls:
            for sid in affected:
                sync_physical_rolls_remaining(sid)
    return affected


def auto_consume_credit_work_stock(cw: CreditWorkEntry) -> set:
    """Deducts stock immediately when an UNBILLED CreditWorkEntry is logged (with roll width & gap math)."""
    affected = clear_credit_work_stock(getattr(cw, "id", None), sync_rolls=False)
    if not cw or getattr(cw, "status", "UNBILLED") == "BILLED":
        for sid in affected:
            sync_physical_rolls_remaining(sid)
        return affected

    co = (cw.company_id or "CASH").upper()
    cat_key = (cw.category or "flex").strip().lower()
    entries = []
    if cat_key == "flex":
        entries = get_flex_execution_layers(cw, co)
    else:
        item_nm = (cw.media_name or "").strip()
        med = _find_media_master_by_name(item_nm, category=cat_key) or _find_media_master_by_name(item_nm)
        explicit_st = db.session.get(StockItem, cw.stock_item_id) if getattr(cw, "stock_item_id", None) else None
        if explicit_st and not explicit_st.is_active:
            explicit_st = None
        active_rec = [r for r in (med.recipe_items or []) if r.stock_item and r.stock_item.is_active] if med else []
        if not explicit_st and not active_rec and cat_key == "other":
            explicit_st = _find_stock_item_by_name(item_nm, co)
            if explicit_st:
                cw.stock_item_id = explicit_st.id
        area_d = to_dec(getattr(cw, "total_sqft", 0) or 0)
        if active_rec:
            used_sids = set()
            for idx_r, r in enumerate(active_rec):
                st_use = explicit_st if (idx_r == 0 and explicit_st) else r.stock_item
                if st_use and st_use.id not in used_sids:
                    entries.append({"stock": st_use, "qty_per_unit": r.qty_per_unit or 1.0, "waste_percent": r.waste_percent or 0.0, "basis": r.basis or "per_qty", "cut_w": None, "cut_h": None, "cut_unit": None, "media_cost_override": getattr(r, "media_cost_override", None)})
                    used_sids.add(st_use.id)
            if explicit_st and explicit_st.id not in used_sids:
                ex_type = infer_stock_type(explicit_st)
                ex_basis = "per_sqft" if (area_d > D_ZERO and ex_type in ("Roll", "Sheet")) else "per_qty"
                entries.append({"stock": explicit_st, "qty_per_unit": 1.0, "waste_percent": 0.0, "basis": ex_basis, "cut_w": None, "cut_h": None, "cut_unit": None, "media_cost_override": None})
        elif explicit_st:
            ex_type = infer_stock_type(explicit_st)
            ex_basis = "per_sqft" if (area_d > D_ZERO and ex_type in ("Roll", "Sheet")) else "per_qty"
            entries.append({"stock": explicit_st, "qty_per_unit": 1.0, "waste_percent": 0.0, "basis": ex_basis, "cut_w": None, "cut_h": None, "cut_unit": None, "media_cost_override": None})

    for entry in entries:
        st = entry["stock"]
        affected.add(st.id)
        is_ink = _is_ink_recipe_item(st)
        res = compute_stock_consumption_for_flex(
            cw, st,
            qty_per_unit=entry.get("qty_per_unit", 1.0),
            waste_percent=entry.get("waste_percent", 0.0),
            basis=entry.get("basis", "per_sqft"),
            cut_w=entry.get("cut_w"),
            cut_h=entry.get("cut_h"),
            cut_unit=entry.get("cut_unit"),
            cost_override=entry.get("media_cost_override"),
        )
        note_extra = f" [{res['note_tag'].lstrip(', ')}]" if res["note_tag"] else ""
        db.session.add(StockTransaction(
            company_id=st.company_id or co,
            stock_item_id=st.id,
            txn_type="OUT",
            quantity=float(res["deduct_qty"]),
            unit_cost=float(round2(res["unit_cost"])),
            cost_amount=float(res["cost_amt"]),
            source="CREDIT_WORK_AUTO",
            ref_id=cw.id,
            ref_no=f"CW-{cw.id}",
            consumption_qty=float(round4(res["consumed_sqft"] if res["consumed_sqft"] > D_ZERO else res["deduct_qty"])),
            consumption_unit=res["consumption_unit"],
            notes=f"Credit Work auto {'ink' if is_ink else 'stock'} deduction for CW-{cw.id} ({cw.media_name or cw.description} -> {st.name}{note_extra})",
            txn_date=cw.work_date or date.today()
        ))

    db.session.flush()
    for sid in affected:
        sync_physical_rolls_remaining(sid)
    return affected


def refresh_order_costing_if_unlinked(order: Order) -> bool:
    """If an active order has unlinked Flex items (e.g., created before Stock Roll was added), resolve matching rolls & recompute costing."""
    if not order or order.payment_status == "CANCELLED" or not order.flex_items:
        return False
    needs_sync = (not order.costing_complete) or any(not fi.stock_item_id for fi in order.flex_items)
    if not needs_sync:
        return False
    co = (order.company_id or "CASH").upper()
    has_match = False
    for fi in order.flex_items:
        med = _find_media_master_by_name(fi.media_name, category="flex")
        if (med and any(r.stock_item and r.stock_item.is_active for r in (med.recipe_items or []))) or _resolve_stock_item_for_flex(fi, co):
            has_match = True
            break
    if not has_match:
        return False
    auto_consume_roll_stock(order)
    db.session.commit()
    return True


# ----------------- CUSTOMER LEDGER & BALANCES -----------------
def _get_customer_book_summary(cust: Customer, co: str) -> dict:
    if co == "GST":
        ob = round2(cust.opening_gst or 0)
        ob_type = (cust.opening_gst_type or "COLLECT").upper()
        opening_adv_used = to_dec(cust.opening_gst_advance_used or 0)
    else:
        ob = round2(cust.opening_balance or 0)
        ob_type = (cust.opening_balance_type or "COLLECT").upper()
        opening_adv_used = to_dec(cust.opening_advance_used or 0)

    opening_due = ob if ob_type == "COLLECT" else D_ZERO
    opening_advance = ob if ob_type == "PAY" else D_ZERO

    ob_allocs = PaymentAllocation.query.filter_by(
        customer_id=cust.id,
        company_id=co,
        allocation_target="OPENING_BALANCE"
    ).all()
    ob_paid = sum((to_dec(a.amount) for a in ob_allocs), D_ZERO)
    opening_remaining = round2(max(D_ZERO, opening_due - ob_paid))

    active_orders = Order.query.filter(
        Order.customer_id == cust.id,
        Order.company_id == co,
        Order.payment_status != "CANCELLED"
    ).order_by(Order.order_date.asc(), Order.id.asc()).all()

    order_due = sum((to_dec(o.balance_amount) for o in active_orders), D_ZERO)
    total_pending = round2(opening_remaining + order_due)

    cust_payments = CustomerPayment.query.filter_by(customer_id=cust.id, company_id=co).all()
    rem_adv_from_payments = sum((to_dec(p.remaining_advance) for p in cust_payments), D_ZERO)
    advance_balance = round2(max(D_ZERO, opening_advance - opening_adv_used + rem_adv_from_payments))
    net_balance = round2(total_pending - advance_balance)

    return {
        "opening_due": opening_due,
        "opening_remaining": opening_remaining,
        "opening_advance": opening_advance,
        "order_due": round2(order_due),
        "total_pending": total_pending,
        "advance_balance": advance_balance,
        "net_balance": net_balance,
        "active_orders": active_orders,
        "cust_payments": cust_payments,
    }


def get_customer_ledger_summary(customer_id: int, company_id: str = None) -> dict:
    cust = Customer.query.get(customer_id)
    if not cust:
        return {}

    co = (company_id or get_active_company_id() or "CASH").upper()
    if co not in ("CASH", "GST", "ALL"):
        co = "CASH"

    books = ["CASH", "GST"] if co == "ALL" else [co]
    agg = {
        "opening_due": D_ZERO,
        "opening_remaining": D_ZERO,
        "opening_advance": D_ZERO,
        "order_due": D_ZERO,
        "total_pending": D_ZERO,
        "advance_balance": D_ZERO,
        "net_balance": D_ZERO,
    }
    ledger_rows = []

    for b in books:
        bs = _get_customer_book_summary(cust, b)
        for k in agg:
            agg[k] += bs[k]

        if bs["opening_due"] > D_ZERO:
            ledger_rows.append({
                "date": cust.created_at.date() if cust.created_at else date.today(),
                "company_id": b,
                "ref": f"OPEN-{b}",
                "particulars": f"Opening Balance ({'GST' if b == 'GST' else 'Cash'} Book · Receivable)",
                "debit": float(bs["opening_due"]),
                "credit": 0.0,
                "type": "OPENING"
            })
        elif bs["opening_advance"] > D_ZERO:
            ledger_rows.append({
                "date": cust.created_at.date() if cust.created_at else date.today(),
                "company_id": b,
                "ref": f"OPEN-{b}",
                "particulars": f"Opening Balance ({'GST' if b == 'GST' else 'Cash'} Book · Advance)",
                "debit": 0.0,
                "credit": float(bs["opening_advance"]),
                "type": "OPENING"
            })

        for o in bs["active_orders"]:
            od = o.order_date.date() if o.order_date else date.today()
            ledger_rows.append({
                "date": od,
                "company_id": b,
                "ref": o.job_number,
                "particulars": f"{o.document_type or 'Invoice'} ({o.job_name or o.source_type or 'ORDER'})",
                "debit": float(round2(o.grand_total)),
                "credit": 0.0,
                "type": "ORDER",
                "order_id": o.id
            })
            for r in o.payments:
                rd = r.created_at.date() if r.created_at else od
                ledger_rows.append({
                    "date": rd,
                    "company_id": b,
                    "ref": f"{o.job_number}-RCPT",
                    "particulars": f"Invoice Receipt ({r.payment_mode})" + (f" - {r.reference_no}" if r.reference_no else ""),
                    "debit": 0.0,
                    "credit": float(round2(r.amount)),
                    "type": "RECEIPT",
                    "order_id": o.id
                })

        for p in bs["cust_payments"]:
            pd = p.payment_date or (p.created_at.date() if p.created_at else date.today())
            label = "Advance Deposit" if p.payment_type == "DEPOSIT" else (
                "Cancelled Invoice Refund -> Advance" if p.payment_type == "CANCEL_REFUND" else "Payment Received"
            )
            ledger_rows.append({
                "date": pd,
                "company_id": b,
                "ref": p.receipt_no,
                "particulars": f"{label} ({p.payment_mode})" + (f" - {p.reference_no}" if p.reference_no else ""),
                "debit": 0.0,
                "credit": float(round2(p.amount)),
                "type": "PAYMENT",
                "payment_id": p.id
            })

    ledger_rows.sort(key=lambda x: (x["date"], 0 if x["type"] == "OPENING" else (1 if x["type"] == "ORDER" else 2)))
    running = D_ZERO
    for row in ledger_rows:
        running = round2(running + to_dec(row["debit"]) - to_dec(row["credit"]))
        row["running_balance"] = float(running)

    return {
        "customer": cust,
        "company_id": co,
        "opening_due": float(round2(agg["opening_due"])),
        "opening_remaining": float(round2(agg["opening_remaining"])),
        "opening_advance": float(round2(agg["opening_advance"])),
        "order_due": float(round2(agg["order_due"])),
        "total_pending": float(round2(agg["total_pending"])),
        "advance_balance": float(round2(agg["advance_balance"])),
        "net_balance": float(round2(agg["net_balance"])),
        "ledger_rows": ledger_rows
    }


def sync_customer_balance(customer_id: int):
    summary = get_customer_ledger_summary(customer_id, company_id="ALL")
    if summary and summary.get("customer"):
        cust = summary["customer"]
        cust.current_balance = summary["total_pending"]
    return summary


# ----------------- FIFO PAYMENT & ADVANCE ADJUSTMENT -----------------
def record_customer_payment(customer_id: int, amount, payment_mode="Cash", payment_type="PAYMENT",
                            apply_to_pending=True, reference_no="", notes="", payment_date=None,
                            company_id=None):
    amt = round2(amount)
    if amt <= D_ZERO:
        raise ValueError("Payment amount must be greater than zero.")

    cust = Customer.query.get(customer_id)
    if not cust:
        raise ValueError("Customer not found.")

    co = (company_id or get_active_company_id() or "CASH").upper()
    if co not in ("CASH", "GST"):
        co = "CASH"

    receipt_no = get_next_receipt_no(payment_type)
    cp = CustomerPayment(
        receipt_no=receipt_no,
        company_id=co,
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
        # 1. Settle opening_remaining in active book first
        summary = get_customer_ledger_summary(customer_id, company_id=co)
        ob_rem = to_dec(summary.get("opening_remaining", 0))
        if ob_rem > D_ZERO and remaining > D_ZERO:
            take = min(ob_rem, remaining)
            alloc = PaymentAllocation(
                company_id=co,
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

        # 2. Settle active unpaid/partial invoices in this book oldest first
        unpaid_orders = Order.query.filter(
            Order.customer_id == customer_id,
            Order.company_id == co,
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
                company_id=co,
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
              f"Book:{co}, Cust #{customer_id}, Amt: Rs.{amt}, Applied: Rs.{applied_total}, RemAdv: Rs.{remaining}")
    return cp


def reverse_customer_payment(payment_id: int, archive: bool = True):
    """Permanently deletes a CustomerPayment/Deposit receipt and restores all linked invoice dues."""
    cp = CustomerPayment.query.get(payment_id)
    if not cp:
        raise ValueError("Payment record not found.")

    cust_id = cp.customer_id
    rno = cp.receipt_no
    if archive:
        cname = cp.customer.name if cp.customer else f"Customer #{cust_id}"
        recycle_bin.archive_deleted_record(
            "CustomerPayment",
            cp,
            title=f"{rno} — {cname}",
            summary_info=f"{cp.payment_type or 'PAYMENT'} · {cp.payment_mode or 'Cash'} · {cp.payment_date.strftime('%d-%b-%Y') if cp.payment_date else ''}",
            amount=float(cp.amount or 0),
            company_id=cp.company_id or "CASH",
            extra_children={"allocations": [recycle_bin.serialize_row(a) for a in cp.allocations]},
        )

    for alloc in list(cp.allocations):
        if alloc.allocation_target == "ORDER" and alloc.order_id:
            order = Order.query.get(alloc.order_id)
            if order and order.payment_status != "CANCELLED":
                amt = to_dec(alloc.amount)
                if alloc.allocation_kind == "ORDER_ADJUST":
                    order.deposit_adjusted = float(round2(max(D_ZERO, to_dec(order.deposit_adjusted or 0) - amt)))
                else:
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
    log_audit("REVERSE_PAYMENT", "CustomerPayment", rno, f"Permanently deleted payment {rno} for Customer #{cust_id}")


def apply_order_advance_adjustment(order: Order, adjust_requested):
    """Consumes opening_advance first, then oldest CustomerPayments in the order's book with remaining_advance > 0."""
    req = round2(adjust_requested)
    if req <= D_ZERO:
        return D_ZERO

    cust = Customer.query.get(order.customer_id)
    if not cust:
        return D_ZERO

    co = (order.company_id or "CASH").upper()
    summary = get_customer_ledger_summary(cust.id, company_id=co)
    avail = to_dec(summary.get("advance_balance", 0))
    to_consume = min(req, avail, to_dec(order.grand_total))
    if to_consume <= D_ZERO:
        return D_ZERO

    remaining = to_consume

    # 1. Opening advance first for that book
    if co == "GST":
        ob_type = (cust.opening_gst_type or "COLLECT").upper()
        ob_bal = to_dec(cust.opening_gst or 0)
        ob_used = to_dec(cust.opening_gst_advance_used or 0)
    else:
        ob_type = (cust.opening_balance_type or "COLLECT").upper()
        ob_bal = to_dec(cust.opening_balance or 0)
        ob_used = to_dec(cust.opening_advance_used or 0)

    if ob_type == "PAY":
        ob_avail = round2(max(D_ZERO, ob_bal - ob_used))
        if ob_avail > D_ZERO and remaining > D_ZERO:
            take = min(ob_avail, remaining)
            new_used = float(round2(ob_used + take))
            if co == "GST":
                cust.opening_gst_advance_used = new_used
            else:
                cust.opening_advance_used = new_used
            alloc = PaymentAllocation(
                company_id=co,
                payment_id=None,
                order_id=order.id,
                customer_id=cust.id,
                allocation_target="ORDER",
                allocation_kind="ORDER_ADJUST",
                amount=float(round2(take))
            )
            db.session.add(alloc)
            remaining = round2(remaining - take)

    # 2. Oldest CustomerPayment records in that book
    adv_payments = CustomerPayment.query.filter(
        CustomerPayment.customer_id == cust.id,
        CustomerPayment.company_id == co,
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
            company_id=co,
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


def _reverse_order_links(order: Order):
    """Restores payment allocations, deducted stock/rolls, and linked credit work entries for an order."""
    cust = Customer.query.get(order.customer_id)
    co = (order.company_id or "CASH").upper()

    allocs = PaymentAllocation.query.filter_by(order_id=order.id).all()
    for a in allocs:
        amt = to_dec(a.amount)
        if a.payment_id:
            cp = CustomerPayment.query.get(a.payment_id)
            if cp:
                cp.remaining_advance = float(round2(to_dec(cp.remaining_advance or 0) + amt))
                cp.applied_amount = float(round2(max(D_ZERO, to_dec(cp.applied_amount or 0) - amt)))
        elif a.allocation_kind == "ORDER_ADJUST" and cust:
            if (a.company_id or co) == "GST":
                cust.opening_gst_advance_used = float(round2(max(D_ZERO, to_dec(cust.opening_gst_advance_used or 0) - amt)))
            else:
                cust.opening_advance_used = float(round2(max(D_ZERO, to_dec(cust.opening_advance_used or 0) - amt)))
        db.session.delete(a)

    order_sources = ["ORDER_AUTO", "INVOICE_CONSUMPTION", "WALKIN_RETAIL"]
    old_stock_txns = StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(order_sources)
    ).all()
    affected_stock_ids = {t.stock_item_id for t in old_stock_txns if t.stock_item_id}
    StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(order_sources)
    ).delete(synchronize_session=False)
    db.session.flush()
    for sid in affected_stock_ids:
        sync_physical_rolls_remaining(sid)

    for cw in CreditWorkEntry.query.filter_by(billed_order_id=order.id).all():
        cw.status = "UNBILLED"
        cw.billed_order_id = None
        auto_consume_credit_work_stock(cw)


# ----------------- VOID / CANCEL ORDER (ATOMIC REVERSAL) -----------------
def void_cancel_order(order_id: int):
    order = Order.query.get(order_id)
    if not order:
        raise ValueError("Invoice not found.")
    if order.payment_status == "CANCELLED":
        raise ValueError("Invoice is already cancelled.")

    co = (order.company_id or "CASH").upper()

    direct_total = sum((to_dec(r.amount) for r in order.payments), D_ZERO)
    if direct_total > D_ZERO:
        rno = get_next_receipt_no("CANCEL_REFUND")
        refund_cp = CustomerPayment(
            receipt_no=rno,
            company_id=co,
            customer_id=order.customer_id,
            payment_type="CANCEL_REFUND",
            amount=float(round2(direct_total)),
            applied_amount=0.0,
            remaining_advance=float(round2(direct_total)),
            payment_mode="Advance Credit",
            reference_no=order.job_number,
            notes=f"Auto-converted receipt from cancelled invoice {order.job_number}",
            payment_date=date.today()
        )
        db.session.add(refund_cp)
    for r in list(order.payments):
        db.session.delete(r)

    _reverse_order_links(order)

    order.deposit_adjusted = 0.0
    order.direct_paid = 0.0
    order.allocated_paid = 0.0
    order.advance_paid = 0.0
    order.balance_amount = 0.0
    order.payment_status = "CANCELLED"
    order.job_status = "CANCELLED"

    db.session.flush()
    sync_customer_balance(order.customer_id)
    log_audit("VOID_ORDER", "Order", order.job_number, f"Cancelled invoice {order.job_number}; refunded Rs.{direct_total} to advance")
    return order


# ----------------- PERMANENT DELETE ORDER -----------------
def delete_order_permanently(order_id: int, archive: bool = True) -> str:
    """Permanently deletes an order/invoice row after reversing stock, allocations, credit work & quotation links."""
    order = Order.query.get(order_id)
    if not order:
        raise ValueError("Invoice not found.")

    cust_id = order.customer_id
    job_no = order.job_number
    if archive:
        cname = order.walkin_customer_name if order.is_walkin and order.walkin_customer_name else (order.customer.name if order.customer else f"Customer #{cust_id}")
        dt_lbl = order.order_date.strftime("%d-%b-%Y") if order.order_date else ""
        recycle_bin.archive_deleted_record(
            "Order",
            order,
            title=f"{job_no} — {cname}",
            summary_info=f"{order.document_type or 'Invoice'} · {dt_lbl} · {order.payment_status}",
            amount=float(order.grand_total or 0),
            company_id=order.company_id or "CASH",
            extra_children=recycle_bin.snapshot_order_children(order),
        )

    _reverse_order_links(order)

    for qt in Quotation.query.filter_by(converted_order_id=order.id).all():
        qt.converted_order_id = None
        if qt.status == "CONVERTED":
            qt.status = "OPEN"

    db.session.delete(order)
    db.session.flush()
    sync_customer_balance(cust_id)
    log_audit("DELETE_ORDER", "Order", job_no, f"Permanently deleted invoice {job_no}")
    return job_no


def delete_customer_permanently(customer_id: int, archive: bool = True) -> str:
    """Permanently deletes a customer along with all linked orders (restoring stock), payments, credit work, quotes & rates."""
    cust = Customer.query.get(customer_id)
    if not cust:
        raise ValueError("Customer not found.")
    cname = cust.name
    if archive:
        n_ords = len(list(cust.orders))
        n_pays = len(list(cust.customer_payments))
        recycle_bin.archive_deleted_record(
            "Customer",
            cust,
            title=f"{cname}" + (f" ({cust.phone})" if cust.phone else ""),
            summary_info=f"{n_ords} invoice(s), {n_pays} receipt(s) · Bal ₹{float(cust.current_balance or 0):,.2f}",
            amount=float(cust.current_balance or 0),
            company_id="ALL",
            extra_children=recycle_bin.snapshot_customer_children(cust),
        )

    for o in list(cust.orders):
        delete_order_permanently(o.id, archive=False)
    PaymentAllocation.query.filter_by(customer_id=cust.id).delete(synchronize_session=False)
    for cp in list(cust.customer_payments):
        db.session.delete(cp)
    for cw in CreditWorkEntry.query.filter_by(customer_id=cust.id).all():
        clear_credit_work_stock(cw.id, sync_rolls=False)
        db.session.delete(cw)
    for qt in Quotation.query.filter_by(customer_id=cust.id).all():
        db.session.delete(qt)
    CustomerMediaRate.query.filter_by(customer_id=cust.id).delete(synchronize_session=False)

    db.session.delete(cust)
    db.session.flush()
    log_audit("DELETE_CUSTOMER", "Customer", cname, f"Permanently deleted customer #{customer_id} ({cname})")
    return cname


def delete_purchase_permanently(purchase_id: int, archive: bool = True) -> str:
    """Permanently deletes a Purchase bill and reverses any Stock-IN transactions & PhysicalRoll quantities created by it."""
    pur = Purchase.query.get(purchase_id)
    if not pur:
        raise ValueError("Purchase entry not found.")
    p_no = pur.purchase_no
    if archive:
        sname = pur.supplier.name if pur.supplier else f"Supplier #{pur.supplier_id}"
        dt_lbl = pur.purchase_date.strftime("%d-%b-%Y") if pur.purchase_date else ""
        recycle_bin.archive_deleted_record(
            "Purchase",
            pur,
            title=f"{p_no} — {sname}",
            summary_info=f"Ref: {pur.bill_ref or '-'} · {dt_lbl} · {pur.description or ''}"[:280],
            amount=float(pur.grand_total or 0),
            company_id=pur.company_id or "CASH",
            extra_children=recycle_bin.snapshot_purchase_children(pur),
        )

    pur_txns = StockTransaction.query.filter(
        StockTransaction.ref_id == pur.id,
        StockTransaction.source.in_(["PURCHASE", "PURCHASE_ROLL_BILL"])
    ).all()
    affected_sids = {t.stock_item_id for t in pur_txns if t.stock_item_id}
    for t in pur_txns:
        db.session.delete(t)
    db.session.flush()
    for sid in affected_sids:
        sync_physical_rolls_remaining(sid)

    for sp in SupplierPayment.query.filter_by(purchase_id=pur.id).all():
        sp.purchase_id = None

    db.session.delete(pur)
    db.session.flush()
    log_audit("DELETE_PURCHASE", "Purchase", p_no, f"Permanently deleted purchase {p_no} and reversed stock IN")
    return p_no


def delete_supplier_payment_permanently(sp_id: int, archive: bool = True) -> float:
    """Permanently deletes a SupplierPayment entry."""
    sp = SupplierPayment.query.get(sp_id)
    if not sp:
        raise ValueError("Supplier payment not found.")
    amt = float(sp.amount or 0)
    sup_id = sp.supplier_id
    if archive:
        sname = sp.supplier.name if sp.supplier else f"Supplier #{sup_id}"
        recycle_bin.archive_deleted_record(
            "SupplierPayment",
            sp,
            title=f"Supplier Pay — {sname}",
            summary_info=f"{sp.payment_mode or 'Cash'} · {sp.payment_date.strftime('%d-%b-%Y') if sp.payment_date else ''}",
            amount=amt,
            company_id=sp.company_id or "CASH",
        )
    db.session.delete(sp)
    db.session.flush()
    log_audit("DELETE_SUPPLIER_PAYMENT", "SupplierPayment", sp_id, f"Deleted Rs.{amt} for Supplier #{sup_id}")
    return amt


def delete_supplier_permanently(supplier_id: int, archive: bool = True) -> str:
    """Permanently deletes a Supplier plus all linked purchases (reversing stock) and supplier payments."""
    sup = Supplier.query.get(supplier_id)
    if not sup:
        raise ValueError("Supplier not found.")
    sname = sup.name
    if archive:
        recycle_bin.archive_deleted_record(
            "Supplier",
            sup,
            title=f"{sname}" + (f" ({sup.phone})" if sup.phone else ""),
            summary_info=f"{len(list(sup.purchases))} purchase(s), {len(list(sup.payments))} payment(s)",
            amount=0.0,
            company_id="ALL",
            extra_children=recycle_bin.snapshot_supplier_children(sup),
        )
    for p in list(sup.purchases):
        delete_purchase_permanently(p.id, archive=False)
    for sp in list(sup.payments):
        db.session.delete(sp)
    db.session.delete(sup)
    db.session.flush()
    log_audit("DELETE_SUPPLIER", "Supplier", sname, f"Permanently deleted supplier #{supplier_id} ({sname})")
    return sname


def delete_stock_item_permanently(item_id: int, archive: bool = True) -> str:
    """Permanently deletes a StockItem and cleans/cascades dependent mappings, rolls & transactions."""
    it = StockItem.query.get(item_id)
    if not it:
        raise ValueError("Stock item not found.")
    iname = it.name
    if archive:
        m = get_stock_item_metrics(it)
        recycle_bin.archive_deleted_record(
            "StockItem",
            it,
            title=f"{iname} ({m['stock_type']})",
            summary_info=f"Bal: {m['balance']} {m['stock_unit']} · {it.specification or ''}"[:280],
            amount=float(m.get("valuation") or 0),
            company_id=it.company_id or "CASH",
            extra_children=recycle_bin.snapshot_stock_item_children(it),
        )
    Purchase.query.filter_by(stock_item_id=it.id).update({"stock_item_id": None}, synchronize_session=False)
    MediaRecipeItem.query.filter_by(stock_item_id=it.id).update({"stock_item_id": None}, synchronize_session=False)
    FlexOrderItem.query.filter_by(stock_item_id=it.id).update({"stock_item_id": None}, synchronize_session=False)
    db.session.delete(it)
    db.session.flush()
    log_audit("DELETE_STOCK_ITEM", "StockItem", iname, f"Permanently deleted stock item #{item_id}")
    return iname


def delete_stock_transaction_permanently(txn_id: int, archive: bool = True) -> int:
    """Permanently deletes a StockTransaction and syncs PhysicalRoll balance."""
    txn = StockTransaction.query.get(txn_id)
    if not txn:
        raise ValueError("Stock transaction not found.")
    sid = txn.stock_item_id
    if archive:
        st_nm = txn.stock_item.name if txn.stock_item else f"Stock #{sid}"
        recycle_bin.archive_deleted_record(
            "StockTransaction",
            txn,
            title=f"{txn.txn_type} — {st_nm}",
            summary_info=f"Qty: {txn.quantity} · Source: {txn.source} · {txn.notes or ''}"[:280],
            amount=float(txn.cost_amount or 0),
            company_id=txn.company_id or "CASH",
        )
    db.session.delete(txn)
    db.session.flush()
    if sid:
        sync_physical_rolls_remaining(sid)
    log_audit("DELETE_STOCK_TXN", "StockTransaction", txn_id, f"Deleted txn #{txn_id} for StockItem #{sid}")
    return sid


def delete_salary_payout_permanently(payout_id: int, archive: bool = True) -> str:
    """Permanently deletes a SalaryPayout and reverses any advance recovery made during that payout."""
    sp = SalaryPayout.query.get(payout_id)
    if not sp:
        raise ValueError("Salary payout not found.")
    emp_name = sp.employee.name if sp.employee else str(sp.employee_id)
    if archive:
        recycle_bin.archive_deleted_record(
            "SalaryPayout",
            sp,
            title=f"Salary — {emp_name} ({sp.month_year})",
            summary_info=f"Present: {sp.present_days}d · Adv Adj: ₹{float(sp.advance_adjusted or 0):,.2f}",
            amount=float(sp.net_payable or 0),
            company_id="ALL",
        )
    adv_adj = round(float(sp.advance_adjusted or 0), 2)
    if adv_adj > 0:
        rem = adv_adj
        advs = EmployeeAdvance.query.filter(
            EmployeeAdvance.employee_id == sp.employee_id,
            EmployeeAdvance.recovered_amount > 0
        ).order_by(EmployeeAdvance.advance_date.desc(), EmployeeAdvance.id.desc()).all()
        for a in advs:
            if rem <= 0.005:
                break
            rec = float(a.recovered_amount or 0)
            give_back = round(min(rem, rec), 2)
            a.recovered_amount = round(rec - give_back, 2)
            a.status = "PENDING" if a.recovered_amount <= 0.005 else "PARTIAL"
            rem = round(rem - give_back, 2)
    db.session.delete(sp)
    db.session.flush()
    log_audit("DELETE_SALARY_PAYOUT", "SalaryPayout", payout_id, f"Deleted payout for {emp_name} ({sp.month_year})")
    return emp_name


def delete_employee_permanently(emp_id: int, archive: bool = True) -> str:
    """Permanently deletes an Employee along with Attendance, Advances, and SalaryPayouts."""
    emp = Employee.query.get(emp_id)
    if not emp:
        raise ValueError("Employee not found.")
    ename = emp.name
    if archive:
        recycle_bin.archive_deleted_record(
            "Employee",
            emp,
            title=f"{ename} ({emp.role or 'Staff'})",
            summary_info=f"Salary ₹{float(emp.monthly_salary or 0):,.2f} · {len(list(emp.salaries))} payout(s)",
            amount=float(emp.monthly_salary or 0),
            company_id="ALL",
            extra_children=recycle_bin.snapshot_employee_children(emp),
        )
    db.session.delete(emp)
    db.session.flush()
    log_audit("DELETE_EMPLOYEE", "Employee", ename, f"Permanently deleted employee #{emp_id}")
    return ename


def delete_quotation_permanently(quote_id: int) -> str:
    qt = Quotation.query.get(quote_id)
    if not qt:
        raise ValueError("Quotation not found.")
    qno = qt.quote_number
    cname = qt.customer.name if qt.customer else f"Customer #{qt.customer_id}"
    recycle_bin.archive_deleted_record(
        "Quotation", qt, title=f"{qno} — {cname}",
        summary_info=f"{qt.quote_date.strftime('%d-%b-%Y') if qt.quote_date else ''} · {qt.status}",
        amount=float(qt.grand_total or 0), company_id="ALL",
        extra_children={"items": [recycle_bin.serialize_row(it) for it in (qt.items or [])]},
    )
    db.session.delete(qt)
    db.session.flush()
    log_audit("DELETE_QUOTATION", "Quotation", qno, f"Permanently deleted quotation {qno}")
    return qno


def delete_credit_work_permanently(entry_id: int) -> float:
    cw = CreditWorkEntry.query.get(entry_id)
    if not cw:
        raise ValueError("Credit work entry not found.")
    amt = float(cw.amount or 0)
    cname = cw.walkin_customer_name if cw.is_walkin and cw.walkin_customer_name else (cw.customer.name if cw.customer else f"Customer #{cw.customer_id}")
    recycle_bin.archive_deleted_record(
        "CreditWorkEntry", cw, title=f"Credit Work — {cname} ({cw.media_name})",
        summary_info=f"{cw.work_date.strftime('%d-%b-%Y') if cw.work_date else ''} · Qty {cw.quantity} · {cw.status}",
        amount=amt, company_id=cw.company_id or "CASH",
    )
    clear_credit_work_stock(cw.id)
    db.session.delete(cw)
    db.session.flush()
    log_audit("DELETE_CREDIT_WORK", "CreditWorkEntry", entry_id, f"Deleted entry Rs.{cw.amount}")
    return amt


def delete_expense_permanently(exp_id: int) -> float:
    ex = Expense.query.get(exp_id)
    if not ex:
        raise ValueError("Expense not found.")
    amt = float(ex.amount or 0)
    recycle_bin.archive_deleted_record(
        "Expense", ex, title=f"{ex.category} — {ex.description or 'Expense'}",
        summary_info=f"{ex.expense_date.strftime('%d-%b-%Y') if ex.expense_date else ''} · {ex.payment_mode}",
        amount=amt, company_id=ex.company_id or "CASH",
    )
    db.session.delete(ex)
    db.session.flush()
    log_audit("DELETE_EXPENSE", "Expense", exp_id, f"Deleted Rs.{amt}")
    return amt


def delete_media_permanently(media_id: int) -> str:
    m = MediaMaster.query.get(media_id)
    if not m:
        raise ValueError("Media item not found.")
    mname = m.name
    recycle_bin.archive_deleted_record(
        "MediaMaster", m, title=f"{mname} ({m.category})",
        summary_info=f"Rate: ₹{float(m.default_rate or 0):,.2f}/{m.unit} · {len(list(m.recipe_items or []))} layer(s)",
        amount=float(m.default_rate or 0), company_id="ALL",
        extra_children={"recipe_items": [recycle_bin.serialize_row(r) for r in (m.recipe_items or [])]},
    )
    db.session.delete(m)
    db.session.flush()
    log_audit("DELETE_MEDIA", "MediaMaster", mname, f"Deleted media '{mname}'")
    return mname


def delete_employee_advance_permanently(adv_id: int) -> tuple:
    adv = EmployeeAdvance.query.get(adv_id)
    if not adv:
        raise ValueError("Employee advance not found.")
    emp_name = adv.employee.name if adv.employee else str(adv.employee_id)
    amt = float(adv.amount or 0)
    recycle_bin.archive_deleted_record(
        "EmployeeAdvance", adv, title=f"Advance — {emp_name}",
        summary_info=f"{adv.advance_date.strftime('%d-%b-%Y') if adv.advance_date else ''} · {adv.payment_mode} · {adv.notes or ''}"[:280],
        amount=amt, company_id="ALL",
    )
    db.session.delete(adv)
    db.session.flush()
    log_audit("DELETE_EMPLOYEE_ADVANCE", "Employee", emp_name, f"Deleted advance Rs.{amt:,.2f}")
    return emp_name, amt


def delete_attendance_permanently(att_id: int) -> None:
    rec = Attendance.query.get(att_id)
    if not rec:
        raise ValueError("Attendance record not found.")
    ename = rec.employee.name if rec.employee else f"Employee #{rec.employee_id}"
    recycle_bin.archive_deleted_record(
        "Attendance", rec, title=f"Attendance — {ename} ({rec.att_date})",
        summary_info=f"Status: {rec.status}", amount=0.0, company_id="ALL",
    )
    db.session.delete(rec)
    db.session.flush()
    log_audit("DELETE_ATTENDANCE", "Attendance", att_id, f"Deleted attendance for {ename}")


def delete_machine_log_permanently(log_id: int) -> None:
    ml = MachineCounterLog.query.get(log_id)
    if not ml:
        raise ValueError("Machine log not found.")
    recycle_bin.archive_deleted_record(
        "MachineCounterLog", ml, title=f"{ml.machine_name} ({ml.log_date})",
        summary_info=f"Run: {ml.actual_run} · Billed: {ml.billed_impressions}",
        amount=float(ml.actual_run or 0), company_id="ALL",
    )
    db.session.delete(ml)
    db.session.flush()
    log_audit("DELETE_MACHINE_LOG", "MachineCounterLog", log_id, "Deleted machine counter entry")


def delete_price_list_item_permanently(item_id: int) -> str:
    it = ProductPriceItem.query.get(item_id)
    if not it:
        raise ValueError("Price list item not found.")
    pname = it.product_name
    recycle_bin.archive_deleted_record(
        "ProductPriceItem", it, title=f"{pname} ({it.category})",
        summary_info=f"Spec: {it.size_or_spec} · Qty: {it.quantity_label}",
        amount=float(it.price or 0), company_id="ALL",
    )
    db.session.delete(it)
    db.session.flush()
    log_audit("DELETE_PRICE_ITEM", "ProductPriceItem", pname, f"Deleted '{pname}' from Price List")
    return pname


def delete_digital_slab_permanently(slab_id: int) -> str:
    s = DigitalSlabRate.query.get(slab_id)
    if not s:
        raise ValueError("Digital slab not found.")
    mname = s.media_name
    recycle_bin.archive_deleted_record(
        "DigitalSlabRate", s, title=f"Digital Slab — {mname} ({s.min_qty}-{s.max_qty})",
        summary_info=f"Single: ₹{s.rate_single_side} · Both: ₹{s.rate_both_side}",
        amount=float(s.rate_single_side or 0), company_id="ALL",
    )
    db.session.delete(s)
    db.session.flush()
    return mname


def delete_offset_bulk_permanently(rate_id: int) -> str:
    o = OffsetBulkRate.query.get(rate_id)
    if not o:
        raise ValueError("Offset rate not found.")
    iname = o.item_name
    recycle_bin.archive_deleted_record(
        "OffsetBulkRate", o, title=f"Offset — {iname} ({o.quantity} pcs)",
        summary_info=f"{o.paper_gsm} · {o.size}", amount=float(o.total_price or 0), company_id="ALL",
    )
    db.session.delete(o)
    db.session.flush()
    return iname


def restore_deleted_record(rec_id: int):
    return recycle_bin.restore_deleted_record(rec_id)


def purge_deleted_record(rec_id: int) -> str:
    rec = DeletedRecord.query.get(rec_id)
    if not rec:
        raise ValueError("Deleted record not found.")
    title = rec.title
    db.session.delete(rec)
    db.session.flush()
    return title


# ----------------- SUPPLIER LEDGER -----------------
def get_supplier_ledger(supplier_id: int, company_id: str = None) -> dict:
    sup = Supplier.query.get(supplier_id)
    if not sup:
        return {}

    co = (company_id or get_active_company_id() or "CASH").upper()
    if co not in ("CASH", "GST", "ALL"):
        co = "CASH"

    opening = round2(sup.opening_gst_payable or 0) if co == "GST" else (
        round2(to_dec(sup.opening_payable or 0) + to_dec(sup.opening_gst_payable or 0)) if co == "ALL" else round2(sup.opening_payable or 0)
    )

    p_q = Purchase.query.filter_by(supplier_id=sup.id)
    sp_q = SupplierPayment.query.filter_by(supplier_id=sup.id)
    if co in ("CASH", "GST"):
        p_q = p_q.filter_by(company_id=co)
        sp_q = sp_q.filter_by(company_id=co)

    purchases = p_q.order_by(Purchase.purchase_date.asc(), Purchase.id.asc()).all()
    payments = sp_q.order_by(SupplierPayment.payment_date.asc(), SupplierPayment.id.asc()).all()

    total_purchases = sum((to_dec(p.grand_total) for p in purchases), D_ZERO)
    total_paid_on_pur = sum((to_dec(p.paid_amount) for p in purchases), D_ZERO)
    total_sup_payments = sum((to_dec(sp.amount) for sp in payments), D_ZERO)
    payable_balance = round2(max(D_ZERO, opening + total_purchases - total_paid_on_pur - total_sup_payments))

    rows = []
    if opening > D_ZERO:
        rows.append({"date": sup.created_at.date() if sup.created_at else date.today(), "ref": f"OPEN-{co}", "particulars": f"Opening Payable ({co})", "credit": float(opening), "debit": 0.0})
    for p in purchases:
        rows.append({"date": p.purchase_date, "ref": p.purchase_no, "particulars": f"Purchase: {p.description or p.bill_ref or 'Material'}", "credit": float(round2(p.grand_total)), "debit": 0.0, "purchase_id": p.id})
        if to_dec(p.paid_amount) > D_ZERO:
            rows.append({"date": p.purchase_date, "ref": f"{p.purchase_no}-INIT", "particulars": "Paid at Purchase", "credit": 0.0, "debit": float(round2(p.paid_amount))})
    for sp in payments:
        rows.append({"date": sp.payment_date, "ref": f"SPAY-{sp.id:04d}", "particulars": f"Payment ({sp.payment_mode}) {sp.reference_no}", "credit": 0.0, "debit": float(round2(sp.amount)), "sup_pay_id": sp.id})

    rows.sort(key=lambda r: r["date"])
    running = D_ZERO
    for r in rows:
        running = round2(running + to_dec(r["credit"]) - to_dec(r["debit"]))
        r["running_balance"] = float(running)

    return {
        "supplier": sup,
        "company_id": co,
        "opening_payable": float(opening),
        "total_purchases": float(round2(total_purchases)),
        "total_paid": float(round2(total_paid_on_pur + total_sup_payments)),
        "payable_balance": float(payable_balance),
        "rows": rows
    }


# ----------------- OPERATIONAL P&L + OPTIONAL GST REGISTERS -----------------
def compute_operational_pnl(start_date=None, end_date=None, company_id=None) -> dict:
    co = (company_id or get_active_company_id() or "CASH").upper()
    o_q = Order.query.filter(Order.payment_status != "CANCELLED")
    e_q = Expense.query
    p_q = Purchase.query

    if co in ("CASH", "GST"):
        o_q = o_q.filter(Order.company_id == co)
        e_q = e_q.filter(Expense.company_id == co)
        p_q = p_q.filter(Purchase.company_id == co)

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
    output_gst = D_ZERO
    consumed_media_cost = D_ZERO
    printing_cost = D_ZERO
    incomplete_orders = []

    for o in orders:
        if o.taxable_amount and to_dec(o.taxable_amount) > D_ZERO:
            taxable = to_dec(o.taxable_amount)
        else:
            taxable = round2(max(D_ZERO, to_dec(o.subtotal) + to_dec(o.bill_design_charges or 0) - to_dec(o.discount)))
        net_sales += taxable
        output_gst += to_dec(o.gst_amount or 0)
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

    non_inv_purchases = sum((to_dec(p.subtotal) + to_dec(p.other_charges or 0) for p in purchases if not p.stock_item_id), D_ZERO)
    input_gst = sum((to_dec(p.gst_amount or 0) for p in purchases), D_ZERO)

    net_profit = round2(gross_profit - total_expenses - non_inv_purchases)

    return {
        "company_id": co,
        "order_count": len(orders),
        "net_sales": float(round2(net_sales)),
        "output_gst": float(round2(output_gst)),
        "input_gst": float(round2(input_gst)),
        "net_gst_payable": float(round2(output_gst - input_gst)),
        "consumed_media_cost": float(round2(consumed_media_cost)),
        "printing_cost": float(round2(printing_cost)),
        "gross_profit": float(gross_profit),
        "total_expenses": float(round2(total_expenses)),
        "non_inv_purchases": float(round2(non_inv_purchases)),
        "net_profit": float(net_profit),
        "expense_breakdown": expense_breakdown,
        "incomplete_orders": incomplete_orders
    }


def get_non_gst_heading() -> str:
    """Returns customizable heading for Non-GST / Cash bills (default 'ESTIMATE')."""
    prof = CompanyProfile.query.first()
    val = (getattr(prof, "non_gst_heading", "") or "").strip() if prof else ""
    return val or "ESTIMATE"


def get_brand_banner_path(kind: str) -> str:
    """Returns active custom uploaded brand banner path in data_dir, or bundled Vrishali Digital default image."""
    import os
    import sys
    import glob
    import trial_manager

    k = "footer" if (kind or "").lower() == "footer" else "header"
    data_dir = trial_manager.get_data_dir()
    custom_matches = sorted(glob.glob(os.path.join(data_dir, f"brand_{k}_custom.*")))
    for p in custom_matches:
        if os.path.isfile(p):
            return p
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    default_path = os.path.join(base_dir, "static", "img", f"brand_{k}.jpg")
    return default_path if os.path.isfile(default_path) else ""


GST_REGISTER_HEADERS = [
    "Invoice No.",
    "Customer Name",
    "GSTIN",
    "HSN",
    "Quantity",
    "Rate",
    "Invoice Date",
    "Invoice Value",
    "Tax Rate(%)",
    "Taxable value",
    "IGST",
    "Central Tax",
    "State Tax",
    "Cess",
    "State of supply",
]


def _order_gst_row(o: Order, default_state: str) -> dict:
    """Normalizes an Order into the 15-column GST Sales Register row."""
    all_items = (o.flex_items or []) + (o.digital_items or []) + (o.offset_items or []) + (o.other_items or [])
    hsn_list = []
    for it in all_items:
        code = (getattr(it, "hsn_sac", "") or "").strip()
        if code and code not in hsn_list:
            hsn_list.append(code)
    hsn_str = ", ".join(hsn_list) if hsn_list else ("4911" if all_items else "-")

    qty = 0.0
    for it in (o.flex_items or []):
        qty += float(it.total_sqft or it.quantity or 0)
    for it in (o.digital_items or []) + (o.offset_items or []) + (o.other_items or []):
        qty += float(it.quantity or 0)
    qty = round(qty, 2) if qty > 0 else 1.0

    taxable = float(round2(to_dec(o.taxable_amount or o.subtotal or 0)))
    rate = float(round2(to_dec(taxable) / to_dec(qty))) if qty > 0 else taxable
    cust_state = o.customer.state if (o.customer and o.customer.state) else ""
    state_supply = (getattr(o, "state_of_supply", "") or cust_state or default_state or "Maharashtra").strip()

    ca_cust = get_order_customer_display(o, for_ca=True)
    return {
        "id": o.id,
        "invoice_no": o.job_number,
        "customer_name": ca_cust["name"] or "-",
        "gstin": ca_cust["gstin"] or "-",
        "hsn": hsn_str,
        "quantity": qty,
        "rate": rate,
        "invoice_date": o.order_date.strftime("%d-%b-%Y") if o.order_date else "",
        "invoice_value": float(round2(to_dec(o.grand_total or 0))),
        "tax_rate": float(round2(to_dec(o.gst_percent or 0))),
        "taxable_value": taxable,
        "igst": float(round2(to_dec(o.igst or 0))),
        "central_tax": float(round2(to_dec(o.cgst or 0))),
        "state_tax": float(round2(to_dec(o.sgst or 0))),
        "cess": float(round2(to_dec(getattr(o, "cess", 0) or 0))),
        "state_of_supply": state_supply,
    }


def _purchase_gst_row(p: Purchase, default_state: str, stock_hsn_map: dict) -> dict:
    """Normalizes a Purchase into the exact same 15-column GST Register row."""
    qty = float(round2(to_dec(getattr(p, "quantity", 0) or p.stock_qty or 0)))
    if qty <= 0:
        qty = 1.0
    taxable = float(round2(to_dec(p.subtotal or 0)))
    rate = float(round2(to_dec(getattr(p, "rate", 0) or 0)))
    if rate <= 0:
        rate = float(round2(to_dec(taxable) / to_dec(qty))) if qty > 0 else taxable

    hsn = (getattr(p, "hsn_sac", "") or "").strip()
    if not hsn and p.stock_item_id:
        hsn = (stock_hsn_map.get(p.stock_item_id) or "").strip()
    if not hsn:
        hsn = "-"

    sup_state = p.supplier.state if (p.supplier and p.supplier.state) else ""
    state_supply = (getattr(p, "state_of_supply", "") or sup_state or default_state or "Maharashtra").strip()

    return {
        "id": p.id,
        "invoice_no": (p.bill_ref or "").strip() or p.purchase_no,
        "customer_name": p.supplier.name if p.supplier else "-",
        "gstin": (p.supplier.gstin if (p.supplier and p.supplier.gstin) else "-") or "-",
        "hsn": hsn,
        "quantity": qty,
        "rate": rate,
        "invoice_date": p.purchase_date.strftime("%d-%b-%Y") if p.purchase_date else "",
        "invoice_value": float(round2(to_dec(p.grand_total or 0))),
        "tax_rate": float(round2(to_dec(p.gst_rate or 0))),
        "taxable_value": taxable,
        "igst": float(round2(to_dec(p.igst or 0))),
        "central_tax": float(round2(to_dec(p.cgst or 0))),
        "state_tax": float(round2(to_dec(p.sgst or 0))),
        "cess": float(round2(to_dec(getattr(p, "cess", 0) or 0))),
        "state_of_supply": state_supply,
    }


def compute_gst_registers(start_date=None, end_date=None) -> dict:
    """Computes GST Sales Register & GST Purchase Register (Input ITC) cleanly with unified 15-column schema."""
    sq = Order.query.filter(Order.payment_status != "CANCELLED", db.or_(Order.company_id == "GST", Order.gst_amount > 0))
    pq = Purchase.query.filter(db.or_(Purchase.company_id == "GST", Purchase.gst_amount > 0))
    if start_date:
        sq = sq.filter(db.func.date(Order.order_date) >= start_date)
        pq = pq.filter(Purchase.purchase_date >= start_date)
    if end_date:
        sq = sq.filter(db.func.date(Order.order_date) <= end_date)
        pq = pq.filter(Purchase.purchase_date <= end_date)

    sales_rows = sq.order_by(Order.order_date.asc(), Order.id.asc()).all()
    purchase_rows = pq.order_by(Purchase.purchase_date.asc(), Purchase.id.asc()).all()

    default_state = (get_book_profile("GST") or {}).get("state") or "Maharashtra"
    stock_hsn_map = {st.id: st.hsn_sac for st in StockItem.query.all()} if purchase_rows else {}

    sales_register = [_order_gst_row(o, default_state) for o in sales_rows]
    purchase_register = [_purchase_gst_row(p, default_state, stock_hsn_map) for p in purchase_rows]

    s_tot = {
        "count": len(sales_rows),
        "taxable": float(round2(sum((to_dec(r["taxable_value"]) for r in sales_register), D_ZERO))),
        "cgst": float(round2(sum((to_dec(r["central_tax"]) for r in sales_register), D_ZERO))),
        "sgst": float(round2(sum((to_dec(r["state_tax"]) for r in sales_register), D_ZERO))),
        "igst": float(round2(sum((to_dec(r["igst"]) for r in sales_register), D_ZERO))),
        "cess": float(round2(sum((to_dec(r["cess"]) for r in sales_register), D_ZERO))),
        "total_gst": float(round2(sum((to_dec(o.gst_amount or 0) for o in sales_rows), D_ZERO))),
        "grand_total": float(round2(sum((to_dec(r["invoice_value"]) for r in sales_register), D_ZERO))),
    }
    p_tot = {
        "count": len(purchase_rows),
        "subtotal": float(round2(sum((to_dec(r["taxable_value"]) for r in purchase_register), D_ZERO))),
        "cgst": float(round2(sum((to_dec(r["central_tax"]) for r in purchase_register), D_ZERO))),
        "sgst": float(round2(sum((to_dec(r["state_tax"]) for r in purchase_register), D_ZERO))),
        "igst": float(round2(sum((to_dec(r["igst"]) for r in purchase_register), D_ZERO))),
        "cess": float(round2(sum((to_dec(r["cess"]) for r in purchase_register), D_ZERO))),
        "total_gst": float(round2(sum((to_dec(p.gst_amount or 0) for p in purchase_rows), D_ZERO))),
        "total_amount": float(round2(sum((to_dec(r["invoice_value"]) for r in purchase_register), D_ZERO))),
    }
    return {
        "headers": GST_REGISTER_HEADERS,
        "sales": sales_rows,
        "sales_register": sales_register,
        "sales_totals": s_tot,
        "purchases": purchase_rows,
        "purchase_register": purchase_register,
        "purchase_totals": p_tot,
    }


# ----------------- WHATSAPP TEMPLATES -----------------
def render_whatsapp_urls(template_key: str, phone: str, context: dict) -> dict:
    tpl = WhatsAppTemplate.query.filter_by(template_key=template_key).first()
    body = tpl.body if tpl else "Hello {customer}, update from {company}."
    book = get_book_profile(context.get("company_id"))
    data = {
        "company": book["name"],
        "customer": "",
        "invoice_no": "",
        "receipt_no": "",
        "date": date.today().strftime("%d-%b-%Y"),
        "amount": "0.00",
        "total": "0.00",
        "due": "0.00",
        "mode": "Cash",
        **{k: str(v) for k, v in context.items()}
    }
    text = body
    for k, v in data.items():
        text = text.replace(f"{{{k}}}", v)

    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    enc_text = quote(text)
    wa_url = f"https://wa.me/{digits}?text={enc_text}" if digits else f"https://wa.me/?text={enc_text}"
    wa_web_url = f"https://web.whatsapp.com/send?phone={digits}&text={enc_text}" if digits else f"https://web.whatsapp.com/send?text={enc_text}"
    wa_app_url = f"whatsapp://send?phone={digits}&text={enc_text}" if digits else f"whatsapp://send?text={enc_text}"
    return {"wa_url": wa_url, "wa_web_url": wa_web_url, "wa_app_url": wa_app_url, "text": text, "phone": digits}


def render_whatsapp_url(template_key: str, phone: str, context: dict) -> str:
    return render_whatsapp_urls(template_key, phone, context)["wa_url"]


def get_customer_birthday_alerts(days_ahead: int = 7, today_date: date = None) -> dict:
    """Returns customers whose birthday is today or within the next `days_ahead` days, with prebuilt WhatsApp wish links."""
    ref = today_date or date.today()
    co = get_active_company_id()
    custs = Customer.query.filter(Customer.dob.isnot(None)).order_by(Customer.name.asc()).all()
    today_list = []
    upcoming_list = []

    def _safe_bday_for_year(dob_val: date, yr: int) -> date:
        try:
            return date(yr, dob_val.month, dob_val.day)
        except ValueError:
            return date(yr, 2, 28)

    for c in custs:
        if not c.dob:
            continue
        this_yr_bday = _safe_bday_for_year(c.dob, ref.year)
        if this_yr_bday < ref:
            next_bday = _safe_bday_for_year(c.dob, ref.year + 1)
        else:
            next_bday = this_yr_bday
        days_left = (next_bday - ref).days
        if 0 <= days_left <= max(0, int(days_ahead)):
            wa_info = render_whatsapp_urls("BIRTHDAY_WISH", c.phone or "", {"customer": c.name, "company_id": co})
            item = {
                "customer": c,
                "dob": c.dob,
                "next_bday": next_bday,
                "date_label": c.dob.strftime("%d-%b"),
                "days_left": days_left,
                "wa_url": wa_info["wa_url"],
                "wa_app_url": wa_info["wa_app_url"],
                "wa_web_url": wa_info["wa_web_url"],
                "message": wa_info["text"],
            }
            if days_left == 0:
                today_list.append(item)
            else:
                upcoming_list.append(item)

    upcoming_list.sort(key=lambda x: (x["days_left"], (x["customer"].name or "").lower()))
    all_alerts = today_list + upcoming_list
    return {
        "today": today_list,
        "upcoming": upcoming_list,
        "all_alerts": all_alerts,
        "today_count": len(today_list),
        "upcoming_count": len(upcoming_list),
        "total_count": len(all_alerts),
    }
