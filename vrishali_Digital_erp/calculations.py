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


def calc_roll_consumption_breakdown(width, height, unit, quantity, roll_gap_inches=0, roll_width_ft=0) -> dict:
    """
    Computes exact roll usage splitting printed area, roll-width trim waste (e.g. 3x4 job on 4ft roll = 16 sqft
    with 4 sqft trim waste), and machine cutting gap.
    """
    w = to_dec(width)
    h = to_dec(height)
    q = max(D_ZERO, to_dec(quantity, "1"))
    gap = max(D_ZERO, to_dec(roll_gap_inches))
    rw = max(D_ZERO, to_dec(roll_width_ft))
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

    printed_sqft = round4(w_ft * h_ft * q)
    w_across = w_ft
    run_h = h_ft
    effective_roll_w = w_ft

    if rw > D_ZERO and w_ft > D_ZERO and h_ft > D_ZERO:
        if w_ft > rw >= h_ft:
            w_across, run_h = h_ft, w_ft
        if Decimal("0") < (rw - w_across) <= Decimal("3.0"):
            effective_roll_w = rw
        else:
            effective_roll_w = w_across

    roll_strip_sqft = round4(effective_roll_w * run_h * q)
    trim_waste_sqft = max(D_ZERO, round4(roll_strip_sqft - printed_sqft))
    gap_sqft = round4((gap / D_12) * run_h * q) if gap > D_ZERO else D_ZERO
    total_consumed_sqft = round4(roll_strip_sqft + gap_sqft)

    return {
        "printed_sqft": printed_sqft,
        "trim_waste_sqft": trim_waste_sqft,
        "gap_sqft": gap_sqft,
        "total_waste_sqft": round4(trim_waste_sqft + gap_sqft),
        "total_consumed_sqft": total_consumed_sqft,
    }


def calc_roll_consumption_sqft(width, height, unit, quantity, roll_gap_inches=0, roll_width_ft=0) -> Decimal:
    """Mapped Flex media auto-consumes (effective_roll_w + roll_gap_inches / 12) * run_h * qty."""
    return calc_roll_consumption_breakdown(
        width, height, unit, quantity, roll_gap_inches=roll_gap_inches, roll_width_ft=roll_width_ft
    )["total_consumed_sqft"]


def calc_order_totals(subtotal, discount=0, gst_percent=0, bill_design_charges=0,
                      company_id="CASH", gst_treatment="Exclusive", gst_kind="CGST-SGST",
                      round_off=0.0, auto_round_off=False) -> dict:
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

    if auto_round_off:
        rounded_grand = grand.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        ro = round2(rounded_grand - grand)
    elif to_dec(round_off) != D_ZERO:
        ro = round2(round_off)
    else:
        ro = D_ZERO
    final_grand = round2(max(D_ZERO, grand + ro))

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
        "round_off": float(ro),
        "grand_total": float(final_grand),
    }


def calc_weighted_avg_cost(opening_qty, opening_rate, in_transactions) -> Decimal:
    """Weighted-average unit cost over valued opening stock and valued IN transactions (cost_amount > 0)."""
    oq = max(D_ZERO, to_dec(opening_qty))
    or_ = max(D_ZERO, to_dec(opening_rate))
    total_qty = oq if or_ > D_ZERO else D_ZERO
    total_cost = (oq * or_) if or_ > D_ZERO else D_ZERO

    for qty, cost_amt in in_transactions:
        q_val = to_dec(qty)
        c_val = to_dec(cost_amt)
        if q_val > D_ZERO and c_val > D_ZERO:
            total_qty += q_val
            total_cost += c_val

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
