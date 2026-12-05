import os
from typing import Optional
import openpyxl

from app.database import db_transaction, now_str, today_str, DEFAULT_EXCEL_PATH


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
