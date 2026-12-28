import os
from datetime import datetime
from functools import wraps
from flask import Flask, jsonify, request, session, render_template, send_file, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db, close_db, init_db, log_audit, BASE_DIR, RESOURCE_DIR, ensure_seed_db_copied
from pnl_engine import (
    ROLE_LABELS,
    get_settings,
    get_subtree_ids,
    resolve_scope_user_ids,
    get_available_months,
    calculate_pnl,
    get_manager_wise_report,
    get_month_wise_report,
    get_staff_contribution_breakdown,
    _in_clause,
)
from excel_export import export_month_workbook
from seed_data import seed_database
from version import APP_VERSION
from updater import check_for_updates, start_update_install, UPDATE_STATE

app = Flask(
    __name__,
    static_folder=os.path.join(RESOURCE_DIR, "static"),
    template_folder=os.path.join(RESOURCE_DIR, "templates"),
)
app.secret_key = os.environ.get("DSA_PNL_SECRET", "dsa-pnl-pro-secret-key-2026")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.teardown_appcontext(close_db)


@app.after_request
def add_no_cache_headers(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp

MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LIMITED_EDIT_FIELDS = {"disbursal_amount", "bank_payout_pct", "dsa_name", "dsa_code", "dsa_payout_pct"}
VALID_RECOVERY_TYPES = ("SDSR", "NF", "PBS")
VALID_EXPENSE_CATS = ("RENT", "OFFICE", "TRAVELLING", "RENTAL_ADVANCE", "OTHER")


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def current_user_row():
    uid = session.get("user_id")
    if not uid:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE id=? AND is_active=1", (uid,)).fetchone()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user_row()
        if not u:
            return jsonify({"error": "Authentication required"}), 401
        if u["approval_status"] != "APPROVED":
            session.clear()
            return jsonify({"error": "Profile pending Super Admin approval"}), 403
        return fn(u, *args, **kwargs)
    return wrapper


def roles_required(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(u, *args, **kwargs):
            if u["role"] not in allowed_roles:
                return jsonify({"error": f"Access denied. Only {', '.join(allowed_roles)} permitted."}), 403
            return fn(u, *args, **kwargs)
        return wrapper
    return decorator


def serialize_user(u):
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    is_super = u["role"] == "SUPER_ADMIN"
    return {
        "id": u["id"],
        "username": u["username"],
        "full_name": u["full_name"],
        "emp_code": u["emp_code"],
        "designation": u["designation"],
        "role": u["role"],
        "role_label": ROLE_LABELS.get(u["role"], u["role"]),
        "parent_id": u["parent_id"],
        "location": u["location"],
        "branch_name": u["branch_name"],
        "monthly_ctc": u["monthly_ctc"],
        "target_multiple": u["target_multiple"],
        "approval_status": u["approval_status"],
        "permissions": {
            "can_full_edit": is_admin,
            "can_limited_edit": True,
            "can_create_profile": is_admin,
            "can_approve_profile": is_super,
            "can_manage_banks": is_admin,
            "can_add_dsa": True,
            "can_manage_dsas": is_admin,
            "can_manage_settings": is_admin,
            "can_add_expense": True,
            "can_manage_expenses": is_admin,
            "can_manage_salary": is_admin,
            "can_approve_justification": is_super,
            "can_manage_recoveries": is_admin,
            "can_manage_old_adjustments": is_admin,
            "can_update_dsa_payment": is_admin,
            "can_view_reports": True,
            "can_view_audit": is_admin,
        },
    }


def get_hierarchy_names(db, user_id):
    chain = []
    curr = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    seen = set()
    while curr and curr["id"] not in seen:
        seen.add(curr["id"])
        chain.append(curr)
        curr = db.execute("SELECT * FROM users WHERE id=?", (curr["parent_id"],)).fetchone() if curr["parent_id"] else None
    by_role = {c["role"]: c["full_name"] for c in chain}
    return {
        "sr_vertical_head": by_role.get("SR_VERTICAL_HEAD", "Yogesh Sharma"),
        "vertical_manager": by_role.get("VERTICAL_HEAD", "Prashant Pareek"),
        "south_vertical_manager": by_role.get("SOUTH_VERTICAL_HEAD", "Subrahmanyam Jillella"),
        "head_manager": by_role.get("HEAD_PNL_MANAGER", by_role.get("PNL_MANAGER", "")),
        "manager_name": by_role.get("PNL_MANAGER", by_role.get("EMPLOYEE", "")),
    }


def get_pending_counts(db):
    p_profiles = db.execute("SELECT COUNT(*) FROM users WHERE approval_status='PENDING'").fetchone()[0]
    p_just = db.execute(
        "SELECT COUNT(*) FROM salary_records WHERE justification_approval_status='PENDING' AND salary_justification_amount > 0"
    ).fetchone()[0]
    return {"profiles": p_profiles, "justifications": p_just, "total": p_profiles + p_just}


# ==================== FRONTEND & PWA ROUTES ====================

@app.route("/")
def index():
    return render_template("index.html", app_version=APP_VERSION)


@app.route("/api/version")
def api_version():
    return jsonify({"version": APP_VERSION})


@app.route("/manifest.json")
def manifest():
    return send_from_directory(app.static_folder, "manifest.json", mimetype="application/manifest+json")


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp


# ==================== AUTH APIs ====================

@app.route("/api/auth/demo-accounts")
def demo_accounts():
    db = get_db()
    picks = ["superadmin", "admin", "yogesh", "prashant", "subbu", "sridhar", "harish", "triveni"]
    placeholders = ",".join("?" for _ in picks)
    rows = db.execute(
        f"SELECT username, full_name, role, branch_name FROM users WHERE username IN ({placeholders})",
        picks,
    ).fetchall()
    order = {u: i for i, u in enumerate(picks)}
    res = sorted(
        [{"username": r["username"], "full_name": r["full_name"], "role": r["role"],
          "role_label": ROLE_LABELS.get(r["role"], r["role"]), "branch_name": r["branch_name"]} for r in rows],
        key=lambda x: order.get(x["username"], 99),
    )
    return jsonify(res)


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip().lower()
    password = data.get("password") or ""
    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE LOWER(username)=?", (username,)).fetchone()
    if not u or not check_password_hash(u["password_hash"], password):
        return jsonify({"error": "Invalid username or password"}), 401
    if u["approval_status"] == "PENDING":
        return jsonify({"error": "Your profile is pending Super Admin approval."}), 403
    if u["approval_status"] == "REJECTED":
        return jsonify({"error": f"Profile rejected. Remarks: {u['approval_remarks'] or 'N/A'}"}), 403
    if not u["is_active"]:
        return jsonify({"error": "Account is deactivated"}), 403
    session["user_id"] = u["id"]
    return jsonify({"user": serialize_user(u)})


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/auth/me")
def api_me():
    u = current_user_row()
    if not u:
        return jsonify({"authenticated": False}), 200
    db = get_db()
    months = get_available_months(db)
    pending = get_pending_counts(db)
    scope_ids = resolve_scope_user_ids(db, u)
    u_clause, u_params = _in_clause("id", scope_ids)
    visible_users = db.execute(
        f"""
        SELECT id, full_name, role, branch_name, location, parent_id, emp_code, designation, monthly_ctc
        FROM users
        WHERE approval_status='APPROVED'
          AND role IN ('SR_VERTICAL_HEAD','VERTICAL_HEAD','SOUTH_VERTICAL_HEAD','HEAD_PNL_MANAGER','PNL_MANAGER','EMPLOYEE')
          {u_clause}
        ORDER BY CASE role
            WHEN 'SR_VERTICAL_HEAD' THEN 1 WHEN 'VERTICAL_HEAD' THEN 2 WHEN 'SOUTH_VERTICAL_HEAD' THEN 3
            WHEN 'HEAD_PNL_MANAGER' THEN 4 WHEN 'PNL_MANAGER' THEN 5 ELSE 6 END, full_name
        """,
        u_params,
    ).fetchall()
    return jsonify({
        "authenticated": True,
        "app_version": APP_VERSION,
        "user": serialize_user(u),
        "months": months,
        "pending_approvals": pending,
        "visible_users": [
            {
                "id": r["id"],
                "full_name": r["full_name"],
                "role": r["role"],
                "role_label": ROLE_LABELS.get(r["role"], r["role"]),
                "branch_name": r["branch_name"],
                "location": r["location"],
                "parent_id": r["parent_id"],
                "emp_code": r["emp_code"],
                "designation": r["designation"],
                "monthly_ctc": r["monthly_ctc"],
            }
            for r in visible_users
        ],
    })


# ==================== DASHBOARD, CLICKABLE BREAKDOWNS & REPORTS ====================

@app.route("/api/dashboard")
@login_required
def api_dashboard(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)

    pnl = calculate_pnl(db, month, scope_ids)
    w_clause, w_params = _in_clause("owner_user_id", scope_ids)

    products = [
        dict(r)
        for r in db.execute(
            f"""
            SELECT product, COUNT(*) AS cases,
                   ROUND(SUM(disbursal_amount), 2) AS disbursal,
                   ROUND(SUM(total_billing), 2) AS billing,
                   ROUND(SUM(dsa_amount), 2) AS dsa_payout
            FROM pnl_cases
            WHERE report_month=? {w_clause}
            GROUP BY product
            ORDER BY disbursal DESC
            LIMIT 8
            """,
            [month] + w_params,
        ).fetchall()
    ]

    if view_uid:
        children = db.execute(
            "SELECT id, full_name, role, branch_name FROM users WHERE parent_id=? AND approval_status='APPROVED' ORDER BY full_name",
            (view_uid,),
        ).fetchall()
    elif u["role"] in ("SUPER_ADMIN", "ADMIN"):
        children = db.execute(
            """
            SELECT id, full_name, role, branch_name FROM users
            WHERE role IN ('SR_VERTICAL_HEAD','VERTICAL_HEAD','SOUTH_VERTICAL_HEAD','HEAD_PNL_MANAGER','PNL_MANAGER')
              AND approval_status='APPROVED'
            ORDER BY CASE role
                WHEN 'SR_VERTICAL_HEAD' THEN 1 WHEN 'VERTICAL_HEAD' THEN 2
                WHEN 'SOUTH_VERTICAL_HEAD' THEN 3 WHEN 'HEAD_PNL_MANAGER' THEN 4 ELSE 5 END, full_name
            """
        ).fetchall()
    else:
        children = db.execute(
            "SELECT id, full_name, role, branch_name FROM users WHERE parent_id=? AND approval_status='APPROVED' ORDER BY full_name",
            (u["id"],),
        ).fetchall()

    team_rollups = []
    for ch in children:
        c_sub = get_subtree_ids(db, ch["id"])
        c_pnl = calculate_pnl(db, month, c_sub)
        team_rollups.append({
            "user_id": ch["id"],
            "full_name": ch["full_name"],
            "role": ch["role"],
            "role_label": ROLE_LABELS.get(ch["role"], ch["role"]),
            "branch_name": ch["branch_name"],
            **c_pnl,
        })

    staff_breakdown = get_staff_contribution_breakdown(db, month, scope_ids)

    return jsonify({
        "pnl": pnl,
        "products": products,
        "team_rollups": team_rollups,
        "staff_breakdown": staff_breakdown,
        "month_wise": get_month_wise_report(db, scope_ids),
        "pending_approvals": get_pending_counts(db),
    })


@app.route("/api/dashboard/breakdown")
@login_required
def api_dashboard_breakdown(u):
    """Rule #9: Detailed clickable drill-down for every single row of the Dashboard P&L Statement."""
    db = get_db()
    month = request.args.get("month", "2026-10")
    btype = (request.args.get("type") or "").strip()
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    w_clause, w_params = _in_clause("owner_user_id", scope_ids)

    if btype in ("revenue", "dsa_payout"):
        rows = db.execute(
            f"""
            SELECT c.*, u.full_name AS owner_name
            FROM pnl_cases c LEFT JOIN users u ON c.owner_user_id = u.id
            WHERE c.report_month=? {w_clause.replace('owner_user_id','c.owner_user_id')}
            ORDER BY c.disbursal_amount DESC
            """,
            [month] + w_params,
        ).fetchall()
        return jsonify({"type": btype, "rows": [dict(r) for r in rows]})

    if btype in ("salary", "justification", "incentive_split"):
        return jsonify({"type": btype, "rows": get_staff_contribution_breakdown(db, month, scope_ids)})

    if btype in VALID_EXPENSE_CATS:
        rows = db.execute(
            f"""
            SELECT e.*, u.full_name AS owner_name
            FROM expenses e LEFT JOIN users u ON e.owner_user_id = u.id
            WHERE e.report_month=? AND e.category=? {w_clause.replace('owner_user_id','e.owner_user_id')}
            ORDER BY e.amount DESC
            """,
            [month, btype] + w_params,
        ).fetchall()
        return jsonify({"type": btype, "rows": [dict(r) for r in rows]})

    if btype == "old_adjustments":
        rows = db.execute(
            f"""
            SELECT oa.*, u.full_name AS owner_name
            FROM old_adjustments oa LEFT JOIN users u ON oa.owner_user_id = u.id
            WHERE oa.report_month=? {w_clause.replace('owner_user_id','oa.owner_user_id')}
            ORDER BY oa.amount DESC
            """,
            [month] + w_params,
        ).fetchall()
        return jsonify({"type": btype, "rows": [dict(r) for r in rows]})

    if btype in VALID_RECOVERY_TYPES:
        rows = db.execute(
            f"""
            SELECT r.*, u.full_name AS owner_name
            FROM recovery_cases r LEFT JOIN users u ON r.owner_user_id = u.id
            WHERE r.report_month=? AND r.recovery_type=? {w_clause.replace('owner_user_id','r.owner_user_id')}
            ORDER BY r.id DESC
            """,
            [month, btype] + w_params,
        ).fetchall()
        return jsonify({"type": btype, "rows": [dict(r) for r in rows]})

    return jsonify({"error": "Invalid breakdown type"}), 400


@app.route("/api/reports/manager-wise")
@login_required
def api_manager_wise_report(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    role_filter = (request.args.get("role") or "").strip()
    scope_ids = resolve_scope_user_ids(db, u)
    return jsonify(get_manager_wise_report(db, month, scope_ids, role_filter))


@app.route("/api/reports/month-wise")
@login_required
def api_month_wise_report(u):
    db = get_db()
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    return jsonify(get_month_wise_report(db, scope_ids))


# ==================== P&L CASES (PAID LOCK RULE #5 + NO FIXED DEFAULTS #7) ====================

@app.route("/api/cases", methods=["GET"])
@login_required
def list_cases(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    q = (request.args.get("q") or "").strip().lower()
    product = (request.args.get("product") or "").strip()
    sourcing = (request.args.get("sourcing") or "").strip()
    pay_st = (request.args.get("payment_status") or "").strip()

    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    w_clause, params = _in_clause("c.owner_user_id", scope_ids)
    sql = f"""
        SELECT c.*, u.full_name AS owner_name, u.role AS owner_role
        FROM pnl_cases c
        LEFT JOIN users u ON c.owner_user_id = u.id
        WHERE c.report_month = ? {w_clause}
    """
    qparams = [month] + params
    if q:
        sql += " AND (LOWER(c.customer_name) LIKE ? OR LOWER(c.application_number) LIKE ? OR LOWER(c.bank_name) LIKE ? OR LOWER(c.dsa_name) LIKE ? OR LOWER(c.dsa_code) LIKE ? OR LOWER(c.utr_number) LIKE ?)"
        like = f"%{q}%"
        qparams.extend([like, like, like, like, like, like])
    if product:
        sql += " AND c.product = ?"
        qparams.append(product)
    if sourcing:
        sql += " AND c.sourcing_type = ?"
        qparams.append(sourcing)
    if pay_st in ("Paid", "Unpaid"):
        sql += " AND c.payment_status = ?"
        qparams.append(pay_st)

    sql += " ORDER BY c.id DESC"
    return jsonify([dict(r) for r in db.execute(sql, qparams).fetchall()])


@app.route("/api/cases", methods=["POST"])
@login_required
def create_case(u):
    db = get_db()
    d = request.get_json(silent=True) or {}

    customer_name = (d.get("customer_name") or "").strip()
    bank_name = (d.get("bank_name") or "").strip()
    product = (d.get("product") or "").strip()
    if not customer_name or not bank_name or not product:
        return jsonify({"error": "Customer Name, Bank Name, and Product are required"}), 400

    try:
        disb_amt = float(d.get("disbursal_amount") or 0)
        bank_pct = float(d.get("bank_payout_pct") or 0)
        dsa_pct = float(d.get("dsa_payout_pct") or 0)
        incentives = float(d.get("incentives") or 0)
    except ValueError:
        return jsonify({"error": "Numeric fields must be valid numbers"}), 400
    if disb_amt <= 0:
        return jsonify({"error": "Loan Amount must be greater than 0"}), 400

    sourcing_type = "Self" if (d.get("sourcing_type") or "").strip().lower() == "self" else "Referral"
    dsa_name = "" if sourcing_type == "Self" else (d.get("dsa_name") or "").strip()
    dsa_code = "" if sourcing_type == "Self" else (d.get("dsa_code") or "").strip()
    if sourcing_type == "Self":
        dsa_pct = 0.0
    else:
        incentives = 0.0

    total_billing = round(disb_amt * bank_pct / 100.0, 2)
    dsa_amount = round(disb_amt * dsa_pct / 100.0, 2)

    owner_uid = d.get("owner_user_id")
    if owner_uid and u["role"] != "EMPLOYEE":
        allowed = resolve_scope_user_ids(db, u)
        if allowed is not None and int(owner_uid) not in allowed:
            return jsonify({"error": "Selected owner is outside your hierarchy"}), 403
        owner_uid = int(owner_uid)
    else:
        owner_uid = u["id"]

    brow = db.execute("SELECT bank_code FROM banks WHERE LOWER(bank_name)=LOWER(?)", (bank_name,)).fetchone()
    bank_code = brow["bank_code"] if brow else (d.get("bank_code") or "").strip()
    hier = get_hierarchy_names(db, owner_uid)

    report_month = (d.get("report_month") or "2026-10").strip()
    try:
        m_no = int(report_month.split("-")[1])
    except Exception:
        m_no = 10
    m_no = m_no if 1 <= m_no <= 12 else 10
    m_name = MONTH_NAMES[m_no]
    ts = now_str()

    cur = db.execute(
        """
        INSERT INTO pnl_cases (
            report_month, advances_flag, location, customer_name, bank_name, bank_code,
            product, disbursal_amount, application_number, status, disbursal_month_no,
            disbursal_month, pdd_status, confirmation_received, sr_vertical_head,
            vertical_manager, south_vertical_manager, head_manager, manager_name,
            source_name, emp_id_sourcer, owner_user_id, bank_payout_pct, total_billing,
            sourcing_type, dsa_name, dsa_code, dsa_payout_pct, dsa_amount, incentives,
            payment_status, applicant_pan, applicant_aadhaar, customer_mobile, erp_remarks,
            is_locked, created_by, created_by_name, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
        """,
        (
            report_month, (d.get("advances_flag") or "").strip().upper(),
            (d.get("location") or u["location"] or "TS").strip(),
            customer_name, bank_name, bank_code, product, disb_amt,
            (d.get("application_number") or "").strip(),
            (d.get("status") or "Disbursed").strip(), m_no, m_name,
            (d.get("pdd_status") or "Clear").strip(),
            (d.get("confirmation_received") or "Received").strip(),
            hier["sr_vertical_head"], hier["vertical_manager"], hier["south_vertical_manager"],
            hier["head_manager"], hier["manager_name"],
            (d.get("source_name") or "").strip(),
            (d.get("emp_id_sourcer") or u["emp_code"] or "").strip(),
            owner_uid, bank_pct, total_billing, sourcing_type, dsa_name, dsa_code,
            dsa_pct, dsa_amount, incentives, "Unpaid",
            (d.get("applicant_pan") or "").strip().upper(),
            (d.get("applicant_aadhaar") or "").strip(),
            (d.get("customer_mobile") or "").strip(),
            (d.get("erp_remarks") or "").strip(),
            u["id"], u["full_name"], ts, ts,
        ),
    )
    new_id = cur.lastrowid
    log_audit(db, "pnl_cases", new_id, "CREATE", u, new_data={
        "report_month": report_month, "customer_name": customer_name,
        "disbursal_amount": disb_amt, "bank_payout_pct": bank_pct, "total_billing": total_billing, "dsa_amount": dsa_amount
    })
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM pnl_cases WHERE id=?", (new_id,)).fetchone())), 201


@app.route("/api/cases/<int:case_id>", methods=["PUT"])
@login_required
def update_case(u, case_id):
    db = get_db()
    existing = db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Case not found"}), 404

    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")

    # RULE #5: Once DSA payout is PAID, lock entry completely — Employee & P&L CANNOT edit!
    if not is_admin and existing["payment_status"] == "Paid":
        return jsonify({
            "error": "Once DSA payout is Paid, this entry is locked. Employees and P&L Managers cannot edit Paid cases (Admin only)."
        }), 403

    if not is_admin:
        allowed_ids = resolve_scope_user_ids(db, u)
        if existing["owner_user_id"] not in allowed_ids:
            return jsonify({"error": "You can only edit allowed fields on your own or downline cases"}), 403

    d = request.get_json(silent=True) or {}
    reason = (d.get("edit_reason") or "").strip()

    all_editable_by_admin = [
        "report_month", "advances_flag", "location", "customer_name", "bank_name", "bank_code", "product",
        "disbursal_amount", "application_number", "status", "pdd_status",
        "confirmation_received", "owner_user_id", "bank_payout_pct", "sourcing_type",
        "dsa_name", "dsa_code", "dsa_payout_pct", "incentives", "payment_status",
        "utr_number", "payment_date", "paid_amount", "erp_remarks"
    ]
    user_editable_unpaid = [
        "report_month", "advances_flag", "location", "customer_name", "bank_name", "bank_code", "product",
        "disbursal_amount", "application_number", "status", "pdd_status",
        "confirmation_received", "bank_payout_pct", "sourcing_type",
        "dsa_name", "dsa_code", "dsa_payout_pct", "incentives", "erp_remarks"
    ]

    if not is_admin:
        # Payment fields are strictly Admin-only; other manual entry fields are editable while Unpaid
        admin_only_fields = {"payment_status", "utr_number", "payment_date", "paid_amount", "owner_user_id"}
        forbidden_changed = []
        for field in admin_only_fields:
            if field in d and str(existing[field] or "").strip() != str(d[field] or "").strip():
                forbidden_changed.append(field)
        if forbidden_changed:
            return jsonify({
                "error": "DSA Payment & Owner fields can only be updated by Admin / Super Admin.",
                "locked_fields": forbidden_changed,
            }), 403

    updated = dict(existing)
    fields_to_apply = all_editable_by_admin if is_admin else user_editable_unpaid
    old_diff = {}
    new_diff = {}

    for field in fields_to_apply:
        if field in d:
            val = d[field]
            if field in ("disbursal_amount", "bank_payout_pct", "dsa_payout_pct", "incentives", "paid_amount"):
                val = float(val or 0)
            elif field == "owner_user_id":
                val = int(val) if val not in (None, "") else existing[field]
            else:
                val = str(val or "").strip()
            if val != existing[field]:
                old_diff[field] = existing[field]
                new_diff[field] = val
                updated[field] = val

    if not new_diff:
        return jsonify({"message": "No changes detected", "case": dict(existing)})

    if updated["sourcing_type"] == "Self":
        updated["dsa_payout_pct"] = 0.0
        updated["dsa_name"] = ""
        updated["dsa_code"] = ""
    updated["total_billing"] = round(float(updated["disbursal_amount"]) * float(updated["bank_payout_pct"]) / 100.0, 2)
    updated["dsa_amount"] = round(float(updated["disbursal_amount"]) * float(updated["dsa_payout_pct"]) / 100.0, 2)

    try:
        m_no = int(updated["report_month"].split("-")[1])
    except Exception:
        m_no = existing["disbursal_month_no"] or 10
    updated["disbursal_month_no"] = m_no if 1 <= m_no <= 12 else 10
    updated["disbursal_month"] = MONTH_NAMES[updated["disbursal_month_no"]]

    if is_admin and "bank_name" in new_diff:
        brow = db.execute("SELECT bank_code FROM banks WHERE LOWER(bank_name)=LOWER(?)", (updated["bank_name"],)).fetchone()
        if brow:
            updated["bank_code"] = brow["bank_code"]

    if is_admin and "owner_user_id" in new_diff:
        updated.update(get_hierarchy_names(db, updated["owner_user_id"]))

    ts = now_str()
    db.execute(
        """
        UPDATE pnl_cases SET
            report_month=?, advances_flag=?, location=?, customer_name=?, bank_name=?, bank_code=?, product=?,
            disbursal_amount=?, application_number=?, status=?, disbursal_month_no=?,
            disbursal_month=?, pdd_status=?, confirmation_received=?, sr_vertical_head=?,
            vertical_manager=?, south_vertical_manager=?, head_manager=?, manager_name=?,
            owner_user_id=?, bank_payout_pct=?, total_billing=?, sourcing_type=?, dsa_name=?,
            dsa_code=?, dsa_payout_pct=?, dsa_amount=?, incentives=?, payment_status=?,
            utr_number=?, payment_date=?, paid_amount=?, erp_remarks=?,
            updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (
            updated["report_month"], updated["advances_flag"], updated["location"], updated["customer_name"],
            updated["bank_name"], updated["bank_code"], updated["product"],
            updated["disbursal_amount"], updated["application_number"], updated["status"],
            updated["disbursal_month_no"], updated["disbursal_month"], updated["pdd_status"],
            updated["confirmation_received"], updated["sr_vertical_head"],
            updated["vertical_manager"], updated["south_vertical_manager"],
            updated["head_manager"], updated["manager_name"], updated["owner_user_id"],
            updated["bank_payout_pct"], updated["total_billing"], updated["sourcing_type"],
            updated["dsa_name"], updated["dsa_code"], updated["dsa_payout_pct"],
            updated["dsa_amount"], updated["incentives"], updated["payment_status"],
            updated["utr_number"], updated["payment_date"], updated["paid_amount"],
            updated["erp_remarks"], u["id"], u["full_name"], ts, case_id,
        ),
    )
    action = "ADMIN_EDIT" if is_admin else "LIMITED_EDIT"
    log_audit(db, "pnl_cases", case_id, action, u, old_data=old_diff, new_data=new_diff, reason=reason)
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()))


@app.route("/api/cases/<int:case_id>/payment", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_dsa_payment(u, case_id):
    db = get_db()
    existing = db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Case not found"}), 404
    d = request.get_json(silent=True) or {}
    pay_status = (d.get("payment_status") or "Paid").strip()
    if pay_status not in ("Paid", "Unpaid"):
        return jsonify({"error": "Payment status must be Paid or Unpaid"}), 400
    utr = (d.get("utr_number") or "").strip()
    pay_date = (d.get("payment_date") or "").strip()
    paid_amt = float(d.get("paid_amount") or 0)
    if pay_status == "Paid" and (not utr or not pay_date or paid_amt <= 0):
        return jsonify({"error": "UTR Number, Payment Date, and Paid Amount (> 0) are required when marking Paid"}), 400
    ts = now_str()
    db.execute(
        """
        UPDATE pnl_cases SET
            payment_status=?, utr_number=?, payment_date=?, paid_amount=?,
            payment_updated_by=?, payment_updated_at=?,
            updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (pay_status, utr, pay_date, paid_amt, u["full_name"], ts, u["id"], u["full_name"], ts, case_id),
    )
    log_audit(
        db, "pnl_cases", case_id, "DSA_PAYMENT_UPDATE", u,
        old_data={"payment_status": existing["payment_status"], "utr_number": existing["utr_number"]},
        new_data={"payment_status": pay_status, "utr_number": utr, "payment_date": pay_date, "paid_amount": paid_amt},
        reason=f"DSA Payment marked {pay_status}",
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()))


@app.route("/api/cases/<int:case_id>", methods=["DELETE"])
@login_required
def delete_case(u, case_id):
    db = get_db()
    existing = db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Case not found"}), 404
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    if not is_admin:
        if existing["payment_status"] == "Paid":
            return jsonify({"error": "Once DSA payout is Paid, this entry is locked and cannot be deleted."}), 403
        allowed_ids = resolve_scope_user_ids(db, u)
        if existing["owner_user_id"] not in allowed_ids:
            return jsonify({"error": "You can only delete your own or downline Unpaid cases"}), 403
    db.execute("DELETE FROM pnl_cases WHERE id=?", (case_id,))
    log_audit(db, "pnl_cases", case_id, "DELETE", u, old_data=dict(existing), reason=f"Deleted by {u['full_name']}")
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/cases/bulk-delete", methods=["POST"])
@login_required
def bulk_delete_cases(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    ids = [int(x) for x in (d.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "No cases selected"}), 400
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    allowed_ids = None if is_admin else resolve_scope_user_ids(db, u)
    deleted = 0
    skipped_locked = 0
    for cid in ids:
        row = db.execute("SELECT * FROM pnl_cases WHERE id=?", (cid,)).fetchone()
        if not row:
            continue
        if not is_admin:
            if row["payment_status"] == "Paid" or row["owner_user_id"] not in allowed_ids:
                skipped_locked += 1
                continue
        db.execute("DELETE FROM pnl_cases WHERE id=?", (cid,))
        log_audit(db, "pnl_cases", cid, "BULK_DELETE", u, old_data={"customer_name": row["customer_name"]})
        deleted += 1
    db.commit()
    if deleted == 0 and skipped_locked > 0:
        return jsonify({"error": "Selected cases are Paid & Locked or outside your scope."}), 403
    return jsonify({"ok": True, "deleted": deleted, "skipped_locked": skipped_locked})


# ==================== 3 EXACT EXCEL FORMATS: SDSR, NF, PBS (ADMIN ENTRY & FULL EDIT) ====================

def _compute_recovery_fields(rtype, d, default_tds_pct):
    tds_pct = float(d["tds_pct"]) if d.get("tds_pct") not in (None, "") else default_tds_pct
    est_disb = float(d.get("est_disbursed_amt") or 0)
    act_disb = float(d.get("actual_disbursed_amt") or 0)
    est_bill_pct = float(d.get("est_billing_pct") or 0)
    act_bill_pct = float(d.get("actual_billing_pct") or 0)
    est_rev = float(d.get("est_revenue") or 0)
    act_rev = float(d.get("actual_revenue") or 0)
    est_dsa = float(d.get("est_dsa_payout") or 0)
    act_dsa = float(d.get("actual_dsa_payout") or 0)

    if rtype == "SDSR":
        diff_disb = float(d["diff_disbursed_amt"]) if d.get("diff_disbursed_amt") not in (None, "") else round(act_disb - est_disb, 2)
        if est_rev == 0 and est_disb > 0 and est_bill_pct > 0:
            est_rev = round(est_disb * est_bill_pct / 100.0, 2)
        if act_rev == 0 and act_disb > 0 and act_bill_pct > 0:
            act_rev = round(act_disb * act_bill_pct / 100.0, 2)
        diff_rev = float(d["diff_revenue"]) if d.get("diff_revenue") not in (None, "") else round(act_rev - est_rev, 2)
        diff_dsa = float(d["diff_dsa_payout"]) if d.get("diff_dsa_payout") not in (None, "") else round(act_dsa - est_dsa, 2)
        short_rev = float(d["short_revenue"]) if d.get("short_revenue") not in (None, "") else round(diff_rev - diff_dsa, 2)
        tds_amt = float(d["tds_amount"]) if d.get("tds_amount") not in (None, "") else round(diff_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(short_rev - tds_amt, 2)
        rec_dsa = 0.0
    elif rtype == "PBS":
        diff_disb = diff_rev = diff_dsa = short_rev = 0.0
        dsa_paid = act_dsa or est_dsa
        act_dsa = dsa_paid
        tds_amt = float(d["tds_amount"]) if d.get("tds_amount") not in (None, "") else round(est_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(est_rev - dsa_paid - tds_amt, 2)
        rec_dsa = float(d["recovery_from_dsa"]) if d.get("recovery_from_dsa") not in (None, "") else dsa_paid
    else:  # NF
        diff_disb = diff_rev = diff_dsa = short_rev = 0.0
        dsa_paid = est_dsa or act_dsa
        est_dsa = dsa_paid
        tds_amt = float(d["tds_amount"]) if d.get("tds_amount") not in (None, "") else round(est_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(est_rev - dsa_paid - tds_amt, 2)
        rec_dsa = 0.0

    return {
        "est_disbursed_amt": est_disb, "actual_disbursed_amt": act_disb, "diff_disbursed_amt": diff_disb,
        "est_billing_pct": est_bill_pct, "actual_billing_pct": act_bill_pct,
        "est_revenue": est_rev, "actual_revenue": act_rev, "diff_revenue": diff_rev,
        "est_dsa_payout": est_dsa, "actual_dsa_payout": act_dsa, "diff_dsa_payout": diff_dsa,
        "short_revenue": short_rev, "tds_pct": tds_pct, "tds_amount": tds_amt,
        "retention_amount": retention, "recovery_from_dsa": rec_dsa,
    }


@app.route("/api/recoveries", methods=["GET"])
@login_required
def list_recoveries(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    rtype = (request.args.get("type") or "").upper()
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    w_clause, params = _in_clause("r.owner_user_id", scope_ids)

    sql = f"""
        SELECT r.*, u.full_name AS owner_name
        FROM recovery_cases r
        LEFT JOIN users u ON r.owner_user_id = u.id
        WHERE r.report_month = ? AND r.recovery_type IN ('SDSR','NF','PBS') {w_clause}
    """
    qparams = [month] + params
    if rtype in VALID_RECOVERY_TYPES:
        sql += " AND r.recovery_type = ?"
        qparams.append(rtype)
    sql += " ORDER BY r.id DESC"
    return jsonify([dict(r) for r in db.execute(sql, qparams).fetchall()])


@app.route("/api/recoveries", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_recovery(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    rtype = (d.get("recovery_type") or "").upper()
    if rtype not in VALID_RECOVERY_TYPES:
        return jsonify({"error": f"Invalid type. Allowed: {VALID_RECOVERY_TYPES}"}), 400
    customer = (d.get("customer_name") or "").strip()
    if not customer:
        return jsonify({"error": "Customer Name is required"}), 400

    settings = get_settings(db)
    calc = _compute_recovery_fields(rtype, d, settings["tds_retention_pct"])
    owner_uid = int(d.get("owner_user_id") or u["id"])
    owner_row = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
    owner_name = owner_row["full_name"] if owner_row else u["full_name"]
    ts = now_str()

    cur = db.execute(
        """
        INSERT INTO recovery_cases (
            recovery_type, report_month, original_month, owner_user_id, manager_name,
            head_manager_name, application_number, loan_type, customer_name, bank_name,
            dsa_name, dsa_code, est_disbursed_amt, actual_disbursed_amt, diff_disbursed_amt,
            est_billing_pct, actual_billing_pct, est_revenue, actual_revenue, diff_revenue,
            est_dsa_payout, actual_dsa_payout, diff_dsa_payout, short_revenue, tds_pct, tds_amount,
            retention_amount, recovery_from_dsa, dn_raised, case_status, remarks,
            is_locked, created_by, created_by_name, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
        """,
        (
            rtype, (d.get("report_month") or "2026-10").strip(), (d.get("original_month") or "").strip(),
            owner_uid, (d.get("manager_name") or owner_name).strip(), (d.get("head_manager_name") or owner_name).strip(),
            (d.get("application_number") or "").strip(), (d.get("loan_type") or "LAP").strip(),
            customer, (d.get("bank_name") or "").strip(), (d.get("dsa_name") or "").strip(), (d.get("dsa_code") or "").strip(),
            calc["est_disbursed_amt"], calc["actual_disbursed_amt"], calc["diff_disbursed_amt"],
            calc["est_billing_pct"], calc["actual_billing_pct"], calc["est_revenue"], calc["actual_revenue"],
            calc["diff_revenue"], calc["est_dsa_payout"], calc["actual_dsa_payout"], calc["diff_dsa_payout"],
            calc["short_revenue"], calc["tds_pct"], calc["tds_amount"], calc["retention_amount"], calc["recovery_from_dsa"],
            (d.get("dn_raised") or "").strip(), (d.get("case_status") or rtype).strip(), (d.get("remarks") or "").strip(),
            u["id"], u["full_name"], ts, ts,
        ),
    )
    new_id = cur.lastrowid
    log_audit(db, "recovery_cases", new_id, "CREATE", u, new_data={"type": rtype, "customer": customer, "retention": calc["retention_amount"]})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM recovery_cases WHERE id=?", (new_id,)).fetchone())), 201


@app.route("/api/recoveries/<int:rec_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_recovery(u, rec_id):
    """Rule #8: Admin / Super Admin can edit and save ANY field on SDSR / NF / PBS."""
    db = get_db()
    existing = db.execute("SELECT * FROM recovery_cases WHERE id=?", (rec_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Record not found"}), 404
    d = request.get_json(silent=True) or {}
    rtype = existing["recovery_type"]
    merged = dict(existing)
    for k, v in d.items():
        if v is not None:
            merged[k] = v
    # Only honor explicit overrides for derived fields; otherwise recalculate from updated inputs
    for derived_k in ("diff_disbursed_amt", "diff_revenue", "diff_dsa_payout", "short_revenue", "tds_amount", "retention_amount", "recovery_from_dsa"):
        if derived_k not in d or d.get(derived_k) in (None, ""):
            merged[derived_k] = None
    settings = get_settings(db)
    calc = _compute_recovery_fields(rtype, merged, settings["tds_retention_pct"])
    owner_uid = int(merged.get("owner_user_id") or existing["owner_user_id"] or u["id"])
    owner_row = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
    owner_name = owner_row["full_name"] if owner_row else existing["head_manager_name"]
    ts = now_str()

    db.execute(
        """
        UPDATE recovery_cases SET
            report_month=?, original_month=?, owner_user_id=?, manager_name=?, head_manager_name=?,
            application_number=?, loan_type=?, customer_name=?, bank_name=?, dsa_name=?, dsa_code=?,
            est_disbursed_amt=?, actual_disbursed_amt=?, diff_disbursed_amt=?,
            est_billing_pct=?, actual_billing_pct=?, est_revenue=?, actual_revenue=?, diff_revenue=?,
            est_dsa_payout=?, actual_dsa_payout=?, diff_dsa_payout=?, short_revenue=?,
            tds_pct=?, tds_amount=?, retention_amount=?, recovery_from_dsa=?,
            dn_raised=?, case_status=?, remarks=?, updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (
            str(merged.get("report_month") or existing["report_month"]).strip(),
            str(merged.get("original_month") or "").strip(),
            owner_uid, owner_name, owner_name,
            str(merged.get("application_number") or "").strip(),
            str(merged.get("loan_type") or "").strip(),
            str(merged.get("customer_name") or existing["customer_name"]).strip(),
            str(merged.get("bank_name") or "").strip(),
            str(merged.get("dsa_name") or "").strip(),
            str(merged.get("dsa_code") or "").strip(),
            calc["est_disbursed_amt"], calc["actual_disbursed_amt"], calc["diff_disbursed_amt"],
            calc["est_billing_pct"], calc["actual_billing_pct"], calc["est_revenue"], calc["actual_revenue"],
            calc["diff_revenue"], calc["est_dsa_payout"], calc["actual_dsa_payout"], calc["diff_dsa_payout"],
            calc["short_revenue"], calc["tds_pct"], calc["tds_amount"], calc["retention_amount"], calc["recovery_from_dsa"],
            str(merged.get("dn_raised") or "").strip(),
            str(merged.get("case_status") or "").strip(),
            str(merged.get("remarks") or "").strip(),
            u["id"], u["full_name"], ts, rec_id,
        ),
    )
    log_audit(db, "recovery_cases", rec_id, "UPDATE", u, old_data={"retention": existing["retention_amount"]}, new_data={"retention": calc["retention_amount"], "tds_pct": calc["tds_pct"]})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM recovery_cases WHERE id=?", (rec_id,)).fetchone()))


@app.route("/api/recoveries/bulk", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def bulk_create_recoveries(u):
    """Admin-only Excel-grid multi-row entry for SDSR / NF / PBS."""
    db = get_db()
    payload = request.get_json(silent=True) or {}
    rtype = (payload.get("recovery_type") or "").upper()
    if rtype not in VALID_RECOVERY_TYPES:
        return jsonify({"error": f"Invalid type. Allowed: {VALID_RECOVERY_TYPES}"}), 400
    rows = payload.get("rows") or []
    if not rows:
        return jsonify({"error": "Please enter at least one row"}), 400

    settings = get_settings(db)
    default_month = (payload.get("report_month") or "2026-10").strip()
    default_owner = int(payload.get("owner_user_id") or u["id"])
    ts = now_str()
    created_ids = []

    for idx, d in enumerate(rows, start=1):
        customer = (d.get("customer_name") or "").strip()
        if not customer:
            return jsonify({"error": f"Row {idx}: Customer Name is required"}), 400
        calc = _compute_recovery_fields(rtype, d, settings["tds_retention_pct"])
        owner_uid = int(d.get("owner_user_id") or default_owner)
        orow = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
        owner_name = orow["full_name"] if orow else u["full_name"]
        cur = db.execute(
            """
            INSERT INTO recovery_cases (
                recovery_type, report_month, original_month, owner_user_id, manager_name,
                head_manager_name, application_number, loan_type, customer_name, bank_name,
                dsa_name, dsa_code, est_disbursed_amt, actual_disbursed_amt, diff_disbursed_amt,
                est_billing_pct, actual_billing_pct, est_revenue, actual_revenue, diff_revenue,
                est_dsa_payout, actual_dsa_payout, diff_dsa_payout, short_revenue, tds_pct, tds_amount,
                retention_amount, recovery_from_dsa, dn_raised, case_status, remarks,
                is_locked, created_by, created_by_name, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
            """,
            (
                rtype, (d.get("report_month") or default_month).strip(), (d.get("original_month") or "").strip(),
                owner_uid, owner_name, owner_name,
                (d.get("application_number") or "").strip(), (d.get("loan_type") or "LAP").strip(),
                customer, (d.get("bank_name") or "").strip(), (d.get("dsa_name") or "").strip(), (d.get("dsa_code") or "").strip(),
                calc["est_disbursed_amt"], calc["actual_disbursed_amt"], calc["diff_disbursed_amt"],
                calc["est_billing_pct"], calc["actual_billing_pct"], calc["est_revenue"], calc["actual_revenue"],
                calc["diff_revenue"], calc["est_dsa_payout"], calc["actual_dsa_payout"], calc["diff_dsa_payout"],
                calc["short_revenue"], calc["tds_pct"], calc["tds_amount"], calc["retention_amount"], calc["recovery_from_dsa"],
                (d.get("dn_raised") or "").strip(), (d.get("case_status") or rtype).strip(), (d.get("remarks") or "").strip(),
                u["id"], u["full_name"], ts, ts,
            ),
        )
        created_ids.append(cur.lastrowid)
        log_audit(db, "recovery_cases", cur.lastrowid, "CREATE", u, new_data={"type": rtype, "customer": customer, "retention": calc["retention_amount"]})

    db.commit()
    return jsonify({"ok": True, "created": len(created_ids), "ids": created_ids}), 201


@app.route("/api/recoveries/bulk-delete", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def bulk_delete_recoveries(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    ids = [int(x) for x in (d.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "No rows selected"}), 400
    deleted = 0
    for rid in ids:
        row = db.execute("SELECT * FROM recovery_cases WHERE id=?", (rid,)).fetchone()
        if row:
            db.execute("DELETE FROM recovery_cases WHERE id=?", (rid,))
            log_audit(db, "recovery_cases", rid, "BULK_DELETE", u, old_data={"type": row["recovery_type"], "customer": row["customer_name"]})
            deleted += 1
    db.commit()
    return jsonify({"ok": True, "deleted": deleted})


@app.route("/api/recoveries/<int:rec_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_recovery(u, rec_id):
    db = get_db()
    existing = db.execute("SELECT * FROM recovery_cases WHERE id=?", (rec_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Record not found"}), 404
    db.execute("DELETE FROM recovery_cases WHERE id=?", (rec_id,))
    log_audit(db, "recovery_cases", rec_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


# ==================== MONTHLY BRANCH EXPENSES ====================

@app.route("/api/expenses", methods=["GET"])
@login_required
def list_expenses(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    w_clause, params = _in_clause("e.owner_user_id", scope_ids)
    rows = db.execute(
        f"""
        SELECT e.*, u.full_name AS owner_name
        FROM expenses e LEFT JOIN users u ON e.owner_user_id = u.id
        WHERE e.report_month=? {w_clause}
        ORDER BY e.category, e.id DESC
        """,
        [month] + params,
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/expenses", methods=["POST"])
@login_required
def create_expense(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    cat = (d.get("category") or "OFFICE").upper()
    if cat not in VALID_EXPENSE_CATS:
        return jsonify({"error": f"Invalid category. Choose from {VALID_EXPENSE_CATS}"}), 400
    amt = float(d.get("amount") or 0)
    if amt <= 0:
        return jsonify({"error": "Amount must be greater than 0"}), 400
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    req_owner = d.get("owner_user_id")
    if req_owner and is_admin:
        owner_uid = int(req_owner)
    elif req_owner and u["role"] != "EMPLOYEE":
        allowed = resolve_scope_user_ids(db, u)
        if allowed is not None and int(req_owner) not in allowed:
            return jsonify({"error": "Cannot allot expense outside your hierarchy"}), 403
        owner_uid = int(req_owner)
    else:
        owner_uid = u["id"]
    orow = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
    mgr_name = orow["full_name"] if orow else u["full_name"]
    ts = now_str()
    cur = db.execute(
        """
        INSERT INTO expenses (report_month, owner_user_id, category, location, party_or_owner, manager_name, description, amount, is_locked, created_by, created_by_name, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,1,?,?,?,?)
        """,
        (
            (d.get("report_month") or "2026-10").strip(), owner_uid, cat,
            (d.get("location") or "").strip(), (d.get("party_or_owner") or "").strip(),
            mgr_name, (d.get("description") or "").strip(), amt,
            u["id"], u["full_name"], ts, ts,
        ),
    )
    log_audit(db, "expenses", cur.lastrowid, "CREATE", u, new_data={"month": d.get("report_month"), "manager": mgr_name, "category": cat, "amount": amt})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM expenses WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/expenses/<int:exp_id>", methods=["PUT"])
@login_required
def update_expense(u, exp_id):
    db = get_db()
    existing = db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Expense not found"}), 404
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    if not is_admin:
        allowed_ids = resolve_scope_user_ids(db, u)
        if existing["owner_user_id"] not in allowed_ids and existing["created_by"] != u["id"]:
            return jsonify({"error": "You can only edit your own or downline expenses"}), 403
    d = request.get_json(silent=True) or {}
    cat = (d.get("category") or existing["category"]).upper()
    if cat not in VALID_EXPENSE_CATS:
        return jsonify({"error": "Invalid category"}), 400
    amt = float(d.get("amount") if d.get("amount") is not None else existing["amount"])
    owner_uid = int(d.get("owner_user_id") or existing["owner_user_id"]) if is_admin else existing["owner_user_id"]
    orow = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
    mgr_name = orow["full_name"] if orow else existing["manager_name"]
    ts = now_str()
    db.execute(
        """
        UPDATE expenses SET report_month=?, owner_user_id=?, category=?, location=?, party_or_owner=?,
               manager_name=?, description=?, amount=?, updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (
            (d.get("report_month") or existing["report_month"]).strip(), owner_uid, cat,
            (d.get("location") if d.get("location") is not None else existing["location"]).strip(),
            (d.get("party_or_owner") if d.get("party_or_owner") is not None else existing["party_or_owner"]).strip(),
            mgr_name,
            (d.get("description") if d.get("description") is not None else existing["description"]).strip(),
            amt, u["id"], u["full_name"], ts, exp_id,
        ),
    )
    log_audit(db, "expenses", exp_id, "UPDATE", u, old_data={"amount": existing["amount"], "category": existing["category"]}, new_data={"amount": amt, "category": cat})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()))


@app.route("/api/expenses/<int:exp_id>", methods=["DELETE"])
@login_required
def delete_expense(u, exp_id):
    db = get_db()
    existing = db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Expense not found"}), 404
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    if not is_admin:
        allowed_ids = resolve_scope_user_ids(db, u)
        if existing["owner_user_id"] not in allowed_ids and existing["created_by"] != u["id"]:
            return jsonify({"error": "You can only delete your own or downline expenses"}), 403
    db.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
    log_audit(db, "expenses", exp_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/expenses/bulk-delete", methods=["POST"])
@login_required
def bulk_delete_expenses(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    ids = [int(x) for x in (d.get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "No expenses selected"}), 400
    is_admin = u["role"] in ("SUPER_ADMIN", "ADMIN")
    allowed_ids = None if is_admin else resolve_scope_user_ids(db, u)
    deleted = 0
    for eid in ids:
        row = db.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
        if not row:
            continue
        if not is_admin and row["owner_user_id"] not in allowed_ids and row["created_by"] != u["id"]:
            continue
        db.execute("DELETE FROM expenses WHERE id=?", (eid,))
        log_audit(db, "expenses", eid, "BULK_DELETE", u, old_data={"category": row["category"], "amount": row["amount"]})
        deleted += 1
    db.commit()
    return jsonify({"ok": True, "deleted": deleted})


# ==================== OLD BALANCE ADJUSTMENTS ====================

@app.route("/api/old-adjustments", methods=["GET"])
@login_required
def list_old_adjustments(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    w_clause, params = _in_clause("oa.owner_user_id", scope_ids)
    rows = db.execute(
        f"""
        SELECT oa.*, u.full_name AS owner_name, u.role AS owner_role
        FROM old_adjustments oa LEFT JOIN users u ON oa.owner_user_id = u.id
        WHERE oa.report_month = ? {w_clause}
        ORDER BY oa.id DESC
        """,
        [month] + params,
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/old-adjustments", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_old_adjustment(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    owner_uid = int(d.get("owner_user_id") or 0)
    amt = float(d.get("amount") or 0)
    if not owner_uid or amt == 0:
        return jsonify({"error": "Manager and non-zero Adjustment Amount are required"}), 400
    orow = db.execute("SELECT full_name FROM users WHERE id=?", (owner_uid,)).fetchone()
    if not orow:
        return jsonify({"error": "Manager not found"}), 404
    ts = now_str()
    cur = db.execute(
        """
        INSERT INTO old_adjustments (report_month, from_month, owner_user_id, manager_name, amount, remarks, created_by, created_by_name, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        (
            (d.get("report_month") or "2026-10").strip(), (d.get("from_month") or "").strip(),
            owner_uid, orow["full_name"], amt, (d.get("remarks") or "").strip(),
            u["id"], u["full_name"], ts, ts,
        ),
    )
    log_audit(db, "old_adjustments", cur.lastrowid, "CREATE", u, new_data={"month": d.get("report_month"), "from_month": d.get("from_month"), "manager": orow["full_name"], "amount": amt})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM old_adjustments WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/old-adjustments/<int:oa_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_old_adjustment(u, oa_id):
    db = get_db()
    existing = db.execute("SELECT * FROM old_adjustments WHERE id=?", (oa_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Old adjustment not found"}), 404
    d = request.get_json(silent=True) or {}
    amt = float(d.get("amount") if d.get("amount") is not None else existing["amount"])
    remarks = (d.get("remarks") if d.get("remarks") is not None else existing["remarks"]).strip()
    from_month = (d.get("from_month") if d.get("from_month") is not None else existing["from_month"]).strip()
    ts = now_str()
    db.execute(
        "UPDATE old_adjustments SET from_month=?, amount=?, remarks=?, updated_by=?, updated_by_name=?, updated_at=? WHERE id=?",
        (from_month, amt, remarks, u["id"], u["full_name"], ts, oa_id),
    )
    log_audit(db, "old_adjustments", oa_id, "UPDATE", u, old_data={"amount": existing["amount"]}, new_data={"amount": amt, "remarks": remarks})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM old_adjustments WHERE id=?", (oa_id,)).fetchone()))


@app.route("/api/old-adjustments/bulk-delete", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def bulk_delete_old_adjustments(u):
    db = get_db()
    ids = [int(x) for x in ((request.get_json(silent=True) or {}).get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "No rows selected"}), 400
    deleted = 0
    for oid in ids:
        row = db.execute("SELECT * FROM old_adjustments WHERE id=?", (oid,)).fetchone()
        if row:
            db.execute("DELETE FROM old_adjustments WHERE id=?", (oid,))
            log_audit(db, "old_adjustments", oid, "BULK_DELETE", u, old_data={"manager": row["manager_name"], "amount": row["amount"]})
            deleted += 1
    db.commit()
    return jsonify({"ok": True, "deleted": deleted})


@app.route("/api/old-adjustments/<int:oa_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_old_adjustment(u, oa_id):
    db = get_db()
    existing = db.execute("SELECT * FROM old_adjustments WHERE id=?", (oa_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Old adjustment not found"}), 404
    db.execute("DELETE FROM old_adjustments WHERE id=?", (oa_id,))
    log_audit(db, "old_adjustments", oa_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


# ==================== EMPLOYEE SALARY & JUSTIFICATION (SALARY x MULTIPLE — RULE #6) ====================

@app.route("/api/salaries", methods=["GET"])
@login_required
def list_salaries(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    return jsonify(get_staff_contribution_breakdown(db, month, scope_ids))


def _compute_incentive_split(d, existing=None):
    """Admin decides Incentive Pool & how much goes to Manager vs Company (by % or exact ₹)."""
    ex = existing or {}
    pool = float(d["incentive_pool"]) if d.get("incentive_pool") not in (None, "") else float(ex.get("incentive_pool") or 0)
    mgr_pct = float(d["incentive_manager_pct"]) if d.get("incentive_manager_pct") not in (None, "") else float(ex.get("incentive_manager_pct") or 0)
    comp_pct = float(d["incentive_company_pct"]) if d.get("incentive_company_pct") not in (None, "") else float(ex.get("incentive_company_pct") or 0)

    if d.get("incentive_manager_amt") not in (None, ""):
        mgr_amt = round(float(d["incentive_manager_amt"]), 2)
    elif pool > 0 and mgr_pct > 0:
        mgr_amt = round(pool * mgr_pct / 100.0, 2)
    else:
        mgr_amt = round(float(ex.get("incentive_manager_amt") or 0), 2) if not d.get("incentive_pool") else 0.0

    if d.get("incentive_company_amt") not in (None, ""):
        comp_amt = round(float(d["incentive_company_amt"]), 2)
    elif pool > 0 and comp_pct > 0:
        comp_amt = round(pool * comp_pct / 100.0, 2)
    elif pool > 0 and mgr_amt > 0:
        comp_amt = round(max(0.0, pool - mgr_amt), 2)
    else:
        comp_amt = round(float(ex.get("incentive_company_amt") or 0), 2) if not d.get("incentive_pool") else 0.0

    if pool == 0 and (mgr_amt > 0 or comp_amt > 0):
        pool = round(mgr_amt + comp_amt, 2)
    if pool > 0 and mgr_pct == 0 and comp_pct == 0 and (mgr_amt > 0 or comp_amt > 0):
        mgr_pct = round((mgr_amt / pool) * 100.0, 2)
        comp_pct = round((comp_amt / pool) * 100.0, 2)

    return round(pool, 2), round(mgr_pct, 2), round(comp_pct, 2), mgr_amt, comp_amt


@app.route("/api/salaries", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_salary_record(u):
    """Flexible Salary Justification (auto Salary*Mult OR manual target) + Admin Manager/Company Incentive Split."""
    db = get_db()
    d = request.get_json(silent=True) or {}
    emp_name = (d.get("employee_name") or "").strip()
    if not emp_name:
        return jsonify({"error": "Employee Name is required"}), 400
    salary_amt = float(d.get("actual_ctc_pm") or 0)
    j_mult = float(d.get("justification_multiple") or 0)
    if salary_amt < 0 or j_mult < 0:
        return jsonify({"error": "Salary and Justification Multiple cannot be negative"}), 400

    # Allow Admin manual target override if explicitly provided; otherwise auto Salary * Multiple
    if d.get("salary_justification_amount") not in (None, ""):
        just_target = round(float(d["salary_justification_amount"]), 2)
    elif j_mult > 0:
        just_target = round(salary_amt * j_mult, 2)
    else:
        just_target = 0.0

    inc_pool, inc_mgr_pct, inc_comp_pct, inc_mgr_amt, inc_comp_amt = _compute_incentive_split(d)

    if just_target > 0 and u["role"] != "SUPER_ADMIN":
        just_status = "PENDING"
        app_by = None
        app_by_name = ""
    else:
        just_status = "APPROVED"
        app_by = u["id"] if just_target > 0 else None
        app_by_name = u["full_name"] if just_target > 0 else ""

    ts = now_str()
    user_id = int(d["user_id"]) if d.get("user_id") not in (None, "") else None
    rep_mo = (d.get("report_month") or "2026-10").strip()
    just_mo = (d.get("salary_justification_month") or rep_mo).strip()
    cur = db.execute(
        """
        INSERT INTO salary_records (
            report_month, user_id, emp_code, employee_name, designation, location,
            actual_ctc_pm, net_salary, justification_multiple, salary_justification_amount,
            salary_justification_month, justification_approval_status, justification_approved_by,
            justification_approved_by_name, justification_remarks, paid_days,
            incentive_pool, incentive_manager_pct, incentive_company_pct, incentive_manager_amt, incentive_company_amt,
            created_by, created_by_name, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            rep_mo, user_id, (d.get("emp_code") or "").strip(), emp_name,
            (d.get("designation") or "").strip(), (d.get("location") or "").strip(),
            salary_amt, float(d.get("net_salary") or salary_amt), j_mult, just_target, just_mo,
            just_status, app_by, app_by_name, (d.get("justification_remarks") or "").strip(),
            float(d.get("paid_days") or 30),
            inc_pool, inc_mgr_pct, inc_comp_pct, inc_mgr_amt, inc_comp_amt,
            u["id"], u["full_name"], ts, ts,
        ),
    )
    log_audit(db, "salary_records", cur.lastrowid, "CREATE", u, new_data={
        "employee_name": emp_name, "salary": salary_amt, "multiple": j_mult,
        "required_target": just_target, "incentive_pool": inc_pool,
        "mgr_share": inc_mgr_amt, "comp_share": inc_comp_amt, "approval_status": just_status
    })
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM salary_records WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/salaries/<int:sal_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_salary_record(u, sal_id):
    db = get_db()
    existing = db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Salary record not found"}), 404
    d = request.get_json(silent=True) or {}

    new_mo = (d.get("report_month") or existing["report_month"]).strip()
    new_code = (d["emp_code"] if d.get("emp_code") is not None else existing["emp_code"]).strip()
    new_name = (d.get("employee_name") or existing["employee_name"]).strip()
    new_desig = (d["designation"] if d.get("designation") is not None else existing["designation"]).strip()
    new_loc = (d["location"] if d.get("location") is not None else existing["location"]).strip()
    new_uid = int(d["user_id"]) if d.get("user_id") not in (None, "") else existing["user_id"]
    new_sal = float(d["actual_ctc_pm"]) if d.get("actual_ctc_pm") not in (None, "") else existing["actual_ctc_pm"]
    new_mult = float(d["justification_multiple"]) if d.get("justification_multiple") not in (None, "") else existing["justification_multiple"]

    if d.get("salary_justification_amount") not in (None, ""):
        new_just_target = round(float(d["salary_justification_amount"]), 2)
    elif new_mult > 0:
        new_just_target = round(new_sal * new_mult, 2)
    else:
        new_just_target = 0.0

    new_just_mo = (d["salary_justification_month"] if d.get("salary_justification_month") not in (None, "") else (existing["salary_justification_month"] or new_mo)).strip()
    new_rem = (d["justification_remarks"] if d.get("justification_remarks") is not None else existing["justification_remarks"]).strip()
    new_days = float(d["paid_days"]) if d.get("paid_days") not in (None, "") else existing["paid_days"]

    inc_pool, inc_mgr_pct, inc_comp_pct, inc_mgr_amt, inc_comp_amt = _compute_incentive_split(d, dict(existing))

    just_status = existing["justification_approval_status"]
    app_by = existing["justification_approved_by"]
    app_by_name = existing["justification_approved_by_name"]

    if new_mult != existing["justification_multiple"] or new_just_target != existing["salary_justification_amount"] or new_just_mo != (existing["salary_justification_month"] or existing["report_month"]):
        if new_just_target > 0 and u["role"] != "SUPER_ADMIN":
            just_status = "PENDING"
            app_by = None
            app_by_name = ""
        else:
            just_status = "APPROVED"
            app_by = u["id"] if new_just_target > 0 else None
            app_by_name = u["full_name"] if new_just_target > 0 else ""

    ts = now_str()
    db.execute(
        """
        UPDATE salary_records SET
            report_month=?, emp_code=?, employee_name=?, designation=?, location=?, user_id=?,
            actual_ctc_pm=?, paid_days=?, justification_multiple=?, salary_justification_amount=?,
            salary_justification_month=?, justification_approval_status=?, justification_approved_by=?,
            justification_approved_by_name=?, justification_remarks=?,
            incentive_pool=?, incentive_manager_pct=?, incentive_company_pct=?, incentive_manager_amt=?, incentive_company_amt=?,
            updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (new_mo, new_code, new_name, new_desig, new_loc, new_uid, new_sal, new_days, new_mult, new_just_target, new_just_mo,
         just_status, app_by, app_by_name, new_rem,
         inc_pool, inc_mgr_pct, inc_comp_pct, inc_mgr_amt, inc_comp_amt,
         u["id"], u["full_name"], ts, sal_id),
    )
    log_audit(
        db, "salary_records", sal_id, "UPDATE_SALARY_JUSTIFICATION", u,
        old_data={"salary": existing["actual_ctc_pm"], "multiple": existing["justification_multiple"], "target": existing["salary_justification_amount"], "mgr_inc": existing["incentive_manager_amt"], "comp_inc": existing["incentive_company_amt"]},
        new_data={"salary": new_sal, "multiple": new_mult, "target": new_just_target, "mgr_inc": inc_mgr_amt, "comp_inc": inc_comp_amt, "approval_status": just_status},
        reason=new_rem,
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()))


@app.route("/api/salaries/<int:sal_id>/approve-justification", methods=["POST"])
@roles_required("SUPER_ADMIN")
def approve_salary_justification(u, sal_id):
    db = get_db()
    existing = db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Salary record not found"}), 404
    d = request.get_json(silent=True) or {}
    action = (d.get("action") or "").upper()
    if action not in ("APPROVE", "REJECT"):
        return jsonify({"error": "Action must be APPROVE or REJECT"}), 400
    new_status = "APPROVED" if action == "APPROVE" else "REJECTED"
    remarks = (d.get("remarks") or existing["justification_remarks"] or "").strip()
    ts = now_str()
    db.execute(
        """
        UPDATE salary_records SET
            justification_approval_status=?, justification_approved_by=?, justification_approved_by_name=?,
            justification_remarks=?, updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (new_status, u["id"], u["full_name"], remarks, u["id"], u["full_name"], ts, sal_id),
    )
    log_audit(db, "salary_records", sal_id, f"JUSTIFICATION_{new_status}", u,
              old_data={"status": existing["justification_approval_status"]},
              new_data={"status": new_status, "multiple": existing["justification_multiple"], "target": existing["salary_justification_amount"]},
              reason=remarks)
    db.commit()
    return jsonify({"ok": True, "justification_approval_status": new_status})


@app.route("/api/salaries/copy-month", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def copy_salaries_to_month(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    src_month = (d.get("from_month") or "2026-10").strip()
    dst_month = (d.get("to_month") or "").strip()
    if not dst_month or dst_month == src_month:
        return jsonify({"error": "Valid target month (different from source month) is required"}), 400
    already = db.execute("SELECT COUNT(*) FROM salary_records WHERE report_month=?", (dst_month,)).fetchone()[0]
    if already > 0:
        return jsonify({"error": f"Salary records already exist for {dst_month} ({already} rows)"}), 409
    src_rows = db.execute("SELECT * FROM salary_records WHERE report_month=?", (src_month,)).fetchall()
    ts = now_str()
    for r in src_rows:
        db.execute(
            """
            INSERT INTO salary_records (
                report_month, user_id, team_tag, emp_code, employee_name, designation, location, state,
                bank_name, pan_no, master_ctc_pa, gross_pm, total_earnings, total_deductions, net_salary,
                actual_ctc_pm, justification_multiple, salary_justification_amount, salary_justification_month,
                justification_approval_status, paid_days, created_by, created_by_name, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,30,?,?,?,?)
            """,
            (
                dst_month, r["user_id"], r["team_tag"], r["emp_code"], r["employee_name"], r["designation"],
                r["location"], r["state"], r["bank_name"], r["pan_no"], r["master_ctc_pa"], r["gross_pm"],
                r["total_earnings"], r["total_deductions"], r["net_salary"], r["actual_ctc_pm"],
                r["justification_multiple"], r["salary_justification_amount"], dst_month, "APPROVED",
                u["id"], u["full_name"], ts, ts,
            ),
        )
    log_audit(db, "salary_records", 0, "COPY_MONTH", u, new_data={"from": src_month, "to": dst_month, "count": len(src_rows)})
    db.commit()
    return jsonify({"ok": True, "copied": len(src_rows)})


@app.route("/api/salaries/bulk-delete", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def bulk_delete_salaries(u):
    db = get_db()
    ids = [int(x) for x in ((request.get_json(silent=True) or {}).get("ids") or []) if str(x).isdigit()]
    if not ids:
        return jsonify({"error": "No salary rows selected"}), 400
    deleted = 0
    for sid in ids:
        row = db.execute("SELECT * FROM salary_records WHERE id=?", (sid,)).fetchone()
        if row:
            db.execute("DELETE FROM salary_records WHERE id=?", (sid,))
            log_audit(db, "salary_records", sid, "BULK_DELETE", u, old_data={"employee": row["employee_name"]})
            deleted += 1
    db.commit()
    return jsonify({"ok": True, "deleted": deleted})


@app.route("/api/salaries/<int:sal_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_salary_record(u, sal_id):
    db = get_db()
    existing = db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Salary record not found"}), 404
    db.execute("DELETE FROM salary_records WHERE id=?", (sal_id,))
    log_audit(db, "salary_records", sal_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


# ==================== PROFILES (CREATE, FULL EDIT #8, APPROVE) ====================

@app.route("/api/profiles", methods=["GET"])
@roles_required("SUPER_ADMIN", "ADMIN")
def list_profiles(u):
    db = get_db()
    rows = db.execute(
        """
        SELECT u.*, p.full_name AS parent_name, a.full_name AS approved_by_name
        FROM users u
        LEFT JOIN users p ON u.parent_id = p.id
        LEFT JOIN users a ON u.approved_by = a.id
        ORDER BY CASE u.approval_status WHEN 'PENDING' THEN 0 WHEN 'APPROVED' THEN 1 ELSE 2 END,
                 CASE u.role
                     WHEN 'SUPER_ADMIN' THEN 1 WHEN 'ADMIN' THEN 2 WHEN 'SR_VERTICAL_HEAD' THEN 3
                     WHEN 'VERTICAL_HEAD' THEN 4 WHEN 'SOUTH_VERTICAL_HEAD' THEN 5
                     WHEN 'HEAD_PNL_MANAGER' THEN 6 WHEN 'PNL_MANAGER' THEN 7 ELSE 8 END,
                 u.full_name
        """
    ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item.pop("password_hash", None)
        item["role_label"] = ROLE_LABELS.get(r["role"], r["role"])
        out.append(item)
    return jsonify(out)


@app.route("/api/profiles", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_profile(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    username = (d.get("username") or "").strip().lower()
    password = (d.get("password") or "123456").strip()
    full_name = (d.get("full_name") or "").strip()
    role = (d.get("role") or "PNL_MANAGER").strip().upper()
    if not username or not full_name:
        return jsonify({"error": "Username and Full Name are required"}), 400
    valid_roles = ("ADMIN", "SR_VERTICAL_HEAD", "VERTICAL_HEAD", "SOUTH_VERTICAL_HEAD", "HEAD_PNL_MANAGER", "PNL_MANAGER", "EMPLOYEE")
    if role not in valid_roles:
        return jsonify({"error": f"Invalid role. Allowed: {valid_roles}"}), 400
    if role == "ADMIN" and u["role"] != "SUPER_ADMIN":
        return jsonify({"error": "Only Super Admin can create an Admin"}), 403
    if db.execute("SELECT 1 FROM users WHERE LOWER(username)=?", (username,)).fetchone():
        return jsonify({"error": f"Username '{username}' already exists"}), 409

    approval_status = "APPROVED" if u["role"] == "SUPER_ADMIN" else "PENDING"
    approved_by = u["id"] if u["role"] == "SUPER_ADMIN" else None
    parent_id = int(d["parent_id"]) if d.get("parent_id") not in (None, "") else None
    ts = now_str()
    cur = db.execute(
        """
        INSERT INTO users (
            username, password_hash, full_name, emp_code, designation, role,
            parent_id, location, branch_name, monthly_ctc, target_multiple,
            approval_status, created_by, created_by_name, approved_by, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            username, generate_password_hash(password), full_name,
            (d.get("emp_code") or "").strip(),
            (d.get("designation") or ROLE_LABELS.get(role, role)).strip(),
            role, parent_id, (d.get("location") or "").strip(),
            (d.get("branch_name") or "").strip(), float(d.get("monthly_ctc") or 0),
            float(d.get("target_multiple") or 0), approval_status,
            u["id"], u["full_name"], approved_by, ts, ts,
        ),
    )
    log_audit(db, "users", cur.lastrowid, "CREATE_PROFILE", u, new_data={"username": username, "role": role, "approval_status": approval_status})
    db.commit()
    msg = "Profile created & sent to Super Admin for approval." if approval_status == "PENDING" else "Profile created & approved."
    return jsonify({"id": cur.lastrowid, "approval_status": approval_status, "message": msg}), 201


@app.route("/api/profiles/<int:profile_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_profile(u, profile_id):
    """Rule #8: Client/Admin can edit and save any user profile."""
    db = get_db()
    existing = db.execute("SELECT * FROM users WHERE id=?", (profile_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Profile not found"}), 404
    if existing["role"] == "SUPER_ADMIN" and u["role"] != "SUPER_ADMIN":
        return jsonify({"error": "Only Super Admin can edit Super Admin profile"}), 403
    d = request.get_json(silent=True) or {}
    full_name = (d.get("full_name") or existing["full_name"]).strip()
    role = (d.get("role") or existing["role"]).strip().upper()
    parent_id = int(d["parent_id"]) if d.get("parent_id") not in (None, "") else existing["parent_id"]
    if parent_id == profile_id:
        parent_id = None
    emp_code = (d["emp_code"] if d.get("emp_code") is not None else existing["emp_code"]).strip()
    desig = (d["designation"] if d.get("designation") is not None else existing["designation"]).strip()
    branch = (d["branch_name"] if d.get("branch_name") is not None else existing["branch_name"]).strip()
    loc = (d["location"] if d.get("location") is not None else existing["location"]).strip()
    ctc = float(d["monthly_ctc"]) if d.get("monthly_ctc") not in (None, "") else existing["monthly_ctc"]
    is_active = int(d["is_active"]) if d.get("is_active") is not None else existing["is_active"]
    ts = now_str()

    db.execute(
        """
        UPDATE users SET full_name=?, role=?, parent_id=?, emp_code=?, designation=?,
               branch_name=?, location=?, monthly_ctc=?, is_active=?,
               updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (full_name, role, parent_id, emp_code, desig, branch, loc, ctc, is_active, u["id"], u["full_name"], ts, profile_id),
    )
    if d.get("password") and str(d["password"]).strip():
        db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(str(d["password"]).strip()), profile_id))
    log_audit(db, "users", profile_id, "UPDATE_PROFILE", u, old_data={"full_name": existing["full_name"], "role": existing["role"]}, new_data={"full_name": full_name, "role": role, "branch": branch})
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/profiles/<int:profile_id>/approve", methods=["POST"])
@roles_required("SUPER_ADMIN")
def approve_profile(u, profile_id):
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (profile_id,)).fetchone()
    if not target:
        return jsonify({"error": "Profile not found"}), 404
    d = request.get_json(silent=True) or {}
    action = (d.get("action") or "").upper()
    if action not in ("APPROVE", "REJECT"):
        return jsonify({"error": "Action must be APPROVE or REJECT"}), 400
    new_status = "APPROVED" if action == "APPROVE" else "REJECTED"
    remarks = (d.get("remarks") or "").strip()
    ts = now_str()
    db.execute(
        "UPDATE users SET approval_status=?, approved_by=?, approval_remarks=?, updated_by=?, updated_by_name=?, updated_at=? WHERE id=?",
        (new_status, u["id"], remarks, u["id"], u["full_name"], ts, profile_id),
    )
    log_audit(db, "users", profile_id, f"PROFILE_{new_status}", u, old_data={"approval_status": target["approval_status"]}, new_data={"approval_status": new_status}, reason=remarks)
    db.commit()
    return jsonify({"ok": True, "approval_status": new_status})


# ==================== MASTER DATA: BANKS & DSAs (FULL EDIT & DELETE #8) ====================

@app.route("/api/masters/banks", methods=["GET"])
@login_required
def list_banks(u):
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    if q:
        rows = db.execute("SELECT * FROM banks WHERE LOWER(bank_name) LIKE ? OR LOWER(bank_code) LIKE ? ORDER BY bank_name", (f"%{q}%", f"%{q}%")).fetchall()
    else:
        rows = db.execute("SELECT * FROM banks ORDER BY bank_name").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/masters/banks", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_bank(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    bank_name = (d.get("bank_name") or "").strip()
    bank_code = (d.get("bank_code") or "").strip().upper()
    billing_status = (d.get("billing_status") or "CENTRALIZE").strip().upper()
    if not bank_name or not bank_code:
        return jsonify({"error": "Bank Name and Bank Code are required"}), 400
    if db.execute("SELECT 1 FROM banks WHERE LOWER(bank_name)=LOWER(?)", (bank_name,)).fetchone():
        return jsonify({"error": "Bank already exists"}), 409
    ts = now_str()
    cur = db.execute(
        "INSERT INTO banks (bank_name, bank_code, billing_status, created_by, created_by_name, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (bank_name, bank_code, billing_status, u["id"], u["full_name"], ts, ts),
    )
    log_audit(db, "banks", cur.lastrowid, "CREATE", u, new_data={"bank_name": bank_name, "bank_code": bank_code})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM banks WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/masters/banks/<int:bank_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_bank(u, bank_id):
    db = get_db()
    existing = db.execute("SELECT * FROM banks WHERE id=?", (bank_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Bank not found"}), 404
    d = request.get_json(silent=True) or {}
    bname = (d.get("bank_name") or existing["bank_name"]).strip()
    bcode = (d.get("bank_code") or existing["bank_code"]).strip().upper()
    bstat = (d.get("billing_status") or existing["billing_status"]).strip().upper()
    ts = now_str()
    db.execute("UPDATE banks SET bank_name=?, bank_code=?, billing_status=?, updated_by=?, updated_by_name=?, updated_at=? WHERE id=?",
               (bname, bcode, bstat, u["id"], u["full_name"], ts, bank_id))
    log_audit(db, "banks", bank_id, "UPDATE", u, old_data=dict(existing), new_data={"bank_name": bname, "bank_code": bcode, "billing_status": bstat})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM banks WHERE id=?", (bank_id,)).fetchone()))


@app.route("/api/masters/banks/<int:bank_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_bank(u, bank_id):
    db = get_db()
    existing = db.execute("SELECT * FROM banks WHERE id=?", (bank_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Bank not found"}), 404
    db.execute("DELETE FROM banks WHERE id=?", (bank_id,))
    log_audit(db, "banks", bank_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/masters/products", methods=["GET"])
@login_required
def list_products(u):
    db = get_db()
    return jsonify([dict(r) for r in db.execute("SELECT * FROM products ORDER BY product_code").fetchall()])


@app.route("/api/masters/dsas", methods=["GET"])
@login_required
def list_dsas(u):
    db = get_db()
    q = (request.args.get("q") or "").strip().lower()
    limit = min(int(request.args.get("limit") or 1000), 2000)
    if q:
        like = f"%{q}%"
        rows = db.execute("SELECT * FROM dsas WHERE LOWER(dsa_name) LIKE ? OR LOWER(dsa_code) LIKE ? OR LOWER(pan_no) LIKE ? ORDER BY dsa_name LIMIT ?", (like, like, like, limit)).fetchall()
    else:
        rows = db.execute("SELECT * FROM dsas ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/masters/dsas", methods=["POST"])
@login_required
def create_dsa(u):
    db = get_db()
    d = request.get_json(silent=True) or {}
    dsa_name = (d.get("dsa_name") or "").strip()
    dsa_code = (d.get("dsa_code") or "").strip().upper()
    pan_no = (d.get("pan_no") or "").strip().upper()
    def_bill = float(d.get("default_billing_pct") or 0)
    def_payout = float(d.get("default_dsa_payout_pct") or 0)
    if not dsa_name or not dsa_code:
        return jsonify({"error": "DSA Name and DSA Code are required"}), 400
    ts = now_str()
    cur = db.execute(
        "INSERT INTO dsas (dsa_name, pan_no, dsa_code, default_billing_pct, default_dsa_payout_pct, created_by, created_by_name, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (dsa_name, pan_no, dsa_code, def_bill, def_payout, u["id"], u["full_name"], ts, ts),
    )
    log_audit(db, "dsas", cur.lastrowid, "CREATE", u, new_data={"dsa_name": dsa_name, "dsa_code": dsa_code})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM dsas WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/masters/dsas/<int:dsa_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_dsa(u, dsa_id):
    db = get_db()
    existing = db.execute("SELECT * FROM dsas WHERE id=?", (dsa_id,)).fetchone()
    if not existing:
        return jsonify({"error": "DSA not found"}), 404
    d = request.get_json(silent=True) or {}
    dname = (d.get("dsa_name") or existing["dsa_name"]).strip()
    dcode = (d.get("dsa_code") or existing["dsa_code"]).strip().upper()
    pan = (d["pan_no"] if d.get("pan_no") is not None else existing["pan_no"]).strip().upper()
    dbill = float(d["default_billing_pct"]) if d.get("default_billing_pct") not in (None, "") else existing["default_billing_pct"]
    dpay = float(d["default_dsa_payout_pct"]) if d.get("default_dsa_payout_pct") not in (None, "") else existing["default_dsa_payout_pct"]
    ts = now_str()
    db.execute(
        "UPDATE dsas SET dsa_name=?, dsa_code=?, pan_no=?, default_billing_pct=?, default_dsa_payout_pct=?, updated_by=?, updated_by_name=?, updated_at=? WHERE id=?",
        (dname, dcode, pan, dbill, dpay, u["id"], u["full_name"], ts, dsa_id),
    )
    log_audit(db, "dsas", dsa_id, "UPDATE", u, old_data=dict(existing), new_data={"dsa_name": dname, "dsa_code": dcode})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM dsas WHERE id=?", (dsa_id,)).fetchone()))


@app.route("/api/masters/dsas/<int:dsa_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_dsa(u, dsa_id):
    db = get_db()
    existing = db.execute("SELECT * FROM dsas WHERE id=?", (dsa_id,)).fetchone()
    if not existing:
        return jsonify({"error": "DSA not found"}), 404
    db.execute("DELETE FROM dsas WHERE id=?", (dsa_id,))
    log_audit(db, "dsas", dsa_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


# ==================== SETTINGS, AUDIT LOGS, UPDATES & EXCEL EXPORT ====================

@app.route("/api/settings", methods=["GET", "PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def api_settings(u):
    db = get_db()
    if request.method == "GET":
        return jsonify(get_settings(db))
    d = request.get_json(silent=True) or {}
    for key in ("company_profit_pct", "tds_retention_pct", "include_salary_incentive"):
        if key in d:
            val = float(d[key])
            db.execute("INSERT INTO pnl_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(val)))
            if key == "company_profit_pct":
                db.execute("INSERT INTO pnl_settings (key, value) VALUES ('manager_payout_pct', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(round(100.0 - val, 2)),))
    log_audit(db, "pnl_settings", 0, "UPDATE", u, new_data=d)
    db.commit()
    return jsonify(get_settings(db))


@app.route("/api/audit-logs", methods=["GET"])
@roles_required("SUPER_ADMIN", "ADMIN")
def list_audit_logs(u):
    db = get_db()
    return jsonify([dict(r) for r in db.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()])


@app.route("/api/updates/check", methods=["GET"])
@login_required
def api_updates_check(u):
    return jsonify(check_for_updates())


@app.route("/api/updates/install", methods=["POST"])
@login_required
def api_updates_install(u):
    res = start_update_install()
    return jsonify(res), (200 if res.get("ok") else 400)


@app.route("/api/updates/status", methods=["GET"])
@login_required
def api_updates_status(u):
    return jsonify(UPDATE_STATE)


@app.route("/api/export/excel", methods=["GET"])
@login_required
def export_excel(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    buf = export_month_workbook(db, month, scope_ids)
    return send_file(buf, as_attachment=True, download_name=f"PNL_{month}_{u['username']}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


if __name__ == "__main__":
    init_db()
    try:
        seed_database(force=False)
    except Exception as ex:
        print("Seed check warning:", ex)
    port = int(os.environ.get("PORT", "5055"))
    print(f"Starting P&L Manager on http://0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=False)
