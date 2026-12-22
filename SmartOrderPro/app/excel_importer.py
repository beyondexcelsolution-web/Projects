import io
import os
import sqlite3
from typing import Optional
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

from app.database import db_transaction, now_str, today_str, DEFAULT_EXCEL_PATH, apply_opening_stock_entry


def import_order_excel(
    file_path: str,
    order_date: Optional[str] = None,
    replace_existing_orders: bool = False,
) -> dict:
    """
    Imports matrix-style Order Sheet Excel:
      Col A: ITEM NAME
      Col B: DEPT
      Col C: PACKING
      Cols D.. (up to column before TOTAL): Party Codes
    Ignores broken Excel TOTAL formulas and computes true row sums.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Excel file not found: {file_path}")

    wb = openpyxl.load_workbook(file_path, data_only=True)
    ws = wb.active

    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    if not headers or len(headers) < 4:
        raise ValueError("Invalid Excel format: expected ITEM NAME, DEPT, PACKING, and Party columns.")

    # Identify party columns (start from col index 3 => Excel Col D, stop before 'TOTAL')
    party_cols = []
    for c_idx in range(4, ws.max_column + 1):
        h = ws.cell(1, c_idx).value
        if h is None:
            continue
        h_clean = str(h).strip()
        if not h_clean or h_clean.upper() == "TOTAL":
            continue
        party_cols.append((c_idx, h_clean))

    if not party_cols:
        raise ValueError("No party columns found in Excel header.")

    o_date = order_date or today_str()
    ts = now_str()

    stats = {
        "parties_created": 0,
        "skus_created": 0,
        "orders_created": 0,
        "orders_updated": 0,
        "total_boxes_imported": 0,
        "rows_scanned": 0,
    }

    with db_transaction() as conn:
        if replace_existing_orders:
            conn.execute("DELETE FROM dispatch_items")
            conn.execute("DELETE FROM dispatches")
            conn.execute("DELETE FROM orders")

        # Ensure all parties exist
        party_map = {}
        for _, p_code in party_cols:
            existing = conn.execute(
                "SELECT id FROM parties WHERE party_code = ?", (p_code,)
            ).fetchone()
            if existing:
                party_map[p_code] = existing["id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO parties (party_code, actual_name, notes, created_at)
                    VALUES (?, '', 'Imported from Excel Order Sheet', ?)
                    """,
                    (p_code, ts),
                )
                party_map[p_code] = cur.lastrowid
                stats["parties_created"] += 1

        # Scan rows (stop/skip empty or bottom TOTAL row)
        for r in range(2, ws.max_row + 1):
            raw_item = ws.cell(r, 1).value
            raw_dept = ws.cell(r, 2).value
            raw_packing = ws.cell(r, 3).value

            if raw_item is None and raw_dept is None:
                continue

            item_name = str(raw_item).strip() if raw_item is not None else ""
            dept = str(raw_dept).strip().upper() if raw_dept is not None else "GENERAL"
            if not item_name or item_name.upper() == "TOTAL":
                continue

            try:
                packing = int(float(raw_packing)) if raw_packing is not None else 1
            except (TypeError, ValueError):
                packing = 1

            stats["rows_scanned"] += 1

            conn.execute(
                """
                INSERT OR IGNORE INTO departments (dept_code, dept_name, description, head_name, created_at)
                VALUES (?, ?, 'Imported from Excel', '', ?)
                """,
                (dept, dept, ts),
            )

            # Upsert SKU
            sku_row = conn.execute(
                """
                SELECT id FROM skus
                WHERE item_name = ? AND dept = ? AND packing = ?
                """,
                (item_name, dept, packing),
            ).fetchone()
            if sku_row:
                sku_id = sku_row["id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO skus (item_name, dept, packing, stock_on_hand, last_opening_balance, last_opening_date, updated_at)
                    VALUES (?, ?, ?, 0, 0, '', ?)
                    """,
                    (item_name, dept, packing, ts),
                )
                sku_id = cur.lastrowid
                stats["skus_created"] += 1

            # Read party quantities
            for c_idx, p_code in party_cols:
                val = ws.cell(r, c_idx).value
                if val is None or val == "":
                    continue
                try:
                    qty = int(float(val))
                except (TypeError, ValueError):
                    continue
                if qty <= 0:
                    continue

                party_id = party_map[p_code]
                order_no = f"ORD-{o_date.replace('-', '')}-{r:02d}-{party_id:02d}"
                conn.execute(
                    """
                    INSERT INTO orders (order_no, order_date, party_id, sku_id, ordered_qty, assigned_qty, dispatched_qty, priority, notes, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 0, 0, 'Normal', 'Excel Import', ?, ?)
                    """,
                    (order_no, o_date, party_id, sku_id, qty, ts, ts),
                )
                stats["orders_created"] += 1
                stats["total_boxes_imported"] += qty

    return stats


def seed_initial_data_if_empty() -> Optional[dict]:
    with db_transaction() as conn:
        cnt = conn.execute("SELECT COUNT(*) AS c FROM orders").fetchone()["c"]
        sku_cnt = conn.execute("SELECT COUNT(*) AS c FROM skus").fetchone()["c"]
    if cnt == 0 and sku_cnt == 0 and os.path.exists(DEFAULT_EXCEL_PATH):
        return import_order_excel(DEFAULT_EXCEL_PATH, replace_existing_orders=False)
    return None


def _match_header_col(headers: list[str], candidates: tuple[str, ...]) -> Optional[int]:
    for idx, raw in enumerate(headers, start=1):
        norm = " ".join(str(raw or "").strip().upper().split())
        if norm in candidates:
            return idx
    for idx, raw in enumerate(headers, start=1):
        norm = " ".join(str(raw or "").strip().upper().split())
        if any(cand in norm for cand in candidates):
            return idx
    return None


def import_opening_stock_excel(
    file_path: str,
    log_date: Optional[str] = None,
    mode: str = "add",
) -> dict:
    """
    Import Opening Stock / Daily Stock Excel sheet.
    Expected columns (case-insensitive):
      ITEM NAME | DEPT (optional) | PACKING (optional) | OPENING STOCK (or QTY/STOCK/BOXES)
    Upserts missing Departments/SKUs and applies stock updates via apply_opening_stock_entry.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Excel file not found: {file_path}")
    if mode not in ("add", "set"):
        raise ValueError("Mode must be 'add' or 'set'.")

    wb = openpyxl.load_workbook(file_path, data_only=True)
    ws = wb.active

    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    item_col = _match_header_col(headers, ("ITEM NAME", "ITEM", "PRODUCT NAME", "PRODUCT", "SKU"))
    dept_col = _match_header_col(headers, ("DEPT", "DEPARTMENT"))
    pack_col = _match_header_col(headers, ("PACKING", "PACK", "BOX PACKING"))
    qty_col = _match_header_col(
        headers,
        ("OPENING STOCK", "OPENING", "ADD STOCK", "STOCK", "QTY", "QUANTITY", "BOXES", "IN GODOWN"),
    )

    if not item_col or not qty_col:
        raise ValueError(
            "Invalid Opening Stock Excel: expected 'ITEM NAME' and 'OPENING STOCK' (or 'QTY'/'STOCK') columns in Row 1."
        )

    l_date = log_date or today_str()
    ts = now_str()
    stats = {
        "rows_scanned": 0,
        "skus_created": 0,
        "updated": 0,
        "skipped_zero": 0,
        "total_qty_entered": 0,
        "mode": mode,
        "log_date": l_date,
    }

    with db_transaction() as conn:
        for r in range(2, ws.max_row + 1):
            raw_item = ws.cell(r, item_col).value
            raw_qty = ws.cell(r, qty_col).value
            if raw_item is None:
                continue
            item_name = str(raw_item).strip()
            if not item_name or item_name.upper() == "TOTAL":
                continue

            if raw_qty is None or str(raw_qty).strip() == "":
                stats["skipped_zero"] += 1
                continue
            try:
                qty = int(float(raw_qty))
            except (TypeError, ValueError):
                raise ValueError(f"Row {r} ({item_name}): invalid stock quantity '{raw_qty}'.")
            if qty < 0:
                raise ValueError(f"Row {r} ({item_name}): stock quantity cannot be negative ({qty}).")

            raw_dept = ws.cell(r, dept_col).value if dept_col else None
            raw_pack = ws.cell(r, pack_col).value if pack_col else None
            dept = str(raw_dept).strip().upper() if raw_dept is not None and str(raw_dept).strip() else "GENERAL"
            try:
                packing = max(1, int(float(raw_pack))) if raw_pack is not None and str(raw_pack).strip() != "" else 1
            except (TypeError, ValueError):
                packing = 1

            stats["rows_scanned"] += 1

            conn.execute(
                """
                INSERT OR IGNORE INTO departments (dept_code, dept_name, description, head_name, created_at)
                VALUES (?, ?, 'Imported from Opening Stock Excel', '', ?)
                """,
                (dept, dept, ts),
            )

            sku_row = conn.execute(
                "SELECT id FROM skus WHERE item_name = ? AND dept = ? AND packing = ?",
                (item_name, dept, packing),
            ).fetchone()
            if sku_row:
                sku_id = sku_row["id"]
            else:
                cur = conn.execute(
                    """
                    INSERT INTO skus (item_name, dept, packing, stock_on_hand, last_opening_balance, last_opening_date, updated_at)
                    VALUES (?, ?, ?, 0, 0, '', ?)
                    """,
                    (item_name, dept, packing, ts),
                )
                sku_id = cur.lastrowid
                stats["skus_created"] += 1

            did_update = apply_opening_stock_entry(
                conn,
                sku_id=sku_id,
                mode=mode,
                qty=qty,
                log_date=l_date,
                note=f"Opening Excel ({'Add' if mode == 'add' else 'Set'})",
                ts=ts,
            )
            if did_update:
                stats["updated"] += 1
                stats["total_qty_entered"] += qty
            else:
                stats["skipped_zero"] += 1

    return stats


def build_opening_stock_template_bytes(
    conn: sqlite3.Connection,
    sample_rows: Optional[list[tuple]] = None,
) -> bytes:
    """Build a formatted .xlsx template/sheet for Opening Stock upload."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Opening Stock"

    headers = ["ITEM NAME", "DEPT", "PACKING", "CURRENT IN GODOWN", "PACKED (LOCKED)", "OPENING STOCK"]
    header_fill = PatternFill(start_color="1B2A78", end_color="1B2A78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    edit_header_fill = PatternFill(start_color="059669", end_color="059669", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(1, c_idx, h)
        cell.fill = edit_header_fill if h == "OPENING STOCK" else header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center" if c_idx >= 3 else "left", vertical="center")
        cell.border = thin_border
    ws.row_dimensions[1].height = 24

    if sample_rows is not None:
        rows = sample_rows
    else:
        db_rows = conn.execute(
            """
            SELECT s.item_name, s.dept, s.packing, s.stock_on_hand,
                   COALESCE(SUM(o.assigned_qty), 0) AS total_assigned
            FROM skus s
            LEFT JOIN orders o ON o.sku_id = s.id
            GROUP BY s.id
            ORDER BY s.dept, s.item_name, s.packing
            """
        ).fetchall()
        rows = [
            (r["item_name"], r["dept"], int(r["packing"]), int(r["stock_on_hand"]), int(r["total_assigned"]), 0)
            for r in db_rows
        ]
        if not rows:
            rows = [
                ("150ML ITC", "AMPACK", 74, 0, 0, 30),
                ("130ML ITC 155 GSM", "AMPACK", 80, 0, 0, 40),
                ("DIAMOND PLATE 10 INCH", "AVENZO", 50, 0, 0, 25),
            ]

    edit_fill = PatternFill(start_color="ECFDF5", end_color="ECFDF5", fill_type="solid")
    for r_idx, row in enumerate(rows, start=2):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(r_idx, c_idx, val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="right" if c_idx >= 3 else "left", vertical="center")
            if c_idx == 6:
                cell.fill = edit_fill
                cell.font = Font(bold=True, color="065F46")

    widths = [32, 14, 12, 20, 18, 18]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
