import io
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from pnl_engine import (
    calculate_pnl,
    get_manager_wise_report,
    get_month_wise_report,
    get_staff_contribution_breakdown,
    _in_clause,
)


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

    # 1. P&L Calculation Sheet
    ws_calc = wb.active
    ws_calc.title = "P&L Calculation"
    p = calculate_pnl(conn, report_month, scope_ids)

    ws_calc.append([f"P&L Calculation — {report_month} (90% Business Pool / 10% Mandatory Company Profit)", "", "Total Disbursal", p["total_disbursal"]])
    ws_calc["A1"].font = Font(bold=True, size=12, color="1E3A8A")
    ws_calc["D1"].number_format = "#,##0.00"
    ws_calc.append(["Particulars", "Amount (₹)", "Category", "Notes"])
    style_headers(ws_calc, 2)

    lines = [
        ("Total Bank Billing (Revenue)", p["total_revenue"], "Revenue", f"{p['case_count']} Loan Cases"),
        (f"Less: Mandatory Company Profit ({p['company_profit_pct']}%)", p["company_profit_10"], "Company Profit", "Mandatory Company Share"),
        (f"{p['manager_payout_pct']}% Payout Pool (Depends on Business)", p["payout_pool_90"], "Pool", "All costs managed within this 90% pool"),
        ("DSA Payout", p["dsa_payout"], "Payout", f"Paid: {p['dsa_paid_amount']:,.2f} | Unpaid: {p['dsa_unpaid_amount']:,.2f}"),
        ("Employee Salary (Actual CTC)", p["salary_ctc"], "Salary", f"{p['salary_emp_count']} staff"),
        ("Rental Expenses", p["rent"], "Branch Expense", ""),
        ("Office Expenses", p["office_expenses"], "Branch Expense", ""),
        ("Travel Expenses", p["travelling_expenses"], "Branch Expense", ""),
        ("Rent Advance", p["rental_advance"], "Branch Expense", ""),
        ("Other Expenses", p["other_expenses"], "Branch Expense", ""),
        ("Old Balance Adjustments", p["old_adjustments"], "Old Balance", f"From Month(s): {p['old_adjustment_months'] or '-'}"),
        ("SDSR (Short Disbursed & Short Revenue)", p["sdsr_retention"], "Recovery", f"{p['sdsr_count']} cases"),
        ("NF (Not Found Cases)", p["nf_retention"], "Recovery", f"{p['nf_count']} cases"),
        ("PBS (Paid Before Subvention)", p["pbs_retention"], "Recovery", f"{p['pbs_count']} cases | DSA Recovery: {p['pbs_dsa_recovery']:,.2f}"),
        ("Total Pool Expenses & Recoveries", p["total_pool_expenses"], "Total Cost", ""),
        ("Net Profit / Balance (within 90% Pool)", p["manager_net_profit"], "Net Profit", ""),
        ("Salary Justification Business Target (Salary × Multiple)", p["salary_justification"], "Justification Target", f"Month(s): {p['salary_justification_months'] or report_month} | Achieved: {p['justification_achieved_pct']}%"),
    ]
    for ln in lines:
        ws_calc.append(list(ln))
    for ridx in range(3, ws_calc.max_row + 1):
        for cidx in range(1, 5):
            cell = ws_calc.cell(ridx, cidx)
            cell.border = border
            if cidx == 2 and isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.00"
        if ridx in (3, 5, ws_calc.max_row - 2, ws_calc.max_row - 1):
            for cidx in range(1, 5):
                ws_calc.cell(ridx, cidx).font = bold_font
                ws_calc.cell(ridx, cidx).fill = sub_fill

    # 2. Manager-wise Report
    ws_mgr = wb.create_sheet("Manager-wise Report")
    ws_mgr.append([
        "Manager Name", "Role", "Branch", "Reports To", "Cases", "Business (Disbursal)",
        "Bank Billing", "Company Profit (10%)", "90% Pool", "DSA Payout", "DSA Paid",
        "Employee Salary", "Salary Justif. Target", "Rent", "Office Exp", "Travel Exp",
        "Rent Advance", "Other Exp", "Old Adjustments", "SDSR", "NF", "PBS", "Net Profit"
    ])
    style_headers(ws_mgr, 1)
    for m in get_manager_wise_report(conn, report_month, scope_ids):
        ws_mgr.append([
            m["full_name"], m["role_label"], m["branch_name"], m["parent_name"], m["case_count"],
            m["total_disbursal"], m["total_revenue"], m["company_profit_10"], m["payout_pool_90"],
            m["dsa_payout"], m["dsa_paid_amount"], m["salary_ctc"], m["salary_justification"],
            m["rent"], m["office_expenses"], m["travelling_expenses"], m["rental_advance"], m["other_expenses"],
            m["old_adjustments"], m["sdsr_retention"], m["nf_retention"], m["pbs_retention"], m["manager_net_profit"]
        ])

    # 3. Month-wise Report
    ws_mon = wb.create_sheet("Month-wise Report")
    ws_mon.append([
        "Month", "Cases", "Business (Disbursal)", "Bank Billing", "Company Profit (10%)",
        "DSA Payout", "Employee Salary", "Salary Justif. Target", "Branch Expenses",
        "Old Adjustments", "SDSR", "NF", "PBS", "Net Profit"
    ])
    style_headers(ws_mon, 1)
    for m in get_month_wise_report(conn, scope_ids):
        ws_mon.append([
            m["report_month"], m["case_count"], m["total_disbursal"], m["total_revenue"],
            m["company_profit_10"], m["dsa_payout"], m["salary_ctc"], m["salary_justification"],
            m["total_branch_expenses"], m["old_adjustments"], m["sdsr_retention"],
            m["nf_retention"], m["pbs_retention"], m["manager_net_profit"]
        ])

    # 4. P&L Cases
    ws_pnl = wb.create_sheet("P&L Cases")
    ws_pnl.append([
        "S No", "Loan Month", "Location", "Customer Name", "Bank Name", "Bank Code", "Product",
        "Loan Amount", "App No", "Status", "Bank Payout %", "Total Billing",
        "Sourcing", "DSA Name", "DSA Code", "DSA Payout %", "DSA Amount",
        "Payment Status", "UTR Number", "Payment Date", "Paid Amount",
        "Entered By", "Entered At", "Updated By", "Updated At"
    ])
    style_headers(ws_pnl, 1)
    w_clause, w_params = _in_clause("owner_user_id", scope_ids)
    for idx, c in enumerate(conn.execute(f"SELECT * FROM pnl_cases WHERE report_month=? {w_clause} ORDER BY id ASC", [report_month] + w_params).fetchall(), 1):
        ws_pnl.append([
            idx, c["report_month"], c["location"], c["customer_name"], c["bank_name"], c["bank_code"],
            c["product"], c["disbursal_amount"], c["application_number"], c["status"],
            c["bank_payout_pct"], c["total_billing"], c["sourcing_type"], c["dsa_name"], c["dsa_code"],
            c["dsa_payout_pct"], c["dsa_amount"], c["payment_status"], c["utr_number"], c["payment_date"],
            c["paid_amount"], c["created_by_name"], c["created_at"], c["updated_by_name"], c["updated_at"]
        ])

    # 5. Staff Salary, Justification & Incentive Split (Manager vs Company)
    ws_sal = wb.create_sheet("Salary & Justification")
    ws_sal.append([
        "Emp Code", "Employee Name", "Designation", "Branch", "Mapped Manager",
        "Employee Salary (₹)", "Justification Multiple", "Required Target (₹)",
        "Justification Month", "Approval Status", "Cases", "Business Disbursal",
        "Bank Billing Achieved", "Net Revenue", "Surplus Above Salary",
        "Incentive Pool (₹)", "Manager Share %", "Manager Share (₹)",
        "Company Share %", "Company Share (₹)", "Status"
    ])
    style_headers(ws_sal, 1)
    for st in get_staff_contribution_breakdown(conn, report_month, scope_ids):
        ws_sal.append([
            st["emp_code"], st["employee_name"], st["designation"], st["location"], st["mapped_user_name"],
            st["salary_ctc"], st["justification_multiple"], st["justification_target"],
            st["justification_month"], st["justification_approval_status"], st["cases"],
            st["business_disbursal"], st["bank_billing"], st["net_revenue"], st["surplus_above_salary"],
            st["incentive_pool"], st["incentive_manager_pct"], st["incentive_manager_amt"],
            st["incentive_company_pct"], st["incentive_company_amt"],
            "Justified" if st["is_justified"] else ("Shortfall" if st["is_justified"] is False else "-")
        ])

    # 6. EXACT EXCEL FORMAT: SDSR, NF, PBS
    # 6a. SDSR FORMAT
    ws_sdsr = wb.create_sheet("SDSR")
    ws_sdsr.append([
        "Reported Month", "APPLICATION NO", "Customer Name", "Product", "Bank Name", "Dsa Name",
        "Est Disbursed amount", "Actual Disbursed amount", "DIFFERENCE AMOUNT",
        "Est (Billing)Payout %", "actual(billing) payout %", "EST REVENUE", "Actual Revenu",
        "Diffrence Revenue", "Est DSA Payout", "Act. DSA Payout", "dsa Diffrence Payout",
        "Short Revenue", "tds on Difference revenue", "retention", "Remarks"
    ])
    style_headers(ws_sdsr, 1)
    for r in conn.execute(f"SELECT * FROM recovery_cases WHERE report_month=? AND recovery_type='SDSR' {w_clause} ORDER BY id ASC", [report_month] + w_params).fetchall():
        ws_sdsr.append([
            r["original_month"], r["application_number"], r["customer_name"], r["loan_type"],
            r["bank_name"], r["dsa_name"], r["est_disbursed_amt"], r["actual_disbursed_amt"],
            r["diff_disbursed_amt"], r["est_billing_pct"], r["actual_billing_pct"],
            r["est_revenue"], r["actual_revenue"], r["diff_revenue"], r["est_dsa_payout"],
            r["actual_dsa_payout"], r["diff_dsa_payout"], r["short_revenue"],
            r["tds_amount"], r["retention_amount"], r["remarks"]
        ])

    # 6b. NF FORMAT
    ws_nf = wb.create_sheet("NF")
    ws_nf.append([
        "Month", "APPLICATION NO", "Product", "Customer Name", "Net Amt Disbursed",
        "BANK NAME", "DSA NAME", "Total Billing", "DSA Payout", "TDS", "Retention", "STATUS", "REMARKS"
    ])
    style_headers(ws_nf, 1)
    for r in conn.execute(f"SELECT * FROM recovery_cases WHERE report_month=? AND recovery_type='NF' {w_clause} ORDER BY id ASC", [report_month] + w_params).fetchall():
        ws_nf.append([
            r["original_month"], r["application_number"], r["loan_type"], r["customer_name"],
            r["est_disbursed_amt"], r["bank_name"], r["dsa_name"], r["est_revenue"],
            r["est_dsa_payout"], r["tds_amount"], r["retention_amount"], r["case_status"], r["remarks"]
        ])

    # 6c. PBS FORMAT
    ws_pbs = wb.create_sheet("PBS")
    ws_pbs.append([
        "Report Month", "Loan Type", "APPLICATION NO", "Customer Name", "Net Amt Disbursed",
        "DSA Name", "Bank Name", "Est Revenue", "DSA Act payout", "TDS",
        "Retention in P&L", "Recovery from Dsa", "Status", "Remarks", "DN RAISED"
    ])
    style_headers(ws_pbs, 1)
    for r in conn.execute(f"SELECT * FROM recovery_cases WHERE report_month=? AND recovery_type='PBS' {w_clause} ORDER BY id ASC", [report_month] + w_params).fetchall():
        ws_pbs.append([
            r["original_month"], r["loan_type"], r["application_number"], r["customer_name"],
            r["est_disbursed_amt"], r["dsa_name"], r["bank_name"], r["est_revenue"],
            r["actual_dsa_payout"], r["tds_amount"], r["retention_amount"],
            r["recovery_from_dsa"], r["case_status"], r["remarks"], r["dn_raised"]
        ])

    # 7. Expenses & Old Adjustments
    ws_exp = wb.create_sheet("Expenses & Old Adj")
    ws_exp.append(["Type", "Month / From Month", "Category", "Manager", "Location", "Details", "Amount"])
    style_headers(ws_exp, 1)
    for e in conn.execute(f"SELECT * FROM expenses WHERE report_month=? {w_clause} ORDER BY category, id", [report_month] + w_params).fetchall():
        ws_exp.append(["Branch Expense", e["report_month"], e["category"], e["manager_name"], e["location"], f"{e['party_or_owner']} - {e['description']}", e["amount"]])
    for oa in conn.execute(f"SELECT * FROM old_adjustments WHERE report_month=? {w_clause} ORDER BY id", [report_month] + w_params).fetchall():
        ws_exp.append(["Old Balance Adj", f"From {oa['from_month']}", "OLD_ADJ", oa["manager_name"], "-", oa["remarks"], oa["amount"]])

    for ws in wb.worksheets:
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 34)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
