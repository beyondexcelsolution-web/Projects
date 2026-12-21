import io
import openpyxl
from app import app
from seed_data import seed_database


def login(client, username, password="123456"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def run_tests():
    seed_database(force=True)
    client = app.test_client()

    # Check all 8 org & admin roles exist (#6 & #7)
    assert login(client, "superadmin").status_code == 200
    profs = client.get("/api/profiles").get_json()
    roles_found = {p["role"] for p in profs}
    expected_roles = {
        "SUPER_ADMIN", "ADMIN", "SR_VERTICAL_HEAD", "VERTICAL_HEAD",
        "SOUTH_VERTICAL_HEAD", "HEAD_PNL_MANAGER", "PNL_MANAGER", "EMPLOYEE"
    }
    assert expected_roles.issubset(roles_found), f"Missing roles: {expected_roles - roles_found}"
    print("[PASS] Req #6 & #7: Full 8-level Admin + Organization Hierarchy verified")

    # Check 90% DSA Payout / 10% Mandatory Company Profit + Separate Salary & Justification + 5 Separate Adj Columns (#3, #4, #11, #15)
    dash = client.get("/api/dashboard?month=2026-10").get_json()
    p = dash["pnl"]
    assert p["case_count"] == 414
    assert abs(p["company_profit_10"] - round(p["total_revenue"] * 0.10, 2)) < 0.05
    assert abs(p["payout_pool_90"] - round(p["total_revenue"] * 0.90, 2)) < 0.05
    assert "salary_ctc" in p and "salary_justification" in p and "old_adjustments" in p
    assert all(k in p for k in ("missed_adjustments", "sdsr_retention", "pbs_retention", "nf_retention", "clash_cases"))
    assert p["missed_adjustments"] > 0 and p["nf_retention"] > 0 and p["sdsr_retention"] > 0 and p["pbs_count"] == 5 and p["pbs_dsa_recovery"] > 0 and p["clash_cases"] > 0
    assert "salary_justification_months" in p and "old_adjustment_months" in p
    print("[PASS] Req #3, #4, #11, #15: 90/10 model, Separate Salary & Justification, Old Adj & 5 Separate Adjustment Columns verified")

    # Check Manager-wise & Month-wise Reports (#8)
    mgr_rep = client.get("/api/reports/manager-wise?month=2026-10").get_json()
    mon_rep = client.get("/api/reports/month-wise").get_json()
    assert len(mgr_rep) >= 20
    assert len(mon_rep) >= 1
    assert all(k in mgr_rep[0] for k in ("total_disbursal", "salary_ctc", "salary_justification", "total_branch_expenses", "old_adjustments", "missed_adjustments", "sdsr_retention", "pbs_retention", "nf_retention", "clash_cases", "manager_net_profit"))
    print(f"[PASS] Req #8: Manager-wise ({len(mgr_rep)} rows) & Month-wise ({len(mon_rep)} rows) reports verified")

    # Check Req #1 & #5: Salary Justification — Employee/P&L Manager BLOCKED (403); Admin creates PENDING; Super Admin approves
    client.post("/api/auth/logout")
    assert login(client, "triveni").status_code == 200
    assert client.post("/api/salaries", json={"employee_name": "Hack", "actual_ctc_pm": 1000, "salary_justification_amount": 500}).status_code == 403
    client.post("/api/auth/logout")
    assert login(client, "harish").status_code == 200
    assert client.post("/api/salaries", json={"employee_name": "Hack", "actual_ctc_pm": 1000, "salary_justification_amount": 500}).status_code == 403

    # Admin enters employee salary + salary justification -> MUST be PENDING Super Admin approval
    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_sal = client.post("/api/salaries", json={
        "report_month": "2026-10",
        "employee_name": "New Branch Staff",
        "actual_ctc_pm": 30000,
        "salary_justification_amount": 12000,
        "salary_justification_month": "2026-09",
        "justification_remarks": "Sep performance justification",
    })
    assert r_sal.status_code == 201
    sal_obj = r_sal.get_json()
    assert sal_obj["justification_approval_status"] == "PENDING"
    assert sal_obj["salary_justification_month"] == "2026-09"
    assert sal_obj["created_by_name"] == "Operations Admin"
    # Admin CANNOT self-approve
    assert client.post(f"/api/salaries/{sal_obj['id']}/approve-justification", json={"action": "APPROVE"}).status_code == 403

    # Super Admin approves -> reflected immediately in Dashboard Expense line!
    client.post("/api/auth/logout")
    assert login(client, "superadmin").status_code == 200
    assert client.post(f"/api/salaries/{sal_obj['id']}/approve-justification", json={"action": "APPROVE"}).status_code == 200
    dash2 = client.get("/api/dashboard?month=2026-10").get_json()["pnl"]
    assert abs(dash2["salary_justification"] - 12000.0) < 0.01
    print("[PASS] Req #1 & #5: Salary Justification restricted to Admin/Super Admin + Mandatory Super Admin approval verified")

    # Check Req #2 & #10: Employees/Managers CAN add monthly expenses (Rent/Travel/Rent Advance/Office/Others), ONLY Admin can edit/delete expenses & add Old Adjustments
    client.post("/api/auth/logout")
    assert login(client, "harish").status_code == 200
    r_mgr_exp = client.post("/api/expenses", json={"report_month": "2026-11", "category": "RENTAL_ADVANCE", "amount": 5000, "location": "Anantapur", "description": "Branch advance"})
    assert r_mgr_exp.status_code == 201
    # Manager CANNOT edit/delete expense after entry (Admin only)
    assert client.put(f"/api/expenses/{r_mgr_exp.get_json()['id']}", json={"amount": 9000}).status_code == 403
    assert client.delete(f"/api/expenses/{r_mgr_exp.get_json()['id']}").status_code == 403
    assert client.post("/api/old-adjustments", json={"owner_user_id": 6, "amount": 5000}).status_code == 403
    # Req #14: P&L Manager / Employee CANNOT enter SDSR/PBS/NF/Clash/Adjustment, CAN view!
    assert client.get("/api/recoveries?month=2026-10").status_code == 200
    assert client.post("/api/recoveries", json={"recovery_type": "SDSR", "customer_name": "Blocked"}).status_code == 403

    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_exp = client.post("/api/expenses", json={"report_month": "2026-11", "owner_user_id": 6, "category": "TRAVELLING", "amount": 4500, "location": "Vijayawada", "description": "Field travel"})
    assert r_exp.status_code == 201
    r_oa = client.post("/api/old-adjustments", json={"report_month": "2026-11", "from_month": "2026-10", "owner_user_id": 6, "amount": 25000, "remarks": "Oct shortfall carry forward"})
    assert r_oa.status_code == 201
    r_rec = client.post("/api/recoveries", json={"recovery_type": "ADJUSTMENT", "report_month": "2026-10", "owner_user_id": 6, "customer_name": "Missed Case Test", "est_revenue": 10000, "est_dsa_payout": 8000})
    assert r_rec.status_code == 201
    print("[PASS] Req #2, #10, #14: Admin-only Monthly Expenses, Old Adjustments, and 5-type Recoveries (viewable by Managers/Employees) verified")

    # Check Req #12 (Loan Case Month), #13 (Employee can edit Loan Amount!), #9 (Admin DSA Payment UTR/Date/Paid Amt), + Tracking
    client.post("/api/auth/logout")
    assert login(client, "triveni").status_code == 200
    r_case = client.post("/api/cases", json={
        "report_month": "2026-11",
        "customer_name": "Nov Month Client",
        "bank_name": "HDFC BANK",
        "product": "HL",
        "disbursal_amount": 1000000,
        "bank_payout_pct": 1.0,
        "sourcing_type": "Referral",
        "dsa_name": "Test DSA",
        "dsa_code": "RK88888",
        "dsa_payout_pct": 0.90,
    })
    assert r_case.status_code == 201
    cid = r_case.get_json()["id"]
    assert r_case.get_json()["report_month"] == "2026-11"
    assert r_case.get_json()["created_by_name"] == "Mukkara Triveni"

    # Employee edits Loan Amount (#13) -> MUST SUCCEED and auto-recalculate billing & DSA payout!
    r_ed = client.put(f"/api/cases/{cid}", json={"disbursal_amount": 2000000, "bank_payout_pct": 1.5, "dsa_payout_pct": 1.35})
    assert r_ed.status_code == 200
    ed = r_ed.get_json()
    assert abs(ed["total_billing"] - 30000.0) < 0.01 and abs(ed["dsa_amount"] - 27000.0) < 0.01
    assert ed["updated_by_name"] == "Mukkara Triveni"
    # Employee tries editing locked Customer Name -> MUST FAIL 403!
    assert client.put(f"/api/cases/{cid}", json={"customer_name": "Forbidden Edit"}).status_code == 403
    # Employee tries updating DSA Payment -> MUST FAIL 403!
    assert client.put(f"/api/cases/{cid}/payment", json={"payment_status": "Paid", "utr_number": "UTR123", "payment_date": "2026-11-05", "paid_amount": 27000}).status_code == 403

    # Admin updates DSA Payment Details (#9) -> MUST SUCCEED!
    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_pay = client.put(f"/api/cases/{cid}/payment", json={
        "payment_status": "Paid",
        "utr_number": "HDFCR2026110500991",
        "payment_date": "2026-11-05",
        "paid_amount": 27000,
    })
    assert r_pay.status_code == 200
    pay_res = r_pay.get_json()
    assert pay_res["payment_status"] == "Paid" and pay_res["utr_number"] == "HDFCR2026110500991" and pay_res["paid_amount"] == 27000
    print("[PASS] Req #9, #12, #13 + Tracking: Loan Case Month, Employee Loan Amount Edit, Admin UTR Payment & Who/When Audit verified")

    # Verify Excel export works with all new sheets
    exp_resp = client.get("/api/export/excel?month=2026-10")
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    assert "Manager-wise Report" in wb.sheetnames and "Month-wise Report" in wb.sheetnames and "Salary & Justification" in wb.sheetnames
    print(f"[PASS] Excel Export verified with sheets: {wb.sheetnames}")

    # Re-seed spotless Oct'26 DB for installer packaging!
    seed_database(force=True)
    print("\nALL 15 CLIENT REQUIREMENTS + AUDIT TRACKING PASSED! Clean DB ready.")


if __name__ == "__main__":
    run_tests()
