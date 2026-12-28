import os, sys, io, shutil, sqlite3, threading, webbrowser
from datetime import datetime, date
from flask import Flask, g, render_template, request, redirect, url_for, flash, abort, send_file

BASE = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(BASE, "mahala.db")
BACKUP_DIR = os.path.join(BASE, "backups")
DEMO_MODE = False
app = Flask(__name__, template_folder=os.path.join(RESOURCE_DIR, "templates"))
app.secret_key = "mahala-enterprises-local"
TEAMS = ["Team 1", "Team 2", "Team 3", "Team 4"]
BONUS_MIN_Q, DAILY_TARGET_Q = 1300, 11

# field = (col, label, type, options)  types: text number date select fk
ENT = {
    "collections": dict(title="Daily Field Collection", icon="🌾", fields=[
        ("cdate", "Date", "date", None), ("team", "Team", "select", TEAMS),
        ("farmer", "Kisan", "fk", ("farmers", "name", "name")), ("quintal", "Quintal", "number", None),
        ("basis", "Pricing", "select", ["Rate per Quintal", "Lumpsum"]), ("rate", "Rate ₹/Qtl (0-100)", "number", None),
        ("lumpsum", "Lumpsum ₹", "number", None), ("paid", "Paid ₹", "number", None)],
        calc=[("amount", "Amount ₹", "number"), ("balance", "Balance Due ₹", "number"), ("status", "Status", "text")]),
    "attendance": dict(title="Attendance & Wages", icon="📝", fields=[
        ("adate", "Date", "date", None), ("team", "Team", "select", TEAMS),
        ("worker", "Worker", "fk", ("workers", "code", "code||' — '||name")),
        ("present", "Attendance", "select", ["Present", "Absent"]), ("allowance", "Daily Kharcha ₹", "number", None),
        ("advance", "Advance ₹", "number", None)],
        calc=[("wage", "Wage ₹", "number"), ("net", "Net ₹", "number")]),
    "operations": dict(title="Daily Operations", icon="⛽", fields=[
        ("odate", "Date", "date", None), ("team", "Team", "select", TEAMS),
        ("tractor", "Tractor", "fk", ("equipment", "code", "code", "etype='Tractor'")),
        ("cutter", "Cutter", "fk", ("equipment", "code", "code", "etype='Cutter'")),
        ("diesel_ltr", "Diesel (Ltr)", "number", None), ("diesel_cost", "Diesel Cost ₹", "number", None),
        ("repair_cost", "Repair/Sharpening ₹", "number", None)], calc=[]),
    "sales": dict(title="Sales & Buyers", icon="🚚", fields=[
        ("sdate", "Date", "date", None), ("buyer", "Buyer / Plant", "text", None), ("vehicle_no", "Vehicle No.", "text", None),
        ("net_weight_q", "Dharmkanta Net (Qtl)", "number", None), ("rate", "Selling Rate ₹/Qtl", "number", None),
        ("loader_charge", "Loader ₹", "number", None), ("transport_charge", "Transport ₹", "number", None)],
        calc=[("revenue", "Revenue ₹", "number")]),
    "stock": dict(title="Stock & Drying Loss", icon="📦", fields=[
        ("sdate", "Date", "date", None), ("opening", "Opening (Qtl)", "number", None), ("added", "Collection Added", "number", None),
        ("dispatched", "Dispatched", "number", None), ("moisture_loss", "Moisture Loss", "number", None)],
        calc=[("closing", "Closing Rollover", "number")]),
    "capex": dict(title="CapEx & Long-Term", icon="🛠️", fields=[
        ("cdate", "Date", "date", None), ("item", "Item", "text", None), ("cost", "Cost ₹", "number", None),
        ("life_months", "Expected Life (months)", "number", None)], calc=[("monthly_share", "Monthly Share ₹", "number")]),
    "farmers": dict(title="Farmer Master", icon="👤", fields=[
        ("name", "Naam", "text", None), ("village", "Gaon", "text", None), ("phone", "Phone", "text", None)], calc=[]),
    "workers": dict(title="Worker Master", icon="👷", fields=[
        ("code", "Worker ID (WK-01)", "text", None), ("name", "Naam", "text", None),
        ("role", "Role", "select", ["Cutter Operator", "Tractor Driver", "Labour", "Loader", "Supervisor"]),
        ("daily_wage", "Daily Wage ₹", "number", None)], calc=[]),
    "equipment": dict(title="Equipment Master", icon="🚜", fields=[
        ("code", "Equipment ID (TR-01)", "text", None), ("etype", "Type", "select", ["Tractor", "Cutter", "Trolley", "Loader"]),
        ("name", "Naam / Model", "text", None), ("details", "Details", "text", None)], calc=[]),
}
UNIQUE = {"workers": "code", "equipment": "code"}


def cols(name):
    e = ENT[name]
    return [f[0] for f in e["fields"]] + [c[0] for c in e["calc"]]


def ensure_seed_db():
    if not os.path.exists(DB):
        bundled = os.path.join(RESOURCE_DIR, "seed_mahala.db")
        if os.path.exists(bundled):
            shutil.copy2(bundled, DB)


def init_db():
    ensure_seed_db()
    c = sqlite3.connect(DB)
    for n, e in ENT.items():
        defs = ["id INTEGER PRIMARY KEY"]
        for f in e["fields"]:
            defs.append(f"{f[0]} {'REAL DEFAULT 0' if f[2]=='number' else 'TEXT'}" + (" UNIQUE" if UNIQUE.get(n) == f[0] else ""))
        for k in e["calc"]:
            defs.append(f"{k[0]} {'REAL DEFAULT 0' if k[2]=='number' else 'TEXT'}")
        c.execute(f"CREATE TABLE IF NOT EXISTS {n}({','.join(defs)})")
    c.commit(); c.close()


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def _close(_):
    x = g.pop("db", None)
    if x: x.close()


@app.before_request
def _check_demo_trial():
    if not DEMO_MODE or request.endpoint in ("shutdown", "ping"):
        return
    import trial
    info = trial.check_trial(DB)
    g.trial = info
    if info["expired"]:
        return render_template("expired.html", info=info), 403


@app.route("/_ping")
def ping():
    return "MAHALA_DEMO" if DEMO_MODE else "MAHALA_FULL"


@app.context_processor
def inject():
    return dict(
        ENT=ENT,
        today=date.today().isoformat(),
        DEMO_MODE=DEMO_MODE,
        trial=getattr(g, "trial", None),
        IS_FROZEN=getattr(sys, "frozen", False),
    )


@app.template_filter("n")
def fmt(v):
    try: return f"{float(v):,.2f}".rstrip("0").rstrip(".")
    except Exception: return v if v is not None else ""


def num(v):
    try: return float(v or 0)
    except ValueError: return 0.0


def compute(name, v):
    if name == "collections":
        amt = num(v["quintal"]) * num(v["rate"]) if v["basis"].startswith("Rate") else num(v["lumpsum"])
        paid = num(v["paid"]); v["amount"] = amt; v["balance"] = amt - paid
        v["status"] = "Paid" if amt > 0 and paid >= amt else ("Partial" if paid > 0 else "Pending")
    elif name == "attendance":
        w = db().execute("SELECT daily_wage FROM workers WHERE code=?", (v["worker"],)).fetchone()
        v["wage"] = (w[0] if w else 0) if v["present"] == "Present" else 0
        v["net"] = v["wage"] + num(v["allowance"]) - num(v["advance"])
    elif name == "sales":
        v["revenue"] = num(v["net_weight_q"]) * num(v["rate"])
    elif name == "stock":
        v["closing"] = num(v["opening"]) + num(v["added"]) - num(v["dispatched"]) - num(v["moisture_loss"])
    elif name == "capex":
        v["monthly_share"] = num(v["cost"]) / max(num(v["life_months"]), 1)


def fk_options(opt):
    t, v, l = opt[:3]; w = opt[3] if len(opt) > 3 else "1=1"
    return [(r[0], r[1]) for r in db().execute(f"SELECT {v},{l} FROM {t} WHERE {w} ORDER BY 2")]


def get_ent(name):
    if name not in ENT: abort(404)
    return ENT[name]


# ---------- exports ----------
def export(title, headers, rows, fmt):
    buf = io.BytesIO(); fn = f"{title.replace(' ', '_')}_{datetime.now():%Y%m%d_%H%M}"
    if fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook(); ws = wb.active; ws.title = title[:30]; ws.append(headers)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="16386B")
        for r in rows: ws.append(list(r))
        for i, h in enumerate(headers, 1): ws.column_dimensions[chr(64 + i) if i < 27 else "AA"].width = max(14, len(str(h)) + 4)
        wb.save(buf); mime, ext = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    else:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if len(headers) > 6 else A4, leftMargin=24, rightMargin=24)
        t = Table([headers] + [[("" if x is None else (fmt_n(x))) for x in r] for r in rows], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16386B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("GRID", (0, 0), (-1, -1), .4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EEF4FC")])]))
        st = getSampleStyleSheet()
        doc.build([Paragraph("Mahala Enterprises — " + title, st["Title"]), Paragraph(f"Printed: {datetime.now():%d-%m-%Y %H:%M}", st["Normal"]), Spacer(1, 10), t])
        mime, ext = "application/pdf", "pdf"
    buf.seek(0)
    return send_file(buf, mimetype=mime, as_attachment=True, download_name=f"{fn}.{ext}")


def fmt_n(x):
    return fmt(x) if isinstance(x, (int, float)) else str(x)


# ---------- dashboard ----------
@app.route("/")
def dashboard():
    d = db(); month = request.args.get("month") or date.today().strftime("%Y-%m"); like = month + "%"
    q = lambda sql, *a: d.execute(sql, a).fetchone()[0] or 0
    teams = []
    for t in TEAMS:
        tq = q("SELECT SUM(quintal) FROM collections WHERE team=? AND cdate LIKE ?", t, like)
        days = q("SELECT COUNT(*) FROM attendance WHERE team=? AND present='Present' AND adate LIKE ?", t, like)
        teams.append(dict(name=t, q=tq, days=days, avg=(tq / days if days else 0), ok=tq >= BONUS_MIN_Q))
    y, m = map(int, month.split("-")); end = f"{y}-{m:02d}-31"
    capex = sum(r["monthly_share"] for r in d.execute("SELECT * FROM capex WHERE cdate<=?", (end,)).fetchall()
                if (y * 12 + m) - (int(r["cdate"][:4]) * 12 + int(r["cdate"][5:7])) < max(r["life_months"], 1))
    P = dict(revenue=q("SELECT SUM(revenue) FROM sales WHERE sdate LIKE ?", like),
             farmer=q("SELECT SUM(amount) FROM collections WHERE cdate LIKE ?", like),
             wages=q("SELECT SUM(wage) FROM attendance WHERE adate LIKE ?", like),
             diesel=q("SELECT SUM(diesel_cost) FROM operations WHERE odate LIKE ?", like),
             repair=q("SELECT SUM(repair_cost) FROM operations WHERE odate LIKE ?", like), capex=capex,
             loader=q("SELECT SUM(loader_charge+transport_charge) FROM sales WHERE sdate LIKE ?", like))
    P["cost"] = sum(P[k] for k in ("farmer", "wages", "diesel", "repair", "capex", "loader")); P["net"] = P["revenue"] - P["cost"]
    S = dict(pending=q("SELECT SUM(balance) FROM collections"), loss=q("SELECT SUM(moisture_loss) FROM stock WHERE sdate LIKE ?", like),
             closing=(d.execute("SELECT closing FROM stock ORDER BY sdate DESC,id DESC LIMIT 1").fetchone() or [0])[0],
             collected=sum(t["q"] for t in teams))
    return render_template("dashboard.html", month=month, teams=teams, P=P, S=S, bonus=BONUS_MIN_Q, target=DAILY_TARGET_Q)


# ---------- generic CRUD ----------
@app.route("/m/<name>")
def lst(name):
    e = get_ent(name); rows = db().execute(f"SELECT * FROM {name} ORDER BY id DESC").fetchall()
    heads = [f[1] for f in e["fields"]] + [c[1] for c in e["calc"]]
    if request.args.get("fmt"):
        return export(e["title"], heads, [[r[c] for c in cols(name)] for r in rows], request.args["fmt"])
    return render_template("master_list.html", name=name, e=e, rows=rows, cols=cols(name), heads=heads)


@app.route("/m/<name>/new", methods=["GET", "POST"])
@app.route("/m/<name>/<int:rid>", methods=["GET", "POST"])
def form(name, rid=None):
    e = get_ent(name); d = db()
    row = d.execute(f"SELECT * FROM {name} WHERE id=?", (rid,)).fetchone() if rid else None
    if request.method == "POST":
        v = {f[0]: request.form.get(f[0], "").strip() for f in e["fields"]}
        for f in e["fields"]:
            if f[2] == "number": v[f[0]] = num(v[f[0]])
        compute(name, v); cs = cols(name)
        try:
            if rid: d.execute(f"UPDATE {name} SET " + ",".join(c + "=?" for c in cs) + " WHERE id=?", [v[c] for c in cs] + [rid])
            else: d.execute(f"INSERT INTO {name}({','.join(cs)}) VALUES({','.join('?'*len(cs))})", [v[c] for c in cs])
            d.commit(); flash("Save ho gaya ✔", "ok")
            return redirect(url_for("form", name=name) if request.form.get("again") else url_for("lst", name=name))
        except sqlite3.IntegrityError:
            flash("Yeh ID pehle se hai.", "err")
    opts = {f[0]: fk_options(f[3]) for f in e["fields"] if f[2] == "fk"}
    defaults = {}
    if name == "stock" and not row:
        r = d.execute("SELECT closing FROM stock ORDER BY sdate DESC,id DESC LIMIT 1").fetchone(); defaults["opening"] = r[0] if r else 0
    return render_template("master_form.html", name=name, e=e, row=row, opts=opts, defaults=defaults)


@app.route("/m/<name>/<int:rid>/delete", methods=["POST"])
def delete(name, rid):
    get_ent(name); db().execute(f"DELETE FROM {name} WHERE id=?", (rid,)); db().commit(); flash("Delete ho gaya", "ok")
    return redirect(url_for("lst", name=name))


# ---------- printable filter report ----------
@app.route("/report")
def report():
    d = db(); cat = request.args.get("cat", "Farmer"); nm = request.args.get("name", "")
    s = request.args.get("start") or date.today().replace(day=1).isoformat(); en = request.args.get("end") or date.today().isoformat()
    spec = {"Farmer": ("collections", "cdate", "farmer", ["cdate", "team", "quintal", "basis", "rate", "amount", "paid", "balance", "status"]),
            "Worker": ("attendance", "adate", "worker", ["adate", "team", "present", "wage", "allowance", "advance", "net"]),
            "Team": ("collections", "cdate", "team", ["cdate", "farmer", "quintal", "amount", "status"]),
            "Tractor": ("operations", "odate", "tractor", ["odate", "team", "cutter", "diesel_ltr", "diesel_cost", "repair_cost"])}
    t, dc, fc, cl = spec[cat]; rows = []
    if nm:
        rows = d.execute(f"SELECT {','.join(cl)} FROM {t} WHERE {fc}=? AND {dc}>=? AND {dc}<=? ORDER BY {dc}", (nm, s, en)).fetchall()
    lab = {c: l for f in ENT[t]["fields"] + [(k[0], k[1]) for k in ENT[t]["calc"]] for c, l in [(f[0], f[1])]}
    heads = [lab[c] for c in cl]; title = f"{cat} Report - {nm} ({s} to {en})"
    if request.args.get("fmt") and rows: return export(title, heads, [list(r) for r in rows], request.args["fmt"])
    names = {"Farmer": fk_options(ENT["collections"]["fields"][2][3]), "Worker": fk_options(ENT["attendance"]["fields"][2][3]),
             "Team": [(x, x) for x in TEAMS], "Tractor": fk_options(("equipment", "code", "code", "etype='Tractor'"))}
    sums = [sum(r[i] for r in rows) if rows and isinstance(rows[0][i], (int, float)) else "" for i in range(len(cl))]
    return render_template("report.html", cat=cat, nm=nm, s=s, en=en, heads=heads, rows=rows, names=names, sums=sums, title=title)


@app.route("/backup")
def backup():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    dest = os.path.join(BACKUP_DIR, f"mahala_{datetime.now():%Y%m%d_%H%M%S}.db")
    src = sqlite3.connect(DB); out = sqlite3.connect(dest); src.backup(out); out.close(); src.close()
    flash("Backup ban gaya: " + dest, "ok")
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/shutdown", methods=["POST"])
def shutdown():
    if not (getattr(sys, "frozen", False) or DEMO_MODE):
        abort(403)
    threading.Timer(0.4, lambda: os._exit(0)).start()
    return """<!doctype html><html lang="hi"><head><meta charset="utf-8"><title>Closed</title>
    <style>body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
    font-family:'Segoe UI',Arial,sans-serif;background:#0f284e;color:#fff;text-align:center}
    .c{background:#fff;color:#0f223d;padding:28px 34px;border-radius:14px;box-shadow:0 16px 40px rgba(0,0,0,.35)}
    h2{margin:0 0 8px;color:#0f284e}p{margin:0;color:#5c7291;font-size:14px}</style></head>
    <body><div class="c"><h2>✅ Mahala Enterprises Band Ho Gaya</h2>
    <p>Aap ab is browser tab ko close kar sakte hain.</p></div></body></html>"""


if __name__ == "__main__":
    init_db()
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    from waitress import serve
    serve(app, host="127.0.0.1", port=5000)
