import os
import sys
import json
import shutil
import sqlite3
from datetime import datetime
from flask import g

IS_FROZEN = getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS")
RESOURCE_DIR = sys._MEIPASS if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(sys.executable) if IS_FROZEN else os.path.dirname(os.path.abspath(__file__))


def _resolve_instance_dir():
    if not IS_FROZEN:
        return os.path.join(BASE_DIR, "instance")
    preferred = os.path.join(BASE_DIR, "PnL_Manager_Data")
    try:
        os.makedirs(preferred, exist_ok=True)
        probe = os.path.join(preferred, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return preferred
    except Exception:
        fallback = os.path.join(
            os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
            "PnL_Manager_Demo",
        )
        os.makedirs(fallback, exist_ok=True)
        return fallback


INSTANCE_DIR = _resolve_instance_dir()
DB_PATH = os.path.join(INSTANCE_DIR, "dsa_pnl.db")


def ensure_seed_db_copied():
    """For packaged .exe: copies bundled seed_demo.db ONLY on brand-new install. NEVER overwrites existing client DB!"""
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) > 4096:
        return False
    bundled_db = os.path.join(RESOURCE_DIR, "data", "seed_demo.db")
    if os.path.exists(bundled_db):
        shutil.copy2(bundled_db, DB_PATH)
        return True
    return False


def get_db():
    if "db" not in g:
        os.makedirs(INSTANCE_DIR, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        g.db = conn
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def get_standalone_db():
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    emp_code TEXT DEFAULT '',
    designation TEXT DEFAULT '',
    role TEXT NOT NULL CHECK(role IN (
        'SUPER_ADMIN','ADMIN',
        'SR_VERTICAL_HEAD','VERTICAL_HEAD','SOUTH_VERTICAL_HEAD',
        'HEAD_PNL_MANAGER','PNL_MANAGER','EMPLOYEE'
    )),
    parent_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    location TEXT DEFAULT '',
    branch_name TEXT DEFAULT '',
    monthly_ctc REAL DEFAULT 0,
    target_multiple REAL DEFAULT 2.0,
    approval_status TEXT NOT NULL DEFAULT 'APPROVED' CHECK(approval_status IN ('APPROVED','PENDING','REJECTED')),
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT 'System',
    approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    approval_remarks TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS banks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_name TEXT NOT NULL UNIQUE,
    bank_code TEXT NOT NULL DEFAULT '',
    billing_status TEXT NOT NULL DEFAULT 'CENTRALIZE',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT 'Admin',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    product_code TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dsas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dsa_name TEXT NOT NULL,
    pan_no TEXT DEFAULT '',
    dsa_code TEXT DEFAULT '',
    default_billing_pct REAL DEFAULT 0,
    default_dsa_payout_pct REAL DEFAULT 0,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT 'Admin',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_dsas_name ON dsas(dsa_name);
CREATE INDEX IF NOT EXISTS idx_dsas_code ON dsas(dsa_code);

CREATE TABLE IF NOT EXISTS pnl_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_month TEXT NOT NULL DEFAULT '2026-10',
    advances_flag TEXT DEFAULT '',
    location TEXT DEFAULT '',
    customer_name TEXT NOT NULL,
    bank_name TEXT NOT NULL,
    bank_code TEXT DEFAULT '',
    product TEXT NOT NULL,
    disbursal_amount REAL NOT NULL DEFAULT 0,
    application_number TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Disbursed',
    disbursal_month_no INTEGER DEFAULT 10,
    disbursal_month TEXT DEFAULT 'Oct',
    pdd_status TEXT DEFAULT 'Clear',
    confirmation_received TEXT DEFAULT 'Received',
    sr_vertical_head TEXT DEFAULT '',
    vertical_manager TEXT DEFAULT '',
    south_vertical_manager TEXT DEFAULT '',
    head_manager TEXT DEFAULT '',
    manager_name TEXT DEFAULT '',
    source_name TEXT DEFAULT '',
    emp_id_sourcer TEXT DEFAULT '',
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    bank_payout_pct REAL NOT NULL DEFAULT 0,
    total_billing REAL NOT NULL DEFAULT 0,
    sourcing_type TEXT NOT NULL DEFAULT 'Referral' CHECK(sourcing_type IN ('Self','Referral')),
    dsa_name TEXT DEFAULT '',
    dsa_code TEXT DEFAULT '',
    dsa_payout_pct REAL NOT NULL DEFAULT 0,
    dsa_amount REAL NOT NULL DEFAULT 0,
    incentives REAL NOT NULL DEFAULT 0,
    payment_status TEXT DEFAULT 'Unpaid' CHECK(payment_status IN ('Paid','Unpaid')),
    utr_number TEXT DEFAULT '',
    payment_date TEXT DEFAULT '',
    paid_amount REAL NOT NULL DEFAULT 0,
    payment_updated_by TEXT DEFAULT '',
    payment_updated_at TEXT DEFAULT '',
    applicant_pan TEXT DEFAULT '',
    applicant_aadhaar TEXT DEFAULT '',
    customer_mobile TEXT DEFAULT '',
    erp_remarks TEXT DEFAULT '',
    is_locked INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_pnl_month ON pnl_cases(report_month);
CREATE INDEX IF NOT EXISTS idx_pnl_owner ON pnl_cases(owner_user_id);

CREATE TABLE IF NOT EXISTS recovery_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recovery_type TEXT NOT NULL CHECK(recovery_type IN ('SDSR','PBS','NF')),
    report_month TEXT NOT NULL DEFAULT '2026-10',
    original_month TEXT DEFAULT '',
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    manager_name TEXT DEFAULT '',
    head_manager_name TEXT DEFAULT '',
    application_number TEXT DEFAULT '',
    loan_type TEXT DEFAULT '',
    customer_name TEXT NOT NULL,
    bank_name TEXT DEFAULT '',
    dsa_name TEXT DEFAULT '',
    dsa_code TEXT DEFAULT '',
    est_disbursed_amt REAL DEFAULT 0,
    actual_disbursed_amt REAL DEFAULT 0,
    diff_disbursed_amt REAL DEFAULT 0,
    est_billing_pct REAL DEFAULT 0,
    actual_billing_pct REAL DEFAULT 0,
    est_revenue REAL DEFAULT 0,
    actual_revenue REAL DEFAULT 0,
    diff_revenue REAL DEFAULT 0,
    est_dsa_payout REAL DEFAULT 0,
    actual_dsa_payout REAL DEFAULT 0,
    diff_dsa_payout REAL DEFAULT 0,
    short_revenue REAL DEFAULT 0,
    tds_pct REAL DEFAULT 5.0,
    tds_amount REAL DEFAULT 0,
    retention_amount REAL NOT NULL DEFAULT 0,
    recovery_from_dsa REAL DEFAULT 0,
    dn_raised TEXT DEFAULT '',
    case_status TEXT DEFAULT '',
    remarks TEXT DEFAULT '',
    is_locked INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_recovery_month_type ON recovery_cases(report_month, recovery_type);
CREATE INDEX IF NOT EXISTS idx_recovery_owner ON recovery_cases(owner_user_id);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_month TEXT NOT NULL DEFAULT '2026-10',
    owner_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    category TEXT NOT NULL CHECK(category IN ('RENT','OFFICE','TRAVELLING','RENTAL_ADVANCE','OTHER')),
    location TEXT DEFAULT '',
    party_or_owner TEXT DEFAULT '',
    manager_name TEXT DEFAULT '',
    description TEXT DEFAULT '',
    amount REAL NOT NULL DEFAULT 0,
    is_locked INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_expenses_month ON expenses(report_month);
CREATE INDEX IF NOT EXISTS idx_expenses_owner ON expenses(owner_user_id);

CREATE TABLE IF NOT EXISTS old_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_month TEXT NOT NULL DEFAULT '2026-10',
    from_month TEXT DEFAULT '',
    owner_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    manager_name TEXT DEFAULT '',
    amount REAL NOT NULL DEFAULT 0,
    remarks TEXT DEFAULT '',
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT '',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_old_adj_month ON old_adjustments(report_month);
CREATE INDEX IF NOT EXISTS idx_old_adj_owner ON old_adjustments(owner_user_id);

CREATE TABLE IF NOT EXISTS salary_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_month TEXT NOT NULL DEFAULT '2026-10',
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    team_tag TEXT DEFAULT '',
    emp_code TEXT DEFAULT '',
    employee_name TEXT NOT NULL,
    designation TEXT DEFAULT '',
    location TEXT DEFAULT '',
    state TEXT DEFAULT '',
    bank_name TEXT DEFAULT '',
    pan_no TEXT DEFAULT '',
    master_ctc_pa REAL DEFAULT 0,
    gross_pm REAL DEFAULT 0,
    total_earnings REAL DEFAULT 0,
    total_deductions REAL DEFAULT 0,
    net_salary REAL DEFAULT 0,
    actual_ctc_pm REAL NOT NULL DEFAULT 0,
    justification_multiple REAL NOT NULL DEFAULT 0,
    salary_justification_amount REAL NOT NULL DEFAULT 0,
    salary_justification_month TEXT DEFAULT '',
    justification_approval_status TEXT NOT NULL DEFAULT 'APPROVED' CHECK(justification_approval_status IN ('APPROVED','PENDING','REJECTED')),
    justification_approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    justification_approved_by_name TEXT DEFAULT '',
    justification_remarks TEXT DEFAULT '',
    total_incentive REAL DEFAULT 0,
    net_incentive REAL DEFAULT 0,
    incentive_pool REAL NOT NULL DEFAULT 0,
    incentive_manager_pct REAL NOT NULL DEFAULT 0,
    incentive_company_pct REAL NOT NULL DEFAULT 0,
    incentive_manager_amt REAL NOT NULL DEFAULT 0,
    incentive_company_amt REAL NOT NULL DEFAULT 0,
    paid_days REAL DEFAULT 30,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_name TEXT DEFAULT 'Admin',
    updated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_salary_month ON salary_records(report_month);
CREATE INDEX IF NOT EXISTS idx_salary_user ON salary_records(user_id);

CREATE TABLE IF NOT EXISTS pnl_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    changed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    changed_by_name TEXT DEFAULT '',
    changed_by_role TEXT DEFAULT '',
    old_data TEXT DEFAULT '',
    new_data TEXT DEFAULT '',
    reason TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


def migrate_db(conn):
    """Non-destructive in-place schema migration so client data stays 100% intact across updates."""
    def ensure_col(table, col, col_def):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_def}")

    ensure_col("users", "created_by_name", "TEXT DEFAULT 'System'")
    ensure_col("users", "updated_by", "INTEGER")
    ensure_col("users", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("users", "updated_at", "TEXT DEFAULT ''")

    ensure_col("banks", "created_by_name", "TEXT DEFAULT 'Admin'")
    ensure_col("banks", "updated_by", "INTEGER")
    ensure_col("banks", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("banks", "updated_at", "TEXT DEFAULT ''")

    ensure_col("dsas", "created_by_name", "TEXT DEFAULT 'Admin'")
    ensure_col("dsas", "updated_by", "INTEGER")
    ensure_col("dsas", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("dsas", "updated_at", "TEXT DEFAULT ''")

    ensure_col("pnl_cases", "utr_number", "TEXT DEFAULT ''")
    ensure_col("pnl_cases", "payment_date", "TEXT DEFAULT ''")
    ensure_col("pnl_cases", "paid_amount", "REAL NOT NULL DEFAULT 0")
    ensure_col("pnl_cases", "payment_updated_by", "TEXT DEFAULT ''")
    ensure_col("pnl_cases", "payment_updated_at", "TEXT DEFAULT ''")
    ensure_col("pnl_cases", "created_by_name", "TEXT DEFAULT ''")
    ensure_col("pnl_cases", "updated_by", "INTEGER")
    ensure_col("pnl_cases", "updated_by_name", "TEXT DEFAULT ''")

    ensure_col("recovery_cases", "short_revenue", "REAL DEFAULT 0")
    ensure_col("recovery_cases", "dn_raised", "TEXT DEFAULT ''")
    ensure_col("recovery_cases", "created_by_name", "TEXT DEFAULT ''")
    ensure_col("recovery_cases", "updated_by", "INTEGER")
    ensure_col("recovery_cases", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("recovery_cases", "updated_at", "TEXT DEFAULT ''")

    ensure_col("expenses", "created_by_name", "TEXT DEFAULT ''")
    ensure_col("expenses", "updated_by", "INTEGER")
    ensure_col("expenses", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("expenses", "updated_at", "TEXT DEFAULT ''")

    ensure_col("salary_records", "justification_multiple", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "salary_justification_amount", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "salary_justification_month", "TEXT DEFAULT ''")
    ensure_col("salary_records", "justification_approval_status", "TEXT NOT NULL DEFAULT 'APPROVED'")
    ensure_col("salary_records", "justification_approved_by", "INTEGER")
    ensure_col("salary_records", "justification_approved_by_name", "TEXT DEFAULT ''")
    ensure_col("salary_records", "justification_remarks", "TEXT DEFAULT ''")
    ensure_col("salary_records", "incentive_pool", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "incentive_manager_pct", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "incentive_company_pct", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "incentive_manager_amt", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "incentive_company_amt", "REAL NOT NULL DEFAULT 0")
    ensure_col("salary_records", "created_by", "INTEGER")
    ensure_col("salary_records", "created_by_name", "TEXT DEFAULT 'Admin'")
    ensure_col("salary_records", "updated_by", "INTEGER")
    ensure_col("salary_records", "updated_by_name", "TEXT DEFAULT ''")
    ensure_col("salary_records", "updated_at", "TEXT DEFAULT ''")

    # Remove deprecated ADJUSTMENT / CLASH rows cleanly if migrating from older DB
    conn.execute("DELETE FROM recovery_cases WHERE recovery_type NOT IN ('SDSR','PBS','NF')")


def init_db(conn=None):
    own = conn is None
    if own:
        conn = get_standalone_db()
    conn.executescript(SCHEMA_SQL)
    migrate_db(conn)
    defaults = [
        ("schema_version", "2.3"),
        ("company_profit_pct", "10.0"),
        ("manager_payout_pct", "90.0"),
        ("tds_retention_pct", "5.0"),
        ("include_salary_incentive", "0"),
    ]
    for k, v in defaults:
        conn.execute("INSERT OR IGNORE INTO pnl_settings (key, value) VALUES (?, ?)", (k, v))
    conn.commit()
    if own:
        conn.close()


def log_audit(conn, table_name, record_id, action, user, old_data=None, new_data=None, reason=""):
    conn.execute(
        """
        INSERT INTO audit_logs (table_name, record_id, action, changed_by, changed_by_name, changed_by_role, old_data, new_data, reason, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            table_name,
            record_id,
            action,
            user["id"] if user else None,
            user["full_name"] if user else "System",
            user["role"] if user else "SYSTEM",
            json.dumps(old_data, default=str) if old_data is not None else "",
            json.dumps(new_data, default=str) if new_data is not None else "",
            reason or "",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ),
    )
