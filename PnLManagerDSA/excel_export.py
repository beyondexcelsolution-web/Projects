import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from pnl_engine import calculate_pnl, get_manager_wise_report, get_month_wise_report, _in_clause


def export_month_workbook(conn, report_month: str, scope_ids=None) -> io.BytesIO:
    wb = openpyxl.Workbook()

    header_fill = PatternFill("solid", fgColor="1E40AF")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    bold_font = Font(bold=True, size=10)
    sub_fill = PatternFill("solid", fgColor="EFF6FF")
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_headers(ws, row_idx=1):
        for cell in ws[row_idx]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border

    # 1. Calculation Sheet (90% Payout / 10% Mandatory Company Profit)
    ws_calc = wb.active
    ws_calc.title = "P&L Calculation"
    p = calculate_pnl(conn, report_month, scope_ids)

    ws_calc.append([f"P&L Calculation — {report_month} (90% Manager Pool / 10% Company Profit)", "", "Total Disbursal", p["total_disbursal"]])
    ws_calc["A1"].font = Font(bold=True, size=12, color="1E3A8A")
    ws_calc["D1"].number_format = "#,##0.00"

    ws_calc.append(["Particulars", "Amount (₹)", "Category", "Notes"])
    style_headers(ws_calc, 2)

    lines = [
        ("Total Bank Billing (Revenue)", p["total_revenue"], "Revenue", f"{p['case_count']} Loan Cases"),
        (f"Less: Mandatory Company Profit ({p['company_profit_pct']}%)", p["company_profit_10"], "Company Profit", "Mandatory Company Share"),
        (f"90% Manager / DSA Payout Pool ({p['manager_payout_pct']}%)", p["payout_pool_90"], "Pool", "All expenses managed within this pool"),
        ("DSA Payout", p["dsa_payout"], "Payout", f"Paid: {p['dsa_paid_amount']:,.2f} | Unpaid: {p['dsa_unpaid_amount']:,.2f}"),
        ("Employee Salary (Actual CTC)", p["salary_ctc"], "Salary", f"{p['salary_emp_count']} employees"),
        ("Salary Justification (Super Admin Approved)", p["salary_justification"], "Salary Justification", f"Month(s): {p['salary_justification_months'] or report_month} | Pending: {p['salary_justification_pending']:,.2f}"),
        ("Rental Expenses", p["rent"], "Branch Expense", ""),
        ("Office Expenses", p["office_expenses"], "Branch Expense", ""),
        ("Travel Expenses", p["travelling_expenses"], "Branch Expense", ""),
        ("Rent Advance", p["rental_advance"], "Branch Expense", ""),
        ("Other Expenses", p["other_expenses"], "Branch Expense", ""),
        ("Old Balance Adjustments (Carry Forward)", p["old_adjustments"], "Old Adjustment", f"{p['old_adj_count']} entries | From Month(s): {p['old_adjustment_months'] or '-'}"),
        ("Adjustments (Missed)", p["missed_adjustments"], "Recovery", f"{p['missed_adj_count']} cases"),
        ("SDSR (Short Disbursed & Short Revenue)", p["sdsr_retention"], "Recovery", f"{p['sdsr_count']} cases"),
        ("PBS (Paid Before Subvention)", p["pbs_retention"], "Recovery", f"{p['pbs_count']} cases | DSA DN: {p['pbs_dsa_recovery']:,.2f}"),
        ("NF (Not Found Cases)", p["nf_retention"], "Recovery", f"{p['nf_count']} cases"),
        ("Clash Cases", p["clash_cases"], "Recovery", f"{p['clash_count']} cases"),
        ("Total Pool Expenses & Adjustments", p["total_pool_expenses"], "Total Cost", ""),
        ("Manager Net Profit / Balance (within 90% Pool)", p["manager_net_profit"], "Net Profit", "Carry forward to Old Adjustments if negative"),
    ]
    for ln in lines:
        ws_calc.append(list(ln))
    for ridx in range(3, ws_calc.max_row + 1):
        for cidx in range(1, 5):
            cell = ws_calc.cell(ridx, cidx)
            cell.border = border
            if cidx == 2 and isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.00"
        if ridx in (3, 5, ws_calc.max_row - 1, ws_calc.max_row):
            for cidx in range(1, 5):
                ws_calc.cell(ridx, cidx).font = bold_font
                ws_calc.cell(ridx, cidx).fill = sub_fill

    # 2. Manager-wise Report Sheet
    ws_mgr = wb.create_sheet("Manager-wise Report")
    ws_mgr.append([
        "Manager Name", "Role", "Branch", "Reports To", "Cases", "Business (Disbursal)",
        "Bank Billing", "Company Profit (10%)", "90% Pool", "DSA Payout", "DSA Paid",
        "Employee Salary", "Salary Justification", "Rent", "Office Exp", "Travel Exp",
        "Rent Advance", "Other Exp", "Old Adjustments", "Adjustments (Missed)", "SDSR", "PBS", "NF",
        "Clash Cases", "Manager Net Profit"
    ])
    style_headers(ws_mgr, 1)
    for m in get_manager_wise_report(conn, report_month, scope_ids):
        ws_mgr.append([
            m["full_name"], m["role_label"], m["branch_name"], m["parent_name"], m["case_count"],
            m["total_disbursal"], m["total_revenue"], m["company_profit_10"], m["payout_pool_90"],
            m["dsa_payout"], m["dsa_paid_amount"], m["salary_ctc"], m["salary_justification"],
            m["rent"], m["office_expenses"], m["travelling_expenses"], m["rental_advance"], m["other_expenses"],
            m["old_adjustments"], m["missed_adjustments"], m["sdsr_retention"],
            m["pbs_retention"], m["nf_retention"], m["clash_cases"], m["manager_net_profit"]
        ])

    # 3. Month-wise Report Sheet
    ws_mon = wb.create_sheet("Month-wise Report")
    ws_mon.append([
        "Month", "Cases", "Business (Disbursal)", "Bank Billing", "Company Profit (10%)",
        "DSA Payout", "Employee Salary", "Salary Justification", "Branch Expenses",
        "Old Adjustments", "Adjustments (Missed)", "SDSR", "PBS", "NF", "Clash Cases", "Manager Net Profit"
    ])
    style_headers(ws_mon, 1)
    for m in get_month_wise_report(conn, scope_ids):
        ws_mon.append([
            m["report_month"], m["case_count"], m["total_disbursal"], m["total_revenue"],
            m["company_profit_10"], m["dsa_payout"], m["salary_ctc"], m["salary_justification"],
            m["total_branch_expenses"], m["old_adjustments"], m["missed_adjustments"],
            m["sdsr_retention"], m["pbs_retention"], m["nf_retention"], m["clash_cases"], m["manager_net_profit"]
        ])

    # 4. P&L Cases Sheet (including UTR, Payment Date, Paid Amount & Audit Tracking)
    ws_pnl = wb.create_sheet("P&L Cases")
    ws_pnl.append([
        "S No", "Loan Month", "Location", "Customer Name", "Bank Name", "Bank Code", "Product",
        "Loan Amount", "App No", "Status", "Sr Vertical Head", "Vertical Head",
        "South Vertical Head", "Head Manager", "Manager", "Bank Payout %", "Total Billing",
        "Sourcing", "DSA Name", "DSA Code", "DSA Payout %", "DSA Amount",
        "Payment Status", "UTR Number", "Payment Date", "Paid Amount",
        "Entered By", "Entered At", "Updated By", "Updated At"
    ])
    style_headers(ws_pnl, 1)
    w_clause, w_params = _in_clause("owner_user_id", scope_ids)
    cases = conn.execute(
        f"SELECT * FROM pnl_cases WHERE report_month=? {w_clause} ORDER BY id ASC",
        [report_month] + w_params,
    ).fetchall()
    for idx, c in enumerate(cases, 1):
        ws_pnl.append([
            idx, c["report_month"], c["location"], c["customer_name"], c["bank_name"], c["bank_code"],
            c["product"], c["disbursal_amount"], c["application_number"], c["status"],
            c["sr_vertical_head"], c["vertical_manager"], c["south_vertical_manager"],
            c["head_manager"], c["manager_name"], c["bank_payout_pct"], c["total_billing"],
            c["sourcing_type"], c["dsa_name"], c["dsa_code"], c["dsa_payout_pct"], c["dsa_amount"],
            c["payment_status"], c["utr_number"], c["payment_date"], c["paid_amount"],
            c["created_by_name"], c["created_at"], c["updated_by_name"], c["updated_at"]
        ])

    # 5. Salary & Salary Justification Sheet (Separate Columns!)
    ws_sal = wb.create_sheet("Salary & Justification")
    ws_sal.append([
        "Emp Code", "Employee Name", "Designation", "Location", "Paid Days",
        "Employee Salary (CTC)", "Salary Justification Amt", "Justification Month", "Justification Status",
        "Approved By", "Remarks", "Entered By", "Updated By", "Updated At"
    ])
    style_headers(ws_sal, 1)
    s_clause, s_params = _in_clause("user_id", scope_ids)
    for s in conn.execute(f"SELECT * FROM salary_records WHERE report_month=? {s_clause} ORDER BY id ASC", [report_month] + s_params).fetchall():
        ws_sal.append([
            s["emp_code"], s["employee_name"], s["designation"], s["location"], s["paid_days"],
            s["actual_ctc_pm"], s["salary_justification_amount"], s["salary_justification_month"] or s["report_month"],
            s["justification_approval_status"], s["justification_approved_by_name"], s["justification_remarks"],
            s["created_by_name"], s["updated_by_name"], s["updated_at"]
        ])

    # 6. Five Separate Adjustment/Recovery Sheets
    for rtype, title in [
        ("ADJUSTMENT", "Adjustments (Missed)"),
        ("SDSR", "SDSR"),
        ("PBS", "PBS"),
        ("NF", "NF"),
        ("CLASH", "Clash Cases"),
    ]:
        ws_r = wb.create_sheet(title)
        ws_r.append([
            "S No", "Original Month", "Manager", "Application No", "Product", "Customer Name",
            "Bank", "DSA Name", "Est Disbursed", "Actual Disbursed", "Est Revenue",
            "DSA Payout", "TDS (10%)", "P&L Deduction (Retention)", "DSA DN Recovery",
            "Status", "Remarks", "Entered By", "Entered At"
        ])
        style_headers(ws_r, 1)
        for idx, r in enumerate(conn.execute(
            f"SELECT * FROM recovery_cases WHERE report_month=? AND recovery_type=? {w_clause} ORDER BY id ASC",
            [report_month, rtype] + w_params,
        ).fetchall(), 1):
            ws_r.append([
                idx, r["original_month"], r["head_manager_name"] or r["manager_name"],
                r["application_number"], r["loan_type"], r["customer_name"], r["bank_name"],
                r["dsa_name"], r["est_disbursed_amt"], r["actual_disbursed_amt"],
                r["est_revenue"], r["est_dsa_payout"] or r["actual_dsa_payout"],
                r["tds_amount"], r["retention_amount"], r["recovery_from_dsa"],
                r["case_status"], r["remarks"], r["created_by_name"], r["created_at"]
            ])

    # 7. Expenses & Old Adjustments
    ws_exp = wb.create_sheet("Expenses & Old Adj")
    ws_exp.append(["Type", "Category / From Month", "Manager", "Location", "Party / Details", "Amount", "Entered By", "Updated At"])
    style_headers(ws_exp, 1)
    for e in conn.execute(f"SELECT * FROM expenses WHERE report_month=? {w_clause} ORDER BY category, id", [report_month] + w_params).fetchall():
        ws_exp.append(["Branch Expense", e["category"], e["manager_name"], e["location"], f"{e['party_or_owner']} - {e['description']}", e["amount"], e["created_by_name"], e["updated_at"]])
    for oa in conn.execute(f"SELECT * FROM old_adjustments WHERE report_month=? {w_clause} ORDER BY id", [report_month] + w_params).fetchall():
        ws_exp.append(["Old Adjustment", f"From {oa['from_month']}", oa["manager_name"], "-", oa["remarks"], oa["amount"], oa["created_by_name"], oa["updated_at"]])

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 34)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
