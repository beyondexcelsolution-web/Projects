import json
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    send_file,
    send_from_directory,
    Response,
    jsonify,
    session,
    g,
)
from werkzeug.security import generate_password_hash, check_password_hash

from version import APP_VERSION, APP_NAME
from trial_manager import get_trial_status, activate_license_key
from updater import (
    check_for_updates,
    start_update_download,
    get_download_status,
    trigger_installer_execution,
)
from share_tunnel import tunnel_manager
from firebase_sync import relay_manager
from folder_sync import pick_folder_dialog, sync_manager
from database import (
    BACKUP_DIR,
    DB_PATH,
    init_db,
    get_db,
    get_settings,
    create_backup,
    run_daily_auto_backup,
    restore_backup_from_path,
    list_backups,
    clear_all_data,
    seed_demo_data,
)
from exports import (
    build_excel_single,
    build_excel_multi,
    build_pdf_report,
    fmt_rs,
    fmt_int,
    fmt_num,
)

_BASE_BUNDLE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
app = Flask(
    __name__,
    template_folder=os.path.join(_BASE_BUNDLE_DIR, "templates"),
    static_folder=os.path.join(_BASE_BUNDLE_DIR, "static"),
)
app.secret_key = "bricks-plant-local-sqlite-secret-key"

init_db()
run_daily_auto_backup()
if __name__ != "__main__" and os.environ.get("RS_DISABLE_BG_RELAY") != "1":
    relay_manager.start_background_sync(interval_seconds=2.5)


ALL_PAGE_MODULES = [
    ("dashboard", "Dashboard (मुख्य डैशबोर्ड)", "dashboard"),
    ("plant", "1. VR Construction — ईंट प्लान्ट हिसाब", "plant_page"),
    ("labour", "2. लेबर हिसाब (A/P, वेतन, एडवांस)", "labour_page"),
    ("daily_expense", "3. डेली खर्चा हिसाब (JCB / Diesel)", "daily_expense_page"),
    ("transport", "4. वाहन एवं गाडी ट्रांसपोर्ट हिसाब", "transport_page"),
    ("mada_side", "5. Mada साइड का हिसाब (Expense Book)", "mada_side_page"),
    ("reports", "Reports (PDF & Excel)", "reports_page"),
    ("backup", "Local Backup & Settings", "backup_page"),
    ("updates", "Software Update", "updates_page"),
]


def _user_pages_set(user_row):
    if not user_row:
        return set()
    if user_row["role"] == "admin":
        return {m[0] for m in ALL_PAGE_MODULES} | {"users"}
    raw = (user_row["allowed_pages"] or "").split(",")
    return {p.strip() for p in raw if p.strip()}


def _has_module_access(module_key, user_row=None):
    u = user_row if user_row is not None else getattr(g, "current_user", None)
    if not u:
        return False
    if u["role"] == "admin":
        return True
    if module_key == "users":
        return False
    return module_key in _user_pages_set(u)


def _first_allowed_url(user_row):
    if not user_row:
        return url_for("login_page")
    pages = _user_pages_set(user_row)
    for mod_key, _, endpoint in ALL_PAGE_MODULES:
        if mod_key in pages:
            return url_for(endpoint)
    return url_for("login_page")


def _required_module_for_request(path):
    if path == "/" or path == "/load-demo":
        return "dashboard"
    if path.startswith("/plant"):
        return "plant"
    if path.startswith("/labour"):
        return "labour"
    if path.startswith("/daily-expense"):
        return "daily_expense"
    if path.startswith("/transport"):
        return "transport"
    if path.startswith("/mada-side"):
        return "mada_side"
    if path.startswith("/reports"):
        return "reports"
    if path.startswith("/export/"):
        parts = path.strip("/").split("/")
        rtype = parts[1] if len(parts) > 1 else ""
        if rtype == "plant":
            return "plant"
        if rtype in ("labour_day", "labour_summary"):
            return "labour"
        if rtype == "daily_expense":
            return "daily_expense"
        if rtype == "transport":
            return "transport"
        if rtype == "mada_side":
            return "mada_side"
        return "reports"
    if path.startswith("/backup") or path.startswith("/settings") or path.startswith("/api/backup/"):
        return "backup"
    if path.startswith("/updates") or path.startswith("/api/updates/"):
        return "updates"
    if path.startswith("/users") or path.startswith("/api/share/") or path.startswith("/api/firebase/"):
        return "users"
    return "dashboard"


# ---------------------------------------------------------------------------
# Helpers & Template Filters
# ---------------------------------------------------------------------------
@app.context_processor
def inject_globals():
    conn = get_db()
    settings = get_settings(conn)
    conn.close()
    cu = getattr(g, "current_user", None)
    return {
        "biz": settings,
        "app_version": APP_VERSION,
        "app_name": APP_NAME,
        "trial": get_trial_status(),
        "current_user": cu,
        "is_admin": bool(cu and cu["role"] == "admin"),
        "can_access": _has_module_access,
        "all_modules": ALL_PAGE_MODULES,
        "today_iso": date.today().isoformat(),
        "today_nice": date.today().strftime("%d %b %Y, %a"),
    }


@app.before_request
def enforce_demo_and_user_access():
    path = request.path or "/"

    # Static assets & PWA shell files always allowed
    if (
        path.startswith("/static/")
        or path in ("/manifest.webmanifest", "/sw.js", "/employee-app", "/api/pwa/rpc")
        or path.startswith("/employee-app/")
    ):
        return None

    # 1. Enforce 15-day demo period (except trial & update endpoints)
    if not (
        path == "/trial-expired"
        or path.startswith("/api/trial/")
        or path.startswith("/updates")
        or path.startswith("/api/updates/")
    ):
        st = get_trial_status()
        if not st.get("is_valid", True):
            if path.startswith("/api/"):
                return jsonify({"success": False, "trial_expired": True, "error": st.get("error")}), 403
            return redirect(url_for("trial_expired_page"))

    # 2. Public auth routes
    if path in ("/login", "/logout", "/trial-expired") or path.startswith("/api/trial/"):
        g.current_user = None
        return None

    # 3. Require logged-in active user
    uid = session.get("user_id")
    user_row = None
    if uid:
        conn = get_db()
        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1", (uid,)
        ).fetchone()
        conn.close()

    if not user_row:
        session.clear()
        if path.startswith("/api/"):
            return jsonify({"success": False, "error": "Authentication required"}), 401
        return redirect(url_for("login_page", next=path))

    g.current_user = user_row

    # 4. Enforce page-level access permissions
    if path == "/change-password":
        return None

    req_mod = _required_module_for_request(path)
    if not _has_module_access(req_mod, user_row):
        if path.startswith("/api/"):
            return jsonify({"success": False, "error": "Access denied for this section"}), 403
        # If landing on '/' without dashboard permission, send cleanly to their first permitted page
        if path == "/":
            dest = _first_allowed_url(user_row)
            if dest != url_for("login_page"):
                return redirect(dest)
        return (
            render_template(
                "access_denied.html",
                required_module=req_mod,
                fallback_url=_first_allowed_url(user_row),
            ),
            403,
        )

    # 5. Enforce Admin-only delete across all modules and backups
    if user_row["role"] != "admin" and (
        path.endswith("/delete")
        or path.endswith("/bulk-delete")
        or "/delete/" in path
        or path == "/backup/clear-all"
    ):
        if path.startswith("/api/"):
            return jsonify({"success": False, "error": "केवल Admin ही entry delete कर सकते हैं (Delete allowed for Admin only)."}), 403
        return (
            render_template(
                "access_denied.html",
                required_module="admin_delete (केवल Admin ही Delete कर सकते हैं)",
                fallback_url=_first_allowed_url(user_row),
            ),
            403,
        )
    return None


@app.template_filter("inr")
def filter_inr(val):
    try:
        v = float(val or 0)
        return f"₹{v:,.0f}" if v == int(v) else f"₹{v:,.2f}"
    except (TypeError, ValueError):
        return "₹0"


def _fmt_inr(val):
    return filter_inr(val)


@app.template_filter("num")
def filter_num(val):
    try:
        v = float(val or 0)
        return f"{int(v):,}" if v == int(v) else f"{v:,.2f}"
    except (TypeError, ValueError):
        return "0"


def _f(val, default=0.0):
    try:
        return float(val) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _i(val, default=0):
    try:
        return int(float(val)) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _get_date_range(req_args, default_preset="month"):
    preset = req_args.get("preset", "")
    today = date.today()
    if not preset and not req_args.get("start") and not req_args.get("end"):
        preset = default_preset

    if preset == "today":
        return today.isoformat(), today.isoformat(), "today"
    if preset == "week":
        start = today - timedelta(days=today.weekday())
        return start.isoformat(), today.isoformat(), "week"
    if preset == "month":
        return today.replace(day=1).isoformat(), today.isoformat(), "month"
    if preset == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - timedelta(days=1)
        return last_prev.replace(day=1).isoformat(), last_prev.isoformat(), "last_month"
    if preset == "all":
        return "2000-01-01", "2099-12-31", "all"

    start = req_args.get("start") or today.replace(day=1).isoformat()
    end = req_args.get("end") or today.isoformat()
    return start, end, "custom"


def _compute_plant_ledger(conn, start_date=None, end_date=None):
    """
    Computes exact running Remaining Stock (ईंट व सिमेंट स्टॉक) in chronological order:
      remaining_stock = opening_stock + cumulative(bricks_made) - cumulative(bricks_sold)
      remaining_cement_stock = opening_cement_stock + cumulative(cement_bags_in) - cumulative(cement_bags)
    Returns (filtered_rows_desc, totals_dict, current_overall_stock, opening_stock)
    """
    settings = get_settings(conn)
    opening_stock = _i(settings.get("opening_brick_stock"), 0)
    opening_cement_stock = _f(settings.get("opening_cement_stock"), 0.0)

    all_rows = conn.execute(
        "SELECT * FROM plant_entries ORDER BY entry_date ASC, id ASC"
    ).fetchall()

    running_stock = opening_stock
    running_cement = opening_cement_stock
    enriched = []
    for r in all_rows:
        cem_in = float(r["cement_bags_in"] or 0) if "cement_bags_in" in r.keys() else 0.0
        cem_used = float(r["cement_bags"] or 0)
        running_stock = running_stock + r["bricks_made"] - r["bricks_sold"]
        running_cement = round(running_cement + cem_in - cem_used, 2)
        row_cost = round(
            float(r["labour_charge"])
            + float(r["rakhad_cost"])
            + float(r["cement_cost"])
            + float(r["other_expense"]),
            2,
        )
        d_item = dict(r)
        d_item["cement_bags_in"] = cem_in
        d_item["remaining_stock"] = running_stock
        d_item["remaining_cement_stock"] = running_cement
        d_item["total_plant_cost"] = row_cost
        enriched.append(d_item)

    overall_stock = running_stock
    overall_cement_stock = round(running_cement, 2)

    if start_date and end_date:
        filtered = [x for x in enriched if start_date <= x["entry_date"] <= end_date]
    else:
        filtered = enriched

    totals = {
        "bricks_made": sum(x["bricks_made"] for x in filtered),
        "labour_charge": round(sum(x["labour_charge"] for x in filtered), 2),
        "rakhad_cost": round(sum(x["rakhad_cost"] for x in filtered), 2),
        "bricks_sold": sum(x["bricks_sold"] for x in filtered),
        "sale_amount": round(sum(x["sale_amount"] for x in filtered), 2),
        "cement_bags_in": round(sum(x["cement_bags_in"] for x in filtered), 2),
        "cement_bags": round(sum(x["cement_bags"] for x in filtered), 2),
        "cement_cost": round(sum(x["cement_cost"] for x in filtered), 2),
        "other_expense": round(sum(x["other_expense"] for x in filtered), 2),
        "total_plant_cost": round(sum(x["total_plant_cost"] for x in filtered), 2),
        "net_stock_change": sum(x["bricks_made"] - x["bricks_sold"] for x in filtered),
        "opening_cement_stock": round(opening_cement_stock, 2),
        "current_cement_stock": overall_cement_stock,
    }

    filtered_desc = list(reversed(filtered))
    return filtered_desc, totals, overall_stock, opening_stock


def _compute_labour_balances(conn, start_date=None, end_date=None):
    """Computes earned, advance_att, extra_paid, total_advance, balance, p/h/a counts per labour."""
    if start_date and end_date:
        att_rows = conn.execute(
            """
            SELECT labour_id,
                   SUM(CASE WHEN status='P' THEN 1 ELSE 0 END) AS p_days,
                   SUM(CASE WHEN status='H' THEN 1 ELSE 0 END) AS h_days,
                   SUM(CASE WHEN status='A' THEN 1 ELSE 0 END) AS a_days,
                   COALESCE(SUM(wage_earned), 0) AS earned,
                   COALESCE(SUM(advance_paid), 0) AS adv_att
            FROM labour_attendance
            WHERE att_date BETWEEN ? AND ?
            GROUP BY labour_id
            """,
            (start_date, end_date),
        ).fetchall()
        set_rows = conn.execute(
            """
            SELECT labour_id, COALESCE(SUM(amount), 0) AS extra_paid
            FROM labour_settlements
            WHERE pay_date BETWEEN ? AND ?
            GROUP BY labour_id
            """,
            (start_date, end_date),
        ).fetchall()
    else:
        att_rows = conn.execute(
            """
            SELECT labour_id,
                   SUM(CASE WHEN status='P' THEN 1 ELSE 0 END) AS p_days,
                   SUM(CASE WHEN status='H' THEN 1 ELSE 0 END) AS h_days,
                   SUM(CASE WHEN status='A' THEN 1 ELSE 0 END) AS a_days,
                   COALESCE(SUM(wage_earned), 0) AS earned,
                   COALESCE(SUM(advance_paid), 0) AS adv_att
            FROM labour_attendance
            GROUP BY labour_id
            """
        ).fetchall()
        set_rows = conn.execute(
            """
            SELECT labour_id, COALESCE(SUM(amount), 0) AS extra_paid
            FROM labour_settlements
            GROUP BY labour_id
            """
        ).fetchall()

    att_map = {r["labour_id"]: r for r in att_rows}
    set_map = {r["labour_id"]: float(r["extra_paid"]) for r in set_rows}
    all_ids = set(att_map.keys()) | set(set_map.keys())

    out = {}
    for lid in all_ids:
        a = att_map.get(lid)
        p_days = int(a["p_days"]) if a else 0
        h_days = int(a["h_days"]) if a else 0
        a_days = int(a["a_days"]) if a else 0
        earned = round(float(a["earned"]) if a else 0.0, 2)
        adv_att = round(float(a["adv_att"]) if a else 0.0, 2)
        extra_paid = round(set_map.get(lid, 0.0), 2)
        total_paid = round(adv_att + extra_paid, 2)
        balance = round(earned - total_paid, 2)
        out[lid] = {
            "p_days": p_days,
            "h_days": h_days,
            "a_days": a_days,
            "earned": earned,
            "adv_att": adv_att,
            "extra_paid": extra_paid,
            "total_paid": total_paid,
            "balance": balance,
        }
    return out


# ---------------------------------------------------------------------------
# DASHBOARD (Built strictly on the 4 Client Modules)
# ---------------------------------------------------------------------------
@app.route("/")
def dashboard():
    conn = get_db()
    today = date.today().isoformat()
    month_start = date.today().replace(day=1).isoformat()

    # 1. Plant KPIs
    plant_rows, plant_tot, current_stock, _ = _compute_plant_ledger(conn, month_start, today)
    recent_plant = plant_rows[:5]

    # 2. Labour KPIs
    active_labours = conn.execute("SELECT COUNT(*) FROM labours WHERE is_active = 1").fetchone()[0]
    today_att = conn.execute(
        """
        SELECT SUM(CASE WHEN status='P' THEN 1 ELSE 0 END) AS p_cnt,
               SUM(CASE WHEN status='H' THEN 1 ELSE 0 END) AS h_cnt,
               SUM(CASE WHEN status='A' THEN 1 ELSE 0 END) AS a_cnt,
               COALESCE(SUM(wage_earned), 0) AS today_wage,
               COALESCE(SUM(advance_paid), 0) AS today_adv
        FROM labour_attendance
        WHERE att_date = ?
        """,
        (today,),
    ).fetchone()
    all_lab_bal = _compute_labour_balances(conn)
    total_labour_due = round(sum(max(0.0, b["balance"]) for b in all_lab_bal.values()), 2)

    # 3. Daily Expense & Cash IN KPIs
    month_daily_exp = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM daily_expenses WHERE exp_date >= ? AND COALESCE(entry_type, 'Expense') != 'Cash IN'", (month_start,)
    ).fetchone()[0]
    today_daily_exp = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM daily_expenses WHERE exp_date = ? AND COALESCE(entry_type, 'Expense') != 'Cash IN'", (today,)
    ).fetchone()[0]
    daily_cash_tot = conn.execute(
        """SELECT COALESCE(SUM(CASE WHEN entry_type = 'Cash IN' THEN amount ELSE 0 END), 0) AS cash_in,
                  COALESCE(SUM(CASE WHEN COALESCE(entry_type, 'Expense') != 'Cash IN' THEN amount ELSE 0 END), 0) AS exp
           FROM daily_expenses"""
    ).fetchone()
    daily_cash_balance = round(float(daily_cash_tot["cash_in"]) - float(daily_cash_tot["exp"]), 2)
    recent_daily_exp = conn.execute(
        "SELECT * FROM daily_expenses ORDER BY exp_date DESC, id DESC LIMIT 5"
    ).fetchall()

    # 4. Vehicle Transport KPIs
    tr_month = conn.execute(
        """
        SELECT COUNT(*) AS trips,
               COALESCE(SUM(diesel_expense), 0) AS diesel,
               COALESCE(SUM(bhada_amount), 0) AS bhada,
               COALESCE(SUM(net_saving), 0) AS net
        FROM transport_entries
        WHERE trip_date >= ?
        """,
        (month_start,),
    ).fetchone()
    recent_trips = conn.execute(
        "SELECT * FROM transport_entries ORDER BY trip_date DESC, id DESC LIMIT 5"
    ).fetchall()

    is_empty = (
        len(plant_rows) == 0
        and active_labours == 0
        and len(recent_daily_exp) == 0
        and len(recent_trips) == 0
    )

    conn.close()
    return render_template(
        "dashboard.html",
        active_page="dashboard",
        current_stock=current_stock,
        plant_tot=plant_tot,
        recent_plant=recent_plant,
        active_labours=active_labours,
        today_att=today_att,
        total_labour_due=total_labour_due,
        month_daily_exp=month_daily_exp,
        today_daily_exp=today_daily_exp,
        daily_cash_balance=daily_cash_balance,
        recent_daily_exp=recent_daily_exp,
        tr_month=tr_month,
        recent_trips=recent_trips,
        is_empty=is_empty,
    )


@app.route("/load-demo", methods=["POST"])
def load_demo():
    if seed_demo_data():
        flash("Sample demo data loaded for all 4 modules (with dummy phone numbers)!", "success")
    else:
        flash("Database already has data. Demo data was not overwritten.", "info")
    return redirect(url_for("dashboard"))


# ---------------------------------------------------------------------------
# PAGE 1: ① ईंट प्लान्ट का हिसाब (Bricks Plant Account)
# ---------------------------------------------------------------------------
@app.route("/plant")
def plant_page():
    conn = get_db()
    start_date, end_date, preset = _get_date_range(request.args, default_preset="all")
    rows, totals, current_stock, opening_stock = _compute_plant_ledger(conn, start_date, end_date)
    settings = get_settings(conn)
    default_rate = _f(settings.get("default_making_rate_per_1000"), 800)
    conn.close()
    return render_template(
        "plant.html",
        active_page="plant",
        rows=rows,
        totals=totals,
        current_stock=current_stock,
        opening_stock=opening_stock,
        default_rate=default_rate,
        start_date=start_date,
        end_date=end_date,
        preset=preset,
    )


@app.route("/plant/add", methods=["POST"])
def plant_add():
    entry_date = request.form.get("entry_date") or date.today().isoformat()
    bricks_made = _i(request.form.get("bricks_made"), 0)
    labour_charge = _f(request.form.get("labour_charge"), 0.0)
    rakhad_cost = _f(request.form.get("rakhad_cost"), 0.0)
    bricks_sold = _i(request.form.get("bricks_sold"), 0)
    sale_amount = _f(request.form.get("sale_amount"), 0.0)
    cement_bags_in = _f(request.form.get("cement_bags_in"), 0.0)
    cement_bags = _f(request.form.get("cement_bags"), 0.0)
    cement_cost = _f(request.form.get("cement_cost"), 0.0)
    other_expense = _f(request.form.get("other_expense"), 0.0)
    other_expense_detail = (request.form.get("other_expense_detail") or "").strip()
    notes = (request.form.get("notes") or "").strip()

    conn = get_db()
    conn.execute(
        """
        INSERT INTO plant_entries
        (entry_date, bricks_made, labour_charge, rakhad_cost, bricks_sold, sale_amount, cement_bags_in, cement_bags, cement_cost, other_expense, other_expense_detail, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry_date,
            bricks_made,
            labour_charge,
            rakhad_cost,
            bricks_sold,
            sale_amount,
            cement_bags_in,
            cement_bags,
            cement_cost,
            other_expense,
            other_expense_detail,
            notes,
        ),
    )
    conn.commit()
    conn.close()
    flash(f"Plant entry saved for {entry_date}! Brick & Cement stock updated automatically.", "success")
    return redirect(url_for("plant_page"))


@app.route("/plant/<int:entry_id>/edit", methods=["POST"])
def plant_edit(entry_id):
    conn = get_db()
    conn.execute(
        """
        UPDATE plant_entries
        SET entry_date=?, bricks_made=?, labour_charge=?, rakhad_cost=?,
            bricks_sold=?, sale_amount=?, cement_bags_in=?, cement_bags=?, cement_cost=?, other_expense=?, other_expense_detail=?, notes=?
        WHERE id=?
        """,
        (
            request.form.get("entry_date") or date.today().isoformat(),
            _i(request.form.get("bricks_made"), 0),
            _f(request.form.get("labour_charge"), 0.0),
            _f(request.form.get("rakhad_cost"), 0.0),
            _i(request.form.get("bricks_sold"), 0),
            _f(request.form.get("sale_amount"), 0.0),
            _f(request.form.get("cement_bags_in"), 0.0),
            _f(request.form.get("cement_bags"), 0.0),
            _f(request.form.get("cement_cost"), 0.0),
            _f(request.form.get("other_expense"), 0.0),
            (request.form.get("other_expense_detail") or "").strip(),
            (request.form.get("notes") or "").strip(),
            entry_id,
        ),
    )
    conn.commit()
    conn.close()
    flash("Plant entry updated & brick/cement stock recalculated!", "success")
    return redirect(url_for("plant_page"))


@app.route("/plant/<int:entry_id>/delete", methods=["POST"])
def plant_delete(entry_id):
    conn = get_db()
    conn.execute("DELETE FROM plant_entries WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()
    flash("Plant entry deleted & remaining stock recalculated.", "info")
    return redirect(url_for("plant_page"))


@app.route("/plant/bulk-delete", methods=["POST"])
def plant_bulk_delete():
    ids = [_i(x) for x in request.form.getlist("entry_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM plant_entries WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} plant entries deleted & remaining stock recalculated.", "info")
    return redirect(url_for("plant_page"))


@app.route("/plant/opening-stock", methods=["POST"])
def plant_opening_stock():
    val = _i(request.form.get("opening_brick_stock"), 0)
    cem_open = _f(request.form.get("opening_cement_stock"), 0.0)
    rate = _f(request.form.get("default_making_rate_per_1000"), 800)
    conn = get_db()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('opening_brick_stock', ?)", (str(val),))
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('opening_cement_stock', ?)", (str(cem_open),))
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('default_making_rate_per_1000', ?)", (str(rate),))
    conn.commit()
    conn.close()
    flash(f"Opening Brick Stock: {val:,}, Opening Cement Stock: {fmt_num(cem_open)} bags & Rate: {_fmt_inr(rate)}/1000 saved.", "success")
    return redirect(url_for("plant_page"))


# ---------------------------------------------------------------------------
# PAGE 2: ② लेबर का हिसाब (Labour Attendance A/P, Daily Pay & Advance — 40+ Workers)
# ---------------------------------------------------------------------------
@app.route("/labour", methods=["GET", "POST"])
def labour_page():
    conn = get_db()
    att_date = request.values.get("date") or date.today().isoformat()

    if request.method == "POST":
        labour_ids = request.form.getlist("labour_id")
        saved = 0
        for lid_str in labour_ids:
            lid = _i(lid_str)
            if not lid:
                continue
            status = request.form.get(f"status_{lid}", "A")
            if status not in ("P", "A", "H"):
                status = "A"
            rate = _f(request.form.get(f"rate_{lid}"), 400.0)
            advance = _f(request.form.get(f"advance_{lid}"), 0.0)
            notes = (request.form.get(f"notes_{lid}") or "").strip()

            wage = round(rate if status == "P" else (rate / 2.0 if status == "H" else 0.0), 2)

            conn.execute(
                """
                INSERT INTO labour_attendance (labour_id, att_date, status, daily_rate, wage_earned, advance_paid, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(labour_id, att_date) DO UPDATE SET
                    status = excluded.status,
                    daily_rate = excluded.daily_rate,
                    wage_earned = excluded.wage_earned,
                    advance_paid = excluded.advance_paid,
                    notes = excluded.notes,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (lid, att_date, status, rate, wage, advance, notes),
            )
            saved += 1
        conn.commit()
        conn.close()
        flash(f"Labour Attendance (A/P), Daily Pay & Advance saved for {saved} workers on {att_date}!", "success")
        return redirect(url_for("labour_page", date=att_date))

    # GET
    labours = conn.execute("SELECT * FROM labours WHERE is_active = 1 ORDER BY id ASC").fetchall()
    existing = conn.execute("SELECT * FROM labour_attendance WHERE att_date = ?", (att_date,)).fetchall()
    ex_map = {r["labour_id"]: r for r in existing}
    all_bal = _compute_labour_balances(conn)

    try:
        dt = datetime.strptime(att_date, "%Y-%m-%d").date()
    except ValueError:
        dt = date.today()
        att_date = dt.isoformat()

    prev_date = (dt - timedelta(days=1)).isoformat()
    next_date = (dt + timedelta(days=1)).isoformat()
    nice_date = dt.strftime("%d %b %Y (%a)")

    rows = []
    totals = {"p": 0, "h": 0, "a": 0, "wage": 0.0, "advance": 0.0}
    for idx, l in enumerate(labours, start=1):
        rec = ex_map.get(l["id"])
        status = rec["status"] if rec else "P"
        rate = float(rec["daily_rate"]) if rec else float(l["daily_rate"])
        wage = float(rec["wage_earned"]) if rec else (rate if status == "P" else (rate / 2.0 if status == "H" else 0.0))
        advance = float(rec["advance_paid"]) if rec else 0.0
        notes = rec["notes"] if rec else ""
        bal_info = all_bal.get(l["id"], {"earned": 0.0, "total_paid": 0.0, "balance": 0.0, "p_days": 0, "a_days": 0})

        if status == "P":
            totals["p"] += 1
        elif status == "H":
            totals["h"] += 1
        else:
            totals["a"] += 1
        totals["wage"] += wage
        totals["advance"] += advance

        rows.append(
            {
                "sr_no": idx,
                "labour": l,
                "status": status,
                "rate": rate,
                "wage": round(wage, 2),
                "advance": round(advance, 2),
                "notes": notes,
                "bal": bal_info,
            }
        )

    totals["wage"] = round(totals["wage"], 2)
    totals["advance"] = round(totals["advance"], 2)
    is_saved_day = len(existing) > 0
    total_all_due = round(sum(max(0.0, b["balance"]) for b in all_bal.values()), 2)

    conn.close()
    return render_template(
        "labour.html",
        active_page="labour",
        att_date=att_date,
        nice_date=nice_date,
        prev_date=prev_date,
        next_date=next_date,
        rows=rows,
        totals=totals,
        is_saved_day=is_saved_day,
        total_all_due=total_all_due,
    )


@app.route("/labour/add", methods=["POST"])
def labour_add():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Worker name (नाम) is required.", "error")
        return redirect(url_for("labour_page"))

    post = (request.form.get("post") or "Labour").strip()
    phone = (request.form.get("phone") or "").strip()
    daily_rate = _f(request.form.get("daily_rate"), 450.0)

    conn = get_db()
    conn.execute(
        "INSERT INTO labours (name, post, phone, daily_rate) VALUES (?, ?, ?, ?)",
        (name, post, phone, daily_rate),
    )
    conn.commit()
    conn.close()
    flash(f"Worker '{name}' ({post}) added!", "success")
    return redirect(url_for("labour_page", date=request.form.get("att_date") or date.today().isoformat()))


@app.route("/labour/bulk-add", methods=["POST"])
def labour_bulk_add():
    """Allows adding up to 40+ workers at once (one per line: Name, Post, DailyRate)."""
    raw = (request.form.get("bulk_lines") or "").strip()
    default_post = (request.form.get("default_post") or "Labour").strip()
    default_rate = _f(request.form.get("default_rate"), 450.0)

    added = 0
    conn = get_db()
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        name = parts[0]
        if not name:
            continue
        post = parts[1] if len(parts) > 1 and parts[1] else default_post
        rate = _f(parts[2], default_rate) if len(parts) > 2 else default_rate
        phone = parts[3] if len(parts) > 3 else ""
        conn.execute(
            "INSERT INTO labours (name, post, phone, daily_rate) VALUES (?, ?, ?, ?)",
            (name, post, phone, rate),
        )
        added += 1
    conn.commit()
    conn.close()
    flash(f"{added} workers added in bulk!", "success")
    return redirect(url_for("labour_page"))


@app.route("/labour/<int:labour_id>")
def labour_detail(labour_id):
    conn = get_db()
    labour = conn.execute("SELECT * FROM labours WHERE id = ?", (labour_id,)).fetchone()
    if not labour:
        conn.close()
        flash("Worker not found.", "error")
        return redirect(url_for("labour_page"))

    start_date, end_date, preset = _get_date_range(request.args, default_preset="month")
    att_rows = conn.execute(
        """
        SELECT * FROM labour_attendance
        WHERE labour_id = ? AND att_date BETWEEN ? AND ?
        ORDER BY att_date DESC
        """,
        (labour_id, start_date, end_date),
    ).fetchall()
    set_rows = conn.execute(
        """
        SELECT * FROM labour_settlements
        WHERE labour_id = ? AND pay_date BETWEEN ? AND ?
        ORDER BY pay_date DESC, id DESC
        """,
        (labour_id, start_date, end_date),
    ).fetchall()

    p_bal = _compute_labour_balances(conn, start_date, end_date).get(
        labour_id,
        {"p_days": 0, "h_days": 0, "a_days": 0, "earned": 0.0, "adv_att": 0.0, "extra_paid": 0.0, "total_paid": 0.0, "balance": 0.0},
    )
    all_bal = _compute_labour_balances(conn).get(
        labour_id,
        {"earned": 0.0, "total_paid": 0.0, "balance": 0.0},
    )
    conn.close()
    return render_template(
        "labour_detail.html",
        active_page="labour",
        labour=labour,
        att_rows=att_rows,
        set_rows=set_rows,
        start_date=start_date,
        end_date=end_date,
        preset=preset,
        p_bal=p_bal,
        all_bal=all_bal,
    )


@app.route("/labour/<int:labour_id>/edit", methods=["POST"])
def labour_edit(labour_id):
    conn = get_db()
    conn.execute(
        "UPDATE labours SET name=?, post=?, phone=?, daily_rate=?, is_active=? WHERE id=?",
        (
            (request.form.get("name") or "").strip(),
            (request.form.get("post") or "Labour").strip(),
            (request.form.get("phone") or "").strip(),
            _f(request.form.get("daily_rate"), 450.0),
            1 if request.form.get("is_active", "1") == "1" else 0,
            labour_id,
        ),
    )
    conn.commit()
    conn.close()
    flash("Worker details updated!", "success")
    return redirect(request.form.get("next") or url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/<int:labour_id>/delete", methods=["POST"])
def labour_delete(labour_id):
    conn = get_db()
    row = conn.execute("SELECT name FROM labours WHERE id = ?", (labour_id,)).fetchone()
    if row:
        conn.execute("DELETE FROM labours WHERE id = ?", (labour_id,))
        conn.commit()
        flash(f"Worker '{row['name']}' removed.", "info")
    conn.close()
    return redirect(request.form.get("next") or url_for("labour_page"))


@app.route("/labour/bulk-delete", methods=["POST"])
def labour_bulk_delete():
    ids = [_i(x) for x in request.form.getlist("labour_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM labours WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} workers removed.", "info")
    return redirect(request.form.get("next") or url_for("labour_page"))


@app.route("/labour/<int:labour_id>/attendance/edit", methods=["POST"])
def labour_attendance_edit(labour_id):
    att_id = _i(request.form.get("att_id"))
    status = request.form.get("status", "P")
    if status not in ("P", "H", "A"):
        status = "P"
    rate = _f(request.form.get("daily_rate"), 0.0)
    adv = _f(request.form.get("advance_paid"), 0.0)
    notes = (request.form.get("notes") or "").strip()
    wage = round(rate if status == "P" else (rate / 2.0 if status == "H" else 0.0), 2)

    conn = get_db()
    conn.execute(
        """
        UPDATE labour_attendance
        SET status=?, daily_rate=?, wage_earned=?, advance_paid=?, notes=?, updated_at=CURRENT_TIMESTAMP
        WHERE id=? AND labour_id=?
        """,
        (status, rate, wage, adv, notes, att_id, labour_id),
    )
    conn.commit()
    conn.close()
    flash("Attendance entry updated!", "success")
    return redirect(url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/<int:labour_id>/attendance/delete", methods=["POST"])
def labour_attendance_delete(labour_id):
    att_id = _i(request.form.get("att_id"))
    conn = get_db()
    conn.execute("DELETE FROM labour_attendance WHERE id=? AND labour_id=?", (att_id, labour_id))
    conn.commit()
    conn.close()
    flash("Attendance entry deleted.", "info")
    return redirect(url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/<int:labour_id>/attendance/bulk-delete", methods=["POST"])
def labour_attendance_bulk_delete(labour_id):
    ids = [_i(x) for x in request.form.getlist("att_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM labour_attendance WHERE labour_id=? AND id IN ({placeholders})", [labour_id] + ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} attendance entries deleted.", "info")
    return redirect(url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/<int:labour_id>/settle", methods=["POST"])
def labour_settle(labour_id):
    amt = _f(request.form.get("amount"), 0.0)
    if amt <= 0:
        flash("Please enter a valid amount.", "error")
        return redirect(url_for("labour_detail", labour_id=labour_id))
    conn = get_db()
    conn.execute(
        """
        INSERT INTO labour_settlements (labour_id, pay_date, amount, pay_type, payment_mode, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            labour_id,
            request.form.get("pay_date") or date.today().isoformat(),
            amt,
            request.form.get("pay_type") or "Advance",
            request.form.get("payment_mode") or "Cash",
            (request.form.get("notes") or "").strip(),
        ),
    )
    conn.commit()
    conn.close()
    flash(f"Payment / Advance of {_fmt_inr(amt)} recorded!", "success")
    return redirect(request.form.get("next") or url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/settlement/<int:set_id>/edit", methods=["POST"])
def labour_settlement_edit(set_id):
    conn = get_db()
    row = conn.execute("SELECT labour_id FROM labour_settlements WHERE id = ?", (set_id,)).fetchone()
    if row:
        lid = row["labour_id"]
        conn.execute(
            """
            UPDATE labour_settlements
            SET pay_date=?, amount=?, pay_type=?, payment_mode=?, notes=?
            WHERE id=?
            """,
            (
                request.form.get("pay_date") or date.today().isoformat(),
                _f(request.form.get("amount"), 0.0),
                request.form.get("pay_type") or "Advance",
                request.form.get("payment_mode") or "Cash",
                (request.form.get("notes") or "").strip(),
                set_id,
            ),
        )
        conn.commit()
        conn.close()
        flash("Payment entry updated!", "success")
        return redirect(url_for("labour_detail", labour_id=lid))
    conn.close()
    return redirect(url_for("labour_page"))


@app.route("/labour/settlement/<int:set_id>/delete", methods=["POST"])
def labour_settlement_delete(set_id):
    conn = get_db()
    row = conn.execute("SELECT labour_id FROM labour_settlements WHERE id = ?", (set_id,)).fetchone()
    if row:
        lid = row["labour_id"]
        conn.execute("DELETE FROM labour_settlements WHERE id = ?", (set_id,))
        conn.commit()
        conn.close()
        flash("Payment entry deleted.", "info")
        return redirect(url_for("labour_detail", labour_id=lid))
    conn.close()
    return redirect(url_for("labour_page"))


@app.route("/labour/<int:labour_id>/settlements/bulk-delete", methods=["POST"])
def labour_settlements_bulk_delete(labour_id):
    ids = [_i(x) for x in request.form.getlist("set_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM labour_settlements WHERE labour_id=? AND id IN ({placeholders})", [labour_id] + ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} payment entries deleted.", "info")
    return redirect(url_for("labour_detail", labour_id=labour_id))


@app.route("/labour/<int:labour_id>/slip.pdf")
def labour_slip_pdf(labour_id):
    conn = get_db()
    labour = conn.execute("SELECT * FROM labours WHERE id = ?", (labour_id,)).fetchone()
    if not labour:
        conn.close()
        return redirect(url_for("labour_page"))
    settings = get_settings(conn)
    start_date, end_date, _ = _get_date_range(request.args, default_preset="month")
    att_rows = conn.execute(
        "SELECT * FROM labour_attendance WHERE labour_id=? AND att_date BETWEEN ? AND ? ORDER BY att_date ASC",
        (labour_id, start_date, end_date),
    ).fetchall()
    p_bal = _compute_labour_balances(conn, start_date, end_date).get(
        labour_id,
        {"p_days": 0, "h_days": 0, "a_days": 0, "earned": 0.0, "adv_att": 0.0, "extra_paid": 0.0, "total_paid": 0.0, "balance": 0.0},
    )
    conn.close()

    st_map = {"P": "Present (P)", "H": "Half Day (H)", "A": "Absent (A)"}
    headers = ["Date", "Attendance (A/P)", "Daily Rate", "Wage Earned", "Advance Given", "Notes"]
    rows = [
        [a["att_date"], st_map.get(a["status"], a["status"]), fmt_rs(a["daily_rate"]), fmt_rs(a["wage_earned"]), fmt_rs(a["advance_paid"]), a["notes"] or "-"]
        for a in att_rows
    ]
    buf = build_pdf_report(
        business_name=settings.get("business_name", "Bricks Plant"),
        report_title=f"Labour Hisab & Pay Slip — {labour['name']} ({labour['post']})",
        subtitle=f"Period: {start_date} to {end_date}",
        headers=headers,
        rows=rows,
        totals_row=["TOTAL", f"P:{p_bal['p_days']} H:{p_bal['h_days']} A:{p_bal['a_days']}", "-", fmt_rs(p_bal["earned"]), fmt_rs(p_bal["adv_att"]), ""],
        summary_pairs=[
            ("Name / Post", f"{labour['name']} — {labour['post']}"),
            ("Daily Rate", fmt_rs(labour["daily_rate"])),
            ("Total Earned", fmt_rs(p_bal["earned"])),
            ("Total Advance / Paid", fmt_rs(p_bal["total_paid"])),
            ("Net Balance Due", fmt_rs(p_bal["balance"])),
            ("Present / Absent", f"P: {p_bal['p_days']} | H: {p_bal['h_days']} | A: {p_bal['a_days']}"),
            ("Extra Settlements", fmt_rs(p_bal["extra_paid"])),
            ("Phone", labour["phone"] or "-"),
        ],
    )
    safe = labour["name"].split("(")[0].strip().replace(" ", "_") or "Worker"
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=f"Labour_Slip_{safe}.pdf")


# ---------------------------------------------------------------------------
# PAGE 3: ③ डेली खर्चा हिसाब (Daily Expense Account)
# ---------------------------------------------------------------------------
@app.route("/daily-expense")
def daily_expense_page():
    conn = get_db()
    start_date, end_date, preset = _get_date_range(request.args, default_preset="all")
    item_filter = (request.args.get("item") or "").strip()
    type_filter = (request.args.get("type") or "").strip()

    where_clauses = ["exp_date BETWEEN ? AND ?"]
    params = [start_date, end_date]
    if item_filter:
        where_clauses.append("LOWER(item_detail) LIKE ?")
        params.append(f"%{item_filter.lower()}%")
    if type_filter in ("Cash IN", "Expense"):
        where_clauses.append("COALESCE(entry_type, 'Expense') = ?")
        params.append(type_filter)

    rows = conn.execute(
        f"""
        SELECT * FROM daily_expenses
        WHERE {' AND '.join(where_clauses)}
        ORDER BY exp_date DESC, id DESC
        """,
        tuple(params),
    ).fetchall()

    cash_in_amount = round(sum(float(r["amount"]) for r in rows if (r["entry_type"] or "Expense") == "Cash IN"), 2)
    total_amount = round(sum(float(r["amount"]) for r in rows if (r["entry_type"] or "Expense") != "Cash IN"), 2)
    cash_in_count = sum(1 for r in rows if (r["entry_type"] or "Expense") == "Cash IN")
    expense_count = sum(1 for r in rows if (r["entry_type"] or "Expense") != "Cash IN")
    period_cash_balance = round(cash_in_amount - total_amount, 2)

    jcb_amount = round(
        sum(
            float(r["amount"])
            for r in rows
            if (r["entry_type"] or "Expense") != "Cash IN" and "jcb" in (r["item_detail"] or "").lower()
        ),
        2,
    )
    today_amount = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM daily_expenses WHERE exp_date = ? AND COALESCE(entry_type, 'Expense') != 'Cash IN'",
        (date.today().isoformat(),),
    ).fetchone()[0]

    overall = conn.execute(
        """SELECT COALESCE(SUM(CASE WHEN entry_type = 'Cash IN' THEN amount ELSE 0 END), 0) AS cash_in,
                  COALESCE(SUM(CASE WHEN COALESCE(entry_type, 'Expense') != 'Cash IN' THEN amount ELSE 0 END), 0) AS expense
           FROM daily_expenses"""
    ).fetchone()
    overall_cash_in = round(float(overall["cash_in"]), 2)
    overall_expense = round(float(overall["expense"]), 2)
    overall_cash_balance = round(overall_cash_in - overall_expense, 2)

    conn.close()
    return render_template(
        "daily_expense.html",
        active_page="daily_expense",
        rows=rows,
        cash_in_amount=cash_in_amount,
        cash_in_count=cash_in_count,
        expense_count=expense_count,
        total_amount=total_amount,
        period_cash_balance=period_cash_balance,
        overall_cash_in=overall_cash_in,
        overall_expense=overall_expense,
        overall_cash_balance=overall_cash_balance,
        jcb_amount=jcb_amount,
        today_amount=today_amount,
        start_date=start_date,
        end_date=end_date,
        preset=preset,
        item_filter=item_filter,
        type_filter=type_filter,
    )


@app.route("/daily-expense/add", methods=["POST"])
def daily_expense_add():
    exp_date = request.form.get("exp_date") or date.today().isoformat()
    entry_type = "Cash IN" if request.form.get("entry_type") == "Cash IN" else "Expense"
    item_detail = (request.form.get("item_detail") or "").strip()
    if entry_type == "Cash IN" and not item_detail:
        item_detail = "Cash IN (कैश जमा)"
    amount = _f(request.form.get("amount"), 0.0)
    payment_mode = request.form.get("payment_mode") or "Cash"
    notes = (request.form.get("notes") or "").strip()

    if not item_detail or amount <= 0:
        flash("Please enter detail (विवरण) and valid amount (रकम).", "error")
        return redirect(url_for("daily_expense_page"))

    conn = get_db()
    conn.execute(
        "INSERT INTO daily_expenses (exp_date, entry_type, item_detail, amount, payment_mode, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (exp_date, entry_type, item_detail, amount, payment_mode, notes),
    )
    conn.commit()
    conn.close()
    label = "Cash IN (+)" if entry_type == "Cash IN" else "Daily expense"
    flash(f"{label} {_fmt_inr(amount)} ({item_detail}) saved!", "success")
    return redirect(url_for("daily_expense_page"))


@app.route("/daily-expense/<int:exp_id>/edit", methods=["POST"])
def daily_expense_edit(exp_id):
    exp_date = request.form.get("exp_date") or date.today().isoformat()
    entry_type = "Cash IN" if request.form.get("entry_type") == "Cash IN" else "Expense"
    item_detail = (request.form.get("item_detail") or "").strip()
    if entry_type == "Cash IN" and not item_detail:
        item_detail = "Cash IN (कैश जमा)"
    amount = _f(request.form.get("amount"), 0.0)
    payment_mode = request.form.get("payment_mode") or "Cash"
    notes = (request.form.get("notes") or "").strip()
    if not item_detail or amount <= 0:
        flash("Please enter valid detail and amount.", "error")
        return redirect(url_for("daily_expense_page"))

    conn = get_db()
    conn.execute(
        "UPDATE daily_expenses SET exp_date=?, entry_type=?, item_detail=?, amount=?, payment_mode=?, notes=? WHERE id=?",
        (exp_date, entry_type, item_detail, amount, payment_mode, notes, exp_id),
    )
    conn.commit()
    conn.close()
    flash("Entry updated!", "success")
    return redirect(url_for("daily_expense_page"))


@app.route("/daily-expense/<int:exp_id>/delete", methods=["POST"])
def daily_expense_delete(exp_id):
    conn = get_db()
    conn.execute("DELETE FROM daily_expenses WHERE id = ?", (exp_id,))
    conn.commit()
    conn.close()
    flash("Daily expense deleted.", "info")
    return redirect(url_for("daily_expense_page"))


@app.route("/daily-expense/bulk-delete", methods=["POST"])
def daily_expense_bulk_delete():
    ids = [_i(x) for x in request.form.getlist("exp_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM daily_expenses WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} daily expenses deleted.", "info")
    return redirect(url_for("daily_expense_page"))


# ---------------------------------------------------------------------------
# PAGE 4: ④ वाहन एवं गाडी ट्रांसपोर्ट हिसाब (Vehicle & Transport Account)
# ---------------------------------------------------------------------------
@app.route("/transport")
def transport_page():
    conn = get_db()
    start_date, end_date, preset = _get_date_range(request.args, default_preset="all")
    veh_filter = (request.args.get("vehicle") or "").strip()

    if veh_filter:
        if veh_filter.lower() == "jcb":
            rows = conn.execute(
                """
                SELECT * FROM transport_entries
                WHERE trip_date BETWEEN ? AND ? AND LOWER(vehicle_name) LIKE '%jcb%'
                ORDER BY trip_date DESC, id DESC
                """,
                (start_date, end_date),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM transport_entries
                WHERE trip_date BETWEEN ? AND ? AND vehicle_name = ?
                ORDER BY trip_date DESC, id DESC
                """,
                (start_date, end_date, veh_filter),
            ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM transport_entries
            WHERE trip_date BETWEEN ? AND ?
            ORDER BY trip_date DESC, id DESC
            """,
            (start_date, end_date),
        ).fetchall()

    veh_summary = conn.execute(
        """
        SELECT vehicle_name,
               COUNT(*) AS trips,
               COALESCE(SUM(diesel_expense), 0) AS diesel,
               COALESCE(SUM(bhada_amount), 0) AS bhada,
               COALESCE(SUM(net_saving), 0) AS net
        FROM transport_entries
        WHERE trip_date BETWEEN ? AND ?
        GROUP BY vehicle_name
        ORDER BY bhada DESC
        """,
        (start_date, end_date),
    ).fetchall()

    totals = {
        "trips": len(rows),
        "diesel": round(sum(float(r["diesel_expense"]) for r in rows), 2),
        "bhada": round(sum(float(r["bhada_amount"]) for r in rows), 2),
        "net": round(sum(float(r["net_saving"]) for r in rows), 2),
    }
    conn.close()
    return render_template(
        "transport.html",
        active_page="transport",
        rows=rows,
        veh_summary=veh_summary,
        totals=totals,
        start_date=start_date,
        end_date=end_date,
        preset=preset,
        veh_filter=veh_filter,
    )


@app.route("/transport/add", methods=["POST"])
def transport_add():
    trip_date = request.form.get("trip_date") or date.today().isoformat()
    vehicle_name = (request.form.get("vehicle_name") or "").strip()
    vehicle_no = (request.form.get("vehicle_no") or "").strip()
    diesel = _f(request.form.get("diesel_expense"), 0.0)
    bhada = _f(request.form.get("bhada_amount"), 0.0)
    notes = (request.form.get("notes") or "").strip()

    if not vehicle_name:
        flash("Please enter Vehicle / Gadi name (गाडी).", "error")
        return redirect(url_for("transport_page"))

    net = round(bhada - diesel, 2)
    conn = get_db()
    conn.execute(
        """
        INSERT INTO transport_entries (trip_date, vehicle_name, vehicle_no, diesel_expense, bhada_amount, net_saving, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (trip_date, vehicle_name, vehicle_no, diesel, bhada, net, notes),
    )
    conn.commit()
    conn.close()
    flash(f"Transport entry saved for {vehicle_name} (Bhada {_fmt_inr(bhada)} - Diesel {_fmt_inr(diesel)} = {_fmt_inr(net)})!", "success")
    return redirect(url_for("transport_page"))


@app.route("/transport/<int:trip_id>/edit", methods=["POST"])
def transport_edit(trip_id):
    trip_date = request.form.get("trip_date") or date.today().isoformat()
    vehicle_name = (request.form.get("vehicle_name") or "").strip()
    vehicle_no = (request.form.get("vehicle_no") or "").strip()
    diesel = _f(request.form.get("diesel_expense"), 0.0)
    bhada = _f(request.form.get("bhada_amount"), 0.0)
    notes = (request.form.get("notes") or "").strip()
    if not vehicle_name:
        flash("Please enter Vehicle / Gadi name.", "error")
        return redirect(url_for("transport_page"))

    net = round(bhada - diesel, 2)
    conn = get_db()
    conn.execute(
        """
        UPDATE transport_entries
        SET trip_date=?, vehicle_name=?, vehicle_no=?, diesel_expense=?, bhada_amount=?, net_saving=?, notes=?
        WHERE id=?
        """,
        (trip_date, vehicle_name, vehicle_no, diesel, bhada, net, notes, trip_id),
    )
    conn.commit()
    conn.close()
    flash("Transport trip updated!", "success")
    return redirect(url_for("transport_page"))


@app.route("/transport/<int:trip_id>/delete", methods=["POST"])
def transport_delete(trip_id):
    conn = get_db()
    conn.execute("DELETE FROM transport_entries WHERE id = ?", (trip_id,))
    conn.commit()
    conn.close()
    flash("Transport entry deleted.", "info")
    return redirect(url_for("transport_page"))


@app.route("/transport/bulk-delete", methods=["POST"])
def transport_bulk_delete():
    ids = [_i(x) for x in request.form.getlist("trip_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM transport_entries WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} transport entries deleted.", "info")
    return redirect(url_for("transport_page"))


# ---------------------------------------------------------------------------
# PAGE 5: ⑤ Mada साइड का हिसाब (Basic Random Expense & Cash Book)
# ---------------------------------------------------------------------------
@app.route("/mada-side")
def mada_side_page():
    conn = get_db()
    start_date, end_date, preset = _get_date_range(request.args, default_preset="all")
    type_filter = (request.args.get("type") or "").strip()

    if type_filter in ("Expense", "Added"):
        rows = conn.execute(
            """
            SELECT * FROM mada_site_entries
            WHERE entry_date BETWEEN ? AND ? AND entry_type = ?
            ORDER BY entry_date DESC, id DESC
            """,
            (start_date, end_date, type_filter),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT * FROM mada_site_entries
            WHERE entry_date BETWEEN ? AND ?
            ORDER BY entry_date DESC, id DESC
            """,
            (start_date, end_date),
        ).fetchall()

    # Compute running totals across ALL entries in selected period
    all_period = conn.execute(
        "SELECT entry_type, amount FROM mada_site_entries WHERE entry_date BETWEEN ? AND ?",
        (start_date, end_date),
    ).fetchall()
    total_added = round(sum(float(r["amount"]) for r in all_period if r["entry_type"] == "Added"), 2)
    total_expense = round(sum(float(r["amount"]) for r in all_period if r["entry_type"] != "Added"), 2)
    net_balance = round(total_added - total_expense, 2)

    today_exp = round(
        float(
            conn.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM mada_site_entries WHERE entry_date = ? AND entry_type = 'Expense'",
                (date.today().isoformat(),),
            ).fetchone()[0]
        ),
        2,
    )
    conn.close()
    return render_template(
        "mada_side.html",
        active_page="mada_side",
        rows=rows,
        total_added=total_added,
        total_expense=total_expense,
        net_balance=net_balance,
        today_exp=today_exp,
        start_date=start_date,
        end_date=end_date,
        preset=preset,
        type_filter=type_filter,
    )


@app.route("/mada-side/add", methods=["POST"])
def mada_side_add():
    entry_date = request.form.get("entry_date") or date.today().isoformat()
    entry_type = "Added" if request.form.get("entry_type") == "Added" else "Expense"
    item_detail = (request.form.get("item_detail") or "").strip()
    amount = _f(request.form.get("amount"), 0.0)
    person_name = (request.form.get("person_name") or "").strip()
    payment_mode = request.form.get("payment_mode") or "Cash"
    notes = (request.form.get("notes") or "").strip()

    if not item_detail or amount <= 0:
        flash("Please enter details (विवरण) and valid amount (रकम).", "error")
        return redirect(url_for("mada_side_page"))

    conn = get_db()
    conn.execute(
        """
        INSERT INTO mada_site_entries (entry_date, entry_type, item_detail, amount, person_name, payment_mode, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (entry_date, entry_type, item_detail, amount, person_name, payment_mode, notes),
    )
    conn.commit()
    conn.close()
    lbl = "Cash Added (+)" if entry_type == "Added" else "Expense (-)"
    flash(f"Mada साइड {lbl}: {_fmt_inr(amount)} ({item_detail}) saved!", "success")
    return redirect(url_for("mada_side_page"))


@app.route("/mada-side/<int:entry_id>/edit", methods=["POST"])
def mada_side_edit(entry_id):
    entry_date = request.form.get("entry_date") or date.today().isoformat()
    entry_type = "Added" if request.form.get("entry_type") == "Added" else "Expense"
    item_detail = (request.form.get("item_detail") or "").strip()
    amount = _f(request.form.get("amount"), 0.0)
    person_name = (request.form.get("person_name") or "").strip()
    payment_mode = request.form.get("payment_mode") or "Cash"
    notes = (request.form.get("notes") or "").strip()

    if not item_detail or amount <= 0:
        flash("Please enter valid details and amount.", "error")
        return redirect(url_for("mada_side_page"))

    conn = get_db()
    conn.execute(
        """
        UPDATE mada_site_entries
        SET entry_date=?, entry_type=?, item_detail=?, amount=?, person_name=?, payment_mode=?, notes=?
        WHERE id=?
        """,
        (entry_date, entry_type, item_detail, amount, person_name, payment_mode, notes, entry_id),
    )
    conn.commit()
    conn.close()
    flash("Mada साइड entry updated!", "success")
    return redirect(url_for("mada_side_page"))


@app.route("/mada-side/<int:entry_id>/delete", methods=["POST"])
def mada_side_delete(entry_id):
    conn = get_db()
    conn.execute("DELETE FROM mada_site_entries WHERE id = ?", (entry_id,))
    conn.commit()
    conn.close()
    flash("Mada साइड entry deleted.", "info")
    return redirect(url_for("mada_side_page"))


@app.route("/mada-side/bulk-delete", methods=["POST"])
def mada_side_bulk_delete():
    ids = [_i(x) for x in request.form.getlist("mada_ids") if _i(x) > 0]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM mada_site_entries WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} Mada साइड entries deleted.", "info")
    return redirect(url_for("mada_side_page"))


# ---------------------------------------------------------------------------
# REPORTS (Built strictly around all Client Modules + PDF & Excel Exports)
# ---------------------------------------------------------------------------
def _gather_all_reports(conn, start_date, end_date):
    plant_rows, plant_tot, current_stock, opening_stock = _compute_plant_ledger(conn, start_date, end_date)

    labours = conn.execute("SELECT * FROM labours ORDER BY id ASC").fetchall()
    lab_bal = _compute_labour_balances(conn, start_date, end_date)
    labour_report = []
    for idx, l in enumerate(labours, start=1):
        b = lab_bal.get(
            l["id"],
            {"p_days": 0, "h_days": 0, "a_days": 0, "earned": 0.0, "adv_att": 0.0, "extra_paid": 0.0, "total_paid": 0.0, "balance": 0.0},
        )
        if not l["is_active"] and b["earned"] == 0 and b["total_paid"] == 0:
            continue
        labour_report.append({"sr_no": idx, "labour": l, "bal": b})

    lab_tot = {
        "p_days": sum(x["bal"]["p_days"] for x in labour_report),
        "h_days": sum(x["bal"]["h_days"] for x in labour_report),
        "a_days": sum(x["bal"]["a_days"] for x in labour_report),
        "earned": round(sum(x["bal"]["earned"] for x in labour_report), 2),
        "total_paid": round(sum(x["bal"]["total_paid"] for x in labour_report), 2),
        "balance": round(sum(x["bal"]["balance"] for x in labour_report), 2),
    }

    daily_rows = conn.execute(
        "SELECT * FROM daily_expenses WHERE exp_date BETWEEN ? AND ? ORDER BY exp_date DESC, id DESC",
        (start_date, end_date),
    ).fetchall()
    daily_cash_in = round(sum(float(r["amount"]) for r in daily_rows if (r["entry_type"] or "Expense") == "Cash IN"), 2)
    daily_tot = round(sum(float(r["amount"]) for r in daily_rows if (r["entry_type"] or "Expense") != "Cash IN"), 2)
    daily_cash_balance = round(daily_cash_in - daily_tot, 2)

    tr_rows = conn.execute(
        "SELECT * FROM transport_entries WHERE trip_date BETWEEN ? AND ? ORDER BY trip_date DESC, id DESC",
        (start_date, end_date),
    ).fetchall()
    tr_tot = {
        "trips": len(tr_rows),
        "diesel": round(sum(float(r["diesel_expense"]) for r in tr_rows), 2),
        "bhada": round(sum(float(r["bhada_amount"]) for r in tr_rows), 2),
        "net": round(sum(float(r["net_saving"]) for r in tr_rows), 2),
    }

    mada_rows = conn.execute(
        "SELECT * FROM mada_site_entries WHERE entry_date BETWEEN ? AND ? ORDER BY entry_date DESC, id DESC",
        (start_date, end_date),
    ).fetchall()
    mada_added = round(sum(float(r["amount"]) for r in mada_rows if r["entry_type"] == "Added"), 2)
    mada_exp = round(sum(float(r["amount"]) for r in mada_rows if r["entry_type"] != "Added"), 2)
    mada_tot = {
        "count": len(mada_rows),
        "added": mada_added,
        "expense": mada_exp,
        "balance": round(mada_added - mada_exp, 2),
    }

    total_income = round(plant_tot["sale_amount"] + tr_tot["bhada"] + mada_added, 2)
    total_expense = round(
        plant_tot["total_plant_cost"] + lab_tot["earned"] + daily_tot + tr_tot["diesel"] + mada_exp, 2
    )
    net_summary = round(total_income - total_expense, 2)

    return {
        "plant_rows": plant_rows,
        "plant_tot": plant_tot,
        "current_stock": current_stock,
        "opening_stock": opening_stock,
        "labour_report": labour_report,
        "lab_tot": lab_tot,
        "daily_rows": daily_rows,
        "daily_cash_in": daily_cash_in,
        "daily_tot": daily_tot,
        "daily_cash_balance": daily_cash_balance,
        "tr_rows": tr_rows,
        "tr_tot": tr_tot,
        "mada_rows": mada_rows,
        "mada_tot": mada_tot,
        "overall": {
            "total_income": total_income,
            "total_expense": total_expense,
            "net_summary": net_summary,
        },
    }


@app.route("/reports")
def reports_page():
    conn = get_db()
    start_date, end_date, preset = _get_date_range(request.args, default_preset="month")
    tab = request.args.get("tab", "summary")
    data = _gather_all_reports(conn, start_date, end_date)
    conn.close()
    return render_template(
        "reports.html",
        active_page="reports",
        start_date=start_date,
        end_date=end_date,
        preset=preset,
        tab=tab,
        data=data,
    )


@app.route("/export/<report_type>/<fmt>")
def export_report(report_type, fmt):
    """
    report_type: plant | labour_day | labour_summary | daily_expense | transport | full
    fmt: pdf | excel
    """
    conn = get_db()
    settings = get_settings(conn)
    biz_name = settings.get("business_name", "RS Construction")
    plant_biz_name = settings.get("plant_business_name") or "VR Construction"

    # Daily Attendance Sheet (Page 2 single day)
    if report_type == "labour_day":
        att_date = request.args.get("date") or date.today().isoformat()
        rows_db = conn.execute(
            """
            SELECT l.name, l.post, a.status, a.daily_rate, a.wage_earned, a.advance_paid, a.notes
            FROM labour_attendance a
            JOIN labours l ON l.id = a.labour_id
            WHERE a.att_date = ?
            ORDER BY l.id ASC
            """,
            (att_date,),
        ).fetchall()
        conn.close()

        st_map = {"P": "Present (P)", "H": "Half (H)", "A": "Absent (A)"}
        headers = ["Sr.", "Name (नाम)", "Post (पद)", "A / P (हाजरी)", "Daily Rate", "Wage Earned", "Advance (एडवांस)", "Notes"]
        ex_rows, pdf_rows = [], []
        t_wage = t_adv = 0.0
        for i, r in enumerate(rows_db, start=1):
            t_wage += float(r["wage_earned"])
            t_adv += float(r["advance_paid"])
            ex_rows.append([i, r["name"], r["post"], st_map.get(r["status"], r["status"]), float(r["daily_rate"]), float(r["wage_earned"]), float(r["advance_paid"]), r["notes"] or ""])
            pdf_rows.append([i, r["name"], r["post"], st_map.get(r["status"], r["status"]), fmt_rs(r["daily_rate"]), fmt_rs(r["wage_earned"]), fmt_rs(r["advance_paid"]), r["notes"] or "-"])

        if fmt == "excel":
            buf = build_excel_single(
                "Labour Attendance",
                f"{biz_name} — Labour Hisab (Attendance & Advance)",
                f"Date: {att_date}",
                headers,
                ex_rows,
                totals_row=["", "TOTAL", f"{len(ex_rows)} Workers", "", "", round(t_wage, 2), round(t_adv, 2), ""],
            )
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name=f"Labour_Hisab_{att_date}.xlsx")

        buf = build_pdf_report(
            biz_name,
            f"Labour Hisab — Attendance, Daily Pay & Advance ({att_date})",
            f"Total Workers Marked: {len(pdf_rows)}",
            headers,
            pdf_rows,
            totals_row=["", "TOTAL", f"{len(pdf_rows)} Workers", "-", "-", fmt_rs(t_wage), fmt_rs(t_adv), ""],
            is_landscape=True,
            col_weights=[0.6, 2.2, 1.8, 1.3, 1.1, 1.2, 1.2, 1.6],
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=f"Labour_Hisab_{att_date}.pdf")

    # Date-range reports
    start_date, end_date, _ = _get_date_range(request.args, default_preset="all")
    data = _gather_all_reports(conn, start_date, end_date)
    conn.close()
    period_str = f"Period: {start_date} to {end_date}" if start_date != "2000-01-01" else "Period: All Time"

    # PAGE 1: Plant Export
    if report_type == "plant":
        headers = [
            "Date",
            "Bricks Made (ईंट पथा)",
            "Labour Charge",
            "Rakhad (भस्सी)",
            "Bricks Sold (ईंट बिका)",
            "Sale Amt",
            "Cement IN (बोरी आया)",
            "Cement Used (उपयोग)",
            "Cement Stock (शेष सिमेंट)",
            "Cement Cost",
            "Other Exp",
            "Other Exp Detail (विवरण)",
            "Brick Stock (शेष ईंट)",
        ]
        pt = data["plant_tot"]
        ex_rows = [
            [r["entry_date"], r["bricks_made"], float(r["labour_charge"]), float(r["rakhad_cost"]), r["bricks_sold"], float(r["sale_amount"]), float(r.get("cement_bags_in") or 0), float(r["cement_bags"]), float(r.get("remaining_cement_stock") or 0), float(r["cement_cost"]), float(r["other_expense"]), r.get("other_expense_detail") or "", r["remaining_stock"]]
            for r in data["plant_rows"]
        ]
        pdf_rows = [
            [r["entry_date"], fmt_int(r["bricks_made"]), fmt_rs(r["labour_charge"]), fmt_rs(r["rakhad_cost"]), fmt_int(r["bricks_sold"]), fmt_rs(r["sale_amount"]), fmt_num(r.get("cement_bags_in") or 0), fmt_num(r["cement_bags"]), fmt_num(r.get("remaining_cement_stock") or 0), fmt_rs(r["cement_cost"]), fmt_rs(r["other_expense"]), r.get("other_expense_detail") or "-", fmt_int(r["remaining_stock"])]
            for r in data["plant_rows"]
        ]
        if fmt == "excel":
            buf = build_excel_single(
                "Bricks Plant Hisab",
                f"{plant_biz_name} — Bricks & Cement Plant Hisab",
                f"{period_str} | Brick Stock: {data['current_stock']:,} | Cement Stock: {pt['current_cement_stock']} Bags",
                headers,
                ex_rows,
                totals_row=["TOTAL", pt["bricks_made"], pt["labour_charge"], pt["rakhad_cost"], pt["bricks_sold"], pt["sale_amount"], pt["cement_bags_in"], pt["cement_bags"], pt["current_cement_stock"], pt["cement_cost"], pt["other_expense"], "", data["current_stock"]],
            )
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="VR_Construction_Bricks_Plant_Hisab.xlsx")

        buf = build_pdf_report(
            plant_biz_name,
            "Bricks & Cement Plant Hisab (ईंट व सिमेंट प्लान्ट हिसाब)",
            period_str,
            headers,
            pdf_rows,
            totals_row=["TOTAL", fmt_int(pt["bricks_made"]), fmt_rs(pt["labour_charge"]), fmt_rs(pt["rakhad_cost"]), fmt_int(pt["bricks_sold"]), fmt_rs(pt["sale_amount"]), fmt_num(pt["cement_bags_in"]), fmt_num(pt["cement_bags"]), fmt_num(pt["current_cement_stock"]), fmt_rs(pt["cement_cost"]), fmt_rs(pt["other_expense"]), "-", fmt_int(data["current_stock"])],
            summary_pairs=[
                ("Bricks Made / Sold", f"{fmt_int(pt['bricks_made'])} / {fmt_int(pt['bricks_sold'])} pcs"),
                ("Remaining Brick Stock", f"{fmt_int(data['current_stock'])} pcs"),
                ("Cement IN / Used", f"+{fmt_num(pt['cement_bags_in'])} / -{fmt_num(pt['cement_bags'])} bags"),
                ("Remaining Cement Stock", f"{fmt_num(pt['current_cement_stock'])} bags"),
                ("Total Plant Cost", fmt_rs(pt["total_plant_cost"])),
            ],
            is_landscape=True,
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="VR_Construction_Bricks_Plant_Hisab.pdf")

    # PAGE 2: Labour Summary Export
    if report_type == "labour_summary":
        headers = ["Sr.", "Name (नाम)", "Post (पद)", "Daily Rate", "Present (P)", "Half (H)", "Absent (A)", "Total Earned", "Total Advance/Paid", "Balance Due"]
        lt = data["lab_tot"]
        ex_rows = [
            [x["sr_no"], x["labour"]["name"], x["labour"]["post"], float(x["labour"]["daily_rate"]), x["bal"]["p_days"], x["bal"]["h_days"], x["bal"]["a_days"], x["bal"]["earned"], x["bal"]["total_paid"], x["bal"]["balance"]]
            for x in data["labour_report"]
        ]
        pdf_rows = [
            [x["sr_no"], x["labour"]["name"], x["labour"]["post"], fmt_rs(x["labour"]["daily_rate"]), x["bal"]["p_days"], x["bal"]["h_days"], x["bal"]["a_days"], fmt_rs(x["bal"]["earned"]), fmt_rs(x["bal"]["total_paid"]), fmt_rs(x["bal"]["balance"])]
            for x in data["labour_report"]
        ]
        if fmt == "excel":
            buf = build_excel_single(
                "Labour Summary",
                f"{biz_name} — Labour Hisab & Payroll Summary",
                period_str,
                headers,
                ex_rows,
                totals_row=["", "TOTAL", f"{len(ex_rows)} Workers", "", lt["p_days"], lt["h_days"], lt["a_days"], lt["earned"], lt["total_paid"], lt["balance"]],
            )
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="Labour_Hisab_Summary.xlsx")

        buf = build_pdf_report(
            biz_name,
            "Labour Hisab Summary (लेबर का हिसाब)",
            period_str,
            headers,
            pdf_rows,
            totals_row=["", "TOTAL", f"{len(pdf_rows)} Workers", "-", lt["p_days"], lt["h_days"], lt["a_days"], fmt_rs(lt["earned"]), fmt_rs(lt["total_paid"]), fmt_rs(lt["balance"])],
            is_landscape=True,
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="Labour_Hisab_Summary.pdf")

    # PAGE 3: Daily Expense + Cash IN Export
    if report_type == "daily_expense":
        headers = ["Date (तारीख)", "Type (प्रकार)", "Detail (विवरण)", "Payment Mode", "Notes", "Amount (रकम)"]
        ex_rows = [
            [
                r["exp_date"],
                "Cash IN (+)" if (r["entry_type"] or "Expense") == "Cash IN" else "Expense (-)",
                r["item_detail"],
                r["payment_mode"],
                r["notes"] or "",
                float(r["amount"]),
            ]
            for r in data["daily_rows"]
        ]
        pdf_rows = [
            [
                r["exp_date"],
                "Cash IN (+)" if (r["entry_type"] or "Expense") == "Cash IN" else "Expense (-)",
                r["item_detail"],
                r["payment_mode"],
                r["notes"] or "-",
                ("+" if (r["entry_type"] or "Expense") == "Cash IN" else "-") + fmt_rs(r["amount"]),
            ]
            for r in data["daily_rows"]
        ]
        tot_lbl = f"IN: {data['daily_cash_in']} | Exp: {data['daily_tot']}"
        if fmt == "excel":
            buf = build_excel_single(
                "Daily Expense",
                f"{biz_name} — Daily Kharcha & Cash IN Hisab",
                period_str,
                headers,
                ex_rows,
                totals_row=["TOTAL", f"IN: {data['daily_cash_in']}", f"Exp: {data['daily_tot']}", "", "Cash Balance", data["daily_cash_balance"]],
            )
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="Daily_Kharcha_Hisab.xlsx")
        buf = build_pdf_report(
            biz_name, "Daily Expense & Cash IN Hisab (डेली खर्चा हिसाब)", period_str, headers, pdf_rows,
            totals_row=["TOTAL", f"IN {fmt_rs(data['daily_cash_in'])}", f"Exp {fmt_rs(data['daily_tot'])}", "-", "Balance", fmt_rs(data["daily_cash_balance"])],
            summary_pairs=[
                ("Total Cash IN (+)", fmt_rs(data["daily_cash_in"])),
                ("Total Expense (-)", fmt_rs(data["daily_tot"])),
                ("Remaining Cash Balance", fmt_rs(data["daily_cash_balance"])),
            ],
            col_weights=[1.1, 1.1, 2.3, 1.0, 1.6, 1.3],
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="Daily_Kharcha_Hisab.pdf")

    # PAGE 4: Transport Export
    if report_type == "transport":
        headers = ["Date (तारीख)", "Vehicle (गाडी)", "Vehicle No.", "Diesel / Exp (डिजल खर्च)", "Bhada (भाडा)", "Net Saving (बचत)", "Notes"]
        tt = data["tr_tot"]
        ex_rows = [[r["trip_date"], r["vehicle_name"], r["vehicle_no"] or "", float(r["diesel_expense"]), float(r["bhada_amount"]), float(r["net_saving"]), r["notes"] or ""] for r in data["tr_rows"]]
        pdf_rows = [[r["trip_date"], r["vehicle_name"], r["vehicle_no"] or "-", fmt_rs(r["diesel_expense"]), fmt_rs(r["bhada_amount"]), fmt_rs(r["net_saving"]), r["notes"] or "-"] for r in data["tr_rows"]]
        if fmt == "excel":
            buf = build_excel_single("Vehicle Transport", f"{biz_name} — Vehicle & Transport Hisab", period_str, headers, ex_rows, totals_row=["TOTAL", f"{tt['trips']} Trips", "", tt["diesel"], tt["bhada"], tt["net"], ""])
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="Vehicle_Transport_Hisab.xlsx")
        buf = build_pdf_report(
            biz_name, "Vehicle & Transport Hisab (वाहन ट्रांसपोर्ट हिसाब)", period_str, headers, pdf_rows,
            totals_row=["TOTAL", f"{tt['trips']} Trips", "-", fmt_rs(tt["diesel"]), fmt_rs(tt["bhada"]), fmt_rs(tt["net"]), "-"],
            summary_pairs=[
                ("Total Trips", str(tt["trips"])),
                ("Total Bhada (भाडा)", fmt_rs(tt["bhada"])),
                ("Total Diesel / Exp", fmt_rs(tt["diesel"])),
                ("Net Saving (बचत)", fmt_rs(tt["net"])),
            ],
            is_landscape=True,
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="Vehicle_Transport_Hisab.pdf")

    # PAGE 5: Mada Side Expense Book Export
    if report_type == "mada_side":
        headers = ["Date (तारीख)", "Type (प्रकार)", "Details (विवरण)", "Added By / Name", "Mode", "Amount (रकम)", "Notes"]
        mt = data["mada_tot"]
        ex_rows = [[r["entry_date"], r["entry_type"], r["item_detail"], r["person_name"] or "", r["payment_mode"], float(r["amount"]), r["notes"] or ""] for r in data["mada_rows"]]
        pdf_rows = [[r["entry_date"], "Added (+)" if r["entry_type"] == "Added" else "Expense (-)", r["item_detail"], r["person_name"] or "-", r["payment_mode"], fmt_rs(r["amount"]), r["notes"] or "-"] for r in data["mada_rows"]]
        if fmt == "excel":
            buf = build_excel_single("Mada Side Hisab", f"{biz_name} — Mada साइड का हिसाब (Expense Book)", period_str, headers, ex_rows, totals_row=["TOTAL", f"Added: {mt['added']}", f"Exp: {mt['expense']}", "", "Balance", mt["balance"], ""])
            return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="Mada_Side_Hisab.xlsx")
        buf = build_pdf_report(
            biz_name, "Mada Side Hisab (Mada साइड का हिसाब)", period_str, headers, pdf_rows,
            totals_row=["TOTAL", f"Added {fmt_rs(mt['added'])}", f"Exp {fmt_rs(mt['expense'])}", "-", "Bal", fmt_rs(mt["balance"]), "-"],
            summary_pairs=[
                ("Total Cash Added (+)", fmt_rs(mt["added"])),
                ("Total Expense (-)", fmt_rs(mt["expense"])),
                ("Remaining Balance", fmt_rs(mt["balance"])),
            ],
            is_landscape=True,
        )
        return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="Mada_Side_Hisab.pdf")

    # FULL ALL-IN-ONE REPORT (6-Sheet Excel or Combined PDF)
    if fmt == "excel":
        buf = _build_full_all_in_one_buffer(biz_name, period_str, data, "excel")
        return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", as_attachment=True, download_name="Complete_Bricks_Plant_Report.xlsx")

    buf = _build_full_all_in_one_buffer(biz_name, period_str, data, "pdf")
    return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name="Complete_Bricks_Plant_Summary.pdf")


def _build_full_all_in_one_buffer(biz_name, period_str, data, fmt):
    """Build complete 6-sheet Excel workbook or summary PDF buffer for export & folder auto-sync."""
    pt, lt, tt, mt, ov = data["plant_tot"], data["lab_tot"], data["tr_tot"], data["mada_tot"], data["overall"]
    summary_ex = [
        ["1. Bricks Plant — Bricks Made (ईंट पथा)", pt["bricks_made"]],
        ["1. Bricks Plant — Bricks Sold (ईंट बिका)", pt["bricks_sold"]],
        ["1. Bricks Plant — Current Remaining Stock (शेष स्टाक)", data["current_stock"]],
        ["1. Bricks Plant — Making Labour Charge", pt["labour_charge"]],
        ["1. Bricks Plant — Rakhad / Bhassee Cost (भस्सी राखड़)", pt["rakhad_cost"]],
        ["1. Bricks Plant — Cement Bags IN (बोरी आया)", pt["cement_bags_in"]],
        ["1. Bricks Plant — Cement Bags Used (उपयोग)", pt["cement_bags"]],
        ["1. Bricks Plant — Remaining Cement Stock (शेष सिमेंट)", pt["current_cement_stock"]],
        ["1. Bricks Plant — Cement Cost + Other Expense", round(pt["cement_cost"] + pt["other_expense"], 2)],
        ["1. Bricks Plant — Brick Sale Amount Received", pt["sale_amount"]],
        ["2. Labour — Total Wages Earned", lt["earned"]],
        ["2. Labour — Total Advance / Paid", lt["total_paid"]],
        ["2. Labour — Net Balance Due", lt["balance"]],
        ["3. Daily Cash IN (+)", data["daily_cash_in"]],
        ["3. Daily Expenses Total (- डेली खर्चा)", data["daily_tot"]],
        ["3. Daily Cash Balance (शेष कैश)", data["daily_cash_balance"]],
        ["4. Transport — Total Bhada (भाडा)", tt["bhada"]],
        ["4. Transport — Total Diesel / Expense", tt["diesel"]],
        ["4. Transport — Net Vehicle Saving (बचत)", tt["net"]],
        ["5. Mada Side — Cash Added (+)", mt["added"]],
        ["5. Mada Side — Expense (-)", mt["expense"]],
        ["5. Mada Side — Balance", mt["balance"]],
        ["OVERALL — Total Income (Sales + Bhada + Mada Added)", ov["total_income"]],
        ["OVERALL — Total Costs (Plant + Labour + Daily + Diesel + Mada Exp)", ov["total_expense"]],
        ["OVERALL — Net Balance / Profit", ov["net_summary"]],
    ]

    if fmt == "excel":
        sheets = [
            {
                "sheet_name": "Overall Summary",
                "title": f"{biz_name} — Complete Business Summary",
                "subtitle": period_str,
                "headers": ["Account / Metric", "Value"],
                "rows": summary_ex,
                "col_widths": [54, 20],
            },
            {
                "sheet_name": "1. Bricks Plant",
                "title": f"{biz_name} — Bricks Plant Hisab",
                "subtitle": period_str,
                "headers": ["Date", "Bricks Made", "Labour Charge", "Rakhad", "Bricks Sold", "Sale Amt", "Cement IN", "Cement Used", "Cement Stock", "Cement Cost", "Other Exp", "Other Exp Detail", "Brick Stock"],
                "rows": [[r["entry_date"], r["bricks_made"], float(r["labour_charge"]), float(r["rakhad_cost"]), r["bricks_sold"], float(r["sale_amount"]), float(r.get("cement_bags_in") or 0), float(r["cement_bags"]), float(r.get("remaining_cement_stock") or 0), float(r["cement_cost"]), float(r["other_expense"]), r.get("other_expense_detail") or "", r["remaining_stock"]] for r in data["plant_rows"]],
                "totals_row": ["TOTAL", pt["bricks_made"], pt["labour_charge"], pt["rakhad_cost"], pt["bricks_sold"], pt["sale_amount"], pt["cement_bags_in"], pt["cement_bags"], pt["current_cement_stock"], pt["cement_cost"], pt["other_expense"], "", data["current_stock"]],
            },
            {
                "sheet_name": "2. Labour Hisab",
                "title": f"{biz_name} — Labour Hisab Summary",
                "subtitle": period_str,
                "headers": ["Sr.", "Name", "Post", "Daily Rate", "P", "H", "A", "Earned", "Advance/Paid", "Balance"],
                "rows": [[x["sr_no"], x["labour"]["name"], x["labour"]["post"], float(x["labour"]["daily_rate"]), x["bal"]["p_days"], x["bal"]["h_days"], x["bal"]["a_days"], x["bal"]["earned"], x["bal"]["total_paid"], x["bal"]["balance"]] for x in data["labour_report"]],
                "totals_row": ["", "TOTAL", "", "", lt["p_days"], lt["h_days"], lt["a_days"], lt["earned"], lt["total_paid"], lt["balance"]],
            },
            {
                "sheet_name": "3. Daily Expense",
                "title": f"{biz_name} — Daily Expense & Cash IN Hisab",
                "subtitle": period_str,
                "headers": ["Date", "Type", "Detail", "Mode", "Notes", "Amount"],
                "rows": [[r["exp_date"], (r["entry_type"] or "Expense"), r["item_detail"], r["payment_mode"], r["notes"] or "", float(r["amount"])] for r in data["daily_rows"]],
                "totals_row": ["TOTAL", f"IN: {data['daily_cash_in']}", f"Exp: {data['daily_tot']}", "", "Balance", data["daily_cash_balance"]],
            },
            {
                "sheet_name": "4. Transport",
                "title": f"{biz_name} — Vehicle & Transport Hisab",
                "subtitle": period_str,
                "headers": ["Date", "Vehicle", "Vehicle No.", "Diesel/Exp", "Bhada", "Net Saving", "Notes"],
                "rows": [[r["trip_date"], r["vehicle_name"], r["vehicle_no"] or "", float(r["diesel_expense"]), float(r["bhada_amount"]), float(r["net_saving"]), r["notes"] or ""] for r in data["tr_rows"]],
                "totals_row": ["TOTAL", f"{tt['trips']} Trips", "", tt["diesel"], tt["bhada"], tt["net"], ""],
            },
            {
                "sheet_name": "5. Mada Side",
                "title": f"{biz_name} — Mada साइड का हिसाब",
                "subtitle": period_str,
                "headers": ["Date", "Type", "Detail", "Name / Added By", "Mode", "Amount", "Notes"],
                "rows": [[r["entry_date"], r["entry_type"], r["item_detail"], r["person_name"] or "", r["payment_mode"], float(r["amount"]), r["notes"] or ""] for r in data["mada_rows"]],
                "totals_row": ["TOTAL", f"Added: {mt['added']}", f"Exp: {mt['expense']}", "", "Balance", mt["balance"], ""],
            },
        ]
        return build_excel_multi(sheets)

    pdf_sum_rows = [[m, fmt_int(v) if ("Bricks" in m or "Stock" in m or "Bags" in m) else fmt_rs(v)] for m, v in summary_ex]
    return build_pdf_report(
        biz_name,
        "Complete Business Summary Report (All 4 Accounts)",
        period_str,
        ["Account / Business Metric", "Quantity / Amount"],
        pdf_sum_rows,
        summary_pairs=[
            ("Remaining Brick Stock", f"{fmt_int(data['current_stock'])} pcs"),
            ("Total Income", fmt_rs(ov["total_income"])),
            ("Total Expenses", fmt_rs(ov["total_expense"])),
            ("Net Balance", fmt_rs(ov["net_summary"])),
        ],
        col_weights=[3.2, 1.4],
    )


def _provide_sync_export_bytes():
    conn = get_db()
    try:
        settings = get_settings(conn)
        biz_name = settings.get("business_name", "RS Construction")
        data = _gather_all_reports(conn, "2000-01-01", "2099-12-31")
        ex_buf = _build_full_all_in_one_buffer(biz_name, "All Records (Auto-Synced Backup)", data, "excel")
        pdf_buf = _build_full_all_in_one_buffer(biz_name, "All Records (Auto-Synced Backup)", data, "pdf")
        return ex_buf.getvalue(), pdf_buf.getvalue()
    finally:
        conn.close()


sync_manager.set_export_provider(_provide_sync_export_bytes)


@app.after_request
def _schedule_folder_sync_on_write(response):
    if request.method == "POST":
        path = request.path or ""
        if any(path.startswith(p) for p in ("/plant", "/labour", "/daily-expense", "/transport", "/mada-side", "/settings", "/load-demo", "/backup/restore", "/backup/clear-all")):
            sync_manager.trigger_debounced_sync()
            relay_manager.mark_dirty()
        elif any(path.startswith(p) for p in ("/users", "/change-password")):
            relay_manager.mark_dirty()
    return response


# ---------------------------------------------------------------------------
# LOCAL SQLITE BACKUP, RESTORE & SETTINGS
# ---------------------------------------------------------------------------
@app.route("/backup")
def backup_page():
    backups = list_backups()
    db_size_kb = round(os.path.getsize(DB_PATH) / 1024, 1) if os.path.exists(DB_PATH) else 0
    return render_template(
        "backup.html",
        active_page="backup",
        backups=backups,
        db_path=DB_PATH,
        backup_dir=BACKUP_DIR,
        db_size_kb=db_size_kb,
        sync_cfg=sync_manager.get_config(),
    )


@app.route("/backup/sync-settings", methods=["POST"])
def backup_sync_settings():
    local_dir = (request.form.get("local_sync_dir") or "").strip()
    gdrive_dir = (request.form.get("gdrive_sync_dir") or "").strip()
    auto_enabled = request.form.get("auto_sync_enabled") == "1"
    sync_manager.save_config(local_sync_dir=local_dir, gdrive_sync_dir=gdrive_dir, auto_sync_enabled=auto_enabled)
    res = sync_manager.sync_now(include_dated=True)
    if res["ok"]:
        flash(f"Sync folders saved & complete backup synced! ({', '.join(res['synced'])})", "success")
    elif res["errors"]:
        flash(f"Sync settings saved. Note: {'; '.join(res['errors'])}", "info")
    else:
        flash("Auto-Sync settings saved!", "success")
    return redirect(url_for("backup_page"))


@app.route("/backup/sync-now", methods=["POST"])
def backup_sync_now():
    res = sync_manager.sync_now(include_dated=True)
    if res["ok"]:
        flash(f"All business data (DB + Excel + PDF) synced to: {', '.join(res['synced'])}", "success")
    else:
        flash("Sync failed: " + ("; ".join(res["errors"]) or "Configure Local or Google Drive folder first."), "error")
    return redirect(url_for("backup_page"))


@app.route("/api/backup/pick-folder", methods=["POST"])
def api_backup_pick_folder():
    data = request.get_json(silent=True) or {}
    init_dir = (data.get("initial_dir") or "").strip()
    title = (data.get("title") or "Select Auto-Sync Folder").strip()
    selected = pick_folder_dialog(initial_dir=init_dir, title=title)
    return jsonify({"ok": bool(selected), "path": selected})


@app.route("/backup/create", methods=["POST"])
def backup_create():
    fname, _ = create_backup(prefix="manual_backup")
    flash(f"Local SQLite backup saved: {fname}", "success")
    return redirect(url_for("backup_page"))


@app.route("/backup/download-live")
def backup_download_live():
    fname, fpath = create_backup(prefix="download")
    return send_file(fpath, mimetype="application/octet-stream", as_attachment=True, download_name=fname)


@app.route("/backup/download/<filename>")
def backup_download_file(filename):
    safe = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe)
    if not os.path.exists(fpath) or not safe.endswith(".db"):
        flash("Backup file not found.", "error")
        return redirect(url_for("backup_page"))
    return send_file(fpath, mimetype="application/octet-stream", as_attachment=True, download_name=safe)


@app.route("/backup/restore/<filename>", methods=["POST"])
def backup_restore_local(filename):
    safe = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe)
    if not os.path.exists(fpath) or not safe.endswith(".db"):
        flash("Backup file not found.", "error")
        return redirect(url_for("backup_page"))
    try:
        restore_backup_from_path(fpath)
        flash(f"Database restored from '{safe}' (previous data safely backed up first).", "success")
    except Exception as ex:
        flash(f"Restore failed: {ex}", "error")
    return redirect(url_for("backup_page"))


@app.route("/backup/restore-upload", methods=["POST"])
def backup_restore_upload():
    uploaded = request.files.get("db_file")
    if not uploaded or not uploaded.filename.endswith(".db"):
        flash("Please choose a valid .db SQLite backup file.", "error")
        return redirect(url_for("backup_page"))
    fd, tmp_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        uploaded.save(tmp_path)
        restore_backup_from_path(tmp_path)
        flash("Database restored from uploaded backup file!", "success")
    except Exception as ex:
        flash(f"Restore failed: {ex}", "error")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    return redirect(url_for("backup_page"))


@app.route("/backup/delete/<filename>", methods=["POST"])
def backup_delete(filename):
    safe = os.path.basename(filename)
    fpath = os.path.join(BACKUP_DIR, safe)
    if os.path.exists(fpath) and safe.endswith(".db"):
        os.remove(fpath)
        flash(f"Backup '{safe}' deleted.", "info")
    return redirect(url_for("backup_page"))


@app.route("/backup/bulk-delete", methods=["POST"])
def backup_bulk_delete():
    names = request.form.getlist("backup_files")
    deleted = 0
    for name in names:
        safe = os.path.basename(name)
        fpath = os.path.join(BACKUP_DIR, safe)
        if os.path.exists(fpath) and safe.endswith(".db"):
            os.remove(fpath)
            deleted += 1
    if deleted:
        flash(f"{deleted} backup files deleted.", "info")
    return redirect(url_for("backup_page"))


@app.route("/backup/clear-all", methods=["POST"])
def backup_clear_all():
    create_backup(prefix="before_clear_safety")
    clear_all_data()
    flash("All records cleared for a fresh start! (A safety backup was saved automatically.)", "info")
    return redirect(url_for("dashboard"))


@app.route("/settings/save", methods=["POST"])
def settings_save():
    conn = get_db()
    for field in ("business_name", "plant_business_name", "owner_name", "phone", "address"):
        val = (request.form.get(field) or "").strip()
        if val:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (field, val))
    conn.commit()
    conn.close()
    flash("Business settings saved!", "success")
    return redirect(url_for("backup_page"))


# ---------------------------------------------------------------------------
# IN-APP SOFTWARE UPDATE ROUTES & API
# ---------------------------------------------------------------------------
@app.route("/updates")
def updates_page():
    return render_template(
        "updates.html",
        active_page="updates",
        update_info=check_for_updates(),
        app_version=APP_VERSION,
    )


@app.route("/api/updates/check")
def api_updates_check():
    return jsonify(check_for_updates())


@app.route("/api/updates/download", methods=["POST"])
def api_updates_download():
    payload = request.get_json(silent=True) or {}
    download_url = (payload.get("download_url") or "").strip()
    version_str = (payload.get("version") or "").strip()

    if not download_url or not version_str:
        info = check_for_updates()
        download_url = download_url or info.get("download_url", "")
        version_str = version_str or info.get("latest_version", APP_VERSION)

    ok, msg = start_update_download(download_url, version_str)
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


@app.route("/api/updates/status")
def api_updates_status():
    return jsonify(get_download_status())


@app.route("/api/updates/install", methods=["POST"])
def api_updates_install():
    payload = request.get_json(silent=True) or {}
    silent = bool(payload.get("silent", False))
    ok, msg = trigger_installer_execution(silent=silent)
    return jsonify({"success": ok, "message": msg}), (200 if ok else 400)


# ---------------------------------------------------------------------------
# 15-DAY DEMO TRIAL & LICENSE ACTIVATION
# ---------------------------------------------------------------------------
@app.route("/trial-expired")
def trial_expired_page():
    st = get_trial_status()
    if st.get("is_valid", True):
        return redirect(url_for("dashboard"))
    return render_template("trial_expired.html", trial=st)


@app.route("/api/trial/status")
def api_trial_status():
    return jsonify(get_trial_status())


@app.route("/api/trial/activate", methods=["POST"])
def api_trial_activate():
    payload = request.get_json(silent=True)
    key = payload.get("license_key", "") if isinstance(payload, dict) else (request.form.get("license_key") or "")
    ok, msg = activate_license_key(key)
    if payload is not None:
        return jsonify({"success": ok, "message": msg, "trial": get_trial_status()}), (200 if ok else 400)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("dashboard" if ok else "trial_expired_page"))


# ---------------------------------------------------------------------------
# USER AUTHENTICATION & ACCESS CONTROL (Custom User ID, Password & Permissions)
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login_page():
    conn = get_db()
    settings = get_settings(conn)
    show_default_hint = settings.get("admin_setup_done", "0") != "1"

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        user = conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
        conn.close()

        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid Staff / Admin ID or Password. Please try again.", "error")
            return render_template("login.html", show_default_hint=show_default_hint)

        if not user["is_active"]:
            flash("This Staff account has been disabled by Admin.", "error")
            return render_template("login.html", show_default_hint=show_default_hint)

        session.clear()
        session["user_id"] = user["id"]
        next_url = request.args.get("next") or ""
        if next_url and next_url.startswith("/") and not next_url.startswith("/login"):
            return redirect(next_url)
        return redirect(_first_allowed_url(user))

    conn.close()
    return render_template("login.html", show_default_hint=show_default_hint)


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("login_page"))


@app.route("/change-password", methods=["POST"])
def change_my_password():
    uid = session.get("user_id")
    if not uid:
        return redirect(url_for("login_page"))
    new_username = (request.form.get("new_username") or "").strip()
    new_pw = (request.form.get("new_password") or "").strip()
    cur_pw = request.form.get("current_password") or ""

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    if not user or not check_password_hash(user["password_hash"], cur_pw):
        conn.close()
        flash("Current password is incorrect.", "error")
        return redirect(request.referrer or url_for("dashboard"))

    if new_username and user["role"] == "admin":
        dup = conn.execute(
            "SELECT id FROM users WHERE LOWER(username)=LOWER(?) AND id != ?", (new_username, uid)
        ).fetchone()
        if dup:
            conn.close()
            flash("User ID already exists.", "error")
            return redirect(request.referrer or url_for("users_page"))
        conn.execute("UPDATE users SET username = ? WHERE id = ?", (new_username, uid))

    if new_pw:
        conn.execute(
            "UPDATE users SET password_hash = ?, plain_pass = ? WHERE id = ?",
            (generate_password_hash(new_pw), new_pw, uid),
        )

    if user["role"] == "admin":
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_setup_done', '1')")

    conn.commit()
    conn.close()
    flash("Your login ID / password updated successfully!", "success")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/users")
def users_page():
    conn = get_db()
    users = conn.execute("SELECT * FROM users ORDER BY role DESC, id ASC").fetchall()
    last_id = session.pop("last_shared_staff_id", None)
    last_staff = None
    if last_id:
        last_staff = conn.execute("SELECT * FROM users WHERE id = ?", (last_id,)).fetchone()
    conn.close()
    mod_labels = {k: lbl for k, lbl, _ in ALL_PAGE_MODULES}
    return render_template(
        "users.html",
        active_page="users",
        users=users,
        last_staff=last_staff,
        mod_labels=mod_labels,
        fb_status=relay_manager.get_status(),
        share_status=tunnel_manager.get_status(),
    )


@app.route("/users/add", methods=["POST"])
def users_add():
    username = (request.form.get("username") or "").strip()
    password = (request.form.get("password") or "").strip()
    full_name = (request.form.get("full_name") or "").strip()
    phone = (request.form.get("phone") or "").strip()
    role = request.form.get("role") if request.form.get("role") in ("admin", "user") else "user"
    pages = [p.strip() for p in request.form.getlist("allowed_pages") if p.strip()]

    if not username or not password:
        flash("Staff ID and Password are required.", "error")
        return redirect(url_for("users_page"))

    if role == "admin":
        allowed_str = ",".join([m[0] for m in ALL_PAGE_MODULES] + ["users"])
    else:
        if not pages:
            flash("Please select at least one page access permission for this staff.", "error")
            return redirect(url_for("users_page"))
        allowed_str = ",".join(pages)

    conn = get_db()
    try:
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, full_name, phone, plain_pass, role, allowed_pages, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (username, generate_password_hash(password), full_name or username, phone, password, role, allowed_str),
        )
        new_id = cur.lastrowid
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_setup_done', '1')")
        conn.commit()
        session["last_shared_staff_id"] = new_id
        flash(f"Staff '{username}' created! Neeche WhatsApp button se App Link, ID & Password share karein.", "success")
    except Exception:
        flash(f"Staff ID '{username}' already exists. Choose a different ID.", "error")
    finally:
        conn.close()
    return redirect(url_for("users_page"))


@app.route("/users/<int:user_id>/edit", methods=["POST"])
def users_edit(user_id):
    username = (request.form.get("username") or "").strip()
    full_name = (request.form.get("full_name") or "").strip()
    phone = (request.form.get("phone") or "").strip()
    new_password = (request.form.get("new_password") or "").strip()
    role = request.form.get("role") if request.form.get("role") in ("admin", "user") else "user"
    is_active = 1 if request.form.get("is_active") == "1" else 0
    pages = [p.strip() for p in request.form.getlist("allowed_pages") if p.strip()]

    if user_id == session.get("user_id") and is_active == 0:
        flash("You cannot disable your own currently logged-in account.", "error")
        return redirect(url_for("users_page"))

    if role == "admin":
        allowed_str = ",".join([m[0] for m in ALL_PAGE_MODULES] + ["users"])
    else:
        if not pages:
            flash("Please select at least one page access for this staff.", "error")
            return redirect(url_for("users_page"))
        allowed_str = ",".join(pages)

    conn = get_db()
    dup = conn.execute(
        "SELECT id FROM users WHERE LOWER(username)=LOWER(?) AND id != ?", (username, user_id)
    ).fetchone()
    if dup:
        conn.close()
        flash("Another staff member already has this Staff ID.", "error")
        return redirect(url_for("users_page"))

    conn.execute(
        "UPDATE users SET username=?, full_name=?, phone=?, role=?, allowed_pages=?, is_active=? WHERE id=?",
        (username, full_name or username, phone, role, allowed_str, is_active, user_id),
    )
    if new_password:
        conn.execute(
            "UPDATE users SET password_hash=?, plain_pass=? WHERE id=?",
            (generate_password_hash(new_password), new_password, user_id),
        )
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_setup_done', '1')")
    conn.commit()
    conn.close()
    session["last_shared_staff_id"] = user_id
    flash(f"Staff '{username}' access & credentials updated!", "success")
    return redirect(url_for("users_page"))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
def users_delete(user_id):
    if user_id == session.get("user_id"):
        flash("You cannot delete your own logged-in account.", "error")
        return redirect(url_for("users_page"))
    conn = get_db()
    row = conn.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if row:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        flash(f"Staff '{row['username']}' deleted.", "info")
    conn.close()
    return redirect(url_for("users_page"))


@app.route("/users/bulk-delete", methods=["POST"])
def users_bulk_delete():
    me_id = session.get("user_id")
    ids = [_i(x) for x in request.form.getlist("user_ids") if _i(x) > 0 and _i(x) != me_id]
    if ids:
        conn = get_db()
        placeholders = ",".join("?" for _ in ids)
        conn.execute(f"DELETE FROM users WHERE id IN ({placeholders})", ids)
        conn.commit()
        conn.close()
        flash(f"{len(ids)} staff account(s) deleted.", "info")
    return redirect(url_for("users_page"))


# ---------------------------------------------------------------------------
# PWA SHELL, EMPLOYEE PORTAL & FIREBASE RELAY APIs
# ---------------------------------------------------------------------------
_PWA_DIR = os.path.join(_BASE_BUNDLE_DIR, "employee_pwa")


@app.route("/manifest.webmanifest")
def pwa_manifest():
    manifest = {
        "name": "RS Construction — Bricks & Expense Manager",
        "short_name": "RS Construction",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": "#FDFBF7",
        "theme_color": "#C2410C",
        "icons": [
            {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    return Response(json.dumps(manifest), mimetype="application/manifest+json")


@app.route("/sw.js")
def pwa_service_worker():
    return send_from_directory(os.path.join(_BASE_BUNDLE_DIR, "static"), "sw.js", mimetype="application/javascript")


@app.route("/employee-app")
@app.route("/employee-app/")
def employee_pwa_index():
    return send_from_directory(_PWA_DIR, "index.html")


@app.route("/employee-app/<path:filename>")
def employee_pwa_assets(filename):
    if filename == "firebase-config.js":
        cfg = relay_manager.get_config()
        js = (
            "window.RS_FIREBASE_CONFIG = "
            + json.dumps(
                {
                    "projectId": cfg.get("firebase_project_id", ""),
                    "rtdbUrl": cfg.get("firebase_rtdb_url", ""),
                }
            )
            + ";\n"
        )
        return Response(js, mimetype="application/javascript")
    return send_from_directory(_PWA_DIR, filename)


@app.route("/api/pwa/rpc", methods=["POST"])
def api_pwa_rpc():
    payload = request.get_json(silent=True) or {}
    return jsonify(relay_manager.handle_rpc(payload))


@app.route("/users/firebase", methods=["POST"])
def users_firebase_save():
    pid = (request.form.get("firebase_project_id") or "").strip()
    rtdb = (request.form.get("firebase_rtdb_url") or "").strip()
    pwa = (request.form.get("firebase_pwa_url") or "").strip()
    cfg = relay_manager.save_config(project_id=pid, rtdb_url=rtdb, pwa_url=pwa)
    # Keep local employee_pwa/firebase-config.js & .firebaserc in sync when running from workspace
    try:
        if os.path.isdir(_PWA_DIR):
            cfg_js = (
                "window.RS_FIREBASE_CONFIG = "
                + json.dumps(
                    {
                        "projectId": cfg.get("firebase_project_id", ""),
                        "rtdbUrl": cfg.get("firebase_rtdb_url", ""),
                    },
                    indent=2,
                )
                + ";\n"
            )
            with open(os.path.join(_PWA_DIR, "firebase-config.js"), "w", encoding="utf-8") as f:
                f.write(cfg_js)
            if cfg.get("firebase_project_id"):
                with open(os.path.join(_PWA_DIR, ".firebaserc"), "w", encoding="utf-8") as f:
                    json.dump({"projects": {"default": cfg["firebase_project_id"]}}, f, indent=2)
    except Exception:
        pass
    relay_manager.start_background_sync(interval_seconds=2.5)
    flash("Firebase Employee PWA connection settings saved!", "success")
    return redirect(url_for("users_page"))


@app.route("/api/firebase/test", methods=["POST"])
def api_firebase_test():
    data = request.get_json(silent=True) or {}
    return jsonify(relay_manager.test_connection(data.get("rtdb_url", "")))


@app.route("/api/share/status")
def api_share_status():
    return jsonify(tunnel_manager.get_status())


@app.route("/api/share/start", methods=["POST"])
def api_share_start():
    return jsonify(tunnel_manager.start())


@app.route("/api/share/stop", methods=["POST"])
def api_share_stop():
    return jsonify(tunnel_manager.stop())


if __name__ == "__main__":
    if os.environ.get("RS_DISABLE_BG_RELAY") != "1" and os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        relay_manager.start_background_sync(interval_seconds=2.5)
    app.run(host="0.0.0.0", port=5000, debug=True)
