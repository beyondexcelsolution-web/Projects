from typing import List, Optional, Dict, Any

ROLE_ORDER = {
    "SUPER_ADMIN": 0,
    "ADMIN": 1,
    "SR_VERTICAL_HEAD": 2,
    "VERTICAL_HEAD": 3,
    "SOUTH_VERTICAL_HEAD": 4,
    "HEAD_PNL_MANAGER": 5,
    "PNL_MANAGER": 6,
    "EMPLOYEE": 7,
}

ROLE_LABELS = {
    "SUPER_ADMIN": "Super Admin",
    "ADMIN": "Admin",
    "SR_VERTICAL_HEAD": "Senior Vertical Head",
    "VERTICAL_HEAD": "Vertical Head",
    "SOUTH_VERTICAL_HEAD": "South Vertical Head",
    "HEAD_PNL_MANAGER": "Head P&L Manager",
    "PNL_MANAGER": "P&L Manager / Branch Manager",
    "EMPLOYEE": "Employee",
}

ORG_ROLES = (
    "SR_VERTICAL_HEAD",
    "VERTICAL_HEAD",
    "SOUTH_VERTICAL_HEAD",
    "HEAD_PNL_MANAGER",
    "PNL_MANAGER",
    "EMPLOYEE",
)


def get_settings(conn) -> Dict[str, float]:
    rows = conn.execute("SELECT key, value FROM pnl_settings").fetchall()
    out = {
        "company_profit_pct": 10.0,
        "manager_payout_pct": 90.0,
        "tds_retention_pct": 10.0,
        "include_salary_incentive": 0.0,
    }
    for r in rows:
        try:
            out[r["key"]] = float(r["value"])
        except Exception:
            pass
    out["manager_payout_pct"] = round(100.0 - out["company_profit_pct"], 2)
    return out


def get_subtree_ids(conn, root_user_id: int) -> List[int]:
    rows = conn.execute(
        """
        WITH RECURSIVE tree(id) AS (
            SELECT id FROM users WHERE id = ?
            UNION ALL
            SELECT u.id FROM users u
            INNER JOIN tree t ON u.parent_id = t.id
        )
        SELECT id FROM tree
        """,
        (root_user_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def resolve_scope_user_ids(conn, current_user, filter_user_id: Optional[int] = None) -> Optional[List[int]]:
    is_admin = current_user["role"] in ("SUPER_ADMIN", "ADMIN")
    if is_admin:
        if filter_user_id:
            return get_subtree_ids(conn, int(filter_user_id))
        return None
    allowed = get_subtree_ids(conn, current_user["id"])
    if filter_user_id and int(filter_user_id) in allowed:
        return get_subtree_ids(conn, int(filter_user_id))
    return allowed


def _in_clause(col: str, ids: Optional[List[int]]):
    if ids is None:
        return "", []
    if not ids:
        return " AND 1=0 ", []
    placeholders = ",".join("?" for _ in ids)
    return f" AND {col} IN ({placeholders}) ", list(ids)


def get_available_months(conn) -> List[str]:
    rows = conn.execute(
        """
        SELECT report_month FROM pnl_cases
        UNION SELECT report_month FROM expenses
        UNION SELECT report_month FROM salary_records
        UNION SELECT report_month FROM recovery_cases
        UNION SELECT report_month FROM old_adjustments
        UNION SELECT '2026-10'
        UNION SELECT '2026-11'
        ORDER BY report_month DESC
        """
    ).fetchall()
    return [r["report_month"] for r in rows if r["report_month"]]


def calculate_pnl(conn, report_month: str, user_ids: Optional[List[int]] = None) -> Dict[str, Any]:
    """
    90% DSA Payout / 10% Mandatory Company Profit P&L Engine:
    - Mandatory Company Profit = 10% of Bank Billing (Revenue)
    - 90% Manager / DSA Payout Pool = 90% of Revenue
    - Separate Salary & Approved Salary Justification under Expenses
    - Separate Rental, Office, Travel, Other Expenses
    - Separate Old Adjustments (carry-forward balances)
    - 5 Separate Adjustment/Recovery lines: Adjustments (Missed), SDSR, PBS, NF, Clash Cases
    - All costs managed within the 90% Payout Pool
    """
    settings = get_settings(conn)
    comp_profit_pct = settings["company_profit_pct"]
    mgr_pool_pct = settings["manager_payout_pct"]
    inc_sal_incentive = settings["include_salary_incentive"] >= 1.0

    w_clause, w_params = _in_clause("owner_user_id", user_ids)

    # 1. Loan Business, Revenue & DSA Payouts
    pnl_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS case_count,
            COALESCE(SUM(disbursal_amount), 0) AS total_disbursal,
            COALESCE(SUM(total_billing), 0) AS total_revenue,
            COALESCE(SUM(dsa_amount), 0) AS dsa_payout,
            COALESCE(SUM(CASE WHEN payment_status='Paid' THEN paid_amount ELSE 0 END), 0) AS dsa_paid_amount,
            SUM(CASE WHEN payment_status='Paid' THEN 1 ELSE 0 END) AS dsa_paid_count,
            COALESCE(SUM(incentives), 0) AS case_incentives,
            SUM(CASE WHEN sourcing_type='Self' THEN 1 ELSE 0 END) AS self_cases,
            SUM(CASE WHEN sourcing_type='Referral' THEN 1 ELSE 0 END) AS referral_cases
        FROM pnl_cases
        WHERE report_month = ? {w_clause}
        """,
        [report_month] + w_params,
    ).fetchone()

    total_disbursal = round(pnl_row["total_disbursal"], 2)
    total_revenue = round(pnl_row["total_revenue"], 2)
    dsa_payout = round(pnl_row["dsa_payout"], 2)
    dsa_paid_amount = round(pnl_row["dsa_paid_amount"], 2)
    dsa_unpaid_amount = round(max(0.0, dsa_payout - dsa_paid_amount), 2)
    case_incentives = round(pnl_row["case_incentives"], 2)

    # 2. Monthly Branch Expenses (RENT, OFFICE, TRAVELLING, OTHER)
    exp_rows = conn.execute(
        f"""
        SELECT category, COALESCE(SUM(amount), 0) AS total
        FROM expenses
        WHERE report_month = ? {w_clause}
        GROUP BY category
        """,
        [report_month] + w_params,
    ).fetchall()
    exp_map = {r["category"]: round(r["total"], 2) for r in exp_rows}
    rent_amt = exp_map.get("RENT", 0.0)
    office_amt = exp_map.get("OFFICE", 0.0)
    travel_amt = exp_map.get("TRAVELLING", 0.0)
    rental_adv_amt = exp_map.get("RENTAL_ADVANCE", 0.0)
    other_amt = exp_map.get("OTHER", 0.0)
    total_branch_expenses = round(rent_amt + office_amt + travel_amt + rental_adv_amt + other_amt, 2)

    # 3. Separate Employee Salary & Salary Justification (Super Admin Approved vs Pending)
    s_clause, s_params = _in_clause("user_id", user_ids)
    sal_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS emp_count,
            COALESCE(SUM(actual_ctc_pm), 0) AS salary_ctc,
            COALESCE(SUM(CASE WHEN justification_approval_status='APPROVED' THEN salary_justification_amount ELSE 0 END), 0) AS sal_just_approved,
            COALESCE(SUM(CASE WHEN justification_approval_status='PENDING' THEN salary_justification_amount ELSE 0 END), 0) AS sal_just_pending,
            SUM(CASE WHEN justification_approval_status='PENDING' AND salary_justification_amount > 0 THEN 1 ELSE 0 END) AS sal_just_pending_cnt,
            GROUP_CONCAT(DISTINCT CASE WHEN salary_justification_amount > 0 THEN COALESCE(NULLIF(salary_justification_month,''), report_month) END) AS sal_just_months,
            COALESCE(SUM(total_incentive), 0) AS payroll_incentive
        FROM salary_records
        WHERE report_month = ? {s_clause}
        """,
        [report_month] + s_params,
    ).fetchone()

    salary_ctc = round(sal_row["salary_ctc"], 2)
    sal_just_approved = round(sal_row["sal_just_approved"], 2)
    sal_just_pending = round(sal_row["sal_just_pending"], 2)
    sal_just_pending_cnt = sal_row["sal_just_pending_cnt"] or 0
    sal_just_months = sal_row["sal_just_months"] or ""
    payroll_incentive = round(sal_row["payroll_incentive"], 2)
    incentive_expense = round(case_incentives + (payroll_incentive if inc_sal_incentive else 0.0), 2)

    # 4. Old Balance Adjustments (Carry-forward balances from previous months)
    oa_row = conn.execute(
        f"""
        SELECT COUNT(*) AS cnt,
               COALESCE(SUM(amount), 0) AS total,
               GROUP_CONCAT(DISTINCT COALESCE(NULLIF(from_month,''), report_month)) AS oa_months
        FROM old_adjustments
        WHERE report_month = ? {w_clause}
        """,
        [report_month] + w_params,
    ).fetchone()
    old_adjustments = round(oa_row["total"], 2)
    old_adj_count = oa_row["cnt"] or 0
    old_adj_months = oa_row["oa_months"] or ""

    # 5. 5 Separate Recovery / Adjustment Columns: ADJUSTMENT (Missed), SDSR, PBS, NF, CLASH
    rec_rows = conn.execute(
        f"""
        SELECT
            recovery_type,
            COUNT(*) AS cnt,
            COALESCE(SUM(retention_amount), 0) AS retention_total,
            COALESCE(SUM(recovery_from_dsa), 0) AS dsa_recovery_total
        FROM recovery_cases
        WHERE report_month = ? {w_clause}
        GROUP BY recovery_type
        """,
        [report_month] + w_params,
    ).fetchall()
    rec_map = {r["recovery_type"]: dict(r) for r in rec_rows}
    missed_adj_amt = round(rec_map.get("ADJUSTMENT", {}).get("retention_total", 0.0), 2)
    sdsr_amt = round(rec_map.get("SDSR", {}).get("retention_total", 0.0), 2)
    pbs_amt = round(rec_map.get("PBS", {}).get("retention_total", 0.0), 2)
    pbs_dsa_rec = round(rec_map.get("PBS", {}).get("dsa_recovery_total", 0.0), 2)
    nf_amt = round(rec_map.get("NF", {}).get("retention_total", 0.0), 2)
    clash_amt = round(rec_map.get("CLASH", {}).get("retention_total", 0.0), 2)
    total_recoveries = round(missed_adj_amt + sdsr_amt + pbs_amt + nf_amt + clash_amt, 2)

    # 6. 90% DSA Payout Pool & 10% Mandatory Company Profit (#11)
    company_profit_10 = round(total_revenue * comp_profit_pct / 100.0, 2)
    payout_pool_90 = round(total_revenue - company_profit_10, 2)

    total_pool_expenses = round(
        dsa_payout
        + salary_ctc
        + sal_just_approved
        + total_branch_expenses
        + incentive_expense
        + old_adjustments
        + total_recoveries,
        2,
    )
    total_expenses_with_company_profit = round(company_profit_10 + total_pool_expenses, 2)
    manager_net_profit = round(payout_pool_90 - total_pool_expenses, 2)

    return {
        "report_month": report_month,
        "case_count": pnl_row["case_count"] or 0,
        "self_cases": pnl_row["self_cases"] or 0,
        "referral_cases": pnl_row["referral_cases"] or 0,
        "total_disbursal": total_disbursal,
        "total_revenue": total_revenue,
        # 90% / 10% Model
        "company_profit_pct": comp_profit_pct,
        "manager_payout_pct": mgr_pool_pct,
        "company_profit_10": company_profit_10,
        "payout_pool_90": payout_pool_90,
        # Payouts
        "dsa_payout": dsa_payout,
        "dsa_paid_amount": dsa_paid_amount,
        "dsa_unpaid_amount": dsa_unpaid_amount,
        "dsa_paid_count": pnl_row["dsa_paid_count"] or 0,
        # Separate Salary & Salary Justification
        "salary_emp_count": sal_row["emp_count"] or 0,
        "salary_ctc": salary_ctc,
        "salary_justification": sal_just_approved,
        "salary_justification_pending": sal_just_pending,
        "salary_justification_pending_count": sal_just_pending_cnt,
        "salary_justification_months": sal_just_months,
        "incentive_expense": incentive_expense,
        "payroll_incentive_info": payroll_incentive,
        # Separate Monthly Branch Expenses
        "rent": rent_amt,
        "office_expenses": office_amt,
        "travelling_expenses": travel_amt,
        "rental_advance": rental_adv_amt,
        "other_expenses": other_amt,
        "total_branch_expenses": total_branch_expenses,
        # Old Adjustments (Carry Forward)
        "old_adjustments": old_adjustments,
        "old_adj_count": old_adj_count,
        "old_adjustment_months": old_adj_months,
        # 5 Separate Adjustment / Recovery Columns
        "missed_adjustments": missed_adj_amt,
        "missed_adj_count": rec_map.get("ADJUSTMENT", {}).get("cnt", 0),
        "sdsr_retention": sdsr_amt,
        "sdsr_count": rec_map.get("SDSR", {}).get("cnt", 0),
        "pbs_retention": pbs_amt,
        "pbs_count": rec_map.get("PBS", {}).get("cnt", 0),
        "pbs_dsa_recovery": pbs_dsa_rec,
        "nf_retention": nf_amt,
        "nf_count": rec_map.get("NF", {}).get("cnt", 0),
        "clash_cases": clash_amt,
        "clash_count": rec_map.get("CLASH", {}).get("cnt", 0),
        "total_recoveries": total_recoveries,
        # Totals & Bottom Line
        "total_pool_expenses": total_pool_expenses,
        "total_expenses": total_expenses_with_company_profit,
        "manager_net_profit": manager_net_profit,
    }


def get_manager_wise_report(conn, report_month: str, scope_ids: Optional[List[int]] = None, role_filter: str = "") -> List[Dict[str, Any]]:
    """Manager-wise report for Super Admin & uplines with every single column separated (#8, #15)."""
    u_clause, u_params = _in_clause("u.id", scope_ids)
    role_sql = ""
    if role_filter and role_filter in ROLE_LABELS:
        role_sql = " AND u.role = ? "
        u_params = u_params + [role_filter]

    users = conn.execute(
        f"""
        SELECT u.*, p.full_name AS parent_name
        FROM users u
        LEFT JOIN users p ON u.parent_id = p.id
        WHERE u.approval_status = 'APPROVED'
          AND u.role IN ('SR_VERTICAL_HEAD','VERTICAL_HEAD','SOUTH_VERTICAL_HEAD','HEAD_PNL_MANAGER','PNL_MANAGER','EMPLOYEE')
          {u_clause} {role_sql}
        ORDER BY CASE u.role
            WHEN 'SR_VERTICAL_HEAD' THEN 1
            WHEN 'VERTICAL_HEAD' THEN 2
            WHEN 'SOUTH_VERTICAL_HEAD' THEN 3
            WHEN 'HEAD_PNL_MANAGER' THEN 4
            WHEN 'PNL_MANAGER' THEN 5
            WHEN 'EMPLOYEE' THEN 6
            ELSE 7 END, u.full_name
        """,
        u_params,
    ).fetchall()

    rows = []
    for u in users:
        sub_ids = get_subtree_ids(conn, u["id"])
        p = calculate_pnl(conn, report_month, sub_ids)
        rows.append({
            "user_id": u["id"],
            "full_name": u["full_name"],
            "role": u["role"],
            "role_label": ROLE_LABELS.get(u["role"], u["role"]),
            "branch_name": u["branch_name"],
            "location": u["location"],
            "parent_name": u["parent_name"] or "Head Office",
            "team_size": len(sub_ids),
            **p,
        })
    return rows


def get_month_wise_report(conn, scope_ids: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """Month-wise P&L summary across all months with separate Business, Salary, Justification, Expenses, Adjustments & Profit."""
    months = get_available_months(conn)
    out = []
    for m in months:
        p = calculate_pnl(conn, m, scope_ids)
        if p["case_count"] > 0 or p["total_expenses"] > 0 or p["salary_ctc"] > 0 or p["old_adjustments"] != 0:
            out.append(p)
    return out
