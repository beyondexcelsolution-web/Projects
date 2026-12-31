from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


# ----------------- AUTH & USERS -----------------
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(150), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='OPERATOR')  # ADMIN, OPERATOR
    permissions_json = db.Column(db.Text, default='[]')  # Module-level operator permissions
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- CUSTOMERS & GROUPS -----------------
class CustomerGroup(db.Model):
    __tablename__ = 'customer_groups'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    discount_percentage = db.Column(db.Float, default=0.0)
    flex_rate_modifier = db.Column(db.Float, default=0.0)
    description = db.Column(db.String(255), default='')

    customers = db.relationship('Customer', backref='group', lazy=True)


class Customer(db.Model):
    __tablename__ = 'customers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    company_name = db.Column(db.String(150), default='')
    client_type = db.Column(db.String(40), default='Customer')
    phone = db.Column(db.String(20), nullable=False, index=True)
    email = db.Column(db.String(120), default='')
    gstin = db.Column(db.String(30), default='')
    pan = db.Column(db.String(20), default='')
    state = db.Column(db.String(80), default='Maharashtra')
    state_code = db.Column(db.String(10), default='27')
    address = db.Column(db.Text, default='')
    group_id = db.Column(db.Integer, db.ForeignKey('customer_groups.id'), nullable=True)

    custom_flex_rate = db.Column(db.Float, nullable=True)
    credit_limit = db.Column(db.Float, default=0.0)

    # Cash / Non-GST Book opening balance
    opening_balance = db.Column(db.Float, default=0.0)
    opening_balance_type = db.Column(db.String(20), default='COLLECT')  # COLLECT (Due) or PAY (Advance)
    opening_advance_used = db.Column(db.Float, default=0.0)

    # Optional GST Book opening balance
    opening_gst = db.Column(db.Float, default=0.0)
    opening_gst_type = db.Column(db.String(20), default='COLLECT')  # COLLECT or PAY
    opening_gst_advance_used = db.Column(db.Float, default=0.0)

    legacy_ledger_balance_shown = db.Column(db.Float, nullable=True)
    notes = db.Column(db.String(255), default='')
    dob = db.Column(db.Date, nullable=True)
    current_balance = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    orders = db.relationship('Order', backref='customer', lazy=True)
    media_rates = db.relationship('CustomerMediaRate', backref='customer', cascade='all, delete-orphan', lazy=True)
    customer_payments = db.relationship('CustomerPayment', backref='customer', lazy=True)


class CustomerMediaRate(db.Model):
    __tablename__ = 'customer_media_rates'
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    media_name = db.Column(db.String(150), nullable=False)
    custom_rate = db.Column(db.Float, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- DESIGNERS & SHARED MEDIA MASTERS -----------------
class Designer(db.Model):
    __tablename__ = 'designers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), default='')
    is_active = db.Column(db.Boolean, default=True)


class MediaMaster(db.Model):
    """Shared Media & Rate Master across both Cash / Non-GST and GST books."""
    __tablename__ = 'media_masters'
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False)  # flex, digital, offset, other
    name = db.Column(db.String(150), nullable=False)
    unit = db.Column(db.String(30), default='Sq.Ft.')
    default_rate = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=18.0)
    hsn_sac = db.Column(db.String(30), default='4911')
    is_active = db.Column(db.Boolean, default=True)


class MediaRecipeItem(db.Model):
    """Multi-material recipe (BOM) per MediaMaster product: e.g. Eco Vinyl Roll + 5mm Foam Sheet + Gloss Lamination."""
    __tablename__ = 'media_recipe_items'
    id = db.Column(db.Integer, primary_key=True)
    media_id = db.Column(db.Integer, db.ForeignKey('media_masters.id', ondelete='CASCADE'), nullable=False, index=True)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=True)
    role_label = db.Column(db.String(60), default='')
    basis = db.Column(db.String(20), default='per_sqft')  # 'per_sqft' or 'per_qty'
    qty_per_unit = db.Column(db.Float, default=1.0)
    waste_percent = db.Column(db.Float, default=0.0)
    print_charge = db.Column(db.Float, default=0.0)
    ink_cost_rate = db.Column(db.Float, default=0.0)
    media_cost_override = db.Column(db.Float, nullable=True)
    alt_stock_ids = db.Column(db.Text, default='')
    sort_order = db.Column(db.Integer, default=0)

    media = db.relationship(
        'MediaMaster',
        backref=db.backref(
            'recipe_items',
            cascade='all, delete-orphan',
            order_by='MediaRecipeItem.sort_order.asc(), MediaRecipeItem.id.asc()'
        ),
        lazy=True
    )
    stock_item = db.relationship('StockItem', lazy=True)


class DigitalSlabRate(db.Model):
    __tablename__ = 'digital_slab_rates'
    id = db.Column(db.Integer, primary_key=True)
    media_name = db.Column(db.String(100), nullable=False)
    min_qty = db.Column(db.Integer, nullable=False)
    max_qty = db.Column(db.Integer, nullable=False)
    rate_single_side = db.Column(db.Float, nullable=False)
    rate_both_side = db.Column(db.Float, nullable=False)


class OffsetBulkRate(db.Model):
    __tablename__ = 'offset_bulk_rates'
    id = db.Column(db.Integer, primary_key=True)
    item_name = db.Column(db.String(150), nullable=False)
    paper_gsm = db.Column(db.String(50), default='100 GSM')
    size = db.Column(db.String(50), default='A4')
    quantity = db.Column(db.Integer, nullable=False)
    total_price = db.Column(db.Float, nullable=False)


# ----------------- ORDERS / INVOICES -----------------
class Order(db.Model):
    __tablename__ = 'orders'
    id = db.Column(db.Integer, primary_key=True)
    job_number = db.Column(db.String(50), unique=True, nullable=False, index=True)  # Invoice No
    company_id = db.Column(db.String(10), default='CASH', index=True)  # CASH or GST
    document_type = db.Column(db.String(40), default='Non-GST Invoice')  # Non-GST Invoice or Tax Invoice
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    designer_id = db.Column(db.Integer, db.ForeignKey('designers.id'), nullable=True)
    job_name = db.Column(db.String(150), default='')

    order_date = db.Column(db.DateTime, default=datetime.utcnow)
    due_date = db.Column(db.DateTime, nullable=True)

    flex_total = db.Column(db.Float, default=0.0)
    digital_total = db.Column(db.Float, default=0.0)
    offset_total = db.Column(db.Float, default=0.0)
    other_total = db.Column(db.Float, default=0.0)

    subtotal = db.Column(db.Float, default=0.0)
    bill_design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    taxable_amount = db.Column(db.Float, default=0.0)

    gst_treatment = db.Column(db.String(20), default='Exclusive')  # Exclusive or Inclusive
    gst_kind = db.Column(db.String(20), default='CGST-SGST')       # CGST-SGST or IGST
    gst_percent = db.Column(db.Float, default=0.0)
    cgst = db.Column(db.Float, default=0.0)
    sgst = db.Column(db.Float, default=0.0)
    igst = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    round_off = db.Column(db.Float, default=0.0)
    grand_total = db.Column(db.Float, default=0.0)

    deposit_adjusted = db.Column(db.Float, default=0.0)
    direct_paid = db.Column(db.Float, default=0.0)
    allocated_paid = db.Column(db.Float, default=0.0)
    advance_paid = db.Column(db.Float, default=0.0)  # total paid (deposit_adjusted + direct_paid + allocated_paid)
    balance_amount = db.Column(db.Float, default=0.0)

    payment_mode = db.Column(db.String(50), default='Cash')
    bank_name = db.Column(db.String(100), default='')
    transaction_ref = db.Column(db.String(100), default='')

    payment_status = db.Column(db.String(30), default='UNPAID')  # UNPAID, PARTIALLY_PAID, PAID, CANCELLED
    job_status = db.Column(db.String(30), default='PENDING')     # PENDING, IN_DESIGN, IN_PRINTING, READY, DELIVERED, CANCELLED
    source_type = db.Column(db.String(30), default='ORDER')      # ORDER, WALKIN, QUOTATION, CREDIT_WORK, EXCEL_IMPORT

    # Walk-in Dual Name Support: proper customer details for Bill Print/PDF + grouped under common CA Walk-in Account
    is_walkin = db.Column(db.Boolean, default=False, index=True)
    walkin_customer_name = db.Column(db.String(150), default='')
    walkin_customer_phone = db.Column(db.String(30), default='')
    walkin_customer_address = db.Column(db.Text, default='')
    walkin_customer_gstin = db.Column(db.String(30), default='')

    # Costing snapshot for Operational P&L
    media_cost = db.Column(db.Float, default=0.0)
    media_gst_cost = db.Column(db.Float, default=0.0)
    gap_cost = db.Column(db.Float, default=0.0)
    ink_cost = db.Column(db.Float, default=0.0)
    printing_cost = db.Column(db.Float, default=0.0)
    total_cost = db.Column(db.Float, default=0.0)
    costing_complete = db.Column(db.Boolean, default=True)
    cess = db.Column(db.Float, default=0.0)
    state_of_supply = db.Column(db.String(80), default='')

    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    designer = db.relationship('Designer', backref='orders', lazy=True)
    flex_items = db.relationship('FlexOrderItem', backref='order', cascade='all, delete-orphan', lazy=True)
    digital_items = db.relationship('DigitalOrderItem', backref='order', cascade='all, delete-orphan', lazy=True)
    offset_items = db.relationship('OffsetOrderItem', backref='order', cascade='all, delete-orphan', lazy=True)
    other_items = db.relationship('OtherOrderItem', backref='order', cascade='all, delete-orphan', lazy=True)
    payments = db.relationship('PaymentReceipt', backref='order', cascade='all, delete-orphan', lazy=True)


class FlexOrderItem(db.Model):
    __tablename__ = 'flex_order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=True)
    media_name = db.Column(db.String(100), nullable=False)
    job_name = db.Column(db.String(150), default='')

    width = db.Column(db.Float, nullable=False)
    height = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(10), default='ft')

    quantity = db.Column(db.Integer, default=1)
    total_sqft = db.Column(db.Float, default=0.0)
    rate_per_sqft = db.Column(db.Float, default=0.0)
    base_amount = db.Column(db.Float, default=0.0)

    design_charges = db.Column(db.Float, default=0.0)
    rivet_charges = db.Column(db.Float, default=0.0)
    framing_charges = db.Column(db.Float, default=0.0)
    other_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='4911')

    total_amount = db.Column(db.Float, default=0.0)
    recipe_rolls_json = db.Column(db.Text, default='')
    stock_item = db.relationship('StockItem', lazy=True)


class DigitalOrderItem(db.Model):
    __tablename__ = 'digital_order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    media_name = db.Column(db.String(100), nullable=False)
    job_name = db.Column(db.String(150), default='')

    paper_size = db.Column(db.String(50), default='18x23')
    print_side = db.Column(db.String(20), default='single')
    color_type = db.Column(db.String(20), default='color')
    unit = db.Column(db.String(20), default='Sheet')

    quantity = db.Column(db.Integer, default=1)
    machine_impressions = db.Column(db.Integer, default=1)

    rate_per_unit = db.Column(db.Float, default=0.0)
    design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='4911')
    total_amount = db.Column(db.Float, default=0.0)


class OffsetOrderItem(db.Model):
    __tablename__ = 'offset_order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    item_name = db.Column(db.String(150), nullable=False)
    job_name = db.Column(db.String(150), default='')
    paper_gsm = db.Column(db.String(50), default='100 GSM')
    size = db.Column(db.String(50), default='A4')
    unit = db.Column(db.String(20), default='Set')

    quantity = db.Column(db.Integer, nullable=False)
    rate_per_unit = db.Column(db.Float, default=0.0)
    design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='4911')
    total_amount = db.Column(db.Float, default=0.0)


class OtherOrderItem(db.Model):
    __tablename__ = 'other_order_items'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=True)
    item_name = db.Column(db.String(150), nullable=False)
    job_name = db.Column(db.String(150), default='')
    specification = db.Column(db.String(150), default='')
    width = db.Column(db.Float, default=0.0)
    height = db.Column(db.Float, default=0.0)
    total_sqft = db.Column(db.Float, default=0.0)
    unit = db.Column(db.String(20), default='Nos')

    quantity = db.Column(db.Integer, default=1)
    rate_per_unit = db.Column(db.Float, default=0.0)
    design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='9983')
    total_amount = db.Column(db.Float, default=0.0)
    stock_item = db.relationship('StockItem', lazy=True)


# ----------------- PAYMENTS, ADVANCES & FIFO ALLOCATIONS -----------------
class PaymentReceipt(db.Model):
    __tablename__ = 'payment_receipts'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_mode = db.Column(db.String(50), default='Cash')
    bank_name = db.Column(db.String(100), default='')
    reference_no = db.Column(db.String(100), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.String(255), default='')


class CustomerPayment(db.Model):
    __tablename__ = 'customer_payments'
    id = db.Column(db.Integer, primary_key=True)
    receipt_no = db.Column(db.String(50), unique=True, nullable=False, index=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    payment_type = db.Column(db.String(30), default='PAYMENT')  # PAYMENT, DEPOSIT, CANCEL_REFUND
    amount = db.Column(db.Float, nullable=False)
    applied_amount = db.Column(db.Float, default=0.0)
    remaining_advance = db.Column(db.Float, default=0.0)
    payment_mode = db.Column(db.String(50), default='Cash')
    reference_no = db.Column(db.String(100), default='')
    notes = db.Column(db.String(255), default='')
    payment_date = db.Column(db.Date, default=date.today)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    allocations = db.relationship('PaymentAllocation', backref='payment', cascade='all, delete-orphan', lazy=True)


class PaymentAllocation(db.Model):
    __tablename__ = 'payment_allocations'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    payment_id = db.Column(db.Integer, db.ForeignKey('customer_payments.id'), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    allocation_target = db.Column(db.String(30), default='ORDER')  # OPENING_BALANCE, ORDER
    allocation_kind = db.Column(db.String(30), default='FIFO')     # FIFO, ORDER_ADJUST
    amount = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    order = db.relationship('Order', backref='allocations', lazy=True)


# ----------------- CREDIT WORK REGISTER -----------------
class CreditWorkEntry(db.Model):
    __tablename__ = 'credit_work_entries'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    work_date = db.Column(db.Date, default=date.today)
    category = db.Column(db.String(30), default='flex')  # flex, digital, offset, other
    media_name = db.Column(db.String(150), default='')
    description = db.Column(db.String(255), default='')
    size_text = db.Column(db.String(80), default='')
    width = db.Column(db.Float, default=0.0)
    height = db.Column(db.Float, default=0.0)
    unit = db.Column(db.String(15), default='ft')
    quantity = db.Column(db.Integer, default=1)
    total_sqft = db.Column(db.Float, default=0.0)
    rate = db.Column(db.Float, default=0.0)
    design_charge = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    amount = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='UNBILLED')  # UNBILLED, BILLED
    billed_order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=True)
    recipe_rolls_json = db.Column(db.Text, default='')
    is_walkin = db.Column(db.Boolean, default=False, index=True)
    walkin_customer_name = db.Column(db.String(150), default='')
    walkin_customer_phone = db.Column(db.String(30), default='')
    notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    customer = db.relationship('Customer', backref='credit_work_entries', lazy=True)
    billed_order = db.relationship('Order', backref='credit_work_entries', lazy=True)
    stock_item = db.relationship('StockItem', lazy=True)


# ----------------- QUOTATIONS / ESTIMATES -----------------
class Quotation(db.Model):
    __tablename__ = 'quotations'
    id = db.Column(db.Integer, primary_key=True)
    quote_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False)
    quote_date = db.Column(db.Date, default=date.today)
    valid_until = db.Column(db.Date, nullable=True)
    job_name = db.Column(db.String(150), default='')
    subtotal = db.Column(db.Float, default=0.0)
    design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    gst_percent = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    grand_total = db.Column(db.Float, default=0.0)
    status = db.Column(db.String(20), default='OPEN')  # OPEN, CONVERTED, CANCELLED
    converted_order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True)
    notes = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    customer = db.relationship('Customer', backref='quotations', lazy=True)
    items = db.relationship('QuotationItem', backref='quotation', cascade='all, delete-orphan', lazy=True)
    converted_order = db.relationship('Order', backref='source_quotation', lazy=True)


class QuotationItem(db.Model):
    __tablename__ = 'quotation_items'
    id = db.Column(db.Integer, primary_key=True)
    quotation_id = db.Column(db.Integer, db.ForeignKey('quotations.id'), nullable=False)
    category = db.Column(db.String(30), default='flex')
    media_name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.String(255), default='')
    width = db.Column(db.Float, default=0.0)
    height = db.Column(db.Float, default=0.0)
    unit = db.Column(db.String(15), default='ft')
    quantity = db.Column(db.Integer, default=1)
    total_sqft = db.Column(db.Float, default=0.0)
    rate = db.Column(db.Float, default=0.0)
    design_charges = db.Column(db.Float, default=0.0)
    discount = db.Column(db.Float, default=0.0)
    total_amount = db.Column(db.Float, default=0.0)


# ----------------- SUPPLIERS & PURCHASES -----------------
class Supplier(db.Model):
    __tablename__ = 'suppliers'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    company_name = db.Column(db.String(150), default='')
    phone = db.Column(db.String(20), default='')
    email = db.Column(db.String(120), default='')
    gstin = db.Column(db.String(30), default='')
    state = db.Column(db.String(80), default='Maharashtra')
    address = db.Column(db.Text, default='')
    opening_payable = db.Column(db.Float, default=0.0)       # Cash / Non-GST Book Opening Payable
    opening_gst_payable = db.Column(db.Float, default=0.0)   # GST Book Opening Payable
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    purchases = db.relationship('Purchase', backref='supplier', lazy=True)
    payments = db.relationship('SupplierPayment', backref='supplier', lazy=True)


class Purchase(db.Model):
    __tablename__ = 'purchases'
    id = db.Column(db.Integer, primary_key=True)
    purchase_no = db.Column(db.String(50), unique=True, nullable=False, index=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey('suppliers.id'), nullable=False)
    purchase_date = db.Column(db.Date, default=date.today)
    bill_ref = db.Column(db.String(100), default='')
    description = db.Column(db.String(255), default='')
    subtotal = db.Column(db.Float, default=0.0)
    gst_rate = db.Column(db.Float, default=0.0)
    cgst = db.Column(db.Float, default=0.0)
    sgst = db.Column(db.Float, default=0.0)
    igst = db.Column(db.Float, default=0.0)
    gst_amount = db.Column(db.Float, default=0.0)
    cess = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='')
    quantity = db.Column(db.Float, default=0.0)
    rate = db.Column(db.Float, default=0.0)
    state_of_supply = db.Column(db.String(80), default='')
    other_charges = db.Column(db.Float, default=0.0)
    grand_total = db.Column(db.Float, default=0.0)
    paid_amount = db.Column(db.Float, default=0.0)
    due_amount = db.Column(db.Float, default=0.0)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=True)
    stock_qty = db.Column(db.Float, default=0.0)
    notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SupplierPayment(db.Model):
    __tablename__ = 'supplier_payments'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey('suppliers.id'), nullable=False)
    purchase_id = db.Column(db.Integer, db.ForeignKey('purchases.id'), nullable=True)
    payment_date = db.Column(db.Date, default=date.today)
    amount = db.Column(db.Float, nullable=False)
    payment_mode = db.Column(db.String(50), default='Cash')
    reference_no = db.Column(db.String(100), default='')
    notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- STOCK & ROLL MANAGEMENT -----------------
class StockItem(db.Model):
    __tablename__ = 'stock_items'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    name = db.Column(db.String(150), nullable=False)
    stock_type = db.Column(db.String(30), default='Roll')  # Roll, Sheet, Piece, Liquid
    category = db.Column(db.String(80), default='Flex Roll')
    specification = db.Column(db.String(120), default='')
    unit = db.Column(db.String(30), default='sqft')
    thickness_mm = db.Column(db.Float, default=0.0)
    sheet_width_ft = db.Column(db.Float, default=0.0)
    sheet_length_ft = db.Column(db.Float, default=0.0)
    roll_width_m = db.Column(db.Float, default=0.0)
    roll_length_m = db.Column(db.Float, default=0.0)
    pack_size_ltr = db.Column(db.Float, default=1.0)
    opening_pack_qty = db.Column(db.Float, default=0.0)
    unit_price = db.Column(db.Float, default=0.0)
    opening_qty = db.Column(db.Float, default=0.0)
    purchase_rate = db.Column(db.Float, default=0.0)
    min_stock = db.Column(db.Float, default=100.0)
    roll_gap_inches = db.Column(db.Float, default=0.0)
    hsn_sac = db.Column(db.String(30), default='')
    gst_rate = db.Column(db.Float, default=18.0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    transactions = db.relationship('StockTransaction', backref='stock_item', cascade='all, delete-orphan', lazy=True)
    mappings = db.relationship('RollMediaMapping', backref='stock_item', cascade='all, delete-orphan', lazy=True)
    physical_rolls = db.relationship('PhysicalRoll', backref='stock_item', cascade='all, delete-orphan', lazy=True)


class PhysicalRoll(db.Model):
    __tablename__ = 'physical_rolls'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    roll_no = db.Column(db.String(80), index=True, nullable=False)
    received_date = db.Column(db.Date, default=date.today)
    supplier_name = db.Column(db.String(150), default='')
    dc_bill_no = db.Column(db.String(80), default='')
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=False)
    width_ft = db.Column(db.Float, default=0.0)
    original_length_m = db.Column(db.Float, default=0.0)
    remaining_length_m = db.Column(db.Float, default=0.0)
    qty_rolls = db.Column(db.Integer, default=1)
    area_sqft = db.Column(db.Float, default=0.0)
    rate_per_sqft = db.Column(db.Float, default=0.0)
    amount = db.Column(db.Float, default=0.0)
    notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class StockTransaction(db.Model):
    __tablename__ = 'stock_transactions'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=False)
    txn_type = db.Column(db.String(20), nullable=False)  # IN, OUT, ADJUST
    quantity = db.Column(db.Float, nullable=False)
    unit_cost = db.Column(db.Float, default=0.0)
    cost_amount = db.Column(db.Float, default=0.0)
    source = db.Column(db.String(40), default='MANUAL')  # MANUAL, PURCHASE, PURCHASE_ROLL_BILL, ORDER_AUTO, INVOICE_CONSUMPTION, WALKIN_RETAIL
    ref_id = db.Column(db.Integer, nullable=True)
    order_item_id = db.Column(db.Integer, nullable=True)
    ref_no = db.Column(db.String(80), default='')
    consumption_qty = db.Column(db.Float, nullable=True)
    consumption_unit = db.Column(db.String(30), default='')
    notes = db.Column(db.String(255), default='')
    txn_date = db.Column(db.Date, default=date.today)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class RollMediaMapping(db.Model):
    __tablename__ = 'roll_media_mappings'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    media_name = db.Column(db.String(150), nullable=False)
    stock_item_id = db.Column(db.Integer, db.ForeignKey('stock_items.id'), nullable=False)
    consumption_basis = db.Column(db.String(30), default='Sq.ft.')
    waste_percent = db.Column(db.Float, default=0.0)


# ----------------- BUSINESS EXPENSES -----------------
class ExpenseCategory(db.Model):
    __tablename__ = 'expense_categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)


class Expense(db.Model):
    __tablename__ = 'expenses'
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    expense_date = db.Column(db.Date, default=date.today)
    category = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), default='')
    amount = db.Column(db.Float, nullable=False)
    payment_mode = db.Column(db.String(50), default='Cash')
    reference_no = db.Column(db.String(100), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- HR: EMPLOYEES, ATTENDANCE & SALARIES -----------------
class Employee(db.Model):
    __tablename__ = 'employees'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    role = db.Column(db.String(100), default='Operator')
    phone = db.Column(db.String(20), default='')
    monthly_salary = db.Column(db.Float, default=0.0)
    is_active = db.Column(db.Boolean, default=True)
    joined_date = db.Column(db.Date, default=date.today)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    attendances = db.relationship('Attendance', backref='employee', cascade='all, delete-orphan', lazy=True)
    salaries = db.relationship('SalaryPayout', backref='employee', cascade='all, delete-orphan', lazy=True)
    advances = db.relationship('EmployeeAdvance', backref='employee', cascade='all, delete-orphan', lazy=True)


class Attendance(db.Model):
    __tablename__ = 'attendance'
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    att_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='PRESENT')  # PRESENT, HALF_DAY, ABSENT, LEAVE
    notes = db.Column(db.String(200), default='')
    __table_args__ = (db.UniqueConstraint('employee_id', 'att_date', name='uq_emp_att_date'),)


class SalaryPayout(db.Model):
    __tablename__ = 'salary_payouts'
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    month_year = db.Column(db.String(20), nullable=False)  # e.g. 2026-12
    present_days = db.Column(db.Integer, default=0)
    half_days = db.Column(db.Integer, default=0)
    absent_days = db.Column(db.Integer, default=0)
    base_salary = db.Column(db.Float, default=0.0)
    earned_salary = db.Column(db.Float, default=0.0)
    bonus = db.Column(db.Float, default=0.0)
    advance_adjusted = db.Column(db.Float, default=0.0)
    deduction = db.Column(db.Float, default=0.0)
    net_payable = db.Column(db.Float, default=0.0)
    payment_mode = db.Column(db.String(50), default='Cash')
    paid_date = db.Column(db.Date, default=date.today)
    notes = db.Column(db.String(255), default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class EmployeeAdvance(db.Model):
    """Tracks salary advances / uchal given to staff and FIFO recovery against salary payouts."""
    __tablename__ = 'employee_advances'
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey('employees.id'), nullable=False)
    advance_date = db.Column(db.Date, default=date.today, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    recovered_amount = db.Column(db.Float, default=0.0)
    payment_mode = db.Column(db.String(50), default='Cash')
    reference_no = db.Column(db.String(100), default='')
    notes = db.Column(db.String(255), default='')
    status = db.Column(db.String(20), default='PENDING')  # PENDING, PARTIAL, SETTLED
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- WHATSAPP TEMPLATES, AUDIT & IMPORT LOGS -----------------
class WhatsAppTemplate(db.Model):
    __tablename__ = 'whatsapp_templates'
    id = db.Column(db.Integer, primary_key=True)
    template_key = db.Column(db.String(50), unique=True, nullable=False)  # INVOICE, PAYMENT_RECEIPT, ADVANCE_DEPOSIT, PAYMENT_REMINDER, CREDIT_WORK
    title = db.Column(db.String(100), nullable=False)
    body = db.Column(db.Text, nullable=False)


class AuditLog(db.Model):
    __tablename__ = 'audit_log'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), default='admin')
    action = db.Column(db.String(80), nullable=False)
    entity_type = db.Column(db.String(50), default='')
    entity_id = db.Column(db.String(50), default='')
    details = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class DeletedRecord(db.Model):
    """Recycle-bin / Trash Log storing full JSON snapshots of deleted rows for 1-click recovery."""
    __tablename__ = 'deleted_records'
    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(50), nullable=False, index=True)
    original_id = db.Column(db.Integer, nullable=True)
    company_id = db.Column(db.String(10), default='CASH', index=True)
    title = db.Column(db.String(200), nullable=False)
    summary_info = db.Column(db.String(300), default='')
    amount = db.Column(db.Float, default=0.0)
    payload_json = db.Column(db.Text, nullable=False)
    deleted_by = db.Column(db.String(80), default='admin')
    deleted_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    restored_at = db.Column(db.DateTime, nullable=True)
    restored_by = db.Column(db.String(80), default='')
    restored_new_id = db.Column(db.Integer, nullable=True)


class ImportLog(db.Model):
    __tablename__ = 'import_log'
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    import_type = db.Column(db.String(50), default='EXCEL')
    rows_imported = db.Column(db.Integer, default=0)
    rows_skipped = db.Column(db.Integer, default=0)
    warnings_json = db.Column(db.Text, default='[]')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# ----------------- MACHINE COUNTER & COMPANY PROFILE -----------------
class MachineCounterLog(db.Model):
    __tablename__ = 'machine_counter_logs'
    id = db.Column(db.Integer, primary_key=True)
    machine_name = db.Column(db.String(100), nullable=False)
    log_date = db.Column(db.Date, default=datetime.utcnow)
    start_reading = db.Column(db.Integer, nullable=False)
    end_reading = db.Column(db.Integer, nullable=False)
    actual_run = db.Column(db.Integer, default=0)
    billed_impressions = db.Column(db.Integer, default=0)
    wastage_impressions = db.Column(db.Integer, default=0)
    notes = db.Column(db.String(255), default='')


class CompanyProfile(db.Model):
    __tablename__ = 'company_profile'
    id = db.Column(db.Integer, primary_key=True)
    # Cash / Non-GST Book Profile
    company_name = db.Column(db.String(150), default='Vrishali Digital')
    tagline = db.Column(db.String(255), default='Cash / Non-GST Book · Smart Printing ERP')
    phone = db.Column(db.String(50), default='+91 00000 00000')
    email = db.Column(db.String(100), default='contact@demoprinter.example')
    address = db.Column(db.Text, default='Plot No. 000, Industrial Phase-0, Demo City - 000000')
    state = db.Column(db.String(80), default='Maharashtra')
    gstin = db.Column(db.String(50), default='27XXXXX0000X1Z0')
    upi_id = db.Column(db.String(100), default='demoprinter@upi')
    bank_details = db.Column(db.Text, default='')
    terms = db.Column(db.Text, default='1. 50% Advance with order confirmation.\n2. Design proof approval is customer responsibility.\n3. Goods delivery subject to full balance clearance.')
    invoice_prefix = db.Column(db.String(20), default='VD-C')
    printing_cost_per_sqft = db.Column(db.Float, default=0.0)
    ink_cost_per_sqft = db.Column(db.Float, default=0.0)

    # Optional GST Book Profile & Controls
    active_company = db.Column(db.String(10), default='CASH')  # Default book, client switches freely
    default_gst_rate = db.Column(db.Float, default=18.0)
    gst_company_name = db.Column(db.String(150), default='Vrishali Digital (GST)')
    gst_phone = db.Column(db.String(50), default='')
    gst_address = db.Column(db.Text, default='')
    gst_state = db.Column(db.String(80), default='Maharashtra')
    gst_invoice_prefix = db.Column(db.String(20), default='VD-G')
    gst_bank_details = db.Column(db.Text, default='')
    gst_printing_cost_per_sqft = db.Column(db.Float, default=0.0)

    # Quotation, Non-GST Bill & System Settings
    walkin_ca_name = db.Column(db.String(150), default='Walk-in Customer')
    non_gst_heading = db.Column(db.String(150), default='ESTIMATE')
    quote_heading = db.Column(db.String(150), default='QUOTATION / BUDGET ESTIMATE')
    quote_validity_days = db.Column(db.Integer, default=15)
    quote_footer = db.Column(db.String(255), default='Thank you for your enquiry.')
    show_brand_banner = db.Column(db.Boolean, default=True)
    require_login = db.Column(db.Boolean, default=False)
    external_backup_path = db.Column(db.String(255), default='')
    github_repo = db.Column(db.String(200), default='beyondexcelsolution-web/Projects')
    demo_data_cleared = db.Column(db.Boolean, default=False)


class ProductPriceItem(db.Model):
    """Operator quick-reference Product Price List (Visiting Cards, Pamphlets, Fixed Banners, etc.)."""
    __tablename__ = 'product_price_items'
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(60), default='Other')
    product_name = db.Column(db.String(150), nullable=False)
    size_or_spec = db.Column(db.String(120), default='')
    quantity_label = db.Column(db.String(80), default='1')
    price = db.Column(db.Float, default=0.0)
    notes = db.Column(db.String(255), default='')
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

