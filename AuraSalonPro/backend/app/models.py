from datetime import datetime, date
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    JSON,
)
from sqlalchemy.orm import relationship
from .database import Base


class Salon(Base):
    """Multi-tenant salon entity storing salon profile, UPI config, and WhatsApp mode."""
    __tablename__ = "salons"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    tagline = Column(String(200), default="Luxury Hair, Skin & Spa Studio")
    owner_name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False)
    upi_id = Column(String(100), nullable=False)
    address = Column(String(255), default="")
    gst_number = Column(String(50), default="")
    whatsapp_mode = Column(String(30), default="semi_auto")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class User(Base):
    """Owner or Technician/Staff account with Owner-managed granular permissions."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    username = Column(String(60), unique=True, nullable=False, index=True)
    phone = Column(String(20), default="")
    password_hash = Column(String(256), nullable=False)
    role = Column(String(20), nullable=False, default="technician")  # owner | technician
    designation = Column(String(60), default="Technician")
    is_active = Column(Boolean, default=True)
    permissions = Column(JSON, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow)


class Customer(Base):
    """Customer record. Never exposed (neither name nor mobile) to privacy-locked technicians."""
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False, index=True)
    gender = Column(String(20), default="Other")
    notes = Column(String(255), default="")
    whatsapp_opt_in = Column(Boolean, default=True)
    total_visits = Column(Integer, default=0)
    total_spent = Column(Float, default=0.0)
    last_visit_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Service(Base):
    """Salon service catalog with pricing and customizable auto-reminder intervals."""
    __tablename__ = "services"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    category = Column(String(60), nullable=False)
    price = Column(Float, nullable=False)
    duration_mins = Column(Integer, default=30)
    reminder_enabled = Column(Boolean, default=False)
    reminder_days = Column(Integer, default=20)
    follow_up_service = Column(String(120), default="")
    reminder_template = Column(
        Text,
        default="Hi {customer_name}! It's been {days} days since your {service_name} at {salon_name}. Ready for a fresh {follow_up_service}? Reply to book your VIP slot!",
    )
    is_active = Column(Boolean, default=True)


class PreBooking(Base):
    """WhatsApp pre-booking visible strictly to Owner/Admin until checked in."""
    __tablename__ = "pre_bookings"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    customer_name = Column(String(100), nullable=False)
    customer_phone = Column(String(20), nullable=False)
    scheduled_at = Column(String(60), nullable=False)  # e.g. Today 5:30 PM
    service_ids = Column(JSON, default=list)
    service_names = Column(JSON, default=list)
    estimated_total = Column(Float, default=0.0)
    advance_paid = Column(Float, default=0.0)
    source = Column(String(40), default="WhatsApp")
    status = Column(String(30), default="pending")  # pending | confirmed | checked_in | cancelled
    notes = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow)


class InventoryItem(Base):
    """Salon stock item with batch/supplier metadata for reconciliation."""
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    brand = Column(String(80), default="")
    category = Column(String(60), default="Hair Care")
    unit = Column(String(30), default="pcs")
    stock_qty = Column(Float, default=0.0)
    min_stock_alert = Column(Float, default=5.0)
    purchase_price = Column(Float, default=0.0)
    selling_price = Column(Float, default=0.0)
    supplier_name = Column(String(100), default="Direct Distributor")
    last_restocked_at = Column(DateTime, nullable=True)
    last_reconciled_at = Column(DateTime, nullable=True)
    is_retail = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class InventoryLog(Base):
    """Detailed stock ledger: Stock In (purchased), Reissue (issued to staff), Retail Sale, Reconciliation."""
    __tablename__ = "inventory_logs"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    item_id = Column(Integer, ForeignKey("inventory_items.id"), nullable=False)
    item_name = Column(String(120), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    actor_name = Column(String(100), default="Owner")
    action_type = Column(String(40), nullable=False)  # stock_in | reissue | retail_sale | reconcile
    change_qty = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    issued_to = Column(String(100), default="")  # Technician name if reissue, Supplier if stock_in
    reference_no = Column(String(80), default="")  # Invoice/batch or reconciliation variance
    note = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class StockRequisition(Base):
    """Daily inventory issue/request raised by employees to alert Owner."""
    __tablename__ = "stock_requisitions"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"), nullable=True)
    item_name = Column(String(120), nullable=False)
    requested_qty = Column(Float, default=1.0)
    unit = Column(String(30), default="pcs")
    urgency = Column(String(20), default="normal")  # urgent | normal
    requested_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    requested_by_name = Column(String(100), nullable=False)
    note = Column(String(255), default="")
    status = Column(String(20), default="pending", index=True)  # pending | approved_restocked | ordered | rejected
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class Bill(Base):
    """Complete Salon Visit & Payment Lifecycle: supports Pay-Before-Service OR Pay-After-Service."""
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    bill_number = Column(String(40), unique=True, nullable=False, index=True)
    token_label = Column(String(40), nullable=False, default="Token #01")
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_technician_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    subtotal = Column(Float, nullable=False)
    discount_amount = Column(Float, default=0.0)
    total_amount = Column(Float, nullable=False)
    cash_paid = Column(Float, default=0.0)
    upi_paid = Column(Float, default=0.0)
    payment_mode = Column(String(20), nullable=False, default="pending")  # pending | cash | upi | split
    payment_status = Column(String(20), default="pending")  # pending | partial | paid
    visit_status = Column(String(30), default="checked_in")  # checked_in | in_service | service_done | completed
    payment_timing = Column(String(30), default="after_service")  # before_service | after_service
    thank_you_sent = Column(Boolean, default=False)
    notes = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    completed_at = Column(DateTime, nullable=True)

    items = relationship("BillItem", back_populates="bill", cascade="all, delete-orphan")


class BillItem(Base):
    """Line item for services or retail inventory included in a visit/bill."""
    __tablename__ = "bill_items"

    id = Column(Integer, primary_key=True, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id"), nullable=False, index=True)
    item_type = Column(String(20), default="service")  # service | product
    service_id = Column(Integer, ForeignKey("services.id"), nullable=True)
    inventory_item_id = Column(Integer, ForeignKey("inventory_items.id"), nullable=True)
    name = Column(String(120), nullable=False)
    unit_price = Column(Float, nullable=False)
    quantity = Column(Integer, default=1)
    line_total = Column(Float, nullable=False)

    bill = relationship("Bill", back_populates="items")


class ServiceReminder(Base):
    """Scheduled follow-up reminder generated automatically on visit completion."""
    __tablename__ = "service_reminders"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id"), nullable=False)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False)
    service_name = Column(String(120), nullable=False)
    follow_up_service = Column(String(120), default="")
    reminder_days = Column(Integer, nullable=False)
    service_date = Column(Date, nullable=False)
    due_date = Column(Date, nullable=False, index=True)
    message_text = Column(Text, nullable=False)
    status = Column(String(20), default="pending", index=True)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class OfferCampaign(Base):
    """Promotional offer campaign supporting semi-auto WhatsApp queue."""
    __tablename__ = "offer_campaigns"

    id = Column(Integer, primary_key=True, index=True)
    salon_id = Column(Integer, ForeignKey("salons.id"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    discount_label = Column(String(60), default="20% OFF")
    message_text = Column(Text, nullable=False)
    target_audience = Column(String(40), default="all")
    total_targets = Column(Integer, default=0)
    sent_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
