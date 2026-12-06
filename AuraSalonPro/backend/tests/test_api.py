import os
import tempfile

from fastapi.testclient import TestClient

_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["SALON_DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"

from app.main import app  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.seed import seed_initial_data  # noqa: E402


def _setup_client() -> TestClient:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    return TestClient(app)


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_technician_privacy_blocks_name_mobile_and_prebookings():
    client = _setup_client()
    tech_token = _login(client, "rahul", "emp123")
    headers = {"Authorization": f"Bearer {tech_token}"}

    # Technician must NEVER see pre-bookings, reports, customer directory, or customer lookup
    assert client.get("/pre-bookings", headers=headers).status_code == 403
    assert client.get("/reports/dashboard", headers=headers).status_code == 403
    assert client.get("/customers", headers=headers).status_code == 403
    assert client.get("/customers/lookup?phone=9000000011", headers=headers).status_code == 403

    # Active visits shown to technician hide customer name AND mobile number completely
    bills = client.get("/bills?visit_status=active", headers=headers).json()
    assert len(bills) >= 1
    for b in bills:
        assert b["customer_phone"] == ""
        assert "Guest (Token" in b["customer_name"]


def test_pay_before_service_and_complete_visit_cycle():
    client = _setup_client()
    owner_token = _login(client, "owner", "owner123")
    headers = {"Authorization": f"Bearer {owner_token}"}

    services = client.get("/services", headers=headers).json()
    reminder_services = [s for s in services if s["reminder_enabled"]][:3]
    chosen = [s["id"] for s in reminder_services]
    expected_total = sum(s["price"] for s in reminder_services) - 100
    cash_part = 1000

    # Customer pays upfront BEFORE service starts
    visit = client.post(
        "/bills",
        headers=headers,
        json={
            "customer_name": "Neha Kapoor",
            "customer_phone": "9000000099",
            "assigned_technician_id": 2,
            "items": [{"item_type": "service", "service_id": sid, "quantity": 1} for sid in chosen],
            "discount_amount": 100,
            "payment_timing": "before_service",
            "pay_now": True,
            "payment_mode": "split",
            "cash_paid": cash_part,
        },
    )
    assert visit.status_code == 201, visit.text
    data = visit.json()
    assert data["total_amount"] == expected_total
    assert data["cash_paid"] == cash_part
    assert data["upi_paid"] == expected_total - cash_part
    assert data["payment_status"] == "paid"
    assert data["visit_status"] == "in_service"
    assert data["payment_timing"] == "before_service"

    # Now technician finishes services and visit is completed -> triggers 20d reminders
    done = client.patch(f"/bills/{data['id']}/visit-status", headers=headers, json={"visit_status": "completed"})
    assert done.status_code == 200
    assert done.json()["visit_status"] == "completed"
    assert done.json()["reminders_scheduled"] >= 2


def test_stock_requisition_and_inventory_reconciliation():
    client = _setup_client()
    tech_token = _login(client, "rahul", "emp123")
    owner_token = _login(client, "owner", "owner123")

    # Employee raises daily stock issue
    req = client.post(
        "/stock-requests",
        headers={"Authorization": f"Bearer {tech_token}"},
        json={"inventory_item_id": 5, "item_name": "Thai Lemongrass Spa Oil", "requested_qty": 5, "unit": "bottles", "urgency": "urgent"},
    )
    assert req.status_code == 201
    req_id = req.json()["id"]

    # Owner approves and restocks, then reconciles physical stock
    res = client.post(
        f"/stock-requests/{req_id}/resolve",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"action": "approve_restock", "restock_qty": 5},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "approved_restocked"

    rec = client.post(
        "/inventory/5/reconcile",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"physical_qty": 7, "note": "Verified shelf count"},
    )
    assert rec.status_code == 200
    assert rec.json()["stock_qty"] == 7

    logs = client.get("/inventory/logs", headers={"Authorization": f"Bearer {owner_token}"}).json()
    assert any(l["action_type"] == "reconcile" for l in logs)
