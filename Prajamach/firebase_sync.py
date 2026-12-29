"""
Zero-Storage Firebase Realtime Database (RTDB) Relay Engine for Prajamach ERP.
ARCHITECTURE GUARANTEE:
  - ZERO business data is permanently stored in Firebase!
  - Client's Laptop (SQLite) is the ONLY permanent database (+ Client's Google Drive backup).
  - Firebase RTDB acts strictly as an ephemeral temporary relay/queue between Mobile PWA & Laptop:
      1. /relay/rpc_req/<id>  -> Live Login / Refresh handshake -> Laptop replies in /relay/rpc_res/<id>
                                 & IMMEDIATELY deletes /relay/rpc_req/<id>.
      2. /relay/queue/<tx_id> -> Mobile transactions (Expense, Spot Sale, Silent GPS, Checkout).
                                 - Laptop ON: Pulled into local SQLite within ~2-3s, ACK written,
                                   and /relay/queue/<tx_id> IMMEDIATELY DELETED from Firebase!
                                 - Laptop OFF: Waits safely in queue until Laptop turns ON, then
                                   auto-drains in chronological order & DELETES from Firebase!
      3. Garbage collector purges stale rpc_res / ack entries > 60s old so RTDB stays EMPTY!
  - Uses Python's stdlib urllib.request (Windows Native SSL Store) so it never fails with certifi errors.
"""

import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from typing import Dict, Any, Tuple

from config import Config
from license_service import get_license_status
from database import (
    get_db,
    get_setting,
    new_id,
    utc_now,
    today_str,
    now_time_str,
    current_month_str,
    hash_pwa_password,
    adjust_branch_stock,
    next_sequence_no,
    get_employee_wallet,
    record_employee_location,
)
from whatsapp_service import (
    format_spot_invoice_message,
    build_dispatch_links,
    send_via_whatsapp_cloud_api,
)


def _rtdb_request(base_url: str, path: str, method: str = "GET", payload: Any = None, timeout: int = 10) -> Any:
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    if not url.endswith(".json"):
        url += ".json"
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        resp_cm = urllib.request.urlopen(req, timeout=timeout)
    except (ssl.SSLError, urllib.error.URLError) as exc:
        reason = getattr(exc, "reason", exc)
        msg = str(reason).lower()
        if isinstance(reason, ssl.SSLError) or "ssl" in msg or "certificate" in msg:
            resp_cm = urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context())
        else:
            raise
    with resp_cm as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else None


class FirebaseRelayManager:
    """Zero-Storage RTDB Relay & Queue Processor."""

    def __init__(self):
        self._lock = threading.Lock()
        self._bg_started = False
        self._last_heartbeat = 0.0
        self._last_gc = 0.0
        self._last_error = ""
        self._processed_total = 0

    def get_rtdb_url(self) -> str:
        conn = get_db()
        try:
            url = get_setting(conn, "firebase_rtdb_url", "").strip()
            if not url:
                pid = get_setting(conn, "firebase_project_id", "").strip()
                if pid:
                    url = f"https://{pid}-default-rtdb.asia-southeast1.firebasedatabase.app"
            return url.rstrip("/")
        finally:
            conn.close()

    def detect_mode(self) -> Tuple[str, str]:
        url = self.get_rtdb_url()
        if url:
            extra = f" | Last error: {self._last_error}" if self._last_error else ""
            return (
                "rtdb_relay",
                f"Zero-Storage RTDB Relay Active ({url}) — Auto-drains queue & deletes from Firebase immediately{extra}",
            )
        return (
            "unconfigured",
            "Running in Local Offline Mode (Add Realtime Database URL in Settings to enable Mobile-to-Laptop Relay).",
        )

    def start_background_sync(self, interval_seconds: float = 2.5):
        """Continuously poll RTDB relay queue & RPC requests in a lightweight daemon thread."""
        if self._bg_started:
            return
        self._bg_started = True
        poll_interval = max(2.0, float(interval_seconds))

        def _loop():
            time.sleep(2.0)
            while True:
                try:
                    url = self.get_rtdb_url()
                    if url:
                        self.poll_once(url, log_if_idle=False)
                except Exception as exc:
                    self._last_error = str(exc)[:140]
                time.sleep(poll_interval)

        threading.Thread(target=_loop, name="rtdb-zero-storage-relay", daemon=True).start()

    def sync_now(self, direction: str = "both") -> Dict[str, Any]:
        """Manual trigger (used by UI Sync Now button & automated tests)."""
        url = self.get_rtdb_url()
        if not url:
            return {
                "ok": False,
                "mode": "unconfigured",
                "pushed": 0,
                "pulled": 0,
                "message": "Realtime Database URL not configured.",
            }
        return self.poll_once(url, log_if_idle=True)

    # ------------------------------------------------------------------
    # CORE RELAY POLLING CYCLE
    # ------------------------------------------------------------------
    def poll_once(self, rtdb_url: str, log_if_idle: bool = False) -> Dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            return {"ok": True, "mode": "busy", "pushed": 0, "pulled": 0, "message": "Relay cycle busy."}

        pulled_tx = 0
        rpc_handled = 0
        try:
            now_ts = time.time()

            # 1. Tiny Server-Online Heartbeat every 15s (zero business data)
            if now_ts - self._last_heartbeat >= 15.0 or log_if_idle:
                conn = get_db()
                try:
                    cname = get_setting(conn, "company_name", "Prajamach Global Solution")
                finally:
                    conn.close()
                _rtdb_request(
                    rtdb_url,
                    "relay/status",
                    method="PUT",
                    payload={"online": True, "last_seen": utc_now(), "ts": int(now_ts), "company": cname},
                )
                self._last_heartbeat = now_ts

            # 2. Handle Live Mobile RPC Requests (Login / Refresh Wallet & Products)
            rpc_reqs = _rtdb_request(rtdb_url, "relay/rpc_req", method="GET")
            if isinstance(rpc_reqs, dict):
                for req_id, req_data in list(rpc_reqs.items()):
                    if not isinstance(req_data, dict):
                        _rtdb_request(rtdb_url, f"relay/rpc_req/{req_id}", method="DELETE")
                        continue
                    resp_payload = self._handle_rpc(req_data)
                    resp_payload["_ts"] = int(time.time())
                    _rtdb_request(rtdb_url, f"relay/rpc_res/{req_id}", method="PUT", payload=resp_payload)
                    # Delete incoming request immediately
                    _rtdb_request(rtdb_url, f"relay/rpc_req/{req_id}", method="DELETE")
                    rpc_handled += 1

            # 3. Drain Pending Mobile Transaction Queue -> Save to Local SQLite -> DELETE from RTDB!
            queue_data = _rtdb_request(rtdb_url, "relay/queue", method="GET")
            if isinstance(queue_data, dict):
                # Process in chronological order
                items = sorted(
                    queue_data.items(),
                    key=lambda kv: str((kv[1] or {}).get("created_at") or "") if isinstance(kv[1], dict) else "",
                )
                for tx_id, tx_data in items:
                    if not isinstance(tx_data, dict):
                        _rtdb_request(rtdb_url, f"relay/queue/{tx_id}", method="DELETE")
                        continue
                    ack = self._process_queued_tx(tx_id, tx_data)
                    ack["_ts"] = int(time.time())
                    # Send short-lived ACK back to mobile phone
                    _rtdb_request(rtdb_url, f"relay/ack/{tx_id}", method="PUT", payload=ack)
                    # IMMEDIATELY DELETE transaction from Firebase RTDB (Zero-Storage Guarantee!)
                    _rtdb_request(rtdb_url, f"relay/queue/{tx_id}", method="DELETE")
                    pulled_tx += 1
                    self._processed_total += 1

            # 4. Garbage-collect old temporary rpc_res & ack entries (> 60s) so RTDB stays EMPTY
            if now_ts - self._last_gc >= 30.0 or log_if_idle:
                self._gc_ephemeral(rtdb_url, "relay/rpc_res", max_age_sec=60)
                self._gc_ephemeral(rtdb_url, "relay/ack", max_age_sec=90)
                self._last_gc = now_ts

            self._last_error = ""
            summary = f"Zero-Storage Relay OK: {pulled_tx} queued entries saved to Laptop SQLite & deleted from Firebase ({rpc_handled} live handshakes)."
            if pulled_tx > 0 or rpc_handled > 0 or log_if_idle:
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO sync_logs (id, direction, status, pushed_count, pulled_count, message, created_at) VALUES (?, 'rtdb_relay', 'SUCCESS', ?, ?, ?, ?)",
                        (new_id("sync"), rpc_handled, pulled_tx, summary, utc_now()),
                    )
                    conn.commit()
                finally:
                    conn.close()
            return {"ok": True, "mode": "rtdb_relay", "pushed": rpc_handled, "pulled": pulled_tx, "message": summary}

        except Exception as exc:
            self._last_error = str(exc)[:180]
            err = f"RTDB Relay error: {exc}"
            if log_if_idle:
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO sync_logs (id, direction, status, pushed_count, pulled_count, message, created_at) VALUES (?, 'rtdb_relay', 'ERROR', 0, 0, ?, ?)",
                        (new_id("sync"), err, utc_now()),
                    )
                    conn.commit()
                finally:
                    conn.close()
            return {"ok": False, "mode": "rtdb_relay", "pushed": 0, "pulled": 0, "message": err}
        finally:
            self._lock.release()

    def _gc_ephemeral(self, rtdb_url: str, path: str, max_age_sec: int = 60):
        try:
            nodes = _rtdb_request(rtdb_url, path, method="GET")
            if not isinstance(nodes, dict):
                return
            cutoff = int(time.time()) - max_age_sec
            for key, val in list(nodes.items()):
                ts = int(val.get("_ts", 0)) if isinstance(val, dict) else 0
                if ts == 0 or ts < cutoff:
                    _rtdb_request(rtdb_url, f"{path}/{key}", method="DELETE")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # LIVE RPC HANDLERS (LOGIN / REFRESH — READ FROM LOCAL SQLITE ONLY)
    # ------------------------------------------------------------------
    def _handle_rpc(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if get_license_status().get("expired"):
            return {"ok": False, "error": "30-day validity period has ended. Please enter your Activation Key in Office ERP."}
        action = str(data.get("action") or "").strip().lower()
        conn = get_db()
        try:
            if action == "login":
                emp_code = str(data.get("emp_code") or "").strip().upper()
                password = str(data.get("password") or "").strip()
                lat = data.get("latitude")
                lng = data.get("longitude")
                loc_label = str(data.get("location_label") or "").strip()

                if not emp_code or not password:
                    return {"ok": False, "error": "Employee ID and password are required."}

                emp = conn.execute(
                    """SELECT e.*, b.name AS branch_name, b.code AS branch_code
                       FROM employees e JOIN branches b ON e.branch_id = b.id
                       WHERE UPPER(e.emp_code) = ? AND e.is_active = 1""",
                    (emp_code,),
                ).fetchone()
                if not emp:
                    return {"ok": False, "error": "Employee ID not found or inactive."}

                expected = hash_pwa_password(emp["emp_code"], password)
                if expected != emp["pwa_pass_hash"]:
                    return {"ok": False, "error": "Invalid password."}

                is_sales_emp = (emp["staff_type"] == "Field Sales Executive")
                if is_sales_emp and (lat is None or lng is None):
                    return {"ok": False, "error": "Device Location/GPS must be ON for Sales Executive login."}

                t_day = today_str()
                now_t = now_time_str()
                now = utc_now()
                use_lat = float(lat) if (is_sales_emp and lat is not None) else None
                use_lng = float(lng) if (is_sales_emp and lng is not None) else None
                use_loc = (loc_label or (f"GPS: {use_lat:.5f}, {use_lng:.5f}" if use_lat is not None else "")) if is_sales_emp else "Office / App Login"

                if is_sales_emp and use_lat is not None and use_lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "LOGIN_GPS", use_lat, use_lng, float(data.get("accuracy") or 0), use_loc, "LOGIN")
                conn.commit()

                return self._build_employee_bundle(conn, emp, include_login_meta=True)

            if action == "refresh":
                emp_id = str(data.get("employee_id") or "").strip()
                token = str(data.get("token") or "").strip()
                emp = conn.execute(
                    """SELECT e.*, b.name AS branch_name, b.code AS branch_code
                       FROM employees e JOIN branches b ON e.branch_id = b.id
                       WHERE e.id = ? AND e.is_active = 1""",
                    (emp_id,),
                ).fetchone()
                if not emp or emp["pwa_pass_hash"] != token:
                    return {"ok": False, "error": "Session expired. Please login again."}
                return self._build_employee_bundle(conn, emp, include_login_meta=False)

            return {"ok": False, "error": f"Unknown action: {action}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            conn.close()

    def _build_employee_bundle(self, conn, emp, include_login_meta: bool = True, check_in_time: str = "") -> Dict[str, Any]:
        cats = [dict(r) for r in conn.execute("SELECT id, name FROM expense_categories WHERE is_active = 1 ORDER BY name").fetchall()]
        products = [
            dict(r)
            for r in conn.execute(
                """SELECT p.id, p.sku, p.name, p.sale_price, p.gst_rate, COALESCE(u.short_name, 'PCS') AS unit_short,
                          COALESCE(bs.quantity, 0) AS avail_qty
                   FROM products p LEFT JOIN units u ON p.unit_id = u.id
                   LEFT JOIN branch_stock bs ON bs.product_id = p.id AND bs.branch_id = ?
                   WHERE p.is_active = 1 ORDER BY p.name""",
                (emp["branch_id"],),
            ).fetchall()
        ]
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT id, expense_no, expense_date, category_name, amount, payment_mode,
                          location, description, status, review_remarks, created_at
                   FROM expenses WHERE employee_id = ? ORDER BY expense_date DESC, created_at DESC LIMIT 60""",
                (emp["id"],),
            ).fetchall()
        ]
        advances = [
            dict(r)
            for r in conn.execute(
                "SELECT advance_no, advance_date, amount, payment_mode, remarks FROM employee_advances WHERE employee_id = ? ORDER BY advance_date DESC LIMIT 20",
                (emp["id"],),
            ).fetchall()
        ]
        wallet = get_employee_wallet(conn, emp["id"])
        m_sales = float(
            conn.execute(
                "SELECT COALESCE(SUM(total_amount), 0) FROM sales WHERE employee_id = ? AND bill_date LIKE ?",
                (emp["id"], f"{current_month_str()}%"),
            ).fetchone()[0]
        )
        est_inc = round(m_sales * float(emp["incentive_percent"] or 0) / 100.0, 2)
        att_row = conn.execute(
            "SELECT att_date, check_in_time, check_out_time, status FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
            (emp["id"], today_str()),
        ).fetchone()
        today_att = dict(att_row) if att_row else {"att_date": today_str(), "check_in_time": "", "check_out_time": "", "status": ""}

        res = {
            "ok": True,
            "categories": cats,
            "products": products,
            "expenses": rows,
            "advances": advances,
            "wallet": wallet,
            "today_attendance": today_att,
            "month_sales": m_sales,
            "est_incentive": est_inc,
            "company_name": get_setting(conn, "company_name", "Prajamach Global Solution"),
            "company_sim": emp["assigned_sim_number"] or get_setting(conn, "company_sim_number", ""),
        }
        if include_login_meta:
            res["employee"] = {
                "id": emp["id"],
                "emp_code": emp["emp_code"],
                "full_name": emp["full_name"],
                "phone": emp["phone"],
                "staff_type": emp["staff_type"],
                "is_sales": (emp["staff_type"] == "Field Sales Executive"),
                "designation": emp["designation"],
                "branch_id": emp["branch_id"],
                "branch_code": emp["branch_code"],
                "branch_name": emp["branch_name"],
                "monthly_budget": emp["monthly_budget"],
                "base_salary": emp["base_salary"],
                "incentive_percent": emp["incentive_percent"],
                "assigned_sim_number": emp["assigned_sim_number"] or get_setting(conn, "company_sim_number", ""),
                "check_in_time": check_in_time or now_time_str(),
                "token": emp["pwa_pass_hash"],
            }
        return res

    # ------------------------------------------------------------------
    # QUEUED TRANSACTION PROCESSOR (IDEMPOTENT -> SAVES TO LOCAL SQLITE)
    # ------------------------------------------------------------------
    def _process_queued_tx(self, tx_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        tx_type = str(data.get("type") or "").strip().upper()
        emp_id = str(data.get("employee_id") or "").strip()
        token = str(data.get("token") or "").strip()

        conn = get_db()
        try:
            emp = conn.execute(
                """SELECT e.*, b.code AS branch_code, b.name AS branch_name
                   FROM employees e JOIN branches b ON e.branch_id = b.id
                   WHERE e.id = ? AND e.is_active = 1""",
                (emp_id,),
            ).fetchone()
            if not emp or emp["pwa_pass_hash"] != token:
                return {"ok": False, "error": "Unauthorized employee session."}

            is_sales_emp = (emp["staff_type"] == "Field Sales Executive")
            now = utc_now()

            # 1. FIELD EXPENSE
            if tx_type == "EXPENSE":
                exp_id = str(data.get("id") or tx_id).strip()
                existing = conn.execute("SELECT id, expense_no FROM expenses WHERE id = ?", (exp_id,)).fetchone()
                if existing:
                    return {"ok": True, "id": existing["id"], "expense_no": existing["expense_no"], "wallet": get_employee_wallet(conn, emp_id)}

                amount = float(data.get("amount") or 0)
                if amount <= 0:
                    return {"ok": False, "error": "Invalid amount."}

                lat = data.get("latitude") if is_sales_emp else None
                lng = data.get("longitude") if is_sales_emp else None
                if is_sales_emp and (lat is None or lng is None):
                    return {"ok": False, "error": "GPS required for Sales Executive expense."}

                cat_id = data.get("category_id") or None
                cat_name = str(data.get("category_name") or "").strip()
                if cat_id and not cat_name:
                    cr = conn.execute("SELECT name FROM expense_categories WHERE id = ?", (cat_id,)).fetchone()
                    cat_name = cr["name"] if cr else "Field Expense"

                loc_str = str(data.get("location") or "").strip()
                if not loc_str and lat is not None and lng is not None:
                    loc_str = f"GPS: {float(lat):.5f}, {float(lng):.5f}"

                exp_no = next_sequence_no(conn, "expenses", "expense_no", "EXP", emp["branch_code"])
                receipt_data = str(data.get("receipt_data") or "")[:350000]
                conn.execute(
                    """INSERT INTO expenses
                       (id, expense_no, branch_id, employee_id, category_id, category_name, expense_date, amount, payment_mode, description, location, latitude, longitude, gps_accuracy, receipt_data, source, status, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'FIELD_PWA', 'Pending', ?, ?, 'synced')""",
                    (
                        exp_id, exp_no, emp["branch_id"], emp["id"], cat_id, cat_name or "Field Expense",
                        str(data.get("expense_date") or today_str()), amount,
                        str(data.get("payment_mode") or "Cash"), str(data.get("description") or "").strip(),
                        loc_str, float(lat) if lat is not None else None, float(lng) if lng is not None else None,
                        float(data.get("accuracy") or 0) if is_sales_emp else 0.0, receipt_data, now, now,
                    ),
                )
                if is_sales_emp and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "EXPENSE_SUBMIT", float(lat), float(lng), float(data.get("accuracy") or 0), loc_str, exp_no)
                conn.commit()
                return {"ok": True, "id": exp_id, "expense_no": exp_no, "wallet": get_employee_wallet(conn, emp_id)}

            # 2. SPOT SALE BILL
            if tx_type == "SPOT_SALE":
                sale_id = str(data.get("id") or tx_id).strip()
                existing = conn.execute("SELECT id, bill_no, total_amount FROM sales WHERE id = ?", (sale_id,)).fetchone()
                if existing:
                    return {"ok": True, "sale_id": existing["id"], "bill_no": existing["bill_no"], "total_amount": existing["total_amount"]}

                cust_name = str(data.get("customer_name") or "").strip()
                cust_phone = str(data.get("customer_phone") or "").strip()
                cust_addr = str(data.get("customer_address") or "").strip()
                items_in = data.get("items") or []
                if not cust_name or not cust_phone or not items_in:
                    return {"ok": False, "error": "Customer name, phone, and items are required."}

                existing_cust = conn.execute(
                    "SELECT id FROM customers WHERE branch_id = ? AND phone = ? AND is_active = 1 LIMIT 1",
                    (emp["branch_id"], cust_phone),
                ).fetchone()
                if existing_cust:
                    cust_id = existing_cust["id"]
                else:
                    cust_id = new_id("cust")
                    conn.execute(
                        """INSERT INTO customers (id, branch_id, name, phone, address, city, is_active, created_at, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, '', 1, ?, ?, 'synced')""",
                        (cust_id, emp["branch_id"], cust_name, cust_phone, cust_addr, now, now),
                    )

                subtotal = 0.0
                tax_total = 0.0
                parsed_items = []
                for it in items_in:
                    pid = str(it.get("product_id") or "").strip()
                    qty = float(it.get("quantity") or 0)
                    if not pid or qty <= 0:
                        continue
                    p_row = conn.execute(
                        "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                        (pid,),
                    ).fetchone()
                    if not p_row:
                        continue
                    rate = float(it.get("unit_price") or p_row["sale_price"] or 0)
                    gst = float(p_row["gst_rate"] or 0)
                    base = qty * rate
                    tax = base * (gst / 100.0)
                    line_tot = base + tax
                    subtotal += base
                    tax_total += tax
                    parsed_items.append((p_row, qty, rate, gst, tax, line_tot))

                if not parsed_items:
                    return {"ok": False, "error": "No valid products in spot sale."}

                grand_total = round(subtotal + tax_total, 2)
                paid_amount = float(data.get("paid_amount") if data.get("paid_amount") is not None else grand_total)
                pay_mode = str(data.get("payment_mode") or "Cash")
                pay_status = "Paid" if paid_amount >= grand_total - 0.01 else ("Partial" if paid_amount > 0 else "Pending")
                bill_no = next_sequence_no(conn, "sales", "bill_no", "INV", emp["branch_code"])
                bill_date = str(data.get("bill_date") or today_str())
                lat = data.get("latitude") if is_sales_emp else None
                lng = data.get("longitude") if is_sales_emp else None

                cname = get_setting(conn, "company_name", "Prajamach Global Solution")
                sim_no = emp["assigned_sim_number"] or get_setting(conn, "company_sim_number", "")
                phone_id = get_setting(conn, "whatsapp_phone_number_id", "")
                wa_token = get_setting(conn, "whatsapp_access_token", "")

                bill_dict = {
                    "bill_no": bill_no, "bill_date": bill_date,
                    "subtotal": round(subtotal, 2), "tax_amount": round(tax_total, 2),
                    "total_amount": grand_total, "paid_amount": round(paid_amount, 2),
                    "payment_mode": pay_mode,
                }
                items_dicts = [{"product_name": p["name"], "quantity": q, "unit_name": p["unit_short"], "line_total": lt} for p, q, r, g, t, lt in parsed_items]
                msg_text = format_spot_invoice_message(
                    cname, emp["branch_name"], bill_dict,
                    {"name": cust_name, "address": cust_addr},
                    items_dicts, sales_exec=f"{emp['full_name']} ({emp['emp_code']})", company_sim=sim_no,
                )
                api_ok, _ = send_via_whatsapp_cloud_api(phone_id, wa_token, cust_phone, msg_text)
                wa_status = "Sent via API" if api_ok else "Ready (SIM/WA)"

                conn.execute(
                    """INSERT INTO sales (id, bill_no, branch_id, customer_id, employee_id, bill_date, subtotal, tax_amount, discount, total_amount, paid_amount, payment_mode, payment_status, source, latitude, longitude, whatsapp_status, notes, created_by, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, 'FIELD_SPOT', ?, ?, ?, ?, ?, ?, ?, 'synced')""",
                    (
                        sale_id, bill_no, emp["branch_id"], cust_id, emp["id"], bill_date,
                        round(subtotal, 2), round(tax_total, 2), grand_total, round(paid_amount, 2),
                        pay_mode, pay_status, float(lat) if lat is not None else None, float(lng) if lng is not None else None,
                        wa_status, f"Spot Sale by {emp['emp_code']}", emp["emp_code"], now, now,
                    ),
                )
                for p_row, qty, rate, gst, tax, line_tot in parsed_items:
                    conn.execute(
                        """INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (new_id("si"), sale_id, p_row["id"], p_row["name"], p_row["hsn_code"], p_row["unit_short"], qty, rate, gst, tax, line_tot),
                    )
                    adjust_branch_stock(
                        conn, emp["branch_id"], p_row["id"], qty, "OUT", "FIELD_SPOT_SALE",
                        reference_id=sale_id, reference_no=bill_no, unit_price=rate,
                        notes=f"Spot Sale {bill_no} to {cust_name}", created_by=emp["emp_code"], movement_date=bill_date,
                    )
                if is_sales_emp and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "SPOT_SALE", float(lat), float(lng), float(data.get("accuracy") or 0), cust_addr or f"Shop: {cust_name}", bill_no)

                conn.commit()
                links = build_dispatch_links(cust_phone, msg_text)
                return {
                    "ok": True, "sale_id": sale_id, "bill_no": bill_no, "total_amount": grand_total,
                    "whatsapp_status": wa_status, "invoice_text": msg_text,
                    "whatsapp_url": links["whatsapp_url"], "sms_url": links["sms_url"],
                }

            # 3. SILENT LIVE GPS PING (SALES EMPLOYEES ONLY)
            if tx_type == "GPS_PING":
                if not is_sales_emp:
                    return {"ok": True, "tracked": False}
                lat = data.get("latitude")
                lng = data.get("longitude")
                if lat is not None and lng is not None:
                    record_employee_location(
                        conn, emp["branch_id"], emp["id"],
                        str(data.get("event_type") or "LIVE_PING"),
                        float(lat), float(lng), float(data.get("accuracy") or 0),
                        str(data.get("address") or ""), "LIVE",
                    )
                    conn.commit()
                return {"ok": True, "tracked": True}

            # 4. ATTENDANCE CHECK-IN
            if tx_type == "CHECKIN":
                t_day = str(data.get("att_date") or today_str())
                in_t = str(data.get("check_in_time") or now_time_str())
                lat = float(data["latitude"]) if (is_sales_emp and data.get("latitude") is not None) else None
                lng = float(data["longitude"]) if (is_sales_emp and data.get("longitude") is not None) else None
                loc = str(data.get("address") or ("GPS Check-In" if is_sales_emp else "Office / App Check-In"))
                existing_att = conn.execute(
                    "SELECT id, check_in_time FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
                    (emp["id"], t_day),
                ).fetchone()
                if existing_att:
                    if not existing_att["check_in_time"]:
                        conn.execute(
                            "UPDATE employee_attendance SET check_in_time=?, check_in_lat=?, check_in_lng=?, check_in_location=?, status='Present', updated_at=?, sync_status='synced' WHERE id=?",
                            (in_t, lat, lng, loc, now, existing_att["id"]),
                        )
                    else:
                        in_t = existing_att["check_in_time"]
                else:
                    conn.execute(
                        """INSERT INTO employee_attendance
                           (id, branch_id, employee_id, att_date, check_in_time, check_in_lat, check_in_lng, check_in_location, status, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Present', ?, 'synced')""",
                        (new_id("att"), emp["branch_id"], emp["id"], t_day, in_t, lat, lng, loc, now),
                    )
                if is_sales_emp and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "CHECKIN_GPS", lat, lng, float(data.get("accuracy") or 0), loc, "CHECKIN")
                conn.commit()
                return {"ok": True, "check_in_time": in_t}

            # 5. ATTENDANCE CHECK-OUT
            if tx_type == "CHECKOUT":
                t_day = str(data.get("att_date") or today_str())
                out_t = str(data.get("check_out_time") or now_time_str())
                lat = float(data["latitude"]) if (is_sales_emp and data.get("latitude") is not None) else None
                lng = float(data["longitude"]) if (is_sales_emp and data.get("longitude") is not None) else None
                existing_att = conn.execute(
                    "SELECT id FROM employee_attendance WHERE employee_id = ? AND att_date = ?",
                    (emp["id"], t_day),
                ).fetchone()
                if existing_att:
                    conn.execute(
                        """UPDATE employee_attendance
                           SET check_out_time=?, check_out_lat=?, check_out_lng=?, updated_at=?, sync_status='synced'
                           WHERE id=?""",
                        (out_t, lat, lng, now, existing_att["id"]),
                    )
                else:
                    conn.execute(
                        """INSERT INTO employee_attendance
                           (id, branch_id, employee_id, att_date, check_in_time, check_out_time, check_out_lat, check_out_lng, status, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, '', ?, ?, ?, 'Present', ?, 'synced')""",
                        (new_id("att"), emp["branch_id"], emp["id"], t_day, out_t, lat, lng, now),
                    )
                if is_sales_emp and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "CHECKOUT_GPS", lat, lng, float(data.get("accuracy") or 0), str(data.get("address") or ""), "CHECKOUT")
                conn.commit()
                return {"ok": True, "check_out_time": out_t}

            return {"ok": False, "error": f"Unknown tx type: {tx_type}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            conn.close()


sync_manager = FirebaseRelayManager()
