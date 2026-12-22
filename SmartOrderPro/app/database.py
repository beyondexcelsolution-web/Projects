import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

from app.trial_manager import get_data_dir, get_bundle_dir

BASE_DIR = get_data_dir()
BUNDLE_DIR = get_bundle_dir()
DB_PATH = os.path.join(BASE_DIR, "smart_order_decider.db")
DEFAULT_EXCEL_PATH = os.path.join(BUNDLE_DIR, "ORDERS SHEET.xlsx")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_transaction():
    """Atomic IMMEDIATE transaction for strict inventory locking."""
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        try:
            conn.execute("ROLLBACK;")
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS departments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dept_code TEXT NOT NULL UNIQUE,
                dept_name TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                head_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS parties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                party_code TEXT NOT NULL UNIQUE,
                actual_name TEXT NOT NULL DEFAULT '',
                contact TEXT NOT NULL DEFAULT '',
                city TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS skus (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT NOT NULL,
                dept TEXT NOT NULL,
                packing INTEGER NOT NULL DEFAULT 1,
                stock_on_hand INTEGER NOT NULL DEFAULT 0,
                last_opening_balance INTEGER NOT NULL DEFAULT 0,
                last_opening_date TEXT NOT NULL DEFAULT '',
                min_alert_qty INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                UNIQUE(item_name, dept, packing)
            );

            CREATE TABLE IF NOT EXISTS inventory_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku_id INTEGER NOT NULL,
                log_date TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                qty_change INTEGER NOT NULL,
                previous_stock INTEGER NOT NULL,
                resulting_stock INTEGER NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                FOREIGN KEY (sku_id) REFERENCES skus(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_no TEXT NOT NULL DEFAULT '',
                order_date TEXT NOT NULL,
                party_id INTEGER NOT NULL,
                sku_id INTEGER NOT NULL,
                ordered_qty INTEGER NOT NULL DEFAULT 0,
                assigned_qty INTEGER NOT NULL DEFAULT 0,
                dispatched_qty INTEGER NOT NULL DEFAULT 0,
                priority TEXT NOT NULL DEFAULT 'Normal',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (party_id) REFERENCES parties(id) ON DELETE CASCADE,
                FOREIGN KEY (sku_id) REFERENCES skus(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS dispatches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                challan_no TEXT NOT NULL UNIQUE,
                dispatch_date TEXT NOT NULL,
                party_id INTEGER NOT NULL,
                vehicle_no TEXT NOT NULL DEFAULT '',
                driver_name TEXT NOT NULL DEFAULT '',
                driver_phone TEXT NOT NULL DEFAULT '',
                transporter TEXT NOT NULL DEFAULT '',
                lr_no TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Dispatched',
                remarks TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (party_id) REFERENCES parties(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS dispatch_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dispatch_id INTEGER NOT NULL,
                order_id INTEGER,
                sku_id INTEGER NOT NULL,
                qty INTEGER NOT NULL,
                FOREIGN KEY (dispatch_id) REFERENCES dispatches(id) ON DELETE CASCADE,
                FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE SET NULL,
                FOREIGN KEY (sku_id) REFERENCES skus(id) ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_orders_party ON orders(party_id);
            CREATE INDEX IF NOT EXISTS idx_orders_sku ON orders(sku_id);
            CREATE INDEX IF NOT EXISTS idx_inv_logs_sku ON inventory_logs(sku_id);
            CREATE INDEX IF NOT EXISTS idx_dispatch_items_dispatch ON dispatch_items(dispatch_id);
            """
        )
        defaults = {
            "smart_decider_enabled": "1",
            "smart_decider_strategy": "max_parties",
            "privacy_mask_enabled": "1",
            "company_name": "Smart Order & Dispatch Hub",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, v),
            )
        default_depts = [
            ("AMPACK", "Ampack Paper Cups", "Paper cups 130ML-300ML (ITC & Spectra)"),
            ("AVENZO", "Avenzo Plates & Doona", "Diamond/Paper plates, Silver & Doona"),
            ("RIGID", "Rigid Cutlery", "Spoons & Forks (Dessert, Fun Time, Select)"),
        ]
        ts = now_str()
        for dc, dn, desc in default_depts:
            conn.execute(
                "INSERT OR IGNORE INTO departments (dept_code, dept_name, description, head_name, created_at) VALUES (?, ?, ?, '', ?)",
                (dc, dn, desc, ts),
            )
        # Ensure any existing SKU depts are registered in departments
        conn.execute(
            """
            INSERT OR IGNORE INTO departments (dept_code, dept_name, description, head_name, created_at)
            SELECT DISTINCT dept, dept, 'Auto-synced department', '', ? FROM skus WHERE dept IS NOT NULL AND dept != ''
            """,
            (ts,),
        )
    finally:
        conn.close()


def get_sku_stock_snapshot(conn: sqlite3.Connection, sku_id: int) -> dict:
    row = conn.execute(
        """
        SELECT s.id, s.item_name, s.dept, s.packing, s.stock_on_hand,
               s.last_opening_balance, s.last_opening_date, s.min_alert_qty,
               COALESCE(SUM(o.assigned_qty), 0) AS total_assigned,
               COALESCE(SUM(o.dispatched_qty), 0) AS total_dispatched,
               COALESCE(SUM(o.ordered_qty), 0) AS total_ordered
        FROM skus s
        LEFT JOIN orders o ON o.sku_id = s.id
        WHERE s.id = ?
        GROUP BY s.id
        """,
        (sku_id,),
    ).fetchone()
    if not row:
        return {}
    d = dict(row)
    d["available_stock"] = max(0, d["stock_on_hand"] - d["total_assigned"])
    d["total_pending"] = max(0, d["total_ordered"] - d["total_assigned"] - d["total_dispatched"])
    return d


def apply_opening_stock_entry(
    conn: sqlite3.Connection,
    sku_id: int,
    mode: str,
    qty: int,
    log_date: str,
    note: str = "",
    ts: Optional[str] = None,
) -> bool:
    """Apply a single opening-balance add/set update and record its inventory log."""
    snap = get_sku_stock_snapshot(conn, sku_id)
    if not snap:
        raise LookupError(f"SKU ID {sku_id} not found.")
    if qty < 0:
        raise ValueError(f"Quantity cannot be negative for {snap['item_name']}.")

    prev = int(snap["stock_on_hand"])
    assigned = int(snap["total_assigned"])
    stamp = ts or now_str()

    if mode == "add":
        if qty == 0:
            return False
        new_stock = prev + qty
        e_type = "OPENING_ADD"
        q_change = qty
    else:
        if qty < assigned:
            raise ValueError(
                f"Cannot set {snap['item_name']} (Pack {snap['packing']}) to {qty} boxes "
                f"because {assigned} boxes are already assigned to orders!"
            )
        new_stock = qty
        e_type = "OPENING_SET"
        q_change = new_stock - prev

    conn.execute(
        """
        UPDATE skus
        SET stock_on_hand = ?, last_opening_balance = ?, last_opening_date = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_stock, new_stock, log_date, stamp, sku_id),
    )
    conn.execute(
        """
        INSERT INTO inventory_logs (sku_id, log_date, entry_type, qty_change, previous_stock, resulting_stock, note, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sku_id,
            log_date,
            e_type,
            q_change,
            prev,
            new_stock,
            note.strip() or ("Daily stock added" if mode == "add" else "Daily opening stock set"),
            stamp,
        ),
    )
    return True
