from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .auth import (
    DEFAULT_TECHNICIAN_PERMISSIONS,
    create_access_token,
    get_current_user,
    has_permission,
    hash_password,
    require_owner,
    require_permission,
    should_hide_customer_details,
    verify_password,
)
from .database import Base, SessionLocal, engine, get_db
from .models import (
    Bill,
    BillItem,
    Customer,
    InventoryItem,
    InventoryLog,
    OfferCampaign,
    PreBooking,
    Salon,
    Service,
    ServiceReminder,
    StockRequisition,
    User,
)
from .schemas import (
    BillCreate,
    BillPaymentInput,
    InventoryCreate,
    InventoryReconcile,
    InventoryReissue,
    InventoryRestock,
    LoginRequest,
    LoginResponse,
    OfferCreate,
    PreBookingCheckIn,
    PreBookingCreate,
    SalonConfigOut,
    SalonConfigUpdate,
    ServiceCreate,
    ServiceUpdate,
    StaffCreate,
    StaffUpdate,
    StockRequisitionCreate,
    StockRequisitionResolve,
    UserSummary,
    VisitStatusUpdate,
)
from .seed import seed_initial_data

app = FastAPI(title="Aura Salon Pro API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()


def _user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        salon_id=user.salon_id,
        name=user.name,
        username=user.username,
        phone=user.phone,
        role=user.role,
        designation=user.designation,
        is_active=user.is_active,
        permissions=user.permissions or {},
    )


def _salon_out(salon: Salon) -> SalonConfigOut:
    return SalonConfigOut(
        id=salon.id,
        name=salon.name,
        tagline=salon.tagline,
        owner_name=salon.owner_name,
        phone=salon.phone,
        upi_id=salon.upi_id,
        address=salon.address,
        gst_number=salon.gst_number,
        whatsapp_mode=salon.whatsapp_mode,
    )


def _build_upi_uri(salon: Salon, amount: float, bill_no: str) -> str:
    if amount <= 0:
        return ""
    return (
        f"upi://pay?pa={quote(salon.upi_id)}"
        f"&pn={quote(salon.name)}"
        f"&am={amount:.2f}"
        f"&tn={quote('Bill ' + bill_no)}"
        f"&cu=INR"
    )


def _normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        return f"91{digits}"
    return digits


def _whatsapp_link(phone: str, message: str) -> str:
    return f"https://wa.me/{_normalize_phone(phone)}?text={quote(message)}"


def _schedule_reminders_for_bill(db: Session, bill: Bill, customer: Customer, salon: Salon) -> int:
    """Create 20-day/custom follow-up reminders once a visit is completed & paid."""
    existing = db.query(ServiceReminder).filter(ServiceReminder.bill_id == bill.id).count()
    if existing > 0:
        return 0
    created = 0
    today = date.today()
    for line in bill.items:
        if line.item_type != "service" or not line.service_id:
            continue
        srv = db.query(Service).filter(Service.id == line.service_id).first()
        if not srv or not srv.reminder_enabled or srv.reminder_days <= 0:
            continue
        old_pending = (
            db.query(ServiceReminder)
            .filter(
                ServiceReminder.salon_id == bill.salon_id,
                ServiceReminder.customer_id == customer.id,
                ServiceReminder.service_id == srv.id,
                ServiceReminder.status == "pending",
            )
            .all()
        )
        for old in old_pending:
            old.status = "rescheduled"

        due_date = today + timedelta(days=srv.reminder_days)
        follow_up = srv.follow_up_service or srv.name
        msg = (srv.reminder_template or "").format(
            customer_name=customer.name,
            days=srv.reminder_days,
            service_name=srv.name,
            salon_name=salon.name,
            follow_up_service=follow_up,
        )
        db.add(
            ServiceReminder(
                salon_id=bill.salon_id,
                customer_id=customer.id,
                bill_id=bill.id,
                service_id=srv.id,
                service_name=srv.name,
                follow_up_service=follow_up,
                reminder_days=srv.reminder_days,
                service_date=today,
                due_date=due_date,
                message_text=msg,
                status="pending",
            )
        )
        created += 1
    return created


def _serialize_bill(
    bill: Bill,
    customer: Optional[Customer],
    users: Dict[int, User],
    salon: Salon,
    hide_cust: bool,
) -> Dict[str, Any]:
    creator = users.get(bill.created_by_user_id)
    tech = users.get(bill.assigned_technician_id) if bill.assigned_technician_id else None
    paid_total = round(bill.cash_paid + bill.upi_paid, 2)
    balance_due = max(0.0, round(bill.total_amount - paid_total, 2))
    service_names = [i.name for i in bill.items]
    thank_you_msg = ""
    thank_you_url = ""
    if not hide_cust and customer:
        thank_you_msg = (
            f"Thank you {customer.name} for visiting {salon.name}! "
            f"Bill #{bill.bill_number}: Rs.{bill.total_amount:.0f} ({', '.join(service_names)}). "
            f"Paid Cash Rs.{bill.cash_paid:.0f} & UPI Rs.{bill.upi_paid:.0f}. See you soon!"
        )
        if customer.whatsapp_opt_in:
            thank_you_url = _whatsapp_link(customer.phone, thank_you_msg)

    return {
        "id": bill.id,
        "bill_number": bill.bill_number,
        "token_label": bill.token_label,
        "customer_name": f"Guest ({bill.token_label})" if hide_cust else (customer.name if customer else "Guest"),
        "customer_phone": "" if hide_cust else (customer.phone if customer else ""),
        "staff_name": creator.name if creator else "Staff",
        "technician_id": bill.assigned_technician_id,
        "technician_name": tech.name if tech else "Unassigned",
        "subtotal": bill.subtotal,
        "discount_amount": bill.discount_amount,
        "total_amount": bill.total_amount,
        "cash_paid": bill.cash_paid,
        "upi_paid": bill.upi_paid,
        "balance_due": balance_due,
        "payment_mode": bill.payment_mode,
        "payment_status": bill.payment_status,
        "visit_status": bill.visit_status,
        "payment_timing": bill.payment_timing,
        "upi_qr_uri": _build_upi_uri(salon, balance_due if balance_due > 0 else bill.upi_paid, bill.bill_number),
        "items": service_names,
        "thank_you_message": thank_you_msg,
        "thank_you_whatsapp_url": thank_you_url,
        "created_at": bill.created_at.isoformat(),
    }


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok", "service": "salon-pro-api", "version": "2.0.0"}


# ---------------- AUTH ---------------- #

@app.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = db.query(User).filter(User.username == payload.username.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled by Owner")
    salon = db.query(Salon).filter(Salon.id == user.salon_id).first()
    return LoginResponse(access_token=create_access_token(user), user=_user_summary(user), salon=_salon_out(salon))


@app.get("/auth/me", response_model=UserSummary)
def get_me(current_user: User = Depends(get_current_user)) -> UserSummary:
    return _user_summary(current_user)


# ---------------- SALON SETTINGS ---------------- #

@app.get("/salon", response_model=SalonConfigOut)
def get_salon(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> SalonConfigOut:
    return _salon_out(db.query(Salon).filter(Salon.id == current_user.salon_id).first())


@app.patch("/salon", response_model=SalonConfigOut)
def update_salon(
    payload: SalonConfigUpdate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> SalonConfigOut:
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(salon, field, value)
    db.commit()
    db.refresh(salon)
    return _salon_out(salon)


@app.post("/admin/clear-demo-data")
def clear_demo_data(
    payload: Dict[str, Any],
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    """Remove all dummy/sample visits, customers, reminders, logs, and pre-bookings so client starts fresh."""
    sid = current_user.salon_id
    db.query(ServiceReminder).filter(ServiceReminder.salon_id == sid).delete()
    db.query(BillItem).filter(BillItem.bill_id.in_(db.query(Bill.id).filter(Bill.salon_id == sid))).delete(synchronize_session=False)
    db.query(Bill).filter(Bill.salon_id == sid).delete()
    db.query(PreBooking).filter(PreBooking.salon_id == sid).delete()
    db.query(OfferCampaign).filter(OfferCampaign.salon_id == sid).delete()
    db.query(InventoryLog).filter(InventoryLog.salon_id == sid).delete()
    db.query(StockRequisition).filter(StockRequisition.salon_id == sid).delete()
    db.query(Customer).filter(Customer.salon_id == sid).delete()
    if payload.get("clear_catalog_and_staff"):
        db.query(User).filter(User.salon_id == sid, User.role != "owner").delete()
        db.query(InventoryItem).filter(InventoryItem.salon_id == sid).update({InventoryItem.stock_qty: 0.0})
    db.commit()
    return {"status": "cleared"}


# ---------------- SERVICES ---------------- #

@app.get("/services")
def list_services(
    include_inactive: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(Service).filter(Service.salon_id == current_user.salon_id)
    if not include_inactive:
        q = q.filter(Service.is_active == True)  # noqa: E712
    rows = q.order_by(Service.category, Service.name).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "price": s.price,
            "duration_mins": s.duration_mins,
            "reminder_enabled": s.reminder_enabled,
            "reminder_days": s.reminder_days,
            "follow_up_service": s.follow_up_service,
            "reminder_template": s.reminder_template,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@app.post("/services", status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    srv = Service(
        salon_id=current_user.salon_id,
        name=payload.name.strip(),
        category=payload.category.strip(),
        price=payload.price,
        duration_mins=payload.duration_mins,
        reminder_enabled=payload.reminder_enabled,
        reminder_days=payload.reminder_days,
        follow_up_service=payload.follow_up_service.strip() or payload.name.strip(),
    )
    if payload.reminder_template:
        srv.reminder_template = payload.reminder_template
    db.add(srv)
    db.commit()
    db.refresh(srv)
    return {"id": srv.id, "name": srv.name, "price": srv.price}


@app.patch("/services/{service_id}")
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    srv = db.query(Service).filter(Service.id == service_id, Service.salon_id == current_user.salon_id).first()
    if not srv:
        raise HTTPException(status_code=404, detail="Service not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(srv, field, value)
    db.commit()
    db.refresh(srv)
    return {"id": srv.id, "name": srv.name, "price": srv.price, "reminder_days": srv.reminder_days}


# ---------------- CUSTOMERS (OWNER ONLY DIRECTORY; TECHNICIAN PRIVACY PROTECTED) ---------------- #

@app.get("/customers")
def list_customers(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (
        db.query(Customer)
        .filter(Customer.salon_id == current_user.salon_id)
        .order_by(Customer.last_visit_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone,
            "gender": c.gender,
            "whatsapp_opt_in": c.whatsapp_opt_in,
            "total_visits": c.total_visits,
            "total_spent": c.total_spent,
            "last_visit_at": c.last_visit_at.isoformat() if c.last_visit_at else None,
        }
        for c in rows
    ]


@app.get("/customers/lookup")
def lookup_customer_by_phone(
    phone: str = Query(..., min_length=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """If technician has hide_customer_details=True, do NOT return customer name or phone."""
    if should_hide_customer_details(current_user):
        raise HTTPException(status_code=403, detail="Customer name and mobile lookup disabled for technicians")
    digits = "".join(ch for ch in phone if ch.isdigit())[-10:]
    customer = (
        db.query(Customer)
        .filter(Customer.salon_id == current_user.salon_id, Customer.phone.endswith(digits))
        .first()
    )
    if not customer:
        return {"found": False}
    return {
        "found": True,
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "phone": customer.phone,
            "total_visits": customer.total_visits,
            "whatsapp_opt_in": customer.whatsapp_opt_in,
        },
    }


# ---------------- WHATSAPP PRE-BOOKINGS (STRICTLY OWNER ONLY) ---------------- #

@app.get("/pre-bookings")
def list_pre_bookings(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (
        db.query(PreBooking)
        .filter(PreBooking.salon_id == current_user.salon_id)
        .order_by(PreBooking.id.desc())
        .all()
    )
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    return [
        {
            "id": p.id,
            "customer_name": p.customer_name,
            "customer_phone": p.customer_phone,
            "scheduled_at": p.scheduled_at,
            "service_ids": p.service_ids or [],
            "service_names": p.service_names or [],
            "estimated_total": p.estimated_total,
            "advance_paid": p.advance_paid,
            "source": p.source,
            "status": p.status,
            "notes": p.notes,
            "whatsapp_confirm_url": _whatsapp_link(
                p.customer_phone,
                f"Hi {p.customer_name}! Your WhatsApp pre-booking at {salon.name} for {p.scheduled_at} "
                f"({', '.join(p.service_names or [])}) is CONFIRMED. See you soon!",
            ),
        }
        for p in rows
    ]


@app.post("/pre-bookings", status_code=status.HTTP_201_CREATED)
def create_pre_booking(
    payload: PreBookingCreate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    services = (
        db.query(Service)
        .filter(Service.salon_id == current_user.salon_id, Service.id.in_(payload.service_ids))
        .all()
    )
    est_total = round(sum(s.price for s in services), 2)
    pb = PreBooking(
        salon_id=current_user.salon_id,
        customer_name=payload.customer_name.strip(),
        customer_phone="".join(ch for ch in payload.customer_phone if ch.isdigit())[-10:],
        scheduled_at=payload.scheduled_at.strip(),
        service_ids=[s.id for s in services],
        service_names=[s.name for s in services],
        estimated_total=est_total,
        advance_paid=payload.advance_paid,
        status="confirmed",
        notes=payload.notes.strip(),
    )
    db.add(pb)
    db.commit()
    db.refresh(pb)
    return {"id": pb.id, "status": pb.status, "estimated_total": pb.estimated_total}


@app.post("/pre-bookings/{pb_id}/check-in")
def check_in_pre_booking(
    pb_id: int,
    payload: PreBookingCheckIn,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    pb = db.query(PreBooking).filter(PreBooking.id == pb_id, PreBooking.salon_id == current_user.salon_id).first()
    if not pb:
        raise HTTPException(status_code=404, detail="Pre-booking not found")
    if pb.status == "checked_in":
        raise HTTPException(status_code=400, detail="Pre-booking already checked in")

    bill_payload = BillCreate(
        customer_name=pb.customer_name,
        customer_phone=pb.customer_phone,
        assigned_technician_id=payload.assigned_technician_id,
        items=[BillLineInput(item_type="service", service_id=sid, quantity=1) for sid in (pb.service_ids or [])],
        payment_timing=payload.payment_timing,
        pay_now=pb.advance_paid > 0,
        payment_mode="upi" if pb.advance_paid > 0 else "pending",
        cash_paid=0,
        upi_paid=pb.advance_paid,
        notes=f"Pre-booking #{pb.id}: {pb.notes}",
    )
    created = _create_visit_internal(bill_payload, current_user, db, advance_upi=pb.advance_paid)
    pb.status = "checked_in"
    db.commit()
    return created


# ---------------- INVENTORY + DETAILED LEDGER + RECONCILIATION + DAILY STAFF REQUESTS ---------------- #

@app.get("/inventory")
def list_inventory(
    current_user: User = Depends(require_permission("can_view_inventory")),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    is_owner = current_user.role == "owner"
    items = (
        db.query(InventoryItem)
        .filter(InventoryItem.salon_id == current_user.salon_id)
        .order_by(InventoryItem.stock_qty.asc())
        .all()
    )
    result = []
    for item in items:
        row: Dict[str, Any] = {
            "id": item.id,
            "name": item.name,
            "brand": item.brand,
            "category": item.category,
            "unit": item.unit,
            "stock_qty": item.stock_qty,
            "min_stock_alert": item.min_stock_alert,
            "selling_price": item.selling_price,
            "is_retail": item.is_retail,
            "low_stock": item.stock_qty <= item.min_stock_alert,
        }
        if is_owner:
            row["purchase_price"] = item.purchase_price
            row["stock_value"] = round(item.stock_qty * item.purchase_price, 2)
            row["supplier_name"] = item.supplier_name
            row["last_restocked_at"] = item.last_restocked_at.isoformat() if item.last_restocked_at else None
            row["last_reconciled_at"] = item.last_reconciled_at.isoformat() if item.last_reconciled_at else None
        result.append(row)
    return result


@app.post("/inventory", status_code=status.HTTP_201_CREATED)
def add_inventory_item(
    payload: InventoryCreate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    item = InventoryItem(
        salon_id=current_user.salon_id,
        last_restocked_at=datetime.utcnow() if payload.stock_qty > 0 else None,
        **payload.model_dump(),
    )
    db.add(item)
    db.flush()
    if payload.stock_qty > 0:
        db.add(
            InventoryLog(
                salon_id=current_user.salon_id,
                item_id=item.id,
                item_name=item.name,
                user_id=current_user.id,
                actor_name=current_user.name,
                action_type="stock_in",
                change_qty=payload.stock_qty,
                balance_after=payload.stock_qty,
                issued_to=payload.supplier_name,
                reference_no="OPENING",
                note="Initial stock added",
            )
        )
    db.commit()
    return {"id": item.id, "name": item.name, "stock_qty": item.stock_qty}


@app.get("/inventory/logs")
def get_inventory_logs(
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    logs = (
        db.query(InventoryLog)
        .filter(InventoryLog.salon_id == current_user.salon_id)
        .order_by(InventoryLog.created_at.desc())
        .limit(120)
        .all()
    )
    return [
        {
            "id": l.id,
            "item_id": l.item_id,
            "item_name": l.item_name,
            "actor_name": l.actor_name,
            "action_type": l.action_type,
            "change_qty": l.change_qty,
            "balance_after": l.balance_after,
            "issued_to": l.issued_to,
            "reference_no": l.reference_no,
            "note": l.note,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@app.post("/inventory/{item_id}/restock")
def restock_inventory(
    item_id: int,
    payload: InventoryRestock,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id, InventoryItem.salon_id == current_user.salon_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    item.stock_qty = round(item.stock_qty + payload.qty, 2)
    item.last_restocked_at = datetime.utcnow()
    if payload.supplier_name:
        item.supplier_name = payload.supplier_name
    db.add(
        InventoryLog(
            salon_id=current_user.salon_id,
            item_id=item.id,
            item_name=item.name,
            user_id=current_user.id,
            actor_name=current_user.name,
            action_type="stock_in",
            change_qty=payload.qty,
            balance_after=item.stock_qty,
            issued_to=payload.supplier_name or item.supplier_name,
            reference_no=payload.reference_no or "PURCHASE",
            note=payload.note or "Stock received",
        )
    )
    db.commit()
    return {"id": item.id, "stock_qty": item.stock_qty}


@app.post("/inventory/{item_id}/reissue")
def reissue_inventory(
    item_id: int,
    payload: InventoryReissue,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id, InventoryItem.salon_id == current_user.salon_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if item.stock_qty < payload.qty:
        raise HTTPException(status_code=400, detail="Not enough stock to issue")
    item.stock_qty = round(item.stock_qty - payload.qty, 2)
    db.add(
        InventoryLog(
            salon_id=current_user.salon_id,
            item_id=item.id,
            item_name=item.name,
            user_id=current_user.id,
            actor_name=current_user.name,
            action_type="reissue",
            change_qty=-payload.qty,
            balance_after=item.stock_qty,
            issued_to=payload.issued_to,
            reference_no="REISSUE",
            note=payload.note or f"Issued to {payload.issued_to}",
        )
    )
    db.commit()
    return {"id": item.id, "stock_qty": item.stock_qty}


@app.post("/inventory/{item_id}/reconcile")
def reconcile_inventory(
    item_id: int,
    payload: InventoryReconcile,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    item = db.query(InventoryItem).filter(InventoryItem.id == item_id, InventoryItem.salon_id == current_user.salon_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    variance = round(payload.physical_qty - item.stock_qty, 2)
    item.stock_qty = payload.physical_qty
    item.last_reconciled_at = datetime.utcnow()
    db.add(
        InventoryLog(
            salon_id=current_user.salon_id,
            item_id=item.id,
            item_name=item.name,
            user_id=current_user.id,
            actor_name=current_user.name,
            action_type="reconcile",
            change_qty=variance,
            balance_after=item.stock_qty,
            issued_to="Stock Audit",
            reference_no=f"VAR {variance:+g}",
            note=payload.note,
        )
    )
    db.commit()
    return {"id": item.id, "stock_qty": item.stock_qty, "variance": variance}


@app.get("/stock-requests")
def list_stock_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(StockRequisition).filter(StockRequisition.salon_id == current_user.salon_id)
    if current_user.role != "owner":
        q = q.filter(StockRequisition.requested_by_id == current_user.id)
    rows = q.order_by(StockRequisition.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "inventory_item_id": r.inventory_item_id,
            "item_name": r.item_name,
            "requested_qty": r.requested_qty,
            "unit": r.unit,
            "urgency": r.urgency,
            "requested_by_name": r.requested_by_name,
            "note": r.note,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/stock-requests", status_code=status.HTTP_201_CREATED)
def create_stock_request(
    payload: StockRequisitionCreate,
    current_user: User = Depends(require_permission("can_request_stock")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    req = StockRequisition(
        salon_id=current_user.salon_id,
        inventory_item_id=payload.inventory_item_id,
        item_name=payload.item_name.strip(),
        requested_qty=payload.requested_qty,
        unit=payload.unit,
        urgency=payload.urgency,
        requested_by_id=current_user.id,
        requested_by_name=current_user.name,
        note=payload.note.strip(),
        status="pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    alert_msg = (
        f"[Stock Issue Alert - {salon.name}] {current_user.name} requested "
        f"{req.requested_qty:g} {req.unit} of {req.item_name} ({req.urgency.upper()}). Note: {req.note}"
    )
    return {"id": req.id, "status": req.status, "admin_whatsapp_url": _whatsapp_link(salon.phone, alert_msg)}


@app.post("/stock-requests/{req_id}/resolve")
def resolve_stock_request(
    req_id: int,
    payload: StockRequisitionResolve,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    req = (
        db.query(StockRequisition)
        .filter(StockRequisition.id == req_id, StockRequisition.salon_id == current_user.salon_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=404, detail="Stock request not found")
    if payload.action == "approve_restock":
        qty = payload.restock_qty or req.requested_qty
        if req.inventory_item_id:
            item = db.query(InventoryItem).filter(InventoryItem.id == req.inventory_item_id).first()
            if item:
                item.stock_qty = round(item.stock_qty + qty, 2)
                item.last_restocked_at = datetime.utcnow()
                db.add(
                    InventoryLog(
                        salon_id=current_user.salon_id,
                        item_id=item.id,
                        item_name=item.name,
                        user_id=current_user.id,
                        actor_name=current_user.name,
                        action_type="stock_in",
                        change_qty=qty,
                        balance_after=item.stock_qty,
                        issued_to=payload.supplier_name or item.supplier_name,
                        reference_no=f"REQ-{req.id}",
                        note=f"Approved daily request from {req.requested_by_name}",
                    )
                )
        req.status = "approved_restocked"
    elif payload.action == "mark_ordered":
        req.status = "ordered"
    else:
        req.status = "rejected"
    req.resolved_at = datetime.utcnow()
    db.commit()
    return {"id": req.id, "status": req.status}


# ---------------- COMPLETE SALON VISIT & PAYMENT LIFECYCLE ---------------- #

def _create_visit_internal(
    payload: BillCreate,
    current_user: User,
    db: Session,
    advance_upi: float = 0.0,
) -> Dict[str, Any]:
    if not payload.items:
        raise HTTPException(status_code=400, detail="Select at least one service or product")
    if payload.discount_amount > 0 and not has_permission(current_user, "can_apply_discount"):
        raise HTTPException(status_code=403, detail="You do not have permission to apply discounts")

    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    customer: Optional[Customer] = None
    if payload.customer_id:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id, Customer.salon_id == current_user.salon_id).first()
    elif payload.customer_phone:
        digits = "".join(ch for ch in payload.customer_phone if ch.isdigit())[-10:]
        if len(digits) < 10:
            raise HTTPException(status_code=400, detail="Enter a valid 10-digit mobile number")
        customer = db.query(Customer).filter(Customer.salon_id == current_user.salon_id, Customer.phone.endswith(digits)).first()
        if not customer:
            customer = Customer(
                salon_id=current_user.salon_id,
                name=(payload.customer_name or "Walk-in Guest").strip(),
                phone=digits,
                whatsapp_opt_in=True,
            )
            db.add(customer)
            db.flush()
    if not customer:
        raise HTTPException(status_code=400, detail="Customer information is required")

    subtotal = 0.0
    resolved_lines: List[Dict[str, Any]] = []
    for line in payload.items:
        if line.item_type == "service" and line.service_id:
            srv = db.query(Service).filter(Service.id == line.service_id, Service.salon_id == current_user.salon_id).first()
            if not srv:
                raise HTTPException(status_code=404, detail=f"Service {line.service_id} not found")
            lt = round(srv.price * line.quantity, 2)
            subtotal += lt
            resolved_lines.append(
                {
                    "item_type": "service",
                    "service_id": srv.id,
                    "inventory_item_id": None,
                    "name": srv.name,
                    "unit_price": srv.price,
                    "quantity": line.quantity,
                    "line_total": lt,
                }
            )
        elif line.item_type == "product" and line.inventory_item_id:
            inv = db.query(InventoryItem).filter(InventoryItem.id == line.inventory_item_id, InventoryItem.salon_id == current_user.salon_id).first()
            if not inv:
                raise HTTPException(status_code=404, detail=f"Product {line.inventory_item_id} not found")
            if inv.stock_qty < line.quantity:
                raise HTTPException(status_code=400, detail=f"Insufficient stock for {inv.name}")
            inv.stock_qty = round(inv.stock_qty - line.quantity, 2)
            lt = round(inv.selling_price * line.quantity, 2)
            subtotal += lt
            resolved_lines.append(
                {
                    "item_type": "product",
                    "service_id": None,
                    "inventory_item_id": inv.id,
                    "name": inv.name,
                    "unit_price": inv.selling_price,
                    "quantity": line.quantity,
                    "line_total": lt,
                }
            )

    total_amount = max(0.0, round(subtotal - payload.discount_amount, 2))
    cash_paid = 0.0
    upi_paid = round(advance_upi, 2)
    p_mode = payload.payment_mode
    p_status = "pending"

    if payload.pay_now and p_mode != "pending":
        if p_mode == "cash":
            cash_paid = total_amount
            upi_paid = 0.0
        elif p_mode == "upi":
            cash_paid = 0.0
            upi_paid = total_amount
        elif p_mode == "split":
            cash_paid = min(total_amount, round(payload.cash_paid, 2))
            upi_paid = round(total_amount - cash_paid, 2)
        p_status = "paid"
    elif upi_paid > 0:
        p_status = "paid" if upi_paid >= total_amount else "partial"

    count_existing = db.query(Bill).filter(Bill.salon_id == current_user.salon_id).count()
    bill_no = f"SAL-{1001 + count_existing}"
    token_label = f"Token #{count_existing + 1:02d}"

    bill = Bill(
        salon_id=current_user.salon_id,
        bill_number=bill_no,
        token_label=token_label,
        customer_id=customer.id,
        created_by_user_id=current_user.id,
        assigned_technician_id=payload.assigned_technician_id,
        subtotal=round(subtotal, 2),
        discount_amount=round(payload.discount_amount, 2),
        total_amount=total_amount,
        cash_paid=cash_paid,
        upi_paid=upi_paid,
        payment_mode=p_mode,
        payment_status=p_status,
        visit_status="in_service",
        payment_timing=payload.payment_timing,
        notes=payload.notes,
    )
    db.add(bill)
    db.flush()

    for line in resolved_lines:
        db.add(BillItem(bill_id=bill.id, **line))
        if line["item_type"] == "product" and line["inventory_item_id"]:
            inv = db.query(InventoryItem).filter(InventoryItem.id == line["inventory_item_id"]).first()
            db.add(
                InventoryLog(
                    salon_id=current_user.salon_id,
                    item_id=inv.id,
                    item_name=inv.name,
                    user_id=current_user.id,
                    actor_name=current_user.name,
                    action_type="retail_sale",
                    change_qty=-line["quantity"],
                    balance_after=inv.stock_qty,
                    issued_to="Customer Retail",
                    reference_no=bill_no,
                    note=f"Sold in {bill_no}",
                )
            )

    db.commit()
    db.refresh(bill)

    users = {u.id: u for u in db.query(User).filter(User.salon_id == current_user.salon_id).all()}
    return _serialize_bill(bill, customer, users, salon, should_hide_customer_details(current_user))


@app.post("/bills", status_code=status.HTTP_201_CREATED)
def create_visit_or_bill(
    payload: BillCreate,
    current_user: User = Depends(require_permission("can_create_visit")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return _create_visit_internal(payload, current_user, db)


@app.post("/bills/{bill_id}/pay")
def collect_visit_payment(
    bill_id: int,
    payload: BillPaymentInput,
    current_user: User = Depends(require_permission("can_collect_payment")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.salon_id == current_user.salon_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Visit not found")
    if payload.discount_amount is not None and payload.discount_amount != bill.discount_amount:
        if not has_permission(current_user, "can_apply_discount"):
            raise HTTPException(status_code=403, detail="Discount permission required")
        bill.discount_amount = payload.discount_amount
        bill.total_amount = max(0.0, round(bill.subtotal - payload.discount_amount, 2))

    if payload.payment_mode == "cash":
        bill.cash_paid = bill.total_amount
        bill.upi_paid = 0.0
    elif payload.payment_mode == "upi":
        bill.cash_paid = 0.0
        bill.upi_paid = bill.total_amount
    else:
        bill.cash_paid = min(bill.total_amount, round(payload.cash_paid, 2))
        bill.upi_paid = round(bill.total_amount - bill.cash_paid, 2)

    bill.payment_mode = payload.payment_mode
    bill.payment_status = "paid"
    db.commit()
    db.refresh(bill)
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    customer = db.query(Customer).filter(Customer.id == bill.customer_id).first()
    users = {u.id: u for u in db.query(User).filter(User.salon_id == current_user.salon_id).all()}
    return _serialize_bill(bill, customer, users, salon, should_hide_customer_details(current_user))


@app.patch("/bills/{bill_id}/visit-status")
def update_visit_status(
    bill_id: int,
    payload: VisitStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    bill = db.query(Bill).filter(Bill.id == bill_id, Bill.salon_id == current_user.salon_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Visit not found")
    if payload.visit_status == "completed" and bill.payment_status != "paid":
        raise HTTPException(status_code=400, detail="Complete payment before closing the visit")

    bill.visit_status = payload.visit_status
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    customer = db.query(Customer).filter(Customer.id == bill.customer_id).first()
    reminders_created = 0
    if payload.visit_status == "completed":
        bill.completed_at = datetime.utcnow()
        customer.total_visits += 1
        customer.total_spent = round(customer.total_spent + bill.total_amount, 2)
        customer.last_visit_at = datetime.utcnow()
        reminders_created = _schedule_reminders_for_bill(db, bill, customer, salon)

    db.commit()
    db.refresh(bill)
    users = {u.id: u for u in db.query(User).filter(User.salon_id == current_user.salon_id).all()}
    out = _serialize_bill(bill, customer, users, salon, should_hide_customer_details(current_user))
    out["reminders_scheduled"] = reminders_created
    return out


@app.get("/bills")
def list_bills(
    visit_status: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(Bill).filter(Bill.salon_id == current_user.salon_id)
    if current_user.role != "owner":
        q = q.filter(
            (Bill.assigned_technician_id == current_user.id) | (Bill.created_by_user_id == current_user.id)
        )
    if visit_status == "active":
        q = q.filter(Bill.visit_status != "completed")
    elif visit_status:
        q = q.filter(Bill.visit_status == visit_status)

    bills = q.order_by(Bill.created_at.desc()).limit(100).all()
    customers = {c.id: c for c in db.query(Customer).filter(Customer.salon_id == current_user.salon_id).all()}
    users = {u.id: u for u in db.query(User).filter(User.salon_id == current_user.salon_id).all()}
    salon = db.query(Salon).filter(Salon.id == current_user.salon_id).first()
    hide_cust = should_hide_customer_details(current_user)
    return [_serialize_bill(b, customers.get(b.customer_id), users, salon, hide_cust) for b in bills]


# ---------------- REMINDERS & OFFERS ---------------- #

@app.get("/reminders")
def list_reminders(
    bucket: str = Query("all"),
    current_user: User = Depends(require_permission("can_send_reminders")),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    today = date.today()
    reminders = (
        db.query(ServiceReminder)
        .filter(ServiceReminder.salon_id == current_user.salon_id)
        .order_by(ServiceReminder.due_date.asc())
        .all()
    )
    customers = {c.id: c for c in db.query(Customer).filter(Customer.salon_id == current_user.salon_id).all()}
    hide_cust = should_hide_customer_details(current_user)

    output = []
    for r in reminders:
        if r.status == "rescheduled":
            continue
        if bucket == "due_today" and not (r.status == "pending" and r.due_date == today):
            continue
        if bucket == "overdue" and not (r.status == "pending" and r.due_date < today):
            continue
        if bucket == "upcoming" and not (r.status == "pending" and r.due_date > today):
            continue
        if bucket == "sent" and r.status != "sent":
            continue

        cust = customers.get(r.customer_id)
        if not cust:
            continue
        output.append(
            {
                "id": r.id,
                "customer_name": "Guest" if hide_cust else cust.name,
                "customer_phone": "" if hide_cust else cust.phone,
                "service_name": r.service_name,
                "follow_up_service": r.follow_up_service,
                "reminder_days": r.reminder_days,
                "service_date": r.service_date.isoformat(),
                "due_date": r.due_date.isoformat(),
                "days_overdue": (today - r.due_date).days,
                "message_text": r.message_text,
                "whatsapp_url": "" if hide_cust else _whatsapp_link(cust.phone, r.message_text),
                "status": r.status,
                "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            }
        )
    return output


@app.post("/reminders/{reminder_id}/mark-sent")
def mark_reminder_sent(
    reminder_id: int,
    current_user: User = Depends(require_permission("can_send_reminders")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rem = db.query(ServiceReminder).filter(ServiceReminder.id == reminder_id, ServiceReminder.salon_id == current_user.salon_id).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    rem.status = "sent"
    rem.sent_at = datetime.utcnow()
    db.commit()
    return {"id": rem.id, "status": rem.status}


@app.post("/reminders/{reminder_id}/skip")
def skip_reminder(
    reminder_id: int,
    current_user: User = Depends(require_permission("can_send_reminders")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    rem = db.query(ServiceReminder).filter(ServiceReminder.id == reminder_id, ServiceReminder.salon_id == current_user.salon_id).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    rem.status = "skipped"
    db.commit()
    return {"id": rem.id, "status": rem.status}


@app.get("/offers")
def list_offers(current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    rows = db.query(OfferCampaign).filter(OfferCampaign.salon_id == current_user.salon_id).order_by(OfferCampaign.created_at.desc()).all()
    return [
        {
            "id": o.id,
            "title": o.title,
            "discount_label": o.discount_label,
            "message_text": o.message_text,
            "target_audience": o.target_audience,
            "total_targets": o.total_targets,
            "sent_count": o.sent_count,
            "created_at": o.created_at.isoformat(),
        }
        for o in rows
    ]


@app.post("/offers", status_code=status.HTTP_201_CREATED)
def create_offer(payload: OfferCreate, current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> Dict[str, Any]:
    customers = db.query(Customer).filter(Customer.salon_id == current_user.salon_id, Customer.whatsapp_opt_in == True).all()  # noqa: E712
    cutoff = datetime.utcnow() - timedelta(days=30)
    targets = []
    for c in customers:
        if payload.target_audience == "inactive_30d" and c.last_visit_at and c.last_visit_at > cutoff:
            continue
        personalized = payload.message_text.replace("{customer_name}", c.name)
        targets.append(
            {
                "customer_id": c.id,
                "customer_name": c.name,
                "customer_phone": c.phone,
                "message_text": personalized,
                "whatsapp_url": _whatsapp_link(c.phone, personalized),
            }
        )
    campaign = OfferCampaign(
        salon_id=current_user.salon_id,
        title=payload.title,
        discount_label=payload.discount_label,
        message_text=payload.message_text,
        target_audience=payload.target_audience,
        total_targets=len(targets),
        sent_count=0,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return {"id": campaign.id, "title": campaign.title, "total_targets": len(targets), "targets": targets}


@app.post("/offers/{offer_id}/increment-sent")
def increment_offer_sent(offer_id: int, current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> Dict[str, int]:
    campaign = db.query(OfferCampaign).filter(OfferCampaign.id == offer_id, OfferCampaign.salon_id == current_user.salon_id).first()
    if not campaign:
        raise HTTPException(status_code=404, detail="Offer not found")
    campaign.sent_count = min(campaign.total_targets, campaign.sent_count + 1)
    db.commit()
    return {"sent_count": campaign.sent_count}


# ---------------- TECHNICIAN / STAFF MANAGEMENT (OWNER ONLY) ---------------- #

@app.get("/staff")
def list_staff(current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> List[UserSummary]:
    rows = db.query(User).filter(User.salon_id == current_user.salon_id, User.role != "owner").order_by(User.name).all()
    return [_user_summary(u) for u in rows]


@app.post("/staff", status_code=status.HTTP_201_CREATED)
def create_staff(payload: StaffCreate, current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> UserSummary:
    uname = payload.username.strip().lower()
    if db.query(User).filter(User.username == uname).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    perms = {**DEFAULT_TECHNICIAN_PERMISSIONS, **(payload.permissions or {})}
    emp = User(
        salon_id=current_user.salon_id,
        name=payload.name.strip(),
        username=uname,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role="technician",
        designation=payload.designation.strip(),
        is_active=True,
        permissions=perms,
    )
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return _user_summary(emp)


@app.patch("/staff/{staff_id}")
def update_staff(
    staff_id: int,
    payload: StaffUpdate,
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> UserSummary:
    emp = db.query(User).filter(User.id == staff_id, User.salon_id == current_user.salon_id, User.role != "owner").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Technician not found")
    data = payload.model_dump(exclude_unset=True)
    if "permissions" in data and data["permissions"] is not None:
        emp.permissions = {**(emp.permissions or DEFAULT_TECHNICIAN_PERMISSIONS), **data.pop("permissions")}
    for field, value in data.items():
        setattr(emp, field, value)
    db.commit()
    db.refresh(emp)
    return _user_summary(emp)


# ---------------- OWNER DASHBOARD & DETAILED REPORTS ---------------- #

@app.get("/reports/dashboard")
def owner_dashboard(current_user: User = Depends(require_owner), db: Session = Depends(get_db)) -> Dict[str, Any]:
    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    bills_today = db.query(Bill).filter(Bill.salon_id == current_user.salon_id, Bill.created_at >= today_start).all()
    paid_bills = [b for b in bills_today if b.payment_status == "paid"]

    return {
        "today_revenue": round(sum(b.cash_paid + b.upi_paid for b in bills_today), 2),
        "today_cash": round(sum(b.cash_paid for b in bills_today), 2),
        "today_upi": round(sum(b.upi_paid for b in bills_today), 2),
        "today_bills_count": len(paid_bills),
        "active_visits_count": db.query(Bill).filter(Bill.salon_id == current_user.salon_id, Bill.visit_status != "completed").count(),
        "pre_bookings_count": db.query(PreBooking).filter(PreBooking.salon_id == current_user.salon_id, PreBooking.status.in_(["pending", "confirmed"])).count(),
        "pending_stock_requests_count": db.query(StockRequisition).filter(StockRequisition.salon_id == current_user.salon_id, StockRequisition.status == "pending").count(),
        "due_reminders_count": db.query(ServiceReminder).filter(ServiceReminder.salon_id == current_user.salon_id, ServiceReminder.status == "pending", ServiceReminder.due_date <= today).count(),
        "low_stock_count": db.query(InventoryItem).filter(InventoryItem.salon_id == current_user.salon_id, InventoryItem.stock_qty <= InventoryItem.min_stock_alert).count(),
        "total_customers": db.query(Customer).filter(Customer.salon_id == current_user.salon_id).count(),
        "weekly_trend": [
            {
                "date": (today - timedelta(days=offset)).isoformat(),
                "label": (today - timedelta(days=offset)).strftime("%a"),
                "revenue": round(
                    sum(
                        b.cash_paid + b.upi_paid
                        for b in db.query(Bill)
                        .filter(
                            Bill.salon_id == current_user.salon_id,
                            Bill.created_at >= datetime.combine(today - timedelta(days=offset), datetime.min.time()),
                            Bill.created_at < datetime.combine(today - timedelta(days=offset) + timedelta(days=1), datetime.min.time()),
                        )
                        .all()
                    ),
                    2,
                ),
                "bills": db.query(Bill)
                .filter(
                    Bill.salon_id == current_user.salon_id,
                    Bill.created_at >= datetime.combine(today - timedelta(days=offset), datetime.min.time()),
                    Bill.created_at < datetime.combine(today - timedelta(days=offset) + timedelta(days=1), datetime.min.time()),
                )
                .count(),
            }
            for offset in range(6, -1, -1)
        ],
    }


@app.get("/reports/detailed")
def detailed_reports(
    period: str = Query("30d"),
    current_user: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    today = date.today()
    start_dt: Optional[datetime] = None
    if period == "today":
        start_dt = datetime.combine(today, datetime.min.time())
    elif period == "7d":
        start_dt = datetime.combine(today - timedelta(days=6), datetime.min.time())
    elif period == "30d":
        start_dt = datetime.combine(today - timedelta(days=29), datetime.min.time())

    q = db.query(Bill).filter(Bill.salon_id == current_user.salon_id, Bill.payment_status == "paid")
    if start_dt:
        q = q.filter(Bill.created_at >= start_dt)
    bills = q.all()

    total_rev = round(sum(b.total_amount for b in bills), 2)
    cash_total = round(sum(b.cash_paid for b in bills), 2)
    upi_total = round(sum(b.upi_paid for b in bills), 2)
    discount_total = round(sum(b.discount_amount for b in bills), 2)
    avg_bill = round(total_rev / len(bills), 2) if bills else 0.0

    services_map = {s.id: s for s in db.query(Service).filter(Service.salon_id == current_user.salon_id).all()}
    service_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"count": 0, "revenue": 0.0, "category": "General"})
    category_totals: Dict[str, float] = defaultdict(float)

    for b in bills:
        for item in b.items:
            if item.item_type == "service":
                srv = services_map.get(item.service_id)
                cat = srv.category if srv else "Other"
                service_stats[item.name]["count"] += item.quantity
                service_stats[item.name]["revenue"] += item.line_total
                service_stats[item.name]["category"] = cat
                category_totals[cat] += item.line_total
            else:
                category_totals["Retail Products"] += item.line_total

    top_services = sorted([{"name": k, **v} for k, v in service_stats.items()], key=lambda x: x["revenue"], reverse=True)
    users_map = {u.id: u for u in db.query(User).filter(User.salon_id == current_user.salon_id).all()}
    staff_stats: Dict[int, Dict[str, Any]] = defaultdict(lambda: {"bills": 0, "revenue": 0.0})
    for b in bills:
        uid = b.assigned_technician_id or b.created_by_user_id
        staff_stats[uid]["bills"] += 1
        staff_stats[uid]["revenue"] += b.total_amount

    staff_report = sorted(
        [
            {
                "user_id": uid,
                "name": users_map[uid].name if uid in users_map else "Technician",
                "role": users_map[uid].designation if uid in users_map else "",
                "bills_count": vals["bills"],
                "revenue": round(vals["revenue"], 2),
            }
            for uid, vals in staff_stats.items()
        ],
        key=lambda x: x["revenue"],
        reverse=True,
    )

    inv_items = db.query(InventoryItem).filter(InventoryItem.salon_id == current_user.salon_id).all()
    inventory_value = round(sum(i.stock_qty * i.purchase_price for i in inv_items), 2)
    low_stock_items = [{"name": i.name, "stock_qty": i.stock_qty, "unit": i.unit} for i in inv_items if i.stock_qty <= i.min_stock_alert]
    all_reminders = db.query(ServiceReminder).filter(ServiceReminder.salon_id == current_user.salon_id).all()

    return {
        "period": period,
        "total_revenue": total_rev,
        "bills_count": len(bills),
        "average_bill_value": avg_bill,
        "cash_total": cash_total,
        "upi_total": upi_total,
        "discount_total": discount_total,
        "category_breakdown": [{"category": k, "revenue": round(v, 2)} for k, v in sorted(category_totals.items(), key=lambda x: x[1], reverse=True)],
        "top_services": top_services[:12],
        "staff_performance": staff_report,
        "inventory_valuation": inventory_value,
        "low_stock_items": low_stock_items,
        "reminder_summary": {
            "total_scheduled": len(all_reminders),
            "pending_due": sum(1 for r in all_reminders if r.status == "pending" and r.due_date <= today),
            "sent": sum(1 for r in all_reminders if r.status == "sent"),
            "rescheduled_revisits": sum(1 for r in all_reminders if r.status == "rescheduled"),
        },
    }
