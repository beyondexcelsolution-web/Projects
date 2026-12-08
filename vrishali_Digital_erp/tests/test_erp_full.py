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
        assert order.printing_cost == 250.0  # 100 sqft * 2.5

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

    # 15-day demo trial check
    st = trial_manager.get_trial_status()
    assert st["trial_days"] == 15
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




