"""
Core Costing & Profitability Engine for Ampack Rigid Pro (Injection Moulding / Plastic Cutlery ERP).
Calculates exact Raw Material Mix, Machine Production, Packing, Overheads, GST,
Per-Packet / Per-Bori Pricing, Profit Sensitivity Matrix, and Monthly/Annual ROI.
"""


def safe_float(val, default=0.0):
    try:
        if val is None or val == "":
            return float(default)
        return float(val)
    except (ValueError, TypeError):
        return float(default)


def safe_int(val, default=0):
    try:
        if val is None or val == "":
            return int(default)
        return int(round(float(val)))
    except (ValueError, TypeError):
        return int(default)


def build_profit_tiers(
    per_packet_cost_to_us,
    monthly_pouches,
    packets_per_bag,
    total_investment,
    profit_min=50000,
    profit_max=200000,
    profit_step=25000,
    hidden_tiers=None,
    machines_multiplier=1,
):
    """Build Excel-style Profit Target Matrix (e.g. Rs 50,000 to Rs 2,00,000 per machine)."""
    p_min = max(5000, safe_int(profit_min, 50000))
    p_max = max(p_min, safe_int(profit_max, 200000))
    p_step = max(5000, safe_int(profit_step, 25000))

    targets = []
    cur = p_min
    while cur <= p_max and len(targets) < 30:
        targets.append(cur)
        cur += p_step
    if not targets:
        targets = [p_min]

    hidden_set = set(str(x).strip() for x in (hidden_tiers or []) if str(x).strip())
    tiers = []

    for idx, target_profit in enumerate(targets, 1):
        per_pkt_profit = (target_profit / monthly_pouches) if monthly_pouches > 0 else 0.0
        sale_price_pkt = per_packet_cost_to_us + per_pkt_profit
        sale_price_bori = sale_price_pkt * packets_per_bag
        margin_pct = ((per_pkt_profit / sale_price_pkt) * 100.0) if sale_price_pkt > 0 else 0.0
        monthly_roi = ((target_profit / total_investment) * 100.0) if total_investment > 0 else 0.0
        annual_roi = monthly_roi * 12.0
        payback_months = round(total_investment / target_profit, 1) if target_profit > 0 else 0.0

        tiers.append({
            "index": idx,
            "target_profit": target_profit,
            "plant_profit": round(target_profit * machines_multiplier, 2),
            "per_packet_profit": round(per_pkt_profit, 4),
            "sale_price_packet": round(sale_price_pkt, 2),
            "sale_price_packet_exact": round(sale_price_pkt, 4),
            "sale_price_bori": round(sale_price_bori, 2),
            "net_margin_pct": round(margin_pct, 2),
            "monthly_roi_pct": round(monthly_roi, 2),
            "annual_roi_pct": round(annual_roi, 1),
            "payback_months": payback_months,
            "is_hidden": str(target_profit) in hidden_set,
        })

    return tiers


def calculate_product_metrics(
    product,
    virgin_dana=None,
    semi_dana=None,
    packaging=None,
    machine=None,
    custom_selling_price=None,
    custom_target_profit=None,
):
    """
    Calculate complete manufacturing costing, unit economics, profit matrix,
    and plant-level totals for a rigid plastic product profile.
    """
    p = dict(product)

    # 1. Product Basic Specs
    piece_weight_gm = max(0.01, safe_float(p.get("piece_weight_gm"), 2.1))
    color = (p.get("color") or "BIO").strip()

    # 2. Raw Material (Dana) Mix
    virgin_name = virgin_dana["name"] if virgin_dana else (p.get("virgin_dana_name") or "Virgin Dana")
    semi_name = semi_dana["name"] if semi_dana else (p.get("semi_dana_name") or "Semi Dana")

    virgin_rate = safe_float(virgin_dana["rate_per_kg"] if virgin_dana else p.get("virgin_rate_override"), 145.0)
    semi_rate = safe_float(semi_dana["rate_per_kg"] if semi_dana else p.get("semi_rate_override"), 110.0)

    virgin_qty = max(0.0, safe_float(p.get("virgin_qty_kg"), 25.0))
    semi_qty = max(0.0, safe_float(p.get("semi_qty_kg"), 25.0))

    total_batch_kg = virgin_qty + semi_qty
    if total_batch_kg <= 0:
        virgin_qty = 50.0
        total_batch_kg = 50.0

    virgin_amount = round(virgin_qty * virgin_rate, 2)
    semi_amount = round(semi_qty * semi_rate, 2)
    total_batch_amount = round(virgin_amount + semi_amount, 2)
    blended_dana_rate_kg = round(total_batch_amount / total_batch_kg, 2)

    virgin_mix_pct = round((virgin_qty / total_batch_kg) * 100.0, 1)
    semi_mix_pct = round((semi_qty / total_batch_kg) * 100.0, 1)

    # 3. Mould & Production Capacity (1 Machine)
    mould_cavity = max(1, safe_int(p.get("mould_cavity"), 24))
    strokes_per_min = max(0.1, safe_float(p.get("strokes_per_min"), 4.5))
    shift_hours = max(0.5, safe_float(p.get("shift_hours"), 10.5))
    shifts_per_day = max(1, safe_int(p.get("shifts_per_day"), 2))
    working_days_month = max(1, safe_int(p.get("working_days_month"), 25))
    wastage_pct = max(0.0, safe_float(p.get("wastage_pct"), 0.0))

    cycle_time_sec = round(60.0 / strokes_per_min, 2)
    hours_per_day = round(shift_hours * shifts_per_day, 2)
    strokes_per_shift = round(strokes_per_min * 60.0 * shift_hours, 2)
    total_pcs_per_day = int(round(strokes_per_shift * shifts_per_day * mould_cavity))
    total_pcs_per_month = int(total_pcs_per_day * working_days_month)

    net_daily_kg = (total_pcs_per_day * piece_weight_gm) / 1000.0
    daily_dana_kg = round(net_daily_kg * (1.0 + wastage_pct / 100.0), 3)
    monthly_dana_kg = round(daily_dana_kg * working_days_month, 2)
    monthly_raw_material_cost = round(monthly_dana_kg * blended_dana_rate_kg, 2)

    # 4. Packing & Pouch / Bori Specs
    pcs_per_packet = max(1, safe_int(p.get("pcs_per_packet"), 45))
    packets_per_bag = max(1, safe_int(p.get("packets_per_bag"), 70))
    pcs_per_bag = pcs_per_packet * packets_per_bag
    bori_weight_kg = round((pcs_per_bag * piece_weight_gm) / 1000.0, 3)

    daily_bags = round(total_pcs_per_day / pcs_per_bag, 2)
    monthly_bags = round(daily_bags * working_days_month, 2)
    monthly_pouches = int(round(monthly_bags * packets_per_bag))

    pkg = packaging or {
        "id": None,
        "name": "Standard 8x10 Pouch & Bori",
        "pouch_size": "8 X 10",
        "pouch_weight_gm": 4.5,
        "pouch_rate_kg": 285.0,
        "bori_cost_per_bag": 15.0,
        "freight_cost_per_bag": 20.0,
    }
    pouch_size = pkg.get("pouch_size") or "8 X 10"
    pouch_weight_gm = max(0.0, safe_float(pkg.get("pouch_weight_gm"), 4.5))
    pouch_rate_kg = max(0.0, safe_float(pkg.get("pouch_rate_kg"), 285.0))
    bori_cost_per_bag = max(0.0, safe_float(pkg.get("bori_cost_per_bag"), 15.0))
    freight_cost_per_bag = max(0.0, safe_float(pkg.get("freight_cost_per_bag"), 20.0))

    # Accurate Pouch Weight Formula: Monthly Pouches x Pouch Weight (gm) / 1000
    monthly_pouch_kg = round((monthly_pouches * pouch_weight_gm) / 1000.0, 2)
    monthly_pouch_cost = round(monthly_pouch_kg * pouch_rate_kg, 2)
    monthly_bori_cost = round(monthly_bags * bori_cost_per_bag, 2)
    monthly_freight_cost = round(monthly_bags * freight_cost_per_bag, 2)

    # 5. Machine & Monthly Manufacturing Expenses (Per Machine)
    mach = machine or {
        "id": None,
        "name": "Standard Injection Machine",
        "machine_investment": 2500000.0,
        "default_machines": 6,
        "electricity_per_machine": 50000.0,
        "packing_helpers_count": 6,
        "helper_salary": 14000.0,
        "operator_cost": 10000.0,
        "rent_per_machine": 13000.0,
        "sealing_loading_labour": 10000.0,
        "interest_cc_limit": 10000.0,
        "misc_overheads": 15000.0,
    }

    no_of_machines = max(1, safe_int(p.get("no_of_machines"), mach.get("default_machines", 6)))
    machine_investment = max(0.0, safe_float(mach.get("machine_investment"), 2500000.0))
    electricity_cost = max(0.0, safe_float(mach.get("electricity_per_machine"), 50000.0))
    packing_helpers_count = max(0, safe_int(mach.get("packing_helpers_count"), 6))
    helper_salary = max(0.0, safe_float(mach.get("helper_salary"), 14000.0))
    monthly_helpers_cost = round(packing_helpers_count * helper_salary, 2)
    operator_cost = max(0.0, safe_float(mach.get("operator_cost"), 10000.0))
    rent_cost = max(0.0, safe_float(mach.get("rent_per_machine"), 13000.0))
    sealing_loading_cost = max(0.0, safe_float(mach.get("sealing_loading_labour"), 10000.0))
    interest_cc_cost = max(0.0, safe_float(mach.get("interest_cc_limit"), 10000.0))
    misc_overheads_cost = max(0.0, safe_float(mach.get("misc_overheads"), 15000.0))

    expense_breakdown = [
        {"key": "pouch", "label": "Pouch Cost", "amount": monthly_pouch_cost, "category": "Packaging"},
        {"key": "helpers", "label": f"Packing Helpers ({packing_helpers_count} × ₹{helper_salary:,.0f})", "amount": monthly_helpers_cost, "category": "Labour"},
        {"key": "electricity", "label": "Electricity / Machine", "amount": electricity_cost, "category": "Utilities"},
        {"key": "freight", "label": f"Freight (₹{freight_cost_per_bag:g}/bag)", "amount": monthly_freight_cost, "category": "Logistics"},
        {"key": "bori", "label": f"Bori / Bag (₹{bori_cost_per_bag:g}/bag)", "amount": monthly_bori_cost, "category": "Packaging"},
        {"key": "misc", "label": "Misc Overheads", "amount": misc_overheads_cost, "category": "Overhead"},
        {"key": "rent", "label": "Rent / Machine", "amount": rent_cost, "category": "Fixed"},
        {"key": "operator", "label": "Operator Cost", "amount": operator_cost, "category": "Labour"},
        {"key": "sealing", "label": "Sealing / Loading Labour", "amount": sealing_loading_cost, "category": "Labour"},
        {"key": "interest", "label": "Interest on CC Limit", "amount": interest_cc_cost, "category": "Finance"},
    ]

    total_mfg_expenses_month = round(sum(item["amount"] for item in expense_breakdown), 2)
    mfg_expenses_per_kg = round((total_mfg_expenses_month / monthly_dana_kg) if monthly_dana_kg > 0 else 0.0, 2)

    # 6. Grand Total & Unit Costing
    grand_total_cost = round(total_mfg_expenses_month + monthly_raw_material_cost, 2)
    per_packet_base_cost = (grand_total_cost / monthly_pouches) if monthly_pouches > 0 else 0.0

    gst_pct = max(0.0, safe_float(p.get("gst_pct"), 12.0))
    per_packet_gst = per_packet_base_cost * (gst_pct / 100.0)
    per_packet_cost_to_us = per_packet_base_cost + per_packet_gst

    per_packet_raw_material = (monthly_raw_material_cost / monthly_pouches) if monthly_pouches > 0 else 0.0
    per_packet_mfg_expense = (total_mfg_expenses_month / monthly_pouches) if monthly_pouches > 0 else 0.0

    per_bori_base_cost = round(per_packet_base_cost * packets_per_bag, 2)
    per_bori_cost_to_us = round(per_packet_cost_to_us * packets_per_bag, 2)
    per_kg_total_cost = round((grand_total_cost / monthly_dana_kg) if monthly_dana_kg > 0 else 0.0, 2)

    # 7. Capital Investment
    total_investment = round(machine_investment + monthly_raw_material_cost, 2)

    # 8. Profit Matrix Settings & Active Selling Price
    profit_min = max(5000, safe_int(p.get("profit_min"), 50000))
    profit_max = max(profit_min, safe_int(p.get("profit_max"), 200000))
    profit_step = max(5000, safe_int(p.get("profit_step"), 25000))
    hidden_str = str(p.get("hidden_profit_tiers") or "")
    hidden_list = [x.strip() for x in hidden_str.split(",") if x.strip()]

    profit_tiers = build_profit_tiers(
        per_packet_cost_to_us=per_packet_cost_to_us,
        monthly_pouches=monthly_pouches,
        packets_per_bag=packets_per_bag,
        total_investment=total_investment,
        profit_min=profit_min,
        profit_max=profit_max,
        profit_step=profit_step,
        hidden_tiers=hidden_list,
        machines_multiplier=no_of_machines,
    )

    # Determine Active Selling Price
    default_target = min(max(100000, profit_min), profit_max)
    default_sale_price = per_packet_cost_to_us + ((default_target / monthly_pouches) if monthly_pouches > 0 else 0.0)

    if custom_selling_price is not None and safe_float(custom_selling_price, 0) > 0:
        selling_price = safe_float(custom_selling_price)
    elif custom_target_profit is not None:
        t_prof = safe_float(custom_target_profit, default_target)
        selling_price = per_packet_cost_to_us + ((t_prof / monthly_pouches) if monthly_pouches > 0 else 0.0)
    else:
        saved_sp = safe_float(p.get("selected_selling_price"), 0.0)
        if saved_sp > 0:
            selling_price = saved_sp
        else:
            selling_price = default_sale_price

    per_packet_profit = selling_price - per_packet_cost_to_us
    monthly_profit = round(per_packet_profit * monthly_pouches, 2)
    annual_profit = round(monthly_profit * 12.0, 2)
    monthly_revenue = round(selling_price * monthly_pouches, 2)

    per_bori_selling_price = round(selling_price * packets_per_bag, 2)
    per_bori_profit = round(per_packet_profit * packets_per_bag, 2)
    per_piece_selling_price = round(selling_price / pcs_per_packet, 4)

    monthly_roi_pct = round((monthly_profit / total_investment) * 100.0, 2) if total_investment > 0 else 0.0
    annual_roi_pct = round(monthly_roi_pct * 12.0, 1)
    payback_months = round(total_investment / monthly_profit, 1) if monthly_profit > 0 else 0.0

    # Selling Price Percentage Share Analysis (for Donut Chart)
    if selling_price > 0:
        raw_material_pct = round((per_packet_raw_material / selling_price) * 100.0, 1)
        mfg_expense_pct = round((per_packet_mfg_expense / selling_price) * 100.0, 1)
        gst_share_pct = round((per_packet_gst / selling_price) * 100.0, 1)
        profit_share_pct = round((per_packet_profit / selling_price) * 100.0, 1)
    else:
        raw_material_pct = mfg_expense_pct = gst_share_pct = profit_share_pct = 0.0

    # Plant-Level (Multi-Machine) Aggregated Metrics
    plant = {
        "no_of_machines": no_of_machines,
        "daily_pcs": total_pcs_per_day * no_of_machines,
        "monthly_pcs": total_pcs_per_month * no_of_machines,
        "daily_dana_kg": round(daily_dana_kg * no_of_machines, 2),
        "monthly_dana_kg": round(monthly_dana_kg * no_of_machines, 2),
        "daily_bags": round(daily_bags * no_of_machines, 1),
        "monthly_bags": round(monthly_bags * no_of_machines, 1),
        "monthly_pouches": monthly_pouches * no_of_machines,
        "monthly_pouch_kg": round(monthly_pouch_kg * no_of_machines, 2),
        "monthly_raw_material_cost": round(monthly_raw_material_cost * no_of_machines, 2),
        "total_mfg_expenses_month": round(total_mfg_expenses_month * no_of_machines, 2),
        "grand_total_cost": round(grand_total_cost * no_of_machines, 2),
        "machine_investment": round(machine_investment * no_of_machines, 2),
        "total_investment": round(total_investment * no_of_machines, 2),
        "monthly_revenue": round(monthly_revenue * no_of_machines, 2),
        "monthly_profit": round(monthly_profit * no_of_machines, 2),
        "annual_profit": round(annual_profit * no_of_machines, 2),
    }

    return {
        "id": p.get("id"),
        "name": p.get("name", "DESSERT SPOON"),
        "color": color,
        "piece_weight_gm": round(piece_weight_gm, 3),

        # Raw Material Mix
        "virgin_dana_id": p.get("virgin_dana_id"),
        "semi_dana_id": p.get("semi_dana_id"),
        "virgin_dana_name": virgin_name,
        "semi_dana_name": semi_name,
        "virgin_qty_kg": round(virgin_qty, 2),
        "virgin_rate_kg": round(virgin_rate, 2),
        "virgin_amount": virgin_amount,
        "semi_qty_kg": round(semi_qty, 2),
        "semi_rate_kg": round(semi_rate, 2),
        "semi_amount": semi_amount,
        "total_batch_kg": round(total_batch_kg, 2),
        "total_batch_amount": total_batch_amount,
        "blended_dana_rate_kg": blended_dana_rate_kg,
        "virgin_mix_pct": virgin_mix_pct,
        "semi_mix_pct": semi_mix_pct,

        # Mould & Production
        "mould_cavity": mould_cavity,
        "strokes_per_min": strokes_per_min,
        "cycle_time_sec": cycle_time_sec,
        "shift_hours": shift_hours,
        "shifts_per_day": shifts_per_day,
        "hours_per_day": hours_per_day,
        "working_days_month": working_days_month,
        "wastage_pct": wastage_pct,
        "strokes_per_shift": strokes_per_shift,
        "total_pcs_per_day": total_pcs_per_day,
        "total_pcs_per_month": total_pcs_per_month,
        "daily_dana_kg": daily_dana_kg,
        "monthly_dana_kg": monthly_dana_kg,
        "monthly_raw_material_cost": monthly_raw_material_cost,

        # Packing & Pouch / Bori
        "pcs_per_packet": pcs_per_packet,
        "packets_per_bag": packets_per_bag,
        "pcs_per_bag": pcs_per_bag,
        "bori_weight_kg": bori_weight_kg,
        "daily_bags": daily_bags,
        "monthly_bags": monthly_bags,
        "monthly_pouches": monthly_pouches,
        "packaging_id": p.get("packaging_id"),
        "packaging_name": pkg.get("name", "Standard Packaging"),
        "pouch_size": pouch_size,
        "pouch_weight_gm": pouch_weight_gm,
        "pouch_rate_kg": pouch_rate_kg,
        "monthly_pouch_kg": monthly_pouch_kg,
        "monthly_pouch_cost": monthly_pouch_cost,
        "bori_cost_per_bag": bori_cost_per_bag,
        "monthly_bori_cost": monthly_bori_cost,
        "freight_cost_per_bag": freight_cost_per_bag,
        "monthly_freight_cost": monthly_freight_cost,

        # Machine & Expenses
        "machine_id": p.get("machine_id"),
        "machine_name": mach.get("name", "Standard Injection Machine"),
        "no_of_machines": no_of_machines,
        "machine_investment": machine_investment,
        "electricity_cost": electricity_cost,
        "packing_helpers_count": packing_helpers_count,
        "helper_salary": helper_salary,
        "monthly_helpers_cost": monthly_helpers_cost,
        "operator_cost": operator_cost,
        "rent_cost": rent_cost,
        "sealing_loading_cost": sealing_loading_cost,
        "interest_cc_cost": interest_cc_cost,
        "misc_overheads_cost": misc_overheads_cost,
        "expense_breakdown": expense_breakdown,
        "total_mfg_expenses_month": total_mfg_expenses_month,
        "mfg_expenses_per_kg": mfg_expenses_per_kg,

        # Grand Totals & Per-Unit Costing
        "grand_total_cost": grand_total_cost,
        "per_kg_total_cost": per_kg_total_cost,
        "per_packet_raw_material": round(per_packet_raw_material, 4),
        "per_packet_mfg_expense": round(per_packet_mfg_expense, 4),
        "per_packet_base_cost": round(per_packet_base_cost, 4),
        "gst_pct": gst_pct,
        "per_packet_gst": round(per_packet_gst, 4),
        "per_packet_cost_to_us": round(per_packet_cost_to_us, 4),
        "per_bori_base_cost": per_bori_base_cost,
        "per_bori_cost_to_us": per_bori_cost_to_us,

        # Selling Price, Profit & ROI
        "selling_price": round(selling_price, 2),
        "selling_price_exact": round(selling_price, 4),
        "per_packet_profit": round(per_packet_profit, 4),
        "per_bori_selling_price": per_bori_selling_price,
        "per_bori_profit": per_bori_profit,
        "per_piece_selling_price": per_piece_selling_price,
        "monthly_revenue": monthly_revenue,
        "monthly_profit": monthly_profit,
        "annual_profit": annual_profit,
        "total_investment": total_investment,
        "monthly_roi_pct": monthly_roi_pct,
        "annual_roi_pct": annual_roi_pct,
        "payback_months": payback_months,

        # Breakdown Percentages
        "raw_material_pct": raw_material_pct,
        "mfg_expense_pct": mfg_expense_pct,
        "gst_share_pct": gst_share_pct,
        "profit_share_pct": profit_share_pct,

        # Profit Matrix
        "profit_min": profit_min,
        "profit_max": profit_max,
        "profit_step": profit_step,
        "hidden_profit_tiers": hidden_list,
        "profit_tiers": profit_tiers,

        # Multi-Machine Plant Totals
        "plant": plant,
    }
