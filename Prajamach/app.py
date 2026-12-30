import os
import json
from functools import wraps
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    jsonify,
    send_file,
    send_from_directory,
)
from werkzeug.security import generate_password_hash

from config import Config, BASE_DIR, BUNDLE_DIR, APP_DIR
from database import (
    init_db,
    get_db,
    new_id,
    utc_now,
    today_str,
    now_time_str,
    current_month_str,
    hash_pwa_password,
    verify_user_password,
    adjust_branch_stock,
    next_sequence_no,
    get_setting,
    set_setting,
    get_company_profile,
    get_employee_wallet,
    STAFF_TYPE_PREFIXES,
    generate_employee_code,
    record_employee_location,
    record_tombstone,
)
from exporters import (
    build_excel_report,
    build_pdf_table_report,
    build_invoice_pdf,
    build_payslip_pdf,
)
from invoice_renderer import format_inr, amount_to_indian_words, format_date_dmy
from firebase_sync import sync_manager
from version import APP_VERSION, CURRENT_RELEASE_NOTES
from updater_service import update_manager
from license_service import get_license_status, activate_license_key
from backup_service import (
    run_backup,
    list_local_backups,
    restore_backup_file,
    get_effective_gdrive_dir,
    LOCAL_BACKUP_DIR,
)
from whatsapp_service import (
    format_spot_invoice_message,
    build_dispatch_links,
    send_via_whatsapp_cloud_api,
)

app = Flask(
    __name__,
    template_folder=str(BUNDLE_DIR / "templates"),
    static_folder=str(BUNDLE_DIR / "static"),
)
app.config.from_object(Config)
app.jinja_env.filters["inr"] = format_inr
app.jinja_env.filters["inr_words"] = amount_to_indian_words
app.jinja_env.filters["dmy"] = format_date_dmy


@app.before_request
def enforce_demo_license():
    p = request.path or ""
    if p.startswith("/static/") or p in ("/license", "/logout", "/settings/backup/download"):
        return None
    lic = get_license_status()
    if lic.get("expired"):
        if p.startswith("/api/"):
            return jsonify({"ok": False, "error": "30-day validity period has ended. Please enter your Activation Key to unlock."}), 403
        return redirect(url_for("license_page"))

    # Validate active browser session against current SQLite DB (prevents stale cookie FK crashes
    # after a DB reset or if Super Admin deletes/deactivates a user or branch).
    if "user_id" in session and p not in ("/login",) and not p.startswith("/field-app") and not p.startswith("/api/pwa/"):
        conn = get_db()
        try:
            u = conn.execute(
                """SELECT u.id, u.role, u.branch_id, u.full_name, u.is_active,
                          b.id AS valid_bid, b.name AS b_name, b.code AS b_code, b.is_active AS b_active
                   FROM users u LEFT JOIN branches b ON u.branch_id = b.id
                   WHERE u.id = ?""",
                (session.get("user_id"),),
            ).fetchone()
        finally:
            conn.close()
        invalid_user = (not u) or (not u["is_active"])
        invalid_branch = bool(u and u["role"] != "super_admin" and (not u["valid_bid"] or not u["b_active"]))
        if invalid_user or invalid_branch:
            session.clear()
            if p.startswith("/api/"):
                return jsonify({"ok": False, "error": "Session expired. Please sign in again."}), 401
            flash("Session expired or database was refreshed. Please sign in again.", "info")
            return redirect(url_for("login"))
        if u["role"] != "super_admin":
            session["branch_id"] = u["valid_bid"]
            session["branch_name"] = u["b_name"] or ""
            session["branch_code"] = u["b_code"] or ""
    return None


@app.route("/license", methods=["GET", "POST"])
def license_page():
    if request.method == "POST":
        res = activate_license_key(request.form.get("license_key", ""))
        flash(res.get("message") or res.get("error"), "success" if res.get("ok") else "danger")
        if res.get("ok"):
            return redirect(url_for("license_page") if "user_id" in session else url_for("login"))
        return redirect(url_for("license_page"))
    lic = get_license_status()
    if "user_id" in session and not lic.get("expired"):
        return render_template("settings/license.html", lic=lic)
    return render_template("settings/license_lock.html", lic=lic)


# ---------------------------------------------------------------------------
# AUTH & MULTI-BRANCH ACCESS HELPERS
# ---------------------------------------------------------------------------

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def super_admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "super_admin":
            flash("Edit / Administrative access is restricted to Super Admin only.", "danger")
            return redirect(request.referrer or url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper


def get_scope_branch_id(explicit_param: str = None) -> str:
    if session.get("role") != "super_admin":
        return session.get("branch_id") or ""
    if explicit_param is not None:
        return explicit_param.strip()
    if "branch_id" in request.args:
        return request.args.get("branch_id", "").strip()
    return session.get("active_branch_filter", "")


def get_write_branch_id(form_branch_id: str = None) -> str:
    if session.get("role") != "super_admin":
        return session.get("branch_id") or ""
    bid = (form_branch_id or "").strip()
    if bid:
        return bid
    if session.get("active_branch_filter"):
        return session["active_branch_filter"]
    conn = get_db()
    row = conn.execute("SELECT id FROM branches WHERE is_active = 1 ORDER BY code LIMIT 1").fetchone()
    conn.close()
    return row["id"] if row else ""


@app.after_request
def auto_push_on_mutation(response):
    """Instantly push local SQLite changes to Multi-PC Firebase RTDB after any POST mutation."""
    if request.method == "POST" and response.status_code in (200, 201, 302, 303):
        p = request.path or ""
        if p not in ("/login", "/set-branch-filter", "/api/sync", "/api/updates/install"):
            sync_manager.trigger_quick_push()
    return response


@app.context_processor
def inject_globals():
    if "user_id" not in session:
        return {"app_name": Config.APP_NAME}

    conn = get_db()
    try:
        branches = conn.execute("SELECT * FROM branches WHERE is_active = 1 ORDER BY code").fetchall()
        scope_bid = get_scope_branch_id()
        if scope_bid:
            pending_exp = conn.execute(
                "SELECT COUNT(*) FROM expenses WHERE branch_id = ? AND status = 'Pending'",
                (scope_bid,),
            ).fetchone()[0]
        else:
            pending_exp = conn.execute(
                "SELECT COUNT(*) FROM expenses WHERE status = 'Pending'"
            ).fetchone()[0]
        company_name = get_setting(conn, "company_name", "Prajamach Global Solution")
        pwa_url = get_setting(conn, "pwa_public_url", "").strip()
    finally:
        conn.close()

    sync_mode, sync_msg = sync_manager.detect_mode()
    lic = get_license_status()
    return {
        "app_name": Config.APP_NAME,
        "app_version": APP_VERSION,
        "license_info": lic,
        "company_name": company_name,
        "all_branches": branches,
        "active_branch_id": scope_bid,
        "pending_expense_count": pending_exp,
        "sync_mode": sync_mode,
        "sync_mode_msg": sync_msg,
        "pwa_public_url": pwa_url,
        "today_date": today_str(),
        "current_month": current_month_str(),
        "staff_types": list(STAFF_TYPE_PREFIXES.keys()),
        "staff_type_prefixes": STAFF_TYPE_PREFIXES,
    }


@app.route("/set-branch-filter", methods=["POST"])
@login_required
def set_branch_filter():
    if session.get("role") == "super_admin":
        session["active_branch_filter"] = request.form.get("branch_id", "").strip()
    return redirect(request.referrer or url_for("dashboard"))


# ---------------------------------------------------------------------------
# LOGIN / LOGOUT
# ---------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        def _lookup_user():
            c = get_db()
            try:
                return c.execute(
                    """SELECT u.*, b.name AS branch_name, b.code AS branch_code
                       FROM users u LEFT JOIN branches b ON u.branch_id = b.id
                       WHERE LOWER(u.username) = ? AND u.is_active = 1""",
                    (username,),
                ).fetchone()
            finally:
                c.close()

        user = _lookup_user()
        # Multi-PC First Login / Password Reset Sync:
        # If user doesn't exist locally yet OR password was recently updated on Super Admin PC,
        # pull latest branches & users from Firebase RTDB automatically and re-verify!
        if not user or not verify_user_password(user["password_hash"], password):
            if sync_manager.pull_auth_masters_now():
                user = _lookup_user()

        if user and verify_user_password(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            session["branch_id"] = user["branch_id"] or ""
            session["branch_name"] = user["branch_name"] or "All Branches (Super Admin)"
            session["branch_code"] = user["branch_code"] or "ALL"
            session["active_branch_filter"] = "" if user["role"] == "super_admin" else (user["branch_id"] or "")

            # Lock this PC's sync scope to ALL (Super Admin) or this Branch Manager's branch_id
            scope = "ALL" if user["role"] == "super_admin" else (user["branch_id"] or "ALL")
            sync_manager.set_device_scope(scope)
            # Pull latest cloud data right away (fast background sync)
            sync_manager.trigger_full_sync_async()

            flash(f"Welcome, {user['full_name']}!", "success")
            return redirect(request.args.get("next") or url_for("dashboard"))

        flash("Invalid username or password. Please check with Super Admin.", "danger")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out safely.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------------------

@app.route("/")
@login_required
def dashboard():
    scope_bid = get_scope_branch_id()
    conn = get_db()
    try:
        where_b = " WHERE branch_id = ? " if scope_bid else ""
        params = (scope_bid,) if scope_bid else ()

        total_sales = conn.execute(f"SELECT COALESCE(SUM(total_amount), 0) FROM sales{where_b}", params).fetchone()[0]
        sales_count = conn.execute(f"SELECT COUNT(*) FROM sales{where_b}", params).fetchone()[0]
        total_purchases = conn.execute(f"SELECT COALESCE(SUM(total_amount), 0) FROM purchases{where_b}", params).fetchone()[0]
        purchases_count = conn.execute(f"SELECT COUNT(*) FROM purchases{where_b}", params).fetchone()[0]

        if scope_bid:
            stock_val = conn.execute(
                """SELECT COALESCE(SUM(bs.quantity * p.purchase_price), 0)
                   FROM branch_stock bs JOIN products p ON bs.product_id = p.id WHERE bs.branch_id = ?""",
                (scope_bid,),
            ).fetchone()[0]
            low_stock_items = conn.execute(
                """SELECT p.sku, p.name, b.code AS branch_code, bs.quantity, p.reorder_level
                   FROM branch_stock bs JOIN products p ON bs.product_id = p.id JOIN branches b ON bs.branch_id = b.id
                   WHERE bs.branch_id = ? AND bs.quantity <= p.reorder_level ORDER BY bs.quantity ASC LIMIT 8""",
                (scope_bid,),
            ).fetchall()
            emp_count = conn.execute("SELECT COUNT(*) FROM employees WHERE branch_id = ? AND is_active = 1", (scope_bid,)).fetchone()[0]
            present_today = conn.execute("SELECT COUNT(*) FROM employee_attendance WHERE branch_id = ? AND att_date = ? AND status IN ('Present', 'Half Day')", (scope_bid, today_str())).fetchone()[0]
            field_exp_pending = conn.execute(
                "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses WHERE branch_id = ? AND status = 'Pending'",
                (scope_bid,),
            ).fetchone()
            total_advances = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM employee_advances WHERE branch_id = ?", (scope_bid,)).fetchone()[0]
            total_valid_exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE branch_id = ? AND employee_id IS NOT NULL AND status != 'Rejected'", (scope_bid,)).fetchone()[0]
            recent_expenses = conn.execute(
                """SELECT e.*, b.code AS branch_code, emp.full_name AS emp_name, emp.emp_code
                   FROM expenses e JOIN branches b ON e.branch_id = b.id LEFT JOIN employees emp ON e.employee_id = emp.id
                   WHERE e.branch_id = ? ORDER BY e.created_at DESC LIMIT 8""",
                (scope_bid,),
            ).fetchall()
            recent_sales = conn.execute(
                """SELECT s.*, c.name AS customer_name, b.code AS branch_code
                   FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
                   WHERE s.branch_id = ? ORDER BY s.created_at DESC LIMIT 6""",
                (scope_bid,),
            ).fetchall()
        else:
            stock_val = conn.execute(
                "SELECT COALESCE(SUM(bs.quantity * p.purchase_price), 0) FROM branch_stock bs JOIN products p ON bs.product_id = p.id"
            ).fetchone()[0]
            low_stock_items = conn.execute(
                """SELECT p.sku, p.name, b.code AS branch_code, bs.quantity, p.reorder_level
                   FROM branch_stock bs JOIN products p ON bs.product_id = p.id JOIN branches b ON bs.branch_id = b.id
                   WHERE bs.quantity <= p.reorder_level ORDER BY bs.quantity ASC LIMIT 8"""
            ).fetchall()
            emp_count = conn.execute("SELECT COUNT(*) FROM employees WHERE is_active = 1").fetchone()[0]
            present_today = conn.execute("SELECT COUNT(*) FROM employee_attendance WHERE att_date = ? AND status IN ('Present', 'Half Day')", (today_str(),)).fetchone()[0]
            field_exp_pending = conn.execute(
                "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses WHERE status = 'Pending'"
            ).fetchone()
            total_advances = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM employee_advances").fetchone()[0]
            total_valid_exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE employee_id IS NOT NULL AND status != 'Rejected'").fetchone()[0]
            recent_expenses = conn.execute(
                """SELECT e.*, b.code AS branch_code, emp.full_name AS emp_name, emp.emp_code
                   FROM expenses e JOIN branches b ON e.branch_id = b.id LEFT JOIN employees emp ON e.employee_id = emp.id
                   ORDER BY e.created_at DESC LIMIT 8"""
            ).fetchall()
            recent_sales = conn.execute(
                """SELECT s.*, c.name AS customer_name, b.code AS branch_code
                   FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
                   ORDER BY s.created_at DESC LIMIT 6"""
            ).fetchall()

        branch_summary = []
        if session.get("role") == "super_admin":
            branches = conn.execute("SELECT * FROM branches WHERE is_active = 1 ORDER BY code").fetchall()
            for br in branches:
                bid = br["id"]
                b_sales = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM sales WHERE branch_id = ?", (bid,)).fetchone()[0]
                b_pur = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM purchases WHERE branch_id = ?", (bid,)).fetchone()[0]
                b_exp = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE branch_id = ? AND status != 'Rejected'", (bid,)).fetchone()[0]
                b_pend = conn.execute("SELECT COUNT(*) FROM expenses WHERE branch_id = ? AND status = 'Pending'", (bid,)).fetchone()[0]
                b_emps = conn.execute("SELECT COUNT(*) FROM employees WHERE branch_id = ? AND is_active = 1", (bid,)).fetchone()[0]
                b_pres = conn.execute("SELECT COUNT(*) FROM employee_attendance WHERE branch_id = ? AND att_date = ? AND status IN ('Present','Half Day')", (bid, today_str())).fetchone()[0]
                b_stk = conn.execute(
                    "SELECT COALESCE(SUM(bs.quantity * p.purchase_price), 0) FROM branch_stock bs JOIN products p ON bs.product_id = p.id WHERE bs.branch_id = ?",
                    (bid,),
                ).fetchone()[0]
                branch_summary.append({
                    "id": bid, "code": br["code"], "name": br["name"],
                    "sales": b_sales, "purchases": b_pur, "expenses": b_exp,
                    "pending_exp": b_pend, "employees": b_emps, "present_today": b_pres,
                    "stock_val": b_stk,
                })
    finally:
        conn.close()

    return render_template(
        "dashboard.html",
        kpis={
            "total_sales": total_sales,
            "sales_count": sales_count,
            "total_purchases": total_purchases,
            "purchases_count": purchases_count,
            "stock_val": stock_val,
            "emp_count": emp_count,
            "present_today": present_today,
            "pending_exp_amount": field_exp_pending[0],
            "pending_exp_count": field_exp_pending[1],
            "total_advances": total_advances,
            "member_balance": round(float(total_advances) - float(total_valid_exp), 2),
        },
        low_stock_items=low_stock_items,
        recent_expenses=recent_expenses,
        recent_sales=recent_sales,
        branch_summary=branch_summary,
    )


# ---------------------------------------------------------------------------
# MASTERS: BRANCHES & ADMIN USERS (SUPER ADMIN ONLY)
# ---------------------------------------------------------------------------

@app.route("/masters/branches", methods=["GET", "POST"])
@super_admin_required
def branches_master():
    conn = get_db()
    if request.method == "POST":
        bid = request.form.get("id", "").strip()
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        phone = request.form.get("phone", "").strip()
        gstin = request.form.get("gstin", "").strip().upper()
        now = utc_now()
        try:
            if bid:
                conn.execute(
                    """UPDATE branches SET code=?, name=?, address=?, city=?, phone=?, gstin=?, updated_at=?, sync_status='pending'
                       WHERE id=?""",
                    (code, name, address, city, phone, gstin, now, bid),
                )
                flash("Branch updated successfully.", "success")
            else:
                new_bid = new_id("br")
                conn.execute(
                    """INSERT INTO branches (id, code, name, address, city, phone, gstin, is_active, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                    (new_bid, code, name, address, city, phone, gstin, now, now),
                )
                admin_user = request.form.get("admin_username", "").strip().lower()
                admin_pass = request.form.get("admin_password", "").strip()
                if admin_user and len(admin_pass) >= 4:
                    conn.execute(
                        """INSERT INTO users (id, username, full_name, password_hash, role, branch_id, phone, email, is_active, created_at, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, 'branch_admin', ?, ?, '', 1, ?, ?, 'pending')""",
                        (new_id("usr"), admin_user, f"{name} Manager", generate_password_hash(admin_pass), new_bid, phone, now, now),
                    )
                    session["branch_onboarding_card"] = {
                        "branch_code": code,
                        "branch_name": name,
                        "city": city,
                        "phone": phone,
                        "username": admin_user,
                        "password": admin_pass,
                    }
                    flash(f"Branch '{code} - {name}' & Branch Manager login '{admin_user}' created and synced!", "success")
                else:
                    flash(f"New branch '{code} - {name}' added successfully.", "success")
            conn.commit()
        except Exception as exc:
            flash(f"Error saving branch: {exc}", "danger")
        conn.close()
        return redirect(url_for("branches_master"))

    rows = conn.execute(
        """SELECT b.*,
                  (SELECT GROUP_CONCAT(u.username, ', ') FROM users u WHERE u.branch_id = b.id AND u.role = 'branch_admin' AND u.is_active = 1) AS manager_usernames,
                  (SELECT COUNT(*) FROM employees e WHERE e.branch_id = b.id AND e.is_active = 1) AS staff_count
           FROM branches b ORDER BY b.code"""
    ).fetchall()
    conn.close()
    branch_card = session.pop("branch_onboarding_card", None)
    setup_download_url = f"https://github.com/beyondexcelsolution-web/Projects/releases/download/prajamach-v{APP_VERSION}/Prajamach_ERP_Setup.exe"
    return render_template("masters/branches.html", branches=rows, branch_card=branch_card, setup_download_url=setup_download_url)


@app.route("/masters/users", methods=["GET", "POST"])
@super_admin_required
def users_master():
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        now = utc_now()
        try:
            if action == "reset_password":
                uid = request.form.get("user_id", "")
                new_pwd = request.form.get("new_password", "").strip()
                if len(new_pwd) < 4:
                    flash("Password must be at least 4 characters.", "danger")
                else:
                    conn.execute(
                        "UPDATE users SET password_hash=?, updated_at=?, sync_status='pending' WHERE id=?",
                        (generate_password_hash(new_pwd), now, uid),
                    )
                    conn.commit()
                    flash("Password updated successfully.", "success")
            else:
                username = request.form.get("username", "").strip().lower()
                full_name = request.form.get("full_name", "").strip()
                role = request.form.get("role", "branch_admin")
                branch_id = None if role == "super_admin" else (request.form.get("branch_id") or None)
                password = request.form.get("password", "").strip()
                phone = request.form.get("phone", "").strip()
                email = request.form.get("email", "").strip()
                conn.execute(
                    """INSERT INTO users (id, username, full_name, password_hash, role, branch_id, phone, email, is_active, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                    (new_id("usr"), username, full_name, generate_password_hash(password), role, branch_id, phone, email, now, now),
                )
                conn.commit()
                flash(f"Admin user '{username}' created.", "success")
        except Exception as exc:
            flash(f"Error saving admin user: {exc}", "danger")
        conn.close()
        return redirect(url_for("users_master"))

    users = conn.execute(
        """SELECT u.*, b.name AS branch_name, b.code AS branch_code
           FROM users u LEFT JOIN branches b ON u.branch_id = b.id ORDER BY u.role DESC, u.username"""
    ).fetchall()
    branches = conn.execute("SELECT * FROM branches WHERE is_active = 1 ORDER BY code").fetchall()
    conn.close()
    return render_template("masters/users.html", users=users, branches=branches)


# ---------------------------------------------------------------------------
# MASTERS: CATEGORIES, UNITS & EXPENSE CATEGORIES
# ---------------------------------------------------------------------------

@app.route("/masters/categories", methods=["GET", "POST"])
@login_required
def categories_master():
    conn = get_db()
    if request.method == "POST":
        kind = request.form.get("kind", "")
        name = request.form.get("name", "").strip()
        extra = request.form.get("extra", "").strip()
        now = utc_now()
        try:
            if kind == "product_category":
                conn.execute(
                    "INSERT INTO product_categories (id, name, description, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
                    (new_id("pcat"), name, extra, now),
                )
                flash("Product category added.", "success")
            elif kind == "unit":
                conn.execute(
                    "INSERT INTO units (id, name, short_name, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
                    (new_id("unit"), name, extra.upper() or name[:4].upper(), now),
                )
                flash("Unit added.", "success")
            elif kind == "expense_category":
                conn.execute(
                    "INSERT INTO expense_categories (id, name, description, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
                    (new_id("ecat"), name, extra, now),
                )
                flash("Expense category added.", "success")
            conn.commit()
        except Exception as exc:
            flash(f"Could not save entry: {exc}", "danger")
        conn.close()
        return redirect(url_for("categories_master"))

    p_cats = conn.execute("SELECT * FROM product_categories ORDER BY name").fetchall()
    units = conn.execute("SELECT * FROM units ORDER BY name").fetchall()
    e_cats = conn.execute("SELECT * FROM expense_categories ORDER BY name").fetchall()
    conn.close()
    return render_template("masters/categories.html", p_cats=p_cats, units=units, e_cats=e_cats)


# ---------------------------------------------------------------------------
# MASTERS: PRODUCTS (EDIT STRICTLY SUPER ADMIN ONLY)
# ---------------------------------------------------------------------------

@app.route("/masters/products", methods=["GET", "POST"])
@login_required
def products_master():
    conn = get_db()
    if request.method == "POST":
        pid = request.form.get("id", "").strip()
        if pid and session.get("role") != "super_admin":
            conn.close()
            flash("Permission denied: Only Super Admin can edit existing products.", "danger")
            return redirect(url_for("products_master"))

        sku = request.form.get("sku", "").strip().upper()
        name = request.form.get("name", "").strip()
        category_id = request.form.get("category_id") or None
        unit_id = request.form.get("unit_id") or None
        hsn_code = request.form.get("hsn_code", "").strip()
        purchase_price = float(request.form.get("purchase_price") or 0)
        sale_price = float(request.form.get("sale_price") or 0)
        gst_rate = float(request.form.get("gst_rate") or 0)
        reorder_level = float(request.form.get("reorder_level") or 5)
        opening_stock = float(request.form.get("opening_stock") or 0)
        description = request.form.get("description", "").strip()
        now = utc_now()

        try:
            if pid:
                conn.execute(
                    """UPDATE products SET sku=?, name=?, category_id=?, unit_id=?, hsn_code=?,
                       purchase_price=?, sale_price=?, gst_rate=?, reorder_level=?, description=?, updated_at=?, sync_status='pending'
                       WHERE id=?""",
                    (sku, name, category_id, unit_id, hsn_code, purchase_price, sale_price, gst_rate, reorder_level, description, now, pid),
                )
                flash("Product updated successfully (Super Admin).", "success")
            else:
                new_pid = new_id("prd")
                conn.execute(
                    """INSERT INTO products (id, sku, name, category_id, unit_id, hsn_code, purchase_price, sale_price, gst_rate, reorder_level, description, is_active, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                    (new_pid, sku, name, category_id, unit_id, hsn_code, purchase_price, sale_price, gst_rate, reorder_level, description, now, now),
                )
                if opening_stock > 0:
                    target_bid = get_write_branch_id(request.form.get("branch_id"))
                    adjust_branch_stock(
                        conn, target_bid, new_pid, opening_stock, "IN", "OPENING",
                        reference_id=new_pid, reference_no=f"OPEN-{sku}", unit_price=purchase_price,
                        notes="Opening stock on product creation", created_by=session.get("username", ""),
                    )
                flash(f"Product '{name}' added successfully.", "success")
            conn.commit()
        except Exception as exc:
            flash(f"Error saving product: {exc}", "danger")
        conn.close()
        return redirect(url_for("products_master"))

    q = request.args.get("q", "").strip()
    sql = """SELECT p.*, pc.name AS category_name, u.short_name AS unit_short
             FROM products p LEFT JOIN product_categories pc ON p.category_id = pc.id
             LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1"""
    params = []
    if q:
        sql += " AND (p.name LIKE ? OR p.sku LIKE ? OR p.hsn_code LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    sql += " ORDER BY p.created_at DESC"
    products = conn.execute(sql, params).fetchall()
    p_cats = conn.execute("SELECT * FROM product_categories WHERE is_active = 1 ORDER BY name").fetchall()
    units = conn.execute("SELECT * FROM units WHERE is_active = 1 ORDER BY name").fetchall()
    conn.close()
    return render_template("masters/products.html", products=products, p_cats=p_cats, units=units, q=q)


@app.route("/masters/products/export/<fmt>")
@login_required
def export_products(fmt):
    conn = get_db()
    rows_db = conn.execute(
        """SELECT p.sku, p.name, COALESCE(pc.name, '-'), COALESCE(u.short_name, 'PCS'),
                  p.hsn_code, p.purchase_price, p.sale_price, p.gst_rate, p.reorder_level
           FROM products p LEFT JOIN product_categories pc ON p.category_id = pc.id
           LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name"""
    ).fetchall()
    conn.close()
    headers = ["SKU", "Product Name", "Category", "Unit", "HSN", "Purchase Rate", "Sale Rate", "GST %", "Reorder Lvl"]
    data = [list(r) for r in rows_db]
    if fmt == "excel":
        buf = build_excel_report("Product Master Catalog", "Prajamach Global Solution", headers, data, numeric_cols=[5, 6, 7, 8])
        return send_file(buf, as_attachment=True, download_name="products_master.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Product Master Catalog", "Prajamach Global Solution", headers, data, col_weights=[1.1, 2.4, 1.3, 0.7, 0.9, 1.1, 1.1, 0.7, 0.9], numeric_cols=[5, 6, 7, 8])
    return send_file(buf, as_attachment=True, download_name="products_master.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# MASTERS: CUSTOMERS & VENDORS (EDIT STRICTLY SUPER ADMIN ONLY)
# ---------------------------------------------------------------------------

@app.route("/masters/customers", methods=["GET", "POST"])
@login_required
def customers_master():
    conn = get_db()
    if request.method == "POST":
        cid = request.form.get("id", "").strip()
        if cid and session.get("role") != "super_admin":
            conn.close()
            flash("Permission denied: Only Super Admin can edit customer records.", "danger")
            return redirect(url_for("customers_master"))

        branch_id = get_write_branch_id(request.form.get("branch_id"))
        if not branch_id:
            conn.close()
            flash("Please create at least one Branch first in Masters -> Branches.", "warning")
            return redirect(url_for("branches_master"))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        gstin = request.form.get("gstin", "").strip().upper()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        opening_balance = float(request.form.get("opening_balance") or 0)
        now = utc_now()
        try:
            if cid:
                conn.execute(
                    """UPDATE customers SET branch_id=?, name=?, phone=?, email=?, gstin=?, address=?, city=?, opening_balance=?, updated_at=?, sync_status='pending'
                       WHERE id=?""",
                    (branch_id, name, phone, email, gstin, address, city, opening_balance, now, cid),
                )
                flash("Customer updated (Super Admin).", "success")
            else:
                conn.execute(
                    """INSERT INTO customers (id, branch_id, name, phone, email, gstin, address, city, opening_balance, is_active, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                    (new_id("cust"), branch_id, name, phone, email, gstin, address, city, opening_balance, now, now),
                )
                flash(f"Customer '{name}' added.", "success")
            conn.commit()
        except Exception as exc:
            flash(f"Error saving customer: {exc}", "danger")
        conn.close()
        return redirect(url_for("customers_master"))

    scope_bid = get_scope_branch_id()
    q = request.args.get("q", "").strip()
    sql = "SELECT c.*, b.code AS branch_code, b.name AS branch_name FROM customers c JOIN branches b ON c.branch_id = b.id WHERE c.is_active = 1"
    params = []
    if scope_bid:
        sql += " AND c.branch_id = ?"
        params.append(scope_bid)
    if q:
        sql += " AND (c.name LIKE ? OR c.phone LIKE ? OR c.city LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    sql += " ORDER BY c.created_at DESC"
    customers = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template("masters/customers.html", customers=customers, q=q)


@app.route("/masters/vendors", methods=["GET", "POST"])
@login_required
def vendors_master():
    conn = get_db()
    if request.method == "POST":
        vid = request.form.get("id", "").strip()
        if vid and session.get("role") != "super_admin":
            conn.close()
            flash("Permission denied: Only Super Admin can edit supplier/vendor records.", "danger")
            return redirect(url_for("vendors_master"))

        branch_id = get_write_branch_id(request.form.get("branch_id"))
        if not branch_id:
            conn.close()
            flash("Please create at least one Branch first in Masters -> Branches.", "warning")
            return redirect(url_for("branches_master"))
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        gstin = request.form.get("gstin", "").strip().upper()
        address = request.form.get("address", "").strip()
        city = request.form.get("city", "").strip()
        opening_balance = float(request.form.get("opening_balance") or 0)
        now = utc_now()
        try:
            if vid:
                conn.execute(
                    """UPDATE vendors SET branch_id=?, name=?, phone=?, email=?, gstin=?, address=?, city=?, opening_balance=?, updated_at=?, sync_status='pending'
                       WHERE id=?""",
                    (branch_id, name, phone, email, gstin, address, city, opening_balance, now, vid),
                )
                flash("Supplier/Vendor updated (Super Admin).", "success")
            else:
                conn.execute(
                    """INSERT INTO vendors (id, branch_id, name, phone, email, gstin, address, city, opening_balance, is_active, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                    (new_id("vnd"), branch_id, name, phone, email, gstin, address, city, opening_balance, now, now),
                )
                flash(f"Supplier/Vendor '{name}' added.", "success")
            conn.commit()
        except Exception as exc:
            flash(f"Error saving vendor: {exc}", "danger")
        conn.close()
        return redirect(url_for("vendors_master"))

    scope_bid = get_scope_branch_id()
    q = request.args.get("q", "").strip()
    sql = "SELECT v.*, b.code AS branch_code, b.name AS branch_name FROM vendors v JOIN branches b ON v.branch_id = b.id WHERE v.is_active = 1"
    params = []
    if scope_bid:
        sql += " AND v.branch_id = ?"
        params.append(scope_bid)
    if q:
        sql += " AND (v.name LIKE ? OR v.phone LIKE ? OR v.city LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    sql += " ORDER BY v.created_at DESC"
    vendors = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template("masters/vendors.html", vendors=vendors, q=q)


# ---------------------------------------------------------------------------
# MASTERS: FIELD SALES EMPLOYEES (SALARY, INCENTIVE %, SIM + SUPER ADMIN EDIT)
# ---------------------------------------------------------------------------

@app.route("/api/next-emp-code")
@login_required
def api_next_emp_code():
    branch_id = get_write_branch_id(request.args.get("branch_id"))
    staff_type = request.args.get("staff_type", "Field Sales Executive").strip()
    conn = get_db()
    code = generate_employee_code(conn, branch_id, staff_type)
    conn.close()
    return jsonify({"ok": True, "emp_code": code, "prefix_map": STAFF_TYPE_PREFIXES})


@app.route("/masters/employees", methods=["GET", "POST"])
@login_required
def employees_master():
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action", "save")
        now = utc_now()
        try:
            if action == "reset_password":
                if session.get("role") != "super_admin":
                    flash("Only Super Admin can edit/reset employee credentials.", "danger")
                else:
                    eid = request.form.get("emp_id", "")
                    new_pwd = request.form.get("new_password", "").strip()
                    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (eid,)).fetchone()
                    if emp and len(new_pwd) >= 4:
                        conn.execute(
                            "UPDATE employees SET password_hash=?, pwa_pass_hash=?, app_pass_hint=?, updated_at=?, sync_status='pending' WHERE id=?",
                            (generate_password_hash(new_pwd), hash_pwa_password(emp["emp_code"], new_pwd), new_pwd, now, eid),
                        )
                        conn.commit()
                        session["onboarding_card"] = {
                            "emp_code": emp["emp_code"], "full_name": emp["full_name"],
                            "phone": emp["phone"], "password": new_pwd, "staff_type": emp["staff_type"],
                        }
                        flash(f"Password reset for {emp['emp_code']}.", "success")
            elif action == "toggle":
                if session.get("role") != "super_admin":
                    flash("Only Super Admin can enable/disable employees.", "danger")
                else:
                    eid = request.form.get("emp_id", "")
                    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (eid,)).fetchone()
                    if emp:
                        conn.execute(
                            "UPDATE employees SET is_active=?, updated_at=?, sync_status='pending' WHERE id=?",
                            (0 if emp["is_active"] else 1, now, eid),
                        )
                        conn.commit()
                        flash("Staff status updated.", "info")
            else:
                eid = request.form.get("id", "").strip()
                if eid and session.get("role") != "super_admin":
                    conn.close()
                    flash("Permission denied: Only Super Admin can edit staff details.", "danger")
                    return redirect(url_for("employees_master"))

                branch_id = get_write_branch_id(request.form.get("branch_id"))
                valid_br = conn.execute("SELECT id FROM branches WHERE id = ? AND is_active = 1", (branch_id,)).fetchone() if branch_id else None
                if not valid_br:
                    conn.close()
                    flash("Branch not found. Please sign in again or create a Branch first in Masters -> Branches.", "warning")
                    return redirect(url_for("branches_master") if session.get("role") == "super_admin" else url_for("logout"))
                staff_type = request.form.get("staff_type", "Field Sales Executive").strip()
                emp_code = request.form.get("emp_code", "").strip().upper()
                if not eid and not emp_code:
                    emp_code = generate_employee_code(conn, branch_id, staff_type)
                full_name = request.form.get("full_name", "").strip()
                phone = request.form.get("phone", "").strip()
                email = request.form.get("email", "").strip()
                designation = request.form.get("designation", "").strip() or staff_type
                monthly_budget = float(request.form.get("monthly_budget") or 0)
                base_salary = float(request.form.get("base_salary") or 18000)
                incentive_percent = float(request.form.get("incentive_percent") or 0)
                assigned_sim = request.form.get("assigned_sim_number", "").strip()
                password = request.form.get("password", "").strip()

                if eid:
                    conn.execute(
                        """UPDATE employees SET branch_id=?, staff_type=?, full_name=?, phone=?, email=?, designation=?, monthly_budget=?,
                           base_salary=?, incentive_percent=?, assigned_sim_number=?, updated_at=?, sync_status='pending'
                           WHERE id=?""",
                        (branch_id, staff_type, full_name, phone, email, designation, monthly_budget, base_salary, incentive_percent, assigned_sim, now, eid),
                    )
                    flash("Staff details updated (Super Admin).", "success")
                else:
                    if not password or len(password) < 4:
                        password = "emp" + emp_code.split("-")[-1]
                    conn.execute(
                        """INSERT INTO employees (id, emp_code, full_name, phone, email, staff_type, designation, branch_id, password_hash, pwa_pass_hash, app_pass_hint, monthly_budget, base_salary, incentive_percent, assigned_sim_number, is_active, created_at, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                        (
                            new_id("emp"), emp_code, full_name, phone, email, staff_type, designation, branch_id,
                            generate_password_hash(password), hash_pwa_password(emp_code, password), password,
                            monthly_budget, base_salary, incentive_percent, assigned_sim, now, now,
                        ),
                    )
                    session["onboarding_card"] = {
                        "emp_code": emp_code, "full_name": full_name, "phone": phone,
                        "password": password, "staff_type": staff_type,
                    }
                    flash(f"Staff '{full_name}' added with Auto ID {emp_code}!", "success")
                conn.commit()
        except Exception as exc:
            flash(f"Error saving staff: {exc}", "danger")
        conn.close()
        return redirect(url_for("employees_master"))

    scope_bid = get_scope_branch_id()
    type_filter = request.args.get("staff_type", "").strip()
    sql = """SELECT e.*, b.code AS branch_code, b.name AS branch_name,
                    (SELECT COALESCE(SUM(av.amount), 0) FROM employee_advances av WHERE av.employee_id = e.id) AS total_adv,
                    (SELECT COALESCE(SUM(ex.amount), 0) FROM expenses ex WHERE ex.employee_id = e.id AND ex.status != 'Rejected') AS total_exp
             FROM employees e JOIN branches b ON e.branch_id = b.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    if type_filter:
        sql += " AND e.staff_type = ?"
        params.append(type_filter)
    sql += " ORDER BY b.code, e.staff_type, e.emp_code"
    employees = conn.execute(sql, params).fetchall()
    default_bid = get_write_branch_id()
    next_emp_code = generate_employee_code(conn, default_bid, "Field Sales Executive")
    pwa_url = get_setting(conn, "pwa_public_url", "").strip() or (request.host_url.rstrip("/") + "/field-app/")
    conn.close()
    onboarding_card = session.pop("onboarding_card", None)
    return render_template(
        "masters/employees.html",
        employees=employees, pwa_url=pwa_url, onboarding_card=onboarding_card,
        type_filter=type_filter, next_emp_code=next_emp_code,
    )


# ---------------------------------------------------------------------------
# INVENTORY: CURRENT STOCK & STOCK-IN / STOCK-OUT
# ---------------------------------------------------------------------------

@app.route("/inventory/stock")
@login_required
def inventory_stock():
    scope_bid = get_scope_branch_id()
    q = request.args.get("q", "").strip()
    low_only = request.args.get("low_only", "") == "1"

    conn = get_db()
    sql = """SELECT b.code AS branch_code, b.name AS branch_name, b.id AS branch_id,
                    p.id AS product_id, p.sku, p.name AS product_name,
                    COALESCE(pc.name, '-') AS category_name, COALESCE(u.short_name, 'PCS') AS unit_short,
                    p.purchase_price, p.sale_price, p.reorder_level,
                    COALESCE(bs.quantity, 0) AS quantity,
                    (COALESCE(bs.quantity, 0) * p.purchase_price) AS stock_value
             FROM products p CROSS JOIN branches b
             LEFT JOIN branch_stock bs ON bs.product_id = p.id AND bs.branch_id = b.id
             LEFT JOIN product_categories pc ON p.category_id = pc.id
             LEFT JOIN units u ON p.unit_id = u.id
             WHERE p.is_active = 1 AND b.is_active = 1"""
    params = []
    if scope_bid:
        sql += " AND b.id = ?"
        params.append(scope_bid)
    if q:
        sql += " AND (p.name LIKE ? OR p.sku LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])
    if low_only:
        sql += " AND COALESCE(bs.quantity, 0) <= p.reorder_level"
    sql += " ORDER BY b.code, p.name"
    items = conn.execute(sql, params).fetchall()
    total_qty = sum(float(r["quantity"]) for r in items)
    total_val = sum(float(r["stock_value"]) for r in items)
    conn.close()
    return render_template("inventory/stock.html", items=items, total_qty=total_qty, total_val=total_val, q=q, low_only=low_only)


@app.route("/inventory/stock/export/<fmt>")
@login_required
def export_stock(fmt):
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT b.code, p.sku, p.name, COALESCE(pc.name, '-'), COALESCE(u.short_name, 'PCS'),
                    COALESCE(bs.quantity, 0), p.reorder_level, p.purchase_price, p.sale_price,
                    (COALESCE(bs.quantity, 0) * p.purchase_price)
             FROM products p CROSS JOIN branches b
             LEFT JOIN branch_stock bs ON bs.product_id = p.id AND bs.branch_id = b.id
             LEFT JOIN product_categories pc ON p.category_id = pc.id
             LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 AND b.is_active = 1"""
    params = []
    if scope_bid:
        sql += " AND b.id = ?"
        params.append(scope_bid)
    sql += " ORDER BY b.code, p.name"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()

    total_qty = sum(float(r[5]) for r in rows)
    total_val = sum(float(r[9]) for r in rows)
    headers = ["Branch", "SKU", "Product", "Category", "Unit", "Qty", "Reorder", "Pur. Rate", "Sale Rate", "Stock Value"]
    totals = ["TOTAL", "", "", "", "", total_qty, "", "", "", total_val]
    sub = f"Scope: {session.get('branch_name')}"
    if fmt == "excel":
        buf = build_excel_report("Inventory Stock Report", sub, headers, rows, numeric_cols=[5, 6, 7, 8, 9], totals_row=totals)
        return send_file(buf, as_attachment=True, download_name="inventory_stock.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Inventory Stock Report", sub, headers, rows, col_weights=[0.8, 1.0, 2.2, 1.2, 0.6, 0.8, 0.8, 1.0, 1.0, 1.2], numeric_cols=[5, 6, 7, 8, 9], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name="inventory_stock.pdf", mimetype="application/pdf")


@app.route("/inventory/movements", methods=["GET", "POST"])
@login_required
def stock_movements():
    conn = get_db()
    if request.method == "POST":
        branch_id = get_write_branch_id(request.form.get("branch_id"))
        if not branch_id:
            conn.close()
            flash("Please create at least one Branch first in Masters -> Branches.", "warning")
            return redirect(url_for("branches_master"))
        product_id = request.form.get("product_id", "")
        movement_type = request.form.get("movement_type", "IN")
        quantity = float(request.form.get("quantity") or 0)
        unit_price = float(request.form.get("unit_price") or 0)
        movement_date = request.form.get("movement_date") or today_str()
        notes = request.form.get("notes", "").strip()
        if quantity <= 0 or not product_id:
            flash("Please choose a product and valid quantity > 0.", "danger")
        else:
            ref_type = "MANUAL_IN" if movement_type == "IN" else "MANUAL_OUT"
            adjust_branch_stock(
                conn, branch_id, product_id, quantity, movement_type, ref_type,
                reference_no=f"STK-{movement_type}", unit_price=unit_price,
                notes=notes, created_by=session.get("username", ""), movement_date=movement_date,
            )
            conn.commit()
            flash(f"Stock-{movement_type} recorded successfully.", "success")
        conn.close()
        return redirect(url_for("stock_movements"))

    scope_bid = get_scope_branch_id()
    mtype = request.args.get("type", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    sql = """SELECT sm.*, b.code AS branch_code, p.sku, p.name AS product_name, COALESCE(u.short_name, 'PCS') AS unit_short
             FROM stock_movements sm JOIN branches b ON sm.branch_id = b.id
             JOIN products p ON sm.product_id = p.id LEFT JOIN units u ON p.unit_id = u.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND sm.branch_id = ?"
        params.append(scope_bid)
    if mtype in ("IN", "OUT"):
        sql += " AND sm.movement_type = ?"
        params.append(mtype)
    if date_from:
        sql += " AND sm.movement_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND sm.movement_date <= ?"
        params.append(date_to)
    sql += " ORDER BY sm.movement_date DESC, sm.created_at DESC LIMIT 300"

    movements = conn.execute(sql, params).fetchall()
    products = conn.execute("SELECT * FROM products WHERE is_active = 1 ORDER BY name").fetchall()
    conn.close()
    return render_template("inventory/movements.html", movements=movements, products=products, mtype=mtype, date_from=date_from, date_to=date_to)


@app.route("/inventory/movements/export/<fmt>")
@login_required
def export_movements(fmt):
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT sm.movement_date, b.code, p.sku, p.name, sm.movement_type, sm.quantity,
                    sm.unit_price, sm.reference_type, sm.reference_no, sm.notes, sm.created_by
             FROM stock_movements sm JOIN branches b ON sm.branch_id = b.id JOIN products p ON sm.product_id = p.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND sm.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY sm.movement_date DESC, sm.created_at DESC"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    headers = ["Date", "Branch", "SKU", "Product", "Type", "Qty", "Rate", "Source", "Ref No", "Notes", "By"]
    if fmt == "excel":
        buf = build_excel_report("Stock-In / Stock-Out Register", f"Scope: {session.get('branch_name')}", headers, rows, numeric_cols=[5, 6])
        return send_file(buf, as_attachment=True, download_name="stock_movements.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Stock-In / Stock-Out Register", f"Scope: {session.get('branch_name')}", headers, rows, col_weights=[1.0, 0.7, 0.9, 1.8, 0.6, 0.7, 0.8, 1.0, 1.0, 1.4, 0.8], numeric_cols=[5, 6])
    return send_file(buf, as_attachment=True, download_name="stock_movements.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# PURCHASES & PURCHASE BILLS (EDIT STRICTLY SUPER ADMIN ONLY)
# ---------------------------------------------------------------------------

@app.route("/purchases")
@login_required
def purchases_list():
    scope_bid = get_scope_branch_id()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    status = request.args.get("status", "").strip()

    conn = get_db()
    sql = """SELECT pu.*, v.name AS vendor_name, b.code AS branch_code, b.name AS branch_name
             FROM purchases pu JOIN vendors v ON pu.vendor_id = v.id JOIN branches b ON pu.branch_id = b.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND pu.branch_id = ?"
        params.append(scope_bid)
    if date_from:
        sql += " AND pu.bill_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND pu.bill_date <= ?"
        params.append(date_to)
    if status:
        sql += " AND pu.payment_status = ?"
        params.append(status)
    sql += " ORDER BY pu.bill_date DESC, pu.created_at DESC"
    purchases = conn.execute(sql, params).fetchall()
    total_amt = sum(float(r["total_amount"]) for r in purchases)
    paid_amt = sum(float(r["paid_amount"]) for r in purchases)
    conn.close()
    return render_template("purchases/list.html", purchases=purchases, total_amt=total_amt, paid_amt=paid_amt, date_from=date_from, date_to=date_to, status=status)


@app.route("/purchases/new", methods=["GET", "POST"])
@login_required
def purchase_new():
    conn = get_db()
    if request.method == "POST":
        branch_id = get_write_branch_id(request.form.get("branch_id"))
        if not branch_id:
            conn.close()
            flash("Please create at least one Branch first in Masters -> Branches.", "warning")
            return redirect(url_for("branches_master"))
        vendor_id = request.form.get("vendor_id", "")
        vendor_bill_no = request.form.get("vendor_bill_no", "").strip()
        bill_date = request.form.get("bill_date") or today_str()
        discount = float(request.form.get("discount") or 0)
        paid_amount = float(request.form.get("paid_amount") or 0)
        payment_mode = request.form.get("payment_mode", "Cash")
        notes = request.form.get("notes", "").strip()

        prod_ids = request.form.getlist("product_id[]")
        qtys = request.form.getlist("quantity[]")
        rates = request.form.getlist("unit_price[]")
        gsts = request.form.getlist("gst_rate[]")

        if not vendor_id or not prod_ids:
            flash("Please select a vendor and add at least one product.", "danger")
            conn.close()
            return redirect(url_for("purchase_new"))

        br = conn.execute("SELECT code FROM branches WHERE id = ?", (branch_id,)).fetchone()
        bill_no = next_sequence_no(conn, "purchases", "bill_no", "PUR", br["code"] if br else "BR01")
        purchase_id = new_id("pur")
        now = utc_now()

        subtotal = 0.0
        tax_total = 0.0
        parsed_items = []
        for pid, q_s, r_s, g_s in zip(prod_ids, qtys, rates, gsts):
            if not pid:
                continue
            qty, rate, gst = float(q_s or 0), float(r_s or 0), float(g_s or 0)
            if qty <= 0:
                continue
            p_row = conn.execute(
                "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                (pid,),
            ).fetchone()
            if not p_row:
                continue
            base = round(qty * rate, 2)
            tax = round(base * gst / 100.0, 2)
            line_tot = round(base + tax, 2)
            subtotal += base
            tax_total += tax
            parsed_items.append((p_row, qty, rate, gst, tax, line_tot))

        if not parsed_items:
            flash("No valid line items entered.", "danger")
            conn.close()
            return redirect(url_for("purchase_new"))

        grand_total = round(max(0.0, subtotal + tax_total - discount), 2)
        if paid_amount >= grand_total:
            pay_status, paid_amount = "Paid", grand_total
        elif paid_amount > 0:
            pay_status = "Partial"
        else:
            pay_status = "Pending"

        conn.execute(
            """INSERT INTO purchases (id, bill_no, vendor_bill_no, branch_id, vendor_id, bill_date, subtotal, tax_amount, discount, total_amount, paid_amount, payment_mode, payment_status, notes, created_by, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
            (purchase_id, bill_no, vendor_bill_no, branch_id, vendor_id, bill_date, round(subtotal, 2), round(tax_total, 2), discount, grand_total, round(paid_amount, 2), payment_mode, pay_status, notes, session.get("username", ""), now, now),
        )

        for p_row, qty, rate, gst, tax, line_tot in parsed_items:
            conn.execute(
                """INSERT INTO purchase_items (id, purchase_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id("pi"), purchase_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
            )
            adjust_branch_stock(
                conn, branch_id, p_row["id"], qty, "IN", "PURCHASE",
                reference_id=purchase_id, reference_no=bill_no, unit_price=rate,
                notes=f"Purchase Bill {bill_no}", created_by=session.get("username", ""), movement_date=bill_date,
            )

        conn.commit()
        conn.close()
        flash(f"Purchase Bill {bill_no} created & stock added!", "success")
        return redirect(url_for("purchase_view", purchase_id=purchase_id))

    scope_bid = get_scope_branch_id()
    if scope_bid:
        vendors = conn.execute("SELECT * FROM vendors WHERE branch_id = ? AND is_active = 1 ORDER BY name", (scope_bid,)).fetchall()
    else:
        vendors = conn.execute("SELECT v.*, b.code AS branch_code FROM vendors v JOIN branches b ON v.branch_id = b.id WHERE v.is_active = 1 ORDER BY v.name").fetchall()
    products = conn.execute("SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name").fetchall()
    products_json = json.dumps([dict(p) for p in products])
    conn.close()
    return render_template("purchases/form.html", vendors=vendors, products=products, products_json=products_json, edit_bill=None, edit_items_json="[]")


@app.route("/purchases/<purchase_id>/edit", methods=["GET", "POST"])
@super_admin_required
def purchase_edit(purchase_id):
    """Super Admin ONLY: Edit an existing Purchase Bill & reconcile stock cleanly."""
    conn = get_db()
    bill = conn.execute("SELECT * FROM purchases WHERE id = ?", (purchase_id,)).fetchone()
    if not bill:
        conn.close()
        flash("Purchase bill not found.", "danger")
        return redirect(url_for("purchases_list"))

    if request.method == "POST":
        old_items = conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ?", (purchase_id,)).fetchall()
        # Reverse old stock
        for oi in old_items:
            adjust_branch_stock(
                conn, bill["branch_id"], oi["product_id"], float(oi["quantity"]), "OUT", "PURCHASE_EDIT_REV",
                reference_id=purchase_id, reference_no=bill["bill_no"], unit_price=float(oi["unit_price"]),
                notes=f"Super Admin edit reversal {bill['bill_no']}", created_by=session.get("username", ""),
            )
        conn.execute("DELETE FROM purchase_items WHERE purchase_id = ?", (purchase_id,))

        branch_id = request.form.get("branch_id") or bill["branch_id"]
        vendor_id = request.form.get("vendor_id") or bill["vendor_id"]
        vendor_bill_no = request.form.get("vendor_bill_no", "").strip()
        bill_date = request.form.get("bill_date") or bill["bill_date"]
        discount = float(request.form.get("discount") or 0)
        paid_amount = float(request.form.get("paid_amount") or 0)
        payment_mode = request.form.get("payment_mode", "Cash")
        notes = request.form.get("notes", "").strip()

        prod_ids = request.form.getlist("product_id[]")
        qtys = request.form.getlist("quantity[]")
        rates = request.form.getlist("unit_price[]")
        gsts = request.form.getlist("gst_rate[]")

        subtotal, tax_total = 0.0, 0.0
        for pid, q_s, r_s, g_s in zip(prod_ids, qtys, rates, gsts):
            if not pid:
                continue
            qty, rate, gst = float(q_s or 0), float(r_s or 0), float(g_s or 0)
            if qty <= 0:
                continue
            p_row = conn.execute(
                "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                (pid,),
            ).fetchone()
            if not p_row:
                continue
            base = round(qty * rate, 2)
            tax = round(base * gst / 100.0, 2)
            line_tot = round(base + tax, 2)
            subtotal += base
            tax_total += tax
            conn.execute(
                """INSERT INTO purchase_items (id, purchase_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id("pi"), purchase_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
            )
            adjust_branch_stock(
                conn, branch_id, p_row["id"], qty, "IN", "PURCHASE_EDIT",
                reference_id=purchase_id, reference_no=bill["bill_no"], unit_price=rate,
                notes=f"Super Admin edited {bill['bill_no']}", created_by=session.get("username", ""), movement_date=bill_date,
            )

        grand_total = round(max(0.0, subtotal + tax_total - discount), 2)
        if paid_amount >= grand_total:
            pay_status, paid_amount = "Paid", grand_total
        elif paid_amount > 0:
            pay_status = "Partial"
        else:
            pay_status = "Pending"

        conn.execute(
            """UPDATE purchases SET branch_id=?, vendor_id=?, vendor_bill_no=?, bill_date=?, subtotal=?, tax_amount=?, discount=?,
               total_amount=?, paid_amount=?, payment_mode=?, payment_status=?, notes=?, updated_at=?, sync_status='pending'
               WHERE id=?""",
            (branch_id, vendor_id, vendor_bill_no, bill_date, round(subtotal, 2), round(tax_total, 2), discount, grand_total, round(paid_amount, 2), payment_mode, pay_status, notes, utc_now(), purchase_id),
        )
        conn.commit()
        conn.close()
        flash(f"Purchase Bill {bill['bill_no']} updated by Super Admin.", "success")
        return redirect(url_for("purchase_view", purchase_id=purchase_id))

    vendors = conn.execute("SELECT v.*, b.code AS branch_code FROM vendors v JOIN branches b ON v.branch_id = b.id WHERE v.is_active = 1 ORDER BY v.name").fetchall()
    products = conn.execute("SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name").fetchall()
    items = conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ?", (purchase_id,)).fetchall()
    conn.close()
    return render_template(
        "purchases/form.html",
        vendors=vendors, products=products,
        products_json=json.dumps([dict(p) for p in products]),
        edit_bill=bill, edit_items_json=json.dumps([dict(i) for i in items]),
    )


@app.route("/purchases/<purchase_id>", methods=["GET", "POST"])
@login_required
def purchase_view(purchase_id):
    conn = get_db()
    bill = conn.execute(
        """SELECT pu.*, v.name AS vendor_name, v.phone AS vendor_phone, v.address AS vendor_address, v.city AS vendor_city, v.gstin AS vendor_gstin,
                  b.name AS branch_name, b.code AS branch_code, b.address AS branch_address, b.city AS branch_city, b.phone AS branch_phone, b.gstin AS branch_gstin
           FROM purchases pu JOIN vendors v ON pu.vendor_id = v.id JOIN branches b ON pu.branch_id = b.id WHERE pu.id = ?""",
        (purchase_id,),
    ).fetchone()
    if not bill:
        conn.close()
        flash("Purchase bill not found.", "danger")
        return redirect(url_for("purchases_list"))
    if session.get("role") != "super_admin" and bill["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's bill.", "danger")
        return redirect(url_for("purchases_list"))

    if request.method == "POST":
        add_pay = float(request.form.get("add_payment") or 0)
        mode = request.form.get("payment_mode", bill["payment_mode"])
        new_paid = round(min(float(bill["total_amount"]), float(bill["paid_amount"]) + max(0.0, add_pay)), 2)
        new_status = "Paid" if new_paid >= float(bill["total_amount"]) else ("Partial" if new_paid > 0 else "Pending")
        conn.execute(
            "UPDATE purchases SET paid_amount=?, payment_mode=?, payment_status=?, updated_at=?, sync_status='pending' WHERE id=?",
            (new_paid, mode, new_status, utc_now(), purchase_id),
        )
        conn.commit()
        flash("Payment recorded on Purchase Bill.", "success")
        conn.close()
        return redirect(url_for("purchase_view", purchase_id=purchase_id))

    items = conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ?", (purchase_id,)).fetchall()
    conn.close()
    return render_template("purchases/view.html", bill=bill, items=items)


@app.route("/purchases/<purchase_id>/pdf")
@login_required
def purchase_pdf(purchase_id):
    conn = get_db()
    bill = conn.execute(
        """SELECT pu.*, v.name AS v_name, v.phone AS v_phone, v.address AS v_address, v.city AS v_city, v.gstin AS v_gstin,
                  b.name AS b_name, b.code AS b_code, b.address AS b_address, b.city AS b_city, b.phone AS b_phone, b.gstin AS b_gstin
           FROM purchases pu JOIN vendors v ON pu.vendor_id = v.id JOIN branches b ON pu.branch_id = b.id WHERE pu.id = ?""",
        (purchase_id,),
    ).fetchone()
    if not bill:
        conn.close()
        return redirect(url_for("purchases_list"))
    if session.get("role") != "super_admin" and bill["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's purchase bill.", "danger")
        return redirect(url_for("purchases_list"))
    items = [dict(r) for r in conn.execute("SELECT * FROM purchase_items WHERE purchase_id = ?", (purchase_id,)).fetchall()]
    comp_prof = get_company_profile(conn)
    cname = comp_prof["company_name"]
    conn.close()
    branch = {"name": bill["b_name"], "code": bill["b_code"], "address": bill["b_address"], "city": bill["b_city"], "phone": bill["b_phone"], "gstin": bill["b_gstin"]}
    party = {"name": bill["v_name"], "phone": bill["v_phone"], "address": bill["v_address"], "city": bill["v_city"], "gstin": bill["v_gstin"]}
    buf = build_invoice_pdf("Purchase Bill", cname, branch, dict(bill), party, items, company_profile=comp_prof)
    return send_file(buf, as_attachment=True, download_name=f"{bill['bill_no']}.pdf", mimetype="application/pdf")


@app.route("/purchases/export/<fmt>")
@login_required
def export_purchases(fmt):
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT pu.bill_date, pu.bill_no, pu.vendor_bill_no, b.code, v.name,
                    pu.subtotal, pu.tax_amount, pu.discount, pu.total_amount, pu.paid_amount,
                    (pu.total_amount - pu.paid_amount), pu.payment_status
             FROM purchases pu JOIN vendors v ON pu.vendor_id = v.id JOIN branches b ON pu.branch_id = b.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND pu.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY pu.bill_date DESC"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    headers = ["Date", "Bill No", "Vendor Ref", "Branch", "Vendor", "Subtotal", "Tax", "Discount", "Total", "Paid", "Balance", "Status"]
    totals = ["TOTAL", "", "", "", "", sum(r[5] for r in rows), sum(r[6] for r in rows), sum(r[7] for r in rows), sum(r[8] for r in rows), sum(r[9] for r in rows), sum(r[10] for r in rows), ""]
    if fmt == "excel":
        buf = build_excel_report("Purchase Bills Register", f"Scope: {session.get('branch_name')}", headers, rows, numeric_cols=[5, 6, 7, 8, 9, 10], totals_row=totals)
        return send_file(buf, as_attachment=True, download_name="purchases_register.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Purchase Bills Register", f"Scope: {session.get('branch_name')}", headers, rows, col_weights=[0.9, 1.1, 0.9, 0.6, 1.5, 0.9, 0.8, 0.7, 1.0, 0.9, 0.9, 0.8], numeric_cols=[5, 6, 7, 8, 9, 10], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name="purchases_register.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# SALES & SALE BILLS (SPOT INVOICING, WHATSAPP API & SUPER ADMIN-ONLY EDIT)
# ---------------------------------------------------------------------------

@app.route("/sales")
@login_required
def sales_list():
    scope_bid = get_scope_branch_id()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()
    status = request.args.get("status", "").strip()

    conn = get_db()
    sql = """SELECT s.*, c.name AS customer_name, c.phone AS customer_phone, b.code AS branch_code, b.name AS branch_name,
                    COALESCE(e.full_name, '-') AS employee_name
             FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
             LEFT JOIN employees e ON s.employee_id = e.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND s.branch_id = ?"
        params.append(scope_bid)
    if date_from:
        sql += " AND s.bill_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND s.bill_date <= ?"
        params.append(date_to)
    if status:
        sql += " AND s.payment_status = ?"
        params.append(status)
    sql += " ORDER BY s.bill_date DESC, s.created_at DESC"
    sales = conn.execute(sql, params).fetchall()
    total_amt = sum(float(r["total_amount"]) for r in sales)
    paid_amt = sum(float(r["paid_amount"]) for r in sales)
    conn.close()
    return render_template("sales/list.html", sales=sales, total_amt=total_amt, paid_amt=paid_amt, date_from=date_from, date_to=date_to, status=status)


@app.route("/sales/new", methods=["GET", "POST"])
@login_required
def sale_new():
    conn = get_db()
    if request.method == "POST":
        branch_id = get_write_branch_id(request.form.get("branch_id"))
        if not branch_id:
            conn.close()
            flash("Please create at least one Branch first in Masters -> Branches.", "warning")
            return redirect(url_for("branches_master"))
        customer_id = request.form.get("customer_id", "")
        employee_id = request.form.get("employee_id") or None
        bill_date = request.form.get("bill_date") or today_str()
        discount = float(request.form.get("discount") or 0)
        paid_amount = float(request.form.get("paid_amount") or 0)
        payment_mode = request.form.get("payment_mode", "Cash")
        notes = request.form.get("notes", "").strip()

        prod_ids = request.form.getlist("product_id[]")
        qtys = request.form.getlist("quantity[]")
        rates = request.form.getlist("unit_price[]")
        gsts = request.form.getlist("gst_rate[]")

        if not customer_id or not prod_ids:
            flash("Please select a customer and add at least one product.", "danger")
            conn.close()
            return redirect(url_for("sale_new"))

        br = conn.execute("SELECT code FROM branches WHERE id = ?", (branch_id,)).fetchone()
        bill_no = next_sequence_no(conn, "sales", "bill_no", "SAL", br["code"] if br else "BR01")
        sale_id = new_id("sal")
        now = utc_now()

        ship_to_name = request.form.get("ship_to_name", "").strip()
        ship_to_address = request.form.get("ship_to_address", "").strip()
        paid_date = request.form.get("paid_date", "").strip() or bill_date
        terms = request.form.get("terms", "").strip()
        warranty = request.form.get("warranty", "").strip()

        subtotal, raw_tax = 0.0, 0.0
        parsed_items = []
        for pid, q_s, r_s, g_s in zip(prod_ids, qtys, rates, gsts):
            if not pid:
                continue
            qty, rate, gst = float(q_s or 0), float(r_s or 0), float(g_s or 0)
            if qty <= 0:
                continue
            p_row = conn.execute(
                "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                (pid,),
            ).fetchone()
            if not p_row:
                continue
            base = round(qty * rate, 2)
            tax = round(base * gst / 100.0, 2)
            line_tot = round(base + tax, 2)
            subtotal += base
            raw_tax += tax
            parsed_items.append((p_row, qty, rate, gst, tax, line_tot))

        if not parsed_items:
            flash("No valid line items entered.", "danger")
            conn.close()
            return redirect(url_for("sale_new"))

        taxable_amt = round(max(0.0, subtotal - discount), 2)
        # Apply GST proportionally on taxable amount (matches PRAJAMACH official format: Total - Discount = Taxable -> CGST + SGST)
        tax_total = round(raw_tax * (taxable_amt / subtotal), 2) if subtotal > 0 else 0.0
        grand_total = round(taxable_amt + tax_total, 2)
        if paid_amount >= grand_total:
            pay_status, paid_amount = "Paid", grand_total
        elif paid_amount > 0:
            pay_status = "Partial"
        else:
            pay_status = "Pending"

        conn.execute(
            """INSERT INTO sales (id, bill_no, branch_id, customer_id, employee_id, bill_date, ship_to_name, ship_to_address, subtotal, tax_amount, discount, total_amount, paid_amount, paid_date, payment_mode, payment_status, source, whatsapp_status, terms, warranty, notes, created_by, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'BRANCH_OFFICE', 'Not Sent', ?, ?, ?, ?, ?, ?, 'pending')""",
            (sale_id, bill_no, branch_id, customer_id, employee_id, bill_date, ship_to_name, ship_to_address, round(subtotal, 2), round(tax_total, 2), discount, grand_total, round(paid_amount, 2), paid_date, payment_mode, pay_status, terms, warranty, notes, session.get("username", ""), now, now),
        )

        for p_row, qty, rate, gst, tax, line_tot in parsed_items:
            conn.execute(
                """INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id("si"), sale_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
            )
            adjust_branch_stock(
                conn, branch_id, p_row["id"], qty, "OUT", "SALE",
                reference_id=sale_id, reference_no=bill_no, unit_price=rate,
                notes=f"Sale Bill {bill_no}", created_by=session.get("username", ""), movement_date=bill_date,
            )

        conn.commit()
        conn.close()
        flash(f"Sale Bill {bill_no} generated & stock deducted!", "success")
        return redirect(url_for("sale_view", sale_id=sale_id))

    scope_bid = get_scope_branch_id()
    if scope_bid:
        customers = conn.execute("SELECT * FROM customers WHERE branch_id = ? AND is_active = 1 ORDER BY name", (scope_bid,)).fetchall()
        employees = conn.execute("SELECT * FROM employees WHERE branch_id = ? AND is_active = 1 ORDER BY full_name", (scope_bid,)).fetchall()
        products = conn.execute(
            """SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short, COALESCE(bs.quantity, 0) AS avail_qty
               FROM products p LEFT JOIN units u ON p.unit_id = u.id
               LEFT JOIN branch_stock bs ON bs.product_id = p.id AND bs.branch_id = ?
               WHERE p.is_active = 1 ORDER BY p.name""",
            (scope_bid,),
        ).fetchall()
    else:
        customers = conn.execute("SELECT c.*, b.code AS branch_code FROM customers c JOIN branches b ON c.branch_id = b.id WHERE c.is_active = 1 ORDER BY c.name").fetchall()
        employees = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1 ORDER BY e.full_name").fetchall()
        products = conn.execute(
            """SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short,
                      (SELECT COALESCE(SUM(quantity), 0) FROM branch_stock WHERE product_id = p.id) AS avail_qty
               FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name"""
        ).fetchall()
    comp_prof = get_company_profile(conn)
    conn.close()
    return render_template("sales/form.html", customers=customers, employees=employees, products=products, products_json=json.dumps([dict(p) for p in products]), edit_bill=None, edit_items_json="[]", comp_prof=comp_prof)


@app.route("/sales/<sale_id>/edit", methods=["GET", "POST"])
@super_admin_required
def sale_edit(sale_id):
    """Super Admin ONLY: Edit an existing Sale Bill & reconcile stock cleanly."""
    conn = get_db()
    bill = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
    if not bill:
        conn.close()
        flash("Sale bill not found.", "danger")
        return redirect(url_for("sales_list"))

    if request.method == "POST":
        old_items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()
        for oi in old_items:
            adjust_branch_stock(
                conn, bill["branch_id"], oi["product_id"], float(oi["quantity"]), "IN", "SALE_EDIT_REV",
                reference_id=sale_id, reference_no=bill["bill_no"], unit_price=float(oi["unit_price"]),
                notes=f"Super Admin edit reversal {bill['bill_no']}", created_by=session.get("username", ""),
            )
        conn.execute("DELETE FROM sale_items WHERE sale_id = ?", (sale_id,))

        branch_id = request.form.get("branch_id") or bill["branch_id"]
        customer_id = request.form.get("customer_id") or bill["customer_id"]
        employee_id = request.form.get("employee_id") or None
        bill_date = request.form.get("bill_date") or bill["bill_date"]
        discount = float(request.form.get("discount") or 0)
        paid_amount = float(request.form.get("paid_amount") or 0)
        payment_mode = request.form.get("payment_mode", "Cash")
        notes = request.form.get("notes", "").strip()

        ship_to_name = request.form.get("ship_to_name", "").strip()
        ship_to_address = request.form.get("ship_to_address", "").strip()
        paid_date = request.form.get("paid_date", "").strip() or bill_date
        terms = request.form.get("terms", "").strip()
        warranty = request.form.get("warranty", "").strip()

        prod_ids = request.form.getlist("product_id[]")
        qtys = request.form.getlist("quantity[]")
        rates = request.form.getlist("unit_price[]")
        gsts = request.form.getlist("gst_rate[]")

        subtotal, raw_tax = 0.0, 0.0
        for pid, q_s, r_s, g_s in zip(prod_ids, qtys, rates, gsts):
            if not pid:
                continue
            qty, rate, gst = float(q_s or 0), float(r_s or 0), float(g_s or 0)
            if qty <= 0:
                continue
            p_row = conn.execute(
                "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                (pid,),
            ).fetchone()
            if not p_row:
                continue
            base = round(qty * rate, 2)
            tax = round(base * gst / 100.0, 2)
            line_tot = round(base + tax, 2)
            subtotal += base
            raw_tax += tax
            conn.execute(
                """INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id("si"), sale_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
            )
            adjust_branch_stock(
                conn, branch_id, p_row["id"], qty, "OUT", "SALE_EDIT",
                reference_id=sale_id, reference_no=bill["bill_no"], unit_price=rate,
                notes=f"Super Admin edited {bill['bill_no']}", created_by=session.get("username", ""), movement_date=bill_date,
            )

        taxable_amt = round(max(0.0, subtotal - discount), 2)
        tax_total = round(raw_tax * (taxable_amt / subtotal), 2) if subtotal > 0 else 0.0
        grand_total = round(taxable_amt + tax_total, 2)
        if paid_amount >= grand_total:
            pay_status, paid_amount = "Paid", grand_total
        elif paid_amount > 0:
            pay_status = "Partial"
        else:
            pay_status = "Pending"

        conn.execute(
            """UPDATE sales SET branch_id=?, customer_id=?, employee_id=?, bill_date=?, ship_to_name=?, ship_to_address=?,
               subtotal=?, tax_amount=?, discount=?, total_amount=?, paid_amount=?, paid_date=?, payment_mode=?, payment_status=?,
               terms=?, warranty=?, notes=?, updated_at=?, sync_status='pending'
               WHERE id=?""",
            (branch_id, customer_id, employee_id, bill_date, ship_to_name, ship_to_address, round(subtotal, 2), round(tax_total, 2), discount, grand_total, round(paid_amount, 2), paid_date, payment_mode, pay_status, terms, warranty, notes, utc_now(), sale_id),
        )
        conn.commit()
        conn.close()
        flash(f"Sale Bill {bill['bill_no']} updated by Super Admin.", "success")
        return redirect(url_for("sale_view", sale_id=sale_id))

    customers = conn.execute("SELECT c.*, b.code AS branch_code FROM customers c JOIN branches b ON c.branch_id = b.id WHERE c.is_active = 1 ORDER BY c.name").fetchall()
    employees = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1 ORDER BY e.full_name").fetchall()
    products = conn.execute(
        """SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short,
                  (SELECT COALESCE(SUM(quantity), 0) FROM branch_stock WHERE product_id = p.id) AS avail_qty
           FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name"""
    ).fetchall()
    items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()
    comp_prof = get_company_profile(conn)
    conn.close()
    return render_template(
        "sales/form.html",
        customers=customers, employees=employees, products=products,
        products_json=json.dumps([dict(p) for p in products]),
        edit_bill=bill, edit_items_json=json.dumps([dict(i) for i in items]),
        comp_prof=comp_prof,
    )


@app.route("/sales/<sale_id>", methods=["GET", "POST"])
@login_required
def sale_view(sale_id):
    conn = get_db()
    bill = conn.execute(
        """SELECT s.*, c.name AS customer_name, c.phone AS customer_phone, c.address AS customer_address, c.city AS customer_city, c.gstin AS customer_gstin,
                  b.name AS branch_name, b.code AS branch_code, b.address AS branch_address, b.city AS branch_city, b.phone AS branch_phone, b.gstin AS branch_gstin,
                  COALESCE(e.full_name, '-') AS employee_name, COALESCE(e.assigned_sim_number, '') AS emp_sim
           FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
           LEFT JOIN employees e ON s.employee_id = e.id WHERE s.id = ?""",
        (sale_id,),
    ).fetchone()
    if not bill:
        conn.close()
        flash("Sale bill not found.", "danger")
        return redirect(url_for("sales_list"))
    if session.get("role") != "super_admin" and bill["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's bill.", "danger")
        return redirect(url_for("sales_list"))

    if request.method == "POST":
        add_pay = float(request.form.get("add_payment") or 0)
        mode = request.form.get("payment_mode", bill["payment_mode"])
        new_paid = round(min(float(bill["total_amount"]), float(bill["paid_amount"]) + max(0.0, add_pay)), 2)
        new_status = "Paid" if new_paid >= float(bill["total_amount"]) else ("Partial" if new_paid > 0 else "Pending")
        conn.execute(
            "UPDATE sales SET paid_amount=?, paid_date=?, payment_mode=?, payment_status=?, updated_at=?, sync_status='pending' WHERE id=?",
            (new_paid, today_str(), mode, new_status, utc_now(), sale_id),
        )
        conn.commit()
        flash("Payment received & updated on Sale Bill.", "success")
        conn.close()
        return redirect(url_for("sale_view", sale_id=sale_id))

    items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()
    comp_prof = get_company_profile(conn)
    cname = comp_prof["company_name"]
    company_sim = bill["emp_sim"] or get_setting(conn, "company_sim_number", "")
    msg_text = format_spot_invoice_message(
        cname, bill["branch_name"], dict(bill),
        {"name": bill["customer_name"], "address": f"{bill['customer_address']} {bill['customer_city']}".strip()},
        [dict(i) for i in items],
        sales_exec=bill["employee_name"] if bill["employee_name"] != "-" else "",
        company_sim=company_sim,
    )
    dispatch = build_dispatch_links(bill["customer_phone"], msg_text)
    conn.close()
    return render_template("sales/view.html", bill=bill, items=items, dispatch=dispatch, invoice_msg=msg_text, comp_prof=comp_prof)


@app.route("/sales/<sale_id>/send-whatsapp", methods=["POST"])
@login_required
def sale_send_whatsapp(sale_id):
    conn = get_db()
    bill = conn.execute(
        """SELECT s.*, c.name AS customer_name, c.phone AS customer_phone, c.address AS customer_address, c.city AS customer_city,
                  b.name AS branch_name, COALESCE(e.full_name, '') AS employee_name, COALESCE(e.assigned_sim_number, '') AS emp_sim
           FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
           LEFT JOIN employees e ON s.employee_id = e.id WHERE s.id = ?""",
        (sale_id,),
    ).fetchone()
    if not bill:
        conn.close()
        flash("Sale bill not found.", "danger")
        return redirect(url_for("sales_list"))
    if session.get("role") != "super_admin" and bill["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's sale bill.", "danger")
        return redirect(url_for("sales_list"))

    items = [dict(r) for r in conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()]
    cname = get_setting(conn, "company_name", "Prajamach Global Solution")
    phone_id = get_setting(conn, "whatsapp_phone_number_id", "").strip()
    token = get_setting(conn, "whatsapp_access_token", "").strip()
    sim_no = bill["emp_sim"] or get_setting(conn, "company_sim_number", "")

    msg = format_spot_invoice_message(
        cname, bill["branch_name"], dict(bill),
        {"name": bill["customer_name"], "address": f"{bill['customer_address']} {bill['customer_city']}".strip()},
        items, sales_exec=bill["employee_name"], company_sim=sim_no,
    )
    ok, info = send_via_whatsapp_cloud_api(phone_id, token, bill["customer_phone"], msg)
    if ok:
        conn.execute("UPDATE sales SET whatsapp_status='Sent via API', updated_at=?, sync_status='pending' WHERE id=?", (utc_now(), sale_id))
        conn.commit()
        flash(info, "success")
    else:
        conn.execute("UPDATE sales SET whatsapp_status='Ready (SIM/WA Link)', updated_at=?, sync_status='pending' WHERE id=?", (utc_now(), sale_id))
        conn.commit()
        flash(info + " Use the direct WhatsApp / Company SIM SMS button below.", "info")
    conn.close()
    return redirect(url_for("sale_view", sale_id=sale_id))


@app.route("/sales/<sale_id>/pdf")
@login_required
def sale_pdf(sale_id):
    conn = get_db()
    bill = conn.execute(
        """SELECT s.*, c.name AS c_name, c.phone AS c_phone, c.address AS c_address, c.city AS c_city, c.gstin AS c_gstin,
                  b.name AS b_name, b.code AS b_code, b.address AS b_address, b.city AS b_city, b.phone AS b_phone, b.gstin AS b_gstin
           FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id WHERE s.id = ?""",
        (sale_id,),
    ).fetchone()
    if not bill:
        conn.close()
        return redirect(url_for("sales_list"))
    if session.get("role") != "super_admin" and bill["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's invoice.", "danger")
        return redirect(url_for("sales_list"))
    items = [dict(r) for r in conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()]
    comp_prof = get_company_profile(conn)
    cname = comp_prof["company_name"]
    conn.close()
    branch = {"name": bill["b_name"], "code": bill["b_code"], "address": bill["b_address"], "city": bill["b_city"], "phone": bill["b_phone"], "gstin": bill["b_gstin"]}
    party = {"name": bill["c_name"], "phone": bill["c_phone"], "address": bill["c_address"], "city": bill["c_city"], "gstin": bill["c_gstin"]}
    buf = build_invoice_pdf("TAX INVOICE", cname, branch, dict(bill), party, items, company_profile=comp_prof)
    return send_file(buf, as_attachment=True, download_name=f"{bill['bill_no']}.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# QUOTATIONS MODULE (EXACT OFFICIAL PRAJAMACH QUOTATION FORMAT + CONVERT TO INVOICE)
# ---------------------------------------------------------------------------

@app.route("/quotations")
@login_required
def quotations_list():
    scope_bid = get_scope_branch_id()
    status = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    conn = get_db()
    sql = """SELECT q.*, c.name AS customer_name, c.phone AS customer_phone, b.code AS branch_code,
                    COALESCE(e.full_name, '-') AS employee_name
             FROM quotations q JOIN customers c ON q.customer_id = c.id
             JOIN branches b ON q.branch_id = b.id
             LEFT JOIN employees e ON q.employee_id = e.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND q.branch_id = ?"
        params.append(scope_bid)
    if status:
        sql += " AND q.status = ?"
        params.append(status)
    if date_from:
        sql += " AND q.qtn_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND q.qtn_date <= ?"
        params.append(date_to)
    sql += " ORDER BY q.qtn_date DESC, q.created_at DESC LIMIT 200"
    quotations = conn.execute(sql, params).fetchall()
    conn.close()

    total_amt = sum(float(q["total_amount"]) for q in quotations)
    paid_amt = sum(float(q["paid_amount"]) for q in quotations)
    return render_template(
        "quotations/list.html",
        quotations=quotations, status=status, date_from=date_from, date_to=date_to,
        total_amt=total_amt, paid_amt=paid_amt,
    )


def _save_quotation_form(conn, existing_qtn=None):
    branch_id = existing_qtn["branch_id"] if existing_qtn else (
        request.form.get("branch_id") if session.get("role") == "super_admin" else session.get("branch_id")
    )
    if session.get("role") == "super_admin" and request.form.get("branch_id"):
        branch_id = request.form.get("branch_id")
    customer_id = request.form.get("customer_id", "").strip()
    employee_id = request.form.get("employee_id") or None
    qtn_date = request.form.get("qtn_date") or today_str()
    ship_to_name = request.form.get("ship_to_name", "").strip()
    ship_to_address = request.form.get("ship_to_address", "").strip()
    discount = float(request.form.get("discount") or 0)
    paid_amount = float(request.form.get("paid_amount") or 0)
    paid_date = request.form.get("paid_date", "").strip() or qtn_date
    terms = request.form.get("terms", "").strip()
    warranty = request.form.get("warranty", "").strip()
    status = request.form.get("status", "Sent").strip() or "Sent"
    notes = request.form.get("notes", "").strip()

    prod_ids = request.form.getlist("product_id[]")
    item_names = request.form.getlist("product_name[]")
    hsns = request.form.getlist("hsn_code[]")
    units_in = request.form.getlist("unit_name[]")
    qtys = request.form.getlist("quantity[]")
    rates = request.form.getlist("unit_price[]")
    gsts = request.form.getlist("gst_rate[]")

    subtotal, raw_tax = 0.0, 0.0
    parsed = []
    for idx in range(max(len(item_names), len(prod_ids), len(qtys))):
        pid = (prod_ids[idx] if idx < len(prod_ids) else "").strip() or None
        pname = (item_names[idx] if idx < len(item_names) else "").strip()
        hsn = (hsns[idx] if idx < len(hsns) else "").strip()
        uname = (units_in[idx] if idx < len(units_in) else "PCS").strip() or "PCS"
        qty = float((qtys[idx] if idx < len(qtys) else 0) or 0)
        rate = float((rates[idx] if idx < len(rates) else 0) or 0)
        gst = float((gsts[idx] if idx < len(gsts) else 18) or 0)
        if pid and not pname:
            pr = conn.execute("SELECT p.name, p.hsn_code, COALESCE(u.short_name,'PCS') AS u_short FROM products p LEFT JOIN units u ON p.unit_id=u.id WHERE p.id=?", (pid,)).fetchone()
            if pr:
                pname = pr["name"]
                hsn = hsn or pr["hsn_code"]
                uname = pr["u_short"]
        if not pname or qty <= 0:
            continue
        base = round(qty * rate, 2)
        tax = round(base * gst / 100.0, 2)
        line_tot = round(base + tax, 2)
        subtotal += base
        raw_tax += tax
        parsed.append((pid, pname, hsn, uname, qty, rate, gst, tax, line_tot))

    if not parsed:
        return None, "Please add at least one quotation item."

    taxable = round(max(0.0, subtotal - discount), 2)
    tax_total = round(raw_tax * (taxable / subtotal), 2) if subtotal > 0 else 0.0
    grand_total = round(taxable + tax_total, 2)
    now = utc_now()

    if existing_qtn:
        qtn_id = existing_qtn["id"]
        qtn_no = request.form.get("qtn_no", "").strip() or existing_qtn["qtn_no"]
        conn.execute("DELETE FROM quotation_items WHERE quotation_id = ?", (qtn_id,))
        conn.execute(
            """UPDATE quotations SET qtn_no=?, branch_id=?, customer_id=?, employee_id=?, qtn_date=?, ship_to_name=?, ship_to_address=?,
               subtotal=?, discount=?, taxable_amount=?, tax_amount=?, total_amount=?, paid_amount=?, paid_date=?, terms=?, warranty=?,
               status=?, notes=?, updated_at=?, sync_status='pending' WHERE id=?""",
            (qtn_no, branch_id, customer_id, employee_id, qtn_date, ship_to_name, ship_to_address, round(subtotal, 2), discount, taxable, tax_total, grand_total, paid_amount, paid_date, terms, warranty, status, notes, now, qtn_id),
        )
    else:
        br = conn.execute("SELECT code FROM branches WHERE id = ?", (branch_id,)).fetchone()
        b_code = br["code"] if br else "BR01"
        qtn_no = request.form.get("qtn_no", "").strip() or next_sequence_no(conn, "quotations", "qtn_no", "QTN", b_code)
        qtn_id = new_id("qtn")
        conn.execute(
            """INSERT INTO quotations (id, qtn_no, branch_id, customer_id, employee_id, qtn_date, ship_to_name, ship_to_address, subtotal, discount, taxable_amount, tax_amount, total_amount, paid_amount, paid_date, terms, warranty, status, notes, created_by, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
            (qtn_id, qtn_no, branch_id, customer_id, employee_id, qtn_date, ship_to_name, ship_to_address, round(subtotal, 2), discount, taxable, tax_total, grand_total, paid_amount, paid_date, terms, warranty, status, notes, session.get("username", ""), now, now),
        )

    for pid, pname, hsn, uname, qty, rate, gst, tax, line_tot in parsed:
        conn.execute(
            """INSERT INTO quotation_items (id, quotation_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (new_id("qi"), qtn_id, pid, pname, hsn, uname, qty, rate, gst, tax, line_tot),
        )
    conn.commit()
    return (qtn_id, qtn_no), None


@app.route("/quotations/new", methods=["GET", "POST"])
@login_required
def quotation_new():
    conn = get_db()
    if request.method == "POST":
        res, err = _save_quotation_form(conn, existing_qtn=None)
        conn.close()
        if err:
            flash(err, "danger")
            return redirect(url_for("quotation_new"))
        flash(f"Quotation {res[1]} created!", "success")
        return redirect(url_for("quotation_view", qtn_id=res[0]))

    scope_bid = get_scope_branch_id()
    if scope_bid:
        customers = conn.execute("SELECT * FROM customers WHERE branch_id = ? AND is_active = 1 ORDER BY name", (scope_bid,)).fetchall()
        employees = conn.execute("SELECT * FROM employees WHERE branch_id = ? AND is_active = 1 ORDER BY full_name", (scope_bid,)).fetchall()
    else:
        customers = conn.execute("SELECT c.*, b.code AS branch_code FROM customers c JOIN branches b ON c.branch_id = b.id WHERE c.is_active = 1 ORDER BY c.name").fetchall()
        employees = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1 ORDER BY e.full_name").fetchall()
    products = conn.execute("SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name").fetchall()
    comp_prof = get_company_profile(conn)
    conn.close()
    return render_template(
        "quotations/form.html",
        customers=customers, employees=employees, products=products,
        products_json=json.dumps([dict(p) for p in products]),
        edit_qtn=None, edit_items_json="[]", comp_prof=comp_prof,
    )


@app.route("/quotations/<qtn_id>/edit", methods=["GET", "POST"])
@super_admin_required
def quotation_edit(qtn_id):
    conn = get_db()
    qtn = conn.execute("SELECT * FROM quotations WHERE id = ?", (qtn_id,)).fetchone()
    if not qtn:
        conn.close()
        flash("Quotation not found.", "danger")
        return redirect(url_for("quotations_list"))
    if session.get("role") != "super_admin" and qtn["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's quotation.", "danger")
        return redirect(url_for("quotations_list"))

    if request.method == "POST":
        res, err = _save_quotation_form(conn, existing_qtn=qtn)
        conn.close()
        if err:
            flash(err, "danger")
            return redirect(url_for("quotation_edit", qtn_id=qtn_id))
        flash(f"Quotation {res[1]} updated!", "success")
        return redirect(url_for("quotation_view", qtn_id=qtn_id))

    customers = conn.execute("SELECT c.*, b.code AS branch_code FROM customers c JOIN branches b ON c.branch_id = b.id WHERE c.is_active = 1 ORDER BY c.name").fetchall()
    employees = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1 ORDER BY e.full_name").fetchall()
    products = conn.execute("SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.is_active = 1 ORDER BY p.name").fetchall()
    items = conn.execute("SELECT * FROM quotation_items WHERE quotation_id = ?", (qtn_id,)).fetchall()
    comp_prof = get_company_profile(conn)
    conn.close()
    return render_template(
        "quotations/form.html",
        customers=customers, employees=employees, products=products,
        products_json=json.dumps([dict(p) for p in products]),
        edit_qtn=qtn, edit_items_json=json.dumps([dict(i) for i in items]), comp_prof=comp_prof,
    )


@app.route("/quotations/<qtn_id>")
@login_required
def quotation_view(qtn_id):
    conn = get_db()
    qtn = conn.execute(
        """SELECT q.*, c.name AS customer_name, c.phone AS customer_phone, c.address AS customer_address, c.city AS customer_city, c.gstin AS customer_gstin,
                  b.name AS branch_name, b.code AS branch_code, COALESCE(e.full_name, '-') AS employee_name
           FROM quotations q JOIN customers c ON q.customer_id = c.id JOIN branches b ON q.branch_id = b.id
           LEFT JOIN employees e ON q.employee_id = e.id WHERE q.id = ?""",
        (qtn_id,),
    ).fetchone()
    if not qtn:
        conn.close()
        flash("Quotation not found.", "danger")
        return redirect(url_for("quotations_list"))
    if session.get("role") != "super_admin" and qtn["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied.", "danger")
        return redirect(url_for("quotations_list"))
    items = [dict(r) for r in conn.execute("SELECT * FROM quotation_items WHERE quotation_id = ?", (qtn_id,)).fetchall()]
    comp_prof = get_company_profile(conn)
    conn.close()
    return render_template("quotations/view.html", qtn=qtn, items=items, comp_prof=comp_prof)


@app.route("/quotations/<qtn_id>/pdf")
@login_required
def quotation_pdf(qtn_id):
    conn = get_db()
    qtn = conn.execute(
        """SELECT q.*, c.name AS c_name, c.phone AS c_phone, c.address AS c_address, c.city AS c_city, c.gstin AS c_gstin,
                  b.name AS b_name, b.code AS b_code, b.address AS b_address, b.city AS b_city, b.phone AS b_phone, b.gstin AS b_gstin
           FROM quotations q JOIN customers c ON q.customer_id = c.id JOIN branches b ON q.branch_id = b.id WHERE q.id = ?""",
        (qtn_id,),
    ).fetchone()
    if not qtn:
        conn.close()
        return redirect(url_for("quotations_list"))
    if session.get("role") != "super_admin" and qtn["branch_id"] != session.get("branch_id"):
        conn.close()
        return redirect(url_for("quotations_list"))
    items = [dict(r) for r in conn.execute("SELECT * FROM quotation_items WHERE quotation_id = ?", (qtn_id,)).fetchall()]
    comp_prof = get_company_profile(conn)
    conn.close()
    branch = {"name": qtn["b_name"], "code": qtn["b_code"], "address": qtn["b_address"], "city": qtn["b_city"], "phone": qtn["b_phone"], "gstin": qtn["b_gstin"]}
    party = {"name": qtn["c_name"], "phone": qtn["c_phone"], "address": qtn["c_address"], "city": qtn["c_city"], "gstin": qtn["c_gstin"]}
    buf = build_invoice_pdf("QUOTATION", comp_prof["company_name"], branch, dict(qtn), party, items, company_profile=comp_prof)
    return send_file(buf, as_attachment=True, download_name=f"Quotation_{qtn['qtn_no']}.pdf", mimetype="application/pdf")


@app.route("/quotations/<qtn_id>/convert", methods=["POST"])
@login_required
def quotation_convert_to_invoice(qtn_id):
    """One-click Convert Quotation -> Tax Invoice / Sale Bill (auto deducts stock)."""
    conn = get_db()
    qtn = conn.execute("SELECT * FROM quotations WHERE id = ?", (qtn_id,)).fetchone()
    if not qtn:
        conn.close()
        flash("Quotation not found.", "danger")
        return redirect(url_for("quotations_list"))
    if session.get("role") != "super_admin" and qtn["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied.", "danger")
        return redirect(url_for("quotations_list"))

    q_items = conn.execute("SELECT * FROM quotation_items WHERE quotation_id = ?", (qtn_id,)).fetchall()
    br = conn.execute("SELECT code FROM branches WHERE id = ?", (qtn["branch_id"],)).fetchone()
    bill_no = next_sequence_no(conn, "sales", "bill_no", "INV", br["code"] if br else "BR01")
    sale_id = new_id("sal")
    now = utc_now()
    bill_date = today_str()
    grand_total = float(qtn["total_amount"])
    paid_amt = float(qtn["paid_amount"] or 0)
    pay_status = "Paid" if paid_amt >= grand_total - 0.01 else ("Partial" if paid_amt > 0 else "Pending")

    conn.execute(
        """INSERT INTO sales (id, bill_no, branch_id, customer_id, employee_id, bill_date, ship_to_name, ship_to_address, subtotal, tax_amount, discount, total_amount, paid_amount, paid_date, payment_mode, payment_status, source, whatsapp_status, terms, warranty, notes, created_by, created_at, updated_at, sync_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Bank Transfer', ?, 'QUOTATION_CONVERT', 'Not Sent', ?, ?, ?, ?, ?, ?, 'pending')""",
        (
            sale_id, bill_no, qtn["branch_id"], qtn["customer_id"], qtn["employee_id"], bill_date,
            qtn["ship_to_name"], qtn["ship_to_address"], qtn["subtotal"], qtn["tax_amount"], qtn["discount"],
            grand_total, paid_amt, qtn["paid_date"] or bill_date, pay_status, qtn["terms"], qtn["warranty"],
            f"Converted from Quotation {qtn['qtn_no']}. {qtn['notes'] or ''}".strip(), session.get("username", ""), now, now,
        ),
    )

    for it in q_items:
        pid = it["product_id"]
        if not pid:
            # Auto-create product entry if it was a custom machine/item so sale_items FK stays clean
            pid = new_id("prd")
            sku = f"ITEM-{pid[-5:].upper()}"
            conn.execute(
                """INSERT INTO products (id, sku, name, hsn_code, purchase_price, sale_price, gst_rate, is_active, created_at, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
                (pid, sku, it["product_name"], it["hsn_code"], it["unit_price"], it["unit_price"], it["gst_rate"], now, now),
            )
        conn.execute(
            """INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (new_id("si"), sale_id, pid, it["product_name"], it["hsn_code"], it["unit_name"], it["quantity"], it["unit_price"], it["gst_rate"], it["tax_amount"], it["line_total"]),
        )
        adjust_branch_stock(
            conn, qtn["branch_id"], pid, float(it["quantity"]), "OUT", "SALE",
            reference_id=sale_id, reference_no=bill_no, unit_price=float(it["unit_price"]),
            notes=f"Converted from {qtn['qtn_no']}", created_by=session.get("username", ""), movement_date=bill_date,
        )

    conn.execute("UPDATE quotations SET status='Converted', converted_sale_id=?, updated_at=?, sync_status='pending' WHERE id=?", (sale_id, now, qtn_id))
    conn.commit()
    conn.close()
    flash(f"Quotation {qtn['qtn_no']} converted to Tax Invoice {bill_no}!", "success")
    return redirect(url_for("sale_view", sale_id=sale_id))


@app.route("/quotations/export/excel")
@login_required
def export_quotations_excel():
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT q.qtn_date, q.qtn_no, b.code, c.name, q.subtotal, q.discount, q.taxable_amount, q.tax_amount, q.total_amount, q.paid_amount, (q.total_amount - q.paid_amount), q.status
             FROM quotations q JOIN customers c ON q.customer_id = c.id JOIN branches b ON q.branch_id = b.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND q.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY q.qtn_date DESC"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    headers = ["Date", "Qtn No", "Branch", "Customer", "Total", "Discount", "Taxable", "GST", "Grand Total", "Paid", "Due", "Status"]
    totals = ["TOTAL", "", "", f"{len(rows)} quotes", sum(r[4] for r in rows), sum(r[5] for r in rows), sum(r[6] for r in rows), sum(r[7] for r in rows), sum(r[8] for r in rows), sum(r[9] for r in rows), sum(r[10] for r in rows), ""]
    buf = build_excel_report("Quotations Register", f"Scope: {session.get('branch_name')}", headers, rows, numeric_cols=[4, 5, 6, 7, 8, 9, 10], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name="quotations_register.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/sales/export/<fmt>")
@login_required
def export_sales(fmt):
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT s.bill_date, s.bill_no, b.code, c.name, COALESCE(e.full_name, '-'),
                    s.subtotal, s.tax_amount, s.discount, s.total_amount, s.paid_amount,
                    (s.total_amount - s.paid_amount), s.payment_status
             FROM sales s JOIN customers c ON s.customer_id = c.id JOIN branches b ON s.branch_id = b.id
             LEFT JOIN employees e ON s.employee_id = e.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND s.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY s.bill_date DESC"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    headers = ["Date", "Bill No", "Branch", "Customer", "Sales Emp", "Subtotal", "Tax", "Discount", "Total", "Paid", "Balance", "Status"]
    totals = ["TOTAL", "", "", "", "", sum(r[5] for r in rows), sum(r[6] for r in rows), sum(r[7] for r in rows), sum(r[8] for r in rows), sum(r[9] for r in rows), sum(r[10] for r in rows), ""]
    if fmt == "excel":
        buf = build_excel_report("Sales Bills Register", f"Scope: {session.get('branch_name')}", headers, rows, numeric_cols=[5, 6, 7, 8, 9, 10], totals_row=totals)
        return send_file(buf, as_attachment=True, download_name="sales_register.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Sales Bills Register", f"Scope: {session.get('branch_name')}", headers, rows, col_weights=[0.9, 1.1, 0.6, 1.5, 1.1, 0.9, 0.8, 0.7, 1.0, 0.9, 0.9, 0.8], numeric_cols=[5, 6, 7, 8, 9, 10], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name="sales_register.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# EXPENSES, ADVANCES (OFFICE RECEIVED / MEMBER BALANCE) & SUMMARY
# ---------------------------------------------------------------------------

@app.route("/expenses", methods=["GET", "POST"])
@login_required
def expenses_list():
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        now = utc_now()
        if action in ("Approve", "Reject", "Paid"):
            exp_id = request.form.get("expense_id", "")
            remarks = request.form.get("review_remarks", "").strip()
            exp = conn.execute("SELECT * FROM expenses WHERE id = ?", (exp_id,)).fetchone()
            if not exp:
                flash("Expense record not found.", "danger")
            elif session.get("role") != "super_admin" and exp["branch_id"] != session.get("branch_id"):
                flash("Cannot review expense from another branch.", "danger")
            else:
                new_status = {"Approve": "Approved", "Reject": "Rejected", "Paid": "Paid"}[action]
                conn.execute(
                    """UPDATE expenses SET status=?, reviewed_by=?, reviewed_at=?, review_remarks=?, updated_at=?, sync_status='pending'
                       WHERE id=?""",
                    (new_status, session.get("full_name", session.get("username", "")), now, remarks, now, exp_id),
                )
                conn.commit()
                flash(f"Expense {exp['expense_no']} marked as {new_status}.", "success")
        elif action == "edit":
            if session.get("role") != "super_admin":
                flash("Permission denied: Only Super Admin can edit expense records.", "danger")
            else:
                exp_id = request.form.get("expense_id", "")
                amount = float(request.form.get("amount") or 0)
                desc = request.form.get("description", "").strip()
                loc = request.form.get("location", "").strip()
                conn.execute(
                    "UPDATE expenses SET amount=?, description=?, location=?, updated_at=?, sync_status='pending' WHERE id=?",
                    (amount, desc, loc, now, exp_id),
                )
                conn.commit()
                flash("Expense updated by Super Admin.", "success")
        else:
            branch_id = get_write_branch_id(request.form.get("branch_id"))
            employee_id = request.form.get("employee_id") or None
            category_id = request.form.get("category_id") or None
            cat_row = conn.execute("SELECT name FROM expense_categories WHERE id = ?", (category_id,)).fetchone() if category_id else None
            expense_date = request.form.get("expense_date") or today_str()
            amount = float(request.form.get("amount") or 0)
            payment_mode = request.form.get("payment_mode", "Cash")
            description = request.form.get("description", "").strip()
            location = request.form.get("location", "").strip()
            status = request.form.get("status", "Approved")

            br = conn.execute("SELECT code FROM branches WHERE id = ?", (branch_id,)).fetchone()
            exp_no = next_sequence_no(conn, "expenses", "expense_no", "EXP", br["code"] if br else "BR01")
            conn.execute(
                """INSERT INTO expenses (id, expense_no, branch_id, employee_id, category_id, category_name, expense_date, amount, payment_mode, description, location, receipt_data, source, status, reviewed_by, reviewed_at, created_at, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 'BRANCH_OFFICE', ?, ?, ?, ?, ?, 'pending')""",
                (new_id("exp"), exp_no, branch_id, employee_id, category_id, cat_row["name"] if cat_row else "General", expense_date, amount, payment_mode, description, location, status, session.get("full_name", ""), now, now, now),
            )
            conn.commit()
            flash(f"Expense {exp_no} recorded.", "success")
        conn.close()
        return redirect(url_for("expenses_list"))

    scope_bid = get_scope_branch_id()
    emp_filter = request.args.get("employee_id", "").strip()
    source_filter = request.args.get("source", "").strip()
    status_filter = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    sql = """SELECT e.*, b.code AS branch_code, b.name AS branch_name,
                    emp.emp_code, emp.full_name AS emp_name, emp.phone AS emp_phone
             FROM expenses e JOIN branches b ON e.branch_id = b.id
             LEFT JOIN employees emp ON e.employee_id = emp.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    if emp_filter:
        sql += " AND e.employee_id = ?"
        params.append(emp_filter)
    if source_filter in ("FIELD_PWA", "BRANCH_OFFICE"):
        sql += " AND e.source = ?"
        params.append(source_filter)
    if status_filter:
        sql += " AND e.status = ?"
        params.append(status_filter)
    if date_from:
        sql += " AND e.expense_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND e.expense_date <= ?"
        params.append(date_to)
    sql += " ORDER BY e.expense_date DESC, e.created_at DESC"

    expenses = conn.execute(sql, params).fetchall()
    if scope_bid:
        employees = conn.execute("SELECT * FROM employees WHERE branch_id = ? ORDER BY full_name", (scope_bid,)).fetchall()
    else:
        employees = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id ORDER BY b.code, e.full_name").fetchall()
    categories = conn.execute("SELECT * FROM expense_categories WHERE is_active = 1 ORDER BY name").fetchall()

    totals = {
        "all": sum(float(r["amount"]) for r in expenses),
        "pending": sum(float(r["amount"]) for r in expenses if r["status"] == "Pending"),
        "approved": sum(float(r["amount"]) for r in expenses if r["status"] == "Approved"),
        "paid": sum(float(r["amount"]) for r in expenses if r["status"] == "Paid"),
    }
    conn.close()
    return render_template(
        "expenses/list.html",
        expenses=expenses, employees=employees, categories=categories, totals=totals,
        emp_filter=emp_filter, source_filter=source_filter, status_filter=status_filter,
        date_from=date_from, date_to=date_to,
    )


@app.route("/expenses/advances", methods=["GET", "POST"])
@login_required
def expenses_advances():
    """Accounts / Office Advances issued to Field Employees & Live Member Balance."""
    conn = get_db()
    if request.method == "POST":
        employee_id = request.form.get("employee_id", "")
        emp = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.id = ?", (employee_id,)).fetchone()
        if not emp:
            flash("Please select a valid sales employee.", "danger")
        elif session.get("role") != "super_admin" and emp["branch_id"] != session.get("branch_id"):
            flash("Permission denied for another branch's employee.", "danger")
        else:
            amount = float(request.form.get("amount") or 0)
            adv_date = request.form.get("advance_date") or today_str()
            mode = request.form.get("payment_mode", "Cash")
            ref_no = request.form.get("reference_no", "").strip()
            remarks = request.form.get("remarks", "").strip()
            adv_no = next_sequence_no(conn, "employee_advances", "advance_no", "ADV", emp["branch_code"])
            now = utc_now()
            conn.execute(
                """INSERT INTO employee_advances (id, advance_no, branch_id, employee_id, advance_date, amount, payment_mode, reference_no, remarks, issued_by, created_at, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
                (new_id("adv"), adv_no, emp["branch_id"], emp["id"], adv_date, round(amount, 2), mode, ref_no, remarks, session.get("full_name", "Accounts Office"), now, now),
            )
            conn.commit()
            flash(f"Advance {adv_no} of Rs.{amount:,.2f} issued to {emp['full_name']}!", "success")
        conn.close()
        return redirect(url_for("expenses_advances"))

    scope_bid = get_scope_branch_id()
    emp_sql = "SELECT e.*, b.code AS branch_code, b.name AS branch_name FROM employees e JOIN branches b ON e.branch_id = b.id"
    params = []
    if scope_bid:
        emp_sql += " WHERE e.branch_id = ?"
        params.append(scope_bid)
    emp_sql += " ORDER BY b.code, e.full_name"
    employees = conn.execute(emp_sql, params).fetchall()

    wallets = []
    for emp in employees:
        w = get_employee_wallet(conn, emp["id"])
        wallets.append({**dict(emp), **w})

    adv_sql = """SELECT a.*, b.code AS branch_code, e.emp_code, e.full_name AS emp_name
                 FROM employee_advances a JOIN branches b ON a.branch_id = b.id JOIN employees e ON a.employee_id = e.id"""
    if scope_bid:
        adv_sql += " WHERE a.branch_id = ?"
    adv_sql += " ORDER BY a.advance_date DESC, a.created_at DESC LIMIT 200"
    advances = conn.execute(adv_sql, params).fetchall()
    conn.close()
    return render_template("expenses/advances.html", wallets=wallets, advances=advances, employees=employees)


@app.route("/expenses/summary")
@login_required
def expenses_summary():
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT b.code AS branch_code, b.name AS branch_name,
                    emp.id AS emp_id, emp.emp_code, emp.full_name AS emp_name, emp.monthly_budget,
                    COUNT(e.id) AS total_claims,
                    (SELECT COALESCE(SUM(av.amount), 0) FROM employee_advances av WHERE av.employee_id = emp.id) AS received_amt,
                    COALESCE(SUM(CASE WHEN e.status = 'Pending' THEN e.amount ELSE 0 END), 0) AS pending_amt,
                    COALESCE(SUM(CASE WHEN e.status = 'Approved' THEN e.amount ELSE 0 END), 0) AS approved_amt,
                    COALESCE(SUM(CASE WHEN e.status = 'Paid' THEN e.amount ELSE 0 END), 0) AS paid_amt,
                    COALESCE(SUM(CASE WHEN e.status = 'Rejected' THEN e.amount ELSE 0 END), 0) AS rejected_amt,
                    COALESCE(SUM(CASE WHEN e.status != 'Rejected' THEN e.amount ELSE 0 END), 0) AS net_valid
             FROM employees emp JOIN branches b ON emp.branch_id = b.id
             LEFT JOIN expenses e ON e.employee_id = emp.id"""
    params = []
    if scope_bid:
        sql += " WHERE emp.branch_id = ?"
        params.append(scope_bid)
    sql += " GROUP BY emp.id, b.code, b.name, emp.emp_code, emp.full_name, emp.monthly_budget ORDER BY b.code, net_valid DESC"
    emp_rows = conn.execute(sql, params).fetchall()
    conn.close()
    return render_template("expenses/summary.html", emp_rows=emp_rows)


@app.route("/expenses/export/<fmt>")
@login_required
def export_expenses(fmt):
    scope_bid = get_scope_branch_id()
    emp_filter = request.args.get("employee_id", "").strip()
    status_filter = request.args.get("status", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    conn = get_db()
    sql = """SELECT e.expense_date, e.expense_no, b.code,
                    COALESCE(emp.emp_code || ' - ' || emp.full_name, 'Branch Office'),
                    e.category_name, e.source, e.location,
                    CASE WHEN e.latitude IS NOT NULL THEN printf('%.4f, %.4f', e.latitude, e.longitude) ELSE '-' END,
                    e.description, e.payment_mode, e.amount, e.status
             FROM expenses e JOIN branches b ON e.branch_id = b.id
             LEFT JOIN employees emp ON e.employee_id = emp.id WHERE 1=1"""
    params = []
    if scope_bid:
        sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    if emp_filter:
        sql += " AND e.employee_id = ?"
        params.append(emp_filter)
    if status_filter:
        sql += " AND e.status = ?"
        params.append(status_filter)
    if date_from:
        sql += " AND e.expense_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND e.expense_date <= ?"
        params.append(date_to)
    sql += " ORDER BY e.expense_date DESC"
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()

    headers = ["Date", "Exp No", "Branch", "Employee", "Category", "Channel", "Location", "GPS Pin", "Details", "Mode", "Amount", "Status"]
    totals = ["TOTAL", "", "", f"{len(rows)} entries", "", "", "", "", "", "", sum(float(r[10]) for r in rows), ""]
    sub = f"Scope: {session.get('branch_name')}"
    if fmt == "excel":
        buf = build_excel_report("Branch & Field Employee Expenses Report", sub, headers, rows, numeric_cols=[10], totals_row=totals)
        return send_file(buf, as_attachment=True, download_name="expenses_report.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    buf = build_pdf_table_report("Branch & Field Employee Expenses Report", sub, headers, rows, col_weights=[0.9, 1.0, 0.6, 1.5, 1.1, 0.8, 1.0, 0.9, 1.4, 0.6, 0.9, 0.8], numeric_cols=[10], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name="expenses_report.pdf", mimetype="application/pdf")


# ---------------------------------------------------------------------------
# HR: EMPLOYEE ATTENDANCE (LIVE GPS) & MONTHLY SALARY / INCENTIVE PAYSLIPS
# ---------------------------------------------------------------------------

@app.route("/hr/live-tracking")
@login_required
def hr_live_tracking():
    """Live GPS Map Tracker strictly for Sales Employees (Field Sales Executive)."""
    scope_bid = get_scope_branch_id()
    selected_emp_id = request.args.get("employee_id", "").strip()

    conn = get_db()
    sql = """SELECT e.*, b.code AS branch_code, b.name AS branch_name,
                    (SELECT COUNT(*) FROM expenses ex WHERE ex.employee_id = e.id AND ex.expense_date = ?) AS today_exp_cnt,
                    (SELECT COALESCE(SUM(ex.amount), 0) FROM expenses ex WHERE ex.employee_id = e.id AND ex.expense_date = ?) AS today_exp_amt
             FROM employees e JOIN branches b ON e.branch_id = b.id
             WHERE e.is_active = 1 AND e.staff_type = 'Field Sales Executive'"""
    params = [today_str(), today_str()]
    if scope_bid:
        sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY e.last_seen_at DESC, b.code, e.emp_code"
    staff = conn.execute(sql, params).fetchall()

    selected = None
    if selected_emp_id:
        selected = next((s for s in staff if s["id"] == selected_emp_id), None)
    if not selected and staff:
        selected = next((s for s in staff if s["last_lat"] is not None), staff[0])

    trail = []
    if selected:
        trail = conn.execute(
            "SELECT * FROM employee_location_logs WHERE employee_id = ? ORDER BY captured_at DESC LIMIT 40",
            (selected["id"],),
        ).fetchall()
    conn.close()
    return render_template("hr/live_tracking.html", staff=staff, selected=selected, trail=trail)


@app.route("/api/live-locations")
@login_required
def api_live_locations():
    scope_bid = get_scope_branch_id()
    conn = get_db()
    sql = """SELECT e.id, e.emp_code, e.full_name, e.staff_type, e.phone, b.code AS branch_code,
                    e.last_lat, e.last_lng, e.last_accuracy, e.last_location, e.last_seen_at
             FROM employees e JOIN branches b ON e.branch_id = b.id
             WHERE e.is_active = 1 AND e.staff_type = 'Field Sales Executive'"""
    params = []
    if scope_bid:
        sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    rows = [dict(r) for r in conn.execute(sql + " ORDER BY e.last_seen_at DESC", params).fetchall()]
    conn.close()
    return jsonify({"ok": True, "staff": rows})


@app.route("/hr/attendance", methods=["GET", "POST"])
@login_required
def hr_attendance():
    conn = get_db()
    if request.method == "POST":
        employee_id = request.form.get("employee_id", "")
        att_date = request.form.get("att_date") or today_str()
        status = request.form.get("status", "Present")
        notes = request.form.get("notes", "").strip()
        existing = conn.execute("SELECT id FROM employee_attendance WHERE employee_id = ? AND att_date = ?", (employee_id, att_date)).fetchone()
        if existing and session.get("role") != "super_admin":
            flash("Permission denied: Only Super Admin can edit existing attendance records.", "danger")
        else:
            emp = conn.execute("SELECT branch_id FROM employees WHERE id = ?", (employee_id,)).fetchone()
            if emp and session.get("role") != "super_admin" and emp["branch_id"] != session.get("branch_id"):
                flash("Permission denied: Cannot mark attendance for another branch's staff.", "danger")
            elif emp:
                now = utc_now()
                if existing:
                    conn.execute(
                        "UPDATE employee_attendance SET status=?, notes=?, updated_at=?, sync_status='pending' WHERE id=?",
                        (status, notes, now, existing["id"]),
                    )
                    flash("Attendance updated (Super Admin).", "success")
                else:
                    conn.execute(
                        """INSERT INTO employee_attendance (id, branch_id, employee_id, att_date, check_in_time, status, notes, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
                        (new_id("att"), emp["branch_id"], employee_id, att_date, now_time_str(), status, notes, now),
                    )
                    flash("Attendance marked.", "success")
                conn.commit()
        conn.close()
        return redirect(url_for("hr_attendance", month=att_date[:7]))

    scope_bid = get_scope_branch_id()
    month = request.args.get("month", current_month_str()).strip()
    sql = """SELECT a.*, b.code AS branch_code, e.emp_code, e.full_name AS emp_name, e.designation
             FROM employee_attendance a JOIN branches b ON a.branch_id = b.id JOIN employees e ON a.employee_id = e.id
             WHERE a.att_date LIKE ?"""
    params = [f"{month}%"]
    if scope_bid:
        sql += " AND a.branch_id = ?"
        params.append(scope_bid)
    sql += " ORDER BY a.att_date DESC, b.code, e.emp_code"
    records = conn.execute(sql, params).fetchall()

    emp_sql = "SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1"
    emp_params = []
    if scope_bid:
        emp_sql += " AND e.branch_id = ?"
        emp_params.append(scope_bid)
    employees = conn.execute(emp_sql + " ORDER BY b.code, e.full_name", emp_params).fetchall()
    conn.close()
    return render_template("hr/attendance.html", records=records, employees=employees, month=month)


@app.route("/hr/payroll", methods=["GET", "POST"])
@login_required
def hr_payroll():
    conn = get_db()
    month = request.values.get("month", current_month_str()).strip()
    scope_bid = get_scope_branch_id()

    if request.method == "POST":
        action = request.form.get("action", "generate")
        now = utc_now()
        if action == "mark_paid":
            slip_id = request.form.get("payslip_id", "")
            slip_row = conn.execute("SELECT branch_id FROM payslips WHERE id = ?", (slip_id,)).fetchone()
            if slip_row and session.get("role") != "super_admin" and slip_row["branch_id"] != session.get("branch_id"):
                flash("Permission denied for another branch's payslip.", "danger")
            else:
                conn.execute("UPDATE payslips SET status='Paid', updated_at=?, sync_status='pending' WHERE id=?", (now, slip_id))
                conn.commit()
                flash("Payslip marked as Paid.", "success")
        elif action == "generate_one":
            employee_id = request.form.get("employee_id", "")
            working_days = max(1, int(request.form.get("working_days") or 26))
            reimb = float(request.form.get("reimbursement") or 0)
            deduct = float(request.form.get("deductions") or 0)
            emp = conn.execute("SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.id = ?", (employee_id,)).fetchone()
            if emp and session.get("role") != "super_admin" and emp["branch_id"] != session.get("branch_id"):
                flash("Permission denied: Cannot generate payslip for another branch's staff.", "danger")
                emp = None
            if emp:
                present_days = conn.execute(
                    "SELECT COUNT(*) FROM employee_attendance WHERE employee_id = ? AND att_date LIKE ? AND status = 'Present'",
                    (employee_id, f"{month}%"),
                ).fetchone()[0]
                half_days = conn.execute(
                    "SELECT COUNT(*) FROM employee_attendance WHERE employee_id = ? AND att_date LIKE ? AND status = 'Half Day'",
                    (employee_id, f"{month}%"),
                ).fetchone()[0]
                eff_days = float(present_days) + 0.5 * float(half_days)
                base_sal = float(emp["base_salary"] or 0)
                earned_sal = round(base_sal * min(eff_days, working_days) / working_days, 2) if eff_days > 0 else base_sal
                total_sales = float(
                    conn.execute(
                        "SELECT COALESCE(SUM(total_amount), 0) FROM sales WHERE employee_id = ? AND bill_date LIKE ?",
                        (employee_id, f"{month}%"),
                    ).fetchone()[0]
                )
                inc_pct = float(emp["incentive_percent"] or 0)
                inc_amt = round(total_sales * inc_pct / 100.0, 2)
                net_sal = round(max(0.0, earned_sal + inc_amt + reimb - deduct), 2)

                existing = conn.execute("SELECT id, payslip_no FROM payslips WHERE employee_id = ? AND pay_month = ?", (employee_id, month)).fetchone()
                if existing:
                    if session.get("role") != "super_admin":
                        flash("Payslip already exists. Only Super Admin can edit/regenerate an existing payslip.", "danger")
                    else:
                        conn.execute(
                            """UPDATE payslips SET working_days=?, present_days=?, half_days=?, base_salary=?, earned_salary=?,
                               total_sales=?, incentive_percent=?, incentive_amount=?, reimbursement=?, deductions=?, net_salary=?, updated_at=?, sync_status='pending'
                               WHERE id=?""",
                            (working_days, present_days, half_days, base_sal, earned_sal, total_sales, inc_pct, inc_amt, reimb, deduct, net_sal, now, existing["id"]),
                        )
                        conn.commit()
                        flash(f"Payslip {existing['payslip_no']} regenerated by Super Admin.", "success")
                else:
                    pno = next_sequence_no(conn, "payslips", "payslip_no", "PAY", emp["branch_code"])
                    conn.execute(
                        """INSERT INTO payslips (id, payslip_no, branch_id, employee_id, pay_month, working_days, present_days, half_days, base_salary, earned_salary, total_sales, incentive_percent, incentive_amount, reimbursement, deductions, net_salary, status, generated_by, created_at, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Generated', ?, ?, ?, 'pending')""",
                        (new_id("pay"), pno, emp["branch_id"], employee_id, month, working_days, present_days, half_days, base_sal, earned_sal, total_sales, inc_pct, inc_amt, reimb, deduct, net_sal, session.get("username", ""), now, now),
                    )
                    conn.commit()
                    flash(f"Payslip {pno} generated for {emp['full_name']} (Sales Incentive: Rs.{inc_amt:,.2f})!", "success")
        conn.close()
        return redirect(url_for("hr_payroll", month=month))

    # Build live preview for every employee for the selected month
    emp_sql = "SELECT e.*, b.code AS branch_code, b.name AS branch_name FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.is_active = 1"
    params = []
    if scope_bid:
        emp_sql += " AND e.branch_id = ?"
        params.append(scope_bid)
    employees = conn.execute(emp_sql + " ORDER BY b.code, e.emp_code", params).fetchall()

    preview_rows = []
    for emp in employees:
        eid = emp["id"]
        pres = conn.execute("SELECT COUNT(*) FROM employee_attendance WHERE employee_id=? AND att_date LIKE ? AND status='Present'", (eid, f"{month}%")).fetchone()[0]
        half = conn.execute("SELECT COUNT(*) FROM employee_attendance WHERE employee_id=? AND att_date LIKE ? AND status='Half Day'", (eid, f"{month}%")).fetchone()[0]
        m_sales = float(conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM sales WHERE employee_id=? AND bill_date LIKE ?", (eid, f"{month}%")).fetchone()[0])
        inc_amt = round(m_sales * float(emp["incentive_percent"] or 0) / 100.0, 2)
        slip = conn.execute("SELECT * FROM payslips WHERE employee_id=? AND pay_month=?", (eid, month)).fetchone()
        preview_rows.append({
            **dict(emp),
            "present_days": pres,
            "half_days": half,
            "month_sales": m_sales,
            "est_incentive": inc_amt,
            "slip": dict(slip) if slip else None,
        })

    conn.close()
    return render_template("hr/payroll.html", preview_rows=preview_rows, month=month)


@app.route("/hr/payroll/<payslip_id>/pdf")
@login_required
def payslip_pdf(payslip_id):
    conn = get_db()
    slip = conn.execute("SELECT * FROM payslips WHERE id = ?", (payslip_id,)).fetchone()
    if not slip:
        conn.close()
        return redirect(url_for("hr_payroll"))
    if session.get("role") != "super_admin" and slip["branch_id"] != session.get("branch_id"):
        conn.close()
        flash("Access denied to another branch's payslip.", "danger")
        return redirect(url_for("hr_payroll"))
    emp = conn.execute("SELECT * FROM employees WHERE id = ?", (slip["employee_id"],)).fetchone()
    br = conn.execute("SELECT * FROM branches WHERE id = ?", (slip["branch_id"],)).fetchone()
    cname = get_setting(conn, "company_name", "Prajamach Global Solution")
    conn.close()
    buf = build_payslip_pdf(cname, dict(br), dict(emp), dict(slip))
    return send_file(buf, as_attachment=True, download_name=f"{slip['payslip_no']}_{emp['emp_code']}.pdf", mimetype="application/pdf")


@app.route("/hr/payroll/export/excel")
@login_required
def export_payroll_excel():
    scope_bid = get_scope_branch_id()
    month = request.args.get("month", current_month_str()).strip()
    conn = get_db()
    sql = """SELECT p.pay_month, p.payslip_no, b.code, e.emp_code, e.full_name,
                    p.present_days, p.base_salary, p.earned_salary, p.total_sales,
                    p.incentive_percent, p.incentive_amount, p.reimbursement, p.deductions, p.net_salary, p.status
             FROM payslips p JOIN branches b ON p.branch_id = b.id JOIN employees e ON p.employee_id = e.id
             WHERE p.pay_month = ?"""
    params = [month]
    if scope_bid:
        sql += " AND p.branch_id = ?"
        params.append(scope_bid)
    rows = [list(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    headers = ["Month", "Payslip No", "Branch", "Emp ID", "Name", "Present", "Base Sal", "Earned Sal", "Sales", "Inc %", "Incentive", "Reimb", "Deduct", "Net Salary", "Status"]
    totals = ["TOTAL", "", "", "", f"{len(rows)} slips", "", sum(r[6] for r in rows), sum(r[7] for r in rows), sum(r[8] for r in rows), "", sum(r[10] for r in rows), sum(r[11] for r in rows), sum(r[12] for r in rows), sum(r[13] for r in rows), ""]
    buf = build_excel_report(f"Monthly Payroll & Incentives ({month})", f"Scope: {session.get('branch_name')}", headers, rows, numeric_cols=[5, 6, 7, 8, 9, 10, 11, 12, 13], totals_row=totals)
    return send_file(buf, as_attachment=True, download_name=f"payroll_{month}.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------------------
# SETTINGS: FIREBASE SYNC + WHATSAPP API & COMPANY SIM
# ---------------------------------------------------------------------------

@app.route("/settings/sync", methods=["GET", "POST"])
@login_required
def sync_settings():
    conn = get_db()
    if request.method == "POST":
        action = request.form.get("action", "save_settings")
        if session.get("role") != "super_admin" and action != "backup_now":
            flash("Only Super Admin can change system configuration.", "danger")
        elif action == "save_settings":
            rtdb_url = request.form.get("firebase_rtdb_url", "").strip().rstrip("/")
            pid = request.form.get("firebase_project_id", "").strip()
            akey = request.form.get("firebase_api_key", "").strip()
            set_setting(conn, "company_name", request.form.get("company_name", "Prajamach Global Solution").strip())
            set_setting(conn, "firebase_project_id", pid)
            set_setting(conn, "firebase_rtdb_url", rtdb_url)
            set_setting(conn, "firebase_api_key", akey)
            set_setting(conn, "pwa_public_url", request.form.get("pwa_public_url", "").strip())
            set_setting(conn, "gdrive_backup_dir", request.form.get("gdrive_backup_dir", "").strip())
            set_setting(conn, "company_sim_number", request.form.get("company_sim_number", "").strip())
            set_setting(conn, "whatsapp_phone_number_id", request.form.get("whatsapp_phone_number_id", "").strip())
            set_setting(conn, "whatsapp_access_token", request.form.get("whatsapp_access_token", "").strip())
            set_setting(conn, "_settings_sync_pending", "1")
            conn.commit()
            if rtdb_url or pid:
                _write_pwa_firebase_config(pid, akey, rtdb_url)
            flash("Zero-Storage RTDB Relay, Google Drive Backup & WhatsApp settings saved.", "success")
        elif action == "save_invoice_profile":
            for k in (
                "invoice_company_name", "invoice_company_address", "invoice_company_mobile",
                "invoice_company_gstin", "invoice_company_pan", "invoice_stamp_city",
                "invoice_bank_name_holder", "invoice_bank_acc_no", "invoice_bank_ifsc",
                "invoice_bank_name", "invoice_bank_branch", "invoice_default_terms",
                "invoice_default_warranty",
            ):
                set_setting(conn, k, request.form.get(k, "").strip())
            set_setting(conn, "_settings_sync_pending", "1")
            conn.commit()
            flash("Official Quotation & Tax Invoice company header, bank details & terms saved!", "success")
        elif action == "backup_now":
            conn.close()
            res = run_backup()
            if res.get("gdrive_file"):
                flash(f"Backup saved to Laptop & Google Drive ({res['size_kb']} KB): {res['gdrive_file']}", "success")
            elif res.get("gdrive_error"):
                flash(f"Saved locally ({res['size_kb']} KB), Google Drive error: {res['gdrive_error']}", "warning")
            else:
                flash(f"Local SQLite backup saved ({res['size_kb']} KB). Set Google Drive folder to auto-sync backups!", "success")
            return redirect(url_for("sync_settings"))
        elif action == "restore_backup":
            f = request.files.get("backup_file")
            conn.close()
            if not f or not f.filename.lower().endswith(".db"):
                flash("Please upload a valid .db SQLite backup file.", "danger")
                return redirect(url_for("sync_settings"))
            tmp_path = LOCAL_BACKUP_DIR / "_uploaded_restore.db"
            f.save(str(tmp_path))
            res = restore_backup_file(tmp_path)
            try:
                tmp_path.unlink()
            except Exception:
                pass
            flash(res.get("message") or res.get("error"), "success" if res.get("ok") else "danger")
            return redirect(url_for("sync_settings"))
        conn.close()
        return redirect(url_for("sync_settings"))

    settings = {
        "company_name": get_setting(conn, "company_name", "Prajamach Global Solution"),
        "firebase_project_id": get_setting(conn, "firebase_project_id", "prajamach-erp"),
        "firebase_rtdb_url": get_setting(conn, "firebase_rtdb_url", ""),
        "firebase_api_key": get_setting(conn, "firebase_api_key", ""),
        "pwa_public_url": get_setting(conn, "pwa_public_url", ""),
        "gdrive_backup_dir": get_setting(conn, "gdrive_backup_dir", ""),
        "last_backup_at": get_setting(conn, "last_backup_at", ""),
        "company_sim_number": get_setting(conn, "company_sim_number", ""),
        "whatsapp_phone_number_id": get_setting(conn, "whatsapp_phone_number_id", ""),
        "whatsapp_access_token": get_setting(conn, "whatsapp_access_token", ""),
    }
    logs = conn.execute("SELECT * FROM sync_logs ORDER BY created_at DESC LIMIT 20").fetchall()
    comp_prof = get_company_profile(conn)
    conn.close()
    local_pwa_url = request.host_url.rstrip("/") + "/field-app/"
    detected_gdrive = get_effective_gdrive_dir()
    backups = list_local_backups()
    return render_template(
        "settings/sync.html",
        settings=settings,
        comp_prof=comp_prof,
        logs=logs,
        local_pwa_url=local_pwa_url,
        detected_gdrive=detected_gdrive,
        backups=backups,
        db_path=Config.DB_PATH,
    )


@app.route("/settings/backup/download")
@login_required
def download_db_backup():
    res = run_backup()
    return send_file(
        res["local_file"],
        as_attachment=True,
        download_name=os.path.basename(res["local_file"]),
        mimetype="application/octet-stream",
    )


def _write_pwa_firebase_config(project_id: str, api_key: str, rtdb_url: str = ""):
    js_content = f"""// Auto-generated by Prajamach Global Solution ERP (Zero-Storage RTDB Relay)
window.PRAJAMACH_FIREBASE_CONFIG = {{
  apiKey: {json.dumps(api_key)},
  projectId: {json.dumps(project_id)},
  rtdbUrl: {json.dumps(rtdb_url.rstrip('/'))}
}};
"""
    app_cfg = APP_DIR / "pwa_firebase_config.js"
    try:
        app_cfg.write_text(js_content, encoding="utf-8")
    except Exception:
        pass
    dev_cfg = BASE_DIR / "employee_pwa" / "firebase-config.js"
    try:
        if dev_cfg.parent.exists():
            dev_cfg.write_text(js_content, encoding="utf-8")
    except Exception:
        pass


@app.route("/updates")
@login_required
def updates_page():
    info = update_manager.check_for_update()
    return render_template(
        "settings/updates.html",
        current_version=APP_VERSION,
        current_notes=CURRENT_RELEASE_NOTES,
        info=info,
    )


@app.route("/api/updates/check")
@login_required
def api_updates_check():
    return jsonify(update_manager.check_for_update())


@app.route("/api/updates/install", methods=["POST"])
@login_required
def api_updates_install():
    data = request.get_json(silent=True) or {}
    return jsonify(
        update_manager.start_download_and_install(
            download_url=str(data.get("download_url") or "").strip(),
            target_version=str(data.get("target_version") or "").strip(),
        )
    )


@app.route("/api/updates/status")
@login_required
def api_updates_status():
    return jsonify(update_manager.get_status())


@app.route("/api/sync", methods=["POST"])
@login_required
def api_sync():
    direction = (request.json or {}).get("direction", "both") if request.is_json else "both"
    result = sync_manager.sync_now(direction=direction)
    return jsonify(result)


# ---------------------------------------------------------------------------
# EMPLOYEE MOBILE PWA (LIVE GPS LOGIN, AUTO-MAP EXPENSE, WALLET & SPOT BILLING)
# ---------------------------------------------------------------------------

PWA_DIR = str(BUNDLE_DIR / "employee_pwa")


@app.route("/field-app")
def pwa_redirect():
    return redirect("/field-app/")


@app.route("/field-app/")
def pwa_index():
    return send_from_directory(PWA_DIR, "index.html")


@app.route("/field-app/<path:filename>")
def pwa_static(filename):
    if filename == "firebase-config.js":
        app_cfg = APP_DIR / "pwa_firebase_config.js"
        if app_cfg.exists():
            return send_file(str(app_cfg), mimetype="application/javascript")
    return send_from_directory(PWA_DIR, filename)


@app.route("/api/pwa/login", methods=["POST"])
def api_pwa_login():
    data = request.get_json(silent=True) or {}
    emp_code = str(data.get("emp_code", "")).strip().upper()
    password = str(data.get("password", "")).strip()
    lat = data.get("latitude")
    lng = data.get("longitude")
    loc_label = str(data.get("location_label") or "").strip()

    if not emp_code or not password:
        return jsonify({"ok": False, "error": "Employee ID and password are required."}), 400

    conn = get_db()
    try:
        emp = conn.execute(
            """SELECT e.*, b.name AS branch_name, b.code AS branch_code
               FROM employees e JOIN branches b ON e.branch_id = b.id
               WHERE UPPER(e.emp_code) = ? AND e.is_active = 1""",
            (emp_code,),
        ).fetchone()
        if not emp or emp["pwa_pass_hash"] != hash_pwa_password(emp_code, password):
            return jsonify({"ok": False, "error": "Invalid Employee ID or Password."}), 401

        is_sales_emp = (emp["staff_type"] == "Field Sales Executive")
        if is_sales_emp and (lat is None or lng is None):
            return jsonify({"ok": False, "error": "Device Location/GPS must be ON to sign in."}), 400

        # Silently track Live GPS for Sales Employees only (Attendance is marked via explicit Check-In / Check-Out)
        t_day = today_str()
        accuracy = float(data.get("accuracy") or 0)
        att_loc = (loc_label or f"{float(lat):.5f}, {float(lng):.5f}") if (is_sales_emp and lat is not None and lng is not None) else "Office"
        if is_sales_emp and lat is not None and lng is not None:
            record_employee_location(conn, emp["branch_id"], emp["id"], "LOGIN_GPS", float(lat), float(lng), accuracy, att_loc, "LOGIN")
        existing_att = conn.execute(
            "SELECT att_date, check_in_time, check_out_time, status FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
            (emp["id"], t_day),
        ).fetchone()
        today_att = dict(existing_att) if existing_att else {"att_date": t_day, "check_in_time": "", "check_out_time": "", "status": ""}
        check_in_time = today_att["check_in_time"]
        conn.commit()

        cats = [dict(r) for r in conn.execute("SELECT id, name FROM expense_categories WHERE is_active = 1 ORDER BY name").fetchall()]
        products = [
            dict(r)
            for r in conn.execute(
                """SELECT p.id, p.sku, p.name, p.sale_price, p.gst_rate, COALESCE(u.short_name, 'PCS') AS unit_short,
                          COALESCE(bs.quantity, 0) AS avail_qty
                   FROM products p LEFT JOIN units u ON p.unit_id = u.id
                   LEFT JOIN branch_stock bs ON bs.product_id = p.id AND bs.branch_id = ?
                   WHERE p.is_active = 1 ORDER BY p.name""",
                (emp["branch_id"],),
            ).fetchall()
        ]
        wallet = get_employee_wallet(conn, emp["id"])
        company_name = get_setting(conn, "company_name", "Prajamach Global Solution")

        return jsonify({
            "ok": True,
            "company_name": company_name,
            "employee": {
                "id": emp["id"],
                "emp_code": emp["emp_code"],
                "full_name": emp["full_name"],
                "staff_type": emp["staff_type"],
                "is_sales": is_sales_emp,
                "designation": emp["designation"],
                "phone": emp["phone"],
                "assigned_sim_number": emp["assigned_sim_number"] or "",
                "branch_id": emp["branch_id"],
                "branch_code": emp["branch_code"],
                "branch_name": emp["branch_name"],
                "monthly_budget": emp["monthly_budget"],
                "base_salary": emp["base_salary"],
                "incentive_percent": emp["incentive_percent"],
                "token": emp["pwa_pass_hash"],
                "check_in_time": check_in_time,
                "check_in_location": att_loc,
            },
            "wallet": wallet,
            "today_attendance": today_att,
            "categories": cats,
            "products": products,
        })
    finally:
        conn.close()


@app.route("/api/pwa/ping-location", methods=["POST"])
def api_pwa_ping_location():
    """Continuous Live GPS Heartbeat from Employee Mobile PWA so Admin sees real-time location on Map."""
    data = request.get_json(silent=True) or {}
    emp_id = str(data.get("employee_id", "")).strip()
    token = str(data.get("token", "")).strip()
    lat = data.get("latitude")
    lng = data.get("longitude")
    accuracy = float(data.get("accuracy") or 0)
    address = str(data.get("address") or "").strip()

    if lat is None or lng is None:
        return jsonify({"ok": False, "error": "GPS coordinates required."}), 400

    conn = get_db()
    try:
        emp = conn.execute("SELECT * FROM employees WHERE id = ? AND is_active = 1", (emp_id,)).fetchone()
        if not emp or emp["pwa_pass_hash"] != token:
            return jsonify({"ok": False, "error": "Unauthorized"}), 401
        if emp["staff_type"] != "Field Sales Executive":
            return jsonify({"ok": True, "skipped": True})
        evt = str(data.get("event_type") or "LIVE_PING").strip()[:30]
        record_employee_location(conn, emp["branch_id"], emp["id"], evt, float(lat), float(lng), accuracy, address, "ACTIVE")
        conn.commit()
        return jsonify({"ok": True, "captured_at": utc_now()})
    finally:
        conn.close()


@app.route("/api/pwa/checkin", methods=["POST"])
def api_pwa_checkin():
    data = request.get_json(silent=True) or {}
    emp_id = str(data.get("employee_id", "")).strip()
    token = str(data.get("token", "")).strip()
    lat = data.get("latitude")
    lng = data.get("longitude")
    address = str(data.get("address") or "").strip()
    conn = get_db()
    try:
        emp = conn.execute("SELECT * FROM employees WHERE id = ? AND is_active = 1", (emp_id,)).fetchone()
        if not emp or emp["pwa_pass_hash"] != token:
            return jsonify({"ok": False, "error": "Unauthorized"}), 401
        is_sales = (emp["staff_type"] == "Field Sales Executive")
        t_day = str(data.get("att_date") or today_str())
        cin_t = str(data.get("check_in_time") or now_time_str())
        use_lat = float(lat) if (is_sales and lat is not None) else None
        use_lng = float(lng) if (is_sales and lng is not None) else None
        loc = address or ("GPS Check-In" if is_sales else "Office / App Check-In")
        existing = conn.execute(
            "SELECT id, check_in_time FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
            (emp_id, t_day),
        ).fetchone()
        if existing:
            if not existing["check_in_time"]:
                conn.execute(
                    "UPDATE employee_attendance SET check_in_time=?, check_in_lat=?, check_in_lng=?, check_in_location=?, status='Present', updated_at=?, sync_status='pending' WHERE id=?",
                    (cin_t, use_lat, use_lng, loc, utc_now(), existing["id"]),
                )
            else:
                cin_t = existing["check_in_time"]
        else:
            conn.execute(
                """INSERT INTO employee_attendance (id, branch_id, employee_id, att_date, check_in_time, check_in_lat, check_in_lng, check_in_location, status, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Present', ?, 'pending')""",
                (new_id("att"), emp["branch_id"], emp_id, t_day, cin_t, use_lat, use_lng, loc, utc_now()),
            )
        if is_sales and use_lat is not None and use_lng is not None:
            record_employee_location(conn, emp["branch_id"], emp["id"], "CHECKIN_GPS", use_lat, use_lng, float(data.get("accuracy") or 0), loc, "CHECKIN")
        conn.commit()
        return jsonify({"ok": True, "check_in_time": cin_t})
    finally:
        conn.close()


@app.route("/api/pwa/checkout", methods=["POST"])
def api_pwa_checkout():
    data = request.get_json(silent=True) or {}
    emp_id = str(data.get("employee_id", "")).strip()
    token = str(data.get("token", "")).strip()
    lat = data.get("latitude")
    lng = data.get("longitude")
    address = str(data.get("address") or "").strip()
    conn = get_db()
    try:
        emp = conn.execute("SELECT * FROM employees WHERE id = ? AND is_active = 1", (emp_id,)).fetchone()
        if not emp or emp["pwa_pass_hash"] != token:
            return jsonify({"ok": False, "error": "Unauthorized"}), 401
        is_sales = (emp["staff_type"] == "Field Sales Executive")
        t_day = str(data.get("att_date") or today_str())
        out_t = str(data.get("check_out_time") or now_time_str())
        use_lat = float(lat) if (is_sales and lat is not None) else None
        use_lng = float(lng) if (is_sales and lng is not None) else None
        existing = conn.execute(
            "SELECT id FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
            (emp_id, t_day),
        ).fetchone()
        if existing:
            conn.execute(
                """UPDATE employee_attendance SET check_out_time=?, check_out_lat=?, check_out_lng=?, updated_at=?, sync_status='pending'
                   WHERE id=?""",
                (out_t, use_lat, use_lng, utc_now(), existing["id"]),
            )
        else:
            conn.execute(
                """INSERT INTO employee_attendance (id, branch_id, employee_id, att_date, check_in_time, check_out_time, check_out_lat, check_out_lng, status, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, '', ?, ?, ?, 'Present', ?, 'pending')""",
                (new_id("att"), emp["branch_id"], emp_id, t_day, out_t, use_lat, use_lng, utc_now()),
            )
        if lat is not None and lng is not None:
            record_employee_location(conn, emp["branch_id"], emp["id"], "CHECK_OUT", float(lat), float(lng), float(data.get("accuracy") or 0), address, "CHECK-OUT")
        conn.commit()
        return jsonify({"ok": True, "check_out_time": now_time_str()})
    finally:
        conn.close()


@app.route("/api/pwa/expenses", methods=["GET", "POST"])
def api_pwa_expenses():
    conn = get_db()
    try:
        if request.method == "GET":
            emp_id = request.args.get("employee_id", "").strip()
            token = request.args.get("token", "").strip()
            emp = conn.execute("SELECT * FROM employees WHERE id = ? AND is_active = 1", (emp_id,)).fetchone()
            if not emp or emp["pwa_pass_hash"] != token:
                return jsonify({"ok": False, "error": "Unauthorized"}), 401
            rows = conn.execute(
                """SELECT id, expense_no, expense_date, category_name, amount, payment_mode,
                          location, latitude, longitude, description, status, review_remarks, created_at
                   FROM expenses WHERE employee_id = ? ORDER BY expense_date DESC, created_at DESC LIMIT 100""",
                (emp_id,),
            ).fetchall()
            cats = [dict(r) for r in conn.execute("SELECT id, name FROM expense_categories WHERE is_active = 1 ORDER BY name").fetchall()]
            wallet = get_employee_wallet(conn, emp_id)
            advances = [
                dict(r)
                for r in conn.execute(
                    "SELECT advance_no, advance_date, amount, payment_mode, remarks FROM employee_advances WHERE employee_id = ? ORDER BY advance_date DESC LIMIT 20",
                    (emp_id,),
                ).fetchall()
            ]
            # Also return month sales & est incentive for the employee's profile tab
            m_sales = float(
                conn.execute(
                    "SELECT COALESCE(SUM(total_amount), 0) FROM sales WHERE employee_id = ? AND bill_date LIKE ?",
                    (emp_id, f"{current_month_str()}%"),
                ).fetchone()[0]
            )
            est_inc = round(m_sales * float(emp["incentive_percent"] or 0) / 100.0, 2)
            att_row = conn.execute(
                "SELECT att_date, check_in_time, check_out_time, status FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
                (emp_id, today_str()),
            ).fetchone()
            today_att = dict(att_row) if att_row else {"att_date": today_str(), "check_in_time": "", "check_out_time": "", "status": ""}
            return jsonify({
                "ok": True,
                "expenses": [dict(r) for r in rows],
                "categories": cats,
                "wallet": wallet,
                "advances": advances,
                "today_attendance": today_att,
                "month_sales": m_sales,
                "est_incentive": est_inc,
            })

        # POST: Submit new field expense with Automatic Live GPS Location Mapping
        data = request.get_json(silent=True) or {}
        emp_id = str(data.get("employee_id", "")).strip()
        token = str(data.get("token", "")).strip()
        emp = conn.execute(
            "SELECT e.*, b.code AS branch_code FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.id = ? AND e.is_active = 1",
            (emp_id,),
        ).fetchone()
        if not emp or emp["pwa_pass_hash"] != token:
            return jsonify({"ok": False, "error": "Unauthorized employee session."}), 401

        amount = float(data.get("amount") or 0)
        if amount <= 0:
            return jsonify({"ok": False, "error": "Amount must be greater than 0."}), 400

        exp_id = str(data.get("id") or new_id("exp")).strip()
        existing = conn.execute("SELECT id, expense_no FROM expenses WHERE id = ?", (exp_id,)).fetchone()
        if existing:
            return jsonify({"ok": True, "id": existing["id"], "expense_no": existing["expense_no"], "wallet": get_employee_wallet(conn, emp_id)})

        cat_id = data.get("category_id") or None
        cat_name = str(data.get("category_name") or "").strip()
        if cat_id and not cat_name:
            cr = conn.execute("SELECT name FROM expense_categories WHERE id = ?", (cat_id,)).fetchone()
            cat_name = cr["name"] if cr else "Field Expense"

        is_sales_emp = (emp["staff_type"] == "Field Sales Executive")
        lat = data.get("latitude") if is_sales_emp else None
        lng = data.get("longitude") if is_sales_emp else None
        if is_sales_emp and (lat is None or lng is None):
            return jsonify({"ok": False, "error": "Device Location/GPS must be ON to submit expense."}), 400
        gps_acc = float(data.get("accuracy") or 0) if is_sales_emp else 0.0
        loc_str = str(data.get("location") or "").strip()
        if not loc_str and lat is not None and lng is not None:
            loc_str = f"GPS: {float(lat):.5f}, {float(lng):.5f}"

        exp_no = next_sequence_no(conn, "expenses", "expense_no", "EXP", emp["branch_code"])
        now = utc_now()
        receipt_data = str(data.get("receipt_data") or "")[:350000]

        conn.execute(
            """INSERT INTO expenses
               (id, expense_no, branch_id, employee_id, category_id, category_name, expense_date, amount, payment_mode, description, location, latitude, longitude, gps_accuracy, receipt_data, source, status, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'FIELD_PWA', 'Pending', ?, ?, 'pending')""",
            (
                exp_id, exp_no, emp["branch_id"], emp["id"], cat_id, cat_name or "Field Expense",
                str(data.get("expense_date") or today_str()), round(amount, 2),
                str(data.get("payment_mode") or "Cash"), str(data.get("description") or "").strip(),
                loc_str, float(lat) if lat is not None else None, float(lng) if lng is not None else None, gps_acc,
                receipt_data, now, now,
            ),
        )
        if lat is not None and lng is not None:
            record_employee_location(conn, emp["branch_id"], emp["id"], "EXPENSE_SUBMIT", float(lat), float(lng), gps_acc, loc_str, exp_no)
        conn.commit()
        return jsonify({
            "ok": True, "id": exp_id, "expense_no": exp_no, "status": "Pending",
            "wallet": get_employee_wallet(conn, emp_id),
        })
    finally:
        conn.close()


@app.route("/api/pwa/spot-sale", methods=["POST"])
def api_pwa_spot_sale():
    """Field Sales Executive Spot Sale Bill + Automatic Customer Creation + WhatsApp/SIM Invoice."""
    data = request.get_json(silent=True) or {}
    emp_id = str(data.get("employee_id", "")).strip()
    token = str(data.get("token", "")).strip()

    conn = get_db()
    try:
        emp = conn.execute(
            "SELECT e.*, b.code AS branch_code, b.name AS branch_name FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.id = ? AND e.is_active = 1",
            (emp_id,),
        ).fetchone()
        if not emp or emp["pwa_pass_hash"] != token:
            return jsonify({"ok": False, "error": "Unauthorized employee session."}), 401

        cust_name = str(data.get("customer_name") or "").strip()
        cust_phone = str(data.get("customer_phone") or "").strip()
        cust_addr = str(data.get("customer_address") or "").strip()
        items_in = data.get("items") or []
        if not cust_name or not cust_phone or not items_in:
            return jsonify({"ok": False, "error": "Customer name, phone number and at least one item are required."}), 400

        now = utc_now()
        bill_date = today_str()

        # Find or auto-create Customer in employee's branch
        cust = conn.execute(
            "SELECT * FROM customers WHERE branch_id = ? AND phone = ? LIMIT 1",
            (emp["branch_id"], cust_phone),
        ).fetchone()
        if cust:
            cust_id = cust["id"]
        else:
            cust_id = new_id("cust")
            conn.execute(
                """INSERT INTO customers (id, branch_id, name, phone, address, city, opening_balance, is_active, created_at, updated_at, sync_status)
                   VALUES (?, ?, ?, ?, ?, '', 0, 1, ?, ?, 'pending')""",
                (cust_id, emp["branch_id"], cust_name, cust_phone, cust_addr, now, now),
            )

        bill_no = next_sequence_no(conn, "sales", "bill_no", "SAL", emp["branch_code"])
        sale_id = new_id("sal")
        subtotal, tax_total = 0.0, 0.0
        parsed_items = []
        for it in items_in:
            pid = it.get("product_id")
            qty = float(it.get("quantity") or 0)
            if not pid or qty <= 0:
                continue
            p_row = conn.execute(
                "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                (pid,),
            ).fetchone()
            if not p_row:
                continue
            rate = float(it.get("unit_price") if it.get("unit_price") is not None else p_row["sale_price"])
            gst = float(p_row["gst_rate"] or 0)
            base = round(qty * rate, 2)
            tax = round(base * gst / 100.0, 2)
            line_tot = round(base + tax, 2)
            subtotal += base
            tax_total += tax
            parsed_items.append((p_row, qty, rate, gst, tax, line_tot))

        if not parsed_items:
            return jsonify({"ok": False, "error": "No valid products in spot sale."}), 400

        grand_total = round(subtotal + tax_total, 2)
        pay_mode = str(data.get("payment_mode") or "Cash")
        paid_amount = float(data.get("paid_amount") if data.get("paid_amount") is not None else grand_total)
        if paid_amount >= grand_total:
            pay_status, paid_amount = "Paid", grand_total
        elif paid_amount > 0:
            pay_status = "Partial"
        else:
            pay_status = "Pending"

        lat = data.get("latitude")
        lng = data.get("longitude")

        # Format & attempt WhatsApp Cloud API auto-dispatch
        cname = get_setting(conn, "company_name", "Prajamach Global Solution")
        phone_id = get_setting(conn, "whatsapp_phone_number_id", "").strip()
        wa_token = get_setting(conn, "whatsapp_access_token", "").strip()
        sim_no = emp["assigned_sim_number"] or get_setting(conn, "company_sim_number", "")

        bill_dict = {
            "bill_no": bill_no, "bill_date": bill_date, "subtotal": subtotal,
            "tax_amount": tax_total, "discount": 0, "total_amount": grand_total,
            "paid_amount": paid_amount, "payment_mode": pay_mode, "payment_status": pay_status,
        }
        items_dicts = [
            {"product_name": p["name"], "unit_name": p["unit_short"], "quantity": q, "unit_price": r, "line_total": lt}
            for p, q, r, g, t, lt in parsed_items
        ]
        msg_text = format_spot_invoice_message(
            cname, emp["branch_name"], bill_dict,
            {"name": cust_name, "address": cust_addr},
            items_dicts, sales_exec=f"{emp['full_name']} ({emp['emp_code']})", company_sim=sim_no,
        )
        api_ok, api_msg = send_via_whatsapp_cloud_api(phone_id, wa_token, cust_phone, msg_text)
        wa_status = "Sent via API" if api_ok else "Ready (SIM/WA)"

        conn.execute(
            """INSERT INTO sales (id, bill_no, branch_id, customer_id, employee_id, bill_date, subtotal, tax_amount, discount, total_amount, paid_amount, payment_mode, payment_status, source, latitude, longitude, whatsapp_status, notes, created_by, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'FIELD_SPOT', ?, ?, ?, ?, ?, ?, ?, 'pending')""",
            (
                sale_id, bill_no, emp["branch_id"], cust_id, emp["id"], bill_date,
                round(subtotal, 2), round(tax_total, 2), grand_total, round(paid_amount, 2),
                pay_mode, pay_status, float(lat) if lat is not None else None, float(lng) if lng is not None else None,
                wa_status, f"Spot Sale by {emp['emp_code']}", emp["emp_code"], now, now,
            ),
        )
        for p_row, qty, rate, gst, tax, line_tot in parsed_items:
            conn.execute(
                """INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (new_id("si"), sale_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
            )
            adjust_branch_stock(
                conn, emp["branch_id"], p_row["id"], qty, "OUT", "FIELD_SPOT_SALE",
                reference_id=sale_id, reference_no=bill_no, unit_price=rate,
                notes=f"Spot Sale {bill_no} to {cust_name}", created_by=emp["emp_code"], movement_date=bill_date,
            )

        if lat is not None and lng is not None:
            record_employee_location(conn, emp["branch_id"], emp["id"], "SPOT_SALE", float(lat), float(lng), float(data.get("accuracy") or 0), cust_addr or f"Shop: {cust_name}", bill_no)

        conn.commit()
        links = build_dispatch_links(cust_phone, msg_text)
        return jsonify({
            "ok": True,
            "sale_id": sale_id,
            "bill_no": bill_no,
            "total_amount": grand_total,
            "whatsapp_status": wa_status,
            "api_message": api_msg,
            "invoice_text": msg_text,
            "whatsapp_url": links["whatsapp_url"],
            "sms_url": links["sms_url"],
        })
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# UNIVERSAL BULK DELETE & QUICK EDIT APIS (SELECT ALL, DELETE, EDIT ON ALL PAGES)
# ---------------------------------------------------------------------------

BULK_DELETE_CONFIG = {
    "products": ("products", False),
    "customers": ("customers", True),
    "vendors": ("vendors", True),
    "employees": ("employees", True),
    "purchases": ("purchases", True),
    "sales": ("sales", True),
    "quotations": ("quotations", True),
    "expenses": ("expenses", True),
    "employee_advances": ("employee_advances", True),
    "employee_attendance": ("employee_attendance", True),
    "payslips": ("payslips", True),
    "stock_movements": ("stock_movements", True),
    "branch_stock": ("branch_stock", True),
    "branches": ("branches", False),
    "users": ("users", False),
    "product_categories": ("product_categories", False),
    "units": ("units", False),
    "expense_categories": ("expense_categories", False),
}

QUICK_EDIT_WHITELIST = {
    "products": (["name", "sku", "hsn_code", "purchase_price", "sale_price", "gst_rate", "reorder_level"], False),
    "customers": (["name", "phone", "email", "gstin", "address", "city", "opening_balance"], True),
    "vendors": (["name", "phone", "email", "gstin", "address", "city", "opening_balance"], True),
    "employees": (["full_name", "phone", "designation", "monthly_budget", "base_salary", "incentive_percent", "assigned_sim_number"], True),
    "expenses": (["expense_date", "amount", "payment_mode", "location", "description", "status", "review_remarks"], True),
    "employee_advances": (["advance_date", "amount", "payment_mode", "reference_no", "remarks"], True),
    "employee_attendance": (["status", "check_in_time", "check_out_time", "notes"], True),
    "payslips": (["working_days", "present_days", "half_days", "reimbursement", "deductions", "status"], True),
    "branches": (["name", "address", "city", "phone", "gstin"], False),
    "users": (["full_name", "phone", "email"], False),
    "product_categories": (["name", "description"], False),
    "units": (["name", "short_name"], False),
    "expense_categories": (["name", "description"], False),
    "stock_movements": (["notes", "movement_date", "quantity", "unit_price"], True),
    "branch_stock": (["quantity"], True),
}


@app.route("/api/records/bulk-delete", methods=["POST"])
@login_required
def api_bulk_delete():
    if session.get("role") != "super_admin":
        return jsonify({"ok": False, "error": "Permission denied: Only Admin (Super Admin) can delete records."}), 403

    data = request.get_json(silent=True) or {}
    entity = str(data.get("entity") or "").strip()
    ids = [str(x).strip() for x in (data.get("ids") or []) if str(x).strip()]
    if entity not in BULK_DELETE_CONFIG or not ids:
        return jsonify({"ok": False, "error": "Invalid entity or empty selection."}), 400

    table, _has_branch_col = BULK_DELETE_CONFIG[entity]
    conn = get_db()
    deleted = 0
    try:
        for rec_id in ids:
            if entity == "users" and rec_id == session.get("user_id"):
                continue  # Never allow deleting own logged-in account

            if entity == "branch_stock":
                # Composite key: "branch_id|product_id" -> reset stock row cleanly
                if "|" in rec_id:
                    bid, pid = rec_id.split("|", 1)
                    cur = conn.execute("DELETE FROM branch_stock WHERE branch_id = ? AND product_id = ?", (bid, pid))
                    if cur.rowcount > 0:
                        deleted += 1
                    else:
                        conn.execute(
                            "INSERT OR IGNORE INTO branch_stock (id, branch_id, product_id, quantity, updated_at, sync_status) VALUES (?, ?, ?, 0, ?, 'pending')",
                            (new_id("bs"), bid, pid, utc_now()),
                        )
                        conn.execute("DELETE FROM branch_stock WHERE branch_id = ? AND product_id = ?", (bid, pid))
                        deleted += 1
                continue

            # Reverse branch stock safely before deleting Purchase, Sale, or Stock Movement
            if entity == "purchases":
                p = conn.execute("SELECT id, branch_id, bill_no FROM purchases WHERE id = ?", (rec_id,)).fetchone()
                if p:
                    for it in conn.execute("SELECT product_id, quantity, unit_price FROM purchase_items WHERE purchase_id = ?", (rec_id,)).fetchall():
                        adjust_branch_stock(conn, p["branch_id"], it["product_id"], it["quantity"], "OUT", "PURCHASE_DELETE", reference_id=rec_id, reference_no=p["bill_no"], unit_price=it["unit_price"], notes="Reversed deleted purchase", created_by=session.get("username", ""))
            elif entity == "sales":
                s = conn.execute("SELECT id, branch_id, bill_no FROM sales WHERE id = ?", (rec_id,)).fetchone()
                if s:
                    for it in conn.execute("SELECT product_id, quantity, unit_price FROM sale_items WHERE sale_id = ?", (rec_id,)).fetchall():
                        adjust_branch_stock(conn, s["branch_id"], it["product_id"], it["quantity"], "IN", "SALE_DELETE", reference_id=rec_id, reference_no=s["bill_no"], unit_price=it["unit_price"], notes="Reversed deleted sale", created_by=session.get("username", ""))
            elif entity == "stock_movements":
                sm = conn.execute("SELECT branch_id, product_id, movement_type, quantity FROM stock_movements WHERE id = ?", (rec_id,)).fetchone()
                if sm:
                    delta = -float(sm["quantity"] or 0) if sm["movement_type"] == "IN" else float(sm["quantity"] or 0)
                    conn.execute(
                        "UPDATE branch_stock SET quantity = MAX(0, quantity + ?), updated_at = ?, sync_status = 'pending' WHERE branch_id = ? AND product_id = ?",
                        (delta, utc_now(), sm["branch_id"], sm["product_id"]),
                    )
            elif entity == "employees":
                conn.execute("DELETE FROM employee_location_logs WHERE employee_id = ?", (rec_id,))
                conn.execute("DELETE FROM employee_attendance WHERE employee_id = ?", (rec_id,))
                conn.execute("DELETE FROM employee_advances WHERE employee_id = ?", (rec_id,))
                conn.execute("DELETE FROM payslips WHERE employee_id = ?", (rec_id,))
                conn.execute("UPDATE expenses SET employee_id = NULL WHERE employee_id = ?", (rec_id,))
                conn.execute("UPDATE sales SET employee_id = NULL WHERE employee_id = ?", (rec_id,))
                conn.execute("UPDATE quotations SET employee_id = NULL WHERE employee_id = ?", (rec_id,))
            elif entity == "products":
                conn.execute("DELETE FROM branch_stock WHERE product_id = ?", (rec_id,))
                conn.execute("DELETE FROM stock_movements WHERE product_id = ?", (rec_id,))

            rec_bid = ""
            if _has_branch_col:
                br_row = conn.execute(f"SELECT branch_id FROM {table} WHERE id = ?", (rec_id,)).fetchone()
                if br_row:
                    rec_bid = br_row["branch_id"] or ""

            try:
                cur = conn.execute(f"DELETE FROM {table} WHERE id = ?", (rec_id,))
                if cur.rowcount > 0:
                    record_tombstone(conn, table, rec_id, rec_bid)
                    deleted += 1
            except Exception:
                # Fallback to soft deactivate if referenced by existing bills
                cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
                if "is_active" in cols:
                    conn.execute(f"UPDATE {table} SET is_active = 0, updated_at = ?, sync_status = 'pending' WHERE id = ?", (utc_now(), rec_id))
                    deleted += 1
        conn.commit()
        flash(f"Deleted {deleted} record(s).", "success")
        return jsonify({"ok": True, "deleted": deleted})
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": str(exc)}), 400
    finally:
        conn.close()


@app.route("/api/records/quick-edit", methods=["POST"])
@login_required
def api_quick_edit():
    if session.get("role") != "super_admin":
        return jsonify({"ok": False, "error": "Permission denied: Only Admin (Super Admin) can edit records."}), 403

    data = request.get_json(silent=True) or {}
    entity = str(data.get("entity") or "").strip()
    rec_id = str(data.get("id") or "").strip()
    fields = data.get("fields") or {}
    if entity not in QUICK_EDIT_WHITELIST or not rec_id:
        return jsonify({"ok": False, "error": "Invalid edit target."}), 400

    allowed_cols, _has_branch_col = QUICK_EDIT_WHITELIST[entity]
    conn = get_db()
    try:
        if entity == "branch_stock" and "|" in rec_id:
            bid, pid = rec_id.split("|", 1)
            new_qty = max(0.0, float(fields.get("quantity") or 0))
            now = utc_now()
            existing = conn.execute("SELECT id, quantity FROM branch_stock WHERE branch_id = ? AND product_id = ?", (bid, pid)).fetchone()
            if existing:
                conn.execute("UPDATE branch_stock SET quantity = ?, updated_at = ?, sync_status = 'pending' WHERE id = ?", (new_qty, now, existing["id"]))
            else:
                conn.execute(
                    "INSERT INTO branch_stock (id, branch_id, product_id, quantity, updated_at, sync_status) VALUES (?, ?, ?, ?, ?, 'pending')",
                    (new_id("bs"), bid, pid, new_qty, now),
                )
            conn.commit()
            flash("Stock quantity updated successfully (Super Admin).", "success")
            return jsonify({"ok": True})

        numeric_cols = {
            "purchase_price", "sale_price", "gst_rate", "reorder_level", "opening_balance",
            "monthly_budget", "base_salary", "incentive_percent", "amount", "quantity", "unit_price",
            "working_days", "present_days", "half_days", "reimbursement", "deductions",
        }
        # If editing stock_movements quantity, adjust branch_stock difference cleanly
        if entity == "stock_movements" and "quantity" in fields:
            old_sm = conn.execute("SELECT branch_id, product_id, movement_type, quantity FROM stock_movements WHERE id = ?", (rec_id,)).fetchone()
            if old_sm:
                diff = float(fields.get("quantity") or 0) - float(old_sm["quantity"] or 0)
                delta = diff if old_sm["movement_type"] == "IN" else -diff
                conn.execute(
                    "UPDATE branch_stock SET quantity = MAX(0, quantity + ?), updated_at = ?, sync_status = 'pending' WHERE branch_id = ? AND product_id = ?",
                    (delta, utc_now(), old_sm["branch_id"], old_sm["product_id"]),
                )

        sets = []
        vals = []
        for col in allowed_cols:
            if col in fields:
                v = fields[col]
                if col in numeric_cols:
                    v = float(v or 0)
                else:
                    v = str(v).strip()
                sets.append(f"{col} = ?")
                vals.append(v)

        if not sets:
            return jsonify({"ok": False, "error": "No valid fields provided."}), 400

        cols_in_tbl = [r["name"] for r in conn.execute(f"PRAGMA table_info({entity})").fetchall()]
        if "updated_at" in cols_in_tbl:
            sets.append("updated_at = ?")
            vals.append(utc_now())
        if "sync_status" in cols_in_tbl:
            sets.append("sync_status = 'pending'")

        # Auto-recalculate net_salary when editing a payslip
        if entity == "payslips":
            ps = conn.execute("SELECT * FROM payslips WHERE id = ?", (rec_id,)).fetchone()
            if ps:
                wd = max(1.0, float(fields.get("working_days", ps["working_days"]) or 26))
                pd = float(fields.get("present_days", ps["present_days"]) or 0)
                hd = float(fields.get("half_days", ps["half_days"]) or 0)
                reimb = float(fields.get("reimbursement", ps["reimbursement"]) or 0)
                ded = float(fields.get("deductions", ps["deductions"]) or 0)
                earned = round(float(ps["base_salary"] or 0) * ((pd + 0.5 * hd) / wd), 2)
                net = round(earned + float(ps["incentive_amount"] or 0) + reimb - ded, 2)
                sets.extend(["earned_salary = ?", "net_salary = ?"])
                vals.extend([earned, net])

        vals.append(rec_id)
        conn.execute(f"UPDATE {entity} SET {', '.join(sets)} WHERE id = ?", vals)
        conn.commit()
        flash("Record updated successfully (Super Admin).", "success")
        return jsonify({"ok": True})
    except Exception as exc:
        conn.rollback()
        return jsonify({"ok": False, "error": str(exc)}), 400
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    sync_manager.start_background_sync()
    port = int(os.environ.get("PORT", "5000"))
    print(f"Starting {Config.APP_NAME} (SQLite + Firebase Auto-Sync) on http://127.0.0.1:{port}")
    print(f"Employee Mobile PWA local preview: http://127.0.0.1:{port}/field-app/")
    app.run(host="0.0.0.0", port=port, debug=True)
