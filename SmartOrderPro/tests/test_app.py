import os
import pytest
from fastapi.testclient import TestClient

import app.database as db_mod
from app import trial_manager
from app.excel_importer import import_order_excel
from app.main import app


@pytest.fixture()
def empty_client(tmp_path, monkeypatch):
    test_db = str(tmp_path / "clean_orders.db")
    monkeypatch.setattr(db_mod, "DB_PATH", test_db)
    monkeypatch.setattr(trial_manager, "get_license_file", lambda: str(tmp_path / "license_15d.json"))
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def client(tmp_path, monkeypatch):
    test_db = str(tmp_path / "test_orders.db")
    monkeypatch.setattr(db_mod, "DB_PATH", test_db)
    monkeypatch.setattr(trial_manager, "get_license_file", lambda: str(tmp_path / "license_15d.json"))
    with TestClient(app) as c:
        import_order_excel(db_mod.DEFAULT_EXCEL_PATH, replace_existing_orders=False)
        yield c


def test_clean_start_and_reset_utility(empty_client, tmp_path, monkeypatch):
    from app import backup_manager
    monkeypatch.setattr(backup_manager, "BACKUP_DIR", str(tmp_path / "backups"))

    # Fresh start must have ZERO dummy orders/skus/parties
    d = empty_client.get("/api/dashboard").json()
    assert d["kpis"]["total_ordered"] == 0
    assert d["kpis"]["sku_count"] == 0
    assert d["kpis"]["order_lines_count"] == 0
    assert d["kpis"]["party_count"] == 0

    # Default departments must still exist
    depts = empty_client.get("/api/departments").json()["departments"]
    assert {x["dept_code"] for x in depts} >= {"AMPACK", "AVENZO", "RIGID"}

    # Import Excel and then clean-all-data -> returns to 0 with safety backup saved
    import_order_excel(db_mod.DEFAULT_EXCEL_PATH, replace_existing_orders=False)
    assert empty_client.get("/api/dashboard").json()["kpis"]["total_ordered"] == 3305

    clr = empty_client.post("/api/system/clean-all-data")
    assert clr.status_code == 200
    assert clr.json()["backup"]["integrity"] == "ok"
    assert empty_client.get("/api/dashboard").json()["kpis"]["total_ordered"] == 0


def test_seed_and_dashboard(client):
    r = client.get("/api/dashboard")
    assert r.status_code == 200
    d = r.json()
    assert d["kpis"]["total_ordered"] == 3305
    assert d["kpis"]["sku_count"] == 61
    assert d["kpis"]["order_lines_count"] == 91
    assert d["kpis"]["party_count"] == 21  # RW has 0 orders; 21 active parties


def test_strict_inventory_lock_30_20_20_scenario(client):
    # Find an SKU ordered by multiple parties: DESSERT SPOON BIO pack 45 (ordered by A.K.M=130, SPRK=50, C.D=40, KULLI=10, S.B.T=120)
    inv = client.get("/api/inventory?search=DESSERT SPOON BIO").json()["items"]
    sku = next(s for s in inv if s["packing"] == 45)
    sku_id = sku["id"]

    # Add 30 boxes via Daily Opening Balance
    r = client.post(
        "/api/inventory/opening-balance",
        json={"entries": [{"sku_id": sku_id, "mode": "add", "qty": 30, "note": "Morning opening"}]},
    )
    assert r.status_code == 200

    orders = [o for o in client.get("/api/orders").json()["orders"] if o["sku_id"] == sku_id]
    assert len(orders) >= 2
    cust_a = orders[0]
    cust_b = orders[1]

    # Assign 20 boxes to Customer A -> succeeds, available drops to 10
    r1 = client.post("/api/orders/assign", json={"order_id": cust_a["id"], "qty": 20})
    assert r1.status_code == 200
    assert r1.json()["new_available_stock"] == 10

    # Try assigning 20 boxes to Customer B -> MUST FAIL (only 10 left!)
    r2 = client.post("/api/orders/assign", json={"order_id": cust_b["id"], "qty": 20})
    assert r2.status_code == 400
    assert "Available = 10" in r2.json()["detail"]

    # Try direct-dispatching 20 boxes to Customer B -> MUST ALSO FAIL!
    r3 = client.post(
        "/api/dispatches",
        json={"party_id": cust_b["party_id"], "items": [{"order_id": cust_b["id"], "qty": 20}]},
    )
    assert r3.status_code == 400
    assert "Available = 10" in r3.json()["detail"]

    # Dispatch Customer A's 20 already-assigned boxes -> succeeds!
    r4 = client.post(
        "/api/dispatches",
        json={
            "party_id": cust_a["party_id"],
            "vehicle_no": "PB-10-AB-9999",
            "transporter": "Fast Cargo",
            "items": [{"order_id": cust_a["id"], "qty": 20}],
        },
    )
    assert r4.status_code == 200
    did = r4.json()["id"]

    # Challan PDF works
    pdf = client.get(f"/api/dispatches/{did}/challan-pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"

    # Delete dispatch restores stock
    del_r = client.delete(f"/api/dispatches/{did}?restore_stock=true")
    assert del_r.status_code == 200
    inv_after = next(s for s in client.get("/api/inventory").json()["items"] if s["id"] == sku_id)
    assert inv_after["stock_on_hand"] == 30


def test_smart_decider_optional_and_apply(client):
    # A.V only has 1 order: 200ML SPECTRA 225GSM (NEW DESAIN BROWN) = 100 boxes
    orders = client.get("/api/orders?search=NEW DESAIN BROWN").json()["orders"]
    assert len(orders) == 1
    av_order = orders[0]
    assert av_order["party_code"] == "A.V"

    # Add 100 boxes for that SKU
    r = client.post(
        "/api/inventory/opening-balance",
        json={"entries": [{"sku_id": av_order["sku_id"], "mode": "set", "qty": 100}]},
    )
    assert r.status_code == 200

    sd = client.get("/api/smart-decider").json()
    rec_codes = [x["party_code"] for x in sd["recommended_today"]]
    assert "A.V" in rec_codes

    # Toggle Smart Decider OFF and back ON
    assert client.post("/api/settings", json={"smart_decider_enabled": False}).json()["settings"]["smart_decider_enabled"] is False
    assert client.post("/api/settings", json={"smart_decider_enabled": True}).json()["settings"]["smart_decider_enabled"] is True

    # Apply Smart Decider with auto_dispatch=True for A.V
    ap = client.post("/api/smart-decider/apply", json={"party_id": av_order["party_id"], "auto_dispatch": True})
    assert ap.status_code == 200
    assert ap.json()["challan_no"].startswith("DSP-")


def test_party_privacy_mask_and_all_exports(client):
    parties = client.get("/api/parties").json()["parties"]
    p0 = parties[0]
    # Unlock privacy, set real name, lock again
    client.post("/api/settings", json={"privacy_mask_enabled": False})
    upd = client.put(
        f"/api/parties/{p0['party_id']}",
        json={"party_code": p0["party_code"], "actual_name": "Secret Client Pvt Ltd", "city": "Ludhiana"},
    )
    assert upd.status_code == 200
    unlocked = client.get("/api/parties").json()["parties"]
    assert any(x["actual_name"] == "Secret Client Pvt Ltd" for x in unlocked)

    client.post("/api/settings", json={"privacy_mask_enabled": True})
    locked = client.get("/api/parties").json()["parties"]
    assert all(x["actual_name"] == "" for x in locked)

    # Verify all Excel & PDF exports
    for entity in [
        "dashboard",
        "orders",
        "party_summary",
        "inventory",
        "opening_balance",
        "inventory_logs",
        "smart_decider",
        "dispatches",
        "parties",
        "departments",
        "report_dept_summary",
        "report_shortage",
    ]:
        rx = client.get(f"/api/export/{entity}/xlsx")
        assert rx.status_code == 200, f"XLSX failed for {entity}"
        assert rx.content[:2] == b"PK"

        rp = client.get(f"/api/export/{entity}/pdf")
        assert rp.status_code == 200, f"PDF failed for {entity}"
        assert rp.content[:4] == b"%PDF"


def test_dept_master_and_opening_summary(client):
    depts = client.get("/api/departments").json()["departments"]
    codes = {d["dept_code"] for d in depts}
    assert {"AMPACK", "AVENZO", "RIGID"}.issubset(codes)

    created = client.post(
        "/api/departments",
        json={"dept_code": "FOIL", "dept_name": "Foil Containers", "head_name": "Ramesh"},
    )
    assert created.status_code == 200
    did = created.json()["id"]

    upd = client.put(
        f"/api/departments/{did}",
        json={"dept_code": "FOIL_PACK", "dept_name": "Foil Packaging", "head_name": "Ramesh"},
    )
    assert upd.status_code == 200

    dele = client.delete(f"/api/departments/{did}")
    assert dele.status_code == 200

    op = client.get("/api/opening-balance/summary")
    assert op.status_code == 200
    assert op.json()["kpis"]["total_skus"] == 61

    # Verify party coverable_now and order can_assign_now highlighting fields
    ord_resp = client.get("/api/orders").json()
    assert "can_assign_now" in ord_resp["orders"][0]
    assert "coverable_now" in ord_resp["party_summary"][0]


def test_backup_and_silverfresh_updater(client, tmp_path, monkeypatch):
    from app import backup_manager, updater

    b_dir = tmp_path / "backups"
    monkeypatch.setattr(backup_manager, "BACKUP_DIR", str(b_dir))

    # Create & restore backup via API
    cr = client.post("/api/backups/create?label=test_pre")
    assert cr.status_code == 200
    fname = cr.json()["backup"]["filename"]
    assert cr.json()["backup"]["integrity"] == "ok"

    lst = client.get("/api/backups").json()["backups"]
    assert any(x["filename"] == fname for x in lst)

    rst = client.post(f"/api/backups/restore/{fname}")
    assert rst.status_code == 200

    # Verify parse_version_tuple and SilverFresh-style update routes
    assert updater.parse_version_tuple("v1.0.3") == (1, 0, 3)
    assert updater.parse_version_tuple("1.0.2") > updater.parse_version_tuple("1.0.1")

    # Mock remote version.json check returning newer version
    class _FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "version": "1.0.9",
                "title": "v1.0.9 Test Release",
                "release_date": "06-Dec-2026",
                "summary": "Test summary",
                "highlights": [{"category": "feature", "badge": "New", "title": "T1", "detail": "D1"}],
                "download_url": "https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/SmartOrderPro/installer_output/SmartOrderPro_15Day_Demo_Setup.exe",
                "filesize_mb": "22.0 MB",
                "history": [],
            }

    monkeypatch.setattr(updater.requests, "get", lambda *a, **kw: _FakeResp())
    chk = client.get("/api/updates/check")
    assert chk.status_code == 200
    j = chk.json()
    assert j["update_available"] is True
    assert j["latest_version"] == "1.0.9"
    assert client.get("/api/updates/status").status_code == 200
    assert client.get("/updates").status_code == 200


def test_30_day_activation_and_unlock(client, tmp_path, monkeypatch):
    import json, time
    from app import trial_manager

    lic_path = tmp_path / "license_30d.json"
    monkeypatch.setattr(trial_manager, "get_license_file", lambda: str(lic_path))

    # Day 1: active 30-day window
    st = client.get("/api/trial/status").json()
    assert st["is_valid"] is True
    assert st["days_remaining"] == 30
    assert "demo" not in st["status_text"].lower()

    # Simulate 31 days elapsed -> app APIs lock with 403
    lic_path.write_text(json.dumps({"install_time": time.time() - (31 * 86400), "trial_days": 30, "activated": False}))
    st_exp = client.get("/api/trial/status").json()
    assert st_exp["is_valid"] is False
    blocked = client.get("/api/dashboard")
    assert blocked.status_code == 403
    assert blocked.json()["trial_expired"] is True

    # Activate key -> lock permanently removed
    act = client.post("/api/trial/activate", json={"license_key": "SMRT-PRO-FULL-2026"})
    assert act.status_code == 200
    assert client.get("/api/dashboard").status_code == 200


def test_opening_stock_excel_template_and_import(client):
    import io
    import openpyxl

    # 1. Download template endpoint returns valid xlsx containing existing SKUs
    tpl_res = client.get("/api/inventory/opening-template")
    assert tpl_res.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(tpl_res.content), data_only=True)
    ws = wb.active
    assert ws.cell(1, 1).value == "ITEM NAME"
    assert ws.cell(1, 6).value == "OPENING STOCK"
    assert ws.max_row >= 10

    # Fill 15 boxes on Row 2 and add a brand-new item row at the bottom
    item_row2 = ws.cell(2, 1).value
    dept_row2 = ws.cell(2, 2).value
    pack_row2 = ws.cell(2, 3).value
    ws.cell(2, 6, 15)
    new_r = ws.max_row + 1
    ws.cell(new_r, 1, "TEST CUPS 999ML")
    ws.cell(new_r, 2, "AMPACK")
    ws.cell(new_r, 3, 60)
    ws.cell(new_r, 6, 40)
    buf = io.BytesIO()
    wb.save(buf)

    # 2. Import Opening Stock Excel in 'add' mode
    imp_res = client.post(
        "/api/inventory/import-opening-excel",
        files={"file": ("opening.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"log_date": "2026-12-22", "mode": "add"},
    )
    assert imp_res.status_code == 200
    st = imp_res.json()["stats"]
    assert st["updated"] == 2
    assert st["skus_created"] == 1
    assert st["total_qty_entered"] == 55

    # Verify DB reflects newly added stock on both existing and created SKU
    inv = client.get("/api/inventory").json()["items"]
    row2_sku = next(x for x in inv if x["item_name"] == item_row2 and x["dept"] == dept_row2 and x["packing"] == pack_row2)
    created_sku = next(x for x in inv if x["item_name"] == "TEST CUPS 999ML" and x["packing"] == 60)
    assert row2_sku["stock_on_hand"] == 15
    assert created_sku["stock_on_hand"] == 40


def test_user_controlled_live_planner_and_worker_sheet(empty_client):
    c = empty_client
    # Create 1 SKU with 30 boxes physical stock
    s = c.post(
        "/api/inventory/sku",
        json={"item_name": "PLANNER CUP", "dept": "AMPACK", "packing": 50, "stock_on_hand": 30},
    ).json()
    sid = s["id"]

    # Create 2 Small parties (15 & 10) and 1 Urgent Large party (25) all wanting same SKU
    p_small1 = c.post("/api/parties", json={"party_code": "SML_1", "actual_name": "Small 1"}).json()["id"]
    p_small2 = c.post("/api/parties", json={"party_code": "SML_2", "actual_name": "Small 2"}).json()["id"]
    p_big = c.post("/api/parties", json={"party_code": "BIG_URG", "actual_name": "Big Urgent"}).json()["id"]

    c.post("/api/orders", json={"party_id": p_small1, "sku_id": sid, "ordered_qty": 15})
    c.post("/api/orders", json={"party_id": p_small2, "sku_id": sid, "ordered_qty": 10})
    c.post("/api/orders", json={"party_id": p_big, "sku_id": sid, "ordered_qty": 25})

    # Baseline (nothing selected yet): all 3 standalone ready, Small <= 15
    base = c.post("/api/planner/simulate", json={"selected_party_ids": [], "small_threshold": 15}).json()
    assert base["summary"]["ready_baseline_count"] == 3
    by_id_base = {p["party_id"]: p for p in base["parties"]}
    assert by_id_base[p_small1]["size_tier"] == "Small"
    assert by_id_base[p_big]["size_tier"] == "Large"
    sku_entry = next(x for x in base["sku_ledger"] if x["id"] == sid)
    assert sku_entry["physical_free"] == 30
    assert sku_entry["book_pending"] == 50
    assert sku_entry["net_gap"] == -20

    # User selects Urgent Large party first! Small parties must show exact live shortfall impact!
    sim = c.post("/api/planner/simulate", json={"selected_party_ids": [p_big], "small_threshold": 15}).json()
    assert sim["summary"]["selected_boxes"] == 25
    assert sim["summary"]["remaining_free_after_plan"] == 5
    assert sim["summary"]["impacted_parties_count"] == 2
    by_id = {p["party_id"]: p for p in sim["parties"]}
    assert by_id[p_big]["state_key"] == "selected_ready"
    assert by_id[p_small1]["impacted_by_selection"] is True
    assert by_id[p_small1]["state_key"] == "impacted_short"
    assert by_id[p_small1]["shortfall_after_plan"] == 10
    assert by_id[p_small2]["shortfall_after_plan"] == 5

    # Lock selected Large party + download Worker Sheet PDF & Excel
    lck = c.post("/api/planner/lock-selected", json={"selected_party_ids": [p_big], "small_threshold": 15})
    assert lck.status_code == 200
    assert lck.json()["total_newly_locked"] == 25

    pdf_ws = c.get(f"/api/planner/worker-sheet?party_ids={p_big}&fmt=pdf")
    assert pdf_ws.status_code == 200 and len(pdf_ws.content) > 500
    xlsx_ws = c.get(f"/api/planner/worker-sheet?party_ids={p_big}&fmt=xlsx")
    assert xlsx_ws.status_code == 200 and len(xlsx_ws.content) > 1000
