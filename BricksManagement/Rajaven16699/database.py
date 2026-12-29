import os
import shutil
import sqlite3
from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _get_appdata_root():
    """Store all persistent SQLite data and backups in OS AppData, outside Program Files."""
    override = os.environ.get("BRICKS_DATA_DIR")
    if override:
        return override
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(appdata, "BricksPlantManager")


APP_DATA_ROOT = _get_appdata_root()
DATA_DIR = os.path.join(APP_DATA_ROOT, "data")
BACKUP_DIR = os.path.join(APP_DATA_ROOT, "backups")
DB_PATH = os.path.join(DATA_DIR, "bricks_plant.db")


def ensure_dirs():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    # One-time safe migration if an older local DB exists beside source
    legacy_db = os.path.join(BASE_DIR, "data", "bricks_plant.db")
    if not os.path.exists(DB_PATH) and os.path.exists(legacy_db):
        try:
            shutil.copy2(legacy_db, DB_PATH)
        except Exception:
            pass


def get_db():
    ensure_dirs()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    ensure_dirs()
    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        -- PAGE 1: ईंट प्लान्ट का हिसाब (Bricks Plant Account)
        CREATE TABLE IF NOT EXISTS plant_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,
            bricks_made INTEGER NOT NULL DEFAULT 0,      -- ईंट पथा
            labour_charge REAL NOT NULL DEFAULT 0,       -- ईंट पाथने का लेवर चार्ज
            rakhad_cost REAL NOT NULL DEFAULT 0,         -- भस्सी / राखड़
            bricks_sold INTEGER NOT NULL DEFAULT 0,      -- ईंट बिका
            sale_amount REAL NOT NULL DEFAULT 0,         -- बिक्री रकम (₹)
            cement_bags_in REAL NOT NULL DEFAULT 0,      -- सिमेंट बोरी आया (Stock IN)
            cement_bags REAL NOT NULL DEFAULT 0,         -- सिमेंट बोरी उपयोग हुआ (Used)
            cement_cost REAL NOT NULL DEFAULT 0,         -- सिमेंट खर्च (₹)
            other_expense REAL NOT NULL DEFAULT 0,       -- अन्य खर्चा (₹)
            other_expense_detail TEXT NOT NULL DEFAULT '', -- अन्य खर्च विवरण (3000 भाड़ा, 2000 बनवाई)
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- PAGE 2: लेबर का हिसाब (Labour Master, Attendance A/P, Daily Pay & Advance)
        CREATE TABLE IF NOT EXISTS labours (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,                          -- नाम
            post TEXT NOT NULL DEFAULT 'Labour',         -- पद (Manager, Operator, Pathai, Driver, Helper)
            phone TEXT DEFAULT '',
            daily_rate REAL NOT NULL DEFAULT 400,        -- दैनिक वेतन (Daily Pay)
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS labour_attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            labour_id INTEGER NOT NULL,
            att_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'P',            -- P (Present), A (Absent), H (Half Day)
            daily_rate REAL NOT NULL DEFAULT 0,
            wage_earned REAL NOT NULL DEFAULT 0,
            advance_paid REAL NOT NULL DEFAULT 0,        -- एडवांस (₹)
            notes TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(labour_id, att_date),
            FOREIGN KEY (labour_id) REFERENCES labours(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS labour_settlements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            labour_id INTEGER NOT NULL,
            pay_date TEXT NOT NULL,
            amount REAL NOT NULL,
            pay_type TEXT NOT NULL DEFAULT 'Advance',    -- Advance / Salary Paid
            payment_mode TEXT NOT NULL DEFAULT 'Cash',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (labour_id) REFERENCES labours(id) ON DELETE CASCADE
        );

        -- PAGE 3: डेली खर्चा हिसाब (Daily Expense + Cash IN Account)
        CREATE TABLE IF NOT EXISTS daily_expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exp_date TEXT NOT NULL,                      -- तारीख
            entry_type TEXT NOT NULL DEFAULT 'Expense',  -- 'Expense' (-) or 'Cash IN' (+)
            item_detail TEXT NOT NULL,                   -- विवरण (उदाहरण: डिजल / Cash IN)
            amount REAL NOT NULL DEFAULT 0,              -- रकम (₹)
            payment_mode TEXT NOT NULL DEFAULT 'Cash',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- PAGE 4: वाहन एवं गाडी ट्रांसपोर्ट हिसाब (Vehicle & Transport Account)
        CREATE TABLE IF NOT EXISTS transport_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            trip_date TEXT NOT NULL,                     -- तारीख
            vehicle_name TEXT NOT NULL,                  -- गाडी (पिकअप, ट्रैक्टर, हाइवा, ट्रक)
            vehicle_no TEXT DEFAULT '',
            diesel_expense REAL NOT NULL DEFAULT 0,      -- डिजल / खर्च (₹)
            bhada_amount REAL NOT NULL DEFAULT 0,        -- भाडा (₹)
            net_saving REAL NOT NULL DEFAULT 0,          -- बचत (भाडा - डिजल)
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- PAGE 5: Mada साइड का हिसाब (Basic Random Expense & Cash Book)
        CREATE TABLE IF NOT EXISTS mada_site_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,                    -- तारीख
            entry_type TEXT NOT NULL DEFAULT 'Expense',  -- 'Expense' (-) or 'Added' (+)
            item_detail TEXT NOT NULL,                   -- विवरण (उदाहरण: 200 ki sabji li)
            amount REAL NOT NULL DEFAULT 0,              -- रकम (₹)
            person_name TEXT DEFAULT '',                 -- किसने / किसके लिए
            payment_mode TEXT NOT NULL DEFAULT 'Cash',
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        -- STAFF ACCESS & PERMISSIONS (Custom Staff IDs, Passwords, Phone & Page Access)
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            plain_pass TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT 'user',           -- 'admin' or 'user'
            allowed_pages TEXT NOT NULL DEFAULT 'dashboard',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
    )

    # Safe schema migration for existing DBs
    existing_plant_cols = {r["name"] for r in cur.execute("PRAGMA table_info(plant_entries)").fetchall()}
    if "other_expense_detail" not in existing_plant_cols:
        cur.execute("ALTER TABLE plant_entries ADD COLUMN other_expense_detail TEXT NOT NULL DEFAULT ''")
    if "cement_bags_in" not in existing_plant_cols:
        cur.execute("ALTER TABLE plant_entries ADD COLUMN cement_bags_in REAL NOT NULL DEFAULT 0")
    existing_user_cols = {r["name"] for r in cur.execute("PRAGMA table_info(users)").fetchall()}
    if "phone" not in existing_user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN phone TEXT NOT NULL DEFAULT ''")
    if "plain_pass" not in existing_user_cols:
        cur.execute("ALTER TABLE users ADD COLUMN plain_pass TEXT NOT NULL DEFAULT ''")
    existing_exp_cols = {r["name"] for r in cur.execute("PRAGMA table_info(daily_expenses)").fetchall()}
    if "entry_type" not in existing_exp_cols:
        cur.execute("ALTER TABLE daily_expenses ADD COLUMN entry_type TEXT NOT NULL DEFAULT 'Expense'")

    defaults = {
        "business_name": "RS Construction",
        "plant_business_name": "VR Construction",
        "owner_name": "Owner",
        "phone": "9000000000",
        "address": "Main Bricks Plant Road",
        "opening_brick_stock": "0",
        "opening_cement_stock": "0",
        "default_making_rate_per_1000": "800",
        "auto_backup_last_date": "",
        "admin_setup_done": "0",
        "firebase_project_id": "rsconstruction-416b7",
        "firebase_rtdb_url": "https://rsconstruction-416b7-default-rtdb.asia-southeast1.firebasedatabase.app",
        "firebase_pwa_url": "https://rsconstruction.web.app",
    }
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

    # Populate Firebase defaults automatically if blank or using legacy fallback URL on an upgraded DB
    cur.execute(
        "UPDATE settings SET value = 'rsconstruction-416b7' WHERE key = 'firebase_project_id' AND TRIM(value) = ''"
    )
    cur.execute(
        "UPDATE settings SET value = 'https://rsconstruction-416b7-default-rtdb.asia-southeast1.firebasedatabase.app' WHERE key = 'firebase_rtdb_url' AND TRIM(value) = ''"
    )
    cur.execute(
        "UPDATE settings SET value = 'https://rsconstruction.web.app' WHERE key = 'firebase_pwa_url' AND (TRIM(value) = '' OR value IN ('https://rsconstruction-416b7.web.app', 'https://rsconstruction-app.web.app'))"
    )

    # Migrate old default brand name automatically if untouched
    cur.execute(
        "UPDATE settings SET value = 'RS Construction' WHERE key = 'business_name' AND value IN ('Shree Ganesh Bricks Plant', 'Bricks Plant Manager', '')"
    )

    # Seed default Admin user if no users exist yet
    if cur.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (username, password_hash, full_name, phone, plain_pass, role, allowed_pages, is_active)
            VALUES (?, ?, ?, '', ?, 'admin', 'dashboard,plant,labour,daily_expense,transport,reports,backup,updates,users', 1)
            """,
            ("admin", generate_password_hash("admin123"), "Administrator", "admin123"),
        )
    else:
        # Ensure untouched default admin has plain_pass available for offline PWA verification
        adm = cur.execute("SELECT id, password_hash, plain_pass FROM users WHERE LOWER(username) = 'admin'").fetchone()
        if adm and not (adm["plain_pass"] or "").strip():
            from werkzeug.security import check_password_hash
            if check_password_hash(adm["password_hash"], "admin123"):
                cur.execute("UPDATE users SET plain_pass = 'admin123' WHERE id = ?", (adm["id"],))

    conn.commit()
    conn.close()


def get_settings(conn=None):
    close_after = False
    if conn is None:
        conn = get_db()
        close_after = True
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    out = {r["key"]: r["value"] for r in rows}
    if close_after:
        conn.close()
    return out


def create_backup(prefix="backup"):
    """Consistent local SQLite backup via Online Backup API."""
    ensure_dirs()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"{prefix}_{ts}.db"
    dest = os.path.join(BACKUP_DIR, fname)

    src = sqlite3.connect(DB_PATH)
    dst = sqlite3.connect(dest)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    return fname, dest


def run_daily_auto_backup():
    try:
        conn = get_db()
        settings = get_settings(conn)
        today_str = date.today().isoformat()
        if settings.get("auto_backup_last_date") != today_str:
            create_backup(prefix="auto_daily")
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('auto_backup_last_date', ?)",
                (today_str,),
            )
            conn.commit()
        conn.close()
    except Exception:
        pass


def restore_backup_from_path(source_path):
    test_conn = sqlite3.connect(source_path)
    try:
        chk = test_conn.execute("PRAGMA integrity_check").fetchone()
        if not chk or chk[0].lower() != "ok":
            raise ValueError("File failed SQLite integrity check.")
        tables = {
            r[0]
            for r in test_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        required = {"plant_entries", "labours", "labour_attendance", "daily_expenses", "transport_entries"}
        if not required.issubset(tables):
            raise ValueError("Selected file is not a valid Bricks Plant database backup.")
    finally:
        test_conn.close()

    create_backup(prefix="pre_restore_safety")

    src = sqlite3.connect(source_path)
    dst = sqlite3.connect(DB_PATH)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()


def list_backups():
    ensure_dirs()
    files = []
    for fname in os.listdir(BACKUP_DIR):
        if fname.endswith(".db"):
            fpath = os.path.join(BACKUP_DIR, fname)
            st = os.stat(fpath)
            files.append(
                {
                    "filename": fname,
                    "size_kb": round(st.st_size / 1024, 1),
                    "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%d %b %Y, %I:%M %p"),
                    "mtime": st.st_mtime,
                }
            )
    files.sort(key=lambda x: x["mtime"], reverse=True)
    return files


def clear_all_data():
    conn = get_db()
    cur = conn.cursor()
    for tbl in (
        "plant_entries",
        "labour_attendance",
        "labour_settlements",
        "labours",
        "daily_expenses",
        "transport_entries",
        "mada_site_entries",
    ):
        cur.execute(f"DELETE FROM {tbl}")
        cur.execute("DELETE FROM sqlite_sequence WHERE name = ?", (tbl,))
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('opening_brick_stock', '0')")
    conn.commit()
    conn.close()


def seed_demo_data():
    """Populate sample records matching client's 4 handwritten sheets (with dummy phone numbers)."""
    conn = get_db()
    cur = conn.cursor()
    if (
        cur.execute("SELECT COUNT(*) FROM plant_entries").fetchone()[0] > 0
        or cur.execute("SELECT COUNT(*) FROM labours").fetchone()[0] > 0
    ):
        conn.close()
        return False

    today = date.today()
    d = lambda n: (today - timedelta(days=n)).isoformat()

    # 1. Plant Entries (ईंट प्लान्ट का हिसाब)
    plant_rows = [
        (d(4), 4000, 3200, 8000, 1500, 10500, 18, 6300, 450, "First batch fly ash bricks"),
        (d(3), 4500, 3600, 8500, 3000, 21000, 20, 7000, 300, "Regular plant production"),
        (d(2), 4000, 3200, 8000, 2500, 17500, 18, 6300, 500, "Local contractor dispatch"),
        (d(1), 5000, 4000, 9500, 2000, 14000, 22, 7700, 250, "Full shift output"),
        (d(0), 4000, 3200, 8000, 3500, 24500, 18, 6300, 400, "Today's plant entry"),
    ]
    cur.executemany(
        """
        INSERT INTO plant_entries
        (entry_date, bricks_made, labour_charge, rakhad_cost, bricks_sold, sale_amount, cement_bags, cement_cost, other_expense, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        plant_rows,
    )

    # 2. Labours (लेबर का हिसाब - includes Pankaj Manager & plant crew, dummy phones)
    labours = [
        ("Pankaj (पंकज)", "Manager (मैनेजर)", "9000000001", 700),
        ("Ramesh Yadav", "Machine Operator", "9000000002", 550),
        ("Suresh Kumar", "Bricks Pathai", "9000000003", 500),
        ("Mahesh Verma", "Bricks Pathai", "9000000004", 500),
        ("Raju Ahirwar", "Loader / Bharai", "9000000005", 450),
        ("Dinesh Patel", "Pickup Driver", "9000000006", 600),
        ("Santosh Bai", "Helper", "9000000007", 380),
        ("Kallu Ram", "Mixer Operator", "9000000008", 500),
        ("Deepak Sahu", "Tractor Driver", "9000000009", 550),
        ("Kamlesh Sen", "Stacking / Curing", "9000000010", 420),
        ("Sunita Devi", "Helper", "9000000011", 380),
        ("Brijesh Lodhi", "Loader / Bharai", "9000000012", 450),
    ]
    cur.executemany(
        "INSERT INTO labours (name, post, phone, daily_rate) VALUES (?, ?, ?, ?)",
        labours,
    )
    l_rows = cur.execute("SELECT * FROM labours ORDER BY id").fetchall()

    for offset in (3, 2, 1, 0):
        dt = d(offset)
        for idx, l in enumerate(l_rows):
            status = "P"
            if offset == 2 and idx in (6, 10):
                status = "A"
            elif offset == 1 and idx == 4:
                status = "H"
            elif offset == 0 and idx == 11:
                status = "A"

            wage = l["daily_rate"] if status == "P" else (l["daily_rate"] / 2.0 if status == "H" else 0.0)
            adv = 200 if (offset == 0 and status == "P" and idx in (0, 2, 5)) else (500 if (offset == 2 and idx == 1) else 0)
            cur.execute(
                """
                INSERT INTO labour_attendance (labour_id, att_date, status, daily_rate, wage_earned, advance_paid)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (l["id"], dt, status, l["daily_rate"], wage, adv),
            )

    # 3. Daily Expenses (डेली खर्चा हिसाब - includes Diesel & JCB)
    daily_exps = [
        (d(3), "Diesel (डिजल)", 400, "Cash", "Generator diesel"),
        (d(2), "JCB (जेसीबी)", 1800, "Cash", "JCB soil / ash loading"),
        (d(1), "Grease & Oil (ग्रीस / ऑयल)", 650, "UPI", "Brick machine maintenance"),
        (d(0), "Diesel (डिजल)", 400, "Cash", "Daily plant diesel"),
    ]
    cur.executemany(
        "INSERT INTO daily_expenses (exp_date, item_detail, amount, payment_mode, notes) VALUES (?, ?, ?, ?, ?)",
        daily_exps,
    )

    # 4. Vehicle & Transport Entries (वाहन एवं गाडी ट्रांसपोर्ट हिसाब - Pickup, Tractor & JCB)
    trips = [
        (d(3), "Pickup (पिकअप)", "TR-01", 800, 2500, 1700, "Station Road delivery"),
        (d(2), "JCB (जेसीबी)", "JCB-01", 1500, 4200, 2700, "Soil & ash loading work"),
        (d(2), "Tractor (ट्रैक्टर)", "TR-02", 600, 1800, 1200, "Rampur site trip"),
        (d(1), "Pickup (पिकअप)", "TR-01", 800, 2500, 1700, "Naya Bazar delivery"),
        (d(0), "JCB (जेसीबी)", "JCB-01", 1200, 3500, 2300, "Plant site JCB work"),
        (d(0), "Pickup (पिकअप)", "TR-01", 800, 2500, 1700, "Main market trip"),
    ]
    cur.executemany(
        """
        INSERT INTO transport_entries (trip_date, vehicle_name, vehicle_no, diesel_expense, bhada_amount, net_saving, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        trips,
    )

    conn.commit()
    conn.close()
    return True
