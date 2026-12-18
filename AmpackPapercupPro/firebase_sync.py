import os
import json
import uuid
import sqlite3
import threading
import time
import requests
from datetime import datetime
from email.utils import parsedate_to_datetime
import backup_manager

_sync_lock = threading.Lock()
_sync_status = {
    "syncing": False,
    "last_error": "",
    "last_result": "",
    "data_version": 0,
    "last_known_remote_ms": 0,
    "clock_offset_ms": 0,
    "pending_rerun": False,
    "watcher_started": False,
}


def server_now_ms() -> int:
    return int(time.time() * 1000) + int(_sync_status.get("clock_offset_ms") or 0)


def _update_clock_offset(res):
    try:
        date_hdr = res.headers.get("Date") or res.headers.get("date")
        if date_hdr:
            dt = parsedate_to_datetime(date_hdr)
            srv_ms = int(dt.timestamp() * 1000)
            loc_ms = int(time.time() * 1000)
            _sync_status["clock_offset_ms"] = srv_ms - loc_ms
    except Exception:
        pass


def get_firebase_settings_path():
    return os.path.join(backup_manager.get_app_data_dir(), "firebase_sync_settings.json")


DEFAULT_FIREBASE_URL = "https://ampacpapercuppro-f8efd-default-rtdb.asia-southeast1.firebasedatabase.app"
DEFAULT_SYNC_CODE = "ampack_pro_2026_94x"


def load_firebase_settings():
    defaults = {
        "firebase_url": DEFAULT_FIREBASE_URL,
        "sync_code": DEFAULT_SYNC_CODE,
        "auth_secret": "",
        "auto_sync": True,
        "last_sync_at": ""
    }
    p = get_firebase_settings_path()
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    defaults.update(data)
        except Exception:
            pass
    if not str(defaults.get("firebase_url") or "").strip():
        defaults["firebase_url"] = DEFAULT_FIREBASE_URL
    if not str(defaults.get("sync_code") or "").strip() or defaults.get("sync_code") == "ampack_main":
        defaults["sync_code"] = DEFAULT_SYNC_CODE
    return defaults


def save_firebase_settings(updates: dict):
    cfg = load_firebase_settings()
    if updates:
        for k, v in updates.items():
            if v is not None:
                cfg[k] = v
    if cfg.get("firebase_url"):
        url = str(cfg["firebase_url"]).strip().rstrip("/")
        if url.endswith(".json"):
            url = url[:-5]
        cfg["firebase_url"] = url
    if cfg.get("sync_code"):
        code = "".join(c for c in str(cfg["sync_code"]).strip() if c.isalnum() or c in ("_", "-"))
        cfg["sync_code"] = code or DEFAULT_SYNC_CODE
    with open(get_firebase_settings_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return cfg


def ensure_sync_schema(conn: sqlite3.Connection):
    """Adds sync_uuid, updated_at_ms columns and sync_tombstones table safely."""
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS sync_tombstones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL,
            sync_uuid TEXT NOT NULL,
            deleted_at_ms INTEGER NOT NULL
        )
    ''')
    tables = ["paper_masters", "polybag_masters", "carton_masters", "cup_sizes", "saved_costings"]
    for tbl in tables:
        cols = [r[1] for r in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
        if "sync_uuid" not in cols:
            cur.execute(f"ALTER TABLE {tbl} ADD COLUMN sync_uuid TEXT")
        if "updated_at_ms" not in cols:
            cur.execute(f"ALTER TABLE {tbl} ADD COLUMN updated_at_ms INTEGER DEFAULT 0")

    now_ms = int(time.time() * 1000)
    for tbl in tables:
        rows = cur.execute(f"SELECT id FROM {tbl} WHERE sync_uuid IS NULL OR sync_uuid = ''").fetchall()
        for r in rows:
            cur.execute(
                f"UPDATE {tbl} SET sync_uuid = ?, updated_at_ms = COALESCE(NULLIF(updated_at_ms, 0), ?) WHERE id = ?",
                (str(uuid.uuid4()), now_ms, r[0])
            )
    conn.commit()


def record_tombstones(conn: sqlite3.Connection, table_name: str, ids: list):
    if not ids:
        return
    base_ms = server_now_ms()
    ph = ",".join(["?"] * len(ids))
    rows = conn.execute(f"SELECT sync_uuid, updated_at_ms FROM {table_name} WHERE id IN ({ph})", ids).fetchall()
    for r in rows:
        su = r[0] if isinstance(r, tuple) else r["sync_uuid"]
        prev_ms = int((r[1] if isinstance(r, tuple) else r["updated_at_ms"]) or 0)
        if su:
            del_ms = max(base_ms, prev_ms + 1)
            conn.execute(
                "INSERT INTO sync_tombstones (table_name, sync_uuid, deleted_at_ms) VALUES (?, ?, ?)",
                (table_name, su, del_ms)
            )


def _rtdb_endpoint(cfg, sub_path=""):
    base = (cfg.get("firebase_url") or "").strip().rstrip("/")
    code = (cfg.get("sync_code") or "ampack_main").strip()
    secret = (cfg.get("auth_secret") or "").strip()
    path = f"{base}/clients/{code}"
    if sub_path:
        path += f"/{sub_path}"
    url = f"{path}.json"
    if secret:
        url += f"?auth={secret}"
    return url


def _row_dict(row):
    return {k: row[k] for k in row.keys()}


def test_firebase_connection(firebase_url="", sync_code="", auth_secret=""):
    cfg = load_firebase_settings()
    if firebase_url:
        cfg["firebase_url"] = firebase_url.strip().rstrip("/")
    if sync_code:
        cfg["sync_code"] = sync_code.strip()
    if auth_secret is not None:
        cfg["auth_secret"] = auth_secret.strip()

    if not cfg.get("firebase_url") or not cfg["firebase_url"].startswith("https://"):
        return False, "Please enter a valid Firebase Realtime Database URL (https://...firebaseio.com)."

    try:
        res = requests.get(_rtdb_endpoint(cfg, "_ping"), timeout=10)
        if res.status_code == 200:
            return True, "Connected to Firebase Realtime Database successfully!"
        return False, f"Firebase returned HTTP {res.status_code}: {res.text[:160]}"
    except Exception as e:
        return False, f"Connection error: {e}"


def sync_now(db_path: str):
    """Bidirectional merge sync between local SQLite (papercup.db) and Firebase RTDB."""
    cfg = load_firebase_settings()
    fb_url = (cfg.get("firebase_url") or "").strip()
    if not fb_url:
        return False, "Firebase URL is not configured yet.", {}

    if not _sync_lock.acquire(blocking=False):
        _sync_status["pending_rerun"] = True
        return False, "Sync already in progress.", {}

    _sync_status["syncing"] = True
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        ensure_sync_schema(conn)

        res = requests.get(_rtdb_endpoint(cfg), timeout=15)
        if res.status_code != 200:
            err_msg = f"Firebase GET failed ({res.status_code}): {res.text[:150]}"
            _sync_status["last_error"] = err_msg
            return False, err_msg, {}
        _update_clock_offset(res)

        remote = res.json()
        if not isinstance(remote, dict):
            remote = {}

        try:
            remote_rev_ms = int(remote.get("_last_sync_ms") or 0)
        except Exception:
            remote_rev_ms = 0
        if remote_rev_ms > 0:
            _sync_status["last_known_remote_ms"] = remote_rev_ms

        remote_deleted = remote.get("deleted") or {}
        if not isinstance(remote_deleted, dict):
            remote_deleted = {}

        # Load local tombstones
        local_tomb_rows = conn.execute("SELECT table_name, sync_uuid, MAX(deleted_at_ms) as dms FROM sync_tombstones GROUP BY table_name, sync_uuid").fetchall()
        local_deleted = {r["sync_uuid"]: {"table": r["table_name"], "deleted_at_ms": int(r["dms"] or 0)} for r in local_tomb_rows}

        patch_payload = {}
        stats = {"pulled": 0, "pushed": 0, "deleted": 0}

        # Combine deletions: remove locally if remote deletion is newer or equal to local updated_at_ms
        all_tables = ["paper_masters", "cup_sizes", "polybag_masters", "carton_masters", "saved_costings"]
        for su, info in remote_deleted.items():
            if not isinstance(info, dict):
                continue
            tbl = info.get("table")
            dms = int(info.get("deleted_at_ms") or 0)
            if tbl in all_tables:
                loc = conn.execute(f"SELECT id, updated_at_ms FROM {tbl} WHERE sync_uuid = ?", (su,)).fetchone()
                if loc and int(loc["updated_at_ms"] or 0) <= dms:
                    conn.execute(f"DELETE FROM {tbl} WHERE id = ?", (loc["id"],))
                    stats["deleted"] += 1

        # Also clean remote deleted entries triggered locally
        for su, info in local_deleted.items():
            rem_d = remote_deleted.get(su)
            if not rem_d or int(rem_d.get("deleted_at_ms") or 0) < info["deleted_at_ms"]:
                patch_payload[f"deleted/{su}"] = info

        # Build UUID -> local ID maps as we sync in topological order
        def _uuid_id_map(tbl_name):
            rows = conn.execute(f"SELECT id, sync_uuid FROM {tbl_name} WHERE sync_uuid IS NOT NULL").fetchall()
            return {r["sync_uuid"]: r["id"] for r in rows}

        # 1. PAPER MASTERS
        stats_p = _sync_table(
            conn=conn, table="paper_masters", remote_node=remote.get("paper_masters"),
            local_deleted=local_deleted, remote_deleted=remote_deleted, patch_payload=patch_payload,
            export_fn=lambda r, maps: {
                "name": r["name"], "gsm": float(r["gsm"]),
                "paper_rate_kg": float(r["paper_rate_kg"]),
                "gst_rate_kg": float(r["gst_rate_kg"]),
                "freight_rate_kg": float(r["freight_rate_kg"]),
                "sync_uuid": r["sync_uuid"], "updated_at_ms": int(r["updated_at_ms"] or 0)
            },
            upsert_fn=lambda r, loc_id, maps: _upsert_paper(conn, r, loc_id)
        )
        stats["pulled"] += stats_p["pulled"]
        stats["pushed"] += stats_p["pushed"]

        paper_map = _uuid_id_map("paper_masters")
        paper_rev = {v: k for k, v in paper_map.items()}

        # 2. CUP SIZES (Initial pass with paper link; polybag/carton re-linked after those sync)
        cup_map_pre = _uuid_id_map("cup_sizes")
        pb_rev_pre = {v: k for k, v in _uuid_id_map("polybag_masters").items()}
        ctn_rev_pre = {v: k for k, v in _uuid_id_map("carton_masters").items()}

        stats_c = _sync_table(
            conn=conn, table="cup_sizes", remote_node=remote.get("cup_sizes"),
            local_deleted=local_deleted, remote_deleted=remote_deleted, patch_payload=patch_payload,
            export_fn=lambda r, maps: {
                "name": r["name"], "gsm": float(r["gsm"]),
                "sample_pcs": int(r["sample_pcs"] or 50),
                "sample_weight_kg": float(r["sample_weight_kg"] or 0.077),
                "production_per_day": int(r["production_per_day"] or 90000),
                "working_days_month": int(r["working_days_month"] or 25),
                "paper_rate_kg": float(r["paper_rate_kg"] or 104.0),
                "gst_rate_kg": float(r["gst_rate_kg"] or 10.0),
                "freight_rate_kg": float(r["freight_rate_kg"] or 2.0),
                "conversion_cost": float(r["conversion_cost"] or 0.120),
                "selected_selling_rate": float(r["selected_selling_rate"] or 0.320),
                "finished_cup_weight_gm": float(r["finished_cup_weight_gm"] or 1.850),
                "bottom_gross_weight_gm": float(r["bottom_gross_weight_gm"] or 0.0),
                "bottom_rate_kg": float(r["bottom_rate_kg"] or 0.0),
                "min_selling_margin": float(r["min_selling_margin"] or 0.010),
                "max_selling_margin": float(r["max_selling_margin"] or 0.090),
                "min_margin_paise": int(r["min_margin_paise"] or 1),
                "max_margin_paise": int(r["max_margin_paise"] or 9),
                "margin_step_paise": int(r["margin_step_paise"] or 1),
                "hidden_rate_tiers": r["hidden_rate_tiers"] or "",
                "paper_sync_uuid": paper_rev.get(r["paper_id"], ""),
                "polybag_sync_uuid": pb_rev_pre.get(r["polybag_id"], ""),
                "carton_sync_uuid": ctn_rev_pre.get(r["carton_id"], ""),
                "sync_uuid": r["sync_uuid"], "updated_at_ms": int(r["updated_at_ms"] or 0)
            },
            upsert_fn=lambda r, loc_id, maps: _upsert_cup(conn, r, loc_id, paper_map)
        )
        stats["pulled"] += stats_c["pulled"]
        stats["pushed"] += stats_c["pushed"]

        cup_map = _uuid_id_map("cup_sizes")
        cup_rev = {v: k for k, v in cup_map.items()}

        # 3. POLYBAG MASTERS
        stats_pb = _sync_table(
            conn=conn, table="polybag_masters", remote_node=remote.get("polybag_masters"),
            local_deleted=local_deleted, remote_deleted=remote_deleted, patch_payload=patch_payload,
            export_fn=lambda r, maps: {
                "name": r["name"], "length": float(r["length"]), "width": float(r["width"]),
                "line_type": r["line_type"] or "Single Line",
                "packing_qty": int(r["packing_qty"] or 50),
                "packet_qty": int(r["packet_qty"] if "packet_qty" in r.keys() and r["packet_qty"] else 100),
                "cup_sync_uuid": cup_rev.get(r["cup_id"], ""),
                "sync_uuid": r["sync_uuid"], "updated_at_ms": int(r["updated_at_ms"] or 0)
            },
            upsert_fn=lambda r, loc_id, maps: _upsert_polybag(conn, r, loc_id, cup_map)
        )
        stats["pulled"] += stats_pb["pulled"]
        stats["pushed"] += stats_pb["pushed"]

        # 4. CARTON MASTERS
        stats_ct = _sync_table(
            conn=conn, table="carton_masters", remote_node=remote.get("carton_masters"),
            local_deleted=local_deleted, remote_deleted=remote_deleted, patch_payload=patch_payload,
            export_fn=lambda r, maps: {
                "name": r["name"], "length": float(r["length"]), "breadth": float(r["breadth"]), "height": float(r["height"]),
                "polybag_sleeves": int(r["polybag_sleeves"] or 80),
                "cups_per_packet": int(r["cups_per_packet"] or 50),
                "packing_qty": int(r["packing_qty"] or 4000),
                "capacity_pieces": int(r["capacity_pieces"] or 4000),
                "rate": float(r["rate"] or 25.0),
                "extra_space_note": r["extra_space_note"] or "",
                "cup_sync_uuid": cup_rev.get(r["cup_id"], ""),
                "sync_uuid": r["sync_uuid"], "updated_at_ms": int(r["updated_at_ms"] or 0)
            },
            upsert_fn=lambda r, loc_id, maps: _upsert_carton(conn, r, loc_id, cup_map)
        )
        stats["pulled"] += stats_ct["pulled"]
        stats["pushed"] += stats_ct["pushed"]

        # Re-resolve cup_sizes.polybag_id and carton_id from synced polybag/carton sync_uuids
        pb_map = _uuid_id_map("polybag_masters")
        ctn_map = _uuid_id_map("carton_masters")
        rem_cups = remote.get("cup_sizes") or {}
        if isinstance(rem_cups, dict):
            for su, rdata in rem_cups.items():
                if not isinstance(rdata, dict) or su not in cup_map:
                    continue
                pbid = pb_map.get(rdata.get("polybag_sync_uuid", ""))
                ctid = ctn_map.get(rdata.get("carton_sync_uuid", ""))
                if pbid or ctid:
                    conn.execute(
                        "UPDATE cup_sizes SET polybag_id = COALESCE(?, polybag_id), carton_id = COALESCE(?, carton_id) WHERE id = ?",
                        (pbid, ctid, cup_map[su])
                    )

        # 5. SAVED COSTINGS
        stats_sc = _sync_table(
            conn=conn, table="saved_costings", remote_node=remote.get("saved_costings"),
            local_deleted=local_deleted, remote_deleted=remote_deleted, patch_payload=patch_payload,
            export_fn=lambda r, maps: {
                "cup_sync_uuid": cup_rev.get(r["cup_id"], ""),
                "cup_name": r["cup_name"], "paper_name": r["paper_name"] or "",
                "gsm": float(r["gsm"] or 150.0), "blank_pcs": int(r["blank_pcs"] or 50),
                "blank_weight_kg": float(r["blank_weight_kg"] or 0.077),
                "per_piece_weight_gm": float(r["per_piece_weight_gm"] or 1.540),
                "finished_cup_weight_gm": float(r["finished_cup_weight_gm"] or 1.850),
                "bottom_gross_weight_gm": float(r["bottom_gross_weight_gm"] or 0.0),
                "bottom_rate_kg": float(r["bottom_rate_kg"] or 0.0),
                "production_per_day": int(r["production_per_day"] or 90000),
                "working_days_month": int(r["working_days_month"] or 25),
                "monthly_production": int(r["monthly_production"] or 2250000),
                "paper_rate_kg": float(r["paper_rate_kg"] or 104.0),
                "gst_rate_kg": float(r["gst_rate_kg"] or 10.0),
                "freight_rate_kg": float(r["freight_rate_kg"] or 2.0),
                "total_landed_rate_kg": float(r["total_landed_rate_kg"] or 116.0),
                "blank_cost": float(r["blank_cost"] or 0.0),
                "conversion_cost": float(r["conversion_cost"] or 0.120),
                "base_cost": float(r["base_cost"] or 0.0),
                "selling_rate": float(r["selling_rate"] or 0.0),
                "profit_per_piece": float(r["profit_per_piece"] or 0.0),
                "monthly_profit": float(r["monthly_profit"] or 0.0),
                "min_selling_margin": float(r["min_selling_margin"] or 0.010),
                "max_selling_margin": float(r["max_selling_margin"] or 0.090),
                "min_margin_paise": int(r["min_margin_paise"] or 1),
                "max_margin_paise": int(r["max_margin_paise"] or 9),
                "margin_step_paise": int(r["margin_step_paise"] or 1),
                "hidden_rate_tiers": r["hidden_rate_tiers"] or "",
                "raw_material_pct": float(r["raw_material_pct"] or 0.0),
                "conversion_pct": float(r["conversion_pct"] or 0.0),
                "profit_pct": float(r["profit_pct"] or 0.0),
                "polybag_name": r["polybag_name"] or "", "carton_name": r["carton_name"] or "",
                "notes": r["notes"] or "", "saved_date": r["saved_date"], "updated_at": r["updated_at"],
                "sync_uuid": r["sync_uuid"], "updated_at_ms": int(r["updated_at_ms"] or 0)
            },
            upsert_fn=lambda r, loc_id, maps: _upsert_saved_costing(conn, r, loc_id, cup_map)
        )
        stats["pulled"] += stats_sc["pulled"]
        stats["pushed"] += stats_sc["pushed"]

        # Remove remote nodes for deleted records
        for su, info in local_deleted.items():
            tbl = info["table"]
            if isinstance(remote.get(tbl), dict) and su in remote[tbl]:
                patch_payload[f"{tbl}/{su}"] = None

        conn.commit()
        conn.close()

        if patch_payload:
            new_rev_ms = server_now_ms()
            patch_payload["_last_sync_ms"] = new_rev_ms
            p_res = requests.patch(_rtdb_endpoint(cfg), json=patch_payload, timeout=15)
            if p_res.status_code not in (200, 204):
                err_msg = f"Firebase PATCH failed ({p_res.status_code}): {p_res.text[:150]}"
                _sync_status["last_error"] = err_msg
                return False, err_msg, stats
            _sync_status["last_known_remote_ms"] = new_rev_ms

        if stats["pulled"] > 0 or stats["deleted"] > 0:
            _sync_status["data_version"] += 1

        now_str = datetime.now().strftime("%d-%b-%Y %I:%M %p")
        save_firebase_settings({"last_sync_at": now_str})
        msg = f"Synced! Pulled: {stats['pulled']}, Pushed: {stats['pushed']}, Removed: {stats['deleted']}"
        _sync_status["last_error"] = ""
        _sync_status["last_result"] = msg
        return True, msg, stats
    except Exception as e:
        _sync_status["last_error"] = str(e)
        return False, f"Sync failed: {e}", {}
    finally:
        _sync_status["syncing"] = False
        rerun = bool(_sync_status.get("pending_rerun"))
        _sync_status["pending_rerun"] = False
        _sync_lock.release()
        if rerun:
            threading.Thread(target=sync_now, args=(db_path,), daemon=True).start()


def _sync_table(conn, table, remote_node, local_deleted, remote_deleted, patch_payload, export_fn, upsert_fn):
    rem_dict = remote_node if isinstance(remote_node, dict) else {}
    local_rows = conn.execute(f"SELECT * FROM {table}").fetchall()
    local_by_uuid = {r["sync_uuid"]: r for r in local_rows if r["sync_uuid"]}
    pulled = 0
    pushed = 0

    # Push local rows missing or newer remotely
    for su, lrow in local_by_uuid.items():
        if su in remote_deleted and int(remote_deleted[su].get("deleted_at_ms") or 0) >= int(lrow["updated_at_ms"] or 0):
            continue
        rrow = rem_dict.get(su)
        l_ts = int(lrow["updated_at_ms"] or 0)
        r_ts = int(rrow.get("updated_at_ms") or 0) if isinstance(rrow, dict) else -1
        if rrow is None or l_ts > r_ts:
            patch_payload[f"{table}/{su}"] = export_fn(lrow, None)
            pushed += 1

    # Pull remote rows missing or newer locally
    for su, rrow in rem_dict.items():
        if not isinstance(rrow, dict):
            continue
        if su in remote_deleted and int(remote_deleted[su].get("deleted_at_ms") or 0) >= int(rrow.get("updated_at_ms") or 0):
            continue
        if su in local_deleted and local_deleted[su]["deleted_at_ms"] >= int(rrow.get("updated_at_ms") or 0):
            continue
        lrow = local_by_uuid.get(su)
        r_ts = int(rrow.get("updated_at_ms") or 0)
        l_ts = int(lrow["updated_at_ms"] or 0) if lrow else -1
        if lrow is None or r_ts > l_ts:
            upsert_fn(rrow, lrow["id"] if lrow else None, None)
            pulled += 1

    return {"pulled": pulled, "pushed": pushed}


def _upsert_paper(conn, r, loc_id):
    vals = (
        r.get("name", ""), float(r.get("gsm", 150.0)), float(r.get("paper_rate_kg", 104.0)),
        float(r.get("gst_rate_kg", 10.0)), float(r.get("freight_rate_kg", 2.0)),
        r.get("sync_uuid"), int(r.get("updated_at_ms") or 0)
    )
    if loc_id:
        conn.execute(
            "UPDATE paper_masters SET name=?, gsm=?, paper_rate_kg=?, gst_rate_kg=?, freight_rate_kg=?, sync_uuid=?, updated_at_ms=? WHERE id=?",
            vals + (loc_id,)
        )
    else:
        conn.execute(
            "INSERT INTO paper_masters (name, gsm, paper_rate_kg, gst_rate_kg, freight_rate_kg, sync_uuid, updated_at_ms) VALUES (?,?,?,?,?,?,?)",
            vals
        )


def _upsert_cup(conn, r, loc_id, paper_map):
    pid = paper_map.get(r.get("paper_sync_uuid", ""))
    vals = (
        r.get("name", ""), float(r.get("gsm", 150.0)), int(r.get("sample_pcs", 50)),
        float(r.get("sample_weight_kg", 0.077)), int(r.get("production_per_day", 90000)),
        int(r.get("working_days_month", 25)), float(r.get("paper_rate_kg", 104.0)),
        float(r.get("gst_rate_kg", 10.0)), float(r.get("freight_rate_kg", 2.0)),
        float(r.get("conversion_cost", 0.120)), float(r.get("selected_selling_rate", 0.320)),
        float(r.get("finished_cup_weight_gm", 1.850)), float(r.get("bottom_gross_weight_gm", 0.0)),
        float(r.get("bottom_rate_kg", 0.0)), pid,
        float(r.get("min_selling_margin", 0.010)), float(r.get("max_selling_margin", 0.090)),
        int(r.get("min_margin_paise", 1)), int(r.get("max_margin_paise", 9)),
        int(r.get("margin_step_paise", 1)), r.get("hidden_rate_tiers", ""),
        r.get("sync_uuid"), int(r.get("updated_at_ms") or 0)
    )
    if loc_id:
        conn.execute('''
            UPDATE cup_sizes SET
                name=?, gsm=?, sample_pcs=?, sample_weight_kg=?, production_per_day=?,
                working_days_month=?, paper_rate_kg=?, gst_rate_kg=?, freight_rate_kg=?,
                conversion_cost=?, selected_selling_rate=?, finished_cup_weight_gm=?,
                bottom_gross_weight_gm=?, bottom_rate_kg=?, paper_id=?,
                min_selling_margin=?, max_selling_margin=?, min_margin_paise=?,
                max_margin_paise=?, margin_step_paise=?, hidden_rate_tiers=?,
                sync_uuid=?, updated_at_ms=?
            WHERE id=?
        ''', vals + (loc_id,))
    else:
        conn.execute('''
            INSERT INTO cup_sizes (
                name, gsm, sample_pcs, sample_weight_kg, production_per_day,
                working_days_month, paper_rate_kg, gst_rate_kg, freight_rate_kg,
                conversion_cost, selected_selling_rate, finished_cup_weight_gm,
                bottom_gross_weight_gm, bottom_rate_kg, paper_id,
                min_selling_margin, max_selling_margin, min_margin_paise,
                max_margin_paise, margin_step_paise, hidden_rate_tiers,
                sync_uuid, updated_at_ms
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ''', vals)


def _upsert_polybag(conn, r, loc_id, cup_map):
    cid = cup_map.get(r.get("cup_sync_uuid", ""))
    vals = (
        r.get("name", ""), float(r.get("length", 6.0)), float(r.get("width", 18.0)),
        r.get("line_type", "Single Line"), int(r.get("packing_qty", 50)),
        int(r.get("packet_qty", 100)), cid, r.get("sync_uuid"), int(r.get("updated_at_ms") or 0)
    )
    if loc_id:
        conn.execute(
            "UPDATE polybag_masters SET name=?, length=?, width=?, line_type=?, packing_qty=?, packet_qty=?, cup_id=?, sync_uuid=?, updated_at_ms=? WHERE id=?",
            vals + (loc_id,)
        )
    else:
        conn.execute(
            "INSERT INTO polybag_masters (name, length, width, line_type, packing_qty, packet_qty, cup_id, sync_uuid, updated_at_ms) VALUES (?,?,?,?,?,?,?,?,?)",
            vals
        )


def _upsert_carton(conn, r, loc_id, cup_map):
    cid = cup_map.get(r.get("cup_sync_uuid", ""))
    vals = (
        r.get("name", ""), float(r.get("length", 15.0)), float(r.get("breadth", 16.0)), float(r.get("height", 23.0)),
        int(r.get("polybag_sleeves", 80)), int(r.get("cups_per_packet", 50)),
        int(r.get("packing_qty", 4000)), int(r.get("capacity_pieces", 4000)),
        float(r.get("rate", 25.0)), r.get("extra_space_note", ""), cid,
        r.get("sync_uuid"), int(r.get("updated_at_ms") or 0)
    )
    if loc_id:
        conn.execute('''
            UPDATE carton_masters SET
                name=?, length=?, breadth=?, height=?, polybag_sleeves=?, cups_per_packet=?,
                packing_qty=?, capacity_pieces=?, rate=?, extra_space_note=?, cup_id=?,
                sync_uuid=?, updated_at_ms=?
            WHERE id=?
        ''', vals + (loc_id,))
    else:
        conn.execute('''
            INSERT INTO carton_masters (
                name, length, breadth, height, polybag_sleeves, cups_per_packet,
                packing_qty, capacity_pieces, rate, extra_space_note, cup_id,
                sync_uuid, updated_at_ms
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
        ''', vals)


def _upsert_saved_costing(conn, r, loc_id, cup_map):
    cid = cup_map.get(r.get("cup_sync_uuid", ""))
    vals = (
        cid, r.get("cup_name", ""), r.get("paper_name", ""), float(r.get("gsm", 150.0)),
        int(r.get("blank_pcs", 50)), float(r.get("blank_weight_kg", 0.077)),
        float(r.get("per_piece_weight_gm", 1.540)), float(r.get("finished_cup_weight_gm", 1.850)),
        float(r.get("bottom_gross_weight_gm", 0.0)), float(r.get("bottom_rate_kg", 0.0)),
        int(r.get("production_per_day", 90000)), int(r.get("working_days_month", 25)),
        int(r.get("monthly_production", 2250000)), float(r.get("paper_rate_kg", 104.0)),
        float(r.get("gst_rate_kg", 10.0)), float(r.get("freight_rate_kg", 2.0)),
        float(r.get("total_landed_rate_kg", 116.0)), float(r.get("blank_cost", 0.0)),
        float(r.get("conversion_cost", 0.120)), float(r.get("base_cost", 0.0)),
        float(r.get("selling_rate", 0.0)), float(r.get("profit_per_piece", 0.0)),
        float(r.get("monthly_profit", 0.0)), float(r.get("min_selling_margin", 0.010)),
        float(r.get("max_selling_margin", 0.090)), int(r.get("min_margin_paise", 1)),
        int(r.get("max_margin_paise", 9)), int(r.get("margin_step_paise", 1)),
        r.get("hidden_rate_tiers", ""), float(r.get("raw_material_pct", 0.0)),
        float(r.get("conversion_pct", 0.0)), float(r.get("profit_pct", 0.0)),
        r.get("polybag_name", ""), r.get("carton_name", ""),
        r.get("notes", ""), r.get("saved_date", ""), r.get("updated_at", ""),
        r.get("sync_uuid"), int(r.get("updated_at_ms") or 0)
    )
    if loc_id:
        conn.execute('''
            UPDATE saved_costings SET
                cup_id=?, cup_name=?, paper_name=?, gsm=?, blank_pcs=?, blank_weight_kg=?,
                per_piece_weight_gm=?, finished_cup_weight_gm=?, bottom_gross_weight_gm=?, bottom_rate_kg=?,
                production_per_day=?, working_days_month=?, monthly_production=?, paper_rate_kg=?,
                gst_rate_kg=?, freight_rate_kg=?, total_landed_rate_kg=?, blank_cost=?,
                conversion_cost=?, base_cost=?, selling_rate=?, profit_per_piece=?,
                monthly_profit=?, min_selling_margin=?, max_selling_margin=?, min_margin_paise=?,
                max_margin_paise=?, margin_step_paise=?, hidden_rate_tiers=?, raw_material_pct=?,
                conversion_pct=?, profit_pct=?, polybag_name=?, carton_name=?, notes=?,
                saved_date=?, updated_at=?, sync_uuid=?, updated_at_ms=?
            WHERE id=?
        ''', vals + (loc_id,))
    else:
        conn.execute('''
            INSERT INTO saved_costings (
                cup_id, cup_name, paper_name, gsm, blank_pcs, blank_weight_kg,
                per_piece_weight_gm, finished_cup_weight_gm, bottom_gross_weight_gm, bottom_rate_kg,
                production_per_day, working_days_month, monthly_production, paper_rate_kg,
                gst_rate_kg, freight_rate_kg, total_landed_rate_kg, blank_cost,
                conversion_cost, base_cost, selling_rate, profit_per_piece,
                monthly_profit, min_selling_margin, max_selling_margin, min_margin_paise,
                max_margin_paise, margin_step_paise, hidden_rate_tiers, raw_material_pct,
                conversion_pct, profit_pct, polybag_name, carton_name, notes,
                saved_date, updated_at, sync_uuid, updated_at_ms
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ''', vals)


def trigger_async_sync(db_path: str):
    if os.environ.get("AMPACK_TESTING") == "1":
        return
    cfg = load_firebase_settings()
    if cfg.get("firebase_url") and cfg.get("auto_sync", True):
        if _sync_status.get("syncing"):
            _sync_status["pending_rerun"] = True
        else:
            threading.Thread(target=sync_now, args=(db_path,), daemon=True).start()


def get_live_status():
    cfg = load_firebase_settings()
    return {
        "success": True,
        "data_version": int(_sync_status.get("data_version") or 0),
        "syncing": bool(_sync_status.get("syncing")),
        "last_sync_at": cfg.get("last_sync_at") or "",
        "last_result": _sync_status.get("last_result") or "",
    }


def _live_watcher_loop(db_path: str):
    """Lightweight Keep-Alive watcher polling only _last_sync_ms (13 bytes) every 2s."""
    session = requests.Session()
    while True:
        try:
            cfg = load_firebase_settings()
            fb_url = (cfg.get("firebase_url") or "").strip()
            if not fb_url or not cfg.get("auto_sync", True):
                time.sleep(4)
                continue

            url = _rtdb_endpoint(cfg, "_last_sync_ms")
            res = session.get(url, timeout=(6, 6))
            if res.status_code == 200:
                raw = (res.text or "").strip()
                if raw and raw != "null":
                    try:
                        rem_rev = int(json.loads(raw) or 0)
                    except Exception:
                        rem_rev = 0
                    known = int(_sync_status.get("last_known_remote_ms") or 0)
                    if rem_rev > 0 and rem_rev != known and not _sync_status.get("syncing"):
                        sync_now(db_path)
            time.sleep(2.0)
        except Exception:
            try:
                session.close()
            except Exception:
                pass
            session = requests.Session()
            time.sleep(3.0)


def ensure_live_watcher(db_path: str):
    if _sync_status.get("watcher_started"):
        return
    _sync_status["watcher_started"] = True
    threading.Thread(target=_live_watcher_loop, args=(db_path,), daemon=True).start()
