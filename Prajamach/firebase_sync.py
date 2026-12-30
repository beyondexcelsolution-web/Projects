"""
Production Multi-PC + Multi-Branch + Mobile PWA Live Sync Engine for Prajamach ERP.
ARCHITECTURE:
  1. Every PC (Super Admin PC + every Branch Manager PC) runs its own full local SQLite DB
     (works fast & offline-first) + automatic local & Google Drive backups.
  2. Firebase RTDB acts as the real-time Multi-PC & Mobile sync hub:
     - /erp_sync_v2/meta/settings       -> Company invoice header, bank details & terms
     - /erp_sync_v2/common/<table>/<id> -> branches, users, categories, units, products
     - /erp_sync_v2/branches/<branch_id>/<table>/<id> -> employees, customers, vendors,
       branch_stock, stock_movements, purchases (+_items), sales (+_items),
       quotations (+_items), expenses, employee_advances, employee_attendance,
       payslips, employee_location_logs
     - /erp_sync_v2/tombstones/<id>     -> Super Admin deletions propagated cleanly to all PCs
  3. Strict Branch Scope:
     - Super Admin PC (device_sync_scope == 'ALL') syncs ALL branches in real time.
     - Branch Manager PC (device_sync_scope == '<branch_id>') syncs ONLY its own branch
       + common masters (and can log in on Day 1 even if Super Admin's laptop is OFF!).
  4. Race-Free Mobile PWA Relay (/relay/rpc_req & /relay/queue):
     - Mobile entries pulled by ANY online PC are immediately saved to SQLite AND pushed
       to /erp_sync_v2/branches/<branch_id>/... BEFORE deleting from /relay/queue/, so both
       Branch PC and Super Admin PC receive every single entry with ZERO loss or duplicates!
     - Branch PCs only answer mobile login RPCs for employees in their own branch (never
       rejecting another branch's employee).
"""

import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from config import Config
from license_service import get_license_status
from database import (
    get_db,
    get_setting,
    set_setting,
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

COMMON_TABLES = [
    "branches",
    "users",
    "product_categories",
    "units",
    "expense_categories",
    "products",
]

BRANCH_TABLES = [
    "employees",
    "customers",
    "vendors",
    "branch_stock",
    "stock_movements",
    "purchases",
    "sales",
    "quotations",
    "expenses",
    "employee_advances",
    "employee_attendance",
    "payslips",
    "employee_location_logs",
]

CHILD_ITEM_TABLES = {
    "purchases": ("purchase_items", "purchase_id"),
    "sales": ("sale_items", "sale_id"),
    "quotations": ("quotation_items", "quotation_id"),
}

SYNCED_SETTINGS_KEYS = [
    "company_name",
    "company_tagline",
    "pwa_public_url",
    "company_sim_number",
    "whatsapp_phone_number_id",
    "whatsapp_access_token",
    "invoice_company_name",
    "invoice_company_address",
    "invoice_company_mobile",
    "invoice_company_gstin",
    "invoice_company_pan",
    "invoice_stamp_city",
    "invoice_bank_name_holder",
    "invoice_bank_acc_no",
    "invoice_bank_ifsc",
    "invoice_bank_name",
    "invoice_bank_branch",
    "invoice_default_terms",
    "invoice_default_warranty",
]


def _safe_key(raw: str) -> str:
    """Sanitize key for Firebase RTDB path segment (no . $ # [ ] /)."""
    return re.sub(r"[.$#\[\]/\s]+", "_", str(raw or "").strip())


def _rtdb_request(base_url: str, path: str, method: str = "GET", payload: Any = None, timeout: int = 12) -> Any:
    url = base_url.rstrip("/") + "/" + path.lstrip("/")
    if not url.endswith(".json"):
        url += ".json"
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, default=str).encode("utf-8")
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
    """Multi-PC Multi-Branch Live Sync + Mobile PWA Relay Engine."""

    def __init__(self):
        self._lock = threading.Lock()
        self._bg_started = False
        self._last_heartbeat = 0.0
        self._last_gc = 0.0
        self._last_erp_sync = 0.0
        self._last_error = ""
        self._processed_total = 0
        self._table_cols_cache: Dict[str, List[str]] = {}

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

    def get_device_scope(self, conn=None) -> str:
        """Return 'ALL' for Super Admin PC or '<branch_id>' for Branch Manager PC."""
        own = conn is None
        if own:
            conn = get_db()
        try:
            sc = get_setting(conn, "device_sync_scope", "").strip()
            return sc or "ALL"
        finally:
            if own:
                conn.close()

    def set_device_scope(self, scope: str):
        conn = get_db()
        try:
            set_setting(conn, "device_sync_scope", (scope or "ALL").strip())
            conn.commit()
        finally:
            conn.close()

    def detect_mode(self) -> Tuple[str, str]:
        url = self.get_rtdb_url()
        if url:
            extra = f" | Last error: {self._last_error}" if self._last_error else ""
            sc = self.get_device_scope()
            scope_lbl = "All Branches (Super Admin)" if sc == "ALL" else f"Branch Scope ({sc})"
            return (
                "rtdb_multi_pc",
                f"Multi-PC + Mobile Live Sync Active [{scope_lbl}] -> {url} (Synced: {self._processed_total}){extra}",
            )
        return ("unconfigured", "Firebase Realtime Database URL not set — running local-only mode.")

    def _get_table_cols(self, conn, table: str) -> List[str]:
        if table not in self._table_cols_cache:
            cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            self._table_cols_cache[table] = cols
        return self._table_cols_cache[table]

    # ------------------------------------------------------------------
    # FAST AUTH & MASTER PULL (CALLED ON LOGIN FOR BRAND-NEW BRANCH PCs!)
    # ------------------------------------------------------------------
    def pull_auth_masters_now(self) -> bool:
        """Immediately pull branches & users from RTDB so a new Branch PC can log in on Day 1."""
        rtdb_url = self.get_rtdb_url()
        if not rtdb_url:
            return False
        try:
            branches_node = _rtdb_request(rtdb_url, "erp_sync_v2/common/branches", method="GET", timeout=10)
            users_node = _rtdb_request(rtdb_url, "erp_sync_v2/common/users", method="GET", timeout=10)
            tomb_node = _rtdb_request(rtdb_url, "erp_sync_v2/tombstones", method="GET", timeout=10)
            conn = get_db()
            try:
                conn.execute("PRAGMA foreign_keys = OFF")
                if isinstance(branches_node, dict):
                    self._merge_table_dict(conn, "branches", branches_node)
                if isinstance(users_node, dict):
                    self._merge_table_dict(conn, "users", users_node)
                if isinstance(tomb_node, dict):
                    self._apply_remote_tombstones(conn, tomb_node, only_tables={"branches", "users"})
                conn.commit()
                conn.execute("PRAGMA foreign_keys = ON")
                return True
            finally:
                conn.close()
        except Exception as exc:
            self._last_error = f"Auth pull: {exc}"
            return False

    # ------------------------------------------------------------------
    # BACKGROUND LOOP & INSTANT ASYNC PUSH TRIGGER
    # ------------------------------------------------------------------
    def start_background_sync(self, interval_seconds: float = 2.5):
        if self._bg_started:
            return
        self._bg_started = True
        self._poll_interval = max(1.0, float(interval_seconds or 2.5))
        t = threading.Thread(target=self._loop, name="prajamach-multi-pc-sync", daemon=True)
        t.start()

    def trigger_quick_push(self):
        """Non-blocking background trigger right after saving/editing/deleting any ERP record."""
        def _run():
            try:
                self.sync_now(direction="push")
            except Exception:
                pass
        threading.Thread(target=_run, name="prajamach-quick-push", daemon=True).start()

    def trigger_full_sync_async(self):
        """Non-blocking full pull+push trigger (called right after login)."""
        def _run():
            try:
                self.sync_now(direction="both")
            except Exception:
                pass
        threading.Thread(target=_run, name="prajamach-login-sync", daemon=True).start()

    def _loop(self):
        time.sleep(1.5)
        interval = getattr(self, "_poll_interval", 2.5)
        while True:
            try:
                now = time.time()
                # Fast poll mobile relay every interval; full multi-PC sync every 6s
                do_erp = (now - self._last_erp_sync) >= 6.0
                self.sync_now(direction="both" if do_erp else "relay")
                if do_erp:
                    self._last_erp_sync = time.time()
            except Exception:
                pass
            time.sleep(interval)

    # ------------------------------------------------------------------
    # CORE SYNC ORCHESTRATOR
    # ------------------------------------------------------------------
    def sync_now(self, direction: str = "both") -> Dict[str, Any]:
        rtdb_url = self.get_rtdb_url()
        if not rtdb_url:
            return {"ok": False, "mode": "unconfigured", "pushed": 0, "pulled": 0, "message": "RTDB URL not configured."}

        if not self._lock.acquire(blocking=False):
            return {"ok": True, "mode": "rtdb_multi_pc", "pushed": 0, "pulled": 0, "message": "Sync already running."}

        pushed_total = 0
        pulled_total = 0
        rpc_handled = 0
        queue_drained = 0
        try:
            now = time.time()
            # 1. Heartbeat (every 15s)
            if now - self._last_heartbeat >= 15:
                try:
                    _rtdb_request(rtdb_url, "relay/heartbeat", method="PUT", payload={"ts": int(now), "status": "online"})
                    self._last_heartbeat = now
                except Exception:
                    pass

            # 2. Mobile PWA Live RPC Handshakes (Login / Refresh)
            rpc_reqs = _rtdb_request(rtdb_url, "relay/rpc_req", method="GET")
            if isinstance(rpc_reqs, dict):
                scope = self.get_device_scope()
                for req_id, req_data in list(rpc_reqs.items()):
                    if not isinstance(req_data, dict):
                        _rtdb_request(rtdb_url, f"relay/rpc_req/{req_id}", method="DELETE")
                        continue
                    res = self._handle_rpc(req_data, device_scope=scope)
                    if res is None:
                        # Belongs to another branch — leave untouched for that Branch PC or Super Admin PC!
                        continue
                    res["_ts"] = int(time.time())
                    _rtdb_request(rtdb_url, f"relay/rpc_res/{req_id}", method="PUT", payload=res)
                    _rtdb_request(rtdb_url, f"relay/rpc_req/{req_id}", method="DELETE")
                    rpc_handled += 1

            # 3. Mobile PWA Offline/Live Transaction Queue
            #    Save to local SQLite AND push to /erp_sync_v2/branches/... BEFORE deleting from queue!
            q_items = _rtdb_request(rtdb_url, "relay/queue", method="GET")
            if isinstance(q_items, dict):
                scope = self.get_device_scope()
                ordered = sorted(
                    q_items.items(),
                    key=lambda kv: int(kv[1].get("_ts", 0)) if isinstance(kv[1], dict) else 0,
                )
                for tx_id, tx_data in ordered:
                    if not isinstance(tx_data, dict):
                        _rtdb_request(rtdb_url, f"relay/queue/{tx_id}", method="DELETE")
                        continue
                    res = self._handle_queue_tx(tx_id, tx_data, device_scope=scope)
                    if res is None:
                        # Belongs to another branch — skip so the owning PC / Super Admin PC processes it
                        continue
                    # Immediately push newly created local records to /erp_sync BEFORE deleting queue item!
                    if res.get("ok"):
                        pushed_total += self._push_pending_records(rtdb_url)
                    ack = {"ok": bool(res.get("ok")), "tx_id": tx_id, "info": res, "_ts": int(time.time())}
                    _rtdb_request(rtdb_url, f"relay/ack/{tx_id}", method="PUT", payload=ack)
                    _rtdb_request(rtdb_url, f"relay/queue/{tx_id}", method="DELETE")
                    if res.get("ok"):
                        queue_drained += 1

            # 4. Multi-PC ERP Push (pending rows + tombstones + settings)
            if direction in ("both", "push"):
                pushed_total += self._push_pending_records(rtdb_url)

            # 5. Multi-PC ERP Pull (common masters + scoped branch data + tombstones + settings)
            if direction in ("both", "pull"):
                pulled_total += self._pull_remote_records(rtdb_url)

            # 6. Periodic Garbage Collection of old relay responses (> 60s)
            if now - self._last_gc >= 60:
                self._gc_ephemeral(rtdb_url, "relay/rpc_res", max_age_sec=60)
                self._gc_ephemeral(rtdb_url, "relay/ack", max_age_sec=90)
                self._last_gc = now

            self._processed_total += (pushed_total + pulled_total + queue_drained)
            self._last_error = ""

            if pushed_total or pulled_total or rpc_handled or queue_drained:
                msg = f"Synced: {pushed_total} pushed, {pulled_total} pulled, {queue_drained} mobile tx, {rpc_handled} mobile logins."
                conn = get_db()
                try:
                    conn.execute(
                        "INSERT INTO sync_logs (id, direction, status, pushed_count, pulled_count, message, created_at) VALUES (?, 'multi_pc', 'SUCCESS', ?, ?, ?, ?)",
                        (new_id("sync"), pushed_total + rpc_handled, pulled_total + queue_drained, msg, utc_now()),
                    )
                    conn.commit()
                finally:
                    conn.close()
            else:
                msg = "All PCs & Mobile App are up to date."

            return {
                "ok": True,
                "mode": "rtdb_multi_pc",
                "pushed": pushed_total,
                "pulled": pulled_total + queue_drained,
                "message": msg,
            }
        except Exception as exc:
            err = str(exc)
            self._last_error = err
            return {"ok": False, "mode": "rtdb_multi_pc", "pushed": pushed_total, "pulled": pulled_total, "message": err}
        finally:
            self._lock.release()

    # ------------------------------------------------------------------
    # MULTI-PC PUSH ENGINE
    # ------------------------------------------------------------------
    def _push_pending_records(self, rtdb_url: str) -> int:
        pushed = 0
        conn = get_db()
        try:
            # 1. Push Common Master Tables
            for tbl in COMMON_TABLES:
                rows = conn.execute(f"SELECT * FROM {tbl} WHERE sync_status = 'pending'").fetchall()
                for row in rows:
                    d = dict(row)
                    d["sync_status"] = "synced"
                    rk = _safe_key(d["id"])
                    _rtdb_request(rtdb_url, f"erp_sync_v2/common/{tbl}/{rk}", method="PUT", payload=d)
                    conn.execute(f"UPDATE {tbl} SET sync_status = 'synced' WHERE id = ?", (d["id"],))
                    pushed += 1

            # 2. Push Branch-Scoped Tables (attach nested _items for bills/quotations)
            for tbl in BRANCH_TABLES:
                rows = conn.execute(f"SELECT * FROM {tbl} WHERE sync_status = 'pending'").fetchall()
                for row in rows:
                    d = dict(row)
                    bid = _safe_key(d.get("branch_id") or "")
                    if not bid:
                        conn.execute(f"UPDATE {tbl} SET sync_status = 'synced' WHERE id = ?", (d["id"],))
                        continue
                    if tbl in CHILD_ITEM_TABLES:
                        child_tbl, fk_col = CHILD_ITEM_TABLES[tbl]
                        c_rows = conn.execute(f"SELECT * FROM {child_tbl} WHERE {fk_col} = ?", (d["id"],)).fetchall()
                        d["_items"] = [dict(cr) for cr in c_rows]
                    d["sync_status"] = "synced"
                    rk = _safe_key(d["id"])
                    _rtdb_request(rtdb_url, f"erp_sync_v2/branches/{bid}/{tbl}/{rk}", method="PUT", payload=d)
                    conn.execute(f"UPDATE {tbl} SET sync_status = 'synced' WHERE id = ?", (d["id"],))
                    pushed += 1

            # 3. Push Tombstones (Super Admin deletes) & remove remote nodes cleanly
            tombs = conn.execute("SELECT * FROM sync_tombstones WHERE sync_status = 'pending'").fetchall()
            for t in tombs:
                td = dict(t)
                tk = _safe_key(td["id"])
                _rtdb_request(
                    rtdb_url,
                    f"erp_sync_v2/tombstones/{tk}",
                    method="PUT",
                    payload={
                        "id": td["id"],
                        "table_name": td["table_name"],
                        "record_id": td["record_id"],
                        "branch_id": td["branch_id"],
                        "deleted_at": td["deleted_at"],
                    },
                )
                # Also delete remote record node so new PCs don't even download deleted records
                rk = _safe_key(td["record_id"])
                if td["table_name"] in COMMON_TABLES:
                    try:
                        _rtdb_request(rtdb_url, f"erp_sync_v2/common/{td['table_name']}/{rk}", method="DELETE")
                    except Exception:
                        pass
                elif td["table_name"] in BRANCH_TABLES and td["branch_id"]:
                    try:
                        _rtdb_request(rtdb_url, f"erp_sync_v2/branches/{_safe_key(td['branch_id'])}/{td['table_name']}/{rk}", method="DELETE")
                    except Exception:
                        pass
                conn.execute("UPDATE sync_tombstones SET sync_status = 'synced' WHERE id = ?", (td["id"],))
                pushed += 1

            # 4. Push Company / Invoice Settings if marked dirty
            if get_setting(conn, "_settings_sync_pending", "") == "1":
                payload = {}
                for k in SYNCED_SETTINGS_KEYS:
                    row = conn.execute("SELECT value, updated_at FROM app_settings WHERE key = ?", (k,)).fetchone()
                    if row:
                        payload[k] = {"value": row["value"] or "", "updated_at": row["updated_at"] or utc_now()}
                if payload:
                    _rtdb_request(rtdb_url, "erp_sync_v2/meta/settings", method="PUT", payload=payload)
                set_setting(conn, "_settings_sync_pending", "0")
                pushed += 1

            conn.commit()
        finally:
            conn.close()
        return pushed

    # ------------------------------------------------------------------
    # MULTI-PC PULL ENGINE (LAST-WRITE-WINS BY updated_at + TOMBSTONES)
    # ------------------------------------------------------------------
    def _pull_remote_records(self, rtdb_url: str) -> int:
        pulled = 0
        conn = get_db()
        try:
            scope = self.get_device_scope(conn)
            conn.execute("PRAGMA foreign_keys = OFF")

            # 1. Pull Shared Company / Invoice Settings
            meta_settings = _rtdb_request(rtdb_url, "erp_sync_v2/meta/settings", method="GET")
            if isinstance(meta_settings, dict):
                for k, obj in meta_settings.items():
                    if k not in SYNCED_SETTINGS_KEYS or not isinstance(obj, dict):
                        continue
                    r_val = str(obj.get("value") or "")
                    r_ts = str(obj.get("updated_at") or "")
                    loc = conn.execute("SELECT value, updated_at FROM app_settings WHERE key = ?", (k,)).fetchone()
                    if not loc or (r_ts and r_ts > (loc["updated_at"] or "")):
                        conn.execute(
                            "INSERT OR REPLACE INTO app_settings (key, value, updated_at) VALUES (?, ?, ?)",
                            (k, r_val, r_ts or utc_now()),
                        )

            # 2. Pull Common Master Tables (branches, users, categories, units, products)
            common_node = _rtdb_request(rtdb_url, "erp_sync_v2/common", method="GET")
            if isinstance(common_node, dict):
                for tbl in COMMON_TABLES:
                    tbl_dict = common_node.get(tbl)
                    if isinstance(tbl_dict, dict):
                        pulled += self._merge_table_dict(conn, tbl, tbl_dict)

            # 3. Pull Branch-Scoped Data (ALL branches for Super Admin; ONLY own branch for Branch Manager!)
            if scope == "ALL":
                all_br = _rtdb_request(rtdb_url, "erp_sync_v2/branches", method="GET")
                if isinstance(all_br, dict):
                    for _br_key, br_tables in all_br.items():
                        if not isinstance(br_tables, dict):
                            continue
                        for tbl in BRANCH_TABLES:
                            tbl_dict = br_tables.get(tbl)
                            if isinstance(tbl_dict, dict):
                                pulled += self._merge_table_dict(conn, tbl, tbl_dict)
            else:
                br_tables = _rtdb_request(rtdb_url, f"erp_sync_v2/branches/{_safe_key(scope)}", method="GET")
                if isinstance(br_tables, dict):
                    for tbl in BRANCH_TABLES:
                        tbl_dict = br_tables.get(tbl)
                        if isinstance(tbl_dict, dict):
                            pulled += self._merge_table_dict(conn, tbl, tbl_dict)

            # 4. Apply Remote Tombstones (Super Admin deletes)
            tomb_node = _rtdb_request(rtdb_url, "erp_sync_v2/tombstones", method="GET")
            if isinstance(tomb_node, dict):
                pulled += self._apply_remote_tombstones(conn, tomb_node)

            conn.commit()
            conn.execute("PRAGMA foreign_keys = ON")
        finally:
            conn.close()
        return pulled

    def _merge_table_dict(self, conn, table: str, remote_dict: Dict[str, Any]) -> int:
        cols = self._get_table_cols(conn, table)
        col_set = set(cols)
        ts_col = "updated_at" if "updated_at" in col_set else ("captured_at" if "captured_at" in col_set else "created_at")
        has_sync = "sync_status" in col_set
        merged = 0

        for _k, rec in remote_dict.items():
            if not isinstance(rec, dict) or not rec.get("id"):
                continue
            rid = str(rec["id"])

            # Check if locally deleted more recently via tombstone
            tomb = conn.execute(
                "SELECT deleted_at FROM sync_tombstones WHERE table_name = ? AND record_id = ?",
                (table, rid),
            ).fetchone()
            rem_ts = str(rec.get(ts_col) or rec.get("created_at") or "")
            if tomb and (tomb["deleted_at"] or "") >= rem_ts:
                continue

            # Compare timestamps (Last-Write-Wins)
            existing = conn.execute(f"SELECT {ts_col} FROM {table} WHERE id = ?", (rid,)).fetchone()
            if existing:
                loc_ts = str(existing[0] or "")
                if loc_ts >= rem_ts:
                    continue

            # Prepare safe upsert matching exact local columns
            insert_cols = [c for c in cols if (c in rec or c == "sync_status")]
            if "id" not in insert_cols:
                continue
            vals = []
            for c in insert_cols:
                if c == "sync_status":
                    vals.append("synced")
                else:
                    vals.append(rec.get(c))

            placeholders = ", ".join(["?"] * len(insert_cols))
            col_list = ", ".join(insert_cols)
            try:
                conn.execute(f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})", vals)
            except Exception:
                # Handle unique-key collisions (e.g. same username/code/branch+product created independently on 2 PCs)
                if table == "users" and rec.get("username"):
                    conn.execute("DELETE FROM users WHERE LOWER(username) = LOWER(?) AND id != ?", (rec["username"], rid))
                    conn.execute(f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})", vals)
                elif table == "branch_stock" and rec.get("branch_id") and rec.get("product_id"):
                    conn.execute(
                        "DELETE FROM branch_stock WHERE branch_id = ? AND product_id = ? AND id != ?",
                        (rec["branch_id"], rec["product_id"], rid),
                    )
                    conn.execute(f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})", vals)
                elif table == "employee_attendance" and rec.get("employee_id") and rec.get("att_date"):
                    conn.execute(
                        "DELETE FROM employee_attendance WHERE employee_id = ? AND att_date = ? AND id != ?",
                        (rec["employee_id"], rec["att_date"], rid),
                    )
                    conn.execute(f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})", vals)
                elif table == "payslips" and rec.get("employee_id") and rec.get("pay_month"):
                    conn.execute(
                        "DELETE FROM payslips WHERE employee_id = ? AND pay_month = ? AND id != ?",
                        (rec["employee_id"], rec["pay_month"], rid),
                    )
                    conn.execute(f"INSERT OR REPLACE INTO {table} ({col_list}) VALUES ({placeholders})", vals)
                else:
                    continue

            # Replace nested child items for purchases / sales / quotations atomically
            if table in CHILD_ITEM_TABLES and isinstance(rec.get("_items"), list):
                child_tbl, fk_col = CHILD_ITEM_TABLES[table]
                child_cols = self._get_table_cols(conn, child_tbl)
                conn.execute(f"DELETE FROM {child_tbl} WHERE {fk_col} = ?", (rid,))
                for it in rec["_items"]:
                    if not isinstance(it, dict) or not it.get("id"):
                        continue
                    c_ins = [c for c in child_cols if c in it]
                    c_vals = [it.get(c) for c in c_ins]
                    conn.execute(
                        f"INSERT OR REPLACE INTO {child_tbl} ({', '.join(c_ins)}) VALUES ({', '.join(['?']*len(c_ins))})",
                        c_vals,
                    )

            merged += 1
        return merged

    def _apply_remote_tombstones(self, conn, tomb_dict: Dict[str, Any], only_tables: Optional[set] = None) -> int:
        applied = 0
        valid_tables = set(COMMON_TABLES) | set(BRANCH_TABLES)
        for _k, t in tomb_dict.items():
            if not isinstance(t, dict):
                continue
            tbl = str(t.get("table_name") or "")
            rid = str(t.get("record_id") or "")
            del_at = str(t.get("deleted_at") or "")
            tid = str(t.get("id") or f"{tbl}__{rid}")
            if tbl not in valid_tables or not rid:
                continue
            if only_tables and tbl not in only_tables:
                continue

            # Store tombstone locally as synced
            conn.execute(
                "INSERT OR IGNORE INTO sync_tombstones (id, table_name, record_id, branch_id, deleted_at, sync_status) VALUES (?, ?, ?, ?, ?, 'synced')",
                (tid, tbl, rid, str(t.get("branch_id") or ""), del_at),
            )
            cols = self._get_table_cols(conn, tbl)
            ts_col = "updated_at" if "updated_at" in cols else ("captured_at" if "captured_at" in cols else "created_at")
            row = conn.execute(f"SELECT {ts_col} FROM {tbl} WHERE id = ?", (rid,)).fetchone()
            if row and (str(row[0] or "") <= del_at):
                if tbl in CHILD_ITEM_TABLES:
                    child_tbl, fk_col = CHILD_ITEM_TABLES[tbl]
                    conn.execute(f"DELETE FROM {child_tbl} WHERE {fk_col} = ?", (rid,))
                conn.execute(f"DELETE FROM {tbl} WHERE id = ?", (rid,))
                applied += 1
        return applied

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
    # MOBILE PWA LIVE RPC HANDLERS (BRANCH-AWARE SO BRANCH PCs NEVER CLASH!)
    # ------------------------------------------------------------------
    def _handle_rpc(self, data: Dict[str, Any], device_scope: str = "ALL") -> Optional[Dict[str, Any]]:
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
                    # If this is a Branch Manager PC, employee may belong to ANOTHER branch -> skip!
                    if device_scope != "ALL":
                        return None
                    return {"ok": False, "error": "Employee ID not found or inactive."}

                expected = hash_pwa_password(emp["emp_code"], password)
                if expected != emp["pwa_pass_hash"]:
                    return {"ok": False, "error": "Invalid password."}

                is_sales_emp = (emp["staff_type"] == "Field Sales Executive")
                if is_sales_emp and (lat is None or lng is None):
                    return {"ok": False, "error": "Device Location/GPS must be ON for Sales Executive login."}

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
                if not emp:
                    if device_scope != "ALL":
                        return None
                    return {"ok": False, "error": "Session expired. Please login again."}
                if emp["pwa_pass_hash"] != token:
                    return {"ok": False, "error": "Session expired. Please login again."}
                return self._build_employee_bundle(conn, emp, include_login_meta=False)

            return {"ok": False, "error": f"Unknown action: {action}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            conn.close()

    def _build_employee_bundle(self, conn, emp, include_login_meta: bool = True) -> Dict[str, Any]:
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
            "company_name": get_setting(conn, "company_name", "Prajamach Global Solution"),
            "categories": cats,
            "products": products,
            "expenses": rows,
            "advances": advances,
            "wallet": wallet,
            "today_attendance": today_att,
            "month_sales": m_sales,
            "est_incentive": est_inc,
        }
        if include_login_meta:
            res["employee"] = {
                "id": emp["id"],
                "emp_code": emp["emp_code"],
                "full_name": emp["full_name"],
                "staff_type": emp["staff_type"],
                "is_sales": emp["staff_type"] == "Field Sales Executive",
                "designation": emp["designation"],
                "phone": emp["phone"],
                "assigned_sim_number": emp["assigned_sim_number"] or "",
                "branch_id": emp["branch_id"],
                "branch_code": emp["branch_code"],
                "branch_name": emp["branch_name"],
                "monthly_budget": emp["monthly_budget"],
                "base_salary": emp["base_salary"],
                "incentive_percent": emp["incentive_percent"],
                "token": emp["pwa_pass_hash"],
                "check_in_time": today_att["check_in_time"],
            }
        return res

    # ------------------------------------------------------------------
    # MOBILE QUEUE TRANSACTION PROCESSOR (IDEMPOTENT + BRANCH-AWARE)
    # ------------------------------------------------------------------
    def _handle_queue_tx(self, tx_id: str, data: Dict[str, Any], device_scope: str = "ALL") -> Optional[Dict[str, Any]]:
        tx_type = str(data.get("type") or "").strip().lower()
        emp_id = str(data.get("employee_id") or "").strip()
        token = str(data.get("token") or "").strip()

        conn = get_db()
        try:
            emp = conn.execute(
                "SELECT e.*, b.code AS branch_code, b.name AS branch_name FROM employees e JOIN branches b ON e.branch_id = b.id WHERE e.id = ? AND e.is_active = 1",
                (emp_id,),
            ).fetchone()
            if not emp:
                if device_scope != "ALL":
                    return None  # Another branch's employee -> skip!
                return {"ok": False, "error": "Unauthorized employee."}
            if emp["pwa_pass_hash"] != token:
                return {"ok": False, "error": "Unauthorized employee."}

            is_sales = (emp["staff_type"] == "Field Sales Executive")
            now = utc_now()

            if tx_type == "expense":
                exp_id = str(data.get("id") or tx_id).strip()
                existing = conn.execute("SELECT id, expense_no FROM expenses WHERE id = ?", (exp_id,)).fetchone()
                if existing:
                    return {"ok": True, "id": existing["id"], "expense_no": existing["expense_no"], "wallet": get_employee_wallet(conn, emp_id)}

                amount = float(data.get("amount") or 0)
                if amount <= 0:
                    return {"ok": False, "error": "Amount must be > 0."}
                lat = data.get("latitude") if is_sales else None
                lng = data.get("longitude") if is_sales else None
                gps_acc = float(data.get("accuracy") or 0) if is_sales else 0.0
                loc_str = str(data.get("location") or "").strip()
                if not loc_str and lat is not None and lng is not None:
                    loc_str = f"GPS: {float(lat):.5f}, {float(lng):.5f}"

                cat_id = data.get("category_id") or None
                cat_name = str(data.get("category_name") or "").strip()
                if cat_id and not cat_name:
                    cr = conn.execute("SELECT name FROM expense_categories WHERE id = ?", (cat_id,)).fetchone()
                    cat_name = cr["name"] if cr else "Field Expense"

                exp_no = next_sequence_no(conn, "expenses", "expense_no", "EXP", emp["branch_code"])
                receipt_data = str(data.get("receipt_data") or "")[:350000]
                conn.execute(
                    """INSERT INTO expenses
                       (id, expense_no, branch_id, employee_id, category_id, category_name, expense_date, amount, payment_mode, description, location, latitude, longitude, gps_accuracy, receipt_data, source, status, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'FIELD_PWA', 'Pending', ?, ?, 'pending')""",
                    (
                        exp_id, exp_no, emp["branch_id"], emp["id"], cat_id, cat_name or "Field Expense",
                        str(data.get("expense_date") or today_str()), round(amount, 2),
                        str(data.get("payment_mode") or "Cash"), str(data.get("description") or "").strip(),
                        loc_str, float(lat) if lat is not None else None, float(lng) if lng is not None else None, gps_acc,
                        receipt_data, now, now,
                    ),
                )
                if is_sales and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "EXPENSE_SUBMIT", float(lat), float(lng), gps_acc, loc_str, exp_no)
                conn.commit()
                return {"ok": True, "id": exp_id, "expense_no": exp_no, "wallet": get_employee_wallet(conn, emp_id)}

            if tx_type == "spot_sale":
                sale_id = str(data.get("id") or tx_id).strip()
                existing = conn.execute("SELECT id, bill_no, total_amount FROM sales WHERE id = ?", (sale_id,)).fetchone()
                if existing:
                    return {"ok": True, "sale_id": existing["id"], "bill_no": existing["bill_no"], "total_amount": existing["total_amount"]}

                cust_name = str(data.get("customer_name") or "").strip()
                cust_phone = str(data.get("customer_phone") or "").strip()
                cust_addr = str(data.get("customer_address") or "").strip()
                items_in = data.get("items") or []
                if not cust_name or not cust_phone or not items_in:
                    return {"ok": False, "error": "Customer name, phone and items are required."}

                cust = conn.execute("SELECT id FROM customers WHERE branch_id = ? AND phone = ?", (emp["branch_id"], cust_phone)).fetchone()
                if cust:
                    cust_id = cust["id"]
                    if cust_addr:
                        conn.execute("UPDATE customers SET address=?, updated_at=?, sync_status='pending' WHERE id=?", (cust_addr, now, cust_id))
                else:
                    cust_id = new_id("cust")
                    conn.execute(
                        "INSERT INTO customers (id, branch_id, name, phone, address, city, is_active, created_at, updated_at, sync_status) VALUES (?, ?, ?, ?, ?, '', 1, ?, ?, 'pending')",
                        (cust_id, emp["branch_id"], cust_name, cust_phone, cust_addr, now, now),
                    )

                subtotal, tax_total = 0.0, 0.0
                parsed = []
                for it in items_in:
                    pid = str(it.get("product_id") or "").strip()
                    qty = float(it.get("quantity") or 0)
                    if not pid or qty <= 0:
                        continue
                    pr = conn.execute(
                        "SELECT p.*, COALESCE(u.short_name, 'PCS') AS unit_short FROM products p LEFT JOIN units u ON p.unit_id = u.id WHERE p.id = ?",
                        (pid,),
                    ).fetchone()
                    if not pr:
                        continue
                    rate = float(it.get("unit_price") or pr["sale_price"] or 0)
                    gst = float(pr["gst_rate"] or 0)
                    base = round(qty * rate, 2)
                    tax = round(base * gst / 100.0, 2)
                    lt = round(base + tax, 2)
                    subtotal += base
                    tax_total += tax
                    parsed.append((pr, qty, rate, gst, tax, lt))

                if not parsed:
                    return {"ok": False, "error": "No valid products selected."}

                grand = round(subtotal + tax_total, 2)
                paid = float(data.get("paid_amount") if data.get("paid_amount") is not None else grand)
                pay_mode = str(data.get("payment_mode") or "Cash")
                pay_status = "Paid" if paid >= grand else ("Partial" if paid > 0 else "Pending")
                bill_no = next_sequence_no(conn, "sales", "bill_no", "SPOT", emp["branch_code"])
                bill_date = str(data.get("bill_date") or today_str())
                lat = data.get("latitude") if is_sales else None
                lng = data.get("longitude") if is_sales else None

                cname = get_setting(conn, "company_name", "Prajamach Global Solution")
                phone_id = get_setting(conn, "whatsapp_phone_number_id", "").strip()
                wa_token = get_setting(conn, "whatsapp_access_token", "").strip()
                sim_no = emp["assigned_sim_number"] or get_setting(conn, "company_sim_number", "")
                bill_dict = {"bill_no": bill_no, "bill_date": bill_date, "subtotal": subtotal, "tax_amount": tax_total, "discount": 0, "total_amount": grand, "paid_amount": paid, "payment_mode": pay_mode, "payment_status": pay_status}
                items_dicts = [{"product_name": p["name"], "unit_name": p["unit_short"], "quantity": q, "unit_price": r, "line_total": lt} for p, q, r, g, t, lt in parsed]
                msg_text = format_spot_invoice_message(cname, emp["branch_name"], bill_dict, {"name": cust_name, "address": cust_addr}, items_dicts, sales_exec=f"{emp['full_name']} ({emp['emp_code']})", company_sim=sim_no)
                api_ok, _ = send_via_whatsapp_cloud_api(phone_id, wa_token, cust_phone, msg_text)
                wa_status = "Sent via API" if api_ok else "Ready (SIM/WA)"

                conn.execute(
                    """INSERT INTO sales (id, bill_no, branch_id, customer_id, employee_id, bill_date, subtotal, tax_amount, discount, total_amount, paid_amount, paid_date, payment_mode, payment_status, source, latitude, longitude, whatsapp_status, notes, created_by, created_at, updated_at, sync_status)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 'FIELD_SPOT', ?, ?, ?, ?, ?, ?, ?, 'pending')""",
                    (sale_id, bill_no, emp["branch_id"], cust_id, emp["id"], bill_date, round(subtotal, 2), round(tax_total, 2), grand, round(paid, 2), bill_date, pay_mode, pay_status, float(lat) if lat is not None else None, float(lng) if lng is not None else None, wa_status, f"Spot Sale by {emp['emp_code']}", emp["emp_code"], now, now),
                )
                for p, q, r, g, t, lt in parsed:
                    conn.execute(
                        "INSERT INTO sale_items (id, sale_id, product_id, product_name, hsn_code, unit_name, quantity, unit_price, gst_rate, tax_amount, line_total) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (new_id("si"), sale_id, p["id"], p["name"], p["hsn_code"], p["unit_short"], q, r, g, t, lt),
                    )
                    adjust_branch_stock(conn, emp["branch_id"], p["id"], q, "OUT", "FIELD_SPOT_SALE", reference_id=sale_id, reference_no=bill_no, unit_price=r, notes=f"Spot Sale {bill_no}", created_by=emp["emp_code"], movement_date=bill_date)

                if is_sales and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "SPOT_SALE", float(lat), float(lng), float(data.get("accuracy") or 0), cust_addr or f"Shop: {cust_name}", bill_no)
                conn.commit()
                links = build_dispatch_links(cust_phone, msg_text)
                return {"ok": True, "sale_id": sale_id, "bill_no": bill_no, "total_amount": grand, "whatsapp_status": wa_status, "whatsapp_url": links["whatsapp_url"], "sms_url": links["sms_url"]}

            if tx_type == "gps_ping":
                if not is_sales:
                    return {"ok": True, "skipped": True}
                lat, lng = data.get("latitude"), data.get("longitude")
                if lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], str(data.get("event_type") or "LIVE_PING")[:30], float(lat), float(lng), float(data.get("accuracy") or 0), str(data.get("address") or ""), "ACTIVE")
                    conn.commit()
                return {"ok": True}

            if tx_type == "checkin":
                t_day = str(data.get("att_date") or today_str())
                cin_t = str(data.get("check_in_time") or now_time_str())
                lat = float(data["latitude"]) if (is_sales and data.get("latitude") is not None) else None
                lng = float(data["longitude"]) if (is_sales and data.get("longitude") is not None) else None
                loc = str(data.get("address") or "").strip() or ("GPS Check-In" if is_sales else "Office / App Check-In")
                existing = conn.execute("SELECT id, check_in_time FROM employee_attendance WHERE employee_id = ? AND att_date = ?", (emp_id, t_day)).fetchone()
                if existing:
                    if not existing["check_in_time"]:
                        conn.execute(
                            "UPDATE employee_attendance SET check_in_time=?, check_in_lat=?, check_in_lng=?, check_in_location=?, status='Present', updated_at=?, sync_status='pending' WHERE id=?",
                            (cin_t, lat, lng, loc, now, existing["id"]),
                        )
                    else:
                        cin_t = existing["check_in_time"]
                else:
                    conn.execute(
                        """INSERT INTO employee_attendance (id, branch_id, employee_id, att_date, check_in_time, check_in_lat, check_in_lng, check_in_location, status, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Present', ?, 'pending')""",
                        (new_id("att"), emp["branch_id"], emp_id, t_day, cin_t, lat, lng, loc, now),
                    )
                if is_sales and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "CHECKIN_GPS", lat, lng, float(data.get("accuracy") or 0), loc, "CHECKIN")
                conn.commit()
                return {"ok": True, "check_in_time": cin_t}

            if tx_type == "checkout":
                t_day = str(data.get("att_date") or today_str())
                out_t = str(data.get("check_out_time") or now_time_str())
                lat = float(data["latitude"]) if (is_sales and data.get("latitude") is not None) else None
                lng = float(data["longitude"]) if (is_sales and data.get("longitude") is not None) else None
                existing = conn.execute("SELECT id FROM employee_attendance WHERE employee_id = ? AND att_date = ?", (emp_id, t_day)).fetchone()
                if existing:
                    conn.execute("UPDATE employee_attendance SET check_out_time=?, check_out_lat=?, check_out_lng=?, updated_at=?, sync_status='pending' WHERE id=?", (out_t, lat, lng, now, existing["id"]))
                else:
                    conn.execute(
                        """INSERT INTO employee_attendance (id, branch_id, employee_id, att_date, check_in_time, check_out_time, check_out_lat, check_out_lng, status, updated_at, sync_status)
                           VALUES (?, ?, ?, ?, '', ?, ?, ?, 'Present', ?, 'pending')""",
                        (new_id("att"), emp["branch_id"], emp_id, t_day, out_t, lat, lng, now),
                    )
                if is_sales and lat is not None and lng is not None:
                    record_employee_location(conn, emp["branch_id"], emp["id"], "CHECK_OUT", lat, lng, float(data.get("accuracy") or 0), str(data.get("address") or ""), "CHECK-OUT")
                conn.commit()
                return {"ok": True, "check_out_time": out_t}

            return {"ok": False, "error": f"Unknown tx type: {tx_type}"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        finally:
            conn.close()


sync_manager = FirebaseRelayManager()
