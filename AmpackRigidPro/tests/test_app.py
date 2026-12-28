import os
import tempfile
import pytest

import app as rigid_app


@pytest.fixture
def client():
    fd, temp_db = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    rigid_app.DB_PATH = temp_db
    rigid_app.init_db()
    rigid_app.app.config["TESTING"] = True
    with rigid_app.app.test_client() as c:
        yield c
    if os.path.exists(temp_db):
        os.remove(temp_db)


def test_default_seeded_dessert_spoon_math(client):
    res = client.get("/api/products")
    assert res.status_code == 200
    products = res.get_json()
    assert len(products) == 1
    m = products[0]

    # Verify core Excel values
    assert m["name"] == "DESSERT SPOON"
    assert m["color"] == "BIO"
    assert m["piece_weight_gm"] == 2.1
    assert m["blended_dana_rate_kg"] == 127.5
    assert m["strokes_per_shift"] == 2835.0
    assert m["total_pcs_per_day"] == 136080
    assert m["daily_dana_kg"] == 285.768
    assert m["monthly_dana_kg"] == 7144.2
    assert m["monthly_raw_material_cost"] == 910885.5
    assert m["pcs_per_bag"] == 3150
    assert m["bori_weight_kg"] == 6.615
    assert m["daily_bags"] == 43.2
    assert m["monthly_bags"] == 1080.0
    assert m["monthly_pouches"] == 75600

    # Accurate pouch kg calculation: 75,600 x 4.5g / 1000 = 340.2 kg
    assert m["monthly_pouch_kg"] == 340.2
    assert m["monthly_pouch_cost"] == 96957.0
    assert m["monthly_bori_cost"] == 16200.0
    assert m["monthly_freight_cost"] == 21600.0
    assert m["monthly_helpers_cost"] == 84000.0
    assert m["total_mfg_expenses_month"] == 326757.0
    assert m["grand_total_cost"] == 1237642.5
    assert m["total_investment"] == 3410885.5

    # Plant 6-machine totals
    assert m["plant"]["no_of_machines"] == 6
    assert m["plant"]["monthly_pouches"] == 75600 * 6
    assert round(m["plant"]["grand_total_cost"], 2) == round(1237642.5 * 6, 2)

    # Profit matrix has 7 default slabs (50k to 200k step 25k)
    assert len(m["profit_tiers"]) == 7
    assert m["profit_tiers"][0]["target_profit"] == 50000
    assert m["profit_tiers"][-1]["target_profit"] == 200000


def test_masters_crud_and_live_recalculation(client):
    # Update Virgin Dana rate from 145 to 155 -> Blended rate should jump from 127.5 to 132.5
    danas = client.get("/api/danas").get_json()
    virgin_id = danas[0]["id"]
    r = client.put(f"/api/dana/{virgin_id}", json={"rate_per_kg": 155.0})
    assert r.status_code == 200

    prod = client.get("/api/products").get_json()[0]
    assert prod["blended_dana_rate_kg"] == 132.5

    # Create new Packaging & Machine & Product
    pkg = client.post("/api/packaging", json={
        "name": "Fork 9x11 Pouch",
        "pouch_size": "9 X 11",
        "pouch_weight_gm": 5.0,
        "pouch_rate_kg": 290.0,
        "bori_cost_per_bag": 18.0,
        "freight_cost_per_bag": 22.0,
    }).get_json()
    assert pkg["id"] > 0

    mach = client.post("/api/machine", json={
        "name": "200T Heavy Machine",
        "machine_investment": 3000000,
        "default_machines": 4,
        "electricity_per_machine": 60000,
    }).get_json()
    assert mach["id"] > 0

    new_prod = client.post("/api/product", json={
        "name": "DINNER FORK",
        "color": "White",
        "piece_weight_gm": 3.0,
        "virgin_dana_id": virgin_id,
        "virgin_qty_kg": 30,
        "semi_dana_id": danas[1]["id"],
        "semi_qty_kg": 20,
        "mould_cavity": 16,
        "strokes_per_min": 4.0,
        "packaging_id": pkg["id"],
        "machine_id": mach["id"],
        "no_of_machines": 4,
    }).get_json()
    assert new_prod["name"] == "DINNER FORK"
    assert new_prod["mould_cavity"] == 16

    # Price list returns both items
    pl = client.get("/api/pricelist?min=50000&max=150000&step=50000").get_json()
    assert len(pl["items"]) == 2
    assert pl["targets"] == [50000, 100000, 150000]


def test_saved_costings_lifecycle(client):
    pid = client.get("/api/products").get_json()[0]["id"]
    created = client.post("/api/saved-costing", json={
        "product_id": pid,
        "selling_price": 20.50,
        "party_notes": "Test Wholesaler Quote",
        "saved_date": "2026-12-27",
    }).get_json()
    assert created["selling_price"] == 20.50
    sc_id = created["id"]

    updated = client.put(f"/api/saved-costing/{sc_id}", json={
        "selling_price": 21.00,
        "party_notes": "Revised Quote",
    }).get_json()
    assert updated["selling_price"] == 21.00
    assert updated["party_notes"] == "Revised Quote"

    assert client.delete(f"/api/saved-costing/{sc_id}").status_code == 200
    assert len(client.get("/api/saved-costings").get_json()) == 0


def test_all_exports_and_homepage(client):
    assert client.get("/").status_code == 200
    pid = client.get("/api/products").get_json()[0]["id"]
    sc = client.post("/api/saved-costing", json={"product_id": pid, "selling_price": 20.0}).get_json()

    export_urls = [
        f"/export/costing/{pid}/excel",
        f"/export/costing/{pid}/pdf",
        f"/export/saved-costing/{sc['id']}/excel",
        f"/export/saved-costing/{sc['id']}/pdf",
        "/export/saved-costings/excel",
        "/export/saved-costings/pdf",
        "/export/pricelist/excel",
        "/export/pricelist/pdf",
        "/export/danas/excel",
        "/export/danas/pdf",
        "/export/packagings/excel",
        "/export/packagings/pdf",
        "/export/machines/excel",
        "/export/machines/pdf",
        "/export/products/excel",
        "/export/products/pdf",
    ]
    for url in export_urls:
        res = client.get(url)
        assert res.status_code == 200, f"Export failed for {url}"
        assert len(res.data) > 500, f"Export too small for {url}"


def test_updater_endpoints_and_db_safety(client):
    import updater
    import version as app_version

    # Heartbeat & progress endpoints
    hb = client.post("/api/heartbeat")
    assert hb.status_code == 200
    assert hb.get_json()["version"] == app_version.APP_VERSION

    prog = client.get("/api/updates/progress")
    assert prog.status_code == 200
    assert "state" in prog.get_json()

    # Pre-update backup creates an intact SQLite copy without touching live DB
    ok, bk_name, _ = updater.create_pre_update_backup(rigid_app.DB_PATH)
    assert ok is True
    assert bk_name.endswith(".db")
    bk_full = os.path.join(updater.get_backups_dir(), bk_name)
    assert os.path.exists(bk_full) and os.path.getsize(bk_full) > 0
    try:
        os.remove(bk_full)
    except Exception:
        pass

    # Re-running init_db() after update MUST preserve existing client data untouched
    client.post("/api/dana", json={"name": "Client Custom PP", "grade_type": "Virgin", "rate_per_kg": 162.0})
    before_count = len(client.get("/api/danas").get_json())
    rigid_app.init_db()
    after_danas = client.get("/api/danas").get_json()
    assert len(after_danas) == before_count
    assert any(d["name"] == "Client Custom PP" and d["rate_per_kg"] == 162.0 for d in after_danas)


def test_30_day_license_lock_and_offline_activation(client, monkeypatch, tmp_path):
    import time
    import license_manager

    # Isolate license storage so tests never touch real registry or user AppData
    fake_file = str(tmp_path / ".license_test.dat")
    fake_reg = {}
    monkeypatch.setattr(license_manager, "LOCAL_FILE", fake_file)
    monkeypatch.setattr(license_manager, "_read_registry", lambda: fake_reg.get("data"))
    monkeypatch.setattr(license_manager, "_write_registry", lambda d: fake_reg.__setitem__("data", dict(d)) or True)
    monkeypatch.setattr(license_manager, "get_device_code", lambda raw_guid=None: "RIGID-TEST-1234")

    # 1. Fresh install -> 30-day active window
    st = client.get("/api/license/status").get_json()
    assert st["status"] == "ACTIVE"
    assert st["is_locked"] is False
    assert st["is_activated"] is False
    assert st["trial_days"] == 30
    assert st["days_left"] >= 29
    assert client.get("/").status_code == 200

    # 2. Simulate 31 days elapsed -> app locks cleanly
    old_first_run = int(time.time()) - (31 * 86400)
    expired_state = {
        "device_code": "RIGID-TEST-1234",
        "first_run": old_first_run,
        "last_run": old_first_run,
        "activated": False,
        "activation_key": "",
        "activated_at": "",
    }
    expired_state["checksum"] = license_manager._sign_state(expired_state)
    license_manager._write_file(expired_state)
    license_manager._write_registry(expired_state)

    st_locked = client.get("/api/license/status").get_json()
    assert st_locked["status"] == "LOCKED"
    assert st_locked["is_locked"] is True

    # API routes blocked with 403, homepage renders lock screen (no 'demo' word)
    assert client.get("/api/products").status_code == 403
    home_locked = client.get("/")
    assert home_locked.status_code == 200
    assert b"App Locked After 30 Days" in home_locked.data
    assert b"RIGID-TEST-1234" in home_locked.data

    # 3. Wrong activation key rejected
    bad = client.post("/api/license/activate", json={"activation_key": "AMPK-0000-0000-0000"})
    assert bad.status_code == 400
    assert bad.get_json()["success"] is False

    # 4. Valid offline activation key immediately unlocks permanently!
    valid_key = license_manager.compute_activation_key("RIGID-TEST-1234")
    good = client.post("/api/license/activate", json={"activation_key": valid_key})
    assert good.status_code == 200
    assert good.get_json()["success"] is True

    st_act = client.get("/api/license/status").get_json()
    assert st_act["status"] == "ACTIVATED"
    assert st_act["is_activated"] is True
    assert st_act["is_locked"] is False

    # Full app & APIs work again immediately with zero update required
    assert client.get("/api/products").status_code == 200


