import csv
import io
from datetime import datetime, date, timedelta


def today_str() -> str:
    return date.today().strftime("%Y-%m-%d")


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def format_inr(amount) -> str:
    """Format number in Indian numbering system, e.g. 1,25,450.00"""
    try:
        val = float(amount or 0)
    except (TypeError, ValueError):
        val = 0.0
    negative = val < 0
    val = abs(val)
    integer_part, dec_part = f"{val:.2f}".split(".")
    if len(integer_part) > 3:
        last3 = integer_part[-3:]
        rest = integer_part[:-3]
        parts = []
        while len(rest) > 2:
            parts.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.append(rest)
        parts.reverse()
        formatted = ",".join(parts) + "," + last3
    else:
        formatted = integer_part
    prefix = "-" if negative else ""
    return f"{prefix}₹{formatted}.{dec_part}"


def format_date_display(date_str: str) -> str:
    if not date_str:
        return "-"
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
        return dt.strftime("%d %b %Y")
    except Exception:
        return date_str


def format_expiry_display(exp_str: str) -> str:
    if not exp_str:
        return "-"
    try:
        if len(exp_str) == 7:
            dt = datetime.strptime(exp_str, "%Y-%m")
            return dt.strftime("%b %Y")
        dt = datetime.strptime(exp_str[:10], "%Y-%m-%d")
        return dt.strftime("%b %Y")
    except Exception:
        return exp_str


def format_expiry_mmyy(exp_str: str) -> str:
    """Format YYYY-MM or YYYY-MM-DD as MM/YY (e.g., 06/28) matching physical pharma invoices."""
    if not exp_str:
        return "-"
    try:
        if len(exp_str) == 7:
            dt = datetime.strptime(exp_str, "%Y-%m")
            return dt.strftime("%m/%y")
        dt = datetime.strptime(exp_str[:10], "%Y-%m-%d")
        return dt.strftime("%m/%y")
    except Exception:
        return exp_str


def format_qty_num(val) -> str:
    """Format qty cleanly: 3 -> '3', 0.9 -> '0.9', 2.5 -> '2.5'."""
    try:
        f = round(float(val or 0), 3)
        if abs(f - round(f)) < 1e-6:
            return str(int(round(f)))
        return f"{f:g}"
    except Exception:
        return str(val or 0)


def normalize_expiry_ym(raw: str) -> str:
    """Convert MM/YY, MM-YYYY, MM/YYYY, or YYYY-MM into YYYY-MM."""
    s = (raw or "").strip()
    if not s:
        return ""
    s_clean = s.replace("/", "-")
    parts = s_clean.split("-")
    if len(parts) == 2:
        a, b = parts[0].strip(), parts[1].strip()
        if len(a) == 4 and a.isdigit() and b.isdigit():
            return f"{int(a):04d}-{int(b):02d}"
        if a.isdigit() and b.isdigit():
            m = int(a)
            y = int(b)
            if y < 100:
                y += 2000
            if 1 <= m <= 12:
                return f"{y:04d}-{m:02d}"
    return s


def expiry_status(exp_str: str, alert_days: int = 90) -> str:
    """Return 'expired', 'expiring', or 'ok' based on YYYY-MM or YYYY-MM-DD."""
    if not exp_str:
        return "ok"
    try:
        if len(exp_str) == 7:
            year, month = map(int, exp_str.split("-"))
            # Last day of that expiry month
            if month == 12:
                exp_date = date(year, 12, 31)
            else:
                exp_date = date(year, month + 1, 1) - timedelta(days=1)
        else:
            exp_date = datetime.strptime(exp_str[:10], "%Y-%m-%d").date()
        today = date.today()
        if exp_date < today:
            return "expired"
        if exp_date <= today + timedelta(days=alert_days):
            return "expiring"
        return "ok"
    except Exception:
        return "ok"


def days_to_expiry(exp_str: str):
    if not exp_str:
        return None
    try:
        if len(exp_str) == 7:
            year, month = map(int, exp_str.split("-"))
            if month == 12:
                exp_date = date(year, 12, 31)
            else:
                exp_date = date(year, month + 1, 1) - timedelta(days=1)
        else:
            exp_date = datetime.strptime(exp_str[:10], "%Y-%m-%d").date()
        return (exp_date - date.today()).days
    except Exception:
        return None


def amount_to_words_inr(amount) -> str:
    """Convert numeric amount to Indian Rupees in words."""
    try:
        val = round(float(amount or 0), 2)
    except (TypeError, ValueError):
        return "Zero Rupees Only"

    ones = [
        "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen",
    ]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def two_digits(n: int) -> str:
        if n < 20:
            return ones[n]
        return (tens[n // 10] + (" " + ones[n % 10] if n % 10 else "")).strip()

    def three_digits(n: int) -> str:
        if n < 100:
            return two_digits(n)
        rem = n % 100
        return ones[n // 100] + " Hundred" + (" " + two_digits(rem) if rem else "")

    rupees = int(val)
    paise = int(round((val - rupees) * 100))

    if rupees == 0 and paise == 0:
        return "Zero Rupees Only"

    parts = []
    crore = rupees // 10000000
    rupees %= 10000000
    lakh = rupees // 100000
    rupees %= 100000
    thousand = rupees // 1000
    rupees %= 1000

    if crore:
        parts.append(three_digits(crore) + " Crore")
    if lakh:
        parts.append(two_digits(lakh) + " Lakh")
    if thousand:
        parts.append(two_digits(thousand) + " Thousand")
    if rupees:
        parts.append(three_digits(rupees))

    words = " ".join(parts).strip()
    if words:
        words = f"Rupees {words}"
    if paise:
        paise_words = two_digits(paise)
        words = f"{words} and {paise_words} Paise" if words else f"{paise_words} Paise"
    return f"{words} Only"


def rows_to_csv_bytes(headers, rows) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for r in rows:
        writer.writerow(r)
    return buf.getvalue().encode("utf-8-sig")
