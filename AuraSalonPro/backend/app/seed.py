from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session

from .auth import DEFAULT_TECHNICIAN_PERMISSIONS, OWNER_PERMISSIONS, hash_password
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


def seed_initial_data(db: Session) -> None:
    """Populate realistic salon operations data including active visits, pre-bookings, and stock ledger."""
    if db.query(Salon).first():
        return

    salon = Salon(
        name="Aura Luxe Salon & Spa",
        tagline="Glow, Glam & Relax • Premium Beauty Studio",
        owner_name="Vikram Mehta",
        phone="9876543210",
        upi_id="auraluxesalon@okicici",
        address="Shop 14, Sapphire Arcade, MG Road, Pune",
        gst_number="27AABCA1234F1Z5",
        whatsapp_mode="semi_auto",
    )
    db.add(salon)
    db.flush()

    owner = User(
        salon_id=salon.id,
        name="Vikram Mehta (Owner)",
        username="owner",
        phone="9876543210",
        password_hash=hash_password("owner123"),
        role="owner",
        designation="Salon Owner",
        is_active=True,
        permissions=OWNER_PERMISSIONS,
    )
    tech1 = User(
        salon_id=salon.id,
        name="Priya Sharma",
        username="priya",
        phone="9811122233",
        password_hash=hash_password("emp123"),
        role="technician",
        designation="Senior Hair & Skin Technician",
        is_active=True,
        permissions={
            **DEFAULT_TECHNICIAN_PERMISSIONS,
            "hide_customer_details": True,
            "can_create_visit": True,
            "can_collect_payment": True,
        },
    )
    tech2 = User(
        salon_id=salon.id,
        name="Rahul Verma",
        username="rahul",
        phone="9822233344",
        password_hash=hash_password("emp123"),
        role="technician",
        designation="Spa & Hair Technician",
        is_active=True,
        permissions={
            **DEFAULT_TECHNICIAN_PERMISSIONS,
            "hide_customer_details": True,
            "can_create_visit": False,
            "can_collect_payment": False,
        },
    )
    db.add_all([owner, tech1, tech2])
    db.flush()

    services_data = [
        ("Signature Haircut & Styling", "Hair", 600, 40, True, 30, "Signature Haircut & Styling"),
        ("Keratin Smooth Treatment", "Hair", 3500, 120, True, 60, "Keratin Touch-up & Hair Spa"),
        ("Global Hair Color (L'Oreal)", "Hair", 2800, 90, True, 45, "Root Touch-up & Gloss"),
        ("Balayage Highlights", "Hair", 4500, 150, True, 60, "Color Protect Spa"),
        ("Beard Trim & Hot Towel Shave", "Grooming", 350, 25, True, 15, "Beard Grooming & Charcoal Mask"),
        ("Royal Thai Aroma Spa", "Spa", 1800, 60, True, 20, "Royal Thai Aroma Spa"),
        ("Moroccan Oil Deep Hair Spa", "Spa", 1200, 45, True, 20, "Moroccan Oil Deep Hair Spa"),
        ("De-Stress Head & Shoulder Spa", "Spa", 900, 35, True, 20, "De-Stress Aroma Spa"),
        ("Swedish Full Body Spa", "Spa", 2400, 75, True, 20, "Swedish Full Body Spa"),
        ("Hydra Glow Medi-Facial", "Facial", 2200, 60, True, 25, "Hydra Glow Medi-Facial"),
        ("O3+ Bridal Radiance Facial", "Facial", 2600, 70, True, 30, "O3+ Radiance Maintenance"),
        ("Vitamin-C Brightening Cleanup", "Facial", 950, 40, True, 20, "Vitamin-C Brightening Cleanup"),
        ("De-Tan Pack (Face & Neck)", "Facial", 550, 25, True, 20, "De-Tan & Glow Cleanup"),
        ("Gel Nail Extensions", "Nails", 1600, 75, True, 21, "Gel Nail Refill & Polish"),
        ("Luxury Spa Pedicure", "Nails", 1100, 50, True, 25, "Luxury Spa Pedicure"),
        ("Classic French Manicure", "Nails", 750, 40, True, 20, "Classic French Manicure"),
        ("Party Makeup & Hairdo", "Makeup", 3200, 90, False, 0, ""),
        ("Bridal HD Makeup Package", "Makeup", 12000, 180, False, 0, ""),
        ("Eyebrow & Upper Lip Threading", "Grooming", 180, 15, True, 15, "Eyebrow Shaping"),
        ("Full Arms & Legs Rica Wax", "Grooming", 1400, 50, True, 28, "Rica Smooth Waxing"),
    ]

    services = []
    for name, cat, price, dur, rem_on, rem_days, follow_up in services_data:
        srv = Service(
            salon_id=salon.id,
            name=name,
            category=cat,
            price=float(price),
            duration_mins=dur,
            reminder_enabled=rem_on,
            reminder_days=rem_days,
            follow_up_service=follow_up,
        )
        services.append(srv)
    db.add_all(services)
    db.flush()

    now = datetime.now()
    inventory_data = [
        ("L'Oreal Mythic Oil Serum", "L'Oreal", "Hair Care", "bottles", 14, 5, 650, 1250, "L'Oreal Pro Pune", True),
        ("Moroccan Argan Hair Mask", "Moroccanoil", "Spa Care", "jars", 4, 5, 1100, 2100, "Beauty Hub Dist.", True),
        ("O3+ Bridal Facial Kit", "O3+", "Skin Care", "kits", 9, 4, 850, 0, "O3+ Official", False),
        ("Keratin Repair Shampoo 500ml", "Schwarzkopf", "Hair Care", "bottles", 18, 6, 480, 950, "Schwarzkopf West", True),
        ("Thai Lemongrass Spa Oil", "Kama", "Spa Care", "bottles", 3, 5, 720, 0, "Aroma India", False),
        ("Rica White Chocolate Wax", "Rica", "Grooming", "tins", 11, 4, 550, 0, "SalonMart Pune", False),
        ("UV Gel Top Coat", "OPI", "Nails", "bottles", 7, 3, 390, 850, "NailArt Supply", True),
        ("Vitamin-C Glow Serum", "Minimalist", "Skin Care", "bottles", 12, 4, 340, 699, "SkinCare Co.", True),
    ]
    inv_items = []
    for name, brand, cat, unit, qty, min_q, p_price, s_price, supplier, retail in inventory_data:
        item = InventoryItem(
            salon_id=salon.id,
            name=name,
            brand=brand,
            category=cat,
            unit=unit,
            stock_qty=float(qty),
            min_stock_alert=float(min_q),
            purchase_price=float(p_price),
            selling_price=float(s_price),
            supplier_name=supplier,
            last_restocked_at=now - timedelta(days=6),
            last_reconciled_at=now - timedelta(days=12),
            is_retail=retail,
        )
        inv_items.append(item)
    db.add_all(inv_items)
    db.flush()

    # Seed detailed inventory ledger (Stock In, Reissue, Reconcile)
    db.add_all(
        [
            InventoryLog(
                salon_id=salon.id,
                item_id=inv_items[4].id,
                item_name=inv_items[4].name,
                user_id=owner.id,
                actor_name=owner.name,
                action_type="stock_in",
                change_qty=10,
                balance_after=10,
                issued_to="Aroma India",
                reference_no="INV-8841",
                note="Monthly spa oil purchase",
                created_at=now - timedelta(days=12),
            ),
            InventoryLog(
                salon_id=salon.id,
                item_id=inv_items[4].id,
                item_name=inv_items[4].name,
                user_id=owner.id,
                actor_name=owner.name,
                action_type="reissue",
                change_qty=-4,
                balance_after=6,
                issued_to="Rahul Verma",
                reference_no="CABIN-2",
                note="Issued to Spa Cabin 2",
                created_at=now - timedelta(days=5),
            ),
            InventoryLog(
                salon_id=salon.id,
                item_id=inv_items[4].id,
                item_name=inv_items[4].name,
                user_id=owner.id,
                actor_name=owner.name,
                action_type="reconcile",
                change_qty=-3,
                balance_after=3,
                issued_to="Physical Audit",
                reference_no="AUDIT-01",
                note="Reconciled physical count: 3 bottles remaining",
                created_at=now - timedelta(days=1),
            ),
            InventoryLog(
                salon_id=salon.id,
                item_id=inv_items[1].id,
                item_name=inv_items[1].name,
                user_id=owner.id,
                actor_name=owner.name,
                action_type="reissue",
                change_qty=-2,
                balance_after=4,
                issued_to="Priya Sharma",
                reference_no="CHAIR-1",
                note="Reissued for keratin & spa treatments",
                created_at=now - timedelta(days=2),
            ),
        ]
    )

    # Seed daily stock requests raised by employees to alert Owner
    db.add_all(
        [
            StockRequisition(
                salon_id=salon.id,
                inventory_item_id=inv_items[4].id,
                item_name="Thai Lemongrass Spa Oil",
                requested_qty=6,
                unit="bottles",
                urgency="urgent",
                requested_by_id=tech2.id,
                requested_by_name=tech2.name,
                note="Only 3 bottles left in Spa Cabin, need for weekend rush!",
                status="pending",
                created_at=now - timedelta(hours=2),
            ),
            StockRequisition(
                salon_id=salon.id,
                inventory_item_id=inv_items[1].id,
                item_name="Moroccan Argan Hair Mask",
                requested_qty=4,
                unit="jars",
                urgency="normal",
                requested_by_id=tech1.id,
                requested_by_name=tech1.name,
                note="Running low for Hair Spa bookings",
                status="pending",
                created_at=now - timedelta(hours=4),
            ),
        ]
    )

    today = date.today()
    customers_data = [
        ("Ananya Deshmukh", "9890112233", "Female", 4, 11800, now - timedelta(days=20)),
        ("Rohan Kulkarni", "9890223344", "Male", 3, 5400, now - timedelta(days=20)),
        ("Sneha Joshi", "9890334455", "Female", 6, 18900, now - timedelta(days=22)),
        ("Karan Malhotra", "9890445566", "Male", 2, 3100, now - timedelta(days=2)),
        ("Meera Nair", "9890556677", "Female", 5, 14200, now - timedelta(days=5)),
        ("Pooja Patil", "9890667788", "Female", 2, 8000, now),
    ]
    customers = []
    for name, phone, gender, visits, spent, last_v in customers_data:
        c = Customer(
            salon_id=salon.id,
            name=name,
            phone=phone,
            gender=gender,
            total_visits=visits,
            total_spent=float(spent),
            last_visit_at=last_v,
        )
        customers.append(c)
    db.add_all(customers)
    db.flush()

    # Seed Owner-only WhatsApp Pre-Bookings
    db.add_all(
        [
            PreBooking(
                salon_id=salon.id,
                customer_name="Riya Kapoor",
                customer_phone="9870011223",
                scheduled_at="Today, 5:30 PM",
                service_ids=[services[5].id, services[9].id],
                service_names=[services[5].name, services[9].name],
                estimated_total=4000,
                advance_paid=1000,
                source="WhatsApp",
                status="confirmed",
                notes="Requested quiet aroma cabin via WhatsApp",
            ),
            PreBooking(
                salon_id=salon.id,
                customer_name="Siddharth Rao",
                customer_phone="9870044556",
                scheduled_at="Tomorrow, 11:00 AM",
                service_ids=[services[0].id, services[4].id],
                service_names=[services[0].name, services[4].name],
                estimated_total=950,
                advance_paid=0,
                source="WhatsApp",
                status="pending",
                notes="Messaged on WhatsApp for morning haircut",
            ),
        ]
    )

    def _create_visit(
        bill_no: str,
        token: str,
        cust: Customer,
        creator: User,
        tech: User,
        srv_indices: list,
        cash: float,
        upi: float,
        days_ago: int,
        visit_status: str = "completed",
        payment_timing: str = "after_service",
    ) -> Bill:
        bill_dt = now - timedelta(days=days_ago)
        subtotal = sum(services[i].price for i in srv_indices)
        paid_total = cash + upi
        p_status = "paid" if paid_total >= subtotal else ("partial" if paid_total > 0 else "pending")
        mode = "split" if (cash > 0 and upi > 0) else ("cash" if cash > 0 else ("upi" if upi > 0 else "pending"))
        b = Bill(
            salon_id=salon.id,
            bill_number=bill_no,
            token_label=token,
            customer_id=cust.id,
            created_by_user_id=creator.id,
            assigned_technician_id=tech.id,
            subtotal=subtotal,
            discount_amount=0.0,
            total_amount=subtotal,
            cash_paid=cash,
            upi_paid=upi,
            payment_mode=mode,
            payment_status=p_status,
            visit_status=visit_status,
            payment_timing=payment_timing,
            thank_you_sent=(visit_status == "completed"),
            created_at=bill_dt,
            completed_at=bill_dt if visit_status == "completed" else None,
        )
        db.add(b)
        db.flush()
        for idx in srv_indices:
            s = services[idx]
            db.add(
                BillItem(
                    bill_id=b.id,
                    item_type="service",
                    service_id=s.id,
                    name=s.name,
                    unit_price=s.price,
                    quantity=1,
                    line_total=s.price,
                )
            )
            if visit_status == "completed" and s.reminder_enabled and s.reminder_days > 0:
                due_d = (bill_dt + timedelta(days=s.reminder_days)).date()
                msg = (
                    f"Hi {cust.name}! It's been {s.reminder_days} days since your {s.name} at {salon.name}. "
                    f"Ready for your next {s.follow_up_service or s.name}? Reply here to book your VIP slot!"
                )
                db.add(
                    ServiceReminder(
                        salon_id=salon.id,
                        customer_id=cust.id,
                        bill_id=b.id,
                        service_id=s.id,
                        service_name=s.name,
                        follow_up_service=s.follow_up_service or s.name,
                        reminder_days=s.reminder_days,
                        service_date=bill_dt.date(),
                        due_date=due_d,
                        message_text=msg,
                        status="pending" if due_d >= today - timedelta(days=5) else "sent",
                    )
                )
        return b

    _create_visit("SAL-1001", "Token #01", customers[0], tech1, tech2, [5], 0, 1800, 20)
    _create_visit("SAL-1002", "Token #02", customers[1], tech2, tech2, [6], 1200, 0, 20)
    _create_visit("SAL-1003", "Token #03", customers[2], tech1, tech1, [8, 11], 1000, 2350, 22)
    _create_visit("SAL-1004", "Token #04", customers[3], tech2, tech2, [0, 4], 950, 0, 2)
    _create_visit("SAL-1005", "Token #05", customers[4], tech1, tech1, [1, 13], 2100, 3000, 1)
    # Active Visit 1: Pay-Before-Service (Paid ₹8,000 upfront, currently in service!)
    _create_visit(
        "SAL-1006",
        "Token #06",
        customers[5],
        owner,
        tech1,
        [0, 2, 5, 9, 14, 18],
        3000,
        4730,
        0,
        visit_status="in_service",
        payment_timing="before_service",
    )
    # Active Visit 2: Service-First, Pay-After (Technician working, unpaid)
    _create_visit(
        "SAL-1007",
        "Token #07",
        customers[3],
        owner,
        tech2,
        [5, 4],
        0,
        0,
        0,
        visit_status="in_service",
        payment_timing="after_service",
    )

    db.add(
        OfferCampaign(
            salon_id=salon.id,
            title="Weekend Spa & Glow Bonanza",
            discount_label="20% OFF",
            message_text="Hi {customer_name}! Treat yourself this week at Aura Luxe Salon & Spa — get 20% OFF on all Aroma Spa & Hydra Facials till Sunday! Reply YES to reserve.",
            target_audience="all",
            total_targets=6,
            sent_count=4,
        )
    )
    db.commit()
