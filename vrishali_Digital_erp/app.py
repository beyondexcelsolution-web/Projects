import os
import sys
import shutil
import json
from datetime import datetime, date, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_from_directory, send_file
from models import (
    db, User, CustomerGroup, Customer, CustomerMediaRate, Designer, MediaMaster,
    DigitalSlabRate, OffsetBulkRate, Order, FlexOrderItem,
    DigitalOrderItem, OffsetOrderItem, OtherOrderItem,
    PaymentReceipt, CustomerPayment, CreditWorkEntry,
    StockItem, StockTransaction, RollMediaMapping, Supplier, Expense, MachineCounterLog, CompanyProfile, Quotation, ProductPriceItem, DeletedRecord
)
from database import init_db
from calculations import to_dec, round2, calc_sqft, calc_flex_item, calc_order_totals, calc_roll_consumption_breakdown
import services
import trial_manager
from version import APP_NAME, APP_DISPLAY_NAME, APP_VERSION, DEFAULT_GITHUB_REPO
from routes_extra import extra_bp, admin_required, _generate_order_number, ALL_PERMISSION_MODULES


def get_resource_path(relative_path):
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


app = Flask(
    __name__,
    template_folder=get_resource_path('templates'),
    static_folder=get_resource_path('static')
)
app.config['SECRET_KEY'] = 'printer-flex-secret-key-2026-secure'

# SQLite Database Location in LocalAppData (or override via env for automated tests)
env_db = os.environ.get('PRINTER_FLEX_DB_PATH')
if env_db:
    db_file = env_db
else:
    data_dir = trial_manager.get_data_dir()
    db_file = os.path.join(data_dir, 'vrishali_digital_erp.db')
    if not os.path.exists(db_file):
        base_dir = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        bundled_db = os.path.join(base_dir, 'instance', 'printer_flex.db')
        if not os.path.exists(bundled_db):
            bundled_db = os.path.join(base_dir, 'printer_flex.db')
        if os.path.exists(bundled_db):
            try:
                shutil.copy2(bundled_db, db_file)
            except Exception as e:
                print("Could not copy bundled db:", e)

clean_db_path = db_file.replace('\\', '/')
app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{clean_db_path}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

init_db(app)
app.register_blueprint(extra_bp)


@app.after_request
def add_no_cache_headers(response):
    """Prevent WebView2/browser BFCache from restoring previously filled forms on Back navigation."""
    if request.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'no-cache, must-revalidate, max-age=0'
    else:
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response


# ----------------- GLOBAL CONTEXT & MIDDLEWARE -----------------
@app.context_processor
def inject_globals():
    active_company = services.get_active_company_id()
    book_profile = services.get_book_profile(active_company)
    try:
        all_active_stocks = StockItem.query.filter_by(is_active=True).order_by(StockItem.id.desc()).all()
        quick_stocks = [s for s in all_active_stocks if s.company_id == active_company] or all_active_stocks
        low_stock_count = sum(1 for s in all_active_stocks if services.get_stock_item_metrics(s).get('is_low'))
    except Exception:
        quick_stocks = []
        low_stock_count = 0
    role = session.get('user_role', 'ADMIN')
    perms = session.get('user_permissions') or (['ALL'] if role == 'ADMIN' else ALL_PERMISSION_MODULES)

    def has_perm(mod_key):
        if role == 'ADMIN' or 'ALL' in perms:
            return True
        return mod_key in perms

    try:
        mtimes = [
            int(os.path.getmtime(os.path.join(app.root_path, 'static', 'js', f)))
            for f in ('order_calculator.js', 'purchase_entry.js', 'wa_share.js', 'table_tools.js')
            if os.path.exists(os.path.join(app.root_path, 'static', 'js', f))
        ]
        asset_v = f"{APP_VERSION}.{max(mtimes) if mtimes else 0}"
    except Exception:
        asset_v = APP_VERSION

    import wa_bridge
    try:
        wa_bridge_status = wa_bridge.get_bridge_status()
    except Exception:
        wa_bridge_status = {"session_saved": False, "bridge_open": False}

    try:
        bday_summary = services.get_customer_birthday_alerts(days_ahead=7)
        birthday_today_count = bday_summary.get("today_count", 0)
        birthday_alert_count = bday_summary.get("total_count", 0)
    except Exception:
        birthday_today_count = 0
        birthday_alert_count = 0

    try:
        deleted_pending_count = DeletedRecord.query.filter(DeletedRecord.restored_at.is_(None)).count()
    except Exception:
        deleted_pending_count = 0

    return dict(
        trial=trial_manager.get_trial_status(),
        app_name=APP_DISPLAY_NAME,
        app_version=APP_VERSION,
        asset_v=asset_v,
        active_company=active_company,
        book_profile=book_profile,
        workspace_mode=session.get('workspace_mode', 'admin'),
        has_perm=has_perm,
        all_permission_modules=ALL_PERMISSION_MODULES,
        current_user={
            'id': session.get('user_id'),
            'username': session.get('username', 'admin'),
            'full_name': session.get('full_name', 'Owner Admin'),
            'role': role,
            'permissions': perms
        },
        quick_stocks=quick_stocks,
        low_stock_count=low_stock_count,
        birthday_today_count=birthday_today_count,
        birthday_alert_count=birthday_alert_count,
        deleted_pending_count=deleted_pending_count,
        walkin_ca_name=services.get_walkin_ca_name(),
        order_buyer=services.get_order_customer_display,
        wa_bridge_status=wa_bridge_status
    )


@app.before_request
def enforce_trial_and_auth():
    if request.path.startswith('/static') or request.path in ['/activate-license', '/trial-expired', '/health']:
        return None

    # 1. Enforce 15-Day Demo Trial
    status = trial_manager.get_trial_status()
    if not status.get('is_valid', True):
        return render_template('trial_expired.html', status=status)

    # 2. Auth check (Auto-sign-in as Owner Admin unless require_login is enabled in Settings)
    if request.path in ['/login', '/logout']:
        return None

    if not session.get('user_id'):
        profile = CompanyProfile.query.first()
        require_login = bool(profile.require_login) if profile else False
        if require_login:
            return redirect(url_for('extra.login'))
        else:
            admin = User.query.filter_by(role='ADMIN', is_active=True).first()
            if admin:
                session['user_id'] = admin.id
                session['username'] = admin.username
                session['full_name'] = admin.full_name
                session['user_role'] = admin.role
                session['user_permissions'] = ['ALL']


@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.static_folder, 'img'), 'favicon.ico', mimetype='image/vnd.microsoft.icon')


@app.route('/health')
def health():
    return jsonify({
        "app": APP_DISPLAY_NAME,
        "version": APP_VERSION,
        "status": "ok",
        "trial": trial_manager.get_trial_status()
    })


@app.route('/activate-license', methods=['POST'])
def activate_license():
    key = request.form.get('license_key', '').strip()
    success, msg = trial_manager.activate_license_key(key)
    if success:
        flash(msg, 'success')
        return redirect(url_for('dashboard'))
    else:
        flash(msg, 'danger')
        return render_template('trial_expired.html', status=trial_manager.get_trial_status())


def generate_job_number():
    return _generate_order_number()


# ----------------- ROOT & ADMIN DASHBOARD -----------------
@app.route('/')
def index():
    mode = session.get('workspace_mode')
    if not mode:
        return redirect(url_for('extra.workspace_chooser'))
    if mode == 'billing':
        return redirect(url_for('extra.billing_home'))
    return redirect(url_for('dashboard'))


@app.route('/dashboard')
def dashboard():
    session['workspace_mode'] = 'admin'
    today = date.today()
    month_start = today.replace(day=1)
    co = services.get_active_company_id()

    active_orders = Order.query.filter(Order.payment_status != 'CANCELLED', Order.company_id == co).all()
    today_orders = [o for o in active_orders if o.order_date and o.order_date.date() == today]
    month_orders = [o for o in active_orders if o.order_date and o.order_date.date() >= month_start]

    today_sales = sum(o.grand_total for o in today_orders)
    today_count = len(today_orders)
    month_sales = sum(o.grand_total for o in month_orders)

    today_walkin_orders = [o for o in today_orders if getattr(o, 'is_walkin', False) or o.source_type == 'WALKIN']
    month_walkin_orders = [o for o in month_orders if getattr(o, 'is_walkin', False) or o.source_type == 'WALKIN']
    today_walkin_sales = round(sum(float(o.grand_total or 0) for o in today_walkin_orders), 2)
    today_walkin_count = len(today_walkin_orders)
    month_walkin_sales = round(sum(float(o.grand_total or 0) for o in month_walkin_orders), 2)
    month_walkin_count = len(month_walkin_orders)

    def _order_design_income(o) -> float:
        item_d = (
            sum(float(getattr(fi, 'design_charges', 0) or 0) for fi in (o.flex_items or []))
            + sum(float(getattr(di, 'design_charges', 0) or 0) for di in (o.digital_items or []))
            + sum(float(getattr(oi, 'design_charges', 0) or 0) for oi in (o.offset_items or []))
            + sum(float(getattr(ot, 'design_charges', 0) or 0) for ot in (o.other_items or []))
        )
        return round(float(o.bill_design_charges or 0) + item_d, 2)

    today_design_income = round(sum(_order_design_income(o) for o in today_orders), 2)
    month_design_income = round(sum(_order_design_income(o) for o in month_orders), 2)
    total_design_income = round(sum(_order_design_income(o) for o in active_orders), 2)

    total_orders = len(active_orders)
    unpaid_orders = sum(1 for o in active_orders if o.payment_status in ('UNPAID', 'PARTIALLY_PAID'))
    total_revenue = sum(o.grand_total for o in active_orders)
    total_received = sum(o.advance_paid for o in active_orders)

    # Pending Receivables & Advance Held + Top Pending Customers for Active Book
    customers = Customer.query.all()
    total_outstanding = 0.0
    total_advance_held = 0.0
    pending_custs = []
    for c in customers:
        s = services.get_customer_ledger_summary(c.id, company_id=co)
        total_outstanding += s['total_pending']
        total_advance_held += s['advance_balance']
        if s['total_pending'] > 0:
            pending_custs.append(s)
    pending_custs.sort(key=lambda x: x['total_pending'], reverse=True)
    top_pending = pending_custs[:6]

    # Supplier Payable & Month / Today Expenses for Active Book (strict date match)
    suppliers = Supplier.query.all()
    supplier_payable = sum(services.get_supplier_ledger(s.id, company_id=co)['payable_balance'] for s in suppliers)
    today_iso = today.strftime('%Y-%m-%d')
    month_start_iso = month_start.strftime('%Y-%m-%d')
    book_expenses = Expense.query.filter(Expense.company_id == co).all()
    today_exp_rows = [e for e in book_expenses if e.expense_date and e.expense_date.strftime('%Y-%m-%d') == today_iso]
    month_exp_rows = [
        e for e in book_expenses
        if e.expense_date and month_start_iso <= e.expense_date.strftime('%Y-%m-%d') <= today_iso
    ]
    today_expense = round(sum(float(e.amount or 0) for e in today_exp_rows), 2)
    today_expense_count = len(today_exp_rows)
    month_expenses = round(sum(float(e.amount or 0) for e in month_exp_rows), 2)

    # Today & This Month Sq.Ft Printing
    today_sqft = db.session.query(db.func.sum(FlexOrderItem.total_sqft)).join(Order).filter(
        Order.payment_status != 'CANCELLED',
        Order.company_id == co,
        db.func.date(Order.order_date) == today
    ).scalar() or 0.0
    month_sqft = db.session.query(db.func.sum(FlexOrderItem.total_sqft)).join(Order).filter(
        Order.payment_status != 'CANCELLED',
        Order.company_id == co,
        db.func.date(Order.order_date) >= month_start
    ).scalar() or 0.0

    # MTD Collection Breakdown (Cash vs Bank/UPI vs Credit/Due)
    mtd_cash = 0.0
    mtd_online = 0.0
    mtd_rcpts = PaymentReceipt.query.join(Order).filter(
        Order.company_id == co,
        Order.payment_status != 'CANCELLED',
        db.func.date(PaymentReceipt.created_at) >= month_start
    ).all()
    for r in mtd_rcpts:
        if (r.payment_mode or 'Cash').strip().lower() == 'cash':
            mtd_cash += float(r.amount or 0)
        else:
            mtd_online += float(r.amount or 0)
    mtd_cpays = CustomerPayment.query.filter(
        CustomerPayment.company_id == co,
        CustomerPayment.payment_type != 'CANCEL_REFUND',
        CustomerPayment.payment_date >= month_start
    ).all()
    for cp in mtd_cpays:
        if (cp.payment_mode or 'Cash').strip().lower() == 'cash':
            mtd_cash += float(cp.amount or 0)
        else:
            mtd_online += float(cp.amount or 0)
    mtd_collected = round(mtd_cash + mtd_online, 2)
    mtd_due = round(sum(max(0.0, float(o.balance_amount or 0)) for o in month_orders), 2)

    # Sales by Media Type (This Month)
    media_stats = {}
    for o in month_orders:
        seen_in_order = set()
        for fi in (o.flex_items or []):
            mname = (fi.media_name or 'Flex Print').strip()
            ent = media_stats.setdefault(mname, {'orders': set(), 'amount': 0.0})
            ent['amount'] += float(fi.total_amount or 0)
            ent['orders'].add(o.id)
            seen_in_order.add(mname)
        for di in (o.digital_items or []):
            mname = (di.media_name or 'Digital Print').strip()
            ent = media_stats.setdefault(mname, {'orders': set(), 'amount': 0.0})
            ent['amount'] += float(di.total_amount or 0)
            ent['orders'].add(o.id)
        for oi in (o.offset_items or []):
            mname = (oi.item_name or 'Offset Print').strip()
            ent = media_stats.setdefault(mname, {'orders': set(), 'amount': 0.0})
            ent['amount'] += float(oi.total_amount or 0)
            ent['orders'].add(o.id)
        for ot in (o.other_items or []):
            mname = 'Other Items'
            ent = media_stats.setdefault(mname, {'orders': set(), 'amount': 0.0})
            ent['amount'] += float(ot.total_amount or 0)
            ent['orders'].add(o.id)

    month_media_total = sum(v['amount'] for v in media_stats.values())
    media_breakdown = []
    for mname, v in sorted(media_stats.items(), key=lambda kv: kv[1]['amount'], reverse=True):
        pct = round((v['amount'] / month_media_total * 100.0), 2) if month_media_total > 0 else 0.0
        media_breakdown.append({
            'name': mname,
            'count': len(v['orders']),
            'amount': round(v['amount'], 2),
            'share': pct,
        })

    # Physical Workshop Stock Valuation, Usage & Low Stock Alerts (Shared across Cash & GST books)
    stock_items = StockItem.query.filter_by(is_active=True).order_by(StockItem.id.desc()).all()
    stock_valuation = 0.0
    low_stock_items = []
    stock_health_rows = []
    for si in stock_items:
        m = services.get_stock_item_metrics(si)
        stock_valuation += m['valuation']
        used_today_q = db.session.query(db.func.sum(StockTransaction.quantity)).filter(
            StockTransaction.stock_item_id == si.id,
            StockTransaction.txn_type == 'OUT',
            StockTransaction.txn_date == today
        ).scalar() or 0.0
        used_month_q = db.session.query(db.func.sum(StockTransaction.quantity)).filter(
            StockTransaction.stock_item_id == si.id,
            StockTransaction.txn_type == 'OUT',
            StockTransaction.txn_date >= month_start
        ).scalar() or 0.0
        min_s = float(si.min_stock or 0)
        bal_s = float(m['balance'] or 0)
        ref_max = max(bal_s + float(used_month_q), min_s * 2.0, 1.0)
        health_pct = int(min(100, max(0, round((bal_s / ref_max) * 100))))
        row_info = {
            "item": si, **m,
            "used_today": round(float(used_today_q), 2),
            "used_month": round(float(used_month_q), 2),
            "health_pct": health_pct,
        }
        stock_health_rows.append(row_info)
        if m['is_low']:
            low_stock_items.append(row_info)

    recent_stock_outs = StockTransaction.query.filter_by(txn_type='OUT').order_by(StockTransaction.id.desc()).limit(8).all()

    # Monthly Order Profitability & Costing Breakdown (Media vs Gap vs Ink vs Print)
    m_net_sales = sum(float(o.taxable_amount or o.subtotal or 0) for o in month_orders)
    m_media_total = sum(float(o.media_cost or 0) for o in month_orders)
    m_gap_cost = sum(float(getattr(o, 'gap_cost', 0) or 0) for o in month_orders)
    m_raw_media = max(0.0, round(m_media_total - m_gap_cost, 2))
    m_ink_cost = sum(float(getattr(o, 'ink_cost', 0) or 0) for o in month_orders)
    m_print_cost = sum(float(o.printing_cost or 0) for o in month_orders)
    m_total_cost = sum(float(o.total_cost or 0) for o in month_orders)
    m_gross_profit = round(m_net_sales - m_total_cost, 2)
    m_margin_pct = round((m_gross_profit / m_net_sales * 100.0), 1) if m_net_sales > 0 else 0.0
    month_cost_summary = {
        "net_sales": round(m_net_sales, 2),
        "raw_media": round(m_raw_media, 2),
        "gap_cost": round(m_gap_cost, 2),
        "ink_cost": round(m_ink_cost, 2),
        "printing_cost": round(m_print_cost, 2),
        "total_cost": round(m_total_cost, 2),
        "gross_profit": m_gross_profit,
        "margin_pct": m_margin_pct,
    }

    # Unbilled Credit Work for Active Book
    unbilled_cw_amount = db.session.query(db.func.sum(CreditWorkEntry.amount)).filter_by(status='UNBILLED', company_id=co).scalar() or 0.0
    unbilled_cw_count = CreditWorkEntry.query.filter_by(status='UNBILLED', company_id=co).count()
    pending_credit_entries = CreditWorkEntry.query.filter_by(
        status='UNBILLED', company_id=co
    ).order_by(CreditWorkEntry.work_date.desc(), CreditWorkEntry.id.desc()).limit(25).all()

    # Digital prints today
    today_digital_prints = db.session.query(db.func.sum(DigitalOrderItem.machine_impressions))\
        .join(Order)\
        .filter(Order.payment_status != 'CANCELLED', Order.company_id == co, db.func.date(Order.order_date) == today).scalar() or 0

    # 6-Month Sales vs Collections Chart Data
    chart_labels = []
    chart_sales = []
    chart_collections = []
    for m_offset in range(5, -1, -1):
        yr = today.year
        mo = today.month - m_offset
        while mo <= 0:
            mo += 12
            yr -= 1
        ym_key = f"{yr:04d}-{mo:02d}"
        chart_labels.append(datetime(yr, mo, 1).strftime('%b %Y'))

        m_sales = sum(o.grand_total for o in active_orders if o.order_date and o.order_date.strftime('%Y-%m') == ym_key)
        m_rcpts = db.session.query(db.func.sum(PaymentReceipt.amount)).join(Order).filter(
            Order.company_id == co,
            Order.payment_status != 'CANCELLED',
            db.func.strftime('%Y-%m', PaymentReceipt.created_at) == ym_key
        ).scalar() or 0.0
        m_cpays = db.session.query(db.func.sum(CustomerPayment.amount)).filter(
            CustomerPayment.company_id == co,
            CustomerPayment.payment_type != 'CANCEL_REFUND',
            db.func.strftime('%Y-%m', CustomerPayment.payment_date) == ym_key
        ).scalar() or 0.0
        chart_sales.append(round(m_sales, 2))
        chart_collections.append(round(m_rcpts + m_cpays, 2))

    # Category Sales Split Chart
    cat_split = [
        round(sum(o.flex_total or 0 for o in active_orders), 2),
        round(sum(o.digital_total or 0 for o in active_orders), 2),
        round(sum(o.offset_total or 0 for o in active_orders), 2),
        round(sum(o.other_total or 0 for o in active_orders), 2),
    ]

    recent_orders = Order.query.filter_by(company_id=co).order_by(Order.created_at.desc()).limit(8).all()
    has_demo_data = Customer.query.filter(
        db.or_(Customer.name.ilike('%(Demo)%'), Customer.email.ilike('%@example.com'))
    ).count() > 0
    birthday_alerts = services.get_customer_birthday_alerts(days_ahead=7)

    return render_template(
        'dashboard.html',
        has_demo_data=has_demo_data,
        birthday_alerts=birthday_alerts,
        today_date_str=today.strftime('%Y-%m-%d'),
        today_sales=today_sales,
        today_count=today_count,
        today_walkin_sales=today_walkin_sales,
        today_walkin_count=today_walkin_count,
        month_walkin_sales=month_walkin_sales,
        month_walkin_count=month_walkin_count,
        month_sales=month_sales,
        today_design_income=today_design_income,
        month_design_income=month_design_income,
        total_design_income=total_design_income,
        total_orders=total_orders,
        unpaid_orders=unpaid_orders,
        total_revenue=total_revenue,
        total_received=total_received,
        total_outstanding=total_outstanding,
        total_advance_held=total_advance_held,
        supplier_payable=supplier_payable,
        month_expenses=month_expenses,
        today_expense=today_expense,
        today_expense_count=today_expense_count,
        today_sqft=today_sqft,
        month_sqft=month_sqft,
        mtd_cash=round(mtd_cash, 2),
        mtd_online=round(mtd_online, 2),
        mtd_collected=mtd_collected,
        mtd_due=mtd_due,
        media_breakdown=media_breakdown,
        month_media_total=round(month_media_total, 2),
        stock_valuation=stock_valuation,
        low_stock_items=low_stock_items,
        stock_health_rows=stock_health_rows,
        recent_stock_outs=recent_stock_outs,
        month_cost_summary=month_cost_summary,
        unbilled_cw_amount=unbilled_cw_amount,
        unbilled_cw_count=unbilled_cw_count,
        pending_credit_entries=pending_credit_entries,
        top_pending=top_pending,
        recent_orders=recent_orders,
        today_digital_prints=today_digital_prints,
        chart_labels_json=json.dumps(chart_labels),
        chart_sales_json=json.dumps(chart_sales),
        chart_collections_json=json.dumps(chart_collections),
        cat_split_json=json.dumps(cat_split)
    )


# ----------------- ORDERS / INVOICES -----------------
@app.route('/orders')
def orders_list():
    status_filter = request.args.get('status', 'ALL')
    walkin_filter = request.args.get('walkin', '').strip()
    search_query = (request.args.get('search') or request.args.get('q') or '').strip()
    date_from = request.args.get('date_from', '').strip()
    date_to = request.args.get('date_to', '').strip()
    co = services.get_active_company_id()

    query = Order.query.filter_by(company_id=co)

    if status_filter in ('PAID', 'PARTIALLY_PAID', 'UNPAID', 'CANCELLED'):
        query = query.filter(Order.payment_status == status_filter)
    if walkin_filter == '1':
        query = query.filter(db.or_(Order.is_walkin == True, Order.source_type == 'WALKIN'))

    if search_query:
        query = query.join(Customer).filter(
            db.or_(
                Order.job_number.ilike(f"%{search_query}%"),
                Order.job_name.ilike(f"%{search_query}%"),
                Order.walkin_customer_name.ilike(f"%{search_query}%"),
                Order.walkin_customer_phone.ilike(f"%{search_query}%"),
                Customer.name.ilike(f"%{search_query}%"),
                Customer.phone.ilike(f"%{search_query}%")
            )
        )

    if date_from:
        query = query.filter(db.func.date(Order.order_date) >= date_from)
    if date_to:
        query = query.filter(db.func.date(Order.order_date) <= date_to)

    orders = query.order_by(Order.created_at.desc()).all()
    wa_links = {}
    design_totals = {}
    inv_summary = {
        'count': 0,
        'cancelled_count': 0,
        'design_total': 0.0,
        'taxable_total': 0.0,
        'gst_total': 0.0,
        'grand_total': 0.0,
        'paid_total': 0.0,
        'due_total': 0.0,
    }
    for o in orders:
        d_amt = round(
            (o.bill_design_charges or 0.0)
            + sum((x.design_charges or 0.0) for x in (o.flex_items or []))
            + sum((x.design_charges or 0.0) for x in (o.digital_items or []))
            + sum((x.design_charges or 0.0) for x in (o.offset_items or []))
            + sum((x.design_charges or 0.0) for x in (o.other_items or [])),
            2,
        )
        design_totals[o.id] = d_amt
        if o.payment_status != 'CANCELLED':
            tax_amt = o.taxable_amount if o.taxable_amount else ((o.subtotal or 0.0) + (o.bill_design_charges or 0.0) - (o.discount or 0.0))
            inv_summary['count'] += 1
            inv_summary['design_total'] += d_amt
            inv_summary['taxable_total'] += tax_amt
            inv_summary['gst_total'] += (o.gst_amount or 0.0)
            inv_summary['grand_total'] += (o.grand_total or 0.0)
            inv_summary['paid_total'] += (o.advance_paid or 0.0)
            inv_summary['due_total'] += (o.balance_amount or 0.0)
        else:
            inv_summary['cancelled_count'] += 1

        buyer = services.get_order_customer_display(o, for_ca=False)
        wa_links[o.id] = services.render_whatsapp_url("INVOICE", buyer["phone"], {
            "company_id": o.company_id or co,
            "customer": buyer["name"] or "Customer",
            "invoice_no": o.job_number,
            "date": o.order_date.strftime('%d-%b-%Y') if o.order_date else '',
            "total": f"{o.grand_total:,.2f}",
            "amount": f"{o.advance_paid:,.2f}",
            "due": f"{o.balance_amount:,.2f}",
            "mode": o.payment_mode
        })
    for k in ('design_total', 'taxable_total', 'gst_total', 'grand_total', 'paid_total', 'due_total'):
        inv_summary[k] = round(inv_summary[k], 2)
    company = CompanyProfile.query.first()
    designers = Designer.query.filter_by(is_active=True).all()

    return render_template(
        'orders/list.html',
        orders=orders,
        wa_links=wa_links,
        design_totals=design_totals,
        inv_summary=inv_summary,
        designers=designers,
        current_filter=status_filter,
        search_query=search_query,
        date_from=date_from,
        date_to=date_to,
        company=company
    )


@app.route('/orders/new', methods=['GET', 'POST'])
def new_order():
    if request.method == 'POST':
        try:
            is_walkin = (request.form.get('is_walkin') in ('1', 'true', 'on'))
            walkin_cust_name = (request.form.get('walkin_customer_name') or '').strip()
            walkin_cust_phone = (request.form.get('walkin_customer_phone') or '').strip()
            walkin_cust_address = (request.form.get('walkin_customer_address') or '').strip()
            walkin_cust_gstin = (request.form.get('walkin_customer_gstin') or '').strip().upper()
            if is_walkin:
                walkin_acct = services.get_or_create_walkin_ca_customer()
                customer_id = walkin_acct.id
            else:
                customer_id = int(request.form.get('customer_id'))
                picked_cust = db.session.get(Customer, customer_id)
                if picked_cust and picked_cust.phone == '0000000000' and picked_cust.company_name == 'CA Walk-in Account':
                    is_walkin = True
            designer_id = request.form.get('designer_id')
            designer_id = int(designer_id) if designer_id else None

            co = (request.form.get('company_id') or services.get_active_company_id() or 'CASH').upper()
            if co not in ('CASH', 'GST'):
                co = 'CASH'
            doc_type = 'Tax Invoice' if co == 'GST' else services.get_non_gst_heading()
            job_number = _generate_order_number(co)
            inv_date_str = request.form.get('order_date', '').strip()
            inv_dt = datetime.strptime(inv_date_str, '%Y-%m-%d') if inv_date_str else datetime.utcnow()
            due_date_str = request.form.get('due_date')
            due_date = datetime.strptime(due_date_str, '%Y-%m-%d') if due_date_str else None
            job_name = request.form.get('job_name', '').strip()
            credit_work_ids_str = request.form.get('credit_work_ids', '').strip()

            # Parse 4 Item Categories using exact Decimal math
            flex_items = json.loads(request.form.get('flex_items_json', '[]'))
            digital_items = json.loads(request.form.get('digital_items_json', '[]'))
            offset_items = json.loads(request.form.get('offset_items_json', '[]'))
            other_items = json.loads(request.form.get('other_items_json', '[]'))

            # Compute exact section totals server-side
            flex_total = to_dec(0)
            parsed_flex = []
            for item in flex_items:
                calc = calc_flex_item(
                    item.get('width', 0), item.get('height', 0), item.get('unit', 'ft'),
                    item.get('quantity', 1), item.get('rate_per_sqft', 0),
                    item.get('design_charges', 0), item.get('rivet_charges', 0),
                    item.get('framing_charges', 0), item.get('other_charges', 0)
                )
                flex_total += to_dec(calc['total_amount'])
                parsed_flex.append((item, calc))

            digital_total = to_dec(0)
            parsed_digital = []
            for item in digital_items:
                q = int(float(to_dec(item.get('quantity', 1))))
                r = float(round2(item.get('rate_per_unit', 0)))
                des = float(round2(item.get('design_charges', 0)))
                tot = float(round2(to_dec(q) * to_dec(r) + to_dec(des)))
                digital_total += to_dec(tot)
                parsed_digital.append((item, q, r, des, tot))

            offset_total = to_dec(0)
            parsed_offset = []
            for item in offset_items:
                r_unit = float(round2(item.get('rate_per_unit', item.get('base_amount', item.get('total_amount', 0)))))
                base_tot = float(round2(item.get('base_amount', r_unit)))
                des = float(round2(item.get('design_charges', 0)))
                if 'base_amount' in item or 'rate_per_unit' in item:
                    tot = float(round2(to_dec(base_tot) + to_dec(des)))
                else:
                    tot = float(round2(to_dec(base_tot) + to_dec(des))) if float(round2(item.get('total_amount', 0))) == base_tot and des > 0 and item.get('_total_includes_design') is not True else float(round2(item.get('total_amount', 0)))
                offset_total += to_dec(tot)
                parsed_offset.append((item, r_unit, des, tot))

            other_total = to_dec(0)
            parsed_other = []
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
                tot = float(round2(max(to_dec(0), base_dec + to_dec(des) - to_dec(disc))))
                other_total += to_dec(tot)
                parsed_other.append((item, q, r, des, disc, w_val, h_val, u_val, sqft_val, spec_val, tot))

            subtotal = round2(flex_total + digital_total + offset_total + other_total)
            bill_design = float(round2(request.form.get('bill_design_charges', 0) or 0))
            discount = float(round2(request.form.get('discount', 0) or 0))
            gst_percent = float(round2(request.form.get('gst_percent', 0) or 0))
            gst_treatment = request.form.get('gst_treatment', 'Exclusive')
            gst_kind = request.form.get('gst_kind', 'CGST-SGST')
            round_off_in = request.form.get('round_off', 0) or 0
            auto_round_off = (request.form.get('auto_round_off') in ('1', 'on', 'true'))

            totals = calc_order_totals(
                subtotal, discount, gst_percent, bill_design,
                company_id=co, gst_treatment=gst_treatment, gst_kind=gst_kind,
                round_off=round_off_in, auto_round_off=auto_round_off
            )
            grand_total = to_dec(totals['grand_total'])

            # Split Receipts + Fallback to single Advance Paid input
            split_receipts_raw = request.form.get('split_receipts_json', '[]')
            try:
                split_receipts = json.loads(split_receipts_raw) if split_receipts_raw else []
            except Exception:
                split_receipts = []

            single_advance = round2(request.form.get('advance_paid', 0) or 0)
            payment_mode = request.form.get('payment_mode', 'Cash')
            bank_name = request.form.get('bank_name', '')
            transaction_ref = request.form.get('transaction_ref', '')
            notes = request.form.get('notes', '')

            # Auto-include single advance input if user didn't add split rows
            receipts_to_save = []
            for sr in split_receipts:
                amt = round2(sr.get('amount', 0))
                if amt > to_dec(0):
                    receipts_to_save.append({
                        'amount': float(amt),
                        'payment_mode': sr.get('payment_mode', 'Cash'),
                        'reference_no': sr.get('reference_no', '')
                    })
            if not receipts_to_save and single_advance > to_dec(0):
                receipts_to_save.append({
                    'amount': float(single_advance),
                    'payment_mode': payment_mode,
                    'reference_no': transaction_ref
                })

            direct_paid = sum((to_dec(r['amount']) for r in receipts_to_save), to_dec(0))
            deposit_adjust_req = round2(request.form.get('deposit_adjusted', 0) or 0)

            order = Order(
                job_number=job_number,
                company_id=co,
                document_type=doc_type,
                customer_id=customer_id,
                designer_id=designer_id,
                job_name=job_name,
                order_date=inv_dt,
                due_date=due_date,
                flex_total=float(round2(flex_total)),
                digital_total=float(round2(digital_total)),
                offset_total=float(round2(offset_total)),
                other_total=float(round2(other_total)),
                subtotal=totals['subtotal'],
                bill_design_charges=totals['bill_design_charges'],
                discount=totals['discount'],
                taxable_amount=totals['taxable_amount'],
                gst_treatment=gst_treatment,
                gst_kind=gst_kind,
                gst_percent=totals['gst_percent'],
                cgst=totals['cgst'],
                sgst=totals['sgst'],
                igst=totals['igst'],
                gst_amount=totals['gst_amount'],
                round_off=totals['round_off'],
                grand_total=totals['grand_total'],
                direct_paid=float(round2(direct_paid)),
                payment_mode=receipts_to_save[0]['payment_mode'] if receipts_to_save else payment_mode,
                bank_name=bank_name,
                transaction_ref=receipts_to_save[0]['reference_no'] if receipts_to_save else transaction_ref,
                job_status='PENDING',
                source_type='CREDIT_WORK' if credit_work_ids_str else ('WALKIN' if is_walkin else 'ORDER'),
                is_walkin=is_walkin,
                walkin_customer_name=walkin_cust_name if is_walkin else '',
                walkin_customer_phone=walkin_cust_phone if is_walkin else '',
                walkin_customer_address=walkin_cust_address if is_walkin else '',
                walkin_customer_gstin=walkin_cust_gstin if is_walkin else '',
                notes=notes
            )
            db.session.add(order)
            db.session.flush()

            # Save line items
            for item, calc in parsed_flex:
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
                db.session.add(FlexOrderItem(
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
                ))

            for item, q, r, des, tot in parsed_digital:
                db.session.add(DigitalOrderItem(
                    order_id=order.id,
                    media_name=item.get('media_name', '130 GSM'),
                    job_name=item.get('job_name', ''),
                    paper_size=item.get('paper_size', '18x23'),
                    print_side=item.get('print_side', 'single'),
                    color_type=item.get('color_type', 'color'),
                    quantity=q,
                    machine_impressions=int(item.get('machine_impressions', q)),
                    rate_per_unit=r,
                    design_charges=des,
                    total_amount=tot
                ))

            for item, r_unit, des, tot in parsed_offset:
                db.session.add(OffsetOrderItem(
                    order_id=order.id,
                    item_name=item.get('item_name', 'Pamphlet'),
                    job_name=item.get('job_name', ''),
                    paper_gsm=item.get('paper_gsm', '100 GSM'),
                    size=item.get('size', 'A4'),
                    quantity=int(float(to_dec(item.get('quantity', 1000)))),
                    rate_per_unit=r_unit,
                    design_charges=des,
                    total_amount=tot
                ))

            for item, q, r, des, disc, w_val, h_val, u_val, sqft_val, spec_val, tot in parsed_other:
                raw_oth_st = item.get('stock_item_id')
                oth_st_id = int(raw_oth_st) if str(raw_oth_st or '').strip().isdigit() else None
                db.session.add(OtherOrderItem(
                    order_id=order.id,
                    stock_item_id=oth_st_id,
                    item_name=item.get('item_name', 'Trophy'),
                    job_name=item.get('job_name', ''),
                    specification=spec_val,
                    width=w_val,
                    height=h_val,
                    unit=u_val if w_val > 0 and h_val > 0 else (item.get('unit') or 'Nos'),
                    total_sqft=sqft_val,
                    quantity=q,
                    rate_per_unit=r,
                    design_charges=des,
                    discount=disc,
                    total_amount=tot
                ))

            # Apply Customer Advance Adjustment (if requested)
            deposit_consumed = services.apply_order_advance_adjustment(order, deposit_adjust_req)

            # Save Split/Direct Receipts
            for r in receipts_to_save:
                db.session.add(PaymentReceipt(
                    order_id=order.id,
                    amount=r['amount'],
                    payment_mode=r['payment_mode'],
                    bank_name=bank_name,
                    reference_no=r['reference_no'],
                    notes='Order Booking Payment'
                ))

            total_paid = round2(direct_paid + deposit_consumed)
            balance = round2(max(to_dec(0), grand_total - total_paid))
            order.advance_paid = float(total_paid)
            order.balance_amount = float(balance)

            if balance <= to_dec(0) and grand_total > to_dec(0):
                order.payment_status = 'PAID'
            elif total_paid > to_dec(0):
                order.payment_status = 'PARTIALLY_PAID'
            else:
                order.payment_status = 'UNPAID'

            # Mark linked Credit Work entries as BILLED & hand off their CREDIT_WORK_AUTO stock txns cleanly to ORDER_AUTO
            cleared_cw_sids = set()
            if credit_work_ids_str:
                cw_ids = [int(x) for x in credit_work_ids_str.split(',') if x.strip().isdigit()]
                if cw_ids:
                    for cw in CreditWorkEntry.query.filter(CreditWorkEntry.id.in_(cw_ids)).all():
                        cleared_cw_sids |= services.clear_credit_work_stock(cw.id, sync_rolls=False)
                        cw.status = 'BILLED'
                        cw.billed_order_id = order.id

            db.session.flush()
            # Auto-consume mapped roll stock & snapshot costing
            services.auto_consume_roll_stock(order)
            for sid in cleared_cw_sids:
                services.sync_physical_rolls_remaining(sid)
            services.sync_customer_balance(customer_id)
            services.log_audit("CREATE_ORDER", "Order", order.job_number, f"Grand Total: Rs.{order.grand_total}, Paid: Rs.{order.advance_paid}")

            db.session.commit()
            flash(f"Invoice {order.job_number} saved successfully!", "success")
            # Immediate low-stock reorder alerts for all materials consumed on this bill (single or combo recipe)
            checked_sids = set()
            consumed_txns = StockTransaction.query.filter_by(ref_id=order.id, source='ORDER_AUTO').all()
            for tx_chk in consumed_txns:
                if tx_chk.stock_item_id and tx_chk.stock_item_id not in checked_sids:
                    checked_sids.add(tx_chk.stock_item_id)
                    st_chk = db.session.get(StockItem, tx_chk.stock_item_id)
                    if st_chk:
                        m_chk = services.get_stock_item_metrics(st_chk)
                        if m_chk.get('is_low'):
                            flash(f"Low Stock Alert: '{st_chk.name}' is down to {m_chk['balance']} {m_chk['stock_unit']} (Min: {st_chk.min_stock}) — time to reorder!", "warning")
            auto_wa = (request.form.get('send_whatsapp') == '1')
            if request.form.get('save_and_print') == '1':
                return redirect(url_for('print_invoice', order_id=order.id, auto_wa=1 if auto_wa else None))
            return redirect(url_for('view_order', order_id=order.id, auto_wa=1 if auto_wa else None))

        except Exception as e:
            db.session.rollback()
            flash(f"Error creating order: {str(e)}", "danger")
            return redirect(url_for('new_order'))

    # GET Request
    customers = Customer.query.order_by(Customer.name.asc()).all()
    designers = Designer.query.filter_by(is_active=True).all()
    flex_medias = MediaMaster.query.filter_by(category='flex', is_active=True).all()
    digital_medias = MediaMaster.query.filter_by(category='digital', is_active=True).all()
    offset_medias = MediaMaster.query.filter_by(category='offset', is_active=True).all()
    other_medias = MediaMaster.query.filter_by(category='other', is_active=True).all()
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    groups = CustomerGroup.query.all()

    # Check if loading from Credit Work Register or direct ?customer_id= link
    credit_work_ids_str = request.args.get('credit_work_ids', '').strip()
    preload_customer_id = request.args.get('customer_id', type=int)
    preload_data = None
    preload_walkin = False
    preload_walkin_name = ''
    preload_walkin_phone = ''
    if credit_work_ids_str:
        cw_ids = [int(x) for x in credit_work_ids_str.split(',') if x.strip().isdigit()]
        entries = CreditWorkEntry.query.filter(CreditWorkEntry.id.in_(cw_ids), CreditWorkEntry.status == 'UNBILLED').all()
        if entries:
            preload_customer_id = entries[0].customer_id
            if any(e.is_walkin for e in entries):
                preload_walkin = True
                w_names = list(dict.fromkeys((e.walkin_customer_name or '').strip() for e in entries if (e.walkin_customer_name or '').strip()))
                w_phones = list(dict.fromkeys((e.walkin_customer_phone or '').strip() for e in entries if (e.walkin_customer_phone or '').strip()))
                if len(w_names) == 1:
                    preload_walkin_name = w_names[0]
                if len(w_phones) == 1:
                    preload_walkin_phone = w_phones[0]
            preload_data = {"flex": [], "digital": [], "offset": [], "other": []}
            for e in entries:
                des_c = float(e.design_charge or 0)
                if e.category == 'flex':
                    preload_data["flex"].append({
                        "id": e.id * 1000, "media_name": e.media_name, "job_name": e.description,
                        "stock_item_id": getattr(e, "stock_item_id", None) or "",
                        "recipe_rolls": json.loads(e.recipe_rolls_json) if getattr(e, "recipe_rolls_json", "") else [],
                        "width": e.width or 1, "height": e.height or 1, "unit": e.unit or 'ft',
                        "quantity": e.quantity or 1, "total_sqft": e.total_sqft or 1,
                        "rate_per_sqft": e.rate or 0, "base_amount": round((e.amount or 0) - des_c, 2),
                        "design_charges": des_c, "rivet_charges": 0, "framing_charges": 0,
                        "other_charges": 0, "total_amount": e.amount or 0
                    })
                elif e.category == 'digital':
                    preload_data["digital"].append({
                        "id": e.id * 1000, "media_name": e.media_name, "job_name": e.description,
                        "paper_size": "18x23", "print_side": "single", "color_type": "color",
                        "quantity": e.quantity or 1, "machine_impressions": e.quantity or 1,
                        "rate_per_unit": e.rate or 0, "design_charges": des_c, "total_amount": e.amount or 0
                    })
                elif e.category == 'offset':
                    preload_data["offset"].append({
                        "id": e.id * 1000, "item_name": e.media_name, "job_name": e.description,
                        "paper_gsm": "100 GSM", "size": e.size_text or "A4", "quantity": e.quantity or 1000,
                        "base_amount": round((e.amount or 0) - des_c, 2),
                        "design_charges": des_c, "total_amount": e.amount or 0
                    })
                else:
                    preload_data["other"].append({
                        "id": e.id * 1000, "item_name": e.media_name, "job_name": e.description,
                        "stock_item_id": getattr(e, "stock_item_id", None) or "",
                        "specification": e.size_text or e.notes or "",
                        "width": e.width or "", "height": e.height or "", "unit": e.unit or "ft",
                        "total_sqft": e.total_sqft or 0,
                        "quantity": e.quantity or 1,
                        "rate_per_unit": e.rate or 0, "design_charges": des_c,
                        "discount": float(e.discount or 0), "total_amount": e.amount or 0
                    })

    slabs_data = [
        {"media_name": s.media_name, "min_qty": s.min_qty, "max_qty": s.max_qty,
         "single": s.rate_single_side, "both": s.rate_both_side}
        for s in digital_slabs
    ]
    offset_bulk_data = [
        {"item_name": o.item_name, "paper_gsm": o.paper_gsm, "size": o.size,
         "qty": o.quantity, "price": o.total_price}
        for o in offset_bulk
    ]
    stock_rolls = services.get_active_stock_rolls_list()
    roll_map = {m.media_name: m.stock_item_id for m in RollMediaMapping.query.all()}
    media_recipes = services.get_media_recipes_map()

    return render_template(
        'orders/create.html',
        edit_order=None,
        preload_json=json.dumps(preload_data) if preload_data else "null",
        preload_customer_id=preload_customer_id,
        preload_walkin=preload_walkin,
        preload_walkin_name=preload_walkin_name,
        preload_walkin_phone=preload_walkin_phone,
        credit_work_ids=credit_work_ids_str,
        customers=customers,
        designers=designers,
        flex_medias=flex_medias,
        digital_medias=digital_medias,
        offset_medias=offset_medias,
        other_medias=other_medias,
        groups=groups,
        slabs_json=json.dumps(slabs_data),
        offset_bulk_json=json.dumps(offset_bulk_data),
        stock_rolls_json=json.dumps(stock_rolls),
        roll_map_json=json.dumps(roll_map),
        media_recipes_json=json.dumps(media_recipes),
        today_date=date.today().strftime('%Y-%m-%d')
    )


@app.route('/orders/<int:order_id>')
def view_order(order_id):
    order = Order.query.get_or_404(order_id)
    services.refresh_order_costing_if_unlinked(order)
    company = CompanyProfile.query.first()
    wa_url = services.render_whatsapp_url("INVOICE", order.customer.phone if order.customer else "", {
        "customer": order.customer.name if order.customer else "Customer",
        "invoice_no": order.job_number,
        "date": order.order_date.strftime('%d-%b-%Y') if order.order_date else '',
        "total": f"{order.grand_total:,.2f}",
        "amount": f"{order.advance_paid:,.2f}",
        "due": f"{order.balance_amount:,.2f}",
        "mode": order.payment_mode
    })
    flex_usage = {}
    co_order = (order.company_id or "CASH").upper()
    for fi in (order.flex_items or []):
        usage_info = services.get_flex_usage_breakdown(fi, co_order)
        if usage_info:
            flex_usage[fi.id] = usage_info
    order_stock_txns = StockTransaction.query.filter(
        StockTransaction.ref_id == order.id,
        StockTransaction.source.in_(['ORDER_AUTO', 'WALKIN_RETAIL'])
    ).order_by(StockTransaction.id.asc()).all()
    return render_template('orders/view.html', order=order, company=company, wa_url=wa_url, flex_usage=flex_usage, order_stock_txns=order_stock_txns)


@app.route('/orders/<int:order_id>/invoice')
def print_invoice(order_id):
    order = Order.query.get_or_404(order_id)
    company = CompanyProfile.query.first()
    book = services.get_book_profile(order.company_id or 'CASH')
    cust_summary = services.get_customer_ledger_summary(order.customer_id, company_id=order.company_id or 'CASH')
    return render_template('orders/invoice_print.html', order=order, company=company, book=book, cust_summary=cust_summary)


@app.route('/orders/<int:order_id>/jobcard')
def print_jobcard(order_id):
    order = Order.query.get_or_404(order_id)
    company = CompanyProfile.query.first()
    return render_template('orders/jobcard_print.html', order=order, company=company)


@app.route('/orders/<int:order_id>/add-payment', methods=['POST'])
def add_order_payment(order_id):
    order = Order.query.get_or_404(order_id)
    if order.payment_status == 'CANCELLED':
        flash("Cannot add payment to a cancelled order.", "warning")
        return redirect(url_for('view_order', order_id=order.id))

    amount = round2(request.form.get('amount', 0) or 0)
    mode = request.form.get('payment_mode', 'Cash')
    bank = request.form.get('bank_name', '')
    ref = request.form.get('reference_no', '')
    notes = request.form.get('notes', '')

    if amount > to_dec(0):
        receipt = PaymentReceipt(
            order_id=order.id,
            amount=float(amount),
            payment_mode=mode,
            bank_name=bank,
            reference_no=ref,
            notes=notes
        )
        db.session.add(receipt)

        order.direct_paid = float(round2(to_dec(order.direct_paid or 0) + amount))
        order.advance_paid = float(round2(to_dec(order.advance_paid or 0) + amount))
        new_bal = round2(max(to_dec(0), to_dec(order.grand_total) - to_dec(order.advance_paid)))
        order.balance_amount = float(new_bal)
        order.payment_status = 'PAID' if new_bal <= to_dec(0) else 'PARTIALLY_PAID'

        db.session.flush()
        services.sync_customer_balance(order.customer_id)
        services.log_audit("ORDER_PAYMENT", "Order", order.job_number, f"Paid Rs.{amount} via {mode}")
        db.session.commit()
        flash(f"Payment of ₹{float(amount):,.2f} recorded successfully!", "success")
    else:
        flash("Invalid payment amount", "warning")

    return redirect(url_for('view_order', order_id=order.id))


@app.route('/orders/<int:order_id>/update-status', methods=['POST'])
def update_job_status(order_id):
    order = Order.query.get_or_404(order_id)
    new_status = request.form.get('job_status')
    if new_status in ['PENDING', 'IN_DESIGN', 'IN_PRINTING', 'READY', 'DELIVERED']:
        order.job_status = new_status
        services.log_audit("UPDATE_JOB_STATUS", "Order", order.job_number, f"Status -> {new_status}")
        db.session.commit()
        flash(f"Job status updated to {new_status}", "info")
    return redirect(url_for('view_order', order_id=order.id))


# ----------------- CUSTOMERS -----------------
def _parse_optional_dob(raw_val: str):
    s = (raw_val or '').strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except ValueError:
        return None


@app.route('/customers')
def customers_list():
    search = request.args.get('q', '').strip()
    bday_only = request.args.get('birthday', '').strip() == '1'
    query = Customer.query
    if search:
        query = query.filter(
            db.or_(
                Customer.name.ilike(f"%{search}%"),
                Customer.phone.ilike(f"%{search}%"),
                Customer.company_name.ilike(f"%{search}%"),
                Customer.address.ilike(f"%{search}%"),
                Customer.email.ilike(f"%{search}%"),
                Customer.gstin.ilike(f"%{search}%")
            )
        )
    customers = query.order_by(Customer.name.asc()).all()
    bday_data = services.get_customer_birthday_alerts(days_ahead=7)
    birthday_map = {item["customer"].id: item for item in bday_data["all_alerts"]}
    if bday_only:
        with_dob = [c for c in customers if c.dob is not None]
        with_dob.sort(key=lambda c: (0 if c.id in birthday_map else 1, birthday_map[c.id]["days_left"] if c.id in birthday_map else 999, (c.name or "").lower()))
        customers = with_dob
    active_co = services.get_active_company_id()
    book_view = (request.args.get('book') or active_co or 'CASH').strip().upper()
    if book_view not in ('CASH', 'GST', 'ALL'):
        book_view = active_co
    other_co = 'CASH' if book_view == 'GST' else ('GST' if book_view == 'CASH' else None)
    summaries = {c.id: services.get_customer_ledger_summary(c.id, company_id=book_view) for c in customers}
    other_summaries = {c.id: services.get_customer_ledger_summary(c.id, company_id=other_co) for c in customers} if other_co else {}
    groups = CustomerGroup.query.all()
    return render_template(
        'customers/list.html',
        customers=customers,
        summaries=summaries,
        other_summaries=other_summaries,
        book_view=book_view,
        other_co=other_co,
        groups=groups,
        search=search,
        bday_only=bday_only,
        birthday_map=birthday_map,
        bday_alert_count=bday_data["total_count"]
    )


@app.route('/customers/new', methods=['GET', 'POST'])
def new_customer():
    if request.method == 'POST':
        group_id = request.form.get('group_id')
        custom_flex_rate = request.form.get('custom_flex_rate')
        ob = float(round2(request.form.get('opening_balance', 0) or 0))
        ob_type = request.form.get('opening_balance_type', 'COLLECT')
        ob_gst = float(round2(request.form.get('opening_gst', 0) or 0))
        ob_gst_type = request.form.get('opening_gst_type', 'COLLECT')

        cust = Customer(
            name=request.form.get('name', '').strip(),
            company_name=request.form.get('company_name', '').strip(),
            client_type=request.form.get('client_type', 'Customer').strip(),
            phone=request.form.get('phone', '').strip(),
            email=request.form.get('email', '').strip(),
            gstin=request.form.get('gstin', '').strip().upper(),
            pan=request.form.get('pan', '').strip().upper(),
            state=request.form.get('state', 'Maharashtra').strip(),
            state_code=request.form.get('state_code', '27').strip(),
            address=request.form.get('address', '').strip(),
            dob=_parse_optional_dob(request.form.get('dob')),
            group_id=int(group_id) if group_id else None,
            custom_flex_rate=float(custom_flex_rate) if custom_flex_rate else None,
            credit_limit=float(round2(request.form.get('credit_limit', 0) or 0)),
            opening_balance=ob,
            opening_balance_type=ob_type,
            opening_gst=ob_gst,
            opening_gst_type=ob_gst_type,
            notes=request.form.get('notes', '').strip(),
            current_balance=(ob if ob_type == 'COLLECT' else 0.0) + (ob_gst if ob_gst_type == 'COLLECT' else 0.0)
        )
        db.session.add(cust)
        services.log_audit("CREATE_CUSTOMER", "Customer", cust.name, f"Phone: {cust.phone}")
        db.session.commit()
        flash("Customer created successfully!", "success")
        return redirect(url_for('customers_list'))

    groups = CustomerGroup.query.all()
    return render_template('customers/form.html', customer=None, groups=groups)


@app.route('/customers/<int:id>/edit', methods=['GET', 'POST'])
def edit_customer(id):
    cust = Customer.query.get_or_404(id)
    if request.method == 'POST':
        cust.name = request.form.get('name', '').strip()
        cust.company_name = request.form.get('company_name', '').strip()
        cust.client_type = request.form.get('client_type', cust.client_type or 'Customer').strip()
        cust.phone = request.form.get('phone', '').strip()
        cust.email = request.form.get('email', '').strip()
        cust.gstin = request.form.get('gstin', '').strip().upper()
        cust.pan = request.form.get('pan', '').strip().upper()
        cust.state = request.form.get('state', 'Maharashtra').strip()
        cust.state_code = request.form.get('state_code', '27').strip()
        cust.address = request.form.get('address', '').strip()
        if 'dob' in request.form:
            cust.dob = _parse_optional_dob(request.form.get('dob'))
        group_id = request.form.get('group_id')
        cust.group_id = int(group_id) if group_id else None
        custom_flex_rate = request.form.get('custom_flex_rate')
        cust.custom_flex_rate = float(custom_flex_rate) if custom_flex_rate else None
        cust.credit_limit = float(round2(request.form.get('credit_limit', 0) or 0))
        cust.opening_balance = float(round2(request.form.get('opening_balance', 0) or 0))
        cust.opening_balance_type = request.form.get('opening_balance_type', 'COLLECT')
        cust.opening_gst = float(round2(request.form.get('opening_gst', 0) or 0))
        cust.opening_gst_type = request.form.get('opening_gst_type', 'COLLECT')
        cust.notes = request.form.get('notes', '').strip()

        db.session.flush()
        services.sync_customer_balance(cust.id)
        services.log_audit("EDIT_CUSTOMER", "Customer", cust.id, f"Updated {cust.name}")
        db.session.commit()
        flash("Customer updated successfully!", "success")
        return redirect(url_for('customers_list'))

    groups = CustomerGroup.query.all()
    return render_template('customers/form.html', customer=cust, groups=groups)


# ----------------- MACHINE COUNTER & WASTAGE TRACKER -----------------
@app.route('/machine-counter', methods=['GET', 'POST'])
def machine_counter():
    today = date.today()
    if request.method == 'POST':
        machine_name = request.form.get('machine_name')
        start_reading = int(request.form.get('start_reading', 0))
        end_reading = int(request.form.get('end_reading', 0))
        notes = request.form.get('notes', '')

        actual_run = max(0, end_reading - start_reading)

        billed = db.session.query(db.func.sum(DigitalOrderItem.machine_impressions))\
            .join(Order)\
            .filter(Order.payment_status != 'CANCELLED', db.func.date(Order.order_date) == today).scalar() or 0

        wastage = max(0, actual_run - billed)

        log = MachineCounterLog(
            machine_name=machine_name,
            log_date=today,
            start_reading=start_reading,
            end_reading=end_reading,
            actual_run=actual_run,
            billed_impressions=billed,
            wastage_impressions=wastage,
            notes=notes
        )
        db.session.add(log)
        db.session.commit()
        flash("Machine counter entry saved successfully!", "success")
        return redirect(url_for('machine_counter'))

    logs = MachineCounterLog.query.order_by(MachineCounterLog.id.desc()).limit(20).all()
    today_billed = db.session.query(db.func.sum(DigitalOrderItem.machine_impressions))\
        .join(Order)\
        .filter(Order.payment_status != 'CANCELLED', db.func.date(Order.order_date) == today).scalar() or 0

    return render_template('machine/counter.html', logs=logs, today_billed=today_billed, today=today)


# ----------------- SETTINGS -----------------
@app.route('/settings', methods=['GET', 'POST'])
@admin_required
def settings():
    profile = CompanyProfile.query.first()
    if not profile:
        profile = CompanyProfile()
        db.session.add(profile)

    if request.method == 'POST':
        profile.company_name = request.form.get('company_name', '').strip()
        profile.tagline = request.form.get('tagline', '').strip()
        profile.phone = request.form.get('phone', '').strip()
        profile.email = request.form.get('email', '').strip()
        if 'address' in request.form:
            profile.address = request.form.get('address', '').strip()
        if 'state' in request.form:
            profile.state = request.form.get('state', 'Maharashtra').strip()
        if 'gstin' in request.form:
            profile.gstin = request.form.get('gstin', '').strip().upper()
        if 'upi_id' in request.form:
            profile.upi_id = request.form.get('upi_id', '').strip()
        if 'bank_details' in request.form:
            profile.bank_details = request.form.get('bank_details', '').strip()
        if 'terms' in request.form:
            profile.terms = request.form.get('terms', '').strip()
        profile.invoice_prefix = (request.form.get('invoice_prefix', 'VD-C') or 'VD-C').strip().upper()
        profile.printing_cost_per_sqft = float(round2(request.form.get('printing_cost_per_sqft', 0.0) or 0))
        if 'gst_printing_cost_per_sqft' in request.form:
            profile.gst_printing_cost_per_sqft = float(round2(request.form.get('gst_printing_cost_per_sqft', 0.0) or 0))
        else:
            profile.gst_printing_cost_per_sqft = profile.printing_cost_per_sqft
        if 'ink_cost_per_sqft' in request.form:
            profile.ink_cost_per_sqft = float(round2(request.form.get('ink_cost_per_sqft', 0.0) or 0))
        # Optional GST Book profile & quote settings
        profile.default_gst_rate = float(round2(request.form.get('default_gst_rate', 18.0) or 18.0))
        if 'gst_company_name' in request.form:
            profile.gst_company_name = request.form.get('gst_company_name', '').strip()
        if 'gst_phone' in request.form:
            profile.gst_phone = request.form.get('gst_phone', '').strip()
        if 'gst_address' in request.form:
            profile.gst_address = request.form.get('gst_address', '').strip()
        if 'gst_state' in request.form:
            profile.gst_state = request.form.get('gst_state', 'Maharashtra').strip()
        if 'gst_invoice_prefix' in request.form:
            profile.gst_invoice_prefix = (request.form.get('gst_invoice_prefix', 'VD-G') or 'VD-G').strip().upper()
        if 'gst_bank_details' in request.form:
            profile.gst_bank_details = request.form.get('gst_bank_details', '').strip()
        if 'non_gst_heading' in request.form:
            profile.non_gst_heading = (request.form.get('non_gst_heading', 'ESTIMATE') or 'ESTIMATE').strip()
        if 'walkin_ca_name' in request.form:
            profile.walkin_ca_name = (request.form.get('walkin_ca_name', 'Walk-in Customer') or 'Walk-in Customer').strip()
            services.get_or_create_walkin_ca_customer()
        if 'quote_heading' in request.form:
            profile.quote_heading = request.form.get('quote_heading', 'QUOTATION / BUDGET ESTIMATE').strip()
        if 'quote_validity_days' in request.form:
            profile.quote_validity_days = max(1, int(request.form.get('quote_validity_days', 15) or 15))
        if 'quote_footer' in request.form:
            profile.quote_footer = request.form.get('quote_footer', '').strip()
        if 'has_brand_toggle' in request.form:
            profile.show_brand_banner = (request.form.get('show_brand_banner') == 'on')

        # Handle optional custom brand header/footer uploads or reset
        import glob
        data_dir = trial_manager.get_data_dir()
        if request.form.get('reset_brand_banners') == '1':
            for p in glob.glob(os.path.join(data_dir, 'brand_*_custom.*')):
                try:
                    os.remove(p)
                except OSError:
                    pass
        for field_name, kind in (('brand_header_file', 'header'), ('brand_footer_file', 'footer')):
            fobj = request.files.get(field_name)
            if fobj and fobj.filename:
                ext = os.path.splitext(fobj.filename)[1].lower()
                if ext in ('.jpg', '.jpeg', '.png', '.webp'):
                    for old in glob.glob(os.path.join(data_dir, f'brand_{kind}_custom.*')):
                        try:
                            os.remove(old)
                        except OSError:
                            pass
                    fobj.save(os.path.join(data_dir, f'brand_{kind}_custom{ext}'))

        profile.require_login = request.form.get('require_login') == 'on'
        profile.external_backup_path = request.form.get('external_backup_path', '').strip()
        services.log_audit("UPDATE_SETTINGS", "CompanyProfile", profile.company_name, f"RequireLogin={profile.require_login}")
        db.session.commit()
        flash("Company Profile & System Settings saved successfully!", "success")
        return redirect(url_for('settings'))

    groups = CustomerGroup.query.all()
    medias = MediaMaster.query.order_by(MediaMaster.category.asc(), MediaMaster.name.asc()).all()
    digital_slabs = DigitalSlabRate.query.all()
    offset_bulk = OffsetBulkRate.query.all()
    designers = Designer.query.all()
    return render_template(
        'settings/settings.html',
        profile=profile,
        groups=groups,
        medias=medias,
        digital_slabs=digital_slabs,
        offset_bulk=offset_bulk,
        designers=designers
    )


@app.route('/brand-asset/<kind>')
def brand_asset(kind):
    """Serves active brand header/footer banner (custom uploaded in AppData or bundled Vrishali default)."""
    path = services.get_brand_banner_path(kind)
    if not path or not os.path.isfile(path):
        return "", 404
    return send_file(path)


# ----------------- AJAX APIS -----------------
@app.route('/api/customers/<int:id>')
def api_customer_details(id):
    cust = Customer.query.get_or_404(id)
    co = services.get_active_company_id()
    summary = services.get_customer_ledger_summary(cust.id, company_id=co)
    other_co = 'CASH' if co == 'GST' else 'GST'
    other_summary = services.get_customer_ledger_summary(cust.id, company_id=other_co)
    group_modifier = cust.group.flex_rate_modifier if cust.group else 0.0
    group_name = cust.group.name if cust.group else "Standard"
    media_rates = {r.media_name: r.custom_rate for r in cust.media_rates}

    return jsonify({
        'id': cust.id,
        'name': cust.name,
        'company_name': cust.company_name,
        'phone': cust.phone,
        'email': cust.email,
        'gstin': cust.gstin,
        'state': cust.state or 'Maharashtra',
        'credit_limit': cust.credit_limit or 0.0,
        'balance': summary.get('total_pending', cust.current_balance),
        'other_book': other_co,
        'other_balance': other_summary.get('total_pending', 0.0),
        'advance_balance': summary.get('advance_balance', 0.0),
        'custom_flex_rate': cust.custom_flex_rate,
        'media_rates': media_rates,
        'group_name': group_name,
        'group_modifier': group_modifier
    })


@app.route('/api/customers/quick-add', methods=['POST'])
def api_quick_add_customer():
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    phone = data.get('phone', '').strip()
    company = data.get('company_name', '').strip()
    gstin = data.get('gstin', '').strip()
    group_id = data.get('group_id')
    custom_rate = data.get('custom_flex_rate')

    if not name or not phone:
        return jsonify({'success': False, 'message': 'Name and Phone are required.'}), 400

    cust = Customer(
        name=name,
        phone=phone,
        company_name=company,
        gstin=gstin,
        dob=_parse_optional_dob(data.get('dob')),
        group_id=int(group_id) if group_id else None,
        custom_flex_rate=float(custom_rate) if custom_rate else None
    )
    db.session.add(cust)
    db.session.commit()

    return jsonify({
        'success': True,
        'customer': {
            'id': cust.id,
            'name': cust.name,
            'phone': cust.phone,
            'balance': 0.0,
            'advance_balance': 0.0,
            'gstin': cust.gstin,
            'custom_flex_rate': cust.custom_flex_rate,
            'media_rates': {}
        }
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000)
