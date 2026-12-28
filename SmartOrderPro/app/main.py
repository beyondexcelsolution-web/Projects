import os
import tempfile
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, List, Optional, Literal

from fastapi import FastAPI, HTTPException, Query, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import database as db_mod
from app.database import (
    init_db,
    get_connection,
    db_transaction,
    get_sku_stock_snapshot,
    apply_opening_stock_entry,
    now_str,
    today_str,
)
from app.excel_importer import (
    import_order_excel,
    import_opening_stock_excel,
    build_opening_stock_template_bytes,
)
from app.smart_decider import compute_smart_order_decisions, simulate_daily_plan
from app.exports import build_excel_bytes, build_pdf_bytes, build_challan_pdf
from app import backup_manager, updater, trial_manager
from app.version import APP_VERSION

STATIC_DIR = os.path.join(trial_manager.get_bundle_dir(), "app", "static")


def _clear_transactional_and_master_data(conn) -> None:
    conn.execute("DELETE FROM dispatch_items")
    conn.execute("DELETE FROM dispatches")
    conn.execute("DELETE FROM orders")
    conn.execute("DELETE FROM inventory_logs")
    conn.execute("DELETE FROM skus")
    conn.execute("DELETE FROM parties")


def _apply_v101_clean_upgrade() -> None:
    """Ensures v1.0.1 starts completely free of dummy/sample data (runs once per DB)."""
    with db_transaction() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'v101_clean_applied'").fetchone()
        if row and row["value"] == "1":
            return
        has_any = conn.execute(
            "SELECT (SELECT COUNT(*) FROM orders) + (SELECT COUNT(*) FROM skus) + (SELECT COUNT(*) FROM parties) AS c"
        ).fetchone()["c"]
    if has_any > 0 and os.path.exists(db_mod.DB_PATH):
        try:
            backup_manager.create_sqlite_backup(db_mod.DB_PATH, label="pre_clean_v101")
        except Exception:
            pass
    with db_transaction() as conn:
        _clear_transactional_and_master_data(conn)
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('v101_clean_applied', '1')")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _apply_v101_clean_upgrade()
    updater.cleanup_staging()
    yield


app = FastAPI(title="SmartOrder Pro ERP", version=APP_VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.middleware("http")
async def enforce_demo_trial_and_nocache(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and not path.startswith("/api/trial/"):
        st = trial_manager.get_trial_status()
        if not st.get("is_valid", True):
            return JSONResponse(
                status_code=403,
                content={"detail": st.get("error", "30-day activation required."), "trial_expired": True},
            )
    response = await call_next(request)
    if path in ("/", "/updates") or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


class TrialActivateIn(BaseModel):
    license_key: str


@app.get("/api/trial/status")
def api_trial_status():
    return trial_manager.get_trial_status()


@app.post("/api/trial/activate")
def api_trial_activate(payload: TrialActivateIn):
    ok, msg = trial_manager.activate_license_key(payload.license_key)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg, "trial": trial_manager.get_trial_status()}


@app.get("/")
@app.get("/updates")
def serve_home():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


# -------------------- Pydantic Schemas --------------------

class SettingsUpdate(BaseModel):
    smart_decider_enabled: Optional[bool] = None
    smart_decider_strategy: Optional[Literal["max_parties", "max_boxes", "fastest_lines"]] = None
    privacy_mask_enabled: Optional[bool] = None
    company_name: Optional[str] = None


class PartyIn(BaseModel):
    party_code: str = Field(..., min_length=1)
    actual_name: str = ""
    contact: str = ""
    city: str = ""
    notes: str = ""


class BulkIdsIn(BaseModel):
    ids: List[int]


class DeptIn(BaseModel):
    dept_code: str = Field(..., min_length=1)
    dept_name: str = ""
    description: str = ""
    head_name: str = ""


class SkuIn(BaseModel):
    item_name: str = Field(..., min_length=1)
    dept: str = Field(..., min_length=1)
    packing: int = Field(1, ge=1)
    stock_on_hand: int = Field(0, ge=0)
    min_alert_qty: int = Field(0, ge=0)


class OpeningBalanceEntry(BaseModel):
    sku_id: int
    mode: Literal["add", "set"] = "add"
    qty: int = Field(..., ge=0)
    note: str = ""


class OpeningBalanceBatchIn(BaseModel):
    log_date: Optional[str] = None
    entries: List[OpeningBalanceEntry]


class OrderIn(BaseModel):
    order_no: str = ""
    order_date: Optional[str] = None
    party_id: int
    sku_id: int
    ordered_qty: int = Field(..., ge=1)
    assigned_qty: int = Field(0, ge=0)
    priority: Literal["Normal", "High", "Urgent"] = "Normal"
    notes: str = ""


class OrderUpdateIn(BaseModel):
    order_no: Optional[str] = None
    order_date: Optional[str] = None
    party_id: Optional[int] = None
    sku_id: Optional[int] = None
    ordered_qty: Optional[int] = Field(None, ge=1)
    assigned_qty: Optional[int] = Field(None, ge=0)
    priority: Optional[Literal["Normal", "High", "Urgent"]] = None
    notes: Optional[str] = None


class OrderAssignIn(BaseModel):
    order_id: int
    qty: int = Field(..., ge=1)


class DispatchLineIn(BaseModel):
    order_id: int
    qty: int = Field(..., ge=1)


class DispatchCreateIn(BaseModel):
    party_id: int
    dispatch_date: Optional[str] = None
    vehicle_no: str = ""
    driver_name: str = ""
    driver_phone: str = ""
    transporter: str = ""
    lr_no: str = ""
    status: Literal["Dispatched", "In Transit", "Delivered"] = "Dispatched"
    remarks: str = ""
    items: List[DispatchLineIn]


class DispatchUpdateIn(BaseModel):
    dispatch_date: Optional[str] = None
    vehicle_no: Optional[str] = None
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    transporter: Optional[str] = None
    lr_no: Optional[str] = None
    status: Optional[Literal["Dispatched", "In Transit", "Delivered"]] = None
    remarks: Optional[str] = None


class SmartApplyIn(BaseModel):
    party_id: int
    strategy: str = "max_parties"
    auto_dispatch: bool = False
    vehicle_no: str = ""
    transporter: str = ""
    remarks: str = ""


# -------------------- Helpers --------------------

def _get_settings_dict(conn) -> dict:
    rows = conn.execute("SELECT key, value FROM settings").fetchall()
    raw = {r["key"]: r["value"] for r in rows}
    return {
        "smart_decider_enabled": raw.get("smart_decider_enabled", "1") == "1",
        "smart_decider_strategy": raw.get("smart_decider_strategy", "max_parties"),
        "privacy_mask_enabled": raw.get("privacy_mask_enabled", "1") == "1",
        "company_name": raw.get("company_name", "Smart Order & Dispatch Hub"),
    }


def _mask_name(actual_name: str, privacy_enabled: bool) -> str:
    if not privacy_enabled:
        return actual_name or ""
    return "•••• (Protected)" if actual_name else "Protected Alias"


def _compute_order_status(ordered: int, assigned: int, dispatched: int) -> str:
    if dispatched >= ordered and ordered > 0:
        return "Dispatched"
    if assigned + dispatched >= ordered and ordered > 0:
        return "Ready to Dispatch"
    if assigned > 0 or dispatched > 0:
        return "Partial"
    return "Pending"


def _fetch_orders_enriched(
    conn,
    privacy_enabled: bool,
    dept: str = "",
    party_id: Optional[int] = None,
    status: str = "",
    search: str = "",
    ids: Optional[List[int]] = None,
) -> List[dict]:
    sql = """
        SELECT o.id, o.order_no, o.order_date, o.party_id, o.sku_id,
               o.ordered_qty, o.assigned_qty, o.dispatched_qty, o.priority, o.notes,
               o.created_at, o.updated_at,
               p.party_code, p.actual_name,
               s.item_name, s.dept, s.packing, s.stock_on_hand,
               COALESCE(sku_alloc.total_assigned, 0) AS sku_total_assigned
        FROM orders o
        JOIN parties p ON p.id = o.party_id
        JOIN skus s ON s.id = o.sku_id
        LEFT JOIN (
            SELECT sku_id, SUM(assigned_qty) AS total_assigned
            FROM orders
            GROUP BY sku_id
        ) sku_alloc ON sku_alloc.sku_id = s.id
        WHERE 1=1
    """
    params: list = []
    if dept:
        sql += " AND UPPER(s.dept) = UPPER(?)"
        params.append(dept)
    if party_id is not None:
        sql += " AND o.party_id = ?"
        params.append(party_id)
    if ids:
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND o.id IN ({placeholders})"
        params.extend(ids)
    if search:
        like = f"%{search.strip()}%"
        sql += " AND (s.item_name LIKE ? OR p.party_code LIKE ? OR o.order_no LIKE ? OR s.dept LIKE ?)"
        params.extend([like, like, like, like])

    sql += " ORDER BY o.id ASC"
    rows = conn.execute(sql, params).fetchall()

    result = []
    for r in rows:
        d = dict(r)
        ordered = int(d["ordered_qty"])
        assigned = int(d["assigned_qty"])
        dispatched = int(d["dispatched_qty"])
        pending = max(0, ordered - assigned - dispatched)
        avail = max(0, int(d["stock_on_hand"]) - int(d["sku_total_assigned"]))
        st = _compute_order_status(ordered, assigned, dispatched)
        if status and st.lower() != status.lower():
            continue
        pct = round(((assigned + dispatched) / ordered) * 100, 1) if ordered > 0 else 0.0
        can_assign_now = min(pending, avail)
        if pending == 0:
            stock_match = "Fulfilled"
        elif avail >= pending:
            stock_match = "Full Available"
        elif avail > 0:
            stock_match = "Partial Available"
        else:
            stock_match = "No Stock"
        d["pending_qty"] = pending
        d["available_stock"] = avail
        d["can_assign_now"] = can_assign_now
        d["stock_match"] = stock_match
        d["status"] = st
        d["completion_pct"] = pct
        d["actual_name_display"] = _mask_name(d["actual_name"], privacy_enabled)
        if privacy_enabled:
            d["actual_name"] = ""
        result.append(d)
    return result


def _fetch_party_summary(
    conn,
    privacy_enabled: bool,
    search: str = "",
    ids: Optional[List[int]] = None,
) -> List[dict]:
    rows = conn.execute(
        """
        SELECT p.id AS party_id, p.party_code, p.actual_name, p.contact, p.city, p.notes,
               COUNT(o.id) AS line_count,
               COALESCE(SUM(o.ordered_qty), 0) AS total_ordered,
               COALESCE(SUM(o.assigned_qty), 0) AS total_assigned,
               COALESCE(SUM(o.dispatched_qty), 0) AS total_dispatched
        FROM parties p
        LEFT JOIN orders o ON o.party_id = p.id
        GROUP BY p.id
        ORDER BY total_ordered DESC, p.party_code ASC
        """
    ).fetchall()

    # Compute live available stock per SKU and per-party coverable boxes
    sku_avail_rows = conn.execute(
        """
        SELECT s.id AS sku_id,
               MAX(0, s.stock_on_hand - COALESCE(SUM(o.assigned_qty), 0)) AS avail
        FROM skus s
        LEFT JOIN orders o ON o.sku_id = s.id
        GROUP BY s.id
        """
    ).fetchall()
    sku_avail_map = {int(x["sku_id"]): int(x["avail"]) for x in sku_avail_rows}

    party_sku_rows = conn.execute(
        """
        SELECT party_id, sku_id,
               SUM(MAX(0, ordered_qty - assigned_qty - dispatched_qty)) AS pend_qty,
               SUM(CASE WHEN MAX(0, ordered_qty - assigned_qty - dispatched_qty) > 0 THEN 1 ELSE 0 END) AS pend_lines
        FROM orders
        GROUP BY party_id, sku_id
        """
    ).fetchall()
    party_cover_map = {}
    party_ready_lines_map = {}
    for ps in party_sku_rows:
        pid = int(ps["party_id"])
        sid = int(ps["sku_id"])
        p_pend = int(ps["pend_qty"] or 0)
        avail = sku_avail_map.get(sid, 0)
        cov = min(p_pend, avail)
        party_cover_map[pid] = party_cover_map.get(pid, 0) + cov
        if cov > 0:
            party_ready_lines_map[pid] = party_ready_lines_map.get(pid, 0) + int(ps["pend_lines"] or 0)

    out = []
    for r in rows:
        d = dict(r)
        if ids and d["party_id"] not in ids:
            continue
        if search:
            q = search.strip().lower()
            if q not in d["party_code"].lower() and q not in (d["city"] or "").lower():
                continue
        ordered = int(d["total_ordered"])
        assigned = int(d["total_assigned"])
        dispatched = int(d["total_dispatched"])
        pending = max(0, ordered - assigned - dispatched)
        fulfilled = assigned + dispatched
        pct = round((fulfilled / ordered) * 100, 1) if ordered > 0 else 0.0
        dispatched_pct = round((dispatched / ordered) * 100, 1) if ordered > 0 else 0.0

        if ordered == 0:
            st = "No Orders"
        elif dispatched >= ordered:
            st = "Completed"
        elif fulfilled >= ordered:
            st = "Ready to Dispatch"
        elif fulfilled > 0:
            st = "In Progress"
        else:
            st = "Pending"

        cov_now = party_cover_map.get(int(d["party_id"]), 0)
        r_lines = party_ready_lines_map.get(int(d["party_id"]), 0)
        if ordered == 0:
            avail_tag = "No Orders"
        elif pending == 0:
            avail_tag = "Fulfilled"
        elif cov_now >= pending:
            avail_tag = "100% Stock Avail"
        elif cov_now > 0:
            avail_tag = "Partial Stock Avail"
        else:
            avail_tag = "No Stock"

        d["total_pending"] = pending
        d["coverable_now"] = cov_now
        d["ready_lines"] = r_lines
        d["stock_availability_tag"] = avail_tag
        d["completion_pct"] = pct
        d["dispatched_pct"] = dispatched_pct
        d["status"] = st
        d["actual_name_display"] = _mask_name(d["actual_name"], privacy_enabled)
        if privacy_enabled:
            d["actual_name"] = ""
        out.append(d)
    return out


def _fetch_inventory_enriched(
    conn,
    dept: str = "",
    stock_filter: str = "",
    search: str = "",
    ids: Optional[List[int]] = None,
) -> List[dict]:
    sql = """
        SELECT s.id, s.item_name, s.dept, s.packing, s.stock_on_hand,
               s.last_opening_balance, s.last_opening_date, s.min_alert_qty, s.updated_at,
               COALESCE(SUM(o.ordered_qty), 0) AS total_ordered,
               COALESCE(SUM(o.assigned_qty), 0) AS total_assigned,
               COALESCE(SUM(o.dispatched_qty), 0) AS total_dispatched
        FROM skus s
        LEFT JOIN orders o ON o.sku_id = s.id
        WHERE 1=1
    """
    params: list = []
    if dept:
        sql += " AND UPPER(s.dept) = UPPER(?)"
        params.append(dept)
    if ids:
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND s.id IN ({placeholders})"
        params.extend(ids)
    if search:
        like = f"%{search.strip()}%"
        sql += " AND (s.item_name LIKE ? OR s.dept LIKE ? OR CAST(s.packing AS TEXT) LIKE ?)"
        params.extend([like, like, like])
    sql += " GROUP BY s.id ORDER BY s.dept ASC, s.item_name ASC, s.packing ASC"

    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        on_hand = int(d["stock_on_hand"])
        assigned = int(d["total_assigned"])
        dispatched = int(d["total_dispatched"])
        ordered = int(d["total_ordered"])
        available = max(0, on_hand - assigned)
        pending_demand = max(0, ordered - assigned - dispatched)
        shortfall = max(0, pending_demand - available)

        if available == 0 and pending_demand > 0:
            health = "Out of Stock"
        elif shortfall > 0:
            health = "Shortage"
        elif available > 0 and pending_demand == 0:
            health = "Surplus / Free"
        elif available > 0:
            health = "Sufficient"
        else:
            health = "Zero / No Demand"

        if stock_filter:
            sf = stock_filter.lower()
            if sf == "available" and available <= 0:
                continue
            elif sf == "shortage" and shortfall <= 0:
                continue
            elif sf == "out" and available > 0:
                continue
            elif sf == "assigned" and assigned <= 0:
                continue

        d["available_stock"] = available
        d["pending_demand"] = pending_demand
        d["shortfall"] = shortfall
        d["health_status"] = health
        out.append(d)
    return out


def _fetch_dispatches_enriched(
    conn,
    privacy_enabled: bool,
    party_id: Optional[int] = None,
    status: str = "",
    search: str = "",
    ids: Optional[List[int]] = None,
) -> List[dict]:
    sql = """
        SELECT d.*, p.party_code, p.actual_name
        FROM dispatches d
        JOIN parties p ON p.id = d.party_id
        WHERE 1=1
    """
    params: list = []
    if party_id is not None:
        sql += " AND d.party_id = ?"
        params.append(party_id)
    if status:
        sql += " AND LOWER(d.status) = LOWER(?)"
        params.append(status)
    if ids:
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND d.id IN ({placeholders})"
        params.extend(ids)
    if search:
        like = f"%{search.strip()}%"
        sql += " AND (d.challan_no LIKE ? OR p.party_code LIKE ? OR d.vehicle_no LIKE ? OR d.transporter LIKE ? OR d.lr_no LIKE ?)"
        params.extend([like, like, like, like, like])
    sql += " ORDER BY d.id DESC"

    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        items = conn.execute(
            """
            SELECT di.id, di.order_id, di.sku_id, di.qty,
                   s.item_name, s.dept, s.packing
            FROM dispatch_items di
            JOIN skus s ON s.id = di.sku_id
            WHERE di.dispatch_id = ?
            ORDER BY s.dept, s.item_name
            """,
            (d["id"],),
        ).fetchall()
        d["items"] = [dict(it) for it in items]
        d["total_boxes"] = sum(int(it["qty"]) for it in d["items"])
        d["items_count"] = len(d["items"])
        d["items_summary"] = ", ".join(f"{it['item_name']} ({it['qty']})" for it in d["items"][:4])
        if len(d["items"]) > 4:
            d["items_summary"] += f" +{len(d['items']) - 4} more"
        d["actual_name_display"] = _mask_name(d["actual_name"], privacy_enabled)
        if privacy_enabled:
            d["actual_name"] = ""
        out.append(d)
    return out


# -------------------- Bootstrap & Settings --------------------

@app.get("/api/bootstrap")
def api_bootstrap():
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        depts = [
            r["dept_code"]
            for r in conn.execute("SELECT dept_code FROM departments ORDER BY dept_code").fetchall()
        ]
        if not depts:
            depts = [r["dept"] for r in conn.execute("SELECT DISTINCT dept FROM skus ORDER BY dept").fetchall()]
        return {"settings": settings, "departments": depts, "today": today_str()}
    finally:
        conn.close()


# -------------------- Department Master --------------------

def _fetch_departments_enriched(conn, search: str = "", ids: Optional[List[int]] = None) -> List[dict]:
    sql = """
        SELECT d.*,
               COUNT(DISTINCT s.id) AS sku_count,
               COALESCE(SUM(s.stock_on_hand), 0) AS total_on_hand,
               COALESCE(agg.total_ordered, 0) AS total_ordered,
               COALESCE(agg.total_assigned, 0) AS total_assigned,
               COALESCE(agg.total_dispatched, 0) AS total_dispatched
        FROM departments d
        LEFT JOIN skus s ON UPPER(s.dept) = UPPER(d.dept_code)
        LEFT JOIN (
            SELECT UPPER(s2.dept) AS dept_key,
                   SUM(o.ordered_qty) AS total_ordered,
                   SUM(o.assigned_qty) AS total_assigned,
                   SUM(o.dispatched_qty) AS total_dispatched
            FROM orders o
            JOIN skus s2 ON s2.id = o.sku_id
            GROUP BY UPPER(s2.dept)
        ) agg ON agg.dept_key = UPPER(d.dept_code)
        WHERE 1=1
    """
    params: list = []
    if ids:
        placeholders = ",".join("?" for _ in ids)
        sql += f" AND d.id IN ({placeholders})"
        params.extend(ids)
    if search:
        like = f"%{search.strip()}%"
        sql += " AND (d.dept_code LIKE ? OR d.dept_name LIKE ? OR d.description LIKE ? OR d.head_name LIKE ?)"
        params.extend([like, like, like, like])
    sql += " GROUP BY d.id ORDER BY d.dept_code ASC"
    rows = conn.execute(sql, params).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["available_stock"] = max(0, int(d["total_on_hand"]) - int(d["total_assigned"]))
        d["pending_qty"] = max(0, int(d["total_ordered"]) - int(d["total_assigned"]) - int(d["total_dispatched"]))
        out.append(d)
    return out


@app.get("/api/departments")
def api_list_departments(search: str = ""):
    conn = get_connection()
    try:
        return {"departments": _fetch_departments_enriched(conn, search=search)}
    finally:
        conn.close()


@app.post("/api/departments")
def api_create_department(payload: DeptIn):
    code = payload.dept_code.strip().upper()
    with db_transaction() as conn:
        dup = conn.execute("SELECT id FROM departments WHERE UPPER(dept_code) = ?", (code,)).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail=f"Department '{code}' already exists.")
        cur = conn.execute(
            """
            INSERT INTO departments (dept_code, dept_name, description, head_name, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (code, payload.dept_name.strip() or code, payload.description.strip(), payload.head_name.strip(), now_str()),
        )
        return {"id": cur.lastrowid, "dept_code": code}


@app.put("/api/departments/{dept_id}")
def api_update_department(dept_id: int, payload: DeptIn):
    new_code = payload.dept_code.strip().upper()
    with db_transaction() as conn:
        existing = conn.execute("SELECT * FROM departments WHERE id = ?", (dept_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Department not found.")
        dup = conn.execute(
            "SELECT id FROM departments WHERE UPPER(dept_code) = ? AND id != ?",
            (new_code, dept_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail=f"Department '{new_code}' already exists.")
        old_code = existing["dept_code"]
        conn.execute(
            """
            UPDATE departments
            SET dept_code = ?, dept_name = ?, description = ?, head_name = ?
            WHERE id = ?
            """,
            (new_code, payload.dept_name.strip() or new_code, payload.description.strip(), payload.head_name.strip(), dept_id),
        )
        if old_code.upper() != new_code:
            conn.execute("UPDATE skus SET dept = ? WHERE UPPER(dept) = UPPER(?)", (new_code, old_code))
        return {"ok": True}


@app.delete("/api/departments/{dept_id}")
def api_delete_department(dept_id: int):
    with db_transaction() as conn:
        row = conn.execute("SELECT * FROM departments WHERE id = ?", (dept_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Department not found.")
        sku_cnt = conn.execute("SELECT COUNT(*) AS c FROM skus WHERE UPPER(dept) = UPPER(?)", (row["dept_code"],)).fetchone()["c"]
        if sku_cnt > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot delete '{row['dept_code']}': {sku_cnt} SKU(s) are assigned to this department.",
            )
        conn.execute("DELETE FROM departments WHERE id = ?", (dept_id,))
        return {"ok": True}


@app.post("/api/departments/bulk-delete")
def api_bulk_delete_departments(payload: BulkIdsIn):
    if not payload.ids:
        return {"deleted": 0}
    with db_transaction() as conn:
        placeholders = ",".join("?" for _ in payload.ids)
        rows = conn.execute(f"SELECT id, dept_code FROM departments WHERE id IN ({placeholders})", payload.ids).fetchall()
        for r in rows:
            cnt = conn.execute("SELECT COUNT(*) AS c FROM skus WHERE UPPER(dept) = UPPER(?)", (r["dept_code"],)).fetchone()["c"]
            if cnt > 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot delete '{r['dept_code']}': {cnt} SKU(s) are linked to it.",
                )
        cur = conn.execute(f"DELETE FROM departments WHERE id IN ({placeholders})", payload.ids)
        return {"deleted": cur.rowcount}


@app.post("/api/settings")
def api_update_settings(payload: SettingsUpdate):
    with db_transaction() as conn:
        if payload.smart_decider_enabled is not None:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('smart_decider_enabled', ?)",
                ("1" if payload.smart_decider_enabled else "0",),
            )
        if payload.smart_decider_strategy is not None:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('smart_decider_strategy', ?)",
                (payload.smart_decider_strategy,),
            )
        if payload.privacy_mask_enabled is not None:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('privacy_mask_enabled', ?)",
                ("1" if payload.privacy_mask_enabled else "0",),
            )
        if payload.company_name is not None:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('company_name', ?)",
                (payload.company_name.strip() or "Smart Order & Dispatch Hub",),
            )
        return {"settings": _get_settings_dict(conn)}


# -------------------- Dashboard --------------------

@app.get("/api/dashboard")
def api_dashboard():
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]

        order_totals = conn.execute(
            """
            SELECT COUNT(*) AS total_lines,
                   COALESCE(SUM(ordered_qty), 0) AS total_ordered,
                   COALESCE(SUM(assigned_qty), 0) AS total_assigned,
                   COALESCE(SUM(dispatched_qty), 0) AS total_dispatched
            FROM orders
            """
        ).fetchone()
        total_ordered = int(order_totals["total_ordered"])
        total_assigned = int(order_totals["total_assigned"])
        total_dispatched = int(order_totals["total_dispatched"])
        total_pending = max(0, total_ordered - total_assigned - total_dispatched)

        inv_totals = conn.execute(
            """
            SELECT COUNT(*) AS sku_count,
                   COALESCE(SUM(stock_on_hand), 0) AS total_on_hand
            FROM skus
            """
        ).fetchone()
        total_on_hand = int(inv_totals["total_on_hand"])
        total_available = max(0, total_on_hand - total_assigned)

        dispatch_cnt = conn.execute("SELECT COUNT(*) AS c FROM dispatches").fetchone()["c"]

        # Dept breakdown
        dept_rows = conn.execute(
            """
            SELECT s.dept,
                   COUNT(DISTINCT s.id) AS sku_count,
                   COALESCE(SUM(o.ordered_qty), 0) AS ordered,
                   COALESCE(SUM(o.assigned_qty), 0) AS assigned,
                   COALESCE(SUM(o.dispatched_qty), 0) AS dispatched
            FROM skus s
            LEFT JOIN orders o ON o.sku_id = s.id
            GROUP BY s.dept
            ORDER BY ordered DESC
            """
        ).fetchall()
        dept_breakdown = []
        for r in dept_rows:
            d = dict(r)
            d["pending"] = max(0, int(d["ordered"]) - int(d["assigned"]) - int(d["dispatched"]))
            dept_stock = conn.execute(
                "SELECT COALESCE(SUM(stock_on_hand), 0) AS st FROM skus WHERE dept = ?",
                (d["dept"],),
            ).fetchone()["st"]
            d["stock_on_hand"] = int(dept_stock)
            d["available"] = max(0, int(dept_stock) - int(d["assigned"]))
            dept_breakdown.append(d)

        party_summary = _fetch_party_summary(conn, privacy)
        active_parties = [p for p in party_summary if p["total_ordered"] > 0]
        completed_parties = sum(1 for p in active_parties if p["status"] == "Completed")
        ready_parties = sum(1 for p in active_parties if p["status"] == "Ready to Dispatch")

        inv_rows = _fetch_inventory_enriched(conn)
        inv_health_counts = {
            "sufficient": sum(1 for x in inv_rows if x["health_status"] in ("Sufficient", "Surplus / Free")),
            "shortage": sum(1 for x in inv_rows if x["health_status"] == "Shortage"),
            "out_of_stock": sum(1 for x in inv_rows if x["health_status"] == "Out of Stock"),
            "zero_no_demand": sum(1 for x in inv_rows if x["health_status"] == "Zero / No Demand"),
        }
        top_shortages = sorted(
            [x for x in inv_rows if x["shortfall"] > 0],
            key=lambda x: (-x["shortfall"], x["item_name"]),
        )[:8]

        recent_dispatches = _fetch_dispatches_enriched(conn, privacy)[:6]

        smart_preview = None
        if settings["smart_decider_enabled"]:
            smart_preview = compute_smart_order_decisions(conn, settings["smart_decider_strategy"])

        return {
            "kpis": {
                "total_ordered": total_ordered,
                "total_assigned": total_assigned,
                "total_dispatched": total_dispatched,
                "total_pending": total_pending,
                "fulfillment_pct": round(((total_assigned + total_dispatched) / total_ordered) * 100, 1)
                if total_ordered
                else 0.0,
                "dispatched_pct": round((total_dispatched / total_ordered) * 100, 1) if total_ordered else 0.0,
                "total_on_hand": total_on_hand,
                "total_available": total_available,
                "sku_count": int(inv_totals["sku_count"]),
                "party_count": len(active_parties),
                "completed_parties": completed_parties,
                "ready_parties": ready_parties,
                "dispatch_count": int(dispatch_cnt),
                "order_lines_count": int(order_totals["total_lines"]),
            },
            "dept_breakdown": dept_breakdown,
            "top_parties": active_parties[:12],
            "inv_health_counts": inv_health_counts,
            "top_shortages": top_shortages,
            "recent_dispatches": recent_dispatches,
            "smart_decider": smart_preview,
        }
    finally:
        conn.close()


# -------------------- Parties (Alias Vault) --------------------

@app.get("/api/parties")
def api_list_parties(search: str = ""):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        rows = _fetch_party_summary(conn, settings["privacy_mask_enabled"], search=search)
        return {"parties": rows, "privacy_mask_enabled": settings["privacy_mask_enabled"]}
    finally:
        conn.close()


@app.post("/api/parties")
def api_create_party(payload: PartyIn):
    code = payload.party_code.strip().upper()
    with db_transaction() as conn:
        exists = conn.execute("SELECT id FROM parties WHERE party_code = ?", (code,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail=f"Party Code '{code}' already exists.")
        cur = conn.execute(
            """
            INSERT INTO parties (party_code, actual_name, contact, city, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (code, payload.actual_name.strip(), payload.contact.strip(), payload.city.strip(), payload.notes.strip(), now_str()),
        )
        return {"id": cur.lastrowid, "party_code": code}


@app.put("/api/parties/{party_id}")
def api_update_party(party_id: int, payload: PartyIn):
    code = payload.party_code.strip().upper()
    with db_transaction() as conn:
        row = conn.execute("SELECT * FROM parties WHERE id = ?", (party_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Party not found.")
        dup = conn.execute("SELECT id FROM parties WHERE party_code = ? AND id != ?", (code, party_id)).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail=f"Party Code '{code}' already in use.")

        settings = _get_settings_dict(conn)
        # If privacy lock is enabled and UI passed blank actual_name, preserve existing actual_name
        actual_name = payload.actual_name.strip()
        if settings["privacy_mask_enabled"] and actual_name == "":
            actual_name = row["actual_name"]

        conn.execute(
            """
            UPDATE parties
            SET party_code = ?, actual_name = ?, contact = ?, city = ?, notes = ?
            WHERE id = ?
            """,
            (code, actual_name, payload.contact.strip(), payload.city.strip(), payload.notes.strip(), party_id),
        )
        return {"ok": True}


@app.delete("/api/parties/{party_id}")
def api_delete_party(party_id: int):
    with db_transaction() as conn:
        has_dispatch = conn.execute("SELECT COUNT(*) AS c FROM dispatches WHERE party_id = ?", (party_id,)).fetchone()["c"]
        if has_dispatch > 0:
            raise HTTPException(
                status_code=400,
                detail="Cannot delete party with existing dispatch challans. Delete their dispatches first.",
            )
        conn.execute("DELETE FROM parties WHERE id = ?", (party_id,))
        return {"ok": True}


@app.post("/api/parties/bulk-delete")
def api_bulk_delete_parties(payload: BulkIdsIn):
    if not payload.ids:
        return {"deleted": 0}
    with db_transaction() as conn:
        placeholders = ",".join("?" for _ in payload.ids)
        has_disp = conn.execute(
            f"SELECT COUNT(*) AS c FROM dispatches WHERE party_id IN ({placeholders})",
            payload.ids,
        ).fetchone()["c"]
        if has_disp > 0:
            raise HTTPException(
                status_code=400,
                detail="One or more selected parties have dispatch records. Delete dispatches first.",
            )
        cur = conn.execute(f"DELETE FROM parties WHERE id IN ({placeholders})", payload.ids)
        return {"deleted": cur.rowcount}


# -------------------- Inventory & Daily Opening Balance --------------------

@app.get("/api/inventory")
def api_list_inventory(dept: str = "", stock_filter: str = "", search: str = ""):
    conn = get_connection()
    try:
        items = _fetch_inventory_enriched(conn, dept=dept, stock_filter=stock_filter, search=search)
        return {"items": items}
    finally:
        conn.close()


@app.post("/api/inventory/sku")
def api_create_sku(payload: SkuIn):
    item_name = payload.item_name.strip()
    dept = payload.dept.strip().upper()
    ts = now_str()
    with db_transaction() as conn:
        dup = conn.execute(
            "SELECT id FROM skus WHERE item_name = ? AND dept = ? AND packing = ?",
            (item_name, dept, payload.packing),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="SKU with same Item Name, Dept, and Packing already exists.")
        cur = conn.execute(
            """
            INSERT INTO skus (item_name, dept, packing, stock_on_hand, last_opening_balance, last_opening_date, min_alert_qty, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (item_name, dept, payload.packing, payload.stock_on_hand, payload.stock_on_hand, today_str(), payload.min_alert_qty, ts),
        )
        sku_id = cur.lastrowid
        if payload.stock_on_hand > 0:
            conn.execute(
                """
                INSERT INTO inventory_logs (sku_id, log_date, entry_type, qty_change, previous_stock, resulting_stock, note, created_at)
                VALUES (?, ?, 'OPENING_SET', ?, 0, ?, 'Initial SKU stock', ?)
                """,
                (sku_id, today_str(), payload.stock_on_hand, payload.stock_on_hand, ts),
            )
        return {"id": sku_id}


@app.put("/api/inventory/sku/{sku_id}")
def api_update_sku(sku_id: int, payload: SkuIn):
    item_name = payload.item_name.strip()
    dept = payload.dept.strip().upper()
    ts = now_str()
    with db_transaction() as conn:
        snap = get_sku_stock_snapshot(conn, sku_id)
        if not snap:
            raise HTTPException(status_code=404, detail="SKU not found.")
        if payload.stock_on_hand < snap["total_assigned"]:
            raise HTTPException(
                status_code=400,
                detail=f"Stock on hand ({payload.stock_on_hand}) cannot be less than already assigned boxes ({snap['total_assigned']}).",
            )
        dup = conn.execute(
            "SELECT id FROM skus WHERE item_name = ? AND dept = ? AND packing = ? AND id != ?",
            (item_name, dept, payload.packing, sku_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=400, detail="Another SKU with same Item Name, Dept, and Packing exists.")

        prev = snap["stock_on_hand"]
        diff = payload.stock_on_hand - prev
        conn.execute(
            """
            UPDATE skus
            SET item_name = ?, dept = ?, packing = ?, stock_on_hand = ?, min_alert_qty = ?, updated_at = ?
            WHERE id = ?
            """,
            (item_name, dept, payload.packing, payload.stock_on_hand, payload.min_alert_qty, ts, sku_id),
        )
        if diff != 0:
            conn.execute(
                """
                INSERT INTO inventory_logs (sku_id, log_date, entry_type, qty_change, previous_stock, resulting_stock, note, created_at)
                VALUES (?, ?, 'MANUAL_EDIT', ?, ?, ?, 'Edited SKU stock', ?)
                """,
                (sku_id, today_str(), diff, prev, payload.stock_on_hand, ts),
            )
        return {"ok": True}


@app.delete("/api/inventory/sku/{sku_id}")
def api_delete_sku(sku_id: int):
    with db_transaction() as conn:
        used = conn.execute("SELECT COUNT(*) AS c FROM dispatch_items WHERE sku_id = ?", (sku_id,)).fetchone()["c"]
        if used > 0:
            raise HTTPException(status_code=400, detail="Cannot delete SKU referenced by existing dispatch records.")
        conn.execute("DELETE FROM skus WHERE id = ?", (sku_id,))
        return {"ok": True}


@app.post("/api/inventory/bulk-delete")
def api_bulk_delete_skus(payload: BulkIdsIn):
    if not payload.ids:
        return {"deleted": 0}
    with db_transaction() as conn:
        placeholders = ",".join("?" for _ in payload.ids)
        used = conn.execute(
            f"SELECT COUNT(*) AS c FROM dispatch_items WHERE sku_id IN ({placeholders})",
            payload.ids,
        ).fetchone()["c"]
        if used > 0:
            raise HTTPException(status_code=400, detail="Selected SKUs include items with dispatch records.")
        cur = conn.execute(f"DELETE FROM skus WHERE id IN ({placeholders})", payload.ids)
        return {"deleted": cur.rowcount}


@app.post("/api/inventory/opening-balance")
def api_opening_balance(payload: OpeningBalanceBatchIn):
    if not payload.entries:
        raise HTTPException(status_code=400, detail="No opening balance entries provided.")
    l_date = payload.log_date or today_str()
    ts = now_str()
    updated = 0

    with db_transaction() as conn:
        for entry in payload.entries:
            try:
                did_update = apply_opening_stock_entry(
                    conn,
                    sku_id=entry.sku_id,
                    mode=entry.mode,
                    qty=entry.qty,
                    log_date=l_date,
                    note=entry.note,
                    ts=ts,
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if did_update:
                updated += 1
    return {"updated": updated, "log_date": l_date}


@app.get("/api/inventory/opening-template")
def api_opening_stock_template():
    conn = get_connection()
    try:
        data = build_opening_stock_template_bytes(conn)
    finally:
        conn.close()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="SmartOrderPro_Opening_Stock_Template.xlsx"',
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        },
    )


@app.post("/api/inventory/import-opening-excel")
async def api_import_opening_excel(
    file: UploadFile = File(...),
    log_date: Optional[str] = Form(None),
    mode: str = Form("add"),
):
    if not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Please upload a valid .xlsx Excel file.")
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        stats = import_opening_stock_excel(tmp_path, log_date=log_date, mode=mode)
        return {"ok": True, "stats": stats}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


@app.get("/api/opening-balance/summary")
def api_opening_balance_summary(dept: str = "", search: str = ""):
    conn = get_connection()
    try:
        today = today_str()
        items = _fetch_inventory_enriched(conn, dept=dept, search=search)
        today_logs = conn.execute(
            """
            SELECT l.*, s.item_name, s.dept, s.packing
            FROM inventory_logs l
            JOIN skus s ON s.id = l.sku_id
            WHERE l.log_date = ? AND l.entry_type IN ('OPENING_ADD', 'OPENING_SET', 'MANUAL_EDIT')
            ORDER BY l.id DESC
            """,
            (today,),
        ).fetchall()
        today_added = sum(max(0, int(l["qty_change"])) for l in today_logs)
        today_skus = len({l["sku_id"] for l in today_logs})

        all_items = _fetch_inventory_enriched(conn)
        total_on_hand = sum(int(x["stock_on_hand"]) for x in all_items)
        total_assigned = sum(int(x["total_assigned"]) for x in all_items)
        total_available = sum(int(x["available_stock"]) for x in all_items)
        stocked_skus = sum(1 for x in all_items if int(x["stock_on_hand"]) > 0)

        dept_stock = {}
        for x in all_items:
            d = x["dept"]
            if d not in dept_stock:
                dept_stock[d] = {"dept": d, "on_hand": 0, "assigned": 0, "available": 0, "skus_with_stock": 0, "total_skus": 0}
            dept_stock[d]["on_hand"] += int(x["stock_on_hand"])
            dept_stock[d]["assigned"] += int(x["total_assigned"])
            dept_stock[d]["available"] += int(x["available_stock"])
            dept_stock[d]["total_skus"] += 1
            if int(x["stock_on_hand"]) > 0:
                dept_stock[d]["skus_with_stock"] += 1

        top_stocked = sorted(
            [x for x in all_items if int(x["stock_on_hand"]) > 0],
            key=lambda x: (-int(x["stock_on_hand"]), x["item_name"]),
        )[:8]

        recent_logs = [
            dict(r)
            for r in conn.execute(
                """
                SELECT l.*, s.item_name, s.dept, s.packing
                FROM inventory_logs l
                JOIN skus s ON s.id = l.sku_id
                ORDER BY l.id DESC LIMIT 120
                """
            ).fetchall()
        ]

        return {
            "today": today,
            "kpis": {
                "total_on_hand": total_on_hand,
                "total_assigned": total_assigned,
                "total_available": total_available,
                "stocked_skus": stocked_skus,
                "total_skus": len(all_items),
                "today_added": today_added,
                "today_skus_updated": today_skus,
            },
            "dept_stock": list(dept_stock.values()),
            "top_stocked": top_stocked,
            "items": items,
            "logs": recent_logs,
        }
    finally:
        conn.close()


@app.get("/api/inventory/logs")
def api_inventory_logs(sku_id: Optional[int] = None, limit: int = 200):
    conn = get_connection()
    try:
        sql = """
            SELECT l.*, s.item_name, s.dept, s.packing
            FROM inventory_logs l
            JOIN skus s ON s.id = l.sku_id
            WHERE 1=1
        """
        params: list = []
        if sku_id is not None:
            sql += " AND l.sku_id = ?"
            params.append(sku_id)
        sql += " ORDER BY l.id DESC LIMIT ?"
        params.append(limit)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        return {"logs": rows}
    finally:
        conn.close()


# -------------------- Orders & Strict Stock Assignment --------------------

@app.get("/api/orders")
def api_list_orders(
    dept: str = "",
    party_id: Optional[int] = None,
    status: str = "",
    search: str = "",
):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]
        orders = _fetch_orders_enriched(conn, privacy, dept=dept, party_id=party_id, status=status, search=search)
        party_summary = _fetch_party_summary(conn, privacy, search=search if party_id is None else "")
        return {"orders": orders, "party_summary": party_summary}
    finally:
        conn.close()


@app.post("/api/orders")
def api_create_order(payload: OrderIn):
    o_date = payload.order_date or today_str()
    ts = now_str()
    with db_transaction() as conn:
        party = conn.execute("SELECT id, party_code FROM parties WHERE id = ?", (payload.party_id,)).fetchone()
        if not party:
            raise HTTPException(status_code=404, detail="Party not found.")
        snap = get_sku_stock_snapshot(conn, payload.sku_id)
        if not snap:
            raise HTTPException(status_code=404, detail="SKU not found.")

        if payload.assigned_qty > payload.ordered_qty:
            raise HTTPException(status_code=400, detail="Assigned quantity cannot exceed ordered quantity.")
        if payload.assigned_qty > snap["available_stock"]:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Insufficient available stock for {snap['item_name']} (Pack {snap['packing']}). "
                    f"Available: {snap['available_stock']}, Requested: {payload.assigned_qty}."
                ),
            )

        order_no = payload.order_no.strip() or f"ORD-{o_date.replace('-', '')}-{int(datetime.now().timestamp()) % 10000}"
        cur = conn.execute(
            """
            INSERT INTO orders (order_no, order_date, party_id, sku_id, ordered_qty, assigned_qty, dispatched_qty, priority, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (order_no, o_date, payload.party_id, payload.sku_id, payload.ordered_qty, payload.assigned_qty, payload.priority, payload.notes.strip(), ts, ts),
        )
        return {"id": cur.lastrowid, "order_no": order_no}


@app.put("/api/orders/{order_id}")
def api_update_order(order_id: int, payload: OrderUpdateIn):
    ts = now_str()
    with db_transaction() as conn:
        existing = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Order not found.")

        new_party_id = payload.party_id if payload.party_id is not None else existing["party_id"]
        new_sku_id = payload.sku_id if payload.sku_id is not None else existing["sku_id"]
        new_ordered = payload.ordered_qty if payload.ordered_qty is not None else existing["ordered_qty"]
        new_assigned = payload.assigned_qty if payload.assigned_qty is not None else existing["assigned_qty"]
        dispatched = int(existing["dispatched_qty"])

        if new_sku_id != existing["sku_id"] and (existing["assigned_qty"] > 0 or dispatched > 0):
            raise HTTPException(
                status_code=400,
                detail="Cannot change SKU of an order that already has assigned or dispatched boxes.",
            )
        if new_ordered < dispatched:
            raise HTTPException(
                status_code=400,
                detail=f"Ordered qty ({new_ordered}) cannot be less than already dispatched qty ({dispatched}).",
            )
        if new_assigned + dispatched > new_ordered:
            raise HTTPException(
                status_code=400,
                detail=f"Assigned ({new_assigned}) + Dispatched ({dispatched}) cannot exceed Ordered ({new_ordered}).",
            )

        # Strict stock check if assigned_qty increased
        delta_assign = new_assigned - int(existing["assigned_qty"])
        if delta_assign > 0:
            snap = get_sku_stock_snapshot(conn, new_sku_id)
            if delta_assign > snap["available_stock"]:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Insufficient available stock for {snap['item_name']} (Pack {snap['packing']}). "
                        f"Available: {snap['available_stock']}, Additional needed: {delta_assign}."
                    ),
                )

        conn.execute(
            """
            UPDATE orders
            SET order_no = ?, order_date = ?, party_id = ?, sku_id = ?,
                ordered_qty = ?, assigned_qty = ?, priority = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.order_no.strip() if payload.order_no is not None else existing["order_no"],
                payload.order_date if payload.order_date is not None else existing["order_date"],
                new_party_id,
                new_sku_id,
                new_ordered,
                new_assigned,
                payload.priority if payload.priority is not None else existing["priority"],
                payload.notes.strip() if payload.notes is not None else existing["notes"],
                ts,
                order_id,
            ),
        )
        return {"ok": True}


@app.post("/api/orders/assign")
def api_assign_stock(payload: OrderAssignIn):
    with db_transaction() as conn:
        order = conn.execute(
            """
            SELECT o.*, p.party_code, s.item_name, s.packing
            FROM orders o
            JOIN parties p ON p.id = o.party_id
            JOIN skus s ON s.id = o.sku_id
            WHERE o.id = ?
            """,
            (payload.order_id,),
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found.")

        pending = int(order["ordered_qty"]) - int(order["assigned_qty"]) - int(order["dispatched_qty"])
        if payload.qty > pending:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot assign {payload.qty} boxes; only {pending} pending boxes remain on this order.",
            )

        snap = get_sku_stock_snapshot(conn, order["sku_id"])
        if payload.qty > snap["available_stock"]:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Stock Lock Blocked! '{snap['item_name']}' (Pack {snap['packing']}): "
                    f"Available = {snap['available_stock']} box(es), "
                    f"Already Assigned = {snap['total_assigned']} box(es), "
                    f"Requested = {payload.qty} box(es)."
                ),
            )

        conn.execute(
            "UPDATE orders SET assigned_qty = assigned_qty + ?, updated_at = ? WHERE id = ?",
            (payload.qty, now_str(), payload.order_id),
        )
        return {
            "ok": True,
            "assigned_added": payload.qty,
            "new_available_stock": snap["available_stock"] - payload.qty,
        }


@app.post("/api/orders/unassign")
def api_unassign_stock(payload: OrderAssignIn):
    with db_transaction() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (payload.order_id,)).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found.")
        rel = min(payload.qty, int(order["assigned_qty"]))
        if rel <= 0:
            raise HTTPException(status_code=400, detail="No assigned stock to release on this order.")
        conn.execute(
            "UPDATE orders SET assigned_qty = assigned_qty - ?, updated_at = ? WHERE id = ?",
            (rel, now_str(), payload.order_id),
        )
        return {"ok": True, "released": rel}


@app.delete("/api/orders/{order_id}")
def api_delete_order(order_id: int):
    with db_transaction() as conn:
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        return {"ok": True}


@app.post("/api/orders/bulk-delete")
def api_bulk_delete_orders(payload: BulkIdsIn):
    if not payload.ids:
        return {"deleted": 0}
    with db_transaction() as conn:
        placeholders = ",".join("?" for _ in payload.ids)
        cur = conn.execute(f"DELETE FROM orders WHERE id IN ({placeholders})", payload.ids)
        return {"deleted": cur.rowcount}


@app.post("/api/orders/import-excel")
async def api_import_excel(
    file: UploadFile = File(...),
    replace_existing: bool = Form(False),
):
    if not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Please upload a valid .xlsx Excel file.")
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        tmp.write(content)
        tmp_path = tmp.name
    try:
        stats = import_order_excel(tmp_path, replace_existing_orders=replace_existing)
        return {"ok": True, "stats": stats}
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


# -------------------- Smart Order Decider (Optional) --------------------

@app.get("/api/smart-decider")
def api_smart_decider(strategy: Optional[str] = None):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        strat = strategy or settings["smart_decider_strategy"]
        data = compute_smart_order_decisions(conn, strat)
        privacy = settings["privacy_mask_enabled"]
        for row in data["all_rows"]:
            row["actual_name_display"] = _mask_name(row.get("actual_name", ""), privacy)
            if privacy:
                row["actual_name"] = ""
        data["enabled"] = settings["smart_decider_enabled"]
        return data
    finally:
        conn.close()


def _assign_coverable_for_party(conn, party_id: int, ts: str) -> int:
    """Assign all currently free physical stock toward pending order lines of a party."""
    orders = conn.execute(
        """
        SELECT o.*
        FROM orders o
        WHERE o.party_id = ?
        ORDER BY o.id ASC
        """,
        (party_id,),
    ).fetchall()
    newly_assigned = 0
    for o in orders:
        pending = int(o["ordered_qty"]) - int(o["assigned_qty"]) - int(o["dispatched_qty"])
        if pending <= 0:
            continue
        snap = get_sku_stock_snapshot(conn, o["sku_id"])
        alloc = min(pending, snap["available_stock"])
        if alloc > 0:
            conn.execute(
                "UPDATE orders SET assigned_qty = assigned_qty + ?, updated_at = ? WHERE id = ?",
                (alloc, ts, o["id"]),
            )
            newly_assigned += alloc
    return newly_assigned


@app.post("/api/smart-decider/apply")
def api_smart_decider_apply(payload: SmartApplyIn):
    """
    Atomically assigns (and optionally creates Dispatch Challan for)
    all coverable pending orders of a party using strict stock locking.
    """
    ts = now_str()
    d_date = today_str()
    with db_transaction() as conn:
        party = conn.execute("SELECT * FROM parties WHERE id = ?", (payload.party_id,)).fetchone()
        if not party:
            raise HTTPException(status_code=404, detail="Party not found.")

        total_newly_assigned = _assign_coverable_for_party(conn, payload.party_id, ts)

        challan_no = None
        dispatch_id = None
        if payload.auto_dispatch:
            ready_orders = conn.execute(
                "SELECT * FROM orders WHERE party_id = ? AND assigned_qty > 0",
                (payload.party_id,),
            ).fetchall()
            if not ready_orders:
                raise HTTPException(status_code=400, detail="No available stock could be assigned to dispatch.")
            dispatch_id, challan_no = _create_dispatch_internal(
                conn=conn,
                party_id=payload.party_id,
                dispatch_date=d_date,
                vehicle_no=payload.vehicle_no,
                driver_name="",
                driver_phone="",
                transporter=payload.transporter,
                lr_no="",
                status="Dispatched",
                remarks=payload.remarks or "Auto-dispatched via Smart Order Decider",
                lines=[{"order_id": r["id"], "qty": int(r["assigned_qty"])} for r in ready_orders],
            )
        elif total_newly_assigned == 0:
            raise HTTPException(status_code=400, detail="No available stock to assign for this party's pending items.")

        return {
            "ok": True,
            "party_code": party["party_code"],
            "newly_assigned_boxes": total_newly_assigned,
            "dispatch_id": dispatch_id,
            "challan_no": challan_no,
        }


class PlannerSimulateIn(BaseModel):
    selected_party_ids: List[int] = Field(default_factory=list)
    small_threshold: int = Field(default=15, ge=1, le=500)


@app.post("/api/planner/simulate")
def api_planner_simulate(payload: PlannerSimulateIn):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]
        data = simulate_daily_plan(
            conn,
            selected_party_ids=payload.selected_party_ids,
            small_threshold=payload.small_threshold,
        )
        for p in data["parties"]:
            p["actual_name_display"] = _mask_name(p.get("actual_name", ""), privacy)
            if privacy:
                p["actual_name"] = ""
        for sku in data["sku_ledger"]:
            for wp in sku["waiting_parties"]:
                wp["actual_name_display"] = _mask_name(wp.get("actual_name", ""), privacy)
                if privacy:
                    wp["actual_name"] = ""
        return data
    finally:
        conn.close()


@app.post("/api/planner/lock-selected")
def api_planner_lock_selected(payload: PlannerSimulateIn):
    if not payload.selected_party_ids:
        raise HTTPException(status_code=400, detail="Select at least one party first.")
    ts = now_str()
    total_locked = 0
    locked_parties = 0
    with db_transaction() as conn:
        seen = set()
        for pid in payload.selected_party_ids:
            if pid in seen:
                continue
            seen.add(pid)
            party = conn.execute("SELECT id FROM parties WHERE id = ?", (pid,)).fetchone()
            if not party:
                continue
            qty = _assign_coverable_for_party(conn, pid, ts)
            if qty > 0:
                total_locked += qty
                locked_parties += 1
    if total_locked == 0:
        raise HTTPException(status_code=400, detail="No free physical stock available to lock for selected parties.")
    return {
        "ok": True,
        "locked_parties": locked_parties,
        "total_newly_locked": total_locked,
    }


@app.get("/api/planner/worker-sheet")
def api_planner_worker_sheet(
    party_ids: str = "",
    fmt: Literal["xlsx", "pdf"] = "pdf",
    small_threshold: int = Query(15, ge=1, le=500),
):
    selected_ids: List[int] = []
    for tok in party_ids.split(","):
        tok = tok.strip()
        if tok.isdigit():
            selected_ids.append(int(tok))

    conn = get_connection()
    try:
        data = simulate_daily_plan(conn, selected_party_ids=selected_ids, small_threshold=small_threshold)
    finally:
        conn.close()

    if selected_ids:
        target_parties = [p for p in data["parties"] if p["selected"]]
    else:
        target_parties = [
            p for p in data["parties"] if p["state_key"] in ("ready", "packed") and (p["total_assigned"] + p["coverable_after_plan"]) > 0
        ]

    headers = [
        "#",
        "Party Code",
        "Size",
        "Item Name",
        "Dept",
        "Pack",
        "Already Packed",
        "Pick & Pack Now",
        "Total Ready",
        "Still Short",
        "Status",
    ]
    rows: List[List[Any]] = []
    total_pick = 0
    total_already = 0
    for rank, p in enumerate(target_parties, start=1):
        for ln in p["lines"]:
            pick_qty = ln["planned_pack"]
            already_qty = ln["assigned_qty"]
            short_qty = ln["line_short"]
            if pick_qty <= 0 and already_qty <= 0 and short_qty <= 0:
                continue
            total_pick += pick_qty
            total_already += already_qty
            rows.append(
                [
                    rank,
                    p["party_code"],
                    p["size_tier"],
                    ln["item_name"],
                    ln["dept"],
                    ln["packing"],
                    already_qty,
                    pick_qty,
                    already_qty + pick_qty,
                    short_qty if short_qty > 0 else "-",
                    "READY" if short_qty == 0 else f"SHORT -{short_qty}",
                ]
            )

    stamp = today_str()
    title = f"Today's Worker Packing & Dispatch Sheet ({stamp})"
    subtitle = (
        f"Parties: {len(target_parties)} | Pick & Pack Now: {total_pick} boxes | "
        f"Already Packed: {total_already} boxes | Total to Dispatch: {total_pick + total_already} boxes (Party Codes Only)"
    )

    if fmt == "xlsx":
        out = build_excel_bytes(title, headers, rows, subtitle=subtitle)
        return Response(
            content=out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="Worker_Action_Sheet_{stamp}.xlsx"'},
        )
    out = build_pdf_bytes(title, headers, rows, subtitle=subtitle, landscape_mode=True)
    return Response(
        content=out,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Worker_Action_Sheet_{stamp}.pdf"'},
    )


# -------------------- Dispatch Center --------------------

def _generate_challan_no(conn, d_date: str) -> str:
    prefix = f"DSP-{d_date.replace('-', '')}-"
    row = conn.execute(
        "SELECT challan_no FROM dispatches WHERE challan_no LIKE ? ORDER BY id DESC LIMIT 1",
        (f"{prefix}%",),
    ).fetchone()
    if not row:
        return f"{prefix}001"
    try:
        seq = int(row["challan_no"].split("-")[-1]) + 1
    except ValueError:
        seq = 1
    return f"{prefix}{seq:03d}"


def _create_dispatch_internal(
    conn,
    party_id: int,
    dispatch_date: str,
    vehicle_no: str,
    driver_name: str,
    driver_phone: str,
    transporter: str,
    lr_no: str,
    status: str,
    remarks: str,
    lines: List[dict],
):
    if not lines:
        raise HTTPException(status_code=400, detail="Select at least one order item to dispatch.")
    ts = now_str()
    challan_no = _generate_challan_no(conn, dispatch_date)

    # Validate stock & quantities first
    validated = []
    for ln in lines:
        oid = int(ln["order_id"])
        qty = int(ln["qty"])
        if qty <= 0:
            continue
        order = conn.execute(
            """
            SELECT o.*, s.item_name, s.dept, s.packing
            FROM orders o
            JOIN skus s ON s.id = o.sku_id
            WHERE o.id = ? AND o.party_id = ?
            """,
            (oid, party_id),
        ).fetchone()
        if not order:
            raise HTTPException(status_code=404, detail=f"Order ID {oid} not found for selected party.")

        remaining_to_dispatch = int(order["ordered_qty"]) - int(order["dispatched_qty"])
        if qty > remaining_to_dispatch:
            raise HTTPException(
                status_code=400,
                detail=f"{order['item_name']}: dispatch qty ({qty}) exceeds remaining order qty ({remaining_to_dispatch}).",
            )

        use_assigned = min(int(order["assigned_qty"]), qty)
        need_free = qty - use_assigned
        snap = get_sku_stock_snapshot(conn, order["sku_id"])
        if need_free > snap["available_stock"]:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Stock Lock Blocked for '{order['item_name']}' (Pack {order['packing']})! "
                    f"Need {need_free} unreserved box(es), Available = {snap['available_stock']} box(es) "
                    f"(Total On-Hand: {snap['stock_on_hand']}, Assigned Elsewhere: {snap['total_assigned']})."
                ),
            )
        validated.append((order, qty, use_assigned, snap["stock_on_hand"]))

    if not validated:
        raise HTTPException(status_code=400, detail="No valid positive dispatch quantities provided.")

    cur = conn.execute(
        """
        INSERT INTO dispatches (challan_no, dispatch_date, party_id, vehicle_no, driver_name, driver_phone, transporter, lr_no, status, remarks, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            challan_no,
            dispatch_date,
            party_id,
            vehicle_no.strip(),
            driver_name.strip(),
            driver_phone.strip(),
            transporter.strip(),
            lr_no.strip(),
            status,
            remarks.strip(),
            ts,
            ts,
        ),
    )
    dispatch_id = cur.lastrowid

    for order, qty, use_assigned, _ in validated:
        # Re-read current stock_on_hand inside loop in case multiple lines in same dispatch share an SKU!
        cur_sku = conn.execute("SELECT stock_on_hand FROM skus WHERE id = ?", (order["sku_id"],)).fetchone()
        prev_stock = int(cur_sku["stock_on_hand"])
        new_stock = prev_stock - qty
        if new_stock < 0:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient total stock for {order['item_name']} across combined dispatch lines.",
            )

        conn.execute(
            """
            UPDATE orders
            SET assigned_qty = assigned_qty - ?, dispatched_qty = dispatched_qty + ?, updated_at = ?
            WHERE id = ?
            """,
            (use_assigned, qty, ts, order["id"]),
        )
        conn.execute(
            "UPDATE skus SET stock_on_hand = ?, updated_at = ? WHERE id = ?",
            (new_stock, ts, order["sku_id"]),
        )
        conn.execute(
            """
            INSERT INTO inventory_logs (sku_id, log_date, entry_type, qty_change, previous_stock, resulting_stock, note, created_at)
            VALUES (?, ?, 'DISPATCH_OUT', ?, ?, ?, ?, ?)
            """,
            (order["sku_id"], dispatch_date, -qty, prev_stock, new_stock, f"Dispatched via {challan_no}", ts),
        )
        conn.execute(
            "INSERT INTO dispatch_items (dispatch_id, order_id, sku_id, qty) VALUES (?, ?, ?, ?)",
            (dispatch_id, order["id"], order["sku_id"], qty),
        )

    return dispatch_id, challan_no


@app.get("/api/dispatches")
def api_list_dispatches(party_id: Optional[int] = None, status: str = "", search: str = ""):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]
        dispatches = _fetch_dispatches_enriched(conn, privacy, party_id=party_id, status=status, search=search)
        # Also return Ready-to-Dispatch Queue (parties with assigned_qty > 0)
        ready_orders = [
            o for o in _fetch_orders_enriched(conn, privacy)
            if o["assigned_qty"] > 0
        ]
        return {"dispatches": dispatches, "ready_queue": ready_orders}
    finally:
        conn.close()


@app.post("/api/dispatches")
def api_create_dispatch(payload: DispatchCreateIn):
    d_date = payload.dispatch_date or today_str()
    with db_transaction() as conn:
        party = conn.execute("SELECT id FROM parties WHERE id = ?", (payload.party_id,)).fetchone()
        if not party:
            raise HTTPException(status_code=404, detail="Party not found.")
        dispatch_id, challan_no = _create_dispatch_internal(
            conn=conn,
            party_id=payload.party_id,
            dispatch_date=d_date,
            vehicle_no=payload.vehicle_no,
            driver_name=payload.driver_name,
            driver_phone=payload.driver_phone,
            transporter=payload.transporter,
            lr_no=payload.lr_no,
            status=payload.status,
            remarks=payload.remarks,
            lines=[ln.model_dump() for ln in payload.items],
        )
        return {"id": dispatch_id, "challan_no": challan_no}


@app.put("/api/dispatches/{dispatch_id}")
def api_update_dispatch(dispatch_id: int, payload: DispatchUpdateIn):
    with db_transaction() as conn:
        row = conn.execute("SELECT * FROM dispatches WHERE id = ?", (dispatch_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dispatch record not found.")
        conn.execute(
            """
            UPDATE dispatches
            SET dispatch_date = ?, vehicle_no = ?, driver_name = ?, driver_phone = ?,
                transporter = ?, lr_no = ?, status = ?, remarks = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                payload.dispatch_date if payload.dispatch_date is not None else row["dispatch_date"],
                payload.vehicle_no.strip() if payload.vehicle_no is not None else row["vehicle_no"],
                payload.driver_name.strip() if payload.driver_name is not None else row["driver_name"],
                payload.driver_phone.strip() if payload.driver_phone is not None else row["driver_phone"],
                payload.transporter.strip() if payload.transporter is not None else row["transporter"],
                payload.lr_no.strip() if payload.lr_no is not None else row["lr_no"],
                payload.status if payload.status is not None else row["status"],
                payload.remarks.strip() if payload.remarks is not None else row["remarks"],
                now_str(),
                dispatch_id,
            ),
        )
        return {"ok": True}


def _delete_dispatch_internal(conn, dispatch_id: int, restore_stock: bool = True):
    row = conn.execute("SELECT * FROM dispatches WHERE id = ?", (dispatch_id,)).fetchone()
    if not row:
        return False
    ts = now_str()
    if restore_stock:
        items = conn.execute("SELECT * FROM dispatch_items WHERE dispatch_id = ?", (dispatch_id,)).fetchall()
        for it in items:
            qty = int(it["qty"])
            sku = conn.execute("SELECT stock_on_hand FROM skus WHERE id = ?", (it["sku_id"],)).fetchone()
            if sku:
                prev = int(sku["stock_on_hand"])
                new_st = prev + qty
                conn.execute("UPDATE skus SET stock_on_hand = ?, updated_at = ? WHERE id = ?", (new_st, ts, it["sku_id"]))
                conn.execute(
                    """
                    INSERT INTO inventory_logs (sku_id, log_date, entry_type, qty_change, previous_stock, resulting_stock, note, created_at)
                    VALUES (?, ?, 'DISPATCH_REVERT', ?, ?, ?, ?, ?)
                    """,
                    (it["sku_id"], today_str(), qty, prev, new_st, f"Reverted deleted challan {row['challan_no']}", ts),
                )
            if it["order_id"]:
                conn.execute(
                    """
                    UPDATE orders
                    SET dispatched_qty = MAX(0, dispatched_qty - ?), updated_at = ?
                    WHERE id = ?
                    """,
                    (qty, ts, it["order_id"]),
                )
    conn.execute("DELETE FROM dispatches WHERE id = ?", (dispatch_id,))
    return True


@app.delete("/api/dispatches/{dispatch_id}")
def api_delete_dispatch(dispatch_id: int, restore_stock: bool = True):
    with db_transaction() as conn:
        ok = _delete_dispatch_internal(conn, dispatch_id, restore_stock=restore_stock)
        if not ok:
            raise HTTPException(status_code=404, detail="Dispatch record not found.")
        return {"ok": True}


@app.post("/api/dispatches/bulk-delete")
def api_bulk_delete_dispatches(payload: BulkIdsIn, restore_stock: bool = True):
    deleted = 0
    with db_transaction() as conn:
        for did in payload.ids:
            if _delete_dispatch_internal(conn, did, restore_stock=restore_stock):
                deleted += 1
    return {"deleted": deleted}


@app.get("/api/dispatches/{dispatch_id}/challan-pdf")
def api_dispatch_challan_pdf(dispatch_id: int):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        rows = _fetch_dispatches_enriched(conn, settings["privacy_mask_enabled"], ids=[dispatch_id])
        if not rows:
            raise HTTPException(status_code=404, detail="Dispatch not found.")
        d = rows[0]
        party_label = d["party_code"] if settings["privacy_mask_enabled"] else (
            f"{d['party_code']} ({d['actual_name']})" if d["actual_name"] else d["party_code"]
        )
        pdf_bytes = build_challan_pdf(d, party_label)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{d["challan_no"]}.pdf"'},
        )
    finally:
        conn.close()


# -------------------- Reports --------------------

@app.get("/api/reports/{report_type}")
def api_reports(report_type: str, search: str = "", dept: str = ""):
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]

        if report_type == "party_completion":
            rows = _fetch_party_summary(conn, privacy, search=search)
            return {"report_type": report_type, "rows": rows}
        elif report_type == "dept_summary":
            rows = conn.execute(
                """
                SELECT s.dept,
                       COUNT(DISTINCT s.id) AS total_skus,
                       COALESCE(SUM(s.stock_on_hand), 0) AS total_on_hand,
                       COALESCE(agg.total_ordered, 0) AS total_ordered,
                       COALESCE(agg.total_assigned, 0) AS total_assigned,
                       COALESCE(agg.total_dispatched, 0) AS total_dispatched
                FROM skus s
                LEFT JOIN (
                    SELECT s2.dept,
                           SUM(o.ordered_qty) AS total_ordered,
                           SUM(o.assigned_qty) AS total_assigned,
                           SUM(o.dispatched_qty) AS total_dispatched
                    FROM orders o
                    JOIN skus s2 ON s2.id = o.sku_id
                    GROUP BY s2.dept
                ) agg ON agg.dept = s.dept
                GROUP BY s.dept
                ORDER BY total_ordered DESC
                """
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["available_stock"] = max(0, int(d["total_on_hand"]) - int(d["total_assigned"]))
                d["pending_qty"] = max(0, int(d["total_ordered"]) - int(d["total_assigned"]) - int(d["total_dispatched"]))
                d["fulfillment_pct"] = (
                    round(((int(d["total_assigned"]) + int(d["total_dispatched"])) / int(d["total_ordered"])) * 100, 1)
                    if int(d["total_ordered"]) > 0
                    else 0.0
                )
                out.append(d)
            return {"report_type": report_type, "rows": out}
        elif report_type == "shortage":
            rows = _fetch_inventory_enriched(conn, dept=dept, stock_filter="shortage", search=search)
            return {"report_type": report_type, "rows": rows}
        elif report_type == "inventory_status":
            rows = _fetch_inventory_enriched(conn, dept=dept, search=search)
            return {"report_type": report_type, "rows": rows}
        elif report_type == "dispatch_register":
            rows = _fetch_dispatches_enriched(conn, privacy, search=search)
            return {"report_type": report_type, "rows": rows}
        elif report_type == "opening_balance_log":
            sql = """
                SELECT l.*, s.item_name, s.dept, s.packing
                FROM inventory_logs l
                JOIN skus s ON s.id = l.sku_id
                WHERE 1=1
            """
            params = []
            if dept:
                sql += " AND UPPER(s.dept) = UPPER(?)"
                params.append(dept)
            if search:
                like = f"%{search.strip()}%"
                sql += " AND (s.item_name LIKE ? OR l.entry_type LIKE ? OR l.note LIKE ?)"
                params.extend([like, like, like])
            sql += " ORDER BY l.id DESC LIMIT 500"
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return {"report_type": report_type, "rows": rows}
        else:
            raise HTTPException(status_code=400, detail=f"Unknown report type: {report_type}")
    finally:
        conn.close()


# -------------------- Universal Excel & PDF Exports --------------------

@app.get("/api/export/{entity}/{fmt}")
def api_export(
    entity: str,
    fmt: Literal["xlsx", "pdf"],
    ids: str = "",
    dept: str = "",
    party_id: Optional[int] = None,
    status: str = "",
    stock_filter: str = "",
    search: str = "",
    strategy: str = "max_parties",
):
    id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()] if ids else None
    conn = get_connection()
    try:
        settings = _get_settings_dict(conn)
        privacy = settings["privacy_mask_enabled"]

        if entity == "orders":
            data = _fetch_orders_enriched(
                conn, privacy, dept=dept, party_id=party_id, status=status, search=search, ids=id_list
            )
            title = "Orders & Fulfillment List"
            headers = ["Order No", "Date", "Party Code", "Item Name", "Dept", "Packing", "Ordered", "Assigned", "Dispatched", "Pending", "Avail Stock", "Status", "Done %"]
            rows = [
                [
                    r["order_no"], r["order_date"], r["party_code"], r["item_name"], r["dept"],
                    r["packing"], r["ordered_qty"], r["assigned_qty"], r["dispatched_qty"],
                    r["pending_qty"], r["available_stock"], r["status"], f"{r['completion_pct']}%",
                ]
                for r in data
            ]
        elif entity in ("party_summary", "parties", "report_party_completion"):
            data = _fetch_party_summary(conn, privacy, search=search, ids=id_list)
            title = "Party Orders & Completion Report"
            if privacy:
                headers = ["Party Code", "Name Status", "City", "Lines", "Ordered", "Assigned", "Dispatched", "Pending", "Done %", "Status"]
                rows = [
                    [
                        r["party_code"], "Protected", r["city"], r["line_count"],
                        r["total_ordered"], r["total_assigned"], r["total_dispatched"],
                        r["total_pending"], f"{r['completion_pct']}%", r["status"],
                    ]
                    for r in data
                ]
            else:
                headers = ["Party Code", "Actual Name", "Contact", "City", "Lines", "Ordered", "Assigned", "Dispatched", "Pending", "Done %", "Status"]
                rows = [
                    [
                        r["party_code"], r["actual_name"], r["contact"], r["city"], r["line_count"],
                        r["total_ordered"], r["total_assigned"], r["total_dispatched"],
                        r["total_pending"], f"{r['completion_pct']}%", r["status"],
                    ]
                    for r in data
                ]
        elif entity in ("inventory", "report_inventory_status", "report_shortage"):
            sf = "shortage" if entity == "report_shortage" else stock_filter
            data = _fetch_inventory_enriched(conn, dept=dept, stock_filter=sf, search=search, ids=id_list)
            title = "Inventory Shortage Report" if entity == "report_shortage" else "Inventory & Opening Balance Report"
            headers = ["Item Name", "Dept", "Packing", "Opening Bal", "Open Date", "On Hand", "Assigned", "Available", "Pending Demand", "Shortfall", "Status"]
            rows = [
                [
                    r["item_name"], r["dept"], r["packing"], r["last_opening_balance"],
                    r["last_opening_date"] or "-", r["stock_on_hand"], r["total_assigned"],
                    r["available_stock"], r["pending_demand"], r["shortfall"], r["health_status"],
                ]
                for r in data
            ]
        elif entity in ("dispatches", "report_dispatch_register"):
            data = _fetch_dispatches_enriched(conn, privacy, party_id=party_id, status=status, search=search, ids=id_list)
            title = "Dispatch Register"
            headers = ["Dispatch Ref", "Date", "Party Code", "Total Boxes", "Items", "Vehicle / Note", "Status", "Remarks"]
            rows = [
                [
                    r["challan_no"], r["dispatch_date"], r["party_code"], r["total_boxes"],
                    r["items_summary"], r["vehicle_no"], r["status"], r["remarks"],
                ]
                for r in data
            ]
        elif entity == "opening_balance":
            data = _fetch_inventory_enriched(conn, dept=dept, search=search, ids=id_list)
            title = "Daily Opening Balance Sheet"
            headers = ["Item Name", "Dept", "Packing", "Last Opening Bal", "Opening Date", "On Hand", "Assigned (Locked)", "Available Free"]
            rows = [
                [
                    r["item_name"], r["dept"], r["packing"], r["last_opening_balance"],
                    r["last_opening_date"] or "-", r["stock_on_hand"], r["total_assigned"], r["available_stock"],
                ]
                for r in data
            ]
        elif entity == "departments":
            data = _fetch_departments_enriched(conn, search=search, ids=id_list)
            title = "Department Master Report"
            headers = ["Dept Code", "Department Name", "Description", "Head", "SKUs", "On Hand", "Available", "Ordered", "Dispatched", "Pending"]
            rows = [
                [
                    r["dept_code"], r["dept_name"], r["description"], r["head_name"], r["sku_count"],
                    r["total_on_hand"], r["available_stock"], r["total_ordered"], r["total_dispatched"], r["pending_qty"],
                ]
                for r in data
            ]
        elif entity == "smart_decider":
            sd = compute_smart_order_decisions(conn, strategy)
            data = sd["all_rows"]
            if id_list:
                data = [r for r in data if r["party_id"] in id_list]
            title = f"Smart Order Decider Plan ({strategy})"
            headers = ["Party Code", "Decision Tag", "Ordered", "Dispatched", "Assigned", "Pending", "Coverable Now", "Shortfall", "Readiness %", "Notes"]
            rows = [
                [
                    r["party_code"], r["status_tag"], r["total_ordered"], r["total_dispatched"],
                    r["total_assigned"], r["total_pending"], r["coverable_now"], r["shortfall_qty"],
                    f"{r['readiness_pct']}%", r.get("reason", ""),
                ]
                for r in data
            ]
        elif entity in ("inventory_logs", "report_opening_balance_log"):
            rep = api_reports("opening_balance_log", search=search, dept=dept)
            data = rep["rows"]
            if id_list:
                data = [r for r in data if r["id"] in id_list]
            title = "Inventory & Opening Balance Movement Log"
            headers = ["Log ID", "Date", "Item Name", "Dept", "Packing", "Type", "Qty Change", "Prev Stock", "New Stock", "Note"]
            rows = [
                [
                    r["id"], r["log_date"], r["item_name"], r["dept"], r["packing"],
                    r["entry_type"], r["qty_change"], r["previous_stock"], r["resulting_stock"], r["note"],
                ]
                for r in data
            ]
        elif entity in ("dashboard", "report_dept_summary"):
            rep = api_reports("dept_summary")
            data = rep["rows"]
            title = "Department Summary & Executive Report"
            headers = ["Department", "SKUs", "Stock On Hand", "Available", "Total Ordered", "Assigned", "Dispatched", "Pending", "Fulfillment %"]
            rows = [
                [
                    r["dept"], r["total_skus"], r["total_on_hand"], r["available_stock"],
                    r["total_ordered"], r["total_assigned"], r["total_dispatched"],
                    r["pending_qty"], f"{r['fulfillment_pct']}%",
                ]
                for r in data
            ]
        elif entity == "updates":
            upd = updater.check_for_updates()
            data = upd.get("highlights", [])
            title = f"SmartOrder Pro Release Notes (v{upd.get('latest_version', '')})"
            headers = ["Badge", "Category", "Title", "Detail"]
            rows = [
                [r.get("badge", ""), r.get("category", ""), r.get("title", ""), r.get("detail", "")]
                for r in data
            ]
        elif entity == "backups":
            data = backup_manager.list_backups()
            title = "SQLite Database Safety Backups"
            headers = ["Filename", "Label", "Created At", "Size (KB)", "Integrity", "SHA-256"]
            rows = [
                [r["filename"], r["label"], r["created_at"], r["size_kb"], r["integrity"], r["sha256"][:20]]
                for r in data
            ]
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported export entity: {entity}")

        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        if fmt == "xlsx":
            payload_bytes = build_excel_bytes(title, headers, rows)
            return Response(
                content=payload_bytes,
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f'attachment; filename="{entity}_{stamp}.xlsx"'},
            )
        else:
            payload_bytes = build_pdf_bytes(title, headers, rows)
            return Response(
                content=payload_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{entity}_{stamp}.pdf"'},
            )
    finally:
        conn.close()


# -------------------- Updates & Data Backups --------------------

class BackupBulkDeleteIn(BaseModel):
    filenames: List[str]


class UpdateDownloadIn(BaseModel):
    download_url: Optional[str] = None
    version: Optional[str] = None


@app.get("/api/updates/check")
def api_updates_check():
    return updater.check_for_updates()


@app.post("/api/updates/download")
def api_updates_download(payload: Optional[UpdateDownloadIn] = None):
    url = (payload.download_url if payload else None) or ""
    ver = (payload.version if payload else None) or ""
    if not url or not ver:
        info = updater.check_for_updates()
        url = url or info.get("download_url", "")
        ver = ver or info.get("latest_version", "")
    if not url:
        return JSONResponse(status_code=400, content={"success": False, "message": "No download URL available."})
    ok, msg = updater.start_update_download(url, ver, db_path=db_mod.DB_PATH)
    if not ok:
        return JSONResponse(status_code=400, content={"success": False, "message": msg})
    return {"success": True, "message": msg}


@app.get("/api/updates/status")
@app.get("/api/updates/progress")
def api_updates_status():
    return updater.get_download_status()


@app.post("/api/updates/install")
def api_updates_install():
    ok, msg = updater.trigger_installer_execution(silent=False)
    if not ok:
        return JSONResponse(status_code=400, content={"success": False, "message": msg})
    return {"success": True, "message": msg}


@app.post("/api/system/clean-all-data")
def api_clean_all_data():
    """Creates automatic safety backup, then clears all orders, inventory, dispatches, and parties."""
    backup_meta = None
    if os.path.exists(db_mod.DB_PATH):
        backup_meta, err = backup_manager.create_sqlite_backup(db_mod.DB_PATH, label="pre_clean_start")
        if err:
            raise HTTPException(status_code=400, detail=f"Safety backup failed before clean: {err}")
    with db_transaction() as conn:
        _clear_transactional_and_master_data(conn)
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('v101_clean_applied', '1')")
    return {
        "ok": True,
        "backup": backup_meta,
        "message": "All orders, inventory, dispatches, and party records cleared for a fresh clean start.",
    }


@app.get("/api/backups")
def api_list_backups():
    return {"backups": backup_manager.list_backups()}


@app.post("/api/backups/create")
def api_create_backup(label: str = "manual"):
    meta, err = backup_manager.create_sqlite_backup(db_mod.DB_PATH, label=label)
    if err:
        raise HTTPException(status_code=400, detail=err)
    return {"ok": True, "backup": meta}


@app.post("/api/backups/restore/{filename}")
def api_restore_backup(filename: str):
    ok, msg = backup_manager.restore_sqlite_backup(db_mod.DB_PATH, filename)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.delete("/api/backups/{filename}")
def api_delete_backup(filename: str):
    if not backup_manager.delete_backup(filename):
        raise HTTPException(status_code=404, detail="Backup not found.")
    return {"ok": True}


@app.post("/api/backups/bulk-delete")
def api_bulk_delete_backups(payload: BackupBulkDeleteIn):
    deleted = sum(1 for fn in payload.filenames if backup_manager.delete_backup(fn))
    return {"deleted": deleted}
