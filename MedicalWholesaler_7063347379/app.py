import os
import sys
import io
import json
import time
import base64
import sqlite3
import tempfile
import threading
import subprocess
import webbrowser
from urllib.parse import quote
import requests
import qrcode
import qrcode.image.svg
from datetime import date, datetime, timedelta
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
    send_file,
    Response,
)

import updater
from version import (
    APP_NAME,
    APP_VERSION,
    CLIENT_PHONE_ID,
    REMOTE_LOCK_URL,
)
from db import (
    BACKUP_DIR,
    DB_PATH,
    LICENSE_ACTIVATION_KEY,
    get_db,
    init_db,
    get_settings,
    get_demo_status,
    next_sequence_code,
    get_customer_financials,
    apply_payment_to_invoices,
    recompute_customer_invoice_statuses,
    create_sqlite_backup,
    list_backups,
    restore_sqlite_backup,
    build_full_export_zip,
    reset_database_clean,
    seed_demo_data,
    sync_backup_to_local_folder,
    detect_google_drive_desktop_folder,
)
from utils import (
    today_str,
    now_str,
    format_inr,
    format_date_display,
    format_expiry_display,
    format_expiry_mmyy,
    format_qty_num,
    normalize_expiry_ym,
    expiry_status,
    days_to_expiry,
    amount_to_words_inr,
    rows_to_csv_bytes,
)
from pdf_invoice import (
    build_sale_invoice_pdf_bytes,
    copy_file_to_windows_clipboard,
    normalize_wa_digits,
    save_temp_invoice_pdf,
    send_pdf_via_waba_cloud_api,
)

app = Flask(__name__)
app.secret_key = os.environ.get("MEDFLOW_SECRET_KEY", "medflow-wholesale-local-laptop-key-2026")
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  # 64 MB max backup upload

# Register Jinja helpers & filters
app.jinja_env.filters["inr"] = format_inr
app.jinja_env.filters["dmy"] = format_date_display
app.jinja_env.filters["expm"] = format_expiry_display
app.jinja_env.filters["expmmyy"] = format_expiry_mmyy
app.jinja_env.filters["qnum"] = format_qty_num
app.jinja_env.globals["today_str"] = today_str
app.jinja_env.globals["now_time_str"] = lambda: datetime.now().strftime("%H:%M:%S")
app.jinja_env.globals["amount_to_words_inr"] = amount_to_words_inr


def build_invoice_qr_src(company: dict) -> str:
    """Return user-uploaded QR data URI or offline-generated UPI QR SVG data URI."""
    custom_qr = (company or {}).get("qr_image", "").strip()
    if custom_qr:
        return custom_qr
    upi = (company or {}).get("upi_id", "").strip() or "medicalwholesale@hdfcbank"
    cname = (company or {}).get("company_name", "Medical Wholesaler").strip()
    payload = f"upi://pay?pa={quote(upi)}&pn={quote(cname)}&cu=INR"
    img = qrcode.make(payload, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=1)
    buf = io.BytesIO()
    img.save(buf)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


app.jinja_env.globals["build_invoice_qr_src"] = build_invoice_qr_src


_LAST_REMOTE_CHECK_TS = 0.0


def _refresh_remote_lock_if_due(force: bool = False):
    """Silently check remote license state without showing external details in UI."""
    global _LAST_REMOTE_CHECK_TS
    if app.testing and not force:
        return
    now_ts = time.time()
    if not force and (now_ts - _LAST_REMOTE_CHECK_TS) < 180:
        return
    _LAST_REMOTE_CHECK_TS = now_ts
    try:
        resp = requests.get(REMOTE_LOCK_URL, timeout=2.5, headers={"Cache-Control": "no-cache"})
        if resp.status_code != 200:
            return
        data = resp.json() or {}
        clients = data.get("clients") or {}
        entry = clients.get(CLIENT_PHONE_ID) or clients.get(f"lock app- {CLIENT_PHONE_ID}")
        if not isinstance(entry, dict):
            return
        locked = "1" if entry.get("locked") else "0"
        reason = (entry.get("message") or "").strip()
        conn = get_db()
        try:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('remote_lock', ?)", (locked,))
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('remote_lock_reason', ?)", (reason,))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def _is_remote_locked() -> tuple[bool, str]:
    conn = get_db()
    try:
        s = get_settings(conn)
        return (s.get("remote_lock") == "1", (s.get("remote_lock_reason") or "").strip())
    finally:
        conn.close()


@app.before_request
def check_demo_period():
    allowed = {"static", "demo_expired", "activate_license", "backup_download_db"}
    if request.endpoint in allowed or (request.path or "").startswith("/static/"):
        return None
    _refresh_remote_lock_if_due(force=False)
    rem_locked, rem_reason = _is_remote_locked()
    if rem_locked:
        msg = rem_reason or "Software subscription payment is pending. Please contact your software provider."
        if (request.path or "").startswith("/api/"):
            return jsonify({"ok": False, "error": msg}), 403
        return redirect(url_for("demo_expired"))
    status = get_demo_status()
    if status["expired"]:
        if (request.path or "").startswith("/api/"):
            return jsonify({"ok": False, "error": f"{status['total_days']}-day demo period expired. Please activate license."}), 403
        return redirect(url_for("demo_expired"))
    return None


@app.route("/demo-expired")
def demo_expired():
    _refresh_remote_lock_if_due(force=False)
    rem_locked, rem_reason = _is_remote_locked()
    status = get_demo_status()
    if not rem_locked and not status["expired"]:
        return redirect(url_for("dashboard"))
    return render_template("demo_expired.html", demo=status, remote_locked=rem_locked, lock_reason=rem_reason)


@app.route("/activate-license", methods=["POST"])
def activate_license():
    key = (request.form.get("license_key") or "").strip().upper()
    if key == LICENSE_ACTIVATION_KEY:
        conn = get_db()
        try:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('license_status', 'ACTIVATED')")
            conn.commit()
        finally:
            conn.close()
        flash("Full Lifetime License Activated! Thank you for choosing Medical Wholesaler Management.", "success")
        return redirect(url_for("dashboard"))
    flash("Invalid Activation Key. Please contact your software provider.", "error")
    return redirect(request.form.get("next") or url_for("demo_expired"))


@app.context_processor
def inject_globals():
    conn = get_db()
    try:
        settings = get_settings(conn)
        demo_status = get_demo_status(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        # Quick badge counts for sidebar
        low_stock_count = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT p.id, p.min_stock, COALESCE(SUM(b.quantity), 0) AS total_qty
                FROM products p
                LEFT JOIN batches b ON b.product_id = p.id
                WHERE p.is_active = 1
                GROUP BY p.id
                HAVING total_qty <= p.min_stock
            )
            """
        ).fetchone()[0]

        batches_rows = conn.execute("SELECT expiry_date FROM batches WHERE quantity > 0").fetchall()
        exp_alerts = sum(1 for r in batches_rows if expiry_status(r["expiry_date"], alert_days) in ("expired", "expiring"))

        pending_shops_count = conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT c.id,
                    (COALESCE(c.opening_balance, 0)
                     + COALESCE((SELECT SUM(s.grand_total) FROM sales s WHERE s.customer_id = c.id), 0)
                     - COALESCE((SELECT SUM(p.amount) FROM customer_payments p WHERE p.customer_id = c.id), 0)
                    ) AS pending
                FROM customers c
                WHERE c.is_active = 1
            )
            WHERE pending > 0.5
            """
        ).fetchone()[0]
    finally:
        conn.close()

    return {
        "company": settings,
        "demo": demo_status,
        "app_version": APP_VERSION,
        "sidebar_badges": {
            "low_stock": low_stock_count,
            "exp_alerts": exp_alerts,
            "pending_shops": pending_shops_count,
        },
        "current_endpoint": request.endpoint or "",
    }


def _fetch_all_customers_with_summary(conn: sqlite3.Connection):
    rows = conn.execute(
        """
        SELECT
            c.*,
            COALESCE((SELECT SUM(s.grand_total) FROM sales s WHERE s.customer_id = c.id), 0) AS total_sales,
            COALESCE((SELECT COUNT(*) FROM sales s WHERE s.customer_id = c.id), 0) AS bill_count,
            COALESCE((SELECT SUM(p.amount) FROM customer_payments p WHERE p.customer_id = c.id), 0) AS total_paid,
            (SELECT p.payment_date FROM customer_payments p WHERE p.customer_id = c.id ORDER BY p.payment_date DESC, p.id DESC LIMIT 1) AS last_payment_date,
            (SELECT p.amount FROM customer_payments p WHERE p.customer_id = c.id ORDER BY p.payment_date DESC, p.id DESC LIMIT 1) AS last_payment_amount,
            (SELECT p.payment_mode FROM customer_payments p WHERE p.customer_id = c.id ORDER BY p.payment_date DESC, p.id DESC LIMIT 1) AS last_payment_mode
        FROM customers c
        WHERE c.is_active = 1
        ORDER BY c.shop_name ASC
        """
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["total_billed"] = round(float(d["opening_balance"] or 0) + float(d["total_sales"] or 0), 2)
        d["total_paid"] = round(float(d["total_paid"] or 0), 2)
        d["pending"] = round(d["total_billed"] - d["total_paid"], 2)
        cl = float(d["credit_limit"] or 0)
        d["credit_usage_pct"] = min(100, round((d["pending"] / cl) * 100, 1)) if cl > 0 and d["pending"] > 0 else 0
        d["over_limit"] = cl > 0 and d["pending"] > cl
        result.append(d)
    return result


# ============================================================
# DASHBOARD
# ============================================================
@app.route("/")
def dashboard():
    conn = get_db()
    try:
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        today = today_str()
        month_start = date.today().replace(day=1).strftime("%Y-%m-%d")

        today_sales = conn.execute(
            "SELECT COALESCE(SUM(grand_total), 0) AS amt, COUNT(*) AS cnt FROM sales WHERE sale_date = ?",
            (today,),
        ).fetchone()
        month_sales = conn.execute(
            "SELECT COALESCE(SUM(grand_total), 0) AS amt, COUNT(*) AS cnt FROM sales WHERE sale_date >= ?",
            (month_start,),
        ).fetchone()
        today_collections = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS amt, COUNT(*) AS cnt FROM customer_payments WHERE payment_date = ?",
            (today,),
        ).fetchone()
        month_collections = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS amt FROM customer_payments WHERE payment_date >= ?",
            (month_start,),
        ).fetchone()
        month_purchases = conn.execute(
            "SELECT COALESCE(SUM(grand_total), 0) AS amt, COUNT(*) AS cnt FROM purchases WHERE purchase_date >= ?",
            (month_start,),
        ).fetchone()

        customers_summary = _fetch_all_customers_with_summary(conn)
        total_pending = round(sum(max(0.0, c["pending"]) for c in customers_summary), 2)
        pending_customers = sorted(
            [c for c in customers_summary if c["pending"] > 0.5],
            key=lambda x: x["pending"],
            reverse=True,
        )

        # Inventory valuation & low stock
        inv_stats = conn.execute(
            """
            SELECT
                COUNT(DISTINCT p.id) AS total_skus,
                COALESCE(SUM(b.quantity), 0) AS total_units,
                COALESCE(SUM(b.quantity * b.purchase_rate), 0) AS stock_cost_value,
                COALESCE(SUM(b.quantity * b.sale_rate), 0) AS stock_sale_value
            FROM products p
            LEFT JOIN batches b ON b.product_id = p.id
            WHERE p.is_active = 1
            """
        ).fetchone()

        low_stock_items = conn.execute(
            """
            SELECT p.id, p.name, p.company, p.pack_size, p.min_stock, COALESCE(SUM(b.quantity), 0) AS total_qty
            FROM products p
            LEFT JOIN batches b ON b.product_id = p.id
            WHERE p.is_active = 1
            GROUP BY p.id
            HAVING total_qty <= p.min_stock
            ORDER BY total_qty ASC
            LIMIT 8
            """
        ).fetchall()

        all_active_batches = conn.execute(
            """
            SELECT b.*, p.name AS product_name, p.company
            FROM batches b
            JOIN products p ON p.id = b.product_id
            WHERE b.quantity > 0
            ORDER BY b.expiry_date ASC
            """
        ).fetchall()
        expiry_alerts = []
        for b in all_active_batches:
            st = expiry_status(b["expiry_date"], alert_days)
            if st in ("expired", "expiring"):
                d = dict(b)
                d["exp_status"] = st
                d["days_left"] = days_to_expiry(b["expiry_date"])
                expiry_alerts.append(d)

        recent_sales = conn.execute(
            """
            SELECT s.*, c.shop_name
            FROM sales s
            JOIN customers c ON c.id = s.customer_id
            ORDER BY s.sale_date DESC, s.id DESC
            LIMIT 7
            """
        ).fetchall()

        recent_payments = conn.execute(
            """
            SELECT p.*, c.shop_name, s.invoice_no
            FROM customer_payments p
            JOIN customers c ON c.id = p.customer_id
            LEFT JOIN sales s ON s.id = p.sale_id
            ORDER BY p.payment_date DESC, p.id DESC
            LIMIT 6
            """
        ).fetchall()

        # 10-day Sales vs Collections series for offline Canvas chart
        chart_labels = []
        chart_sales = []
        chart_collections = []
        for i in range(9, -1, -1):
            d_obj = date.today() - timedelta(days=i)
            ds = d_obj.strftime("%Y-%m-%d")
            chart_labels.append(d_obj.strftime("%d %b"))
            s_amt = float(
                conn.execute("SELECT COALESCE(SUM(grand_total), 0) FROM sales WHERE sale_date = ?", (ds,)).fetchone()[0]
            )
            c_amt = float(
                conn.execute("SELECT COALESCE(SUM(amount), 0) FROM customer_payments WHERE payment_date = ?", (ds,)).fetchone()[0]
            )
            chart_sales.append(round(s_amt, 2))
            chart_collections.append(round(c_amt, 2))

        chart_data = {
            "labels": chart_labels,
            "sales": chart_sales,
            "collections": chart_collections,
        }

        return render_template(
            "dashboard.html",
            today_sales=today_sales,
            month_sales=month_sales,
            today_collections=today_collections,
            month_collections=month_collections,
            month_purchases=month_purchases,
            total_pending=total_pending,
            pending_shops_count=len(pending_customers),
            pending_customers=pending_customers[:6],
            inv_stats=inv_stats,
            low_stock_items=low_stock_items,
            expiry_alerts=expiry_alerts[:6],
            expiry_alerts_total=len(expiry_alerts),
            recent_sales=recent_sales,
            recent_payments=recent_payments,
            chart_data=chart_data,
        )
    finally:
        conn.close()


# ============================================================
# SALES & WHOLESALE BILLING
# ============================================================
@app.route("/sales")
def sales_list():
    status_filter = request.args.get("status", "ALL")
    customer_id = request.args.get("customer_id", "")
    q = request.args.get("q", "").strip()
    from_date = request.args.get("from_date", "")
    to_date = request.args.get("to_date", "")

    conn = get_db()
    try:
        sql = """
            SELECT s.*, c.shop_name, c.phone AS customer_phone,
                   (SELECT COUNT(*) FROM sale_items si WHERE si.sale_id = s.id) AS item_count
            FROM sales s
            JOIN customers c ON c.id = s.customer_id
            WHERE 1=1
        """
        params = []
        if status_filter in ("PAID", "PARTIAL", "UNPAID"):
            sql += " AND s.payment_status = ?"
            params.append(status_filter)
        if customer_id:
            sql += " AND s.customer_id = ?"
            params.append(customer_id)
        if from_date:
            sql += " AND s.sale_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND s.sale_date <= ?"
            params.append(to_date)
        if q:
            sql += " AND (s.invoice_no LIKE ? OR c.shop_name LIKE ?)"
            params.extend([f"%{q}%", f"%{q}%"])
        sql += " ORDER BY s.sale_date DESC, s.id DESC"

        sales = conn.execute(sql, params).fetchall()
        customers = conn.execute("SELECT id, shop_name FROM customers WHERE is_active = 1 ORDER BY shop_name").fetchall()

        totals = {
            "count": len(sales),
            "grand_total": round(sum(float(s["grand_total"]) for s in sales), 2),
            "paid_amount": round(sum(float(s["paid_amount"]) for s in sales), 2),
            "due_amount": round(sum(float(s["due_amount"]) for s in sales), 2),
        }
        return render_template(
            "sales.html",
            sales=sales,
            customers=customers,
            totals=totals,
            filters={
                "status": status_filter,
                "customer_id": customer_id,
                "q": q,
                "from_date": from_date,
                "to_date": to_date,
            },
        )
    finally:
        conn.close()


def _build_sale_catalog(conn, alert_days: int, extra_batch_ids=None):
    products_raw = conn.execute(
        "SELECT * FROM products WHERE is_active = 1 ORDER BY name ASC"
    ).fetchall()
    extra_ids = [int(b) for b in (extra_batch_ids or []) if b]
    if extra_ids:
        placeholders = ",".join("?" for _ in extra_ids)
        batches_raw = conn.execute(
            f"SELECT * FROM batches WHERE quantity > 0 OR id IN ({placeholders}) ORDER BY expiry_date ASC",
            extra_ids,
        ).fetchall()
    else:
        batches_raw = conn.execute(
            "SELECT * FROM batches WHERE quantity > 0 ORDER BY expiry_date ASC"
        ).fetchall()

    batches_by_prod = {}
    for b in batches_raw:
        bd = dict(b)
        bd["exp_status"] = expiry_status(b["expiry_date"], alert_days)
        batches_by_prod.setdefault(b["product_id"], []).append(bd)

    catalog = []
    for p in products_raw:
        pd = dict(p)
        pd["batches"] = batches_by_prod.get(p["id"], [])
        pd["total_stock"] = sum(b["quantity"] for b in pd["batches"])
        catalog.append(pd)
    return catalog


@app.route("/sales/new")
def sale_new():
    preselect_customer = request.args.get("customer_id", "")
    conn = get_db()
    try:
        settings = get_settings(conn)
        next_inv = next_sequence_code(conn, "sales", "invoice_no", settings.get("invoice_prefix", "INV"))
        customers = _fetch_all_customers_with_summary(conn)
        catalog = _build_sale_catalog(conn, int(settings.get("expiry_alert_days", 90) or 90))
        default_due = (date.today() + timedelta(days=15)).strftime("%Y-%m-%d")
        return render_template(
            "sale_new.html",
            next_inv=next_inv,
            customers=customers,
            catalog=catalog,
            preselect_customer=preselect_customer,
            default_due=default_due,
            edit_sale=None,
            edit_items=[],
        )
    finally:
        conn.close()


@app.route("/sales/<int:sale_id>/edit")
def sale_edit(sale_id):
    conn = get_db()
    try:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            flash("Invoice not found.", "error")
            return redirect(url_for("sales_list"))

        settings = get_settings(conn)
        customers = _fetch_all_customers_with_summary(conn)
        edit_items = [
            dict(r)
            for r in conn.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id ASC", (sale_id,)).fetchall()
        ]
        # Compute billing-time payment so user sees/edits the invoice's own upfront payment
        billing_pmt = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS amt FROM customer_payments WHERE sale_id = ? AND notes LIKE 'Payment received at billing%'",
            (sale_id,),
        ).fetchone()
        billing_paid_val = round(float(billing_pmt["amt"] if billing_pmt else 0) or float(sale["paid_amount"] or 0), 2)
        extra_bids = [it["batch_id"] for it in edit_items if it.get("batch_id")]
        catalog = _build_sale_catalog(conn, int(settings.get("expiry_alert_days", 90) or 90), extra_batch_ids=extra_bids)

        sale_dict = dict(sale)
        sale_dict["billing_paid_amount"] = billing_paid_val
        return render_template(
            "sale_new.html",
            next_inv=sale["invoice_no"],
            customers=customers,
            catalog=catalog,
            preselect_customer=str(sale["customer_id"]),
            default_due=sale["due_date"] or "",
            edit_sale=sale_dict,
            edit_items=edit_items,
        )
    finally:
        conn.close()


def _save_sale_tx(conn, payload, edit_sale_id=None):
    customer_id = payload.get("customer_id")
    sale_date = payload.get("sale_date") or today_str()
    sale_time = (payload.get("sale_time") or datetime.now().strftime("%H:%M:%S")).strip()
    due_date = payload.get("due_date") or ""
    payment_mode = payload.get("payment_mode") or "Credit"
    tax_type = payload.get("tax_type") or "CGST_SGST"
    credit_note = round(max(0.0, float(payload.get("credit_note") or 0)), 2)
    paid_now = round(float(payload.get("paid_amount") or 0), 2)
    payment_ref = (payload.get("payment_ref") or "").strip()
    notes = (payload.get("notes") or "").strip()
    items = payload.get("items") or []
    upi_override = payload.get("upi_id")

    if not customer_id:
        return None, ("Please select a retail shop customer.", 400)
    if not items:
        return None, ("Please add at least one medicine item to the bill.", 400)

    settings = get_settings(conn)
    cust = conn.execute("SELECT id, shop_name FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if not cust:
        return None, ("Selected retail customer not found.", 404)

    now = now_str()
    old_cust_id = None

    # When editing an existing invoice, restore its old stock first so batch availability checks include it
    if edit_sale_id is not None:
        old_sale = conn.execute("SELECT * FROM sales WHERE id = ?", (edit_sale_id,)).fetchone()
        if not old_sale:
            return None, ("Invoice not found for editing.", 404)
        old_cust_id = old_sale["customer_id"]
        old_items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (edit_sale_id,)).fetchall()
        for oit in old_items:
            if oit["batch_id"]:
                restore_qty = round(float(oit["qty"]) + float(oit["free_qty"] or 0), 3)
                conn.execute("UPDATE batches SET quantity = quantity + ? WHERE id = ?", (restore_qty, oit["batch_id"]))
        invoice_no = (payload.get("invoice_no") or "").strip() or old_sale["invoice_no"]
    else:
        invoice_no = (payload.get("invoice_no") or "").strip()
        if not invoice_no:
            invoice_no = next_sequence_code(conn, "sales", "invoice_no", settings.get("invoice_prefix", "INV"))

    subtotal = 0.0
    discount_total = 0.0
    tax_total = 0.0
    prepared = []
    batch_deductions = {}

    for idx, it in enumerate(items, start=1):
        pid = int(it.get("product_id") or 0)
        bid = int(it.get("batch_id") or 0)
        qty = round(float(it.get("qty") or 0), 3)
        free_qty = round(float(it.get("free_qty") or 0), 3)
        rate = float(it.get("rate") or 0)
        disc_pct = float(it.get("discount_pct") or 0)
        gst_rate = float(it.get("gst_rate") or 0)

        if pid <= 0 or bid <= 0 or qty <= 0:
            return None, (f"Row {idx}: Select medicine, batch, and valid quantity.", 400)
        if free_qty < 0 or rate < 0 or disc_pct < 0 or disc_pct > 100:
            return None, (f"Row {idx}: Invalid rate, discount, or free quantity.", 400)

        prod = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        batch = conn.execute("SELECT * FROM batches WHERE id = ? AND product_id = ?", (bid, pid)).fetchone()
        if not prod or not batch:
            return None, (f"Row {idx}: Invalid medicine or batch.", 400)

        total_out = round(qty + free_qty, 3)
        already_used = batch_deductions.get(bid, 0.0)
        if already_used + total_out > float(batch["quantity"]) + 1e-6:
            return None, (
                f"Insufficient stock for {prod['name']} (Batch {batch['batch_no']}). Available: {batch['quantity']}, Requested: {already_used + total_out}.",
                400,
            )
        batch_deductions[bid] = already_used + total_out

        unit_val = (it.get("unit") or prod["pack_size"] or "").strip()
        hsn_val = (it.get("hsn_code") or prod["hsn_code"] or "").strip()
        mfg_val = (it.get("mfg") or prod["company"] or "").strip()
        mrp_val = float(it.get("mrp") or batch["mrp"] or prod["default_mrp"] or 0)

        gross = round(qty * rate, 2)
        disc_amt = round(gross * disc_pct / 100.0, 2)
        taxable = round(gross - disc_amt, 2)
        gst_amt = round(taxable * gst_rate / 100.0, 2)
        line_total = round(taxable + gst_amt, 2)

        subtotal += gross
        discount_total += disc_amt
        tax_total += gst_amt

        prepared.append(
            {
                "product_id": pid,
                "batch_id": bid,
                "product_name": prod["name"],
                "mfg": mfg_val,
                "batch_no": batch["batch_no"],
                "expiry_date": batch["expiry_date"],
                "hsn_code": hsn_val,
                "pack_size": unit_val,
                "mrp": mrp_val,
                "qty": qty,
                "free_qty": free_qty,
                "rate": rate,
                "discount_pct": disc_pct,
                "gross_amount": gross,
                "taxable_amount": taxable,
                "gst_rate": gst_rate,
                "gst_amount": gst_amt,
                "line_total": line_total,
                "purchase_rate": float(batch["purchase_rate"] or prod["default_purchase_rate"] or 0),
            }
        )

    raw_total = subtotal - discount_total + tax_total - credit_note
    grand_total = float(max(0, round(raw_total)))
    round_off = round((grand_total + credit_note) - (subtotal - discount_total + tax_total), 2)

    if paid_now < 0:
        paid_now = 0.0
    if paid_now > grand_total:
        paid_now = grand_total
    due_amount = round(max(0.0, grand_total - paid_now), 2)
    payment_status = "PAID" if due_amount <= 0.01 else ("PARTIAL" if paid_now > 0.01 else "UNPAID")

    cur = conn.cursor()
    if edit_sale_id is not None:
        cur.execute(
            """
            UPDATE sales
            SET invoice_no=?, sale_date=?, sale_time=?, customer_id=?, subtotal=?, discount_total=?,
                tax_total=?, tax_type=?, round_off=?, credit_note=?, grand_total=?, paid_amount=?,
                due_amount=?, payment_status=?, payment_mode=?, due_date=?, notes=?
            WHERE id=?
            """,
            (
                invoice_no,
                sale_date,
                sale_time,
                customer_id,
                round(subtotal, 2),
                round(discount_total, 2),
                round(tax_total, 2),
                tax_type,
                round_off,
                credit_note,
                grand_total,
                paid_now,
                due_amount,
                payment_status,
                payment_mode if paid_now > 0 else "Credit",
                due_date,
                notes,
                edit_sale_id,
            ),
        )
        sale_id = edit_sale_id
        cur.execute("DELETE FROM sale_items WHERE sale_id = ?", (sale_id,))
        cur.execute(
            "DELETE FROM stock_movements WHERE reference_no = ? AND reason IN ('SALE', 'SALE_EDIT')",
            (invoice_no,),
        )
        cur.execute(
            "DELETE FROM customer_payments WHERE sale_id = ? AND notes LIKE 'Payment received at billing%'",
            (sale_id,),
        )
    else:
        cur.execute(
            """
            INSERT INTO sales (
                invoice_no, sale_date, sale_time, customer_id, subtotal, discount_total, tax_total,
                tax_type, round_off, credit_note, grand_total, paid_amount, due_amount, payment_status,
                payment_mode, due_date, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invoice_no,
                sale_date,
                sale_time,
                customer_id,
                round(subtotal, 2),
                round(discount_total, 2),
                round(tax_total, 2),
                tax_type,
                round_off,
                credit_note,
                grand_total,
                paid_now,
                due_amount,
                payment_status,
                payment_mode if paid_now > 0 else "Credit",
                due_date,
                notes,
                now,
            ),
        )
        sale_id = cur.lastrowid

    for p in prepared:
        cur.execute(
            """
            INSERT INTO sale_items (
                sale_id, product_id, batch_id, product_name, mfg, batch_no, expiry_date,
                hsn_code, pack_size, mrp, qty, free_qty, rate, discount_pct, gross_amount,
                taxable_amount, gst_rate, gst_amount, line_total, purchase_rate
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sale_id,
                p["product_id"],
                p["batch_id"],
                p["product_name"],
                p["mfg"],
                p["batch_no"],
                p["expiry_date"],
                p["hsn_code"],
                p["pack_size"],
                p["mrp"],
                p["qty"],
                p["free_qty"],
                p["rate"],
                p["discount_pct"],
                p["gross_amount"],
                p["taxable_amount"],
                p["gst_rate"],
                p["gst_amount"],
                p["line_total"],
                p["purchase_rate"],
            ),
        )
        total_out = round(p["qty"] + p["free_qty"], 3)
        cur.execute(
            "UPDATE batches SET quantity = quantity - ? WHERE id = ?",
            (total_out, p["batch_id"]),
        )
        cur.execute(
            """
            INSERT INTO stock_movements (
                movement_date, product_id, batch_id, batch_no, movement_type,
                reason, qty, reference_no, notes, created_at
            ) VALUES (?, ?, ?, ?, 'OUT', ?, ?, ?, ?, ?)
            """,
            (
                sale_date,
                p["product_id"],
                p["batch_id"],
                p["batch_no"],
                "SALE_EDIT" if edit_sale_id is not None else "SALE",
                total_out,
                invoice_no,
                f"Wholesale Sale ({'Edited' if edit_sale_id is not None else 'New'}) to {cust['shop_name']}",
                now,
            ),
        )

    if paid_now > 0:
        rcp_no = next_sequence_code(conn, "customer_payments", "receipt_no", settings.get("receipt_prefix", "RCP"))
        cur.execute(
            """
            INSERT INTO customer_payments (
                receipt_no, customer_id, sale_id, payment_date, amount,
                payment_mode, reference_no, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rcp_no,
                customer_id,
                sale_id,
                sale_date,
                paid_now,
                payment_mode if payment_mode != "Credit" else "Cash",
                payment_ref,
                f"Payment received at billing for {invoice_no}",
                now,
            ),
        )

    recompute_customer_invoice_statuses(conn, int(customer_id))
    if old_cust_id and int(old_cust_id) != int(customer_id):
        recompute_customer_invoice_statuses(conn, int(old_cust_id))

    if upi_override is not None:
        clean_upi = str(upi_override).strip()
        if clean_upi and clean_upi != (settings.get("upi_id") or "").strip():
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('upi_id', ?)", (clean_upi,))

    return {"ok": True, "sale_id": sale_id, "invoice_no": invoice_no}, None


@app.route("/api/settings/upi", methods=["POST"])
def api_save_bill_upi():
    payload = request.get_json(silent=True) or {}
    upi_id = (payload.get("upi_id") or "").strip()
    qr_image = payload.get("qr_image")
    clear_qr = bool(payload.get("clear_qr"))
    conn = get_db()
    try:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('upi_id', ?)", (upi_id,))
        if clear_qr:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('qr_image', '')")
        elif isinstance(qr_image, str) and qr_image.startswith("data:image/"):
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('qr_image', ?)", (qr_image,))
        conn.commit()
        settings = get_settings(conn)
        return jsonify({"ok": True, "upi_id": settings.get("upi_id", ""), "qr_src": build_invoice_qr_src(settings), "has_custom_qr": bool(settings.get("qr_image"))})
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/sales", methods=["POST"])
def api_create_sale():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        res, err = _save_sale_tx(conn, payload, edit_sale_id=None)
        if err:
            conn.rollback()
            return jsonify({"ok": False, "error": err[0]}), err[1]
        conn.commit()
        return jsonify(res)
    except sqlite3.IntegrityError as e:
        conn.rollback()
        return jsonify({"ok": False, "error": f"Duplicate invoice number or constraint error: {e}"}), 400
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/sales/rate-history")
def api_sale_rate_history():
    customer_id = request.args.get("customer_id", type=int)
    product_id = request.args.get("product_id", type=int)
    if not customer_id:
        return jsonify({"ok": False, "error": "Select a Party (Customer) first."}), 400
    conn = get_db()
    try:
        cust = conn.execute("SELECT id, shop_name FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            return jsonify({"ok": False, "error": "Customer not found."}), 404
        prod = conn.execute("SELECT id, name FROM products WHERE id = ?", (product_id,)).fetchone() if product_id else None

        rows = conn.execute(
            """
            SELECT si.sale_id, s.invoice_no, s.sale_date, si.product_id, si.product_name,
                   si.batch_no, si.qty, si.free_qty, si.mrp, si.rate AS sale_rate, si.discount_pct,
                   si.gst_rate, si.line_total
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE s.customer_id = ?
            ORDER BY s.sale_date DESC, s.id DESC, si.id DESC
            LIMIT 80
            """,
            (customer_id,),
        ).fetchall()
        all_rows = [dict(r) for r in rows]
        for r in all_rows:
            r["sale_date_fmt"] = format_date_display(r.get("sale_date") or "")

        exact = [r for r in all_rows if product_id and int(r.get("product_id") or 0) == product_id][:20]
        other = [r for r in all_rows if not product_id or int(r.get("product_id") or 0) != product_id][:25]
        return jsonify(
            {
                "ok": True,
                "customer_name": cust["shop_name"],
                "product_name": prod["name"] if prod else "",
                "exact_matches": exact,
                "other_history": other,
            }
        )
    finally:
        conn.close()


@app.route("/api/sales/purchase-rate-history")
def api_sale_purchase_rate_history():
    product_id = request.args.get("product_id", type=int)
    batch_id = request.args.get("batch_id", type=int)
    if not product_id:
        return jsonify({"ok": False, "error": "Select a Product in the row first."}), 400
    conn = get_db()
    try:
        prod = conn.execute(
            """
            SELECT id, name, company, pack_size, default_purchase_rate, default_mrp, default_sale_rate, gst_rate
            FROM products WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
        if not prod:
            return jsonify({"ok": False, "error": "Product not found."}), 404

        batch_rows = conn.execute(
            """
            SELECT id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity
            FROM batches
            WHERE product_id = ? AND (quantity > 0 OR id = ?)
            ORDER BY CASE WHEN id = ? THEN 0 ELSE 1 END, expiry_date ASC
            """,
            (product_id, batch_id or -1, batch_id or -1),
        ).fetchall()
        batches = []
        active_batch = None
        for b in batch_rows:
            bd = dict(b)
            bd["expiry_mm_yy"] = format_expiry_mmyy(bd.get("expiry_date") or "")
            bd["is_current"] = bool(batch_id and int(bd["id"]) == batch_id)
            batches.append(bd)
            if bd["is_current"]:
                active_batch = bd

        hist_rows = conn.execute(
            """
            SELECT pi.purchase_id, p.bill_no, p.supplier_invoice_no, p.purchase_date,
                   COALESCE(s.name, 'Supplier') AS supplier_name,
                   pi.batch_no, pi.expiry_date, pi.qty, pi.free_qty,
                   pi.purchase_rate, COALESCE(pi.discount_pct, 0) AS discount_pct,
                   pi.mrp, pi.sale_rate, pi.gst_rate, pi.line_total
            FROM purchase_items pi
            JOIN purchases p ON p.id = pi.purchase_id
            LEFT JOIN suppliers s ON s.id = p.supplier_id
            WHERE pi.product_id = ?
            ORDER BY p.purchase_date DESC, p.id DESC, pi.id DESC
            LIMIT 40
            """,
            (product_id,),
        ).fetchall()
        history = []
        for r in hist_rows:
            d = dict(r)
            d["purchase_date_fmt"] = format_date_display(d.get("purchase_date") or "")
            d["expiry_mm_yy"] = format_expiry_mmyy(d.get("expiry_date") or "")
            q = float(d.get("qty") or 0)
            fr = float(d.get("free_qty") or 0)
            pr = float(d.get("purchase_rate") or 0)
            disc = float(d.get("discount_pct") or 0)
            net_before_gst = q * pr * (1.0 - disc / 100.0)
            d["effective_rate"] = round(net_before_gst / (q + fr), 2) if (q + fr) > 0 else round(pr, 2)
            history.append(d)

        return jsonify(
            {
                "ok": True,
                "product": dict(prod),
                "active_batch": active_batch,
                "batches": batches,
                "purchase_history": history,
            }
        )
    finally:
        conn.close()


@app.route("/api/sales/<int:sale_id>", methods=["PUT"])
def api_update_sale(sale_id):
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        res, err = _save_sale_tx(conn, payload, edit_sale_id=sale_id)
        if err:
            conn.rollback()
            return jsonify({"ok": False, "error": err[0]}), err[1]
        conn.commit()
        return jsonify(res)
    except sqlite3.IntegrityError as e:
        conn.rollback()
        return jsonify({"ok": False, "error": f"Duplicate invoice number or constraint error: {e}"}), 400
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


def _fetch_sale_print_bundle(conn, sale_id: int, copy_label: str = "ORIGINAL"):
    sale = conn.execute(
        """
        SELECT s.*, c.shop_name, c.owner_name, c.phone AS cust_phone, c.address AS cust_address,
               c.city AS cust_city, c.dl_no AS cust_dl, c.gstin AS cust_gstin
        FROM sales s
        JOIN customers c ON c.id = s.customer_id
        WHERE s.id = ?
        """,
        (sale_id,),
    ).fetchone()
    if not sale:
        return None
    items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id ASC", (sale_id,)).fetchall()
    gst_summary = {
        0.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
        5.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
        12.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
        18.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
    }
    for it in items:
        rate = float(it["gst_rate"] or 0)
        entry = gst_summary.setdefault(rate, {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0})
        entry["taxable"] = round(entry["taxable"] + float(it["taxable_amount"]), 2)
        entry["total_gst"] = round(entry["total_gst"] + float(it["gst_amount"]), 2)
        entry["cgst"] = round(entry["total_gst"] / 2.0, 2)
        entry["sgst"] = round(entry["total_gst"] - entry["cgst"], 2)
    return {
        "sale": sale,
        "items": items,
        "gst_summary": sorted(gst_summary.items()),
        "words": amount_to_words_inr(sale["grand_total"]),
        "copy_label": copy_label,
    }


@app.route("/sales/<int:sale_id>/invoice")
def sale_invoice(sale_id):
    conn = get_db()
    try:
        bundle = _fetch_sale_print_bundle(conn, sale_id, "ORIGINAL")
        if not bundle:
            flash("Invoice not found.", "error")
            return redirect(url_for("sales_list"))
        payments = conn.execute(
            "SELECT * FROM customer_payments WHERE sale_id = ? ORDER BY payment_date ASC, id ASC", (sale_id,)
        ).fetchall()
        cust_fin = get_customer_financials(conn, bundle["sale"]["customer_id"])
        recent_bills = conn.execute(
            "SELECT id, invoice_no FROM sales WHERE id != ? ORDER BY id DESC LIMIT 25",
            (sale_id,),
        ).fetchall()
        return render_template(
            "invoice_print.html",
            sale=bundle["sale"],
            items=bundle["items"],
            payments=payments,
            cust_fin=cust_fin,
            gst_summary=bundle["gst_summary"],
            words=bundle["words"],
            recent_bills=[dict(r) for r in recent_bills],
        )
    finally:
        conn.close()


@app.route("/sales/<int:sale_id>/invoice.pdf")
def sale_invoice_pdf(sale_id):
    conn = get_db()
    try:
        bundle = _fetch_sale_print_bundle(conn, sale_id, "ORIGINAL")
        if not bundle:
            flash("Invoice not found.", "error")
            return redirect(url_for("sales_list"))
        settings = get_settings(conn)
        cust_fin = get_customer_financials(conn, bundle["sale"]["customer_id"])
        pdf_bytes = build_sale_invoice_pdf_bytes(bundle, settings, cust_fin)
        safe_inv = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in bundle["sale"]["invoice_no"])
        return Response(
            pdf_bytes,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"inline; filename=GST_Invoice_{safe_inv}.pdf"},
        )
    finally:
        conn.close()


@app.route("/api/sales/<int:sale_id>/whatsapp", methods=["GET", "POST"])
def api_sale_whatsapp_payload(sale_id):
    conn = get_db()
    try:
        bundle = _fetch_sale_print_bundle(conn, sale_id, "ORIGINAL")
        if not bundle:
            return jsonify({"ok": False, "error": "Invoice not found"}), 404
        settings = get_settings(conn)
        cust_fin = get_customer_financials(conn, bundle["sale"]["customer_id"])
        pdf_bytes = build_sale_invoice_pdf_bytes(bundle, settings, cust_fin)
        inv_no = bundle["sale"]["invoice_no"]
        safe_inv = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in inv_no)
        pdf_filename = f"GST_Invoice_{safe_inv}.pdf"

        waba_pid = (settings.get("waba_phone_id") or "").strip()
        waba_tok = (settings.get("waba_token") or "").strip()
        req_json = request.get_json(silent=True) or {}
        phone_override = (req_json.get("phone") or "").strip()
        to_digits = normalize_wa_digits(phone_override or bundle["sale"]["cust_phone"])

        if request.method == "POST" and waba_pid and waba_tok and to_digits:
            caption = (
                f"{settings.get('company_name', 'Medical Wholesaler')}\n"
                f"GST Invoice {inv_no} | Net Amt: Rs. {float(bundle['sale']['grand_total'] or 0):.2f} | "
                f"Due: Rs. {float(bundle['sale']['due_amount'] or 0):.2f}"
            )
            ok_sent, info = send_pdf_via_waba_cloud_api(waba_pid, waba_tok, to_digits, pdf_bytes, pdf_filename, caption)
            if not ok_sent:
                return jsonify({"ok": False, "mode": "waba_error", "error": info}), 502
            return jsonify({"ok": True, "mode": "waba_sent", "phone": to_digits, "message_id": info, "filename": pdf_filename})

        tmp_pdf_path = save_temp_invoice_pdf(inv_no, pdf_bytes)
        pdf_clipboard_copied = False if app.testing else copy_file_to_windows_clipboard(tmp_pdf_path)

        company = {
            "company_name": settings.get("company_name", "Medical Wholesaler Management"),
            "dl_no": settings.get("dl_no", ""),
            "gstin": settings.get("gstin", ""),
            "bcda_no": settings.get("bcda_no", ""),
            "jurisdiction": settings.get("jurisdiction", "LOCAL"),
            "phone": settings.get("phone", ""),
            "address": settings.get("address", ""),
            "upi_id": settings.get("upi_id", ""),
            "qr_src": build_invoice_qr_src(settings),
            "waba_enabled": bool(waba_pid and waba_tok),
        }
        return jsonify(
            {
                "ok": True,
                "mode": "clipboard_pdf",
                "pdf_clipboard_copied": pdf_clipboard_copied,
                "pdf_url": url_for("sale_invoice_pdf", sale_id=sale_id),
                "pdf_filename": pdf_filename,
                "sale": dict(bundle["sale"]),
                "items": [dict(it) for it in bundle["items"]],
                "gst_summary": [[float(r), g] for r, g in bundle["gst_summary"]],
                "words": bundle["words"],
                "cust_fin": cust_fin,
                "company": company,
            }
        )
    finally:
        conn.close()


@app.route("/api/customers/<int:customer_id>/phone", methods=["POST"])
def api_customer_update_phone(customer_id):
    payload = request.get_json(silent=True) or {}
    phone = (payload.get("phone") or "").strip()
    if not phone:
        return jsonify({"ok": False, "error": "Phone number required"}), 400
    conn = get_db()
    try:
        conn.execute("UPDATE customers SET phone = ? WHERE id = ?", (phone, customer_id))
        conn.commit()
        return jsonify({"ok": True, "phone": phone})
    finally:
        conn.close()


@app.route("/sales/print-two")
def sales_print_two():
    ids_raw = request.args.get("ids", "")
    single_id = request.args.get("sale_id", "")
    pair_id = request.args.get("pair_id", "")
    copy_mode = request.args.get("copy", "") == "1"

    req_items = []
    if ids_raw:
        for part in ids_raw.split(","):
            if part.strip().isdigit():
                req_items.append((int(part.strip()), "ORIGINAL"))
    elif single_id.isdigit():
        sid = int(single_id)
        req_items.append((sid, "ORIGINAL"))
        if pair_id.isdigit():
            req_items.append((int(pair_id), "ORIGINAL"))
        elif copy_mode:
            req_items.append((sid, "DUPLICATE"))

    if not req_items:
        flash("Select at least one invoice to print.", "error")
        return redirect(url_for("sales_list"))

    conn = get_db()
    try:
        bundles = []
        for sid, lbl in req_items:
            b = _fetch_sale_print_bundle(conn, sid, lbl)
            if b:
                bundles.append(b)
        if not bundles:
            flash("No valid invoices found for printing.", "error")
            return redirect(url_for("sales_list"))
        pairs = [bundles[i : i + 2] for i in range(0, len(bundles), 2)]
        return render_template("invoice_print_two.html", pairs=pairs, total_bills=len(bundles))
    finally:
        conn.close()


def _parse_bulk_ids(req):
    vals = req.form.getlist("ids")
    out = []
    for v in vals:
        for part in str(v).split(","):
            part = part.strip()
            if part.isdigit():
                out.append(int(part))
    return out


def _delete_sale_tx(conn, sale_id: int):
    sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
    if not sale:
        return None
    items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()
    now = now_str()
    for it in items:
        if it["batch_id"]:
            restore_qty = round(float(it["qty"]) + float(it["free_qty"] or 0), 3)
            conn.execute("UPDATE batches SET quantity = quantity + ? WHERE id = ?", (restore_qty, it["batch_id"]))
            conn.execute(
                """
                INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                VALUES (?, ?, ?, ?, 'IN', 'SALES_RETURN', ?, ?, ?, ?)
                """,
                (today_str(), it["product_id"], it["batch_id"], it["batch_no"], restore_qty, sale["invoice_no"], f"Reversed deleted invoice {sale['invoice_no']}", now),
            )
    conn.execute("DELETE FROM customer_payments WHERE sale_id = ?", (sale_id,))
    conn.execute("DELETE FROM sales WHERE id = ?", (sale_id,))
    recompute_customer_invoice_statuses(conn, sale["customer_id"])
    return sale["invoice_no"]


@app.route("/sales/<int:sale_id>/delete", methods=["POST"])
def sale_delete(sale_id):
    conn = get_db()
    try:
        inv_no = _delete_sale_tx(conn, sale_id)
        if not inv_no:
            flash("Invoice not found.", "error")
            return redirect(url_for("sales_list"))
        conn.commit()
        flash(f"Invoice {inv_no} deleted and stock restored.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Could not delete invoice: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("sales_list"))


@app.route("/sales/bulk-delete", methods=["POST"])
def sales_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one invoice to delete.", "error")
        return redirect(url_for("sales_list"))
    conn = get_db()
    try:
        deleted = 0
        for sid in ids:
            if _delete_sale_tx(conn, sid):
                deleted += 1
        conn.commit()
        flash(f"Deleted {deleted} invoice(s) and restored batch stock.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("sales_list"))


# ============================================================
# PURCHASES (STOCK-IN FROM SUPPLIERS) & SUPPLIERS
# ============================================================
@app.route("/purchases")
def purchases_list():
    status_filter = request.args.get("status", "ALL")
    supplier_id = request.args.get("supplier_id", "")
    q = request.args.get("q", "").strip()
    from_date = request.args.get("from_date", "")
    to_date = request.args.get("to_date", "")

    conn = get_db()
    try:
        sql = """
            SELECT p.*, s.name AS supplier_name, s.phone AS supplier_phone,
                   (SELECT COUNT(*) FROM purchase_items pi WHERE pi.purchase_id = p.id) AS item_count
            FROM purchases p
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE 1=1
        """
        params = []
        if status_filter in ("PAID", "PARTIAL", "UNPAID"):
            sql += " AND p.payment_status = ?"
            params.append(status_filter)
        if supplier_id:
            sql += " AND p.supplier_id = ?"
            params.append(supplier_id)
        if from_date:
            sql += " AND p.purchase_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND p.purchase_date <= ?"
            params.append(to_date)
        if q:
            sql += " AND (p.bill_no LIKE ? OR p.supplier_invoice_no LIKE ? OR s.name LIKE ?)"
            params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        sql += " ORDER BY p.purchase_date DESC, p.id DESC"

        raw_purchases = conn.execute(sql, params).fetchall()
        purchases = []
        for r in raw_purchases:
            d = dict(r)
            d["due_amount"] = round(max(0.0, float(d["grand_total"] or 0) - float(d["paid_amount"] or 0)), 2)
            purchases.append(d)

        suppliers = conn.execute(
            """
            SELECT s.*,
                   COALESCE((SELECT SUM(p.grand_total) FROM purchases p WHERE p.supplier_id = s.id), 0) AS total_purchased,
                   COALESCE((SELECT COUNT(*) FROM purchases p WHERE p.supplier_id = s.id), 0) AS bill_count
            FROM suppliers s
            ORDER BY s.name ASC
            """
        ).fetchall()

        totals = {
            "count": len(purchases),
            "grand_total": round(sum(float(p["grand_total"] or 0) for p in purchases), 2),
            "paid_amount": round(sum(float(p["paid_amount"] or 0) for p in purchases), 2),
            "due_amount": round(sum(float(p["due_amount"] or 0) for p in purchases), 2),
        }
        return render_template(
            "purchases.html",
            purchases=purchases,
            suppliers=suppliers,
            totals=totals,
            total_purchase_amt=totals["grand_total"],
            filters={
                "status": status_filter,
                "supplier_id": supplier_id,
                "q": q,
                "from_date": from_date,
                "to_date": to_date,
            },
        )
    finally:
        conn.close()


@app.route("/purchases/new")
def purchase_new():
    conn = get_db()
    try:
        settings = get_settings(conn)
        next_bill = next_sequence_code(conn, "purchases", "bill_no", settings.get("purchase_prefix", "PUR"))
        suppliers = [dict(r) for r in conn.execute("SELECT * FROM suppliers ORDER BY name ASC").fetchall()]
        products = [dict(r) for r in conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name ASC").fetchall()]
        return render_template(
            "purchase_new.html",
            next_bill=next_bill,
            suppliers=suppliers,
            products=products,
            edit_purchase=None,
            edit_items=[],
        )
    finally:
        conn.close()


@app.route("/purchases/<int:purchase_id>/edit")
def purchase_edit(purchase_id):
    conn = get_db()
    try:
        pur = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
        if not pur:
            flash("Purchase bill not found.", "error")
            return redirect(url_for("purchases_list"))
        suppliers = [dict(r) for r in conn.execute("SELECT * FROM suppliers ORDER BY name ASC").fetchall()]
        products = [dict(r) for r in conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name ASC").fetchall()]
        edit_items = [
            dict(r)
            for r in conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ? ORDER BY id ASC", (purchase_id,)).fetchall()
        ]
        return render_template(
            "purchase_new.html",
            next_bill=pur["bill_no"],
            suppliers=suppliers,
            products=products,
            edit_purchase=dict(pur),
            edit_items=edit_items,
        )
    finally:
        conn.close()


def _reverse_purchase_stock(conn, purchase_id: int, bill_no: str, log_reason: str = "PURCHASE_REVERSAL"):
    old_items = conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ?", (purchase_id,)).fetchall()
    now = now_str()
    for oit in old_items:
        rev_qty = round(float(oit["qty"] or 0) + float(oit["free_qty"] or 0), 3)
        if oit["batch_id"] and rev_qty > 0:
            conn.execute(
                "UPDATE batches SET quantity = MAX(0, quantity - ?) WHERE id = ?",
                (rev_qty, oit["batch_id"]),
            )
            if log_reason:
                conn.execute(
                    """
                    INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                    VALUES (?, ?, ?, ?, 'OUT', ?, ?, ?, ?, ?)
                    """,
                    (today_str(), oit["product_id"], oit["batch_id"], oit["batch_no"], log_reason, rev_qty, bill_no, f"Reversed purchase bill {bill_no}", now),
                )


def _save_purchase_tx(conn, payload, edit_purchase_id=None):
    supplier_id = payload.get("supplier_id")
    supplier_invoice_no = (payload.get("supplier_invoice_no") or "").strip()
    purchase_date = payload.get("purchase_date") or today_str()
    payment_mode = payload.get("payment_mode") or "Bank Transfer"
    tax_type = payload.get("tax_type") or "CGST_SGST"
    bill_discount = round(max(0.0, float(payload.get("bill_discount") or 0)), 2)
    paid_amount = round(float(payload.get("paid_amount") or 0), 2)
    notes = (payload.get("notes") or "").strip()
    items = payload.get("items") or []

    if not supplier_id:
        return None, ("Please select a supplier.", 400)
    if not items:
        return None, ("Please add at least one medicine item.", 400)

    settings = get_settings(conn)
    sup = conn.execute("SELECT id, name FROM suppliers WHERE id = ?", (supplier_id,)).fetchone()
    if not sup:
        return None, ("Supplier not found.", 404)

    now = now_str()
    if edit_purchase_id is not None:
        old_pur = conn.execute("SELECT * FROM purchases WHERE id = ?", (edit_purchase_id,)).fetchone()
        if not old_pur:
            return None, ("Purchase bill not found.", 404)
        bill_no = (payload.get("bill_no") or "").strip() or old_pur["bill_no"]
        _reverse_purchase_stock(conn, edit_purchase_id, old_pur["bill_no"], log_reason="")
        conn.execute("DELETE FROM purchase_items WHERE purchase_id = ?", (edit_purchase_id,))
        conn.execute(
            "DELETE FROM stock_movements WHERE reference_no = ? AND reason IN ('PURCHASE', 'PURCHASE_EDIT')",
            (old_pur["bill_no"],),
        )
    else:
        bill_no = (payload.get("bill_no") or "").strip() or next_sequence_code(
            conn, "purchases", "bill_no", settings.get("purchase_prefix", "PUR")
        )

    subtotal = 0.0
    discount_total = 0.0
    tax_total = 0.0
    prepared = []
    for idx, it in enumerate(items, start=1):
        pid = int(it.get("product_id") or 0)
        batch_no = (it.get("batch_no") or "").strip().upper()
        expiry_date = normalize_expiry_ym(it.get("expiry_date") or "")
        qty = round(float(it.get("qty") or 0), 3)
        free_qty = round(float(it.get("free_qty") or 0), 3)
        prate = float(it.get("purchase_rate") or 0)
        disc_pct = float(it.get("discount_pct") or 0)
        mrp = float(it.get("mrp") or 0)
        srate = float(it.get("sale_rate") or 0)
        gst_rate = float(it.get("gst_rate") or 0)

        if pid <= 0 or not batch_no or not expiry_date or qty <= 0:
            return None, (f"Row {idx}: Product, Batch No, Expiry, and Qty are required.", 400)
        prod = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        if not prod:
            return None, (f"Row {idx}: Product not found.", 400)

        gross = round(qty * prate, 2)
        disc_amt = round(gross * disc_pct / 100.0, 2)
        taxable = round(gross - disc_amt, 2)
        gst_amt = round(taxable * gst_rate / 100.0, 2)
        ltotal = round(taxable + gst_amt, 2)
        subtotal += gross
        discount_total += disc_amt
        tax_total += gst_amt

        prepared.append(
            {
                "product_id": pid,
                "product_name": prod["name"],
                "pack_size": (it.get("pack_size") or prod["pack_size"] or "").strip(),
                "batch_no": batch_no,
                "expiry_date": expiry_date,
                "qty": qty,
                "free_qty": max(0.0, free_qty),
                "purchase_rate": prate,
                "discount_pct": disc_pct,
                "mrp": mrp,
                "sale_rate": srate,
                "gst_rate": gst_rate,
                "gst_amount": gst_amt,
                "line_total": ltotal,
            }
        )

    grand_total = round(max(0.0, subtotal - discount_total + tax_total - bill_discount), 2)
    paid_amount = max(0.0, min(paid_amount, grand_total))
    pstatus = "PAID" if (grand_total - paid_amount) <= 0.01 else ("PARTIAL" if paid_amount > 0.01 else "UNPAID")

    cur = conn.cursor()
    if edit_purchase_id is not None:
        cur.execute(
            """
            UPDATE purchases
            SET bill_no=?, supplier_invoice_no=?, purchase_date=?, supplier_id=?,
                subtotal=?, discount_total=?, bill_discount=?, tax_total=?, tax_type=?,
                grand_total=?, paid_amount=?, payment_status=?, payment_mode=?, notes=?
            WHERE id=?
            """,
            (
                bill_no,
                supplier_invoice_no,
                purchase_date,
                supplier_id,
                round(subtotal, 2),
                round(discount_total, 2),
                bill_discount,
                round(tax_total, 2),
                tax_type,
                grand_total,
                paid_amount,
                pstatus,
                payment_mode,
                notes,
                edit_purchase_id,
            ),
        )
        pur_id = edit_purchase_id
    else:
        cur.execute(
            """
            INSERT INTO purchases (
                bill_no, supplier_invoice_no, purchase_date, supplier_id,
                subtotal, discount_total, bill_discount, tax_total, tax_type,
                grand_total, paid_amount, payment_status, payment_mode, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bill_no,
                supplier_invoice_no,
                purchase_date,
                supplier_id,
                round(subtotal, 2),
                round(discount_total, 2),
                bill_discount,
                round(tax_total, 2),
                tax_type,
                grand_total,
                paid_amount,
                pstatus,
                payment_mode,
                notes,
                now,
            ),
        )
        pur_id = cur.lastrowid

    for p in prepared:
        add_qty = round(p["qty"] + p["free_qty"], 3)
        existing = cur.execute(
            "SELECT id FROM batches WHERE product_id = ? AND batch_no = ?",
            (p["product_id"], p["batch_no"]),
        ).fetchone()
        if existing:
            bid = existing["id"]
            cur.execute(
                """
                UPDATE batches
                SET quantity = quantity + ?, expiry_date = ?, mrp = ?, purchase_rate = ?, sale_rate = ?
                WHERE id = ?
                """,
                (add_qty, p["expiry_date"], p["mrp"], p["purchase_rate"], p["sale_rate"], bid),
            )
        else:
            cur.execute(
                """
                INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (p["product_id"], p["batch_no"], p["expiry_date"], p["mrp"], p["purchase_rate"], p["sale_rate"], add_qty, now),
            )
            bid = cur.lastrowid

        cur.execute(
            """
            UPDATE products
            SET default_mrp = ?, default_purchase_rate = ?, default_sale_rate = ?, gst_rate = ?
            WHERE id = ?
            """,
            (p["mrp"], p["purchase_rate"], p["sale_rate"], p["gst_rate"], p["product_id"]),
        )

        cur.execute(
            """
            INSERT INTO purchase_items (
                purchase_id, product_id, batch_id, product_name, pack_size, batch_no, expiry_date,
                qty, free_qty, purchase_rate, discount_pct, mrp, sale_rate, gst_rate, gst_amount, line_total
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pur_id,
                p["product_id"],
                bid,
                p["product_name"],
                p["pack_size"],
                p["batch_no"],
                p["expiry_date"],
                p["qty"],
                p["free_qty"],
                p["purchase_rate"],
                p["discount_pct"],
                p["mrp"],
                p["sale_rate"],
                p["gst_rate"],
                p["gst_amount"],
                p["line_total"],
            ),
        )

        cur.execute(
            """
            INSERT INTO stock_movements (
                movement_date, product_id, batch_id, batch_no, movement_type,
                reason, qty, reference_no, notes, created_at
            ) VALUES (?, ?, ?, ?, 'IN', ?, ?, ?, ?, ?)
            """,
            (
                purchase_date,
                p["product_id"],
                bid,
                p["batch_no"],
                "PURCHASE_EDIT" if edit_purchase_id is not None else "PURCHASE",
                add_qty,
                bill_no,
                f"Purchase ({'Edited' if edit_purchase_id is not None else 'New'}) from {sup['name']} ({supplier_invoice_no or bill_no})",
                now,
            ),
        )

    return {"ok": True, "purchase_id": pur_id, "bill_no": bill_no}, None


@app.route("/api/purchases", methods=["POST"])
def api_create_purchase():
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        res, err = _save_purchase_tx(conn, payload, edit_purchase_id=None)
        if err:
            conn.rollback()
            return jsonify({"ok": False, "error": err[0]}), err[1]
        conn.commit()
        return jsonify(res)
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/purchases/<int:purchase_id>", methods=["PUT"])
def api_update_purchase(purchase_id):
    payload = request.get_json(silent=True) or {}
    conn = get_db()
    try:
        res, err = _save_purchase_tx(conn, payload, edit_purchase_id=purchase_id)
        if err:
            conn.rollback()
            return jsonify({"ok": False, "error": err[0]}), err[1]
        conn.commit()
        return jsonify(res)
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/purchases/<int:purchase_id>/delete", methods=["POST"])
def purchase_delete(purchase_id):
    conn = get_db()
    try:
        pur = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
        if not pur:
            flash("Purchase bill not found.", "error")
            return redirect(url_for("purchases_list"))
        _reverse_purchase_stock(conn, purchase_id, pur["bill_no"], log_reason="PURCHASE_DELETE")
        conn.execute("DELETE FROM purchase_items WHERE purchase_id = ?", (purchase_id,))
        conn.execute("DELETE FROM purchases WHERE id = ?", (purchase_id,))
        conn.commit()
        flash(f"Purchase bill {pur['bill_no']} deleted and batch stock reversed.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Could not delete purchase bill: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("purchases_list"))


@app.route("/purchases/bulk-delete", methods=["POST"])
def purchases_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one purchase bill to delete.", "error")
        return redirect(url_for("purchases_list"))
    conn = get_db()
    try:
        deleted = 0
        for pid in ids:
            pur = conn.execute("SELECT * FROM purchases WHERE id = ?", (pid,)).fetchone()
            if pur:
                _reverse_purchase_stock(conn, pid, pur["bill_no"], log_reason="PURCHASE_DELETE")
                conn.execute("DELETE FROM purchase_items WHERE purchase_id = ?", (pid,))
                conn.execute("DELETE FROM purchases WHERE id = ?", (pid,))
                deleted += 1
        conn.commit()
        flash(f"Deleted {deleted} purchase bill(s) and reversed stock.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("purchases_list"))


@app.route("/purchases/<int:purchase_id>")
def purchase_detail(purchase_id):
    conn = get_db()
    try:
        pur = conn.execute(
            """
            SELECT p.*, s.name AS supplier_name, s.phone AS supplier_phone,
                   s.address AS supplier_address, s.dl_no AS supplier_dl, s.gstin AS supplier_gstin
            FROM purchases p
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE p.id = ?
            """,
            (purchase_id,),
        ).fetchone()
        if not pur:
            flash("Purchase bill not found.", "error")
            return redirect(url_for("purchases_list"))
        raw_items = conn.execute(
            """
            SELECT pi.*, COALESCE(pr.hsn_code, '') AS hsn_code, COALESCE(pr.company, '') AS mfg
            FROM purchase_items pi
            LEFT JOIN products pr ON pr.id = pi.product_id
            WHERE pi.purchase_id = ?
            ORDER BY pi.id ASC
            """,
            (purchase_id,),
        ).fetchall()
        gst_summary = {
            0.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
            5.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
            12.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
            18.0: {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0},
        }
        items = []
        for r in raw_items:
            d = dict(r)
            gross = round(float(d["qty"] or 0) * float(d["purchase_rate"] or 0), 2)
            disc_amt = round(gross * float(d["discount_pct"] or 0) / 100.0, 2)
            taxable = round(gross - disc_amt, 2)
            d["gross_amount"] = gross
            d["rate"] = float(d["purchase_rate"] or 0)
            items.append(d)
            rate = float(d["gst_rate"] or 0)
            entry = gst_summary.setdefault(rate, {"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total_gst": 0.0})
            entry["taxable"] = round(entry["taxable"] + taxable, 2)
            entry["total_gst"] = round(entry["total_gst"] + float(d["gst_amount"] or 0), 2)
            entry["cgst"] = round(entry["total_gst"] / 2.0, 2)
            entry["sgst"] = round(entry["total_gst"] - entry["cgst"], 2)

        pur_dict = dict(pur)
        pur_dict["due_amount"] = round(max(0.0, float(pur_dict["grand_total"] or 0) - float(pur_dict["paid_amount"] or 0)), 2)
        return render_template(
            "purchase_detail.html",
            pur=pur_dict,
            items=items,
            gst_summary=sorted(gst_summary.items()),
            words=amount_to_words_inr(pur_dict["grand_total"]),
        )
    finally:
        conn.close()


@app.route("/suppliers/save", methods=["POST"])
def supplier_save():
    sup_id = request.form.get("id", "").strip()
    name = request.form.get("name", "").strip()
    if not name:
        flash("Supplier name is required.", "error")
        return redirect(url_for("purchases_list"))

    fields = (
        name,
        request.form.get("contact_person", "").strip(),
        request.form.get("phone", "").strip(),
        request.form.get("email", "").strip(),
        request.form.get("address", "").strip(),
        request.form.get("dl_no", "").strip(),
        request.form.get("gstin", "").strip(),
        request.form.get("notes", "").strip(),
    )
    conn = get_db()
    try:
        if sup_id:
            conn.execute(
                """
                UPDATE suppliers
                SET name=?, contact_person=?, phone=?, email=?, address=?, dl_no=?, gstin=?, notes=?
                WHERE id=?
                """,
                (*fields, sup_id),
            )
            flash("Supplier details updated.", "success")
        else:
            conn.execute(
                """
                INSERT INTO suppliers (name, contact_person, phone, email, address, dl_no, gstin, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now_str()),
            )
            flash(f"Supplier '{name}' added.", "success")
        conn.commit()
    finally:
        conn.close()
    return redirect(request.form.get("next") or url_for("purchases_list"))


@app.route("/api/suppliers/save", methods=["POST"])
def api_supplier_save():
    payload = request.get_json(silent=True) or {}
    sup_id = payload.get("id")
    name = (payload.get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "Supplier name is required."}), 400

    fields = (
        name,
        (payload.get("contact_person") or "").strip(),
        (payload.get("phone") or "").strip(),
        (payload.get("email") or "").strip(),
        (payload.get("address") or "").strip(),
        (payload.get("dl_no") or "").strip(),
        (payload.get("gstin") or "").strip(),
        (payload.get("notes") or "").strip(),
    )
    conn = get_db()
    try:
        if sup_id:
            conn.execute(
                """
                UPDATE suppliers
                SET name=?, contact_person=?, phone=?, email=?, address=?, dl_no=?, gstin=?, notes=?
                WHERE id=?
                """,
                (*fields, int(sup_id)),
            )
            sid = int(sup_id)
        else:
            cur = conn.execute(
                """
                INSERT INTO suppliers (name, contact_person, phone, email, address, dl_no, gstin, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now_str()),
            )
            sid = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM suppliers WHERE id = ?", (sid,)).fetchone()
        return jsonify({"ok": True, "supplier": dict(row)})
    finally:
        conn.close()


# ============================================================
# INVENTORY & BATCHES
# ============================================================
@app.route("/inventory")
def inventory():
    q = request.args.get("q", "").strip().lower()
    stock_filter = request.args.get("filter", "all")
    category_filter = request.args.get("category", "")

    conn = get_db()
    try:
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)

        products_raw = conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name ASC").fetchall()
        batches_raw = conn.execute("SELECT * FROM batches ORDER BY expiry_date ASC").fetchall()

        batches_by_prod = {}
        for b in batches_raw:
            bd = dict(b)
            bd["exp_status"] = expiry_status(b["expiry_date"], alert_days)
            bd["days_left"] = days_to_expiry(b["expiry_date"])
            batches_by_prod.setdefault(b["product_id"], []).append(bd)

        products = []
        summary = {"total_skus": 0, "total_units": 0, "low_stock": 0, "expiring": 0, "stock_value": 0.0}

        for p in products_raw:
            pd = dict(p)
            p_batches = batches_by_prod.get(p["id"], [])
            active_batches = [b for b in p_batches if b["quantity"] > 0]
            total_qty = sum(b["quantity"] for b in active_batches)
            cost_val = round(sum(b["quantity"] * float(b["purchase_rate"] or 0) for b in active_batches), 2)
            has_expired = any(b["exp_status"] == "expired" for b in active_batches)
            has_expiring = any(b["exp_status"] == "expiring" for b in active_batches)
            is_low = total_qty <= int(p["min_stock"] or 0)
            nearest_exp = active_batches[0]["expiry_date"] if active_batches else ""

            pd["batches"] = p_batches
            pd["active_batches"] = active_batches
            pd["total_qty"] = total_qty
            pd["cost_val"] = cost_val
            pd["has_expired"] = has_expired
            pd["has_expiring"] = has_expiring
            pd["is_low"] = is_low
            pd["nearest_exp"] = nearest_exp

            summary["total_skus"] += 1
            summary["total_units"] += total_qty
            summary["stock_value"] = round(summary["stock_value"] + cost_val, 2)
            if is_low:
                summary["low_stock"] += 1
            if has_expired or has_expiring:
                summary["expiring"] += 1

            # Filtering
            if q and not (
                q in (p["name"] or "").lower()
                or q in (p["generic_name"] or "").lower()
                or q in (p["company"] or "").lower()
                or any(q in b["batch_no"].lower() for b in p_batches)
            ):
                continue
            if category_filter and p["category"] != category_filter:
                continue
            if stock_filter == "low" and not is_low:
                continue
            if stock_filter == "out" and total_qty > 0:
                continue
            if stock_filter == "expiring" and not has_expiring:
                continue
            if stock_filter == "expired" and not has_expired:
                continue

            products.append(pd)

        categories = sorted({p["category"] for p in products_raw if p["category"]})
        return render_template(
            "inventory.html",
            products=products,
            summary=summary,
            categories=categories,
            filters={"q": request.args.get("q", ""), "filter": stock_filter, "category": category_filter},
        )
    finally:
        conn.close()


@app.route("/products/save", methods=["POST"])
def product_save():
    prod_id = request.form.get("id", "").strip()
    name = request.form.get("name", "").strip()
    if not name:
        flash("Medicine name is required.", "error")
        return redirect(url_for("inventory"))

    fields = (
        name,
        request.form.get("generic_name", "").strip(),
        request.form.get("company", "").strip(),
        request.form.get("category", "Tablet").strip(),
        request.form.get("pack_size", "10x10 Tab").strip(),
        request.form.get("hsn_code", "30049099").strip(),
        float(request.form.get("gst_rate") or 12),
        int(request.form.get("min_stock") or 20),
        float(request.form.get("default_mrp") or 0),
        float(request.form.get("default_purchase_rate") or 0),
        float(request.form.get("default_sale_rate") or 0),
        request.form.get("rack_location", "").strip(),
    )

    conn = get_db()
    try:
        now = now_str()
        if prod_id:
            conn.execute(
                """
                UPDATE products
                SET name=?, generic_name=?, company=?, category=?, pack_size=?, hsn_code=?,
                    gst_rate=?, min_stock=?, default_mrp=?, default_purchase_rate=?,
                    default_sale_rate=?, rack_location=?
                WHERE id=?
                """,
                (*fields, prod_id),
            )
            flash(f"Medicine '{name}' updated.", "success")
        else:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO products (
                    name, generic_name, company, category, pack_size, hsn_code,
                    gst_rate, min_stock, default_mrp, default_purchase_rate,
                    default_sale_rate, rack_location, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now),
            )
            new_pid = cur.lastrowid

            # Optional initial opening batch
            init_batch = request.form.get("init_batch_no", "").strip().upper()
            init_exp = normalize_expiry_ym(request.form.get("init_expiry", "").strip())
            init_qty = round(float(request.form.get("init_qty") or 0), 3)
            if init_batch and init_exp and init_qty > 0:
                cur.execute(
                    """
                    INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (new_pid, init_batch, init_exp, fields[8], fields[9], fields[10], init_qty, now),
                )
                bid = cur.lastrowid
                cur.execute(
                    """
                    INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                    VALUES (?, ?, ?, ?, 'IN', 'OPENING_STOCK', ?, 'OPN-STOCK', 'Initial stock added with product', ?)
                    """,
                    (today_str(), new_pid, bid, init_batch, init_qty, now),
                )
            flash(f"Medicine '{name}' added to inventory.", "success")
        conn.commit()
    except Exception as e:
        conn.rollback()
        flash(f"Error saving medicine: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("inventory"))


@app.route("/api/products/quick", methods=["POST"])
def api_quick_product():
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    if not name:
        return jsonify({"ok": False, "error": "Medicine name is required."}), 400

    pack_size = (payload.get("pack_size") or "10S").strip()
    company = (payload.get("company") or "").strip()
    hsn_code = (payload.get("hsn_code") or "30049099").strip()
    category = (payload.get("category") or "Tablets").strip()
    gst_rate = float(payload.get("gst_rate") or 5)
    min_stock = int(float(payload.get("min_stock") or 10))
    mrp = float(payload.get("default_mrp") or payload.get("mrp") or 0)
    prate = float(payload.get("default_purchase_rate") or payload.get("purchase_rate") or 0)
    srate = float(payload.get("default_sale_rate") or payload.get("sale_rate") or 0)
    batch_no = (payload.get("batch_no") or "").strip().upper()
    expiry_date = normalize_expiry_ym(payload.get("expiry_date") or "")
    qty = round(float(payload.get("qty") or 0), 3)

    conn = get_db()
    try:
        now = now_str()
        existing = conn.execute(
            "SELECT * FROM products WHERE LOWER(name) = LOWER(?)", (name,)
        ).fetchone()
        if existing:
            pid = existing["id"]
            if not existing["is_active"]:
                conn.execute("UPDATE products SET is_active = 1 WHERE id = ?", (pid,))
        else:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO products (
                    name, generic_name, company, category, pack_size, hsn_code,
                    gst_rate, min_stock, default_mrp, default_purchase_rate,
                    default_sale_rate, rack_location, is_active, created_at
                ) VALUES (?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 1, ?)
                """,
                (name, company, category, pack_size, hsn_code, gst_rate, min_stock, mrp, prate, srate, now),
            )
            pid = cur.lastrowid

        if batch_no and expiry_date and qty > 0:
            eb = conn.execute("SELECT * FROM batches WHERE product_id = ? AND batch_no = ?", (pid, batch_no)).fetchone()
            if eb:
                bid = eb["id"]
                conn.execute(
                    "UPDATE batches SET quantity = quantity + ?, expiry_date = ?, mrp = ?, purchase_rate = ?, sale_rate = ? WHERE id = ?",
                    (qty, expiry_date, mrp, prate, srate, bid),
                )
            else:
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, batch_no, expiry_date, mrp, prate, srate, qty, now),
                )
                bid = cur.lastrowid
            conn.execute(
                """
                INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                VALUES (?, ?, ?, ?, 'IN', 'OPENING_STOCK', ?, 'QUICK-ADD', ?, ?)
                """,
                (today_str(), pid, bid, batch_no, qty, f"Quick-added stock for {name}", now),
            )

        conn.commit()
        prod = dict(conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone())
        batches = [
            dict(b)
            for b in conn.execute("SELECT * FROM batches WHERE product_id = ? AND quantity > 0 ORDER BY expiry_date ASC", (pid,)).fetchall()
        ]
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        for b in batches:
            b["exp_status"] = expiry_status(b["expiry_date"], alert_days)
        prod["batches"] = batches
        prod["total_stock"] = sum(float(b["quantity"]) for b in batches)
        return jsonify({"ok": True, "product": prod})
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/batches/quick-add", methods=["POST"])
def api_quick_batch_add():
    payload = request.get_json(silent=True) or {}
    product_id = payload.get("product_id")
    try:
        product_id = int(product_id)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Select a valid product first."}), 400

    batch_no = (payload.get("batch_no") or "").strip().upper()
    expiry_raw = (payload.get("expiry_date") or "").strip()
    expiry_date = normalize_expiry_ym(expiry_raw) if expiry_raw else ""
    try:
        qty = round(float(payload.get("qty") or 0), 3)
    except (TypeError, ValueError):
        qty = 0.0

    if not batch_no:
        return jsonify({"ok": False, "error": "Batch number is required."}), 400
    if not expiry_date:
        return jsonify({"ok": False, "error": "Expiry date (MM/YY or YYYY-MM) is required."}), 400
    if qty <= 0:
        return jsonify({"ok": False, "error": "Quantity must be greater than 0."}), 400

    mrp = float(payload.get("mrp") or 0)
    prate = float(payload.get("purchase_rate") or 0)
    srate = float(payload.get("sale_rate") or 0)

    conn = get_db()
    try:
        prod_row = conn.execute("SELECT * FROM products WHERE id = ? AND is_active = 1", (product_id,)).fetchone()
        if not prod_row:
            return jsonify({"ok": False, "error": "Product not found."}), 404

        if mrp <= 0:
            mrp = float(prod_row["default_mrp"] or 0)
        if prate <= 0:
            prate = float(prod_row["default_purchase_rate"] or 0)
        if srate <= 0:
            srate = float(prod_row["default_sale_rate"] or 0)

        now = now_str()
        existing_batch = conn.execute(
            "SELECT * FROM batches WHERE product_id = ? AND UPPER(batch_no) = ?",
            (product_id, batch_no),
        ).fetchone()
        if existing_batch:
            bid = existing_batch["id"]
            conn.execute(
                """
                UPDATE batches
                SET quantity = ROUND(COALESCE(quantity, 0) + ?, 3),
                    expiry_date = ?,
                    mrp = CASE WHEN ? > 0 THEN ? ELSE mrp END,
                    purchase_rate = CASE WHEN ? > 0 THEN ? ELSE purchase_rate END,
                    sale_rate = CASE WHEN ? > 0 THEN ? ELSE sale_rate END
                WHERE id = ?
                """,
                (qty, expiry_date, mrp, mrp, prate, prate, srate, srate, bid),
            )
        else:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (product_id, batch_no, expiry_date, mrp, prate, srate, qty, now),
            )
            bid = cur.lastrowid

        conn.execute(
            """
            UPDATE products
            SET default_mrp = CASE WHEN ? > 0 THEN ? ELSE default_mrp END,
                default_purchase_rate = CASE WHEN ? > 0 THEN ? ELSE default_purchase_rate END,
                default_sale_rate = CASE WHEN ? > 0 THEN ? ELSE default_sale_rate END
            WHERE id = ?
            """,
            (mrp, mrp, prate, prate, srate, srate, product_id),
        )
        conn.execute(
            """
            INSERT INTO stock_movements (
                movement_date, product_id, batch_id, batch_no,
                movement_type, reason, qty, reference_no, notes, created_at
            ) VALUES (?, ?, ?, ?, 'IN', 'QUICK_BATCH_ADD', ?, 'BILL-F5', ?, ?)
            """,
            (today_str(), product_id, bid, batch_no, qty, f"Added during Sale Billing (F5) for {prod_row['name']}", now),
        )
        conn.commit()

        prod = dict(conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone())
        batches = [
            dict(b)
            for b in conn.execute(
                "SELECT * FROM batches WHERE product_id = ? AND quantity > 0 ORDER BY expiry_date ASC",
                (product_id,),
            ).fetchall()
        ]
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        for b in batches:
            b["exp_status"] = expiry_status(b["expiry_date"], alert_days)
        prod["batches"] = batches
        prod["total_stock"] = sum(float(b["quantity"]) for b in batches)
        return jsonify({"ok": True, "batch_id": bid, "batch_no": batch_no, "product": prod})
    except Exception as e:
        conn.rollback()
        return jsonify({"ok": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/products/<int:product_id>/delete", methods=["POST"])
def product_delete(product_id):
    conn = get_db()
    try:
        prod = conn.execute("SELECT name FROM products WHERE id = ?", (product_id,)).fetchone()
        if not prod:
            flash("Medicine not found.", "error")
            return redirect(url_for("inventory"))
        conn.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
        conn.commit()
        flash(f"Medicine '{prod['name']}' deleted from active catalog.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Could not delete medicine: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("inventory"))


@app.route("/products/bulk-delete", methods=["POST"])
def products_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one medicine to delete.", "error")
        return redirect(url_for("inventory"))
    conn = get_db()
    try:
        placeholders = ",".join("?" for _ in ids)
        cur = conn.execute(f"UPDATE products SET is_active = 0 WHERE id IN ({placeholders})", ids)
        conn.commit()
        flash(f"Removed {cur.rowcount} medicine(s) from active inventory.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("inventory"))


# ============================================================
# STOCK-IN & STOCK-OUT MANAGEMENT
# ============================================================
@app.route("/stock")
def stock_movements():
    mtype = request.args.get("type", "ALL")
    reason = request.args.get("reason", "")
    from_date = request.args.get("from_date", "")
    to_date = request.args.get("to_date", "")
    q = request.args.get("q", "").strip()

    conn = get_db()
    try:
        sql = """
            SELECT sm.*, p.name AS product_name, p.company, p.pack_size
            FROM stock_movements sm
            JOIN products p ON p.id = sm.product_id
            WHERE 1=1
        """
        params = []
        if mtype in ("IN", "OUT"):
            sql += " AND sm.movement_type = ?"
            params.append(mtype)
        if reason:
            sql += " AND sm.reason = ?"
            params.append(reason)
        if from_date:
            sql += " AND sm.movement_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND sm.movement_date <= ?"
            params.append(to_date)
        if q:
            sql += " AND (p.name LIKE ? OR sm.batch_no LIKE ? OR sm.reference_no LIKE ?)"
            params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        sql += " ORDER BY sm.movement_date DESC, sm.id DESC LIMIT 300"

        movements = [dict(r) for r in conn.execute(sql, params).fetchall()]

        month_start = date.today().replace(day=1).strftime("%Y-%m-%d")
        month_in = conn.execute(
            "SELECT COALESCE(SUM(qty), 0) FROM stock_movements WHERE movement_type = 'IN' AND movement_date >= ?",
            (month_start,),
        ).fetchone()[0]
        month_out = conn.execute(
            "SELECT COALESCE(SUM(qty), 0) FROM stock_movements WHERE movement_type = 'OUT' AND movement_date >= ?",
            (month_start,),
        ).fetchone()[0]
        writeoffs = conn.execute(
            "SELECT COALESCE(SUM(qty), 0) FROM stock_movements WHERE reason IN ('DAMAGED', 'EXPIRED_WRITEOFF') AND movement_date >= ?",
            (month_start,),
        ).fetchone()[0]

        products = [dict(r) for r in conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name ASC").fetchall()]
        batches = [dict(r) for r in conn.execute("SELECT * FROM batches ORDER BY expiry_date ASC").fetchall()]
        batches_by_prod = {}
        for b in batches:
            batches_by_prod.setdefault(b["product_id"], []).append(b)
        for p in products:
            p["batches"] = batches_by_prod.get(p["id"], [])

        return render_template(
            "stock_movements.html",
            movements=movements,
            month_in=month_in,
            month_out=month_out,
            writeoffs=writeoffs,
            products=products,
            filters={"type": mtype, "reason": reason, "from_date": from_date, "to_date": to_date, "q": q},
        )
    finally:
        conn.close()


@app.route("/stock/in", methods=["POST"])
def stock_in_entry():
    product_id = int(request.form.get("product_id") or 0)
    batch_no = request.form.get("batch_no", "").strip().upper()
    expiry_date = normalize_expiry_ym(request.form.get("expiry_date", "").strip())
    qty = round(float(request.form.get("qty") or 0), 3)
    reason = request.form.get("reason", "OPENING_STOCK")
    movement_date = request.form.get("movement_date") or today_str()
    mrp = float(request.form.get("mrp") or 0)
    purchase_rate = float(request.form.get("purchase_rate") or 0)
    sale_rate = float(request.form.get("sale_rate") or 0)
    reference_no = request.form.get("reference_no", "").strip() or "MANUAL-IN"
    notes = request.form.get("notes", "").strip()

    if product_id <= 0 or not batch_no or qty <= 0:
        flash("Please select a medicine, enter batch number, and valid quantity.", "error")
        return redirect(url_for("stock_movements"))

    conn = get_db()
    try:
        now = now_str()
        existing = conn.execute(
            "SELECT * FROM batches WHERE product_id = ? AND batch_no = ?", (product_id, batch_no)
        ).fetchone()
        if existing:
            bid = existing["id"]
            conn.execute(
                """
                UPDATE batches
                SET quantity = quantity + ?,
                    expiry_date = COALESCE(NULLIF(?, ''), expiry_date),
                    mrp = CASE WHEN ? > 0 THEN ? ELSE mrp END,
                    purchase_rate = CASE WHEN ? > 0 THEN ? ELSE purchase_rate END,
                    sale_rate = CASE WHEN ? > 0 THEN ? ELSE sale_rate END
                WHERE id = ?
                """,
                (qty, expiry_date, mrp, mrp, purchase_rate, purchase_rate, sale_rate, sale_rate, bid),
            )
        else:
            if not expiry_date:
                flash("Expiry date (YYYY-MM) is required for a new batch.", "error")
                return redirect(url_for("stock_movements"))
            prod = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    batch_no,
                    expiry_date,
                    mrp or float(prod["default_mrp"] or 0),
                    purchase_rate or float(prod["default_purchase_rate"] or 0),
                    sale_rate or float(prod["default_sale_rate"] or 0),
                    qty,
                    now,
                ),
            )
            bid = cur.lastrowid

        conn.execute(
            """
            INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
            VALUES (?, ?, ?, ?, 'IN', ?, ?, ?, ?, ?)
            """,
            (movement_date, product_id, bid, batch_no, reason, qty, reference_no, notes, now),
        )
        conn.commit()
        flash(f"Stock-In recorded: +{qty} units added to Batch {batch_no}.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Failed to record Stock-In: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("stock_movements"))


@app.route("/stock/out", methods=["POST"])
def stock_out_entry():
    product_id = int(request.form.get("product_id") or 0)
    batch_id = int(request.form.get("batch_id") or 0)
    qty = round(float(request.form.get("qty") or 0), 3)
    reason = request.form.get("reason", "DAMAGED")
    movement_date = request.form.get("movement_date") or today_str()
    reference_no = request.form.get("reference_no", "").strip() or "MANUAL-OUT"
    notes = request.form.get("notes", "").strip()

    if product_id <= 0 or batch_id <= 0 or qty <= 0:
        flash("Please select medicine, batch, and valid quantity.", "error")
        return redirect(url_for("stock_movements"))

    conn = get_db()
    try:
        batch = conn.execute(
            "SELECT * FROM batches WHERE id = ? AND product_id = ?", (batch_id, product_id)
        ).fetchone()
        if not batch:
            flash("Selected batch not found.", "error")
            return redirect(url_for("stock_movements"))
        if qty > float(batch["quantity"]) + 1e-6:
            flash(f"Cannot remove {qty} units. Batch {batch['batch_no']} only has {batch['quantity']} units.", "error")
            return redirect(url_for("stock_movements"))

        conn.execute("UPDATE batches SET quantity = quantity - ? WHERE id = ?", (qty, batch_id))
        conn.execute(
            """
            INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
            VALUES (?, ?, ?, ?, 'OUT', ?, ?, ?, ?, ?)
            """,
            (movement_date, product_id, batch_id, batch["batch_no"], reason, qty, reference_no, notes, now_str()),
        )
        conn.commit()
        flash(f"Stock-Out recorded: -{qty} units removed from Batch {batch['batch_no']} ({reason}).", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Failed to record Stock-Out: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("stock_movements"))


def _delete_stock_movement_tx(conn, movement_id: int):
    sm = conn.execute("SELECT * FROM stock_movements WHERE id = ?", (movement_id,)).fetchone()
    if not sm:
        return False
    if sm["batch_id"] and float(sm["qty"] or 0) > 0:
        delta = -float(sm["qty"]) if sm["movement_type"] == "IN" else float(sm["qty"])
        conn.execute("UPDATE batches SET quantity = MAX(0, quantity + ?) WHERE id = ?", (delta, sm["batch_id"]))
    conn.execute("DELETE FROM stock_movements WHERE id = ?", (movement_id,))
    return True


@app.route("/stock/<int:movement_id>/edit", methods=["POST"])
def stock_edit(movement_id):
    movement_date = request.form.get("movement_date") or today_str()
    reason = request.form.get("reason", "").strip() or "ADJUSTMENT"
    qty = round(float(request.form.get("qty") or 0), 3)
    reference_no = request.form.get("reference_no", "").strip()
    notes = request.form.get("notes", "").strip()
    if qty <= 0:
        flash("Quantity must be greater than zero.", "error")
        return redirect(url_for("stock_movements"))

    conn = get_db()
    try:
        sm = conn.execute("SELECT * FROM stock_movements WHERE id = ?", (movement_id,)).fetchone()
        if not sm:
            flash("Stock movement entry not found.", "error")
            return redirect(url_for("stock_movements"))
        old_qty = float(sm["qty"] or 0)
        diff = qty - old_qty
        if sm["batch_id"] and abs(diff) > 1e-6:
            delta = diff if sm["movement_type"] == "IN" else -diff
            conn.execute("UPDATE batches SET quantity = MAX(0, quantity + ?) WHERE id = ?", (delta, sm["batch_id"]))
        conn.execute(
            """
            UPDATE stock_movements
            SET movement_date = ?, reason = ?, qty = ?, reference_no = ?, notes = ?
            WHERE id = ?
            """,
            (movement_date, reason, qty, reference_no, notes, movement_id),
        )
        conn.commit()
        flash("Stock movement entry updated and batch quantity adjusted.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Failed to update stock movement: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("stock_movements"))


@app.route("/stock/<int:movement_id>/delete", methods=["POST"])
def stock_delete(movement_id):
    conn = get_db()
    try:
        if not _delete_stock_movement_tx(conn, movement_id):
            flash("Stock movement not found.", "error")
        else:
            conn.commit()
            flash("Stock movement deleted and batch stock adjusted.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Failed to delete stock movement: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("stock_movements"))


@app.route("/stock/bulk-delete", methods=["POST"])
def stock_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one stock movement to delete.", "error")
        return redirect(url_for("stock_movements"))
    conn = get_db()
    try:
        deleted = 0
        for mid in ids:
            if _delete_stock_movement_tx(conn, mid):
                deleted += 1
        conn.commit()
        flash(f"Deleted {deleted} stock movement record(s) and updated batch stock.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("stock_movements"))


# ============================================================
# RETAIL CUSTOMERS & CREDIT / UDHAAR LEDGER
# ============================================================
@app.route("/customers")
def customers_list():
    q = request.args.get("q", "").strip().lower()
    cfilter = request.args.get("filter", "all")

    conn = get_db()
    try:
        all_custs = _fetch_all_customers_with_summary(conn)
        summary = {
            "total_shops": len(all_custs),
            "total_billed": round(sum(c["total_billed"] for c in all_custs), 2),
            "total_paid": round(sum(c["total_paid"] for c in all_custs), 2),
            "total_pending": round(sum(max(0.0, c["pending"]) for c in all_custs), 2),
            "shops_with_due": sum(1 for c in all_custs if c["pending"] > 0.5),
        }

        filtered = []
        for c in all_custs:
            if q and not (
                q in (c["shop_name"] or "").lower()
                or q in (c["owner_name"] or "").lower()
                or q in (c["phone"] or "").lower()
                or q in (c["city"] or "").lower()
            ):
                continue
            if cfilter == "pending" and c["pending"] <= 0.5:
                continue
            if cfilter == "overlimit" and not c["over_limit"]:
                continue
            if cfilter == "clear" and c["pending"] > 0.5:
                continue
            filtered.append(c)

        return render_template(
            "customers.html",
            customers=filtered,
            summary=summary,
            filters={"q": request.args.get("q", ""), "filter": cfilter},
        )
    finally:
        conn.close()


@app.route("/customers/save", methods=["POST"])
def customer_save():
    cid = request.form.get("id", "").strip()
    shop_name = request.form.get("shop_name", "").strip()
    if not shop_name:
        flash("Retail shop name is required.", "error")
        return redirect(url_for("customers_list"))

    fields = (
        shop_name,
        request.form.get("owner_name", "").strip(),
        request.form.get("phone", "").strip(),
        request.form.get("alt_phone", "").strip(),
        request.form.get("email", "").strip(),
        request.form.get("city", "").strip(),
        request.form.get("address", "").strip(),
        request.form.get("dl_no", "").strip(),
        request.form.get("gstin", "").strip(),
        float(request.form.get("credit_limit") or 50000),
        float(request.form.get("opening_balance") or 0),
        request.form.get("notes", "").strip(),
    )

    conn = get_db()
    try:
        if cid:
            conn.execute(
                """
                UPDATE customers
                SET shop_name=?, owner_name=?, phone=?, alt_phone=?, email=?, city=?,
                    address=?, dl_no=?, gstin=?, credit_limit=?, opening_balance=?, notes=?
                WHERE id=?
                """,
                (*fields, cid),
            )
            recompute_customer_invoice_statuses(conn, int(cid))
            flash(f"Retail shop '{shop_name}' updated.", "success")
        else:
            conn.execute(
                """
                INSERT INTO customers (
                    shop_name, owner_name, phone, alt_phone, email, city,
                    address, dl_no, gstin, credit_limit, opening_balance, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now_str()),
            )
            flash(f"Retail shop '{shop_name}' added.", "success")
        conn.commit()
    finally:
        conn.close()
    return redirect(request.form.get("next") or url_for("customers_list"))


@app.route("/api/customers/save", methods=["POST"])
def api_customer_save():
    payload = request.get_json(silent=True) or {}
    cid = payload.get("id")
    shop_name = (payload.get("shop_name") or "").strip()
    if not shop_name:
        return jsonify({"ok": False, "error": "Retail shop name is required."}), 400
    fields = (
        shop_name,
        (payload.get("owner_name") or "").strip(),
        (payload.get("phone") or "").strip(),
        (payload.get("alt_phone") or "").strip(),
        (payload.get("email") or "").strip(),
        (payload.get("city") or "").strip(),
        (payload.get("address") or "").strip(),
        (payload.get("dl_no") or "").strip(),
        (payload.get("gstin") or "").strip(),
        float(payload.get("credit_limit") or 50000),
        float(payload.get("opening_balance") or 0),
        (payload.get("notes") or "").strip(),
    )
    conn = get_db()
    try:
        if cid:
            conn.execute(
                """
                UPDATE customers
                SET shop_name=?, owner_name=?, phone=?, alt_phone=?, email=?, city=?,
                    address=?, dl_no=?, gstin=?, credit_limit=?, opening_balance=?, notes=?
                WHERE id=?
                """,
                (*fields, int(cid)),
            )
            recompute_customer_invoice_statuses(conn, int(cid))
            target_id = int(cid)
        else:
            cur = conn.execute(
                """
                INSERT INTO customers (
                    shop_name, owner_name, phone, alt_phone, email, city,
                    address, dl_no, gstin, credit_limit, opening_balance, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*fields, now_str()),
            )
            target_id = cur.lastrowid
        conn.commit()
        row = dict(conn.execute("SELECT * FROM customers WHERE id = ?", (target_id,)).fetchone())
        row["pending"] = get_customer_financials(conn, target_id)["pending"]
        return jsonify({"ok": True, "customer": row})
    finally:
        conn.close()


@app.route("/customers/<int:customer_id>/delete", methods=["POST"])
def customer_delete(customer_id):
    conn = get_db()
    try:
        cust = conn.execute("SELECT shop_name FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            flash("Retail shop not found.", "error")
            return redirect(url_for("customers_list"))
        conn.execute("UPDATE customers SET is_active = 0 WHERE id = ?", (customer_id,))
        conn.commit()
        flash(f"Retail shop '{cust['shop_name']}' removed from active shops.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Could not delete retail shop: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("customers_list"))


@app.route("/customers/bulk-delete", methods=["POST"])
def customers_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one retail shop to delete.", "error")
        return redirect(url_for("customers_list"))
    conn = get_db()
    try:
        placeholders = ",".join("?" for _ in ids)
        cur = conn.execute(f"UPDATE customers SET is_active = 0 WHERE id IN ({placeholders})", ids)
        conn.commit()
        flash(f"Removed {cur.rowcount} retail shop(s) from active list.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(url_for("customers_list"))


@app.route("/credit")
def credit_tracker():
    """Dedicated Credit / Udhaar Tracker showing exact pending per retail shop + full payment timeline."""
    q = request.args.get("q", "").strip().lower()
    mode_filter = request.args.get("mode", "")
    conn = get_db()
    try:
        all_custs = _fetch_all_customers_with_summary(conn)
        pending_list = sorted(
            [c for c in all_custs if c["pending"] > 0.5],
            key=lambda x: x["pending"],
            reverse=True,
        )
        if q:
            pending_list = [
                c
                for c in pending_list
                if q in c["shop_name"].lower() or q in (c["owner_name"] or "").lower() or q in (c["city"] or "").lower()
            ]

        pay_sql = """
            SELECT p.*, c.shop_name, c.owner_name, s.invoice_no
            FROM customer_payments p
            JOIN customers c ON c.id = p.customer_id
            LEFT JOIN sales s ON s.id = p.sale_id
            WHERE 1=1
        """
        params = []
        if mode_filter:
            pay_sql += " AND p.payment_mode = ?"
            params.append(mode_filter)
        if q:
            pay_sql += " AND (c.shop_name LIKE ? OR p.receipt_no LIKE ? OR p.reference_no LIKE ?)"
            params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
        pay_sql += " ORDER BY p.payment_date DESC, p.id DESC LIMIT 200"
        payments = [dict(r) for r in conn.execute(pay_sql, params).fetchall()]

        month_start = date.today().replace(day=1).strftime("%Y-%m-%d")
        month_collected = float(
            conn.execute("SELECT COALESCE(SUM(amount), 0) FROM customer_payments WHERE payment_date >= ?", (month_start,)).fetchone()[0]
        )
        total_pending = round(sum(max(0.0, c["pending"]) for c in all_custs), 2)
        total_collected = round(sum(c["total_paid"] for c in all_custs), 2)
        overdue_bills = conn.execute(
            """
            SELECT s.*, c.shop_name, c.phone
            FROM sales s
            JOIN customers c ON c.id = s.customer_id
            WHERE s.due_amount > 0.5 AND s.due_date != '' AND s.due_date < ?
            ORDER BY s.due_date ASC
            """,
            (today_str(),),
        ).fetchall()

        return render_template(
            "credit.html",
            pending_list=pending_list,
            all_customers=all_custs,
            payments=payments,
            overdue_bills=overdue_bills,
            stats={
                "total_pending": total_pending,
                "total_collected": total_collected,
                "month_collected": round(month_collected, 2),
                "pending_shops": sum(1 for c in all_custs if c["pending"] > 0.5),
                "overdue_count": len(overdue_bills),
            },
            filters={"q": request.args.get("q", ""), "mode": mode_filter},
        )
    finally:
        conn.close()


@app.route("/customers/<int:customer_id>/ledger")
def customer_ledger(customer_id):
    conn = get_db()
    try:
        cust = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not cust:
            flash("Retail shop customer not found.", "error")
            return redirect(url_for("customers_list"))

        fin = get_customer_financials(conn, customer_id)
        sales = conn.execute(
            "SELECT * FROM sales WHERE customer_id = ? ORDER BY sale_date DESC, id DESC",
            (customer_id,),
        ).fetchall()
        open_sales = [s for s in sales if float(s["due_amount"]) > 0.01]
        payments = conn.execute(
            """
            SELECT p.*, s.invoice_no
            FROM customer_payments p
            LEFT JOIN sales s ON s.id = p.sale_id
            WHERE p.customer_id = ?
            ORDER BY p.payment_date DESC, p.id DESC
            """,
            (customer_id,),
        ).fetchall()

        # Build chronological Running Ledger (Khata)
        entries = []
        running = round(float(cust["opening_balance"] or 0), 2)
        if running != 0:
            entries.append(
                {
                    "date": cust["created_at"][:10],
                    "type": "OPENING",
                    "ref": "OPENING BAL",
                    "description": "Opening Credit Balance Carried Forward",
                    "mode": "-",
                    "debit": running if running > 0 else 0.0,
                    "credit": abs(running) if running < 0 else 0.0,
                    "balance": running,
                    "link": None,
                }
            )

        events = []
        for s in sales:
            events.append(
                {
                    "sort_key": (s["sale_date"], 0, s["id"]),
                    "date": s["sale_date"],
                    "type": "BILL",
                    "ref": s["invoice_no"],
                    "description": f"Wholesale Tax Invoice ({s['payment_status']})",
                    "mode": s["payment_mode"],
                    "debit": float(s["grand_total"]),
                    "credit": 0.0,
                    "link": url_for("sale_invoice", sale_id=s["id"]),
                }
            )
        for p in payments:
            desc = f"Payment Received via {p['payment_mode']}"
            if p["invoice_no"]:
                desc += f" (Against {p['invoice_no']})"
            if p["reference_no"]:
                desc += f" · Ref: {p['reference_no']}"
            if p["notes"]:
                desc += f" — {p['notes']}"
            events.append(
                {
                    "sort_key": (p["payment_date"], 1, p["id"]),
                    "date": p["payment_date"],
                    "type": "PAYMENT",
                    "ref": p["receipt_no"],
                    "description": desc,
                    "mode": p["payment_mode"],
                    "debit": 0.0,
                    "credit": float(p["amount"]),
                    "link": url_for("payment_receipt", payment_id=p["id"]),
                }
            )

        events.sort(key=lambda x: x["sort_key"])
        for ev in events:
            running = round(running + ev["debit"] - ev["credit"], 2)
            ev["balance"] = running
            entries.append(ev)

        return render_template(
            "customer_ledger.html",
            cust=cust,
            fin=fin,
            sales=sales,
            open_sales=open_sales,
            payments=payments,
            ledger_entries=entries,
        )
    finally:
        conn.close()


@app.route("/payments/add", methods=["POST"])
def payment_add():
    customer_id = int(request.form.get("customer_id") or 0)
    sale_id_raw = request.form.get("sale_id", "").strip()
    sale_id = int(sale_id_raw) if sale_id_raw.isdigit() else None
    amount = round(float(request.form.get("amount") or 0), 2)
    payment_date = request.form.get("payment_date") or today_str()
    payment_mode = request.form.get("payment_mode") or "Cash"
    reference_no = request.form.get("reference_no", "").strip()
    notes = request.form.get("notes", "").strip()
    next_url = request.form.get("next") or ""

    if customer_id <= 0 or amount <= 0:
        flash("Please select a customer and enter a valid payment amount.", "error")
        return redirect(next_url or url_for("credit_tracker"))

    conn = get_db()
    try:
        settings = get_settings(conn)
        rcp_no = next_sequence_code(conn, "customer_payments", "receipt_no", settings.get("receipt_prefix", "RCP"))
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO customer_payments (receipt_no, customer_id, sale_id, payment_date, amount, payment_mode, reference_no, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (rcp_no, customer_id, sale_id, payment_date, amount, payment_mode, reference_no, notes, now_str()),
        )
        apply_payment_to_invoices(conn, customer_id, amount, sale_id)
        conn.commit()
        flash(f"Payment of {format_inr(amount)} recorded (Receipt {rcp_no}).", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Could not save payment: {e}", "error")
    finally:
        conn.close()
    return redirect(next_url or url_for("customer_ledger", customer_id=customer_id))


@app.route("/payments/<int:payment_id>/receipt")
def payment_receipt(payment_id):
    conn = get_db()
    try:
        pmt = conn.execute(
            """
            SELECT p.*, c.shop_name, c.owner_name, c.phone AS cust_phone,
                   c.address AS cust_address, c.city AS cust_city, c.dl_no AS cust_dl, c.gstin AS cust_gstin,
                   s.invoice_no
            FROM customer_payments p
            JOIN customers c ON c.id = p.customer_id
            LEFT JOIN sales s ON s.id = p.sale_id
            WHERE p.id = ?
            """,
            (payment_id,),
        ).fetchone()
        if not pmt:
            flash("Payment receipt not found.", "error")
            return redirect(url_for("credit_tracker"))
        fin = get_customer_financials(conn, pmt["customer_id"])
        return render_template(
            "receipt_print.html",
            pmt=pmt,
            fin=fin,
            words=amount_to_words_inr(pmt["amount"]),
        )
    finally:
        conn.close()


@app.route("/payments/<int:payment_id>/edit", methods=["POST"])
def payment_edit(payment_id):
    payment_date = request.form.get("payment_date") or today_str()
    amount = round(float(request.form.get("amount") or 0), 2)
    payment_mode = request.form.get("payment_mode") or "Cash"
    reference_no = request.form.get("reference_no", "").strip()
    notes = request.form.get("notes", "").strip()
    if amount <= 0:
        flash("Payment amount must be positive.", "error")
        return redirect(request.form.get("next") or url_for("credit_tracker"))

    conn = get_db()
    try:
        pmt = conn.execute("SELECT * FROM customer_payments WHERE id = ?", (payment_id,)).fetchone()
        if not pmt:
            flash("Payment record not found.", "error")
            return redirect(url_for("credit_tracker"))
        conn.execute(
            """
            UPDATE customer_payments
            SET payment_date = ?, amount = ?, payment_mode = ?, reference_no = ?, notes = ?
            WHERE id = ?
            """,
            (payment_date, amount, payment_mode, reference_no, notes, payment_id),
        )
        recompute_customer_invoice_statuses(conn, pmt["customer_id"])
        conn.commit()
        flash(f"Payment receipt {pmt['receipt_no']} updated and balances recalculated.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Error updating payment: {e}", "error")
    finally:
        conn.close()
    return redirect(request.form.get("next") or url_for("credit_tracker"))


@app.route("/payments/<int:payment_id>/delete", methods=["POST"])
def payment_delete(payment_id):
    conn = get_db()
    try:
        pmt = conn.execute("SELECT * FROM customer_payments WHERE id = ?", (payment_id,)).fetchone()
        if not pmt:
            flash("Payment record not found.", "error")
            return redirect(url_for("credit_tracker"))
        cid = pmt["customer_id"]
        conn.execute("DELETE FROM customer_payments WHERE id = ?", (payment_id,))
        recompute_customer_invoice_statuses(conn, cid)
        conn.commit()
        flash(f"Payment receipt {pmt['receipt_no']} deleted and customer balance recalculated.", "success")
        return redirect(request.form.get("next") or url_for("customer_ledger", customer_id=cid))
    except Exception as e:
        conn.rollback()
        flash(f"Error deleting payment: {e}", "error")
        return redirect(url_for("credit_tracker"))
    finally:
        conn.close()


@app.route("/payments/bulk-delete", methods=["POST"])
def payments_bulk_delete():
    ids = _parse_bulk_ids(request)
    if not ids:
        flash("Select at least one payment receipt to delete.", "error")
        return redirect(request.form.get("next") or url_for("credit_tracker"))
    conn = get_db()
    try:
        cids = set()
        deleted = 0
        for pid in ids:
            pmt = conn.execute("SELECT customer_id FROM customer_payments WHERE id = ?", (pid,)).fetchone()
            if pmt:
                cids.add(pmt["customer_id"])
                conn.execute("DELETE FROM customer_payments WHERE id = ?", (pid,))
                deleted += 1
        for cid in cids:
            recompute_customer_invoice_statuses(conn, cid)
        conn.commit()
        flash(f"Deleted {deleted} payment receipt(s) and updated customer ledgers.", "success")
    except Exception as e:
        conn.rollback()
        flash(f"Bulk delete failed: {e}", "error")
    finally:
        conn.close()
    return redirect(request.form.get("next") or url_for("credit_tracker"))


# ============================================================
# REPORTS & CSV EXPORTS
# ============================================================
def _get_report_data(conn, report_type: str, from_date: str, to_date: str, alert_days: int):
    if report_type == "sales":
        rows = conn.execute(
            """
            SELECT s.*, c.shop_name, c.gstin AS cust_gstin
            FROM sales s
            JOIN customers c ON c.id = s.customer_id
            WHERE s.sale_date >= ? AND s.sale_date <= ?
            ORDER BY s.sale_date DESC, s.id DESC
            """,
            (from_date, to_date),
        ).fetchall()
        totals = {
            "count": len(rows),
            "subtotal": round(sum(float(r["subtotal"]) for r in rows), 2),
            "discount": round(sum(float(r["discount_total"]) for r in rows), 2),
            "tax": round(sum(float(r["tax_total"]) for r in rows), 2),
            "grand_total": round(sum(float(r["grand_total"]) for r in rows), 2),
            "paid": round(sum(float(r["paid_amount"]) for r in rows), 2),
            "due": round(sum(float(r["due_amount"]) for r in rows), 2),
        }
        return {"rows": rows, "totals": totals}

    if report_type == "purchases":
        rows = conn.execute(
            """
            SELECT p.*, s.name AS supplier_name, s.gstin AS sup_gstin
            FROM purchases p
            JOIN suppliers s ON s.id = p.supplier_id
            WHERE p.purchase_date >= ? AND p.purchase_date <= ?
            ORDER BY p.purchase_date DESC, p.id DESC
            """,
            (from_date, to_date),
        ).fetchall()
        totals = {
            "count": len(rows),
            "subtotal": round(sum(float(r["subtotal"]) for r in rows), 2),
            "tax": round(sum(float(r["tax_total"]) for r in rows), 2),
            "grand_total": round(sum(float(r["grand_total"]) for r in rows), 2),
            "paid": round(sum(float(r["paid_amount"]) for r in rows), 2),
        }
        return {"rows": rows, "totals": totals}

    if report_type == "credit":
        custs = _fetch_all_customers_with_summary(conn)
        custs.sort(key=lambda x: x["pending"], reverse=True)
        totals = {
            "total_billed": round(sum(c["total_billed"] for c in custs), 2),
            "total_paid": round(sum(c["total_paid"] for c in custs), 2),
            "total_pending": round(sum(max(0.0, c["pending"]) for c in custs), 2),
            "shops_pending": sum(1 for c in custs if c["pending"] > 0.5),
        }
        return {"rows": custs, "totals": totals}

    if report_type == "inventory":
        rows = conn.execute(
            """
            SELECT p.name, p.company, p.category, p.pack_size, p.hsn_code, p.min_stock,
                   COALESCE(SUM(b.quantity), 0) AS total_qty,
                   COALESCE(SUM(b.quantity * b.purchase_rate), 0) AS cost_value,
                   COALESCE(SUM(b.quantity * b.sale_rate), 0) AS wholesale_value,
                   COALESCE(SUM(b.quantity * b.mrp), 0) AS mrp_value
            FROM products p
            LEFT JOIN batches b ON b.product_id = p.id
            WHERE p.is_active = 1
            GROUP BY p.id
            ORDER BY cost_value DESC
            """
        ).fetchall()
        totals = {
            "units": sum(int(r["total_qty"]) for r in rows),
            "cost_value": round(sum(float(r["cost_value"]) for r in rows), 2),
            "wholesale_value": round(sum(float(r["wholesale_value"]) for r in rows), 2),
            "mrp_value": round(sum(float(r["mrp_value"]) for r in rows), 2),
        }
        return {"rows": rows, "totals": totals}

    if report_type == "expiry":
        raw = conn.execute(
            """
            SELECT b.*, p.name AS product_name, p.company, p.pack_size
            FROM batches b
            JOIN products p ON p.id = b.product_id
            WHERE b.quantity > 0
            ORDER BY b.expiry_date ASC
            """
        ).fetchall()
        rows = []
        for r in raw:
            st = expiry_status(r["expiry_date"], alert_days)
            if st in ("expired", "expiring"):
                d = dict(r)
                d["exp_status"] = st
                d["days_left"] = days_to_expiry(r["expiry_date"])
                d["cost_val"] = round(int(r["quantity"]) * float(r["purchase_rate"] or 0), 2)
                rows.append(d)
        totals = {
            "expired_count": sum(1 for r in rows if r["exp_status"] == "expired"),
            "expiring_count": sum(1 for r in rows if r["exp_status"] == "expiring"),
            "at_risk_value": round(sum(r["cost_val"] for r in rows), 2),
        }
        return {"rows": rows, "totals": totals}

    if report_type == "stock_flow":
        rows = conn.execute(
            """
            SELECT sm.*, p.name AS product_name, p.company
            FROM stock_movements sm
            JOIN products p ON p.id = sm.product_id
            WHERE sm.movement_date >= ? AND sm.movement_date <= ?
            ORDER BY sm.movement_date DESC, sm.id DESC
            """,
            (from_date, to_date),
        ).fetchall()
        totals = {
            "in_qty": sum(int(r["qty"]) for r in rows if r["movement_type"] == "IN"),
            "out_qty": sum(int(r["qty"]) for r in rows if r["movement_type"] == "OUT"),
            "entries": len(rows),
        }
        return {"rows": rows, "totals": totals}

    if report_type == "profit":
        rows = conn.execute(
            """
            SELECT s.invoice_no, s.sale_date, c.shop_name,
                   SUM(si.taxable_amount) AS revenue,
                   SUM((si.qty + si.free_qty) * si.purchase_rate) AS cost,
                   SUM(si.gst_amount) AS gst_collected,
                   s.grand_total
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            JOIN customers c ON c.id = s.customer_id
            WHERE s.sale_date >= ? AND s.sale_date <= ?
            GROUP BY s.id
            ORDER BY s.sale_date DESC, s.id DESC
            """,
            (from_date, to_date),
        ).fetchall()
        enriched = []
        for r in rows:
            d = dict(r)
            rev = round(float(d["revenue"] or 0), 2)
            cost = round(float(d["cost"] or 0), 2)
            profit = round(rev - cost, 2)
            margin = round((profit / rev) * 100, 1) if rev > 0 else 0.0
            d["revenue"] = rev
            d["cost"] = cost
            d["profit"] = profit
            d["margin"] = margin
            enriched.append(d)
        tot_rev = round(sum(r["revenue"] for r in enriched), 2)
        tot_cost = round(sum(r["cost"] for r in enriched), 2)
        tot_profit = round(tot_rev - tot_cost, 2)
        totals = {
            "revenue": tot_rev,
            "cost": tot_cost,
            "profit": tot_profit,
            "margin": round((tot_profit / tot_rev) * 100, 1) if tot_rev > 0 else 0.0,
        }
        return {"rows": enriched, "totals": totals}

    return {"rows": [], "totals": {}}


@app.route("/reports")
def reports():
    tab = request.args.get("tab", "sales")
    if tab not in ("sales", "purchases", "credit", "inventory", "expiry", "stock_flow", "profit"):
        tab = "sales"
    default_from = (date.today() - timedelta(days=30)).strftime("%Y-%m-%d")
    from_date = request.args.get("from_date") or default_from
    to_date = request.args.get("to_date") or today_str()

    conn = get_db()
    try:
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        data = _get_report_data(conn, tab, from_date, to_date, alert_days)
        return render_template(
            "reports.html",
            tab=tab,
            from_date=from_date,
            to_date=to_date,
            data=data,
        )
    finally:
        conn.close()


@app.route("/reports/export/<report_type>")
def report_export(report_type):
    default_from = (date.today() - timedelta(days=30)).strftime("%Y-%m-%d")
    from_date = request.args.get("from_date") or default_from
    to_date = request.args.get("to_date") or today_str()

    conn = get_db()
    try:
        settings = get_settings(conn)
        alert_days = int(settings.get("expiry_alert_days", 90) or 90)
        data = _get_report_data(conn, report_type, from_date, to_date, alert_days)
        rows = data["rows"]

        if report_type == "sales":
            headers = ["Invoice No", "Date", "Retail Shop", "GSTIN", "Subtotal", "Discount", "GST", "Grand Total", "Paid", "Pending", "Status"]
            csv_rows = [[r["invoice_no"], r["sale_date"], r["shop_name"], r["cust_gstin"], r["subtotal"], r["discount_total"], r["tax_total"], r["grand_total"], r["paid_amount"], r["due_amount"], r["payment_status"]] for r in rows]
        elif report_type == "purchases":
            headers = ["Bill No", "Supplier Invoice", "Date", "Supplier", "GSTIN", "Subtotal", "GST", "Grand Total", "Paid", "Status"]
            csv_rows = [[r["bill_no"], r["supplier_invoice_no"], r["purchase_date"], r["supplier_name"], r["sup_gstin"], r["subtotal"], r["tax_total"], r["grand_total"], r["paid_amount"], r["payment_status"]] for r in rows]
        elif report_type == "credit":
            headers = ["Retail Shop", "Owner", "Phone", "City", "DL No", "Total Billed", "Total Paid", "Pending Balance", "Credit Limit", "Last Payment Date", "Last Payment Amount"]
            csv_rows = [[r["shop_name"], r["owner_name"], r["phone"], r["city"], r["dl_no"], r["total_billed"], r["total_paid"], r["pending"], r["credit_limit"], r["last_payment_date"] or "", r["last_payment_amount"] or 0] for r in rows]
        elif report_type == "inventory":
            headers = ["Medicine", "Company", "Category", "Pack", "HSN", "Min Stock", "Current Qty", "Purchase Value", "Wholesale Value", "MRP Value"]
            csv_rows = [[r["name"], r["company"], r["category"], r["pack_size"], r["hsn_code"], r["min_stock"], r["total_qty"], round(r["cost_value"], 2), round(r["wholesale_value"], 2), round(r["mrp_value"], 2)] for r in rows]
        elif report_type == "expiry":
            headers = ["Medicine", "Company", "Batch No", "Expiry", "Status", "Days Left", "Qty", "Purchase Rate", "Stock Value"]
            csv_rows = [[r["product_name"], r["company"], r["batch_no"], r["expiry_date"], r["exp_status"], r["days_left"], r["quantity"], r["purchase_rate"], r["cost_val"]] for r in rows]
        elif report_type == "stock_flow":
            headers = ["Date", "Medicine", "Batch No", "Type", "Reason", "Qty", "Reference", "Notes"]
            csv_rows = [[r["movement_date"], r["product_name"], r["batch_no"], r["movement_type"], r["reason"], r["qty"], r["reference_no"], r["notes"]] for r in rows]
        elif report_type == "profit":
            headers = ["Invoice No", "Date", "Retail Shop", "Taxable Revenue", "Purchase Cost", "Gross Profit", "Margin %", "Grand Total"]
            csv_rows = [[r["invoice_no"], r["sale_date"], r["shop_name"], r["revenue"], r["cost"], r["profit"], r["margin"], r["grand_total"]] for r in rows]
        else:
            return redirect(url_for("reports"))

        content = rows_to_csv_bytes(headers, csv_rows)
        filename = f"medflow_{report_type}_report_{today_str()}.csv"
        return Response(
            content,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    finally:
        conn.close()


# ============================================================
# BACKUP & RESTORE
# ============================================================
@app.route("/backup")
def backup_center():
    db_size_kb = round(os.path.getsize(DB_PATH) / 1024, 1) if os.path.exists(DB_PATH) else 0
    snapshots = list_backups()
    conn = get_db()
    try:
        settings = get_settings(conn)
        counts = {
            "customers": conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
            "products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
            "batches": conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0],
            "sales": conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0],
            "purchases": conn.execute("SELECT COUNT(*) FROM purchases").fetchone()[0],
            "payments": conn.execute("SELECT COUNT(*) FROM customer_payments").fetchone()[0],
        }
    finally:
        conn.close()
    return render_template(
        "backup.html",
        db_path=DB_PATH,
        backup_dir=BACKUP_DIR,
        db_size_kb=db_size_kb,
        snapshots=snapshots,
        counts=counts,
        s=settings,
        gdrive_desktop_dir=detect_google_drive_desktop_folder(),
    )


@app.route("/backup/sync-config", methods=["POST"])
def backup_sync_config():
    folder = request.form.get("local_sync_folder", "").strip()
    conn = get_db()
    try:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('local_sync_folder', ?)", (folder,))
        conn.commit()
    finally:
        conn.close()
    if folder:
        ok, info = sync_backup_to_local_folder("manual")
        if ok:
            flash(f"Local Auto-Sync enabled & backup saved to: {folder}", "success")
        else:
            flash(f"Could not sync to folder: {info}", "error")
    else:
        flash("Local Auto-Sync folder cleared.", "info")
    return redirect(url_for("backup_center"))


@app.route("/api/backup/pick-folder")
def api_backup_pick_folder():
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title="Select Local Folder for Automatic Daily Backup")
        root.destroy()
    except Exception as e:
        return jsonify({"ok": False, "error": f"Folder dialog unavailable: {e}"}), 500
    if not folder:
        return jsonify({"ok": False, "cancelled": True})
    conn = get_db()
    try:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('local_sync_folder', ?)", (folder,))
        conn.commit()
    finally:
        conn.close()
    ok, info = sync_backup_to_local_folder("connected")
    return jsonify({"ok": True, "folder": folder, "synced": ok, "info": info})


@app.route("/api/backup/auto-sync", methods=["POST"])
def api_backup_auto_sync():
    ok, info = sync_backup_to_local_folder("auto")
    return jsonify({"ok": ok, "info": info})


@app.route("/backup/gdrive-config", methods=["POST"])
def backup_gdrive_config():
    gmail = request.form.get("gmail_backup_email", "").strip()
    conn = get_db()
    try:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('gmail_backup_email', ?)", (gmail,))
        conn.commit()
    finally:
        conn.close()
    flash(f"Backup Gmail saved: {gmail or 'Cleared'}", "success")
    return redirect(url_for("backup_center"))


@app.route("/backup/gdrive-export")
def backup_gdrive_export():
    gmail = (request.args.get("gmail") or "").strip()
    if gmail:
        conn = get_db()
        try:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('gmail_backup_email', ?)", (gmail,))
            conn.commit()
        finally:
            conn.close()
    zip_bytes = build_full_export_zip()
    filename = f"MedicalWholesaler_DriveBackup_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
    gd_dir = detect_google_drive_desktop_folder()
    if gd_dir:
        try:
            with open(os.path.join(gd_dir, filename), "wb") as f:
                f.write(zip_bytes)
        except Exception:
            pass
    return Response(
        zip_bytes,
        mimetype="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/backup/create", methods=["POST"])
def backup_create():
    label = request.form.get("label", "manual").strip() or "manual"
    try:
        path = create_sqlite_backup(label)
        flash(f"Backup snapshot saved: {os.path.basename(path)}", "success")
    except Exception as e:
        flash(f"Backup failed: {e}", "error")
    return redirect(url_for("backup_center"))


@app.route("/backup/download-db")
def backup_download_db():
    path = create_sqlite_backup("download")
    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


@app.route("/backup/download-zip")
def backup_download_zip():
    zip_bytes = build_full_export_zip()
    filename = f"medflow_full_export_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
    return Response(
        zip_bytes,
        mimetype="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/backup/snapshot/<filename>/download")
def backup_download_snapshot(filename):
    safe_name = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe_name)
    if not os.path.exists(fpath):
        flash("Backup file not found.", "error")
        return redirect(url_for("backup_center"))
    return send_file(fpath, as_attachment=True, download_name=safe_name)


@app.route("/backup/snapshot/<filename>/restore", methods=["POST"])
def backup_restore_snapshot(filename):
    safe_name = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe_name)
    if not os.path.exists(fpath):
        flash("Backup file not found.", "error")
        return redirect(url_for("backup_center"))
    try:
        restore_sqlite_backup(fpath)
        flash(f"Database restored successfully from {safe_name}. A safety snapshot of previous data was saved automatically.", "success")
    except Exception as e:
        flash(f"Restore failed: {e}", "error")
    return redirect(url_for("backup_center"))


@app.route("/backup/snapshot/<filename>/delete", methods=["POST"])
def backup_delete_snapshot(filename):
    safe_name = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe_name)
    if os.path.exists(fpath):
        os.remove(fpath)
        flash(f"Deleted backup snapshot {safe_name}.", "success")
    return redirect(url_for("backup_center"))


@app.route("/backup/bulk-delete", methods=["POST"])
def backup_bulk_delete():
    names = request.form.getlist("filenames")
    if not names:
        flash("Select at least one backup file to delete.", "error")
        return redirect(url_for("backup_center"))
    deleted = 0
    for nm in names:
        safe_name = os.path.basename(nm)
        fpath = os.path.join(BACKUP_DIR, safe_name)
        if os.path.exists(fpath) and os.path.isfile(fpath):
            os.remove(fpath)
            deleted += 1
    flash(f"Deleted {deleted} backup file(s).", "success")
    return redirect(url_for("backup_center"))


@app.route("/backup/restore", methods=["POST"])
def backup_upload_restore():
    f = request.files.get("backup_file")
    if not f or not f.filename:
        flash("Please choose a .db SQLite backup file.", "error")
        return redirect(url_for("backup_center"))
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db")
    os.close(tmp_fd)
    try:
        f.save(tmp_path)
        restore_sqlite_backup(tmp_path)
        flash("Uploaded database backup restored successfully! (Previous state auto-backed up.)", "success")
    except Exception as e:
        flash(f"Restore failed: {e}", "error")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    return redirect(url_for("backup_center"))


# ============================================================
# SETTINGS
# ============================================================
@app.route("/settings", methods=["GET", "POST"])
def settings_page():
    conn = get_db()
    try:
        if request.method == "POST":
            action = request.form.get("action", "save")
            if action == "reset_clean":
                conn.close()
                reset_database_clean()
                flash("All dummy/sample data cleared! You can now add your own retail shops, medicines, purchases, and bills.", "success")
                return redirect(request.form.get("next") or url_for("dashboard"))
            if action == "load_demo":
                c_cnt = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
                if c_cnt > 0:
                    flash("Demo data can only be loaded into a clean database. Clear data first if needed.", "error")
                else:
                    seed_demo_data(conn)
                    flash("Sample medical wholesaler demo data loaded.", "success")
                return redirect(url_for("settings_page"))

            editable_keys = [
                "company_name", "company_tagline", "dl_no", "gstin", "bcda_no", "jurisdiction",
                "phone", "email", "address", "bank_name", "account_no", "ifsc_code", "upi_id",
                "waba_phone_id", "waba_token",
                "invoice_prefix", "receipt_prefix", "purchase_prefix",
                "expiry_alert_days", "terms",
            ]
            for k in editable_keys:
                val = request.form.get(k, "").strip()
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, val))
            if request.form.get("remove_qr") == "1":
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('qr_image', '')")
            qr_file = request.files.get("qr_file")
            if qr_file and qr_file.filename:
                raw_bytes = qr_file.read()
                if raw_bytes:
                    mime = qr_file.mimetype or "image/png"
                    b64 = base64.b64encode(raw_bytes).decode("ascii")
                    conn.execute(
                        "INSERT OR REPLACE INTO settings (key, value) VALUES ('qr_image', ?)",
                        (f"data:{mime};base64,{b64}",),
                    )
            conn.commit()
            flash("Wholesaler company profile & billing settings saved.", "success")
            return redirect(url_for("settings_page"))

        settings = get_settings(conn)
        return render_template("settings.html", s=settings)
    finally:
        try:
            conn.close()
        except Exception:
            pass


@app.route("/healthz")
def healthz():
    return "ok", 200


@app.route("/updates")
def updates_page():
    return render_template(
        "updates.html",
        update_info=updater.check_for_updates(),
        app_version=APP_VERSION,
        app_name=APP_NAME,
        db_path=DB_PATH,
        backup_dir=BACKUP_DIR,
    )


@app.route("/api/updates/check", methods=["GET", "POST"])
def api_updates_check():
    return jsonify(updater.check_for_updates())


@app.route("/api/updates/download", methods=["POST"])
def api_updates_download():
    data = request.get_json(silent=True) or {}
    download_url = (data.get("download_url") or "").strip()
    version_str = str(data.get("version") or "").strip()
    if not download_url or not version_str:
        info = updater.check_for_updates()
        download_url = download_url or (info.get("download_url") or "")
        version_str = version_str or str(info.get("latest_version") or APP_VERSION)
    if not download_url:
        return jsonify({"success": False, "message": "No installer package URL is configured for this release."}), 404
    ok, msg = updater.start_update_download(download_url, version_str)
    return jsonify({"success": ok, "message": msg}), (200 if ok else 409)


@app.route("/api/updates/status", methods=["GET"])
def api_updates_status():
    return jsonify(updater.get_download_status())


@app.route("/api/updates/install", methods=["POST"])
def api_updates_install():
    ok, msg = updater.trigger_installer_execution(silent=False)
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


def launch_browser(url: str):
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()


if __name__ == "__main__":
    init_db(seed_demo=True)
    port = int(os.environ.get("PORT", 5050))
    url = f"http://127.0.0.1:{port}"
    no_browser = "--no-browser" in sys.argv or os.environ.get("NO_BROWSER") == "1"
    debug_mode = "--debug" in sys.argv

    print("\n" + "=" * 64)
    print("  Medical Wholesaler Management — Wholesale Pharma Suite")
    print(f"  Running locally at: {url}")
    print(f"  Database file:      {DB_PATH}")
    print("  Press CTRL+C to stop the server.")
    print("=" * 64 + "\n")

    if not no_browser:
        launch_browser(url)

    if debug_mode:
        app.run(host="127.0.0.1", port=port, debug=True, use_reloader=False)
    else:
        try:
            from waitress import serve
            serve(app, host="127.0.0.1", port=port, threads=6)
        except ImportError:
            app.run(host="127.0.0.1", port=port, debug=False)
