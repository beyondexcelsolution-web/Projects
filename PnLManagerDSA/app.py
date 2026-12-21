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
app.teardown_appcontext(close_db)

MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# Req #13: Employees & P&L Managers can edit Loan Amount + Billing %, DSA Name, DSA Code, DSA Payout %
LIMITED_EDIT_FIELDS = {"disbursal_amount", "bank_payout_pct", "dsa_name", "dsa_code", "dsa_payout_pct"}
VALID_RECOVERY_TYPES = ("ADJUSTMENT", "SDSR", "PBS", "NF", "CLASH")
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
            "can_manage_settings": is_admin,
            "can_add_expense": True,                    # Employees, P&L Managers & Admins can add monthly expenses
            "can_manage_expenses": is_admin,            # Admin can edit/delete & allot expenses across all managers
            "can_manage_salary": is_admin,              # Req #1 & #5: Admin enters employee salary & justification
            "can_approve_justification": is_super,      # Req #1: Super Admin approval mandatory
            "can_manage_recoveries": is_admin,          # Req #14: Only Admin enters SDSR/PBS/NF/Clash/Adj
            "can_manage_old_adjustments": is_admin,     # Req #10: Only Admin enters Old Adjustments
            "can_update_dsa_payment": is_admin,         # Req #9: Admin updates Paid/UTR/Date/Paid Amt
            "can_view_reports": True,                   # Everyone can view Month-wise P&L; managers/admins see Manager-wise too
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
    return render_template("index.html")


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


# ==================== DASHBOARD & MANAGER/MONTH REPORTS ====================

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

    # Direct downline / manager rollup cards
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

    return jsonify({
        "pnl": pnl,
        "products": products,
        "team_rollups": team_rollups,
        "month_wise": get_month_wise_report(db, scope_ids),
        "pending_approvals": get_pending_counts(db),
    })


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


# ==================== P&L CASES (LOAN MONTH, 5-COL EDIT, DSA PAYMENT) ====================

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
    # Req #12: Explicit Loan Case Month selection (YYYY-MM)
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
        "disbursal_amount": disb_amt, "total_billing": total_billing, "dsa_amount": dsa_amount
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

    if not is_admin:
        # Req #13: Employees/P&L Managers can edit Loan Amount + Billing %, DSA Name, DSA Code, DSA Payout %
        forbidden_changed = []
        for field in all_editable_by_admin:
            if field in LIMITED_EDIT_FIELDS:
                continue
            if field in d:
                if str(existing[field] or "").strip() != str(d[field] or "").strip():
                    forbidden_changed.append(field)
        if forbidden_changed:
            return jsonify({
                "error": "Locked data cannot be edited. Only Admin / Super Admin can change locked fields. You may only edit Loan Amount, Billing %, DSA Name, DSA Code, and DSA Payout %.",
                "locked_fields": forbidden_changed,
            }), 403

    updated = dict(existing)
    fields_to_apply = all_editable_by_admin if is_admin else list(LIMITED_EDIT_FIELDS)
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
    """Req #9: Admin updates DSA Payment Status (Paid), UTR Number, Payment Date, Paid Amount."""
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
        old_data={"payment_status": existing["payment_status"], "utr_number": existing["utr_number"], "paid_amount": existing["paid_amount"]},
        new_data={"payment_status": pay_status, "utr_number": utr, "payment_date": pay_date, "paid_amount": paid_amt},
        reason=f"DSA Payment marked {pay_status}",
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()))


@app.route("/api/cases/<int:case_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_case(u, case_id):
    db = get_db()
    existing = db.execute("SELECT * FROM pnl_cases WHERE id=?", (case_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Case not found"}), 404
    db.execute("DELETE FROM pnl_cases WHERE id=?", (case_id,))
    log_audit(db, "pnl_cases", case_id, "DELETE", u, old_data=dict(existing), reason="Deleted by Admin")
    db.commit()
    return jsonify({"ok": True})


# ==================== 5 SEPARATE ADJUSTMENTS / RECOVERIES (REQ #14 & #15) ====================
# Only ADMIN / SUPER_ADMIN can create/edit/delete; P&L Managers & Employees can VIEW!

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
        WHERE r.report_month = ? {w_clause}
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
    """Req #14 & #15: Only Admin (and Super Admin) can enter ADJUSTMENT, SDSR, PBS, NF, CLASH."""
    db = get_db()
    d = request.get_json(silent=True) or {}
    rtype = (d.get("recovery_type") or "").upper()
    if rtype not in VALID_RECOVERY_TYPES:
        return jsonify({"error": f"Invalid recovery_type. Must be one of {VALID_RECOVERY_TYPES}"}), 400
    customer = (d.get("customer_name") or "").strip()
    if not customer:
        return jsonify({"error": "Customer Name is required"}), 400

    settings = get_settings(db)
    tds_pct = float(d.get("tds_pct") or settings["tds_retention_pct"])
    est_disb = float(d.get("est_disbursed_amt") or 0)
    act_disb = float(d.get("actual_disbursed_amt") or 0)
    est_rev = float(d.get("est_revenue") or 0)
    act_rev = float(d.get("actual_revenue") or 0)
    est_dsa = float(d.get("est_dsa_payout") or 0)
    act_dsa = float(d.get("actual_dsa_payout") or 0)

    if rtype == "SDSR":
        diff_disb = round(act_disb - est_disb, 2)
        diff_rev = round(act_rev - est_rev, 2)
        diff_dsa = round(act_dsa - est_dsa, 2)
        short_rev = abs(diff_rev - diff_dsa)
        tds_amt = round(short_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(max(0.0, short_rev - tds_amt), 2)
        rec_dsa = 0.0
    elif rtype == "PBS":
        diff_disb = diff_rev = diff_dsa = 0.0
        dsa_paid = act_dsa or est_dsa
        tds_amt = round(est_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(max(0.0, est_rev - tds_amt - dsa_paid), 2)
        rec_dsa = float(d.get("recovery_from_dsa") or dsa_paid)
    else:  # ADJUSTMENT, NF, CLASH
        diff_disb = diff_rev = diff_dsa = 0.0
        dsa_paid = est_dsa or act_dsa
        tds_amt = round(est_rev * tds_pct / 100.0, 2)
        retention = float(d["retention_amount"]) if d.get("retention_amount") not in (None, "") else round(max(0.0, est_rev - tds_amt - dsa_paid), 2)
        rec_dsa = float(d.get("recovery_from_dsa") or 0.0)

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
            est_dsa_payout, actual_dsa_payout, diff_dsa_payout, tds_pct, tds_amount,
            retention_amount, recovery_from_dsa, dn_adjustment_amount, case_status, remarks,
            is_locked, created_by, created_by_name, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)
        """,
        (
            rtype, (d.get("report_month") or "2026-10").strip(), (d.get("original_month") or "").strip(),
            owner_uid, (d.get("manager_name") or owner_name).strip(), (d.get("head_manager_name") or owner_name).strip(),
            (d.get("application_number") or "").strip(), (d.get("loan_type") or "LAP").strip(),
            customer, (d.get("bank_name") or "").strip(), (d.get("dsa_name") or "").strip(), (d.get("dsa_code") or "").strip(),
            est_disb, act_disb, diff_disb, float(d.get("est_billing_pct") or 0), float(d.get("actual_billing_pct") or 0),
            est_rev, act_rev, diff_rev, est_dsa, act_dsa, diff_dsa,
            tds_pct, tds_amt, retention, rec_dsa, float(d.get("dn_adjustment_amount") or 0),
            (d.get("case_status") or rtype).strip(), (d.get("remarks") or "").strip(),
            u["id"], u["full_name"], ts, ts,
        ),
    )
    new_id = cur.lastrowid
    log_audit(db, "recovery_cases", new_id, "CREATE", u, new_data={"type": rtype, "customer": customer, "owner": owner_name, "retention": retention})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM recovery_cases WHERE id=?", (new_id,)).fetchone())), 201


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


# ==================== MONTHLY BRANCH EXPENSES (REQ #2 — ADMIN ALLOTS PER MANAGER) ====================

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
        FROM expenses e
        LEFT JOIN users u ON e.owner_user_id = u.id
        WHERE e.report_month=? {w_clause}
        ORDER BY e.category, e.id DESC
        """,
        [month] + params,
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/expenses", methods=["POST"])
@login_required
def create_expense(u):
    """Employees, P&L Managers & Admins can add monthly expenses (Rent, Office, Travel, Rent Advance, Other) with Month & Manager allotment."""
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
@roles_required("SUPER_ADMIN", "ADMIN")
def update_expense(u, exp_id):
    db = get_db()
    existing = db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Expense not found"}), 404
    d = request.get_json(silent=True) or {}
    cat = (d.get("category") or existing["category"]).upper()
    if cat not in VALID_EXPENSE_CATS:
        return jsonify({"error": "Invalid category"}), 400
    amt = float(d.get("amount") if d.get("amount") is not None else existing["amount"])
    owner_uid = int(d.get("owner_user_id") or existing["owner_user_id"])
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
    log_audit(db, "expenses", exp_id, "UPDATE", u, old_data={"amount": existing["amount"], "category": existing["category"]}, new_data={"amount": amt, "category": cat, "manager": mgr_name})
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()))


@app.route("/api/expenses/<int:exp_id>", methods=["DELETE"])
@roles_required("SUPER_ADMIN", "ADMIN")
def delete_expense(u, exp_id):
    db = get_db()
    existing = db.execute("SELECT * FROM expenses WHERE id=?", (exp_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Expense not found"}), 404
    db.execute("DELETE FROM expenses WHERE id=?", (exp_id,))
    log_audit(db, "expenses", exp_id, "DELETE", u, old_data=dict(existing))
    db.commit()
    return jsonify({"ok": True})


# ==================== OLD ADJUSTMENTS (REQ #10 — ADMIN ONLY CARRY FORWARD) ====================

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
        FROM old_adjustments oa
        LEFT JOIN users u ON oa.owner_user_id = u.id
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
            (d.get("report_month") or "2026-10").strip(),
            (d.get("from_month") or "").strip(),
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


# ==================== EMPLOYEE SALARY & SALARY JUSTIFICATION APPROVAL (REQ #1, #3, #4, #5) ====================

@app.route("/api/salaries", methods=["GET"])
@login_required
def list_salaries(u):
    db = get_db()
    month = request.args.get("month", "2026-10")
    view_uid = request.args.get("view_user_id", type=int)
    scope_ids = resolve_scope_user_ids(db, u, view_uid)
    s_clause, params = _in_clause("s.user_id", scope_ids)
    rows = db.execute(
        f"""
        SELECT s.*, u.full_name AS manager_or_owner_name
        FROM salary_records s
        LEFT JOIN users u ON s.user_id = u.id
        WHERE s.report_month=? {s_clause}
        ORDER BY CASE s.justification_approval_status WHEN 'PENDING' THEN 0 ELSE 1 END, s.actual_ctc_pm DESC
        """,
        [month] + params,
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/salaries", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def create_salary_record(u):
    """Req #1 & #5: Admin enters Employee Salary & Salary Justification (Super Admin approval mandatory for Justification!)."""
    db = get_db()
    d = request.get_json(silent=True) or {}
    emp_name = (d.get("employee_name") or "").strip()
    if not emp_name:
        return jsonify({"error": "Employee Name is required"}), 400
    salary_amt = float(d.get("actual_ctc_pm") or 0)
    just_amt = float(d.get("salary_justification_amount") or 0)
    if salary_amt < 0 or just_amt < 0:
        return jsonify({"error": "Salary and Salary Justification cannot be negative"}), 400

    # Req #1: Whenever Admin enters a Salary Justification amount > 0, Super Admin approval is MANDATORY!
    if just_amt > 0 and u["role"] != "SUPER_ADMIN":
        just_status = "PENDING"
        app_by = None
        app_by_name = ""
    else:
        just_status = "APPROVED"
        app_by = u["id"] if just_amt > 0 else None
        app_by_name = u["full_name"] if just_amt > 0 else ""

    ts = now_str()
    user_id = int(d["user_id"]) if d.get("user_id") not in (None, "") else None
    rep_mo = (d.get("report_month") or "2026-10").strip()
    just_mo = (d.get("salary_justification_month") or rep_mo).strip()
    cur = db.execute(
        """
        INSERT INTO salary_records (
            report_month, user_id, emp_code, employee_name, designation, location,
            actual_ctc_pm, net_salary, salary_justification_amount, salary_justification_month,
            justification_approval_status, justification_approved_by, justification_approved_by_name,
            justification_remarks, paid_days, created_by, created_by_name, created_at, updated_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            rep_mo, user_id,
            (d.get("emp_code") or "").strip(), emp_name,
            (d.get("designation") or "").strip(), (d.get("location") or "").strip(),
            salary_amt, float(d.get("net_salary") or salary_amt), just_amt, just_mo,
            just_status, app_by, app_by_name, (d.get("justification_remarks") or "").strip(),
            float(d.get("paid_days") or 30), u["id"], u["full_name"], ts, ts,
        ),
    )
    log_audit(db, "salary_records", cur.lastrowid, "CREATE", u, new_data={
        "employee_name": emp_name, "month": rep_mo, "salary": salary_amt,
        "salary_justification": just_amt, "justification_month": just_mo, "approval_status": just_status
    })
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM salary_records WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.route("/api/salaries/<int:sal_id>", methods=["PUT"])
@roles_required("SUPER_ADMIN", "ADMIN")
def update_salary_record(u, sal_id):
    """Req #1, #2, #5: Only Admin & Super Admin can edit monthly Salary & Salary Justification. Admin change to Justification requires Super Admin approval."""
    db = get_db()
    existing = db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Salary record not found"}), 404
    d = request.get_json(silent=True) or {}

    new_sal = float(d["actual_ctc_pm"]) if d.get("actual_ctc_pm") not in (None, "") else existing["actual_ctc_pm"]
    new_just = float(d["salary_justification_amount"]) if d.get("salary_justification_amount") not in (None, "") else existing["salary_justification_amount"]
    new_just_mo = (d["salary_justification_month"] if d.get("salary_justification_month") not in (None, "") else (existing["salary_justification_month"] or existing["report_month"])).strip()
    new_rem = (d["justification_remarks"] if d.get("justification_remarks") is not None else existing["justification_remarks"]).strip()
    new_days = float(d["paid_days"]) if d.get("paid_days") not in (None, "") else existing["paid_days"]

    just_status = existing["justification_approval_status"]
    app_by = existing["justification_approved_by"]
    app_by_name = existing["justification_approved_by_name"]

    if new_just != existing["salary_justification_amount"] or new_just_mo != (existing["salary_justification_month"] or existing["report_month"]):
        if new_just > 0 and u["role"] != "SUPER_ADMIN":
            just_status = "PENDING"
            app_by = None
            app_by_name = ""
        else:
            just_status = "APPROVED"
            app_by = u["id"] if new_just > 0 else None
            app_by_name = u["full_name"] if new_just > 0 else ""

    ts = now_str()
    db.execute(
        """
        UPDATE salary_records SET
            actual_ctc_pm=?, paid_days=?, salary_justification_amount=?, salary_justification_month=?,
            justification_approval_status=?, justification_approved_by=?, justification_approved_by_name=?,
            justification_remarks=?, updated_by=?, updated_by_name=?, updated_at=?
        WHERE id=?
        """,
        (new_sal, new_days, new_just, new_just_mo, just_status, app_by, app_by_name, new_rem, u["id"], u["full_name"], ts, sal_id),
    )
    log_audit(
        db, "salary_records", sal_id, "UPDATE_SALARY_JUSTIFICATION", u,
        old_data={"salary": existing["actual_ctc_pm"], "salary_justification": existing["salary_justification_amount"], "justification_month": existing["salary_justification_month"]},
        new_data={"salary": new_sal, "salary_justification": new_just, "justification_month": new_just_mo, "approval_status": just_status},
        reason=new_rem,
    )
    db.commit()
    return jsonify(dict(db.execute("SELECT * FROM salary_records WHERE id=?", (sal_id,)).fetchone()))


@app.route("/api/salaries/<int:sal_id>/approve-justification", methods=["POST"])
@roles_required("SUPER_ADMIN")
def approve_salary_justification(u, sal_id):
    """Req #1: Mandatory Super Admin approval for Admin-entered Salary Justification amounts."""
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
    log_audit(
        db, "salary_records", sal_id, f"JUSTIFICATION_{new_status}", u,
        old_data={"status": existing["justification_approval_status"], "amount": existing["salary_justification_amount"]},
        new_data={"status": new_status, "amount": existing["salary_justification_amount"]},
        reason=remarks,
    )
    db.commit()
    return jsonify({"ok": True, "justification_approval_status": new_status})


@app.route("/api/salaries/copy-month", methods=["POST"])
@roles_required("SUPER_ADMIN", "ADMIN")
def copy_salaries_to_month(u):
    """Helper for Req #2: Copy employee salary list from a previous month into a new month so Admin can update branch salaries monthly."""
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
                actual_ctc_pm, salary_justification_amount, justification_approval_status, paid_days,
                created_by, created_by_name, created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,'APPROVED',30,?,?,?,?)
            """,
            (
                dst_month, r["user_id"], r["team_tag"], r["emp_code"], r["employee_name"], r["designation"],
                r["location"], r["state"], r["bank_name"], r["pan_no"], r["master_ctc_pa"], r["gross_pm"],
                r["total_earnings"], r["total_deductions"], r["net_salary"], r["actual_ctc_pm"],
                u["id"], u["full_name"], ts, ts,
            ),
        )
    log_audit(db, "salary_records", 0, "COPY_MONTH", u, new_data={"from": src_month, "to": dst_month, "count": len(src_rows)})
    db.commit()
    return jsonify({"ok": True, "copied": len(src_rows)})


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


# ==================== PROFILES & SUPER ADMIN APPROVALS ====================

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
            role, parent_id, (d.get("location") or "TS").strip(),
            (d.get("branch_name") or "").strip(), float(d.get("monthly_ctc") or 0),
            float(d.get("target_multiple") or 2.0), approval_status,
            u["id"], u["full_name"], approved_by, ts, ts,
        ),
    )
    new_id = cur.lastrowid
    log_audit(db, "users", new_id, "CREATE_PROFILE", u, new_data={"username": username, "role": role, "approval_status": approval_status})
    db.commit()
    msg = "Profile created & sent to Super Admin for approval." if approval_status == "PENDING" else "Profile created & approved."
    return jsonify({"id": new_id, "approval_status": approval_status, "message": msg}), 201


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
    log_audit(db, "users", profile_id, f"PROFILE_{new_status}", u,
              old_data={"approval_status": target["approval_status"]},
              new_data={"approval_status": new_status}, reason=remarks)
    db.commit()
    return jsonify({"ok": True, "approval_status": new_status})


# ==================== MASTER DATA: BANKS (ADMIN ONLY) & DSAs (ALL ROLES) ====================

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


# ==================== SETTINGS, AUDIT LOGS & EXCEL EXPORT ====================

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
    rows = db.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify([dict(r) for r in rows])


# ==================== IN-APP OTA UPDATES ====================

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
