"""
Zero-Storage Firebase Realtime Database (RTDB) Relay for RS Construction.
- Client's PC SQLite (%APPDATA%\\BricksPlantManager) remains the ONLY permanent database.
- Employees open the Firebase-hosted PWA link (or local /employee-app) on Mobile or Laptop,
  sign in with their User ID & Password, and get strict access ONLY to pages Admin enabled.
- Mutations wait briefly in rs_relay/queue/<tx_id> when PC is offline and drain into SQLite
  as soon as RS Construction runs, then delete from Firebase RTDB immediately.
"""

import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.request
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from werkzeug.security import check_password_hash

from database import get_db, get_settings
from version import APP_VERSION


VALID_MODULES = ("dashboard", "plant", "labour", "daily_expense", "transport", "mada_side")
DEFAULT_RELAY_PREFIX = "rs_relay"
DEFAULT_RTDB_URL = "https://rsconstruction-416b7-default-rtdb.asia-southeast1.firebasedatabase.app"


def _rtdb_request(base_url: str, path: str, method: str = "GET", payload: Any = None, timeout: int = 8) -> Any:
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    if not url.endswith(".json"):
        url += ".json"
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw else None


def _clean_rtdb_url(raw_url: str, project_id: str = "") -> str:
    url = (raw_url or "").strip().rstrip("/")
    if url.endswith(".json"):
        url = url[:-5].rstrip("/")
    if not url and (project_id or "").strip():
        pid = project_id.strip()
        url = f"https://{pid}-default-rtdb.asia-southeast1.firebasedatabase.app"
    return url


def make_user_token(user_row) -> str:
    msg = f"{user_row['id']}:{user_row['username']}:{user_row['role']}".encode("utf-8")
    key = str(user_row["password_hash"] or "").encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def _user_allowed_list(user_row) -> List[str]:
    if not user_row:
        return []
    if user_row["role"] == "admin":
        return list(VALID_MODULES)
    raw = [p.strip() for p in (user_row["allowed_pages"] or "").split(",") if p.strip()]
    return [p for p in raw if p in VALID_MODULES]


def _f(val, default=0.0) -> float:
    try:
        return float(val) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _i(val, default=0) -> int:
    try:
        return int(float(val)) if val not in (None, "") else default
    except (TypeError, ValueError):
        return default


def _calculate_wage(status: str, daily_rate: float) -> float:
    st = (status or "P").upper()
    if st == "P":
        return float(daily_rate)
    if st == "H":
        return float(daily_rate) / 2.0
    return 0.0


class FirebaseRelayManager:
    """Thread-safe background RTDB relay loop."""

    def __init__(self):
        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._bg_started = False
        self._last_gc = 0.0
        self._last_heartbeat = 0.0
        self._last_cache_push = 0.0
        self._snapshot_dirty = True
        self._last_sync_ts = 0.0
        self._last_error = ""
        self._processed_total = 0

    def mark_dirty(self):
        with self._lock:
            self._snapshot_dirty = True
        self._wake_event.set()

    def get_config(self) -> Dict[str, str]:
        conn = get_db()
        try:
            st = get_settings(conn)
            pid = (st.get("firebase_project_id") or "").strip()
            rtdb = _clean_rtdb_url(st.get("firebase_rtdb_url") or "", pid)
            pwa = (st.get("firebase_pwa_url") or "").strip().rstrip("/")
            if not pwa and pid:
                pwa = f"https://{pid}.web.app"
            return {
                "firebase_project_id": pid,
                "firebase_rtdb_url": rtdb,
                "firebase_pwa_url": pwa,
            }
        finally:
            conn.close()

    def save_config(self, project_id: str = "", rtdb_url: str = "", pwa_url: str = "") -> Dict[str, str]:
        pid = (project_id or "").strip()
        rtdb = _clean_rtdb_url(rtdb_url, pid)
        pwa = (pwa_url or "").strip().rstrip("/")
        if not pwa and pid:
            pwa = f"https://{pid}.web.app"
        conn = get_db()
        try:
            for k, v in (
                ("firebase_project_id", pid),
                ("firebase_rtdb_url", rtdb),
                ("firebase_pwa_url", pwa),
            ):
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, v))
            conn.commit()
        finally:
            conn.close()
        with self._lock:
            self._last_error = ""
        return {"firebase_project_id": pid, "firebase_rtdb_url": rtdb, "firebase_pwa_url": pwa}

    def get_status(self) -> Dict[str, Any]:
        cfg = self.get_config()
        rtdb = cfg["firebase_rtdb_url"]
        with self._lock:
            last_err = self._last_error
            last_ts = self._last_sync_ts
            total = self._processed_total
        share_link = cfg["firebase_pwa_url"]
        if share_link and rtdb and rtdb != DEFAULT_RTDB_URL:
            share_link = f"{share_link}/#rtdb={rtdb}"
        return {
            **cfg,
            "configured": bool(rtdb),
            "bg_running": self._bg_started,
            "last_error": last_err,
            "last_sync_ts": last_ts,
            "processed_total": total,
            "share_link": share_link,
        }

    def test_connection(self, rtdb_url: str = "") -> Dict[str, Any]:
        url = _clean_rtdb_url(rtdb_url) or self.get_config()["firebase_rtdb_url"]
        if not url:
            return {"ok": False, "error": "Firebase RTDB URL is empty."}
        try:
            _rtdb_request(
                url,
                f"{DEFAULT_RELAY_PREFIX}/ping",
                method="PUT",
                payload={"ts": int(time.time()), "app": "RS Construction", "version": APP_VERSION},
                timeout=6,
            )
            return {"ok": True, "rtdb_url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def start_background_sync(self, interval_seconds: float = 2.5):
        with self._lock:
            if self._bg_started:
                return
            self._bg_started = True

        def _loop():
            while True:
                self._wake_event.clear()
                try:
                    cfg = self.get_config()
                    rtdb = cfg["firebase_rtdb_url"]
                    if rtdb:
                        self.poll_once(rtdb)
                except Exception as exc:
                    with self._lock:
                        self._last_error = str(exc)
                self._wake_event.wait(timeout=interval_seconds)

        t = threading.Thread(target=_loop, daemon=True, name="rs-firebase-relay")
        t.start()

    def poll_once(self, rtdb_url: str, request_fn=_rtdb_request) -> Dict[str, int]:
        """Single synchronous poll cycle (also usable directly in automated tests)."""
        rpc_done = 0
        queue_done = 0
        now = time.time()

        # 1. Process pending RPC calls (login, refresh, live CRUD)
        reqs = request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/rpc_req", "GET", None, 8)
        if isinstance(reqs, dict):
            for req_id, payload in list(reqs.items()):
                if not isinstance(payload, dict):
                    request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/rpc_req/{req_id}", "DELETE", None, 6)
                    continue
                res = self.handle_rpc(payload)
                res["_ts"] = int(now)
                request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/rpc_res/{req_id}", "PUT", res, 8)
                request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/rpc_req/{req_id}", "DELETE", None, 6)
                rpc_done += 1

        # 2. Drain offline queued mutations chronologically
        q_items = request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/queue", "GET", None, 8)
        if isinstance(q_items, dict):
            ordered = sorted(
                q_items.items(),
                key=lambda kv: (kv[1].get("_ts", 0) if isinstance(kv[1], dict) else 0, kv[0]),
            )
            for tx_id, payload in ordered:
                if isinstance(payload, dict):
                    ack = self.handle_rpc(payload)
                else:
                    ack = {"ok": False, "error": "Invalid queued payload"}
                ack["_ts"] = int(now)
                ack["tx_id"] = tx_id
                request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/ack/{tx_id}", "PUT", ack, 6)
                request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/queue/{tx_id}", "DELETE", None, 6)
                queue_done += 1

        # 3. Periodic heartbeat + stale garbage collection (keeps RTDB empty!)
        if now - self._last_heartbeat > 20:
            self._last_heartbeat = now
            try:
                conn = get_db()
                biz = get_settings(conn)
                conn.close()
                request_fn(
                    rtdb_url,
                    f"{DEFAULT_RELAY_PREFIX}/status",
                    "PUT",
                    {
                        "online": True,
                        "_ts": int(now),
                        "version": APP_VERSION,
                        "business_name": biz.get("business_name", "RS Construction"),
                        "plant_business_name": biz.get("plant_business_name", "VR Construction"),
                    },
                    6,
                )
            except Exception:
                pass

        if now - self._last_gc > 45:
            self._last_gc = now
            self._gc_node(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/rpc_res", now, 90, request_fn)
            self._gc_node(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/ack", now, 120, request_fn)

        # 4. Publish Always-On Staff Directory & Snapshots so Mobile PWA works 24x7 even when PC is OFF
        with self._lock:
            need_cache = self._snapshot_dirty or (rpc_done > 0) or (queue_done > 0) or ((now - self._last_cache_push) > 20)
        cache_err = ""
        if need_cache:
            try:
                self.publish_cloud_cache(rtdb_url, request_fn=request_fn)
                with self._lock:
                    self._snapshot_dirty = False
                    self._last_cache_push = now
            except Exception as exc:
                cache_err = f"Cache push error: {exc}"

        with self._lock:
            self._last_error = cache_err
            self._last_sync_ts = now
            self._processed_total += rpc_done + queue_done

        return {"rpc_done": rpc_done, "queue_done": queue_done}

    def publish_cloud_cache(self, rtdb_url: str, request_fn=_rtdb_request):
        """Sync hashed Staff login verifiers & module read snapshots for 24x7 offline/PC-OFF Mobile access."""
        conn = get_db()
        try:
            biz = get_settings(conn)
            biz_meta = {
                "business_name": biz.get("business_name", "RS Construction"),
                "plant_business_name": biz.get("plant_business_name", "VR Construction"),
                "default_making_rate_per_1000": _f(biz.get("default_making_rate_per_1000"), 800.0),
            }
            staff_rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
            staff_dir = {}
            for r in staff_rows:
                uname_key = (r["username"] or "").strip().lower()
                if not uname_key:
                    continue
                salt = hashlib.sha256(f"{r['id']}:{r['username']}:{str(r['password_hash'])[:16]}".encode("utf-8")).hexdigest()[:16]
                plain = (r["plain_pass"] or "").strip() if "plain_pass" in r.keys() else ""
                pw_digest = hashlib.sha256(f"{salt}:{plain}".encode("utf-8")).hexdigest() if plain else ""
                staff_dir[uname_key] = {
                    "id": r["id"],
                    "username": r["username"],
                    "full_name": r["full_name"] or r["username"],
                    "role": r["role"],
                    "allowed_pages": _user_allowed_list(r),
                    "is_active": bool(r["is_active"] == 1),
                    "salt": salt,
                    "pw_digest": pw_digest,
                    "token": make_user_token(r),
                    "biz": biz_meta,
                }
            snapshots = self._build_module_snapshots(conn, biz, set(VALID_MODULES), date.today().isoformat())
        finally:
            conn.close()

        request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/staff_dir", "PUT", staff_dir, 15)
        request_fn(rtdb_url, f"{DEFAULT_RELAY_PREFIX}/snapshots", "PUT", snapshots, 15)

    def _gc_node(self, rtdb_url: str, node: str, now: float, max_age: int, request_fn):
        try:
            items = request_fn(rtdb_url, node, "GET", None, 6)
            if not isinstance(items, dict):
                return
            for key, val in items.items():
                ts = val.get("_ts", 0) if isinstance(val, dict) else 0
                if not ts or (now - float(ts)) > max_age:
                    request_fn(rtdb_url, f"{node}/{key}", "DELETE", None, 6)
        except Exception:
            pass

    def _verify_session(self, conn, data: Dict[str, Any]):
        uid = _i(data.get("user_id"))
        token = str(data.get("token") or "").strip()
        if not uid or not token:
            return None
        row = conn.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (uid,)).fetchone()
        if not row:
            return None
        if not hmac.compare_digest(make_user_token(row), token):
            return None
        return row

    def handle_rpc(self, data: Dict[str, Any]) -> Dict[str, Any]:
        action = str(data.get("action") or "").strip()
        conn = get_db()
        try:
            if action == "login":
                username = str(data.get("username") or "").strip()
                password = str(data.get("password") or "")
                if not username or not password:
                    return {"ok": False, "error": "Staff ID aur Password dono zaroori hain."}
                row = conn.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,)).fetchone()
                if not row or not check_password_hash(row["password_hash"], password):
                    return {"ok": False, "error": "Galat Staff ID ya Password."}
                if row["is_active"] != 1:
                    return {"ok": False, "error": "Aapka Staff ID Admin ne disable kiya hai."}
                target_date = str(data.get("date") or date.today().isoformat())
                return self._build_bundle(conn, row, target_date=target_date, include_token=True)

            # All actions below require valid token from an active user
            user_row = self._verify_session(conn, data)
            if not user_row:
                return {"ok": False, "auth_error": True, "error": "Session expired or access revoked. Please login again."}

            allowed = set(_user_allowed_list(user_row))
            target_date = str(data.get("date") or date.today().isoformat())

            if action.endswith("_delete") and user_row["role"] != "admin":
                return {"ok": False, "error": "केवल Admin ही entry delete कर सकते हैं (Delete allowed for Admin only)."}

            if action == "refresh":
                return self._build_bundle(conn, user_row, target_date=target_date, include_token=False)

            # ----- PAGE 1: PLANT (VR Construction) -----
            if action == "plant_add":
                if "plant" not in allowed:
                    return {"ok": False, "error": "Access Denied: You do not have Plant module access."}
                entry_date = str(data.get("entry_date") or date.today().isoformat())
                conn.execute(
                    """INSERT INTO plant_entries
                       (entry_date, bricks_made, labour_charge, rakhad_cost, bricks_sold,
                        sale_amount, cement_bags_in, cement_bags, cement_cost, other_expense, other_expense_detail, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        entry_date,
                        _i(data.get("bricks_made")),
                        _f(data.get("labour_charge")),
                        _f(data.get("rakhad_cost")),
                        _i(data.get("bricks_sold")),
                        _f(data.get("sale_amount")),
                        _f(data.get("cement_bags_in")),
                        _f(data.get("cement_bags")),
                        _f(data.get("cement_cost")),
                        _f(data.get("other_expense")),
                        str(data.get("other_expense_detail") or "").strip(),
                        str(data.get("notes") or "").strip(),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Plant entry saved!")

            if action == "plant_edit":
                if "plant" not in allowed:
                    return {"ok": False, "error": "Access Denied: Plant module."}
                eid = _i(data.get("id"))
                conn.execute(
                    """UPDATE plant_entries
                       SET entry_date=?, bricks_made=?, labour_charge=?, rakhad_cost=?, bricks_sold=?,
                           sale_amount=?, cement_bags_in=?, cement_bags=?, cement_cost=?, other_expense=?, other_expense_detail=?, notes=?
                       WHERE id=?""",
                    (
                        str(data.get("entry_date") or date.today().isoformat()),
                        _i(data.get("bricks_made")),
                        _f(data.get("labour_charge")),
                        _f(data.get("rakhad_cost")),
                        _i(data.get("bricks_sold")),
                        _f(data.get("sale_amount")),
                        _f(data.get("cement_bags_in")),
                        _f(data.get("cement_bags")),
                        _f(data.get("cement_cost")),
                        _f(data.get("other_expense")),
                        str(data.get("other_expense_detail") or "").strip(),
                        str(data.get("notes") or "").strip(),
                        eid,
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Plant entry updated!")

            if action == "plant_delete":
                if "plant" not in allowed:
                    return {"ok": False, "error": "Access Denied: Plant module."}
                conn.execute("DELETE FROM plant_entries WHERE id = ?", (_i(data.get("id")),))
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Plant entry deleted.")

            # ----- PAGE 2: LABOUR (A/P/H Attendance, Daily Pay & Add/Edit) -----
            if action == "labour_att":
                if "labour" not in allowed:
                    return {"ok": False, "error": "Access Denied: Labour module."}
                lid = _i(data.get("labour_id"))
                att_date = str(data.get("att_date") or date.today().isoformat())
                st = str(data.get("status") or "P").upper()
                if st not in ("P", "A", "H"):
                    st = "P"
                lrow = conn.execute("SELECT daily_rate FROM labours WHERE id = ?", (lid,)).fetchone()
                if not lrow:
                    return {"ok": False, "error": "Labour not found."}
                rate = _f(data.get("daily_rate"), float(lrow["daily_rate"]))
                wage = _calculate_wage(st, rate)
                adv = _f(data.get("advance_paid"), 0.0)
                notes = str(data.get("notes") or "").strip()
                conn.execute(
                    """INSERT INTO labour_attendance (labour_id, att_date, status, daily_rate, wage_earned, advance_paid, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(labour_id, att_date) DO UPDATE SET
                         status=excluded.status,
                         daily_rate=excluded.daily_rate,
                         wage_earned=excluded.wage_earned,
                         advance_paid=excluded.advance_paid,
                         notes=excluded.notes,
                         updated_at=CURRENT_TIMESTAMP""",
                    (lid, att_date, st, rate, wage, adv, notes),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=att_date, message="Attendance saved!")

            if action == "labour_add":
                if "labour" not in allowed:
                    return {"ok": False, "error": "Access Denied: Labour module."}
                name = str(data.get("name") or "").strip()
                if not name:
                    return {"ok": False, "error": "Labour name is required."}
                conn.execute(
                    "INSERT INTO labours (name, post, phone, daily_rate, is_active) VALUES (?, ?, ?, ?, 1)",
                    (name, str(data.get("post") or "Labour").strip(), str(data.get("phone") or "").strip(), _f(data.get("daily_rate"), 400.0)),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message=f"Labour '{name}' added!")

            if action == "labour_edit":
                if "labour" not in allowed:
                    return {"ok": False, "error": "Access Denied: Labour module."}
                conn.execute(
                    "UPDATE labours SET name=?, post=?, phone=?, daily_rate=? WHERE id=?",
                    (
                        str(data.get("name") or "").strip(),
                        str(data.get("post") or "Labour").strip(),
                        str(data.get("phone") or "").strip(),
                        _f(data.get("daily_rate"), 400.0),
                        _i(data.get("id")),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Labour updated!")

            # ----- PAGE 3: DAILY EXPENSE & CASH IN (JCB, Diesel, Cash IN, etc.) -----
            if action == "daily_expense_add":
                if "daily_expense" not in allowed:
                    return {"ok": False, "error": "Access Denied: Daily Expense module."}
                etype = "Cash IN" if data.get("entry_type") == "Cash IN" else "Expense"
                item_detail = str(data.get("item_detail") or "").strip()
                if etype == "Cash IN" and not item_detail:
                    item_detail = "Cash IN (कैश जमा)"
                conn.execute(
                    "INSERT INTO daily_expenses (exp_date, entry_type, item_detail, amount, payment_mode, notes) VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        str(data.get("exp_date") or date.today().isoformat()),
                        etype,
                        item_detail,
                        _f(data.get("amount")),
                        str(data.get("payment_mode") or "Cash").strip(),
                        str(data.get("notes") or "").strip(),
                    ),
                )
                conn.commit()
                msg = "Cash IN saved!" if etype == "Cash IN" else "Daily expense saved!"
                return self._build_bundle(conn, user_row, target_date=target_date, message=msg)

            if action == "daily_expense_edit":
                if "daily_expense" not in allowed:
                    return {"ok": False, "error": "Access Denied: Daily Expense module."}
                etype = "Cash IN" if data.get("entry_type") == "Cash IN" else "Expense"
                item_detail = str(data.get("item_detail") or "").strip()
                if etype == "Cash IN" and not item_detail:
                    item_detail = "Cash IN (कैश जमा)"
                conn.execute(
                    "UPDATE daily_expenses SET exp_date=?, entry_type=?, item_detail=?, amount=?, payment_mode=?, notes=? WHERE id=?",
                    (
                        str(data.get("exp_date") or date.today().isoformat()),
                        etype,
                        item_detail,
                        _f(data.get("amount")),
                        str(data.get("payment_mode") or "Cash").strip(),
                        str(data.get("notes") or "").strip(),
                        _i(data.get("id")),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Entry updated!")

            if action == "daily_expense_delete":
                if "daily_expense" not in allowed:
                    return {"ok": False, "error": "Access Denied: Daily Expense module."}
                conn.execute("DELETE FROM daily_expenses WHERE id = ?", (_i(data.get("id")),))
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Expense deleted.")

            # ----- PAGE 4: TRANSPORT (Pickup, Tractor, JCB, etc.) -----
            if action == "transport_add":
                if "transport" not in allowed:
                    return {"ok": False, "error": "Access Denied: Transport module."}
                diesel = _f(data.get("diesel_expense"))
                bhada = _f(data.get("bhada_amount"))
                conn.execute(
                    """INSERT INTO transport_entries
                       (trip_date, vehicle_name, vehicle_no, diesel_expense, bhada_amount, net_saving, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        str(data.get("trip_date") or date.today().isoformat()),
                        str(data.get("vehicle_name") or "").strip(),
                        str(data.get("vehicle_no") or "").strip(),
                        diesel,
                        bhada,
                        bhada - diesel,
                        str(data.get("notes") or "").strip(),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Transport entry saved!")

            if action == "transport_edit":
                if "transport" not in allowed:
                    return {"ok": False, "error": "Access Denied: Transport module."}
                diesel = _f(data.get("diesel_expense"))
                bhada = _f(data.get("bhada_amount"))
                conn.execute(
                    """UPDATE transport_entries
                       SET trip_date=?, vehicle_name=?, vehicle_no=?, diesel_expense=?, bhada_amount=?, net_saving=?, notes=?
                       WHERE id=?""",
                    (
                        str(data.get("trip_date") or date.today().isoformat()),
                        str(data.get("vehicle_name") or "").strip(),
                        str(data.get("vehicle_no") or "").strip(),
                        diesel,
                        bhada,
                        bhada - diesel,
                        str(data.get("notes") or "").strip(),
                        _i(data.get("id")),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Transport updated!")

            if action == "transport_delete":
                if "transport" not in allowed:
                    return {"ok": False, "error": "Access Denied: Transport module."}
                conn.execute("DELETE FROM transport_entries WHERE id = ?", (_i(data.get("id")),))
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Transport entry deleted.")

            # ----- PAGE 5: MADA SIDE HISAB (Random Expense & Cash Book) -----
            if action == "mada_side_add":
                if "mada_side" not in allowed:
                    return {"ok": False, "error": "Access Denied: Mada Side module."}
                etype = "Added" if data.get("entry_type") == "Added" else "Expense"
                conn.execute(
                    """INSERT INTO mada_site_entries
                       (entry_date, entry_type, item_detail, amount, person_name, payment_mode, notes)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        str(data.get("entry_date") or date.today().isoformat()),
                        etype,
                        str(data.get("item_detail") or "").strip(),
                        _f(data.get("amount")),
                        str(data.get("person_name") or "").strip(),
                        str(data.get("payment_mode") or "Cash").strip(),
                        str(data.get("notes") or "").strip(),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Mada साइड entry saved!")

            if action == "mada_side_edit":
                if "mada_side" not in allowed:
                    return {"ok": False, "error": "Access Denied: Mada Side module."}
                etype = "Added" if data.get("entry_type") == "Added" else "Expense"
                conn.execute(
                    """UPDATE mada_site_entries
                       SET entry_date=?, entry_type=?, item_detail=?, amount=?, person_name=?, payment_mode=?, notes=?
                       WHERE id=?""",
                    (
                        str(data.get("entry_date") or date.today().isoformat()),
                        etype,
                        str(data.get("item_detail") or "").strip(),
                        _f(data.get("amount")),
                        str(data.get("person_name") or "").strip(),
                        str(data.get("payment_mode") or "Cash").strip(),
                        str(data.get("notes") or "").strip(),
                        _i(data.get("id")),
                    ),
                )
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Mada साइड entry updated!")

            if action == "mada_side_delete":
                if "mada_side" not in allowed:
                    return {"ok": False, "error": "Access Denied: Mada Side module."}
                conn.execute("DELETE FROM mada_site_entries WHERE id = ?", (_i(data.get("id")),))
                conn.commit()
                return self._build_bundle(conn, user_row, target_date=target_date, message="Mada साइड entry deleted.")

            return {"ok": False, "error": f"Unknown action: {action}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            conn.close()

    def _build_bundle(
        self,
        conn,
        user_row,
        target_date: str = "",
        include_token: bool = False,
        message: str = "",
    ) -> Dict[str, Any]:
        target_date = target_date or date.today().isoformat()
        biz = get_settings(conn)
        allowed = _user_allowed_list(user_row)
        allowed_set = set(allowed)

        user_info = {
            "id": user_row["id"],
            "username": user_row["username"],
            "full_name": user_row["full_name"] or user_row["username"],
            "role": user_row["role"],
            "allowed_pages": allowed,
        }
        if include_token:
            user_info["token"] = make_user_token(user_row)

        if message:
            try:
                from folder_sync import sync_manager
                sync_manager.trigger_debounced_sync()
            except Exception:
                pass

        out: Dict[str, Any] = {
            "ok": True,
            "message": message,
            "user": user_info,
            "biz": {
                "business_name": biz.get("business_name", "RS Construction"),
                "plant_business_name": biz.get("plant_business_name", "VR Construction"),
                "default_making_rate_per_1000": _f(biz.get("default_making_rate_per_1000"), 800.0),
            },
            "date": target_date,
            "modules": self._build_module_snapshots(conn, biz, allowed_set, target_date),
        }
        return out

    def _build_module_snapshots(self, conn, biz: Dict[str, str], allowed_set: set, target_date: str) -> Dict[str, Any]:
        mods: Dict[str, Any] = {}

        if "dashboard" in allowed_set:
            opening = _i(biz.get("opening_brick_stock") or biz.get("opening_bricks_stock"), 0)
            opening_cement = _f(biz.get("opening_cement_stock"), 0.0)
            p_tot = conn.execute(
                """SELECT COALESCE(SUM(bricks_made),0) made,
                          COALESCE(SUM(bricks_sold),0) sold,
                          COALESCE(SUM(sale_amount),0) sale,
                          COALESCE(SUM(cement_bags_in),0) cem_in,
                          COALESCE(SUM(cement_bags),0) cem_used,
                          COALESCE(SUM(labour_charge + rakhad_cost + cement_cost + other_expense),0) cost
                   FROM plant_entries"""
            ).fetchone()
            exp_today = conn.execute(
                "SELECT COALESCE(SUM(amount),0) FROM daily_expenses WHERE exp_date = ? AND COALESCE(entry_type, 'Expense') != 'Cash IN'", (target_date,)
            ).fetchone()[0]
            daily_cash_tot = conn.execute(
                """SELECT COALESCE(SUM(CASE WHEN entry_type='Cash IN' THEN amount ELSE 0 END),0) cash_in,
                          COALESCE(SUM(CASE WHEN COALESCE(entry_type, 'Expense')!='Cash IN' THEN amount ELSE 0 END),0) exp
                   FROM daily_expenses"""
            ).fetchone()
            tr_tot = conn.execute(
                "SELECT COALESCE(SUM(bhada_amount),0) bhada, COALESCE(SUM(diesel_expense),0) diesel, COALESCE(SUM(net_saving),0) saving FROM transport_entries"
            ).fetchone()
            present_today = conn.execute(
                "SELECT COUNT(*) FROM labour_attendance WHERE att_date = ? AND status IN ('P','H')", (target_date,)
            ).fetchone()[0]
            active_labours = conn.execute("SELECT COUNT(*) FROM labours WHERE is_active = 1").fetchone()[0]
            lab_earned = float(conn.execute("SELECT COALESCE(SUM(wage_earned),0) FROM labour_attendance").fetchone()[0])
            lab_adv = float(conn.execute("SELECT COALESCE(SUM(advance_paid),0) FROM labour_attendance").fetchone()[0])
            lab_settle = float(conn.execute("SELECT COALESCE(SUM(amount),0) FROM labour_settlements").fetchone()[0])
            mada_tot = conn.execute(
                """SELECT COALESCE(SUM(CASE WHEN entry_type='Added' THEN amount ELSE 0 END),0) added,
                          COALESCE(SUM(CASE WHEN entry_type!='Added' THEN amount ELSE 0 END),0) exp
                   FROM mada_site_entries"""
            ).fetchone()
            mods["dashboard"] = {
                "remaining_stock": opening + int(p_tot["made"]) - int(p_tot["sold"]),
                "bricks_made_total": int(p_tot["made"]),
                "bricks_sold_total": int(p_tot["sold"]),
                "cement_bags_in_total": round(float(p_tot["cem_in"]), 2),
                "cement_bags_used_total": round(float(p_tot["cem_used"]), 2),
                "remaining_cement_stock": round(opening_cement + float(p_tot["cem_in"]) - float(p_tot["cem_used"]), 2),
                "plant_sale_total": float(p_tot["sale"]),
                "plant_cost_total": float(p_tot["cost"]),
                "daily_expense_today": float(exp_today),
                "daily_cash_in": float(daily_cash_tot["cash_in"]),
                "daily_cash_balance": round(float(daily_cash_tot["cash_in"]) - float(daily_cash_tot["exp"]), 2),
                "transport_bhada": float(tr_tot["bhada"]),
                "transport_saving": float(tr_tot["saving"]),
                "present_today": int(present_today),
                "active_labours": int(active_labours),
                "labour_balance_due": round(lab_earned - (lab_adv + lab_settle), 2),
                "mada_added": float(mada_tot["added"]),
                "mada_expense": float(mada_tot["exp"]),
                "mada_balance": round(float(mada_tot["added"]) - float(mada_tot["exp"]), 2),
            }

        if "plant" in allowed_set:
            opening = _i(biz.get("opening_brick_stock") or biz.get("opening_bricks_stock"), 0)
            opening_cement = _f(biz.get("opening_cement_stock"), 0.0)
            all_p = conn.execute(
                "SELECT id, entry_date, bricks_made, labour_charge, rakhad_cost, bricks_sold, sale_amount, COALESCE(cement_bags_in, 0) AS cement_bags_in, cement_bags, cement_cost, other_expense, other_expense_detail, notes FROM plant_entries ORDER BY entry_date ASC, id ASC"
            ).fetchall()
            running = opening
            running_cement = opening_cement
            enriched = []
            tot_made = tot_sold = 0
            tot_cem_in = tot_cem_used = 0.0
            tot_cost = tot_sale = 0.0
            for r in all_p:
                cem_in = float(r["cement_bags_in"] or 0)
                cem_used = float(r["cement_bags"] or 0)
                running = running + int(r["bricks_made"]) - int(r["bricks_sold"])
                running_cement = round(running_cement + cem_in - cem_used, 2)
                tot_made += int(r["bricks_made"])
                tot_sold += int(r["bricks_sold"])
                tot_cem_in += cem_in
                tot_cem_used += cem_used
                tot_sale += float(r["sale_amount"])
                rcost = round(float(r["labour_charge"]) + float(r["rakhad_cost"]) + float(r["cement_cost"]) + float(r["other_expense"]), 2)
                tot_cost += rcost
                d = dict(r)
                d["remaining_stock"] = running
                d["remaining_cement_stock"] = running_cement
                d["total_plant_cost"] = rcost
                enriched.append(d)
            mods["plant"] = {
                "remaining_stock": running,
                "bricks_made_total": tot_made,
                "bricks_sold_total": tot_sold,
                "cement_bags_in_total": round(tot_cem_in, 2),
                "cement_bags_used_total": round(tot_cem_used, 2),
                "remaining_cement_stock": round(running_cement, 2),
                "plant_sale_total": round(tot_sale, 2),
                "plant_cost_total": round(tot_cost, 2),
                "default_making_rate_per_1000": _f(biz.get("default_making_rate_per_1000"), 800.0),
                "entries": list(reversed(enriched))[:250],
            }

        if "labour" in allowed_set:
            cum_att = {
                r["labour_id"]: dict(r)
                for r in conn.execute(
                    """SELECT labour_id,
                              SUM(CASE WHEN status='P' THEN 1 ELSE 0 END) AS p_days,
                              SUM(CASE WHEN status='H' THEN 1 ELSE 0 END) AS h_days,
                              SUM(CASE WHEN status='A' THEN 1 ELSE 0 END) AS a_days,
                              COALESCE(SUM(wage_earned), 0) AS total_earned,
                              COALESCE(SUM(advance_paid), 0) AS adv_att
                       FROM labour_attendance GROUP BY labour_id"""
                ).fetchall()
            }
            cum_set = {
                r["labour_id"]: float(r["extra_paid"])
                for r in conn.execute(
                    "SELECT labour_id, COALESCE(SUM(amount), 0) AS extra_paid FROM labour_settlements GROUP BY labour_id"
                ).fetchall()
            }
            rows = []
            for r in conn.execute(
                """SELECT l.id, l.name, l.post, l.phone, l.daily_rate,
                          COALESCE(a.status, '') AS att_status,
                          COALESCE(a.wage_earned, 0) AS wage_earned,
                          COALESCE(a.advance_paid, 0) AS advance_paid,
                          COALESCE(a.notes, '') AS att_notes
                   FROM labours l
                   LEFT JOIN labour_attendance a ON a.labour_id = l.id AND a.att_date = ?
                   WHERE l.is_active = 1
                   ORDER BY l.name""",
                (target_date,),
            ).fetchall():
                d = dict(r)
                ca = cum_att.get(r["id"], {})
                t_earn = round(float(ca.get("total_earned", 0.0)), 2)
                t_paid = round(float(ca.get("adv_att", 0.0)) + cum_set.get(r["id"], 0.0), 2)
                d["p_days"] = int(ca.get("p_days", 0) or 0)
                d["h_days"] = int(ca.get("h_days", 0) or 0)
                d["a_days"] = int(ca.get("a_days", 0) or 0)
                d["total_earned"] = t_earn
                d["total_paid"] = t_paid
                d["balance_due"] = round(t_earn - t_paid, 2)
                rows.append(d)
            mods["labour"] = {
                "date": target_date,
                "labours": rows,
            }

        if "daily_expense" in allowed_set:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, exp_date, COALESCE(entry_type, 'Expense') AS entry_type, item_detail, amount, payment_mode, notes FROM daily_expenses ORDER BY exp_date DESC, id DESC LIMIT 250"
                ).fetchall()
            ]
            tot_row = conn.execute(
                """SELECT
                   COALESCE(SUM(CASE WHEN entry_type = 'Cash IN' THEN amount ELSE 0 END), 0) AS cash_in,
                   COALESCE(SUM(CASE WHEN COALESCE(entry_type, 'Expense') != 'Cash IN' THEN amount ELSE 0 END), 0) AS expense
                   FROM daily_expenses"""
            ).fetchone()
            cash_in_total = float(tot_row["cash_in"])
            expense_total = float(tot_row["expense"])
            jcb_total = sum(
                float(r["amount"])
                for r in rows
                if r.get("entry_type") != "Cash IN"
                and ("jcb" in (r["item_detail"] or "").lower() or "जेसीबी" in (r["item_detail"] or ""))
            )
            mods["daily_expense"] = {
                "entries": rows,
                "cash_in_total": cash_in_total,
                "expense_total": expense_total,
                "cash_balance": round(cash_in_total - expense_total, 2),
                "recent_total": expense_total,
                "recent_jcb_total": jcb_total,
            }

        if "transport" in allowed_set:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, trip_date, vehicle_name, vehicle_no, diesel_expense, bhada_amount, net_saving, notes FROM transport_entries ORDER BY trip_date DESC, id DESC LIMIT 250"
                ).fetchall()
            ]
            mods["transport"] = {
                "entries": rows,
                "recent_bhada": sum(float(r["bhada_amount"]) for r in rows),
                "recent_diesel": sum(float(r["diesel_expense"]) for r in rows),
                "recent_saving": sum(float(r["net_saving"]) for r in rows),
            }

        if "mada_side" in allowed_set:
            rows = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, entry_date, entry_type, item_detail, amount, person_name, payment_mode, notes FROM mada_site_entries ORDER BY entry_date DESC, id DESC LIMIT 250"
                ).fetchall()
            ]
            tot_row = conn.execute(
                """SELECT
                   COALESCE(SUM(CASE WHEN entry_type = 'Added' THEN amount ELSE 0 END), 0) AS added,
                   COALESCE(SUM(CASE WHEN entry_type != 'Added' THEN amount ELSE 0 END), 0) AS expense
                   FROM mada_site_entries"""
            ).fetchone()
            added_val = float(tot_row["added"])
            exp_val = float(tot_row["expense"])
            mods["mada_side"] = {
                "entries": rows,
                "total_added": added_val,
                "total_expense": exp_val,
                "balance": round(added_val - exp_val, 2),
            }

        return mods


relay_manager = FirebaseRelayManager()
