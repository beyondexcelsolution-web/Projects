import os
import sqlite3
import shutil
import zipfile
import io
from datetime import date, datetime, timedelta
from utils import today_str, now_str, rows_to_csv_bytes

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
DB_PATH = os.path.join(DATA_DIR, "medflow.db")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

DEFAULT_SETTINGS = {
    "company_name": "Medical Wholesaler Management",
    "company_tagline": "Wholesale Pharmaceutical & Surgical Stockist",
    "dl_no": "MH-PUN-20B-482910 / 21B-482911",
    "gstin": "27AABCA4521K1Z5",
    "bcda_no": "MRD-4281",
    "jurisdiction": "LOCAL",
    "phone": "+91 98201 44510",
    "email": "billing@medicalwholesaler.in",
    "address": "Shop No. 12-14, Pharma Market Complex, Station Road, Pune - 411001, Maharashtra",
    "bank_name": "HDFC Bank - Station Road Branch",
    "account_no": "50200048912034",
    "ifsc_code": "HDFC0001245",
    "upi_id": "medicalwholesale@hdfcbank",
    "invoice_prefix": "INV",
    "receipt_prefix": "RCP",
    "purchase_prefix": "PUR",
    "expiry_alert_days": "90",
    "demo_days": "3",
    "license_status": "DEMO",
    "local_sync_folder": "",
    "gmail_backup_email": "",
    "last_auto_sync": "",
    "remote_lock": "0",
    "remote_lock_reason": "",
    "terms": (
        "1. Goods once sold will not be taken back or exchanged after 7 days.\n"
        "2. Check batch number, expiry date & quantity at the time of delivery.\n"
        "3. Interest @ 18% p.a. will be charged on bills overdue beyond credit period.\n"
        "4. All disputes are subject to local jurisdiction only."
    ),
}

LICENSE_ACTIVATION_KEY = "MWM-PRO-2026"


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(seed_demo: bool = True):
    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_name TEXT NOT NULL,
            owner_name TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            alt_phone TEXT DEFAULT '',
            email TEXT DEFAULT '',
            city TEXT DEFAULT '',
            address TEXT DEFAULT '',
            dl_no TEXT DEFAULT '',
            gstin TEXT DEFAULT '',
            credit_limit REAL DEFAULT 50000,
            opening_balance REAL DEFAULT 0,
            notes TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            contact_person TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            email TEXT DEFAULT '',
            address TEXT DEFAULT '',
            dl_no TEXT DEFAULT '',
            gstin TEXT DEFAULT '',
            opening_balance REAL DEFAULT 0,
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            generic_name TEXT DEFAULT '',
            company TEXT DEFAULT '',
            category TEXT DEFAULT 'Tablet',
            pack_size TEXT DEFAULT '10x10 Tab',
            hsn_code TEXT DEFAULT '30049099',
            gst_rate REAL DEFAULT 12,
            min_stock INTEGER DEFAULT 20,
            default_mrp REAL DEFAULT 0,
            default_purchase_rate REAL DEFAULT 0,
            default_sale_rate REAL DEFAULT 0,
            rack_location TEXT DEFAULT '',
            is_active INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS batches (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            batch_no TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            mrp REAL DEFAULT 0,
            purchase_rate REAL DEFAULT 0,
            sale_rate REAL DEFAULT 0,
            quantity INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            UNIQUE(product_id, batch_no),
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_no TEXT NOT NULL UNIQUE,
            sale_date TEXT NOT NULL,
            sale_time TEXT DEFAULT '',
            customer_id INTEGER NOT NULL,
            subtotal REAL DEFAULT 0,
            discount_total REAL DEFAULT 0,
            tax_total REAL DEFAULT 0,
            tax_type TEXT DEFAULT 'CGST_SGST',
            round_off REAL DEFAULT 0,
            credit_note REAL DEFAULT 0,
            grand_total REAL DEFAULT 0,
            paid_amount REAL DEFAULT 0,
            due_amount REAL DEFAULT 0,
            payment_status TEXT DEFAULT 'UNPAID',
            payment_mode TEXT DEFAULT 'Credit',
            due_date TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE IF NOT EXISTS sale_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            batch_id INTEGER,
            product_name TEXT NOT NULL,
            mfg TEXT DEFAULT '',
            batch_no TEXT DEFAULT '',
            expiry_date TEXT DEFAULT '',
            hsn_code TEXT DEFAULT '',
            pack_size TEXT DEFAULT '',
            mrp REAL DEFAULT 0,
            qty REAL NOT NULL,
            free_qty REAL DEFAULT 0,
            rate REAL NOT NULL,
            discount_pct REAL DEFAULT 0,
            gross_amount REAL DEFAULT 0,
            taxable_amount REAL DEFAULT 0,
            gst_rate REAL DEFAULT 0,
            gst_amount REAL DEFAULT 0,
            line_total REAL DEFAULT 0,
            purchase_rate REAL DEFAULT 0,
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_no TEXT NOT NULL UNIQUE,
            supplier_invoice_no TEXT DEFAULT '',
            purchase_date TEXT NOT NULL,
            supplier_id INTEGER NOT NULL,
            subtotal REAL DEFAULT 0,
            tax_total REAL DEFAULT 0,
            grand_total REAL DEFAULT 0,
            paid_amount REAL DEFAULT 0,
            payment_status TEXT DEFAULT 'PAID',
            payment_mode TEXT DEFAULT 'Bank Transfer',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (supplier_id) REFERENCES suppliers(id)
        );

        CREATE TABLE IF NOT EXISTS purchase_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            purchase_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            batch_id INTEGER,
            product_name TEXT NOT NULL,
            batch_no TEXT NOT NULL,
            expiry_date TEXT NOT NULL,
            qty INTEGER NOT NULL,
            free_qty INTEGER DEFAULT 0,
            purchase_rate REAL NOT NULL,
            mrp REAL DEFAULT 0,
            sale_rate REAL DEFAULT 0,
            gst_rate REAL DEFAULT 0,
            gst_amount REAL DEFAULT 0,
            line_total REAL DEFAULT 0,
            FOREIGN KEY (purchase_id) REFERENCES purchases(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS customer_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_no TEXT NOT NULL UNIQUE,
            customer_id INTEGER NOT NULL,
            sale_id INTEGER,
            payment_date TEXT NOT NULL,
            amount REAL NOT NULL,
            payment_mode TEXT DEFAULT 'Cash',
            reference_no TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id),
            FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS stock_movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            movement_date TEXT NOT NULL,
            product_id INTEGER NOT NULL,
            batch_id INTEGER,
            batch_no TEXT DEFAULT '',
            movement_type TEXT NOT NULL,
            reason TEXT NOT NULL,
            qty INTEGER NOT NULL,
            reference_no TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE INDEX IF NOT EXISTS idx_batches_product ON batches(product_id);
        CREATE INDEX IF NOT EXISTS idx_batches_expiry ON batches(expiry_date);
        CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales(customer_id);
        CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(sale_date);
        CREATE INDEX IF NOT EXISTS idx_payments_customer ON customer_payments(customer_id);
        CREATE INDEX IF NOT EXISTS idx_payments_date ON customer_payments(payment_date);
        CREATE INDEX IF NOT EXISTS idx_movements_date ON stock_movements(movement_date);
        """
    )

    for k, v in DEFAULT_SETTINGS.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('demo_start_date', ?)", (today_str(),))

    # One-time 3-day evaluation extension on upgrade without touching any existing client business data
    trial_granted = cur.execute("SELECT value FROM settings WHERE key = 'trial_reset_v109'").fetchone()
    lic_row = cur.execute("SELECT value FROM settings WHERE key = 'license_status'").fetchone()
    if not trial_granted:
        cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('trial_reset_v109', '1')")
        if not (lic_row and lic_row[0] == "ACTIVATED"):
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('demo_start_date', ?)", (today_str(),))
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('demo_days', '3')")
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('license_status', 'DEMO')")

    # Safe schema migrations for existing SQLite databases
    sale_cols = {r[1] for r in cur.execute("PRAGMA table_info(sales)").fetchall()}
    for col, ddl in [
        ("sale_time", "TEXT DEFAULT ''"),
        ("tax_type", "TEXT DEFAULT 'CGST_SGST'"),
        ("credit_note", "REAL DEFAULT 0"),
    ]:
        if col not in sale_cols:
            cur.execute(f"ALTER TABLE sales ADD COLUMN {col} {ddl}")

    si_cols = {r[1] for r in cur.execute("PRAGMA table_info(sale_items)").fetchall()}
    for col, ddl in [
        ("mfg", "TEXT DEFAULT ''"),
        ("gross_amount", "REAL DEFAULT 0"),
    ]:
        if col not in si_cols:
            cur.execute(f"ALTER TABLE sale_items ADD COLUMN {col} {ddl}")

    pur_cols = {r[1] for r in cur.execute("PRAGMA table_info(purchases)").fetchall()}
    for col, ddl in [
        ("discount_total", "REAL DEFAULT 0"),
        ("bill_discount", "REAL DEFAULT 0"),
        ("tax_type", "TEXT DEFAULT 'CGST_SGST'"),
    ]:
        if col not in pur_cols:
            cur.execute(f"ALTER TABLE purchases ADD COLUMN {col} {ddl}")

    pi_cols = {r[1] for r in cur.execute("PRAGMA table_info(purchase_items)").fetchall()}
    for col, ddl in [
        ("discount_pct", "REAL DEFAULT 0"),
        ("pack_size", "TEXT DEFAULT ''"),
    ]:
        if col not in pi_cols:
            cur.execute(f"ALTER TABLE purchase_items ADD COLUMN {col} {ddl}")

    # Backfill mfg / gross_amount for existing rows
    cur.execute(
        """
        UPDATE sale_items
        SET mfg = COALESCE((SELECT p.company FROM products p WHERE p.id = sale_items.product_id), '')
        WHERE mfg = '' OR mfg IS NULL
        """
    )
    cur.execute(
        """
        UPDATE sale_items
        SET gross_amount = ROUND(qty * rate, 2)
        WHERE gross_amount = 0 OR gross_amount IS NULL
        """
    )

    conn.commit()

    # Check if empty and seed sample data
    if seed_demo:
        existing_customers = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        existing_products = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if existing_customers == 0 and existing_products == 0:
            seed_demo_data(conn)

    conn.close()


def get_settings(conn=None) -> dict:
    close_after = False
    if conn is None:
        conn = get_db()
        close_after = True
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = dict(DEFAULT_SETTINGS)
    for r in rows:
        data[r["key"]] = r["value"]
    if not data.get("demo_start_date"):
        data["demo_start_date"] = today_str()
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('demo_start_date', ?)", (data["demo_start_date"],))
        conn.commit()
    if close_after:
        conn.close()
    return data


def get_demo_status(conn=None) -> dict:
    s = get_settings(conn)
    is_activated = s.get("license_status") == "ACTIVATED"
    total_days = int(s.get("demo_days") or 3)
    start_str = s.get("demo_start_date") or today_str()
    try:
        start_dt = datetime.strptime(start_str[:10], "%Y-%m-%d").date()
    except Exception:
        start_dt = date.today()
    expiry_dt = start_dt + timedelta(days=total_days)
    elapsed = (date.today() - start_dt).days
    days_left = max(0, total_days - elapsed)
    expired = (not is_activated) and (date.today() >= expiry_dt)
    return {
        "is_activated": is_activated,
        "start_date": start_dt.strftime("%Y-%m-%d"),
        "expiry_date": expiry_dt.strftime("%Y-%m-%d"),
        "total_days": total_days,
        "days_left": days_left,
        "expired": expired,
    }


def next_sequence_code(conn: sqlite3.Connection, table: str, col: str, prefix: str) -> str:
    year = date.today().strftime("%y%m")
    like_pat = f"{prefix}-{year}-%"
    row = conn.execute(
        f"SELECT {col} FROM {table} WHERE {col} LIKE ? ORDER BY id DESC LIMIT 1",
        (like_pat,),
    ).fetchone()
    seq = 1
    if row and row[0]:
        try:
            seq = int(row[0].split("-")[-1]) + 1
        except Exception:
            seq = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] + 1
    return f"{prefix}-{year}-{seq:04d}"


def get_customer_financials(conn: sqlite3.Connection, customer_id: int) -> dict:
    cust = conn.execute("SELECT opening_balance, credit_limit FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if not cust:
        return {"opening_balance": 0.0, "total_sales": 0.0, "total_billed": 0.0, "total_paid": 0.0, "pending": 0.0, "credit_limit": 0.0}
    opening = float(cust["opening_balance"] or 0)
    total_sales = float(
        conn.execute("SELECT COALESCE(SUM(grand_total), 0) FROM sales WHERE customer_id = ?", (customer_id,)).fetchone()[0]
    )
    total_paid = float(
        conn.execute("SELECT COALESCE(SUM(amount), 0) FROM customer_payments WHERE customer_id = ?", (customer_id,)).fetchone()[0]
    )
    total_billed = round(opening + total_sales, 2)
    pending = round(total_billed - total_paid, 2)
    return {
        "opening_balance": round(opening, 2),
        "total_sales": round(total_sales, 2),
        "total_billed": total_billed,
        "total_paid": round(total_paid, 2),
        "pending": pending,
        "credit_limit": float(cust["credit_limit"] or 0),
    }


def apply_payment_to_invoices(conn: sqlite3.Connection, customer_id: int, amount: float, sale_id=None):
    """Update paid_amount / due_amount / payment_status on sales when a customer pays."""
    remaining = round(float(amount), 2)
    if remaining <= 0:
        return

    if sale_id:
        sale = conn.execute(
            "SELECT id, grand_total, paid_amount, due_amount FROM sales WHERE id = ? AND customer_id = ?",
            (sale_id, customer_id),
        ).fetchone()
        if sale and float(sale["due_amount"]) > 0:
            apply_amt = min(remaining, float(sale["due_amount"]))
            new_paid = round(float(sale["paid_amount"]) + apply_amt, 2)
            new_due = round(max(0.0, float(sale["grand_total"]) - new_paid), 2)
            status = "PAID" if new_due <= 0.01 else ("PARTIAL" if new_paid > 0 else "UNPAID")
            conn.execute(
                "UPDATE sales SET paid_amount = ?, due_amount = ?, payment_status = ? WHERE id = ?",
                (new_paid, new_due, status, sale["id"]),
            )
            remaining = round(remaining - apply_amt, 2)

    # Apply any remaining amount FIFO to oldest unpaid/partial invoices
    if remaining > 0:
        open_sales = conn.execute(
            """
            SELECT id, grand_total, paid_amount, due_amount
            FROM sales
            WHERE customer_id = ? AND due_amount > 0.01
            ORDER BY sale_date ASC, id ASC
            """,
            (customer_id,),
        ).fetchall()
        for sale in open_sales:
            if remaining <= 0.01:
                break
            apply_amt = min(remaining, float(sale["due_amount"]))
            new_paid = round(float(sale["paid_amount"]) + apply_amt, 2)
            new_due = round(max(0.0, float(sale["grand_total"]) - new_paid), 2)
            status = "PAID" if new_due <= 0.01 else ("PARTIAL" if new_paid > 0 else "UNPAID")
            conn.execute(
                "UPDATE sales SET paid_amount = ?, due_amount = ?, payment_status = ? WHERE id = ?",
                (new_paid, new_due, status, sale["id"]),
            )
            remaining = round(remaining - apply_amt, 2)


def recompute_customer_invoice_statuses(conn: sqlite3.Connection, customer_id: int):
    """Recalculate paid_amount & due_amount across a customer's sales cleanly after a payment deletion."""
    opening = float(
        conn.execute("SELECT opening_balance FROM customers WHERE id = ?", (customer_id,)).fetchone()["opening_balance"] or 0
    )
    total_paid = float(
        conn.execute("SELECT COALESCE(SUM(amount), 0) FROM customer_payments WHERE customer_id = ?", (customer_id,)).fetchone()[0]
    )
    # First cover opening balance, then apply remaining to invoices FIFO
    remaining = max(0.0, round(total_paid - opening, 2))
    sales = conn.execute(
        "SELECT id, grand_total FROM sales WHERE customer_id = ? ORDER BY sale_date ASC, id ASC",
        (customer_id,),
    ).fetchall()
    for s in sales:
        gt = round(float(s["grand_total"]), 2)
        paid = min(remaining, gt)
        due = round(max(0.0, gt - paid), 2)
        status = "PAID" if due <= 0.01 else ("PARTIAL" if paid > 0.01 else "UNPAID")
        conn.execute(
            "UPDATE sales SET paid_amount = ?, due_amount = ?, payment_status = ? WHERE id = ?",
            (round(paid, 2), due, status, s["id"]),
        )
        remaining = round(max(0.0, remaining - paid), 2)


def create_sqlite_backup(label: str = "manual") -> str:
    """Create a guaranteed consistent SQLite backup using SQLite Online Backup API."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("-", "_")) or "manual"
    filename = f"medflow_backup_{ts}_{safe_label}.db"
    dest_path = os.path.join(BACKUP_DIR, filename)

    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest_path)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return dest_path


def detect_google_drive_desktop_folder() -> str:
    """Return local Google Drive for Desktop synced folder if present on Windows."""
    home = os.path.expanduser("~")
    candidates = [
        r"G:\My Drive",
        r"H:\My Drive",
        os.path.join(home, "My Drive"),
        os.path.join(home, "Google Drive", "My Drive"),
        os.path.join(home, "Google Drive"),
    ]
    for base in candidates:
        if os.path.isdir(base):
            target = os.path.join(base, "MedicalWholesalerBackups")
            try:
                os.makedirs(target, exist_ok=True)
                return target
            except Exception:
                pass
    return ""


def sync_backup_to_local_folder(tag: str = "auto") -> tuple[bool, str]:
    """Copy a live SQLite backup into the user's configured auto-sync folder."""
    if not os.path.exists(DB_PATH):
        return False, "Database file not found yet."
    conn = get_db()
    try:
        settings = get_settings(conn)
        folder = (settings.get("local_sync_folder") or "").strip()
    finally:
        conn.close()

    if not folder:
        return False, "No local auto-sync folder configured."
    try:
        os.makedirs(folder, exist_ok=True)
        day_name = f"MedFlow_Daily_{date.today().strftime('%Y-%m-%d')}.db"
        latest_name = "MedFlow_Latest_Backup.db"
        for fname in (day_name, latest_name):
            dst_path = os.path.join(folder, fname)
            src = sqlite3.connect(DB_PATH)
            dst = sqlite3.connect(dst_path)
            try:
                with dst:
                    src.backup(dst)
            finally:
                dst.close()
                src.close()

        conn2 = get_db()
        try:
            conn2.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('last_auto_sync', ?)",
                (f"{now_str()} ({tag})",),
            )
            conn2.commit()
        finally:
            conn2.close()
        return True, os.path.join(folder, latest_name)
    except Exception as e:
        return False, str(e)


def list_backups() -> list:
    os.makedirs(BACKUP_DIR, exist_ok=True)
    items = []
    for fname in os.listdir(BACKUP_DIR):
        if fname.endswith(".db"):
            fpath = os.path.join(BACKUP_DIR, fname)
            st = os.stat(fpath)
            items.append(
                {
                    "filename": fname,
                    "size_kb": round(st.st_size / 1024, 1),
                    "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%d %b %Y, %I:%M %p"),
                    "mtime": st.st_mtime,
                }
            )
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items


def restore_sqlite_backup(source_db_path: str):
    """Validate and restore an uploaded or local SQLite backup safely."""
    # Validate integrity first
    test_conn = sqlite3.connect(source_db_path)
    try:
        check = test_conn.execute("PRAGMA integrity_check;").fetchone()[0]
        if check != "ok":
            raise ValueError(f"Backup file failed integrity check: {check}")
        tables = {r[0] for r in test_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        required = {"customers", "products", "batches", "sales", "customer_payments"}
        if not required.issubset(tables):
            raise ValueError("Selected file is not a valid MedFlow Wholesale database backup.")
    finally:
        test_conn.close()

    # Take an automatic pre-restore safety snapshot
    if os.path.exists(DB_PATH):
        create_sqlite_backup("pre_restore_auto")

    src = sqlite3.connect(source_db_path)
    dst = sqlite3.connect(DB_PATH)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()


def build_full_export_zip() -> bytes:
    """Create an in-memory ZIP containing the live SQLite DB + CSV exports of every table."""
    buf = io.BytesIO()
    conn = get_db()
    tmp_db = create_sqlite_backup("zip_temp")
    try:
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_db, arcname="medflow_database.db")

            export_tables = [
                "customers",
                "suppliers",
                "products",
                "batches",
                "sales",
                "sale_items",
                "purchases",
                "purchase_items",
                "customer_payments",
                "stock_movements",
                "settings",
            ]
            for tbl in export_tables:
                cur = conn.execute(f"SELECT * FROM {tbl}")
                cols = [d[0] for d in cur.description]
                rows = [list(r) for r in cur.fetchall()]
                zf.writestr(f"csv/{tbl}.csv", rows_to_csv_bytes(cols, rows))
    finally:
        conn.close()
        if os.path.exists(tmp_db):
            os.remove(tmp_db)
    return buf.getvalue()


def reset_database_clean():
    """Backup current DB and wipe all transactional/master records while preserving company settings."""
    create_sqlite_backup("before_reset")
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        DELETE FROM sale_items;
        DELETE FROM customer_payments;
        DELETE FROM sales;
        DELETE FROM purchase_items;
        DELETE FROM purchases;
        DELETE FROM stock_movements;
        DELETE FROM batches;
        DELETE FROM products;
        DELETE FROM customers;
        DELETE FROM suppliers;
        DELETE FROM sqlite_sequence;
        """
    )
    conn.commit()
    conn.close()


def seed_demo_data(conn: sqlite3.Connection):
    """Populate realistic Indian Medical Wholesaler demo data for immediate exploration."""
    cur = conn.cursor()
    today = date.today()

    def d_ago(days: int) -> str:
        return (today - timedelta(days=days)).strftime("%Y-%m-%d")

    def exp_in(months: int) -> str:
        y = today.year + (today.month - 1 + months) // 12
        m = (today.month - 1 + months) % 12 + 1
        return f"{y:04d}-{m:02d}"

    now = now_str()

    # 1. Retail Medical Shops (Customers)
    customers = [
        ("Shree Ganesh Medical & General Store", "Rajesh Kulkarni", "9822011223", "9822011224", "ganeshmed@gmail.com", "Pune - Kothrud", "Shop 4, Paud Road, Kothrud, Pune", "MH-PUN-20-112031", "27ABCFG1234D1Z2", 100000, 4500, "Regular weekly bulk buyer"),
        ("LifeCare Retail Pharmacy", "Snehal Deshmukh", "9850122334", "", "lifecare.rx@gmail.com", "Pune - Baner", "Ground Floor, Orchid Plaza, Baner Road", "MH-PUN-20-114592", "27BBCLF5678E1Z8", 150000, 0, "Pays mostly via UPI / NEFT within 15 days"),
        ("City Medicos & Surgicals", "Imran Shaikh", "9765433221", "", "citymedicos@yahoo.com", "Pune - Camp", "18 MG Road, Near Bata Chowk, Camp", "MH-PUN-20-108844", "27CCDCM9012F1Z4", 80000, 12000, "15-day credit cycle"),
        ("Aayushman Chemist & Druggist", "Vikram Patil", "9890455667", "", "aayushman.chem@gmail.com", "Pimpri-Chinchwad", "Sector 24, Nigdi Pradhikaran, PCMC", "MH-PCMC-20-209112", "27DDDAC3456G1Z1", 120000, 0, "High volume chronic medicine retail shop"),
        ("New Bharat Medical Hall", "Suresh Agarwal", "9823344556", "", "", "Pune - Swargate", "Opposite ST Stand, Swargate", "MH-PUN-20-102341", "27EEENB7890H1Z9", 60000, 8200, "Prefers cheque settlement on Fridays"),
        ("HealthPlus 24x7 Pharmacy", "Dr. Meera Joshi", "9921088776", "", "healthplus24x7@gmail.com", "Pune - Viman Nagar", "Datta Mandir Chowk, Viman Nagar", "MH-PUN-20-119044", "27FFFHP2345J1Z7", 200000, 0, "Hospital-attached retail pharmacy"),
    ]
    cust_ids = []
    for c in customers:
        cur.execute(
            """
            INSERT INTO customers (shop_name, owner_name, phone, alt_phone, email, city, address, dl_no, gstin, credit_limit, opening_balance, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*c, now),
        )
        cust_ids.append(cur.lastrowid)

    # 2. Suppliers
    suppliers = [
        ("Cipla C&F Pharma Depot", "Anil Verma", "9811223344", "orders@ciplacnf.in", "MIDC Bhosari, Pune", "MH-PUN-20B-901201", "27AAACC1201A1Z3"),
        ("Sun Pharma Super Stockist", "Pradeep Mehta", "9822334455", "dispatch@sunstockist.in", "Hadapsar Industrial Estate, Pune", "MH-PUN-20B-904512", "27AAACS4512B1Z5"),
        ("Mankind Healthcare Distributors", "Nitin Shinde", "9833445566", "sales@mankinddist.in", "Market Yard, Gultekdi, Pune", "MH-PUN-20B-907845", "27AAACM7845C1Z7"),
        ("Abbott & Alkem Wholesale Hub", "Kiran Nair", "9844556677", "billing@abbottalkemhub.in", "Chakan Pharma Park, Pune", "MH-PUN-20B-909988", "27AAACA9988D1Z1"),
    ]
    sup_ids = []
    for s in suppliers:
        cur.execute(
            """
            INSERT INTO suppliers (name, contact_person, phone, email, address, dl_no, gstin, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*s, now),
        )
        sup_ids.append(cur.lastrowid)

    # 3. Medicines / Products
    products = [
        ("Dolo 650mg Tablet", "Paracetamol 650mg", "Micro Labs", "Tablet", "15x15 Tab", "30049099", 12, 30, 34.50, 21.00, 25.50, "R-A1"),
        ("Augmentin 625 Duo", "Amoxycillin 500mg + Clavulanic Acid 125mg", "GSK", "Tablet", "10x10 Tab", "30041020", 12, 25, 223.00, 148.00, 172.00, "R-A2"),
        ("Pan-D Capsule", "Pantoprazole 40mg + Domperidone 30mg", "Alkem Labs", "Capsule", "10x15 Cap", "30049099", 12, 30, 214.00, 132.00, 158.00, "R-A3"),
        ("Azithral 500 Tablet", "Azithromycin 500mg", "Alembic Pharma", "Tablet", "10x5 Tab", "30042064", 12, 25, 132.00, 82.00, 98.00, "R-B1"),
        ("Telma 40 Tablet", "Telmisartan 40mg", "Glenmark", "Tablet", "10x15 Tab", "30049099", 12, 20, 245.00, 155.00, 184.00, "R-B2"),
        ("Glycomet-GP 2 Tablet", "Glimepiride 2mg + Metformin 500mg", "USV Pvt Ltd", "Tablet", "10x15 Tab", "30049099", 12, 25, 168.00, 108.00, 128.00, "R-B3"),
        ("Montair-LC Tablet", "Montelukast 10mg + Levocetirizine 5mg", "Cipla", "Tablet", "10x15 Tab", "30049099", 12, 25, 238.00, 150.00, 178.00, "R-C1"),
        ("Benadryl Cough Syrup 150ml", "Diphenhydramine + Ammonium Chloride", "JNTL Consumer", "Syrup", "150ml Bottle", "30049099", 12, 20, 142.00, 92.00, 108.00, "R-C2"),
        ("Shelcal 500 Tablet", "Calcium 500mg + Vitamin D3 250 IU", "Torrent Pharma", "Tablet", "10x15 Tab", "30045010", 12, 30, 144.00, 90.00, 108.00, "R-C3"),
        ("Allegra 120mg Tablet", "Fexofenadine 120mg", "Sanofi", "Tablet", "10x10 Tab", "30049099", 12, 20, 219.00, 142.00, 168.00, "R-D1"),
        ("Moxikind-CV 625 Tablet", "Amoxycillin + Potassium Clavulanate", "Mankind Pharma", "Tablet", "10x10 Tab", "30041020", 12, 30, 185.00, 105.00, 132.00, "R-D2"),
        ("Volini Pain Relief Gel 75g", "Diclofenac Diethylamine", "Sun Pharma", "Ointment", "75g Tube", "30049099", 12, 15, 245.00, 162.00, 188.00, "R-E1"),
        ("Electral ORS Powder 21.8g", "WHO Oral Rehydration Salts", "FDC Limited", "Powder", "Box of 50", "30049099", 5, 25, 22.50, 14.50, 17.50, "R-E2"),
        ("Insulin Lantus SoloStar Pen", "Insulin Glargine 100 IU/ml", "Sanofi", "Injection", "3ml Pen", "30043110", 5, 10, 645.00, 485.00, 540.00, "COLD-1"),
    ]
    prod_ids = []
    for p in products:
        cur.execute(
            """
            INSERT INTO products (name, generic_name, company, category, pack_size, hsn_code, gst_rate, min_stock, default_mrp, default_purchase_rate, default_sale_rate, rack_location, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (*p, now),
        )
        prod_ids.append(cur.lastrowid)

    # 4. Batches (including a near-expiry batch and a low-stock product to demonstrate alerts)
    batch_specs = [
        (0, "DL65-2409", exp_in(16), 34.50, 21.00, 25.50, 180),
        (0, "DL65-2412", exp_in(22), 34.50, 21.20, 25.50, 120),
        (1, "AG62-8811", exp_in(14), 223.00, 148.00, 172.00, 85),
        (2, "PD40-5102", exp_in(18), 214.00, 132.00, 158.00, 110),
        (3, "AZ50-3320", exp_in(2), 132.00, 82.00, 98.00, 18),   # Near expiry & low stock!
        (4, "TL40-7741", exp_in(20), 245.00, 155.00, 184.00, 65),
        (5, "GP02-6612", exp_in(15), 168.00, 108.00, 128.00, 90),
        (6, "MLC-9014", exp_in(17), 238.00, 150.00, 178.00, 74),
        (7, "BN15-2104", exp_in(1), 142.00, 92.00, 108.00, 24),   # Expiring very soon!
        (8, "SH50-4480", exp_in(19), 144.00, 90.00, 108.00, 140),
        (9, "AL12-5590", exp_in(12), 219.00, 142.00, 168.00, 12), # Low stock!
        (10, "MK62-7801", exp_in(21), 185.00, 105.00, 132.00, 130),
        (11, "VL75-3019", exp_in(16), 245.00, 162.00, 188.00, 42),
        (12, "EL21-8890", exp_in(24), 22.50, 14.50, 17.50, 220),
        (13, "LN10-1122", exp_in(10), 645.00, 485.00, 540.00, 8),  # Low stock!
    ]
    batch_ids = []
    for prod_idx, bno, exp, mrp, prate, srate, qty in batch_specs:
        pid = prod_ids[prod_idx]
        cur.execute(
            """
            INSERT INTO batches (product_id, batch_no, expiry_date, mrp, purchase_rate, sale_rate, quantity, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, bno, exp, mrp, prate, srate, qty, now),
        )
        bid = cur.lastrowid
        batch_ids.append(bid)
        cur.execute(
            """
            INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
            VALUES (?, ?, ?, ?, 'IN', 'OPENING_STOCK', ?, 'OPN-STOCK', 'Initial warehouse inventory', ?)
            """,
            (d_ago(20), pid, bid, bno, qty, now),
        )

    # 5. Sample Purchases (Stock-In)
    purchases_seed = [
        ("PUR-2612-0001", "CIP/26-27/4412", d_ago(14), sup_ids[0], [(6, 7, 40, 2), (0, 0, 100, 5)], "PAID", "Bank Transfer"),
        ("PUR-2612-0002", "SUN/26-27/8921", d_ago(8), sup_ids[1], [(11, 12, 30, 0), (4, 5, 50, 2)], "PAID", "NEFT/RTGS"),
        ("PUR-2612-0003", "MKD/26-27/1205", d_ago(3), sup_ids[2], [(10, 11, 80, 4), (2, 3, 60, 0)], "PARTIAL", "Bank Transfer"),
    ]
    for bill_no, sup_inv, pdate, sid, items, pstatus, pmode in purchases_seed:
        sub = 0.0
        tax = 0.0
        line_rows = []
        for pidx, bidx, qty, fqty in items:
            p = products[pidx]
            b = batch_specs[bidx]
            taxable = round(qty * b[4], 2)
            gst = round(taxable * p[6] / 100.0, 2)
            total = round(taxable + gst, 2)
            sub += taxable
            tax += gst
            line_rows.append((prod_ids[pidx], batch_ids[bidx], p[0], b[1], b[2], qty, fqty, b[4], b[3], b[5], p[6], gst, total))
        gt = round(sub + tax, 2)
        paid = gt if pstatus == "PAID" else round(gt * 0.5, 2)
        cur.execute(
            """
            INSERT INTO purchases (bill_no, supplier_invoice_no, purchase_date, supplier_id, subtotal, tax_total, grand_total, paid_amount, payment_status, payment_mode, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Regular stock replenishment', ?)
            """,
            (bill_no, sup_inv, pdate, sid, round(sub, 2), round(tax, 2), gt, paid, pstatus, pmode, now),
        )
        pur_id = cur.lastrowid
        for lr in line_rows:
            cur.execute(
                """
                INSERT INTO purchase_items (purchase_id, product_id, batch_id, product_name, batch_no, expiry_date, qty, free_qty, purchase_rate, mrp, sale_rate, gst_rate, gst_amount, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (pur_id, *lr),
            )
            cur.execute(
                """
                INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                VALUES (?, ?, ?, ?, 'IN', 'PURCHASE', ?, ?, ?, ?)
                """,
                (pdate, lr[0], lr[1], lr[3], lr[5] + lr[6], bill_no, f"Supplier Bill {sup_inv}", now),
            )

    # 6. Sample Sales Invoices & Customer Payments
    # Format: (inv_no, date, cust_idx, [(prod_idx, batch_idx, qty, free_qty, disc_pct)], upfront_paid, mode, ref)
    sales_seed = [
        ("INV-2612-0001", d_ago(12), 0, [(0, 0, 40, 2, 2), (1, 2, 15, 0, 3), (2, 3, 20, 0, 2)], 3500.0, "UPI", "UPI412098441"),
        ("INV-2612-0002", d_ago(10), 1, [(4, 5, 20, 0, 2), (5, 6, 25, 0, 2), (6, 7, 15, 0, 0)], 10850.0, "Bank Transfer", "NEFT9920144"),
        ("INV-2612-0003", d_ago(7), 2, [(10, 11, 30, 2, 5), (8, 9, 25, 0, 2), (12, 13, 40, 0, 0)], 0.0, "Credit", ""),
        ("INV-2612-0004", d_ago(5), 3, [(1, 2, 20, 0, 2), (13, 14, 4, 0, 0), (0, 0, 50, 2, 2)], 4000.0, "Cash", ""),
        ("INV-2612-0005", d_ago(3), 4, [(3, 4, 10, 0, 2), (7, 8, 12, 0, 2), (11, 12, 10, 0, 3)], 1500.0, "Cheque", "CHQ-440218"),
        ("INV-2612-0006", d_ago(1), 5, [(2, 3, 30, 0, 2), (6, 7, 20, 0, 2), (9, 10, 10, 0, 0)], 6000.0, "UPI", "UPI887120341"),
        ("INV-2612-0007", d_ago(0), 0, [(10, 11, 25, 1, 2), (8, 9, 20, 0, 2), (12, 13, 30, 0, 0)], 2000.0, "Cash", ""),
    ]

    rcp_counter = 1
    sale_ids = []
    for inv_no, sdate, cidx, items, upfront_paid, pmode, pref in sales_seed:
        cid = cust_ids[cidx]
        subtotal = 0.0
        disc_total = 0.0
        tax_total = 0.0
        built_items = []
        for pidx, bidx, qty, fqty, disc_pct in items:
            p = products[pidx]
            b = batch_specs[bidx]
            gross = round(qty * b[5], 2)
            disc = round(gross * disc_pct / 100.0, 2)
            taxable = round(gross - disc, 2)
            gst = round(taxable * p[6] / 100.0, 2)
            ltotal = round(taxable + gst, 2)
            subtotal += gross
            disc_total += disc
            tax_total += gst
            built_items.append(
                (
                    prod_ids[pidx],
                    batch_ids[bidx],
                    p[0],
                    b[1],
                    b[2],
                    p[5],
                    p[4],
                    b[3],
                    qty,
                    fqty,
                    b[5],
                    disc_pct,
                    taxable,
                    p[6],
                    gst,
                    ltotal,
                    b[4],
                )
            )
        raw_total = subtotal - disc_total + tax_total
        grand_total = round(raw_total)
        round_off = round(grand_total - raw_total, 2)
        paid = min(round(upfront_paid, 2), float(grand_total))
        due = round(max(0.0, grand_total - paid), 2)
        status = "PAID" if due <= 0.01 else ("PARTIAL" if paid > 0 else "UNPAID")
        due_date = (datetime.strptime(sdate, "%Y-%m-%d").date() + timedelta(days=15)).strftime("%Y-%m-%d")

        cur.execute(
            """
            INSERT INTO sales (invoice_no, sale_date, customer_id, subtotal, discount_total, tax_total, round_off, grand_total, paid_amount, due_amount, payment_status, payment_mode, due_date, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Dispatched via delivery van', ?)
            """,
            (inv_no, sdate, cid, round(subtotal, 2), round(disc_total, 2), round(tax_total, 2), round_off, grand_total, paid, due, status, pmode, due_date, now),
        )
        sid = cur.lastrowid
        sale_ids.append(sid)

        for bi in built_items:
            cur.execute(
                """
                INSERT INTO sale_items (sale_id, product_id, batch_id, product_name, batch_no, expiry_date, hsn_code, pack_size, mrp, qty, free_qty, rate, discount_pct, taxable_amount, gst_rate, gst_amount, line_total, purchase_rate)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, *bi),
            )
            cur.execute(
                """
                INSERT INTO stock_movements (movement_date, product_id, batch_id, batch_no, movement_type, reason, qty, reference_no, notes, created_at)
                VALUES (?, ?, ?, ?, 'OUT', 'SALE', ?, ?, ?, ?)
                """,
                (sdate, bi[0], bi[1], bi[3], bi[8] + bi[9], inv_no, f"Sold to {customers[cidx][0]}", now),
            )

        if paid > 0:
            rcp_no = f"RCP-2612-{rcp_counter:04d}"
            rcp_counter += 1
            cur.execute(
                """
                INSERT INTO customer_payments (receipt_no, customer_id, sale_id, payment_date, amount, payment_mode, reference_no, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rcp_no, cid, sid, sdate, paid, pmode, pref, f"Received against {inv_no}", now),
            )

    # 7. Subsequent Credit Settlement Payments ("kab diya, kitna diya")
    follow_up_payments = [
        (cust_ids[0], sale_ids[0], d_ago(6), 3000.0, "UPI", "UPI771234901", "Part settlement of opening & bill dues"),
        (cust_ids[2], sale_ids[2], d_ago(2), 4000.0, "Cash", "", "Collected by delivery executive"),
        (cust_ids[3], sale_ids[3], d_ago(1), 2500.0, "Bank Transfer", "IMPS6601298", "Weekly credit installment"),
        (cust_ids[4], None, d_ago(4), 5000.0, "Cheque", "CHQ-440199", "Previous balance clearance"),
    ]
    for cid, sid, pdate, amt, mode, ref, note in follow_up_payments:
        rcp_no = f"RCP-2612-{rcp_counter:04d}"
        rcp_counter += 1
        cur.execute(
            """
            INSERT INTO customer_payments (receipt_no, customer_id, sale_id, payment_date, amount, payment_mode, reference_no, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (rcp_no, cid, sid, pdate, amt, mode, ref, note, now),
        )
        apply_payment_to_invoices(conn, cid, amt, sid)

    conn.commit()
