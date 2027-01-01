import os
import io
import json
import tempfile
import pytest

# Isolate test database before importing app
_tmp_db_fd, _tmp_db_path = tempfile.mkstemp(suffix=".sqlite")
os.close(_tmp_db_fd)
os.environ["PRINTER_FLEX_DB_PATH"] = _tmp_db_path

import app as erp_app
from models import (
    db, Customer, Order, CustomerPayment, PaymentAllocation,
    CreditWorkEntry, Quotation, StockItem, StockTransaction,
    Supplier, Purchase, Expense, Employee, SalaryPayout
)
import calculations
import services
import excel_io
import backup_manager
import trial_manager


@pytest.fixture
def client():
    erp_app.app.config["TESTING"] = True
    with erp_app.app.test_client() as c:
        yield c


def test_01_decimal_calculations():
    # Flex Sq.Ft. inch conversion: 120 in x 60 in = 10 ft x 5 ft = 50 sqft x 2 = 100 sqft
    res = calculations.calc_flex_item(120, 60, "in", 2, 12, design_charges=50)
    assert res["total_sqft"] == 100.0
    assert res["base_amount"] == 1200.0
    assert res["total_amount"] == 1250.0

    # Roll consumption with 2-inch gap: (10 + 2/12) * 5 * 2 = 101.6667
    consumed = calculations.calc_roll_consumption_sqft(10, 5, "ft", 2, roll_gap_inches=2)
    assert float(consumed) == pytest.approx(101.6667, rel=1e-3)

    # Exact existing GST calculation with Decimal ROUND_HALF_UP
    totals = calculations.calc_order_totals(1000, discount=100, gst_percent=18, bill_design_charges=100)
    assert totals["taxable_amount"] == 1000.0
    assert totals["gst_amount"] == 180.0
    assert totals["grand_total"] == 1180.0

    # Pro-rata salary: (25 + 0.5*2) / 30 * 15000 + 500 - 200 = 13000 + 300 = 13300
    sal = calculations.calc_prorata_salary(15000, 25, 2, bonus=500, deduction=200)
    assert sal["earned_salary"] == 13000.0
    assert sal["net_payable"] == 13300.0


def test_02_all_pages_render_without_error(client):
    pages = [
        "/workspace", "/billing-home", "/dashboard", "/orders", "/orders/new",
        "/customers", "/customers/new", "/pending", "/payments",
        "/credit-work", "/quotations", "/quotations/new", "/suppliers",
        "/stock", "/expenses", "/reports", "/excel", "/hr",
        "/whatsapp-templates", "/backup", "/users", "/machine-counter",
        "/settings", "/health"
    ]
    for path in pages:
        resp = client.get(path, follow_redirects=True)
        assert resp.status_code == 200, f"Page {path} failed with {resp.status_code}"


def test_03_order_roll_consumption_fifo_and_void(client):
    with erp_app.app.app_context():
        cust = Customer.query.first()
        assert cust is not None
        cust_id = cust.id

        # Check initial Star Flex roll stock
        roll = StockItem.query.filter(StockItem.name.like("%Star Flex%")).first()
        bal_before = services.get_stock_item_metrics(roll)["balance"]

    # Create order with Star Flex (340 GSM), 10x5 ft qty 2 = 100 sqft @ 12 = 1200, GST 0%, Split receipts 300 Cash + 200 UPI = 500 paid, 700 due
    flex_json = json.dumps([{
        "media_name": "Star Flex (340 GSM)", "job_name": "Test Banner",
        "width": 10, "height": 5, "unit": "ft", "quantity": 2,
        "rate_per_sqft": 12, "design_charges": 0
    }])
    split_json = json.dumps([
        {"payment_mode": "Cash", "amount": 300, "reference_no": ""},
        {"payment_mode": "UPI", "amount": 200, "reference_no": "UTR999"}
    ])
    resp = client.post("/orders/new", data={
        "customer_id": cust_id,
        "flex_items_json": flex_json,
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": "[]",
        "split_receipts_json": split_json,
        "discount": "0",
        "gst_percent": "0",
        "bill_design_charges": "0",
        "deposit_adjusted": "0"
    }, follow_redirects=True)
    assert resp.status_code == 200

    with erp_app.app.app_context():
        order = Order.query.order_by(Order.id.desc()).first()
        assert order.grand_total == 1200.0
        assert order.advance_paid == 500.0
        assert order.balance_amount == 700.0
        assert order.payment_status == "PARTIALLY_PAID"
        assert order.media_cost > 0
        assert order.printing_cost == 0.0  # Optional print overhead defaults to 0.0 (material cost only)

        # Stock should have dropped by ~101.67 sqft (with 2" roll gap)
        roll = StockItem.query.filter(StockItem.name.like("%Star Flex%")).first()
        bal_after = services.get_stock_item_metrics(roll)["balance"]
        assert bal_after < bal_before

        # Record FIFO payment of 1000 -> clears 700 due + leaves 300 advance!
        cp = services.record_customer_payment(cust_id, 1000, "UPI", "PAYMENT", apply_to_pending=True)
        db.session.commit()
        order = Order.query.get(order.id)
        assert order.payment_status == "PAID"
        assert order.balance_amount == 0.0
        assert cp.remaining_advance == 300.0

        # Test ledger page & print
        oid = order.id
        pid = cp.id

    assert client.get(f"/customers/{cust_id}/ledger").status_code == 200
    assert client.get(f"/customers/{cust_id}/ledger/print").status_code == 200
    assert client.get(f"/payments/{pid}/receipt").status_code == 200

    # Void/cancel the order -> restores stock & converts receipts to advance refund
    resp_void = client.post(f"/orders/{oid}/cancel", follow_redirects=True)
    assert resp_void.status_code == 200
    with erp_app.app.app_context():
        o = Order.query.get(oid)
        assert o.payment_status == "CANCELLED"
        assert o.balance_amount == 0.0
        roll = StockItem.query.filter(StockItem.name.like("%Star Flex%")).first()
        assert services.get_stock_item_metrics(roll)["balance"] == pytest.approx(bal_before, abs=0.1)


def test_04_walkin_quotation_credit_work_and_excel(client):
    # 1. Walk-in Quick Bill
    r = client.post("/api/orders/walkin", json={
        "item_name": "Urgent A3 Print", "quantity": 5, "rate": 40,
        "discount": 20, "gst_percent": 0, "payment_mode": "UPI"
    })
    data = r.get_json()
    assert data["success"] is True

    # 2. Quotation creation & 1-click convert
    with erp_app.app.app_context():
        cid = Customer.query.first().id
    qt_items = json.dumps([{"category": "flex", "media_name": "Star Flex (340 GSM)", "width": 8, "height": 4, "unit": "ft", "quantity": 1, "rate": 12}])
    assert client.post("/quotations/new", data={
        "customer_id": cid, "items_json": qt_items, "discount": "0", "gst_percent": "0"
    }, follow_redirects=True).status_code == 200

    with erp_app.app.app_context():
        qt = Quotation.query.order_by(Quotation.id.desc()).first()
        assert qt.grand_total == 384.0
        qid = qt.id
    assert client.get(f"/quotations/{qid}/print").status_code == 200
    assert client.post(f"/quotations/{qid}/convert", follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        assert Quotation.query.get(qid).status == "CONVERTED"

    # 3. Credit Work log
    assert client.post("/credit-work/add", data={
        "customer_id": cid, "category": "flex", "media_name": "Normal Flex (240 GSM)",
        "description": "Shop Board", "width": "10", "height": "4", "unit": "ft", "quantity": "1", "rate": "10"
    }, follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        cw = CreditWorkEntry.query.order_by(CreditWorkEntry.id.desc()).first()
        assert cw.amount == 400.0
        assert cw.status == "UNBILLED"

    # 4. Excel Template download, Preview & Atomic Commit
    tpl_resp = client.get("/excel/template")
    assert tpl_resp.status_code == 200
    tpl_bytes = tpl_resp.data

    prev = client.post("/api/excel/preview", data={"file": (io.BytesIO(tpl_bytes), "sample.xlsx")}, content_type="multipart/form-data")
    pj = prev.get_json()
    assert pj["success"] is True
    assert pj["invoices_count"] == 1

    comm = client.post("/api/excel/commit", data={
        "file": (io.BytesIO(tpl_bytes), "sample.xlsx"),
        "duplicate_policy": "SKIP", "default_unpaid_status": "UNPAID"
    }, content_type="multipart/form-data")
    cj = comm.get_json()
    assert cj["success"] is True
    assert cj["imported"] == 1

    # Export all ERP data
    exp = client.get("/excel/export-all")
    assert exp.status_code == 200
    assert len(exp.data) > 2000


def test_05_suppliers_expenses_hr_pnl_rbac_and_backup(client):
    # Supplier + Purchase (auto stock-in)
    assert client.post("/suppliers/add", data={"name": "Demo Roll Vendor", "phone": "9999977777", "opening_payable": "1000"}, follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        sup_id = Supplier.query.filter_by(name="Demo Roll Vendor").first().id
        st_id = StockItem.query.first().id

    assert client.post("/purchases/add", data={
        "supplier_id": sup_id, "description": "Flex Rolls Lot", "subtotal": "5000",
        "other_charges": "200", "paid_amount": "2000", "stock_item_id": st_id, "stock_qty": "1000"
    }, follow_redirects=True).status_code == 200
    assert client.get(f"/suppliers/{sup_id}/ledger").status_code == 200

    # Expense
    assert client.post("/expenses/add", data={"category": "Electricity", "description": "Workshop Bill", "amount": "1500", "payment_mode": "UPI"}, follow_redirects=True).status_code == 200

    # Operational P&L
    with erp_app.app.app_context():
        pnl = services.compute_operational_pnl()
        assert pnl["total_expenses"] >= 1500.0

    # HR Employee + Attendance + Salary
    assert client.post("/hr/employee/add", data={"name": "Ravi Operator", "role": "Flex Operator", "monthly_salary": "15000"}, follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        emp_id = Employee.query.filter_by(name="Ravi Operator").first().id
    assert client.post("/hr/salary/generate", data={
        "employee_id": emp_id, "month_year": "2026-12", "present_days": "28", "half_days": "2", "bonus": "500", "deduction": "0"
    }, follow_redirects=True).status_code == 200

    # Backup creation & integrity
    meta, err = backup_manager.create_sqlite_backup(_tmp_db_path, label="test_suite")
    assert err is None
    assert meta["integrity"] == "ok"

    # RBAC check: switch session to OPERATOR -> blocked from /expenses & /reports & /backup
    with client.session_transaction() as sess:
        sess["user_role"] = "OPERATOR"
    r_op = client.get("/expenses", follow_redirects=False)
    assert r_op.status_code == 302  # redirected away from admin page

    # Demo trial check (extended to 30 days)
    st = trial_manager.get_trial_status()
    assert st["trial_days"] == trial_manager.TRIAL_DAYS
    assert st["is_valid"] is True


def test_06_universal_excel_pdf_exports_bulk_actions_and_updater(client):
    # Ensure Admin role in session
    with client.session_transaction() as sess:
        sess["user_role"] = "ADMIN"

    # 1. Test Excel & PDF export across all entities
    entities = ["dashboard", "orders", "customers", "pending", "payments", "credit_work",
                "quotations", "suppliers", "stock", "expenses", "reports", "hr", "machine_counter", "users"]
    for ent in entities:
        r_xl = client.get(f"/export/{ent}/excel")
        assert r_xl.status_code == 200, f"Excel export failed for {ent}"
        assert r_xl.data[:2] == b"PK", f"Invalid xlsx bytes for {ent}"

        r_pdf = client.get(f"/export/{ent}/pdf")
        assert r_pdf.status_code == 200, f"PDF export failed for {ent}"
        assert r_pdf.data[:4] == b"%PDF", f"Invalid pdf bytes for {ent}"

    # 2. Test Bulk Edit & Bulk Delete on Credit Work
    with erp_app.app.app_context():
        cw = CreditWorkEntry.query.filter_by(status="UNBILLED").first()
        assert cw is not None
        cw_id = cw.id

    r_edit = client.post("/api/bulk/credit_work/edit", json={
        "ids": [cw_id],
        "updates": {"rate": "15"}
    })
    assert r_edit.get_json()["success"] is True
    with erp_app.app.app_context():
        assert CreditWorkEntry.query.get(cw_id).rate == 15.0

    r_del = client.post("/api/bulk/credit_work/delete", json={"ids": [cw_id]})
    assert r_del.get_json()["success"] is True
    with erp_app.app.app_context():
        assert CreditWorkEntry.query.get(cw_id) is None

    # 3. Test Updates page has NO repository/GitHub info, NO Offline/Connection Notice, NO global alert banner on other pages, HAS Download & Update button
    dash_resp = client.get("/dashboard")
    assert dash_resp.status_code == 200
    assert b"globalUpdateAlert" not in dash_resp.data

    upd_resp = client.get("/updates")
    assert upd_resp.status_code == 200
    assert b"github" not in upd_resp.data.lower()
    assert b"beyondexcelsolution" not in upd_resp.data.lower()
    assert b"offline / connection notice" not in upd_resp.data.lower()
    assert b"Download &amp; Update" in upd_resp.data
    from version import APP_VERSION
    assert APP_VERSION.encode() in upd_resp.data

    upd_api = client.get("/api/updates/check").get_json()
    assert upd_api["success"] is True

    h = client.get("/health").get_json()
    assert h["app"] == "vrishali_Digital_erp"

    # 4. Test Clear Dummy Data & verify demo customers removed cleanly
    r_clear = client.post("/settings/clear-demo-data", follow_redirects=True)
    assert r_clear.status_code == 200
    with erp_app.app.app_context():
        demo_left = Customer.query.filter(Customer.name.ilike("%(Demo)%")).count()
        assert demo_left == 0
        prof = erp_app.CompanyProfile.query.first()
        assert prof.demo_data_cleared is True


def test_07_dual_book_gst_media_and_batch_workflows(client):
    from calculations import calc_order_totals
    from models import User
    # 1. Shared Media & Rate Master 4 tiles + add media + exports
    for cat in ["flex", "digital", "offset", "all"]:
        assert client.get(f"/media?category={cat}").status_code == 200
    assert client.post("/media/add", data={
        "category": "flex", "name": "Frontlit 380 GSM", "default_rate": "16",
        "unit": "sqft", "gst_rate": "18", "hsn_sac": "4911"
    }, follow_redirects=True).status_code == 200
    assert client.get("/export/media/excel").status_code == 200
    assert client.get("/export/media/pdf").status_code == 200

    # Ensure a test customer exists after demo clear
    with erp_app.app.app_context():
        c = Customer.query.first()
        if not c:
            c = Customer(name="GST Test Client", phone="9876501234", state="Maharashtra", gstin="27ABCDE1234F1Z5")
            erp_app.db.session.add(c)
            erp_app.db.session.commit()
        cid = c.id

    # 2. Switch to GST Book, verify Exclusive CGST+SGST & Inclusive IGST math + create GST order
    assert client.get("/switch-company/GST", follow_redirects=True).status_code == 200

    ex_tot = calc_order_totals(1000, discount=0, gst_percent=18, company_id="GST", gst_treatment="Exclusive", gst_kind="CGST-SGST")
    assert ex_tot["taxable_amount"] == 1000.0
    assert ex_tot["cgst"] == 90.0 and ex_tot["sgst"] == 90.0 and ex_tot["igst"] == 0.0
    assert ex_tot["grand_total"] == 1180.0

    inc_tot = calc_order_totals(1180, discount=0, gst_percent=18, company_id="GST", gst_treatment="Inclusive", gst_kind="IGST")
    assert inc_tot["taxable_amount"] == 1000.0
    assert inc_tot["igst"] == 180.0 and inc_tot["cgst"] == 0.0
    assert inc_tot["grand_total"] == 1180.0

    other_items = json.dumps([{"item_name": "GST Signage Board", "job_name": "GST Test", "specification": "ACP", "quantity": 1, "rate_per_unit": 1000.0, "total_amount": 1000.0}])
    r = client.post("/orders/new", data={
        "customer_id": cid, "company_id": "GST", "job_name": "GST Test Job",
        "flex_items_json": "[]", "digital_items_json": "[]",
        "offset_items_json": "[]", "other_items_json": other_items,
        "bill_design_charges": "0", "discount": "0",
        "gst_percent": "18", "gst_treatment": "Exclusive", "gst_kind": "CGST-SGST",
        "advance_paid": "180", "payment_mode": "UPI"
    }, follow_redirects=True)
    assert r.status_code == 200

    # 3. Verify GST Registers & Reports page & Ledger book tabs & dedicated Advance Deposit page
    assert client.get("/reports").status_code == 200
    assert client.get(f"/customers/{cid}/ledger?book=GST").status_code == 200
    assert client.get(f"/customers/{cid}/ledger?book=ALL").status_code == 200
    dep_resp = client.get("/deposits")
    assert dep_resp.status_code == 200
    assert b"Advance Deposit" in dep_resp.data
    assert client.post("/payments/add", data={
        "customer_id": cid, "payment_type": "DEPOSIT", "amount": "500", "payment_mode": "Cash"
    }, follow_redirects=True).status_code == 200

    # 4. Multi-row Credit Work batch entry in GST book + Switch back to CASH
    cw_rows = json.dumps([
        {"category": "flex", "media_name": "Normal Flex (240 GSM)", "description": "Board A", "width": 5, "height": 4, "unit": "ft", "quantity": 1, "rate": 10},
        {"category": "other", "media_name": "", "description": "Designing", "width": 0, "height": 0, "unit": "job", "quantity": 1, "rate": 250}
    ])
    assert client.post("/credit-work/add", data={
        "customer_id": cid, "work_date": "2026-12-08", "category": "flex", "entries_json": cw_rows
    }, follow_redirects=True).status_code == 200

    assert client.get("/switch-company/CASH", follow_redirects=True).status_code == 200

    # 5. Operator module permissions update route
    with erp_app.app.app_context():
        op = User.query.filter_by(role="OPERATOR").first()
        op_id = op.id if op else None
    if op_id:
        assert client.post(f"/users/{op_id}/permissions", data={
            "permissions": ["dashboard", "new-order", "invoices", "media", "price-list"]
        }, follow_redirects=True).status_code == 200

    # 6. Test Stock 1500 sqft - 500 sqft + roll cutting gap deduction (even across GST book)
    from models import StockItem, ProductPriceItem
    with erp_app.app.app_context():
        st = StockItem(company_id="CASH", name="Custom Banner Roll 1500", category="Flex Roll", unit="sqft",
                       opening_qty=1500.0, purchase_rate=4.0, min_stock=200.0, roll_gap_inches=2.0, is_active=True)
        erp_app.db.session.add(st)
        erp_app.db.session.commit()
        st_id = st.id

    flex_500 = json.dumps([{
        "media_name": "Star Flex (340 GSM)", "stock_item_id": st_id, "job_name": "500 sqft Roll Test",
        "width": 50, "height": 10, "unit": "ft", "quantity": 1, "rate_per_sqft": 12.0,
        "design_charges": 0, "rivet_charges": 0, "framing_charges": 0, "other_charges": 0
    }])
    assert client.post("/orders/new", data={
        "customer_id": cid, "company_id": "GST", "job_name": "500 Sqft Deduct",
        "flex_items_json": flex_500, "digital_items_json": "[]",
        "offset_items_json": "[]", "other_items_json": "[]",
        "bill_design_charges": "0", "discount": "0", "gst_percent": "18",
        "advance_paid": "0", "payment_mode": "Cash"
    }, follow_redirects=True).status_code == 200

    with erp_app.app.app_context():
        st_chk = StockItem.query.get(st_id)
        bal = erp_app.services.get_stock_item_metrics(st_chk)["balance"]
        # 1500 - (50 + 2/12)*10 = 1500 - 501.67 = 998.33
        assert 990.0 <= bal <= 999.0, f"Expected ~998.33 after 500 sqft + gap, got {bal}"

    # 7. Test Product Price List Menu (/price-list)
    pl_resp = client.get("/price-list")
    assert pl_resp.status_code == 200
    assert b"Visiting Card" in pl_resp.data
    assert client.post("/price-list/add", data={
        "category": "Banner / Flex", "product_name": "Test Custom Flex 5x3",
        "size_or_spec": "5 x 3 ft", "quantity_label": "1 Pc", "price": "320"
    }, follow_redirects=True).status_code == 200


def test_08_design_charges_four_tabs_and_whatsapp_pdf(client):
    """Verify per-item Design Charges across all 4 sections, 4-tab Quotation/Credit Work, & WhatsApp PDF."""
    from models import Customer, Order, Quotation, CreditWorkEntry
    with erp_app.app.app_context():
        cust = Customer.query.first()
        cid = cust.id

    # 1. Verify /orders/new, /quotations/new, and /credit-work all render shared 4-tab UI with Design column
    for route in ["/orders/new", "/quotations/new", "/credit-work"]:
        r = client.get(route)
        assert r.status_code == 200
        assert b"Design" in r.data
        assert b"1. Flex" in r.data and b"2. Digital Print" in r.data

    # 2. Order with per-item design_charges across ALL 4 sections
    res = client.post("/orders/new", data={
        "customer_id": cid, "company_id": "CASH", "job_name": "Design Per Item Order",
        "flex_items_json": json.dumps([{"media_name": "Star Flex (340 GSM)", "width": 10, "height": 5, "unit": "ft", "quantity": 1, "rate_per_sqft": 12, "design_charges": 100}]),
        "digital_items_json": json.dumps([{"media_name": "130 GSM Art Paper", "quantity": 10, "rate_per_unit": 20, "design_charges": 50}]),
        "offset_items_json": json.dumps([{"item_name": "Leaflet / Pamphlet", "quantity": 1000, "base_amount": 1200, "design_charges": 150, "total_amount": 1350}]),
        "other_items_json": json.dumps([{"item_name": "Standee", "quantity": 2, "rate_per_unit": 500, "design_charges": 80}]),
        "bill_design_charges": "0", "discount": "0", "gst_percent": "0", "advance_paid": "0", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert res.status_code == 200

    with erp_app.app.app_context():
        ord_obj = Order.query.filter_by(job_name="Design Per Item Order").first()
        assert ord_obj is not None
        assert ord_obj.flex_items[0].design_charges == 100.0
        assert ord_obj.flex_items[0].total_amount == 700.0
        assert ord_obj.digital_items[0].design_charges == 50.0
        assert ord_obj.digital_items[0].total_amount == 250.0
        assert ord_obj.offset_items[0].design_charges == 150.0
        assert ord_obj.offset_items[0].total_amount == 1350.0
        assert ord_obj.other_items[0].design_charges == 80.0
        assert ord_obj.other_items[0].total_amount == 1080.0
        oid = ord_obj.id

    # 3. Direct Order PDF + WhatsApp PDF Prepare API
    pdf_resp = client.get(f"/orders/{oid}/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF")

    wa_resp = client.post(f"/api/whatsapp/prepare-pdf/order/{oid}")
    assert wa_resp.status_code == 200
    wa_data = wa_resp.get_json()
    assert wa_data["success"] is True
    assert wa_data["filename"].endswith(".pdf")
    assert "wa.me" in wa_data["wa_url"]
    assert "web.whatsapp.com" in wa_data["wa_web_url"]
    assert wa_data["wa_app_url"].startswith("whatsapp://send")
    assert "env" in wa_data and "app_installed" in wa_data["env"]
    assert len(wa_data["wa_text"]) > 5
    assert os.path.exists(wa_data["saved_path"])
    rc_resp = client.post("/api/whatsapp/recopy-pdf", json={"filename": wa_data["filename"]})
    assert rc_resp.status_code == 200 and rc_resp.get_json()["success"] is True
    env_resp = client.get("/api/whatsapp/env")
    assert env_resp.status_code == 200 and env_resp.get_json()["success"] is True
    assert "bridge_open" in env_resp.get_json()
    ln_resp = client.post("/api/whatsapp/launch", json={"target": "web_chat", "filename": wa_data["filename"]})
    assert ln_resp.status_code == 200 and ln_resp.get_json()["success"] is True

    import wa_bridge
    from unittest.mock import patch
    with patch.object(wa_bridge, "attach_pdf_in_whatsapp_web", return_value={"success": True, "attached": True, "bridge_open": True}) as mk:
        aa_resp = client.post("/api/whatsapp/auto-attach", json={
            "filename": wa_data["filename"],
            "phone": wa_data["phone"],
            "wa_text": wa_data["wa_text"],
        })
        assert aa_resp.status_code == 200 and aa_resp.get_json()["attached"] is True
        assert mk.called
        assert mk.call_args.kwargs["pdf_path"].endswith(wa_data["filename"])
        assert mk.call_args.kwargs["caption"] == wa_data["wa_text"]

    # Dedicated Connect WhatsApp routes & UI badges
    bs_resp = client.get("/api/whatsapp/bridge-status")
    assert bs_resp.status_code == 200 and "session_saved" in bs_resp.get_json()
    with patch.object(wa_bridge, "connect_whatsapp_web_bridge", return_value={"success": False, "needs_qr": True, "bridge_open": True}):
        bc_resp = client.post("/api/whatsapp/bridge-connect")
        assert bc_resp.status_code == 200 and bc_resp.get_json()["needs_qr"] is True
    with patch.object(wa_bridge, "disconnect_whatsapp_web_bridge", return_value={"success": True, "session_saved": False}):
        bd_resp = client.post("/api/whatsapp/bridge-disconnect")
        assert bd_resp.status_code == 200 and bd_resp.get_json()["success"] is True
    assert b"openWaConnectModal()" in client.get("/settings").data
    assert b"openWaConnectModal()" in client.get("/whatsapp-templates").data

    import wa_desktop_attach
    with patch("os.startfile", create=True) as mk_start, \
         patch.object(wa_desktop_attach, "attach_pdf_via_windows_uia", return_value={"success": True, "code": "ATTACHED_OK"}) as mk_uia:
        app_ln = client.post("/api/whatsapp/launch", json={
            "target": "app",
            "filename": wa_data["filename"],
            "wa_app_url": wa_data["wa_app_url"],
            "auto_paste": True,
        })
        app_d = app_ln.get_json()
        assert app_ln.status_code == 200 and app_d["success"] is True and app_d["pdf_attached"] is True
        assert mk_start.called and mk_uia.called

    # Auto-WhatsApp on save is OFF by default; Invoice History keeps Actions sticky & untruncated
    new_ord_html = client.get("/orders/new").data.decode("utf-8")
    assert 'name="send_whatsapp" id="send_whatsapp" value="1" checked' not in new_ord_html
    new_qt_html = client.get("/quotations/new").data.decode("utf-8")
    assert 'name="send_whatsapp" id="send_whatsapp" value="1" checked' not in new_qt_html
    orders_html = client.get("/orders").data.decode("utf-8")
    assert "sticky right-0" in orders_html and "sendWhatsAppWithPdf('order'" in orders_html

    # 4. Quotation using 4-tab layout with per-item Design Charges -> PDF -> Convert
    qt_resp = client.post("/quotations/new", data={
        "customer_id": cid, "company_id": "CASH", "job_name": "4Tab Estimate",
        "flex_items_json": json.dumps([{"media_name": "Normal Flex", "width": 5, "height": 4, "unit": "ft", "quantity": 1, "rate_per_sqft": 10, "design_charges": 75}]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "bill_design_charges": "0", "discount": "0", "gst_percent": "0"
    }, follow_redirects=True)
    assert qt_resp.status_code == 200

    with erp_app.app.app_context():
        qt_obj = Quotation.query.filter_by(job_name="4Tab Estimate").first()
        assert qt_obj is not None
        assert qt_obj.grand_total == 275.0
        assert qt_obj.items[0].design_charges == 75.0
        qid = qt_obj.id

    assert client.get(f"/quotations/{qid}/pdf").data.startswith(b"%PDF")
    assert client.post(f"/api/whatsapp/prepare-pdf/quotation/{qid}").get_json()["success"] is True
    assert client.post(f"/quotations/{qid}/convert", follow_redirects=True).status_code == 200

    # 5. Credit Work using 4-tab layout with design charges
    cw_resp = client.post("/credit-work/add", data={
        "customer_id": cid, "company_id": "CASH", "work_date": "2026-12-08",
        "flex_items_json": json.dumps([{"media_name": "Blackback Flex", "job_name": "Shop Hoarding", "width": 10, "height": 4, "unit": "ft", "quantity": 1, "rate_per_sqft": 15, "design_charges": 120}]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]"
    }, follow_redirects=True)
    assert cw_resp.status_code == 200
    with erp_app.app.app_context():
        cw_obj = CreditWorkEntry.query.filter_by(description="Shop Hoarding").first()
        assert cw_obj is not None
        assert cw_obj.design_charge == 120.0
        assert cw_obj.amount == 720.0


def test_09_inventory_roll_sheet_piece_liquid(client):
    """Verify Roll/Sheet/Piece/Liquid Inventory module: demo samples, roll bill purchase, physical rolls, unit conversion & exports."""
    from models import StockItem, PhysicalRoll, StockTransaction

    # 1. Load Demo Sample items (Roll, Sheet, Piece, Liquid)
    assert client.post("/stock/load-demo", follow_redirects=True).status_code == 200
    resp = client.get("/stock")
    assert resp.status_code == 200
    assert b"Foam Board 5mm" in resp.data
    assert b"Ink ADOO1 Yellow" in resp.data

    with erp_app.app.app_context():
        foam = StockItem.query.filter_by(name="Foam Board 5mm").first()
        flex_roll = StockItem.query.filter_by(name="Normal Flex 240 GSM").first()
        ink = StockItem.query.filter_by(name="Ink ADOO1 Yellow").first()
        assert foam is not None and foam.stock_type == "Sheet"
        assert flex_roll is not None and flex_roll.stock_type == "Roll"
        assert ink is not None and ink.stock_type == "Liquid"
        foam_id, roll_id, ink_id = foam.id, flex_roll.id, ink.id

    # 2. Edit Foam Board item cleanly
    assert client.post("/stock/item/add", data={
        "edit_item_id": foam_id, "name": "Foam Board 5mm", "stock_type": "Sheet",
        "category": "Foam Board", "unit": "Sheet", "thickness_mm": "5",
        "sheet_width_ft": "4", "sheet_length_ft": "8", "opening_qty": "10",
        "purchase_rate": "480", "min_stock": "5", "hsn_sac": "3921", "gst_rate": "18"
    }, follow_redirects=True).status_code == 200

    # 3. Invoice consumption: deduct 6 Sq.ft. from 10 sheets (4x8 = 32 sqft/sheet => 0.19 sheet deducted -> 9.81 bal)
    assert client.post("/stock/consume-invoice", data={
        "invoice_no": "INV-FOAM-001", "customer_name": "Walk-in", "invoice_date": "2026-12-10",
        "stock_item_id": foam_id, "consumption_qty": "6", "consumption_unit": "Sq.ft.", "roll_gap_inches": "0",
        "notes": "Test foam deduction"
    }, follow_redirects=True).status_code == 200

    # Duplicate invoice must NOT deduct a second time
    dup_resp = client.post("/stock/consume-invoice", data={
        "invoice_no": "INV-FOAM-001", "customer_name": "Walk-in", "invoice_date": "2026-12-10",
        "stock_item_id": foam_id, "consumption_qty": "6", "consumption_unit": "Sq.ft."
    }, follow_redirects=True)
    assert b"Duplicate invoice number" in dup_resp.data

    with erp_app.app.app_context():
        bal = erp_app.services.get_stock_item_metrics(StockItem.query.get(foam_id))["balance"]
        assert 9.80 <= bal <= 9.82, f"Expected 9.81 sheets remaining, got {bal}"

    # 4. General purchase on Ink (+5 Ltr)
    assert client.post("/stock/purchase/add", data={
        "supplier_name": "Ink Depot", "invoice_no": "INK-99", "purchase_date": "2026-12-10",
        "stock_item_id": ink_id, "quantity": "5", "unit_rate": "500", "gst_rate": "18", "notes": "Yellow Ink"
    }, follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        assert erp_app.services.get_stock_item_metrics(StockItem.query.get(ink_id))["balance"] == 20.0

    # 5. Bill-wise multi-row Roll Flex Purchase Entry: 10ft x 70m x 2 rolls = 10 * 70 * 3.28084 * 2 = 4593.18 sqft
    roll_rows = json.dumps([{"stock_item_id": roll_id, "width_ft": 10, "length_m": 70, "qty_rolls": 2, "rate": 3.0}])
    assert client.post("/stock/roll-purchase/add", data={
        "supplier_name": "Flex Mills", "dc_bill_no": "DC-818", "bill_date": "2026-12-10",
        "roll_rows_json": roll_rows
    }, follow_redirects=True).status_code == 200

    with erp_app.app.app_context():
        rolls = PhysicalRoll.query.filter_by(dc_bill_no="DC-818").all()
        assert len(rolls) == 2
        bal_roll = erp_app.services.get_stock_item_metrics(StockItem.query.get(roll_id))["balance"]
        assert bal_roll == pytest.approx(3200.0 + 4593.18, abs=0.5)

    # 6. Exports CSV & JSON
    csv_r = client.get("/stock/export-csv")
    assert csv_r.status_code == 200 and b"Foam Board 5mm" in csv_r.data
    json_r = client.get("/stock/export-json")
    assert json_r.status_code == 200 and json_r.get_json()["physical_rolls"]


def test_10_gst_sales_purchase_15_columns(client):
    """Verify unified 15-column GST Sales & Purchase Registers and Excel/PDF exports."""
    import export_utils
    assert client.get("/switch-company/GST", follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        sup = Supplier.query.first()
        sup_id = sup.id if sup else None
    assert sup_id is not None

    # Create GST Purchase with HSN, Qty, Rate, Cess, State of supply
    assert client.post("/purchases/add", data={
        "supplier_id": sup_id,
        "purchase_date": "2026-12-10",
        "bill_ref": "GST-PUR-101",
        "description": "Star Flex Roll GST",
        "hsn_sac": "3920",
        "quantity": "50",
        "rate": "100",
        "subtotal": "5000",
        "gst_rate": "18",
        "gst_kind": "CGST-SGST",
        "cess": "25",
        "state_of_supply": "Gujarat",
        "other_charges": "0",
        "paid_amount": "0",
    }, follow_redirects=True).status_code == 200

    # Check reports page contains exact 15 headers and purchase values
    rep = client.get("/reports")
    assert rep.status_code == 200
    html = rep.data.decode("utf-8")
    expected_headers = [
        "Invoice No.", "Customer Name", "GSTIN", "HSN", "Quantity", "Rate",
        "Invoice Date", "Invoice Value", "Tax Rate(%)", "Taxable value",
        "IGST", "Central Tax", "State Tax", "Cess", "State of supply"
    ]
    for h in expected_headers:
        assert html.count(h) >= 2, f"Missing header '{h}' in both Sale & Purchase tables"
    assert "GST-PUR-101" in html and "3920" in html and "Gujarat" in html

    # Check export datasets & endpoints for both gst_sales and gst_purchases
    with erp_app.app.app_context():
        _, s_hdr, _, _ = export_utils.get_entity_export_dataset("gst_sales")
        _, p_hdr, p_rows, _ = export_utils.get_entity_export_dataset("gst_purchases")
        assert s_hdr == expected_headers
        assert p_hdr == expected_headers
        assert any(r[0] == "GST-PUR-101" and r[3] == "3920" and r[14] == "Gujarat" for r in p_rows)

    for ent in ("gst_sales", "gst_purchases"):
        for fmt in ("excel", "pdf"):
            rv = client.get(f"/export/{ent}/{fmt}")
            assert rv.status_code == 200 and len(rv.data) > 200

    assert client.get("/switch-company/CASH", follow_redirects=True).status_code == 200


def test_11_non_gst_bill_heading_setting(client):
    """Verify Non-GST bill heading defaults to ESTIMATE and can be customized from Settings."""
    import export_utils
    assert client.get("/switch-company/CASH", follow_redirects=True).status_code == 200
    with erp_app.app.app_context():
        cust = Customer.query.first()
        o = Order(
            job_number="VD-C-EST-1", company_id="CASH", document_type="Non-GST Invoice",
            customer_id=cust.id, subtotal=500.0, taxable_amount=500.0,
            gst_percent=0.0, gst_amount=0.0, grand_total=500.0, balance_amount=500.0
        )
        erp_app.db.session.add(o)
        erp_app.db.session.commit()
        oid = o.id

    # 1. Default Non-GST bill heading must show ESTIMATE (even for older 'Non-GST Invoice' rows)
    r1 = client.get(f"/orders/{oid}/invoice")
    assert r1.status_code == 200
    html1 = r1.data.decode("utf-8")
    assert "ESTIMATE" in html1 and "NON-GST INVOICE" not in html1

    # 2. Customize Non-GST Bill Heading via Settings -> CASH MEMO
    with erp_app.app.app_context():
        prof = erp_app.CompanyProfile.query.first()
        comp_name = prof.company_name
    r_set = client.post("/settings", data={
        "company_name": comp_name,
        "non_gst_heading": "CASH MEMO",
    }, follow_redirects=True)
    assert r_set.status_code == 200

    r2 = client.get(f"/orders/{oid}/invoice")
    assert r2.status_code == 200 and b"CASH MEMO" in r2.data

    r_pdf = client.get(f"/orders/{oid}/pdf")
    assert r_pdf.status_code == 200 and r_pdf.data.startswith(b"%PDF")

    with erp_app.app.app_context():
        ord_obj = Order.query.get(oid)
        prof_obj = erp_app.CompanyProfile.query.first()
        pdf_bytes = export_utils.build_order_invoice_pdf_bytes(ord_obj, company=prof_obj)
        assert pdf_bytes.startswith(b"%PDF") and len(pdf_bytes) > 500

    # Restore default ESTIMATE
    client.post("/settings", data={"company_name": comp_name, "non_gst_heading": "ESTIMATE"}, follow_redirects=True)


def test_12_new_bill_no_stale_cache_or_prefill(client):
    """Verify /orders/new, /quotations/new, /credit-work disable BFCache and reset form cleanly."""
    for url in ("/orders/new", "/quotations/new", "/credit-work"):
        rv = client.get(url)
        assert rv.status_code == 200
        cc = rv.headers.get("Cache-Control", "")
        assert "no-store" in cc and "no-cache" in cc
        html = rv.data.decode("utf-8")
        assert 'autocomplete="off"' in html
        assert "const PRELOAD_DATA = null" in html

    bh = client.get("/billing-home")
    assert bh.status_code == 200 and b"Add New Customer" in bh.data and b"/customers/new" in bh.data
    assert client.get("/set-mode/admin", follow_redirects=True).status_code == 200


def test_13_customer_rate_matrix_and_autofill(client):
    """Verify Customer Rate Matrix, multi-media rate editing, and API auto-fill payload."""
    with erp_app.app.app_context():
        cust = Customer.query.first()
        cid = cust.id
        flex_m = erp_app.MediaMaster.query.filter_by(category="flex", is_active=True).first()
        dig_m = erp_app.MediaMaster.query.filter_by(category="digital", is_active=True).first()
        assert flex_m is not None
        post_data = {"next": "matrix", f"rate_{flex_m.id}": "6.50"}
        if dig_m:
            post_data[f"rate_{dig_m.id}"] = "11.00"
        flex_name = flex_m.name

    # Matrix page renders
    mx1 = client.get("/media-rates/customers")
    assert mx1.status_code == 200 and b"Customer Media Rate Matrix" in mx1.data

    # Customer rate editor renders & saves
    ed = client.get(f"/customers/{cid}/media-rates")
    assert ed.status_code == 200
    sv = client.post(f"/customers/{cid}/media-rates", data=post_data, follow_redirects=True)
    assert sv.status_code == 200
    assert b"6.50" in sv.data

    # API exposes saved rates for billing auto-fill
    api_r = client.get(f"/api/customers/{cid}")
    assert api_r.status_code == 200
    payload = api_r.get_json()
    assert payload["media_rates"].get(flex_name) == 6.5

    # Billing modal AJAX API: GET & live POST update
    get_mr = client.get(f"/api/customers/{cid}/media-rates")
    assert get_mr.status_code == 200 and get_mr.get_json()["success"] is True
    post_mr = client.post(
        f"/api/customers/{cid}/media-rates",
        json={"custom_flex_rate": "8.0", "rates": {flex_name: "7.25"}},
    )
    assert post_mr.status_code == 200
    mr_json = post_mr.get_json()
    assert mr_json["success"] is True and mr_json["media_rates"].get(flex_name) == 7.25

    # Verify Set Rates button exists across Invoice, Quotation & Credit Work pages
    for url in ("/orders/new", "/quotations/new", "/credit-work"):
        assert b"openCustomerRatesModal()" in client.get(url).data

    # Verify realistic cost defaults -> positive margin on Rs.6/sqft Flex + Rs.150 Design (even GST Inclusive)
    # and verify printing_cost_per_sqft=0 is respected (not overridden to 2.5) on GST Book
    with erp_app.app.app_context():
        cust = Customer.query.first()
        prof = erp_app.CompanyProfile.query.first()
        comp_name = prof.company_name
    client.post("/settings", data={
        "company_name": comp_name,
        "printing_cost_per_sqft": "1.0",
        "ink_cost_per_sqft": "0.75",
    }, follow_redirects=True)
    with erp_app.app.app_context():
        b_gst = erp_app.services.get_book_profile("GST")
        assert b_gst["printing_cost_per_sqft"] == 1.0 and b_gst["ink_cost_per_sqft"] == 0.75
    client.get("/switch-company/GST", follow_redirects=True)
    client.post("/orders/new", data={
        "customer_id": cust.id, "company_id": "GST",
        "flex_items_json": json.dumps([{"media_name": "Normal Flex (240 GSM)", "width": 10, "height": 10, "unit": "ft", "quantity": 1, "rate_per_sqft": 6.0, "design_charges": 150.0}]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "discount": "0", "gst_percent": "18", "gst_treatment": "Inclusive", "gst_kind": "CGST-SGST", "advance_paid": "750"
    }, follow_redirects=True)
    with erp_app.app.app_context():
        o_last = Order.query.order_by(Order.id.desc()).first()
        margin = (o_last.taxable_amount or o_last.subtotal) - (o_last.total_cost or 0)
        assert margin > 0, f"Expected positive margin, got {margin} (cost={o_last.total_cost})"
    client.post("/settings", data={
        "company_name": comp_name, "printing_cost_per_sqft": "0", "ink_cost_per_sqft": "0"
    }, follow_redirects=True)
    with erp_app.app.app_context():
        assert erp_app.services.get_book_profile("GST")["printing_cost_per_sqft"] == 0.0
    client.post("/settings", data={
        "company_name": comp_name, "printing_cost_per_sqft": "0", "ink_cost_per_sqft": "0"
    }, follow_redirects=True)
    client.get("/switch-company/CASH", follow_redirects=True)



def test_14_simplified_margin_and_reliable_stock_deduction(client):
    """Verifies supplier stock purchase (no Purchase kwargs crash), zero-cost rate safety, PhysicalRoll FIFO deduction & positive margin."""
    with erp_app.app.app_context():
        sup = Supplier.query.first()
        if not sup:
            sup = Supplier(name="Roll Supplier One", phone="9876543210")
            db.session.add(sup)
            db.session.commit()
        sup_name = sup.name

        roll = StockItem(
            name="Regular Flex 4ft Roll", stock_type="Roll", category="Flex Roll",
            unit="Sq.ft.", opening_qty=0.0, purchase_rate=3.5, min_stock=100.0,
            roll_gap_inches=2.0, is_active=True
        )
        db.session.add(roll)
        db.session.commit()
        roll_id = roll.id

    # 1. Supplier Purchase by Total Bill Subtotal (no crash when Supplier exists, computes exact rate = 3500 / 1000 = 3.50)
    resp_sp = client.post("/stock/purchase/add", data={
        "supplier_name": sup_name,
        "invoice_no": "SUP-101",
        "stock_item_id": str(roll_id),
        "quantity": "1000",
        "rate_mode": "total",
        "total_amount": "3500",
        "gst_rate": "18",
        "notes": "Bulk flex purchase",
    }, follow_redirects=True)
    assert resp_sp.status_code == 200
    assert b"Purchase saved" in resp_sp.data

    # 2. Zero-rate stock-in does not dilute weighted_avg_cost below 3.50
    resp_zero = client.post("/stock/purchase/add", data={
        "supplier_name": "Sample Bonus",
        "invoice_no": "FREE-01",
        "stock_item_id": str(roll_id),
        "quantity": "100",
        "rate_mode": "unit",
        "unit_rate": "0",
        "gst_rate": "0",
    }, follow_redirects=True)
    assert resp_zero.status_code == 200
    with erp_app.app.app_context():
        m = services.get_stock_item_metrics(StockItem.query.get(roll_id))
        assert m["balance"] == pytest.approx(1100.0, abs=0.01)
        assert m["weighted_avg_cost"] == pytest.approx(3.5, abs=0.01)

    # 3. Physical Roll purchase + automatic FIFO PhysicalRoll deduction on custom media order + void restoration
    with erp_app.app.app_context():
        roll2 = StockItem(
            name="Regular Flex Physical Roll", stock_type="Roll", category="Flex Roll",
            unit="Sq.ft.", opening_qty=0.0, purchase_rate=3.5, min_stock=50.0,
            roll_gap_inches=0.0, is_active=True
        )
        db.session.add(roll2)
        db.session.commit()
        roll2_id = roll2.id
        cust = Customer.query.first()
        cust_id = cust.id

    resp_rp = client.post("/stock/roll-purchase/add", data={
        "supplier_name": sup_name,
        "dc_bill_no": "DC-777",
        "roll_rows_json": json.dumps([
            {"stock_item_id": roll2_id, "width_ft": 4, "length_m": 50, "qty_rolls": 1, "rate": 3.5}
        ]),
    }, follow_redirects=True)
    assert resp_rp.status_code == 200

    from models import PhysicalRoll
    with erp_app.app.app_context():
        pr = PhysicalRoll.query.filter_by(stock_item_id=roll2_id).first()
        assert pr is not None and pr.remaining_length_m == pytest.approx(50.0, abs=0.1)
        area_before = services.get_stock_item_metrics(StockItem.query.get(roll2_id))["balance"]

    # Bill 100 sqft @ Rs.6/sqft + Rs.150 Design GST 18% Inclusive with custom media "Regular Print" mapped via stock_item_id
    client.get("/switch-company/GST", follow_redirects=True)
    resp_ord = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "GST",
        "flex_items_json": json.dumps([{
            "media_name": "Regular Print", "stock_item_id": roll2_id,
            "width": 10, "height": 10, "unit": "ft", "quantity": 1,
            "rate_per_sqft": 6.0, "design_charges": 150.0
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "discount": "0", "gst_percent": "18", "gst_treatment": "Inclusive", "gst_kind": "CGST-SGST", "advance_paid": "750"
    }, follow_redirects=True)
    assert resp_ord.status_code == 200

    with erp_app.app.app_context():
        o = Order.query.order_by(Order.id.desc()).first()
        oid = o.id
        margin = (o.taxable_amount or o.subtotal) - (o.total_cost or 0)
        assert o.media_cost == pytest.approx(350.0, abs=0.5)
        assert o.printing_cost == 0.0
        assert margin > 250.0, f"Expected healthy positive margin on Rs.6/sqft + Rs.150 design, got {margin}"
        area_after = services.get_stock_item_metrics(StockItem.query.get(roll2_id))["balance"]
        assert area_after == pytest.approx(area_before - 100.0, abs=0.5)
        pr_after = PhysicalRoll.query.filter_by(stock_item_id=roll2_id).first()
        assert pr_after.remaining_length_m < 50.0

    # Void restores both StockItem balance and PhysicalRoll.remaining_length_m
    client.post(f"/orders/{oid}/cancel", follow_redirects=True)
    with erp_app.app.app_context():
        pr_restored = PhysicalRoll.query.filter_by(stock_item_id=roll2_id).first()
        assert pr_restored.remaining_length_m == pytest.approx(50.0, abs=0.1)
    client.get("/switch-company/CASH", follow_redirects=True)



def test_15_media_search_dashboard_costing_and_alerts(client):
    """Verifies guided Roll entry (width in ft), newest-first Media Master + link + search, gap/ink breakdown & low-stock alerts."""
    # 1. Guided Roll creation with width in Feet -> auto-converts roll_width_m cleanly
    resp_st = client.post("/stock/item/add", data={
        "name": "Flex 200 GSM - 10ft",
        "stock_type": "Roll",
        "category": "Flex 200",
        "unit": "Sq.ft.",
        "roll_width_ft": "10",
        "roll_length_m": "50",
        "opening_qty": "250",
        "purchase_rate": "3.2",
        "min_stock": "200",
        "roll_gap_inches": "2",
        "hsn_sac": "3920",
        "gst_rate": "18",
    }, follow_redirects=True)
    assert resp_st.status_code == 200
    with erp_app.app.app_context():
        st = StockItem.query.filter_by(name="Flex 200 GSM - 10ft").first()
        assert st is not None
        assert st.roll_width_m == pytest.approx(10.0 / 3.28084, abs=0.05)
        st_id = st.id
        cust_id = Customer.query.first().id

    # 2. Add Media Master linked to Roll -> newest item appears at top of /media
    resp_med = client.post("/media/add", data={
        "category": "flex",
        "name": "Flex 200 GSM Print",
        "default_rate": "7.50",
        "unit": "sqft",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "stock_item_id": str(st_id),
    }, follow_redirects=True)
    assert resp_med.status_code == 200
    assert b"Flex 200 GSM Print" in resp_med.data
    assert b"filterMediaCatalog" in resp_med.data

    # 3. Configure Ink + Print overhead in Settings and create bill -> verifies gap_cost, ink_cost, printing_cost & Low Stock Alert
    with erp_app.app.app_context():
        comp_name = erp_app.CompanyProfile.query.first().company_name
    client.post("/settings", data={
        "company_name": comp_name,
        "printing_cost_per_sqft": "0.5",
        "ink_cost_per_sqft": "0.5",
    }, follow_redirects=True)

    # Bill 100 sqft (with 2" gap -> 101.67 deducted from 250 -> 148.33 <= min 200 -> triggers Low Stock Alert!)
    resp_bill = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "CASH",
        "flex_items_json": json.dumps([{
            "media_name": "Flex 200 GSM Print",
            "width": 10, "height": 10, "unit": "ft", "quantity": 1,
            "rate_per_sqft": 7.50, "design_charges": 0
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "discount": "0", "gst_percent": "0", "advance_paid": "750"
    }, follow_redirects=True)
    assert resp_bill.status_code == 200
    assert b"Low Stock Alert" in resp_bill.data
    assert b"Roll Gap / Wastage Cost" in resp_bill.data
    assert b"Ink Cost" in resp_bill.data

    with erp_app.app.app_context():
        o = Order.query.order_by(Order.id.desc()).first()
        assert o.gap_cost > 0
        assert o.ink_cost == pytest.approx(50.0, abs=0.01)
        assert o.printing_cost == pytest.approx(50.0, abs=0.01)
        margin = (o.taxable_amount or o.subtotal) - (o.total_cost or 0)
        assert margin > 300.0

    # 4. Dashboard displays Inventory Usage & Low Stock Reorder strip
    resp_dash = client.get("/dashboard")
    assert resp_dash.status_code == 200
    assert b"Low Stock Reorder Alert" in resp_dash.data
    assert b"Flex 200 GSM - 10ft" in resp_dash.data
    assert b"Recent Bill Stock Deductions" in resp_dash.data

    # Reset overhead back to clean 0 default
    client.post("/settings", data={
        "company_name": comp_name, "printing_cost_per_sqft": "0", "ink_cost_per_sqft": "0"
    }, follow_redirects=True)


def test_16_client_4cat_qty_inventory(client):
    """Verifies client-exact 4-category inventory (Roll, Sheet, Piece, Ink) with Pack QTY (1, 2...), Roll Price, GST & +QTY add."""
    # 1. Roll Stock: Flex 200 GSM, 10 ft x 70 Mtr, QTY=1, Roll Price=6027, GST=18% -> 2,296.59 sq.ft
    r_roll = client.post("/stock/item/add", data={
        "stock_type": "Roll", "name": "Flex 200 GSM (10x70)", "roll_width_ft": "10", "roll_length_m": "70",
        "opening_pack_qty": "1", "unit_price": "6027", "gst_rate": "18", "roll_gap_inches": "2", "min_stock": "300",
        "return_tab": "overview"
    }, follow_redirects=True)
    assert r_roll.status_code == 200
    assert b"2,296.59" in r_roll.data
    assert b"1,084.86" in r_roll.data
    assert b"7,111.86" in r_roll.data

    with erp_app.app.app_context():
        st_roll = StockItem.query.filter_by(name="Flex 200 GSM (10x70)").first()
        assert st_roll is not None
        assert st_roll.opening_qty == pytest.approx(2296.59, abs=0.05)
        assert st_roll.purchase_rate == pytest.approx(2.62, abs=0.02)
        st_roll_id = st_roll.id

    # Quick +1 QTY adds another 1 roll (+2,296.59 sq.ft -> 4,593.18 total)
    r_plus = client.post(f"/stock/item/{st_roll_id}/quick-add-qty", data={"add_qty": "1"}, follow_redirects=True)
    assert r_plus.status_code == 200
    with erp_app.app.app_context():
        bal = services.get_stock_item_metrics(StockItem.query.get(st_roll_id))["balance"]
        assert bal == pytest.approx(4593.18, abs=0.1)

    # 2. Sheet Stock: PVC Foam 5 MM, 8 x 4 ft, QTY=1, Sheet Price=470 -> 32 sq.ft & Cost 554.60
    r_sh = client.post("/stock/item/add", data={
        "stock_type": "Sheet", "name": "PVC Foam 5MM", "specification": "5 MM",
        "sheet_width_ft": "8", "sheet_length_ft": "4", "opening_pack_qty": "1",
        "unit_price": "470", "gst_rate": "18", "min_stock": "1", "return_tab": "overview"
    }, follow_redirects=True)
    assert r_sh.status_code == 200
    assert b"32.00 sq.ft" in r_sh.data
    assert b"554.60" in r_sh.data

    # 3. Ink Stock: Solvant Ink Yellow, 5 Ltr/bottle, QTY=2, Bottle Price=550 -> 10.00 ltr
    r_ink = client.post("/stock/item/add", data={
        "stock_type": "Liquid", "name": "Solvant Ink Yellow", "specification": "Yellow color",
        "pack_size_ltr": "5", "opening_pack_qty": "2", "unit_price": "550", "gst_rate": "18",
        "min_stock": "2", "return_tab": "overview"
    }, follow_redirects=True)
    assert r_ink.status_code == 200
    assert b"10.00 ltr" in r_ink.data


def test_17_smart_roll_fit_waste_and_gst_costing(client):
    """Client scenario: 3ft/4ft/5ft rolls -> 3x3 exact on 3ft (0 waste), 3x4 on 4ft roll deducts 16 sqft (4 sqft extra trim waste) + Purchase GST costing."""
    # Create 3ft, 4ft, 5ft Flex 200 GSM rolls (18% GST purchase)
    rolls = {}
    for w_ft, price in [(3, 1800), (4, 2400), (5, 3000)]:
        name = f"Flex 200GSM {w_ft}ft"
        client.post("/stock/item/add", data={
            "stock_type": "Roll", "name": name, "roll_width_ft": str(w_ft), "roll_length_m": "50",
            "opening_pack_qty": "1", "unit_price": str(price), "gst_rate": "18",
            "roll_gap_inches": "0", "min_stock": "50", "return_tab": "overview"
        }, follow_redirects=True)
        with erp_app.app.app_context():
            rolls[w_ft] = StockItem.query.filter_by(name=name).first().id

    with erp_app.app.app_context():
        cust_id = Customer.query.first().id
        bal3_before = services.get_stock_item_metrics(StockItem.query.get(rolls[3]))["balance"]
        bal4_before = services.get_stock_item_metrics(StockItem.query.get(rolls[4]))["balance"]

    # 1. Exact fit: 3x3 on 3ft roll -> deducts 9.00 sqft (0 waste)
    r1 = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "CASH",
        "flex_items_json": json.dumps([{
            "media_name": "Flex 200GSM 3ft", "stock_item_id": rolls[3],
            "width": 3, "height": 3, "unit": "ft", "quantity": 1, "rate_per_sqft": 12.0, "design_charges": 0
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "discount": "0", "gst_percent": "0", "advance_paid": "108"
    }, follow_redirects=True)
    assert r1.status_code == 200
    with erp_app.app.app_context():
        bal3_after = services.get_stock_item_metrics(StockItem.query.get(rolls[3]))["balance"]
        assert bal3_before - bal3_after == pytest.approx(9.0, abs=0.05)

    # 2. 3x4 print on 4ft roll -> uses 4x4 = 16.00 sqft (12 printed + 4 sqft extra waste) & calculates Purchase GST!
    r2 = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "CASH",
        "flex_items_json": json.dumps([{
            "media_name": "Flex 200GSM 4ft", "stock_item_id": rolls[4],
            "width": 3, "height": 4, "unit": "ft", "quantity": 1, "rate_per_sqft": 12.0, "design_charges": 0
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "discount": "0", "gst_percent": "0", "advance_paid": "144"
    }, follow_redirects=True)
    assert r2.status_code == 200
    assert b"+4.00 waste" in r2.data
    assert b"Roll Gap / Wastage Cost" in r2.data
    assert b"Purchase GST on Material" in r2.data
    with erp_app.app.app_context():
        bal4_after = services.get_stock_item_metrics(StockItem.query.get(rolls[4]))["balance"]
        assert bal4_before - bal4_after == pytest.approx(16.0, abs=0.1)
        o2 = Order.query.order_by(Order.id.desc()).first()
        assert o2.gap_cost > 0
        assert o2.media_gst_cost > 0
        assert (o2.grand_total - (o2.total_cost + o2.media_gst_cost)) > 0


def test_18_pv_media_supplier_invoice_flow(client):
    """Exact supplier Tax Invoice alignment: Meter width (1.02M -> 769 sqf @ 2.75 = 2114.75), per sqf & per Roll mix, CGST/SGST + Round Off + Purchase bill."""
    # 1. Quick add metric roll directly with width_unit='m' and rate per sqf
    r_m = client.post("/stock/item/add", data={
        "stock_type": "Roll", "name": "Uni Sign L3 - 1.02M", "category": "Uni Sign L3",
        "roll_width_ft": "1.02", "roll_width_unit": "m", "roll_length_m": "70",
        "opening_pack_qty": "1", "unit_price": "2.75", "price_per": "sqf",
        "gst_rate": "18", "hsn_sac": "39219026", "min_stock": "200", "return_tab": "overview"
    }, follow_redirects=True)
    assert r_m.status_code == 200
    assert b"769.00" in r_m.data or b"769" in r_m.data
    assert b"2,114.75" in r_m.data

    # 2. Multi-row Supplier Roll Purchase Invoice (exact mix of Mtr sqf rows + per Roll row + CGST/SGST + RoundOff -> Purchase bill)
    with erp_app.app.app_context():
        sup = Supplier.query.first()
        sup_name = sup.name
        pur_before = Purchase.query.count()

    resp_inv = client.post("/stock/roll-purchase/add", data={
        "supplier_name": sup_name,
        "dc_bill_no": "KO/26-27/01603",
        "book_id": "GST",
        "gst_rate": "18",
        "gst_kind": "CGST-SGST",
        "round_off": "-0.23",
        "roll_rows_json": json.dumps([
            {"stock_item_id": 0, "new_item_name": "Uni Sign L3 - 1.30M", "category": "Uni Sign L3", "hsn_sac": "39219026",
             "width_val": 1.30, "width_unit": "m", "length_m": 70, "qty_rolls": 1, "rate": 2.75, "rate_per": "sqf"},
            {"stock_item_id": 0, "new_item_name": "Uni Sign L5-BB - 2.54M", "category": "Uni Sign L5-BB", "hsn_sac": "39219026",
             "width_val": 2.54, "width_unit": "m", "length_m": 63, "qty_rolls": 1, "rate": 6030.0, "rate_per": "roll"},
        ]),
    }, follow_redirects=True)
    assert resp_inv.status_code == 200
    with erp_app.app.app_context():
        st130 = StockItem.query.filter_by(name="Uni Sign L3 - 1.30M").first()
        st254 = StockItem.query.filter_by(name="Uni Sign L5-BB - 2.54M").first()
        assert st130 is not None and st254 is not None
        assert services.get_stock_item_metrics(st130)["balance"] == pytest.approx(980.0, abs=0.5)
        assert Purchase.query.count() == pur_before + 1
        p = Purchase.query.order_by(Purchase.id.desc()).first()
        assert p.bill_ref == "KO/26-27/01603"
        assert p.subtotal == pytest.approx(2695.0 + 6030.0, abs=0.05)
        assert p.gst_amount == pytest.approx((2695.0 + 6030.0) * 0.18, abs=0.1)

    # 3. Safety guard: legacy flex5001-like input (opening_qty=1, purchase_rate=6000 with roll dimensions) auto-converts cleanly instead of exploding to 1.37 Cr!
    r_guard = client.post("/stock/item/add", data={
        "stock_type": "Roll", "name": "flex5001-guard", "roll_width_m": "3.05", "roll_length_m": "70",
        "opening_qty": "1", "purchase_rate": "6000", "gst_rate": "18", "return_tab": "overview"
    }, follow_redirects=True)
    assert r_guard.status_code == 200
    assert b"13,793,280" not in r_guard.data
    with erp_app.app.app_context():
        fg = StockItem.query.filter_by(name="flex5001-guard").first()
        assert fg is not None
        assert fg.purchase_rate == pytest.approx(2.61, abs=0.05)
        assert fg.opening_qty == pytest.approx(2298.88, abs=5.0)
        assert fg.unit_price == pytest.approx(6000.0, abs=0.1)


def test_19_stock_edit_qty_reconcile_and_media_categories(client):
    """Verify Edit on Stock QTY (with prior IN txns) reconciles exact balance cleanly, Sheet shows /Sheet incl. GST, and MediaMaster groups strictly Category-wise."""
    # 1. Create Flex 340 GSM (3ft x 50Mtr, QTY=1, Roll Price=2691.50 -> 492.13 sq.ft)
    r_add = client.post("/stock/item/add", data={
        "from_quick_entry": "1",
        "stock_type": "Roll",
        "name": "Flex 340 GSM Test",
        "roll_width_ft": "3",
        "roll_length_m": "50",
        "opening_pack_qty": "1",
        "unit_price": "2691.50",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "roll_gap_inches": "4",
        "min_stock": "1",
        "return_tab": "overview",
    }, follow_redirects=True)
    assert r_add.status_code == 200
    assert b"492.13" in r_add.data

    with erp_app.app.app_context():
        st = StockItem.query.filter_by(name="Flex 340 GSM Test").first()
        assert st is not None
        st_id = st.id
        m1 = services.get_stock_item_metrics(st)
        assert m1["balance"] == pytest.approx(492.13, abs=0.05)

    # 2. Add +1 QTY -> balance doubles to 984.26 (QTY=2)
    client.post(f"/stock/item/{st_id}/quick-add-qty", data={"add_qty": "1"}, follow_redirects=True)
    with erp_app.app.app_context():
        st = StockItem.query.get(st_id)
        m2 = services.get_stock_item_metrics(st)
        assert m2["balance"] == pytest.approx(984.26, abs=0.1)

    # 3. Edit item back to QTY=1 -> balance MUST reconcile down cleanly to 492.13 (QTY=1)!
    r_edit = client.post("/stock/item/add", data={
        "edit_item_id": str(st_id),
        "from_quick_entry": "1",
        "stock_type": "Roll",
        "name": "Flex 340 GSM Test",
        "roll_width_ft": "3",
        "roll_length_m": "50",
        "opening_pack_qty": "1",
        "unit_price": "2691.50",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "roll_gap_inches": "4",
        "min_stock": "1",
        "return_tab": "overview",
    }, follow_redirects=True)
    assert r_edit.status_code == 200
    with erp_app.app.app_context():
        st = StockItem.query.get(st_id)
        m3 = services.get_stock_item_metrics(st)
        assert m3["balance"] == pytest.approx(492.13, abs=0.05)
        assert m3["weighted_avg_cost"] == pytest.approx(5.47, abs=0.05)
    html_stock = r_edit.data.decode("utf-8")
    assert '"qty_disp": 1.0' in html_stock or '"qty_disp":1.0' in html_stock
    # Verify Sheet item shows /Sheet incl. GST (not misleading /sqft incl. GST)
    assert "/Sheet incl. GST" in html_stock

    # 4. Verify Media & Rate Master groups strictly Category-wise and Customer Rate Matrix/Editor shows Categories
    r_med = client.get("/media?category=all")
    assert r_med.status_code == 200
    med_html = r_med.data.decode("utf-8")
    assert "1. Flex &amp; Banner (Sq.Ft)" in med_html
    assert "syncMediaCategoryUI()" in med_html
    pos_flex = med_html.find("1. Flex &amp; Banner (Sq.Ft)")
    pos_dig = med_html.find("2. Digital Print Sheet")
    pos_off = med_html.find("3. Offset Item")
    assert pos_flex != -1 and (pos_dig == -1 or pos_flex < pos_dig) and (pos_off == -1 or pos_dig < pos_off)

    with erp_app.app.app_context():
        cust_id = Customer.query.first().id
    r_cm = client.get(f"/customers/{cust_id}/media-rates")
    assert r_cm.status_code == 200 and b"1. Flex &amp; Banner (Sq.Ft)" in r_cm.data


def test_20_auto_resolve_unlinked_order_media_cost(client):
    """Simulate VD-G/2026/0006 scenario: unlinked Flex order auto-resolves matching roll & computes real Media Cost + Net Profit."""
    with erp_app.app.app_context():
        cust_id = Customer.query.first().id
        prof = erp_app.CompanyProfile.query.first()
        comp_name = prof.company_name
        # Create roll named 'HRD Prium 340 GSM' (no 'flex' word in name) -> 3ft roll @ Rs.5.47/sqft
        st = StockItem(
            name="HRD Prium 340 GSM", stock_type="Roll", category="Flex Roll",
            unit="Sq.ft.", roll_width_m=round(3.0 / 3.28084, 4), roll_length_m=50.0,
            opening_pack_qty=1.0, opening_qty=492.13, unit_price=2691.50, purchase_rate=5.47,
            min_stock=50.0, roll_gap_inches=4.0, gst_rate=18.0, is_active=True,
        )
        db.session.add(st)
        # Ensure an unlinked order (costing_complete=False, media_cost=0, stock_item_id=None) auto-heals on view_order
        o_stale = Order(
            job_number="VD-G/2026/9996", company_id="GST", document_type="GST Tax Invoice",
            customer_id=cust_id, subtotal=362.0, discount=10.0, taxable_amount=298.31,
            gst_percent=18.0, gst_treatment="Inclusive", gst_kind="CGST-SGST",
            cgst=26.85, sgst=26.84, gst_amount=53.69, grand_total=352.0,
            advance_paid=150.0, balance_amount=202.0, payment_status="PARTIALLY_PAID",
            media_cost=0.0, ink_cost=18.0, printing_cost=18.0, total_cost=36.0, costing_complete=False,
        )
        db.session.add(o_stale)
        db.session.flush()
        from models import FlexOrderItem
        db.session.add(FlexOrderItem(
            order_id=o_stale.id, stock_item_id=None, media_name="HRD Prium Print",
            width=3.0, height=2.0, unit="ft", quantity=1, total_sqft=6.0, rate_per_sqft=7.0,
            base_amount=42.0, design_charges=100.0, total_amount=142.0,
        ))
        db.session.add(FlexOrderItem(
            order_id=o_stale.id, stock_item_id=None, media_name="HRD Prium Print",
            width=3.0, height=4.0, unit="ft", quantity=1, total_sqft=12.0, rate_per_sqft=10.0,
            base_amount=120.0, design_charges=100.0, total_amount=220.0,
        ))
        db.session.commit()
        oid = o_stale.id

    client.post("/settings", data={
        "company_name": comp_name, "printing_cost_per_sqft": "1.0", "ink_cost_per_sqft": "1.0"
    }, follow_redirects=True)

    rv = client.get(f"/orders/{oid}")
    assert rv.status_code == 200
    html = rv.data.decode("utf-8")
    assert "Stock not linked for one or more items" not in html
    assert "HRD Prium 340 GSM" in html

    with erp_app.app.app_context():
        o_fixed = Order.query.get(oid)
        assert o_fixed.costing_complete is True
        assert o_fixed.media_cost > 90.0
        assert o_fixed.gap_cost > 0.0
        assert o_fixed.total_cost > 125.0

    client.post("/settings", data={
        "company_name": comp_name, "printing_cost_per_sqft": "0", "ink_cost_per_sqft": "0"
    }, follow_redirects=True)


def test_21_hr_attendance_leave_details_and_all_reports(client):
    """Verify HR detailed Attendance & Leave Records register, sidebar Reports link, and all 7 Business Reports on /reports."""
    # 1. HR Attendance & Leave with note
    r_emp = client.post("/hr/employee/add", data={
        "name": "Sagar Operator", "role": "Flex Printer", "phone": "9888877777", "monthly_salary": "15000"
    }, follow_redirects=True)
    assert r_emp.status_code == 200
    from datetime import date
    from models import Employee
    with erp_app.app.app_context():
        emp = Employee.query.filter_by(name="Sagar Operator").first()
        assert emp is not None
        emp_id = emp.id

    today_str = date.today().strftime("%Y-%m-%d")
    r_att = client.post("/hr/attendance/save", data={
        "att_date": today_str,
        f"att_{emp_id}": "LEAVE",
        f"note_{emp_id}": "Festival leave approved",
    }, follow_redirects=True)
    assert r_att.status_code == 200
    hr_html = r_att.data.decode("utf-8")
    assert "Attendance &amp; Leave Detailed Records" in hr_html
    assert "Festival leave approved" in hr_html
    assert "L:1" in hr_html

    # 2. Left sidebar has prominent Reports link + /reports has all 7 reports & GST
    r_dash = client.get("/dashboard")
    assert r_dash.status_code == 200 and b"Reports (All &amp; P&amp;L)" in r_dash.data

    r_rep = client.get("/reports?book=ALL")
    assert r_rep.status_code == 200
    rep_html = r_rep.data.decode("utf-8")
    for expected in (
        "Bill-by-Bill Costing &amp; Net Profit Statement",
        "Selling / Sales Report",
        "Purchase Report",
        "Payment Collection Report",
        "Expenses Report",
        "Media-Wise Printing &amp; Sales Report",
        "Pending Bill Report",
        "GST Sales Register",
    ):
        assert expected in rep_html, f"Missing report section: {expected}"


def test_22_brand_banner_on_invoice_and_quotation(client):
    """Verify bundled Vrishali Digital header/footer banners appear on print Invoices, Quotations, Settings & PDFs."""
    # 1. Brand asset endpoints serve images cleanly
    rh = client.get("/brand-asset/header")
    rf = client.get("/brand-asset/footer")
    assert rh.status_code == 200 and len(rh.data) > 5000
    assert rf.status_code == 200 and len(rf.data) > 5000

    with erp_app.app.app_context():
        ord_obj = Order.query.order_by(Order.id.desc()).first()
        qt_obj = Quotation.query.order_by(Quotation.id.desc()).first()
        comp_name = erp_app.CompanyProfile.query.first().company_name
        assert ord_obj is not None and qt_obj is not None
        oid, qid = ord_obj.id, qt_obj.id

    # 2. Invoice & Quotation print pages contain header & footer brand assets + address + stacked Size/SqFt + Terms
    with erp_app.app.app_context():
        q_row = Quotation.query.get(qid)
        if q_row and q_row.customer:
            q_row.customer.address = "MIDC Industrial Area, Kolhapur"
            db.session.commit()

    r_inv = client.get(f"/orders/{oid}/invoice")
    assert r_inv.status_code == 200 and b"/brand-asset/header" in r_inv.data and b"/brand-asset/footer" in r_inv.data
    r_qt = client.get(f"/quotations/{qid}/print")
    qt_html = r_qt.data.decode("utf-8")
    assert r_qt.status_code == 200 and "/brand-asset/header" in qt_html and "/brand-asset/footer" in qt_html
    assert "MIDC Industrial Area, Kolhapur" in qt_html
    assert "Terms &amp; Conditions:" in qt_html
    assert "sq.ft</span>" in qt_html

    # 3. Order & Quotation PDFs build cleanly with embedded images
    p_inv = client.get(f"/orders/{oid}/pdf")
    p_qt = client.get(f"/quotations/{qid}/pdf")
    assert p_inv.status_code == 200 and p_inv.data.startswith(b"%PDF") and len(p_inv.data) > 10000
    assert p_qt.status_code == 200 and p_qt.data.startswith(b"%PDF") and len(p_qt.data) > 10000

    # 4. Settings toggle disables and re-enables cleanly
    client.post("/settings", data={"company_name": comp_name, "has_brand_toggle": "1"}, follow_redirects=True)
    r_off = client.get(f"/orders/{oid}/invoice")
    assert b"/brand-asset/header" not in r_off.data
    client.post("/settings", data={"company_name": comp_name, "has_brand_toggle": "1", "show_brand_banner": "on"}, follow_redirects=True)
    r_on = client.get(f"/orders/{oid}/invoice")
    assert b"/brand-asset/header" in r_on.data


def test_23_gst_round_off_and_single_date(client):
    """Verify exact screenshot case: Subtotal 2430 + 18% GST = 2867.40 with Auto Round Off -0.40 -> Rs.2,867.00 & single Date (no Due Date) on GST Tax Invoice."""
    from calculations import calc_order_totals
    tot = calc_order_totals(2430.0, discount=0, gst_percent=18, company_id="GST", gst_treatment="Exclusive", auto_round_off=True)
    assert tot["gst_amount"] == 437.40
    assert tot["round_off"] == -0.40
    assert tot["grand_total"] == 2867.00

    with erp_app.app.app_context():
        cust_id = Customer.query.first().id

    client.get("/switch-company/GST", follow_redirects=True)
    resp = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "GST",
        "order_date": "2026-04-05",
        "due_date": "",
        "flex_items_json": json.dumps([
            {"media_name": "Normal Flex Print", "width": 10, "height": 15, "unit": "ft", "quantity": 2, "rate_per_sqft": 5.0},
            {"media_name": "Normal Flex Print", "width": 3, "height": 18, "unit": "ft", "quantity": 2, "rate_per_sqft": 5.0},
            {"media_name": "Normal Flex Print", "width": 3, "height": 16, "unit": "ft", "quantity": 1, "rate_per_sqft": 5.0},
        ]),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": json.dumps([{"item_name": "Pasting tub", "quantity": 5, "rate_per_unit": 30.0, "total_amount": 150.0}]),
        "discount": "0",
        "gst_percent": "18",
        "gst_treatment": "Exclusive",
        "gst_kind": "CGST-SGST",
        "auto_round_off": "1",
        "round_off": "-0.40",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert resp.status_code == 200
    view_html = resp.data.decode("utf-8")
    assert "2,867.00" in view_html
    assert "Round Off:" in view_html and "-0.40" in view_html
    assert "Due Date:" not in view_html

    with erp_app.app.app_context():
        o = Order.query.order_by(Order.id.desc()).first()
        assert o.grand_total == pytest.approx(2867.00, abs=0.01)
        assert o.round_off == pytest.approx(-0.40, abs=0.01)
        assert o.due_date is None
        oid = o.id

    inv_html = client.get(f"/orders/{oid}/invoice").data.decode("utf-8")
    assert "05-Apr-2026" in inv_html
    assert "Due: <strong>" not in inv_html
    assert "2,867.00" in inv_html and "Round Off:" in inv_html
    client.get("/switch-company/CASH", follow_redirects=True)



def test_24_combo_media_recipe_costing_and_deduction(client):
    """Verify Option 2 Combo Media Recipe: Roll + Foam Sheet + Lamination auto-costing, multi-stock deduction & void reversal."""
    from models import MediaMaster, MediaRecipeItem, StockItem, StockTransaction
    import services

    with erp_app.app.app_context():
        st_vinyl = StockItem(
            company_id="CASH", name="Combo Eco Vinyl 4ft", stock_type="Roll", category="Vinyl Roll",
            unit="Sq.ft.", roll_width_m=4.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=500.0, purchase_rate=15.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        st_foam = StockItem(
            company_id="CASH", name="Combo 5MM Foam Sheet", stock_type="Sheet", category="Sheet",
            unit="Sheet", sheet_width_ft=8.0, sheet_length_ft=4.0,
            opening_qty=10.0, purchase_rate=480.0, gst_rate=18.0, min_stock=2.0, is_active=True
        )
        st_lam = StockItem(
            company_id="CASH", name="Combo Gloss Lamination 4ft", stock_type="Roll", category="Lamination",
            unit="Sq.ft.", roll_width_m=4.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=500.0, purchase_rate=5.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        db.session.add_all([st_vinyl, st_foam, st_lam])
        db.session.commit()
        v_id, f_id, l_id = st_vinyl.id, st_foam.id, st_lam.id
        cust_id = Customer.query.first().id

    # Save combo recipe product via /media/add
    resp_med = client.post("/media/add", data={
        "category": "flex",
        "name": "Eco Solvent + 5 MM Foam Sheet + Gloss Lamination",
        "default_rate": "90.00",
        "unit": "sqft",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "stock_item_id": str(v_id),
        "primary_basis": "per_sqft",
        "primary_qty": "1",
        "primary_waste": "0",
        "primary_role": "Base Print Vinyl",
        "recipe_stock_id[]": [str(f_id), str(l_id)],
        "recipe_role[]": ["Foam Board", "Lamination"],
        "recipe_basis[]": ["per_sqft", "per_sqft"],
        "recipe_qty[]": ["1", "1"],
        "recipe_waste[]": ["0", "0"],
    }, follow_redirects=True)
    assert resp_med.status_code == 200
    med_html = resp_med.data.decode("utf-8")
    assert "Combo Kit (3)" in med_html
    assert "35.00" in med_html  # 15 (vinyl) + 15 (480/32 foam) + 5 (lam)
    assert "55.00" in med_html  # Margin 90 - 35 = 55

    # Create order with 4x4 Qty 2 = 32 sq.ft (exact 1 Foam Sheet + 32 Vinyl + 32 Gloss Lam)
    client.get("/switch-company/GST", follow_redirects=True)
    resp_ord = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "GST",
        "order_date": "2026-12-16",
        "due_date": "",
        "flex_items_json": json.dumps([{
            "media_name": "Eco Solvent + 5 MM Foam Sheet + Gloss Lamination",
            "width": 4, "height": 4, "unit": "ft", "quantity": 2, "rate_per_sqft": 90.0
        }]),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": "[]",
        "discount": "0",
        "gst_percent": "18",
        "gst_treatment": "Exclusive",
        "gst_kind": "CGST-SGST",
        "auto_round_off": "1",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert resp_ord.status_code == 200
    view_html = resp_ord.data.decode("utf-8")
    assert "Combo Kit (3)" in view_html
    assert "Combo 5MM Foam Sheet" in view_html
    assert "Combo Gloss Lamination 4ft" in view_html

    with erp_app.app.app_context():
        o = Order.query.order_by(Order.id.desc()).first()
        # Cost = 32*15 (480) + 1*480 (480) + 32*5 (160) = 1120.00
        assert o.media_cost == pytest.approx(1120.00, abs=1.0)
        assert o.costing_complete is True
        txns = StockTransaction.query.filter_by(ref_id=o.id, source="ORDER_AUTO").all()
        assert len(txns) == 3
        assert services.get_stock_item_metrics(db.session.get(StockItem, v_id))["balance"] == pytest.approx(468.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, f_id))["balance"] == pytest.approx(9.0, abs=0.05)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l_id))["balance"] == pytest.approx(468.0, abs=0.1)
        oid = o.id

    # Void order must restore ALL 3 stock balances cleanly
    client.post(f"/orders/{oid}/cancel", follow_redirects=True)
    with erp_app.app.app_context():
        assert services.get_stock_item_metrics(db.session.get(StockItem, v_id))["balance"] == pytest.approx(500.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, f_id))["balance"] == pytest.approx(10.0, abs=0.05)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l_id))["balance"] == pytest.approx(500.0, abs=0.1)
    client.get("/switch-company/CASH", follow_redirects=True)



def test_25_hr_employee_advance_and_salary_settlement(client):
    """Verify recording mid-month Employee Advances, FIFO partial/full recovery in Salary Payout, and deleting unrecovered advance."""
    from models import Employee, EmployeeAdvance, SalaryPayout

    assert client.post("/hr/employee/add", data={
        "name": "Kiran Patil", "role": "Machine Operator", "monthly_salary": "12000"
    }, follow_redirects=True).status_code == 200

    with erp_app.app.app_context():
        emp = Employee.query.filter_by(name="Kiran Patil").first()
        emp_id = emp.id

    # 1. Record two advances: Rs.2000 + Rs.1500 = Rs.3500 total pending
    r1 = client.post("/hr/advance/add", data={
        "employee_id": emp_id, "advance_date": "2026-12-05", "amount": "2000",
        "payment_mode": "Cash", "notes": "Home uchal"
    }, follow_redirects=True)
    assert r1.status_code == 200
    assert "Advance of Rs.2,000.00 recorded" in r1.data.decode("utf-8")

    r2 = client.post("/hr/advance/add", data={
        "employee_id": emp_id, "advance_date": "2026-12-10", "amount": "1500",
        "payment_mode": "UPI", "reference_no": "UTR998", "notes": "Bike repair"
    }, follow_redirects=True)
    assert r2.status_code == 200

    # Also add a temporary advance Rs.500 and delete it (unrecovered delete must work)
    client.post("/hr/advance/add", data={
        "employee_id": emp_id, "advance_date": "2026-12-11", "amount": "500", "notes": "Mistake entry"
    }, follow_redirects=True)
    with erp_app.app.app_context():
        tmp_adv = EmployeeAdvance.query.filter_by(employee_id=emp_id, notes="Mistake entry").first()
        tmp_id = tmp_adv.id
    r_del = client.post(f"/hr/advance/{tmp_id}/delete", follow_redirects=True)
    assert r_del.status_code == 200

    # 2. Generate Salary Payout adjusting Rs.2500 out of Rs.3500 pending FIFO:
    # Oldest advance (2000) -> SETTLED; second advance (1500) -> PARTIAL (500 recovered, 1000 pending)
    r_sal = client.post("/hr/salary/generate", data={
        "employee_id": emp_id,
        "month_year": "2026-12",
        "present_days": "30",
        "half_days": "0",
        "bonus": "500",
        "advance_adjusted": "2500",
        "deduction": "0",
        "payment_mode": "Cash",
    }, follow_redirects=True)
    assert r_sal.status_code == 200
    sal_html = r_sal.data.decode("utf-8")
    # Net = 12000 + 500 - 2500 = 10000
    assert "10,000.00" in sal_html
    assert "Pending Staff Advances: ₹1,000.00" in sal_html

    with erp_app.app.app_context():
        advs = EmployeeAdvance.query.filter_by(employee_id=emp_id).order_by(EmployeeAdvance.advance_date.asc()).all()
        assert len(advs) == 2
        assert advs[0].status == "SETTLED" and advs[0].recovered_amount == pytest.approx(2000.0)
        assert advs[1].status == "PARTIAL" and advs[1].recovered_amount == pytest.approx(500.0)
        sp = SalaryPayout.query.filter_by(employee_id=emp_id).order_by(SalaryPayout.id.desc()).first()
        assert sp.advance_adjusted == pytest.approx(2500.0)
        assert sp.deduction == pytest.approx(2500.0)
        assert sp.net_payable == pytest.approx(10000.0)


def test_26_light_print_and_other_size_net_price(client):
    """Verify ink-saving light print templates, 3x2 Other item size+design-discount=150 calculation, and net_only PDF mode."""
    with erp_app.app.app_context():
        cust_id = Customer.query.first().id

    # Create order with Other item: 3 x 2 ft, Rate 10, Design 100, Discount 10 => Total 150.00
    resp = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "CASH",
        "flex_items_json": "[]",
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": json.dumps([{
            "item_name": "Custom Flex Board",
            "job_name": "Shop Board",
            "width": 3, "height": 2, "unit": "ft", "quantity": 1,
            "rate_per_unit": 10, "design_charges": 100, "discount": 10
        }]),
        "discount": "0",
        "gst_percent": "0",
        "auto_round_off": "0",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert resp.status_code == 200
    with erp_app.app.app_context():
        o = Order.query.order_by(Order.id.desc()).first()
        assert o.other_total == pytest.approx(150.0)
        assert o.grand_total == pytest.approx(150.0)
        oid = o.id

    inv_html = client.get(f"/orders/{oid}/invoice").data.decode("utf-8")
    assert "3 × 2 ft" in inv_html
    assert "150.00" in inv_html
    assert "bg-slate-900" not in inv_html  # light ink-saving invoice header/badge
    assert "Hide Rate / Design (Size + Price Only)" in inv_html

    pdf_std = client.get(f"/orders/{oid}/pdf").data
    pdf_net = client.get(f"/orders/{oid}/pdf?net_only=1").data
    assert pdf_std[:4] == b"%PDF" and pdf_net[:4] == b"%PDF"


def test_27_dashboard_today_vs_month_expense_and_edit(client):
    """Verify Dashboard Today Expense only sums today's expense_date (while Month Expense sums MTD) and editing expense date updates both cleanly."""
    from datetime import date, timedelta
    today = date.today()
    prev_day = today - timedelta(days=3) if today.day > 3 else today
    client.get("/switch-company/GST", follow_redirects=True)
    client.post("/expenses/add", data={"expense_date": today.strftime("%Y-%m-%d"), "amount": "500", "category": "Tea", "description": "Today Tea"}, follow_redirects=True)
    client.post("/expenses/add", data={"expense_date": prev_day.strftime("%Y-%m-%d"), "amount": "3520", "category": "Rent", "description": "Backdated Rent"}, follow_redirects=True)

    dash_html = client.get("/dashboard").data.decode("utf-8")
    if prev_day != today:
        assert "500.00" in dash_html
        assert "Today Expense (" in dash_html
        assert "1 entries" in dash_html
        assert "4,020.00" in dash_html  # Month total
    client.get("/switch-company/CASH", follow_redirects=True)



def test_28_unified_purchase_page_auto_creates_stock(client):
    """Verify separated Suppliers (/suppliers), dedicated Purchase+Stock (/purchases), and auto Live Stock (/stock) without double entry."""
    client.get("/switch-company/GST", follow_redirects=True)

    # 1. Separated pages render cleanly
    r_sup = client.get("/suppliers")
    assert r_sup.status_code == 200
    assert b"Add New Supplier" in r_sup.data
    assert b"New Purchase Entry" not in r_sup.data  # Removed crammed purchase form from Suppliers page

    r_pur = client.get("/purchases")
    assert r_pur.status_code == 200
    assert b"Purchase Entry &amp; Stock-IN" in r_pur.data
    assert b"Roll Size" in r_pur.data

    # 2. Add supplier and record 1 multi-item purchase (new Roll + new Sheet) without pre-creating stock items
    client.post("/suppliers/add", data={"name": "Unified Media Depot", "phone": "9988776655", "state": "Maharashtra"}, follow_redirects=True)
    with erp_app.app.app_context():
        sup_id = Supplier.query.filter_by(name="Unified Media Depot").first().id

    pur_items = json.dumps([
        {
            "stock_item_id": 0,
            "name": "Apex Gloss Roll 1.30M",
            "stock_type": "Roll",
            "category": "Flex Roll",
            "roll_width_ft": 1.30,
            "roll_width_unit": "m",
            "roll_length_m": 70,
            "roll_gap_inches": 2,
            "qty": 2,
            "unit_price": 3000,
            "price_per": "roll",
            "gst_rate": 18,
            "hsn_sac": "39219026",
            "min_stock": 200,
        },
        {
            "stock_item_id": 0,
            "name": "Sunboard 5mm Auto",
            "stock_type": "Sheet",
            "category": "Sheet Stock",
            "sheet_width_ft": 8,
            "sheet_length_ft": 4,
            "thickness_mm": 5,
            "qty": 10,
            "unit_price": 250,
            "gst_rate": 18,
            "hsn_sac": "3920",
            "min_stock": 5,
        },
    ])
    resp = client.post("/purchases/save-with-stock", data={
        "supplier_id": sup_id,
        "book_id": "GST",
        "bill_ref": "UMD-901",
        "gst_kind": "CGST-SGST",
        "paid_amount": "2000",
        "purchase_items_json": pur_items,
    }, follow_redirects=True)
    assert resp.status_code == 200

    with erp_app.app.app_context():
        from models import Purchase, PhysicalRoll
        pur = Purchase.query.filter_by(bill_ref="UMD-901").first()
        assert pur is not None
        # Roll: 2 * 3000 = 6000; Sheet: 10 * 250 = 2500 -> Subtotal = 8500, GST 18% = 1530, Grand = 10030
        assert pur.subtotal == pytest.approx(8500.0)
        assert pur.gst_amount == pytest.approx(1530.0)
        assert pur.grand_total == pytest.approx(10030.0)
        assert pur.due_amount == pytest.approx(8030.0)

        st_roll = StockItem.query.filter_by(name="Apex Gloss Roll 1.30M").first()
        assert st_roll is not None
        one_roll = round(1.30 * 70 * 10.76391)  # 980 sqft
        assert services.get_stock_item_metrics(st_roll)["balance"] == pytest.approx(one_roll * 2)
        assert PhysicalRoll.query.filter_by(stock_item_id=st_roll.id).count() == 2

        st_sheet = StockItem.query.filter_by(name="Sunboard 5mm Auto").first()
        assert st_sheet is not None
        assert services.get_stock_item_metrics(st_sheet)["balance"] == pytest.approx(10.0)
        assert services.get_stock_item_metrics(st_sheet)["available_sqft"] == pytest.approx(320.0)

    r_stk = client.get("/stock")
    assert r_stk.status_code == 200
    assert b"Apex Gloss Roll 1.30M" in r_stk.data
    assert b"Sunboard 5mm Auto" in r_stk.data
    client.get("/switch-company/CASH", follow_redirects=True)



def test_29_combo_product_ink_types_and_print_modes(client):
    """Verify different Ink types (cheap vs expensive in ml), 4-part Combo deduction, exact ink_cost & B&W print vs colorful PDF."""
    from models import StockItem, Order, Customer
    import services

    with erp_app.app.app_context():
        ink_cheap = StockItem(
            company_id="CASH", name="Solvent Ink Economy", stock_type="Liquid", category="Ink Stock",
            unit="Litre", pack_size_ltr=5.0, opening_qty=10.0, purchase_rate=800.0, gst_rate=18.0, min_stock=2.0, is_active=True
        )
        ink_uv = StockItem(
            company_id="CASH", name="UV Premium Ink", stock_type="Liquid", category="Ink Stock",
            unit="Litre", pack_size_ltr=5.0, opening_qty=10.0, purchase_rate=2500.0, gst_rate=18.0, min_stock=2.0, is_active=True
        )
        vinyl = StockItem(
            company_id="CASH", name="UV Vinyl Roll 5ft", stock_type="Roll", category="Vinyl Roll",
            unit="Sq.ft.", roll_width_m=5.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=500.0, purchase_rate=18.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        lam = StockItem(
            company_id="CASH", name="Matte Lamination 5ft", stock_type="Roll", category="Lamination",
            unit="Sq.ft.", roll_width_m=5.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=500.0, purchase_rate=6.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        db.session.add_all([ink_cheap, ink_uv, vinyl, lam])
        db.session.commit()
        cheap_id, uv_id, v_id, l_id = ink_cheap.id, ink_uv.id, vinyl.id, lam.id
        cust_id = Customer.query.first().id

    # Create product using 10 ml/sqft UV Premium Ink (₹2500/Ltr = ₹2.50/ml => ₹25/sqft Ink) + Vinyl ₹18 + Lam ₹6 = ₹49 cost vs ₹120 rate
    resp_med = client.post("/media/add", data={
        "category": "flex",
        "name": "UV Vinyl + Matte Lam Display",
        "default_rate": "120.00",
        "unit": "sqft",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "stock_item_id": str(v_id),
        "primary_basis": "per_sqft",
        "primary_qty": "1",
        "primary_waste": "0",
        "recipe_stock_id[]": [str(l_id)],
        "recipe_role[]": ["Lamination"],
        "recipe_basis[]": ["per_sqft"],
        "recipe_qty[]": ["1"],
        "recipe_waste[]": ["0"],
        "ink_stock_id[]": [str(uv_id)],
        "ink_basis[]": ["per_sqft"],
        "ink_qty[]": ["10"],
        "ink_unit[]": ["ml"],
        "ink_waste[]": ["0"],
    }, follow_redirects=True)
    assert resp_med.status_code == 200
    m_html = resp_med.data.decode("utf-8")
    assert "UV Premium Ink" in m_html
    assert "10ml" in m_html
    assert "25.00" in m_html  # Ink cost/sqft
    assert "49.00" in m_html  # Material 24 + Ink 25 = 49
    assert "71.00" in m_html  # Margin 120 - 49 = 71

    # Bill 10 x 5 ft = 50 sq.ft -> should deduct 50 Vinyl, 50 Lam, 0.50 Ltr (500 ml) UV Ink & leave Solvent Ink at 10.0 Ltr
    client.get("/switch-company/GST", follow_redirects=True)
    r_ord = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "GST",
        "order_date": "2026-12-21",
        "flex_items_json": json.dumps([{
            "media_name": "UV Vinyl + Matte Lam Display",
            "width": 10, "height": 5, "unit": "ft", "quantity": 1, "rate_per_sqft": 120.0
        }]),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": "[]",
        "gst_percent": "18",
        "gst_treatment": "Exclusive",
        "gst_kind": "CGST-SGST",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert r_ord.status_code == 200

    with erp_app.app.app_context():
        ord_uv = Order.query.order_by(Order.id.desc()).first()
        assert ord_uv is not None
        assert ord_uv.media_cost == pytest.approx(50 * 24.0, abs=0.01)  # 50*(18+6) = 1200
        assert ord_uv.ink_cost == pytest.approx(50 * 25.0, abs=0.01)    # 50*25 = 1250
        assert services.get_stock_item_metrics(db.session.get(StockItem, uv_id))["balance"] == pytest.approx(9.5, abs=0.001)
        assert services.get_stock_item_metrics(db.session.get(StockItem, cheap_id))["balance"] == pytest.approx(10.0, abs=0.001)
        oid = ord_uv.id

    # Print HTML strips color/banners on @media print while PDF builds cleanly
    inv_html = client.get(f"/orders/{oid}/invoice").data.decode("utf-8")
    assert "no-print-banner" in inv_html and "print-plain-header" in inv_html
    inv_pdf = client.get(f"/orders/{oid}/pdf")
    assert inv_pdf.status_code == 200 and inv_pdf.data.startswith(b"%PDF")
    client.get("/switch-company/CASH", follow_redirects=True)



def test_30_excel_per_layer_costing_and_multi_roll_autofit(client):
    """Verify Excel-style per-layer Media + Print/Pasting + Ink costing AND silent best-fit multi-roll auto-selection on billing."""
    from models import StockItem, Order, Customer, StockTransaction
    import services

    with erp_app.app.app_context():
        # Eco 3ft roll (0 stock — empty!), Eco 4ft roll (has stock @ Rs.7/sqft), Lam 3ft roll (@ Rs.5/sqft), 8x4 Foam Sheet (10 sheets @ Rs.640 = Rs.20/sqft)
        eco_3ft = StockItem(
            company_id="CASH", name="Eco Roll 3ft Empty", stock_type="Roll", category="Eco Roll",
            unit="Sq.ft.", roll_width_m=3.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=0.0, purchase_rate=7.0, gst_rate=18.0, min_stock=10.0, is_active=True
        )
        eco_4ft = StockItem(
            company_id="CASH", name="Eco Roll 4ft Active", stock_type="Roll", category="Eco Roll",
            unit="Sq.ft.", roll_width_m=4.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=400.0, purchase_rate=7.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        foam_8x4 = StockItem(
            company_id="CASH", name="5MM Foam Sheet 8x4", stock_type="Sheet", category="Sheet Stock",
            unit="Sheet", sheet_width_ft=8.0, sheet_length_ft=4.0,
            opening_qty=10.0, purchase_rate=640.0, gst_rate=18.0, min_stock=2.0, is_active=True
        )
        lam_3ft = StockItem(
            company_id="CASH", name="Gloss Lamination 3ft", stock_type="Roll", category="Lamination",
            unit="Sq.ft.", roll_width_m=3.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=300.0, purchase_rate=5.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        lam_4ft = StockItem(
            company_id="CASH", name="Gloss Lamination 4ft", stock_type="Roll", category="Lamination",
            unit="Sq.ft.", roll_width_m=4.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=300.0, purchase_rate=5.0, gst_rate=18.0, min_stock=50.0, is_active=True
        )
        db.session.add_all([eco_3ft, eco_4ft, foam_8x4, lam_3ft, lam_4ft])
        db.session.commit()
        e3_id, e4_id, f_id, l3_id, l4_id = eco_3ft.id, eco_4ft.id, foam_8x4.id, lam_3ft.id, lam_4ft.id
        cust_id = Customer.query.first().id

    # Save exact 3-layer Excel Combo: Eco (7+3+3=13) + 5MM Foam (20+2+0=22) + Gloss Lam (5+2+0=7) => Cost 42, Sell 50, Profit 8
    r_med = client.post("/media/add", data={
        "category": "flex",
        "name": "Eco + 5MM Foam + Gloss Lam Excel",
        "default_rate": "50.00",
        "unit": "sqft",
        "gst_rate": "18",
        "hsn_sac": "4911",
        "stock_item_id": str(e3_id),
        "primary_basis": "per_sqft",
        "primary_qty": "1",
        "primary_waste": "0",
        "primary_print_charge": "3",
        "primary_ink_rate": "3",
        "primary_alt_stock_ids_csv": f"{e3_id},{e4_id}",
        "recipe_stock_id[]": [str(f_id), str(l3_id)],
        "recipe_role[]": ["Foam", "Lamination"],
        "recipe_basis[]": ["per_sqft", "per_sqft"],
        "recipe_qty[]": ["1", "1"],
        "recipe_waste[]": ["0", "0"],
        "recipe_print_charge[]": ["2", "2"],
        "recipe_ink_rate[]": ["0", "0"],
        "recipe_alt_stock_ids[]": ["", f"{l3_id},{l4_id}"],
    }, follow_redirects=True)
    assert r_med.status_code == 200
    m_html = r_med.data.decode("utf-8")
    assert "Eco + 5MM Foam + Gloss Lam Excel" in m_html
    assert "42.00" in m_html
    assert "8.00" in m_html

    # Bill 3 x 2 = 6 sq.ft WITHOUT selecting any stock roll manually — operator only selects Product & Size!
    client.get("/switch-company/GST", follow_redirects=True)
    r_ord = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "GST",
        "order_date": "2026-12-25",
        "flex_items_json": json.dumps([{
            "media_name": "Eco + 5MM Foam + Gloss Lam Excel",
            "width": 3, "height": 2, "unit": "ft", "quantity": 1, "rate_per_sqft": 50.0
        }]),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": "[]",
        "gst_percent": "18",
        "gst_treatment": "Exclusive",
        "gst_kind": "CGST-SGST",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert r_ord.status_code == 200

    with erp_app.app.app_context():
        ord_obj = Order.query.order_by(Order.id.desc()).first()
        assert ord_obj is not None
        # Eco 3ft was empty -> auto-picked Eco 4ft! 3x2 on 4ft roll = 8 sqft consumed (6 + 2 trim waste) * Rs.7 = Rs.56
        # Foam 8x4 = 6 sqft * Rs.20 = Rs.120 (0.19 sheet deducted)
        # Gloss Lam 3ft was available -> auto-picked 3ft! 3x2 on 3ft roll = 6 sqft * Rs.5 = Rs.30
        assert ord_obj.media_cost == pytest.approx(56.0 + 120.0 + 30.0, abs=1.5)
        assert ord_obj.printing_cost == pytest.approx(6.0 * (3 + 2 + 2), abs=0.01)  # Rs.42.00
        assert ord_obj.ink_cost == pytest.approx(6.0 * (3 + 0 + 0), abs=0.01)       # Rs.18.00
        assert services.get_stock_item_metrics(db.session.get(StockItem, e4_id))["balance"] == pytest.approx(392.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l3_id))["balance"] == pytest.approx(294.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l4_id))["balance"] == pytest.approx(300.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, f_id))["available_sqft"] == pytest.approx(314.0, abs=0.5)
    client.get("/switch-company/CASH", follow_redirects=True)


def test_31_permanent_invoice_delete_removes_row_and_restores_stock(client):
    """Verify row Delete and Bulk Delete permanently remove invoice rows from Invoice History & restore stock."""
    from models import db, Customer, Order, StockItem

    with erp_app.app.app_context():
        cust = Customer.query.first()
        cust_id = cust.id
        st_roll = StockItem.query.filter(StockItem.name.like("%Star Flex%")).first()
        roll_id = st_roll.id if st_roll else None
        bal_before = services.get_stock_item_metrics(st_roll)["balance"] if st_roll else 0.0

    # Create two orders
    r1 = client.post("/orders/new", data={
        "customer_id": cust_id, "company_id": "CASH", "job_name": "Delete Me Row 1",
        "flex_items_json": json.dumps([{"media_name": "Star Flex (340 GSM)", "width": 5, "height": 4, "unit": "ft", "quantity": 1, "rate_per_sqft": 10}]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "advance_paid": "100", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r1.status_code == 200

    r2 = client.post("/orders/new", data={
        "customer_id": cust_id, "company_id": "CASH", "job_name": "Delete Me Bulk 2",
        "flex_items_json": "[]", "digital_items_json": "[]", "offset_items_json": "[]",
        "other_items_json": json.dumps([{"item_name": "Banner", "quantity": 1, "rate_per_unit": 250}]),
        "advance_paid": "0", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r2.status_code == 200

    with erp_app.app.app_context():
        o1 = Order.query.filter_by(job_name="Delete Me Row 1").first()
        o2 = Order.query.filter_by(job_name="Delete Me Bulk 2").first()
        assert o1 is not None and o2 is not None
        o1_id, o1_no = o1.id, o1.job_number
        o2_id, o2_no = o2.id, o2.job_number

    # Row delete removes Order 1 completely from DB & Invoice History HTML and restores stock
    rd = client.post(f"/orders/{o1_id}/delete", follow_redirects=True)
    assert rd.status_code == 200
    assert b"deleted permanently" in rd.data
    assert f'href="/orders/{o1_id}"'.encode() not in rd.data

    with erp_app.app.app_context():
        assert db.session.get(Order, o1_id) is None
        if roll_id:
            assert services.get_stock_item_metrics(db.session.get(StockItem, roll_id))["balance"] == pytest.approx(bal_before, abs=0.1)

    # First Void Order 2, then verify Bulk Delete STILL removes a previously Void/Cancelled row completely
    client.post(f"/orders/{o2_id}/cancel", follow_redirects=True)
    rb = client.post("/api/bulk/orders/delete", json={"ids": [o2_id]})
    assert rb.status_code == 200
    rb_data = rb.get_json()
    assert rb_data["success"] is True
    assert rb_data["affected"] == 1

    with erp_app.app.app_context():
        assert db.session.get(Order, o2_id) is None

    r_list = client.get("/orders")
    assert r_list.status_code == 200
    assert o1_no.encode() not in r_list.data
    assert o2_no.encode() not in r_list.data


def test_32_customer_list_directory_columns_and_search(client):
    """Verify Customer List page shows Sr No., Name, Address, Mobile No, Email, PAN, State Code, GST No, Added On."""
    r_add = client.post("/customers/new", data={
        "name": "Suraj Biranje",
        "phone": "9922415685",
        "address": "Kasaba bawada, Kolhapur",
        "email": "suraj@example.com",
        "pan": "ABCDE1234F",
        "state": "Maharashtra",
        "state_code": "27",
        "gstin": "27ABCDE1234F1Z5",
    }, follow_redirects=True)
    assert r_add.status_code == 200

    rc = client.get("/customers")
    assert rc.status_code == 200
    for expected in [
        b"Sr No.", b"Name", b"Address", b"Mobile No", b"Email", b"PAN", b"State Code", b"GST No", b"Added On",
        b"Suraj Biranje", b"9922415685", b"Kasaba bawada, Kolhapur", b"MAHARASHTRA-27", b"27ABCDE1234F1Z5"
    ]:
        assert expected in rc.data

    rs = client.get("/customers?q=Kasaba")
    assert rs.status_code == 200
    assert b"Suraj Biranje" in rs.data and b"9922415685" in rs.data


def test_33_global_save_delete_toast_notifications(client):
    """Verify Save and Delete actions render floating toast notification hooks across the app."""
    from models import Customer, Order

    with erp_app.app.app_context():
        cid = Customer.query.first().id

    # Save an order -> flash rendered as data-flash-msg + global showErpToast present
    r_save = client.post("/orders/new", data={
        "customer_id": cid, "company_id": "CASH", "job_name": "Toast Save Check",
        "flex_items_json": "[]", "digital_items_json": "[]", "offset_items_json": "[]",
        "other_items_json": json.dumps([{"item_name": "Card", "quantity": 1, "rate_per_unit": 100}]),
        "advance_paid": "0", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r_save.status_code == 200
    assert b"window.showErpToast" in r_save.data
    assert b"data-flash-msg=" in r_save.data

    with erp_app.app.app_context():
        oid = Order.query.filter_by(job_name="Toast Save Check").first().id

    # Delete the order -> delete flash rendered with data-flash-msg + showErpToast auto-detects delete
    r_del = client.post(f"/orders/{oid}/delete", follow_redirects=True)
    assert r_del.status_code == 200
    assert b"window.showErpToast" in r_del.data
    assert b"data-flash-msg=" in r_del.data
    assert b"deleted permanently" in r_del.data


def test_34_walkin_dual_name_ca_grouping_and_dashboard(client):
    """Verify Walk-in invoices print buyer's own name/phone while grouping under user's CA name + Dashboard Walk-in stats."""
    from models import CompanyProfile, Customer, Order
    import openpyxl, io, excel_io

    # 1. User configures custom Walk-in CA Grouping Name in Settings
    with erp_app.app.app_context():
        prof = CompanyProfile.query.first()
        comp_name = prof.company_name if prof else "vrishali_Digital_erp"

    rs = client.post("/settings", data={
        "company_name": comp_name,
        "walkin_ca_name": "Retail Cash CA",
        "non_gst_heading": "ESTIMATE",
    }, follow_redirects=True)
    assert rs.status_code == 200

    # 2. Full Walk-in Invoice via /orders/new (NO new Customer record created for buyer!)
    ro = client.post("/orders/new", data={
        "is_walkin": "1",
        "walkin_customer_name": "Ramesh Kulkarni",
        "walkin_customer_phone": "9876500111",
        "walkin_customer_address": "Shivaji Peth, Kolhapur",
        "company_id": "GST",
        "job_name": "Walkin Flex Banner",
        "flex_items_json": json.dumps([{"media_name": "Star Flex (340 GSM)", "width": 5, "height": 4, "unit": "ft", "quantity": 1, "rate_per_sqft": 15}]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "gst_percent": "18", "advance_paid": "354", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert ro.status_code == 200

    # 3. Quick Walk-in Modal API with buyer name & mobile
    rw = client.post("/api/orders/walkin", json={
        "company_id": "GST",
        "customer_name": "Suresh Joshi",
        "customer_phone": "9876500222",
        "item_name": "Urgent Printout",
        "quantity": 2, "rate": 100, "gst_percent": 18, "payment_mode": "UPI"
    })
    assert rw.status_code == 200 and rw.get_json()["success"] is True

    with erp_app.app.app_context():
        # Individual buyers must NOT clutter Customer table
        assert Customer.query.filter_by(name="Ramesh Kulkarni").first() is None
        assert Customer.query.filter_by(name="Suresh Joshi").first() is None

        ord1 = Order.query.filter_by(job_name="Walkin Flex Banner").first()
        assert ord1 is not None and ord1.is_walkin is True
        assert ord1.customer.name == "Retail Cash CA"
        assert services.get_order_customer_display(ord1, for_ca=False)["name"] == "Ramesh Kulkarni"
        assert services.get_order_customer_display(ord1, for_ca=False)["phone"] == "9876500111"
        assert services.get_order_customer_display(ord1, for_ca=True)["name"] == "Retail Cash CA"
        oid1 = ord1.id

        # CA GST Register groups Walk-in under user's CA name
        gst_reg = services.compute_gst_registers()
        matched_rows = [r for r in gst_reg["sales_register"] if r["invoice_no"] == ord1.job_number]
        assert matched_rows and matched_rows[0]["customer_name"] == "Retail Cash CA"

        # Excel Export for CA uses CA Name
        xlsx_bytes = excel_io.export_orders_excel_bytes([ord1])
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb.active
        assert ws.cell(row=2, column=5).value == "Retail Cash CA"

    # 4. Printed Invoice & Job Card show customer's proper name & phone
    rp = client.get(f"/orders/{oid1}/invoice")
    assert rp.status_code == 200
    assert b"Ramesh Kulkarni" in rp.data and b"9876500111" in rp.data
    assert client.get(f"/orders/{oid1}/pdf").status_code == 200

    # 5. Dashboard shows Today Walk-in Sales & Count; /orders?walkin=1 lists walk-in orders
    client.get("/switch-company/GST", follow_redirects=True)
    rd = client.get("/dashboard")
    assert rd.status_code == 200
    assert b"Walk-in:" in rd.data

    rl = client.get("/orders?walkin=1")
    assert rl.status_code == 200
    assert b"Ramesh Kulkarni" in rl.data and b"Retail Cash CA" in rl.data
    client.get("/switch-company/CASH", follow_redirects=True)


def test_35_combo_material_layers_custom_cut_size_and_rate_guard(client):
    """Verify billing-time custom material_layers with per-layer cut sizes, exact deductions/waste, View badge, Delete restore, and custom_flex_rate guard."""
    from models import db, Customer, Order, StockItem, MediaMaster
    import services

    with erp_app.app.app_context():
        cust = Customer.query.first()
        cust_id = cust.id

        # Seed 3 distinct stock items: Eco 3ft Roll, 5mm Foam Sheet (8x4=32 sqft/sheet), Gloss Lam 4ft Roll
        eco_roll = StockItem(
            company_id="CASH", name="Test35 Eco 3ft Roll", stock_type="Roll", category="Vinyl",
            unit="Sq.ft.", roll_width_m=3.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=200.0, purchase_rate=7.0, gst_rate=0.0, min_stock=20.0, is_active=True
        )
        foam_sheet = StockItem(
            company_id="CASH", name="Test35 5mm Foam Sheet", stock_type="Sheet", category="Foam Board",
            unit="Sheet", sheet_width_ft=8.0, sheet_length_ft=4.0,
            opening_qty=10.0, purchase_rate=640.0, gst_rate=0.0, min_stock=2.0, is_active=True  # 640 / 32 = Rs.20/sqft
        )
        lam_roll = StockItem(
            company_id="CASH", name="Test35 Gloss Lam 4ft Roll", stock_type="Roll", category="Lamination",
            unit="Sq.ft.", roll_width_m=4.0 / 3.28084, roll_length_m=50.0, roll_gap_inches=0.0,
            opening_qty=200.0, purchase_rate=5.0, gst_rate=0.0, min_stock=20.0, is_active=True
        )
        combo_media = MediaMaster(
            name="Test35 Combo 3x3 Custom", category="flex", default_rate=180.0,
            unit="sqft", gst_rate=18.0, hsn_sac="4911", is_active=True
        )
        db.session.add_all([eco_roll, foam_sheet, lam_roll, combo_media])
        db.session.commit()
        e_id, f_id, l_id = eco_roll.id, foam_sheet.id, lam_roll.id

    # Create order: Print 3x3 = 9 sqft @ Rs.180/sqft = Rs.1620
    # Layer 1: Eco 3ft Roll, cut 3x3 => 9 sqft * 7 = 63, waste 0, print 9*3=27, ink 9*3=27
    # Layer 2: Foam Sheet (8x4=32 sqft/sheet @ Rs.20/sqft), cut 3x4 => 12 sqft (0.375 sheet), cost 240, waste 3 sqft (Rs.60), print 9*2=18, ink 0
    # Layer 3: Gloss Lam 4ft Roll, cut 3x3 on 4ft roll => 12 sqft consumed, cost 60, waste 3 sqft (Rs.15), print 9*2=18, ink 0
    payload = [{
        "media_name": "Test35 Combo 3x3 Custom",
        "job_title": "3x3 Custom Combo Board",
        "width": 3, "height": 3, "unit": "ft", "quantity": 1, "rate_per_sqft": 180.0,
        "material_layers": [
            {"stock_item_id": e_id, "cut_w": 3, "cut_h": 3, "unit": "ft", "print_rate": 3, "ink_rate": 3},
            {"stock_item_id": f_id, "cut_w": 3, "cut_h": 4, "unit": "ft", "print_rate": 2, "ink_rate": 0},
            {"stock_item_id": l_id, "cut_w": 3, "cut_h": 3, "unit": "ft", "print_rate": 2, "ink_rate": 0},
        ]
    }]
    r_ord = client.post("/orders/new", data={
        "customer_id": cust_id,
        "company_id": "CASH",
        "order_date": "2026-12-25",
        "flex_items_json": json.dumps(payload),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": "[]",
        "gst_percent": "0",
        "gst_treatment": "Exclusive",
        "gst_kind": "CGST-SGST",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert r_ord.status_code == 200

    with erp_app.app.app_context():
        ord_obj = Order.query.filter_by(company_id="CASH").order_by(Order.id.desc()).first()
        assert ord_obj is not None
        oid = ord_obj.id
        # Eco: 63 + Foam: 240 + Lam: 60 = 363.0
        assert ord_obj.media_cost == pytest.approx(363.0, abs=0.5)
        # Waste: Foam (3*20=60) + Lam (3*5=15) = 75.0
        assert ord_obj.gap_cost == pytest.approx(75.0, abs=0.5)
        # Print: 9*(3+2+2) = 63.0, Ink: 9*(3+0+0) = 27.0
        assert ord_obj.printing_cost == pytest.approx(63.0, abs=0.01)
        assert ord_obj.ink_cost == pytest.approx(27.0, abs=0.01)
        # Total Cost = 363 + 63 + 27 = 453.0
        assert ord_obj.total_cost == pytest.approx(453.0, abs=0.5)

        assert services.get_stock_item_metrics(db.session.get(StockItem, e_id))["balance"] == pytest.approx(191.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, f_id))["balance"] == pytest.approx(9.625, abs=0.01)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l_id))["balance"] == pytest.approx(188.0, abs=0.1)

    # View order page displays per-layer cut size badge (3x4)
    rv = client.get(f"/orders/{oid}")
    assert rv.status_code == 200
    html_view = rv.data.decode("utf-8")
    assert "Test35 Eco 3ft Roll" in html_view
    assert "Test35 5mm Foam Sheet" in html_view
    assert "3\u00d74" in html_view or "3x4" in html_view

    # Delete order restores all 3 stock balances cleanly
    rd = client.post(f"/orders/{oid}/delete", follow_redirects=True)
    assert rd.status_code == 200
    with erp_app.app.app_context():
        assert services.get_stock_item_metrics(db.session.get(StockItem, e_id))["balance"] == pytest.approx(200.0, abs=0.1)
        assert services.get_stock_item_metrics(db.session.get(StockItem, f_id))["balance"] == pytest.approx(10.0, abs=0.01)
        assert services.get_stock_item_metrics(db.session.get(StockItem, l_id))["balance"] == pytest.approx(200.0, abs=0.1)

    # Verify JS getFlexRateForMedia guard protects non-Normal-Flex rates from generic custom_flex_rate
    js_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "js", "order_calculator.js")
    with open(js_path, "r", encoding="utf-8") as jf:
        js_src = jf.read()
    assert "function getFlexRateForMedia(mediaName)" in js_src
    assert "/^normal\\s*flex/i.test" in js_src


def test_36_permanent_delete_across_all_modules_and_roles(client):
    """Verify permanent delete works across all modules (Purchase, Stock, Supplier, Customer, Payment/Deposit, Quotation, Credit Work, HR, Machine, PriceList) even for OPERATOR role."""
    from datetime import date
    from models import (
        db, Customer, Supplier, Purchase, SupplierPayment, StockItem, StockTransaction,
        Quotation, CreditWorkEntry, CustomerPayment, Employee, SalaryPayout,
        EmployeeAdvance, Attendance, MachineCounterLog, ProductPriceItem, Order
    )

    with erp_app.app.app_context():
        cust = Customer(name="Del36 Temp Customer", phone="9123400036")
        sup = Supplier(name="Del36 Temp Supplier", phone="9876500036")
        st = StockItem(company_id="CASH", name="Del36 Temp Roll", stock_type="Roll", unit="Sq.ft.", opening_qty=100.0)
        emp = Employee(name="Del36 Worker", role="Operator", monthly_salary=12000.0)
        ml = MachineCounterLog(machine_name="Konica Test", start_reading=10, end_reading=20, actual_run=10, billed_impressions=8, wastage_impressions=2)
        pli = ProductPriceItem(category="Banner", product_name="Del36 Banner", price=99.0)
        db.session.add_all([cust, sup, st, emp, ml, pli])
        db.session.flush()

        pur = Purchase(
            purchase_no="PUR-DEL36-1", company_id="CASH", supplier_id=sup.id,
            purchase_date=date.today(), subtotal=500.0, grand_total=500.0,
            stock_item_id=st.id, stock_qty=50.0, description="Del36 roll pur"
        )
        db.session.add(pur)
        db.session.flush()
        ptxn = StockTransaction(
            company_id="CASH", stock_item_id=st.id, txn_type="IN", quantity=50.0,
            unit_cost=10.0, cost_amount=500.0, source="PURCHASE", ref_id=pur.id, txn_date=date.today()
        )
        spay = SupplierPayment(company_id="CASH", supplier_id=sup.id, amount=200.0, payment_date=date.today())
        qt = Quotation(quote_number="QT-DEL36-1", customer_id=cust.id, grand_total=300.0, status="CONVERTED")
        cw = CreditWorkEntry(company_id="CASH", customer_id=cust.id, description="Del36 CW", amount=250.0, status="BILLED")
        cp = CustomerPayment(receipt_no="RCP-DEL36-1", company_id="CASH", customer_id=cust.id, payment_type="DEPOSIT", amount=400.0, remaining_advance=400.0)
        adv = EmployeeAdvance(employee_id=emp.id, amount=500.0, recovered_amount=200.0, status="PARTIAL")
        sal = SalaryPayout(employee_id=emp.id, month_year="2026-12", present_days=26, base_salary=12000.0, advance_adjusted=200.0, net_payable=10200.0)
        att = Attendance(employee_id=emp.id, att_date=date.today(), status="LEAVE", notes="Test leave")
        db.session.add_all([ptxn, spay, qt, cw, cp, adv, sal, att])
        db.session.commit()

        cid, sid, pid, sp_id = cust.id, sup.id, pur.id, spay.id
        stid, emp_id, adv_id, sal_id, att_id = st.id, emp.id, adv.id, sal.id, att.id
        qid, cwid, cpid, ml_id, pli_id = qt.id, cw.id, cp.id, ml.id, pli.id

    # Switch to OPERATOR role — delete actions on every page & bulk API must STILL work!
    with client.session_transaction() as sess:
        sess["user_role"] = "OPERATOR"

    try:
        # Purchase delete reverses its stock IN permanently
        assert client.post(f"/purchases/{pid}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/suppliers/payment/{sp_id}/delete", follow_redirects=True).status_code == 200
        # Quotation (even CONVERTED) & Credit Work (even BILLED) & Deposit & PriceList & MachineLog delete permanently
        assert client.post(f"/quotations/{qid}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/credit-work/{cwid}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/payments/{cpid}/reverse?next=deposits", follow_redirects=True).status_code == 200
        assert client.post(f"/price-list/{pli_id}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/machine-counter/{ml_id}/delete", follow_redirects=True).status_code == 200
        # HR: Salary payout delete restores advance, Advance delete, Attendance delete, Employee delete
        assert client.post(f"/hr/salary/{sal_id}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/hr/advance/{adv_id}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/hr/attendance/{att_id}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/hr/employee/{emp_id}/delete", follow_redirects=True).status_code == 200
        # StockItem permanent delete (NOT just is_active=False!) & Supplier & Customer permanent delete
        assert client.post(f"/stock/item/{stid}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/suppliers/{sid}/delete", follow_redirects=True).status_code == 200
        assert client.post(f"/customers/{cid}/delete", follow_redirects=True).status_code == 200

        # Also test Purchases Excel export works
        assert client.get("/export/purchases/excel").status_code == 200
    finally:
        with client.session_transaction() as sess:
            sess["user_role"] = "ADMIN"

    with erp_app.app.app_context():
        assert db.session.get(Purchase, pid) is None
        assert db.session.get(SupplierPayment, sp_id) is None
        assert db.session.get(Quotation, qid) is None
        assert db.session.get(CreditWorkEntry, cwid) is None
        assert db.session.get(CustomerPayment, cpid) is None
        assert db.session.get(ProductPriceItem, pli_id) is None
        assert db.session.get(MachineCounterLog, ml_id) is None
        assert db.session.get(SalaryPayout, sal_id) is None
        assert db.session.get(EmployeeAdvance, adv_id) is None
        assert db.session.get(Attendance, att_id) is None
        assert db.session.get(Employee, emp_id) is None
        assert db.session.get(StockItem, stid) is None
        assert db.session.get(Supplier, sid) is None
        assert db.session.get(Customer, cid) is None


def test_37_walkin_entries_via_credit_register_single_invoice(client):
    """All Walk-in entries go to Credit Register first, then selected entries convert into 1 consolidated Invoice/Ledger row."""
    from models import CreditWorkEntry, Customer, Order

    with erp_app.app.app_context():
        before_orders = Order.query.count()

    # 1. Log 2 Walk-in entries via quick Walk-in modal API
    r1 = client.post("/api/orders/walkin", json={
        "company_id": "CASH",
        "customer_name": "Aman Walkin 1",
        "customer_phone": "9811100001",
        "item_name": "A4 Color Print",
        "quantity": 10, "rate": 20, "discount": 10, "payment_mode": "Cash"
    })
    d1 = r1.get_json()
    assert r1.status_code == 200 and d1["success"] is True and d1["mode"] == "credit_work"

    r2 = client.post("/api/orders/walkin", json={
        "company_id": "CASH",
        "customer_name": "Aman Walkin 2",
        "customer_phone": "9811100002",
        "item_name": "ID Card Lamination",
        "quantity": 5, "rate": 30, "discount": 0, "payment_mode": "UPI"
    })
    d2 = r2.get_json()
    assert r2.status_code == 200 and d2["success"] is True and d2["mode"] == "credit_work"

    # 2. Log 1 Walk-in entry via Credit Work form (flex item, is_walkin=1)
    rcw = client.post("/credit-work/add", data={
        "is_walkin": "1",
        "walkin_customer_name": "Aman Walkin 3",
        "walkin_customer_phone": "9811100003",
        "company_id": "CASH",
        "flex_items_json": json.dumps([{
            "media_name": "Normal Flex (240 GSM)", "job_name": "Mini Shop Sticker",
            "width": 3, "height": 2, "unit": "ft", "quantity": 1, "rate_per_sqft": 15, "design_charges": 20
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]"
    }, follow_redirects=True)
    assert rcw.status_code == 200

    with erp_app.app.app_context():
        # ZERO new Orders/Ledger entries should exist yet for those 3 walk-in activities!
        assert Order.query.count() == before_orders
        cw1 = db.session.get(CreditWorkEntry, d1["entry_id"])
        cw2 = db.session.get(CreditWorkEntry, d2["entry_id"])
        cw3 = CreditWorkEntry.query.filter_by(is_walkin=True, walkin_customer_name="Aman Walkin 3").first()
        assert cw1 and cw1.is_walkin and cw1.status == "UNBILLED" and cw1.amount == 190.0 and cw1.discount == 10.0
        assert cw2 and cw2.is_walkin and cw2.status == "UNBILLED" and cw2.amount == 150.0
        assert cw3 and cw3.is_walkin and cw3.status == "UNBILLED" and cw3.amount == 110.0
        eids = [cw1.id, cw2.id, cw3.id]

        # Ensure Walk-in CA Filter view displays them
        reg_cust = Customer.query.filter_by(phone="0000000000", company_name="CA Walk-in Account").first()
        party_cust = Customer(name="Party Test37", phone="9900037037")
        db.session.add(party_cust)
        db.session.flush()
        party_cw = CreditWorkEntry(
            company_id="CASH", customer_id=party_cust.id, category="other",
            media_name="Party Job", quantity=1, rate=100, amount=100, status="UNBILLED", is_walkin=False
        )
        db.session.add(party_cw)
        db.session.commit()
        party_cw_id = party_cw.id
        walkin_ca_id = reg_cust.id

    r_reg = client.get("/credit-work?tab=register&walkin=1")
    assert r_reg.status_code == 200
    assert b"Aman Walkin 1" in r_reg.data and b"Aman Walkin 3" in r_reg.data

    # Mixing Walk-in + Party entries must be refused
    r_mix = client.post("/credit-work/bill-selected", data={
        "entry_ids": [str(eids[0]), str(party_cw_id)]
    }, follow_redirects=False)
    assert r_mix.status_code == 302 and "/credit-work" in r_mix.location

    # 3. Push all 3 selected Walk-in entries into New Invoice preload
    r_push = client.post("/credit-work/bill-selected", data={
        "entry_ids": [str(i) for i in eids]
    }, follow_redirects=False)
    assert r_push.status_code == 302 and "credit_work_ids=" in r_push.location

    r_get = client.get(r_push.location)
    assert r_get.status_code == 200
    assert b"const PRELOAD_WALKIN = true;" in r_get.data

    # 4. Save 1 single consolidated Invoice (450 total) under buyer/batch name
    r_save = client.post("/orders/new", data={
        "is_walkin": "1",
        "walkin_customer_name": "Daily Walk-in Batch (3 Jobs)",
        "company_id": "CASH",
        "job_name": "Daily Walkin Consolidated",
        "credit_work_ids": ",".join(str(i) for i in eids),
        "flex_items_json": json.dumps([{
            "media_name": "Normal Flex (240 GSM)", "job_name": "Mini Shop Sticker",
            "width": 3, "height": 2, "unit": "ft", "quantity": 1, "rate_per_sqft": 15, "design_charges": 20
        }]),
        "digital_items_json": "[]",
        "offset_items_json": "[]",
        "other_items_json": json.dumps([
            {"item_name": "A4 Color Print", "job_name": "Walk-in: Aman Walkin 1", "quantity": 10, "rate_per_unit": 20, "discount": 10},
            {"item_name": "ID Card Lamination", "job_name": "Walk-in: Aman Walkin 2", "quantity": 5, "rate_per_unit": 30, "discount": 0},
        ]),
        "gst_percent": "0", "advance_paid": "450", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r_save.status_code == 200

    with erp_app.app.app_context():
        # Exactly ONE single Order created for all 3 walk-in activities!
        assert Order.query.count() == before_orders + 1
        ord_batch = Order.query.filter_by(job_name="Daily Walkin Consolidated").first()
        assert ord_batch is not None
        assert ord_batch.is_walkin is True
        assert ord_batch.customer_id == walkin_ca_id
        assert ord_batch.walkin_customer_name == "Daily Walk-in Batch (3 Jobs)"
        assert ord_batch.grand_total == 450.0
        for eid in eids:
            e = db.session.get(CreditWorkEntry, eid)
            assert e.status == "BILLED" and e.billed_order_id == ord_batch.id

        # Walk-in CA Ledger contains that 1 consolidated invoice (not 3 separate entries)
        ledger = services.get_customer_ledger_summary(walkin_ca_id, "CASH")
        batch_rows = [row for row in ledger["ledger_rows"] if row["type"] == "ORDER" and row["ref"] == ord_batch.job_number]
        assert len(batch_rows) == 1
        assert batch_rows[0]["debit"] == 450.0
        cid_ledger = walkin_ca_id
    assert client.get(f"/customers/{cid_ledger}/ledger").status_code == 200


def test_38_inventory_credit_work_piece_deduction(client):
    """Verify Credit Work deducts Roll + gap without double-deduct on Invoice conversion, and Piece purchase/billing never pollutes 10ft or shows 0."""
    with erp_app.app.app_context():
        cust = Customer(name="Credit Stock Cust", phone="9911002233")
        sup = Supplier(name="Piece & Roll Sup", phone="9922001144", state="Maharashtra")
        db.session.add_all([cust, sup])
        db.session.flush()
        cust_id = cust.id
        sup_id = sup.id
        roll_g = StockItem(
            company_id="CASH", name="Roll G Test", stock_type="Roll", category="Flex Roll",
            unit="Sq.ft.", roll_width_m=round(10.0 / 3.28084, 4), roll_length_m=70.0,
            opening_qty=1686.58, purchase_rate=5.0, min_stock=200.0, roll_gap_inches=2.0
        )
        db.session.add(roll_g)
        db.session.commit()
        roll_g_id = roll_g.id

    # 1. Purchase a Piece item ("Pesting Tub Test", 50 QTY) even with roll form defaults present
    r_pur = client.post("/purchases/save-with-stock", data={
        "supplier_id": str(sup_id),
        "book_id": "CASH",
        "purchase_items_json": json.dumps([{
            "stock_item_id": 0,
            "name": "Pesting Tub Test",
            "stock_type": "Piece",
            "category": "Piece",
            "unit": "Piece",
            "roll_width_ft": 10,
            "roll_width_unit": "ft",
            "roll_length_m": 70,
            "qty": 50,
            "unit_price": 20,
            "gst_rate": 0,
            "min_stock": 10
        }])
    }, follow_redirects=True)
    assert r_pur.status_code == 200

    with erp_app.app.app_context():
        tub = StockItem.query.filter_by(name="Pesting Tub Test").first()
        assert tub is not None
        assert float(tub.roll_width_m or 0) == 0.0
        assert float(tub.roll_length_m or 0) == 0.0
        tub_m = services.get_stock_item_metrics(tub)
        assert tub_m["stock_type"] == "Piece"
        assert tub_m["roll_width_ft"] == 0.0
        assert tub_m["balance"] == pytest.approx(50.0)
        tub_id = tub.id

    # /orders/new Custom tab has Stock Deduct & clean Piece metadata
    r_new_page = client.get("/orders/new")
    assert r_new_page.status_code == 200
    assert b"Stock Deduct" in r_new_page.data
    with erp_app.app.app_context():
        rolls_json = {r["name"]: r for r in services.get_active_stock_rolls_list()}
        assert rolls_json["Pesting Tub Test"]["roll_width_ft"] == 0.0
        assert rolls_json["Pesting Tub Test"]["balance"] == pytest.approx(50.0)

    # 2. Create Credit Work Entry: 10 x 10 ft x 5 qty = 500 sqft + 2in gap (8.33) = 508.33 sqft
    r_cw = client.post("/credit-work/add", data={
        "customer_id": str(cust_id),
        "company_id": "CASH",
        "flex_items_json": json.dumps([{
            "media_name": "Flex Regular Print",
            "stock_item_id": str(roll_g_id),
            "job_name": "Credit Banner 10x10x5",
            "width": 10, "height": 10, "unit": "ft", "quantity": 5,
            "rate_per_sqft": 6, "design_charges": 0, "other_charges": 0,
            "material_layers": [{"stock_item_id": str(roll_g_id), "cut_w": 10, "cut_h": 10, "unit": "ft"}]
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]"
    }, follow_redirects=True)
    assert r_cw.status_code == 200

    with erp_app.app.app_context():
        cw = CreditWorkEntry.query.filter_by(description="Credit Banner 10x10x5").first()
        assert cw is not None and cw.stock_item_id == roll_g_id
        cw_id = cw.id
        g_obj = db.session.get(StockItem, roll_g_id)
        g_after_cw = services.get_stock_item_metrics(g_obj)["balance"]
        assert g_after_cw == pytest.approx(1686.58 - 508.33, abs=0.05)

    # 3. Convert Credit Work -> Invoice (preload must include stock_item_id and save must NOT double-deduct!)
    r_preload = client.get(f"/orders/new?credit_work_ids={cw_id}")
    assert r_preload.status_code == 200
    assert str(roll_g_id).encode() in r_preload.data

    r_inv = client.post("/orders/new", data={
        "customer_id": str(cust_id),
        "company_id": "CASH",
        "credit_work_ids": str(cw_id),
        "flex_items_json": json.dumps([{
            "media_name": "Flex Regular Print",
            "stock_item_id": str(roll_g_id),
            "job_name": "Credit Banner 10x10x5",
            "width": 10, "height": 10, "unit": "ft", "quantity": 5,
            "rate_per_sqft": 6, "design_charges": 0, "other_charges": 0,
            "material_layers": [{"stock_item_id": str(roll_g_id), "cut_w": 10, "cut_h": 10, "unit": "ft"}]
        }]),
        "digital_items_json": "[]", "offset_items_json": "[]", "other_items_json": "[]",
        "gst_percent": "0", "advance_paid": "0", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r_inv.status_code == 200

    with erp_app.app.app_context():
        cw_after = db.session.get(CreditWorkEntry, cw_id)
        assert cw_after.status == "BILLED"
        inv_id = cw_after.billed_order_id
        assert StockTransaction.query.filter_by(source="CREDIT_WORK_AUTO", ref_id=cw_id).count() == 0
        g_after_inv = services.get_stock_item_metrics(db.session.get(StockItem, roll_g_id))["balance"]
        assert g_after_inv == pytest.approx(1686.58 - 508.33, abs=0.05)

    # 4. Delete billed Invoice -> CreditWork reverts to UNBILLED and preserves its deduction; delete CW -> Roll restores to 1686.58
    client.post(f"/orders/{inv_id}/delete", follow_redirects=True)
    with erp_app.app.app_context():
        cw_rev = db.session.get(CreditWorkEntry, cw_id)
        assert cw_rev.status == "UNBILLED"
        assert StockTransaction.query.filter_by(source="CREDIT_WORK_AUTO", ref_id=cw_id).count() == 1
        assert services.get_stock_item_metrics(db.session.get(StockItem, roll_g_id))["balance"] == pytest.approx(1686.58 - 508.33, abs=0.05)

    client.post(f"/credit-work/{cw_id}/delete", follow_redirects=True)
    with erp_app.app.app_context():
        assert StockTransaction.query.filter_by(source="CREDIT_WORK_AUTO", ref_id=cw_id).count() == 0
        assert services.get_stock_item_metrics(db.session.get(StockItem, roll_g_id))["balance"] == pytest.approx(1686.58, abs=0.02)

    # 5. Bill 5 Pieces of "Pesting Tub Test" in 4. Custom / Other -> 50 -> 45, delete Invoice -> restores to 50
    r_pc = client.post("/orders/new", data={
        "customer_id": str(cust_id),
        "company_id": "CASH",
        "flex_items_json": "[]", "digital_items_json": "[]", "offset_items_json": "[]",
        "other_items_json": json.dumps([{
            "item_name": "Pesting Tub Test",
            "stock_item_id": str(tub_id),
            "job_name": "Pasting Consumable",
            "quantity": 5, "rate_per_unit": 35, "design_charges": 0, "discount": 0
        }]),
        "gst_percent": "0", "advance_paid": "175", "payment_mode": "Cash"
    }, follow_redirects=True)
    assert r_pc.status_code == 200

    with erp_app.app.app_context():
        pc_order = Order.query.order_by(Order.id.desc()).first()
        assert pc_order.media_cost == pytest.approx(100.0)
        assert services.get_stock_item_metrics(db.session.get(StockItem, tub_id))["balance"] == pytest.approx(45.0)
        pc_oid = pc_order.id

    client.post(f"/orders/{pc_oid}/delete", follow_redirects=True)
    with erp_app.app.app_context():
        assert services.get_stock_item_metrics(db.session.get(StockItem, tub_id))["balance"] == pytest.approx(50.0)


def test_39_customer_dual_book_opening_balance_visibility(client):
    """Verify Customer Cash Opening Balance shows cleanly even when GST Book is active, across Customer List, Ledger ?book= tabs, Pending, and API."""
    client.get("/switch-company/GST", follow_redirects=True)
    client.post("/customers/new", data={
        "name": "Shiv Metil Test",
        "company_name": "Shiv Metil Graphics Designer",
        "phone": "7624176670",
        "opening_balance": "45695.5",
        "opening_balance_type": "COLLECT",
        "opening_gst": "0",
        "opening_gst_type": "COLLECT",
        "credit_limit": "10000"
    }, follow_redirects=True)

    with erp_app.app.app_context():
        c = Customer.query.filter_by(name="Shiv Metil Test").first()
        assert c is not None
        assert c.opening_balance == pytest.approx(45695.5)
        cid = c.id

    # 1. /customers while in GST Book shows Cash Book cross-balance hint (45,695.50), and ?book=ALL shows full Combined balance
    r_cust = client.get("/customers")
    assert r_cust.status_code == 200
    assert b"Cash: " in r_cust.data and b"45,695.50" in r_cust.data

    r_cust_all = client.get("/customers?book=ALL")
    assert r_cust_all.status_code == 200
    assert b"45,695.50" in r_cust_all.data

    # 2. Customer Ledger ?book=CASH and ?book=ALL must honor the book param (previously ignored ?book=)
    r_led_cash = client.get(f"/customers/{cid}/ledger?book=CASH")
    assert r_led_cash.status_code == 200
    assert b"45,695.50" in r_led_cash.data and b"OPEN-CASH" in r_led_cash.data

    r_led_all = client.get(f"/customers/{cid}/ledger?book=ALL")
    assert r_led_all.status_code == 200
    assert b"45,695.50" in r_led_all.data

    # 3. Pending Receivables ?book=ALL includes Cash Opening Due even while app is in GST Book
    r_pend_gst = client.get("/pending")
    assert r_pend_gst.status_code == 200 and b"Cash Book" in r_pend_gst.data
    r_pend_all = client.get("/pending?book=ALL")
    assert r_pend_all.status_code == 200 and b"45,695.50" in r_pend_all.data

    # 4. Customer API exposes other_book & other_balance when active book is GST
    r_api = client.get(f"/api/customers/{cid}")
    assert r_api.status_code == 200
    j = r_api.get_json()
    assert j["other_book"] == "CASH"
    assert j["other_balance"] == pytest.approx(45695.5)

    client.get("/switch-company/CASH", follow_redirects=True)


def test_40_customer_birthday_alerts_and_wish(client):
    """Verify Customer Birthday/DOB saving, Dashboard/Navbar alerts, /customers?birthday=1 filter, and Birthday Wish WhatsApp API."""
    from datetime import date, timedelta
    today = date.today()
    soon_dt = today + timedelta(days=3)
    dob_today_str = f"1994-{today.month:02d}-{today.day:02d}"
    dob_soon_str = f"1992-{soon_dt.month:02d}-{soon_dt.day:02d}"

    # 1. Create customer with today's birthday via /customers/new
    r_new = client.post("/customers/new", data={
        "name": "Bday Today Client",
        "phone": "9811122233",
        "dob": dob_today_str,
        "opening_balance": "0"
    }, follow_redirects=True)
    assert r_new.status_code == 200

    # 2. Quick-add customer with upcoming birthday (+3 days) via /api/customers/quick-add
    r_qa = client.post("/api/customers/quick-add", json={
        "name": "Bday Soon Client",
        "phone": "9822233344",
        "dob": dob_soon_str
    })
    assert r_qa.status_code == 200 and r_qa.get_json()["success"] is True

    with erp_app.app.app_context():
        c_today = Customer.query.filter_by(name="Bday Today Client").first()
        c_soon = Customer.query.filter_by(name="Bday Soon Client").first()
        assert c_today is not None and c_today.dob is not None
        assert c_soon is not None and c_soon.dob is not None
        alerts = services.get_customer_birthday_alerts(days_ahead=7, today_date=today)
        today_ids = {x["customer"].id for x in alerts["today"]}
        upcoming_ids = {x["customer"].id for x in alerts["upcoming"]}
        assert c_today.id in today_ids
        assert c_soon.id in upcoming_ids
        cid_today = c_today.id

    # 3. Dashboard & Customer Directory birthday filter display alerts and 1-click Wish
    r_dash = client.get("/dashboard")
    assert r_dash.status_code == 200
    assert b"Client Birthday Alert" in r_dash.data
    assert b"Bday Today Client" in r_dash.data
    assert b"TODAY!" in r_dash.data
    assert b"1 Birthday Today" in r_dash.data  # navbar badge

    r_list = client.get("/customers?birthday=1")
    assert r_list.status_code == 200
    assert b"Bday Today Client" in r_list.data
    assert b"Birthday Today!" in r_list.data
    assert b"sendCustomerBirthdayWish" in r_list.data

    # 4. Birthday Wish API generates personalized template text & URLs
    r_wish = client.post(f"/api/whatsapp/birthday/{cid_today}")
    assert r_wish.status_code == 200
    wj = r_wish.get_json()
    assert wj["success"] is True
    assert "Happy Birthday" in wj["wa_text"] and "Bday Today Client" in wj["wa_text"]
    assert "919811122233" in wj["wa_url"]


def test_41_purchase_sale_layout_and_units(client):
    """Verify Sale-style 4-tab Purchase Entry page and Roll/Sheet multi-unit (ft, in, M, sqf) + discount + auto-round math."""
    from models import Supplier, Purchase, StockItem

    # 1. Verify GET /purchases renders Sale-style 4-tab layout & unit selectors
    r_get = client.get("/purchases")
    assert r_get.status_code == 200
    html = r_get.data.decode("utf-8")
    assert "Purchase Entry &amp; Stock-IN" in html
    assert "1. Roll Stock" in html
    assert "2. Sheet Stock" in html
    assert "4. Ink Stock" in html
    assert "Roll Size (ft/in/M/sqf)" in html
    assert "Roll Total ₹" in html
    assert "Sheet Total ₹" in html
    assert "Purchase Calculation &amp; Settlement" in html
    assert "purchase_entry.js" in html

    r_js = client.get("/static/js/purchase_entry.js")
    assert r_js.status_code == 200
    js_src = r_js.data.decode("utf-8")
    assert "p-base-tot" in js_src
    assert "onPurBaseTotalInput" in js_src
    assert "p.price_per || 'sqf'" in js_src

    # 2. Ensure supplier exists
    client.post("/suppliers/add", data={"name": "Unit Test Flex Trader", "state": "Maharashtra"}, follow_redirects=True)
    with erp_app.app.app_context():
        sup_id = Supplier.query.filter_by(name="Unit Test Flex Trader").first().id

    # 3. Save Purchase with Roll (Inches), Roll (Direct Sq.Ft), and Sheet (Inches priced per sqf) + discount & auto round-off
    items_payload = [
        {
            "stock_item_id": 0,
            "name": "Inch Roll 36x1200",
            "stock_type": "Roll",
            "category": "Flex Roll",
            "roll_width_ft": 36,
            "roll_width_unit": "in",
            "roll_length_m": 1200,
            "roll_length_unit": "in",
            "roll_gap_inches": 2,
            "qty": 1,
            "unit_price": 10.0,
            "price_per": "sqf",
            "gst_rate": 18,
            "min_stock": 50,
        },
        {
            "stock_item_id": 0,
            "name": "Direct Sqft Roll 1500",
            "stock_type": "Roll",
            "category": "Vinyl Roll",
            "roll_width_ft": 1500,
            "roll_width_unit": "sqf",
            "roll_length_m": 0,
            "roll_length_unit": "m",
            "roll_gap_inches": 2,
            "qty": 2,
            "unit_price": 3000.0,
            "price_per": "roll",
            "gst_rate": 18,
            "min_stock": 100,
        },
        {
            "stock_item_id": 0,
            "name": "Inch Foam Sheet 48x96",
            "stock_type": "Sheet",
            "category": "Sheet Stock",
            "sheet_width_ft": 48,
            "sheet_length_ft": 96,
            "sheet_unit": "in",
            "thickness_mm": 5,
            "qty": 2,
            "unit_price": 12.53,
            "price_per": "sqf",
            "gst_rate": 18,
            "min_stock": 1,
        },
    ]

    r_post = client.post("/purchases/save-with-stock", data={
        "supplier_id": str(sup_id),
        "purchase_date": "2026-12-31",
        "bill_ref": "UNIT-TEST-01",
        "book_id": "GST",
        "gst_kind": "CGST-SGST",
        "state_of_supply": "Maharashtra",
        "other_charges": "0",
        "discount": "25",
        "auto_round_off": "1",
        "paid_amount": "0",
        "purchase_items_json": json.dumps(items_payload),
    }, follow_redirects=True)
    assert r_post.status_code == 200

    with erp_app.app.app_context():
        pur = Purchase.query.filter_by(bill_ref="UNIT-TEST-01").first()
        assert pur is not None
        # Roll1: 300 sqft * 10 = 3000 (gst 540)
        # Roll2: 2 * 1500 = 3000 sqft; 2 * 3000 = 6000 (gst 1080)
        # Sheet: 2 * (4ft * 8ft = 32 sqft) = 64 sqft * 12.53 = 801.92 (gst 144.35)
        # Subtotal before disc = 9801.92; minus 25 disc = 9776.92; gst = 1764.35; raw grand = 11541.27 -> round 11541.00
        assert pur.subtotal == pytest.approx(9776.92, abs=0.05)
        assert pur.gst_amount == pytest.approx(1764.35, abs=0.05)
        assert pur.grand_total == pytest.approx(11541.00, abs=0.01)

        s_inch_roll = StockItem.query.filter_by(name="Inch Roll 36x1200", company_id="GST").first()
        s_sqf_roll = StockItem.query.filter_by(name="Direct Sqft Roll 1500", company_id="GST").first()
        s_inch_sheet = StockItem.query.filter_by(name="Inch Foam Sheet 48x96", company_id="GST").first()
        assert s_inch_roll is not None and s_sqf_roll is not None and s_inch_sheet is not None
        assert services.get_stock_item_metrics(s_inch_roll)["balance"] == pytest.approx(300.0, abs=0.1)
        assert services.get_stock_item_metrics(s_sqf_roll)["balance"] == pytest.approx(3000.0, abs=0.1)
        assert services.get_stock_item_metrics(s_inch_sheet)["balance"] == pytest.approx(2.0, abs=0.01)
        assert s_inch_sheet.sheet_width_ft == pytest.approx(4.0, abs=0.01)
        assert s_inch_sheet.sheet_length_ft == pytest.approx(8.0, abs=0.01)

    # 4. Same item brand entered across multiple roll sizes (10 ft x 70 M & 8 ft x 70 M @ 2.50/sqf) creates two separate StockItems
    multi_size_payload = [
        {
            "stock_item_id": 0,
            "name": "Uni sign L2 Flex",
            "stock_type": "Roll",
            "category": "Flex Roll",
            "roll_width_ft": 10,
            "roll_width_unit": "ft",
            "roll_length_m": 70,
            "roll_length_unit": "m",
            "roll_gap_inches": 2,
            "qty": 2,
            "unit_price": 2.50,
            "price_per": "sqf",
            "gst_rate": 18,
            "min_stock": 1,
        },
        {
            "stock_item_id": 0,
            "name": "Uni sign L2 Flex",
            "stock_type": "Roll",
            "category": "Flex Roll",
            "roll_width_ft": 8,
            "roll_width_unit": "ft",
            "roll_length_m": 70,
            "roll_length_unit": "m",
            "roll_gap_inches": 2,
            "qty": 2,
            "unit_price": 2.50,
            "price_per": "sqf",
            "gst_rate": 18,
            "min_stock": 1,
        },
    ]
    r_multi = client.post("/purchases/save-with-stock", data={
        "supplier_id": str(sup_id),
        "purchase_date": "2027-01-01",
        "bill_ref": "UNI-SIZE-SPLIT",
        "book_id": "GST",
        "gst_kind": "CGST-SGST",
        "state_of_supply": "Maharashtra",
        "other_charges": "0",
        "discount": "0",
        "auto_round_off": "1",
        "paid_amount": "0",
        "purchase_items_json": json.dumps(multi_size_payload),
    }, follow_redirects=True)
    assert r_multi.status_code == 200
    with erp_app.app.app_context():
        uni_items = StockItem.query.filter_by(name="Uni sign L2 Flex", is_active=True).order_by(StockItem.id.asc()).all()
        assert len(uni_items) == 2
        assert uni_items[0].roll_width_m == pytest.approx(3.048, abs=0.05)
        assert uni_items[1].roll_width_m == pytest.approx(2.4384, abs=0.05)
        assert services.get_stock_item_metrics(uni_items[0])["balance"] == pytest.approx(4593.18, abs=0.5)
        assert services.get_stock_item_metrics(uni_items[1])["balance"] == pytest.approx(3674.54, abs=0.5)
        pur_uni = Purchase.query.filter_by(bill_ref="UNI-SIZE-SPLIT").first()
        assert pur_uni is not None
        assert pur_uni.subtotal == pytest.approx(20669.30, abs=0.2)
        assert pur_uni.grand_total == pytest.approx(24390.0, abs=1.0)

    client.get("/switch-company/CASH", follow_redirects=True)


def test_42_sale_invoice_media_cost_overrides_and_fallbacks(client):
    """Verify StockItem unit_price cost fallback, rate-only media_cost_override combo layers, and Offset alias costing."""
    from models import StockItem, MediaMaster, MediaRecipeItem, Order, Customer

    with erp_app.app.app_context():
        # 1. Roll added with unit_price=4593.18 (~2.00/sqft for 10ft x 70M = 2296.59 sqft) and purchase_rate=0, opening_qty=0
        fb_roll = StockItem(
            company_id="CASH", name="Fallback Price Roll 10ft", stock_type="Roll", category="Flex Roll",
            unit="Sq.ft.", roll_width_m=3.048, roll_length_m=70.0, roll_gap_inches=0.0,
            opening_qty=0.0, purchase_rate=0.0, unit_price=4593.18, min_stock=10.0, is_active=True
        )
        db.session.add(fb_roll)
        db.session.flush()
        fb_metrics = services.get_stock_item_metrics(fb_roll)
        assert fb_metrics["weighted_avg_cost"] == pytest.approx(2.0, abs=0.05)

        # 2. Combo product with Layer 1 = Stock Roll (no override) + Layer 2 = Unlinked Pasting Override (Rs.15/sqft)
        med = MediaMaster(name="Hybrid Combo + Pasting Override", category="flex", default_rate=60.0, unit="sqft", is_active=True)
        db.session.add(med)
        db.session.flush()
        db.session.add(MediaRecipeItem(
            media_id=med.id, stock_item_id=fb_roll.id, role_label="Primary Roll",
            basis="per_sqft", qty_per_unit=1.0, waste_percent=0.0, print_charge=3.0, ink_cost_rate=2.0
        ))
        db.session.add(MediaRecipeItem(
            media_id=med.id, stock_item_id=None, role_label="Foam Pasting Rate",
            basis="per_sqft", qty_per_unit=1.0, waste_percent=0.0, media_cost_override=15.0, print_charge=0.0, ink_cost_rate=0.0
        ))

        # 3. Offset Visiting Card recipe on MediaMaster 'Visiting Card Premium (1000 pcs)' matched by alias 'Visiting Card Box'
        vc_med = MediaMaster.query.filter(db.func.lower(MediaMaster.name) == "visiting card premium (1000 pcs)").first()
        if not vc_med:
            vc_med = MediaMaster(name="Visiting Card Premium (1000 pcs)", category="offset", default_rate=750.0, unit="lot", is_active=True)
            db.session.add(vc_med)
            db.session.flush()
        db.session.add(MediaRecipeItem(
            media_id=vc_med.id, stock_item_id=None, role_label="Offset Press Rate",
            basis="per_qty", qty_per_unit=1.0, media_cost_override=220.0, print_charge=50.0, ink_cost_rate=30.0
        ))
        db.session.commit()
        fb_id = fb_roll.id
        cust_id = Customer.query.first().id

    # Bill via UI-like payload: 10 x 5 = 50 sqft Flex + 1 Offset 'Visiting Card Box'
    r_ord = client.post("/orders/new", data={
        "customer_id": str(cust_id),
        "company_id": "CASH",
        "order_date": "2026-12-31",
        "flex_items_json": json.dumps([{
            "media_name": "Hybrid Combo + Pasting Override",
            "stock_item_id": str(fb_id),
            "material_layers": [
                {"stock_item_id": str(fb_id), "cut_w": 10, "cut_h": 5, "unit": "ft", "print_rate": 3, "ink_rate": 2, "media_cost_override": None},
                {"stock_item_id": "", "cut_w": 10, "cut_h": 5, "unit": "ft", "print_rate": 0, "ink_rate": 0, "media_cost_override": 15.0},
            ],
            "width": 10, "height": 5, "unit": "ft", "quantity": 1, "rate_per_sqft": 60.0
        }]),
        "digital_items_json": "[]",
        "offset_items_json": json.dumps([{
            "item_name": "Visiting Card Box", "quantity": 1, "rate_per_unit": 750.0, "base_amount": 750.0, "design_charges": 0, "total_amount": 750.0
        }]),
        "other_items_json": "[]",
        "gst_percent": "0",
        "advance_paid": "0",
    }, follow_redirects=True)
    assert r_ord.status_code == 200

    with erp_app.app.app_context():
        ord_res = Order.query.order_by(Order.id.desc()).first()
        # Flex media: 50 * 2.00 (roll) + 50 * 15.0 (unlinked pasting override) = 850.00
        # Offset media: 1 * 220.0 = 220.00 => Total media_cost = 1070.00
        assert ord_res.media_cost == pytest.approx(1070.0, abs=3.0)
        assert ord_res.printing_cost == pytest.approx(50 * 3.0 + 50.0, abs=0.5)
        assert ord_res.ink_cost == pytest.approx(50 * 2.0 + 30.0, abs=0.5)


def test_43_deleted_logs_and_restore(client):
    """Verify deleting Order, Expense, Quotation, and Customer logs into DeletedRecord and 1-click Restore recovers records & balances."""
    from models import Order, Expense, Quotation, DeletedRecord, Customer

    with erp_app.app.app_context():
        ord_obj = Order.query.order_by(Order.id.desc()).first()
        assert ord_obj is not None
        orig_oid = ord_obj.id
        orig_job = ord_obj.job_number
        orig_cid = ord_obj.customer_id
        bal_before_del = services.get_customer_ledger_summary(orig_cid, company_id=ord_obj.company_id)["total_pending"]

    # 1. Delete Order -> disappears from orders table, appears in Deleted Logs
    r_del_ord = client.post(f"/orders/{orig_oid}/delete", follow_redirects=True)
    assert r_del_ord.status_code == 200
    with erp_app.app.app_context():
        assert Order.query.get(orig_oid) is None
        dlog_ord = DeletedRecord.query.filter_by(entity_type="Order", original_id=orig_oid).order_by(DeletedRecord.id.desc()).first()
        assert dlog_ord is not None and dlog_ord.restored_at is None
        assert orig_job in dlog_ord.title
        dlog_ord_id = dlog_ord.id

    # 2. Add & Delete an Expense -> check Deleted Logs page renders it
    client.post("/expenses/add", data={"expense_date": "2026-12-31", "category": "Tea & Snacks", "description": "Log Test Expense", "amount": "240"}, follow_redirects=True)
    with erp_app.app.app_context():
        exp_id = Expense.query.filter_by(description="Log Test Expense").first().id
    client.post(f"/expenses/{exp_id}/delete", follow_redirects=True)
    with erp_app.app.app_context():
        assert Expense.query.get(exp_id) is None
        dlog_exp_id = DeletedRecord.query.filter_by(entity_type="Expense", original_id=exp_id).first().id

    r_logs = client.get("/deleted-logs")
    assert r_logs.status_code == 200
    assert orig_job.encode("utf-8") in r_logs.data
    assert b"Log Test Expense" in r_logs.data

    # 3. Restore Order & Expense via 1-click POST
    r_rest_ord = client.post(f"/deleted-logs/{dlog_ord_id}/restore", follow_redirects=True)
    assert r_rest_ord.status_code == 200
    r_rest_exp = client.post(f"/deleted-logs/{dlog_exp_id}/restore", follow_redirects=True)
    assert r_rest_exp.status_code == 200

    with erp_app.app.app_context():
        restored_ord = Order.query.filter_by(job_number=orig_job).first()
        assert restored_ord is not None
        assert len(list(restored_ord.flex_items)) >= 1
        bal_after_restore = services.get_customer_ledger_summary(orig_cid, company_id=restored_ord.company_id)["total_pending"]
        assert bal_after_restore == pytest.approx(bal_before_del, abs=0.01)
        assert Expense.query.filter_by(description="Log Test Expense").first() is not None
        assert DeletedRecord.query.get(dlog_ord_id).restored_at is not None






















