from sqlalchemy import event, text
from werkzeug.security import generate_password_hash
from models import (
    db, User, CustomerGroup, Customer, Designer, MediaMaster, MediaRecipeItem,
    DigitalSlabRate, OffsetBulkRate, CompanyProfile,
    ExpenseCategory, WhatsAppTemplate, StockItem, RollMediaMapping, EmployeeAdvance
)


def _enable_sqlite_pragmas(dbapi_connection, connection_record):
    try:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    except Exception:
        pass


def _safe_add_columns():
    """Safely add newly introduced columns to existing SQLite tables without data loss."""
    migrations = [
        ("users", "permissions_json", "TEXT DEFAULT '[]'"),
        ("customers", "client_type", "VARCHAR(40) DEFAULT 'Customer'"),
        ("customers", "pan", "VARCHAR(20) DEFAULT ''"),
        ("customers", "state", "VARCHAR(80) DEFAULT 'Maharashtra'"),
        ("customers", "state_code", "VARCHAR(10) DEFAULT '27'"),
        ("customers", "credit_limit", "FLOAT DEFAULT 0.0"),
        ("customers", "opening_balance_type", "VARCHAR(20) DEFAULT 'COLLECT'"),
        ("customers", "opening_advance_used", "FLOAT DEFAULT 0.0"),
        ("customers", "opening_gst", "FLOAT DEFAULT 0.0"),
        ("customers", "opening_gst_type", "VARCHAR(20) DEFAULT 'COLLECT'"),
        ("customers", "opening_gst_advance_used", "FLOAT DEFAULT 0.0"),
        ("customers", "legacy_ledger_balance_shown", "FLOAT"),
        ("customer_media_rates", "updated_at", "DATETIME"),
        ("customers", "notes", "VARCHAR(255) DEFAULT ''"),
        ("media_masters", "gst_rate", "FLOAT DEFAULT 18.0"),
        ("media_masters", "hsn_sac", "VARCHAR(30) DEFAULT '4911'"),
        ("media_recipe_items", "print_charge", "FLOAT DEFAULT 0.0"),
        ("media_recipe_items", "ink_cost_rate", "FLOAT DEFAULT 0.0"),
        ("media_recipe_items", "media_cost_override", "FLOAT"),
        ("media_recipe_items", "alt_stock_ids", "TEXT DEFAULT ''"),
        ("orders", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("orders", "document_type", "VARCHAR(40) DEFAULT 'Non-GST Invoice'"),
        ("orders", "job_name", "VARCHAR(150) DEFAULT ''"),
        ("orders", "bill_design_charges", "FLOAT DEFAULT 0.0"),
        ("orders", "taxable_amount", "FLOAT DEFAULT 0.0"),
        ("orders", "gst_treatment", "VARCHAR(20) DEFAULT 'Exclusive'"),
        ("orders", "gst_kind", "VARCHAR(20) DEFAULT 'CGST-SGST'"),
        ("orders", "cgst", "FLOAT DEFAULT 0.0"),
        ("orders", "sgst", "FLOAT DEFAULT 0.0"),
        ("orders", "igst", "FLOAT DEFAULT 0.0"),
        ("orders", "round_off", "FLOAT DEFAULT 0.0"),
        ("orders", "deposit_adjusted", "FLOAT DEFAULT 0.0"),
        ("orders", "direct_paid", "FLOAT DEFAULT 0.0"),
        ("orders", "allocated_paid", "FLOAT DEFAULT 0.0"),
        ("orders", "source_type", "VARCHAR(30) DEFAULT 'ORDER'"),
        ("orders", "media_cost", "FLOAT DEFAULT 0.0"),
        ("orders", "printing_cost", "FLOAT DEFAULT 0.0"),
        ("orders", "total_cost", "FLOAT DEFAULT 0.0"),
        ("orders", "costing_complete", "BOOLEAN DEFAULT 1"),
        ("flex_order_items", "discount", "FLOAT DEFAULT 0.0"),
        ("flex_order_items", "stock_item_id", "INTEGER"),
        ("flex_order_items", "recipe_rolls_json", "TEXT DEFAULT ''"),
        ("flex_order_items", "gst_rate", "FLOAT DEFAULT 0.0"),
        ("flex_order_items", "gst_amount", "FLOAT DEFAULT 0.0"),
        ("flex_order_items", "hsn_sac", "VARCHAR(30) DEFAULT '4911'"),
        ("digital_order_items", "unit", "VARCHAR(20) DEFAULT 'Sheet'"),
        ("digital_order_items", "design_charges", "FLOAT DEFAULT 0.0"),
        ("digital_order_items", "discount", "FLOAT DEFAULT 0.0"),
        ("digital_order_items", "gst_rate", "FLOAT DEFAULT 0.0"),
        ("digital_order_items", "gst_amount", "FLOAT DEFAULT 0.0"),
        ("digital_order_items", "hsn_sac", "VARCHAR(30) DEFAULT '4911'"),
        ("offset_order_items", "unit", "VARCHAR(20) DEFAULT 'Set'"),
        ("offset_order_items", "rate_per_unit", "FLOAT DEFAULT 0.0"),
        ("offset_order_items", "design_charges", "FLOAT DEFAULT 0.0"),
        ("offset_order_items", "discount", "FLOAT DEFAULT 0.0"),
        ("offset_order_items", "gst_rate", "FLOAT DEFAULT 0.0"),
        ("offset_order_items", "gst_amount", "FLOAT DEFAULT 0.0"),
        ("offset_order_items", "hsn_sac", "VARCHAR(30) DEFAULT '4911'"),
        ("other_order_items", "unit", "VARCHAR(20) DEFAULT 'Nos'"),
        ("other_order_items", "width", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "height", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "total_sqft", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "design_charges", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "discount", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "gst_rate", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "gst_amount", "FLOAT DEFAULT 0.0"),
        ("other_order_items", "hsn_sac", "VARCHAR(30) DEFAULT '9983'"),
        ("customer_payments", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("payment_allocations", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("credit_work_entries", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("credit_work_entries", "size_text", "VARCHAR(80) DEFAULT ''"),
        ("credit_work_entries", "design_charge", "FLOAT DEFAULT 0.0"),
        ("credit_work_entries", "discount", "FLOAT DEFAULT 0.0"),
        ("quotations", "job_name", "VARCHAR(150) DEFAULT ''"),
        ("quotations", "design_charges", "FLOAT DEFAULT 0.0"),
        ("quotation_items", "design_charges", "FLOAT DEFAULT 0.0"),
        ("suppliers", "opening_gst_payable", "FLOAT DEFAULT 0.0"),
        ("suppliers", "state", "VARCHAR(80) DEFAULT 'Maharashtra'"),
        ("orders", "cess", "FLOAT DEFAULT 0.0"),
        ("orders", "state_of_supply", "VARCHAR(80) DEFAULT ''"),
        ("purchases", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("purchases", "gst_rate", "FLOAT DEFAULT 0.0"),
        ("purchases", "cgst", "FLOAT DEFAULT 0.0"),
        ("purchases", "sgst", "FLOAT DEFAULT 0.0"),
        ("purchases", "igst", "FLOAT DEFAULT 0.0"),
        ("purchases", "gst_amount", "FLOAT DEFAULT 0.0"),
        ("purchases", "cess", "FLOAT DEFAULT 0.0"),
        ("purchases", "hsn_sac", "VARCHAR(30) DEFAULT ''"),
        ("purchases", "quantity", "FLOAT DEFAULT 0.0"),
        ("purchases", "rate", "FLOAT DEFAULT 0.0"),
        ("purchases", "state_of_supply", "VARCHAR(80) DEFAULT ''"),
        ("supplier_payments", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("stock_items", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("stock_items", "stock_type", "VARCHAR(30) DEFAULT 'Roll'"),
        ("stock_items", "thickness_mm", "FLOAT DEFAULT 0.0"),
        ("stock_items", "sheet_width_ft", "FLOAT DEFAULT 0.0"),
        ("stock_items", "sheet_length_ft", "FLOAT DEFAULT 0.0"),
        ("stock_items", "roll_width_m", "FLOAT DEFAULT 0.0"),
        ("stock_items", "roll_length_m", "FLOAT DEFAULT 0.0"),
        ("stock_items", "hsn_sac", "VARCHAR(30) DEFAULT ''"),
        ("stock_items", "gst_rate", "FLOAT DEFAULT 18.0"),
        ("stock_transactions", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("stock_transactions", "ref_no", "VARCHAR(80) DEFAULT ''"),
        ("stock_transactions", "consumption_qty", "FLOAT"),
        ("stock_transactions", "consumption_unit", "VARCHAR(30) DEFAULT ''"),
        ("stock_transactions", "order_item_id", "INTEGER"),
        ("salary_payouts", "advance_adjusted", "FLOAT DEFAULT 0.0"),
        ("roll_media_mappings", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("roll_media_mappings", "consumption_basis", "VARCHAR(30) DEFAULT 'Sq.ft.'"),
        ("roll_media_mappings", "waste_percent", "FLOAT DEFAULT 0.0"),
        ("expenses", "company_id", "VARCHAR(10) DEFAULT 'CASH'"),
        ("company_profile", "state", "VARCHAR(80) DEFAULT 'Maharashtra'"),
        ("company_profile", "bank_details", "TEXT DEFAULT ''"),
        ("company_profile", "invoice_prefix", "VARCHAR(20) DEFAULT 'VD-C'"),
        ("company_profile", "printing_cost_per_sqft", "FLOAT DEFAULT 1.0"),
        ("company_profile", "ink_cost_per_sqft", "FLOAT DEFAULT 0.75"),
        ("company_profile", "active_company", "VARCHAR(10) DEFAULT 'CASH'"),
        ("company_profile", "default_gst_rate", "FLOAT DEFAULT 18.0"),
        ("company_profile", "gst_company_name", "VARCHAR(150) DEFAULT 'Vrishali Digital (GST)'"),
        ("company_profile", "gst_phone", "VARCHAR(50) DEFAULT ''"),
        ("company_profile", "gst_address", "TEXT DEFAULT ''"),
        ("company_profile", "gst_state", "VARCHAR(80) DEFAULT 'Maharashtra'"),
        ("company_profile", "gst_invoice_prefix", "VARCHAR(20) DEFAULT 'VD-G'"),
        ("company_profile", "gst_bank_details", "TEXT DEFAULT ''"),
        ("company_profile", "gst_printing_cost_per_sqft", "FLOAT DEFAULT 1.0"),
        ("company_profile", "non_gst_heading", "VARCHAR(150) DEFAULT 'ESTIMATE'"),
        ("company_profile", "quote_heading", "VARCHAR(150) DEFAULT 'QUOTATION / BUDGET ESTIMATE'"),
        ("company_profile", "quote_validity_days", "INTEGER DEFAULT 15"),
        ("company_profile", "quote_footer", "VARCHAR(255) DEFAULT 'Thank you for your enquiry.'"),
        ("company_profile", "show_brand_banner", "BOOLEAN DEFAULT 1"),
        ("company_profile", "require_login", "BOOLEAN DEFAULT 0"),
        ("company_profile", "external_backup_path", "VARCHAR(255) DEFAULT ''"),
        ("company_profile", "github_repo", "VARCHAR(200) DEFAULT 'beyondexcelsolution-web/Projects'"),
        ("company_profile", "demo_data_cleared", "BOOLEAN DEFAULT 0"),
        ("orders", "media_gst_cost", "FLOAT DEFAULT 0.0"),
        ("orders", "gap_cost", "FLOAT DEFAULT 0.0"),
        ("orders", "ink_cost", "FLOAT DEFAULT 0.0"),
        ("stock_items", "specification", "VARCHAR(120) DEFAULT ''"),
        ("stock_items", "pack_size_ltr", "FLOAT DEFAULT 1.0"),
        ("stock_items", "opening_pack_qty", "FLOAT DEFAULT 0.0"),
        ("stock_items", "unit_price", "FLOAT DEFAULT 0.0"),
        ("company_profile", "walkin_ca_name", "VARCHAR(150) DEFAULT 'Walk-in Customer'"),
        ("orders", "is_walkin", "BOOLEAN DEFAULT 0"),
        ("orders", "walkin_customer_name", "VARCHAR(150) DEFAULT ''"),
        ("orders", "walkin_customer_phone", "VARCHAR(30) DEFAULT ''"),
        ("orders", "walkin_customer_address", "TEXT DEFAULT ''"),
        ("orders", "walkin_customer_gstin", "VARCHAR(30) DEFAULT ''"),
        ("credit_work_entries", "is_walkin", "BOOLEAN DEFAULT 0"),
        ("credit_work_entries", "walkin_customer_name", "VARCHAR(150) DEFAULT ''"),
        ("credit_work_entries", "walkin_customer_phone", "VARCHAR(30) DEFAULT ''"),
        ("credit_work_entries", "stock_item_id", "INTEGER"),
        ("credit_work_entries", "recipe_rolls_json", "TEXT DEFAULT ''"),
        ("other_order_items", "stock_item_id", "INTEGER"),
        ("customers", "dob", "DATE"),
    ]
    for table_name, col_name, col_def in migrations:
        try:
            res = db.session.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            existing_cols = {row[1] for row in res}
            if existing_cols and col_name not in existing_cols:
                db.session.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
                db.session.commit()
        except Exception:
            db.session.rollback()

    # Ensure media_recipe_items.stock_item_id allows NULL on upgraded DBs (for rate-only products before Stock purchase)
    try:
        mri_info = db.session.execute(text("PRAGMA table_info(media_recipe_items)")).fetchall()
        need_nullable = any(row[1] == "stock_item_id" and row[3] == 1 for row in mri_info)
        if need_nullable:
            db.session.execute(text("""
                CREATE TABLE media_recipe_items_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    media_id INTEGER NOT NULL REFERENCES media_masters(id) ON DELETE CASCADE,
                    stock_item_id INTEGER REFERENCES stock_items(id),
                    role_label VARCHAR(60) DEFAULT '',
                    basis VARCHAR(20) DEFAULT 'per_sqft',
                    qty_per_unit FLOAT DEFAULT 1.0,
                    waste_percent FLOAT DEFAULT 0.0,
                    print_charge FLOAT DEFAULT 0.0,
                    ink_cost_rate FLOAT DEFAULT 0.0,
                    media_cost_override FLOAT,
                    alt_stock_ids TEXT DEFAULT '',
                    sort_order INTEGER DEFAULT 0
                )
            """))
            db.session.execute(text("""
                INSERT INTO media_recipe_items_new (id, media_id, stock_item_id, role_label, basis, qty_per_unit, waste_percent, print_charge, ink_cost_rate, media_cost_override, alt_stock_ids, sort_order)
                SELECT id, media_id, stock_item_id, role_label, basis, qty_per_unit, waste_percent, COALESCE(print_charge, 0.0), COALESCE(ink_cost_rate, 0.0), media_cost_override, COALESCE(alt_stock_ids, ''), sort_order FROM media_recipe_items
            """))
            db.session.execute(text("DROP TABLE media_recipe_items"))
            db.session.execute(text("ALTER TABLE media_recipe_items_new RENAME TO media_recipe_items"))
            db.session.execute(text("CREATE INDEX IF NOT EXISTS ix_media_recipe_items_media_id ON media_recipe_items(media_id)"))
            db.session.commit()
    except Exception:
        db.session.rollback()

    # One-time normalization of legacy assumed Print/Ink overhead defaults (2.5/1.5 or 1.0/0.75 -> 0.0 optional overhead)
    try:
        from models import Order, FlexOrderItem
        prof = CompanyProfile.query.first()
        if prof and (
            (prof.printing_cost_per_sqft == 2.5 and prof.ink_cost_per_sqft == 1.5)
            or (prof.printing_cost_per_sqft == 1.0 and prof.ink_cost_per_sqft == 0.75 and prof.gst_printing_cost_per_sqft in (None, 1.0, 2.5))
        ):
            prof.printing_cost_per_sqft = 0.0
            prof.gst_printing_cost_per_sqft = 0.0
            prof.ink_cost_per_sqft = 0.0
            for o in Order.query.all():
                sqft = sum(float(fi.total_sqft or 0) for fi in (o.flex_items or []))
                if sqft > 0 and (
                    abs((o.printing_cost or 0) - round(sqft * 2.5, 2)) < 0.05
                    or abs((o.printing_cost or 0) - round(sqft * 1.0, 2)) < 0.05
                ):
                    o.printing_cost = 0.0
                    o.total_cost = round(o.media_cost or 0, 2)
            db.session.commit()
    except Exception:
        db.session.rollback()

    # Auto-repair legacy Roll items where a full-roll price (>= Rs.200) was mistakenly saved as per-Sq.Ft purchase_rate
    try:
        from models import StockItem
        healed_any = False
        for it in StockItem.query.filter_by(stock_type='Roll', is_active=True).all():
            if float(it.unit_price or 0) <= 0 and float(it.purchase_rate or 0) >= 200 and (it.roll_width_m or 0) > 0 and (it.roll_length_m or 0) > 0:
                rw_ft = round(float(it.roll_width_m) * 3.28084, 2)
                rl_m = float(it.roll_length_m)
                area_one = round(rw_ft * rl_m * 3.28084, 2)
                if area_one > 10:
                    it.unit_price = round(float(it.purchase_rate), 2)
                    it.purchase_rate = round(it.unit_price / area_one, 2)
                    if float(it.opening_qty or 0) <= 10:
                        packs = float(it.opening_qty or 0) if float(it.opening_qty or 0) > 0 else 1.0
                        it.opening_pack_qty = packs
                        it.opening_qty = round(packs * area_one, 2)
                    healed_any = True
        if healed_any:
            db.session.commit()
    except Exception:
        db.session.rollback()

    # Ensure legacy WALKIN source_type rows also have is_walkin=True
    try:
        db.session.execute(text("UPDATE orders SET is_walkin = 1 WHERE source_type = 'WALKIN' AND COALESCE(is_walkin, 0) = 0"))
        db.session.commit()
    except Exception:
        db.session.rollback()

    # Clear accidental roll dimensions polluted onto non-Roll stock items (Piece / Liquid / Sheet)
    try:
        db.session.execute(text("""
            UPDATE stock_items
            SET roll_width_m = 0.0, roll_length_m = 0.0, roll_gap_inches = 0.0
            WHERE stock_type IN ('Piece', 'Liquid', 'Sheet')
              AND (COALESCE(roll_width_m, 0) != 0 OR COALESCE(roll_length_m, 0) != 0 OR COALESCE(roll_gap_inches, 0) != 0)
        """))
        db.session.commit()
    except Exception:
        db.session.rollback()

    # Ensure BIRTHDAY_WISH WhatsApp template exists on upgraded databases
    try:
        if WhatsAppTemplate.query.first() and not WhatsAppTemplate.query.filter_by(template_key="BIRTHDAY_WISH").first():
            db.session.add(WhatsAppTemplate(
                template_key="BIRTHDAY_WISH",
                title="Customer Birthday Wish",
                body="Happy Birthday *{customer}*! *{company}* ki taraf se aapko janamdin ki dher saari shubhkamnayein. Aapka saal khushiyon aur safalta se bhara rahe!"
            ))
            db.session.commit()
    except Exception:
        db.session.rollback()


def init_db(app):
    db.init_app(app)
    with app.app_context():
        event.listen(db.engine, "connect", _enable_sqlite_pragmas)
        db.create_all()
        _safe_add_columns()
        seed_initial_data()


def seed_initial_data():
    import json
    default_op_perms = json.dumps([
        "dashboard", "new-order", "invoices", "customers",
        "pending-cash", "payments", "deposits", "credit-work", "quotations", "media", "price-list", "stock"
    ])
    # 0. Default Users (Admin & Operator) with PBKDF2-SHA256
    if not User.query.first():
        admin = User(
            username="admin",
            full_name="Owner Admin",
            password_hash=generate_password_hash("admin123", method="pbkdf2:sha256"),
            role="ADMIN",
            permissions_json='["ALL"]',
            is_active=True
        )
        operator = User(
            username="operator",
            full_name="Counter Operator",
            password_hash=generate_password_hash("operator123", method="pbkdf2:sha256"),
            role="OPERATOR",
            permissions_json=default_op_perms,
            is_active=True
        )
        db.session.add_all([admin, operator])
        db.session.commit()

    # 1. Company Profile (100% Dummy Contact Info)
    profile = CompanyProfile.query.first()
    if not profile:
        profile = CompanyProfile(
            company_name="vrishali_Digital_erp",
            tagline="Digital, Flex & Offset Printing Management System",
            phone="+91 00000 00000",
            email="contact@demoprinter.example",
            address="Plot No. 000, Industrial Phase-0, Demo City - 000000",
            gstin="27XXXXX0000X1Z0",
            upi_id="demoprinter@upi",
            terms="1. 50% advance along with order confirmation.\n2. Customer is responsible for design proof approval.\n3. Delivery against full payment settlement only.",
            invoice_prefix="VD",
            printing_cost_per_sqft=0.0,
            gst_printing_cost_per_sqft=0.0,
            ink_cost_per_sqft=0.0,
            require_login=False,
            github_repo="beyondexcelsolution-web/vrishali_Digital_erp"
        )
        db.session.add(profile)
        db.session.commit()
    elif profile.company_name == "PRINTER FLEX ERP":
        profile.company_name = "vrishali_Digital_erp"
        db.session.commit()

    # 2. Customer Groups
    if not CustomerGroup.query.first():
        groups = [
            CustomerGroup(name="Retail Customer", discount_percentage=0.0, flex_rate_modifier=0.0, description="Walk-in and standard customers"),
            CustomerGroup(name="Canvasser / Agent", discount_percentage=10.0, flex_rate_modifier=-1.0, description="Agents bringing regular work"),
            CustomerGroup(name="Premium / Corporate", discount_percentage=15.0, flex_rate_modifier=-2.0, description="High volume corporate clients"),
            CustomerGroup(name="Third Party Printer", discount_percentage=20.0, flex_rate_modifier=-2.5, description="B2B printing associates")
        ]
        db.session.add_all(groups)
        db.session.commit()

    # 3. Designers (Dummy Phone Numbers)
    if not Designer.query.first():
        designers = [
            Designer(name="Ganesh K.", phone="9999900001"),
            Designer(name="Rahul Sharma", phone="9999900002"),
            Designer(name="Pooja Patil", phone="9999900003")
        ]
        db.session.add_all(designers)
        db.session.commit()

    # 4. Media Masters (Flex, Digital, Offset, Other)
    if not MediaMaster.query.first():
        medias = [
            # Flex Items
            MediaMaster(category="flex", name="Normal Flex (240 GSM)", unit="sqft", default_rate=9.0),
            MediaMaster(category="flex", name="Star Flex (340 GSM)", unit="sqft", default_rate=12.0),
            MediaMaster(category="flex", name="Backlit Flex", unit="sqft", default_rate=22.0),
            MediaMaster(category="flex", name="Vinyl Print Normal", unit="sqft", default_rate=25.0),
            MediaMaster(category="flex", name="Vinyl with Sunboard (3mm)", unit="sqft", default_rate=45.0),
            MediaMaster(category="flex", name="One Way Vision", unit="sqft", default_rate=35.0),
            MediaMaster(category="flex", name="Canvas Print", unit="sqft", default_rate=55.0),

            # Digital Papers
            MediaMaster(category="digital", name="130 GSM Art Paper", unit="sheet", default_rate=15.0),
            MediaMaster(category="digital", name="170 GSM Art Card", unit="sheet", default_rate=18.0),
            MediaMaster(category="digital", name="250 GSM Art Card", unit="sheet", default_rate=22.0),
            MediaMaster(category="digital", name="300 GSM Heavy Card", unit="sheet", default_rate=25.0),
            MediaMaster(category="digital", name="108 GSM Maplitho Paper", unit="sheet", default_rate=12.0),
            MediaMaster(category="digital", name="Self Adhesive Sticker Sheet", unit="sheet", default_rate=28.0),

            # Offset Standard Items
            MediaMaster(category="offset", name="Pamphlet / Leaflet A4", unit="1000pcs", default_rate=1200.0),
            MediaMaster(category="offset", name="Brochure Tri-fold", unit="1000pcs", default_rate=3500.0),
            MediaMaster(category="offset", name="Visiting Card Premium (1000 pcs)", unit="box", default_rate=750.0),
            MediaMaster(category="offset", name="Bill Book (Carbonless)", unit="book", default_rate=180.0),

            # Other Items
            MediaMaster(category="other", name="Trophy Wooden Base (Small)", unit="pcs", default_rate=250.0),
            MediaMaster(category="other", name="Trophy Crystal / Acrylic", unit="pcs", default_rate=450.0),
            MediaMaster(category="other", name="Roll-up Standee (6x3 ft)", unit="pcs", default_rate=1100.0),
            MediaMaster(category="other", name="Custom Printed Mug", unit="pcs", default_rate=160.0),
            MediaMaster(category="other", name="Lanyard / ID Card Set", unit="pcs", default_rate=65.0)
        ]
        db.session.add_all(medias)
        db.session.commit()

    # 5. Digital Slab Rates
    if not DigitalSlabRate.query.first():
        slabs = [
            DigitalSlabRate(media_name="108 GSM Maplitho Paper", min_qty=1, max_qty=25, rate_single_side=15.0, rate_both_side=25.0),
            DigitalSlabRate(media_name="108 GSM Maplitho Paper", min_qty=26, max_qty=50, rate_single_side=12.0, rate_both_side=20.0),
            DigitalSlabRate(media_name="108 GSM Maplitho Paper", min_qty=51, max_qty=100, rate_single_side=10.0, rate_both_side=18.0),
            DigitalSlabRate(media_name="108 GSM Maplitho Paper", min_qty=101, max_qty=9999, rate_single_side=8.0, rate_both_side=15.0),

            DigitalSlabRate(media_name="300 GSM Heavy Card", min_qty=1, max_qty=25, rate_single_side=25.0, rate_both_side=40.0),
            DigitalSlabRate(media_name="300 GSM Heavy Card", min_qty=26, max_qty=50, rate_single_side=20.0, rate_both_side=32.0),
            DigitalSlabRate(media_name="300 GSM Heavy Card", min_qty=51, max_qty=100, rate_single_side=16.0, rate_both_side=26.0),
            DigitalSlabRate(media_name="300 GSM Heavy Card", min_qty=101, max_qty=9999, rate_single_side=13.0, rate_both_side=22.0),
        ]
        db.session.add_all(slabs)
        db.session.commit()

    # 6. Offset Bulk Rates
    if not OffsetBulkRate.query.first():
        offset_rates = [
            OffsetBulkRate(item_name="Leaflet / Pamphlet", paper_gsm="100 GSM Art", size="A4", quantity=1000, total_price=1200.0),
            OffsetBulkRate(item_name="Leaflet / Pamphlet", paper_gsm="100 GSM Art", size="A4", quantity=2000, total_price=2100.0),
            OffsetBulkRate(item_name="Leaflet / Pamphlet", paper_gsm="100 GSM Art", size="A4", quantity=4000, total_price=3800.0),
            OffsetBulkRate(item_name="Leaflet / Pamphlet", paper_gsm="100 GSM Art", size="A4", quantity=10000, total_price=8500.0),
        ]
        db.session.add_all(offset_rates)
        db.session.commit()

    # 7. Default Expense Categories
    if not ExpenseCategory.query.first():
        cats = [
            "Rent", "Electricity", "Salary", "Transport",
            "Machine Maintenance", "Ink & Consumables", "Office & Tea", "Miscellaneous"
        ]
        db.session.add_all([ExpenseCategory(name=c) for c in cats])
        db.session.commit()

    # 7B. Default Operator Product Price List Items (only if empty)
    from models import ProductPriceItem
    if not ProductPriceItem.query.first():
        price_items = [
            ProductPriceItem(category="Visiting Card", product_name="Visiting Card (Standard Single Side)", size_or_spec="3.5 x 2 in (300 GSM Matte)", quantity_label="1000 Qty", price=700.0, notes="Ready in 2 days"),
            ProductPriceItem(category="Visiting Card", product_name="Visiting Card (Both Side Laminated)", size_or_spec="3.5 x 2 in (350 GSM)", quantity_label="1000 Qty", price=1100.0, notes="Velvet / Matte"),
            ProductPriceItem(category="Pamphlet", product_name="Pamphlet / Leaflet Color A4", size_or_spec="A4 (100 GSM Art Paper)", quantity_label="1000 Qty", price=2500.0, notes="Single/Front Color"),
            ProductPriceItem(category="Pamphlet", product_name="Pamphlet / Leaflet Color A5", size_or_spec="A5 (90 GSM Art Paper)", quantity_label="1000 Qty", price=1400.0, notes="Half A4"),
            ProductPriceItem(category="Banner / Flex", product_name="Banner 3 x 2 ft (Ready)", size_or_spec="3 x 2 ft = 6 Sq.Ft", quantity_label="1 Pc", price=200.0, notes="Normal Flex with Eyelets"),
            ProductPriceItem(category="Banner / Flex", product_name="Banner 3 x 4 ft (Ready)", size_or_spec="3 x 4 ft = 12 Sq.Ft", quantity_label="1 Pc", price=250.0, notes="Normal Flex with Eyelets"),
            ProductPriceItem(category="Banner / Flex", product_name="Star Flex Banner 6 x 3 ft", size_or_spec="6 x 3 ft = 18 Sq.Ft (340 GSM)", quantity_label="1 Pc", price=350.0, notes="Star Quality"),
            ProductPriceItem(category="Other", product_name="ID Card + Lanyard Set", size_or_spec="PVC Card + Printed Ribbon", quantity_label="1 Set", price=65.0, notes="School / Office"),
            ProductPriceItem(category="Other", product_name="Roll-up Standee Complete", size_or_spec="6 x 3 ft Aluminium Stand + Print", quantity_label="1 Pc", price=1100.0, notes="With Carrying Bag"),
        ]
        db.session.add_all(price_items)
        db.session.commit()

    # 8. Default WhatsApp Message Templates
    if not WhatsAppTemplate.query.first():
        templates = [
            WhatsAppTemplate(
                template_key="INVOICE",
                title="Invoice / Job Card Confirmation",
                body="Namaste *{customer}*! Aapka Job Card *{invoice_no}* ({date}) *{company}* me book ho gaya hai.\n\n*Total Amount:* Rs. {total}\n*Paid:* Rs. {amount}\n*Balance Due:* Rs. {due}\n\nThank you for your business!"
            ),
            WhatsAppTemplate(
                template_key="PAYMENT_RECEIPT",
                title="Payment Receipt Confirmation",
                body="Namaste *{customer}*! *{company}* ko aapka payment mil gaya hai.\n\n*Receipt No:* {receipt_no}\n*Date:* {date}\n*Amount Received:* Rs. {amount} ({mode})\n*Remaining Balance:* Rs. {due}\n\nThank you!"
            ),
            WhatsAppTemplate(
                template_key="ADVANCE_DEPOSIT",
                title="Advance Deposit Receipt",
                body="Namaste *{customer}*! *{company}* me aapka Advance Deposit *Rs. {amount}* ({mode}) Receipt *{receipt_no}* ke through jama ho gaya hai. Date: {date}. Dhanyawad!"
            ),
            WhatsAppTemplate(
                template_key="PAYMENT_REMINDER",
                title="Pending Payment Reminder",
                body="Namaste *{customer}*! Yeh *{company}* ki taraf se ek gentle reminder hai ki aapka total balance *Rs. {due}* pending hai. Kripya jald settle karein. Thank you!"
            ),
            WhatsAppTemplate(
                template_key="CREDIT_WORK",
                title="Daily Credit Work Logged",
                body="Namaste *{customer}*! Aapka credit job ({date}) *{company}* me log kar liya gaya hai. Amount: *Rs. {amount}*. Billing ke samay invoice share kar diya jayega."
            ),
            WhatsAppTemplate(
                template_key="BIRTHDAY_WISH",
                title="Customer Birthday Wish",
                body="Happy Birthday *{customer}*! *{company}* ki taraf se aapko janamdin ki dher saari shubhkamnayein. Aapka saal khushiyon aur safalta se bhara rahe!"
            ),
        ]
        db.session.add_all(templates)
        db.session.commit()

    # 9. Sample Stock Rolls & Roll-to-Media Mappings (only if demo data not cleared)
    if not profile.demo_data_cleared and not StockItem.query.first():
        r1 = StockItem(name="Normal Flex Roll 240 GSM", category="Flex Roll", unit="sqft", opening_qty=2000.0, purchase_rate=3.5, min_stock=300.0, roll_gap_inches=2.0)
        r2 = StockItem(name="Star Flex Roll 340 GSM", category="Flex Roll", unit="sqft", opening_qty=1500.0, purchase_rate=5.0, min_stock=250.0, roll_gap_inches=2.0)
        r3 = StockItem(name="Vinyl Print Roll", category="Vinyl Roll", unit="sqft", opening_qty=1000.0, purchase_rate=10.0, min_stock=200.0, roll_gap_inches=1.0)
        db.session.add_all([r1, r2, r3])
        db.session.commit()

        mappings = [
            RollMediaMapping(media_name="Normal Flex (240 GSM)", stock_item_id=r1.id),
            RollMediaMapping(media_name="Star Flex (340 GSM)", stock_item_id=r2.id),
            RollMediaMapping(media_name="Vinyl Print Normal", stock_item_id=r3.id),
        ]
        db.session.add_all(mappings)
        db.session.commit()

    # 10. Sample Demo Customers (only if user has NOT cleared dummy data)
    if not profile.demo_data_cleared:
        c1 = Customer.query.filter_by(name="Bharat Industries (Demo)").first()
        if not c1:
            retail_grp = CustomerGroup.query.filter_by(name="Retail Customer").first()
            c1 = Customer(
                name="Bharat Industries (Demo)",
                company_name="Bharat Heavy Machinery (Demo)",
                phone="9999911111",
                email="demo1@example.com",
                gstin="27XXXXX1111X1Z1",
                address="Plot No. 101, Sample Industrial Area, Demo City - 000000",
                group_id=retail_grp.id if retail_grp else None,
                custom_flex_rate=10.0,
                opening_balance=0.0,
                opening_balance_type="COLLECT",
                current_balance=0.0
            )
            db.session.add(c1)

        c2 = Customer.query.filter_by(name="Famous Furniture (Demo)").first()
        if not c2:
            premium_grp = CustomerGroup.query.filter_by(name="Premium / Corporate").first()
            c2 = Customer(
                name="Famous Furniture (Demo)",
                company_name="Famous Woodworks (Demo)",
                phone="9999922222",
                email="demo2@example.com",
                gstin="27XXXXX2222X1Z2",
                address="Shop No. 202, Furniture Market, Demo City - 000000",
                group_id=premium_grp.id if premium_grp else None,
                custom_flex_rate=12.0,
                opening_balance=1500.0,
                opening_balance_type="COLLECT",
                current_balance=1500.0
            )
            db.session.add(c2)

    db.session.commit()
