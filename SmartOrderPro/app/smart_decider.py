from typing import Dict, List, Any, Optional
import sqlite3


def _load_sku_and_party_state(conn: sqlite3.Connection):
    """Load current inventory snapshot and per-party order lines once per calculation."""
    sku_rows = conn.execute(
        """
        SELECT s.id, s.item_name, s.dept, s.packing, s.stock_on_hand,
               s.last_opening_balance, s.last_opening_date,
               COALESCE(SUM(o.assigned_qty), 0) AS total_assigned,
               COALESCE(SUM(o.dispatched_qty), 0) AS total_dispatched,
               COALESCE(SUM(o.ordered_qty), 0) AS total_ordered
        FROM skus s
        LEFT JOIN orders o ON o.sku_id = s.id
        GROUP BY s.id
        ORDER BY s.dept ASC, s.item_name ASC, s.packing ASC
        """
    ).fetchall()

    sku_map: Dict[int, dict] = {}
    available_pool: Dict[int, int] = {}
    for r in sku_rows:
        d = dict(r)
        avail = max(0, int(d["stock_on_hand"]) - int(d["total_assigned"]))
        d["available_stock"] = avail
        d["book_pending"] = max(0, int(d["total_ordered"]) - int(d["total_assigned"]) - int(d["total_dispatched"]))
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
            "order_date": r["order_date"],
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

    return sku_map, available_pool, party_data


def _sku_need_map(pending_lines: List[dict]) -> Dict[int, int]:
    sku_need: Dict[int, int] = {}
    for ln in pending_lines:
        sku_need[ln["sku_id"]] = sku_need.get(ln["sku_id"], 0) + ln["pending_qty"]
    return sku_need


def simulate_daily_plan(
    conn: sqlite3.Connection,
    selected_party_ids: Optional[List[int]] = None,
    small_threshold: int = 15,
) -> Dict[str, Any]:
    """
    User-controlled live What-If & Dispatch Planner.
    Simulates reserving available physical stock for user-selected parties (in order),
    then recalculates exact remaining stock and any newly created shortfalls across
    all unselected parties so big vs small order trade-offs are transparent immediately.
    """
    sku_map, baseline_pool, party_data = _load_sku_and_party_state(conn)
    remaining_pool = dict(baseline_pool)
    selected_reserved_by_sku: Dict[int, int] = {}

    seen_sel: List[int] = []
    for raw_pid in selected_party_ids or []:
        try:
            pid = int(raw_pid)
        except (TypeError, ValueError):
            continue
        if pid in party_data and pid not in seen_sel:
            seen_sel.append(pid)

    # Pre-compute baseline standalone coverable/shortfall per party
    baseline_stats: Dict[int, dict] = {}
    for pid, pd in party_data.items():
        sku_need = _sku_need_map(pd["pending_lines"])
        cov = 0
        short = 0
        for sid, need in sku_need.items():
            avail = baseline_pool.get(sid, 0)
            cov += min(need, avail)
            if avail < need:
                short += need - avail
        baseline_stats[pid] = {
            "sku_need": sku_need,
            "baseline_coverable": cov,
            "baseline_shortfall": short,
            "was_ready_baseline": pd["total_pending"] > 0 and short == 0,
        }

    # Pass 1: Allocate physical stock for user's selected parties in priority order
    party_plan_map: Dict[int, dict] = {}
    selected_allocations_flat: List[dict] = []

    for idx, pid in enumerate(seen_sel, start=1):
        pd = party_data[pid]
        bs = baseline_stats[pid]
        planned_pack_boxes = 0
        shortfall_after = 0
        sku_missing_map: Dict[int, dict] = {}
        line_views: List[dict] = []

        for ln in pd["lines"]:
            sid = ln["sku_id"]
            need = ln["pending_qty"]
            avail_before = remaining_pool.get(sid, 0)
            alloc = min(need, avail_before) if need > 0 else 0
            if alloc > 0:
                remaining_pool[sid] = avail_before - alloc
                selected_reserved_by_sku[sid] = selected_reserved_by_sku.get(sid, 0) + alloc
                planned_pack_boxes += alloc
                selected_allocations_flat.append(
                    {
                        "party_id": pid,
                        "party_code": pd["party_code"],
                        "order_id": ln["order_id"],
                        "sku_id": sid,
                        "item_name": ln["item_name"],
                        "dept": ln["dept"],
                        "packing": ln["packing"],
                        "assign_qty": alloc,
                    }
                )
            short = max(0, need - alloc)
            shortfall_after += short
            if short > 0:
                m = sku_missing_map.setdefault(
                    sid,
                    {
                        "sku_id": sid,
                        "item_name": ln["item_name"],
                        "dept": ln["dept"],
                        "packing": ln["packing"],
                        "needed": 0,
                        "available": avail_before,
                        "short": 0,
                    },
                )
                m["needed"] += need
                m["short"] += short

            line_views.append(
                {
                    **ln,
                    "free_godown": baseline_pool.get(sid, 0),
                    "free_after_plan": remaining_pool.get(sid, 0),
                    "planned_pack": alloc,
                    "line_short": short,
                }
            )

        if pd["total_pending"] == 0 and pd["total_assigned"] > 0:
            tag = "Packed — Dispatch Ready"
            state_key = "packed"
        elif shortfall_after == 0 and pd["total_pending"] > 0:
            tag = "Selected: 100% Ready"
            state_key = "selected_ready"
        elif planned_pack_boxes > 0:
            tag = f"Selected: Partial (-{shortfall_after})"
            state_key = "selected_partial"
        else:
            tag = f"Selected: Short (-{shortfall_after})"
            state_key = "selected_short"

        size_tier = "Small" if pd["total_pending"] <= small_threshold and pd["total_pending"] > 0 else ("Large" if pd["total_pending"] > small_threshold else "Done")
        party_plan_map[pid] = {
            "party_id": pid,
            "party_code": pd["party_code"],
            "actual_name": pd["actual_name"],
            "selected": True,
            "selection_rank": idx,
            "size_tier": size_tier,
            "total_ordered": pd["total_ordered"],
            "total_assigned": pd["total_assigned"],
            "total_dispatched": pd["total_dispatched"],
            "total_pending": pd["total_pending"],
            "baseline_coverable": bs["baseline_coverable"],
            "baseline_shortfall": bs["baseline_shortfall"],
            "was_ready_baseline": bs["was_ready_baseline"],
            "coverable_after_plan": planned_pack_boxes,
            "planned_pack_boxes": planned_pack_boxes,
            "shortfall_after_plan": shortfall_after,
            "lost_to_selection": 0,
            "impacted_by_selection": False,
            "state_key": state_key,
            "status_tag": tag,
            "missing_items": list(sku_missing_map.values()),
            "lines": line_views,
        }

    # Pass 2: Evaluate all unselected parties against remaining_pool
    for pid, pd in party_data.items():
        if pid in party_plan_map or pd["total_ordered"] == 0:
            continue
        bs = baseline_stats[pid]
        cov_after = 0
        short_after = 0
        missing_items: List[dict] = []

        # Aggregate remaining_pool inspection per SKU without mutating remaining_pool
        temp_pool = dict(remaining_pool)
        line_views = []
        sku_missing_map: Dict[int, dict] = {}
        for ln in pd["lines"]:
            sid = ln["sku_id"]
            need = ln["pending_qty"]
            rem = temp_pool.get(sid, 0)
            can_cover = min(need, rem) if need > 0 else 0
            if can_cover > 0:
                temp_pool[sid] = rem - can_cover
            short = max(0, need - can_cover)
            cov_after += can_cover
            short_after += short
            if short > 0:
                m = sku_missing_map.setdefault(
                    sid,
                    {
                        "sku_id": sid,
                        "item_name": ln["item_name"],
                        "dept": ln["dept"],
                        "packing": ln["packing"],
                        "needed": 0,
                        "available": remaining_pool.get(sid, 0),
                        "short": 0,
                    },
                )
                m["needed"] += need
                m["short"] += short
            line_views.append(
                {
                    **ln,
                    "free_godown": baseline_pool.get(sid, 0),
                    "free_after_plan": remaining_pool.get(sid, 0),
                    "planned_pack": can_cover,
                    "line_short": short,
                }
            )
        missing_items = list(sku_missing_map.values())
        lost_boxes = max(0, bs["baseline_coverable"] - cov_after)
        impacted = bool(seen_sel and pd["total_pending"] > 0 and lost_boxes > 0)

        if pd["total_pending"] == 0 and pd["total_assigned"] == 0:
            tag = "Completed"
            state_key = "done"
        elif pd["total_pending"] == 0 and pd["total_assigned"] > 0:
            tag = f"Packed ({pd['total_assigned']} Ready)"
            state_key = "packed"
        elif short_after == 0:
            tag = "Ready Now"
            state_key = "ready"
        elif bs["was_ready_baseline"] and short_after > 0:
            tag = f"Now Short (-{short_after})"
            state_key = "impacted_short"
        elif impacted:
            tag = f"Short (-{short_after}, -{lost_boxes} used)"
            state_key = "impacted_short"
        elif cov_after > 0:
            tag = f"Partial (-{short_after})"
            state_key = "partial"
        else:
            tag = f"Short (-{short_after})"
            state_key = "short"

        size_tier = "Small" if 0 < pd["total_pending"] <= small_threshold else ("Large" if pd["total_pending"] > small_threshold else "Done")
        party_plan_map[pid] = {
            "party_id": pid,
            "party_code": pd["party_code"],
            "actual_name": pd["actual_name"],
            "selected": False,
            "selection_rank": None,
            "size_tier": size_tier,
            "total_ordered": pd["total_ordered"],
            "total_assigned": pd["total_assigned"],
            "total_dispatched": pd["total_dispatched"],
            "total_pending": pd["total_pending"],
            "baseline_coverable": bs["baseline_coverable"],
            "baseline_shortfall": bs["baseline_shortfall"],
            "was_ready_baseline": bs["was_ready_baseline"],
            "coverable_after_plan": cov_after,
            "planned_pack_boxes": 0,
            "shortfall_after_plan": short_after,
            "lost_to_selection": lost_boxes,
            "impacted_by_selection": impacted,
            "state_key": state_key,
            "status_tag": tag,
            "missing_items": missing_items,
            "lines": line_views,
        }

    # Order parties cleanly: Selected first, Packed ready, Ready now, Impacted short, Partial, Short, Completed
    state_order = {
        "selected_ready": 0,
        "selected_partial": 1,
        "selected_short": 2,
        "packed": 3,
        "ready": 4,
        "impacted_short": 5,
        "partial": 6,
        "short": 7,
        "done": 8,
    }
    parties_out = sorted(
        party_plan_map.values(),
        key=lambda p: (
            state_order.get(p["state_key"], 9),
            p["selection_rank"] or 9999,
            p["shortfall_after_plan"],
            p["party_code"],
        ),
    )

    # Build complete SKU-level Book vs Physical ledger
    waiting_by_sku: Dict[int, List[dict]] = {}
    for p in parties_out:
        if p["total_pending"] <= 0 and p["total_assigned"] <= 0:
            continue
        for ln in p["lines"]:
            if ln["pending_qty"] <= 0 and ln["assigned_qty"] <= 0:
                continue
            waiting_by_sku.setdefault(ln["sku_id"], []).append(
                {
                    "order_id": ln["order_id"],
                    "party_id": p["party_id"],
                    "party_code": p["party_code"],
                    "actual_name": p["actual_name"],
                    "size_tier": p["size_tier"],
                    "selected": p["selected"],
                    "state_key": p["state_key"],
                    "ordered_qty": ln["ordered_qty"],
                    "assigned_qty": ln["assigned_qty"],
                    "dispatched_qty": ln["dispatched_qty"],
                    "pending_qty": ln["pending_qty"],
                    "planned_pack": ln["planned_pack"],
                    "line_short": ln["line_short"],
                }
            )

    sku_ledger: List[dict] = []
    for sid, s in sku_map.items():
        phys_total = int(s["stock_on_hand"])
        packed = int(s["total_assigned"])
        phys_free = baseline_pool.get(sid, 0)
        sel_res = selected_reserved_by_sku.get(sid, 0)
        rem_free = remaining_pool.get(sid, 0)
        book_pending = int(s["book_pending"])
        net_gap = phys_free - book_pending  # >=0 means Physical covers whole Book; <0 means need to produce more
        wait_list = waiting_by_sku.get(sid, [])
        small_cnt = sum(1 for w in wait_list if w["size_tier"] == "Small" and w["pending_qty"] > 0)
        large_cnt = sum(1 for w in wait_list if w["size_tier"] == "Large" and w["pending_qty"] > 0)
        sku_ledger.append(
            {
                "id": sid,
                "item_name": s["item_name"],
                "dept": s["dept"],
                "packing": int(s["packing"]),
                "physical_total": phys_total,
                "already_packed": packed,
                "physical_free": phys_free,
                "selected_reserved": sel_res,
                "remaining_free": rem_free,
                "book_pending": book_pending,
                "net_gap": net_gap,
                "shortfall": abs(net_gap) if net_gap < 0 else 0,
                "small_orders_count": small_cnt,
                "large_orders_count": large_cnt,
                "waiting_parties": wait_list,
            }
        )

    summary = {
        "physical_total": sum(x["physical_total"] for x in sku_ledger),
        "already_packed": sum(x["already_packed"] for x in sku_ledger),
        "physical_free": sum(baseline_pool.values()),
        "book_pending": sum(x["book_pending"] for x in sku_ledger),
        "selected_parties_count": len(seen_sel),
        "selected_boxes": sum(party_plan_map[pid]["planned_pack_boxes"] for pid in seen_sel),
        "remaining_free_after_plan": sum(remaining_pool.values()),
        "ready_baseline_count": sum(1 for bs in baseline_stats.values() if bs["was_ready_baseline"]),
        "ready_after_plan_count": sum(1 for p in parties_out if p["state_key"] in ("ready", "selected_ready")),
        "impacted_parties_count": sum(1 for p in parties_out if p["impacted_by_selection"]),
        "total_shortage_boxes": sum(x["shortfall"] for x in sku_ledger),
        "small_threshold": small_threshold,
    }

    return {
        "summary": summary,
        "selected_party_ids": seen_sel,
        "parties": parties_out,
        "sku_ledger": sku_ledger,
        "selected_allocations": selected_allocations_flat,
    }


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
    sku_map, available_pool, party_data = _load_sku_and_party_state(conn)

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
