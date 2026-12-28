import json
import os
import sys
import time
import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file

import version as app_version
import updater
import license_manager
from costing_engine import calculate_product_metrics, build_profit_tiers, safe_float, safe_int
from exports import (
    generate_costing_excel,
    generate_costing_pdf,
    generate_generic_table_excel,
    generate_generic_table_pdf,
)

LAST_HEARTBEAT = time.time()

# PyInstaller-safe paths:
# When installed as EXE, client DB lives in %LOCALAPPDATA%\AmpackRigidPro\rigid_pro.db
# (completely separate from %LOCALAPPDATA%\Programs\Ampack Rigid Pro\) so updates
# overwrite ONLY the app files and NEVER wipe client data.
if getattr(sys, "frozen", False):
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    APP_DATA_DIR = updater.get_app_data_dir()
    DB_PATH = os.path.join(APP_DATA_DIR, "rigid_pro.db")
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DB_PATH = os.path.join(BASE_DIR, "rigid_pro.db")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    # 1. Raw Material (Dana) Master
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dana_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            grade_type TEXT NOT NULL DEFAULT 'Virgin',
            rate_per_kg REAL NOT NULL DEFAULT 145.0,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 2. Pouch & Bori (Packaging) Master
    cur.execute("""
        CREATE TABLE IF NOT EXISTS packaging_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            pouch_size TEXT NOT NULL DEFAULT '8 X 10',
            pouch_weight_gm REAL NOT NULL DEFAULT 4.5,
            pouch_rate_kg REAL NOT NULL DEFAULT 285.0,
            bori_cost_per_bag REAL NOT NULL DEFAULT 15.0,
            freight_cost_per_bag REAL NOT NULL DEFAULT 20.0,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 3. Machine & Overhead Master
    cur.execute("""
        CREATE TABLE IF NOT EXISTS machine_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            machine_investment REAL NOT NULL DEFAULT 2500000.0,
            default_machines INTEGER NOT NULL DEFAULT 6,
            electricity_per_machine REAL NOT NULL DEFAULT 50000.0,
            packing_helpers_count INTEGER NOT NULL DEFAULT 6,
            helper_salary REAL NOT NULL DEFAULT 14000.0,
            operator_cost REAL NOT NULL DEFAULT 10000.0,
            rent_per_machine REAL NOT NULL DEFAULT 13000.0,
            sealing_loading_labour REAL NOT NULL DEFAULT 10000.0,
            interest_cc_limit REAL NOT NULL DEFAULT 10000.0,
            misc_overheads REAL NOT NULL DEFAULT 15000.0,
            notes TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 4. Product Master (Rigid Items)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            color TEXT NOT NULL DEFAULT 'BIO',
            piece_weight_gm REAL NOT NULL DEFAULT 2.1,
            virgin_dana_id INTEGER,
            virgin_qty_kg REAL NOT NULL DEFAULT 25.0,
            semi_dana_id INTEGER,
            semi_qty_kg REAL NOT NULL DEFAULT 25.0,
            mould_cavity INTEGER NOT NULL DEFAULT 24,
            strokes_per_min REAL NOT NULL DEFAULT 4.5,
            shift_hours REAL NOT NULL DEFAULT 10.5,
            shifts_per_day INTEGER NOT NULL DEFAULT 2,
            working_days_month INTEGER NOT NULL DEFAULT 25,
            wastage_pct REAL NOT NULL DEFAULT 0.0,
            pcs_per_packet INTEGER NOT NULL DEFAULT 45,
            packets_per_bag INTEGER NOT NULL DEFAULT 70,
            packaging_id INTEGER,
            machine_id INTEGER,
            no_of_machines INTEGER NOT NULL DEFAULT 6,
            gst_pct REAL NOT NULL DEFAULT 12.0,
            selected_selling_price REAL DEFAULT 0.0,
            profit_min INTEGER NOT NULL DEFAULT 50000,
            profit_max INTEGER NOT NULL DEFAULT 200000,
            profit_step INTEGER NOT NULL DEFAULT 25000,
            hidden_profit_tiers TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 5. Saved Costings Register
    cur.execute("""
        CREATE TABLE IF NOT EXISTS saved_costings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            color TEXT DEFAULT 'BIO',
            piece_weight_gm REAL DEFAULT 2.1,
            blended_dana_rate_kg REAL DEFAULT 127.5,
            per_packet_cost_to_us REAL DEFAULT 0.0,
            selling_price REAL DEFAULT 0.0,
            per_packet_profit REAL DEFAULT 0.0,
            monthly_profit REAL DEFAULT 0.0,
            monthly_roi_pct REAL DEFAULT 0.0,
            annual_roi_pct REAL DEFAULT 0.0,
            no_of_machines INTEGER DEFAULT 6,
            party_notes TEXT DEFAULT '',
            snapshot_json TEXT NOT NULL,
            saved_date TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)

    # Seed exact initial data from user's Dessert Spoon Excel ONLY if database is brand new
    has_dana = cur.execute("SELECT COUNT(*) FROM dana_masters").fetchone()[0]
    has_prod = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    if has_dana == 0 and has_prod == 0:
        cur.execute(
            "INSERT INTO dana_masters (name, grade_type, rate_per_kg, notes) VALUES (?, ?, ?, ?)",
            ("BIO Virgin Dana", "Virgin", 145.0, "Primary virgin plastic granules"),
        )
        virgin_id = cur.lastrowid

        cur.execute(
            "INSERT INTO dana_masters (name, grade_type, rate_per_kg, notes) VALUES (?, ?, ?, ?)",
            ("BIO Semi Dana", "Semi", 110.0, "Semi-virgin / reprocessed blend"),
        )
        semi_id = cur.lastrowid

        cur.execute(
            """INSERT INTO packaging_masters
               (name, pouch_size, pouch_weight_gm, pouch_rate_kg, bori_cost_per_bag, freight_cost_per_bag, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            ("Dessert Spoon 8x10 Pouch & Bori", "8 X 10", 4.5, 285.0, 15.0, 20.0, "Standard cutlery pouch + bori + freight"),
        )
        pkg_id = cur.lastrowid

        cur.execute(
            """INSERT INTO machine_masters
               (name, machine_investment, default_machines, electricity_per_machine,
                packing_helpers_count, helper_salary, operator_cost, rent_per_machine,
                sealing_loading_labour, interest_cc_limit, misc_overheads, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "Standard Injection Moulding (25L)",
                2500000.0,
                6,
                50000.0,
                6,
                14000.0,
                10000.0,
                13000.0,
                10000.0,
                10000.0,
                15000.0,
                "6-machine plant standard per-machine overhead split",
            ),
        )
        mach_id = cur.lastrowid

        cur.execute(
            """INSERT INTO products
               (name, color, piece_weight_gm, virgin_dana_id, virgin_qty_kg, semi_dana_id, semi_qty_kg,
                mould_cavity, strokes_per_min, shift_hours, shifts_per_day, working_days_month, wastage_pct,
                pcs_per_packet, packets_per_bag, packaging_id, machine_id, no_of_machines, gst_pct,
                selected_selling_price, profit_min, profit_max, profit_step)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                "DESSERT SPOON",
                "BIO",
                2.1,
                virgin_id,
                25.0,
                semi_id,
                25.0,
                24,
                4.5,
                10.5,
                2,
                25,
                0.0,
                45,
                70,
                pkg_id,
                mach_id,
                6,
                12.0,
                0.0,
                50000,
                200000,
                25000,
            ),
        )

    conn.commit()
    conn.close()

    try:
        updater.cleanup_temp_updates()
    except Exception:
        pass


def _load_product_metrics(conn, product_row, custom_selling_price=None, custom_target_profit=None):
    p = dict(product_row)
    v_dana = None
    if p.get("virgin_dana_id"):
        r = conn.execute("SELECT * FROM dana_masters WHERE id = ?", (p["virgin_dana_id"],)).fetchone()
        if r:
            v_dana = dict(r)
    s_dana = None
    if p.get("semi_dana_id"):
        r = conn.execute("SELECT * FROM dana_masters WHERE id = ?", (p["semi_dana_id"],)).fetchone()
        if r:
            s_dana = dict(r)
    pkg = None
    if p.get("packaging_id"):
        r = conn.execute("SELECT * FROM packaging_masters WHERE id = ?", (p["packaging_id"],)).fetchone()
        if r:
            pkg = dict(r)
    mach = None
    if p.get("machine_id"):
        r = conn.execute("SELECT * FROM machine_masters WHERE id = ?", (p["machine_id"],)).fetchone()
        if r:
            mach = dict(r)

    return calculate_product_metrics(
        product=p,
        virgin_dana=v_dana,
        semi_dana=s_dana,
        packaging=pkg,
        machine=mach,
        custom_selling_price=custom_selling_price,
        custom_target_profit=custom_target_profit,
    )


# =============================================================================
# MAIN PAGE
# =============================================================================

@app.before_request
def enforce_license_lock():
    """Block app routes only when the 30-day lock has expired and app is not activated."""
    path = request.path or ""
    allowed_prefixes = ("/static/", "/api/license", "/api/heartbeat", "/api/updates")
    if any(path.startswith(p) for p in allowed_prefixes):
        return None
    lic = license_manager.get_license_status()
    if lic.get("is_locked"):
        if path.startswith("/api/") or path.startswith("/export/"):
            return jsonify({"error": "LICENSE_LOCKED", "license": lic}), 403
        return render_template("license_lock.html", lic=lic, app_version=app_version.APP_VERSION), 200
    return None


@app.route("/")
def index():
    conn = get_db()
    products = conn.execute("SELECT id, name, color, piece_weight_gm FROM products ORDER BY id ASC").fetchall()
    conn.close()
    lic = license_manager.get_license_status()
    return render_template("index.html", products=products, app_version=app_version.APP_VERSION, lic=lic)


@app.route("/api/license/status", methods=["GET"])
def api_license_status():
    return jsonify(license_manager.get_license_status())


@app.route("/api/license/activate", methods=["POST"])
def api_license_activate():
    data = request.get_json(silent=True) or {}
    key = (data.get("activation_key") or "").strip()
    ok, msg = license_manager.activate_with_key(key)
    status = license_manager.get_license_status()
    return jsonify({"success": ok, "message": msg, "license": status}), (200 if ok else 400)


@app.route("/api/heartbeat", methods=["GET", "POST"])
def api_heartbeat():
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return jsonify({"ok": True, "version": app_version.APP_VERSION})


# =============================================================================
# PRODUCT MASTER & COSTING APIs
# =============================================================================

@app.route("/api/products", methods=["GET"])
def api_get_products():
    conn = get_db()
    rows = conn.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    result = [_load_product_metrics(conn, r) for r in rows]
    conn.close()
    return jsonify(result)


@app.route("/api/product/<int:pid>", methods=["GET"])
def api_get_product(pid):
    custom_price = request.args.get("selling_price", type=float)
    custom_profit = request.args.get("target_profit", type=float)
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Product not found"}), 404
    metrics = _load_product_metrics(
        conn, row, custom_selling_price=custom_price, custom_target_profit=custom_profit
    )
    conn.close()
    return jsonify(metrics)


@app.route("/api/product", methods=["POST"])
def api_create_product():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Product name is required"}), 400

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO products
           (name, color, piece_weight_gm, virgin_dana_id, virgin_qty_kg, semi_dana_id, semi_qty_kg,
            mould_cavity, strokes_per_min, shift_hours, shifts_per_day, working_days_month, wastage_pct,
            pcs_per_packet, packets_per_bag, packaging_id, machine_id, no_of_machines, gst_pct,
            selected_selling_price, profit_min, profit_max, profit_step)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            (data.get("color") or "BIO").strip(),
            safe_float(data.get("piece_weight_gm"), 2.1),
            safe_int(data.get("virgin_dana_id"), 0) or None,
            safe_float(data.get("virgin_qty_kg"), 25.0),
            safe_int(data.get("semi_dana_id"), 0) or None,
            safe_float(data.get("semi_qty_kg"), 25.0),
            safe_int(data.get("mould_cavity"), 24),
            safe_float(data.get("strokes_per_min"), 4.5),
            safe_float(data.get("shift_hours"), 10.5),
            safe_int(data.get("shifts_per_day"), 2),
            safe_int(data.get("working_days_month"), 25),
            safe_float(data.get("wastage_pct"), 0.0),
            safe_int(data.get("pcs_per_packet"), 45),
            safe_int(data.get("packets_per_bag"), 70),
            safe_int(data.get("packaging_id"), 0) or None,
            safe_int(data.get("machine_id"), 0) or None,
            safe_int(data.get("no_of_machines"), 6),
            safe_float(data.get("gst_pct"), 12.0),
            safe_float(data.get("selected_selling_price"), 0.0),
            safe_int(data.get("profit_min"), 50000),
            safe_int(data.get("profit_max"), 200000),
            safe_int(data.get("profit_step"), 25000),
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (new_id,)).fetchone()
    metrics = _load_product_metrics(conn, row)
    conn.close()
    return jsonify(metrics), 201


@app.route("/api/product/<int:pid>", methods=["PUT"])
def api_update_product(pid):
    data = request.get_json(force=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Product not found"}), 404

    cur_data = dict(row)
    updatable_fields = [
        "name", "color", "piece_weight_gm", "virgin_dana_id", "virgin_qty_kg",
        "semi_dana_id", "semi_qty_kg", "mould_cavity", "strokes_per_min",
        "shift_hours", "shifts_per_day", "working_days_month", "wastage_pct",
        "pcs_per_packet", "packets_per_bag", "packaging_id", "machine_id",
        "no_of_machines", "gst_pct", "selected_selling_price",
        "profit_min", "profit_max", "profit_step", "hidden_profit_tiers",
    ]
    for field in updatable_fields:
        if field in data:
            if field in ("virgin_dana_id", "semi_dana_id", "packaging_id", "machine_id"):
                cur_data[field] = safe_int(data[field], 0) or None
            elif field in ("mould_cavity", "shifts_per_day", "working_days_month", "pcs_per_packet", "packets_per_bag", "no_of_machines", "profit_min", "profit_max", "profit_step"):
                cur_data[field] = safe_int(data[field], cur_data[field])
            elif field in ("name", "color", "hidden_profit_tiers"):
                cur_data[field] = str(data[field]).strip()
            else:
                cur_data[field] = safe_float(data[field], cur_data[field])

    conn.execute(
        """UPDATE products SET
           name=?, color=?, piece_weight_gm=?, virgin_dana_id=?, virgin_qty_kg=?,
           semi_dana_id=?, semi_qty_kg=?, mould_cavity=?, strokes_per_min=?,
           shift_hours=?, shifts_per_day=?, working_days_month=?, wastage_pct=?,
           pcs_per_packet=?, packets_per_bag=?, packaging_id=?, machine_id=?,
           no_of_machines=?, gst_pct=?, selected_selling_price=?,
           profit_min=?, profit_max=?, profit_step=?, hidden_profit_tiers=?
           WHERE id=?""",
        (
            cur_data["name"], cur_data["color"], cur_data["piece_weight_gm"],
            cur_data["virgin_dana_id"], cur_data["virgin_qty_kg"],
            cur_data["semi_dana_id"], cur_data["semi_qty_kg"],
            cur_data["mould_cavity"], cur_data["strokes_per_min"],
            cur_data["shift_hours"], cur_data["shifts_per_day"],
            cur_data["working_days_month"], cur_data["wastage_pct"],
            cur_data["pcs_per_packet"], cur_data["packets_per_bag"],
            cur_data["packaging_id"], cur_data["machine_id"],
            cur_data["no_of_machines"], cur_data["gst_pct"],
            cur_data["selected_selling_price"],
            cur_data["profit_min"], cur_data["profit_max"],
            cur_data["profit_step"], cur_data["hidden_profit_tiers"],
            pid,
        ),
    )
    conn.commit()
    updated = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    metrics = _load_product_metrics(conn, updated)
    conn.close()
    return jsonify(metrics)


@app.route("/api/product/<int:pid>", methods=["DELETE"])
def api_delete_product(pid):
    conn = get_db()
    conn.execute("DELETE FROM products WHERE id = ?", (pid,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": pid})


# =============================================================================
# DANA (RAW MATERIAL) MASTER APIs
# =============================================================================

@app.route("/api/danas", methods=["GET"])
def api_get_danas():
    conn = get_db()
    rows = conn.execute("SELECT * FROM dana_masters ORDER BY id ASC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/dana", methods=["POST"])
def api_create_dana():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Dana name is required"}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO dana_masters (name, grade_type, rate_per_kg, notes) VALUES (?, ?, ?, ?)",
        (name, (data.get("grade_type") or "Virgin").strip(), safe_float(data.get("rate_per_kg"), 145.0), (data.get("notes") or "").strip()),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM dana_masters WHERE id = ?", (new_id,)).fetchone())
    conn.close()
    return jsonify(row), 201


@app.route("/api/dana/<int:did>", methods=["PUT"])
def api_update_dana(did):
    data = request.get_json(force=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM dana_masters WHERE id = ?", (did,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Dana not found"}), 404
    conn.execute(
        "UPDATE dana_masters SET name=?, grade_type=?, rate_per_kg=?, notes=? WHERE id=?",
        (
            (data.get("name") or row["name"]).strip(),
            (data.get("grade_type") or row["grade_type"]).strip(),
            safe_float(data.get("rate_per_kg"), row["rate_per_kg"]),
            (data.get("notes") if "notes" in data else row["notes"]).strip(),
            did,
        ),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM dana_masters WHERE id = ?", (did,)).fetchone())
    conn.close()
    return jsonify(updated)


@app.route("/api/dana/<int:did>", methods=["DELETE"])
def api_delete_dana(did):
    conn = get_db()
    conn.execute("DELETE FROM dana_masters WHERE id = ?", (did,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": did})


# =============================================================================
# PACKAGING (POUCH & BORI) MASTER APIs
# =============================================================================

@app.route("/api/packagings", methods=["GET"])
def api_get_packagings():
    conn = get_db()
    rows = conn.execute("SELECT * FROM packaging_masters ORDER BY id ASC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/packaging", methods=["POST"])
def api_create_packaging():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Packaging name is required"}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO packaging_masters
           (name, pouch_size, pouch_weight_gm, pouch_rate_kg, bori_cost_per_bag, freight_cost_per_bag, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            (data.get("pouch_size") or "8 X 10").strip(),
            safe_float(data.get("pouch_weight_gm"), 4.5),
            safe_float(data.get("pouch_rate_kg"), 285.0),
            safe_float(data.get("bori_cost_per_bag"), 15.0),
            safe_float(data.get("freight_cost_per_bag"), 20.0),
            (data.get("notes") or "").strip(),
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM packaging_masters WHERE id = ?", (new_id,)).fetchone())
    conn.close()
    return jsonify(row), 201


@app.route("/api/packaging/<int:pkg_id>", methods=["PUT"])
def api_update_packaging(pkg_id):
    data = request.get_json(force=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM packaging_masters WHERE id = ?", (pkg_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Packaging not found"}), 404
    conn.execute(
        """UPDATE packaging_masters SET
           name=?, pouch_size=?, pouch_weight_gm=?, pouch_rate_kg=?,
           bori_cost_per_bag=?, freight_cost_per_bag=?, notes=?
           WHERE id=?""",
        (
            (data.get("name") or row["name"]).strip(),
            (data.get("pouch_size") or row["pouch_size"]).strip(),
            safe_float(data.get("pouch_weight_gm"), row["pouch_weight_gm"]),
            safe_float(data.get("pouch_rate_kg"), row["pouch_rate_kg"]),
            safe_float(data.get("bori_cost_per_bag"), row["bori_cost_per_bag"]),
            safe_float(data.get("freight_cost_per_bag"), row["freight_cost_per_bag"]),
            (data.get("notes") if "notes" in data else row["notes"]).strip(),
            pkg_id,
        ),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM packaging_masters WHERE id = ?", (pkg_id,)).fetchone())
    conn.close()
    return jsonify(updated)


@app.route("/api/packaging/<int:pkg_id>", methods=["DELETE"])
def api_delete_packaging(pkg_id):
    conn = get_db()
    conn.execute("DELETE FROM packaging_masters WHERE id = ?", (pkg_id,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": pkg_id})


# =============================================================================
# MACHINE & OVERHEAD MASTER APIs
# =============================================================================

@app.route("/api/machines", methods=["GET"])
def api_get_machines():
    conn = get_db()
    rows = conn.execute("SELECT * FROM machine_masters ORDER BY id ASC").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["monthly_helpers_total"] = round(d["packing_helpers_count"] * d["helper_salary"], 2)
        d["fixed_monthly_overhead"] = round(
            d["electricity_per_machine"]
            + d["monthly_helpers_total"]
            + d["operator_cost"]
            + d["rent_per_machine"]
            + d["sealing_loading_labour"]
            + d["interest_cc_limit"]
            + d["misc_overheads"],
            2,
        )
        result.append(d)
    return jsonify(result)


@app.route("/api/machine", methods=["POST"])
def api_create_machine():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Machine name is required"}), 400
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO machine_masters
           (name, machine_investment, default_machines, electricity_per_machine,
            packing_helpers_count, helper_salary, operator_cost, rent_per_machine,
            sealing_loading_labour, interest_cc_limit, misc_overheads, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            safe_float(data.get("machine_investment"), 2500000.0),
            safe_int(data.get("default_machines"), 6),
            safe_float(data.get("electricity_per_machine"), 50000.0),
            safe_int(data.get("packing_helpers_count"), 6),
            safe_float(data.get("helper_salary"), 14000.0),
            safe_float(data.get("operator_cost"), 10000.0),
            safe_float(data.get("rent_per_machine"), 13000.0),
            safe_float(data.get("sealing_loading_labour"), 10000.0),
            safe_float(data.get("interest_cc_limit"), 10000.0),
            safe_float(data.get("misc_overheads"), 15000.0),
            (data.get("notes") or "").strip(),
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM machine_masters WHERE id = ?", (new_id,)).fetchone())
    conn.close()
    return jsonify(row), 201


@app.route("/api/machine/<int:mid>", methods=["PUT"])
def api_update_machine(mid):
    data = request.get_json(force=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM machine_masters WHERE id = ?", (mid,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Machine not found"}), 404
    conn.execute(
        """UPDATE machine_masters SET
           name=?, machine_investment=?, default_machines=?, electricity_per_machine=?,
           packing_helpers_count=?, helper_salary=?, operator_cost=?, rent_per_machine=?,
           sealing_loading_labour=?, interest_cc_limit=?, misc_overheads=?, notes=?
           WHERE id=?""",
        (
            (data.get("name") or row["name"]).strip(),
            safe_float(data.get("machine_investment"), row["machine_investment"]),
            safe_int(data.get("default_machines"), row["default_machines"]),
            safe_float(data.get("electricity_per_machine"), row["electricity_per_machine"]),
            safe_int(data.get("packing_helpers_count"), row["packing_helpers_count"]),
            safe_float(data.get("helper_salary"), row["helper_salary"]),
            safe_float(data.get("operator_cost"), row["operator_cost"]),
            safe_float(data.get("rent_per_machine"), row["rent_per_machine"]),
            safe_float(data.get("sealing_loading_labour"), row["sealing_loading_labour"]),
            safe_float(data.get("interest_cc_limit"), row["interest_cc_limit"]),
            safe_float(data.get("misc_overheads"), row["misc_overheads"]),
            (data.get("notes") if "notes" in data else row["notes"]).strip(),
            mid,
        ),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM machine_masters WHERE id = ?", (mid,)).fetchone())
    conn.close()
    return jsonify(updated)


@app.route("/api/machine/<int:mid>", methods=["DELETE"])
def api_delete_machine(mid):
    conn = get_db()
    conn.execute("DELETE FROM machine_masters WHERE id = ?", (mid,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": mid})


# =============================================================================
# BULK DELETE API
# =============================================================================

@app.route("/api/bulk-delete", methods=["POST"])
def api_bulk_delete():
    data = request.get_json(force=True) or {}
    entity = data.get("entity")
    ids = [safe_int(x) for x in (data.get("ids") or []) if safe_int(x) > 0]
    table_map = {
        "dana": "dana_masters",
        "packaging": "packaging_masters",
        "machine": "machine_masters",
        "product": "products",
        "saved_costing": "saved_costings",
    }
    if entity not in table_map or not ids:
        return jsonify({"error": "Invalid bulk delete request"}), 400

    conn = get_db()
    placeholders = ",".join(["?"] * len(ids))
    conn.execute(f"DELETE FROM {table_map[entity]} WHERE id IN ({placeholders})", ids)
    conn.commit()
    conn.close()
    return jsonify({"deleted_count": len(ids)})


# =============================================================================
# SAVED COSTINGS REGISTER APIs
# =============================================================================

@app.route("/api/saved-costings", methods=["GET"])
def api_get_saved_costings():
    conn = get_db()
    rows = conn.execute("SELECT * FROM saved_costings ORDER BY id DESC").fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["snapshot"] = json.loads(d["snapshot_json"])
        except Exception:
            d["snapshot"] = {}
        out.append(d)
    return jsonify(out)


@app.route("/api/saved-costing/<int:sc_id>", methods=["GET"])
def api_get_saved_costing(sc_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM saved_costings WHERE id = ?", (sc_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Saved costing not found"}), 404
    d = dict(row)
    d["snapshot"] = json.loads(d["snapshot_json"])
    return jsonify(d)


@app.route("/api/saved-costing", methods=["POST"])
def api_create_saved_costing():
    data = request.get_json(force=True) or {}
    product_id = safe_int(data.get("product_id"))
    selling_price = data.get("selling_price")
    party_notes = (data.get("party_notes") or "").strip()
    saved_date = (data.get("saved_date") or datetime.now().strftime("%Y-%m-%d")).strip()

    conn = get_db()
    p_row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if not p_row:
        conn.close()
        return jsonify({"error": "Product not found"}), 404

    metrics = _load_product_metrics(conn, p_row, custom_selling_price=selling_price)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO saved_costings
           (product_id, product_name, color, piece_weight_gm, blended_dana_rate_kg,
            per_packet_cost_to_us, selling_price, per_packet_profit, monthly_profit,
            monthly_roi_pct, annual_roi_pct, no_of_machines, party_notes, snapshot_json,
            saved_date, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            product_id,
            metrics["name"],
            metrics["color"],
            metrics["piece_weight_gm"],
            metrics["blended_dana_rate_kg"],
            metrics["per_packet_cost_to_us"],
            metrics["selling_price"],
            metrics["per_packet_profit"],
            metrics["monthly_profit"],
            metrics["monthly_roi_pct"],
            metrics["annual_roi_pct"],
            metrics["no_of_machines"],
            party_notes,
            json.dumps(metrics),
            saved_date,
            now_str,
        ),
    )
    new_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM saved_costings WHERE id = ?", (new_id,)).fetchone())
    conn.close()
    row["snapshot"] = metrics
    return jsonify(row), 201


@app.route("/api/saved-costing/<int:sc_id>", methods=["PUT"])
def api_update_saved_costing(sc_id):
    data = request.get_json(force=True) or {}
    conn = get_db()
    row = conn.execute("SELECT * FROM saved_costings WHERE id = ?", (sc_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Saved costing not found"}), 404

    snap = json.loads(row["snapshot_json"])
    new_sp = safe_float(data.get("selling_price"), snap["selling_price"])
    party_notes = (data.get("party_notes") if "party_notes" in data else row["party_notes"]).strip()
    saved_date = (data.get("saved_date") or row["saved_date"]).strip()

    # Recalculate selling-price dependent metrics on the frozen snapshot
    per_pkt_profit = new_sp - snap["per_packet_cost_to_us"]
    monthly_pouches = snap["monthly_pouches"]
    packets_per_bag = snap["packets_per_bag"]
    total_inv = snap["total_investment"]
    no_m = snap["no_of_machines"]

    monthly_profit = round(per_pkt_profit * monthly_pouches, 2)
    annual_profit = round(monthly_profit * 12.0, 2)
    monthly_roi = round((monthly_profit / total_inv) * 100.0, 2) if total_inv > 0 else 0.0
    annual_roi = round(monthly_roi * 12.0, 1)

    snap["selling_price"] = round(new_sp, 2)
    snap["selling_price_exact"] = round(new_sp, 4)
    snap["per_packet_profit"] = round(per_pkt_profit, 4)
    snap["per_bori_selling_price"] = round(new_sp * packets_per_bag, 2)
    snap["per_bori_profit"] = round(per_pkt_profit * packets_per_bag, 2)
    snap["monthly_profit"] = monthly_profit
    snap["annual_profit"] = annual_profit
    snap["monthly_roi_pct"] = monthly_roi
    snap["annual_roi_pct"] = annual_roi
    snap["payback_months"] = round(total_inv / monthly_profit, 1) if monthly_profit > 0 else 0.0
    if new_sp > 0:
        snap["raw_material_pct"] = round((snap["per_packet_raw_material"] / new_sp) * 100.0, 1)
        snap["mfg_expense_pct"] = round((snap["per_packet_mfg_expense"] / new_sp) * 100.0, 1)
        snap["gst_share_pct"] = round((snap["per_packet_gst"] / new_sp) * 100.0, 1)
        snap["profit_share_pct"] = round((per_pkt_profit / new_sp) * 100.0, 1)
    snap["plant"]["monthly_profit"] = round(monthly_profit * no_m, 2)
    snap["plant"]["annual_profit"] = round(annual_profit * no_m, 2)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        """UPDATE saved_costings SET
           selling_price=?, per_packet_profit=?, monthly_profit=?, monthly_roi_pct=?,
           annual_roi_pct=?, party_notes=?, snapshot_json=?, saved_date=?, updated_at=?
           WHERE id=?""",
        (
            snap["selling_price"],
            snap["per_packet_profit"],
            monthly_profit,
            monthly_roi,
            annual_roi,
            party_notes,
            json.dumps(snap),
            saved_date,
            now_str,
            sc_id,
        ),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM saved_costings WHERE id = ?", (sc_id,)).fetchone())
    conn.close()
    updated["snapshot"] = snap
    return jsonify(updated)


@app.route("/api/saved-costing/<int:sc_id>", methods=["DELETE"])
def api_delete_saved_costing(sc_id):
    conn = get_db()
    conn.execute("DELETE FROM saved_costings WHERE id = ?", (sc_id,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": sc_id})


# =============================================================================
# ALL ITEMS PRICE LIST API
# =============================================================================

@app.route("/api/pricelist", methods=["GET"])
def api_get_pricelist():
    p_min = request.args.get("min", type=int) or 50000
    p_max = request.args.get("max", type=int) or 200000
    p_step = request.args.get("step", type=int) or 25000

    p_min = max(5000, p_min)
    p_max = max(p_min, p_max)
    p_step = max(5000, p_step)

    targets = []
    c = p_min
    while c <= p_max and len(targets) < 15:
        targets.append(c)
        c += p_step

    conn = get_db()
    rows = conn.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    items = []
    for r in rows:
        m = _load_product_metrics(conn, r)
        custom_tiers = build_profit_tiers(
            per_packet_cost_to_us=m["per_packet_cost_to_us"],
            monthly_pouches=m["monthly_pouches"],
            packets_per_bag=m["packets_per_bag"],
            total_investment=m["total_investment"],
            profit_min=p_min,
            profit_max=p_max,
            profit_step=p_step,
            machines_multiplier=m["no_of_machines"],
        )
        items.append({
            "id": m["id"],
            "name": m["name"],
            "color": m["color"],
            "piece_weight_gm": m["piece_weight_gm"],
            "pcs_per_packet": m["pcs_per_packet"],
            "packets_per_bag": m["packets_per_bag"],
            "blended_dana_rate_kg": m["blended_dana_rate_kg"],
            "per_packet_base_cost": round(m["per_packet_base_cost"], 2),
            "per_packet_cost_to_us": round(m["per_packet_cost_to_us"], 2),
            "gst_pct": m["gst_pct"],
            "monthly_pouches": m["monthly_pouches"],
            "tiers": custom_tiers,
        })
    conn.close()
    return jsonify({"targets": targets, "items": items})


# =============================================================================
# EXCEL & PDF EXPORTS
# =============================================================================

@app.route("/export/costing/<int:pid>/excel")
def export_costing_excel(pid):
    custom_price = request.args.get("selling_price", type=float)
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        conn.close()
        return "Product not found", 404
    m = _load_product_metrics(conn, row, custom_selling_price=custom_price)
    conn.close()
    buf = generate_costing_excel(m)
    fname = f"Rigid_Costing_{m['name'].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return send_file(buf, as_attachment=True, download_name=fname, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/costing/<int:pid>/pdf")
def export_costing_pdf(pid):
    custom_price = request.args.get("selling_price", type=float)
    conn = get_db()
    row = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        conn.close()
        return "Product not found", 404
    m = _load_product_metrics(conn, row, custom_selling_price=custom_price)
    conn.close()
    buf = generate_costing_pdf(m)
    fname = f"Rigid_Costing_{m['name'].replace(' ', '_')}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return send_file(buf, as_attachment=True, download_name=fname, mimetype="application/pdf")


@app.route("/export/saved-costing/<int:sc_id>/<fmt>")
def export_single_saved_costing(sc_id, fmt):
    conn = get_db()
    row = conn.execute("SELECT * FROM saved_costings WHERE id = ?", (sc_id,)).fetchone()
    conn.close()
    if not row:
        return "Saved costing not found", 404
    snap = json.loads(row["snapshot_json"])
    suffix = f"Saved {row['saved_date']}"
    if fmt == "pdf":
        buf = generate_costing_pdf(snap, title_suffix=suffix)
        return send_file(buf, as_attachment=True, download_name=f"Saved_Costing_{sc_id}.pdf", mimetype="application/pdf")
    buf = generate_costing_excel(snap, title_suffix=suffix)
    return send_file(buf, as_attachment=True, download_name=f"Saved_Costing_{sc_id}.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/saved-costings/<fmt>")
def export_saved_costings(fmt):
    conn = get_db()
    rows = conn.execute("SELECT * FROM saved_costings ORDER BY id DESC").fetchall()
    conn.close()
    headers = ["ID", "Date", "Product", "Color", "Wt (g)", "Dana Rs/kg", "Cost/Pkt", "Sale/Pkt", "Profit/Pkt", "Mo Profit (1M)", "Mo ROI %", "Notes"]
    data_rows = [
        [
            r["id"], r["saved_date"], r["product_name"], r["color"], r["piece_weight_gm"],
            round(r["blended_dana_rate_kg"], 2), round(r["per_packet_cost_to_us"], 2),
            round(r["selling_price"], 2), round(r["per_packet_profit"], 2),
            round(r["monthly_profit"], 2), f"{r['monthly_roi_pct']}%", r["party_notes"],
        ]
        for r in rows
    ]
    if fmt == "pdf":
        buf = generate_generic_table_pdf("Saved Costings Register", headers, data_rows)
        return send_file(buf, as_attachment=True, download_name="Rigid_Saved_Costings.pdf", mimetype="application/pdf")
    buf = generate_generic_table_excel("Saved Costings", "Saved Costings Register", headers, data_rows)
    return send_file(buf, as_attachment=True, download_name="Rigid_Saved_Costings.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/pricelist/<fmt>")
def export_pricelist(fmt):
    p_min = request.args.get("min", type=int) or 50000
    p_max = request.args.get("max", type=int) or 200000
    p_step = request.args.get("step", type=int) or 25000
    conn = get_db()
    rows = conn.execute("SELECT * FROM products ORDER BY id ASC").fetchall()

    targets = []
    c = max(5000, p_min)
    while c <= max(c, p_max) and len(targets) < 15:
        targets.append(c)
        c += max(5000, p_step)

    headers = ["Product", "Color", "Wt(g)", "Packing", "Cost/Pkt"] + [f"Rs {t//1000}k/Mo" for t in targets]
    data_rows = []
    for r in rows:
        m = _load_product_metrics(conn, r)
        tiers = build_profit_tiers(
            m["per_packet_cost_to_us"], m["monthly_pouches"], m["packets_per_bag"],
            m["total_investment"], p_min, p_max, p_step,
        )
        row_vals = [
            m["name"], m["color"], m["piece_weight_gm"],
            f"{m['pcs_per_packet']}x{m['packets_per_bag']}",
            round(m["per_packet_cost_to_us"], 2),
        ] + [t["sale_price_packet"] for t in tiers[:len(targets)]]
        data_rows.append(row_vals)
    conn.close()

    if fmt == "pdf":
        buf = generate_generic_table_pdf("All Items Price List (Per Packet Incl. GST)", headers, data_rows)
        return send_file(buf, as_attachment=True, download_name="Rigid_Price_List.pdf", mimetype="application/pdf")
    buf = generate_generic_table_excel("Price List", "All Items Price List (Per Packet Incl. GST)", headers, data_rows)
    return send_file(buf, as_attachment=True, download_name="Rigid_Price_List.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/danas/<fmt>")
def export_danas(fmt):
    conn = get_db()
    rows = conn.execute("SELECT * FROM dana_masters ORDER BY id ASC").fetchall()
    conn.close()
    headers = ["ID", "Dana Name", "Grade Type", "Rate (Rs/kg)", "Notes"]
    data_rows = [[r["id"], r["name"], r["grade_type"], r["rate_per_kg"], r["notes"]] for r in rows]
    if fmt == "pdf":
        return send_file(generate_generic_table_pdf("Raw Material (Dana) Master", headers, data_rows, False), as_attachment=True, download_name="Dana_Master.pdf", mimetype="application/pdf")
    return send_file(generate_generic_table_excel("Dana Master", "Raw Material (Dana) Master", headers, data_rows), as_attachment=True, download_name="Dana_Master.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/packagings/<fmt>")
def export_packagings(fmt):
    conn = get_db()
    rows = conn.execute("SELECT * FROM packaging_masters ORDER BY id ASC").fetchall()
    conn.close()
    headers = ["ID", "Packaging Name", "Pouch Size", "Pouch Wt (g)", "Pouch Rate/kg", "Bori Cost/Bag", "Freight/Bag", "Notes"]
    data_rows = [[r["id"], r["name"], r["pouch_size"], r["pouch_weight_gm"], r["pouch_rate_kg"], r["bori_cost_per_bag"], r["freight_cost_per_bag"], r["notes"]] for r in rows]
    if fmt == "pdf":
        return send_file(generate_generic_table_pdf("Pouch & Bori Packaging Master", headers, data_rows), as_attachment=True, download_name="Packaging_Master.pdf", mimetype="application/pdf")
    return send_file(generate_generic_table_excel("Packaging Master", "Pouch & Bori Packaging Master", headers, data_rows), as_attachment=True, download_name="Packaging_Master.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/machines/<fmt>")
def export_machines(fmt):
    conn = get_db()
    rows = conn.execute("SELECT * FROM machine_masters ORDER BY id ASC").fetchall()
    conn.close()
    headers = ["ID", "Machine Profile", "Investment", "Plant Mach", "Electricity", "Helpers", "Operator", "Rent", "Sealing", "CC Int", "Misc"]
    data_rows = [
        [
            r["id"], r["name"], r["machine_investment"], r["default_machines"],
            r["electricity_per_machine"], r["packing_helpers_count"] * r["helper_salary"],
            r["operator_cost"], r["rent_per_machine"], r["sealing_loading_labour"],
            r["interest_cc_limit"], r["misc_overheads"],
        ]
        for r in rows
    ]
    if fmt == "pdf":
        return send_file(generate_generic_table_pdf("Machine & Overhead Master", headers, data_rows), as_attachment=True, download_name="Machine_Master.pdf", mimetype="application/pdf")
    return send_file(generate_generic_table_excel("Machine Master", "Machine & Overhead Master", headers, data_rows), as_attachment=True, download_name="Machine_Master.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/products/<fmt>")
def export_products(fmt):
    conn = get_db()
    rows = conn.execute("SELECT * FROM products ORDER BY id ASC").fetchall()
    headers = ["ID", "Product", "Color", "Wt(g)", "Blend Rs/kg", "Cavity", "SPM", "Packing", "Monthly Pkts", "Cost/Pkt", "Sale/Pkt", "Mo Profit"]
    data_rows = []
    for r in rows:
        m = _load_product_metrics(conn, r)
        data_rows.append([
            m["id"], m["name"], m["color"], m["piece_weight_gm"], m["blended_dana_rate_kg"],
            m["mould_cavity"], m["strokes_per_min"], f"{m['pcs_per_packet']}x{m['packets_per_bag']}",
            m["monthly_pouches"], round(m["per_packet_cost_to_us"], 2), m["selling_price"], m["monthly_profit"],
        ])
    conn.close()
    if fmt == "pdf":
        return send_file(generate_generic_table_pdf("Product Master", headers, data_rows), as_attachment=True, download_name="Product_Master.pdf", mimetype="application/pdf")
    return send_file(generate_generic_table_excel("Product Master", "Product Master", headers, data_rows), as_attachment=True, download_name="Product_Master.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# =============================================================================
# APP UPDATES API (Safe In-Place App-Only Overwrite; Client DB Untouched)
# =============================================================================

@app.route("/api/updates/check", methods=["GET"])
def api_check_updates():
    return jsonify(updater.check_for_updates())


@app.route("/api/updates/download", methods=["POST"])
def api_download_update():
    data = request.get_json(silent=True) or {}
    url = data.get("download_url", "")
    asset_name = data.get("asset_name", "Ampack_Rigid_Pro_Setup.exe")
    if not url:
        info = updater.check_for_updates()
        url = info.get("download_url", "")
        asset_name = info.get("asset_name") or asset_name
    ok, msg = updater.start_download_and_update(url, asset_name, db_path=DB_PATH, auto_launch=True)
    return jsonify({"success": ok, "message": msg})


@app.route("/api/updates/progress", methods=["GET"])
def api_update_progress():
    return jsonify(updater.get_download_progress())


# Initialize database on module import
init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
