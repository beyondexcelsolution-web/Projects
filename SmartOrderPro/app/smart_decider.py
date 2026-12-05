from typing import Dict, List, Any
import sqlite3


def compute_smart_order_decisions(
    conn: sqlite3.Connection,
    strategy: str = "max_parties",
) -> Dict[str, Any]:
    """
    Analyzes current available inventory (stock_on_hand - total_assigned)
    against all pending order lines per party and recommends:
      1. Parties that can be 100% completed & dispatched TODAY (conflict-free sequence).
      2. Parties already 100% assigned and waiting for Dispatch Challan.
      3. Near-ready parties with exact missing SKU shortfall.
    This advisor is purely optional for the user to inspect or apply.
    """
    sku_rows = conn.execute(
        """
        SELECT s.id, s.item_name, s.dept, s.packing, s.stock_on_hand,
               s.last_opening_balance, s.last_opening_date,
               COALESCE(SUM(o.assigned_qty), 0) AS total_assigned
        FROM skus s
        LEFT JOIN orders o ON o.sku_id = s.id
        GROUP BY s.id
        """
    ).fetchall()

    sku_map: Dict[int, dict] = {}
    available_pool: Dict[int, int] = {}
    for r in sku_rows:
        d = dict(r)
        avail = max(0, int(d["stock_on_hand"]) - int(d["total_assigned"]))
        d["available_stock"] = avail
        sku_map[d["id"]] = d
        available_pool[d["id"]] = avail

    order_rows = conn.execute(
        """
        SELECT o.id AS order_id, o.order_no, o.order_date, o.party_id, o.sku_id,
               o.ordered_qty, o.assigned_qty, o.dispatched_qty, o.priority,
               p.party_code, p.actual_name,
               s.item_name, s.dept, s.packing
        FROM orders o
        JOIN parties p ON p.id = o.party_id
        JOIN skus s ON s.id = o.sku_id
        ORDER BY p.party_code ASC, s.dept ASC, s.item_name ASC
        """
    ).fetchall()

    party_data: Dict[int, dict] = {}
    for r in order_rows:
        pid = r["party_id"]
        if pid not in party_data:
            party_data[pid] = {
                "party_id": pid,
                "party_code": r["party_code"],
                "actual_name": r["actual_name"],
                "total_ordered": 0,
                "total_assigned": 0,
                "total_dispatched": 0,
                "total_pending": 0,
                "lines": [],
                "pending_lines": [],
            }
        ordered = int(r["ordered_qty"])
        assigned = int(r["assigned_qty"])
        dispatched = int(r["dispatched_qty"])
        pending = max(0, ordered - assigned - dispatched)

        pd = party_data[pid]
        pd["total_ordered"] += ordered
        pd["total_assigned"] += assigned
        pd["total_dispatched"] += dispatched
        pd["total_pending"] += pending

        line_info = {
            "order_id": r["order_id"],
            "order_no": r["order_no"],
            "sku_id": r["sku_id"],
            "item_name": r["item_name"],
            "dept": r["dept"],
            "packing": r["packing"],
            "ordered_qty": ordered,
            "assigned_qty": assigned,
            "dispatched_qty": dispatched,
            "pending_qty": pending,
            "priority": r["priority"],
            "available_stock": available_pool.get(r["sku_id"], 0),
        }
        pd["lines"].append(line_info)
        if pending > 0:
            pd["pending_lines"].append(line_info)

    # Evaluate standalone readiness per party
    already_assigned_ready: List[dict] = []
    standalone_completable: List[dict] = []
    partial_or_blocked: List[dict] = []

    for pid, pd in party_data.items():
        if pd["total_ordered"] == 0:
            continue

        # Case 1: Nothing pending, but assigned items waiting to go out
        if pd["total_pending"] == 0 and pd["total_assigned"] > 0:
            already_assigned_ready.append(
                {
                    "party_id": pid,
                    "party_code": pd["party_code"],
                    "actual_name": pd["actual_name"],
                    "total_ordered": pd["total_ordered"],
                    "total_assigned": pd["total_assigned"],
                    "total_dispatched": pd["total_dispatched"],
                    "total_pending": 0,
                    "coverable_now": 0,
                    "shortfall_qty": 0,
                    "readiness_pct": 100.0,
                    "pending_items_count": 0,
                    "status_tag": "Assigned & Ready for Dispatch",
                    "missing_items": [],
                    "plan_allocations": [],
                }
            )
            continue

        if pd["total_pending"] == 0:
            continue

        # Aggregate pending demand by SKU within this party (in case multiple order rows share an SKU)
        sku_need: Dict[int, int] = {}
        for ln in pd["pending_lines"]:
            sku_need[ln["sku_id"]] = sku_need.get(ln["sku_id"], 0) + ln["pending_qty"]

        coverable_now = 0
        shortfall_qty = 0
        missing_items = []
        for sid, need in sku_need.items():
            avail = available_pool.get(sid, 0)
            cov = min(need, avail)
            coverable_now += cov
            if avail < need:
                short = need - avail
                shortfall_qty += short
                s_meta = sku_map[sid]
                missing_items.append(
                    {
                        "sku_id": sid,
                        "item_name": s_meta["item_name"],
                        "dept": s_meta["dept"],
                        "packing": s_meta["packing"],
                        "needed": need,
                        "available": avail,
                        "short": short,
                    }
                )

        # Readiness includes already dispatched + assigned + coverable from current stock
        achievable_total = pd["total_dispatched"] + pd["total_assigned"] + coverable_now
        readiness_pct = round((achievable_total / pd["total_ordered"]) * 100, 1) if pd["total_ordered"] else 0.0

        summary_obj = {
            "party_id": pid,
            "party_code": pd["party_code"],
            "actual_name": pd["actual_name"],
            "total_ordered": pd["total_ordered"],
            "total_assigned": pd["total_assigned"],
            "total_dispatched": pd["total_dispatched"],
            "total_pending": pd["total_pending"],
            "coverable_now": coverable_now,
            "shortfall_qty": shortfall_qty,
            "readiness_pct": readiness_pct,
            "pending_items_count": len(pd["pending_lines"]),
            "missing_items": missing_items,
            "pending_lines": pd["pending_lines"],
            "sku_need": sku_need,
        }

        if shortfall_qty == 0:
            standalone_completable.append(summary_obj)
        else:
            partial_or_blocked.append(summary_obj)

    # Sort standalone completable parties according to user-chosen strategy
    if strategy == "max_boxes":
        standalone_completable.sort(key=lambda x: (-x["total_pending"], x["pending_items_count"], x["party_code"]))
    elif strategy == "fastest_lines":
        standalone_completable.sort(key=lambda x: (x["pending_items_count"], x["total_pending"], x["party_code"]))
    else:  # "max_parties" (default): finish smaller pending loads first so more customers dispatch today
        standalone_completable.sort(key=lambda x: (x["total_pending"], x["pending_items_count"], x["party_code"]))

    # Conflict-free simulation pass across standalone completable parties
    sim_pool = dict(available_pool)
    recommended_today: List[dict] = []
    conflict_deferred: List[dict] = []

    for p in standalone_completable:
        can_allocate_now = all(sim_pool.get(sid, 0) >= need for sid, need in p["sku_need"].items())
        if can_allocate_now:
            # Deduct from simulated pool
            for sid, need in p["sku_need"].items():
                sim_pool[sid] -= need
            recommended_today.append(
                {
                    "party_id": p["party_id"],
                    "party_code": p["party_code"],
                    "actual_name": p["actual_name"],
                    "total_ordered": p["total_ordered"],
                    "total_assigned": p["total_assigned"],
                    "total_dispatched": p["total_dispatched"],
                    "total_pending": p["total_pending"],
                    "coverable_now": p["total_pending"],
                    "shortfall_qty": 0,
                    "readiness_pct": 100.0,
                    "pending_items_count": p["pending_items_count"],
                    "status_tag": "Finish & Dispatch Today",
                    "reason": (
                        f"All {p['pending_items_count']} pending item(s) ({p['total_pending']} boxes) "
                        f"can be fulfilled 100% from current stock without conflicting with earlier picks."
                    ),
                    "missing_items": [],
                    "plan_allocations": [
                        {
                            "order_id": ln["order_id"],
                            "sku_id": ln["sku_id"],
                            "item_name": ln["item_name"],
                            "dept": ln["dept"],
                            "packing": ln["packing"],
                            "assign_qty": ln["pending_qty"],
                        }
                        for ln in p["pending_lines"]
                    ],
                }
            )
        else:
            # Conflicts with an earlier recommended party in this simulation
            conflict_short = []
            for sid, need in p["sku_need"].items():
                rem = sim_pool.get(sid, 0)
                if rem < need:
                    s_meta = sku_map[sid]
                    conflict_short.append(
                        {
                            "sku_id": sid,
                            "item_name": s_meta["item_name"],
                            "dept": s_meta["dept"],
                            "packing": s_meta["packing"],
                            "needed": need,
                            "available_after_plan": rem,
                            "short": need - rem,
                        }
                    )
            conflict_deferred.append(
                {
                    "party_id": p["party_id"],
                    "party_code": p["party_code"],
                    "actual_name": p["actual_name"],
                    "total_ordered": p["total_ordered"],
                    "total_assigned": p["total_assigned"],
                    "total_dispatched": p["total_dispatched"],
                    "total_pending": p["total_pending"],
                    "coverable_now": p["coverable_now"],
                    "shortfall_qty": sum(c["short"] for c in conflict_short),
                    "readiness_pct": p["readiness_pct"],
                    "pending_items_count": p["pending_items_count"],
                    "status_tag": "Stock Conflict (Alternative Pick)",
                    "reason": "100% fillable standalone, but shares SKU stock with higher-ranked party in this plan.",
                    "missing_items": conflict_short,
                    "plan_allocations": [
                        {
                            "order_id": ln["order_id"],
                            "sku_id": ln["sku_id"],
                            "item_name": ln["item_name"],
                            "dept": ln["dept"],
                            "packing": ln["packing"],
                            "assign_qty": ln["pending_qty"],
                        }
                        for ln in p["pending_lines"]
                    ],
                }
            )

    # Sort partial/blocked by highest readiness %, then lowest shortfall
    near_ready: List[dict] = []
    for p in sorted(partial_or_blocked, key=lambda x: (-x["readiness_pct"], x["shortfall_qty"], x["party_code"])):
        near_ready.append(
            {
                "party_id": p["party_id"],
                "party_code": p["party_code"],
                "actual_name": p["actual_name"],
                "total_ordered": p["total_ordered"],
                "total_assigned": p["total_assigned"],
                "total_dispatched": p["total_dispatched"],
                "total_pending": p["total_pending"],
                "coverable_now": p["coverable_now"],
                "shortfall_qty": p["shortfall_qty"],
                "readiness_pct": p["readiness_pct"],
                "pending_items_count": p["pending_items_count"],
                "status_tag": "Almost Ready (Needs Stock)" if p["readiness_pct"] >= 60 else "Waiting Production",
                "reason": (
                    f"{p['coverable_now']}/{p['total_pending']} pending boxes available now; "
                    f"short by {p['shortfall_qty']} box(es)."
                ),
                "missing_items": p["missing_items"],
                "plan_allocations": [
                    {
                        "order_id": ln["order_id"],
                        "sku_id": ln["sku_id"],
                        "item_name": ln["item_name"],
                        "dept": ln["dept"],
                        "packing": ln["packing"],
                        "assign_qty": min(ln["pending_qty"], available_pool.get(ln["sku_id"], 0)),
                    }
                    for ln in p["pending_lines"]
                    if min(ln["pending_qty"], available_pool.get(ln["sku_id"], 0)) > 0
                ],
            }
        )

    all_recommendations = already_assigned_ready + recommended_today + conflict_deferred + near_ready
    quick_unlock = [x for x in near_ready if x["readiness_pct"] >= 60][:6]
    total_coverable_now = sum(x["coverable_now"] for x in recommended_today) + sum(
        x["coverable_now"] for x in near_ready
    )

    return {
        "strategy": strategy,
        "summary": {
            "already_assigned_ready_count": len(already_assigned_ready),
            "finish_today_count": len(recommended_today),
            "finish_today_boxes": sum(x["total_pending"] for x in recommended_today),
            "conflict_alternative_count": len(conflict_deferred),
            "near_ready_count": sum(1 for x in near_ready if x["readiness_pct"] >= 60),
            "total_available_boxes": sum(available_pool.values()),
            "total_coverable_boxes": total_coverable_now,
        },
        "already_assigned_ready": already_assigned_ready,
        "recommended_today": recommended_today,
        "conflict_deferred": conflict_deferred,
        "near_ready": near_ready,
        "quick_unlock": quick_unlock,
        "all_rows": all_recommendations,
    }
