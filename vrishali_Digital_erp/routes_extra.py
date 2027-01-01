import os
import io
import csv
import json
import struct
import time
import subprocess
import tempfile
from functools import wraps
from datetime import datetime, date, timedelta
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, jsonify, session, send_file, Response, current_app
)
from werkzeug.security import generate_password_hash, check_password_hash
from models import (
    db, User, Customer, CustomerGroup, CustomerMediaRate, Designer,
    MediaMaster, MediaRecipeItem, DigitalSlabRate, OffsetBulkRate,
    Order, FlexOrderItem, DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, PaymentAllocation,
    CreditWorkEntry, Quotation, QuotationItem,
    Supplier, Purchase, SupplierPayment,
    StockItem, StockTransaction, RollMediaMapping, PhysicalRoll,
    ExpenseCategory, Expense,
    Employee, Attendance, SalaryPayout, EmployeeAdvance,
    WhatsAppTemplate, AuditLog, ImportLog, CompanyProfile, MachineCounterLog, ProductPriceItem, DeletedRecord
)
from calculations import D_ZERO, to_dec, round2, calc_sqft, calc_flex_item, calc_order_totals, calc_prorata_salary
import services
import backup_manager
import excel_io
import export_utils
import updater
from version import APP_VERSION, APP_DISPLAY_NAME, DEFAULT_GITHUB_REPO, CURRENT_VERSION_CHANGES

extra_bp = Blueprint('extra', __name__)

ALL_PERMISSION_MODULES = [
    ("dashboard", "Dashboard"),
    ("new-order", "New Order / Invoice"),
    ("invoices", "Invoice History"),
    ("quotations", "Quotations / Estimates"),
    ("credit-work", "Credit Work Register"),
    ("customers", "Customers & Ledger"),
    ("pending-cash", "Pending Cash"),
    ("payments", "Payment Entry"),
    ("deposits", "Advance Deposit"),
    ("media", "Media & Rate Master"),
    ("price-list", "Product Price List"),
    ("suppliers", "Suppliers & Purchase"),
    ("stock", "Stock & Rolls"),
    ("excel-import", "Excel Import / Export"),
    ("machine", "Machine Tracker"),
    ("whatsapp", "WhatsApp Templates"),
    ("deleted-logs", "Deleted Logs & Restore"),
]


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get('user_role', 'ADMIN') != 'ADMIN':
            flash("Access Denied: Admin privileges required for this module.", "danger")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


def _get_db_path():
    uri = current_app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if uri.startswith('sqlite:///'):
        return uri.replace('sqlite:///', '', 1)
    return ''


def _generate_order_number(company_id=None):
    co = (company_id or services.get_active_company_id() or "CASH").upper()
    book = services.get_book_profile(co)
    prefix = (book.get("prefix") or ("VD-G" if co == "GST" else "VD-C")).strip().upper()
    year = datetime.now().year
    last_order = Order.query.filter_by(company_id=co).order_by(Order.id.desc()).first()
    next_id = 1 if not last_order else (Order.query.filter_by(company_id=co).count() + 1)
    candidate = f"{prefix}/{year}/{next_id:04d}"
    while Order.query.filter_by(job_number=candidate).first():
        next_id += 1
        candidate = f"{prefix}/{year}/{next_id:04d}"
    return candidate


@extra_bp.route('/switch-company/<co>')
def switch_company(co):
    target = 'GST' if str(co).upper() == 'GST' else 'CASH'
    session['active_company'] = target
    prof = CompanyProfile.query.first()
    if prof:
        prof.active_company = target
        db.session.commit()
    label = "GST Tax Book" if target == "GST" else "Cash / Non-GST Book"
    flash(f"Switched active book to: {label}", "info")
    return redirect(request.referrer or url_for('dashboard'))


# =========================================================
# 1. AUTH, USERS & WORKSPACE MODE CHOOSER
# =========================================================
@extra_bp.route('/workspace')
def workspace_chooser():
    return render_template('workspace.html')


@extra_bp.route('/set-mode/<mode>')
def set_workspace_mode(mode):
    if mode == 'billing':
        session['workspace_mode'] = 'billing'
        return redirect(url_for('extra.billing_home'))
    else:
        session['workspace_mode'] = 'admin'
        return redirect(url_for('dashboard'))


@extra_bp.route('/billing-home')
def billing_home():
    session['workspace_mode'] = 'billing'
    today = date.today()
    co = services.get_active_company_id()
    today_sales = db.session.query(db.func.sum(Order.grand_total)).filter(
        Order.company_id == co,
        Order.payment_status != 'CANCELLED',
        db.func.date(Order.order_date) == today
    ).scalar() or 0.0
    today_count = Order.query.filter(
        Order.company_id == co,
        Order.payment_status != 'CANCELLED',
        db.func.date(Order.order_date) == today
    ).count()
    unbilled_cw = CreditWorkEntry.query.filter_by(status='UNBILLED', company_id=co).count()
    pending_orders = Order.query.filter(
        Order.company_id == co, Order.payment_status.in_(['UNPAID', 'PARTIALLY_PAID'])
    ).count()
    return render_template(
        'billing_home.html',
        today_sales=today_sales,
        today_count=today_count,
        unbilled_cw=unbilled_cw,
        pending_orders=pending_orders
    )


@extra_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username, is_active=True).first()
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['username'] = user.username
            session['full_name'] = user.full_name
            session['user_role'] = user.role
            try:
                perms = json.loads(user.permissions_json or '[]')
            except Exception:
                perms = []
            if user.role == 'ADMIN':
                perms = ['ALL']
            elif not perms:
                perms = [k for k, _ in ALL_PERMISSION_MODULES]
            session['user_permissions'] = perms
            services.log_audit("LOGIN", "User", user.username, f"Logged in ({user.role})", username=user.username)
            db.session.commit()
            flash(f"Welcome back, {user.full_name}!", "success")
            return redirect(url_for('extra.workspace_chooser'))
        flash("Invalid username or password.", "danger")
    return render_template('login.html')


@extra_bp.route('/logout')
def logout():
    uname = session.get('username', 'admin')
    services.log_audit("LOGOUT", "User", uname, "Logged out", username=uname)
    db.session.commit()
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for('extra.login'))


@extra_bp.route('/users')
@admin_required
def users_list():
    users = User.query.order_by(User.id.asc()).all()
    user_perms = {}
    for u in users:
        try:
            user_perms[u.id] = json.loads(u.permissions_json or '[]')
        except Exception:
            user_perms[u.id] = []
    return render_template('users.html', users=users, user_perms=user_perms, module_choices=ALL_PERMISSION_MODULES)


@extra_bp.route('/users/add', methods=['POST'])
@admin_required
def add_user():
    username = request.form.get('username', '').strip().lower()
    full_name = request.form.get('full_name', '').strip()
    password = request.form.get('password', '').strip()
    role = request.form.get('role', 'OPERATOR').upper()
    selected_perms = request.form.getlist('permissions')
    if role == 'ADMIN':
        perms_json = json.dumps(['ALL'])
    else:
        if not selected_perms:
            selected_perms = ["dashboard", "new-order", "invoices", "customers", "pending-cash", "payments", "deposits", "credit-work", "quotations"]
        perms_json = json.dumps(selected_perms)

    if not username or not full_name or len(password) < 4:
        flash("Username, Full Name, and Password (min 4 chars) are required.", "warning")
        return redirect(url_for('extra.users_list'))

    if User.query.filter_by(username=username).first():
        flash("Username already exists.", "danger")
        return redirect(url_for('extra.users_list'))

    u = User(
        username=username,
        full_name=full_name,
        password_hash=generate_password_hash(password, method="pbkdf2:sha256"),
        role=role if role in ('ADMIN', 'OPERATOR') else 'OPERATOR',
        permissions_json=perms_json,
        is_active=True
    )
    db.session.add(u)
    services.log_audit("CREATE_USER", "User", username, f"Role: {u.role}")
    db.session.commit()
    flash(f"User '{username}' created successfully!", "success")
    return redirect(url_for('extra.users_list'))


@extra_bp.route('/users/<int:user_id>/permissions', methods=['POST'])
@admin_required
def update_user_permissions(user_id):
    u = User.query.get_or_404(user_id)
    perms = request.form.getlist('permissions')
    u.permissions_json = json.dumps(['ALL'] if u.role == 'ADMIN' else perms)
    services.log_audit("UPDATE_PERMISSIONS", "User", u.username, f"Modules: {len(perms)}")
    db.session.commit()
    flash(f"Module permissions updated for '{u.username}'.", "success")
    return redirect(url_for('extra.users_list'))


@extra_bp.route('/users/<int:user_id>/toggle', methods=['POST'])
@admin_required
def toggle_user(user_id):
    u = User.query.get_or_404(user_id)
    if u.username == 'admin':
        flash("Primary Owner Admin account cannot be disabled.", "warning")
        return redirect(url_for('extra.users_list'))
    u.is_active = not u.is_active
    services.log_audit("TOGGLE_USER", "User", u.username, f"Active={u.is_active}")
    db.session.commit()
    flash(f"User '{u.username}' status updated.", "info")
    return redirect(url_for('extra.users_list'))


# =========================================================
# 2. WALK-IN QUICK BILLING (1-SCREEN COUNTER MODAL)
# =========================================================
@extra_bp.route('/api/orders/walkin', methods=['POST'])
def api_walkin_quick_bill():
    try:
        data = request.get_json() or {}
        co = (data.get('company_id') or services.get_active_company_id() or 'CASH').upper()
        if co not in ('CASH', 'GST'):
            co = 'CASH'
        item_name = (data.get('item_name') or 'Counter Print Job').strip()
        qty = max(1, int(float(data.get('quantity') or 1)))
        rate = float(round2(data.get('rate') or 0))
        discount = float(round2(data.get('discount') or 0))
        gst_percent = float(round2(data.get('gst_percent') or 0)) if co == 'GST' else float(round2(data.get('gst_percent') or 0))
        gst_treatment = data.get('gst_treatment', 'Exclusive')
        payment_mode = (data.get('payment_mode') or 'Cash').strip()
        ref_no = (data.get('reference_no') or data.get('payment_ref') or '').strip()
        stock_item_id = data.get('stock_item_id')
        stock_qty = float(round2(data.get('stock_qty') or 0))
        notes = (data.get('notes') or 'Walk-in Quick Counter Sale').strip()
        w_cust_name = (data.get('customer_name') or data.get('walkin_customer_name') or '').strip()
        w_cust_phone = (data.get('customer_phone') or data.get('walkin_customer_phone') or '').strip()
        w_cust_address = (data.get('customer_address') or data.get('walkin_customer_address') or '').strip()
        w_cust_gstin = (data.get('customer_gstin') or data.get('walkin_customer_gstin') or '').strip().upper()

        w_date_str = (data.get('order_date') or '').strip()
        try:
            w_date = datetime.strptime(w_date_str, '%Y-%m-%d').date() if w_date_str else date.today()
        except Exception:
            w_date = date.today()

        if rate <= 0:
            return jsonify({'success': False, 'message': 'Rate must be greater than zero.'}), 400

        st_item = None
        if stock_item_id and stock_qty > 0:
            st_item = StockItem.query.get(int(stock_item_id))
            if st_item:
                metrics = services.get_stock_item_metrics(st_item)
                if metrics['balance'] < stock_qty:
                    return jsonify({
                        'success': False,
                        'message': f"Insufficient stock for {st_item.name}. Available: {metrics['balance']} {st_item.unit}"
                    }), 400

        walkin = services.get_or_create_walkin_ca_customer()

        # Default Walk-in workflow: save entry into Credit Work Register so 50 daily walk-in jobs
        # can later be pushed together into 1 single consolidated Invoice / Ledger entry.
        if not data.get('instant_invoice'):
            sub = float(round2(to_dec(qty) * to_dec(rate)))
            net_amt = float(round2(max(to_dec(0), to_dec(sub) - to_dec(discount))))
            note_bits = []
            if payment_mode:
                note_bits.append(f"Mode: {payment_mode}")
            if ref_no:
                note_bits.append(f"Ref: {ref_no}")
            if notes and notes != 'Walk-in Quick Counter Sale':
                note_bits.append(notes)
            if st_item and stock_qty > 0:
                note_bits.append(f"Stock: {st_item.name} ({stock_qty} {st_item.unit})")

            cw = CreditWorkEntry(
                company_id=co,
                customer_id=walkin.id,
                work_date=w_date,
                category='other',
                media_name=item_name,
                description=f"Walk-in: {w_cust_name}" if w_cust_name else 'Walk-in Counter Job',
                size_text=f"Qty {qty}",
                width=0.0,
                height=0.0,
                unit='pcs',
                quantity=qty,
                total_sqft=0.0,
                rate=rate,
                design_charge=0.0,
                discount=discount,
                amount=net_amt,
                status='UNBILLED',
                is_walkin=True,
                walkin_customer_name=w_cust_name,
                walkin_customer_phone=w_cust_phone,
                notes=" | ".join(note_bits),
            )
            db.session.add(cw)
            db.session.flush()
            services.log_audit(
                "WALKIN_CREDIT_ENTRY",
                "CreditWorkEntry",
                cw.id,
                f"Book:{co}, Item:{item_name}, Buyer:{w_cust_name or walkin.name}, Net:Rs.{net_amt}"
            )
            db.session.commit()
            return jsonify({
                'success': True,
                'mode': 'credit_work',
                'entry_id': cw.id,
                'redirect_url': url_for('extra.credit_work_list', tab='register', walkin='1')
            })

        sub = float(round2(to_dec(qty) * to_dec(rate)))
        totals = calc_order_totals(sub, discount, gst_percent, 0, company_id=co, gst_treatment=gst_treatment, gst_kind='CGST-SGST')
        grand = totals['grand_total']

        job_no = _generate_order_number(co)
        order = Order(
            job_number=job_no,
            company_id=co,
            document_type='Tax Invoice' if co == 'GST' else services.get_non_gst_heading(),
            customer_id=walkin.id,
            job_name='Walk-in Retail Sale',
            subtotal=totals['subtotal'],
            discount=totals['discount'],
            taxable_amount=totals['taxable_amount'],
            gst_treatment=gst_treatment,
            gst_kind='CGST-SGST',
            gst_percent=totals['gst_percent'],
            cgst=totals['cgst'],
            sgst=totals['sgst'],
            igst=totals['igst'],
            gst_amount=totals['gst_amount'],
            grand_total=grand,
            other_total=sub,
            direct_paid=grand,
            advance_paid=grand,
            balance_amount=0.0,
            payment_mode=payment_mode,
            transaction_ref=ref_no,
            payment_status='PAID',
            job_status='DELIVERED',
            source_type='WALKIN',
            is_walkin=True,
            walkin_customer_name=w_cust_name,
            walkin_customer_phone=w_cust_phone,
            walkin_customer_address=w_cust_address,
            walkin_customer_gstin=w_cust_gstin,
            notes=notes
        )
        db.session.add(order)
        db.session.flush()

        db.session.add(OtherOrderItem(
            order_id=order.id,
            item_name=item_name,
            job_name='Walk-in Retail',
            specification='Quick Counter Sale',
            quantity=qty,
            rate_per_unit=rate,
            total_amount=sub
        ))

        db.session.add(PaymentReceipt(
            order_id=order.id,
            amount=grand,
            payment_mode=payment_mode,
            notes='Walk-in Quick Bill Full Payment'
        ))

        if st_item and stock_qty > 0:
            metrics = services.get_stock_item_metrics(st_item)
            u_cost = metrics['weighted_avg_cost']
            c_amt = float(round2(to_dec(stock_qty) * to_dec(u_cost)))
            db.session.add(StockTransaction(
                stock_item_id=st_item.id,
                txn_type='OUT',
                quantity=stock_qty,
                unit_cost=u_cost,
                cost_amount=c_amt,
                source='WALKIN_RETAIL',
                ref_id=order.id,
                notes=f"Walk-in sale {job_no}",
                txn_date=date.today()
            ))
            db.session.flush()
            services.sync_physical_rolls_remaining(st_item.id)
            order.media_cost = c_amt
            order.total_cost = c_amt

        services.log_audit("WALKIN_BILL", "Order", job_no, f"Item: {item_name}, Total: Rs.{grand}")
        db.session.commit()

        return jsonify({
            'success': True,
            'order_id': order.id,
            'job_number': job_no,
            'print_url': url_for('print_invoice', order_id=order.id),
            'view_url': url_for('view_order', order_id=order.id)
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


# =========================================================
# 3. ORDER EDIT, VOID/CANCEL & EXCEL EXPORT
# =========================================================
@extra_bp.route('/orders/<int:order_id>/cancel', methods=['POST'])
@admin_required
def cancel_order(order_id):
    try:
        order = services.void_cancel_order(order_id)
        db.session.commit()
        flash(f"Order {order.job_number} cancelled/voided safely. Payments converted to advance credit and stock/credit work restored.", "warning")
    except Exception as e:
        db.session.rollback()
        flash(f"Cancel failed: {str(e)}", "danger")
    return redirect(url_for('view_order', order_id=order_id))


@extra_bp.route('/orders/<int:order_id>/delete', methods=['POST'])
def delete_order(order_id):
    try:
        job_no = services.delete_order_permanently(order_id)
        db.session.commit()
        flash(f"Invoice {job_no} deleted permanently. Stock & linked records restored.", "success")
        return redirect(url_for('orders_list'))
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
        return redirect(url_for('view_order', order_id=order_id))


@extra_bp.route('/orders/<int:order_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.payment_status == 'CANCELLED':
        flash("Cancelled orders cannot be edited.", "warning")
        return redirect(url_for('view_order', order_id=order.id))

    # Guard if external FIFO payment allocations exist
    fifo_allocs = PaymentAllocation.query.filter_by(order_id=order.id, allocation_kind='FIFO').count()
    if fifo_allocs > 0:
        flash("This order has external FIFO payment allocations. Reverse those payments first before editing.", "warning")
        return redirect(url_for('view_order', order_id=order.id))

    if request.method == 'POST':
        try:
            old_cust_id = order.customer_id
            is_walkin = (request.form.get('is_walkin') in ('1', 'true', 'on'))
            if is_walkin:
                order.customer_id = services.get_or_create_walkin_ca_customer().id
                order.is_walkin = True
                order.walkin_customer_name = (request.form.get('walkin_customer_name') or '').strip()
                order.walkin_customer_phone = (request.form.get('walkin_customer_phone') or '').strip()
                order.walkin_customer_address = (request.form.get('walkin_customer_address') or '').strip()
                order.walkin_customer_gstin = (request.form.get('walkin_customer_gstin') or '').strip().upper()
            else:
                order.customer_id = int(request.form.get('customer_id'))
                order.is_walkin = False
                order.walkin_customer_name = ''
                order.walkin_customer_phone = ''
                order.walkin_customer_address = ''
                order.walkin_customer_gstin = ''
            d_id = request.form.get('designer_id')
            order.designer_id = int(d_id) if d_id else None
            order.job_name = request.form.get('job_name', '').strip()
            inv_date_str = request.form.get('order_date', '').strip()
            if inv_date_str:
                order.order_date = datetime.strptime(inv_date_str, '%Y-%m-%d')
            due_str = request.form.get('due_date')
            order.due_date = datetime.strptime(due_str, '%Y-%m-%d') if due_str else None
            order.notes = request.form.get('notes', '')

            # Replace line items cleanly
            FlexOrderItem.query.filter_by(order_id=order.id).delete()
            DigitalOrderItem.query.filter_by(order_id=order.id).delete()
            OffsetOrderItem.query.filter_by(order_id=order.id).delete()
            OtherOrderItem.query.filter_by(order_id=order.id).delete()

            flex_items = json.loads(request.form.get('flex_items_json', '[]'))
            flex_total = 0.0
            for item in flex_items:
                calc = calc_flex_item(
                    item.get('width', 0), item.get('height', 0), item.get('unit', 'ft'),
                    item.get('quantity', 1), item.get('rate_per_sqft', 0),
                    item.get('design_charges', 0), item.get('rivet_charges', 0),
                    item.get('framing_charges', 0), item.get('other_charges', 0)
                )
                raw_st = item.get('stock_item_id')
                st_id = int(raw_st) if str(raw_st or '').strip().isdigit() else None
                raw_layers = item.get('material_layers') or item.get('recipe_rolls') or []
                clean_layers = []
                for l in raw_layers:
                    if isinstance(l, dict):
                        lsid = int(l.get('stock_item_id')) if str(l.get('stock_item_id') or '').strip().isdigit() else None
                        ovr_raw = l.get('media_cost_override')
                        try:
                            ovr_val = float(ovr_raw) if (ovr_raw is not None and str(ovr_raw).strip() != '') else None
                        except Exception:
                            ovr_val = None
                        pr_val = float(to_dec(l.get('print_rate') or 0))
                        ik_val = float(to_dec(l.get('ink_rate') or 0))
                        if lsid or (ovr_val is not None and ovr_val > 0) or pr_val > 0 or ik_val > 0:
                            clean_layers.append({
                                "stock_item_id": lsid or "",
                                "cut_w": float(to_dec(l.get('cut_w') or 0)),
                                "cut_h": float(to_dec(l.get('cut_h') or 0)),
                                "unit": (l.get('unit') or item.get('unit') or 'ft').strip(),
                                "print_rate": pr_val,
                                "ink_rate": ik_val,
                                "media_cost_override": ovr_val,
                            })
                    elif str(l or '').strip().isdigit():
                        clean_layers.append({"stock_item_id": int(l), "cut_w": 0, "cut_h": 0, "unit": item.get('unit', 'ft'), "print_rate": 0, "ink_rate": 0})
                if not st_id:
                    first_sid = next((cl["stock_item_id"] for cl in clean_layers if str(cl.get("stock_item_id") or "").isdigit()), None)
                    if first_sid:
                        st_id = int(first_sid)
                fi = FlexOrderItem(
                    order_id=order.id,
                    stock_item_id=st_id,
                    media_name=item.get('media_name', 'Flex'),
                    job_name=item.get('job_name', ''),
                    width=float(to_dec(item.get('width', 0))),
                    height=float(to_dec(item.get('height', 0))),
                    unit=item.get('unit', 'ft'),
                    quantity=int(float(to_dec(item.get('quantity', 1)))),
                    total_sqft=calc['total_sqft'],
                    rate_per_sqft=float(round2(item.get('rate_per_sqft', 0))),
                    base_amount=calc['base_amount'],
                    design_charges=float(round2(item.get('design_charges', 0))),
                    rivet_charges=float(round2(item.get('rivet_charges', 0))),
                    framing_charges=float(round2(item.get('framing_charges', 0))),
                    other_charges=float(round2(item.get('other_charges', 0))),
                    total_amount=calc['total_amount'],
                    recipe_rolls_json=json.dumps(clean_layers) if clean_layers else ''
                )
                flex_total = float(round2(to_dec(flex_total) + to_dec(fi.total_amount)))
                db.session.add(fi)
            order.flex_total = flex_total

            digital_items = json.loads(request.form.get('digital_items_json', '[]'))
            digital_total = 0.0
            for item in digital_items:
                q = int(float(to_dec(item.get('quantity', 1))))
                r = float(round2(item.get('rate_per_unit', 0)))
                des = float(round2(item.get('design_charges', 0)))
                tot = float(round2(to_dec(q) * to_dec(r) + to_dec(des)))
                di = DigitalOrderItem(
                    order_id=order.id, media_name=item.get('media_name', '130 GSM'),
                    job_name=item.get('job_name', ''), paper_size=item.get('paper_size', '18x23'),
                    print_side=item.get('print_side', 'single'), color_type=item.get('color_type', 'color'),
                    quantity=q, machine_impressions=int(item.get('machine_impressions', q)),
                    rate_per_unit=r, design_charges=des, total_amount=tot
                )
                digital_total = float(round2(to_dec(digital_total) + to_dec(tot)))
                db.session.add(di)
            order.digital_total = digital_total

            offset_items = json.loads(request.form.get('offset_items_json', '[]'))
            offset_total = 0.0
            for item in offset_items:
                r_unit = float(round2(item.get('rate_per_unit', item.get('base_amount', item.get('total_amount', 0)))))
                des = float(round2(item.get('design_charges', 0)))
                if 'base_amount' in item or 'rate_per_unit' in item:
                    base_val = item.get('base_amount', r_unit)
                    tot = float(round2(to_dec(base_val) + to_dec(des)))
                else:
                    tot = float(round2(item.get('total_amount', 0)))
                oi = OffsetOrderItem(
                    order_id=order.id, item_name=item.get('item_name', 'Pamphlet'),
                    job_name=item.get('job_name', ''), paper_gsm=item.get('paper_gsm', '100 GSM'),
                    size=item.get('size', 'A4'), quantity=int(float(to_dec(item.get('quantity', 1000)))),
                    rate_per_unit=r_unit, design_charges=des, total_amount=tot
                )
                offset_total = float(round2(to_dec(offset_total) + to_dec(tot)))
                db.session.add(oi)
            order.offset_total = offset_total

            other_items = json.loads(request.form.get('other_items_json', '[]'))
            other_total = 0.0
            for item in other_items:
                q = int(float(to_dec(item.get('quantity', 1))))
                r = float(round2(item.get('rate_per_unit', 0)))
                des = float(round2(item.get('design_charges', 0)))
                disc = float(round2(item.get('discount', 0)))
                w_val = float(to_dec(item.get('width', 0) or 0))
                h_val = float(to_dec(item.get('height', 0) or 0))
                u_val = (item.get('unit') or 'ft').strip()
                spec_val = (item.get('specification') or '').strip()
                if w_val > 0 and h_val > 0:
                    _, sqft_dec = calc_sqft(w_val, h_val, u_val, q)
                    sqft_val = float(round2(sqft_dec))
                    base_dec = round2(sqft_dec * to_dec(r))
                    if not spec_val:
                        spec_val = f"{w_val:g} × {h_val:g} {u_val} ({sqft_val:g} sq.ft)"
                else:
                    sqft_val = 0.0
                    base_dec = round2(to_dec(q) * to_dec(r))
                tot = float(round2(max(D_ZERO, base_dec + to_dec(des) - to_dec(disc))))
                raw_oth_st = item.get('stock_item_id')
                oth_st_id = int(raw_oth_st) if str(raw_oth_st or '').strip().isdigit() else None
                oth = OtherOrderItem(
                    order_id=order.id, stock_item_id=oth_st_id, item_name=item.get('item_name', 'Custom'),
                    job_name=item.get('job_name', ''), specification=spec_val,
                    width=w_val, height=h_val,
                    unit=u_val if w_val > 0 and h_val > 0 else (item.get('unit') or 'Nos'),
                    total_sqft=sqft_val,
                    quantity=q, rate_per_unit=r, design_charges=des, discount=disc, total_amount=tot
                )
                other_total = float(round2(to_dec(other_total) + to_dec(tot)))
                db.session.add(oth)
            order.other_total = other_total

            subtotal = float(round2(to_dec(flex_total) + to_dec(digital_total) + to_dec(offset_total) + to_dec(other_total)))
            bill_design = float(round2(request.form.get('bill_design_charges', 0) or 0))
            discount = float(round2(request.form.get('discount', 0) or 0))
            gst_percent = float(round2(request.form.get('gst_percent', 0) or 0))
            gst_treatment = request.form.get('gst_treatment', order.gst_treatment or 'Exclusive')
            gst_kind = request.form.get('gst_kind', order.gst_kind or 'CGST-SGST')
            round_off_in = request.form.get('round_off', 0) or 0
            auto_round_off = (request.form.get('auto_round_off') in ('1', 'on', 'true'))
            totals = calc_order_totals(
                subtotal, discount, gst_percent, bill_design,
                company_id=order.company_id or 'CASH', gst_treatment=gst_treatment, gst_kind=gst_kind,
                round_off=round_off_in, auto_round_off=auto_round_off
            )

            order.subtotal = totals['subtotal']
            order.bill_design_charges = totals['bill_design_charges']
            order.discount = totals['discount']
            order.taxable_amount = totals['taxable_amount']
            order.gst_treatment = gst_treatment
            order.gst_kind = gst_kind
            order.gst_percent = totals['gst_percent']
            order.cgst = totals['cgst']
            order.sgst = totals['sgst']
            order.igst = totals['igst']
            order.gst_amount = totals['gst_amount']
            order.round_off = totals['round_off']
            order.grand_total = totals['grand_total']

            paid_so_far = to_dec(order.advance_paid or 0)
            new_bal = round2(max(to_dec(0), to_dec(order.grand_total) - paid_so_far))
            order.balance_amount = float(new_bal)
            if new_bal <= to_dec(0) and to_dec(order.grand_total) > to_dec(0):
                order.payment_status = 'PAID'
            elif paid_so_far > to_dec(0):
                order.payment_status = 'PARTIALLY_PAID'
            else:
                order.payment_status = 'UNPAID'

            db.session.flush()
            services.auto_consume_roll_stock(order)
            services.sync_customer_balance(order.customer_id)
            if old_cust_id != order.customer_id:
                services.sync_customer_balance(old_cust_id)

            services.log_audit("EDIT_ORDER", "Order", order.job_number, f"Updated Grand Total: Rs.{order.grand_total}")
            db.session.commit()
            flash(f"Job Card {order.job_number} updated successfully!", "success")
            return redirect(url_for('view_order', order_id=order.id))
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating order: {str(e)}", "danger")

    customers = Customer.query.order_by(Customer.name.asc()).all()
    designers = Designer.query.filter_by(is_active=True).all()
    flex_medias = MediaMaster.query.filter_by(category='flex', is_active=True).all()
    digital_medias = MediaMaster.query.filter_by(category='digital', is_active=True).all()
    offset_medias = MediaMaster.query.filter_by(category='offset', is_active=True).all()
    other_medias = MediaMaster.query.filter_by(category='other', is_active=True).all()
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    groups = CustomerGroup.query.all()

    preload = {
        "flex": [{
            "id": i.id, "media_name": i.media_name, "job_name": i.job_name,
            "stock_item_id": i.stock_item_id or "",
            "recipe_rolls": json.loads(i.recipe_rolls_json) if getattr(i, "recipe_rolls_json", "") else [],
            "width": i.width, "height": i.height, "unit": i.unit, "quantity": i.quantity,
            "total_sqft": i.total_sqft, "rate_per_sqft": i.rate_per_sqft,
            "base_amount": i.base_amount, "design_charges": i.design_charges,
            "rivet_charges": i.rivet_charges, "framing_charges": i.framing_charges,
            "other_charges": i.other_charges, "total_amount": i.total_amount
        } for i in order.flex_items],
        "digital": [{
            "id": i.id, "media_name": i.media_name, "job_name": i.job_name,
            "paper_size": i.paper_size, "print_side": i.print_side, "color_type": i.color_type,
            "quantity": i.quantity, "machine_impressions": i.machine_impressions,
            "rate_per_unit": i.rate_per_unit, "design_charges": i.design_charges or 0,
            "total_amount": i.total_amount
        } for i in order.digital_items],
        "offset": [{
            "id": i.id, "item_name": i.item_name, "job_name": i.job_name,
            "paper_gsm": i.paper_gsm, "size": i.size, "quantity": i.quantity,
            "rate_per_unit": round(i.rate_per_unit if (i.rate_per_unit or 0) > 0 else ((i.total_amount or 0) - (i.design_charges or 0)), 2),
            "design_charges": i.design_charges or 0,
            "base_amount": round((i.total_amount or 0) - (i.design_charges or 0), 2),
            "total_amount": i.total_amount
        } for i in order.offset_items],
        "other": [{
            "id": i.id, "item_name": i.item_name, "job_name": i.job_name,
            "stock_item_id": getattr(i, "stock_item_id", None) or "",
            "specification": i.specification,
            "width": i.width or "", "height": i.height or "", "unit": i.unit or "ft",
            "total_sqft": i.total_sqft or 0,
            "quantity": i.quantity,
            "rate_per_unit": i.rate_per_unit, "design_charges": i.design_charges or 0,
            "discount": getattr(i, "discount", 0) or 0,
            "total_amount": i.total_amount
        } for i in order.other_items],
    }

    return render_template(
        'orders/create.html',
        edit_order=order,
        preload_json=json.dumps(preload),
        customers=customers,
        designers=designers,
        flex_medias=flex_medias,
        digital_medias=digital_medias,
        offset_medias=offset_medias,
        other_medias=other_medias,
        groups=groups,
        slabs_json=json.dumps([{"media_name": s.media_name, "min_qty": s.min_qty, "max_qty": s.max_qty, "single": s.rate_single_side, "both": s.rate_both_side} for s in digital_slabs]),
        offset_bulk_json=json.dumps([{"item_name": o.item_name, "paper_gsm": o.paper_gsm, "size": o.size, "qty": o.quantity, "price": o.total_price} for o in offset_bulk]),
        stock_rolls_json=json.dumps(services.get_active_stock_rolls_list()),
        roll_map_json=json.dumps({m.media_name: m.stock_item_id for m in RollMediaMapping.query.all()}),
        media_recipes_json=json.dumps(services.get_media_recipes_map()),
        today_date=order.due_date.strftime('%Y-%m-%d') if order.due_date else date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/orders/export-excel')
def export_orders_excel():
    status_filter = request.args.get('status', 'ALL')
    search_query = request.args.get('q', '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()

    query = Order.query
    if status_filter in ('PAID', 'PARTIALLY_PAID', 'UNPAID', 'CANCELLED'):
        query = query.filter(Order.payment_status == status_filter)
    if search_query:
        query = query.join(Customer).filter(
            db.or_(Order.job_number.ilike(f"%{search_query}%"), Customer.name.ilike(f"%{search_query}%"), Customer.phone.ilike(f"%{search_query}%"))
        )
    if date_from:
        query = query.filter(db.func.date(Order.order_date) >= date_from)
    if date_to:
        query = query.filter(db.func.date(Order.order_date) <= date_to)

    orders = query.order_by(Order.created_at.desc()).all()
    data = excel_io.export_orders_excel_bytes(orders)
    return Response(
        data,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=PrinterFlex_Orders_{date.today()}.xlsx"}
    )


@extra_bp.route('/customers/<int:cust_id>/delete', methods=['POST'])
def delete_customer(cust_id):
    try:
        cname = services.delete_customer_permanently(cust_id)
        db.session.commit()
        flash(f"Customer '{cname}' deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(url_for('customers_list'))


# =========================================================
# 4. CUSTOMER LEDGER & PER-MEDIA CUSTOM RATES
# =========================================================
@extra_bp.route('/customers/<int:cust_id>/ledger')
def customer_ledger(cust_id):
    co = (request.args.get('book') or request.args.get('company_id') or services.get_active_company_id() or 'CASH').strip().upper()
    if co not in ('CASH', 'GST', 'ALL'):
        co = services.get_active_company_id()
    summary = services.get_customer_ledger_summary(cust_id, company_id=co)
    if not summary:
        flash("Customer not found.", "danger")
        return redirect(url_for('customers_list'))
    wa_reminder_url = services.render_whatsapp_url("PAYMENT_REMINDER", summary['customer'].phone, {
        "company_id": 'CASH' if co == 'ALL' else co,
        "customer": summary['customer'].name,
        "due": f"{summary['total_pending']:,.2f}"
    })
    return render_template('customers/ledger.html', summary=summary, ledger_book=co, book_tab=co, wa_reminder_url=wa_reminder_url)


@extra_bp.route('/customers/<int:cust_id>/ledger/print')
def customer_ledger_print(cust_id):
    co = (request.args.get('book') or request.args.get('company_id') or services.get_active_company_id() or 'CASH').strip().upper()
    if co not in ('CASH', 'GST', 'ALL'):
        co = services.get_active_company_id()
    summary = services.get_customer_ledger_summary(cust_id, company_id=co)
    company = CompanyProfile.query.first()
    book = services.get_book_profile('CASH' if co == 'ALL' else co)
    return render_template('customers/ledger_print.html', summary=summary, company=company, book=book, ledger_book=co, today=date.today())


def _ordered_active_medias(cat='all'):
    mq = MediaMaster.query.filter_by(is_active=True)
    if cat in ('flex', 'digital', 'offset', 'other'):
        mq = mq.filter_by(category=cat)
    cat_rank = {'flex': 0, 'digital': 1, 'offset': 2, 'other': 3}
    return sorted(mq.all(), key=lambda m: (cat_rank.get((m.category or '').lower(), 9), (m.name or '').lower()))


@extra_bp.route('/media-rates/customers')
def customer_rates_matrix():
    q = request.args.get('q', '').strip()
    cat = request.args.get('category', 'all').strip().lower()

    cq = Customer.query
    if q:
        like_q = f"%{q}%"
        cq = cq.filter(db.or_(
            Customer.name.ilike(like_q),
            Customer.company_name.ilike(like_q),
            Customer.phone.ilike(like_q),
        ))
    customers = cq.order_by(Customer.name.asc()).all()
    medias = _ordered_active_medias(cat)

    all_rates = CustomerMediaRate.query.all()
    rate_map = {}
    date_map = {}
    for r in all_rates:
        rate_map.setdefault(r.customer_id, {})[r.media_name] = r.custom_rate
        if r.updated_at:
            cur_dt = date_map.get(r.customer_id)
            if cur_dt is None or r.updated_at > cur_dt:
                date_map[r.customer_id] = r.updated_at

    return render_template(
        'customer_rates_matrix.html',
        customers=customers,
        medias=medias,
        rate_map=rate_map,
        date_map=date_map,
        search=q,
        active_cat=cat,
    )


@extra_bp.route('/customers/<int:cust_id>/media-rates', methods=['GET', 'POST'])
def customer_media_rates(cust_id):
    cust = Customer.query.get_or_404(cust_id)
    medias = _ordered_active_medias('all')
    next_dest = (request.values.get('next') or 'matrix').strip()

    if request.method == 'POST':
        now_ts = datetime.utcnow()
        CustomerMediaRate.query.filter_by(customer_id=cust.id).delete()
        if 'custom_flex_rate' in request.form:
            cfr = request.form.get('custom_flex_rate', '').strip()
            try:
                cust.custom_flex_rate = float(round2(cfr)) if cfr else None
            except Exception:
                pass
        saved_cnt = 0
        for m in medias:
            val = request.form.get(f"rate_{m.id}", "").strip()
            if val:
                try:
                    rate_f = float(round2(val))
                    if rate_f > 0:
                        db.session.add(CustomerMediaRate(
                            customer_id=cust.id,
                            media_name=m.name,
                            custom_rate=rate_f,
                            updated_at=now_ts,
                        ))
                        saved_cnt += 1
                except Exception:
                    pass
        services.log_audit("UPDATE_MEDIA_RATES", "Customer", cust.id, f"Updated {saved_cnt} custom media rates for {cust.name}")
        db.session.commit()
        flash(f"Custom media rates saved for {cust.name} ({saved_cnt} media rates active)!", "success")
        if next_dest == 'customers':
            return redirect(url_for('customers_list'))
        return redirect(url_for('extra.customer_rates_matrix'))

    existing_map = {r.media_name: r.custom_rate for r in cust.media_rates}
    return render_template(
        'customers/media_rates.html',
        customer=cust,
        medias=medias,
        existing_map=existing_map,
        next_dest=next_dest,
    )


@extra_bp.route('/api/customers/<int:cust_id>/media-rates', methods=['GET', 'POST'])
def api_customer_media_rates(cust_id):
    """AJAX API used by the billing Set Rates modal to read & save per-media customer rates live."""
    cust = Customer.query.get_or_404(cust_id)
    medias = _ordered_active_medias('all')

    if request.method == 'POST':
        data = request.get_json() or {}
        now_ts = datetime.utcnow()
        cfr_raw = data.get('custom_flex_rate')
        if cfr_raw in (None, ''):
            cust.custom_flex_rate = None
        else:
            try:
                val = float(round2(cfr_raw))
                cust.custom_flex_rate = val if val > 0 else None
            except Exception:
                pass

        CustomerMediaRate.query.filter_by(customer_id=cust.id).delete()
        rates_dict = data.get('rates') or {}
        saved_map = {}
        for m in medias:
            raw_r = rates_dict.get(m.name)
            if raw_r not in (None, ''):
                try:
                    rate_f = float(round2(raw_r))
                    if rate_f > 0:
                        db.session.add(CustomerMediaRate(
                            customer_id=cust.id,
                            media_name=m.name,
                            custom_rate=rate_f,
                            updated_at=now_ts,
                        ))
                        saved_map[m.name] = rate_f
                except Exception:
                    pass
        services.log_audit("UPDATE_MEDIA_RATES", "Customer", cust.id, f"Quick-set {len(saved_map)} media rates for {cust.name}")
        db.session.commit()
        return jsonify({
            'success': True,
            'customer_id': cust.id,
            'customer_name': cust.name,
            'custom_flex_rate': cust.custom_flex_rate,
            'media_rates': saved_map,
        })

    existing_map = {r.media_name: r.custom_rate for r in cust.media_rates}
    return jsonify({
        'success': True,
        'customer_id': cust.id,
        'customer_name': cust.name,
        'custom_flex_rate': cust.custom_flex_rate,
        'media_rates': existing_map,
        'medias': [
            {
                'id': m.id,
                'name': m.name,
                'category': m.category,
                'unit': m.unit,
                'default_rate': m.default_rate,
                'custom_rate': existing_map.get(m.name),
            }
            for m in medias
        ],
    })


# =========================================================
# 5. PENDING RECEIVABLES & FIFO PAYMENTS / ADVANCES
# =========================================================
@extra_bp.route('/pending')
def pending_receivables():
    active_co = services.get_active_company_id()
    co = (request.args.get('book') or active_co or 'CASH').strip().upper()
    if co not in ('CASH', 'GST', 'ALL'):
        co = active_co
    other_co = 'CASH' if co == 'GST' else ('GST' if co == 'CASH' else None)
    customers = Customer.query.order_by(Customer.name.asc()).all()
    rows = []
    tot_opening = tot_order_due = tot_pending = tot_advance = 0.0
    other_book_due_count = 0
    for c in customers:
        s = services.get_customer_ledger_summary(c.id, company_id=co)
        other_s = services.get_customer_ledger_summary(c.id, company_id=other_co) if other_co else {}
        if other_s and other_s.get('total_pending', 0) > 0:
            other_book_due_count += 1
        if s['total_pending'] > 0 or s['advance_balance'] > 0:
            wa_url = services.render_whatsapp_url("PAYMENT_REMINDER", c.phone, {
                "company_id": 'CASH' if co == 'ALL' else co,
                "customer": c.name,
                "due": f"{s['total_pending']:,.2f}"
            })
            s['wa_url'] = wa_url
            s['other_pending'] = float(other_s.get('total_pending', 0) or 0) if other_s else 0.0
            s['other_book'] = other_co
            rows.append(s)
            tot_opening += s['opening_remaining']
            tot_order_due += s['order_due']
            tot_pending += s['total_pending']
            tot_advance += s['advance_balance']
    rows.sort(key=lambda r: r['total_pending'], reverse=True)
    return render_template(
        'pending.html',
        rows=rows,
        book_view=co,
        other_co=other_co,
        other_book_due_count=other_book_due_count,
        tot_opening=tot_opening,
        tot_order_due=tot_order_due,
        tot_pending=tot_pending,
        tot_advance=tot_advance
    )


@extra_bp.route('/payments')
def payments_page():
    co = services.get_active_company_id()
    preselect_cust = request.args.get('customer_id', type=int)
    preselect_type = request.args.get('type', 'PAYMENT')
    customers = Customer.query.order_by(Customer.name.asc()).all()
    payments = CustomerPayment.query.filter_by(company_id=co).order_by(CustomerPayment.id.desc()).limit(100).all()
    cust_summaries = {c.id: services.get_customer_ledger_summary(c.id, company_id=co) for c in customers}
    return render_template(
        'payments.html',
        customers=customers,
        payments=payments,
        cust_summaries=cust_summaries,
        preselect_cust=preselect_cust,
        preselect_type=preselect_type,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/deposits')
def deposits_page():
    co = services.get_active_company_id()
    preselect_cust = request.args.get('customer_id', type=int)
    customers = Customer.query.order_by(Customer.name.asc()).all()
    cust_summaries = {c.id: services.get_customer_ledger_summary(c.id, company_id=co) for c in customers}
    holders = [s for s in cust_summaries.values() if s.get('advance_balance', 0) > 0]
    holders.sort(key=lambda x: x['advance_balance'], reverse=True)
    total_advance_held = sum(h['advance_balance'] for h in holders)
    deposits = CustomerPayment.query.filter_by(company_id=co, payment_type='DEPOSIT').order_by(CustomerPayment.id.desc()).limit(100).all()
    return render_template(
        'deposits.html',
        customers=customers,
        cust_summaries=cust_summaries,
        holders=holders,
        deposits=deposits,
        total_advance_held=total_advance_held,
        preselect_cust=preselect_cust,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/payments/add', methods=['POST'])
def add_customer_payment():
    try:
        cust_id = int(request.form.get('customer_id'))
        amount = float(request.form.get('amount', 0) or 0)
        p_type = request.form.get('payment_type', 'PAYMENT')
        mode = request.form.get('payment_mode', 'Cash')
        ref = request.form.get('reference_no', '').strip()
        notes = request.form.get('notes', '').strip()
        p_date_str = request.form.get('payment_date', '')
        p_date = datetime.strptime(p_date_str, '%Y-%m-%d').date() if p_date_str else date.today()
        apply_fifo = request.form.get('apply_fifo') == 'on'

        cp = services.record_customer_payment(
            customer_id=cust_id,
            amount=amount,
            payment_mode=mode,
            payment_type=p_type,
            apply_to_pending=apply_fifo,
            reference_no=ref,
            notes=notes,
            payment_date=p_date,
            company_id=services.get_active_company_id()
        )
        db.session.commit()
        flash(f"Receipt {cp.receipt_no} (Rs.{cp.amount:,.2f}) saved! Applied: Rs.{cp.applied_amount:,.2f}, Advance: Rs.{cp.remaining_advance:,.2f}", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error recording payment: {str(e)}", "danger")
    if request.form.get('payment_type') == 'DEPOSIT' or '/deposits' in (request.referrer or ''):
        return redirect(url_for('extra.deposits_page'))
    return redirect(url_for('extra.payments_page'))


@extra_bp.route('/payments/<int:payment_id>/receipt')
def print_payment_receipt(payment_id):
    cp = CustomerPayment.query.get_or_404(payment_id)
    company = CompanyProfile.query.first()
    summary = services.get_customer_ledger_summary(cp.customer_id)
    tpl_key = "ADVANCE_DEPOSIT" if cp.payment_type == "DEPOSIT" else "PAYMENT_RECEIPT"
    wa_url = services.render_whatsapp_url(tpl_key, cp.customer.phone, {
        "customer": cp.customer.name,
        "receipt_no": cp.receipt_no,
        "date": cp.payment_date.strftime('%d-%b-%Y') if cp.payment_date else '',
        "amount": f"{cp.amount:,.2f}",
        "mode": cp.payment_mode,
        "due": f"{summary['total_pending']:,.2f}"
    })
    return render_template('payment_receipt_print.html', payment=cp, company=company, summary=summary, wa_url=wa_url)


@extra_bp.route('/payments/<int:payment_id>/reverse', methods=['POST'])
def reverse_payment(payment_id):
    try:
        services.reverse_customer_payment(payment_id)
        db.session.commit()
        flash("Payment/Deposit entry deleted permanently and invoice dues restored!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    if request.args.get('next') == 'deposits' or '/deposits' in (request.referrer or ''):
        return redirect(url_for('extra.deposits_page'))
    return redirect(url_for('extra.payments_page'))


# =========================================================
# 6. CREDIT WORK REGISTER
# =========================================================
@extra_bp.route('/credit-work')
def credit_work_list():
    status_filter = request.args.get('status', 'UNBILLED')
    cust_filter = request.args.get('customer_id', type=int)
    walkin_filter = request.args.get('walkin', '').strip()
    co = services.get_active_company_id()

    q = CreditWorkEntry.query.filter_by(company_id=co)
    if status_filter in ('UNBILLED', 'BILLED'):
        q = q.filter_by(status=status_filter)
    if cust_filter:
        q = q.filter_by(customer_id=cust_filter)
    if walkin_filter == '1':
        q = q.filter_by(is_walkin=True)
    elif walkin_filter == '0':
        q = q.filter_by(is_walkin=False)

    entries = q.order_by(CreditWorkEntry.work_date.desc(), CreditWorkEntry.id.desc()).all()
    customers = Customer.query.order_by(Customer.name.asc()).all()
    designers = Designer.query.filter_by(is_active=True).all()
    medias = MediaMaster.query.filter_by(is_active=True).all()
    flex_medias = MediaMaster.query.filter_by(category='flex', is_active=True).all()
    digital_medias = MediaMaster.query.filter_by(category='digital', is_active=True).all()
    offset_medias = MediaMaster.query.filter_by(category='offset', is_active=True).all()
    other_medias = MediaMaster.query.filter_by(category='other', is_active=True).all()
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    groups = CustomerGroup.query.all()
    stock_rolls = services.get_active_stock_rolls_list()
    roll_map = {m.media_name: m.stock_item_id for m in RollMediaMapping.query.all()}
    media_recipes = services.get_media_recipes_map()
    total_unbilled = db.session.query(db.func.sum(CreditWorkEntry.amount)).filter_by(status='UNBILLED', company_id=co).scalar() or 0.0
    walkin_unbilled = db.session.query(db.func.sum(CreditWorkEntry.amount)).filter_by(status='UNBILLED', company_id=co, is_walkin=True).scalar() or 0.0
    walkin_unbilled_count = CreditWorkEntry.query.filter_by(status='UNBILLED', company_id=co, is_walkin=True).count()
    show_register_tab = bool(request.args.get('status') or request.args.get('customer_id') or request.args.get('walkin') or request.args.get('tab') == 'register')
    return render_template(
        'credit_work.html',
        entries=entries,
        customers=customers,
        designers=designers,
        medias=medias,
        flex_medias=flex_medias,
        digital_medias=digital_medias,
        offset_medias=offset_medias,
        other_medias=other_medias,
        groups=groups,
        slabs_json=json.dumps([{"media_name": s.media_name, "min_qty": s.min_qty, "max_qty": s.max_qty, "single": s.rate_single_side, "both": s.rate_both_side} for s in digital_slabs]),
        offset_bulk_json=json.dumps([{"item_name": o.item_name, "paper_gsm": o.paper_gsm, "size": o.size, "qty": o.quantity, "price": o.total_price} for o in offset_bulk]),
        stock_rolls_json=json.dumps(stock_rolls),
        roll_map_json=json.dumps(roll_map),
        media_recipes_json=json.dumps(media_recipes),
        status_filter=status_filter,
        cust_filter=cust_filter,
        walkin_filter=walkin_filter,
        total_unbilled=total_unbilled,
        walkin_unbilled=walkin_unbilled,
        walkin_unbilled_count=walkin_unbilled_count,
        walkin_ca_name=services.get_walkin_ca_name(),
        show_register_tab=show_register_tab,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/credit-work/add', methods=['POST'])
def add_credit_work():
    is_walkin = request.form.get('is_walkin') in ('1', 'true', 'on')
    try:
        co = (request.form.get('company_id') or services.get_active_company_id() or 'CASH').upper()
        if is_walkin:
            walkin_cust = services.get_or_create_walkin_ca_customer()
            cust_id = walkin_cust.id
            w_cust_name = (request.form.get('walkin_customer_name') or '').strip()
            w_cust_phone = (request.form.get('walkin_customer_phone') or '').strip()
        else:
            cust_id = int(request.form.get('customer_id'))
            w_cust_name = ''
            w_cust_phone = ''
        w_date_str = request.form.get('work_date', '')
        w_date = datetime.strptime(w_date_str, '%Y-%m-%d').date() if w_date_str else date.today()
        cat = request.form.get('category', 'flex')

        # Support BOTH 4-tab section JSON, legacy entries_json, AND single-row form fields
        entries_json = request.form.get('entries_json', '').strip()
        raw_rows = json.loads(entries_json) if entries_json else []
        if not raw_rows and (
            request.form.get('flex_items_json') or request.form.get('digital_items_json')
            or request.form.get('offset_items_json') or request.form.get('other_items_json')
        ):
            for fi in json.loads(request.form.get('flex_items_json', '[]') or '[]'):
                raw_st = fi.get("stock_item_id")
                st_id = int(raw_st) if str(raw_st or "").strip().isdigit() else None
                raw_layers = fi.get("material_layers") or fi.get("recipe_rolls") or []
                clean_layers = []
                for l in raw_layers:
                    if isinstance(l, dict):
                        lsid = int(l.get("stock_item_id")) if str(l.get("stock_item_id") or "").strip().isdigit() else None
                        if lsid:
                            clean_layers.append({
                                "stock_item_id": lsid,
                                "cut_w": float(to_dec(l.get("cut_w") or 0)),
                                "cut_h": float(to_dec(l.get("cut_h") or 0)),
                                "unit": (l.get("unit") or fi.get("unit", "ft")).strip(),
                                "print_rate": float(to_dec(l.get("print_rate") or 0)),
                                "ink_rate": float(to_dec(l.get("ink_rate") or 0)),
                            })
                    elif str(l or "").strip().isdigit():
                        clean_layers.append({"stock_item_id": int(l), "cut_w": 0, "cut_h": 0, "unit": fi.get("unit", "ft"), "print_rate": 0, "ink_rate": 0})
                if not st_id and clean_layers:
                    st_id = clean_layers[0]["stock_item_id"]
                raw_rows.append({
                    "category": "flex",
                    "media_name": fi.get("media_name", ""),
                    "description": fi.get("job_name", ""),
                    "stock_item_id": st_id,
                    "recipe_rolls_json": json.dumps(clean_layers) if clean_layers else "",
                    "width": fi.get("width", 0),
                    "height": fi.get("height", 0),
                    "unit": fi.get("unit", "ft"),
                    "quantity": fi.get("quantity", 1),
                    "rate": fi.get("rate_per_sqft", 0),
                    "design_charge": fi.get("design_charges", 0),
                    "other_charges": (fi.get("rivet_charges", 0) or 0) + (fi.get("framing_charges", 0) or 0) + (fi.get("other_charges", 0) or 0),
                })
            for di in json.loads(request.form.get('digital_items_json', '[]') or '[]'):
                raw_rows.append({
                    "category": "digital",
                    "media_name": di.get("media_name", ""),
                    "description": di.get("job_name", ""),
                    "size_text": f"{di.get('paper_size', '18x23')} {di.get('print_side', 'single')}",
                    "quantity": di.get("quantity", 1),
                    "rate": di.get("rate_per_unit", 0),
                    "design_charge": di.get("design_charges", 0),
                })
            for oi in json.loads(request.form.get('offset_items_json', '[]') or '[]'):
                q_o = max(1, int(float(to_dec(oi.get("quantity", 1000)))))
                des_o = float(round2(oi.get("design_charges", 0)))
                base_o = float(round2(oi.get("base_amount", max(0.0, float(oi.get("total_amount", 0)) - des_o))))
                raw_rows.append({
                    "category": "offset",
                    "media_name": oi.get("item_name", "Leaflet / Pamphlet"),
                    "description": oi.get("job_name", ""),
                    "size_text": f"{oi.get('paper_gsm', '')} {oi.get('size', '')}".strip(),
                    "quantity": q_o,
                    "rate": float(round2(base_o / q_o)) if q_o else 0,
                    "override_base_amt": base_o,
                    "design_charge": des_o,
                })
            for ot in json.loads(request.form.get('other_items_json', '[]') or '[]'):
                raw_ot_st = ot.get("stock_item_id")
                ot_st_id = int(raw_ot_st) if str(raw_ot_st or "").strip().isdigit() else None
                raw_rows.append({
                    "category": "other",
                    "media_name": ot.get("item_name", "Custom Item"),
                    "description": ot.get("job_name", ""),
                    "stock_item_id": ot_st_id,
                    "width": ot.get("width", 0) or 0,
                    "height": ot.get("height", 0) or 0,
                    "unit": ot.get("unit", "ft") or "ft",
                    "size_text": ot.get("specification", ""),
                    "quantity": ot.get("quantity", 1),
                    "rate": ot.get("rate_per_unit", 0),
                    "design_charge": ot.get("design_charges", 0),
                    "discount": ot.get("discount", 0),
                    "notes": ot.get("specification", ""),
                })
        elif not raw_rows:
            raw_s_st = request.form.get('stock_item_id')
            raw_rows = [{
                "category": cat,
                "media_name": request.form.get('media_name', '').strip(),
                "description": request.form.get('description', '').strip(),
                "stock_item_id": int(raw_s_st) if str(raw_s_st or '').strip().isdigit() else None,
                "size_text": request.form.get('size_text', '').strip(),
                "width": request.form.get('width') or 0,
                "height": request.form.get('height') or 0,
                "unit": request.form.get('unit', 'ft'),
                "quantity": request.form.get('quantity') or 1,
                "rate": request.form.get('rate') or 0,
                "design_charge": request.form.get('design_charge') or request.form.get('design_charges') or 0,
                "notes": request.form.get('notes', '').strip()
            }]

        saved_count = 0
        first_cw = None
        saved_cws = []
        for row in raw_rows:
            r_cat = row.get('category', cat) or 'flex'
            media_name = str(row.get('media_name') or '').strip()
            desc = str(row.get('description') or '').strip()
            if not media_name and not desc:
                continue
            width = float(to_dec(row.get('width') or 0))
            height = float(to_dec(row.get('height') or 0))
            unit = str(row.get('unit') or 'ft')
            qty = max(1, int(float(to_dec(row.get('quantity') or 1))))
            rate = float(round2(row.get('rate') or 0))
            des_c = float(round2(row.get('design_charge') or row.get('design_charges') or 0))
            extra_c = float(round2(row.get('other_charges') or 0))
            row_disc = float(round2(row.get('discount') or 0))
            size_text = str(row.get('size_text') or (f"{width:g} x {height:g}" if width > 0 and height > 0 else '')).strip()
            notes = str(row.get('notes') or request.form.get('notes', '')).strip()
            raw_cw_st = row.get('stock_item_id')
            cw_st_id = int(raw_cw_st) if str(raw_cw_st or '').strip().isdigit() else None
            cw_layers_json = str(row.get('recipe_rolls_json') or '')

            if (r_cat == 'flex' or (r_cat == 'other' and width > 0 and height > 0)) and width > 0 and height > 0:
                _, t_sqft = calc_sqft(width, height, unit, qty)
                sqft_f = float(round2(t_sqft))
                amt = float(round2(max(to_dec(0), t_sqft * to_dec(rate) + to_dec(des_c) + to_dec(extra_c) - to_dec(row_disc))))
            elif 'override_base_amt' in row:
                sqft_f = 0.0
                amt = float(round2(max(to_dec(0), to_dec(row['override_base_amt']) + to_dec(des_c) - to_dec(row_disc))))
            else:
                sqft_f = 0.0
                amt = float(round2(max(to_dec(0), to_dec(qty) * to_dec(rate) + to_dec(des_c) + to_dec(extra_c) - to_dec(row_disc))))

            cw = CreditWorkEntry(
                company_id=co, customer_id=cust_id, work_date=w_date, category=r_cat,
                media_name=media_name or desc or 'Print Job', description=desc,
                size_text=size_text, width=width, height=height, unit=unit, quantity=qty,
                total_sqft=sqft_f, rate=rate, design_charge=des_c, discount=row_disc, amount=amt,
                status='UNBILLED', stock_item_id=cw_st_id, recipe_rolls_json=cw_layers_json,
                is_walkin=is_walkin,
                walkin_customer_name=w_cust_name, walkin_customer_phone=w_cust_phone,
                notes=notes
            )
            db.session.add(cw)
            saved_cws.append(cw)
            if first_cw is None:
                first_cw = cw
            saved_count += 1

        if saved_count == 0:
            raise ValueError("Enter at least one credit work description or media item.")

        db.session.flush()
        cw_affected_sids = set()
        for cw_saved in saved_cws:
            cw_affected_sids |= services.auto_consume_credit_work_stock(cw_saved)

        bill_design = float(round2(request.form.get('bill_design_charges', 0) or 0))
        bill_disc = float(round2(request.form.get('discount', 0) or 0))
        if first_cw and (bill_design > 0 or bill_disc > 0):
            first_cw.design_charge = float(round2(to_dec(first_cw.design_charge) + to_dec(bill_design)))
            first_cw.discount = float(round2(to_dec(first_cw.discount) + to_dec(bill_disc)))
            first_cw.amount = float(round2(max(to_dec(0), to_dec(first_cw.amount) + to_dec(bill_design) - to_dec(bill_disc))))

        adv_paid = float(round2(request.form.get('advance_paid', 0) or 0))
        if adv_paid > 0:
            services.record_customer_payment(
                customer_id=cust_id,
                amount=adv_paid,
                payment_mode=request.form.get('payment_mode', 'Cash'),
                payment_type="DEPOSIT",
                company_id=co,
                notes=f"Advance recorded with Credit Work ({request.form.get('job_name', '').strip() or 'Credit Work'})"
            )
        services.log_audit("ADD_CREDIT_WORK", "CreditWork", cust_id, f"Book:{co}, {saved_count} entries, Walkin:{is_walkin}")
        db.session.commit()
        flash(f"{saved_count} {'Walk-in' if is_walkin else 'credit work'} entr{'y' if saved_count == 1 else 'ies'} logged to Credit Register!", "success")
        for sid_chk in cw_affected_sids:
            st_chk = db.session.get(StockItem, sid_chk)
            if st_chk:
                m_chk = services.get_stock_item_metrics(st_chk)
                if m_chk.get('is_low'):
                    flash(f"Low Stock Alert: '{st_chk.name}' is down to {m_chk['balance']} {m_chk['stock_unit']} (Min: {st_chk.min_stock}) — time to reorder!", "warning")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding credit work: {str(e)}", "danger")
    if is_walkin:
        return redirect(url_for('extra.credit_work_list', tab='register', walkin='1'))
    return redirect(url_for('extra.credit_work_list', tab='register'))


@extra_bp.route('/credit-work/<int:entry_id>/delete', methods=['POST'])
def delete_credit_work(entry_id):
    services.delete_credit_work_permanently(entry_id)
    db.session.commit()
    flash("Credit work entry moved to Deleted Logs (can be restored anytime).", "success")
    return redirect(url_for('extra.credit_work_list', tab='register'))


@extra_bp.route('/credit-work/bill-selected', methods=['POST'])
def bill_selected_credit_work():
    ids = request.form.getlist('entry_ids')
    if not ids:
        flash("Please select at least one unbilled entry.", "warning")
        return redirect(url_for('extra.credit_work_list'))

    int_ids = [int(i) for i in ids]
    entries = CreditWorkEntry.query.filter(CreditWorkEntry.id.in_(int_ids), CreditWorkEntry.status == 'UNBILLED').all()
    if not entries:
        flash("No valid unbilled entries selected.", "warning")
        return redirect(url_for('extra.credit_work_list'))

    # Single-customer guard (all selected Walk-in entries share Walk-in CA; don't mix Walk-in and Party)
    all_walkin = all(e.is_walkin for e in entries)
    any_walkin = any(e.is_walkin for e in entries)
    if any_walkin and not all_walkin:
        flash("Please do not mix Walk-in entries and Party credit entries in one invoice.", "danger")
        return redirect(url_for('extra.credit_work_list', tab='register'))
    if not all_walkin:
        cust_ids = {e.customer_id for e in entries}
        if len(cust_ids) > 1:
            flash("All selected credit work entries must belong to the SAME customer!", "danger")
            return redirect(url_for('extra.credit_work_list', tab='register'))

    id_csv = ",".join(str(e.id) for e in entries)
    return redirect(url_for('new_order', credit_work_ids=id_csv))


# =========================================================
# 7. QUOTATIONS / ESTIMATES
# =========================================================
@extra_bp.route('/quotations')
def quotations_list():
    quotes = Quotation.query.order_by(Quotation.id.desc()).all()
    wa_links = {}
    for q in quotes:
        wa_links[q.id] = services.render_whatsapp_url("INVOICE", q.customer.phone if q.customer else "", {
            "customer": q.customer.name if q.customer else "Customer",
            "invoice_no": q.quote_number,
            "date": q.quote_date.strftime('%d-%b-%Y') if q.quote_date else '',
            "total": f"{q.grand_total:,.2f}",
            "amount": "0.00",
            "due": f"{q.grand_total:,.2f}",
            "mode": "Estimate"
        })
    return render_template('quotations/list.html', quotes=quotes, wa_links=wa_links)


@extra_bp.route('/quotations/new', methods=['GET', 'POST'])
def new_quotation():
    prof = CompanyProfile.query.first()
    val_days = int(prof.quote_validity_days or 15) if prof else 15
    if request.method == 'POST':
        try:
            cust_id = int(request.form.get('customer_id'))
            valid_str = request.form.get('valid_until', '')
            valid_until = datetime.strptime(valid_str, '%Y-%m-%d').date() if valid_str else (date.today() + timedelta(days=val_days))

            subtotal = to_dec(0)
            parsed_items = []
            # Support 4-tab New-Invoice-style JSON inputs + legacy items_json fallback
            has_four_tabs = any(request.form.get(k) for k in ('flex_items_json', 'digital_items_json', 'offset_items_json', 'other_items_json'))
            if has_four_tabs:
                for it in json.loads(request.form.get('flex_items_json', '[]') or '[]'):
                    des = float(round2(it.get('design_charges', 0)))
                    calc = calc_flex_item(
                        it.get('width', 0), it.get('height', 0), it.get('unit', 'ft'),
                        it.get('quantity', 1), it.get('rate_per_sqft', 0),
                        des, it.get('rivet_charges', 0), it.get('framing_charges', 0), it.get('other_charges', 0)
                    )
                    subtotal += to_dec(calc['total_amount'])
                    parsed_items.append({
                        "category": "flex", "media_name": it.get('media_name', 'Flex'),
                        "description": it.get('job_name', ''), "width": float(to_dec(it.get('width', 0))),
                        "height": float(to_dec(it.get('height', 0))), "unit": it.get('unit', 'ft'),
                        "quantity": max(1, int(float(to_dec(it.get('quantity', 1))))),
                        "total_sqft": calc['total_sqft'], "rate": float(round2(it.get('rate_per_sqft', 0))),
                        "design_charges": des, "discount": 0.0, "total_amount": calc['total_amount']
                    })
                for it in json.loads(request.form.get('digital_items_json', '[]') or '[]'):
                    q = max(1, int(float(to_dec(it.get('quantity', 1)))))
                    r = float(round2(it.get('rate_per_unit', 0)))
                    des = float(round2(it.get('design_charges', 0)))
                    tot = float(round2(to_dec(q) * to_dec(r) + to_dec(des)))
                    subtotal += to_dec(tot)
                    parsed_items.append({
                        "category": "digital", "media_name": it.get('media_name', 'Digital'),
                        "description": f"{it.get('job_name', '')} ({it.get('paper_size', '')} {it.get('print_side', '')})".strip(),
                        "width": 0.0, "height": 0.0, "unit": it.get('paper_size', 'Sheet'),
                        "quantity": q, "total_sqft": 0.0, "rate": r,
                        "design_charges": des, "discount": 0.0, "total_amount": tot
                    })
                for it in json.loads(request.form.get('offset_items_json', '[]') or '[]'):
                    q = max(1, int(float(to_dec(it.get('quantity', 1000)))))
                    des = float(round2(it.get('design_charges', 0)))
                    base_tot = float(round2(it.get('base_amount', max(0.0, float(it.get('total_amount', 0)) - des))))
                    tot = float(round2(to_dec(base_tot) + to_dec(des)))
                    subtotal += to_dec(tot)
                    parsed_items.append({
                        "category": "offset", "media_name": it.get('item_name', 'Offset'),
                        "description": f"{it.get('job_name', '')} ({it.get('paper_gsm', '')} {it.get('size', '')})".strip(),
                        "width": 0.0, "height": 0.0, "unit": it.get('size', 'A4'),
                        "quantity": q, "total_sqft": 0.0, "rate": float(round2(base_tot / q)) if q else 0.0,
                        "design_charges": des, "discount": 0.0, "total_amount": tot
                    })
                for it in json.loads(request.form.get('other_items_json', '[]') or '[]'):
                    q = max(1, int(float(to_dec(it.get('quantity', 1)))))
                    r = float(round2(it.get('rate_per_unit', 0)))
                    des = float(round2(it.get('design_charges', 0)))
                    tot = float(round2(to_dec(q) * to_dec(r) + to_dec(des)))
                    subtotal += to_dec(tot)
                    parsed_items.append({
                        "category": "other", "media_name": it.get('item_name', 'Custom Item'),
                        "description": f"{it.get('job_name', '')} {it.get('specification', '')}".strip(),
                        "width": 0.0, "height": 0.0, "unit": "Nos",
                        "quantity": q, "total_sqft": 0.0, "rate": r,
                        "design_charges": des, "discount": 0.0, "total_amount": tot
                    })
            else:
                items = json.loads(request.form.get('items_json', '[]') or '[]')
                for it in items:
                    cat = it.get('category', 'flex')
                    w = float(to_dec(it.get('width', 0)))
                    h = float(to_dec(it.get('height', 0)))
                    u = it.get('unit', 'ft')
                    q = max(1, int(float(to_dec(it.get('quantity', 1)))))
                    rate = float(round2(it.get('rate', 0)))
                    des = float(round2(it.get('design_charges', 0)))
                    disc = float(round2(it.get('discount', 0)))
                    if cat == 'flex' and w > 0 and h > 0:
                        _, t_sqft = calc_sqft(w, h, u, q)
                        sqft_f = float(round2(t_sqft))
                        line_amt = float(round2(max(to_dec(0), t_sqft * to_dec(rate) + to_dec(des) - to_dec(disc))))
                    else:
                        sqft_f = 0.0
                        line_amt = float(round2(max(to_dec(0), to_dec(q) * to_dec(rate) + to_dec(des) - to_dec(disc))))
                    subtotal += to_dec(line_amt)
                    parsed_items.append({
                        "category": cat, "media_name": it.get('media_name', 'Print Item'),
                        "description": it.get('description', ''), "width": w, "height": h,
                        "unit": u, "quantity": q, "total_sqft": sqft_f,
                        "rate": rate, "design_charges": des, "discount": disc, "total_amount": line_amt
                    })

            if not parsed_items:
                flash("Add at least one item to create a quotation.", "warning")
                return redirect(url_for('extra.new_quotation'))

            bill_design = float(round2(request.form.get('bill_design_charges', 0) or 0))
            bill_disc = float(round2(request.form.get('discount', 0) or 0))
            gst_pct = float(round2(request.form.get('gst_percent', 0) or 0))
            gst_treat = request.form.get('gst_treatment', 'Exclusive')
            gst_kind = request.form.get('gst_kind', 'CGST-SGST')
            co = (request.form.get('company_id') or services.get_active_company_id() or 'CASH').upper()
            totals = calc_order_totals(subtotal, bill_disc, gst_pct, bill_design, company_id=co, gst_treatment=gst_treat, gst_kind=gst_kind)

            q_no = services.get_next_sequence("QT", Quotation, Quotation.quote_number)
            qt = Quotation(
                quote_number=q_no, customer_id=cust_id, quote_date=date.today(),
                valid_until=valid_until, job_name=request.form.get('job_name', '').strip(),
                subtotal=totals['subtotal'], design_charges=totals['bill_design_charges'],
                discount=totals['discount'], gst_percent=totals['gst_percent'],
                gst_amount=totals['gst_amount'], grand_total=totals['grand_total'],
                status='OPEN', notes=request.form.get('notes', '')
            )
            db.session.add(qt)
            db.session.flush()

            for pi in parsed_items:
                db.session.add(QuotationItem(quotation_id=qt.id, **pi))

            services.log_audit("CREATE_QUOTATION", "Quotation", q_no, f"Total: Rs.{qt.grand_total}")
            db.session.commit()
            flash(f"Quotation {q_no} created!", "success")
            auto_wa = (request.form.get('send_whatsapp') == '1')
            if request.form.get('save_and_print') == '1':
                return redirect(url_for('extra.print_quotation', quote_id=qt.id, auto_wa=1 if auto_wa else None))
            if auto_wa:
                return redirect(url_for('extra.quotations_list', auto_wa_kind='quotation', auto_wa_id=qt.id))
            return redirect(url_for('extra.quotations_list'))
        except Exception as e:
            db.session.rollback()
            flash(f"Error creating quotation: {str(e)}", "danger")

    customers = Customer.query.order_by(Customer.name.asc()).all()
    designers = Designer.query.filter_by(is_active=True).all()
    medias = MediaMaster.query.filter_by(is_active=True).all()
    flex_medias = MediaMaster.query.filter_by(category='flex', is_active=True).all()
    digital_medias = MediaMaster.query.filter_by(category='digital', is_active=True).all()
    offset_medias = MediaMaster.query.filter_by(category='offset', is_active=True).all()
    other_medias = MediaMaster.query.filter_by(category='other', is_active=True).all()
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    groups = CustomerGroup.query.all()
    stock_rolls = services.get_active_stock_rolls_list()
    roll_map = {m.media_name: m.stock_item_id for m in RollMediaMapping.query.all()}
    return render_template(
        'quotations/create.html',
        customers=customers,
        designers=designers,
        medias=medias,
        flex_medias=flex_medias,
        digital_medias=digital_medias,
        offset_medias=offset_medias,
        other_medias=other_medias,
        groups=groups,
        slabs_json=json.dumps([{"media_name": s.media_name, "min_qty": s.min_qty, "max_qty": s.max_qty, "single": s.rate_single_side, "both": s.rate_both_side} for s in digital_slabs]),
        offset_bulk_json=json.dumps([{"item_name": o.item_name, "paper_gsm": o.paper_gsm, "size": o.size, "qty": o.quantity, "price": o.total_price} for o in offset_bulk]),
        stock_rolls_json=json.dumps(stock_rolls),
        roll_map_json=json.dumps(roll_map),
        default_valid=(date.today() + timedelta(days=val_days)).strftime('%Y-%m-%d'),
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/quotations/<int:quote_id>/print')
def print_quotation(quote_id):
    qt = Quotation.query.get_or_404(quote_id)
    company = CompanyProfile.query.first()
    return render_template('quotations/print.html', qt=qt, company=company)


@extra_bp.route('/quotations/<int:quote_id>/convert', methods=['POST'])
def convert_quotation(quote_id):
    qt = Quotation.query.get_or_404(quote_id)
    if qt.status == 'CONVERTED' and qt.converted_order_id:
        flash("Quotation is already converted.", "info")
        return redirect(url_for('view_order', order_id=qt.converted_order_id))

    try:
        co = services.get_active_company_id()
        job_no = _generate_order_number(co)
        gst_pct = float(qt.gst_percent or 0)
        totals = calc_order_totals(qt.subtotal, qt.discount, gst_pct, qt.design_charges or 0, company_id=co)
        order = Order(
            job_number=job_no,
            company_id=co,
            document_type='Tax Invoice' if co == 'GST' else services.get_non_gst_heading(),
            customer_id=qt.customer_id,
            job_name=qt.job_name or f"From {qt.quote_number}",
            subtotal=totals['subtotal'],
            bill_design_charges=totals['bill_design_charges'],
            discount=totals['discount'],
            taxable_amount=totals['taxable_amount'],
            gst_percent=totals['gst_percent'],
            cgst=totals['cgst'],
            sgst=totals['sgst'],
            igst=totals['igst'],
            gst_amount=totals['gst_amount'],
            grand_total=totals['grand_total'],
            balance_amount=totals['grand_total'],
            payment_status='UNPAID',
            job_status='PENDING',
            source_type='QUOTATION',
            notes=f"Converted from Quotation {qt.quote_number}. {qt.notes or ''}"
        )
        db.session.add(order)
        db.session.flush()

        flex_t = digital_t = offset_t = other_t = 0.0
        for it in qt.items:
            des_c = float(getattr(it, 'design_charges', 0) or 0)
            if it.category == 'flex':
                db.session.add(FlexOrderItem(
                    order_id=order.id, media_name=it.media_name, job_name=it.description,
                    width=it.width, height=it.height, unit=it.unit, quantity=it.quantity,
                    total_sqft=it.total_sqft, rate_per_sqft=it.rate,
                    base_amount=round(it.total_amount - des_c, 2), design_charges=des_c,
                    total_amount=it.total_amount
                ))
                flex_t += it.total_amount
            elif it.category == 'digital':
                db.session.add(DigitalOrderItem(
                    order_id=order.id, media_name=it.media_name, job_name=it.description,
                    quantity=it.quantity, machine_impressions=it.quantity,
                    rate_per_unit=it.rate, design_charges=des_c, total_amount=it.total_amount
                ))
                digital_t += it.total_amount
            elif it.category == 'offset':
                db.session.add(OffsetOrderItem(
                    order_id=order.id, item_name=it.media_name, job_name=it.description,
                    quantity=it.quantity, design_charges=des_c, total_amount=it.total_amount
                ))
                offset_t += it.total_amount
            else:
                db.session.add(OtherOrderItem(
                    order_id=order.id, item_name=it.media_name, job_name=it.description,
                    quantity=it.quantity, rate_per_unit=it.rate, design_charges=des_c, total_amount=it.total_amount
                ))
                other_t += it.total_amount

        order.flex_total = flex_t
        order.digital_total = digital_t
        order.offset_total = offset_t
        order.other_total = other_t
        db.session.flush()

        services.auto_consume_roll_stock(order)
        qt.status = 'CONVERTED'
        qt.converted_order_id = order.id
        services.sync_customer_balance(qt.customer_id)
        services.log_audit("CONVERT_QUOTATION", "Quotation", qt.quote_number, f"Converted to {order.job_number}")
        db.session.commit()
        flash(f"Quotation {qt.quote_number} converted into Job Card {order.job_number}!", "success")
        return redirect(url_for('view_order', order_id=order.id))
    except Exception as e:
        db.session.rollback()
        flash(f"Conversion failed: {str(e)}", "danger")
        return redirect(url_for('extra.quotations_list'))


@extra_bp.route('/quotations/<int:quote_id>/delete', methods=['POST'])
def delete_quotation(quote_id):
    qno = services.delete_quotation_permanently(quote_id)
    db.session.commit()
    flash(f"Quotation {qno} deleted (saved in Deleted Logs for restore).", "success")
    return redirect(url_for('extra.quotations_list'))


# =========================================================
# 8. SUPPLIERS, PURCHASES & SUPPLIER LEDGER
# =========================================================
@extra_bp.route('/suppliers')
def suppliers_list():
    co = services.get_active_company_id()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    sup_data = [services.get_supplier_ledger(s.id, company_id=co) for s in suppliers]
    purchases = Purchase.query.filter_by(company_id=co).order_by(Purchase.id.desc()).limit(30).all()
    stock_items = StockItem.query.filter_by(is_active=True, company_id=co).order_by(StockItem.name.asc()).all()
    if not stock_items:
        stock_items = StockItem.query.filter_by(is_active=True).order_by(StockItem.name.asc()).all()
    total_payable = sum(d['payable_balance'] for d in sup_data)
    return render_template(
        'suppliers/list.html',
        sup_data=sup_data,
        suppliers=suppliers,
        purchases=purchases,
        stock_items=stock_items,
        total_payable=total_payable,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/suppliers/add', methods=['POST'])
def add_supplier():
    try:
        s = Supplier(
            name=request.form.get('name', '').strip(),
            company_name=request.form.get('company_name', '').strip(),
            phone=request.form.get('phone', '').strip(),
            email=request.form.get('email', '').strip(),
            gstin=request.form.get('gstin', '').strip().upper(),
            state=request.form.get('state', 'Maharashtra').strip(),
            address=request.form.get('address', '').strip(),
            opening_payable=float(round2(request.form.get('opening_payable', 0) or 0)),
            opening_gst_payable=float(round2(request.form.get('opening_gst_payable', 0) or 0))
        )
        db.session.add(s)
        services.log_audit("ADD_SUPPLIER", "Supplier", s.name, f"Cash Open Rs.{s.opening_payable} | GST Open Rs.{s.opening_gst_payable}")
        db.session.commit()
        flash(f"Supplier '{s.name}' added!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding supplier: {str(e)}", "danger")
    next_url = request.form.get('next_url', '').strip()
    if next_url.startswith('/'):
        return redirect(next_url)
    return redirect(url_for('extra.suppliers_list'))


@extra_bp.route('/purchases/add', methods=['POST'])
def add_purchase():
    try:
        co = services.get_active_company_id()
        sup_id = int(request.form.get('supplier_id'))
        p_date_str = request.form.get('purchase_date', '')
        p_date = datetime.strptime(p_date_str, '%Y-%m-%d').date() if p_date_str else date.today()
        sub = float(round2(request.form.get('subtotal', 0) or 0))
        qty = float(round2(request.form.get('quantity', 0) or 0))
        rate_val = float(round2(request.form.get('rate', 0) or 0))
        if sub <= 0 and qty > 0 and rate_val > 0:
            sub = float(round2(to_dec(qty) * to_dec(rate_val)))
        gst_rate = float(round2(request.form.get('gst_rate', 0) or 0)) if co == 'GST' else 0.0
        gst_kind = request.form.get('gst_kind', 'CGST-SGST')
        gst_amt = float(round2(to_dec(sub) * to_dec(gst_rate) / to_dec(100))) if gst_rate > 0 else 0.0
        if gst_amt > 0 and gst_kind == 'IGST':
            cgst_v = sgst_v = 0.0
            igst_v = gst_amt
        else:
            cgst_v = float(round2(to_dec(gst_amt) / to_dec(2)))
            sgst_v = float(round2(to_dec(gst_amt) - to_dec(cgst_v)))
            igst_v = 0.0
        cess_val = float(round2(request.form.get('cess', 0) or 0)) if co == 'GST' else 0.0
        other_c = float(round2(request.form.get('other_charges', 0) or 0))
        grand = float(round2(to_dec(sub) + to_dec(gst_amt) + to_dec(cess_val) + to_dec(other_c)))
        paid_now = float(round2(request.form.get('paid_amount', 0) or 0))
        due = float(round2(max(to_dec(0), to_dec(grand) - to_dec(paid_now))))

        stock_item_id = request.form.get('stock_item_id')
        stock_item_id = int(stock_item_id) if stock_item_id else None
        stock_qty = float(round2(request.form.get('stock_qty', 0) or 0))
        eff_qty = qty if qty > 0 else (stock_qty if stock_qty > 0 else 1.0)
        eff_rate = rate_val if rate_val > 0 else (float(round2(to_dec(sub) / to_dec(eff_qty))) if eff_qty > 0 else sub)
        sup_obj = Supplier.query.get(sup_id)
        default_state = (services.get_book_profile(co) or {}).get('state') or 'Maharashtra'
        state_sup = request.form.get('state_of_supply', '').strip() or (sup_obj.state if sup_obj and sup_obj.state else default_state)
        hsn_sac = request.form.get('hsn_sac', '').strip()

        p_no = services.get_next_sequence(f"PUR-{co[0]}", Purchase, Purchase.purchase_no)
        pur = Purchase(
            purchase_no=p_no, company_id=co, supplier_id=sup_id, purchase_date=p_date,
            bill_ref=request.form.get('bill_ref', '').strip(),
            description=request.form.get('description', '').strip(),
            subtotal=sub, gst_rate=gst_rate, cgst=cgst_v, sgst=sgst_v, igst=igst_v,
            gst_amount=gst_amt, cess=cess_val, hsn_sac=hsn_sac,
            quantity=eff_qty, rate=eff_rate, state_of_supply=state_sup,
            other_charges=other_c, grand_total=grand,
            paid_amount=paid_now, due_amount=due,
            stock_item_id=stock_item_id, stock_qty=stock_qty,
            notes=request.form.get('notes', '').strip()
        )
        db.session.add(pur)
        db.session.flush()

        if stock_item_id and stock_qty > 0:
            cost_excl_gst = float(round2(to_dec(sub) + to_dec(other_c)))
            unit_cost = float(round2(to_dec(cost_excl_gst) / to_dec(stock_qty)))
            db.session.add(StockTransaction(
                company_id=co,
                stock_item_id=stock_item_id,
                txn_type='IN',
                quantity=stock_qty,
                unit_cost=unit_cost,
                cost_amount=cost_excl_gst,
                source='PURCHASE',
                ref_id=pur.id,
                notes=f"Auto Stock-IN from {p_no}",
                txn_date=p_date
            ))

        services.log_audit("ADD_PURCHASE", "Purchase", p_no, f"Book:{co}, Total Rs.{grand}, StockQty: {stock_qty}")
        db.session.commit()
        flash(f"Purchase {p_no} recorded" + (" & Stock-IN updated!" if stock_item_id and stock_qty > 0 else "!"), "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving purchase: {str(e)}", "danger")
    return redirect(url_for('extra.suppliers_list'))


def _serialize_stock_meta(items):
    out = []
    for it in items:
        m = services.get_stock_item_metrics(it)
        out.append({
            "id": it.id,
            "name": it.name,
            "stock_type": m["stock_type"],
            "category": it.category or "",
            "specification": getattr(it, "specification", "") or "",
            "unit": m["stock_unit"],
            "thickness_mm": float(it.thickness_mm or 0),
            "sheet_width_ft": float(it.sheet_width_ft or 0),
            "sheet_length_ft": float(it.sheet_length_ft or 0),
            "roll_width_m": float(it.roll_width_m or 0),
            "roll_length_m": float(it.roll_length_m or 0),
            "pack_size_ltr": float(getattr(it, "pack_size_ltr", 1) or 1),
            "unit_price": float(getattr(it, "unit_price", 0) or 0),
            "purchase_rate": float(it.purchase_rate or 0),
            "min_stock": float(it.min_stock or 0),
            "roll_gap_inches": float(it.roll_gap_inches or 0),
            "hsn_sac": it.hsn_sac or "",
            "gst_rate": float(it.gst_rate if it.gst_rate is not None else 18),
            "balance": m["balance"],
        })
    return out


def _upsert_stock_from_purchase_line(co, row, gst_enabled=True):
    """Creates/updates StockItem from a Purchase Stock-Entry row and returns (StockItem, calc_dict)."""
    stype = (row.get('stock_type') or 'Roll').strip().title()
    if stype not in ('Roll', 'Sheet', 'Piece', 'Liquid'):
        stype = 'Roll'
    default_unit = 'Sheet' if stype == 'Sheet' else ('Piece' if stype == 'Piece' else ('Litre' if stype == 'Liquid' else 'Sq.ft.'))
    unit = (row.get('unit') or default_unit).strip() or default_unit
    name = (row.get('name') or '').strip()
    it_id = int(row.get('stock_item_id') or 0)
    cand_by_id = StockItem.query.get(it_id) if it_id > 0 else None
    if not name and cand_by_id:
        name = cand_by_id.name
    if not name:
        raise ValueError("Please select an existing item or enter a new Item Name.")

    if stype == 'Roll':
        rw_unit = (row.get('roll_width_unit') or 'ft').strip().lower()
        rl_unit = (row.get('roll_length_unit') or 'm').strip().lower()
        rw_raw = float(round2(row.get('roll_width_ft', 0) or row.get('roll_width', 0) or 0))
        rw_m_val = float(round2(row.get('roll_width_m', 0) or 0))
        if rw_unit == 'sqf':
            rw_ft_val = 0.0
            rw_m_val = 0.0
        elif rw_unit == 'm':
            if rw_m_val <= 0 and rw_raw > 0:
                rw_m_val = rw_raw
            rw_ft_val = round(rw_m_val * 3.28084, 2) if rw_m_val > 0 else 0.0
        elif rw_unit == 'in':
            rw_ft_val = round(rw_raw / 12.0, 4) if rw_raw > 0 else 0.0
            rw_m_val = round(rw_ft_val / 3.28084, 4) if rw_ft_val > 0 else 0.0
        else:
            rw_ft_val = rw_raw
            if rw_m_val <= 0 and rw_ft_val > 0:
                rw_m_val = round(rw_ft_val / 3.28084, 4)
            elif rw_ft_val <= 0 and rw_m_val > 0:
                rw_ft_val = round(rw_m_val * 3.28084, 2)

        rl_raw = float(round2(row.get('roll_length_m', 0) or row.get('roll_length', 0) or 0))
        if rw_unit == 'sqf':
            rl_m_val = 0.0
            rl_ft_val = 0.0
        elif rl_unit == 'ft':
            rl_ft_val = rl_raw
            rl_m_val = round(rl_ft_val / 3.28084, 4) if rl_ft_val > 0 else 0.0
        elif rl_unit == 'in':
            rl_ft_val = round(rl_raw / 12.0, 4) if rl_raw > 0 else 0.0
            rl_m_val = round(rl_ft_val / 3.28084, 4) if rl_ft_val > 0 else 0.0
        else:
            rl_m_val = rl_raw
            rl_ft_val = round(rl_m_val * 3.28084, 4) if rl_m_val > 0 else 0.0
        gap_in = float(round2(row.get('roll_gap_inches', 2) or 0))
    else:
        rw_unit = 'ft'
        rl_unit = 'm'
        rw_raw = 0.0
        rl_raw = 0.0
        rw_ft_val = 0.0
        rw_m_val = 0.0
        rl_m_val = 0.0
        rl_ft_val = 0.0
        gap_in = 0.0

    sh_unit = (row.get('sheet_unit') or 'ft').strip().lower()
    sh_w_raw = float(round2(row.get('sheet_width_ft', 0) or 0))
    sh_l_raw = float(round2(row.get('sheet_length_ft', 0) or 0))
    if stype == 'Sheet':
        if sh_unit == 'in':
            sw_ft = float(round2(to_dec(sh_w_raw) / to_dec(12)))
            sl_ft = float(round2(to_dec(sh_l_raw) / to_dec(12)))
        elif sh_unit == 'm':
            sw_ft = float(round2(to_dec(sh_w_raw) * to_dec('3.28084')))
            sl_ft = float(round2(to_dec(sh_l_raw) * to_dec('3.28084')))
        elif sh_unit == 'sqf':
            sw_ft = float(round2(to_dec(sh_w_raw)))
            sl_ft = 1.0 if sw_ft > 0 else 0.0
        else:
            sw_ft = sh_w_raw
            sl_ft = sh_l_raw
    else:
        sw_ft = 0.0
        sl_ft = 0.0
    th_mm = float(round2(row.get('thickness_mm', 0) or 0)) if stype == 'Sheet' else 0.0
    pack_ltr = max(0.01, float(round2(row.get('pack_size_ltr', 1) or 1))) if stype == 'Liquid' else 1.0
    pack_qty = float(round2(row.get('qty', 0) or row.get('opening_pack_qty', 0) or 0))
    if pack_qty <= 0:
        raise ValueError(f"Quantity for '{name}' must be greater than zero.")

    unit_price_in = float(round2(row.get('unit_price', 0) or 0))
    price_per = (row.get('price_per') or 'roll').strip().lower()
    gst_pct = float(round2(row.get('gst_rate', 18) or 0)) if gst_enabled else 0.0
    hsn_val = (row.get('hsn_sac') or '').strip()
    min_stock = float(round2(row.get('min_stock', 200 if stype == 'Roll' else 10) or 0))
    spec_in = (row.get('specification') or '').strip()
    cat_default = {'Roll': 'Flex Roll', 'Sheet': 'Sheet Stock', 'Piece': 'Piece', 'Liquid': 'Ink Stock'}.get(stype, 'Flex Roll')
    cat_val = (row.get('category') or '').strip() or cat_default

    area_one = 0.0
    if stype == 'Roll':
        if rw_unit == 'sqf':
            if rw_raw <= 0:
                raise ValueError(f"Enter valid Sq.Ft per Roll for '{name}'.")
            area_one = float(round2(rw_raw))
        else:
            if rw_m_val <= 0 or rl_m_val <= 0:
                raise ValueError(f"Enter valid Roll Width & Length for '{name}'.")
            if rw_unit == 'm' and rl_unit == 'm':
                area_one = float(round(float(to_dec(rw_m_val) * to_dec(rl_m_val) * to_dec('10.76391'))))
            else:
                area_one = float(round2(to_dec(rw_ft_val) * to_dec(rl_ft_val)))
        native_qty = float(round2(to_dec(area_one) * to_dec(pack_qty)))
        if price_per == 'sqf':
            unit_cost = unit_price_in
            roll_price = float(round2(to_dec(unit_cost) * to_dec(area_one)))
        else:
            roll_price = unit_price_in
            unit_cost = float(round2(to_dec(roll_price) / to_dec(area_one))) if area_one > 0 else 0.0
        line_sub = float(round2(to_dec(native_qty) * to_dec(unit_cost))) if price_per == 'sqf' else float(round2(to_dec(roll_price) * to_dec(pack_qty)))
        if not spec_in:
            if rw_unit == 'sqf':
                spec_in = f"{area_one:g} sq.ft / Roll"
            elif rw_unit == 'm' and rl_unit == 'm':
                spec_in = f"{rw_m_val:g} M x {rl_m_val:g} M"
            else:
                w_lbl = f"{rw_raw:g} {rw_unit}"
                l_lbl = f"{rl_raw:g} {'Mtr' if rl_unit == 'm' else rl_unit}"
                spec_in = f"{w_lbl} x {l_lbl}"
        stored_unit_price = roll_price
    elif stype == 'Sheet':
        area_sh = float(round2(to_dec(sw_ft) * to_dec(sl_ft)))
        native_qty = pack_qty
        if price_per == 'sqf' and area_sh > 0:
            unit_cost = float(round2(to_dec(unit_price_in) * to_dec(area_sh)))
        else:
            unit_cost = unit_price_in
        line_sub = float(round2(to_dec(pack_qty) * to_dec(unit_cost)))
        if not spec_in:
            if sh_unit == 'sqf' and sh_w_raw > 0:
                spec_in = f"{sh_w_raw:g} sq.ft" + (f" ({th_mm:g} MM)" if th_mm > 0 else "")
            elif th_mm > 0:
                spec_in = f"{th_mm:g} MM"
        stored_unit_price = unit_cost
    elif stype == 'Liquid':
        native_qty = float(round2(to_dec(pack_qty) * to_dec(pack_ltr)))
        unit_cost = float(round2(to_dec(unit_price_in) / to_dec(pack_ltr))) if pack_ltr > 0 else 0.0
        line_sub = float(round2(to_dec(pack_qty) * to_dec(unit_price_in)))
        stored_unit_price = unit_price_in
    else:
        native_qty = pack_qty
        unit_cost = unit_price_in
        line_sub = float(round2(to_dec(pack_qty) * to_dec(unit_price_in)))
        stored_unit_price = unit_price_in

    line_gst = float(round2(to_dec(line_sub) * to_dec(gst_pct) / to_dec(100))) if gst_pct > 0 else 0.0

    def _stock_size_matches(cand):
        if not cand or not cand.is_active:
            return False
        if (cand.stock_type or '').strip().title() != stype:
            return False
        if stype == 'Roll':
            cw = float(cand.roll_width_m or 0)
            cl = float(cand.roll_length_m or 0)
            if cw <= 0 and cl <= 0:
                return True
            if rw_unit == 'sqf':
                cspec = (cand.specification or '').strip().lower()
                return cspec.startswith(f"{rw_raw:g} sq.ft") or abs((cw * cl * 10.76391) - area_one) < 1.0
            return abs(cw - rw_m_val) <= 0.08 and abs(cl - rl_m_val) <= 0.35
        if stype == 'Sheet':
            cw = float(cand.sheet_width_ft or 0)
            cl = float(cand.sheet_length_ft or 0)
            if cw <= 0 and cl <= 0:
                return True
            return abs(cw - sw_ft) <= 0.1 and abs(cl - sl_ft) <= 0.1
        if stype == 'Liquid':
            return abs(float(getattr(cand, 'pack_size_ltr', 1) or 1) - pack_ltr) <= 0.05
        return True

    it = cand_by_id if (cand_by_id and _stock_size_matches(cand_by_id)) else None
    if not it and name:
        cands = StockItem.query.filter(
            db.func.lower(StockItem.name) == name.lower(),
            StockItem.stock_type == stype,
            StockItem.is_active == True
        ).order_by(StockItem.id.asc()).all()
        for c in cands:
            if _stock_size_matches(c):
                it = c
                break

    if not it:
        it = StockItem(
            company_id=co,
            name=name,
            stock_type=stype,
            category=cat_val,
            specification=spec_in,
            unit=unit,
            thickness_mm=th_mm,
            sheet_width_ft=sw_ft,
            sheet_length_ft=sl_ft,
            roll_width_m=rw_m_val,
            roll_length_m=rl_m_val,
            pack_size_ltr=pack_ltr,
            opening_pack_qty=0.0,
            unit_price=stored_unit_price,
            opening_qty=0.0,
            purchase_rate=unit_cost,
            min_stock=min_stock,
            roll_gap_inches=gap_in,
            hsn_sac=hsn_val,
            gst_rate=gst_pct,
        )
        db.session.add(it)
        db.session.flush()
    else:
        if stored_unit_price > 0:
            it.unit_price = stored_unit_price
        if unit_cost > 0:
            it.purchase_rate = unit_cost
        if hsn_val:
            it.hsn_sac = hsn_val
        if gst_pct >= 0:
            it.gst_rate = gst_pct
        if spec_in and not it.specification:
            it.specification = spec_in
        if stype == 'Roll' and rw_m_val > 0 and rl_m_val > 0:
            it.roll_width_m = rw_m_val
            it.roll_length_m = rl_m_val

    return it, {
        "stype": stype,
        "pack_qty": pack_qty,
        "native_qty": native_qty,
        "area_one": area_one,
        "w_ft": rw_ft_val,
        "w_m": rw_m_val,
        "l_m": rl_m_val,
        "unit_cost": unit_cost,
        "line_sub": line_sub,
        "line_gst": line_gst,
        "gst_pct": gst_pct,
        "hsn": hsn_val or (it.hsn_sac or ''),
        "spec": spec_in,
    }


@extra_bp.route('/purchases')
def purchases_page():
    co = services.get_active_company_id()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    sup_meta = {
        s.id: {
            "payable": services.get_supplier_ledger(s.id, company_id=co).get("payable_balance", 0.0),
            "gstin": s.gstin or "",
            "state": s.state or "Maharashtra",
        }
        for s in suppliers
    }
    purchases = Purchase.query.filter_by(company_id=co).order_by(Purchase.id.desc()).limit(50).all()
    stock_items = StockItem.query.filter_by(is_active=True).order_by(StockItem.name.asc()).all()
    stock_meta_json = json.dumps(_serialize_stock_meta(stock_items))
    return render_template(
        'purchases/list.html',
        suppliers=suppliers,
        sup_meta_json=json.dumps(sup_meta),
        purchases=purchases,
        stock_items=stock_items,
        stock_meta_json=stock_meta_json,
        today=date.today().strftime('%Y-%m-%d'),
    )


@extra_bp.route('/purchases/save-with-stock', methods=['POST'])
def save_purchase_with_stock():
    try:
        co = (request.form.get('book_id') or services.get_active_company_id() or 'CASH').strip().upper()
        if co not in ('CASH', 'GST'):
            co = services.get_active_company_id()
        sup_id = int(request.form.get('supplier_id'))
        sup_obj = Supplier.query.get_or_404(sup_id)
        p_date_str = request.form.get('purchase_date', '').strip()
        p_date = datetime.strptime(p_date_str, '%Y-%m-%d').date() if p_date_str else date.today()
        bill_ref = request.form.get('bill_ref', '').strip()
        gst_kind = (request.form.get('gst_kind') or 'CGST-SGST').strip().upper()
        default_state = (services.get_book_profile(co) or {}).get('state') or 'Maharashtra'
        state_sup = request.form.get('state_of_supply', '').strip() or (sup_obj.state or default_state)
        other_c = float(round2(request.form.get('other_charges', 0) or 0))
        disc_in = float(round2(request.form.get('discount', 0) or 0))
        round_off_in = float(round2(request.form.get('round_off', 0) or 0))
        auto_round_off = (request.form.get('auto_round_off') in ('1', 'on', 'true'))
        paid_now = float(round2(request.form.get('paid_amount', 0) or 0))
        notes = request.form.get('notes', '').strip()

        raw_rows = json.loads(request.form.get('purchase_items_json', '[]') or '[]')
        if not raw_rows:
            raw_rows = [{
                "stock_item_id": request.form.get('stock_item_id') or 0,
                "name": request.form.get('name', '').strip(),
                "stock_type": request.form.get('stock_type', 'Roll'),
                "category": request.form.get('category', ''),
                "specification": request.form.get('specification', ''),
                "unit": request.form.get('unit', ''),
                "roll_width_ft": request.form.get('roll_width_ft', 0),
                "roll_width_unit": request.form.get('roll_width_unit', 'ft'),
                "roll_length_m": request.form.get('roll_length_m', 0),
                "roll_length_unit": request.form.get('roll_length_unit', 'm'),
                "roll_gap_inches": request.form.get('roll_gap_inches', 2),
                "sheet_width_ft": request.form.get('sheet_width_ft', 0),
                "sheet_length_ft": request.form.get('sheet_length_ft', 0),
                "sheet_unit": request.form.get('sheet_unit', 'ft'),
                "thickness_mm": request.form.get('thickness_mm', 0),
                "pack_size_ltr": request.form.get('pack_size_ltr', 1),
                "qty": request.form.get('opening_pack_qty', 0) or request.form.get('qty', 0),
                "unit_price": request.form.get('unit_price', 0),
                "price_per": request.form.get('price_per', 'roll'),
                "gst_rate": request.form.get('gst_rate', 18),
                "hsn_sac": request.form.get('hsn_sac', ''),
                "min_stock": request.form.get('min_stock', 200),
            }]

        gst_enabled = (co == 'GST')
        resolved_lines = []
        sub_tot = to_dec(0)
        gst_tot = to_dec(0)
        total_native_qty = to_dec(0)
        hsn_set = set()
        desc_parts = []
        gst_rates_seen = []

        for r in raw_rows:
            it, calc = _upsert_stock_from_purchase_line(co, r, gst_enabled=gst_enabled)
            resolved_lines.append((it, calc))
            sub_tot += to_dec(calc["line_sub"])
            gst_tot += to_dec(calc["line_gst"])
            total_native_qty += to_dec(calc["native_qty"])
            if calc["hsn"]:
                hsn_set.add(calc["hsn"])
            gst_rates_seen.append(calc["gst_pct"])
            desc_parts.append(f"{it.name} ({calc['pack_qty']:g} {calc['stype']})")

        sub_val = float(round2(max(to_dec(0), sub_tot - to_dec(disc_in))))
        gst_val = float(round2(gst_tot)) if gst_enabled else 0.0
        if gst_val > 0 and gst_kind == 'IGST':
            cgst_v = sgst_v = 0.0
            igst_v = gst_val
        else:
            cgst_v = float(round2(to_dec(gst_val) / to_dec(2)))
            sgst_v = float(round2(to_dec(gst_val) - to_dec(cgst_v)))
            igst_v = 0.0
        eff_gst_pct = round(sum(gst_rates_seen) / len(gst_rates_seen), 2) if (gst_enabled and gst_rates_seen) else 0.0
        raw_grand = to_dec(sub_val) + to_dec(gst_val) + to_dec(other_c)
        if auto_round_off:
            round_off_in = float(round2(to_dec(round(float(raw_grand))) - raw_grand))
        grand_tot = float(round2(max(to_dec(0), raw_grand + to_dec(round_off_in))))
        due_val = float(round2(max(to_dec(0), to_dec(grand_tot) - to_dec(paid_now))))

        p_no = services.get_next_sequence(f"PUR-{co[0]}", Purchase, Purchase.purchase_no)
        first_it, _ = resolved_lines[0]
        pur = Purchase(
            purchase_no=p_no,
            company_id=co,
            supplier_id=sup_id,
            purchase_date=p_date,
            bill_ref=bill_ref or p_no,
            description=", ".join(desc_parts)[:250],
            subtotal=sub_val,
            gst_rate=eff_gst_pct,
            cgst=cgst_v,
            sgst=sgst_v,
            igst=igst_v,
            gst_amount=gst_val,
            cess=0.0,
            hsn_sac=", ".join(sorted(hsn_set))[:30],
            quantity=float(round2(total_native_qty)),
            rate=float(round2(sub_tot / total_native_qty)) if total_native_qty > 0 else 0.0,
            state_of_supply=state_sup,
            other_charges=other_c,
            grand_total=grand_tot,
            paid_amount=paid_now,
            due_amount=due_val,
            stock_item_id=first_it.id,
            stock_qty=float(round2(total_native_qty)),
            notes=notes or f"{len(resolved_lines)} item(s) auto-stocked",
        )
        db.session.add(pur)
        db.session.flush()

        ts_suffix = datetime.now().strftime("%y%m%d%H%M")
        affected_ids = set()
        for idx, (it, calc) in enumerate(resolved_lines, start=1):
            db.session.add(StockTransaction(
                company_id=it.company_id or co,
                stock_item_id=it.id,
                txn_type='IN',
                quantity=calc["native_qty"],
                unit_cost=calc["unit_cost"],
                cost_amount=calc["line_sub"],
                source='PURCHASE',
                ref_id=pur.id,
                ref_no=bill_ref or p_no,
                notes=f"{sup_obj.name} | {calc['pack_qty']:g} × {calc['spec'] or it.name}",
                txn_date=p_date,
            ))
            if calc["stype"] == 'Roll' and calc["area_one"] > 0 and int(calc["pack_qty"]) >= 1:
                n_rolls = max(1, int(round(calc["pack_qty"])))
                per_roll_amt = float(round2(to_dec(calc["line_sub"]) / to_dec(n_rolls)))
                for r_i in range(1, n_rolls + 1):
                    db.session.add(PhysicalRoll(
                        company_id=it.company_id or co,
                        roll_no=f"{(bill_ref or p_no)}-{ts_suffix[-4:]}-{idx}-{r_i}",
                        received_date=p_date,
                        supplier_name=sup_obj.name,
                        dc_bill_no=bill_ref or p_no,
                        stock_item_id=it.id,
                        width_ft=calc["w_ft"],
                        original_length_m=calc["l_m"],
                        remaining_length_m=calc["l_m"],
                        qty_rolls=1,
                        area_sqft=calc["area_one"],
                        rate_per_sqft=calc["unit_cost"],
                        amount=per_roll_amt,
                        notes=calc["spec"] or it.name,
                    ))
            affected_ids.add(it.id)

        db.session.flush()
        for sid in affected_ids:
            services.sync_physical_rolls_remaining(sid)

        services.log_audit("PURCHASE_WITH_STOCK", "Purchase", p_no, f"Supplier:{sup_obj.name}, {len(resolved_lines)} item(s), Grand Rs.{grand_tot:,.2f}")
        db.session.commit()
        flash(f"Purchase {p_no} saved & {len(resolved_lines)} stock item(s) automatically updated in Stock!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving purchase: {str(e)}", "danger")
    return redirect(url_for('extra.purchases_page'))


@extra_bp.route('/supplier-payments/add', methods=['POST'])
def add_supplier_payment():
    try:
        co = services.get_active_company_id()
        sup_id = int(request.form.get('supplier_id'))
        amount = float(round2(request.form.get('amount', 0) or 0))
        if amount <= 0:
            raise ValueError("Payment amount must be greater than zero.")
        p_date_str = request.form.get('payment_date', '')
        p_date = datetime.strptime(p_date_str, '%Y-%m-%d').date() if p_date_str else date.today()
        sp = SupplierPayment(
            company_id=co,
            supplier_id=sup_id,
            payment_date=p_date,
            amount=amount,
            payment_mode=request.form.get('payment_mode', 'Cash'),
            reference_no=request.form.get('reference_no', '').strip(),
            notes=request.form.get('notes', '').strip()
        )
        db.session.add(sp)
        services.log_audit("SUPPLIER_PAYMENT", "Supplier", sup_id, f"Book:{co}, Paid Rs.{amount}")
        db.session.commit()
        flash(f"Supplier payment of Rs.{amount:,.2f} recorded!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error: {str(e)}", "danger")
    return redirect(url_for('extra.suppliers_list'))


@extra_bp.route('/suppliers/<int:sup_id>/ledger')
def supplier_ledger(sup_id):
    co = request.args.get('company_id') or services.get_active_company_id()
    data = services.get_supplier_ledger(sup_id, company_id=co)
    if not data:
        flash("Supplier not found.", "danger")
        return redirect(url_for('extra.suppliers_list'))
    return render_template('suppliers/ledger.html', data=data, ledger_book=co)


@extra_bp.route('/purchases/<int:pur_id>/delete', methods=['POST'])
def delete_purchase(pur_id):
    try:
        p_no = services.delete_purchase_permanently(pur_id)
        db.session.commit()
        flash(f"Purchase {p_no} deleted permanently and added stock reversed.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.purchases_page'))


@extra_bp.route('/suppliers/<int:sup_id>/delete', methods=['POST'])
def delete_supplier(sup_id):
    try:
        sname = services.delete_supplier_permanently(sup_id)
        db.session.commit()
        flash(f"Supplier '{sname}' and all linked purchases/payments deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(url_for('extra.suppliers_list'))


@extra_bp.route('/suppliers/payment/<int:sp_id>/delete', methods=['POST'])
def delete_supplier_payment(sp_id):
    try:
        amt = services.delete_supplier_payment_permanently(sp_id)
        db.session.commit()
        flash(f"Supplier payment of Rs.{amt:,.2f} deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.suppliers_list'))


# =========================================================
# 9. STOCK & ROLL MANAGEMENT (Full Roll/Sheet/Piece/Liquid Inventory)
# =========================================================
@extra_bp.route('/stock')
def stock_page():
    items = StockItem.query.filter_by(is_active=True).order_by(StockItem.id.desc()).all()
    stock_rows = []
    roll_rows = []
    sheet_rows = []
    piece_rows = []
    ink_rows = []
    roll_items = []
    total_valuation = 0.0
    low_count = 0
    low_names = []
    roll_count = sheet_count = piece_count = liquid_count = 0
    roll_total_sqft = sheet_total_sqft = piece_total_qty = liquid_total_ltr = 0.0

    for it in items:
        m = services.get_stock_item_metrics(it)
        total_valuation += m['valuation']
        if m['is_low']:
            low_count += 1
            low_names.append(it.name)
        stype = m['stock_type']

        # Client-exact display fields (Specification, Size, Pack QTY, Price, GST, Cost, Total Stock)
        gst_pct = float(it.gst_rate if it.gst_rate is not None else 18.0)
        w_ft = round(float(it.roll_width_m or 0) * 3.28084, 2) if (it.roll_width_m or 0) > 0 else 0.0
        l_m = float(it.roll_length_m or 0)
        pack_ltr = float(getattr(it, 'pack_size_ltr', 1.0) or 1.0)
        stored_unit_price = float(getattr(it, 'unit_price', 0.0) or 0.0)
        spec_val = (getattr(it, 'specification', '') or '').strip()

        if stype == 'Roll':
            roll_count += 1
            roll_total_sqft += float(m['available_sqft'] or 0.0)
            roll_items.append(it)
            rw_m_exact = float(it.roll_width_m or 0)
            use_metric_area = rw_m_exact > 0 and l_m > 0 and abs(w_ft - round(w_ft)) > 0.08
            one_area = round(rw_m_exact * l_m * 10.76391) if use_metric_area else (round(w_ft * l_m * 3.28084, 2) if (w_ft > 0 and l_m > 0) else 0.0)
            if not spec_val:
                spec_val = f"{rw_m_exact:g}M × {l_m:g}M" if use_metric_area else (f"{w_ft:g} ft x {l_m:g} Mtr" if (w_ft > 0 and l_m > 0) else m['spec'])
            size_disp = f"{rw_m_exact:g} M ({w_ft:g}ft)" if use_metric_area else (f"{w_ft:g} ft" if w_ft > 0 else "—")
            unit_disp = f"{l_m:g} MTR" if l_m > 0 else m['stock_unit']
            qty_disp = round(float(m['balance'] or 0) / one_area, 2) if one_area > 0 else float(getattr(it, 'opening_pack_qty', 0) or 1)
            wavg_val = float(m['weighted_avg_cost'])
            if stored_unit_price > 0:
                unit_price = stored_unit_price
            elif wavg_val >= 200:
                # Safety guard: prevent full-roll rate * area exploding into crores
                unit_price = wavg_val
            else:
                unit_price = round(wavg_val * one_area, 2) if one_area > 0 else wavg_val
            base_total = round(unit_price * max(qty_disp, 1.0 if unit_price > 0 else 0.0), 2) if qty_disp > 0 else unit_price
            total_stock_disp = f"{m['balance']:,.2f}"
        elif stype == 'Sheet':
            sheet_count += 1
            sheet_total_sqft += float(m['available_sqft'] or 0.0)
            sw = float(it.sheet_width_ft or 0)
            sl = float(it.sheet_length_ft or 0)
            th = float(it.thickness_mm or 0)
            if not spec_val:
                spec_val = f"{th:g} MM" if th > 0 else "Sheet"
            size_disp = f"{sw:g} × {sl:g}" if (sw > 0 and sl > 0) else "—"
            unit_disp = "sq.ft"
            qty_disp = round(float(m['balance'] or 0), 2)
            unit_price = stored_unit_price if stored_unit_price > 0 else float(m['weighted_avg_cost'])
            base_total = round(unit_price * qty_disp, 2) if qty_disp > 0 else unit_price
            total_stock_disp = f"{float(m['available_sqft'] or 0):,.2f} sq.ft"
        elif stype == 'Liquid':
            liquid_count += 1
            liquid_total_ltr += max(0.0, float(m['balance'] or 0.0))
            if not spec_val:
                spec_val = it.category or "Ink"
            size_disp = f"{pack_ltr:g} Ltr"
            unit_disp = f"{pack_ltr:g} Ltr"
            qty_disp = round(float(m['balance'] or 0) / pack_ltr, 2) if pack_ltr > 0 else float(m['balance'] or 0)
            unit_price = stored_unit_price if stored_unit_price > 0 else round(float(m['weighted_avg_cost']) * pack_ltr, 2)
            base_total = round(unit_price * qty_disp, 2) if qty_disp > 0 else unit_price
            total_stock_disp = f"{float(m['balance'] or 0):,.2f} ltr"
        else:
            piece_count += 1
            piece_total_qty += max(0.0, float(m['balance'] or 0.0))
            if not spec_val:
                spec_val = "—"
            size_disp = "—"
            unit_disp = m['stock_unit']
            qty_disp = round(float(m['balance'] or 0), 2)
            unit_price = stored_unit_price if stored_unit_price > 0 else float(m['weighted_avg_cost'])
            base_total = round(unit_price * qty_disp, 2) if qty_disp > 0 else unit_price
            total_stock_disp = f"{qty_disp:g}"

        gst_amt = round(base_total * (gst_pct / 100.0), 2)
        total_cost_incl = round(base_total + gst_amt, 2)

        row_dict = {
            "item": it, **m,
            "spec_disp": spec_val,
            "size_disp": size_disp,
            "unit_disp": unit_disp,
            "qty_disp": qty_disp,
            "unit_price": unit_price,
            "gst_amt": gst_amt,
            "total_cost_incl": total_cost_incl,
            "total_stock_disp": total_stock_disp,
        }
        stock_rows.append(row_dict)
        if stype == 'Roll':
            roll_rows.append(row_dict)
        elif stype == 'Sheet':
            sheet_rows.append(row_dict)
        elif stype == 'Liquid':
            ink_rows.append(row_dict)
        else:
            piece_rows.append(row_dict)

    mappings = RollMediaMapping.query.order_by(RollMediaMapping.id.desc()).all()
    flex_medias = MediaMaster.query.filter_by(is_active=True).order_by(MediaMaster.category.asc(), MediaMaster.name.asc()).all()
    suppliers = Supplier.query.order_by(Supplier.name.asc()).all()
    recent_txns = StockTransaction.query.order_by(StockTransaction.id.desc()).limit(100).all()
    purchase_txns = StockTransaction.query.filter(
        StockTransaction.source.in_(['PURCHASE', 'PURCHASE_ROLL_BILL'])
    ).order_by(StockTransaction.id.desc()).limit(60).all()
    invoice_txns = StockTransaction.query.filter(
        StockTransaction.source.in_(['ORDER_AUTO', 'CREDIT_WORK_AUTO', 'INVOICE_CONSUMPTION', 'WALKIN_RETAIL'])
    ).order_by(StockTransaction.id.desc()).limit(60).all()
    physical_rolls = PhysicalRoll.query.order_by(PhysicalRoll.id.desc()).limit(120).all()

    stock_items_json = json.dumps([
        {
            "id": r["item"].id,
            "name": r["item"].name,
            "stock_type": r["stock_type"],
            "category": r["item"].category or "",
            "specification": getattr(r["item"], "specification", "") or "",
            "unit": r["stock_unit"],
            "thickness_mm": float(r["item"].thickness_mm or 0),
            "sheet_width_ft": float(r["item"].sheet_width_ft or 0),
            "sheet_length_ft": float(r["item"].sheet_length_ft or 0),
            "roll_width_m": float(r["item"].roll_width_m or 0),
            "roll_length_m": float(r["item"].roll_length_m or 0),
            "pack_size_ltr": float(getattr(r["item"], "pack_size_ltr", 1) or 1),
            "opening_pack_qty": float(getattr(r["item"], "opening_pack_qty", 0) or 0),
            "qty_disp": float(r.get("qty_disp", 0) or 0),
            "unit_price": float(getattr(r["item"], "unit_price", 0) or 0),
            "opening_qty": float(r["item"].opening_qty or 0),
            "purchase_rate": float(r["item"].purchase_rate or 0),
            "min_stock": float(r["item"].min_stock or 0),
            "roll_gap_inches": float(r["item"].roll_gap_inches or 0),
            "hsn_sac": r["item"].hsn_sac or "",
            "gst_rate": float(r["item"].gst_rate if r["item"].gst_rate is not None else 18),
            "balance": r["balance"],
            "area_per_sheet": r["area_per_sheet"],
        }
        for r in stock_rows
    ])

    active_tab = request.args.get('tab', 'overview')
    return render_template(
        'stock/list.html',
        stock_rows=stock_rows,
        roll_rows=roll_rows,
        sheet_rows=sheet_rows,
        piece_rows=piece_rows,
        ink_rows=ink_rows,
        items=items,
        roll_items=roll_items,
        mappings=mappings,
        flex_medias=flex_medias,
        suppliers=suppliers,
        recent_txns=recent_txns,
        purchase_txns=purchase_txns,
        invoice_txns=invoice_txns,
        physical_rolls=physical_rolls,
        total_valuation=total_valuation,
        low_count=low_count,
        low_names=low_names,
        roll_count=roll_count,
        roll_total_sqft=roll_total_sqft,
        sheet_count=sheet_count,
        sheet_total_sqft=sheet_total_sqft,
        piece_count=piece_count,
        piece_total_qty=piece_total_qty,
        liquid_count=liquid_count,
        liquid_total_ltr=liquid_total_ltr,
        stock_items_json=stock_items_json,
        active_tab=active_tab,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/stock/item/add', methods=['POST'])
def add_stock_item():
    try:
        co = services.get_active_company_id()
        edit_id = request.form.get('edit_item_id', '').strip()
        name = request.form.get('name', '').strip()
        if not name:
            raise ValueError("Item Name is required.")
        stype = (request.form.get('stock_type') or 'Roll').strip().title()
        if stype not in ('Roll', 'Sheet', 'Piece', 'Liquid'):
            stype = 'Roll'
        default_unit = 'Sheet' if stype == 'Sheet' else ('Piece' if stype == 'Piece' else ('Litre' if stype == 'Liquid' else 'Sq.ft.'))
        unit = (request.form.get('unit') or default_unit).strip() or default_unit

        if stype == 'Roll':
            rw_unit = (request.form.get('roll_width_unit') or 'ft').strip().lower()
            rw_m_val = float(round2(request.form.get('roll_width_m', 0) or 0))
            rw_ft_val = float(round2(request.form.get('roll_width_ft', 0) or 0))
            if rw_unit == 'm':
                # roll_width_ft box holds Meter value when user toggles to Mtr, unless explicit roll_width_m > 0
                if rw_m_val <= 0 and rw_ft_val > 0:
                    rw_m_val = rw_ft_val
                rw_ft_val = round(rw_m_val * 3.28084, 2) if rw_m_val > 0 else 0.0
            else:
                if rw_m_val <= 0 and rw_ft_val > 0:
                    rw_m_val = round(rw_ft_val / 3.28084, 4)
                elif rw_ft_val <= 0 and rw_m_val > 0:
                    rw_ft_val = round(rw_m_val * 3.28084, 2)
            rl_m_val = float(round2(request.form.get('roll_length_m', 0) or 0))
        else:
            rw_unit = 'ft'
            rw_m_val = 0.0
            rw_ft_val = 0.0
            rl_m_val = 0.0

        sw_ft = float(round2(request.form.get('sheet_width_ft', 0) or 0)) if stype == 'Sheet' else 0.0
        sl_ft = float(round2(request.form.get('sheet_length_ft', 0) or 0)) if stype == 'Sheet' else 0.0
        th_mm = float(round2(request.form.get('thickness_mm', 0) or 0)) if stype == 'Sheet' else 0.0
        pack_ltr = max(0.01, float(round2(request.form.get('pack_size_ltr', 1) or 1))) if stype == 'Liquid' else 1.0
        pack_qty = float(round2(request.form.get('opening_pack_qty', 0) or 0))
        unit_price_in = float(round2(request.form.get('unit_price', 0) or 0))
        price_per = (request.form.get('price_per') or 'roll').strip().lower()
        p_rate_in = float(round2(request.form.get('purchase_rate', 0) or 0))
        op_qty_in = float(round2(request.form.get('opening_qty', 0) or 0))
        spec_in = (request.form.get('specification') or '').strip()

        # Derive native stock opening_qty & per-unit purchase_rate when client enters Pack QTY (1, 2, ...) + Roll/Sheet/Ink Price
        if pack_qty > 0:
            if stype == 'Roll' and rw_m_val > 0 and rl_m_val > 0:
                if rw_unit == 'm':
                    area_one = float(round(float(to_dec(rw_m_val) * to_dec(rl_m_val) * to_dec('10.76391'))))
                else:
                    area_one = float(round2(to_dec(rw_ft_val) * to_dec(rl_m_val) * to_dec('3.28084')))
                if op_qty_in <= 0:
                    op_qty_in = float(round2(to_dec(area_one) * to_dec(pack_qty)))
                if price_per == 'sqf' and unit_price_in > 0 and area_one > 0:
                    if p_rate_in <= 0:
                        p_rate_in = unit_price_in
                    unit_price_in = float(round2(to_dec(p_rate_in) * to_dec(area_one)))
                elif p_rate_in <= 0 and unit_price_in > 0 and area_one > 0:
                    p_rate_in = float(round2(to_dec(unit_price_in) / to_dec(area_one)))
                if not spec_in:
                    spec_in = f"{rw_m_val:g} M x {rl_m_val:g} M" if rw_unit == 'm' else f"{rw_ft_val:g} ft x {rl_m_val:g} Mtr"
            elif stype == 'Sheet':
                if op_qty_in <= 0:
                    op_qty_in = pack_qty
                if p_rate_in <= 0 and unit_price_in > 0:
                    p_rate_in = unit_price_in
                if not spec_in and th_mm > 0:
                    spec_in = f"{th_mm:g} MM"
            elif stype == 'Liquid':
                if op_qty_in <= 0:
                    op_qty_in = float(round2(to_dec(pack_qty) * to_dec(pack_ltr)))
                if p_rate_in <= 0 and unit_price_in > 0 and pack_ltr > 0:
                    p_rate_in = float(round2(to_dec(unit_price_in) / to_dec(pack_ltr)))
            else:
                if op_qty_in <= 0:
                    op_qty_in = pack_qty
                if p_rate_in <= 0 and unit_price_in > 0:
                    p_rate_in = unit_price_in

        cat_default = {'Roll': 'Flex Roll', 'Sheet': 'Sheet Stock', 'Piece': 'Piece', 'Liquid': 'Ink Stock'}.get(stype, 'Flex Roll')
        cat_val = (request.form.get('category') or '').strip() or cat_default

        # Safety guard: never allow accidental full-roll price (>=200) to be saved as per-Sq.Ft purchase_rate
        if stype == 'Roll' and p_rate_in >= 200:
            if rw_m_val > 0 and rl_m_val > 0:
                area_est = float(round2(to_dec(rw_m_val) * to_dec('3.28084') * to_dec(rl_m_val) * to_dec('3.28084')))
                if area_est > 10:
                    if unit_price_in <= 0:
                        unit_price_in = p_rate_in
                    p_rate_in = float(round2(to_dec(unit_price_in) / to_dec(area_est)))
                    if op_qty_in <= 10:
                        pack_qty = op_qty_in if op_qty_in > 0 else 1.0
                        op_qty_in = float(round2(to_dec(pack_qty) * to_dec(area_est)))
            else:
                raise ValueError(f"Per-Sq.Ft rate ₹{p_rate_in:,.2f} looks like a full roll price. Enter Roll Size & Length above so Per-Sq.Ft cost auto-calculates cleanly.")

        if edit_id and edit_id.isdigit():
            it = StockItem.query.get_or_404(int(edit_id))
            it.name = name
            it.stock_type = stype
            it.category = cat_val
            it.specification = spec_in
            it.unit = unit
            it.thickness_mm = th_mm
            it.sheet_width_ft = sw_ft
            it.sheet_length_ft = sl_ft
            it.roll_width_m = rw_m_val
            it.roll_length_m = rl_m_val
            it.pack_size_ltr = pack_ltr
            it.opening_pack_qty = pack_qty
            it.unit_price = unit_price_in
            it.opening_qty = op_qty_in
            it.purchase_rate = p_rate_in
            it.min_stock = float(round2(request.form.get('min_stock', 0) or 0))
            it.roll_gap_inches = float(round2(request.form.get('roll_gap_inches', 0) or 0)) if stype == 'Roll' else 0.0
            it.hsn_sac = request.form.get('hsn_sac', '').strip()
            it.gst_rate = float(round2(request.form.get('gst_rate', 18) or 0))
            db.session.flush()
            if request.form.get('from_quick_entry') == '1' or pack_qty > 0:
                cur_m = services.get_stock_item_metrics(it)
                diff_bal = float(round2(to_dec(op_qty_in) - to_dec(cur_m["balance"])))
                if abs(diff_bal) > 0.01:
                    db.session.add(StockTransaction(
                        company_id=it.company_id or co,
                        stock_item_id=it.id,
                        txn_type='ADJUST',
                        quantity=diff_bal,
                        unit_cost=0.0,
                        cost_amount=0.0,
                        source='QUICK_EDIT',
                        notes=f"Reconciled QTY to {pack_qty:g} ({op_qty_in:,.2f} {it.unit}) via Edit",
                        txn_date=date.today(),
                    ))
                    db.session.flush()
            services.sync_physical_rolls_remaining(it.id)
            services.log_audit("EDIT_STOCK_ITEM", "StockItem", it.name, f"Type:{stype}, Unit:{unit}, QTY:{pack_qty:g}")
            db.session.commit()
            flash(f"Updated stock item '{it.name}'!", "success")
        else:
            it = StockItem(
                company_id=co,
                name=name,
                stock_type=stype,
                category=cat_val,
                specification=spec_in,
                unit=unit,
                thickness_mm=th_mm,
                sheet_width_ft=sw_ft,
                sheet_length_ft=sl_ft,
                roll_width_m=rw_m_val,
                roll_length_m=rl_m_val,
                pack_size_ltr=pack_ltr,
                opening_pack_qty=pack_qty,
                unit_price=unit_price_in,
                opening_qty=op_qty_in,
                purchase_rate=p_rate_in,
                min_stock=float(round2(request.form.get('min_stock', 100) or 0)),
                roll_gap_inches=float(round2(request.form.get('roll_gap_inches', 0) or 0)) if stype == 'Roll' else 0.0,
                hsn_sac=request.form.get('hsn_sac', '').strip(),
                gst_rate=float(round2(request.form.get('gst_rate', 18) or 0)),
            )
            db.session.add(it)
            services.log_audit("ADD_STOCK_ITEM", "StockItem", it.name, f"Book:{co}, Type:{stype}, Opening {it.opening_qty} {it.unit}")
            db.session.commit()
            flash(f"Stock item '{it.name}' added ({it.opening_qty:,.2f} {it.unit})!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving stock item: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab=request.form.get('return_tab', 'overview')))


@extra_bp.route('/stock/item/<int:item_id>/quick-add-qty', methods=['POST'])
def quick_add_stock_qty(item_id):
    """Adds +N Packs/QTY (Rolls, Sheets, Pieces, Ink Bottles) directly into Stock Ledger & PhysicalRolls."""
    try:
        co = services.get_active_company_id()
        it = StockItem.query.get_or_404(item_id)
        add_packs = float(round2(request.form.get('add_qty', 1) or 1))
        if add_packs <= 0:
            raise ValueError("QTY must be greater than zero.")

        stype = services.infer_stock_type(it)
        w_ft = round(float(it.roll_width_m or 0) * 3.28084, 2) if (it.roll_width_m or 0) > 0 else 0.0
        l_m = float(it.roll_length_m or 0)
        pack_ltr = max(0.01, float(getattr(it, 'pack_size_ltr', 1.0) or 1.0))
        pack_price = float(getattr(it, 'unit_price', 0.0) or 0.0)

        if stype == 'Roll' and w_ft > 0 and l_m > 0:
            area_one = float(round2(to_dec(w_ft) * to_dec(l_m) * to_dec('3.28084')))
            native_qty = float(round2(to_dec(area_one) * to_dec(add_packs)))
            unit_cost = float(round2(to_dec(pack_price) / to_dec(area_one))) if (pack_price > 0 and area_one > 0) else float(it.purchase_rate or 0)
            cost_amt = float(round2(to_dec(native_qty) * to_dec(unit_cost)))
        elif stype == 'Liquid':
            native_qty = float(round2(to_dec(add_packs) * to_dec(pack_ltr)))
            unit_cost = float(round2(to_dec(pack_price) / to_dec(pack_ltr))) if (pack_price > 0 and pack_ltr > 0) else float(it.purchase_rate or 0)
            cost_amt = float(round2(to_dec(native_qty) * to_dec(unit_cost)))
        else:
            native_qty = add_packs
            unit_cost = pack_price if pack_price > 0 else float(it.purchase_rate or 0)
            cost_amt = float(round2(to_dec(native_qty) * to_dec(unit_cost)))

        db.session.add(StockTransaction(
            company_id=it.company_id or co,
            stock_item_id=it.id,
            txn_type='IN',
            quantity=native_qty,
            unit_cost=unit_cost,
            cost_amount=cost_amt,
            source='PURCHASE',
            ref_no=f"QTY+{add_packs:g}",
            notes=f"Quick +{add_packs:g} QTY stock added",
            txn_date=date.today(),
        ))
        db.session.flush()
        services.sync_physical_rolls_remaining(it.id)
        services.log_audit("QUICK_ADD_STOCK_QTY", "StockItem", it.name, f"+{add_packs:g} QTY ({native_qty} {it.unit})")
        db.session.commit()
        flash(f"Added +{add_packs:g} QTY (+{native_qty:,.2f} {it.unit}) to '{it.name}'!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding QTY: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab='overview'))


@extra_bp.route('/stock/item/<int:item_id>/delete', methods=['POST'])
def delete_stock_item(item_id):
    try:
        iname = services.delete_stock_item_permanently(item_id)
        db.session.commit()
        flash(f"Stock item '{iname}' deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.stock_page', tab='overview'))


@extra_bp.route('/stock/txn/<int:txn_id>/delete', methods=['POST'])
def delete_stock_transaction(txn_id):
    try:
        services.delete_stock_transaction_permanently(txn_id)
        db.session.commit()
        flash("Stock movement entry deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.stock_page', tab='ledger'))


@extra_bp.route('/stock/roll/<int:roll_id>/delete', methods=['POST'])
def delete_physical_roll(roll_id):
    try:
        pr = PhysicalRoll.query.get_or_404(roll_id)
        rno = pr.roll_no
        db.session.delete(pr)
        services.log_audit("DELETE_PHYSICAL_ROLL", "PhysicalRoll", rno, f"Deleted physical roll {rno}")
        db.session.commit()
        flash(f"Physical roll '{rno}' deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.stock_page', tab='purchase'))


@extra_bp.route('/stock/purchase/add', methods=['POST'])
def add_stock_purchase():
    try:
        co = services.get_active_company_id()
        supplier_name = request.form.get('supplier_name', '').strip() or 'General Supplier'
        inv_no = request.form.get('invoice_no', '').strip() or f"PUR-{date.today().strftime('%d%m')}"
        p_date_str = request.form.get('purchase_date', '').strip()
        p_date = datetime.strptime(p_date_str, '%Y-%m-%d').date() if p_date_str else date.today()
        item_id = int(request.form.get('stock_item_id'))
        qty = float(round2(request.form.get('quantity', 0) or 0))
        rate = float(round2(request.form.get('unit_rate', 0) or 0))
        rate_mode = (request.form.get('rate_mode', 'unit') or 'unit').strip().lower()
        total_input = float(round2(request.form.get('total_amount', 0) or 0))
        gst_pct = float(round2(request.form.get('gst_rate', 18) or 0))
        notes = request.form.get('notes', '').strip()

        it = StockItem.query.get_or_404(item_id)
        if qty <= 0:
            raise ValueError("Purchase quantity must be greater than zero.")

        if rate_mode == 'total' and total_input > 0:
            cost_amt = total_input
            rate = float(round2(to_dec(cost_amt) / to_dec(qty)))
        else:
            cost_amt = float(round2(to_dec(qty) * to_dec(rate)))

        eff_gst_pct = gst_pct if co == 'GST' else 0.0
        gst_amt = float(round2(to_dec(cost_amt) * to_dec(eff_gst_pct) / to_dec(100))) if eff_gst_pct > 0 else 0.0
        cgst_v = float(round2(to_dec(gst_amt) / to_dec(2)))
        sgst_v = float(round2(to_dec(gst_amt) - to_dec(cgst_v)))
        grand_tot = float(round2(to_dec(cost_amt) + to_dec(gst_amt)))

        db.session.add(StockTransaction(
            company_id=it.company_id or co,
            stock_item_id=it.id,
            txn_type='IN',
            quantity=qty,
            unit_cost=rate,
            cost_amount=cost_amt,
            source='PURCHASE',
            ref_no=inv_no,
            notes=f"{supplier_name} | {notes}".strip(" |"),
            txn_date=p_date,
        ))
        if rate > 0:
            it.purchase_rate = rate

        sup = Supplier.query.filter(db.func.lower(Supplier.name) == supplier_name.lower()).first()
        if sup:
            p_no = services.get_next_sequence(f"PUR-{co[0]}", Purchase, Purchase.purchase_no)
            default_state = (services.get_book_profile(co) or {}).get('state') or 'Maharashtra'
            db.session.add(Purchase(
                purchase_no=p_no,
                company_id=co,
                supplier_id=sup.id,
                purchase_date=p_date,
                bill_ref=inv_no,
                description=f"{it.name} ({qty} {it.unit})",
                subtotal=cost_amt,
                gst_rate=eff_gst_pct,
                cgst=cgst_v,
                sgst=sgst_v,
                igst=0.0,
                gst_amount=gst_amt,
                hsn_sac=it.hsn_sac or '',
                quantity=qty,
                rate=rate,
                state_of_supply=sup.state or default_state,
                grand_total=grand_tot,
                paid_amount=0.0,
                due_amount=grand_tot,
                stock_item_id=it.id,
                stock_qty=qty,
                notes=notes,
            ))

        db.session.flush()
        services.sync_physical_rolls_remaining(it.id)
        services.log_audit("STOCK_PURCHASE", "StockItem", it.name, f"+{qty} @ Rs.{rate} from {supplier_name}")
        db.session.commit()
        flash(f"Purchase saved & +{qty} added to '{it.name}' (@ ₹{rate:,.2f}/{it.unit})!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving purchase: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab='purchase'))


@extra_bp.route('/stock/roll-purchase/add', methods=['POST'])
def add_roll_purchase():
    """Bill-wise multi-row Roll Flex Purchase Entry matching Supplier Tax Invoice (Mtr/ft width, per sqf/Roll, HSN, CGST/SGST/IGST & Round Off)."""
    try:
        co = (request.form.get('book_id') or services.get_active_company_id() or 'CASH').strip().upper()
        if co not in ('CASH', 'GST'):
            co = services.get_active_company_id()
        supplier_name = request.form.get('supplier_name', '').strip()
        if not supplier_name:
            raise ValueError("Supplier Name is required.")
        dc_no = request.form.get('dc_bill_no', '').strip() or f"DC-{datetime.now().strftime('%H%M')}"
        bill_date_str = request.form.get('bill_date', '').strip()
        bill_date = datetime.strptime(bill_date_str, '%Y-%m-%d').date() if bill_date_str else date.today()
        gst_pct = max(0.0, float(round2(request.form.get('gst_rate', 18) or 0)))
        gst_kind = (request.form.get('gst_kind') or 'CGST-SGST').strip().upper()
        round_off_in = float(round2(request.form.get('round_off', 0) or 0))

        rows = json.loads(request.form.get('roll_rows_json', '[]') or '[]')
        if not rows:
            raise ValueError("Add at least one roll row.")

        total_rolls = 0
        total_area = to_dec(0)
        total_amount = to_dec(0)
        affected_items = set()
        hsn_list = []
        desc_parts = []
        last_item_id = None
        ts_suffix = datetime.now().strftime("%y%m%d%H%M")

        for idx, r in enumerate(rows, start=1):
            it_id = int(r.get('stock_item_id') or 0)
            new_name = (r.get('new_item_name') or '').strip()
            cat_val = (r.get('category') or '').strip() or 'Flex Roll'
            hsn_val = (r.get('hsn_sac') or '').strip()
            w_unit = (r.get('width_unit') or 'ft').strip().lower()
            w_raw = to_dec(r.get('width_val') or r.get('width_m') or r.get('width_ft') or 0)
            l_m = to_dec(r.get('length_m') or 0)
            q_rolls = int(float(to_dec(r.get('qty_rolls') or 0)))
            rate_per = (r.get('rate_per') or 'sqf').strip().lower()
            rate_in = to_dec(r.get('rate') or 0)
            row_amt_in = to_dec(r.get('amount') or 0)

            if w_unit == 'm':
                w_m = w_raw
                w_ft = round2(w_m * to_dec('3.28084'))
            else:
                w_ft = w_raw
                w_m = round2(w_ft / to_dec('3.28084')) if w_ft > to_dec(0) else to_dec(0)

            if l_m <= to_dec(0) or q_rolls <= 0 or w_raw <= to_dec(0):
                raise ValueError("Each row needs valid Width (>0), Length Meter (>0), and Qty Rolls (>=1).")

            it = StockItem.query.get(it_id) if it_id > 0 else None
            if not it and new_name:
                it = StockItem.query.filter(db.func.lower(StockItem.name) == new_name.lower(), StockItem.is_active == True).first()
                if not it:
                    it = StockItem(
                        company_id=co,
                        name=new_name,
                        stock_type='Roll',
                        category=cat_val,
                        specification=f"{float(w_m):g}M x {float(l_m):g}M" if w_unit == 'm' else f"{float(w_ft):g} ft x {float(l_m):g} Mtr",
                        unit='Sq.ft.',
                        roll_width_m=float(w_m),
                        roll_length_m=float(l_m),
                        opening_pack_qty=0.0,
                        opening_qty=0.0,
                        purchase_rate=0.0,
                        min_stock=200.0,
                        roll_gap_inches=2.0,
                        hsn_sac=hsn_val,
                        gst_rate=gst_pct,
                    )
                    db.session.add(it)
                    db.session.flush()
            if not it:
                raise ValueError("Each row needs a selected Roll Item or a New Roll Name.")

            if hsn_val and not it.hsn_sac:
                it.hsn_sac = hsn_val
            if hsn_val:
                hsn_list.append(hsn_val)
            elif it.hsn_sac:
                hsn_list.append(it.hsn_sac)

            if w_unit == 'm':
                area_one = to_dec(round(float(w_m * l_m * to_dec('10.76391'))))
            else:
                area_one = round2(w_ft * l_m * to_dec('3.28084'))
            area_row = round2(area_one * to_dec(q_rolls))

            if rate_per == 'roll' and rate_in > to_dec(0):
                amt_row = round2(row_amt_in if row_amt_in > to_dec(0) else (rate_in * to_dec(q_rolls)))
                rate_sqf = round2(amt_row / area_row) if area_row > to_dec(0) else to_dec(0)
            else:
                rate_sqf = rate_in
                if rate_sqf <= to_dec(0) and row_amt_in > to_dec(0) and area_row > to_dec(0):
                    rate_sqf = round2(row_amt_in / area_row)
                amt_row = round2(row_amt_in if row_amt_in > to_dec(0) else (area_row * rate_sqf))

            for n in range(1, q_rolls + 1):
                roll_no = f"{dc_no}-{ts_suffix[-4:]}-{idx}-{n}"
                db.session.add(PhysicalRoll(
                    company_id=it.company_id or co,
                    roll_no=roll_no,
                    received_date=bill_date,
                    supplier_name=supplier_name,
                    dc_bill_no=dc_no,
                    stock_item_id=it.id,
                    width_ft=float(w_ft),
                    original_length_m=float(l_m),
                    remaining_length_m=float(l_m),
                    qty_rolls=1,
                    area_sqft=float(area_one),
                    rate_per_sqft=float(rate_sqf),
                    amount=float(round2(amt_row / to_dec(q_rolls))),
                    notes=f"{float(w_m):g}M ({float(w_ft):g}ft) × {float(l_m):g}m",
                ))

            db.session.add(StockTransaction(
                company_id=it.company_id or co,
                stock_item_id=it.id,
                txn_type='IN',
                quantity=float(area_row),
                unit_cost=float(rate_sqf),
                cost_amount=float(amt_row),
                source='PURCHASE_ROLL_BILL',
                ref_no=dc_no,
                notes=f"{supplier_name} | {float(w_m):g}M × {float(l_m):g}m × {q_rolls} roll ({rate_per})",
                txn_date=bill_date,
            ))
            if rate_sqf > to_dec(0):
                it.purchase_rate = float(rate_sqf)
            it.gst_rate = gst_pct

            affected_items.add(it.id)
            last_item_id = it.id
            total_rolls += q_rolls
            total_area += area_row
            total_amount += amt_row
            desc_parts.append(f"{it.name} ({q_rolls}R)")

        # Record Supplier GST Purchase bill when Supplier exists (or auto-create if full GST invoice is saved)
        sub_val = float(round2(total_amount))
        gst_amt = float(round2(to_dec(sub_val) * to_dec(gst_pct) / to_dec(100))) if gst_pct > 0 else 0.0
        if gst_kind == 'IGST':
            cgst_v, sgst_v, igst_v = 0.0, 0.0, gst_amt
        else:
            cgst_v = float(round2(to_dec(gst_amt) / to_dec(2)))
            sgst_v = float(round2(to_dec(gst_amt) - to_dec(cgst_v)))
            igst_v = 0.0
        grand_tot = float(round2(to_dec(sub_val) + to_dec(gst_amt) + to_dec(round_off_in)))

        sup = Supplier.query.filter(db.func.lower(Supplier.name) == supplier_name.lower()).first()
        if sup and sub_val > 0:
            p_no = services.get_next_sequence(f"PUR-{co[0]}", Purchase, Purchase.purchase_no)
            default_state = (services.get_book_profile(co) or {}).get('state') or 'Maharashtra'
            avg_rate = float(round2(total_amount / total_area)) if total_area > to_dec(0) else 0.0
            db.session.add(Purchase(
                purchase_no=p_no,
                company_id=co,
                supplier_id=sup.id,
                purchase_date=bill_date,
                bill_ref=dc_no,
                description=", ".join(desc_parts)[:250],
                subtotal=sub_val,
                gst_rate=gst_pct,
                cgst=cgst_v,
                sgst=sgst_v,
                igst=igst_v,
                gst_amount=gst_amt,
                hsn_sac=", ".join(sorted(set(hsn_list)))[:30],
                quantity=float(total_area),
                rate=avg_rate,
                state_of_supply=sup.state or default_state,
                grand_total=grand_tot,
                paid_amount=0.0,
                due_amount=grand_tot,
                stock_item_id=last_item_id,
                stock_qty=float(total_area),
                notes=f"{total_rolls} Rolls | RoundOff: {round_off_in:+.2f}",
            ))

        db.session.flush()
        for sid in affected_items:
            services.sync_physical_rolls_remaining(sid)
        services.log_audit("ROLL_PURCHASE_BILL", "PhysicalRoll", dc_no, f"{total_rolls} rolls, {float(total_area):,.2f} Sq.ft., Bill ₹{grand_tot:,.2f}")
        db.session.commit()
        flash(f"Roll purchase bill {dc_no} saved: {total_rolls} rolls ({float(total_area):,.2f} Sq.ft.) · Grand Total ₹{grand_tot:,.2f}!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Roll purchase error: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab='purchase'))


@extra_bp.route('/stock/txn/add', methods=['POST'])
def add_stock_txn():
    try:
        item_id = int(request.form.get('stock_item_id'))
        raw_type = request.form.get('txn_type', 'IN').strip()
        qty = float(round2(request.form.get('quantity', 0) or 0))
        unit_cost = float(round2(request.form.get('unit_cost', 0) or 0))
        notes = request.form.get('notes', '').strip()

        it = StockItem.query.get_or_404(item_id)
        metrics = services.get_stock_item_metrics(it)

        type_map = {
            'IN': ('IN', 1), 'STOCK IN': ('IN', 1),
            'OUT': ('OUT', -1), 'STOCK OUT': ('OUT', -1),
            'ADJUST': ('ADJUST', 1),
            'ADJUSTMENT (+)': ('ADJUST', 1),
            'ADJUSTMENT (-)': ('ADJUST', -1),
        }
        txn_type, sign = type_map.get(raw_type.upper(), ('IN', 1))

        if qty <= 0 and txn_type != 'ADJUST':
            raise ValueError("Quantity must be greater than zero.")
        effective_qty = qty * sign if txn_type == 'ADJUST' else qty

        if txn_type == 'OUT' or (txn_type == 'ADJUST' and effective_qty < 0):
            need = abs(effective_qty)
            if metrics['balance'] < need:
                raise ValueError(f"Insufficient stock! Available balance: {metrics['balance']} {metrics['stock_unit']}")
            if unit_cost <= 0:
                unit_cost = metrics['weighted_avg_cost']
        elif txn_type == 'IN':
            if unit_cost <= 0:
                unit_cost = it.purchase_rate

        cost_amt = float(round2(abs(to_dec(effective_qty)) * to_dec(unit_cost)))
        db.session.add(StockTransaction(
            company_id=it.company_id or services.get_active_company_id(),
            stock_item_id=it.id, txn_type=txn_type, quantity=effective_qty,
            unit_cost=unit_cost, cost_amount=cost_amt,
            source='MANUAL', ref_no='MANUAL', notes=notes, txn_date=date.today()
        ))
        services.log_audit("STOCK_TXN", "StockItem", it.name, f"{txn_type} {effective_qty} {metrics['stock_unit']}")
        db.session.commit()
        flash(f"Stock {raw_type} entry recorded for {it.name}!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Stock error: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab=request.form.get('return_tab', 'movement')))


@extra_bp.route('/stock/consume-invoice', methods=['POST'])
def consume_invoice_stock():
    """Invoice stock consumption with unit conversion (Sheet<->Sq.ft., Roll Meter<->Sq.ft. + Roll Gap) & duplicate/negative guards."""
    try:
        co = services.get_active_company_id()
        inv_no = request.form.get('invoice_no', '').strip()
        customer_name = request.form.get('customer_name', '').strip() or 'Walk-in Customer'
        inv_date_str = request.form.get('invoice_date', '').strip()
        inv_date = datetime.strptime(inv_date_str, '%Y-%m-%d').date() if inv_date_str else date.today()
        item_id = int(request.form.get('stock_item_id'))
        qty = float(round2(request.form.get('consumption_qty', 0) or 0))
        unit = request.form.get('consumption_unit', 'Sq.ft.').strip()
        gap = float(round2(request.form.get('roll_gap_inches', 0) or 0))
        notes = request.form.get('notes', '').strip()

        if not inv_no or qty <= 0:
            raise ValueError("Invoice number, item, and valid consumption quantity (> 0) are required.")
        dup = StockTransaction.query.filter_by(source='INVOICE_CONSUMPTION', ref_no=inv_no).first()
        if dup:
            raise ValueError(f"Duplicate invoice number '{inv_no}' already consumed stock.")

        it = StockItem.query.get_or_404(item_id)
        metrics = services.get_stock_item_metrics(it)
        required = services.convert_consumption_to_stock_units(it, qty, unit, roll_gap_inches=gap)
        if metrics['balance'] < required:
            raise ValueError(f"Insufficient stock! Required: {required:.2f} {metrics['stock_unit']}, Available: {metrics['balance']:.2f} {metrics['stock_unit']}.")

        u_cost = metrics['weighted_avg_cost']
        c_amt = float(round2(to_dec(required) * to_dec(u_cost)))
        db.session.add(StockTransaction(
            company_id=it.company_id or co,
            stock_item_id=it.id,
            txn_type='OUT',
            quantity=required,
            unit_cost=u_cost,
            cost_amount=c_amt,
            source='INVOICE_CONSUMPTION',
            ref_no=inv_no,
            consumption_qty=qty,
            consumption_unit=unit,
            notes=f"{customer_name} | {notes}".strip(" |"),
            txn_date=inv_date,
        ))
        db.session.flush()
        services.sync_physical_rolls_remaining(it.id)
        services.log_audit("INVOICE_STOCK_CONSUME", "StockItem", it.name, f"{inv_no}: -{required} {metrics['stock_unit']} (from {qty} {unit})")
        db.session.commit()
        flash(f"Invoice {inv_no} saved. Deducted {required:.2f} {metrics['stock_unit']} from '{it.name}'!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Invoice consumption error: {str(e)}", "danger")
    return redirect(url_for('extra.stock_page', tab='invoice'))


@extra_bp.route('/stock/mapping/add', methods=['POST'])
def add_roll_mapping():
    co = services.get_active_company_id()
    media_name = request.form.get('media_name', '').strip()
    stock_item_id = int(request.form.get('stock_item_id'))
    basis = request.form.get('consumption_basis', 'Sq.ft.').strip() or 'Sq.ft.'
    waste = float(round2(request.form.get('waste_percent', 0) or 0))
    existing = RollMediaMapping.query.filter_by(media_name=media_name, company_id=co).first()
    if existing:
        existing.stock_item_id = stock_item_id
        existing.consumption_basis = basis
        existing.waste_percent = waste
    else:
        db.session.add(RollMediaMapping(
            company_id=co, media_name=media_name, stock_item_id=stock_item_id,
            consumption_basis=basis, waste_percent=waste
        ))
    db.session.commit()
    flash(f"Mapped '{media_name}' to stock item!", "success")
    return redirect(url_for('extra.stock_page', tab='mapping'))


@extra_bp.route('/stock/mapping/<int:map_id>/delete', methods=['POST'])
def delete_roll_mapping(map_id):
    m = RollMediaMapping.query.get_or_404(map_id)
    db.session.delete(m)
    db.session.commit()
    flash("Roll mapping removed.", "info")
    return redirect(url_for('extra.stock_page', tab='mapping'))


@extra_bp.route('/stock/load-demo', methods=['POST'])
def load_stock_demo():
    co = services.get_active_company_id()
    samples = [
        {"name": "Normal Flex 240 GSM", "stock_type": "Roll", "category": "Flex", "unit": "Sq.ft.", "roll_width_m": 3.2, "roll_length_m": 50, "opening_qty": 3200, "purchase_rate": 2.8, "min_stock": 200, "roll_gap_inches": 2, "hsn_sac": "3920", "gst_rate": 18},
        {"name": "MC Vinyl Premium", "stock_type": "Roll", "category": "Vinyl", "unit": "Sq.ft.", "roll_width_m": 1.32, "roll_length_m": 50, "opening_qty": 710, "purchase_rate": 7.8, "min_stock": 100, "roll_gap_inches": 2, "hsn_sac": "3919", "gst_rate": 18},
        {"name": "Foam Board 5mm", "stock_type": "Sheet", "category": "Foam Board", "unit": "Sheet", "thickness_mm": 5, "sheet_width_ft": 4, "sheet_length_ft": 8, "opening_qty": 10, "purchase_rate": 480, "min_stock": 5, "hsn_sac": "3921", "gst_rate": 18},
        {"name": "Foam Board 3mm", "stock_type": "Sheet", "category": "Foam Board", "unit": "Sheet", "thickness_mm": 3, "sheet_width_ft": 4, "sheet_length_ft": 8, "opening_qty": 5, "purchase_rate": 420, "min_stock": 5, "hsn_sac": "3921", "gst_rate": 18},
        {"name": "Pasting Tube", "stock_type": "Piece", "category": "Consumable", "unit": "Piece", "opening_qty": 100, "purchase_rate": 45, "min_stock": 20, "hsn_sac": "3506", "gst_rate": 18},
        {"name": "Ink ADOO1 Yellow", "stock_type": "Liquid", "category": "Ink", "unit": "Litre", "opening_qty": 15, "purchase_rate": 515, "min_stock": 5, "hsn_sac": "32151990", "gst_rate": 18},
    ]
    added = 0
    for s in samples:
        if not StockItem.query.filter_by(name=s["name"], is_active=True).first():
            it = StockItem(company_id=co, is_active=True, **s)
            db.session.add(it)
            db.session.flush()
            if s["name"] == "Normal Flex 240 GSM" and not RollMediaMapping.query.filter_by(media_name="Normal Flex 240 GSM").first():
                db.session.add(RollMediaMapping(company_id=co, media_name="Normal Flex 240 GSM", stock_item_id=it.id, consumption_basis="Sq.ft.", waste_percent=0))
            added += 1
    db.session.commit()
    flash(f"Loaded {added} sample Roll/Sheet/Piece/Liquid inventory item(s)!", "success")
    return redirect(url_for('extra.stock_page', tab='overview'))


@extra_bp.route('/stock/export-csv')
def export_stock_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Item", "Type", "Category", "Unit", "Specification", "Opening", "In", "Out", "Balance", "Available Sq.ft.", "Avg Cost", "Valuation", "Minimum", "Status"])
    for it in StockItem.query.filter_by(is_active=True).order_by(StockItem.name.asc()).all():
        m = services.get_stock_item_metrics(it)
        w.writerow([
            it.name, m["stock_type"], it.category, m["stock_unit"], m["spec"],
            m["opening"], m["in_qty"], m["out_qty"], m["balance"],
            m["available_sqft"] if m["available_sqft"] is not None else "-",
            m["weighted_avg_cost"], m["valuation"], it.min_stock,
            "LOW" if m["is_low"] else "OK"
        ])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=vrishali_stock.csv"}
    )


@extra_bp.route('/stock/export-json')
def export_stock_json():
    items = []
    for it in StockItem.query.filter_by(is_active=True).all():
        m = services.get_stock_item_metrics(it)
        items.append({"id": it.id, "name": it.name, **m})
    txns = [
        {"id": t.id, "date": t.txn_date.isoformat() if t.txn_date else "", "item_id": t.stock_item_id,
         "type": t.txn_type, "source": t.source, "ref_no": t.ref_no, "qty": t.quantity, "cost": t.unit_cost, "notes": t.notes}
        for t in StockTransaction.query.order_by(StockTransaction.id.desc()).limit(500).all()
    ]
    rolls = [
        {"roll_no": r.roll_no, "date": r.received_date.isoformat() if r.received_date else "",
         "supplier": r.supplier_name, "dc": r.dc_bill_no, "width_ft": r.width_ft,
         "length_m": r.original_length_m, "area_sqft": r.area_sqft, "rate": r.rate_per_sqft}
        for r in PhysicalRoll.query.order_by(PhysicalRoll.id.desc()).all()
    ]
    payload = json.dumps({"items": items, "transactions": txns, "physical_rolls": rolls}, indent=2)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=vrishali_inventory_backup.json"}
    )


# =========================================================
# 10. BUSINESS EXPENSES (ADMIN-ONLY)
# =========================================================
@extra_bp.route('/expenses')
@admin_required
def expenses_page():
    co = services.get_active_company_id()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    cat_filter = request.args.get('category', '').strip()

    q = Expense.query.filter_by(company_id=co)
    if date_from:
        q = q.filter(Expense.expense_date >= date_from)
    if date_to:
        q = q.filter(Expense.expense_date <= date_to)
    if cat_filter:
        q = q.filter(Expense.category == cat_filter)

    expenses = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
    categories = ExpenseCategory.query.order_by(ExpenseCategory.name.asc()).all()
    total_exp = sum(e.amount for e in expenses)
    return render_template(
        'expenses.html',
        expenses=expenses,
        categories=categories,
        total_exp=total_exp,
        date_from=date_from,
        date_to=date_to,
        cat_filter=cat_filter,
        today=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/expenses/add', methods=['POST'])
@admin_required
def add_expense():
    try:
        co = services.get_active_company_id()
        e_date_str = request.form.get('expense_date', '')
        e_date = datetime.strptime(e_date_str, '%Y-%m-%d').date() if e_date_str else date.today()
        amt = float(round2(request.form.get('amount', 0) or 0))
        if amt <= 0:
            raise ValueError("Amount must be greater than zero.")
        ex = Expense(
            company_id=co,
            expense_date=e_date,
            category=request.form.get('category', 'Miscellaneous').strip(),
            description=request.form.get('description', '').strip(),
            amount=amt,
            payment_mode=request.form.get('payment_mode', 'Cash'),
            reference_no=request.form.get('reference_no', '').strip()
        )
        db.session.add(ex)
        services.log_audit("ADD_EXPENSE", "Expense", ex.category, f"Book:{co}, Rs.{amt} - {ex.description}")
        db.session.commit()
        flash("Expense recorded!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error: {str(e)}", "danger")
    return redirect(url_for('extra.expenses_page'))


@extra_bp.route('/expenses/<int:exp_id>/edit', methods=['POST'])
@admin_required
def edit_expense(exp_id):
    ex = Expense.query.get_or_404(exp_id)
    try:
        e_date_str = (request.form.get('expense_date') or '').strip()
        if e_date_str:
            ex.expense_date = datetime.strptime(e_date_str, '%Y-%m-%d').date()
        amt = float(round2(request.form.get('amount', 0) or 0))
        if amt <= 0:
            raise ValueError("Amount must be greater than zero.")
        ex.amount = amt
        ex.category = (request.form.get('category') or ex.category).strip()
        ex.description = (request.form.get('description') or '').strip()
        ex.payment_mode = (request.form.get('payment_mode') or ex.payment_mode).strip()
        ex.reference_no = (request.form.get('reference_no') or '').strip()
        services.log_audit("EDIT_EXPENSE", "Expense", ex.id, f"{ex.expense_date}: Rs.{amt} ({ex.category})")
        db.session.commit()
        flash("Expense updated!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error: {str(e)}", "danger")
    return redirect(url_for('extra.expenses_page'))


@extra_bp.route('/expenses/<int:exp_id>/delete', methods=['POST'])
def delete_expense(exp_id):
    services.delete_expense_permanently(exp_id)
    db.session.commit()
    flash("Expense deleted (saved in Deleted Logs for restore).", "success")
    return redirect(url_for('extra.expenses_page'))


@extra_bp.route('/expenses/category/add', methods=['POST'])
@admin_required
def add_expense_category():
    name = request.form.get('name', '').strip()
    if name and not ExpenseCategory.query.filter_by(name=name).first():
        db.session.add(ExpenseCategory(name=name))
        db.session.commit()
        flash(f"Category '{name}' added!", "success")
    return redirect(url_for('extra.expenses_page'))


# =========================================================
# 11. REPORTS: OPERATIONAL P&L, OPTIONAL GST REGISTERS & AUDIT LOG
# =========================================================
@extra_bp.route('/reports')
@admin_required
def reports_page():
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    co = services.get_active_company_id()
    book_filter = (request.args.get('book') or co).strip().upper()
    if book_filter not in ('CASH', 'GST', 'ALL'):
        book_filter = co
    active_report_tab = (request.args.get('tab') or 'pnl').strip().lower()

    pnl = services.compute_operational_pnl(date_from or None, date_to or None, company_id=book_filter)
    gst_reg = services.compute_gst_registers(date_from or None, date_to or None)
    audit_logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(100).all()

    # 1. Selling / Sales Report
    o_q = Order.query.filter(Order.payment_status != 'CANCELLED')
    if book_filter in ('CASH', 'GST'):
        o_q = o_q.filter(Order.company_id == book_filter)
    if date_from:
        o_q = o_q.filter(db.func.date(Order.order_date) >= date_from)
    if date_to:
        o_q = o_q.filter(db.func.date(Order.order_date) <= date_to)
    sales_orders = o_q.order_by(Order.order_date.desc(), Order.id.desc()).all()
    sales_totals = {
        'count': len(sales_orders),
        'subtotal': float(round2(sum((to_dec(o.subtotal or 0) for o in sales_orders), D_ZERO))),
        'discount': float(round2(sum((to_dec(o.discount or 0) for o in sales_orders), D_ZERO))),
        'gst': float(round2(sum((to_dec(o.gst_amount or 0) for o in sales_orders), D_ZERO))),
        'grand_total': float(round2(sum((to_dec(o.grand_total or 0) for o in sales_orders), D_ZERO))),
        'paid': float(round2(sum((to_dec(o.advance_paid or 0) for o in sales_orders), D_ZERO))),
        'balance': float(round2(sum((to_dec(o.balance_amount or 0) for o in sales_orders), D_ZERO))),
        'design_income': float(round2(sum((
            to_dec(o.bill_design_charges or 0)
            + sum((to_dec(fi.design_charges or 0) for fi in (o.flex_items or [])), D_ZERO)
            + sum((to_dec(di.design_charges or 0) for di in (o.digital_items or [])), D_ZERO)
            + sum((to_dec(oi.design_charges or 0) for oi in (o.offset_items or [])), D_ZERO)
            + sum((to_dec(ot.design_charges or 0) for ot in (o.other_items or [])), D_ZERO)
            for o in sales_orders
        ), D_ZERO))),
    }

    # 2. Purchase Report
    p_q = Purchase.query
    if book_filter in ('CASH', 'GST'):
        p_q = p_q.filter(Purchase.company_id == book_filter)
    if date_from:
        p_q = p_q.filter(Purchase.purchase_date >= date_from)
    if date_to:
        p_q = p_q.filter(Purchase.purchase_date <= date_to)
    purchase_rows = p_q.order_by(Purchase.purchase_date.desc(), Purchase.id.desc()).all()
    purchase_totals = {
        'count': len(purchase_rows),
        'subtotal': float(round2(sum((to_dec(p.subtotal or 0) for p in purchase_rows), D_ZERO))),
        'gst': float(round2(sum((to_dec(p.gst_amount or 0) for p in purchase_rows), D_ZERO))),
        'grand_total': float(round2(sum((to_dec(p.grand_total or 0) for p in purchase_rows), D_ZERO))),
        'paid': float(round2(sum((to_dec(p.paid_amount or 0) for p in purchase_rows), D_ZERO))),
        'due': float(round2(sum((to_dec(p.due_amount or 0) for p in purchase_rows), D_ZERO))),
    }

    # 3. Payment Report (CustomerPayment + Invoice PaymentReceipts)
    cp_q = CustomerPayment.query
    if book_filter in ('CASH', 'GST'):
        cp_q = cp_q.filter(CustomerPayment.company_id == book_filter)
    if date_from:
        cp_q = cp_q.filter(CustomerPayment.payment_date >= date_from)
    if date_to:
        cp_q = cp_q.filter(CustomerPayment.payment_date <= date_to)
    cust_payments = cp_q.order_by(CustomerPayment.payment_date.desc(), CustomerPayment.id.desc()).all()

    pr_q = PaymentReceipt.query.join(Order, PaymentReceipt.order_id == Order.id).filter(Order.payment_status != 'CANCELLED')
    if book_filter in ('CASH', 'GST'):
        pr_q = pr_q.filter(Order.company_id == book_filter)
    if date_from:
        pr_q = pr_q.filter(db.func.date(PaymentReceipt.created_at) >= date_from)
    if date_to:
        pr_q = pr_q.filter(db.func.date(PaymentReceipt.created_at) <= date_to)
    inv_receipts = pr_q.order_by(PaymentReceipt.id.desc()).all()

    payment_rows = []
    for cp in cust_payments:
        payment_rows.append({
            'date': cp.payment_date,
            'ref': cp.receipt_no,
            'customer': cp.customer.name if cp.customer else '-',
            'kind': 'Advance Deposit' if cp.payment_type == 'DEPOSIT' else ('Refund' if cp.payment_type == 'CANCEL_REFUND' else 'Payment Entry'),
            'mode': cp.payment_mode or 'Cash',
            'reference_no': cp.reference_no or '',
            'amount': float(cp.amount or 0),
            'is_refund': cp.payment_type == 'CANCEL_REFUND',
            'book': cp.company_id or 'CASH',
        })
    for pr in inv_receipts:
        ord_obj = pr.order
        payment_rows.append({
            'date': pr.created_at.date() if pr.created_at else date.today(),
            'ref': ord_obj.job_number if ord_obj else f"ORD-{pr.order_id}",
            'customer': (ord_obj.customer.name if ord_obj and ord_obj.customer else '-'),
            'kind': 'Bill Advance / Receipt',
            'mode': pr.payment_mode or 'Cash',
            'reference_no': pr.reference_no or '',
            'amount': float(pr.amount or 0),
            'is_refund': False,
            'book': (ord_obj.company_id if ord_obj else 'CASH') or 'CASH',
        })
    payment_rows.sort(key=lambda r: r['date'] or date.min, reverse=True)
    pm_cash = sum((to_dec(r['amount']) for r in payment_rows if not r['is_refund'] and 'cash' in (r['mode'] or '').lower()), D_ZERO)
    pm_upi = sum((to_dec(r['amount']) for r in payment_rows if not r['is_refund'] and 'upi' in (r['mode'] or '').lower()), D_ZERO)
    pm_bank = sum((to_dec(r['amount']) for r in payment_rows if not r['is_refund'] and 'cash' not in (r['mode'] or '').lower() and 'upi' not in (r['mode'] or '').lower()), D_ZERO)
    pm_total = pm_cash + pm_upi + pm_bank
    payment_totals = {
        'count': len(payment_rows),
        'cash': float(round2(pm_cash)),
        'upi': float(round2(pm_upi)),
        'bank': float(round2(pm_bank)),
        'total': float(round2(pm_total)),
    }

    # 4. Expenses Report
    ex_q = Expense.query
    if book_filter in ('CASH', 'GST'):
        ex_q = ex_q.filter(Expense.company_id == book_filter)
    if date_from:
        ex_q = ex_q.filter(Expense.expense_date >= date_from)
    if date_to:
        ex_q = ex_q.filter(Expense.expense_date <= date_to)
    expense_rows = ex_q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
    expense_totals = {
        'count': len(expense_rows),
        'total': float(round2(sum((to_dec(ex.amount or 0) for ex in expense_rows), D_ZERO))),
    }

    # 5. Media-Wise Report (All 4 printing categories aggregated cleanly)
    media_agg = {}
    def _acc_media(cat_lbl, mname, qty_val, unit_lbl, design_val, rev_val, order_id):
        key = (cat_lbl, (mname or 'Unnamed').strip())
        if key not in media_agg:
            media_agg[key] = {
                'category': cat_lbl, 'media_name': key[1], 'unit': unit_lbl,
                'order_ids': set(), 'qty_total': 0.0, 'design_total': 0.0, 'revenue': 0.0
            }
        rec = media_agg[key]
        rec['order_ids'].add(order_id)
        rec['qty_total'] = float(round2(to_dec(rec['qty_total']) + to_dec(qty_val)))
        rec['design_total'] = float(round2(to_dec(rec['design_total']) + to_dec(design_val)))
        rec['revenue'] = float(round2(to_dec(rec['revenue']) + to_dec(rev_val)))

    for o in sales_orders:
        for fi in (o.flex_items or []):
            _acc_media('Flex', fi.media_name, fi.total_sqft or 0, 'SqFt', fi.design_charges or 0, fi.total_amount or 0, o.id)
        for di in (o.digital_items or []):
            _acc_media('Digital', di.media_name, di.quantity or 0, 'Sheets', di.design_charges or 0, di.total_amount or 0, o.id)
        for oi in (o.offset_items or []):
            _acc_media('Offset', oi.item_name, oi.quantity or 0, 'Pcs', oi.design_charges or 0, oi.total_amount or 0, o.id)
        for othi in (o.other_items or []):
            _acc_media('Other', othi.item_name, othi.quantity or 0, 'Qty', othi.design_charges or 0, othi.total_amount or 0, o.id)

    media_report_rows = [
        {**v, 'orders_count': len(v['order_ids'])}
        for v in media_agg.values()
    ]
    media_report_rows.sort(key=lambda r: r['revenue'], reverse=True)
    media_report_totals = {
        'count': len(media_report_rows),
        'revenue': float(round2(sum((to_dec(r['revenue']) for r in media_report_rows), D_ZERO))),
    }

    # 6. Pending Bill Report (Filtered Unpaid & Partially Paid Bills)
    pend_q = Order.query.filter(Order.payment_status != 'CANCELLED', Order.balance_amount > 0.01)
    if book_filter in ('CASH', 'GST'):
        pend_q = pend_q.filter(Order.company_id == book_filter)
    if date_from:
        pend_q = pend_q.filter(db.func.date(Order.order_date) >= date_from)
    if date_to:
        pend_q = pend_q.filter(db.func.date(Order.order_date) <= date_to)
    pending_orders = pend_q.order_by(Order.balance_amount.desc(), Order.id.desc()).all()
    pending_totals = {
        'count': len(pending_orders),
        'grand_total': float(round2(sum((to_dec(o.grand_total or 0) for o in pending_orders), D_ZERO))),
        'paid': float(round2(sum((to_dec(o.advance_paid or 0) for o in pending_orders), D_ZERO))),
        'balance_due': float(round2(sum((to_dec(o.balance_amount or 0) for o in pending_orders), D_ZERO))),
    }

    return render_template(
        'reports.html',
        pnl=pnl,
        gst_reg=gst_reg,
        audit_logs=audit_logs,
        sales_orders=sales_orders,
        sales_totals=sales_totals,
        purchase_rows=purchase_rows,
        purchase_totals=purchase_totals,
        payment_rows=payment_rows,
        payment_totals=payment_totals,
        expense_rows=expense_rows,
        expense_totals=expense_totals,
        media_report_rows=media_report_rows,
        media_report_totals=media_report_totals,
        pending_orders=pending_orders,
        pending_totals=pending_totals,
        book_filter=book_filter,
        active_report_tab=active_report_tab,
        date_from=date_from,
        date_to=date_to,
        today_date=date.today(),
    )


# =========================================================
# 12. EXCEL IMPORT / EXPORT & TEMPLATE GENERATOR
# =========================================================
@extra_bp.route('/excel')
def excel_page():
    logs = ImportLog.query.order_by(ImportLog.id.desc()).limit(20).all()
    return render_template('excel_io.html', logs=logs)


@extra_bp.route('/excel/template')
def download_excel_template():
    data = excel_io.generate_blank_template_bytes()
    return Response(
        data,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=PrinterFlex_Import_Template.xlsx"}
    )


@extra_bp.route('/excel/export-all')
def export_all_excel():
    data = excel_io.export_all_erp_excel_bytes()
    return Response(
        data,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=PrinterFlex_Full_Export_{date.today()}.xlsx"}
    )


@extra_bp.route('/api/excel/preview', methods=['POST'])
def api_excel_preview():
    f = request.files.get('file')
    if not f or not f.filename.lower().endswith('.xlsx'):
        return jsonify({'success': False, 'message': 'Please upload a valid .xlsx Excel file.'}), 400
    try:
        res = excel_io.preview_excel_workbook(f.read())
        return jsonify({'success': True, **res})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 400


@extra_bp.route('/api/excel/commit', methods=['POST'])
def api_excel_commit():
    f = request.files.get('file')
    if not f or not f.filename.lower().endswith('.xlsx'):
        return jsonify({'success': False, 'message': 'Please upload a valid .xlsx Excel file.'}), 400
    options = {
        'estimate_target': request.form.get('estimate_target', 'CASH_INVOICE'),
        'ledger_balance_mode': request.form.get('ledger_balance_mode', 'REFERENCE_ONLY'),
        'duplicate_policy': request.form.get('duplicate_policy', 'SKIP'),
        'default_unpaid_status': request.form.get('default_unpaid_status', 'UNPAID'),
    }
    res = excel_io.commit_excel_import(f.read(), f.filename, _get_db_path(), options)
    return jsonify(res)


@extra_bp.route('/api/excel/legacy-json', methods=['POST'])
@admin_required
def api_legacy_json_import():
    f = request.files.get('file')
    if not f or not f.filename.lower().endswith('.json'):
        return jsonify({'success': False, 'message': 'Please upload a valid .json backup file.'}), 400
    res = excel_io.import_legacy_json_backup(f.read(), f.filename, _get_db_path())
    return jsonify(res)


# =========================================================
# 13. HR: EMPLOYEES, ATTENDANCE & SALARY (ADMIN-ONLY)
# =========================================================
@extra_bp.route('/hr')
@admin_required
def hr_page():
    att_date_str = request.args.get('att_date', date.today().strftime('%Y-%m-%d'))
    month_str = request.args.get('month', att_date_str[:7] if len(att_date_str) >= 7 else date.today().strftime('%Y-%m'))
    emp_filter_raw = (request.args.get('emp_id') or '').strip()
    emp_filter = int(emp_filter_raw) if emp_filter_raw.isdigit() else None
    att_date = datetime.strptime(att_date_str, '%Y-%m-%d').date()

    employees = Employee.query.order_by(Employee.name.asc()).all()
    day_rows = Attendance.query.filter_by(att_date=att_date).all()
    day_atts = {a.employee_id: a.status for a in day_rows}
    day_notes = {a.employee_id: (a.notes or '') for a in day_rows}
    payouts = SalaryPayout.query.order_by(SalaryPayout.id.desc()).limit(30).all()

    # Compute monthly attendance, earned salary & pending advance per employee
    month_summary = {}
    pending_advance_map = {}
    for emp in employees:
        m_atts = Attendance.query.filter(
            Attendance.employee_id == emp.id,
            db.func.strftime('%Y-%m', Attendance.att_date) == month_str
        ).all()
        p_days = sum(1 for a in m_atts if a.status == 'PRESENT')
        h_days = sum(1 for a in m_atts if a.status == 'HALF_DAY')
        ab_days = sum(1 for a in m_atts if a.status == 'ABSENT')
        lv_days = sum(1 for a in m_atts if a.status == 'LEAVE')
        sal_calc = calc_prorata_salary(emp.monthly_salary, p_days, h_days)
        pend_adv = round(sum(
            max(0.0, float(a.amount or 0) - float(a.recovered_amount or 0))
            for a in (emp.advances or [])
        ), 2)
        pending_advance_map[emp.id] = pend_adv
        month_summary[emp.id] = {
            "present": p_days, "half": h_days, "absent": ab_days, "leave": lv_days,
            "earned": sal_calc['earned_salary'],
            "pending_advance": pend_adv,
            "monthly_salary": float(emp.monthly_salary or 0),
        }

    adv_q = EmployeeAdvance.query
    if emp_filter:
        adv_q = adv_q.filter(EmployeeAdvance.employee_id == emp_filter)
    advances = adv_q.order_by(EmployeeAdvance.advance_date.desc(), EmployeeAdvance.id.desc()).limit(50).all()
    total_pending_advance = round(sum(pending_advance_map.values()), 2)

    # Detailed Attendance & Leave History Register for selected month (+ optional employee)
    rec_q = Attendance.query.filter(db.func.strftime('%Y-%m', Attendance.att_date) == month_str)
    if emp_filter:
        rec_q = rec_q.filter(Attendance.employee_id == emp_filter)
    att_records = rec_q.order_by(Attendance.att_date.desc(), Attendance.id.desc()).all()
    leave_count = sum(1 for a in att_records if a.status == 'LEAVE')
    absent_count = sum(1 for a in att_records if a.status == 'ABSENT')

    return render_template(
        'hr.html',
        employees=employees,
        day_atts=day_atts,
        day_notes=day_notes,
        payouts=payouts,
        advances=advances,
        pending_advance_map=pending_advance_map,
        total_pending_advance=total_pending_advance,
        month_summary=month_summary,
        att_records=att_records,
        leave_count=leave_count,
        absent_count=absent_count,
        emp_filter=emp_filter,
        att_date=att_date_str,
        month_str=month_str,
        today_str=date.today().strftime('%Y-%m-%d')
    )


@extra_bp.route('/hr/employee/add', methods=['POST'])
@admin_required
def add_employee():
    emp = Employee(
        name=request.form.get('name', '').strip(),
        role=request.form.get('role', 'Operator').strip(),
        phone=request.form.get('phone', '').strip(),
        monthly_salary=float(round2(request.form.get('monthly_salary', 0) or 0)),
        is_active=True
    )
    db.session.add(emp)
    services.log_audit("ADD_EMPLOYEE", "Employee", emp.name, f"Salary Rs.{emp.monthly_salary}")
    db.session.commit()
    flash(f"Employee '{emp.name}' added!", "success")
    return redirect(url_for('extra.hr_page'))


@extra_bp.route('/hr/attendance/save', methods=['POST'])
@admin_required
def save_attendance():
    att_date_str = request.form.get('att_date', date.today().strftime('%Y-%m-%d'))
    att_date = datetime.strptime(att_date_str, '%Y-%m-%d').date()
    employees = Employee.query.filter_by(is_active=True).all()
    for emp in employees:
        st = request.form.get(f"att_{emp.id}")
        note_val = (request.form.get(f"note_{emp.id}") or "").strip()[:200]
        if st in ('PRESENT', 'HALF_DAY', 'ABSENT', 'LEAVE'):
            rec = Attendance.query.filter_by(employee_id=emp.id, att_date=att_date).first()
            if rec:
                rec.status = st
                rec.notes = note_val
            else:
                db.session.add(Attendance(employee_id=emp.id, att_date=att_date, status=st, notes=note_val))
    db.session.commit()
    flash(f"Attendance & Leave saved for {att_date_str}!", "success")
    return redirect(url_for('extra.hr_page', att_date=att_date_str, month=att_date_str[:7]))


@extra_bp.route('/hr/advance/add', methods=['POST'])
@admin_required
def add_employee_advance():
    try:
        emp_id = int(request.form.get('employee_id'))
        emp = Employee.query.get_or_404(emp_id)
        adv_date_str = (request.form.get('advance_date') or '').strip()
        adv_date = datetime.strptime(adv_date_str, '%Y-%m-%d').date() if adv_date_str else date.today()
        amount = float(round2(request.form.get('amount', 0) or 0))
        if amount <= 0:
            flash("Advance amount must be greater than Rs.0.", "warning")
            return redirect(url_for('extra.hr_page'))
        mode = (request.form.get('payment_mode') or 'Cash').strip()
        ref_no = (request.form.get('reference_no') or '').strip()[:100]
        notes = (request.form.get('notes') or '').strip()[:255]

        adv = EmployeeAdvance(
            employee_id=emp.id,
            advance_date=adv_date,
            amount=amount,
            recovered_amount=0.0,
            payment_mode=mode,
            reference_no=ref_no,
            notes=notes,
            status='PENDING',
        )
        db.session.add(adv)
        services.log_audit("EMPLOYEE_ADVANCE", "Employee", emp.name, f"Advance Rs.{amount:,.2f} on {adv_date} ({mode})")
        db.session.commit()
        flash(f"Advance of Rs.{amount:,.2f} recorded for {emp.name}!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Advance error: {str(e)}", "danger")
    return redirect(url_for('extra.hr_page'))


@extra_bp.route('/hr/advance/<int:adv_id>/delete', methods=['POST'])
def delete_employee_advance(adv_id):
    emp_name, amt = services.delete_employee_advance_permanently(adv_id)
    db.session.commit()
    flash(f"Deleted advance entry of Rs.{amt:,.2f} for {emp_name} (saved in Deleted Logs).", "success")
    return redirect(url_for('extra.hr_page'))


@extra_bp.route('/hr/employee/<int:emp_id>/delete', methods=['POST'])
def delete_employee(emp_id):
    try:
        ename = services.delete_employee_permanently(emp_id)
        db.session.commit()
        flash(f"Employee '{ename}' and all linked HR records deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(url_for('extra.hr_page'))


@extra_bp.route('/hr/salary/<int:payout_id>/delete', methods=['POST'])
def delete_salary_payout(payout_id):
    try:
        emp_name = services.delete_salary_payout_permanently(payout_id)
        db.session.commit()
        flash(f"Salary payout for '{emp_name}' deleted permanently.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Delete failed: {str(e)}", "danger")
    return redirect(url_for('extra.hr_page'))


@extra_bp.route('/hr/attendance/<int:att_id>/delete', methods=['POST'])
def delete_attendance_record(att_id):
    services.delete_attendance_permanently(att_id)
    db.session.commit()
    flash("Attendance record deleted (saved in Deleted Logs).", "success")
    return redirect(request.referrer or url_for('extra.hr_page'))


@extra_bp.route('/machine-counter/<int:log_id>/delete', methods=['POST'])
def delete_machine_log(log_id):
    services.delete_machine_log_permanently(log_id)
    db.session.commit()
    flash("Machine counter log deleted (saved in Deleted Logs).", "success")
    return redirect(url_for('machine_counter'))


@extra_bp.route('/hr/salary/generate', methods=['POST'])
@admin_required
def generate_salary():
    try:
        emp_id = int(request.form.get('employee_id'))
        month_year = request.form.get('month_year', date.today().strftime('%Y-%m'))
        present = int(request.form.get('present_days', 0) or 0)
        half = int(request.form.get('half_days', 0) or 0)
        bonus = float(round2(request.form.get('bonus', 0) or 0))
        other_deduction = float(round2(request.form.get('deduction', 0) or 0))
        req_adv_adj = float(round2(request.form.get('advance_adjusted', 0) or 0))
        mode = request.form.get('payment_mode', 'Cash')
        notes = request.form.get('notes', '').strip()

        emp = Employee.query.get_or_404(emp_id)

        # FIFO settle pending employee advances up to requested advance_adjusted
        actual_adv_adj = 0.0
        if req_adv_adj > 0:
            rem_adj = req_adv_adj
            pending_advs = EmployeeAdvance.query.filter(
                EmployeeAdvance.employee_id == emp.id,
                EmployeeAdvance.status.in_(['PENDING', 'PARTIAL'])
            ).order_by(EmployeeAdvance.advance_date.asc(), EmployeeAdvance.id.asc()).all()
            for adv in pending_advs:
                if rem_adj <= 0.005:
                    break
                avail = round(max(0.0, float(adv.amount or 0) - float(adv.recovered_amount or 0)), 2)
                if avail <= 0.005:
                    adv.status = 'SETTLED'
                    continue
                take = round(min(rem_adj, avail), 2)
                adv.recovered_amount = round(float(adv.recovered_amount or 0) + take, 2)
                rem_left = round(float(adv.amount or 0) - adv.recovered_amount, 2)
                adv.status = 'SETTLED' if rem_left <= 0.005 else 'PARTIAL'
                actual_adv_adj = round(actual_adv_adj + take, 2)
                rem_adj = round(rem_adj - take, 2)

        total_deduction = round(other_deduction + actual_adv_adj, 2)
        calc = calc_prorata_salary(emp.monthly_salary, present, half, bonus, total_deduction)
        payout = SalaryPayout(
            employee_id=emp.id, month_year=month_year,
            present_days=present, half_days=half, absent_days=max(0, 30 - present - half),
            base_salary=emp.monthly_salary, earned_salary=calc['earned_salary'],
            bonus=calc['bonus'], advance_adjusted=actual_adv_adj,
            deduction=calc['deduction'], net_payable=calc['net_payable'],
            payment_mode=mode, paid_date=date.today(), notes=notes
        )
        db.session.add(payout)
        services.log_audit(
            "SALARY_PAYOUT", "Employee", emp.name,
            f"{month_year}: Net Rs.{calc['net_payable']} (Adv Adjusted: Rs.{actual_adv_adj})"
        )
        db.session.commit()
        adv_msg = f" (Advance adjusted: Rs.{actual_adv_adj:,.2f})" if actual_adv_adj > 0 else ""
        flash(f"Salary payout generated for {emp.name}: Rs.{calc['net_payable']:,.2f}{adv_msg}", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Salary error: {str(e)}", "danger")
    return redirect(url_for('extra.hr_page'))


# =========================================================
# 14. WHATSAPP TEMPLATES
# =========================================================
@extra_bp.route('/whatsapp-templates')
def whatsapp_templates_page():
    templates = WhatsAppTemplate.query.order_by(WhatsAppTemplate.id.asc()).all()
    return render_template('whatsapp_templates.html', templates=templates)


@extra_bp.route('/whatsapp-templates/save', methods=['POST'])
def save_whatsapp_template():
    t_id = int(request.form.get('template_id'))
    tpl = WhatsAppTemplate.query.get_or_404(t_id)
    tpl.title = request.form.get('title', tpl.title).strip()
    tpl.body = request.form.get('body', tpl.body).strip()
    services.log_audit("UPDATE_WA_TEMPLATE", "WhatsAppTemplate", tpl.template_key, "Updated template text")
    db.session.commit()
    flash(f"Template '{tpl.title}' updated!", "success")
    return redirect(url_for('extra.whatsapp_templates_page'))


# =========================================================
# 15. SQLITE BACKUP & RESTORE (ADMIN-ONLY)
# =========================================================
@extra_bp.route('/backup')
@admin_required
def backup_page():
    db_path = _get_db_path()
    profile = CompanyProfile.query.first()
    ext_path = profile.external_backup_path if profile else ""
    ok, integrity_msg = backup_manager.verify_sqlite_integrity(db_path)
    backups = backup_manager.list_backups(ext_path)
    db_size_kb = round(os.path.getsize(db_path) / 1024.0, 1) if os.path.exists(db_path) else 0
    return render_template(
        'backup.html',
        integrity_ok=ok,
        integrity_msg=integrity_msg,
        backups=backups,
        db_path=db_path,
        db_size_kb=db_size_kb,
        backup_dir=backup_manager.get_backup_dir(ext_path)
    )


@extra_bp.route('/backup/create', methods=['POST'])
@admin_required
def create_backup():
    profile = CompanyProfile.query.first()
    ext_path = profile.external_backup_path if profile else ""
    meta, err = backup_manager.create_sqlite_backup(_get_db_path(), label="manual", external_path=ext_path)
    if err:
        flash(f"Backup failed: {err}", "danger")
    else:
        services.log_audit("CREATE_BACKUP", "Backup", meta['filename'], f"SHA256: {meta['sha256'][:12]}")
        db.session.commit()
        flash(f"Verified SQLite backup created: {meta['filename']} (SHA-256 verified)", "success")
    return redirect(url_for('extra.backup_page'))


@extra_bp.route('/backup/download/<filename>')
@admin_required
def download_backup(filename):
    safe_name = os.path.basename(filename)
    profile = CompanyProfile.query.first()
    ext_path = profile.external_backup_path if profile else ""
    fpath = os.path.join(backup_manager.get_backup_dir(ext_path), safe_name)
    if not os.path.exists(fpath):
        flash("Backup file not found.", "danger")
        return redirect(url_for('extra.backup_page'))
    return send_file(fpath, as_attachment=True, download_name=safe_name)


@extra_bp.route('/backup/restore', methods=['POST'])
@admin_required
def restore_backup():
    f = request.files.get('backup_file')
    if not f or not (f.filename.endswith('.sqlite') or f.filename.endswith('.db')):
        flash("Please upload a valid .sqlite or .db backup file.", "warning")
        return redirect(url_for('extra.backup_page'))

    profile = CompanyProfile.query.first()
    ext_path = profile.external_backup_path if profile else ""
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    try:
        f.save(tmp_path)
        db.session.remove()
        ok, msg = backup_manager.restore_sqlite_backup(_get_db_path(), tmp_path, external_path=ext_path)
        if ok:
            flash(msg, "success")
        else:
            flash(msg, "danger")
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    return redirect(url_for('extra.backup_page'))


# =========================================================
# 16. SHARED MEDIA & RATE MASTER (/media) + SETTINGS MASTERS
# =========================================================
@extra_bp.route('/media')
def media_master_page():
    cat = request.args.get('category', 'all').lower()
    q = MediaMaster.query
    if cat in ('flex', 'digital', 'offset', 'other'):
        q = q.filter(MediaMaster.category == cat)
    raw_medias = q.order_by(MediaMaster.id.desc()).all()
    cat_meta = [
        ('flex', '1. Flex & Banner (Sq.Ft)', 'bg-gradient-to-r from-pink-600 to-rose-600 text-white'),
        ('digital', '2. Digital Print Sheet', 'bg-gradient-to-r from-blue-600 to-indigo-600 text-white'),
        ('offset', '3. Offset Item', 'bg-gradient-to-r from-emerald-600 to-teal-600 text-white'),
        ('other', '4. Other / Custom Job', 'bg-gradient-to-r from-purple-600 to-violet-600 text-white'),
    ]
    cat_rank = {k: idx for idx, (k, _, _) in enumerate(cat_meta)}
    medias = sorted(raw_medias, key=lambda m: (cat_rank.get((m.category or 'other').lower(), 9), -(m.id or 0)))
    media_groups = []
    for ck, clabel, cgrad in cat_meta:
        grp_items = [m for m in medias if (m.category or 'other').lower() == ck]
        if grp_items and (cat == 'all' or cat == ck):
            media_groups.append({'key': ck, 'label': clabel, 'grad': cgrad, 'rows': grp_items})
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    stock_items = StockItem.query.filter_by(is_active=True).order_by(StockItem.id.desc()).all()
    stock_meta_map = {}
    for st in stock_items:
        sm = services.get_stock_item_metrics(st)
        sqft_base, sqft_landed = services.get_stock_item_cost_per_sqft(st, sm)
    material_stock_items = []
    ink_stock_items = []
    for st in stock_items:
        sm = services.get_stock_item_metrics(st)
        sqft_base, sqft_landed = services.get_stock_item_cost_per_sqft(st, sm)
        u_cost = round(float(sm["weighted_avg_cost"] or 0), 4)
        meta_obj = {
            "id": st.id,
            "name": st.name,
            "stock_type": sm["stock_type"],
            "unit": sm["stock_unit"],
            "unit_cost": u_cost,
            "unit_landed": round(float(sm["landed_cost_incl_gst"] or 0), 4),
            "ml_cost": round(u_cost / 1000.0, 4) if sm["stock_type"] == "Liquid" else 0.0,
            "sqft_cost": round(float(sqft_base), 4),
            "sqft_landed": round(float(sqft_landed), 4),
            "area_per_sheet": float(sm.get("area_per_sheet") or 0),
        }
        stock_meta_map[st.id] = meta_obj
        if sm["stock_type"] == "Liquid":
            ink_stock_items.append(st)
        else:
            material_stock_items.append(st)

    mappings = {m.media_name.lower(): m for m in RollMediaMapping.query.all()}
    media_roll_map = {}
    for med in medias:
        active_recipe = []
        for r in (med.recipe_items or []):
            has_alt = bool(services._parse_alt_stock_ids(getattr(r, "alt_stock_ids", "")))
            if (r.stock_item and r.stock_item.is_active) or has_alt or getattr(r, "media_cost_override", None) is not None or float(getattr(r, "print_charge", 0) or 0) > 0 or float(getattr(r, "ink_cost_rate", 0) or 0) > 0:
                active_recipe.append(r)

        if active_recipe:
            recipe_rows = []
            mat_rows = []
            ink_rows = []
            tot_mat_base = 0.0
            tot_print_base = 0.0
            tot_ink_base = 0.0
            tot_landed = 0.0
            for r in active_recipe:
                st_obj = r.stock_item if (r.stock_item and r.stock_item.is_active) else None
                alt_ids = services._parse_alt_stock_ids(getattr(r, "alt_stock_ids", ""))
                alt_names = [stock_meta_map[aid]["name"] for aid in alt_ids if aid in stock_meta_map]
                smeta = stock_meta_map.get(st_obj.id) if st_obj else (stock_meta_map.get(alt_ids[0]) if alt_ids else {})
                b_type = r.basis or "per_sqft"
                q_u = float(r.qty_per_unit or 0)
                w_p = float(r.waste_percent or 0.0)
                mult = q_u * (1.0 + w_p / 100.0)
                p_chg = round(float(getattr(r, "print_charge", 0) or 0.0), 2)
                i_chg = round(float(getattr(r, "ink_cost_rate", 0) or 0.0), 2)
                m_ovr = getattr(r, "media_cost_override", None)
                is_ink = services._is_ink_recipe_item(st_obj, r.role_label) if st_obj else (r.role_label or "").strip().lower().startswith("ink")
                if m_ovr is not None:
                    c_b = round(float(m_ovr), 2)
                    c_l = c_b
                elif is_ink and st_obj:
                    base_u = smeta.get("unit_cost", 0.0)
                    land_u = smeta.get("unit_landed", 0.0)
                    c_b = round(base_u * mult, 2)
                    c_l = round(land_u * mult, 2)
                elif st_obj or alt_ids:
                    base_u = smeta.get("unit_cost", 0.0) if b_type == "per_qty" else smeta.get("sqft_cost", 0.0)
                    land_u = smeta.get("unit_landed", 0.0) if b_type == "per_qty" else smeta.get("sqft_landed", 0.0)
                    c_b = round(base_u * mult, 2)
                    c_l = round(land_u * mult, 2)
                else:
                    c_b = 0.0
                    c_l = 0.0

                if is_ink:
                    tot_ink_base += c_b
                else:
                    tot_mat_base += c_b
                tot_print_base += p_chg
                tot_ink_base += i_chg
                tot_landed += (c_l + p_chg + i_chg)
                all_names = []
                if st_obj:
                    all_names.append(st_obj.name)
                for an in alt_names:
                    if an not in all_names:
                        all_names.append(an)
                row_d = {
                    "stock_id": st_obj.id if st_obj else (alt_ids[0] if alt_ids else ""),
                    "alt_stock_ids": alt_ids,
                    "stock_name": st_obj.name if st_obj else (all_names[0] if all_names else (r.role_label or med.name)),
                    "all_stock_names": all_names,
                    "stock_type": smeta.get("stock_type", "Roll"),
                    "unit": smeta.get("unit", "sqft"),
                    "role_label": r.role_label or ("Ink" if is_ink else ""),
                    "is_ink": is_ink,
                    "basis": b_type,
                    "qty_per_unit": q_u,
                    "ml_per_unit": round(q_u * 1000.0, 2) if is_ink else 0.0,
                    "waste_percent": w_p,
                    "print_charge": p_chg,
                    "ink_cost_rate": i_chg,
                    "media_cost_override": round(float(m_ovr), 2) if m_ovr is not None else None,
                    "cost": c_b,
                    "layer_total_cost": round(c_b + p_chg + i_chg, 2),
                    "landed_cost": c_l,
                }
                recipe_rows.append(row_d)
                if is_ink:
                    ink_rows.append(row_d)
                else:
                    mat_rows.append(row_d)
            tot_base = round(tot_mat_base + tot_print_base + tot_ink_base, 2)
            media_roll_map[med.id] = {
                "stock_id": mat_rows[0]["stock_id"] if mat_rows else (recipe_rows[0]["stock_id"] or ""),
                "stock_name": mat_rows[0]["stock_name"] if mat_rows else recipe_rows[0]["stock_name"],
                "material_cost": round(tot_mat_base, 2),
                "print_cost": round(tot_print_base, 2),
                "ink_cost": round(tot_ink_base, 2),
                "cost": tot_base,
                "landed_cost": round(tot_landed, 2),
                "margin": round(float(med.default_rate or 0) - tot_base, 2),
                "recipe": recipe_rows,
                "materials": mat_rows,
                "inks": ink_rows,
                "is_combo": len(mat_rows) > 1 or len(recipe_rows) > 1,
            }
        else:
            mp = mappings.get((med.name or '').lower())
            if mp and mp.stock_item and mp.stock_item.is_active:
                smeta = stock_meta_map.get(mp.stock_item_id) or {}
                c = round(float(smeta.get("sqft_cost", 0.0)), 2)
                c_l = round(float(smeta.get("sqft_landed", 0.0)), 2)
                rec_one = {
                    "stock_id": mp.stock_item_id,
                    "alt_stock_ids": [],
                    "stock_name": mp.stock_item.name,
                    "all_stock_names": [mp.stock_item.name],
                    "stock_type": smeta.get("stock_type", "Roll"),
                    "unit": smeta.get("unit", "sqft"),
                    "role_label": "Primary",
                    "is_ink": False,
                    "basis": "per_sqft",
                    "qty_per_unit": 1.0,
                    "ml_per_unit": 0.0,
                    "waste_percent": 0.0,
                    "print_charge": 0.0,
                    "ink_cost_rate": 0.0,
                    "media_cost_override": None,
                    "cost": c,
                    "layer_total_cost": c,
                    "landed_cost": c_l,
                }
                media_roll_map[med.id] = {
                    "stock_id": mp.stock_item_id,
                    "stock_name": mp.stock_item.name,
                    "material_cost": c,
                    "print_cost": 0.0,
                    "ink_cost": 0.0,
                    "cost": c,
                    "landed_cost": c_l,
                    "margin": round(float(med.default_rate or 0) - c, 2),
                    "recipe": [rec_one],
                    "materials": [rec_one],
                    "inks": [],
                    "is_combo": False,
                }
    book_prof = services.get_book_profile()
    shop_overhead_per_sqft = round(
        float(book_prof.get("ink_cost_per_sqft", 0) or 0) + float(book_prof.get("printing_cost_per_sqft", 0) or 0),
        2
    )
    return render_template(
        'media_master.html',
        medias=medias,
        media_groups=media_groups,
        digital_slabs=digital_slabs,
        offset_bulk=offset_bulk,
        stock_items=stock_items,
        material_stock_items=material_stock_items,
        ink_stock_items=ink_stock_items,
        stock_meta_map=stock_meta_map,
        media_roll_map=media_roll_map,
        shop_overhead_per_sqft=shop_overhead_per_sqft,
        active_tile=cat
    )


@extra_bp.route('/media/add', methods=['POST'])
def media_add_item():
    edit_id = (request.form.get('edit_media_id') or '').strip()
    cat = request.form.get('category', 'flex').strip().lower()
    name = request.form.get('name', '').strip()
    if name:
        rate = float(round2(request.form.get('default_rate', 0) or 0))
        unit = request.form.get('unit', 'sqft').strip()
        gst_rate = float(round2(request.form.get('gst_rate', 18) or 0))
        hsn_sac = request.form.get('hsn_sac', '4911').strip()
        stock_id_raw = (request.form.get('stock_item_id') or '').strip()
        stock_id = int(stock_id_raw) if stock_id_raw.isdigit() else None
        primary_basis = (request.form.get('primary_basis') or 'per_sqft').strip()
        if primary_basis not in ('per_sqft', 'per_qty'):
            primary_basis = 'per_sqft'
        try:
            primary_qty = max(0.0001, float(request.form.get('primary_qty', 1) or 1))
        except Exception:
            primary_qty = 1.0
        try:
            primary_waste = max(0.0, float(request.form.get('primary_waste', 0) or 0))
        except Exception:
            primary_waste = 0.0

        # Parse extra combo recipe materials (e.g. Foam Sheet + Lamination Roll) + Excel-style Print/Pasting & Ink ₹/sqft + Multi-Width Rolls
        extra_sids = request.form.getlist('recipe_stock_id[]')
        extra_roles = request.form.getlist('recipe_role[]')
        extra_bases = request.form.getlist('recipe_basis[]')
        extra_qtys = request.form.getlist('recipe_qty[]')
        extra_wastes = request.form.getlist('recipe_waste[]')
        extra_prints = request.form.getlist('recipe_print_charge[]')
        extra_inks = request.form.getlist('recipe_ink_rate[]')
        extra_med_costs = request.form.getlist('recipe_media_cost[]')
        extra_alts = request.form.getlist('recipe_alt_stock_ids[]')

        def _f_opt(val_str):
            s = (val_str or '').strip()
            if not s:
                return None
            try:
                return max(0.0, float(s))
            except Exception:
                return None

        primary_print = max(0.0, float(request.form.get('primary_print_charge', 0) or 0))
        primary_ink = max(0.0, float(request.form.get('primary_ink_rate', 0) or 0))
        primary_med_ovr = _f_opt(request.form.get('primary_media_cost', ''))
        primary_alts_list = [str(int(x)) for x in request.form.getlist('primary_alt_stock_ids[]') if str(x).strip().isdigit()]
        if not primary_alts_list and request.form.get('primary_alt_stock_ids_csv'):
            primary_alts_list = [str(x) for x in services._parse_alt_stock_ids(request.form.get('primary_alt_stock_ids_csv'))]
        primary_alts_csv = ",".join(x for x in primary_alts_list if str(x) != str(stock_id or ''))

        recipe_entries = []
        seen_sids = set()
        if stock_id or primary_print > 0 or primary_ink > 0 or primary_med_ovr is not None or primary_alts_list:
            eff_sid = stock_id or (int(primary_alts_list[0]) if primary_alts_list else None)
            if eff_sid:
                seen_sids.add(eff_sid)
            recipe_entries.append({
                "stock_item_id": eff_sid,
                "role_label": (request.form.get('primary_role') or 'Primary Material').strip() or 'Primary Material',
                "basis": primary_basis,
                "qty_per_unit": primary_qty,
                "waste_percent": primary_waste,
                "print_charge": primary_print,
                "ink_cost_rate": primary_ink,
                "media_cost_override": primary_med_ovr,
                "alt_stock_ids": primary_alts_csv,
            })

        n_extra = max(len(extra_sids), len(extra_roles), len(extra_prints), len(extra_inks), len(extra_med_costs))
        for idx in range(n_extra):
            sid_s = (extra_sids[idx] if idx < len(extra_sids) else '').strip()
            sid_int = int(sid_s) if sid_s.isdigit() else None
            r_role = (extra_roles[idx] if idx < len(extra_roles) else '').strip()
            r_print = max(0.0, float((extra_prints[idx] if idx < len(extra_prints) else '') or 0))
            r_ink = max(0.0, float((extra_inks[idx] if idx < len(extra_inks) else '') or 0))
            r_med_ovr = _f_opt(extra_med_costs[idx] if idx < len(extra_med_costs) else '')
            r_alt_csv = ",".join(str(x) for x in services._parse_alt_stock_ids(extra_alts[idx] if idx < len(extra_alts) else '') if str(x) != str(sid_int or ''))
            if not sid_int and not r_alt_csv and r_print <= 0 and r_ink <= 0 and r_med_ovr is None:
                continue
            if sid_int:
                if sid_int in seen_sids:
                    continue
                seen_sids.add(sid_int)
            r_basis = (extra_bases[idx] if idx < len(extra_bases) else 'per_sqft').strip()
            if r_basis not in ('per_sqft', 'per_qty'):
                r_basis = 'per_sqft'
            try:
                r_qty = max(0.0001, float((extra_qtys[idx] if idx < len(extra_qtys) else '') or 1))
            except Exception:
                r_qty = 1.0
            try:
                r_waste = max(0.0, float((extra_wastes[idx] if idx < len(extra_wastes) else '') or 0))
            except Exception:
                r_waste = 0.0
            recipe_entries.append({
                "stock_item_id": sid_int,
                "role_label": r_role or f'Material {len(recipe_entries) + 1}',
                "basis": r_basis,
                "qty_per_unit": r_qty,
                "waste_percent": r_waste,
                "print_charge": r_print,
                "ink_cost_rate": r_ink,
                "media_cost_override": r_med_ovr,
                "alt_stock_ids": r_alt_csv,
            })

        # Parse dedicated Ink items (ml or Ltr per Sq.Ft / per Qty)
        ink_sids = request.form.getlist('ink_stock_id[]')
        ink_bases = request.form.getlist('ink_basis[]')
        ink_qtys = request.form.getlist('ink_qty[]')
        ink_units = request.form.getlist('ink_unit[]')
        ink_wastes = request.form.getlist('ink_waste[]')
        for idx, sid_raw in enumerate(ink_sids):
            sid_s = (sid_raw or '').strip()
            if not sid_s.isdigit():
                continue
            sid_int = int(sid_s)
            if sid_int in seen_sids:
                continue
            seen_sids.add(sid_int)
            i_basis = (ink_bases[idx] if idx < len(ink_bases) else 'per_sqft').strip()
            if i_basis not in ('per_sqft', 'per_qty'):
                i_basis = 'per_sqft'
            i_unit = (ink_units[idx] if idx < len(ink_units) else 'ml').strip().lower()
            try:
                raw_q = max(0.00001, float((ink_qtys[idx] if idx < len(ink_qtys) else '') or 0))
            except Exception:
                raw_q = 0.0
            if raw_q <= 0:
                continue
            q_ltr = (raw_q / 1000.0) if i_unit == 'ml' else raw_q
            try:
                i_waste = max(0.0, float((ink_wastes[idx] if idx < len(ink_wastes) else '') or 0))
            except Exception:
                i_waste = 0.0
            recipe_entries.append({
                "stock_item_id": sid_int,
                "role_label": "Ink",
                "basis": i_basis,
                "qty_per_unit": q_ltr,
                "waste_percent": i_waste,
                "print_charge": 0.0,
                "ink_cost_rate": 0.0,
                "media_cost_override": None,
                "alt_stock_ids": "",
            })

        if edit_id.isdigit():
            existing = MediaMaster.query.get(int(edit_id))
        else:
            existing = MediaMaster.query.filter(
                MediaMaster.category == cat, db.func.lower(MediaMaster.name) == name.lower()
            ).first()

        if existing:
            existing.category = cat
            existing.name = name
            existing.default_rate = rate
            existing.unit = unit
            existing.gst_rate = gst_rate
            existing.hsn_sac = hsn_sac
            existing.is_active = True
            target_med = existing
            flash(f"Updated media '{name}'!", "success")
        else:
            target_med = MediaMaster(
                category=cat, name=name, unit=unit, default_rate=rate,
                gst_rate=gst_rate, hsn_sac=hsn_sac, is_active=True
            )
            db.session.add(target_med)
            flash(f"Media '{name}' saved (newest shown at top)!", "success")

        db.session.flush()
        MediaRecipeItem.query.filter_by(media_id=target_med.id).delete()
        for sort_idx, ent in enumerate(recipe_entries):
            db.session.add(MediaRecipeItem(
                media_id=target_med.id,
                stock_item_id=ent["stock_item_id"],
                role_label=ent["role_label"],
                basis=ent["basis"],
                qty_per_unit=ent["qty_per_unit"],
                waste_percent=ent["waste_percent"],
                print_charge=ent.get("print_charge", 0.0),
                ink_cost_rate=ent.get("ink_cost_rate", 0.0),
                media_cost_override=ent.get("media_cost_override"),
                alt_stock_ids=ent.get("alt_stock_ids", ""),
                sort_order=sort_idx,
            ))

        primary_map_sid = next((e["stock_item_id"] for e in recipe_entries if e.get("stock_item_id")), stock_id)
        co = services.get_active_company_id()
        mp = RollMediaMapping.query.filter(db.func.lower(RollMediaMapping.media_name) == name.lower()).first()
        if primary_map_sid:
            if mp:
                mp.media_name = name
                mp.stock_item_id = primary_map_sid
            else:
                db.session.add(RollMediaMapping(company_id=co, media_name=name, stock_item_id=primary_map_sid))
        elif mp and edit_id.isdigit():
            db.session.delete(mp)
        db.session.commit()
    return redirect(url_for('extra.media_master_page', category=request.form.get('return_tile', 'all')))


@extra_bp.route('/media/<int:media_id>/toggle', methods=['POST'])
def media_toggle_item(media_id):
    m = MediaMaster.query.get_or_404(media_id)
    m.is_active = not m.is_active
    db.session.commit()
    flash(f"Media '{m.name}' {'activated' if m.is_active else 'deactivated'}.", "info")
    return redirect(request.referrer or url_for('extra.media_master_page'))


@extra_bp.route('/media/<int:media_id>/delete', methods=['POST'])
def media_delete_item(media_id):
    mname = services.delete_media_permanently(media_id)
    db.session.commit()
    flash(f"Media '{mname}' deleted (saved in Deleted Logs for restore).", "info")
    return redirect(request.referrer or url_for('extra.media_master_page'))


@extra_bp.route('/settings/media/add', methods=['POST'])
@admin_required
def settings_add_media():
    m = MediaMaster(
        category=request.form.get('category', 'flex'),
        name=request.form.get('name', '').strip(),
        unit=request.form.get('unit', 'sqft').strip(),
        default_rate=float(round2(request.form.get('default_rate', 0) or 0)),
        gst_rate=float(round2(request.form.get('gst_rate', 18) or 0)),
        hsn_sac=request.form.get('hsn_sac', '4911').strip(),
        is_active=True
    )
    if m.name:
        db.session.add(m)
        db.session.commit()
        flash(f"Media '{m.name}' added!", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/media/<int:media_id>/toggle', methods=['POST'])
@admin_required
def settings_toggle_media(media_id):
    m = MediaMaster.query.get_or_404(media_id)
    m.is_active = not m.is_active
    db.session.commit()
    flash(f"Media '{m.name}' {'activated' if m.is_active else 'deactivated'}.", "info")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/media/<int:media_id>/delete', methods=['POST'])
def settings_delete_media(media_id):
    mname = services.delete_media_permanently(media_id)
    db.session.commit()
    flash(f"Media '{mname}' deleted (saved in Deleted Logs for restore).", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/digital-slab/add', methods=['POST'])
@admin_required
def settings_add_digital_slab():
    s = DigitalSlabRate(
        media_name=request.form.get('media_name', '').strip(),
        min_qty=int(request.form.get('min_qty', 1) or 1),
        max_qty=int(request.form.get('max_qty', 100) or 100),
        rate_single_side=float(round2(request.form.get('rate_single_side', 10) or 0)),
        rate_both_side=float(round2(request.form.get('rate_both_side', 18) or 0))
    )
    if s.media_name:
        db.session.add(s)
        db.session.commit()
        flash("Digital slab rate added!", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/digital-slab/<int:slab_id>/delete', methods=['POST'])
def settings_delete_digital_slab(slab_id):
    services.delete_digital_slab_permanently(slab_id)
    db.session.commit()
    flash("Digital slab removed (saved in Deleted Logs).", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/offset-bulk/add', methods=['POST'])
@admin_required
def settings_add_offset_bulk():
    o = OffsetBulkRate(
        item_name=request.form.get('item_name', '').strip(),
        paper_gsm=request.form.get('paper_gsm', '100 GSM').strip(),
        size=request.form.get('size', 'A4').strip(),
        quantity=int(request.form.get('quantity', 1000) or 1000),
        total_price=float(round2(request.form.get('total_price', 1000) or 0))
    )
    if o.item_name:
        db.session.add(o)
        db.session.commit()
        flash("Offset bulk rate added!", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/offset-bulk/<int:rate_id>/delete', methods=['POST'])
def settings_delete_offset_bulk(rate_id):
    services.delete_offset_bulk_permanently(rate_id)
    db.session.commit()
    flash("Offset bulk rate removed (saved in Deleted Logs).", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/group/add', methods=['POST'])
@admin_required
def settings_add_group():
    name = request.form.get('name', '').strip()
    if name and not CustomerGroup.query.filter_by(name=name).first():
        g = CustomerGroup(
            name=name,
            discount_percentage=float(round2(request.form.get('discount_percentage', 0) or 0)),
            flex_rate_modifier=float(round2(request.form.get('flex_rate_modifier', 0) or 0)),
            description=request.form.get('description', '').strip()
        )
        db.session.add(g)
        db.session.commit()
        flash(f"Customer Group '{name}' added!", "success")
    return redirect(url_for('settings'))


@extra_bp.route('/settings/designer/add', methods=['POST'])
@admin_required
def settings_add_designer():
    name = request.form.get('name', '').strip()
    if name:
        db.session.add(Designer(name=name, phone=request.form.get('phone', '').strip(), is_active=True))
        db.session.commit()
        flash(f"Designer '{name}' added!", "success")
    return redirect(url_for('settings'))


# =========================================================
# 17. UNIVERSAL EXCEL & PDF EXPORT FOR EVERY PAGE
# =========================================================
@extra_bp.route('/export/<entity>/<fmt>')
def universal_export(entity, fmt):
    fmt = fmt.lower()
    if fmt not in ('excel', 'pdf'):
        flash("Unsupported export format.", "warning")
        return redirect(url_for('dashboard'))

    title, headers, rows, subtitle = export_utils.get_entity_export_dataset(entity, request.args)
    safe_entity = "".join(c for c in entity if c.isalnum() or c == '_')
    stamp = date.today().strftime('%Y-%m-%d')

    if fmt == 'excel':
        data = export_utils.build_excel_bytes(title, headers, rows, subtitle)
        return Response(
            data,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={APP_DISPLAY_NAME}_{safe_entity}_{stamp}.xlsx"}
        )
    else:
        data = export_utils.build_pdf_bytes(title, headers, rows, subtitle)
        return Response(
            data,
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={APP_DISPLAY_NAME}_{safe_entity}_{stamp}.pdf"}
        )


# =========================================================
# 18. UNIVERSAL BULK EDIT / SAVE & BULK DELETE API
# =========================================================
@extra_bp.route('/api/bulk/<entity>/delete', methods=['POST'])
def api_bulk_delete(entity):
    try:
        payload = request.get_json() or {}
        raw_ids = payload.get('ids', [])
        ids = [int(i) for i in raw_ids if str(i).isdigit()]
        if not ids:
            return jsonify({'success': False, 'message': 'No records selected.'}), 400

        affected = 0

        if entity == 'orders':
            for oid in ids:
                if Order.query.get(oid):
                    services.delete_order_permanently(oid)
                    affected += 1
            msg = f"Permanently deleted {affected} invoice(s). Stock, allocations and credit work restored."

        elif entity == 'customers':
            for cid in ids:
                if Customer.query.get(cid):
                    services.delete_customer_permanently(cid)
                    affected += 1
            msg = f"Permanently deleted {affected} customer(s) and their linked records."

        elif entity == 'payments':
            for pid in ids:
                if CustomerPayment.query.get(pid):
                    services.reverse_customer_payment(pid)
                    affected += 1
            msg = f"Permanently deleted {affected} payment/deposit receipt(s) and restored invoice dues."

        elif entity == 'credit_work':
            for wid in ids:
                if CreditWorkEntry.query.get(wid):
                    services.delete_credit_work_permanently(wid)
                    affected += 1
            msg = f"Deleted {affected} credit work entry(s) (saved in Deleted Logs)."

        elif entity == 'quotations':
            for qid in ids:
                if Quotation.query.get(qid):
                    services.delete_quotation_permanently(qid)
                    affected += 1
            msg = f"Deleted {affected} quotation(s) (saved in Deleted Logs)."

        elif entity == 'suppliers':
            for sid in ids:
                if Supplier.query.get(sid):
                    services.delete_supplier_permanently(sid)
                    affected += 1
            msg = f"Permanently deleted {affected} supplier(s) and linked transactions."

        elif entity == 'purchases':
            for pid in ids:
                if Purchase.query.get(pid):
                    services.delete_purchase_permanently(pid)
                    affected += 1
            msg = f"Permanently deleted {affected} purchase entry(s) and reversed stock."

        elif entity == 'stock':
            for st_id in ids:
                if StockItem.query.get(st_id):
                    services.delete_stock_item_permanently(st_id)
                    affected += 1
            msg = f"Permanently deleted {affected} stock item(s)."

        elif entity == 'expenses':
            for eid in ids:
                if Expense.query.get(eid):
                    services.delete_expense_permanently(eid)
                    affected += 1
            msg = f"Deleted {affected} expense entry(s) (saved in Deleted Logs)."

        elif entity == 'hr':
            for emp_id in ids:
                if Employee.query.get(emp_id):
                    services.delete_employee_permanently(emp_id)
                    affected += 1
            msg = f"Permanently deleted {affected} employee record(s)."

        elif entity == 'machine_counter':
            for mid in ids:
                if MachineCounterLog.query.get(mid):
                    services.delete_machine_log_permanently(mid)
                    affected += 1
            msg = f"Deleted {affected} machine counter log(s) (saved in Deleted Logs)."

        else:
            return jsonify({'success': False, 'message': f'Unknown entity: {entity}'}), 400

        services.log_audit("BULK_DELETE", entity, f"{affected} items", msg)
        db.session.commit()
        return jsonify({'success': True, 'affected': affected, 'message': msg})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


@extra_bp.route('/api/bulk/<entity>/edit', methods=['POST'])
def api_bulk_edit(entity):
    try:
        payload = request.get_json() or {}
        raw_ids = payload.get('ids', [])
        updates = payload.get('updates', {})
        ids = [int(i) for i in raw_ids if str(i).isdigit()]
        if not ids or not updates:
            return jsonify({'success': False, 'message': 'Select rows and specify at least one field to update.'}), 400

        affected = 0

        if entity == 'orders':
            for oid in ids:
                o = Order.query.get(oid)
                if not o or o.payment_status == 'CANCELLED':
                    continue
                if updates.get('job_status') in ('PENDING', 'IN_DESIGN', 'IN_PRINTING', 'READY', 'DELIVERED'):
                    o.job_status = updates['job_status']
                if updates.get('designer_id') and str(updates['designer_id']).isdigit():
                    o.designer_id = int(updates['designer_id'])
                if updates.get('due_date'):
                    o.due_date = datetime.strptime(updates['due_date'], '%Y-%m-%d')
                affected += 1

        elif entity == 'customers':
            for cid in ids:
                c = Customer.query.get(cid)
                if not c:
                    continue
                if updates.get('group_id') and str(updates['group_id']).isdigit():
                    c.group_id = int(updates['group_id'])
                if updates.get('custom_flex_rate'):
                    c.custom_flex_rate = float(round2(updates['custom_flex_rate']))
                if updates.get('state'):
                    c.state = updates['state'].strip()
                if updates.get('credit_limit'):
                    c.credit_limit = float(round2(updates['credit_limit']))
                affected += 1

        elif entity == 'credit_work':
            for wid in ids:
                cw = CreditWorkEntry.query.get(wid)
                if not cw or cw.status == 'BILLED':
                    continue
                if updates.get('category') in ('flex', 'digital', 'offset', 'other'):
                    cw.category = updates['category']
                if updates.get('rate'):
                    r = float(round2(updates['rate']))
                    cw.rate = r
                    if cw.total_sqft > 0:
                        cw.amount = float(round2(to_dec(cw.total_sqft) * to_dec(r)))
                    else:
                        cw.amount = float(round2(to_dec(cw.quantity) * to_dec(r)))
                affected += 1

        elif entity == 'quotations':
            for qid in ids:
                qt = Quotation.query.get(qid)
                if not qt or qt.status == 'CONVERTED':
                    continue
                if updates.get('valid_until'):
                    qt.valid_until = datetime.strptime(updates['valid_until'], '%Y-%m-%d').date()
                if updates.get('status') in ('OPEN', 'CANCELLED'):
                    qt.status = updates['status']
                affected += 1

        elif entity == 'stock':
            for sid in ids:
                st = StockItem.query.get(sid)
                if not st:
                    continue
                if updates.get('category'):
                    st.category = updates['category'].strip()
                if updates.get('min_stock'):
                    st.min_stock = float(round2(updates['min_stock']))
                if updates.get('roll_gap_inches'):
                    st.roll_gap_inches = float(round2(updates['roll_gap_inches']))
                affected += 1

        elif entity == 'expenses':
            if session.get('user_role', 'ADMIN') != 'ADMIN':
                return jsonify({'success': False, 'message': 'Admin role required.'}), 403
            for eid in ids:
                ex = Expense.query.get(eid)
                if not ex:
                    continue
                if updates.get('category'):
                    ex.category = updates['category'].strip()
                if updates.get('payment_mode'):
                    ex.payment_mode = updates['payment_mode'].strip()
                affected += 1

        elif entity == 'hr':
            if session.get('user_role', 'ADMIN') != 'ADMIN':
                return jsonify({'success': False, 'message': 'Admin role required.'}), 403
            for emp_id in ids:
                emp = Employee.query.get(emp_id)
                if not emp:
                    continue
                if updates.get('role'):
                    emp.role = updates['role'].strip()
                if updates.get('monthly_salary'):
                    emp.monthly_salary = float(round2(updates['monthly_salary']))
                if updates.get('is_active') in ('true', 'false'):
                    emp.is_active = (updates['is_active'] == 'true')
                affected += 1

        elif entity == 'suppliers':
            for sid in ids:
                s = Supplier.query.get(sid)
                if not s:
                    continue
                if updates.get('address'):
                    s.address = updates['address'].strip()
                affected += 1

        elif entity == 'machine_counter':
            for mid in ids:
                ml = MachineCounterLog.query.get(mid)
                if not ml:
                    continue
                if updates.get('machine_name'):
                    ml.machine_name = updates['machine_name'].strip()
                if updates.get('notes'):
                    ml.notes = updates['notes'].strip()
                affected += 1

        else:
            return jsonify({'success': False, 'message': f'Bulk edit not supported for {entity}.'}), 400

        services.log_audit("BULK_EDIT", entity, f"{affected} items", json.dumps(updates))
        db.session.commit()
        return jsonify({'success': True, 'affected': affected, 'message': f"Saved bulk changes to {affected} record(s)!"})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


# =========================================================
# 19. SOFTWARE AUTO-UPDATER ROUTES (CLEAN CLIENT UI)
# =========================================================
@extra_bp.route('/updates')
def updates_page():
    return render_template('updates.html', app_version=APP_VERSION, current_changes=CURRENT_VERSION_CHANGES)


@extra_bp.route('/api/updates/check')
def api_updates_check():
    return jsonify(updater.check_for_updates(DEFAULT_GITHUB_REPO))


@extra_bp.route('/api/updates/download', methods=['POST'])
def api_updates_download():
    data = request.get_json() or {}
    ok, msg = updater.start_download_update(
        data.get('download_url', ''),
        data.get('asset_name', ''),
        db_path=_get_db_path(),
        auto_launch=True
    )
    return jsonify({'success': ok, 'message': msg})


@extra_bp.route('/api/updates/progress')
def api_updates_progress():
    return jsonify(updater.get_download_progress())


@extra_bp.route('/api/updates/install', methods=['POST'])
def api_updates_install():
    ok, msg = updater.install_downloaded_update(_get_db_path())
    return jsonify({'success': ok, 'message': msg})


# =========================================================
# 20. CLEAR DUMMY DATA & FRESH CLEAN START
# =========================================================
@extra_bp.route('/settings/clear-demo-data', methods=['POST'])
@admin_required
def clear_demo_data():
    try:
        db_path = _get_db_path()
        if db_path and os.path.exists(db_path):
            backup_manager.create_sqlite_backup(db_path, label="pre_clear_demo")

        # Find sample demo customers
        demo_custs = Customer.query.filter(
            db.or_(
                Customer.name.ilike('%(Demo)%'),
                Customer.company_name.ilike('%(Demo)%'),
                Customer.email.ilike('%@example.com')
            )
        ).all()
        demo_ids = [c.id for c in demo_custs]
        removed_orders = 0

        if demo_ids:
            # Remove linked records for demo customers cleanly
            demo_orders = Order.query.filter(Order.customer_id.in_(demo_ids)).all()
            demo_order_ids = [o.id for o in demo_orders]
            removed_orders = len(demo_order_ids)

            if demo_order_ids:
                PaymentAllocation.query.filter(PaymentAllocation.order_id.in_(demo_order_ids)).delete(synchronize_session=False)
                StockTransaction.query.filter(StockTransaction.ref_id.in_(demo_order_ids)).delete(synchronize_session=False)
                CreditWorkEntry.query.filter(CreditWorkEntry.billed_order_id.in_(demo_order_ids)).delete(synchronize_session=False)
                Quotation.query.filter(Quotation.converted_order_id.in_(demo_order_ids)).update({Quotation.converted_order_id: None}, synchronize_session=False)

            PaymentAllocation.query.filter(PaymentAllocation.customer_id.in_(demo_ids)).delete(synchronize_session=False)
            CustomerPayment.query.filter(CustomerPayment.customer_id.in_(demo_ids)).delete(synchronize_session=False)
            CreditWorkEntry.query.filter(CreditWorkEntry.customer_id.in_(demo_ids)).delete(synchronize_session=False)
            for qt in Quotation.query.filter(Quotation.customer_id.in_(demo_ids)).all():
                db.session.delete(qt)
            for o in demo_orders:
                db.session.delete(o)
            for c in demo_custs:
                db.session.delete(c)

        # Mark demo data cleared so it never re-seeds on restart, and clear dummy contact placeholders
        profile = CompanyProfile.query.first()
        if profile:
            profile.demo_data_cleared = True
            if profile.phone == "+91 00000 00000":
                profile.phone = ""
            if profile.email == "contact@demoprinter.example":
                profile.email = ""
            if "Demo City" in (profile.address or ""):
                profile.address = ""
            if profile.gstin == "27XXXXX0000X1Z0":
                profile.gstin = ""
            if profile.upi_id == "demoprinter@upi":
                profile.upi_id = ""

        services.log_audit("CLEAR_DEMO_DATA", "System", "DemoCleanup", f"Removed {len(demo_ids)} demo customers and {removed_orders} demo orders")
        db.session.commit()
        flash(f"Dummy data cleared! Removed {len(demo_ids)} demo customer(s) & {removed_orders} demo order(s). A safety backup was saved automatically.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error clearing dummy data: {str(e)}", "danger")
    return redirect(request.referrer or url_for('settings'))


@extra_bp.route('/settings/reset-all-data', methods=['POST'])
@admin_required
def reset_all_data():
    try:
        db_path = _get_db_path()
        if db_path and os.path.exists(db_path):
            backup_manager.create_sqlite_backup(db_path, label="pre_factory_reset")

        # Delete all transactional & client/vendor/HR data while preserving Masters, Slabs, Templates & Users
        PaymentAllocation.query.delete()
        PaymentReceipt.query.delete()
        CustomerPayment.query.delete()
        CreditWorkEntry.query.delete()
        QuotationItem.query.delete()
        Quotation.query.delete()
        FlexOrderItem.query.delete()
        DigitalOrderItem.query.delete()
        OffsetOrderItem.query.delete()
        OtherOrderItem.query.delete()
        Order.query.delete()
        CustomerMediaRate.query.delete()
        Customer.query.delete()

        SupplierPayment.query.delete()
        Purchase.query.delete()
        Supplier.query.delete()
        StockTransaction.query.delete()
        RollMediaMapping.query.delete()
        StockItem.query.delete()
        Expense.query.delete()
        MachineCounterLog.query.delete()
        Attendance.query.delete()
        EmployeeAdvance.query.delete()
        SalaryPayout.query.delete()
        Employee.query.delete()

        profile = CompanyProfile.query.first()
        if profile:
            profile.demo_data_cleared = True

        services.log_audit("FACTORY_RESET", "System", "AllData", "Reset all transactional & client data for fresh start")
        db.session.commit()
        flash("Fresh Clean Start complete! All dummy & transactional records cleared (Masters, Rates, Templates & Users preserved). Safety backup saved.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Reset failed: {str(e)}", "danger")
    return redirect(url_for('dashboard'))


# =========================================================
# 16. PRODUCT PRICE LIST MENU & COSTING CALCULATOR
# =========================================================
@extra_bp.route('/price-list')
def price_list_page():
    cat_filter = request.args.get('category', 'ALL').strip()
    search = request.args.get('q', '').strip()

    q = ProductPriceItem.query.filter_by(is_active=True)
    if cat_filter and cat_filter != 'ALL':
        q = q.filter(ProductPriceItem.category == cat_filter)
    if search:
        q = q.filter(
            db.or_(
                ProductPriceItem.product_name.ilike(f"%{search}%"),
                ProductPriceItem.size_or_spec.ilike(f"%{search}%"),
                ProductPriceItem.notes.ilike(f"%{search}%")
            )
        )
    price_items = q.order_by(ProductPriceItem.category.asc(), ProductPriceItem.product_name.asc()).all()
    categories = [r[0] for r in db.session.query(ProductPriceItem.category).distinct().all() if r[0]]
    medias = MediaMaster.query.filter_by(is_active=True).order_by(MediaMaster.category.asc(), MediaMaster.name.asc()).all()
    offset_bulk = OffsetBulkRate.query.order_by(OffsetBulkRate.item_name.asc(), OffsetBulkRate.quantity.asc()).all()
    profile = CompanyProfile.query.first()
    stock_rolls = StockItem.query.filter_by(is_active=True).order_by(StockItem.name.asc()).all()
    return render_template(
        'price_list.html',
        price_items=price_items,
        categories=categories,
        cat_filter=cat_filter,
        search=search,
        medias=medias,
        offset_bulk=offset_bulk,
        profile=profile,
        stock_rolls=stock_rolls
    )


@extra_bp.route('/price-list/add', methods=['POST'])
@admin_required
def add_price_list_item():
    try:
        cat = request.form.get('category', 'Other').strip() or 'Other'
        name = request.form.get('product_name', '').strip()
        if not name:
            flash("Product Name is required.", "warning")
            return redirect(url_for('extra.price_list_page'))
        item = ProductPriceItem(
            category=cat,
            product_name=name,
            size_or_spec=request.form.get('size_or_spec', '').strip(),
            quantity_label=request.form.get('quantity_label', '1').strip() or '1',
            price=float(round2(request.form.get('price', 0) or 0)),
            notes=request.form.get('notes', '').strip(),
            is_active=True
        )
        db.session.add(item)
        services.log_audit("ADD_PRICE_ITEM", "ProductPriceItem", name, f"Rs.{item.price}")
        db.session.commit()
        flash(f"Added '{name}' (Rs.{item.price:,.2f}) to Product Price List.", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding product rate: {str(e)}", "danger")
    return redirect(url_for('extra.price_list_page'))


@extra_bp.route('/price-list/<int:item_id>/delete', methods=['POST'])
def delete_price_list_item(item_id):
    pname = services.delete_price_list_item_permanently(item_id)
    db.session.commit()
    flash(f"Removed '{pname}' from Price List (saved in Deleted Logs).", "success")
    return redirect(url_for('extra.price_list_page'))


# =========================================================
# 21. DIRECT INVOICE & QUOTATION PDF + WHATSAPP PDF HELPER
# =========================================================
def _copy_file_to_windows_clipboard(file_path: str) -> bool:
    """Places a file onto the Windows clipboard as CF_HDROP (<10ms via win32clipboard; falls back to PowerShell)."""
    if os.name != "nt" or not file_path or not os.path.exists(file_path):
        return False
    # Method 1: Instant native Win32 CF_HDROP (works in both WhatsApp Web & WhatsApp Desktop via Ctrl+V)
    try:
        import win32clipboard
        abs_path = os.path.abspath(file_path)
        drop_data = struct.pack("IiiII", 20, 0, 0, 0, 1) + (abs_path + "\0\0").encode("utf-16le")
        for _ in range(3):
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, drop_data)
                finally:
                    win32clipboard.CloseClipboard()
                return True
            except Exception:
                time.sleep(0.05)
    except Exception:
        pass

    # Method 2: PowerShell Set-Clipboard fallback (generous timeout for cold start)
    try:
        ps_path = os.path.abspath(file_path).replace("'", "''")
        res = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", f"Set-Clipboard -Path '{ps_path}'"],
            capture_output=True, text=True, timeout=12,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        return res.returncode == 0
    except Exception:
        return False


def _save_pdf_and_copy_to_clipboard(filename: str, pdf_bytes: bytes) -> tuple[str, bool]:
    """Saves PDF into Downloads/vrishali_PDFs and places file onto Windows clipboard for instant Ctrl+V in WhatsApp."""
    downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads", "vrishali_PDFs")
    os.makedirs(downloads_dir, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)
    out_path = os.path.join(downloads_dir, safe_name)
    with open(out_path, "wb") as f:
        f.write(pdf_bytes)
    copied = _copy_file_to_windows_clipboard(out_path)
    return out_path, copied


@extra_bp.route('/api/whatsapp/recopy-pdf', methods=['POST'])
def whatsapp_recopy_pdf():
    data = request.get_json(silent=True) or {}
    fname = os.path.basename((data.get('filename') or '').strip())
    if not fname:
        return jsonify({"success": False, "message": "Missing filename"}), 400
    target = os.path.join(os.path.expanduser("~"), "Downloads", "vrishali_PDFs", fname)
    if not os.path.exists(target):
        return jsonify({"success": False, "message": "PDF file not found"}), 404
    copied = _copy_file_to_windows_clipboard(target)
    return jsonify({"success": copied, "path": target})


@extra_bp.route('/api/whatsapp/reveal-pdf', methods=['POST'])
def whatsapp_reveal_pdf():
    data = request.get_json(silent=True) or {}
    fname = os.path.basename((data.get('filename') or '').strip())
    folder = os.path.join(os.path.expanduser("~"), "Downloads", "vrishali_PDFs")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, fname) if fname else folder
    if os.name == "nt":
        try:
            if os.path.isfile(target):
                subprocess.Popen(["explorer", "/select,", os.path.abspath(target)])
            else:
                subprocess.Popen(["explorer", os.path.abspath(folder)])
            return jsonify({"success": True, "path": target})
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 500
    return jsonify({"success": False, "message": "Desktop Explorer only on Windows"}), 400


def _detect_whatsapp_environment() -> dict:
    """Detects whether WhatsApp Desktop App is installed/open and whether WhatsApp Web is already open in a browser."""
    res = {
        "app_installed": False,
        "app_open": False,
        "app_hwnd": 0,
        "app_title": "",
        "web_open": False,
        "web_hwnd": 0,
        "web_title": "",
        "web_browser": "",
        "preferred_target": "web",
    }
    if os.name != "nt":
        return res
    try:
        import ctypes
        from ctypes import wintypes
        import glob
        import winreg

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        browsers = {
            "chrome.exe": "Chrome",
            "msedge.exe": "Edge",
            "brave.exe": "Brave",
            "firefox.exe": "Firefox",
            "opera.exe": "Opera",
        }

        def _proc_name(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if not pid.value:
                return ""
            h = kernel32.OpenProcess(0x1000, False, pid.value)
            if not h:
                return ""
            try:
                buf = ctypes.create_unicode_buffer(512)
                sz = wintypes.DWORD(512)
                if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                    return os.path.basename(buf.value).lower()
            finally:
                kernel32.CloseHandle(h)
            return ""

        def _enum_cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            tl = title.lower()
            if "whatsapp" not in tl:
                return True
            proc = _proc_name(hwnd)
            if proc in browsers:
                if not res["web_open"]:
                    res["web_open"] = True
                    res["web_hwnd"] = int(hwnd)
                    res["web_title"] = title
                    res["web_browser"] = browsers[proc]
            elif proc in ("whatsapp.exe", "whatsapp.root.exe", "applicationframehost.exe") or tl == "whatsapp":
                if not res["app_open"]:
                    res["app_open"] = True
                    res["app_hwnd"] = int(hwnd)
                    res["app_title"] = title
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)

        app_installed = res["app_open"]
        if not app_installed:
            for root, sub in (
                (winreg.HKEY_CLASSES_ROOT, r"whatsapp\shell\open\command"),
                (winreg.HKEY_CURRENT_USER, r"Software\Classes\whatsapp\shell\open\command"),
            ):
                try:
                    with winreg.OpenKey(root, sub):
                        app_installed = True
                        break
                except OSError:
                    pass
        if not app_installed:
            pkg_hits = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Packages\5319275A.WhatsAppDesktop_*"))
            exe_hit = os.path.exists(os.path.expandvars(r"%LOCALAPPDATA%\WhatsApp\WhatsApp.exe"))
            app_installed = bool(pkg_hits or exe_hit)

        res["app_installed"] = app_installed
        if res["app_open"] or res["app_installed"]:
            res["preferred_target"] = "app"
        elif res["web_open"]:
            res["preferred_target"] = "web_focus"
        else:
            res["preferred_target"] = "web"
    except Exception:
        pass
    return res


def _focus_win32_window(hwnd: int) -> bool:
    """Restores and brings an already-open WhatsApp or Browser window to the foreground cleanly."""
    if os.name != "nt" or not hwnd:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        if not user32.IsWindow(hwnd):
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(cur_tid, fg_tid, False)
        return True
    except Exception:
        return False


@extra_bp.route('/api/whatsapp/env', methods=['GET'])
def whatsapp_env():
    import wa_bridge
    env = _detect_whatsapp_environment()
    env.update(wa_bridge.get_bridge_status())
    return jsonify({"success": True, **env})


@extra_bp.route('/api/whatsapp/bridge-connect', methods=['POST'])
def whatsapp_bridge_connect():
    import wa_bridge
    return jsonify(wa_bridge.connect_whatsapp_web_bridge())


@extra_bp.route('/api/whatsapp/bridge-status', methods=['GET'])
def whatsapp_bridge_status():
    import wa_bridge
    return jsonify(wa_bridge.check_whatsapp_web_login())


@extra_bp.route('/api/whatsapp/bridge-disconnect', methods=['POST'])
def whatsapp_bridge_disconnect():
    import wa_bridge
    return jsonify(wa_bridge.disconnect_whatsapp_web_bridge())


@extra_bp.route('/api/whatsapp/auto-attach', methods=['POST'])
def whatsapp_auto_attach():
    try:
        import wa_bridge
        data = request.get_json(silent=True) or {}
        fname = os.path.basename((data.get('filename') or '').strip())
        phone = (data.get('phone') or '').strip()
        caption = (data.get('wa_text') or data.get('caption') or '').strip()
        if not fname:
            return jsonify({"success": False, "message": "Missing PDF filename."}), 400
        pdf_path = os.path.join(os.path.expanduser("~"), "Downloads", "vrishali_PDFs", fname)
        if not os.path.isfile(pdf_path):
            return jsonify({"success": False, "message": "Saved PDF file not found."}), 404
        _copy_file_to_windows_clipboard(pdf_path)
        res = wa_bridge.attach_pdf_in_whatsapp_web(phone=phone, pdf_path=pdf_path, caption=caption)
        return jsonify(res)
    except Exception as e:
        return jsonify({"success": False, "fallback": True, "message": f"WhatsApp bridge error: {str(e)}"}), 500


def _send_ctrl_v_sendinput():
    """Sends Ctrl+V cleanly via 64-bit safe Win32 SendInput."""
    import ctypes
    from ctypes import wintypes

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
            ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
            ('time', wintypes.DWORD), ('dwExtraInfo', ctypes.c_size_t),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD), ('wParamH', wintypes.WORD)]

    class _INPUTunion(ctypes.Union):
        _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [('type', wintypes.DWORD), ('union', _INPUTunion)]

    VK_CONTROL = 0x11
    VK_V = 0x56
    KEYEVENTF_KEYUP = 0x0002
    INPUT_KEYBOARD = 1

    seq = (INPUT * 4)(
        INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(wVk=VK_CONTROL, dwFlags=0))),
        INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(wVk=VK_V, dwFlags=0))),
        INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(wVk=VK_V, dwFlags=KEYEVENTF_KEYUP))),
        INPUT(type=INPUT_KEYBOARD, union=_INPUTunion(ki=KEYBDINPUT(wVk=VK_CONTROL, dwFlags=KEYEVENTF_KEYUP))),
    )
    ctypes.windll.user32.SendInput(4, seq, ctypes.sizeof(INPUT))


def _schedule_whatsapp_autopaste(pdf_path: str, was_open: bool = True, target_hwnd: int = 0):
    """Fallback: focuses WhatsApp window (including UWP ancestor) and sends Ctrl+V via SendInput."""
    if os.name != "nt" or not pdf_path or not os.path.isfile(pdf_path):
        return
    import threading

    def _worker():
        try:
            import ctypes
            user32 = ctypes.windll.user32

            def _fg_title():
                fg = user32.GetForegroundWindow()
                if not fg:
                    return ""
                root_fg = user32.GetAncestor(fg, 2) or fg  # GA_ROOT = 2 for UWP child windows
                for h in (fg, root_fg):
                    n = user32.GetWindowTextLengthW(h)
                    if n > 0:
                        buf = ctypes.create_unicode_buffer(n + 1)
                        user32.GetWindowTextW(h, buf, n + 1)
                        if buf.value.strip():
                            return buf.value.lower()
                return ""

            hwnd = target_hwnd
            if not was_open or not hwnd:
                deadline = time.time() + 4.0
                while time.time() < deadline:
                    env_now = _detect_whatsapp_environment()
                    hwnd = env_now.get("app_hwnd") or env_now.get("web_hwnd") or hwnd
                    if hwnd:
                        break
                    time.sleep(0.25)
                time.sleep(0.8)
            else:
                time.sleep(0.4)

            if hwnd:
                _focus_win32_window(hwnd)
                time.sleep(0.25)

            title = _fg_title()
            if "whatsapp" not in title:
                env_now = _detect_whatsapp_environment()
                retry_hwnd = env_now.get("app_hwnd") or env_now.get("web_hwnd") or hwnd
                if retry_hwnd:
                    _focus_win32_window(retry_hwnd)
                    time.sleep(0.3)
                    title = _fg_title()
            if "whatsapp" not in title:
                return

            _copy_file_to_windows_clipboard(pdf_path)
            time.sleep(0.1)
            _send_ctrl_v_sendinput()
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


@extra_bp.route('/api/whatsapp/launch', methods=['POST'])
def whatsapp_launch():
    data = request.get_json(silent=True) or {}
    target = (data.get('target') or '').strip()
    fname = os.path.basename((data.get('filename') or '').strip())
    wa_app_url = (data.get('wa_app_url') or '').strip()
    auto_paste = bool(data.get('auto_paste', True))

    copied = False
    pdf_path = ""
    if fname:
        candidate = os.path.join(os.path.expanduser("~"), "Downloads", "vrishali_PDFs", fname)
        if os.path.isfile(candidate):
            pdf_path = candidate
            copied = _copy_file_to_windows_clipboard(pdf_path)

    env = _detect_whatsapp_environment()
    was_open = bool(env.get("app_open"))
    if not target:
        target = env["preferred_target"]

    if target == "app":
        if os.name != "nt":
            return jsonify({"success": False, "not_installed": True, "message": "Native WhatsApp App launch only on Windows", "env": env})
        launched = False
        if wa_app_url.startswith("whatsapp://"):
            try:
                os.startfile(wa_app_url)
                launched = True
            except OSError:
                launched = False
        if not launched:
            if env["app_hwnd"]:
                _focus_win32_window(env["app_hwnd"])
                launched = True
            else:
                return jsonify({
                    "success": False,
                    "not_installed": True,
                    "clipboard_copied": copied,
                    "message": "WhatsApp Desktop App not found on this PC.",
                    "env": env,
                })

        pdf_attached = False
        uia_code = ""
        if auto_paste and pdf_path:
            import wa_desktop_attach
            uia_res = wa_desktop_attach.attach_pdf_via_windows_uia(pdf_path, was_open=was_open, timeout_s=15.0)
            pdf_attached = bool(uia_res.get("success"))
            uia_code = uia_res.get("code", "")
            if not pdf_attached:
                env2_tmp = _detect_whatsapp_environment()
                _schedule_whatsapp_autopaste(pdf_path, was_open=True, target_hwnd=env2_tmp.get("app_hwnd") or 0)

        env2 = _detect_whatsapp_environment()
        if env2["app_hwnd"]:
            _focus_win32_window(env2["app_hwnd"])
        return jsonify({
            "success": True,
            "launched": "app",
            "pdf_attached": pdf_attached,
            "uia_code": uia_code,
            "auto_paste": auto_paste,
            "clipboard_copied": copied,
            "env": env2,
        })

    if target == "web_focus":
        focused = _focus_win32_window(env["web_hwnd"]) if env["web_hwnd"] else False
        return jsonify({"success": focused, "launched": "web_focus", "focused": focused, "clipboard_copied": copied, "env": env})

    return jsonify({"success": True, "launched": "web_chat", "clipboard_copied": copied, "env": env})


@extra_bp.route('/orders/<int:order_id>/pdf')
def download_order_pdf(order_id):
    order = Order.query.get_or_404(order_id)
    company = CompanyProfile.query.first()
    book = services.get_book_profile(order.company_id or 'CASH')
    net_only = (request.args.get("net_only") == "1")
    pdf_bytes = export_utils.build_order_invoice_pdf_bytes(order, company, book, net_only=net_only)
    filename = f"Invoice_{order.job_number}.pdf".replace("/", "-")
    disp = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"{disp}; filename={filename}"}
    )


@extra_bp.route('/quotations/<int:quote_id>/pdf')
def download_quotation_pdf(quote_id):
    qt = Quotation.query.get_or_404(quote_id)
    company = CompanyProfile.query.first()
    pdf_bytes = export_utils.build_quotation_pdf_bytes(qt, company)
    filename = f"Quotation_{qt.quote_number}.pdf".replace("/", "-")
    disp = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"{disp}; filename={filename}"}
    )


@extra_bp.route('/payments/<int:payment_id>/pdf')
def download_payment_pdf(payment_id):
    cp = CustomerPayment.query.get_or_404(payment_id)
    company = CompanyProfile.query.first()
    summary = services.get_customer_ledger_summary(cp.customer_id)
    pdf_bytes = export_utils.build_payment_receipt_pdf_bytes(cp, company=company, summary=summary)
    filename = f"Receipt_{cp.receipt_no}.pdf".replace("/", "-")
    disp = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"{disp}; filename={filename}"}
    )


@extra_bp.route('/customers/<int:cust_id>/ledger/pdf')
def download_customer_ledger_pdf(cust_id):
    co = (request.args.get('book') or request.args.get('company_id') or services.get_active_company_id() or 'CASH').strip().upper()
    if co not in ('CASH', 'GST', 'ALL'):
        co = services.get_active_company_id()
    summary = services.get_customer_ledger_summary(cust_id, company_id=co)
    if not summary:
        abort(404)
    company = CompanyProfile.query.first()
    pdf_bytes = export_utils.build_customer_ledger_pdf_bytes(summary, company=company)
    cust_name = "".join(c if c.isalnum() or c in "_-" else "_" for c in (summary["customer"].name or "Customer"))[:30]
    filename = f"Ledger_{cust_name}_{cust_id}.pdf"
    disp = "attachment" if request.args.get("download") == "1" else "inline"
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"{disp}; filename={filename}"}
    )


@extra_bp.route('/api/whatsapp/prepare-pdf/<kind>/<int:obj_id>', methods=['POST'])
def prepare_whatsapp_pdf(kind, obj_id):
    try:
        company = CompanyProfile.query.first()
        buyer_name = "Customer"
        if kind == 'order':
            order = Order.query.get_or_404(obj_id)
            book = services.get_book_profile(order.company_id or 'CASH')
            net_only = (request.args.get("net_only") == "1")
            pdf_bytes = export_utils.build_order_invoice_pdf_bytes(order, company, book, net_only=net_only)
            filename = f"Invoice_{order.job_number}.pdf".replace("/", "-")
            pdf_url = url_for('extra.download_order_pdf', order_id=order.id, download=1, net_only=1 if net_only else None)
            buyer = services.get_order_customer_display(order, for_ca=False)
            buyer_name = buyer["name"] or "Customer"
            wa_info = services.render_whatsapp_urls("INVOICE", buyer["phone"], {
                "company_id": order.company_id,
                "customer": buyer_name,
                "invoice_no": order.job_number,
                "date": order.order_date.strftime('%d-%b-%Y') if order.order_date else '',
                "total": f"{order.grand_total:,.2f}",
                "amount": f"{order.advance_paid:,.2f}",
                "due": f"{order.balance_amount:,.2f}",
                "mode": order.payment_mode
            })
        elif kind == 'quotation':
            qt = Quotation.query.get_or_404(obj_id)
            pdf_bytes = export_utils.build_quotation_pdf_bytes(qt, company)
            filename = f"Quotation_{qt.quote_number}.pdf".replace("/", "-")
            pdf_url = url_for('extra.download_quotation_pdf', quote_id=qt.id, download=1)
            buyer_name = qt.customer.name if qt.customer else "Customer"
            wa_info = services.render_whatsapp_urls("INVOICE", qt.customer.phone if qt.customer else "", {
                "customer": buyer_name,
                "invoice_no": qt.quote_number,
                "date": qt.quote_date.strftime('%d-%b-%Y') if qt.quote_date else '',
                "total": f"{qt.grand_total:,.2f}",
                "amount": "0.00",
                "due": f"{qt.grand_total:,.2f}",
                "mode": "Estimate"
            })
        elif kind == 'payment':
            cp = CustomerPayment.query.get_or_404(obj_id)
            summary = services.get_customer_ledger_summary(cp.customer_id)
            pdf_bytes = export_utils.build_payment_receipt_pdf_bytes(cp, company=company, summary=summary)
            filename = f"Receipt_{cp.receipt_no}.pdf".replace("/", "-")
            pdf_url = url_for('extra.download_payment_pdf', payment_id=cp.id, download=1)
            tpl_key = "ADVANCE_DEPOSIT" if cp.payment_type == "DEPOSIT" else "PAYMENT_RECEIPT"
            buyer_name = cp.customer.name if cp.customer else "Customer"
            wa_info = services.render_whatsapp_urls(tpl_key, cp.customer.phone if cp.customer else "", {
                "company_id": cp.company_id,
                "customer": buyer_name,
                "receipt_no": cp.receipt_no,
                "date": cp.payment_date.strftime('%d-%b-%Y') if cp.payment_date else '',
                "amount": f"{cp.amount:,.2f}",
                "mode": cp.payment_mode,
                "due": f"{summary.get('total_pending', 0):,.2f}"
            })
        elif kind == 'ledger':
            req_book = (request.args.get('book') or request.args.get('company_id') or services.get_active_company_id() or 'CASH').strip().upper()
            if req_book not in ('CASH', 'GST', 'ALL'):
                req_book = services.get_active_company_id()
            summary = services.get_customer_ledger_summary(obj_id, company_id=req_book)
            if not summary:
                return jsonify({"success": False, "message": "Customer not found"}), 404
            cust = summary["customer"]
            pdf_bytes = export_utils.build_customer_ledger_pdf_bytes(summary, company=company)
            cust_tag = "".join(c if c.isalnum() or c in "_-" else "_" for c in (cust.name or "Customer"))[:30]
            filename = f"Ledger_{cust_tag}_{cust.id}.pdf"
            pdf_url = url_for('extra.download_customer_ledger_pdf', cust_id=cust.id, download=1)
            buyer_name = cust.name or "Customer"
            wa_info = services.render_whatsapp_urls("PAYMENT_REMINDER", cust.phone or "", {
                "customer": buyer_name,
                "due": f"{summary.get('total_pending', 0):,.2f}",
                "amount": f"{summary.get('advance_balance', 0):,.2f}",
            })
        else:
            return jsonify({"success": False, "message": "Invalid type"}), 400

        import wa_bridge
        saved_path, clipboard_copied = _save_pdf_and_copy_to_clipboard(filename, pdf_bytes)
        env = _detect_whatsapp_environment()
        env.update(wa_bridge.get_bridge_status())
        return jsonify({
            "success": True,
            "filename": filename,
            "saved_path": saved_path,
            "clipboard_copied": clipboard_copied,
            "pdf_url": pdf_url,
            "customer_name": buyer_name,
            "phone": wa_info["phone"],
            "wa_url": wa_info["wa_url"],
            "wa_web_url": wa_info["wa_web_url"],
            "wa_app_url": wa_info["wa_app_url"],
            "wa_text": wa_info["text"],
            "env": env,
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


@extra_bp.route('/api/whatsapp/birthday/<int:cust_id>', methods=['POST'])
def api_whatsapp_birthday(cust_id):
    try:
        cust = Customer.query.get_or_404(cust_id)
        co = services.get_active_company_id()
        wa_info = services.render_whatsapp_urls("BIRTHDAY_WISH", cust.phone or "", {"customer": cust.name, "company_id": co})
        env = _detect_whatsapp_environment()
        launched = False
        if not current_app.config.get("TESTING") and env.get("app_installed") and wa_info["wa_app_url"].startswith("whatsapp://"):
            try:
                os.startfile(wa_info["wa_app_url"])
                launched = True
            except OSError:
                launched = False
        return jsonify({
            "success": True,
            "launched": "app" if launched else "web",
            "customer_name": cust.name,
            "phone": wa_info["phone"],
            "wa_url": wa_info["wa_url"],
            "wa_web_url": wa_info["wa_web_url"],
            "wa_app_url": wa_info["wa_app_url"],
            "wa_text": wa_info["text"],
        })
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


# =========================================================
# 22. DELETED LOGS & 1-CLICK RESTORE (RECYCLE BIN)
# =========================================================
@extra_bp.route('/deleted-logs')
def deleted_logs_page():
    entity_filter = (request.args.get('entity_type') or 'ALL').strip()
    status_filter = (request.args.get('status') or 'PENDING').strip().upper()
    q = (request.args.get('q') or '').strip()

    query = DeletedRecord.query
    if entity_filter and entity_filter != 'ALL':
        query = query.filter(DeletedRecord.entity_type == entity_filter)
    if status_filter == 'PENDING':
        query = query.filter(DeletedRecord.restored_at.is_(None))
    elif status_filter == 'RESTORED':
        query = query.filter(DeletedRecord.restored_at.isnot(None))
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(
            DeletedRecord.title.ilike(like),
            DeletedRecord.summary_info.ilike(like),
            DeletedRecord.entity_type.ilike(like),
            DeletedRecord.deleted_by.ilike(like),
        ))

    logs = query.order_by(DeletedRecord.deleted_at.desc(), DeletedRecord.id.desc()).limit(300).all()
    total_count = DeletedRecord.query.count()
    pending_count = DeletedRecord.query.filter(DeletedRecord.restored_at.is_(None)).count()
    restored_count = total_count - pending_count
    entity_types = [r[0] for r in db.session.query(DeletedRecord.entity_type).distinct().order_by(DeletedRecord.entity_type.asc()).all()]

    return render_template(
        'deleted_logs/list.html',
        logs=logs,
        entity_filter=entity_filter,
        status_filter=status_filter,
        q=q,
        total_count=total_count,
        pending_count=pending_count,
        restored_count=restored_count,
        entity_types=entity_types,
    )


@extra_bp.route('/deleted-logs/<int:rec_id>/restore', methods=['POST'])
def restore_deleted_log(rec_id):
    try:
        rec = services.restore_deleted_record(rec_id)
        db.session.commit()
        flash(f"Restored '{rec.title}' ({rec.entity_type}) successfully!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Restore failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.deleted_logs_page'))


@extra_bp.route('/deleted-logs/<int:rec_id>/purge', methods=['POST'])
def purge_deleted_log(rec_id):
    try:
        title = services.purge_deleted_record(rec_id)
        db.session.commit()
        flash(f"Removed '{title}' permanently from Deleted Logs.", "info")
    except Exception as e:
        db.session.rollback()
        flash(f"Purge failed: {str(e)}", "danger")
    return redirect(request.referrer or url_for('extra.deleted_logs_page'))


@extra_bp.route('/deleted-logs/clear-restored', methods=['POST'])
def clear_restored_logs():
    cnt = DeletedRecord.query.filter(DeletedRecord.restored_at.isnot(None)).delete(synchronize_session=False)
    db.session.commit()
    flash(f"Cleared {cnt} already-restored log entry(s).", "info")
    return redirect(url_for('extra.deleted_logs_page'))



