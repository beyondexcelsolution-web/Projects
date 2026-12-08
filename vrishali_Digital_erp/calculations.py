from decimal import Decimal, ROUND_HALF_UP

D_ZERO = Decimal("0.00")
D_100 = Decimal("100")
D_12 = Decimal("12")
D_30_48 = Decimal("30.48")


def to_dec(val, default="0"):
    if val is None or val == "":
        return Decimal(default)
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except Exception:
        return Decimal(default)


def round2(val) -> Decimal:
    return to_dec(val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def round4(val) -> Decimal:
    return to_dec(val).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def f2(val) -> float:
    return float(round2(val))


def f4(val) -> float:
    return float(round4(val))


def calc_sqft(width, height, unit="ft", quantity=1) -> tuple[Decimal, Decimal]:
    """Returns (area_per_unit_sqft, total_area_sqft) using exact Decimal math."""
    w = to_dec(width)
    h = to_dec(height)
    q = to_dec(quantity, "1")
    u = (unit or "ft").strip().lower()

    if u in ("in", "inch", "inches"):
        w_ft = w / D_12
        h_ft = h / D_12
    elif u in ("cm", "centimeter", "centimeters"):
        w_ft = w / D_30_48
        h_ft = h / D_30_48
    else:
        w_ft = w
        h_ft = h

    area_per_unit = round4(w_ft * h_ft)
    total_area = round4(area_per_unit * q)
    return area_per_unit, total_area


def calc_flex_item(width, height, unit, quantity, rate_per_sqft,
                   design_charges=0, rivet_charges=0, framing_charges=0, other_charges=0) -> dict:
    _, total_sqft = calc_sqft(width, height, unit, quantity)
    rate = to_dec(rate_per_sqft)
    base = round2(total_sqft * rate)
    extras = (
        round2(design_charges)
        + round2(rivet_charges)
        + round2(framing_charges)
        + round2(other_charges)
    )
    total = round2(max(D_ZERO, base + extras))
    return {
        "total_sqft": float(round2(total_sqft)),
        "exact_sqft": float(total_sqft),
        "base_amount": float(base),
        "total_amount": float(total),
    }


def calc_roll_consumption_sqft(width, height, unit, quantity, roll_gap_inches=0) -> Decimal:
    """Mapped Flex media auto-consumes (width_ft + roll_gap_inches / 12) * height_ft * qty."""
    w = to_dec(width)
    h = to_dec(height)
    q = to_dec(quantity, "1")
    gap = to_dec(roll_gap_inches)
    u = (unit or "ft").strip().lower()

    if u in ("in", "inch", "inches"):
        w_ft = w / D_12
        h_ft = h / D_12
    elif u in ("cm", "centimeter", "centimeters"):
        w_ft = w / D_30_48
        h_ft = h / D_30_48
    else:
        w_ft = w
        h_ft = h

    effective_w = w_ft + (gap / D_12)
    return round4(effective_w * h_ft * q)


def calc_order_totals(subtotal, discount=0, gst_percent=0, bill_design_charges=0,
                      company_id="CASH", gst_treatment="Exclusive", gst_kind="CGST-SGST") -> dict:
    """
    Exact Decimal invoice calculation supporting BOTH:
    - Simple Cash / Non-GST Book (or explicit 0% GST)
    - Optional GST Book with Exclusive / Inclusive treatment & CGST+SGST vs IGST split.
    Preserves backward compatibility when called with just (subtotal, discount, gst_percent, bill_design_charges).
    """
    sub = round2(subtotal)
    design = round2(bill_design_charges)
    gross = round2(sub + design)
    disc = round2(discount)
    if disc < D_ZERO:
        disc = D_ZERO
    if disc > gross:
        disc = gross

    net = round2(max(D_ZERO, gross - disc))
    co = str(company_id or "CASH").upper()
    gst_pct = max(D_ZERO, to_dec(gst_percent))
    if co == "CASH" and gst_pct == D_ZERO:
        effective_pct = D_ZERO
    elif co == "CASH" and gst_pct > D_ZERO:
        # Backward compatible: if caller explicitly passes gst_percent on legacy/Cash call, honor it!
        effective_pct = gst_pct
    else:
        effective_pct = gst_pct

    inclusive = str(gst_treatment or "Exclusive").strip().lower() == "inclusive"
    igst_mode = str(gst_kind or "CGST-SGST").strip().upper() == "IGST"

    if effective_pct > D_ZERO:
        if inclusive:
            divisor = Decimal("1") + (effective_pct / D_100)
            taxable = round2(net / divisor)
            gst_amt = round2(net - taxable)
            grand = net
        else:
            taxable = net
            gst_amt = round2(taxable * effective_pct / D_100)
            grand = round2(taxable + gst_amt)
    else:
        taxable = net
        gst_amt = D_ZERO
        grand = net

    if gst_amt > D_ZERO:
        if igst_mode:
            cgst = D_ZERO
            sgst = D_ZERO
            igst = gst_amt
        else:
            cgst = round2(gst_amt / Decimal("2"))
            sgst = round2(gst_amt - cgst)
            igst = D_ZERO
    else:
        cgst = D_ZERO
        sgst = D_ZERO
        igst = D_ZERO

    return {
        "subtotal": float(sub),
        "bill_design_charges": float(design),
        "discount": float(disc),
        "taxable_amount": float(taxable),
        "gst_percent": float(effective_pct),
        "cgst": float(cgst),
        "sgst": float(sgst),
        "igst": float(igst),
        "gst_amount": float(gst_amt),
        "grand_total": float(grand),
    }


def calc_weighted_avg_cost(opening_qty, opening_rate, in_transactions) -> Decimal:
    """Weighted-average unit cost: (opening_qty * opening_rate + sum(IN cost_amount)) / (opening_qty + sum(IN qty))."""
    oq = to_dec(opening_qty)
    or_ = to_dec(opening_rate)
    total_qty = oq
    total_cost = oq * or_

    for qty, cost_amt in in_transactions:
        total_qty += to_dec(qty)
        total_cost += to_dec(cost_amt)

    if total_qty <= D_ZERO:
        return round2(or_)
    return round4(total_cost / total_qty)


def calc_prorata_salary(monthly_salary, present_days, half_days, bonus=0, deduction=0) -> dict:
    """Auto-calculates pro-rata salary from (Present + 0.5 * Half Days) / 30 * monthly_salary + Bonus - Deduction."""
    sal = to_dec(monthly_salary)
    eff_days = to_dec(present_days) + (to_dec(half_days) * Decimal("0.5"))
    base_earned = round2((sal / Decimal("30")) * eff_days)
    bon = round2(bonus)
    ded = round2(deduction)
    net_pay = round2(max(D_ZERO, base_earned + bon - ded))
    return {
        "effective_days": float(eff_days),
        "earned_salary": float(base_earned),
        "bonus": float(bon),
        "deduction": float(ded),
        "net_payable": float(net_pay),
    }
