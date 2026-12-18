import os
import re
import sys
import sqlite3
from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for
# Guard against orphan/incomplete numpy directories breaking openpyxl on upgrades
try:
    import numpy as _np_check
    if not hasattr(_np_check, 'short'):
        sys.modules['numpy'] = None
except Exception:
    sys.modules['numpy'] = None
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from openpyxl.utils import get_column_letter
from datetime import datetime
import io
import time
import uuid
import tempfile
import trial_manager
import version as app_version
import backup_manager
import gdrive_backup
import updater
import firebase_sync

LAST_HEARTBEAT = time.time()

# Determine base directory and database path (PyInstaller safe)
if getattr(sys, 'frozen', False):
    BASE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    APP_DATA_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'PaperCupPro')
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    DB_PATH = os.path.join(APP_DATA_DIR, 'papercup.db')
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DB_PATH = os.path.join(BASE_DIR, 'papercup.db')

template_dir = os.path.join(BASE_DIR, 'templates')
static_dir = os.path.join(BASE_DIR, 'static')
app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)

@app.before_request
def enforce_trial():
    # Allow static assets and essential routes
    if request.path.startswith('/static') or request.path in ['/api/trial', '/api/heartbeat']:
        return None
    try:
        t_stat = trial_manager.get_trial_status()
        if t_stat.get('status') in ['EXPIRED', 'TAMPERED']:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'TRIAL_EXPIRED', 'message': t_stat.get('message', '15-Day Demo Evaluation Expired')}), 403
            return render_template('trial_expired.html', trial=t_stat)
    except Exception as e:
        print("Trial enforcement error:", e)
    return None

@app.route('/api/trial')
def api_get_trial():
    return jsonify(trial_manager.get_trial_status())

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    # 1. Paper Masters Table (New Req 2: Paper Master)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS paper_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            gsm REAL NOT NULL,
            paper_rate_kg REAL NOT NULL DEFAULT 104.0,
            gst_rate_kg REAL NOT NULL DEFAULT 10.0,
            freight_rate_kg REAL NOT NULL DEFAULT 2.0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 2. Polybag Masters Table (Product/Cup Specific)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS polybag_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            length REAL NOT NULL,
            width REAL NOT NULL,
            line_type TEXT NOT NULL DEFAULT 'Single Line',
            packing_qty INTEGER NOT NULL DEFAULT 50,
            packet_qty INTEGER NOT NULL DEFAULT 100,
            cup_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 3. Carton Masters Table (Req 3: Carton Capacity = Polybag Sleeves x Cups per Packet)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS carton_masters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            length REAL NOT NULL,
            breadth REAL NOT NULL,
            height REAL NOT NULL,
            polybag_sleeves INTEGER NOT NULL DEFAULT 80,
            cups_per_packet INTEGER NOT NULL DEFAULT 50,
            packing_qty INTEGER NOT NULL DEFAULT 4000,
            capacity_pieces INTEGER NOT NULL DEFAULT 4000,
            rate REAL NOT NULL DEFAULT 25.0,
            extra_space_note TEXT DEFAULT '',
            cup_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # 4. Cup Sizes Table (Req 2 & 4: Linked Paper Master, Min Selling Margin, Hidden Rate Tiers)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cup_sizes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            gsm REAL NOT NULL,
            sample_pcs INTEGER NOT NULL DEFAULT 50,
            sample_weight_kg REAL NOT NULL,
            production_per_day INTEGER NOT NULL DEFAULT 90000,
            working_days_month INTEGER NOT NULL DEFAULT 25,
            paper_rate_kg REAL NOT NULL DEFAULT 104.0,
            gst_rate_kg REAL NOT NULL DEFAULT 10.0,
            freight_rate_kg REAL NOT NULL DEFAULT 2.0,
            conversion_cost REAL NOT NULL DEFAULT 0.12,
            selected_selling_rate REAL DEFAULT 0.32,
            finished_cup_weight_gm REAL DEFAULT 1.85,
            bottom_gross_weight_gm REAL DEFAULT 0.0,
            bottom_rate_kg REAL DEFAULT 0.0,
            polybag_id INTEGER,
            carton_id INTEGER,
            paper_id INTEGER,
            min_selling_margin REAL DEFAULT 0.010,
            max_selling_margin REAL DEFAULT 0.090,
            min_margin_paise INTEGER DEFAULT 1,
            max_margin_paise INTEGER DEFAULT 9,
            margin_step_paise INTEGER DEFAULT 1,
            hidden_rate_tiers TEXT DEFAULT '',
            polybag_size TEXT DEFAULT '6 x 18 inch',
            polybag_packing_qty INTEGER DEFAULT 50,
            master_carton_size TEXT DEFAULT '15 x 16 x 23 inch',
            carton_packing_qty INTEGER DEFAULT 4000,
            carton_rate REAL DEFAULT 25.0
        )
    ''')

    # 5. Saved Costings Table (User-saved costing snapshots with date & full details)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS saved_costings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cup_id INTEGER,
            cup_name TEXT NOT NULL,
            paper_name TEXT DEFAULT '',
            gsm REAL DEFAULT 150.0,
            blank_pcs INTEGER DEFAULT 50,
            blank_weight_kg REAL DEFAULT 0.077,
            per_piece_weight_gm REAL DEFAULT 1.540,
            finished_cup_weight_gm REAL DEFAULT 1.850,
            bottom_gross_weight_gm REAL DEFAULT 0.0,
            bottom_rate_kg REAL DEFAULT 0.0,
            production_per_day INTEGER DEFAULT 90000,
            working_days_month INTEGER DEFAULT 25,
            monthly_production INTEGER DEFAULT 2250000,
            paper_rate_kg REAL DEFAULT 104.0,
            gst_rate_kg REAL DEFAULT 10.0,
            freight_rate_kg REAL DEFAULT 2.0,
            total_landed_rate_kg REAL DEFAULT 116.0,
            blank_cost REAL DEFAULT 0.0,
            conversion_cost REAL DEFAULT 0.120,
            base_cost REAL DEFAULT 0.0,
            selling_rate REAL DEFAULT 0.0,
            profit_per_piece REAL DEFAULT 0.0,
            monthly_profit REAL DEFAULT 0.0,
            min_selling_margin REAL DEFAULT 0.010,
            max_selling_margin REAL DEFAULT 0.090,
            min_margin_paise INTEGER DEFAULT 1,
            max_margin_paise INTEGER DEFAULT 9,
            margin_step_paise INTEGER DEFAULT 1,
            hidden_rate_tiers TEXT DEFAULT '',
            raw_material_pct REAL DEFAULT 0.0,
            conversion_pct REAL DEFAULT 0.0,
            profit_pct REAL DEFAULT 0.0,
            polybag_name TEXT DEFAULT '',
            carton_name TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            saved_date TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')

    # Ensure dynamic columns exist on existing tables
    cursor.execute("PRAGMA table_info(polybag_masters)")
    pb_cols = [r['name'] for r in cursor.fetchall()]
    if 'cup_id' not in pb_cols:
        cursor.execute("ALTER TABLE polybag_masters ADD COLUMN cup_id INTEGER")
    if 'packet_qty' not in pb_cols:
        cursor.execute("ALTER TABLE polybag_masters ADD COLUMN packet_qty INTEGER NOT NULL DEFAULT 100")

    cursor.execute("PRAGMA table_info(carton_masters)")
    ctn_cols = [r['name'] for r in cursor.fetchall()]
    if 'capacity_pieces' not in ctn_cols:
        cursor.execute("ALTER TABLE carton_masters ADD COLUMN capacity_pieces INTEGER DEFAULT 4000")
    if 'extra_space_note' not in ctn_cols:
        cursor.execute("ALTER TABLE carton_masters ADD COLUMN extra_space_note TEXT DEFAULT ''")
    if 'cup_id' not in ctn_cols:
        cursor.execute("ALTER TABLE carton_masters ADD COLUMN cup_id INTEGER")
    if 'polybag_sleeves' not in ctn_cols:
        cursor.execute("ALTER TABLE carton_masters ADD COLUMN polybag_sleeves INTEGER DEFAULT 80")
    if 'cups_per_packet' not in ctn_cols:
        cursor.execute("ALTER TABLE carton_masters ADD COLUMN cups_per_packet INTEGER DEFAULT 50")

    cursor.execute("PRAGMA table_info(cup_sizes)")
    cup_cols = [r['name'] for r in cursor.fetchall()]
    if 'polybag_id' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN polybag_id INTEGER")
    if 'carton_id' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN carton_id INTEGER")
    if 'paper_id' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN paper_id INTEGER")
    if 'min_selling_margin' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN min_selling_margin REAL DEFAULT 0.010")
    if 'max_selling_margin' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN max_selling_margin REAL DEFAULT 0.090")
    if 'min_margin_paise' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN min_margin_paise INTEGER DEFAULT 1")
    if 'max_margin_paise' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN max_margin_paise INTEGER DEFAULT 9")
    if 'margin_step_paise' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN margin_step_paise INTEGER DEFAULT 1")
    if 'hidden_rate_tiers' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN hidden_rate_tiers TEXT DEFAULT ''")
    if 'bottom_gross_weight_gm' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN bottom_gross_weight_gm REAL DEFAULT 0.0")
    if 'bottom_rate_kg' not in cup_cols:
        cursor.execute("ALTER TABLE cup_sizes ADD COLUMN bottom_rate_kg REAL DEFAULT 0.0")

    cursor.execute("PRAGMA table_info(saved_costings)")
    sc_cols = [r['name'] for r in cursor.fetchall()]
    if 'bottom_gross_weight_gm' not in sc_cols:
        cursor.execute("ALTER TABLE saved_costings ADD COLUMN bottom_gross_weight_gm REAL DEFAULT 0.0")
    if 'bottom_rate_kg' not in sc_cols:
        cursor.execute("ALTER TABLE saved_costings ADD COLUMN bottom_rate_kg REAL DEFAULT 0.0")

    # Clean setup: No dummy seed records (Client starts completely fresh)
    cursor.execute("UPDATE cup_sizes SET min_selling_margin = 0.010 WHERE min_selling_margin IS NULL")
    cursor.execute("UPDATE cup_sizes SET max_selling_margin = 0.090 WHERE max_selling_margin IS NULL")
    cursor.execute("UPDATE cup_sizes SET min_margin_paise = CAST(ROUND(min_selling_margin * 100) AS INTEGER) WHERE min_margin_paise IS NULL OR min_margin_paise <= 0")
    cursor.execute("UPDATE cup_sizes SET max_margin_paise = 9 WHERE max_margin_paise IS NULL OR max_margin_paise <= 0")
    cursor.execute("UPDATE cup_sizes SET margin_step_paise = 1 WHERE margin_step_paise IS NULL OR margin_step_paise <= 0")
    cursor.execute("UPDATE cup_sizes SET hidden_rate_tiers = '' WHERE hidden_rate_tiers IS NULL")

    # If any carton has capacity_pieces NULL or 0, sync from packing_qty; backfill sleeves & cups_per_packet
    cursor.execute("UPDATE carton_masters SET capacity_pieces = packing_qty WHERE capacity_pieces IS NULL OR capacity_pieces = 0")
    cursor.execute("UPDATE carton_masters SET cups_per_packet = 50 WHERE cups_per_packet IS NULL OR cups_per_packet <= 0")
    cursor.execute("UPDATE carton_masters SET polybag_sleeves = MAX(1, CAST(ROUND(capacity_pieces * 1.0 / cups_per_packet) AS INTEGER)) WHERE polybag_sleeves IS NULL OR polybag_sleeves <= 0")

    # Link existing polybags and cartons with cup_id if currently NULL
    cursor.execute('''
        UPDATE polybag_masters
        SET cup_id = (SELECT id FROM cup_sizes WHERE cup_sizes.polybag_id = polybag_masters.id LIMIT 1)
        WHERE cup_id IS NULL
    ''')
    cursor.execute('''
        UPDATE carton_masters
        SET cup_id = (SELECT id FROM cup_sizes WHERE cup_sizes.carton_id = carton_masters.id LIMIT 1)
        WHERE cup_id IS NULL
    ''')

    conn.commit()
    try:
        firebase_sync.ensure_sync_schema(conn)
    except Exception:
        pass
    conn.close()

    try:
        updater.cleanup_temp_updates()
    except Exception:
        pass
    try:
        backup_manager.start_daily_backup_scheduler(
            db_path_getter=lambda: DB_PATH,
            gdrive_daily_callback=gdrive_backup.run_daily_drive_backup_if_connected
        )
    except Exception:
        pass
    try:
        if not app.testing and os.environ.get('AMPACK_TESTING') != '1':
            firebase_sync.trigger_async_sync(DB_PATH)
    except Exception:
        pass


def _touch_sync_row(conn, table, row_id):
    base_ms = firebase_sync.server_now_ms()
    row = conn.execute(f"SELECT sync_uuid, updated_at_ms FROM {table} WHERE id = ?", (row_id,)).fetchone()
    su = row["sync_uuid"] if (row and "sync_uuid" in row.keys() and row["sync_uuid"]) else str(uuid.uuid4())
    prev_ms = int(row["updated_at_ms"] or 0) if (row and "updated_at_ms" in row.keys()) else 0
    now_ms = max(base_ms, prev_ms + 1)
    conn.execute(f"UPDATE {table} SET sync_uuid = ?, updated_at_ms = ? WHERE id = ?", (su, now_ms, row_id))


def format_bottom_weight(val):
    """Format decimal without forcing trailing zeros (e.g. 0.000654 -> '0.000654', 0.42 -> '0.42', 0 -> '0')."""
    try:
        v = float(val or 0.0)
    except Exception:
        return "0"
    if v <= 0:
        return "0"
    s = f"{v:.10f}".rstrip("0").rstrip(".")
    return s if s else "0"



def round_up_half_paisa(val):
    """Round UP a cost/price to the nearest 0.005 (half-paisa).
    Examples: 0.270 -> 0.270, 0.271..0.275 -> 0.275, 0.276..0.279 -> 0.280."""
    try:
        v = float(val or 0.0)
    except (ValueError, TypeError):
        return 0.0
    if v <= 0:
        return 0.0
    milli = int(round(v * 1000.0))
    rounded_milli = ((milli + 4) // 5) * 5
    return round(rounded_milli / 1000.0, 3)


def build_allowed_price_presets(base_cost, min_selling_margin=0.010, max_selling_margin=0.090):
    """Generate 0.005-step allowed pricing presets starting from rounded_base_cost + min_selling_margin."""
    rounded_base = round_up_half_paisa(base_cost)
    min_m = max(0.005, round_up_half_paisa(min_selling_margin or 0.010))
    max_m = max(min_m, round_up_half_paisa(max_selling_margin or 0.090))

    start_milli = int(round((rounded_base + min_m) * 1000.0))
    end_milli = int(round((rounded_base + max_m) * 1000.0))
    presets = []
    cur = start_milli
    while cur <= end_milli and len(presets) < 25:
        rate = round(cur / 1000.0, 3)
        presets.append(rate)
        cur += 5
    if not presets:
        presets.append(round(rounded_base + 0.010, 3))
    return rounded_base, presets


def build_rate_tiers(base_cost, monthly_production, min_p=1, max_p=9, step_p=1, min_selling_margin=None, hidden_tiers_list=None):
    min_p = max(1, int(min_p or 1))
    max_p = max(min_p, int(max_p or 9))
    step_p = max(1, int(step_p or 1))
    # Cap at 50 tiers to keep UI/exports clean
    paise_values = list(range(min_p, max_p + 1, step_p))[:50]
    if not paise_values:
        paise_values = [min_p]
    if min_selling_margin is None:
        min_selling_margin = round(min_p * 0.010, 3)
    hidden_set = set(str(x).strip() for x in (hidden_tiers_list or []) if str(x).strip())

    rate_tiers = []
    for idx, p_val in enumerate(paise_values, 1):
        margin = round(p_val * 0.010, 3)
        rate = round(base_cost + margin, 3)
        tier_monthly_profit = round(monthly_production * margin, 2)
        tier_profit_pct = round((margin / rate) * 100.0, 2) if rate > 0 else 0.0
        is_below_min = margin < (min_selling_margin - 0.0001)
        is_hidden = is_below_min or (str(p_val) in hidden_set)
        rate_tiers.append({
            'tier': p_val,
            'index': idx,
            'paise': p_val,
            'label': f"{p_val}p",
            'margin': margin,
            'margin_text': f"+₹{margin:.3f}",
            'rate': rate,
            'profit_pct': tier_profit_pct,
            'monthly_profit': tier_monthly_profit,
            'is_below_min': is_below_min,
            'is_hidden': is_hidden
        })
    return rate_tiers


def calculate_metrics(row, custom_rate=None):
    conn = get_db()
    
    # 1. Paper Master Link
    paper = None
    if 'paper_id' in row.keys() and row['paper_id']:
        p_row = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (row['paper_id'],)).fetchone()
        if p_row:
            paper = dict(p_row)
    if not paper:
        # Fallback to row parameters
        paper = {
            'id': 1,
            'name': 'ITC Poly Coated 150 GSM',
            'gsm': row['gsm'] or 150.0,
            'paper_rate_kg': row['paper_rate_kg'] or 104.0,
            'gst_rate_kg': row['gst_rate_kg'] or 10.0,
            'freight_rate_kg': row['freight_rate_kg'] or 2.0
        }

    # 2. Polybag Master Link (Product-Driven)
    polybag = None
    has_polybag = False
    if 'polybag_id' in row.keys() and row['polybag_id']:
        pb_row = conn.execute('SELECT * FROM polybag_masters WHERE id = ?', (row['polybag_id'],)).fetchone()
        if pb_row:
            polybag = dict(pb_row)
            has_polybag = True
    if not polybag and 'id' in row.keys() and row['id']:
        pb_row = conn.execute('SELECT * FROM polybag_masters WHERE cup_id = ? ORDER BY id DESC LIMIT 1', (row['id'],)).fetchone()
        if pb_row:
            polybag = dict(pb_row)
            has_polybag = True
    if not polybag:
        polybag = {
            'id': None,
            'name': 'No Polybag Attached',
            'length': 6.0,
            'width': 18.0,
            'line_type': 'Single Line',
            'packing_qty': 50
        }

    # 3. Carton Master Link (Product-Driven) + All Box Sizes for this Cup
    carton = None
    has_carton = False
    cup_cartons = []
    if 'id' in row.keys() and row['id']:
        linked_cid = row['carton_id'] if ('carton_id' in row.keys() and row['carton_id']) else -1
        all_ctn_rows = conn.execute(
            'SELECT * FROM carton_masters WHERE cup_id = ? OR id = ? ORDER BY capacity_pieces ASC, id ASC',
            (row['id'], linked_cid)
        ).fetchall()
        cup_cartons = [dict(r) for r in all_ctn_rows]
    if 'carton_id' in row.keys() and row['carton_id']:
        ctn_row = conn.execute('SELECT * FROM carton_masters WHERE id = ?', (row['carton_id'],)).fetchone()
        if ctn_row:
            carton = dict(ctn_row)
            has_carton = True
    if not carton and 'id' in row.keys() and row['id']:
        ctn_row = conn.execute('SELECT * FROM carton_masters WHERE cup_id = ? ORDER BY id DESC LIMIT 1', (row['id'],)).fetchone()
        if ctn_row:
            carton = dict(ctn_row)
            has_carton = True
    if not carton:
        carton = {
            'id': None,
            'name': 'No Carton Attached',
            'length': 15.0,
            'breadth': 16.0,
            'height': 23.0,
            'packing_qty': 4000,
            'capacity_pieces': 4000,
            'rate': 25.0
        }
    conn.close()

    # Weight Calculations (All 3 Decimals)
    row_keys = row.keys()
    blank_pcs = int(row['sample_pcs'] or 50)
    blank_weight_kg = float(row['sample_weight_kg'] or 0.077)
    per_piece_weight_kg = blank_weight_kg / blank_pcs
    per_piece_weight_gm = round(per_piece_weight_kg * 1000.0, 3)

    finished_cup_weight_gm = round(float(row['finished_cup_weight_gm'] or 1.850), 3)
    bottom_gross_weight_gm = float(row['bottom_gross_weight_gm'] or 0.0) if 'bottom_gross_weight_gm' in row_keys else 0.0
    bottom_rate_kg = round(float(row['bottom_rate_kg'] or 0.0), 2) if 'bottom_rate_kg' in row_keys else 0.0

    # Production Calculations
    production_per_day = int(row['production_per_day'] or 90000)
    working_days = int(row['working_days_month'] or 25)
    monthly_production = production_per_day * working_days

    blanks_required_day_kg = round((production_per_day * per_piece_weight_gm) / 1000.0, 2)
    blanks_required_month_kg = round(blanks_required_day_kg * working_days, 2)
    monthly_bottom_required_kg = round((monthly_production * bottom_gross_weight_gm) / 1000.0, 2)
    monthly_bottom_investment = round(monthly_bottom_required_kg * bottom_rate_kg, 2)

    # Paper Landed Cost (2 Decimals as requested)
    paper_rate = round(float(paper.get('paper_rate_kg', row['paper_rate_kg'] or 104.0)), 2)
    gst_rate = round(float(paper.get('gst_rate_kg', row['gst_rate_kg'] or 10.0)), 2)
    freight_rate = round(float(paper.get('freight_rate_kg', row['freight_rate_kg'] or 2.0)), 2)
    total_landed_rate_kg = round(paper_rate + gst_rate + freight_rate, 2)
    monthly_blank_investment = round(blanks_required_month_kg * total_landed_rate_kg, 2)

    # Base Costing (Per-cup breakdown: Blank + GST + Freight + Conversion)
    paper_blank_cost = round(paper_rate * per_piece_weight_kg, 3)
    gst_cost = round(gst_rate * per_piece_weight_kg, 3)
    freight_cost = round(freight_rate * per_piece_weight_kg, 3)
    blank_cost = round(total_landed_rate_kg * per_piece_weight_kg, 3)
    conversion_cost = round(float(row['conversion_cost'] or 0.120), 3)
    base_cost = round(blank_cost + conversion_cost, 3)

    # Selling Rate & Rate Tier Rules (Custom Min/Max Margin Range & Hide/Unhide)
    min_margin_paise = int(row['min_margin_paise']) if ('min_margin_paise' in row_keys and row['min_margin_paise'] is not None and int(row['min_margin_paise']) > 0) else max(1, int(round((float(row['min_selling_margin'] or 0.010)) * 100)))
    max_margin_paise = int(row['max_margin_paise']) if ('max_margin_paise' in row_keys and row['max_margin_paise'] is not None and int(row['max_margin_paise']) > 0) else max(9, min_margin_paise)
    if max_margin_paise < min_margin_paise:
        max_margin_paise = min_margin_paise
    margin_step_paise = int(row['margin_step_paise']) if ('margin_step_paise' in row_keys and row['margin_step_paise'] is not None and int(row['margin_step_paise']) > 0) else 1

    min_selling_margin = round(float(row['min_selling_margin'] if 'min_selling_margin' in row_keys and row['min_selling_margin'] is not None else min_margin_paise * 0.010), 3)
    if min_selling_margin < round(min_margin_paise * 0.010, 3) - 0.0001:
        min_selling_margin = round(min_margin_paise * 0.010, 3)
    max_selling_margin = round(max_margin_paise * 0.010, 3)
    hidden_tiers_str = str(row['hidden_rate_tiers'] if 'hidden_rate_tiers' in row_keys and row['hidden_rate_tiers'] else '')
    hidden_tiers_list = [t.strip() for t in hidden_tiers_str.split(',') if t.strip()]

    rounded_base_cost, allowed_price_presets = build_allowed_price_presets(
        base_cost=base_cost,
        min_selling_margin=min_selling_margin,
        max_selling_margin=max_selling_margin
    )
    min_allowed_rate = round(rounded_base_cost + min_selling_margin, 3)

    if custom_rate is not None:
        selling_rate = round(custom_rate, 3)
    else:
        saved_rate = row['selected_selling_rate']
        if saved_rate is not None and float(saved_rate) >= (min_allowed_rate - 0.0001):
            selling_rate = round(float(saved_rate), 3)
        else:
            selling_rate = min_allowed_rate

    profit_per_piece = round(selling_rate - base_cost, 3)
    monthly_profit = round(monthly_production * profit_per_piece, 2)

    # Dynamic Profit Matrix (Supports 1p-9p default OR any custom min-max range)
    rate_tiers = build_rate_tiers(
        base_cost=base_cost,
        monthly_production=monthly_production,
        min_p=min_margin_paise,
        max_p=max_margin_paise,
        step_p=margin_step_paise,
        min_selling_margin=min_selling_margin,
        hidden_tiers_list=hidden_tiers_list
    )

    # Percentage Share Analysis
    if selling_rate > 0:
        raw_material_pct = round((blank_cost / selling_rate) * 100.0, 1)
        conversion_pct = round((conversion_cost / selling_rate) * 100.0, 1)
        profit_pct = round((profit_per_piece / selling_rate) * 100.0, 1)
    else:
        raw_material_pct = conversion_pct = profit_pct = 0.0

    # Carton Capacity & Residual Leftover Space (Req 3)
    carton_capacity = int(carton.get('packing_qty') or carton.get('capacity_pieces') or 4000)
    carton_rate = round(float(carton.get('rate', 25.0)), 3)
    packaging_cost_per_piece = round((carton_rate / carton_capacity) if carton_capacity > 0 else 0.0, 3)
    sleeve_qty = int(polybag.get('packing_qty', 50))
    sleeves_per_carton = (carton_capacity // sleeve_qty) if sleeve_qty > 0 else 0
    carton_volume_cuin = round(float(carton.get('length', 15)) * float(carton.get('breadth', 16)) * float(carton.get('height', 23)), 1)

    daily_full_cartons = production_per_day // carton_capacity if carton_capacity > 0 else 0
    daily_leftover_pcs = production_per_day % carton_capacity if carton_capacity > 0 else 0
    daily_remaining_space = (carton_capacity - daily_leftover_pcs) if daily_leftover_pcs > 0 else 0
    daily_total_cartons = (production_per_day + carton_capacity - 1) // carton_capacity if carton_capacity > 0 else 0

    monthly_full_cartons = monthly_production // carton_capacity if carton_capacity > 0 else 0
    monthly_leftover_pcs = monthly_production % carton_capacity if carton_capacity > 0 else 0
    monthly_remaining_space = (carton_capacity - monthly_leftover_pcs) if monthly_leftover_pcs > 0 else 0
    monthly_total_cartons = (monthly_production + carton_capacity - 1) // carton_capacity if carton_capacity > 0 else 0
    carton_utilization_pct = round((daily_leftover_pcs / carton_capacity * 100.0) if carton_capacity > 0 else 0.0, 1)

    return {
        'id': row['id'],
        'name': row['name'],
        'gsm': row['gsm'] if 'gsm' in row.keys() and row['gsm'] else paper.get('gsm', 150.0),
        'blank_pcs': blank_pcs,
        'blank_weight_kg': blank_weight_kg,
        'sample_pcs': blank_pcs,
        'sample_weight_kg': blank_weight_kg,
        'per_piece_weight_kg': round(per_piece_weight_kg, 6),
        'per_piece_weight_gm': per_piece_weight_gm,
        'finished_cup_weight_gm': finished_cup_weight_gm,
        'bottom_gross_weight_gm': bottom_gross_weight_gm,
        'bottom_rate_kg': bottom_rate_kg,
        'production_per_day': production_per_day,
        'working_days_month': working_days,
        'monthly_production': monthly_production,
        'blanks_required_day_kg': blanks_required_day_kg,
        'blanks_required_month_kg': blanks_required_month_kg,
        'monthly_bottom_required_kg': monthly_bottom_required_kg,
        'monthly_bottom_investment': monthly_bottom_investment,
        'paper_rate_kg': paper_rate,
        'gst_rate_kg': gst_rate,
        'freight_rate_kg': freight_rate,
        'total_landed_rate_kg': total_landed_rate_kg,
        'monthly_blank_investment': monthly_blank_investment,
        'paper_blank_cost': paper_blank_cost,
        'gst_cost': gst_cost,
        'freight_cost': freight_cost,
        'blank_cost': blank_cost,
        'conversion_cost': conversion_cost,
        'base_cost': base_cost,
        'rounded_base_cost': rounded_base_cost,
        'allowed_price_presets': allowed_price_presets,
        'selling_rate': selling_rate,
        'profit_per_piece': profit_per_piece,
        'monthly_profit': monthly_profit,
        'min_selling_margin': min_selling_margin,
        'max_selling_margin': max_selling_margin,
        'min_margin_paise': min_margin_paise,
        'max_margin_paise': max_margin_paise,
        'margin_step_paise': margin_step_paise,
        'min_allowed_rate': min_allowed_rate,
        'hidden_rate_tiers': hidden_tiers_str,
        'raw_material_pct': raw_material_pct,
        'conversion_pct': conversion_pct,
        'profit_pct': profit_pct,
        'rate_tiers': rate_tiers,
        'paper_id': paper.get('id'),
        'paper': paper,
        'polybag_id': polybag.get('id'),
        'polybag': polybag,
        'has_polybag': has_polybag,
        'carton_id': carton.get('id'),
        'carton': carton,
        'cup_cartons': cup_cartons,
        'has_carton': has_carton,
        'packaging_cost_per_piece': packaging_cost_per_piece,
        # Carton Capacity & Stock Adjustment Metrics (Req 3)
        'carton_capacity': carton_capacity,
        'sleeves_per_carton': sleeves_per_carton,
        'carton_volume_cuin': carton_volume_cuin,
        'daily_full_cartons': daily_full_cartons,
        'daily_leftover_pcs': daily_leftover_pcs,
        'daily_remaining_space': daily_remaining_space,
        'daily_total_cartons': daily_total_cartons,
        'monthly_full_cartons': monthly_full_cartons,
        'monthly_leftover_pcs': monthly_leftover_pcs,
        'monthly_remaining_space': monthly_remaining_space,
        'monthly_total_cartons': monthly_total_cartons,
        'carton_utilization_pct': carton_utilization_pct
    }

def _natural_sort_key(text):
    """Natural ascending sort key so numbers like 90, 150, 175, 210 sort numerically."""
    s = str(text or '').strip().lower()
    parts = re.split(r'(\d+(?:\.\d+)?)', s)
    return [(0, float(p)) if re.fullmatch(r'\d+(?:\.\d+)?', p) else (1, p) for p in parts if p != '']


def _sort_papers(rows):
    return sorted(rows, key=lambda r: (float(r['gsm'] or 0), _natural_sort_key(r['name']), r['id']))


def _sort_cups(rows):
    def _key(r):
        rk = r.keys() if hasattr(r, 'keys') else r
        gsm_val = float(r['gsm'] or 0) if 'gsm' in rk else 0.0
        p_name = r['paper_name'] if 'paper_name' in rk and r['paper_name'] else ''
        return (gsm_val, _natural_sort_key(r['name']), _natural_sort_key(p_name), r['id'])
    return sorted(rows, key=_key)


@app.route('/')
def index():
    if not app.testing and os.environ.get('AMPACK_TESTING') != '1':
        firebase_sync.ensure_live_watcher(DB_PATH)
    conn = get_db()
    sizes = _sort_cups(conn.execute('''
        SELECT c.*, COALESCE(c.gsm, p.gsm, 150) as gsm, p.name as paper_name
        FROM cup_sizes c
        LEFT JOIN paper_masters p ON c.paper_id = p.id
    ''').fetchall())
    polybags = conn.execute('''
        SELECT pb.*, c.name as cup_name 
        FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id
        ORDER BY pb.id ASC
    ''').fetchall()
    cartons = conn.execute('''
        SELECT ct.*, c.name as cup_name 
        FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id
        ORDER BY ct.id ASC
    ''').fetchall()
    papers = _sort_papers(conn.execute('SELECT * FROM paper_masters').fetchall())
    conn.close()
    return render_template('index.html', sizes=sizes, polybags=polybags, cartons=cartons, papers=papers, app_version=app_version.APP_VERSION)

@app.route('/api/heartbeat', methods=['POST', 'GET'])
def api_heartbeat():
    global LAST_HEARTBEAT
    LAST_HEARTBEAT = time.time()
    return jsonify({'status': 'ok', 'time': LAST_HEARTBEAT})

# ----------------- CUP SIZES API -----------------
@app.route('/api/sizes')
def api_get_sizes():
    conn = get_db()
    sizes = conn.execute('''
        SELECT c.*, 
               COALESCE(c.gsm, p.gsm, 150) as gsm,
               p.name as paper_name, 
               pb.name as polybag_name, 
               ct.name as carton_name
        FROM cup_sizes c
        LEFT JOIN paper_masters p ON c.paper_id = p.id
        LEFT JOIN polybag_masters pb ON c.polybag_id = pb.id
        LEFT JOIN carton_masters ct ON c.carton_id = ct.id
    ''').fetchall()
    conn.close()
    return jsonify([dict(s) for s in _sort_cups(sizes)])

@app.route('/api/size/<int:size_id>')
def api_get_size(size_id):
    custom_rate = request.args.get('rate', type=float)
    conn = get_db()
    row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (size_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({'error': 'Size not found'}), 404
    data = calculate_metrics(row, custom_rate=custom_rate)
    return jsonify(data)

@app.route('/api/size/<int:size_id>', methods=['PUT'])
def api_update_size(size_id):
    data = request.json or {}
    conn = get_db()
    current = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (size_id,)).fetchone()
    if not current:
        conn.close()
        return jsonify({'error': 'Size not found'}), 404
    
    def get_val(key, default_type=None, alt_key=None):
        val = data.get(key)
        if val is None and alt_key:
            val = data.get(alt_key)
        if val is not None:
            if str(val).strip() == '' or str(val).lower() in ['none', 'null']:
                return None
            return default_type(val) if default_type else val
        return current[key] if key in current.keys() else None

    # Handle GSM: User input -> Selected paper stock GSM -> Current GSM -> 150.0
    paper_id = get_val('paper_id', int)
    p_row = None
    if paper_id:
        p_row = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (paper_id,)).fetchone()

    gsm_val = get_val('gsm', float)
    if gsm_val is None and p_row:
        gsm_val = float(p_row['gsm'])
    elif gsm_val is None:
        gsm_val = float(current['gsm'] or 150.0)

    p_bid = get_val('polybag_id', int)
    c_tid = get_val('carton_id', int)

    min_p = get_val('min_margin_paise', int)
    max_p = get_val('max_margin_paise', int)
    step_p = get_val('margin_step_paise', int)
    min_sm = get_val('min_selling_margin', float)
    if min_p is None:
        min_p = max(1, int(round((min_sm or 0.010) * 100)))
    if max_p is None:
        max_p = max(9, min_p)
    if max_p < min_p:
        max_p = min_p
    if step_p is None or step_p < 1:
        step_p = 1
    if min_sm is None:
        min_sm = round(min_p * 0.010, 3)
    max_sm = round(max_p * 0.010, 3)

    conn.execute('''
        UPDATE cup_sizes SET
            name = ?, gsm = ?, sample_pcs = ?, sample_weight_kg = ?,
            production_per_day = ?, working_days_month = ?,
            paper_rate_kg = ?, gst_rate_kg = ?, freight_rate_kg = ?,
            conversion_cost = ?, selected_selling_rate = ?,
            finished_cup_weight_gm = ?, bottom_gross_weight_gm = ?, bottom_rate_kg = ?,
            polybag_id = ?, carton_id = ?,
            paper_id = ?, min_selling_margin = ?, max_selling_margin = ?,
            min_margin_paise = ?, max_margin_paise = ?, margin_step_paise = ?,
            hidden_rate_tiers = ?
        WHERE id = ?
    ''', (
        get_val('name', str), gsm_val, 
        get_val('sample_pcs', int, 'blank_pcs'),
        get_val('sample_weight_kg', float, 'blank_weight_kg'), 
        get_val('production_per_day', int),
        get_val('working_days_month', int), get_val('paper_rate_kg', float),
        get_val('gst_rate_kg', float), get_val('freight_rate_kg', float),
        get_val('conversion_cost', float), get_val('selected_selling_rate', float),
        get_val('finished_cup_weight_gm', float),
        get_val('bottom_gross_weight_gm', float) or 0.0,
        get_val('bottom_rate_kg', float) or 0.0,
        p_bid, c_tid,
        paper_id, min_sm, max_sm,
        min_p, max_p, step_p,
        get_val('hidden_rate_tiers', str),
        size_id
    ))
    if p_bid:
        conn.execute("UPDATE polybag_masters SET cup_id = ? WHERE id = ?", (size_id, p_bid))
    if c_tid:
        conn.execute("UPDATE carton_masters SET cup_id = ? WHERE id = ?", (size_id, c_tid))
    _touch_sync_row(conn, 'cup_sizes', size_id)
    conn.commit()
    row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (size_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(calculate_metrics(row))

@app.route('/api/size', methods=['POST'])
def api_create_size():
    data = request.json or {}
    conn = get_db()
    cursor = conn.cursor()

    paper_id = data.get('paper_id')
    if paper_id is not None and str(paper_id).strip() not in ['', 'none', 'null', '0']:
        paper_id = int(paper_id)
    else:
        p_first = conn.execute('SELECT id FROM paper_masters ORDER BY id ASC LIMIT 1').fetchone()
        paper_id = p_first['id'] if p_first else None

    p_row = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (paper_id,)).fetchone() if paper_id else None
    default_gsm = float(p_row['gsm']) if p_row else 175.0
    gsm_val = float(data.get('gsm', default_gsm))

    polybag_id = data.get('polybag_id')
    if polybag_id is not None and str(polybag_id).strip() not in ['', 'none', 'null', '0']:
        polybag_id = int(polybag_id)
    else:
        polybag_id = None

    carton_id = data.get('carton_id')
    if carton_id is not None and str(carton_id).strip() not in ['', 'none', 'null', '0']:
        carton_id = int(carton_id)
    else:
        carton_id = None

    min_p = int(data.get('min_margin_paise') or max(1, int(round(float(data.get('min_selling_margin', 0.010)) * 100))))
    max_p = int(data.get('max_margin_paise') or max(9, min_p))
    if max_p < min_p:
        max_p = min_p
    step_p = max(1, int(data.get('margin_step_paise') or 1))
    min_sm = float(data.get('min_selling_margin', round(min_p * 0.010, 3)))
    max_sm = round(max_p * 0.010, 3)

    cursor.execute('''
        INSERT INTO cup_sizes (
            name, gsm, sample_pcs, sample_weight_kg, production_per_day,
            working_days_month, paper_rate_kg, gst_rate_kg, freight_rate_kg,
            conversion_cost, selected_selling_rate, finished_cup_weight_gm,
            bottom_gross_weight_gm, bottom_rate_kg,
            polybag_id, carton_id, paper_id, min_selling_margin, max_selling_margin,
            min_margin_paise, max_margin_paise, margin_step_paise, hidden_rate_tiers
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data.get('name', 'New Size'), gsm_val, 
        data.get('blank_pcs', data.get('sample_pcs', 50)),
        data.get('blank_weight_kg', data.get('sample_weight_kg', 0.088)), 
        data.get('production_per_day', 90000),
        data.get('working_days_month', 25), data.get('paper_rate_kg', 104.0),
        data.get('gst_rate_kg', 10.0), data.get('freight_rate_kg', 2.0),
        data.get('conversion_cost', 0.120), data.get('selected_selling_rate', 0.350),
        data.get('finished_cup_weight_gm', 2.100),
        float(data.get('bottom_gross_weight_gm') or 0.0),
        float(data.get('bottom_rate_kg') or 0.0),
        polybag_id, carton_id,
        paper_id, min_sm, max_sm,
        min_p, max_p, step_p,
        data.get('hidden_rate_tiers', '')
    ))
    new_id = cursor.lastrowid
    if polybag_id:
        conn.execute("UPDATE polybag_masters SET cup_id = ? WHERE id = ?", (new_id, polybag_id))
    if carton_id:
        conn.execute("UPDATE carton_masters SET cup_id = ? WHERE id = ?", (new_id, carton_id))
    _touch_sync_row(conn, 'cup_sizes', new_id)
    conn.commit()
    row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (new_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(calculate_metrics(row))

@app.route('/api/size/<int:size_id>', methods=['DELETE'])
def api_delete_size(size_id):
    conn = get_db()
    firebase_sync.record_tombstones(conn, 'cup_sizes', [size_id])
    conn.execute('DELETE FROM cup_sizes WHERE id = ?', (size_id,))
    pb_ids = [r[0] for r in conn.execute("SELECT id FROM polybag_masters WHERE cup_id = ?", (size_id,)).fetchall()]
    ct_ids = [r[0] for r in conn.execute("SELECT id FROM carton_masters WHERE cup_id = ?", (size_id,)).fetchall()]
    sc_ids = [r[0] for r in conn.execute("SELECT id FROM saved_costings WHERE cup_id = ?", (size_id,)).fetchall()]
    conn.execute("UPDATE polybag_masters SET cup_id = NULL WHERE cup_id = ?", (size_id,))
    conn.execute("UPDATE carton_masters SET cup_id = NULL WHERE cup_id = ?", (size_id,))
    conn.execute("UPDATE saved_costings SET cup_id = NULL WHERE cup_id = ?", (size_id,))
    for rid in pb_ids:
        _touch_sync_row(conn, 'polybag_masters', rid)
    for rid in ct_ids:
        _touch_sync_row(conn, 'carton_masters', rid)
    for rid in sc_ids:
        _touch_sync_row(conn, 'saved_costings', rid)
    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'message': 'Size deleted successfully'})

# ----------------- PAPER MASTERS API (Req 2) -----------------
@app.route('/api/papers')
def api_get_papers():
    conn = get_db()
    rows = conn.execute('SELECT * FROM paper_masters').fetchall()
    conn.close()
    return jsonify([dict(r) for r in _sort_papers(rows)])

@app.route('/api/paper', methods=['POST'])
def api_create_paper():
    data = request.json or {}
    name = data.get('name', 'New Paper Stock')
    gsm = float(data.get('gsm', 175.0))
    paper_rate_kg = float(data.get('paper_rate_kg', 104.0))
    gst_rate_kg = float(data.get('gst_rate_kg', 10.0))
    freight_rate_kg = float(data.get('freight_rate_kg', 2.0))
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO paper_masters (name, gsm, paper_rate_kg, gst_rate_kg, freight_rate_kg)
        VALUES (?, ?, ?, ?, ?)
    ''', (name, gsm, paper_rate_kg, gst_rate_kg, freight_rate_kg))
    new_id = cur.lastrowid
    _touch_sync_row(conn, 'paper_masters', new_id)
    conn.commit()
    row = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (new_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/paper/<int:pid>', methods=['PUT'])
def api_update_paper(pid):
    data = request.json or {}
    conn = get_db()
    current = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (pid,)).fetchone()
    if not current:
        conn.close()
        return jsonify({'error': 'Paper not found'}), 404
    
    name = data.get('name', current['name'])
    gsm = float(data.get('gsm', current['gsm']))
    paper_rate_kg = float(data.get('paper_rate_kg', current['paper_rate_kg']))
    gst_rate_kg = float(data.get('gst_rate_kg', current['gst_rate_kg']))
    freight_rate_kg = float(data.get('freight_rate_kg', current['freight_rate_kg']))
    
    conn.execute('''
        UPDATE paper_masters SET
            name = ?, gsm = ?, paper_rate_kg = ?, gst_rate_kg = ?, freight_rate_kg = ?
        WHERE id = ?
    ''', (name, gsm, paper_rate_kg, gst_rate_kg, freight_rate_kg, pid))
    _touch_sync_row(conn, 'paper_masters', pid)
    conn.commit()
    row = conn.execute('SELECT * FROM paper_masters WHERE id = ?', (pid,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/paper/<int:pid>', methods=['DELETE'])
def api_delete_paper(pid):
    conn = get_db()
    firebase_sync.record_tombstones(conn, 'paper_masters', [pid])
    conn.execute('DELETE FROM paper_masters WHERE id = ?', (pid,))
    cup_ids = [r[0] for r in conn.execute("SELECT id FROM cup_sizes WHERE paper_id = ?", (pid,)).fetchall()]
    conn.execute("UPDATE cup_sizes SET paper_id = NULL WHERE paper_id = ?", (pid,))
    for rid in cup_ids:
        _touch_sync_row(conn, 'cup_sizes', rid)
    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'message': 'Paper deleted successfully'})

# ----------------- POLYBAG MASTERS API (Product-Driven) -----------------
@app.route('/api/polybags')
def api_get_polybags():
    conn = get_db()
    rows = conn.execute('''
        SELECT pb.*, c.name as cup_name 
        FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id
        ORDER BY pb.id ASC
    ''').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/polybag', methods=['POST'])
def api_create_polybag():
    data = request.json or {}
    length = float(data.get('length', 6.0))
    width = float(data.get('width', 18.0))
    line_type = data.get('line_type', 'Single Line')
    packing_qty = max(1, int(data.get('packing_qty', 50) or 50))
    packet_qty = max(1, int(data.get('packet_qty', 100) or 100))
    total_pb_pcs = packing_qty * packet_qty
    cup_id = data.get('cup_id')
    if cup_id is not None and str(cup_id).strip() != '' and str(cup_id).lower() != 'none':
        cup_id = int(cup_id)
    else:
        cup_id = None
    name = data.get('name') or f"{length:g} x {width:g} inch ({line_type} - {packing_qty} X {packet_qty} ({total_pb_pcs} PCS))"
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO polybag_masters (name, length, width, line_type, packing_qty, packet_qty, cup_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (name, length, width, line_type, packing_qty, packet_qty, cup_id))
    new_id = cur.lastrowid
    if cup_id:
        conn.execute("UPDATE cup_sizes SET polybag_id = ? WHERE id = ?", (new_id, cup_id))
        _touch_sync_row(conn, 'cup_sizes', cup_id)
    _touch_sync_row(conn, 'polybag_masters', new_id)
    conn.commit()
    row = conn.execute('''
        SELECT pb.*, c.name as cup_name 
        FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id
        WHERE pb.id = ?
    ''', (new_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/polybag/<int:pid>', methods=['PUT'])
def api_update_polybag(pid):
    data = request.json or {}
    conn = get_db()
    current = conn.execute('SELECT * FROM polybag_masters WHERE id = ?', (pid,)).fetchone()
    if not current:
        conn.close()
        return jsonify({'error': 'Polybag not found'}), 404
    
    length = float(data.get('length', current['length']))
    width = float(data.get('width', current['width']))
    line_type = data.get('line_type', current['line_type'])
    packing_qty = max(1, int(data.get('packing_qty', current['packing_qty']) or 50))
    cur_pkt = current['packet_qty'] if ('packet_qty' in current.keys() and current['packet_qty']) else 100
    packet_qty = max(1, int(data.get('packet_qty', cur_pkt) or 100))
    total_pb_pcs = packing_qty * packet_qty
    cup_id = data.get('cup_id')
    if cup_id is not None and str(cup_id).strip() != '' and str(cup_id).lower() != 'none':
        cup_id = int(cup_id)
    elif 'cup_id' in current.keys():
        cup_id = current['cup_id']
    else:
        cup_id = None
    name = data.get('name') or f"{length:g} x {width:g} inch ({line_type} - {packing_qty} X {packet_qty} ({total_pb_pcs} PCS))"
    
    conn.execute('''
        UPDATE polybag_masters SET
            name = ?, length = ?, width = ?, line_type = ?, packing_qty = ?, packet_qty = ?, cup_id = ?
        WHERE id = ?
    ''', (name, length, width, line_type, packing_qty, packet_qty, cup_id, pid))
    if cup_id:
        conn.execute("UPDATE cup_sizes SET polybag_id = ? WHERE id = ?", (pid, cup_id))
        _touch_sync_row(conn, 'cup_sizes', cup_id)
    _touch_sync_row(conn, 'polybag_masters', pid)
    conn.commit()
    row = conn.execute('''
        SELECT pb.*, c.name as cup_name 
        FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id
        WHERE pb.id = ?
    ''', (pid,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/polybag/<int:pid>', methods=['DELETE'])
def api_delete_polybag(pid):
    conn = get_db()
    firebase_sync.record_tombstones(conn, 'polybag_masters', [pid])
    conn.execute('DELETE FROM polybag_masters WHERE id = ?', (pid,))
    cup_ids = [r[0] for r in conn.execute("SELECT id FROM cup_sizes WHERE polybag_id = ?", (pid,)).fetchall()]
    conn.execute("UPDATE cup_sizes SET polybag_id = NULL WHERE polybag_id = ?", (pid,))
    for rid in cup_ids:
        _touch_sync_row(conn, 'cup_sizes', rid)
    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'message': 'Polybag deleted successfully'})

# ----------------- CARTON MASTERS API (Product-Driven & Capacity) -----------------
@app.route('/api/cartons')
def api_get_cartons():
    conn = get_db()
    rows = conn.execute('''
        SELECT ct.*, c.name as cup_name 
        FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id
        ORDER BY ct.id ASC
    ''').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/carton', methods=['POST'])
def api_create_carton():
    data = request.json or {}
    length = float(data.get('length', 15.0))
    breadth = float(data.get('breadth', 16.0))
    height = float(data.get('height', 23.0))
    polybag_sleeves = max(1, int(data.get('polybag_sleeves') or 80))
    cups_per_packet = max(1, int(data.get('cups_per_packet') or 50))
    if data.get('polybag_sleeves') is not None or data.get('cups_per_packet') is not None:
        capacity_pieces = polybag_sleeves * cups_per_packet
        packing_qty = capacity_pieces
    else:
        packing_qty = int(data.get('packing_qty', 4000))
        capacity_pieces = int(data.get('capacity_pieces', packing_qty))
        polybag_sleeves = max(1, round(capacity_pieces / cups_per_packet))
    rate = float(data.get('rate', 25.0))
    extra_space_note = data.get('extra_space_note', '')
    cup_id = data.get('cup_id')
    if cup_id is not None and str(cup_id).strip() != '' and str(cup_id).lower() != 'none':
        cup_id = int(cup_id)
    else:
        cup_id = None
    name = data.get('name') or f"{length:g} x {breadth:g} x {height:g} inch ({capacity_pieces} cups @ Rs {rate:g})"
    
    conn = get_db()
    cur = conn.cursor()
    cur.execute('''
        INSERT INTO carton_masters (name, length, breadth, height, polybag_sleeves, cups_per_packet, packing_qty, capacity_pieces, rate, extra_space_note, cup_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (name, length, breadth, height, polybag_sleeves, cups_per_packet, packing_qty, capacity_pieces, rate, extra_space_note, cup_id))
    new_id = cur.lastrowid
    if cup_id:
        conn.execute("UPDATE cup_sizes SET carton_id = ? WHERE id = ?", (new_id, cup_id))
        _touch_sync_row(conn, 'cup_sizes', cup_id)
    _touch_sync_row(conn, 'carton_masters', new_id)
    conn.commit()
    row = conn.execute('''
        SELECT ct.*, c.name as cup_name 
        FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id
        WHERE ct.id = ?
    ''', (new_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/carton/<int:cid>', methods=['PUT'])
def api_update_carton(cid):
    data = request.json or {}
    conn = get_db()
    current = conn.execute('SELECT * FROM carton_masters WHERE id = ?', (cid,)).fetchone()
    if not current:
        conn.close()
        return jsonify({'error': 'Carton not found'}), 404
    
    length = float(data.get('length', current['length']))
    breadth = float(data.get('breadth', current['breadth']))
    height = float(data.get('height', current['height']))
    cur_sleeves = current['polybag_sleeves'] if 'polybag_sleeves' in current.keys() and current['polybag_sleeves'] else 80
    cur_cups_pkt = current['cups_per_packet'] if 'cups_per_packet' in current.keys() and current['cups_per_packet'] else 50
    polybag_sleeves = max(1, int(data.get('polybag_sleeves', cur_sleeves)))
    cups_per_packet = max(1, int(data.get('cups_per_packet', cur_cups_pkt)))
    if data.get('polybag_sleeves') is not None or data.get('cups_per_packet') is not None:
        capacity_pieces = polybag_sleeves * cups_per_packet
        packing_qty = capacity_pieces
    else:
        packing_qty = int(data.get('packing_qty', current['packing_qty']))
        capacity_pieces = int(data.get('capacity_pieces', packing_qty))
    rate = float(data.get('rate', current['rate']))
    extra_space_note = data.get('extra_space_note', current['extra_space_note'] if 'extra_space_note' in current.keys() else '')
    cup_id = data.get('cup_id')
    if cup_id is not None and str(cup_id).strip() != '' and str(cup_id).lower() != 'none':
        cup_id = int(cup_id)
    elif 'cup_id' in current.keys():
        cup_id = current['cup_id']
    else:
        cup_id = None
    name = data.get('name') or f"{length:g} x {breadth:g} x {height:g} inch ({capacity_pieces} cups @ Rs {rate:g})"
    
    conn.execute('''
        UPDATE carton_masters SET
            name = ?, length = ?, breadth = ?, height = ?, polybag_sleeves = ?, cups_per_packet = ?, packing_qty = ?, capacity_pieces = ?, rate = ?, extra_space_note = ?, cup_id = ?
        WHERE id = ?
    ''', (name, length, breadth, height, polybag_sleeves, cups_per_packet, packing_qty, capacity_pieces, rate, extra_space_note, cup_id, cid))
    if cup_id:
        conn.execute("UPDATE cup_sizes SET carton_id = ? WHERE id = ?", (cid, cup_id))
        _touch_sync_row(conn, 'cup_sizes', cup_id)
    _touch_sync_row(conn, 'carton_masters', cid)
    conn.commit()
    row = conn.execute('''
        SELECT ct.*, c.name as cup_name 
        FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id
        WHERE ct.id = ?
    ''', (cid,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(dict(row))

@app.route('/api/carton/<int:cid>', methods=['DELETE'])
def api_delete_carton(cid):
    conn = get_db()
    firebase_sync.record_tombstones(conn, 'carton_masters', [cid])
    conn.execute('DELETE FROM carton_masters WHERE id = ?', (cid,))
    cup_ids = [r[0] for r in conn.execute("SELECT id FROM cup_sizes WHERE carton_id = ?", (cid,)).fetchall()]
    conn.execute("UPDATE cup_sizes SET carton_id = NULL WHERE carton_id = ?", (cid,))
    for rid in cup_ids:
        _touch_sync_row(conn, 'cup_sizes', rid)
    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'message': 'Carton deleted successfully'})

# ----------------- BULK DELETE API (Single & Select All Support) -----------------
@app.route('/api/bulk-delete', methods=['POST'])
def api_bulk_delete():
    data = request.json or {}
    item_type = data.get('type')
    raw_ids = data.get('ids', [])
    if not raw_ids or not isinstance(raw_ids, list):
        return jsonify({'error': 'No IDs provided'}), 400
    
    ids = []
    for x in raw_ids:
        try:
            ids.append(int(x))
        except (ValueError, TypeError):
            continue

    if not ids:
        return jsonify({'error': 'No valid IDs provided'}), 400

    table_map = {
        'paper': 'paper_masters',
        'cup': 'cup_sizes',
        'polybag': 'polybag_masters',
        'carton': 'carton_masters',
        'saved_costing': 'saved_costings'
    }
    table = table_map.get(item_type)
    if not table:
        return jsonify({'error': 'Invalid item type'}), 400

    conn = get_db()
    cursor = conn.cursor()
    firebase_sync.record_tombstones(conn, table, ids)
    placeholders = ','.join(['?'] * len(ids))
    cursor.execute(f"DELETE FROM {table} WHERE id IN ({placeholders})", ids)
    
    # Unlink all references cleanly without blocking or looping
    if item_type == 'cup':
        pb_ids = [r[0] for r in cursor.execute(f"SELECT id FROM polybag_masters WHERE cup_id IN ({placeholders})", ids).fetchall()]
        ct_ids = [r[0] for r in cursor.execute(f"SELECT id FROM carton_masters WHERE cup_id IN ({placeholders})", ids).fetchall()]
        sc_ids = [r[0] for r in cursor.execute(f"SELECT id FROM saved_costings WHERE cup_id IN ({placeholders})", ids).fetchall()]
        cursor.execute(f"UPDATE polybag_masters SET cup_id = NULL WHERE cup_id IN ({placeholders})", ids)
        cursor.execute(f"UPDATE carton_masters SET cup_id = NULL WHERE cup_id IN ({placeholders})", ids)
        cursor.execute(f"UPDATE saved_costings SET cup_id = NULL WHERE cup_id IN ({placeholders})", ids)
        for rid in pb_ids:
            _touch_sync_row(conn, 'polybag_masters', rid)
        for rid in ct_ids:
            _touch_sync_row(conn, 'carton_masters', rid)
        for rid in sc_ids:
            _touch_sync_row(conn, 'saved_costings', rid)
    elif item_type == 'polybag':
        cup_ids = [r[0] for r in cursor.execute(f"SELECT id FROM cup_sizes WHERE polybag_id IN ({placeholders})", ids).fetchall()]
        cursor.execute(f"UPDATE cup_sizes SET polybag_id = NULL WHERE polybag_id IN ({placeholders})", ids)
        for rid in cup_ids:
            _touch_sync_row(conn, 'cup_sizes', rid)
    elif item_type == 'carton':
        cup_ids = [r[0] for r in cursor.execute(f"SELECT id FROM cup_sizes WHERE carton_id IN ({placeholders})", ids).fetchall()]
        cursor.execute(f"UPDATE cup_sizes SET carton_id = NULL WHERE carton_id IN ({placeholders})", ids)
        for rid in cup_ids:
            _touch_sync_row(conn, 'cup_sizes', rid)
    elif item_type == 'paper':
        cup_ids = [r[0] for r in cursor.execute(f"SELECT id FROM cup_sizes WHERE paper_id IN ({placeholders})", ids).fetchall()]
        cursor.execute(f"UPDATE cup_sizes SET paper_id = NULL WHERE paper_id IN ({placeholders})", ids)
        for rid in cup_ids:
            _touch_sync_row(conn, 'cup_sizes', rid)

    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'deleted': len(ids)})


# ----------------- SAVED COSTINGS API -----------------
def _serialize_saved_costing(row):
    d = dict(row)
    hidden_list = [t.strip() for t in str(d.get('hidden_rate_tiers') or '').split(',') if t.strip()]
    base_cost = float(d.get('base_cost') or 0.0)
    min_sm = float(d.get('min_selling_margin') or 0.010)
    max_sm = float(d.get('max_selling_margin') or 0.090)
    rounded_base, presets = build_allowed_price_presets(base_cost, min_sm, max_sm)
    d['rounded_base_cost'] = rounded_base
    d['allowed_price_presets'] = presets
    d['bottom_gross_weight_gm'] = float(d.get('bottom_gross_weight_gm') or 0.0)
    d['bottom_rate_kg'] = float(d.get('bottom_rate_kg') or 0.0)
    monthly_prod = int(d.get('monthly_production') or 0)
    d['monthly_bottom_required_kg'] = round((monthly_prod * d['bottom_gross_weight_gm']) / 1000.0, 2)
    d['monthly_bottom_investment'] = round(d['monthly_bottom_required_kg'] * d['bottom_rate_kg'], 2)
    d['rate_tiers'] = build_rate_tiers(
        base_cost=base_cost,
        monthly_production=monthly_prod,
        min_p=int(d.get('min_margin_paise') or 1),
        max_p=int(d.get('max_margin_paise') or 9),
        step_p=int(d.get('margin_step_paise') or 1),
        min_selling_margin=min_sm,
        hidden_tiers_list=hidden_list
    )
    return d


@app.route('/api/saved-costings')
def api_get_saved_costings():
    conn = get_db()
    rows = conn.execute('SELECT * FROM saved_costings ORDER BY id DESC').fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route('/api/saved-costing/<int:sc_id>')
def api_get_saved_costing(sc_id):
    conn = get_db()
    row = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (sc_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({'error': 'Saved costing not found'}), 404
    return jsonify(_serialize_saved_costing(row))


@app.route('/api/saved-costing', methods=['POST'])
def api_create_saved_costing():
    data = request.json or {}
    cup_id = data.get('cup_id')
    selling_rate_in = data.get('selling_rate')
    notes = str(data.get('notes', '')).strip()
    saved_date_in = str(data.get('saved_date', '')).strip()
    now_str = datetime.now().strftime('%d-%b-%Y %I:%M %p')
    saved_date = saved_date_in if saved_date_in else now_str

    conn = get_db()
    metrics = None
    if cup_id:
        row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (int(cup_id),)).fetchone()
        if row:
            custom_rate = float(selling_rate_in) if selling_rate_in is not None else None
            metrics = calculate_metrics(row, custom_rate=custom_rate)
            # Also remember the latest selected selling rate on cup_sizes
            if custom_rate is not None:
                conn.execute('UPDATE cup_sizes SET selected_selling_rate = ? WHERE id = ?', (round(custom_rate, 3), int(cup_id)))

    if metrics:
        cup_name = str(data.get('cup_name') or metrics['name'])
        paper_name = metrics['paper']['name'] if metrics.get('paper') else ''
        gsm = metrics['gsm']
        blank_pcs = metrics['blank_pcs']
        blank_weight_kg = metrics['blank_weight_kg']
        per_piece_weight_gm = metrics['per_piece_weight_gm']
        finished_cup_weight_gm = metrics['finished_cup_weight_gm']
        bottom_gross_weight_gm = metrics.get('bottom_gross_weight_gm', 0.0)
        bottom_rate_kg = metrics.get('bottom_rate_kg', 0.0)
        production_per_day = metrics['production_per_day']
        working_days_month = metrics['working_days_month']
        monthly_production = metrics['monthly_production']
        paper_rate_kg = metrics['paper_rate_kg']
        gst_rate_kg = metrics['gst_rate_kg']
        freight_rate_kg = metrics['freight_rate_kg']
        total_landed_rate_kg = metrics['total_landed_rate_kg']
        blank_cost = metrics['blank_cost']
        conversion_cost = metrics['conversion_cost']
        base_cost = metrics['base_cost']
        selling_rate = metrics['selling_rate']
        profit_per_piece = metrics['profit_per_piece']
        monthly_profit = metrics['monthly_profit']
        min_selling_margin = metrics['min_selling_margin']
        max_selling_margin = metrics['max_selling_margin']
        min_margin_paise = metrics['min_margin_paise']
        max_margin_paise = metrics['max_margin_paise']
        margin_step_paise = metrics['margin_step_paise']
        hidden_rate_tiers = metrics['hidden_rate_tiers']
        raw_material_pct = metrics['raw_material_pct']
        conversion_pct = metrics['conversion_pct']
        profit_pct = metrics['profit_pct']
        polybag_name = metrics['polybag']['name'] if metrics.get('has_polybag') and metrics.get('polybag') else 'Not Attached'
        carton_name = metrics['carton']['name'] if metrics.get('has_carton') and metrics.get('carton') else 'Not Attached'
    else:
        cup_name = str(data.get('cup_name') or 'Custom Costing')
        paper_name = str(data.get('paper_name', ''))
        gsm = float(data.get('gsm', 150.0))
        blank_pcs = int(data.get('blank_pcs', 50))
        blank_weight_kg = float(data.get('blank_weight_kg', 0.077))
        per_piece_weight_gm = round((blank_weight_kg / blank_pcs) * 1000.0, 3) if blank_pcs > 0 else 0.0
        finished_cup_weight_gm = float(data.get('finished_cup_weight_gm', 1.850))
        bottom_gross_weight_gm = float(data.get('bottom_gross_weight_gm', 0.0))
        bottom_rate_kg = float(data.get('bottom_rate_kg', 0.0))
        production_per_day = int(data.get('production_per_day', 90000))
        working_days_month = int(data.get('working_days_month', 25))
        monthly_production = production_per_day * working_days_month
        paper_rate_kg = float(data.get('paper_rate_kg', 104.0))
        gst_rate_kg = float(data.get('gst_rate_kg', 10.0))
        freight_rate_kg = float(data.get('freight_rate_kg', 2.0))
        total_landed_rate_kg = round(paper_rate_kg + gst_rate_kg + freight_rate_kg, 2)
        blank_cost = float(data.get('blank_cost', 0.0))
        conversion_cost = float(data.get('conversion_cost', 0.120))
        base_cost = round(blank_cost + conversion_cost, 3)
        selling_rate = round(float(selling_rate_in if selling_rate_in is not None else base_cost + 0.010), 3)
        profit_per_piece = round(selling_rate - base_cost, 3)
        monthly_profit = round(monthly_production * profit_per_piece, 2)
        min_selling_margin = float(data.get('min_selling_margin', 0.010))
        max_selling_margin = float(data.get('max_selling_margin', 0.090))
        min_margin_paise = int(data.get('min_margin_paise', 1))
        max_margin_paise = int(data.get('max_margin_paise', 9))
        margin_step_paise = int(data.get('margin_step_paise', 1))
        hidden_rate_tiers = str(data.get('hidden_rate_tiers', ''))
        raw_material_pct = round((blank_cost / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        conversion_pct = round((conversion_cost / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        profit_pct = round((profit_per_piece / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        polybag_name = str(data.get('polybag_name', 'Not Attached'))
        carton_name = str(data.get('carton_name', 'Not Attached'))

    cur = conn.cursor()
    cur.execute('''
        INSERT INTO saved_costings (
            cup_id, cup_name, paper_name, gsm, blank_pcs, blank_weight_kg,
            per_piece_weight_gm, finished_cup_weight_gm, bottom_gross_weight_gm, bottom_rate_kg,
            production_per_day,
            working_days_month, monthly_production, paper_rate_kg, gst_rate_kg,
            freight_rate_kg, total_landed_rate_kg, blank_cost, conversion_cost,
            base_cost, selling_rate, profit_per_piece, monthly_profit,
            min_selling_margin, max_selling_margin, min_margin_paise,
            max_margin_paise, margin_step_paise, hidden_rate_tiers,
            raw_material_pct, conversion_pct, profit_pct,
            polybag_name, carton_name, notes, saved_date, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        int(cup_id) if cup_id else None, cup_name, paper_name, gsm, blank_pcs, blank_weight_kg,
        per_piece_weight_gm, finished_cup_weight_gm, bottom_gross_weight_gm, bottom_rate_kg,
        production_per_day,
        working_days_month, monthly_production, paper_rate_kg, gst_rate_kg,
        freight_rate_kg, total_landed_rate_kg, blank_cost, conversion_cost,
        base_cost, selling_rate, profit_per_piece, monthly_profit,
        min_selling_margin, max_selling_margin, min_margin_paise,
        max_margin_paise, margin_step_paise, hidden_rate_tiers,
        raw_material_pct, conversion_pct, profit_pct,
        polybag_name, carton_name, notes, saved_date, now_str
    ))
    new_id = cur.lastrowid
    _touch_sync_row(conn, 'saved_costings', new_id)
    conn.commit()
    saved_row = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (new_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(_serialize_saved_costing(saved_row))


@app.route('/api/saved-costing/<int:sc_id>', methods=['PUT'])
def api_update_saved_costing(sc_id):
    data = request.json or {}
    conn = get_db()
    current = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (sc_id,)).fetchone()
    if not current:
        conn.close()
        return jsonify({'error': 'Saved costing not found'}), 404

    now_str = datetime.now().strftime('%d-%b-%Y %I:%M %p')
    cup_id = data.get('cup_id', current['cup_id'])
    notes = str(data.get('notes', current['notes'] or '')).strip()
    saved_date = str(data.get('saved_date', current['saved_date'])).strip() or current['saved_date']
    selling_rate = round(float(data.get('selling_rate', current['selling_rate'])), 3)

    # If refresh_from_cup is True and cup still exists, pull latest cup/paper specs
    refresh = bool(data.get('refresh_from_cup', False))
    metrics = None
    if refresh and cup_id:
        row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (int(cup_id),)).fetchone()
        if row:
            metrics = calculate_metrics(row, custom_rate=selling_rate)

    if metrics:
        cup_name = str(data.get('cup_name') or metrics['name'])
        paper_name = metrics['paper']['name'] if metrics.get('paper') else ''
        gsm = metrics['gsm']
        blank_pcs = metrics['blank_pcs']
        blank_weight_kg = metrics['blank_weight_kg']
        per_piece_weight_gm = metrics['per_piece_weight_gm']
        finished_cup_weight_gm = metrics['finished_cup_weight_gm']
        bottom_gross_weight_gm = metrics.get('bottom_gross_weight_gm', 0.0)
        bottom_rate_kg = metrics.get('bottom_rate_kg', 0.0)
        production_per_day = metrics['production_per_day']
        working_days_month = metrics['working_days_month']
        monthly_production = metrics['monthly_production']
        paper_rate_kg = metrics['paper_rate_kg']
        gst_rate_kg = metrics['gst_rate_kg']
        freight_rate_kg = metrics['freight_rate_kg']
        total_landed_rate_kg = metrics['total_landed_rate_kg']
        blank_cost = metrics['blank_cost']
        conversion_cost = metrics['conversion_cost']
        base_cost = metrics['base_cost']
        selling_rate = metrics['selling_rate']
        profit_per_piece = metrics['profit_per_piece']
        monthly_profit = metrics['monthly_profit']
        min_selling_margin = metrics['min_selling_margin']
        max_selling_margin = metrics['max_selling_margin']
        min_margin_paise = metrics['min_margin_paise']
        max_margin_paise = metrics['max_margin_paise']
        margin_step_paise = metrics['margin_step_paise']
        hidden_rate_tiers = metrics['hidden_rate_tiers']
        raw_material_pct = metrics['raw_material_pct']
        conversion_pct = metrics['conversion_pct']
        profit_pct = metrics['profit_pct']
        polybag_name = metrics['polybag']['name'] if metrics.get('has_polybag') and metrics.get('polybag') else 'Not Attached'
        carton_name = metrics['carton']['name'] if metrics.get('has_carton') and metrics.get('carton') else 'Not Attached'
    else:
        cup_name = str(data.get('cup_name', current['cup_name']))
        paper_name = str(data.get('paper_name', current['paper_name']))
        gsm = float(data.get('gsm', current['gsm']))
        blank_pcs = int(data.get('blank_pcs', current['blank_pcs']))
        blank_weight_kg = float(data.get('blank_weight_kg', current['blank_weight_kg']))
        per_piece_weight_gm = round((blank_weight_kg / blank_pcs) * 1000.0, 3) if blank_pcs > 0 else float(current['per_piece_weight_gm'])
        finished_cup_weight_gm = float(data.get('finished_cup_weight_gm', current['finished_cup_weight_gm']))
        cur_keys = current.keys()
        bottom_gross_weight_gm = float(data.get('bottom_gross_weight_gm', current['bottom_gross_weight_gm'] if 'bottom_gross_weight_gm' in cur_keys and current['bottom_gross_weight_gm'] is not None else 0.0))
        bottom_rate_kg = float(data.get('bottom_rate_kg', current['bottom_rate_kg'] if 'bottom_rate_kg' in cur_keys and current['bottom_rate_kg'] is not None else 0.0))
        production_per_day = int(data.get('production_per_day', current['production_per_day']))
        working_days_month = int(data.get('working_days_month', current['working_days_month']))
        monthly_production = production_per_day * working_days_month
        paper_rate_kg = float(data.get('paper_rate_kg', current['paper_rate_kg']))
        gst_rate_kg = float(data.get('gst_rate_kg', current['gst_rate_kg']))
        freight_rate_kg = float(data.get('freight_rate_kg', current['freight_rate_kg']))
        total_landed_rate_kg = round(paper_rate_kg + gst_rate_kg + freight_rate_kg, 2)
        blank_cost = round(float(data.get('blank_cost', total_landed_rate_kg * (blank_weight_kg / blank_pcs))), 3) if blank_pcs > 0 else float(current['blank_cost'])
        conversion_cost = round(float(data.get('conversion_cost', current['conversion_cost'])), 3)
        base_cost = round(blank_cost + conversion_cost, 3)
        profit_per_piece = round(selling_rate - base_cost, 3)
        monthly_profit = round(monthly_production * profit_per_piece, 2)
        min_selling_margin = float(data.get('min_selling_margin', current['min_selling_margin']))
        max_selling_margin = float(data.get('max_selling_margin', current['max_selling_margin']))
        min_margin_paise = int(data.get('min_margin_paise', current['min_margin_paise']))
        max_margin_paise = int(data.get('max_margin_paise', current['max_margin_paise']))
        margin_step_paise = int(data.get('margin_step_paise', current['margin_step_paise']))
        hidden_rate_tiers = str(data.get('hidden_rate_tiers', current['hidden_rate_tiers'] or ''))
        raw_material_pct = round((blank_cost / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        conversion_pct = round((conversion_cost / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        profit_pct = round((profit_per_piece / selling_rate) * 100.0, 1) if selling_rate > 0 else 0.0
        polybag_name = str(data.get('polybag_name', current['polybag_name'] or 'Not Attached'))
        carton_name = str(data.get('carton_name', current['carton_name'] or 'Not Attached'))

    conn.execute('''
        UPDATE saved_costings SET
            cup_id = ?, cup_name = ?, paper_name = ?, gsm = ?, blank_pcs = ?, blank_weight_kg = ?,
            per_piece_weight_gm = ?, finished_cup_weight_gm = ?, bottom_gross_weight_gm = ?, bottom_rate_kg = ?,
            production_per_day = ?,
            working_days_month = ?, monthly_production = ?, paper_rate_kg = ?, gst_rate_kg = ?,
            freight_rate_kg = ?, total_landed_rate_kg = ?, blank_cost = ?, conversion_cost = ?,
            base_cost = ?, selling_rate = ?, profit_per_piece = ?, monthly_profit = ?,
            min_selling_margin = ?, max_selling_margin = ?, min_margin_paise = ?,
            max_margin_paise = ?, margin_step_paise = ?, hidden_rate_tiers = ?,
            raw_material_pct = ?, conversion_pct = ?, profit_pct = ?,
            polybag_name = ?, carton_name = ?, notes = ?, saved_date = ?, updated_at = ?
        WHERE id = ?
    ''', (
        int(cup_id) if cup_id else None, cup_name, paper_name, gsm, blank_pcs, blank_weight_kg,
        per_piece_weight_gm, finished_cup_weight_gm, bottom_gross_weight_gm, bottom_rate_kg,
        production_per_day,
        working_days_month, monthly_production, paper_rate_kg, gst_rate_kg,
        freight_rate_kg, total_landed_rate_kg, blank_cost, conversion_cost,
        base_cost, selling_rate, profit_per_piece, monthly_profit,
        min_selling_margin, max_selling_margin, min_margin_paise,
        max_margin_paise, margin_step_paise, hidden_rate_tiers,
        raw_material_pct, conversion_pct, profit_pct,
        polybag_name, carton_name, notes, saved_date, now_str, sc_id
    ))
    _touch_sync_row(conn, 'saved_costings', sc_id)
    conn.commit()
    updated_row = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (sc_id,)).fetchone()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify(_serialize_saved_costing(updated_row))


@app.route('/api/saved-costing/<int:sc_id>', methods=['DELETE'])
def api_delete_saved_costing(sc_id):
    conn = get_db()
    firebase_sync.record_tombstones(conn, 'saved_costings', [sc_id])
    conn.execute('DELETE FROM saved_costings WHERE id = ?', (sc_id,))
    conn.commit()
    conn.close()
    firebase_sync.trigger_async_sync(DB_PATH)
    return jsonify({'success': True, 'message': 'Saved costing deleted successfully'})


# ----------------- PRICE LIST API (All Items on One Page with Custom Ranges) -----------------
def _build_pricelist_data(override_min_p=None, override_max_p=None, override_step=None):
    conn = get_db()
    rows = conn.execute('SELECT * FROM cup_sizes ORDER BY id ASC').fetchall()
    conn.close()

    items = []
    for r in rows:
        m = calculate_metrics(r)
        if override_min_p is not None and override_max_p is not None:
            min_p = max(1, int(override_min_p))
            max_p = max(min_p, int(override_max_p))
            step_p = max(1, int(override_step or 1))
            tiers = build_rate_tiers(
                base_cost=m['base_cost'],
                monthly_production=m['monthly_production'],
                min_p=min_p,
                max_p=max_p,
                step_p=step_p,
                min_selling_margin=round(min_p * 0.010, 3),
                hidden_tiers_list=[]
            )
        else:
            min_p = m['min_margin_paise']
            max_p = m['max_margin_paise']
            step_p = m['margin_step_paise']
            tiers = m['rate_tiers']

        items.append({
            'id': m['id'],
            'name': m['name'],
            'paper_name': m['paper']['name'] if m.get('paper') else '',
            'gsm': m['gsm'],
            'per_piece_weight_gm': m['per_piece_weight_gm'],
            'finished_cup_weight_gm': m['finished_cup_weight_gm'],
            'blank_cost': m['blank_cost'],
            'conversion_cost': m['conversion_cost'],
            'base_cost': m['base_cost'],
            'min_margin_paise': min_p,
            'max_margin_paise': max_p,
            'margin_step_paise': step_p,
            'range_key': f"{min_p}-{max_p}-{step_p}",
            'range_label': f"{min_p}p to {max_p}p" + (f" (step {step_p}p)" if step_p > 1 else ""),
            'tiers': tiers
        })

    items.sort(key=lambda it: (
        0 if it.get('paper_name') else 1,
        _natural_sort_key(it.get('paper_name') or f"{it.get('gsm', 0):g} GSM"),
        float(it.get('gsm') or 0),
        _natural_sort_key(it.get('name')),
        it['id']
    ))

    # Group items by range_key so standard 1p-9p items share one clean matrix and custom-range items get their own clean matrix on the same page
    groups_map = {}
    groups_order = []
    for it in items:
        rk = it['range_key']
        if rk not in groups_map:
            paise_cols = [t['paise'] for t in it['tiers']]
            groups_map[rk] = {
                'range_key': rk,
                'range_label': it['range_label'],
                'min_p': it['min_margin_paise'],
                'max_p': it['max_margin_paise'],
                'step_p': it['margin_step_paise'],
                'paise_columns': paise_cols,
                'items': []
            }
            groups_order.append(rk)
        groups_map[rk]['items'].append(it)

    groups = [groups_map[rk] for rk in groups_order]
    return {
        'is_override': override_min_p is not None and override_max_p is not None,
        'override_min_p': override_min_p,
        'override_max_p': override_max_p,
        'override_step': override_step or 1,
        'total_items': len(items),
        'items': items,
        'groups': groups
    }


@app.route('/api/pricelist')
def api_get_pricelist():
    min_p = request.args.get('min_p', type=int)
    max_p = request.args.get('max_p', type=int)
    step = request.args.get('step', type=int)
    return jsonify(_build_pricelist_data(min_p, max_p, step))


# ----------------- SHARED EXPORT HELPERS -----------------
def _make_table_excel(title, sheet_name, headers, rows_data, filename):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    alt_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    font_title = Font(name="Calibri", size=14, bold=True, color="1E3A8A")
    font_sub = Font(name="Calibri", size=9, italic=True, color="64748B")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_regular = Font(name="Calibri", size=10, color="1E293B")
    border_thin = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    ncols = max(len(headers), 1)
    end_col = get_column_letter(ncols)
    ws.merge_cells(f'A1:{end_col}1')
    ws['A1'] = title
    ws['A1'].font = font_title
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 28

    ws.merge_cells(f'A2:{end_col}2')
    ws['A2'] = f"Generated on: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}  |  Total Records: {len(rows_data)}"
    ws['A2'].font = font_sub
    ws['A2'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[2].height = 18

    ws.row_dimensions[4].height = 24
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=4, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border = border_thin

    for r_idx, r_vals in enumerate(rows_data, 5):
        ws.row_dimensions[r_idx].height = 20
        for c_idx, val in enumerate(r_vals, 1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = font_regular
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = border_thin
            if r_idx % 2 == 0:
                cell.fill = alt_fill

    for col_idx in range(1, ncols + 1):
        col_letter = get_column_letter(col_idx)
        max_len = len(str(headers[col_idx - 1])) if col_idx <= len(headers) else 10
        for r_vals in rows_data:
            if col_idx - 1 < len(r_vals):
                val_len = len(str(r_vals[col_idx - 1] or ''))
                if val_len > max_len:
                    max_len = val_len
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 42)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(
        output,
        download_name=filename,
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def _make_table_pdf(title, subtitle, headers, rows_data, filename, is_landscape=True):
    buffer = io.BytesIO()
    pagesize = landscape(A4) if is_landscape else A4
    doc = SimpleDocTemplate(buffer, pagesize=pagesize, rightMargin=20, leftMargin=20, topMargin=22, bottomMargin=22)
    story = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'TblTitle', parent=styles['Heading1'], fontSize=15, leading=19,
        textColor=colors.HexColor('#1E3A8A'), alignment=1, spaceAfter=2
    )
    sub_style = ParagraphStyle(
        'TblSub', parent=styles['Normal'], fontSize=8.5,
        textColor=colors.HexColor('#64748B'), alignment=1, spaceAfter=8
    )
    cell_style = ParagraphStyle('TblCell', parent=styles['Normal'], fontSize=7.5, leading=9.5, textColor=colors.HexColor('#1E293B'))
    hdr_style = ParagraphStyle('TblHdr', parent=styles['Normal'], fontSize=7.5, leading=9.5, textColor=colors.white, fontName='Helvetica-Bold')

    story.append(Paragraph(title, title_style))
    story.append(Paragraph(f"{subtitle} &bull; Generated: {datetime.now().strftime('%d-%b-%Y %I:%M %p')}", sub_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=8))

    avail_w = pagesize[0] - 40
    ncols = max(len(headers), 1)
    col_w = avail_w / ncols

    table_data = [[Paragraph(str(h), hdr_style) for h in headers]]
    if not rows_data:
        table_data.append([Paragraph("No records available.", cell_style)] + [""] * (ncols - 1))
    else:
        for row_vals in rows_data:
            table_data.append([Paragraph(str(v if v is not None else ''), cell_style) for v in row_vals])

    tbl = Table(table_data, colWidths=[col_w] * ncols, repeatRows=1)
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E3A8A')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(tbl)
    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, download_name=filename, as_attachment=True, mimetype="application/pdf")


# ----------------- COSTING REPORT BUILDERS (Cup or Saved Costing) -----------------
def _build_costing_excel(m, subtitle_extra="", filename="PaperCup_Costing.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"{m['name'][:22]} Costing"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    accent_fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
    highlight_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")

    font_title = Font(name="Calibri", size=14, bold=True, color="1E3A8A")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_regular = Font(name="Calibri", size=10, color="1E293B")
    border_thin = Border(
        left=Side(style='thin', color='CBD5E1'),
        right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'),
        bottom=Side(style='thin', color='CBD5E1')
    )

    ws.merge_cells('A1:J1')
    title_str = f"AMPACK PAPERCUP PRO — COSTING AUDIT — {m['name'].upper()} ({m['gsm']} GSM) • 3-DIGIT PRECISION"
    if subtitle_extra:
        title_str += f" • {subtitle_extra}"
    ws['A1'] = title_str
    ws['A1'].font = font_title
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 30

    # Section 1: Specifications
    headers_sec1 = [
        "SR.NO", "CUP SIZE", "PAPER MASTER", "GSM", "BLANK PCS", "BLANK WT (KG)",
        "PER PC WT (GM)", "READY CUP WT (GM)", "DAILY PROD (PCS)", "MONTHLY PROD (PCS)"
    ]
    ws.row_dimensions[3].height = 24
    for col_idx, h in enumerate(headers_sec1, 1):
        cell = ws.cell(row=3, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    paper_name = m['paper']['name'] if isinstance(m.get('paper'), dict) else m.get('paper_name', '')
    row3_data = [
        1, m['name'], paper_name, m['gsm'], m['blank_pcs'], f"{m['blank_weight_kg']:.3f}",
        f"{m['per_piece_weight_gm']:.3f}", f"{m['finished_cup_weight_gm']:.3f}",
        f"{m['production_per_day']:,}", f"{m['monthly_production']:,}"
    ]
    ws.row_dimensions[4].height = 20
    for col_idx, val in enumerate(row3_data, 1):
        cell = ws.cell(row=4, column=col_idx, value=val)
        cell.font = font_regular
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border_thin

    # Section 2: Landed Cost & Base Cost
    headers_sec2 = [
        "PAPER RATE/KG", "GST/KG", "FREIGHT/KG", "TOTAL LANDED/KG",
        "BLANK COST/CUP", "CONVERSION/CUP", "TOTAL BASE COST (COST TO US)"
    ]
    ws.row_dimensions[6].height = 24
    for col_idx, h in enumerate(headers_sec2, 1):
        cell = ws.cell(row=6, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    row7_data = [
        f"Rs {m['paper_rate_kg']:.2f}", f"Rs {m['gst_rate_kg']:.2f}", f"Rs {m['freight_rate_kg']:.2f}",
        f"Rs {m['total_landed_rate_kg']:.2f}", f"Rs {m['blank_cost']:.3f}", f"Rs {m['conversion_cost']:.3f}",
        f"Rs {m['base_cost']:.3f}"
    ]
    ws.row_dimensions[7].height = 20
    for col_idx, val in enumerate(row7_data, 1):
        cell = ws.cell(row=7, column=col_idx, value=val)
        cell.font = font_bold if col_idx == 7 else font_regular
        if col_idx == 7:
            cell.fill = highlight_fill
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border_thin

    # Section 3: Percentage Share
    ws.merge_cells('A9:E9')
    ws['A9'] = "PERCENTAGE SHARE OF SELLING PRICE"
    ws['A9'].font = font_bold
    ws['A9'].fill = accent_fill

    headers_sec3 = ["SELLING PRICE", "RAW MATERIAL %", "CONVERSION COST %", "NET PROFIT %", "MONTHLY PROFIT"]
    for col_idx, h in enumerate(headers_sec3, 1):
        cell = ws.cell(row=10, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal='center')

    row11_data = [
        f"Rs {m['selling_rate']:.3f}", f"{m['raw_material_pct']}% (Rs {m['blank_cost']:.3f})",
        f"{m['conversion_pct']}% (Rs {m['conversion_cost']:.3f})",
        f"{m['profit_pct']}% (Rs {m['profit_per_piece']:.3f})",
        f"Rs {m['monthly_profit']:,.2f}"
    ]
    for col_idx, val in enumerate(row11_data, 1):
        cell = ws.cell(row=11, column=col_idx, value=val)
        cell.font = font_bold
        cell.alignment = Alignment(horizontal='center')
        cell.border = border_thin

    # Section 4: Profit Margin Matrix (Dynamic Range)
    max_margin = m.get('max_selling_margin', 0.090)
    ws.merge_cells('A13:E13')
    ws['A13'] = f"PROFIT MARGIN SIMULATION — RANGE: +Rs {m['min_selling_margin']:.3f} to +Rs {max_margin:.3f}"
    ws['A13'].font = font_bold
    ws['A13'].fill = accent_fill

    headers_sec4 = ["REQUIRED PROFIT / MACHINE", "SELLING RATE", "NET PROFIT MARGIN (%)", f"MONTHLY PROFIT ({m['monthly_production']:,} CUPS)", "STATUS / VISIBILITY"]
    for col_idx, h in enumerate(headers_sec4, 1):
        cell = ws.cell(row=14, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = font_header
        cell.alignment = Alignment(horizontal='center')

    cur_row = 15
    for t in m['rate_tiers']:
        tier_pct = t.get('profit_pct', round((t['margin'] / t['rate']) * 100.0, 2) if t['rate'] > 0 else 0.0)
        ws.cell(row=cur_row, column=1, value=f"{t['tier']}p - (Rs {t['margin']:.3f}/cup)").alignment = Alignment(horizontal='center')
        ws.cell(row=cur_row, column=2, value=f"Rs {t['rate']:.3f}").alignment = Alignment(horizontal='center')
        ws.cell(row=cur_row, column=3, value=f"{tier_pct:.2f}%").alignment = Alignment(horizontal='center')
        p_cell = ws.cell(row=cur_row, column=4, value=f"Rs {t['monthly_profit']:,.2f}")
        p_cell.alignment = Alignment(horizontal='center')
        p_cell.font = font_bold
        st_cell = ws.cell(row=cur_row, column=5, value="Hidden" if t['is_hidden'] else "Allowed / Active")
        st_cell.alignment = Alignment(horizontal='center')
        st_cell.font = Font(name="Calibri", size=9, bold=True, color="991B1B" if t['is_hidden'] else "065F46")
        for c_i in range(1, 6):
            ws.cell(row=cur_row, column=c_i).border = border_thin
        cur_row += 1

    if m.get('notes'):
        cur_row += 1
        ws.merge_cells(f'A{cur_row}:E{cur_row}')
        ws[f'A{cur_row}'] = f"Notes: {m['notes']}"
        ws[f'A{cur_row}'].font = font_bold

    for col_idx, col in enumerate(ws.columns, 1):
        max_len = 0
        col_letter = get_column_letter(col_idx)
        for cell in col:
            if cell.row in [1, 9, 13]:
                continue
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 15)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(
        output,
        download_name=filename,
        as_attachment=True,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def _build_costing_pdf(m, subtitle_extra="", filename="PaperCup_Costing.pdf"):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=25, leftMargin=25, topMargin=25, bottomMargin=25)
    story = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'DocTitle', parent=styles['Heading1'], fontSize=16, leading=20,
        textColor=colors.HexColor('#1E3A8A'), alignment=1, spaceAfter=3
    )
    subtitle_style = ParagraphStyle(
        'DocSubTitle', parent=styles['Normal'], fontSize=9.5,
        textColor=colors.HexColor('#64748B'), alignment=1, spaceAfter=10
    )
    sec_heading = ParagraphStyle(
        'SecHead', parent=styles['Heading2'], fontSize=11, leading=14,
        textColor=colors.HexColor('#0F172A'), spaceBefore=8, spaceAfter=5
    )

    paper_name = m['paper']['name'] if isinstance(m.get('paper'), dict) else m.get('paper_name', '')
    story.append(Paragraph("AMPACK PAPERCUP PRO — COSTING & MARGIN AUDIT", title_style))
    sub = f"Product: <b>{m['name']}</b> &bull; Paper: <b>{paper_name}</b> ({m['gsm']} GSM) &bull; Landed Paper: <b>Rs {m['total_landed_rate_kg']:.2f}/kg</b>"
    if subtitle_extra:
        sub += f"<br/>{subtitle_extra}"
    story.append(Paragraph(sub, subtitle_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=8))

    story.append(Paragraph("1. Executive Base Costing Summary (3-Digit Precision)", sec_heading))
    summary_data = [
        ["Blank Pcs & Weight", f"{m['blank_pcs']} pcs = {m['blank_weight_kg']:.3f} kg", "Per Cup Paper Weight", f"{m['per_piece_weight_gm']:.3f} grams"],
        ["Finished Cup Weight", f"{m['finished_cup_weight_gm']:.3f} grams (ready)", "Monthly Output", f"{m['monthly_production']:,} cups ({m['working_days_month']}d)"],
        ["Paper Landing Rate", f"Rs {m['total_landed_rate_kg']:.2f}/kg", "Blank Cost per Cup", f"Rs {m['blank_cost']:.3f}"],
        ["Conversion Cost per Cup", f"Rs {m['conversion_cost']:.3f}", "BASE COST (Cost to Us)", f"Rs {m['base_cost']:.3f}"]
    ]
    t1 = Table(summary_data, colWidths=[130, 140, 130, 140])
    t1.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F8FAFC')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.HexColor('#1E293B')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('BACKGROUND', (2, 3), (3, 3), colors.HexColor('#DCFCE7')),
        ('FONTNAME', (3, 3), (3, 3), 'Helvetica-Bold'),
    ]))
    story.append(t1)
    story.append(Spacer(1, 8))

    story.append(Paragraph("2. Percentage Share of Selling Price", sec_heading))
    pct_data = [
        ["Component", "Amount per Cup", "Percentage Share (% of Selling Price)"],
        ["Raw Material (Paper Blank)", f"Rs {m['blank_cost']:.3f}", f"{m['raw_material_pct']}%"],
        ["Conversion (Power, Labour, Overhead)", f"Rs {m['conversion_cost']:.3f}", f"{m['conversion_pct']}%"],
        ["Net Profit Margin", f"Rs {m['profit_per_piece']:.3f}", f"{m['profit_pct']}%"],
        ["TOTAL SELLING PRICE", f"Rs {m['selling_rate']:.3f}", f"100.0% (Monthly Profit: Rs {m['monthly_profit']:,.2f})"]
    ]
    t2 = Table(pct_data, colWidths=[195, 135, 210])
    t2.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E3A8A')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.5),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CBD5E1')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#EFF6FF')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t2)
    story.append(Spacer(1, 8))

    max_margin = m.get('max_selling_margin', 0.090)
    story.append(Paragraph(f"3. Profit Margin Simulation (Range: +Rs {m['min_selling_margin']:.3f} to +Rs {max_margin:.3f})", sec_heading))
    matrix_data = [["Required Profit / Machine", "Selling Price", "Net Profit %", f"Monthly Profit ({m['monthly_production']:,} cups)", "Status"]]
    for tier in m['rate_tiers']:
        tier_pct = tier.get('profit_pct', round((tier['margin'] / tier['rate']) * 100.0, 2) if tier['rate'] > 0 else 0.0)
        matrix_data.append([
            f"{tier['tier']}p - (Rs {tier['margin']:.3f})",
            f"Rs {tier['rate']:.3f}",
            f"{tier_pct:.2f}%",
            f"Rs {tier['monthly_profit']:,.2f}",
            "Hidden" if tier['is_hidden'] else "Allowed"
        ])
    t3 = Table(matrix_data, colWidths=[115, 95, 85, 165, 80])
    t3.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0F172A')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ('TOPPADDING', (0, 0), (-1, -1), 2.5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5),
        ('FONTNAME', (3, 1), (3, -1), 'Helvetica-Bold'),
    ]))
    story.append(t3)

    if m.get('notes'):
        story.append(Spacer(1, 8))
        story.append(Paragraph(f"<b>Notes / Remarks:</b> {m['notes']}", styles['Normal']))

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, download_name=filename, as_attachment=True, mimetype="application/pdf")


# ----------------- PAGE 1: COSTING DASHBOARD EXPORTS -----------------
@app.route('/export/excel/<int:size_id>')
def export_excel(size_id):
    custom_rate = request.args.get('rate', type=float)
    conn = get_db()
    row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (size_id,)).fetchone()
    conn.close()
    if not row:
        return "Not found", 404
    m = calculate_metrics(row, custom_rate=custom_rate)
    return _build_costing_excel(m, filename=f"PaperCup_{m['name'].replace(' ', '_')}_Costing.xlsx")


@app.route('/export/pdf/<int:size_id>')
def export_pdf(size_id):
    custom_rate = request.args.get('rate', type=float)
    conn = get_db()
    row = conn.execute('SELECT * FROM cup_sizes WHERE id = ?', (size_id,)).fetchone()
    conn.close()
    if not row:
        return "Not found", 404
    m = calculate_metrics(row, custom_rate=custom_rate)
    return _build_costing_pdf(m, filename=f"PaperCup_{m['name'].replace(' ', '_')}_Costing.pdf")


# ----------------- PAGE 2: SAVED COSTINGS EXPORTS (All & Individual) -----------------
@app.route('/export/saved-costings/excel')
def export_saved_costings_excel():
    conn = get_db()
    rows = conn.execute('SELECT * FROM saved_costings ORDER BY id DESC').fetchall()
    conn.close()
    headers = [
        "ID", "SAVED DATE", "CUP PROFILE", "PAPER & GSM", "BASE COST (Rs)",
        "SELLING RATE (Rs)", "MARGIN / CUP (Rs)", "PROFIT %", "MONTHLY PROFIT (Rs)", "NOTES"
    ]
    data = []
    for r in rows:
        data.append([
            f"#{r['id']}", r['saved_date'], r['cup_name'], f"{r['paper_name']} ({r['gsm']} GSM)",
            f"Rs {r['base_cost']:.3f}", f"Rs {r['selling_rate']:.3f}",
            f"Rs {r['profit_per_piece']:.3f}", f"{r['profit_pct']}%",
            f"Rs {r['monthly_profit']:,.2f}", r['notes'] or '-'
        ])
    return _make_table_excel("AMPACK PAPERCUP PRO — SAVED COSTINGS REGISTER", "Saved Costings", headers, data, "PaperCup_Saved_Costings.xlsx")


@app.route('/export/saved-costings/pdf')
def export_saved_costings_pdf():
    conn = get_db()
    rows = conn.execute('SELECT * FROM saved_costings ORDER BY id DESC').fetchall()
    conn.close()
    headers = [
        "ID", "Saved Date", "Cup Profile", "Paper & GSM", "Base Cost",
        "Selling Rate", "Margin/Cup", "Profit %", "Monthly Profit", "Notes"
    ]
    data = []
    for r in rows:
        data.append([
            f"#{r['id']}", r['saved_date'], r['cup_name'], f"{r['paper_name']} ({r['gsm']} GSM)",
            f"Rs {r['base_cost']:.3f}", f"Rs {r['selling_rate']:.3f}",
            f"Rs {r['profit_per_piece']:.3f}", f"{r['profit_pct']}%",
            f"Rs {r['monthly_profit']:,.2f}", r['notes'] or '-'
        ])
    return _make_table_pdf("AMPACK PAPERCUP PRO — SAVED COSTINGS REGISTER", f"Total Saved Records: {len(data)}", headers, data, "PaperCup_Saved_Costings.pdf", is_landscape=True)


@app.route('/export/saved-costing/<int:sc_id>/excel')
def export_single_saved_costing_excel(sc_id):
    conn = get_db()
    row = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (sc_id,)).fetchone()
    conn.close()
    if not row:
        return "Not found", 404
    d = _serialize_saved_costing(row)
    d['name'] = d['cup_name']
    return _build_costing_excel(d, subtitle_extra=f"SAVED ON: {d['saved_date']}", filename=f"SavedCosting_{sc_id}_{d['cup_name'].replace(' ', '_')}.xlsx")


@app.route('/export/saved-costing/<int:sc_id>/pdf')
def export_single_saved_costing_pdf(sc_id):
    conn = get_db()
    row = conn.execute('SELECT * FROM saved_costings WHERE id = ?', (sc_id,)).fetchone()
    conn.close()
    if not row:
        return "Not found", 404
    d = _serialize_saved_costing(row)
    d['name'] = d['cup_name']
    return _build_costing_pdf(d, subtitle_extra=f"Saved Costing #{sc_id} &bull; Saved Date: <b>{d['saved_date']}</b>", filename=f"SavedCosting_{sc_id}_{d['cup_name'].replace(' ', '_')}.pdf")


# ----------------- PAGE 3: PRICE LIST EXPORTS -----------------
@app.route('/export/pricelist/excel')
def export_pricelist_excel():
    min_p = request.args.get('min_p', type=int)
    max_p = request.args.get('max_p', type=int)
    step = request.args.get('step', type=int)
    pl = _build_pricelist_data(min_p, max_p, step)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Price List"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    grp_fill = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    alt_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    font_title = Font(name="Calibri", size=14, bold=True, color="1E3A8A")
    font_grp = Font(name="Calibri", size=11, bold=True, color="1E3A8A")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_regular = Font(name="Calibri", size=10, color="1E293B")
    border_thin = Border(
        left=Side(style='thin', color='CBD5E1'), right=Side(style='thin', color='CBD5E1'),
        top=Side(style='thin', color='CBD5E1'), bottom=Side(style='thin', color='CBD5E1')
    )

    max_cols = max([4 + len(g['paise_columns']) for g in pl['groups']] + [6])
    ws.merge_cells(f'A1:{get_column_letter(max_cols)}1')
    ws['A1'] = f"AMPACK PAPERCUP PRO — ALL ITEMS PRICE LIST ({datetime.now().strftime('%d-%b-%Y')})"
    ws['A1'].font = font_title
    ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 28

    cur_row = 3
    if not pl['groups']:
        ws.cell(row=cur_row, column=1, value="No cup items available in Cup Master.")
    else:
        for grp in pl['groups']:
            p_cols = grp['paise_columns']
            total_c = 4 + len(p_cols)
            ws.merge_cells(f'A{cur_row}:{get_column_letter(total_c)}{cur_row}')
            ws[f'A{cur_row}'] = f"MARGIN RANGE: {grp['range_label'].upper()}  ({len(grp['items'])} Item(s))"
            ws[f'A{cur_row}'].font = font_grp
            ws[f'A{cur_row}'].fill = grp_fill
            ws.row_dimensions[cur_row].height = 22
            cur_row += 1

            headers = ["SR.NO", "CUP ITEM", "PAPER / GSM", "BASE COST (Rs)"] + [f"+{p}p" for p in p_cols]
            ws.row_dimensions[cur_row].height = 22
            for c_i, h in enumerate(headers, 1):
                cell = ws.cell(row=cur_row, column=c_i, value=h)
                cell.fill = header_fill
                cell.font = font_header
                cell.alignment = Alignment(horizontal='center', vertical='center')
                cell.border = border_thin
            cur_row += 1

            for idx, it in enumerate(grp['items'], 1):
                ws.row_dimensions[cur_row].height = 20
                tier_map = {t['paise']: t for t in it['tiers']}
                row_vals = [idx, it['name'], f"{it['paper_name']} ({it['gsm']} GSM)", f"Rs {it['base_cost']:.3f}"]
                for p in p_cols:
                    t = tier_map.get(p)
                    if t and not t['is_hidden']:
                        row_vals.append(f"Rs {t['rate']:.3f}")
                    else:
                        row_vals.append("-")
                for c_i, val in enumerate(row_vals, 1):
                    cell = ws.cell(row=cur_row, column=c_i, value=val)
                    cell.font = font_bold if c_i in (2, 4) else font_regular
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                    cell.border = border_thin
                    if idx % 2 == 0:
                        cell.fill = alt_fill
                cur_row += 1
            cur_row += 1

    for col_idx in range(1, max_cols + 1):
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = 22 if col_idx in (2, 3) else (15 if col_idx == 4 else 11)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, download_name="PaperCup_All_Items_Price_List.xlsx", as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route('/export/pricelist/pdf')
def export_pricelist_pdf():
    min_p = request.args.get('min_p', type=int)
    max_p = request.args.get('max_p', type=int)
    step = request.args.get('step', type=int)
    pl = _build_pricelist_data(min_p, max_p, step)

    buffer = io.BytesIO()
    pagesize = landscape(A4)
    doc = SimpleDocTemplate(buffer, pagesize=pagesize, rightMargin=18, leftMargin=18, topMargin=20, bottomMargin=20)
    story = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle('PLTitle', parent=styles['Heading1'], fontSize=15, leading=18, textColor=colors.HexColor('#1E3A8A'), alignment=1, spaceAfter=2)
    sub_style = ParagraphStyle('PLSub', parent=styles['Normal'], fontSize=8.5, textColor=colors.HexColor('#64748B'), alignment=1, spaceAfter=8)
    grp_style = ParagraphStyle('PLGrp', parent=styles['Heading2'], fontSize=10, leading=13, textColor=colors.HexColor('#1E3A8A'), spaceBefore=6, spaceAfter=4)
    cell_style = ParagraphStyle('PLCell', parent=styles['Normal'], fontSize=7.2, leading=9, textColor=colors.HexColor('#0F172A'), alignment=1)
    left_style = ParagraphStyle('PLLeft', parent=styles['Normal'], fontSize=7.2, leading=9, textColor=colors.HexColor('#0F172A'), alignment=0)
    hdr_style = ParagraphStyle('PLHdr', parent=styles['Normal'], fontSize=7.2, leading=9, textColor=colors.white, fontName='Helvetica-Bold', alignment=1)

    story.append(Paragraph("AMPACK PAPERCUP PRO — MASTER PRICE LIST (ALL ITEMS)", title_style))
    mode_txt = f"Custom Range Override: {min_p}p - {max_p}p" if pl['is_override'] else "Per-Item Master Configured Profit Margin Ranges"
    story.append(Paragraph(f"{mode_txt} &bull; Total Items: {pl['total_items']} &bull; Date: {datetime.now().strftime('%d-%b-%Y')}", sub_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#CBD5E1'), spaceAfter=8))

    avail_w = pagesize[0] - 36
    if not pl['groups']:
        story.append(Paragraph("No cup items available in Cup Master.", styles['Normal']))
    else:
        for grp in pl['groups']:
            p_cols = grp['paise_columns']
            story.append(Paragraph(f"Profit Margin Range: {grp['range_label']} ({len(grp['items'])} Item(s))", grp_style))
            # Split wide margin columns into chunks of max 12 columns so PDF stays readable
            chunk_size = 12
            for start_i in range(0, max(len(p_cols), 1), chunk_size):
                sub_cols = p_cols[start_i:start_i + chunk_size]
                headers = ["Cup Item", "Paper / GSM", "Base Cost"] + [f"+{p}p" for p in sub_cols]
                fixed_w = [110, 95, 58]
                rem_w = max(avail_w - sum(fixed_w), 100)
                per_p_w = rem_w / max(len(sub_cols), 1)
                col_widths = fixed_w + [per_p_w] * len(sub_cols)

                tdata = [[Paragraph(h, hdr_style) for h in headers]]
                for it in grp['items']:
                    tier_map = {t['paise']: t for t in it['tiers']}
                    row_cells = [
                        Paragraph(f"<b>{it['name']}</b>", left_style),
                        Paragraph(f"{it['paper_name']} ({it['gsm']}G)", left_style),
                        Paragraph(f"<b>Rs {it['base_cost']:.3f}</b>", cell_style)
                    ]
                    for p in sub_cols:
                        t = tier_map.get(p)
                        if t and not t['is_hidden']:
                            row_cells.append(Paragraph(f"Rs {t['rate']:.3f}", cell_style))
                        else:
                            row_cells.append(Paragraph("-", cell_style))
                    tdata.append(row_cells)

                tbl = Table(tdata, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1E3A8A')),
                    ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('TOPPADDING', (0, 0), (-1, -1), 3.5),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
                    ('LEFTPADDING', (0, 0), (-1, -1), 3),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 3),
                ]))
                story.append(tbl)
                story.append(Spacer(1, 8))

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, download_name="PaperCup_All_Items_Price_List.pdf", as_attachment=True, mimetype="application/pdf")


# ----------------- PAGE 4: PAPER MASTER EXPORTS -----------------
@app.route('/export/papers/excel')
def export_papers_excel():
    conn = get_db()
    rows = _sort_papers(conn.execute('SELECT * FROM paper_masters').fetchall())
    conn.close()
    headers = ["ID", "PAPER STOCK NAME", "GSM", "BASIC RATE (Rs/kg)", "GST (Rs/kg)", "FREIGHT (Rs/kg)", "TOTAL LANDED (Rs/kg)"]
    data = [
        [f"#{r['id']}", r['name'], f"{r['gsm']} GSM", f"Rs {r['paper_rate_kg']:.2f}", f"Rs {r['gst_rate_kg']:.2f}", f"Rs {r['freight_rate_kg']:.2f}", f"Rs {(r['paper_rate_kg'] + r['gst_rate_kg'] + r['freight_rate_kg']):.2f}"]
        for r in rows
    ]
    return _make_table_excel("AMPACK PAPERCUP PRO — PAPER MASTER", "Paper Master", headers, data, "PaperCup_Paper_Master.xlsx")


@app.route('/export/papers/pdf')
def export_papers_pdf():
    conn = get_db()
    rows = _sort_papers(conn.execute('SELECT * FROM paper_masters').fetchall())
    conn.close()
    headers = ["ID", "Paper Stock Name", "GSM", "Basic Rate/kg", "GST/kg", "Freight/kg", "Total Landed/kg"]
    data = [
        [f"#{r['id']}", r['name'], f"{r['gsm']} GSM", f"Rs {r['paper_rate_kg']:.2f}", f"Rs {r['gst_rate_kg']:.2f}", f"Rs {r['freight_rate_kg']:.2f}", f"Rs {(r['paper_rate_kg'] + r['gst_rate_kg'] + r['freight_rate_kg']):.2f}"]
        for r in rows
    ]
    return _make_table_pdf("AMPACK PAPERCUP PRO — PAPER STOCK MASTER", f"Total Paper Grades: {len(data)}", headers, data, "PaperCup_Paper_Master.pdf", is_landscape=False)


# ----------------- PAGE 5: CUP MASTER EXPORTS -----------------
@app.route('/export/cups/excel')
def export_cups_excel():
    conn = get_db()
    rows = _sort_cups(conn.execute('''
        SELECT c.*, p.name as paper_name, pb.name as polybag_name, ct.name as carton_name
        FROM cup_sizes c
        LEFT JOIN paper_masters p ON c.paper_id = p.id
        LEFT JOIN polybag_masters pb ON c.polybag_id = pb.id
        LEFT JOIN carton_masters ct ON c.carton_id = ct.id
    ''').fetchall())
    conn.close()
    headers = [
        "ID", "CUP NAME", "GSM", "LINKED PAPER", "BLANK WT/PC (GM)",
        "PAPER CUP WT/PC (GM)", "BOTTOM GROSS WT (GM)", "BOTTOM RATE (Rs/kg)",
        "CONVERSION (Rs)", "MARGIN RANGE", "POLYBAG", "CARTON"
    ]
    data = []
    for r in rows:
        rk = r.keys()
        per_pc = ((r['sample_weight_kg'] or 0.088) / (r['sample_pcs'] or 50)) * 1000.0
        min_p = r['min_margin_paise'] if 'min_margin_paise' in rk and r['min_margin_paise'] else 1
        max_p = r['max_margin_paise'] if 'max_margin_paise' in rk and r['max_margin_paise'] else 9
        btm_wt = float(r['bottom_gross_weight_gm'] or 0.0) if 'bottom_gross_weight_gm' in rk else 0.0
        btm_rt = float(r['bottom_rate_kg'] or 0.0) if 'bottom_rate_kg' in rk else 0.0
        data.append([
            f"#{r['id']}", r['name'], f"{r['gsm']} GSM", r['paper_name'] or 'Not Linked',
            f"{per_pc:.3f}", f"{r['finished_cup_weight_gm']:.3f}", format_bottom_weight(btm_wt), f"Rs {btm_rt:.2f}",
            f"Rs {r['conversion_cost']:.3f}", f"{min_p}p - {max_p}p", r['polybag_name'] or 'Missing', r['carton_name'] or 'Missing'
        ])
    return _make_table_excel("AMPACK PAPERCUP PRO — CUP MASTER", "Cup Master", headers, data, "Ampack_Papercup_Cup_Master.xlsx")


@app.route('/export/cups/pdf')
def export_cups_pdf():
    conn = get_db()
    rows = _sort_cups(conn.execute('''
        SELECT c.*, p.name as paper_name, pb.name as polybag_name, ct.name as carton_name
        FROM cup_sizes c
        LEFT JOIN paper_masters p ON c.paper_id = p.id
        LEFT JOIN polybag_masters pb ON c.polybag_id = pb.id
        LEFT JOIN carton_masters ct ON c.carton_id = ct.id
    ''').fetchall())
    conn.close()
    headers = [
        "ID", "Cup Name", "GSM", "Linked Paper", "Blank Wt/pc", "Bottom Gross Wt", "Bottom Rate",
        "Conversion", "Margin Range", "Polybag", "Carton"
    ]
    data = []
    for r in rows:
        rk = r.keys()
        per_pc = ((r['sample_weight_kg'] or 0.088) / (r['sample_pcs'] or 50)) * 1000.0
        min_p = r['min_margin_paise'] if 'min_margin_paise' in rk and r['min_margin_paise'] else 1
        max_p = r['max_margin_paise'] if 'max_margin_paise' in rk and r['max_margin_paise'] else 9
        btm_wt = float(r['bottom_gross_weight_gm'] or 0.0) if 'bottom_gross_weight_gm' in rk else 0.0
        btm_rt = float(r['bottom_rate_kg'] or 0.0) if 'bottom_rate_kg' in rk else 0.0
        data.append([
            f"#{r['id']}", r['name'], f"{r['gsm']}G", r['paper_name'] or '-',
            f"{per_pc:.3f} gm", f"{format_bottom_weight(btm_wt)} gm", f"Rs {btm_rt:.2f}/kg",
            f"Rs {r['conversion_cost']:.3f}", f"{min_p}p - {max_p}p", r['polybag_name'] or 'Missing', r['carton_name'] or 'Missing'
        ])
    return _make_table_pdf("AMPACK PAPERCUP PRO — CUP MASTER (ITEM MASTER)", f"Total Cup Profiles: {len(data)}", headers, data, "Ampack_Papercup_Cup_Master.pdf", is_landscape=True)


# ----------------- PAGE 6: POLYBAG MASTER EXPORTS -----------------
@app.route('/export/polybags/excel')
def export_polybags_excel():
    conn = get_db()
    rows = conn.execute('''
        SELECT pb.*, c.name as cup_name FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id ORDER BY pb.id ASC
    ''').fetchall()
    conn.close()
    headers = ["ID", "POLYBAG SPECIFICATION", "TARGET CUP", "LENGTH (inch)", "WIDTH (inch)", "LINE TYPE", "PACKING COUNT"]
    data = []
    for r in rows:
        pkt = r['packet_qty'] if ('packet_qty' in r.keys() and r['packet_qty']) else 100
        pcs = r['packing_qty'] or 50
        data.append([
            f"#{r['id']}", r['name'], r['cup_name'] or 'General', r['length'], r['width'],
            r['line_type'], f"{pcs} X {pkt} ( {pcs * pkt} PCS )"
        ])
    return _make_table_excel("AMPACK PAPERCUP PRO — POLYBAG MASTER", "Polybag Master", headers, data, "PaperCup_Polybag_Master.xlsx")


@app.route('/export/polybags/pdf')
def export_polybags_pdf():
    conn = get_db()
    rows = conn.execute('''
        SELECT pb.*, c.name as cup_name FROM polybag_masters pb
        LEFT JOIN cup_sizes c ON pb.cup_id = c.id ORDER BY pb.id ASC
    ''').fetchall()
    conn.close()
    headers = ["ID", "Polybag Specification", "Target Cup", "Length (in)", "Width (in)", "Line Type", "Packing Count"]
    data = []
    for r in rows:
        pkt = r['packet_qty'] if ('packet_qty' in r.keys() and r['packet_qty']) else 100
        pcs = r['packing_qty'] or 50
        data.append([
            f"#{r['id']}", r['name'], r['cup_name'] or 'General', r['length'], r['width'],
            r['line_type'], f"{pcs} X {pkt} ( {pcs * pkt} PCS )"
        ])
    return _make_table_pdf("AMPACK PAPERCUP PRO — POLYBAG MASTER", f"Total Polybags: {len(data)}", headers, data, "PaperCup_Polybag_Master.pdf", is_landscape=False)


# ----------------- PAGE 7: CARTON MASTER EXPORTS -----------------
@app.route('/export/cartons/excel')
def export_cartons_excel():
    conn = get_db()
    rows = conn.execute('''
        SELECT ct.*, c.name as cup_name FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id ORDER BY ct.id ASC
    ''').fetchall()
    conn.close()
    headers = ["ID", "CARTON NAME", "TARGET CUP", "SIZE (L x B x H)", "VOLUME (cu.in)", "POLYBAG SLEEVES", "CUPS / PACKET", "BOX CAPACITY (pcs)", "PURCHASE RATE (Rs)", "NOTES"]
    data = []
    for r in rows:
        rk = r.keys()
        cap = r['capacity_pieces'] or r['packing_qty'] or 4000
        cups_pkt = r['cups_per_packet'] if 'cups_per_packet' in rk and r['cups_per_packet'] else 50
        sleeves = r['polybag_sleeves'] if 'polybag_sleeves' in rk and r['polybag_sleeves'] else max(1, round(cap / cups_pkt))
        data.append([
            f"#{r['id']}", r['name'], r['cup_name'] or 'General',
            f"{r['length']} x {r['breadth']} x {r['height']} inch",
            f"{(r['length'] * r['breadth'] * r['height']):.1f}",
            sleeves, cups_pkt, f"{cap:,}",
            f"Rs {r['rate']:.3f}", r['extra_space_note'] or 'Standard'
        ])
    return _make_table_excel("AMPACK PAPERCUP PRO — CARTON MASTER", "Carton Master", headers, data, "PaperCup_Carton_Master.xlsx")


@app.route('/export/cartons/pdf')
def export_cartons_pdf():
    conn = get_db()
    rows = conn.execute('''
        SELECT ct.*, c.name as cup_name FROM carton_masters ct
        LEFT JOIN cup_sizes c ON ct.cup_id = c.id ORDER BY ct.id ASC
    ''').fetchall()
    conn.close()
    headers = ["ID", "Carton Name", "Target Cup", "Size (LxBxH)", "Volume", "Sleeves x Cups/Pkt", "Box Capacity", "Rate (Rs)", "Notes"]
    data = []
    for r in rows:
        rk = r.keys()
        cap = r['capacity_pieces'] or r['packing_qty'] or 4000
        cups_pkt = r['cups_per_packet'] if 'cups_per_packet' in rk and r['cups_per_packet'] else 50
        sleeves = r['polybag_sleeves'] if 'polybag_sleeves' in rk and r['polybag_sleeves'] else max(1, round(cap / cups_pkt))
        data.append([
            f"#{r['id']}", r['name'], r['cup_name'] or 'General',
            f"{r['length']}x{r['breadth']}x{r['height']}\"",
            f"{(r['length'] * r['breadth'] * r['height']):.1f} cu.in",
            f"{sleeves} x {cups_pkt}",
            f"{cap:,} pcs",
            f"Rs {r['rate']:.3f}", r['extra_space_note'] or 'Standard'
        ])
    return _make_table_pdf("AMPACK PAPERCUP PRO — CARTON MASTER", f"Total Master Cartons: {len(data)}", headers, data, "PaperCup_Carton_Master.pdf", is_landscape=True)


# =========================================================================
# UPDATES, LOCAL FOLDER DAILY AUTO-BACKUP & GOOGLE DRIVE BACKUP/RESTORE API
# =========================================================================

@app.route('/api/updates/check')
def api_updates_check():
    return jsonify(updater.check_for_updates())


@app.route('/api/updates/download', methods=['POST'])
def api_updates_download():
    data = request.json or {}
    download_url = str(data.get('download_url') or '').strip()
    asset_name = str(data.get('asset_name') or 'Ampack_Papercup_Pro_Setup.exe').strip()
    if not download_url:
        info = updater.check_for_updates()
        download_url = info.get('download_url', '')
        asset_name = info.get('asset_name') or asset_name
    if not download_url:
        return jsonify({'success': False, 'message': 'No new update package available right now.'}), 400
    ok, msg = updater.start_download_and_update(download_url, asset_name, db_path=DB_PATH, auto_launch=True)
    return jsonify({'success': ok, 'message': msg})


@app.route('/api/updates/progress')
def api_updates_progress():
    return jsonify(updater.get_download_progress())


# ----------------- LOCAL FOLDER AUTO-BACKUP & RESTORE -----------------
@app.route('/api/backup/local/status')
def api_backup_local_status():
    cfg = backup_manager.load_backup_settings()
    return jsonify({
        'local_folder': cfg.get('local_folder', ''),
        'local_daily_enabled': bool(cfg.get('local_daily_enabled', True)),
        'last_local_backup_at': cfg.get('last_local_backup_at', ''),
        'last_local_daily_date': cfg.get('last_local_daily_date', ''),
        'local_backups': backup_manager.list_local_folder_backups(),
        'safety_backups': backup_manager.list_internal_backups()
    })


@app.route('/api/backup/local/browse', methods=['POST'])
def api_backup_local_browse():
    cfg = backup_manager.load_backup_settings()
    selected = backup_manager.browse_local_folder_dialog(cfg.get('local_folder', ''))
    if not selected:
        return jsonify({'success': False, 'cancelled': True, 'local_folder': cfg.get('local_folder', '')})
    backup_manager.save_backup_settings({'local_folder': selected, 'local_daily_enabled': True})
    # Immediately save initial daily backup in the newly connected folder
    meta, err = backup_manager.create_local_folder_backup(DB_PATH, label='daily')
    return jsonify({
        'success': True,
        'local_folder': selected,
        'initial_backup': meta,
        'message': f"Folder connected! Daily backup saved ({meta['filename']})." if meta else f"Folder connected: {selected}"
    })


@app.route('/api/backup/local/config', methods=['POST'])
def api_backup_local_config():
    data = request.json or {}
    updates = {}
    if 'local_folder' in data:
        folder = str(data.get('local_folder') or '').strip()
        if folder and not os.path.isdir(folder):
            try:
                os.makedirs(folder, exist_ok=True)
            except Exception as e:
                return jsonify({'success': False, 'message': f'Invalid folder path: {e}'}), 400
        updates['local_folder'] = folder
    if 'local_daily_enabled' in data:
        updates['local_daily_enabled'] = bool(data.get('local_daily_enabled'))
    cfg = backup_manager.save_backup_settings(updates)
    return jsonify({'success': True, 'config': cfg, 'message': 'Local backup settings saved.'})


@app.route('/api/backup/local/run', methods=['POST'])
def api_backup_local_run():
    meta, err = backup_manager.create_local_folder_backup(DB_PATH, label='manual')
    if err:
        return jsonify({'success': False, 'message': err}), 400
    return jsonify({'success': True, 'backup': meta, 'message': f"Backup saved: {meta['filename']}"})


@app.route('/api/backup/local/restore', methods=['POST'])
def api_backup_local_restore():
    data = request.json or {}
    filename = os.path.basename(str(data.get('filename') or '').strip())
    source = str(data.get('source') or 'local').strip().lower()
    if not filename:
        return jsonify({'success': False, 'message': 'No backup file selected.'}), 400

    if source == 'internal':
        bdir = backup_manager.get_internal_backup_dir()
    else:
        bdir = backup_manager.get_local_folder_backup_dir()
    if not bdir:
        return jsonify({'success': False, 'message': 'Backup folder is not configured.'}), 400

    target_path = os.path.join(bdir, filename)
    ok, msg = backup_manager.restore_sqlite_backup(DB_PATH, target_path)
    if ok:
        init_db()
    return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)


@app.route('/api/backup/upload-restore', methods=['POST'])
def api_backup_upload_restore():
    f = request.files.get('file')
    if not f or not f.filename:
        return jsonify({'success': False, 'message': 'Please select a .db backup file.'}), 400
    fd, tmp_path = tempfile.mkstemp(suffix='.db', prefix='ampack_upload_restore_')
    os.close(fd)
    try:
        f.save(tmp_path)
        ok, msg = backup_manager.restore_sqlite_backup(DB_PATH, tmp_path)
        if ok:
            init_db()
        return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


# ----------------- GOOGLE DRIVE BACKUP & RESTORE -----------------
@app.route('/api/backup/gdrive/status')
def api_backup_gdrive_status():
    return jsonify(gdrive_backup.get_status())


@app.route('/api/backup/gdrive/setup-key', methods=['POST'])
def api_backup_gdrive_setup_key():
    if 'file' in request.files and request.files['file'].filename:
        raw = request.files['file'].read().decode('utf-8', errors='replace')
    else:
        data = request.json or {}
        raw = str(data.get('json_text') or '').strip()
    ok, msg = gdrive_backup.save_client_secret_json(raw)
    return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)


@app.route('/api/backup/gdrive/connect', methods=['POST'])
def api_backup_gdrive_connect():
    data = request.json or {}
    email = str(data.get('email') or '').strip()
    ok, msg = gdrive_backup.start_connect_flow(email_hint=email)
    return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)


@app.route('/api/backup/gdrive/disconnect', methods=['POST'])
def api_backup_gdrive_disconnect():
    ok, msg = gdrive_backup.disconnect()
    return jsonify({'success': ok, 'message': msg})


@app.route('/api/backup/gdrive/config', methods=['POST'])
def api_backup_gdrive_config():
    data = request.json or {}
    updates = {}
    if 'daily_enabled' in data:
        updates['gdrive_daily_enabled'] = bool(data.get('daily_enabled'))
    if 'email' in data:
        updates['gdrive_email'] = str(data.get('email') or '').strip()
    cfg = backup_manager.save_backup_settings(updates)
    return jsonify({'success': True, 'config': cfg})


@app.route('/api/backup/gdrive/run', methods=['POST'])
def api_backup_gdrive_run():
    meta, err = gdrive_backup.backup_to_drive(DB_PATH, label='manual')
    if err:
        return jsonify({'success': False, 'message': err}), 400
    return jsonify({'success': True, 'backup': meta, 'message': f"Saved to Google Drive ({meta['folder_name']}/{meta['filename']})"})


@app.route('/api/backup/gdrive/list')
def api_backup_gdrive_list():
    items, err = gdrive_backup.list_drive_backups()
    return jsonify({'success': err is None, 'backups': items, 'message': err or ''})


@app.route('/api/backup/gdrive/restore', methods=['POST'])
def api_backup_gdrive_restore():
    data = request.json or {}
    file_id = str(data.get('file_id') or '').strip()
    if not file_id:
        return jsonify({'success': False, 'message': 'No Google Drive backup selected.'}), 400
    ok, msg = gdrive_backup.restore_from_drive(DB_PATH, file_id)
    if ok:
        init_db()
    return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)


# ----------------- FIREBASE LIVE SYNC (LAPTOP <-> MOBILE APK) -----------------
@app.route('/api/sync/firebase/status')
def api_firebase_sync_status():
    s = firebase_sync.load_firebase_settings()
    return jsonify({
        'success': True,
        'configured': bool(str(s.get('firebase_url') or '').strip()),
        'auto_sync': bool(s.get('auto_sync', True)),
        'last_sync_at': s.get('last_sync_at') or ''
    })


@app.route('/api/sync/firebase/config', methods=['POST'])
def api_firebase_sync_config():
    data = request.json or {}
    updates = {}
    if 'auto_sync' in data:
        updates['auto_sync'] = bool(data.get('auto_sync', True))
    cfg = firebase_sync.save_firebase_settings(updates)
    return jsonify({
        'success': True,
        'configured': bool(str(cfg.get('firebase_url') or '').strip()),
        'auto_sync': bool(cfg.get('auto_sync', True)),
        'message': 'Cloud Sync settings saved.'
    })


@app.route('/api/sync/firebase/test', methods=['POST'])
def api_firebase_sync_test():
    ok, msg = firebase_sync.test_firebase_connection()
    return jsonify({'success': ok, 'message': msg}), (200 if ok else 400)


@app.route('/api/sync/firebase/run', methods=['POST'])
def api_firebase_sync_run():
    ok, msg, stats = firebase_sync.sync_now(DB_PATH)
    if ok:
        init_db()
    return jsonify({'success': ok, 'message': msg, 'stats': stats}), (200 if ok else 400)


@app.route('/api/sync/firebase/live-tick')
def api_firebase_live_tick():
    if not app.testing and os.environ.get('AMPACK_TESTING') != '1':
        firebase_sync.ensure_live_watcher(DB_PATH)
    return jsonify(firebase_sync.get_live_status())


@app.route('/api/backup/export-db')
def api_export_raw_db():
    if not os.path.exists(DB_PATH):
        return jsonify({'error': 'Database not found'}), 404
    meta, err = backup_manager.create_sqlite_backup(DB_PATH, label='mobile_transfer')
    if err:
        return jsonify({'error': err}), 400
    return send_file(meta['path'], download_name='Ampack_Papercup_Database.db', as_attachment=True)


if __name__ == '__main__':
    init_db()
    print("Database initialized successfully with Paper Masters, Carton Capacity, and 3-digit precision.")
    app.run(host='127.0.0.1', port=5000, debug=True)
