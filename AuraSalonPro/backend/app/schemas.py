from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserSummary(BaseModel):
    id: int
    salon_id: int
    name: str
    username: str
    phone: str
    role: str
    designation: str
    is_active: bool
    permissions: Dict[str, bool]


class SalonConfigOut(BaseModel):
    id: int
    name: str
    tagline: str
    owner_name: str
    phone: str
    upi_id: str
    address: str
    gst_number: str
    whatsapp_mode: str


class SalonConfigUpdate(BaseModel):
    name: Optional[str] = None
    tagline: Optional[str] = None
    owner_name: Optional[str] = None
    phone: Optional[str] = None
    upi_id: Optional[str] = None
    address: Optional[str] = None
    gst_number: Optional[str] = None
    whatsapp_mode: Optional[str] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary
    salon: SalonConfigOut


class StaffCreate(BaseModel):
    name: str
    username: str
    password: str = Field(min_length=4)
    phone: str = ""
    designation: str = "Technician"
    permissions: Optional[Dict[str, bool]] = None


class StaffUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    designation: Optional[str] = None
    is_active: Optional[bool] = None
    permissions: Optional[Dict[str, bool]] = None


class ServiceCreate(BaseModel):
    name: str
    category: str
    price: float = Field(gt=0)
    duration_mins: int = 30
    reminder_enabled: bool = False
    reminder_days: int = 20
    follow_up_service: str = ""
    reminder_template: Optional[str] = None


class ServiceUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = Field(default=None, gt=0)
    duration_mins: Optional[int] = None
    reminder_enabled: Optional[bool] = None
    reminder_days: Optional[int] = None
    follow_up_service: Optional[str] = None
    reminder_template: Optional[str] = None
    is_active: Optional[bool] = None


class PreBookingCreate(BaseModel):
    customer_name: str
    customer_phone: str
    scheduled_at: str
    service_ids: List[int] = Field(default_factory=list)
    advance_paid: float = 0.0
    notes: str = ""


class PreBookingCheckIn(BaseModel):
    assigned_technician_id: Optional[int] = None
    payment_timing: str = "after_service"


class InventoryCreate(BaseModel):
    name: str
    brand: str = ""
    category: str = "Hair Care"
    unit: str = "pcs"
    stock_qty: float = 0.0
    min_stock_alert: float = 5.0
    purchase_price: float = 0.0
    selling_price: float = 0.0
    supplier_name: str = "Direct Distributor"
    is_retail: bool = True


class InventoryRestock(BaseModel):
    qty: float = Field(gt=0)
    supplier_name: str = ""
    reference_no: str = ""
    note: str = ""


class InventoryReissue(BaseModel):
    qty: float = Field(gt=0)
    issued_to: str
    note: str = ""


class InventoryReconcile(BaseModel):
    physical_qty: float = Field(ge=0)
    note: str = "Monthly stock audit"


class StockRequisitionCreate(BaseModel):
    inventory_item_id: Optional[int] = None
    item_name: str
    requested_qty: float = Field(gt=0)
    unit: str = "pcs"
    urgency: str = "normal"  # urgent | normal
    note: str = ""


class StockRequisitionResolve(BaseModel):
    action: str  # approve_restock | mark_ordered | reject
    restock_qty: Optional[float] = None
    supplier_name: str = ""


class BillLineInput(BaseModel):
    item_type: str = "service"
    service_id: Optional[int] = None
    inventory_item_id: Optional[int] = None
    quantity: int = Field(default=1, ge=1)


class BillCreate(BaseModel):
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    assigned_technician_id: Optional[int] = None
    items: List[BillLineInput]
    discount_amount: float = Field(default=0.0, ge=0)
    payment_timing: str = "after_service"  # before_service | after_service
    pay_now: bool = True
    cash_paid: float = Field(default=0.0, ge=0)
    upi_paid: float = Field(default=0.0, ge=0)
    payment_mode: str = "pending"  # pending | cash | upi | split
    notes: str = ""


class BillPaymentInput(BaseModel):
    payment_mode: str  # cash | upi | split
    cash_paid: float = Field(default=0.0, ge=0)
    discount_amount: Optional[float] = None


class VisitStatusUpdate(BaseModel):
    visit_status: str  # checked_in | in_service | service_done | completed


class OfferCreate(BaseModel):
    title: str
    discount_label: str = "20% OFF"
    message_text: str
    target_audience: str = "all"
