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

