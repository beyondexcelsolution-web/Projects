import os
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from db import get_standalone_db, init_db, log_audit, RESOURCE_DIR

DEFAULT_XLSM = os.path.join(RESOURCE_DIR, "data", "Oct26_PL.xlsm")

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}

MONTH_NAMES = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def col_to_idx(col):
    idx = 0
    for ch in col:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return idx


def split_ref(ref):
    m = re.match(r"^([A-Z]+)(\d+)$", ref)
    return (m.group(1), int(m.group(2))) if m else ("", 0)


def excel_serial_to_month(val):
    if val is None or str(val).strip() == "":
        return ""
    try:
        num = float(val)
        if num > 30000:
            dt = datetime(1899, 12, 30) + timedelta(days=int(num))
            return dt.strftime("%b-%y")
    except Exception:
        pass
    return str(val).strip()


def to_float(val, default=0.0):
    if val is None:
        return default
    s = str(val).replace(",", "").replace("\xa0", "").strip()
    if s in ("", "-", "NA", "N/A"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def clean_str(val):
    if val is None:
        return ""
    return str(val).replace("\xa0", " ").strip()


def read_workbook_fast(xlsm_path):
    sheets_data = {}
    comments_map = {}
    with zipfile.ZipFile(xlsm_path) as z:
        ss = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("main:si", NS):
                ss.append("".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))

        if "xl/comments1.xml" in z.namelist():
            croot = ET.fromstring(z.read("xl/comments1.xml"))
            for c in croot.findall(".//main:comment", NS):
                ref = c.attrib.get("ref", "")
                txt = "".join(t.text or "" for t in c.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")).strip()
                txt = re.sub(r"^Admin:\s*", "", txt)
                _, rnum = split_ref(ref)
                if rnum:
                    comments_map.setdefault(rnum, []).append(f"[{ref}] {txt}")

        wb_rels = {}
        for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).findall("rel:Relationship", NS):
            wb_rels[rel.attrib["Id"]] = rel.attrib["Target"]

        wb_root = ET.fromstring(z.read("xl/workbook.xml"))
        for sh in wb_root.findall(".//main:sheet", NS):
            name = sh.attrib["name"]
            rid = sh.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
            target = wb_rels[rid]
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            sroot = ET.fromstring(z.read(target))
            rows_dict = {}
            for row in sroot.findall(".//main:sheetData/main:row", NS):
                rnum = int(row.attrib["r"])
                rvals = {}
                for c in row.findall("main:c", NS):
                    ref = c.attrib["r"]
                    col_s, _ = split_ref(ref)
                    cidx = col_to_idx(col_s)
                    ctype = c.attrib.get("t", "")
                    v_el = c.find("main:v", NS)
                    is_el = c.find("main:is", NS)
                    val = None
                    if ctype == "s" and v_el is not None and v_el.text is not None:
                        val = ss[int(v_el.text)]
                    elif ctype == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                    elif v_el is not None:
                        val = v_el.text
                    if val is not None:
                        rvals[cidx] = val
                if rvals:
                    rows_dict[rnum] = rvals
            sheets_data[name] = rows_dict
    return sheets_data, comments_map


def seed_database(xlsm_path=None, force=False):
    xlsm_path = xlsm_path or DEFAULT_XLSM
    conn = get_standalone_db()
    init_db(conn)

    existing_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing_users > 0 and not force:
        conn.close()
        return {"skipped": True, "message": "Database already seeded."}

    if force:
        for tbl in [
            "audit_logs", "salary_records", "old_adjustments",
            "expenses", "recovery_cases", "pnl_cases", "dsas",
            "products", "banks", "users"
        ]:
            conn.execute(f"DELETE FROM {tbl}")
            conn.execute(f"DELETE FROM sqlite_sequence WHERE name='{tbl}'")
        conn.commit()

    sheets, comments_map = read_workbook_fast(xlsm_path)
    default_pw = generate_password_hash("123456")

    def create_user(username, full_name, role, parent_id=None, emp_code="", designation="",
                    location="Hyderabad", branch_name="Hyderabad", monthly_ctc=0.0,
                    target_multiple=2.0, approval_status="APPROVED", created_by=None,
                    created_by_name="System", approved_by=None):
        base = username
        i = 1
        while conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            i += 1
            username = f"{base}{i}"
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, full_name, emp_code, designation, role,
                               parent_id, location, branch_name, monthly_ctc, target_multiple,
                               approval_status, created_by, created_by_name, approved_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (username, default_pw, full_name, emp_code, designation, role,
             parent_id, location, branch_name, monthly_ctc, target_multiple,
             approval_status, created_by, created_by_name, approved_by),
        )
        return cur.lastrowid

    # 1. Exact 8-Level Org & Admin Hierarchy (#6 & #7):
    # Super Admin -> Admin -> Senior Vertical Head -> Vertical Head -> South Vertical Head -> Head P&L Manager -> P&L Manager / Branch Manager -> Employee
    super_admin_id = create_user(
        "superadmin", "Director (Super Admin)", "SUPER_ADMIN",
        designation="Managing Director", location="HO", branch_name="Head Office",
        monthly_ctc=0, target_multiple=3.0
    )
    admin_id = create_user(
        "admin", "Operations Admin", "ADMIN", parent_id=super_admin_id,
        designation="Central P&L Admin", location="HO", branch_name="Head Office",
        monthly_ctc=0, target_multiple=2.0, created_by=super_admin_id, created_by_name="Director (Super Admin)", approved_by=super_admin_id
    )
    yogesh_id = create_user(
        "yogesh", "Yogesh Sharma", "SR_VERTICAL_HEAD", parent_id=admin_id,
        emp_code="EMP0001", designation="Senior Vertical Head",
        location="HO", branch_name="National", monthly_ctc=250000, target_multiple=3.0,
        created_by=admin_id, created_by_name="Operations Admin", approved_by=super_admin_id
    )
    prashant_id = create_user(
        "prashant", "Prashant Pareek", "VERTICAL_HEAD", parent_id=yogesh_id,
        emp_code="EMP0002", designation="Vertical Head",
        location="HO", branch_name="West & South", monthly_ctc=200000, target_multiple=2.5,
        created_by=admin_id, created_by_name="Operations Admin", approved_by=super_admin_id
    )
    subbu_id = create_user(
        "subbu", "Subrahmanyam Jillella", "SOUTH_VERTICAL_HEAD", parent_id=prashant_id,
        emp_code="4071001157", designation="South Vertical Head (VP)",
        location="TS", branch_name="Hyderabad", monthly_ctc=152124, target_multiple=2.5,
        created_by=admin_id, created_by_name="Operations Admin", approved_by=super_admin_id
    )

    # Head P&L Managers
    head_pnl_defs = [
        ("sridhar", "K Sridhar Babu", "4071001345", "Head P&L Manager (AVP)", "AP", "Vijayawada / AP", 106938, 2.5),
        ("naidu", "Venkateswararao Naidu M", "4131000434", "Head P&L Manager (AVP)", "AP", "Nellore / Tirupati", 169556, 2.5),
    ]
    branch_ids = {}
    for uname, fname, ecode, desig, loc, bname, ctc, mult in head_pnl_defs:
        branch_ids[uname] = create_user(
            uname, fname, "HEAD_PNL_MANAGER", parent_id=subbu_id,
            emp_code=ecode, designation=desig, location=loc, branch_name=bname,
            monthly_ctc=ctc, target_multiple=mult, created_by=admin_id,
            created_by_name="Operations Admin", approved_by=super_admin_id
        )

    # P&L Managers / Branch Managers
    pnl_mgr_defs = [
        ("harish", "Lingam Harish", "4131000001", "P&L Manager (Anantapur)", branch_ids["sridhar"], "AP", "Anantapur", 71669, 2.0),
        ("shyam", "Shyam Kumar D", "4071002397", "P&L Manager (Hyderabad)", subbu_id, "TS", "Hyderabad", 52556, 2.0),
        ("gokul", "Gokul Krishna Chittam", "4071002901", "Branch Manager", subbu_id, "TS", "Hyderabad", 65000, 2.0),
        ("ranjith", "Ranjith Kumar", "4071002902", "Branch Manager", subbu_id, "TS", "Hyderabad", 55000, 2.0),
        ("balu", "Balu Nayak", "4071002903", "Branch Manager", subbu_id, "TS", "Warangal", 50000, 2.0),
        ("laxman", "Laxman Ganji", "4071002740", "Branch Manager", subbu_id, "TS", "Hyderabad", 29418, 2.0),
        ("vijay", "Vijay Kumar", "4071002904", "Branch Manager", subbu_id, "TS", "Hyderabad", 48000, 2.0),
        ("pradeep", "Pradeep Sontha", "4071001958", "Branch Manager", subbu_id, "TS", "Hyderabad", 24660, 1.5),
        ("munnaf", "Munnaf", "4071002905", "Branch Manager", branch_ids["sridhar"], "AP", "AP", 40000, 1.5),
        ("uday", "Uday", "4071002906", "Branch Manager", subbu_id, "TS", "Hyderabad", 42000, 1.5),
    ]
    for uname, fname, ecode, desig, pid, loc, bname, ctc, mult in pnl_mgr_defs:
        branch_ids[uname] = create_user(
            uname, fname, "PNL_MANAGER", parent_id=pid,
            emp_code=ecode, designation=desig, location=loc, branch_name=bname,
            monthly_ctc=ctc, target_multiple=mult, created_by=admin_id,
            created_by_name="Operations Admin", approved_by=super_admin_id
        )

    # Downline Employees
    emp_defs = [
        ("triveni", "Mukkara Triveni", "4071002700", "Sales Executive", branch_ids["gokul"], "TS", "Hyderabad", 23455, 1.5),
        ("kishore", "Mandula Kishore", "4071002702", "Relationship Manager", branch_ids["gokul"], "TS", "Hyderabad", 23504, 1.5),
        ("shubhadip", "Shubhadip Das", "4071003006", "Area Sales Manager", branch_ids["shyam"], "TS", "Hyderabad", 52556, 2.0),
        ("saidurga", "Manyam Sai Durga", "4131000389", "Business Development Manager", branch_ids["sridhar"], "AP", "Vijayawada", 27320, 1.5),
        ("chaitanya", "Kondapalli Chaitanya", "4131000388", "Regional Sales Manager", branch_ids["sridhar"], "AP", "Vijayawada", 21384, 1.5),
        ("madhu", "Thatha Madhu", "4131000490", "Sales Manager", branch_ids["naidu"], "AP", "Nellore", 35000, 2.0),
        ("sathish", "Namburu Sathish", "4131000491", "Sales Executive", branch_ids["naidu"], "AP", "Nellore", 28000, 1.5),
        ("puttashyam", "Putta Shyam", "4071002910", "Sales Manager", branch_ids["shyam"], "TS", "Hyderabad", 32000, 2.0),
        ("shivaprasad", "Gopishetty Shiva Prasad", "4071002911", "Relationship Manager", branch_ids["sridhar"], "TS", "Hyderabad", 26000, 1.5),
        ("tharun", "Chintha Tharun Kumar", "4131000466", "Area Sales Manager", branch_ids["harish"], "AP", "Anantapur", 77556, 2.0),
    ]
    emp_ids = {}
    for uname, fname, ecode, desig, pid, loc, bname, ctc, mult in emp_defs:
        emp_ids[uname] = create_user(
            uname, fname, "EMPLOYEE", parent_id=pid,
            emp_code=ecode, designation=desig, location=loc, branch_name=bname,
            monthly_ctc=ctc, target_multiple=mult, created_by=admin_id,
            created_by_name="Operations Admin", approved_by=super_admin_id
        )

    # Sample PENDING P&L Profile created by Admin (awaiting Super Admin approval)
    create_user(
        "kiran.vizag", "Kiran Kumar Reddy", "PNL_MANAGER",
        parent_id=branch_ids["sridhar"], emp_code="4131000555", designation="Branch Manager (Vizag)",
        location="AP", branch_name="Visakhapatnam",
        monthly_ctc=60000, target_multiple=2.0, approval_status="PENDING",
        created_by=admin_id, created_by_name="Operations Admin", approved_by=None
    )

    # 2. Seed Banks + Bank Codes + Billing Status
    bank_code_map = {}
    for rnum, row in sorted(sheets.get("Bank codes", {}).items()):
        if rnum == 1:
            continue
        bname = clean_str(row.get(1))
        bcode = clean_str(row.get(2))
        if bname:
            bank_code_map[bname.upper()] = bcode

    billing_status_map = {}
    for rnum, row in sorted(sheets.get("BILLING STATUS", {}).items()):
        if rnum == 1:
            continue
        cp = clean_str(row.get(1))
        st = clean_str(row.get(2)) or "CENTRALIZE"
        if "-" in cp:
            bpart = cp.rsplit("-", 1)[0].strip().upper()
            billing_status_map.setdefault(bpart, st)

    banks_seen = set()
    for rnum, row in sorted(sheets.get("CLIENTS", {}).items()):
        if rnum == 1:
            continue
        bname = clean_str(row.get(1))
        if not bname or bname.upper() in banks_seen:
            continue
        banks_seen.add(bname.upper())
        conn.execute(
            "INSERT OR IGNORE INTO banks (bank_name, bank_code, billing_status, created_by, created_by_name) VALUES (?, ?, ?, ?, 'Operations Admin')",
            (bname, bank_code_map.get(bname.upper(), ""), billing_status_map.get(bname.upper(), "CENTRALIZE"), admin_id),
        )

    # 3. Seed Products
    for rnum, row in sorted(sheets.get("PRODUCTS", {}).items()):
        if rnum == 1:
            continue
        pname = clean_str(row.get(1))
        pcode = clean_str(row.get(2))
        if pname and pcode:
            conn.execute("INSERT OR IGNORE INTO products (product_name, product_code) VALUES (?, ?)", (pname, pcode))

    # 4. Seed DSAs
    dsa_seen = set()
    for rnum, row in sorted(sheets.get("DSAName &Code", {}).items()):
        if rnum == 1:
            continue
        dname = clean_str(row.get(1))
        pan = clean_str(row.get(2))
        dcode = clean_str(row.get(4))
        if not dname or dname.lower() == "self":
            continue
        key = (dname.upper(), dcode.upper())
        if key in dsa_seen:
            continue
        dsa_seen.add(key)
        conn.execute(
            "INSERT INTO dsas (dsa_name, pan_no, dsa_code, created_by, created_by_name) VALUES (?, ?, ?, ?, 'Operations Admin')",
            (dname, pan, dcode, admin_id),
        )

    def resolve_owner(head_mgr, mgr):
        m_up = clean_str(mgr).upper()
        h_up = clean_str(head_mgr).upper()
        emp_keywords = [
            ("TRIVENI", emp_ids["triveni"]),
            ("KISHORE", emp_ids["kishore"]),
            ("SHUBHADIP", emp_ids["shubhadip"]),
            ("SAI DURGA", emp_ids["saidurga"]),
            ("CHAITANYA", emp_ids["chaitanya"]),
            ("MADHU", emp_ids["madhu"]),
            ("SATHISH", emp_ids["sathish"]),
            ("PUTTA SHYAM", emp_ids["puttashyam"]),
            ("P SHYAM", emp_ids["puttashyam"]),
            ("SHIVA PRASAD", emp_ids["shivaprasad"]),
            ("LINGAM HARISH", branch_ids["harish"]),
            ("HARISH", branch_ids["harish"]),
            ("GOKUL", branch_ids["gokul"]),
        ]
        for kw, uid in emp_keywords:
            if kw in m_up or kw in h_up:
                return uid
        branch_keywords = [
            ("SRIDHAR", branch_ids["sridhar"]),
            ("NAIDU", branch_ids["naidu"]),
            ("SHYAM", branch_ids["shyam"]),
            ("RANJITH", branch_ids["ranjith"]),
            ("BALU", branch_ids["balu"]),
            ("LAXMAN", branch_ids["laxman"]),
            ("VIJAY", branch_ids["vijay"]),
            ("PRADEEP", branch_ids["pradeep"]),
            ("MUNNAF", branch_ids["munnaf"]),
            ("UDAY", branch_ids["uday"]),
        ]
        for kw, uid in branch_keywords:
            if kw in h_up or kw in m_up:
                return uid
        return subbu_id

    uid_to_name = {r["id"]: r["full_name"] for r in conn.execute("SELECT id, full_name FROM users").fetchall()}

    # 5. Seed P&L Cases (414 rows from 'P&L')
    pnl_count = 0
    for rnum, row in sorted(sheets.get("P&L", {}).items()):
        if rnum == 1:
            continue
        cust = clean_str(row.get(4))
        disb = to_float(row.get(8), 0.0)
        if not cust and disb == 0:
            continue
        bank_name = clean_str(row.get(5))
        bank_code = clean_str(row.get(6)) or bank_code_map.get(bank_name.upper(), "")
        product = clean_str(row.get(7)) or "HL"
        app_no = clean_str(row.get(9))
        status = "Sanctioned" if "sanction" in clean_str(row.get(10)).lower() else "Disbursed"
        m_no = int(to_float(row.get(11), 10))
        if m_no < 1 or m_no > 12:
            m_no = 10
        m_name = MONTH_NAMES[m_no]
        pdd = "Unclear" if "unclear" in clean_str(row.get(13)).lower() else "Clear"
        conf = "Not Received" if "not" in clean_str(row.get(14)).lower() else "Received"
        head_mgr = clean_str(row.get(18))
        mgr = clean_str(row.get(19))
        owner_id = resolve_owner(head_mgr, mgr)
        bank_pct = to_float(row.get(22), 0.0)
        tot_bill = to_float(row.get(23), round(disb * bank_pct / 100.0, 2))
        sourcing = "Self" if clean_str(row.get(24)).lower() == "self" else "Referral"
        dsa_name = clean_str(row.get(25))
        dsa_code = clean_str(row.get(26))
        dsa_pct = to_float(row.get(27), 0.0)
        dsa_amt = to_float(row.get(28), round(disb * dsa_pct / 100.0, 2))
        loc = clean_str(row.get(3))
        if loc.upper() in ("TG", "HYD", "HYDERABAD"):
            loc = "TS"
        erp_note = "; ".join(comments_map.get(rnum, []))

        if dsa_name and sourcing == "Referral":
            dkey = (dsa_name.upper(), dsa_code.upper())
            if dkey not in dsa_seen:
                dsa_seen.add(dkey)
                conn.execute(
                    "INSERT INTO dsas (dsa_name, dsa_code, default_billing_pct, default_dsa_payout_pct, created_by, created_by_name) VALUES (?, ?, ?, ?, ?, ?)",
                    (dsa_name, dsa_code, bank_pct, dsa_pct, owner_id, uid_to_name.get(owner_id, "Admin")),
                )

        conn.execute(
            """
            INSERT INTO pnl_cases (
                report_month, advances_flag, location, customer_name, bank_name, bank_code,
                product, disbursal_amount, application_number, status, disbursal_month_no,
                disbursal_month, pdd_status, confirmation_received, sr_vertical_head,
                vertical_manager, south_vertical_manager, head_manager, manager_name,
                source_name, emp_id_sourcer, owner_user_id, bank_payout_pct, total_billing,
                sourcing_type, dsa_name, dsa_code, dsa_payout_pct, dsa_amount, incentives,
                payment_status, erp_remarks, is_locked, created_by, created_by_name
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)
            """,
            (
                "2026-10", clean_str(row.get(1)).upper(), loc, cust, bank_name, bank_code,
                product, disb, app_no, status, m_no, m_name, pdd, conf,
                "Yogesh Sharma", "Prashant Pareek", "Subrahmanyam Jillella",
                head_mgr, mgr, clean_str(row.get(20)), clean_str(row.get(21)), owner_id,
                bank_pct, tot_bill, sourcing, dsa_name, dsa_code, dsa_pct, dsa_amt,
                to_float(row.get(29), 0.0), "Unpaid", erp_note, owner_id, uid_to_name.get(owner_id, "Operations Admin")
            ),
        )
        pnl_count += 1

    # 6. Seed Salary Sheet (32 rows — with separate Salary & Salary Justification columns!)
    emp_code_to_uid = {
        r["emp_code"]: r["id"]
        for r in conn.execute("SELECT id, emp_code FROM users WHERE emp_code != ''").fetchall()
    }
    tag_to_parent = {
        "S": branch_ids["sridhar"],
        "L": branch_ids["harish"],
        "G": branch_ids["gokul"],
        "SD": branch_ids["shyam"],
        "VN": branch_ids["naidu"],
        "SH": branch_ids["shyam"],
    }
    sal_count = 0
    for rnum, row in sorted(sheets.get("Salary Sheet", {}).items()):
        if rnum == 1:
            continue
        ename = clean_str(row.get(4))
        if not ename:
            continue
        tag = clean_str(row.get(1))
        ecode = clean_str(row.get(3))
        uid = emp_code_to_uid.get(ecode) or tag_to_parent.get(tag, subbu_id)
        # Seed 1 sample PENDING Salary Justification amount on row 2 so Super Admin sees the mandatory approval workflow live!
        sal_just_amt = 15000.0 if rnum == 3 else 0.0
        just_status = "PENDING" if rnum == 3 else "APPROVED"
        just_rem = "Admin entered Oct'26 salary justification — awaiting Super Admin approval" if rnum == 3 else ""
        conn.execute(
            """
            INSERT INTO salary_records (
                report_month, user_id, team_tag, emp_code, employee_name, designation,
                location, state, bank_name, pan_no, master_ctc_pa, gross_pm,
                total_earnings, total_deductions, net_salary, actual_ctc_pm,
                salary_justification_amount, salary_justification_month, justification_approval_status, justification_remarks,
                total_incentive, net_incentive, paid_days, created_by, created_by_name
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                "2026-10", uid, tag, ecode, ename, clean_str(row.get(20)),
                clean_str(row.get(31)), clean_str(row.get(29)), clean_str(row.get(9)),
                clean_str(row.get(15)), to_float(row.get(35)), to_float(row.get(54)),
                to_float(row.get(66)), to_float(row.get(77)), to_float(row.get(78)),
                to_float(row.get(89)), sal_just_amt, "2026-10" if sal_just_amt > 0 else "", just_status, just_rem,
                to_float(row.get(93)), to_float(row.get(97)), to_float(row.get(42), 30.0),
                admin_id, "Operations Admin"
            ),
        )
        sal_count += 1

    # 7. Seed Adjustments (Missed) vs NF (Not Found) from 'Adjustment' sheet (#15: 5 separate columns!)
    for rnum, row in sorted(sheets.get("Adjustment", {}).items()):
        if rnum == 1:
            continue
        cust = clean_str(row.get(7))
        if not cust:
            continue
        hm = clean_str(row.get(18))
        owner_id = resolve_owner(hm, "")
        est_rev = to_float(row.get(11))
        dsa_pay = to_float(row.get(12))
        tds_amt = round(est_rev * 0.10, 2)
        ret_amt = round(max(0.0, est_rev - dsa_pay - tds_amt), 2)
        raw_st = clean_str(row.get(16)).upper() or "NF"
        rtype = "NF" if raw_st == "NF" else "ADJUSTMENT"
        conn.execute(
            """
            INSERT INTO recovery_cases (
                recovery_type, report_month, original_month, owner_user_id, manager_name,
                head_manager_name, application_number, loan_type, customer_name, bank_name,
                dsa_name, est_disbursed_amt, est_revenue, est_dsa_payout, tds_pct, tds_amount,
                retention_amount, case_status, remarks, is_locked, created_by, created_by_name
            ) VALUES (?,'2026-10',?,?,?,?,?,?,?,?,?,?,?,?,10.0,?,?,?,?,1,?,'Operations Admin')
            """,
            (
                rtype, excel_serial_to_month(row.get(2)), owner_id, clean_str(row.get(4)), hm,
                clean_str(row.get(5)), clean_str(row.get(6)), cust, clean_str(row.get(9)),
                clean_str(row.get(10)), to_float(row.get(8)), est_rev, dsa_pay, tds_amt,
                ret_amt, raw_st, clean_str(row.get(17)), admin_id
            ),
        )

    # 8. Seed SDSR (6 rows)
    for rnum, row in sorted(sheets.get("SDSR", {}).items()):
        if rnum == 1:
            continue
        cust = clean_str(row.get(5))
        if not cust:
            continue
        hm = clean_str(row.get(25))
        owner_id = resolve_owner(hm, "")
        diff_rev = to_float(row.get(16))
        diff_dsa = to_float(row.get(19))
        short_rev = abs(diff_rev - diff_dsa)
        sdsr_tds = round(short_rev * 0.10, 2)
        sdsr_ret = round(max(0.0, short_rev - sdsr_tds), 2)
        conn.execute(
            """
            INSERT INTO recovery_cases (
                recovery_type, report_month, original_month, owner_user_id, manager_name,
                head_manager_name, application_number, loan_type, customer_name, bank_name,
                dsa_name, est_disbursed_amt, actual_disbursed_amt, diff_disbursed_amt,
                est_billing_pct, actual_billing_pct, est_revenue, actual_revenue, diff_revenue,
                est_dsa_payout, actual_dsa_payout, diff_dsa_payout, tds_pct, tds_amount,
                retention_amount, case_status, remarks, is_locked, created_by, created_by_name
            ) VALUES ('SDSR','2026-10',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,10.0,?,?,?,?,1,?,'Operations Admin')
            """,
            (
                excel_serial_to_month(row.get(3)), owner_id, clean_str(row.get(2)), hm,
                clean_str(row.get(4)), clean_str(row.get(6)), cust, clean_str(row.get(7)),
                clean_str(row.get(8)), to_float(row.get(9)), to_float(row.get(10)), to_float(row.get(11)),
                round(to_float(row.get(12)) * 100, 4), round(to_float(row.get(13)) * 100, 4),
                to_float(row.get(14)), to_float(row.get(15)), diff_rev,
                to_float(row.get(17)), to_float(row.get(18)), diff_dsa,
                sdsr_tds, sdsr_ret,
                clean_str(row.get(26)) or "Adjust", clean_str(row.get(24)), admin_id
            ),
        )

    # 9. Seed PBS (5 rows)
    for rnum, row in sorted(sheets.get("PBS", {}).items()):
        if rnum == 1:
            continue
        cust = clean_str(row.get(7))
        if not cust:
            continue
        hm = clean_str(row.get(21)) or clean_str(row.get(17))
        owner_id = resolve_owner(hm, "")
        est_rev = to_float(row.get(11))
        dsa_pay = to_float(row.get(12))
        tds_amt = round(est_rev * 0.10, 2)
        ret_amt = round(max(0.0, est_rev - tds_amt - dsa_pay), 2)
        rec_dsa = to_float(row.get(15), dsa_pay)
        conn.execute(
            """
            INSERT INTO recovery_cases (
                recovery_type, report_month, original_month, owner_user_id, manager_name,
                head_manager_name, application_number, loan_type, customer_name, bank_name,
                dsa_name, est_disbursed_amt, est_revenue, actual_dsa_payout, tds_pct,
                tds_amount, retention_amount, recovery_from_dsa, case_status, remarks,
                is_locked, created_by, created_by_name
            ) VALUES ('PBS','2026-10',?,?,?,?,?,?,?,?,?,?,?,?,10.0,?,?,?,?,?,1,?,'Operations Admin')
            """,
            (
                excel_serial_to_month(row.get(3)), owner_id, clean_str(row.get(2)), hm,
                clean_str(row.get(6)), clean_str(row.get(5)), cust, clean_str(row.get(10)),
                clean_str(row.get(9)), to_float(row.get(8)), est_rev, dsa_pay, tds_amt,
                ret_amt, rec_dsa, clean_str(row.get(16)) or "Cancel", clean_str(row.get(18)), admin_id
            ),
        )

    # 10. Seed Clash Cases (2 rows)
    for rnum, row in sorted(sheets.get("Clas Cases", {}).items()):
        if rnum == 1:
            continue
        cust = clean_str(row.get(17))
        if not cust:
            continue
        est_rev = to_float(row.get(30))
        dsa_pay = to_float(row.get(32))
        tds_amt = round(est_rev * 0.10, 2)
        ret_amt = round(max(0.0, est_rev - tds_amt - dsa_pay), 2)
        conn.execute(
            """
            INSERT INTO recovery_cases (
                recovery_type, report_month, original_month, owner_user_id, manager_name,
                head_manager_name, application_number, loan_type, customer_name, bank_name,
                dsa_name, dsa_code, est_disbursed_amt, est_revenue, actual_dsa_payout,
                tds_pct, tds_amount, retention_amount, case_status, remarks, is_locked, created_by, created_by_name
            ) VALUES ('CLASH','2026-10',?,?,?,?,?,?,?,?,?,?,?,?,?,10.0,?,?,?,?,1,?,'Operations Admin')
            """,
            (
                excel_serial_to_month(row.get(6)), subbu_id, clean_str(row.get(13)), "Subrahmanyam Jillella",
                clean_str(row.get(7)), clean_str(row.get(14)), cust, clean_str(row.get(51)),
                clean_str(row.get(49)), clean_str(row.get(50)), to_float(row.get(18)),
                est_rev, dsa_pay, tds_amt, ret_amt, "Clash", clean_str(row.get(1)), admin_id
            ),
        )

    # 11. Seed Expenses (RENT, OFFICE, TRAVELLING, OTHER)
    exp_rows = sheets.get("Expenses", {})
    for rnum in range(3, 11):
        row = exp_rows.get(rnum)
        if not row:
            continue
        amt = to_float(row.get(6))
        if amt <= 0:
            continue
        loc = clean_str(row.get(3))
        owner_id = branch_ids["harish"] if "ananth" in loc.lower() else (
            branch_ids["naidu"] if "nellore" in loc.lower() else (
                branch_ids["balu"] if "warangal" in loc.lower() else subbu_id
            )
        )
        conn.execute(
            """
            INSERT INTO expenses (report_month, owner_user_id, category, location, party_or_owner, manager_name, description, amount, created_by, created_by_name)
            VALUES ('2026-10', ?, 'RENT', ?, ?, ?, 'Monthly Branch Office Rent', ?, ?, 'Operations Admin')
            """,
            (owner_id, loc, clean_str(row.get(4)), uid_to_name.get(owner_id, clean_str(row.get(5))), amt, admin_id),
        )

    row16 = exp_rows.get(16)
    if row16 and to_float(row16.get(6)) > 0:
        conn.execute(
            """
            INSERT INTO expenses (report_month, owner_user_id, category, location, party_or_owner, manager_name, description, amount, created_by, created_by_name)
            VALUES ('2026-10', ?, 'OFFICE', ?, ?, 'Subrahmanyam Jillella', ?, ?, ?, 'Operations Admin')
            """,
            (subbu_id, clean_str(row16.get(3)), clean_str(row16.get(4)), clean_str(row16.get(5)), to_float(row16.get(6)), admin_id),
        )

    # Kodad Rental Advance -> RENTAL_ADVANCE expenses
    conn.execute(
        """
        INSERT INTO expenses (report_month, owner_user_id, category, location, party_or_owner, manager_name, description, amount, created_by, created_by_name)
        VALUES ('2026-10', ?, 'RENTAL_ADVANCE', 'Kodad', 'Rental Advance - Kodad', 'Subrahmanyam Jillella', 'Kodad Office Rental Advance', 27000, ?, 'Operations Admin')
        """,
        (subbu_id, admin_id),
    )

    log_audit(conn, "system", 0, "SEED", {"id": super_admin_id, "full_name": "System Seeder", "role": "SUPER_ADMIN"},
              new_data={"pnl_cases": pnl_count, "salary_records": sal_count}, reason="Initial import from Oct'26_P&L.xlsm")
    conn.commit()
    conn.close()
    return {"skipped": False, "pnl_cases": pnl_count, "salary_records": sal_count}


if __name__ == "__main__":
    print("Seed result:", seed_database(force=True))
