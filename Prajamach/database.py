"""
SQLite Database Layer for Prajamach Global Solution ERP.
Zero-config local SQLite (WAL mode) with automatic schema initialization,
pre-bundled Firebase preset auto-loader, and default 3-branch Puja Samagri seed data.
"""

import hashlib
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config, load_firebase_preset


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def now_time_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


def current_month_str() -> str:
    return datetime.now().strftime("%Y-%m")


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex[:12]
    return f"{prefix}_{raw}" if prefix else raw


def hash_pwa_password(emp_code: str, raw_password: str) -> str:
    payload = f"prajamach::{emp_code.strip().upper()}::{raw_password}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def get_db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(Config.DB_PATH), exist_ok=True)
    conn = sqlite3.connect(Config.DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_table_columns(conn: sqlite3.Connection, table: str) -> list:
    return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str):
    cols = get_table_columns(conn, table)
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS branches (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    address TEXT DEFAULT '',
    city TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    gstin TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('super_admin', 'branch_admin')),
    branch_id TEXT,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id)
);

CREATE TABLE IF NOT EXISTS employees (
    id TEXT PRIMARY KEY,
    emp_code TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    staff_type TEXT DEFAULT 'Field Sales Executive',
    designation TEXT DEFAULT 'Sales Executive',
    branch_id TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    pwa_pass_hash TEXT NOT NULL,
    app_pass_hint TEXT DEFAULT 'emp123',
    monthly_budget REAL DEFAULT 0,
    base_salary REAL DEFAULT 18000,
    incentive_percent REAL DEFAULT 2.0,
    assigned_sim_number TEXT DEFAULT '',
    last_lat REAL,
    last_lng REAL,
    last_accuracy REAL,
    last_location TEXT DEFAULT '',
    last_seen_at TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id)
);

CREATE TABLE IF NOT EXISTS employee_location_logs (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    accuracy REAL DEFAULT 0,
    address TEXT DEFAULT '',
    reference_no TEXT DEFAULT '',
    captured_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS product_categories (
    id TEXT PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS units (
    id TEXT PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    short_name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS expense_categories (
    id TEXT PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category_id TEXT,
    unit_id TEXT,
    hsn_code TEXT DEFAULT '',
    purchase_price REAL DEFAULT 0,
    sale_price REAL DEFAULT 0,
    gst_rate REAL DEFAULT 0,
    reorder_level REAL DEFAULT 5,
    description TEXT DEFAULT '',
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (category_id) REFERENCES product_categories(id),
    FOREIGN KEY (unit_id) REFERENCES units(id)
);

CREATE TABLE IF NOT EXISTS branch_stock (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    quantity REAL DEFAULT 0,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    UNIQUE(branch_id, product_id),
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    movement_type TEXT NOT NULL CHECK(movement_type IN ('IN', 'OUT')),
    quantity REAL NOT NULL,
    unit_price REAL DEFAULT 0,
    reference_type TEXT NOT NULL,
    reference_id TEXT DEFAULT '',
    reference_no TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    movement_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    gstin TEXT DEFAULT '',
    address TEXT DEFAULT '',
    city TEXT DEFAULT '',
    opening_balance REAL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id)
);

CREATE TABLE IF NOT EXISTS vendors (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    name TEXT NOT NULL,
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    gstin TEXT DEFAULT '',
    address TEXT DEFAULT '',
    city TEXT DEFAULT '',
    opening_balance REAL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id)
);

CREATE TABLE IF NOT EXISTS purchases (
    id TEXT PRIMARY KEY,
    bill_no TEXT UNIQUE NOT NULL,
    vendor_bill_no TEXT DEFAULT '',
    branch_id TEXT NOT NULL,
    vendor_id TEXT NOT NULL,
    bill_date TEXT NOT NULL,
    subtotal REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    discount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    payment_mode TEXT DEFAULT 'Cash',
    payment_status TEXT DEFAULT 'Pending',
    notes TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (vendor_id) REFERENCES vendors(id)
);

CREATE TABLE IF NOT EXISTS purchase_items (
    id TEXT PRIMARY KEY,
    purchase_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    hsn_code TEXT DEFAULT '',
    unit_name TEXT DEFAULT 'PCS',
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    gst_rate REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    line_total REAL NOT NULL,
    FOREIGN KEY (purchase_id) REFERENCES purchases(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS sales (
    id TEXT PRIMARY KEY,
    bill_no TEXT UNIQUE NOT NULL,
    branch_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    employee_id TEXT,
    bill_date TEXT NOT NULL,
    subtotal REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    discount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    payment_mode TEXT DEFAULT 'Cash',
    payment_status TEXT DEFAULT 'Pending',
    source TEXT DEFAULT 'BRANCH_OFFICE',
    latitude REAL,
    longitude REAL,
    whatsapp_status TEXT DEFAULT 'Not Sent',
    notes TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS sale_items (
    id TEXT PRIMARY KEY,
    sale_id TEXT NOT NULL,
    product_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    hsn_code TEXT DEFAULT '',
    unit_name TEXT DEFAULT 'PCS',
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    gst_rate REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    line_total REAL NOT NULL,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    expense_no TEXT UNIQUE NOT NULL,
    branch_id TEXT NOT NULL,
    employee_id TEXT,
    category_id TEXT,
    category_name TEXT DEFAULT '',
    expense_date TEXT NOT NULL,
    amount REAL NOT NULL,
    payment_mode TEXT DEFAULT 'Cash',
    description TEXT DEFAULT '',
    location TEXT DEFAULT '',
    latitude REAL,
    longitude REAL,
    gps_accuracy REAL DEFAULT 0,
    receipt_data TEXT DEFAULT '',
    source TEXT DEFAULT 'BRANCH_OFFICE',
    status TEXT DEFAULT 'Pending',
    reviewed_by TEXT DEFAULT '',
    reviewed_at TEXT DEFAULT '',
    review_remarks TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id),
    FOREIGN KEY (category_id) REFERENCES expense_categories(id)
);

CREATE TABLE IF NOT EXISTS employee_advances (
    id TEXT PRIMARY KEY,
    advance_no TEXT UNIQUE NOT NULL,
    branch_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    advance_date TEXT NOT NULL,
    amount REAL NOT NULL,
    payment_mode TEXT DEFAULT 'Cash',
    reference_no TEXT DEFAULT '',
    remarks TEXT DEFAULT '',
    issued_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS employee_attendance (
    id TEXT PRIMARY KEY,
    branch_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    att_date TEXT NOT NULL,
    check_in_time TEXT DEFAULT '',
    check_in_lat REAL,
    check_in_lng REAL,
    check_in_location TEXT DEFAULT '',
    check_out_time TEXT DEFAULT '',
    check_out_lat REAL,
    check_out_lng REAL,
    status TEXT DEFAULT 'Present',
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    UNIQUE(employee_id, att_date),
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS payslips (
    id TEXT PRIMARY KEY,
    payslip_no TEXT UNIQUE NOT NULL,
    branch_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    pay_month TEXT NOT NULL,
    working_days INTEGER DEFAULT 26,
    present_days REAL DEFAULT 0,
    half_days REAL DEFAULT 0,
    base_salary REAL DEFAULT 0,
    earned_salary REAL DEFAULT 0,
    total_sales REAL DEFAULT 0,
    incentive_percent REAL DEFAULT 0,
    incentive_amount REAL DEFAULT 0,
    reimbursement REAL DEFAULT 0,
    deductions REAL DEFAULT 0,
    net_salary REAL DEFAULT 0,
    status TEXT DEFAULT 'Generated',
    generated_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    UNIQUE(employee_id, pay_month),
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS quotations (
    id TEXT PRIMARY KEY,
    qtn_no TEXT UNIQUE NOT NULL,
    branch_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    employee_id TEXT,
    qtn_date TEXT NOT NULL,
    ship_to_name TEXT DEFAULT '',
    ship_to_address TEXT DEFAULT '',
    subtotal REAL DEFAULT 0,
    discount REAL DEFAULT 0,
    taxable_amount REAL DEFAULT 0,
    tax_amount REAL DEFAULT 0,
    total_amount REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    paid_date TEXT DEFAULT '',
    terms TEXT DEFAULT '',
    warranty TEXT DEFAULT '',
    status TEXT DEFAULT 'Draft',
    converted_sale_id TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    sync_status TEXT DEFAULT 'pending',
    FOREIGN KEY (branch_id) REFERENCES branches(id),
    FOREIGN KEY (customer_id) REFERENCES customers(id),
    FOREIGN KEY (employee_id) REFERENCES employees(id)
);

CREATE TABLE IF NOT EXISTS quotation_items (
    id TEXT PRIMARY KEY,
    quotation_id TEXT NOT NULL,
    product_id TEXT,
    product_name TEXT NOT NULL,
    hsn_code TEXT DEFAULT '',
    unit_name TEXT DEFAULT 'PCS',
    quantity REAL NOT NULL,
    unit_price REAL NOT NULL,
    gst_rate REAL DEFAULT 18,
    tax_amount REAL DEFAULT 0,
    line_total REAL NOT NULL,
    FOREIGN KEY (quotation_id) REFERENCES quotations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_logs (
    id TEXT PRIMARY KEY,
    direction TEXT NOT NULL,
    status TEXT NOT NULL,
    pushed_count INTEGER DEFAULT 0,
    pulled_count INTEGER DEFAULT 0,
    message TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stock_branch ON branch_stock(branch_id);
CREATE INDEX IF NOT EXISTS idx_mov_branch ON stock_movements(branch_id, movement_date);
CREATE INDEX IF NOT EXISTS idx_pur_branch ON purchases(branch_id, bill_date);
CREATE INDEX IF NOT EXISTS idx_sal_branch ON sales(branch_id, bill_date);
CREATE INDEX IF NOT EXISTS idx_qtn_branch ON quotations(branch_id, qtn_date);
CREATE INDEX IF NOT EXISTS idx_exp_branch ON expenses(branch_id, expense_date);
CREATE INDEX IF NOT EXISTS idx_exp_emp ON expenses(employee_id, expense_date);
CREATE INDEX IF NOT EXISTS idx_adv_emp ON employee_advances(employee_id, advance_date);
CREATE INDEX IF NOT EXISTS idx_att_branch ON employee_attendance(branch_id, att_date);
CREATE INDEX IF NOT EXISTS idx_pay_month ON payslips(branch_id, pay_month);
CREATE INDEX IF NOT EXISTS idx_loclogs_emp ON employee_location_logs(employee_id, captured_at);
"""


def apply_firebase_preset(conn: sqlite3.Connection):
    """Auto-apply pre-bundled firebase_preset.json values if DB settings are empty."""
    preset = load_firebase_preset()
    if not preset:
        return
    for k in (
        "company_name",
        "firebase_project_id",
        "firebase_rtdb_url",
        "firebase_api_key",
        "pwa_public_url",
        "auto_sync_enabled",
        "company_sim_number",
        "whatsapp_phone_number_id",
        "whatsapp_access_token",
    ):
        val = str(preset.get(k, "") or "").strip()
        if not val:
            continue
        cur = get_setting(conn, k, "").strip()
        if (
            not cur
            or (k == "auto_sync_enabled" and cur == "0" and val == "1")
            or (k == "pwa_public_url" and "github.io" in cur and "github.io" not in val)
        ):
            set_setting(conn, k, val)
    conn.commit()


def init_db():
    conn = get_db()
    try:
        conn.executescript(SCHEMA_SQL)
        # Safe upgrades for existing databases
        _ensure_column(conn, "employees", "staff_type", "TEXT DEFAULT 'Field Sales Executive'")
        _ensure_column(conn, "employees", "app_pass_hint", "TEXT DEFAULT 'emp123'")
        _ensure_column(conn, "employees", "base_salary", "REAL DEFAULT 18000")
        _ensure_column(conn, "employees", "incentive_percent", "REAL DEFAULT 2.0")
        _ensure_column(conn, "employees", "assigned_sim_number", "TEXT DEFAULT ''")
        _ensure_column(conn, "employees", "last_lat", "REAL")
        _ensure_column(conn, "employees", "last_lng", "REAL")
        _ensure_column(conn, "employees", "last_accuracy", "REAL")
        _ensure_column(conn, "employees", "last_location", "TEXT DEFAULT ''")
        _ensure_column(conn, "employees", "last_seen_at", "TEXT DEFAULT ''")
        _ensure_column(conn, "expenses", "gps_accuracy", "REAL DEFAULT 0")
        _ensure_column(conn, "sales", "ship_to_name", "TEXT DEFAULT ''")
        _ensure_column(conn, "sales", "ship_to_address", "TEXT DEFAULT ''")
        _ensure_column(conn, "sales", "paid_date", "TEXT DEFAULT ''")
        _ensure_column(conn, "sales", "terms", "TEXT DEFAULT ''")
        _ensure_column(conn, "sales", "warranty", "TEXT DEFAULT ''")
        conn.commit()

        seed_defaults(conn)
        ensure_invoice_defaults(conn)
        apply_firebase_preset(conn)
    finally:
        conn.close()


def seed_defaults(conn: sqlite3.Connection):
    now = utc_now()
    if conn.execute("SELECT COUNT(*) FROM branches").fetchone()[0] > 0:
        return

    # 1. Seed 3 Branches
    branches = [
        ("br_01", "BR01", "Branch 1 - Mumbai Head Office", "Kalbadevi Puja Market", "Mumbai", "9800000001", "27AABCP9011A1Z1"),
        ("br_02", "BR02", "Branch 2 - Pune Hub", "Ravivar Peth Samagri Market", "Pune", "9800000002", "27AABCP9011A1Z2"),
        ("br_03", "BR03", "Branch 3 - Nashik Hub", "Panchavati Temple Road", "Nashik", "9800000003", "27AABCP9011A1Z3"),
    ]
    for bid, code, name, addr, city, phone, gstin in branches:
        conn.execute(
            """INSERT INTO branches (id, code, name, address, city, phone, gstin, is_active, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
            (bid, code, name, addr, city, phone, gstin, now, now),
        )

    # 2. Seed 1 Super Admin + 3 Branch Managers
    users = [
        ("usr_super", "superadmin", "Super Administrator", "admin123", "super_admin", None, "9900000000", "superadmin@prajamach.local"),
        ("usr_br1", "branch1", "Branch 1 Manager (Mumbai)", "branch123", "branch_admin", "br_01", "9900000001", "branch1@prajamach.local"),
        ("usr_br2", "branch2", "Branch 2 Manager (Pune)", "branch123", "branch_admin", "br_02", "9900000002", "branch2@prajamach.local"),
        ("usr_br3", "branch3", "Branch 3 Manager (Nashik)", "branch123", "branch_admin", "br_03", "9900000003", "branch3@prajamach.local"),
    ]
    for uid, uname, fname, pwd, role, bid, phone, email in users:
        conn.execute(
            """INSERT INTO users (id, username, full_name, password_hash, role, branch_id, phone, email, is_active, created_at, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')""",
            (uid, uname, fname, generate_password_hash(pwd), role, bid, phone, email, now, now),
        )

    # 3. Seed Puja Samagri Product Categories
    p_cats = [
        ("pcat_1", "Agarbatti & Dhoop", "Incense sticks, Loban dhoop cones & Sambrani cups"),
        ("pcat_2", "Camphor & Diya Essentials", "Bhimseni Kapoor, Cotton Batti, Til Oil & Pure Ghee"),
        ("pcat_3", "Kumkum, Haldi & Tilak", "Haldi, Kumkum, Chandan, Ashtagandha & Roli"),
        ("pcat_4", "Brass & Copper Puja Ware", "Puja Thali, Kalash, Diya, Ghanti & Aarti Stand"),
        ("pcat_5", "Puja Samagri Kits", "Satyanarayan, Griha Pravesh & Festival Puja Kits"),
        ("pcat_6", "Mala, Vastra & Threads", "Mauli/Kalawa, Janeu, Chunri, Rudraksha & Tulsi Mala"),
    ]
    for cid, name, desc in p_cats:
        conn.execute(
            "INSERT INTO product_categories (id, name, description, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
            (cid, name, desc, now),
        )

    # 4. Seed Units
    units = [
        ("unit_pkt", "Packet", "PKT"),
        ("unit_box", "Box / Carton", "BOX"),
        ("unit_pcs", "Pieces", "PCS"),
        ("unit_kg", "Kilogram", "KG"),
        ("unit_ltr", "Litre", "LTR"),
        ("unit_doz", "Dozen", "DOZ"),
        ("unit_kit", "Puja Kit", "KIT"),
    ]
    for uid, name, short in units:
        conn.execute(
            "INSERT INTO units (id, name, short_name, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
            (uid, name, short, now),
        )

    # 5. Seed Expense Categories
    e_cats = [
        ("ecat_travel", "Travel / Market Route", "Bus, train, auto & outstation bazaar fares"),
        ("ecat_fuel", "Fuel / Petrol", "Field sales bike / scooter petrol"),
        ("ecat_food", "Food & Meals", "Daily field meals and tea/snacks"),
        ("ecat_stay", "Hotel & Lodging", "Outstation dealer tour stay bills"),
        ("ecat_promo", "Shopkeeper Samples / Promo", "Puja shop demo samples & hospitality"),
        ("ecat_tempo", "Tempo / Local Delivery", "Carton loading, tempo & dispatch charges"),
        ("ecat_office", "Branch Office & Utilities", "Godown rent, electricity, internet, packing"),
        ("ecat_misc", "Miscellaneous", "Other approved business expenses"),
    ]
    for cid, name, desc in e_cats:
        conn.execute(
            "INSERT INTO expense_categories (id, name, description, is_active, updated_at, sync_status) VALUES (?, ?, ?, 1, ?, 'pending')",
            (cid, name, desc, now),
        )

    # 6. Clean Production Launch: Keep ONLY Branches, Admin/Branch Logins, and Master Dropdown Categories/Units.
    # (Zero dummy employees, products, customers, vendors, expenses, advances, or attendance!)
    settings = [
        ("company_name", "Prajamach Global Solution"),
        ("company_tagline", "Puja Samagri Multi-Branch ERP & Field Sales System"),
        ("firebase_project_id", "prajamach-erp"),
        ("firebase_rtdb_url", ""),
        ("firebase_api_key", ""),
        ("pwa_public_url", ""),
        ("auto_sync_enabled", "1"),
        ("gdrive_backup_dir", ""),
        ("last_backup_at", ""),
        ("company_sim_number", ""),
        ("whatsapp_phone_number_id", ""),
        ("whatsapp_access_token", ""),
    ]
    for k, v in settings:
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
            (k, v, now),
        )

    conn.commit()


STAFF_TYPE_PREFIXES = {
    "Field Sales Executive": "SLS",
    "Delivery / Dispatch Staff": "DLV",
    "Godown / Warehouse Staff": "GDN",
    "Accounts / Billing Staff": "ACC",
    "Office / Admin Staff": "OFC",
    "Branch Manager / Supervisor": "MGR",
    "Driver / Loader": "DRV",
}


def generate_employee_code(conn: sqlite3.Connection, branch_id: str, staff_type: str) -> str:
    br = conn.execute("SELECT code FROM branches WHERE id = ?", (branch_id,)).fetchone()
    b_code = (br["code"] if br else "BR01").upper()
    role_code = STAFF_TYPE_PREFIXES.get(staff_type, "STF")
    prefix = f"PGS-{b_code}-{role_code}-"
    row = conn.execute(
        "SELECT emp_code FROM employees WHERE emp_code LIKE ? ORDER BY emp_code DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    seq = 1
    if row and row[0]:
        try:
            seq = int(str(row[0]).split("-")[-1]) + 1
        except ValueError:
            seq = 1
    return f"{prefix}{seq:03d}"


def record_employee_location(
    conn: sqlite3.Connection,
    branch_id: str,
    employee_id: str,
    event_type: str,
    latitude: float,
    longitude: float,
    accuracy: float = 0.0,
    address: str = "",
    reference_no: str = "",
):
    if latitude is None or longitude is None:
        return
    now = utc_now()
    addr = (address or "").strip() or f"GPS: {float(latitude):.5f}, {float(longitude):.5f}"
    conn.execute(
        """UPDATE employees
           SET last_lat=?, last_lng=?, last_accuracy=?, last_location=?, last_seen_at=?, updated_at=?, sync_status='pending'
           WHERE id=?""",
        (float(latitude), float(longitude), float(accuracy or 0), addr, now, now, employee_id),
    )
    conn.execute(
        """INSERT INTO employee_location_logs (id, branch_id, employee_id, event_type, latitude, longitude, accuracy, address, reference_no, captured_at, sync_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
        (new_id("loc"), branch_id, employee_id, event_type, float(latitude), float(longitude), float(accuracy or 0), addr, reference_no, now),
    )


def get_employee_wallet(conn: sqlite3.Connection, employee_id: str) -> dict:
    received = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM employee_advances WHERE employee_id = ?",
        (employee_id,),
    ).fetchone()[0]
    spent = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE employee_id = ? AND status != 'Rejected'",
        (employee_id,),
    ).fetchone()[0]
    pending_exp = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE employee_id = ? AND status = 'Pending'",
        (employee_id,),
    ).fetchone()[0]
    return {
        "received_from_office": round(float(received), 2),
        "total_expenses": round(float(spent), 2),
        "pending_expenses": round(float(pending_exp), 2),
        "balance_available": round(float(received) - float(spent), 2),
    }


def adjust_branch_stock(
    conn: sqlite3.Connection,
    branch_id: str,
    product_id: str,
    delta_qty: float,
    movement_type: str,
    reference_type: str,
    reference_id: str = "",
    reference_no: str = "",
    unit_price: float = 0.0,
    notes: str = "",
    created_by: str = "",
    movement_date: str = None,
):
    now = utc_now()
    m_date = movement_date or today_str()

    existing = conn.execute(
        "SELECT id, quantity FROM branch_stock WHERE branch_id = ? AND product_id = ?",
        (branch_id, product_id),
    ).fetchone()

    signed_delta = abs(delta_qty) if movement_type == "IN" else -abs(delta_qty)

    if existing:
        new_qty = round(float(existing["quantity"]) + signed_delta, 4)
        conn.execute(
            "UPDATE branch_stock SET quantity = ?, updated_at = ?, sync_status = 'pending' WHERE id = ?",
            (new_qty, now, existing["id"]),
        )
    else:
        stock_id = f"stk_{branch_id}_{product_id}"
        conn.execute(
            """INSERT INTO branch_stock (id, branch_id, product_id, quantity, updated_at, sync_status)
               VALUES (?, ?, ?, ?, ?, 'pending')""",
            (stock_id, branch_id, product_id, round(signed_delta, 4), now),
        )

    conn.execute(
        """INSERT INTO stock_movements
           (id, branch_id, product_id, movement_type, quantity, unit_price, reference_type, reference_id, reference_no, notes, created_by, movement_date, created_at, updated_at, sync_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
        (
            new_id("mov"), branch_id, product_id, movement_type, abs(delta_qty), unit_price,
            reference_type, reference_id, reference_no, notes, created_by, m_date, now, now,
        ),
    )


def next_sequence_no(conn: sqlite3.Connection, table: str, col: str, prefix: str, branch_code: str) -> str:
    base = f"{prefix}-{branch_code}-"
    row = conn.execute(
        f"SELECT {col} FROM {table} WHERE {col} LIKE ? ORDER BY {col} DESC LIMIT 1",
        (base + "%",),
    ).fetchone()
    if row and row[0]:
        try:
            last_num = int(str(row[0]).split("-")[-1])
            return f"{base}{last_num + 1:04d}"
        except ValueError:
            pass
    return f"{base}0001"


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if (row and row["value"] is not None) else default


def set_setting(conn: sqlite3.Connection, key: str, value: str):
    conn.execute(
        """INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)
           ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at""",
        (key, value, utc_now()),
    )


def ensure_invoice_defaults(conn: sqlite3.Connection):
    """Ensure official PRAJAMACH GLOBAL PRIVATE LIMITED quotation/invoice profile defaults exist."""
    now = utc_now()
    defaults = [
        ("invoice_company_name", "PRAJAMACH GLOBAL PRIVATE LIMITED"),
        ("invoice_company_address", "3-48A, Weavers Colony Rd No 2, Akuthotapally SV Puram , Anantapur , Andhra Pradesh, 515003"),
        ("invoice_company_mobile", "6303288256"),
        ("invoice_company_gstin", "37AAOCP1741L1ZZ"),
        ("invoice_company_pan", "AAOCP1741L"),
        ("invoice_stamp_city", "Anantapur"),
        ("invoice_bank_name_holder", "Prajamach Global Private Limited"),
        ("invoice_bank_acc_no", "4148965634"),
        ("invoice_bank_ifsc", "KKBK0007814"),
        ("invoice_bank_name", "Kotak Mahindra Bank"),
        ("invoice_bank_branch", "Ramchandra Nagar, Anantapur."),
        ("invoice_default_terms", "1. No Exchange or Returns.\n2. All disputes are subject to Anantapur jurisdiction only"),
        ("invoice_default_warranty", "- 1 Year Guarantee & 5 Years Warranty"),
    ]
    for k, v in defaults:
        conn.execute(
            "INSERT OR IGNORE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
            (k, v, now),
        )
    conn.commit()


def get_company_profile(conn: sqlite3.Connection) -> dict:
    return {
        "company_name": get_setting(conn, "invoice_company_name", "PRAJAMACH GLOBAL PRIVATE LIMITED"),
        "address": get_setting(conn, "invoice_company_address", "3-48A, Weavers Colony Rd No 2, Akuthotapally SV Puram , Anantapur , Andhra Pradesh, 515003"),
        "mobile": get_setting(conn, "invoice_company_mobile", "6303288256"),
        "gstin": get_setting(conn, "invoice_company_gstin", "37AAOCP1741L1ZZ"),
        "pan": get_setting(conn, "invoice_company_pan", "AAOCP1741L"),
        "stamp_city": get_setting(conn, "invoice_stamp_city", "Anantapur"),
        "bank_holder": get_setting(conn, "invoice_bank_name_holder", "Prajamach Global Private Limited"),
        "bank_acc": get_setting(conn, "invoice_bank_acc_no", "4148965634"),
        "bank_ifsc": get_setting(conn, "invoice_bank_ifsc", "KKBK0007814"),
        "bank_name": get_setting(conn, "invoice_bank_name", "Kotak Mahindra Bank"),
        "bank_branch": get_setting(conn, "invoice_bank_branch", "Ramchandra Nagar, Anantapur."),
        "default_terms": get_setting(conn, "invoice_default_terms", "1. No Exchange or Returns.\n2. All disputes are subject to Anantapur jurisdiction only"),
        "default_warranty": get_setting(conn, "invoice_default_warranty", "- 1 Year Guarantee & 5 Years Warranty"),
    }


def verify_user_password(password_hash: str, raw_password: str) -> bool:
    return check_password_hash(password_hash, raw_password)
