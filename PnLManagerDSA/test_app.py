import io
import openpyxl
from app import app
from seed_data import seed_database


def login(client, username, password="123456"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def run_tests():
    seed_database(force=True)
    client = app.test_client()

    # 1. Check 8-level Org & Admin Hierarchy
    assert login(client, "superadmin").status_code == 200
    profs = client.get("/api/profiles").get_json()
    roles_found = {p["role"] for p in profs}
    expected_roles = {
        "SUPER_ADMIN", "ADMIN", "SR_VERTICAL_HEAD", "VERTICAL_HEAD",
        "SOUTH_VERTICAL_HEAD", "HEAD_PNL_MANAGER", "PNL_MANAGER", "EMPLOYEE"
    }
    assert expected_roles.issubset(roles_found), f"Missing roles: {expected_roles - roles_found}"
    print("[PASS] 8-level Admin & Organization Hierarchy verified")

    # 2. Check Dashboard P&L (Rule #1, #3, #6, #9):
    #    - NO missed_adjustments / clash_cases
    #    - 90% Payout Pool & 10% Mandatory Company Profit
    #    - Staff contribution breakdown present
    #    - Every P&L Statement row clickable breakdown endpoint works
    dash = client.get("/api/dashboard?month=2026-10").get_json()
    p = dash["pnl"]
    assert p["case_count"] == 414
    assert "missed_adjustments" not in p and "clash_cases" not in p
    assert abs(p["company_profit_10"] - round(p["total_revenue"] * 0.10, 2)) < 0.05
    assert abs(p["payout_pool_90"] - round(p["total_revenue"] * 0.90, 2)) < 0.05
    assert p["sdsr_count"] > 0 and p["nf_count"] > 0 and p["pbs_count"] == 5
    assert p["pbs_retention"] > 0 and p["pbs_dsa_recovery"] > 0
    assert len(dash["staff_breakdown"]) == 32
    assert dash["staff_breakdown"][0]["justification_target"] == round(
        dash["staff_breakdown"][0]["salary_ctc"] * dash["staff_breakdown"][0]["justification_multiple"], 2
    )

    for btype in ("revenue", "dsa_payout", "salary", "justification", "RENT", "OFFICE", "old_adjustments", "SDSR", "NF", "PBS"):
        br = client.get(f"/api/dashboard/breakdown?month=2026-10&type={btype}")
        assert br.status_code == 200, f"Breakdown failed for {btype}: {br.status_code}"
        assert "rows" in br.get_json()
    print("[PASS] Rules #1, #3, #9: Adj/Clash removed, 90/10 payout pool, Staff Contribution & all clickable Dashboard breakdowns verified")

    # 3. Rule #1 & #2: Only SDSR, NF, PBS allowed; ADJUSTMENT & CLASH rejected (400); exact Excel formulas + Admin PUT edit
    assert client.post("/api/recoveries", json={"recovery_type": "ADJUSTMENT", "customer_name": "Bad"}).status_code == 400
    assert client.post("/api/recoveries", json={"recovery_type": "CLASH", "customer_name": "Bad"}).status_code == 400

    # Test exact SDSR formula (21-col Excel format)
    r_sdsr = client.post("/api/recoveries", json={
        "recovery_type": "SDSR",
        "report_month": "2026-10",
        "original_month": "Aug-26",
        "application_number": "APP-SDSR-1",
        "customer_name": "SDSR Formula Test",
        "loan_type": "LAP",
        "bank_name": "HDFC BANK",
        "dsa_name": "TEST DSA",
        "owner_user_id": 6,
        "est_disbursed_amt": 10000000,
        "actual_disbursed_amt": 8000000,
        "est_billing_pct": 1.0,
        "actual_billing_pct": 1.0,
        "est_revenue": 100000,
        "actual_revenue": 80000,
        "est_dsa_payout": 80000,
        "actual_dsa_payout": 64000,
        "tds_pct": 5.0,
    })
    assert r_sdsr.status_code == 201
    sdsr_obj = r_sdsr.get_json()
    # DiffRev = 80000 - 100000 = -20000; DiffDSA = 64000 - 80000 = -16000; ShortRev = -4000; TDS(5% of -20000) = -1000; Retention = -3000
    assert sdsr_obj["diff_revenue"] == -20000.0
    assert sdsr_obj["diff_dsa_payout"] == -16000.0
    assert sdsr_obj["short_revenue"] == -4000.0
    assert sdsr_obj["tds_amount"] == -1000.0
    assert sdsr_obj["retention_amount"] == -3000.0

    # Test exact PBS formula + DN RAISED + Admin full PUT edit auto-recalculation (Rule #2 & #8)
    r_pbs = client.post("/api/recoveries", json={
        "recovery_type": "PBS",
        "report_month": "2026-10",
        "original_month": "Aug-26",
        "loan_type": "LAP",
        "application_number": "APP-PBS-1",
        "customer_name": "PBS Formula Test",
        "est_disbursed_amt": 4800000,
        "dsa_name": "TEST DSA",
        "bank_name": "ICICI BANK",
        "owner_user_id": 6,
        "est_revenue": 40800,
        "actual_dsa_payout": 34680,
        "tds_pct": 5.0,
        "case_status": "RM'Aug-26",
        "dn_raised": "Yes",
    })
    assert r_pbs.status_code == 201
    pbs_obj = r_pbs.get_json()
    assert pbs_obj["tds_amount"] == 2040.0
    assert pbs_obj["retention_amount"] == 4080.0
    assert pbs_obj["recovery_from_dsa"] == 34680.0
    assert pbs_obj["dn_raised"] == "Yes"

    # Admin edits TDS % from 5% to 10% -> must recalculate automatically!
    r_pbs_ed = client.put(f"/api/recoveries/{pbs_obj['id']}", json={"tds_pct": 10.0, "dn_raised": "DN-2026-99"})
    assert r_pbs_ed.status_code == 200
    pbs_ed = r_pbs_ed.get_json()
    assert pbs_ed["tds_amount"] == 4080.0
    assert pbs_ed["retention_amount"] == 2040.0
    assert pbs_ed["dn_raised"] == "DN-2026-99"

    # Test Excel-grid multi-row bulk save (+ Add Another Row) & bulk delete (Admin only)
    r_bulk = client.post("/api/recoveries/bulk", json={
        "recovery_type": "NF",
        "report_month": "2026-10",
        "owner_user_id": 6,
        "rows": [
            {"original_month": "Sep-26", "application_number": "NF-BULK-1", "loan_type": "LAP", "customer_name": "Bulk NF One", "est_disbursed_amt": 22000000, "bank_name": "HDFC BANK", "dsa_name": "DSA A", "est_revenue": 440000, "est_dsa_payout": 22000, "tds_pct": 5, "case_status": "NF"},
            {"original_month": "Oct-26", "application_number": "NF-BULK-2", "loan_type": "LAP", "customer_name": "Bulk NF Two", "est_disbursed_amt": 3500000, "bank_name": "DCB BANK", "dsa_name": "DST", "est_revenue": 77000, "est_dsa_payout": 0, "tds_amount": 3850, "retention_amount": 73150, "case_status": "Self"},
        ],
    })
    assert r_bulk.status_code == 201 and r_bulk.get_json()["created"] == 2
    bulk_ids = r_bulk.get_json()["ids"]
    r_bdel = client.post("/api/recoveries/bulk-delete", json={"ids": bulk_ids})
    assert r_bdel.status_code == 200 and r_bdel.get_json()["deleted"] == 2
    print("[PASS] Rules #1 & #2: Exact Excel SDSR / NF / PBS formats, Bulk Multi-Row Entry, Select+Delete & Admin Edit verified")

    # 4. Rule #6: Salary Justification = Salary * Multiple (50000 * 2 = 100000; 50000 * 1.1 = 55000) + Super Admin approval + NOT double-deducted as cash expense
    client.post("/api/auth/logout")
    assert login(client, "triveni").status_code == 200
    assert client.post("/api/salaries", json={"employee_name": "Hack", "actual_ctc_pm": 50000, "justification_multiple": 2}).status_code == 403
    assert client.post("/api/recoveries", json={"recovery_type": "SDSR", "customer_name": "Hack"}).status_code == 403

    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_sal = client.post("/api/salaries", json={
        "report_month": "2026-10",
        "employee_name": "Justification Math Staff",
        "actual_ctc_pm": 50000,
        "justification_multiple": 2,
        "salary_justification_month": "2026-10",
        "justification_remarks": "2x target test",
    })
    assert r_sal.status_code == 201
    sal_obj = r_sal.get_json()
    assert sal_obj["salary_justification_amount"] == 100000.0
    assert sal_obj["justification_approval_status"] == "PENDING"
    # Admin cannot self-approve
    assert client.post(f"/api/salaries/{sal_obj['id']}/approve-justification", json={"action": "APPROVE"}).status_code == 403

    # Test fractional multiple 1.1 -> 50000 * 1.1 = 55000 + Admin Incentive Split (50K salary deduction, 100K incentive -> 60% Mgr = 60000, 40% Co = 40000)
    r_sal_upd = client.put(f"/api/salaries/{sal_obj['id']}", json={
        "justification_multiple": 1.1,
        "incentive_pool": 100000,
        "incentive_manager_pct": 60,
        "incentive_company_pct": 40,
    })
    assert r_sal_upd.status_code == 200
    sal_upd = r_sal_upd.get_json()
    assert sal_upd["salary_justification_amount"] == 55000.0
    assert sal_upd["justification_approval_status"] == "PENDING"
    assert sal_upd["incentive_pool"] == 100000.0
    assert sal_upd["incentive_manager_amt"] == 60000.0
    assert sal_upd["incentive_company_amt"] == 40000.0

    # Test Admin manual override of target & exact rupee incentive split (e.g. 75000 Manager / 25000 Company)
    r_sal_manual = client.put(f"/api/salaries/{sal_obj['id']}", json={
        "salary_justification_amount": 80000,
        "incentive_manager_amt": 75000,
        "incentive_company_amt": 25000,
    })
    assert r_sal_manual.status_code == 200
    assert r_sal_manual.get_json()["salary_justification_amount"] == 80000.0
    assert r_sal_manual.get_json()["incentive_manager_amt"] == 75000.0
    assert r_sal_manual.get_json()["incentive_company_amt"] == 25000.0

    # Super Admin approves -> verify target & incentive split reflect in dashboard WITHOUT subtracting justification target as a cash expense!
    client.post("/api/auth/logout")
    assert login(client, "superadmin").status_code == 200
    before_pnl = client.get("/api/dashboard?month=2026-10").get_json()["pnl"]
    assert client.post(f"/api/salaries/{sal_obj['id']}/approve-justification", json={"action": "APPROVE"}).status_code == 200
    after_pnl = client.get("/api/dashboard?month=2026-10").get_json()["pnl"]
    assert abs((after_pnl["salary_justification"] - before_pnl["salary_justification"]) - 80000.0) < 0.01
    assert abs(after_pnl["manager_net_profit"] - before_pnl["manager_net_profit"]) < 0.01
    assert after_pnl["incentive_manager_share"] >= 75000.0 and after_pnl["incentive_company_share"] >= 25000.0
    assert client.get("/api/dashboard/breakdown?month=2026-10&type=incentive_split").status_code == 200
    print("[PASS] Rule #6 + Flexible Salary Justification & Admin Manager/Company Incentive Split verified")

    # 5. Rule #5 (CRITICAL): Once Paid, Employee AND P&L Manager are COMPLETELY LOCKED from editing! Admin can still edit!
    client.post("/api/auth/logout")
    assert login(client, "triveni").status_code == 200
    r_case = client.post("/api/cases", json={
        "report_month": "2026-11",
        "customer_name": "Paid Lock Client",
        "bank_name": "HDFC BANK",
        "product": "HL",
        "disbursal_amount": 1000000,
        "bank_payout_pct": 1.25,
        "sourcing_type": "Referral",
        "dsa_name": "Lock Test DSA",
        "dsa_code": "RK77777",
        "dsa_payout_pct": 0.95,
    })
    assert r_case.status_code == 201
    cid = r_case.get_json()["id"]

    # Before Paid -> Employee CAN edit & delete their own Unpaid manual cases (and edit/delete their own expenses)!
    r_ed1 = client.put(f"/api/cases/{cid}", json={"customer_name": "Paid Lock Client Edited", "disbursal_amount": 1500000, "bank_payout_pct": 1.5, "dsa_payout_pct": 1.1})
    assert r_ed1.status_code == 200
    assert abs(r_ed1.get_json()["total_billing"] - 22500.0) < 0.01

    # Employee creates & edits & deletes their own Unpaid manual case + expense
    r_case2 = client.post("/api/cases", json={
        "report_month": "2026-11", "customer_name": "Temp Delete Case", "bank_name": "HDFC BANK",
        "product": "HL", "disbursal_amount": 500000, "bank_payout_pct": 1.0, "sourcing_type": "Self",
    })
    assert r_case2.status_code == 201
    cid2 = r_case2.get_json()["id"]
    assert client.post("/api/cases/bulk-delete", json={"ids": [cid2]}).status_code == 200

    r_uexp = client.post("/api/expenses", json={"report_month": "2026-11", "category": "TRAVELLING", "amount": 1200, "description": "Field visit"})
    assert r_uexp.status_code == 201
    eid = r_uexp.get_json()["id"]
    assert client.put(f"/api/expenses/{eid}", json={"amount": 1500}).status_code == 200
    assert client.delete(f"/api/expenses/{eid}").status_code == 200

    # Employee tries to mark Paid -> 403 (Rule #4: Admin only)
    assert client.put(f"/api/cases/{cid}/payment", json={"payment_status": "Paid", "utr_number": "U1", "payment_date": "2026-11-10", "paid_amount": 16500}).status_code == 403

    # Employee tries bulk recovery entry/delete -> 403 (Admin only!)
    assert client.post("/api/recoveries/bulk", json={"recovery_type": "SDSR", "rows": [{"customer_name": "No"}]}).status_code == 403
    assert client.post("/api/recoveries/bulk-delete", json={"ids": [1]}).status_code == 403

    # Admin marks Paid with UTR
    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_pay = client.put(f"/api/cases/{cid}/payment", json={
        "payment_status": "Paid",
        "utr_number": "UTR99887766",
        "payment_date": "2026-11-10",
        "paid_amount": 16500,
    })
    assert r_pay.status_code == 200

    # Now Employee tries to edit OR delete Paid case -> MUST BE 403 LOCKED!
    client.post("/api/auth/logout")
    assert login(client, "triveni").status_code == 200
    r_locked_emp = client.put(f"/api/cases/{cid}", json={"disbursal_amount": 2000000, "dsa_payout_pct": 1.2})
    assert r_locked_emp.status_code == 403, f"Expected 403 for Employee on Paid case, got {r_locked_emp.status_code}"
    assert client.delete(f"/api/cases/{cid}").status_code == 403
    assert client.post("/api/cases/bulk-delete", json={"ids": [cid]}).status_code == 403

    # P&L Manager (harish, parent of triveni) ALSO tries to edit Paid case -> MUST BE 403 LOCKED!
    client.post("/api/auth/logout")
    assert login(client, "harish").status_code == 200
    r_locked_mgr = client.put(f"/api/cases/{cid}", json={"dsa_name": "Hacked DSA"})
    assert r_locked_mgr.status_code == 403, f"Expected 403 for P&L Manager on Paid case, got {r_locked_mgr.status_code}"

    # Admin STILL can edit Paid case (Rule #8: Client/Admin can edit anything)
    client.post("/api/auth/logout")
    assert login(client, "admin").status_code == 200
    r_admin_ed = client.put(f"/api/cases/{cid}", json={"erp_remarks": "Admin verified after payment"})
    assert r_admin_ed.status_code == 200
    print("[PASS] Rules #4, #5, #8: Paid Lock blocks Employee & P&L Manager (403); Admin retains full edit access")

    # 6. Rule #8: Admin can edit & save Masters (Banks, DSAs, Profiles)
    banks = client.get("/api/masters/banks").get_json()
    b0 = banks[0]
    assert client.put(f"/api/masters/banks/{b0['id']}", json={"billing_status": "DECENTRALIZE"}).status_code == 200
    dsas = client.get("/api/masters/dsas?limit=5").get_json()
    d0 = dsas[0]
    assert client.put(f"/api/masters/dsas/{d0['id']}", json={"default_billing_pct": 1.25}).status_code == 200
    profs = client.get("/api/profiles").get_json()
    emp_prof = next(x for x in profs if x["username"] == "triveni")
    assert client.put(f"/api/profiles/{emp_prof['id']}", json={"branch_name": "Anantapur Main"}).status_code == 200
    print("[PASS] Rule #8: Admin Full Edit on Banks, DSAs, and User Profiles verified")

    # 7. Excel Export Verification (SDSR, NF, PBS present; NO Clash / Missed Adjustments)
    exp_resp = client.get("/api/export/excel?month=2026-10")
    assert exp_resp.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(exp_resp.data))
    assert "SDSR" in wb.sheetnames and "NF" in wb.sheetnames and "PBS" in wb.sheetnames
    assert "Clash Cases" not in wb.sheetnames and "Adjustments (Missed)" not in wb.sheetnames
    print(f"[PASS] Excel Export verified with clean sheets: {wb.sheetnames}")

    # 8. Re-seed spotless Oct'26 DB for live testing
    seed_database(force=True)
    print("\nALL 9 NEW CLIENT CHANGES + CORE RULES PASSED 100%! Clean DB ready.")


if __name__ == "__main__":
    run_tests()
