"""
Exact Official Quotation & Tax Invoice PDF Renderer for PRAJAMACH GLOBAL PRIVATE LIMITED.
Matches the official client PDF format:
  - Top-left QUOTATION / TAX INVOICE label + Circular Royal Blue PM / PRAJAMACH emblem
  - Company Header (Name, Address, Mobile, GSTIN, PAN) + Signature Gold Bar (#b8931a)
  - Light grey Qtn No. / Invoice No. & DD/MM/YYYY Date strip
  - Two-column BILL TO & SHIP TO
  - ITEMS | HSN | QTY | PRICE | AMOUNT table with Gold header/footer lines & Indian ₹ commas
  - Total -> Gold bar -> Discount -> Gold bar
  - Left: TERMS AND CONDITIONS + Warranty & Guarantee
  - Right: Taxable Amount, CGST @X%, SGST @X%, Total Amount, Total Amount (in words)
  - Footer: Bank Details | Bordered Paid / Date / Due box | Circular Blue Stamp & Authorised Signatory
"""

import io
import math
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# INDIAN CURRENCY & NUMBER-TO-WORDS HELPERS
# ---------------------------------------------------------------------------

def format_inr(value: Any, space_after_symbol: bool = False) -> str:
    """Format number in Indian Lakh/Crore style with ₹ symbol (e.g. ₹8,30,000 or ₹1,45,000.50)."""
    try:
        num = float(value or 0)
    except (ValueError, TypeError):
        num = 0.0
    neg = num < 0
    num = abs(num)

    # Show decimals only when non-zero paise exist (exact match to client's ₹80,000 / ₹9,44,000 style)
    if abs(num - round(num)) < 0.005:
        int_part = str(int(round(num)))
        dec_part = ""
    else:
        s = f"{num:.2f}"
        int_part, dec_part = s.split(".")
        dec_part = "." + dec_part

    if len(int_part) <= 3:
        grouped = int_part
    else:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        chunks = []
        while len(rest) > 2:
            chunks.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.insert(0, rest)
        grouped = ",".join(chunks) + "," + last3

    sym = "₹ " if space_after_symbol else "₹"
    return f"{'-' if neg else ''}{sym}{grouped}{dec_part}"


_ONES = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digit_words(n: int) -> str:
    if n == 0:
        return ""
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return (_TENS[t] + (" " + _ONES[o] if o else "")).strip()


def _three_digit_words(n: int) -> str:
    h, rem = divmod(n, 100)
    parts = []
    if h:
        parts.append(f"{_ONES[h]} Hundred")
    if rem:
        parts.append(_two_digit_words(rem))
    return " ".join(parts)


def amount_to_indian_words(value: Any) -> str:
    """Convert amount to Indian numbering words (e.g. 944000 -> Nine Lakh Forty Four Thousand Rupees Only)."""
    try:
        num = abs(float(value or 0))
    except (ValueError, TypeError):
        num = 0.0
    rupees = int(round(num)) if abs(num - round(num)) < 0.005 else int(num)
    paise = int(round((num - rupees) * 100)) if abs(num - round(num)) >= 0.005 else 0

    if rupees == 0 and paise == 0:
        return "Zero Rupees Only"

    parts = []
    crore, rem = divmod(rupees, 10_000_000)
    lakh, rem = divmod(rem, 100_000)
    thousand, rem = divmod(rem, 1_000)
    if crore:
        parts.append(f"{_three_digit_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two_digit_words(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two_digit_words(thousand)} Thousand")
    if rem:
        parts.append(_three_digit_words(rem))

    res = " ".join(parts).strip() + " Rupees"
    if paise:
        res += f" and {_two_digit_words(paise)} Paise"
    return res + " Only"


def format_date_dmy(raw: str, sep: str = "/") -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s[:10], fmt).strftime(f"%d{sep}%m{sep}%Y")
        except ValueError:
            continue
    return s


# ---------------------------------------------------------------------------
# FONT & GRAPHICS HELPERS
# ---------------------------------------------------------------------------

def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/calibrib.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _draw_prajamach_emblem(size: int = 230) -> Image.Image:
    """Draw the crisp circular Royal Blue PM / PRAJAMACH winged emblem (supersampled 2x)."""
    sc = 2
    S = size * sc
    img = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)

    cx, cy = S // 2, S // 2
    r = S // 2 - 4 * sc
    blue = (8, 38, 198, 255)
    white = (255, 255, 255, 255)

    # Outer royal blue circle
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=blue)

    # Stylized horizontal white wing stripes left & right
    wing_y = cy - int(r * 0.16)
    for i, (w_len, dy, thick) in enumerate([
        (0.76, -18, 9),
        (0.68, -4, 8),
        (0.56, 10, 7),
        (0.42, 24, 6),
    ]):
        y = wing_y + dy * sc
        th = thick * sc
        # Left wing feather
        x_l_out = cx - int(r * w_len)
        x_l_in = cx - int(r * 0.28)
        d.polygon(
            [(x_l_out, y - th // 2), (x_l_in, y + th // 3), (x_l_in, y + th), (x_l_out + 10 * sc, y + th // 2)],
            fill=white,
        )
        # Right wing feather
        x_r_out = cx + int(r * w_len)
        x_r_in = cx + int(r * 0.28)
        d.polygon(
            [(x_r_out, y - th // 2), (x_r_in, y + th // 3), (x_r_in, y + th), (x_r_out - 10 * sc, y + th // 2)],
            fill=white,
        )

    # Center shield / pill with PM
    prx, pry = int(r * 0.34), int(r * 0.25)
    d.ellipse([cx - prx, wing_y - pry + 4 * sc, cx + prx, wing_y + pry + 4 * sc], fill=blue, outline=white, width=4 * sc)
    f_pm = _load_font(int(r * 0.34), bold=True)
    bb = d.textbbox((0, 0), "PM", font=f_pm)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text((cx - tw / 2 - bb[0], wing_y + 4 * sc - th / 2 - bb[1]), "PM", font=f_pm, fill=white)

    # PRAJAMACH bold text in lower half
    f_brand = _load_font(int(r * 0.255), bold=True)
    bb2 = d.textbbox((0, 0), "PRAJAMACH", font=f_brand)
    tw2, th2 = bb2[2] - bb2[0], bb2[3] - bb2[1]
    d.text((cx - tw2 / 2 - bb2[0], cy + int(r * 0.24) - bb2[1]), "PRAJAMACH", font=f_brand, fill=white)

    return img.resize((size, size), Image.LANCZOS)


def _draw_company_stamp(company_name: str, city: str = "Anantapur", size: int = 215) -> Image.Image:
    """Draw realistic circular blue ink company rubber stamp with curved text & signature flourish."""
    sc = 2
    S = size * sc
    img = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    d = ImageDraw.Draw(img)

    cx, cy = S // 2, S // 2
    ink = (30, 58, 178, 225)

    r_outer = S // 2 - 6 * sc
    r_inner = int(r_outer * 0.68)
    d.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], outline=ink, width=4 * sc)
    d.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner], outline=ink, width=2 * sc)

    # Curved circular ring text around stamp
    ring_text = f" {company_name.title()}  *  {city.title()}  * "
    f_ring = _load_font(int(12.5 * sc), bold=True)
    r_text = (r_outer + r_inner) / 2.0
    n = max(1, len(ring_text))
    step_deg = 360.0 / n
    start_deg = -140.0
    for idx, ch in enumerate(ring_text):
        ang = start_deg + idx * step_deg
        rad = math.radians(ang)
        # Render single character on tiny canvas & rotate tangentially
        c_img = Image.new("RGBA", (40 * sc, 40 * sc), (0, 0, 0, 0))
        cd = ImageDraw.Draw(c_img)
        bb = cd.textbbox((0, 0), ch, font=f_ring)
        cw, chh = bb[2] - bb[0], bb[3] - bb[1]
        cd.text((20 * sc - cw / 2 - bb[0], 20 * sc - chh / 2 - bb[1]), ch, font=f_ring, fill=ink)
        rot = c_img.rotate(-(ang + 90), resample=Image.BICUBIC, expand=True)
        px = int(cx + r_text * math.cos(rad) - rot.width / 2)
        py = int(cy + r_text * math.sin(rad) - rot.height / 2)
        img.alpha_composite(rot, (px, py))

    # Subtle blue authorized signature stroke across center of stamp
    sig_col = (25, 45, 130, 215)
    pts = [
        (cx - int(r_inner * 0.65), cy + int(r_inner * 0.45)),
        (cx - int(r_inner * 0.30), cy - int(r_inner * 0.55)),
        (cx - int(r_inner * 0.05), cy + int(r_inner * 0.25)),
        (cx + int(r_inner * 0.25), cy - int(r_inner * 0.48)),
        (cx + int(r_inner * 0.55), cy + int(r_inner * 0.35)),
    ]
    d.line(pts, fill=sig_col, width=4 * sc, joint="curve")
    d.line(
        [(cx - int(r_inner * 0.72), cy + int(r_inner * 0.05)), (cx + int(r_inner * 0.75), cy - int(r_inner * 0.12))],
        fill=sig_col,
        width=3 * sc,
    )

    return img.resize((size, size), Image.LANCZOS)


def _wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> List[str]:
    out: List[str] = []
    for para in str(text or "").splitlines():
        words = para.split()
        if not words:
            continue
        cur = words[0]
        for w in words[1:]:
            test = cur + " " + w
            if draw.textlength(test, font=font) <= max_w:
                cur = test
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out


# ---------------------------------------------------------------------------
# MAIN A4 QUOTATION / TAX INVOICE RENDERER
# ---------------------------------------------------------------------------

def _load_official_logo(size: int = 230) -> Image.Image:
    """Load the official transparent PRAJAMACH 3D emblem PNG (works in dev & PyInstaller bundle)."""
    candidates = []
    try:
        from config import BUNDLE_DIR
        candidates.append(BUNDLE_DIR / "static" / "icons" / "prajamach_logo.png")
    except Exception:
        pass
    candidates.append(Path(__file__).resolve().parent / "static" / "icons" / "prajamach_logo.png")
    for p in candidates:
        if p.exists():
            try:
                im = Image.open(p).convert("RGBA")
                return im.resize((size, size), Image.LANCZOS)
            except Exception:
                pass
    return _draw_prajamach_emblem(size)


def render_official_document_pages(
    doc_type: str,
    company: Dict[str, Any],
    bill: Dict[str, Any],
    party: Dict[str, Any],
    items: Sequence[Dict[str, Any]],
) -> List[Image.Image]:
    """Render official PRAJAMACH A4 Portrait page(s) at 200 DPI (1654 x 2339 px)."""
    W, H = 1654, 2339
    GOLD = (186, 146, 26)
    GREY_BG = (232, 232, 232)
    LINE_GREY = (205, 205, 205)
    BLACK = (18, 18, 18)
    DARK = (38, 38, 38)
    MUTED = (85, 85, 85)

    # Fonts sized cleanly for 200 DPI A4
    f_doc_tag = _load_font(26, bold=True)
    f_comp = _load_font(54, bold=True)
    f_sub = _load_font(27, bold=False)
    f_meta = _load_font(27, bold=True)
    f_sec_b = _load_font(27, bold=True)
    f_body = _load_font(26, bold=False)
    f_body_b = _load_font(27, bold=True)
    f_tbl_h = _load_font(28, bold=True)
    f_tbl_r = _load_font(27, bold=False)
    f_tot_b = _load_font(29, bold=True)
    f_paid = _load_font(29, bold=True)
    f_sign = _load_font(25, bold=True)

    is_quotation = "QUOT" in doc_type.upper()
    top_label = "QUOTATION" if is_quotation else ("PURCHASE BILL" if "PURCH" in doc_type.upper() else "TAX INVOICE")
    doc_no = bill.get("qtn_no") or bill.get("bill_no") or ""
    doc_no_label = f"Qtn No.:{doc_no}" if is_quotation else f"Invoice No.:{doc_no}"
    doc_date = format_date_dmy(bill.get("qtn_date") or bill.get("bill_date") or "", sep="/")

    comp_name = (company.get("company_name") or "PRAJAMACH GLOBAL PRIVATE LIMITED").upper()
    comp_addr = company.get("address") or ""
    comp_mob = company.get("mobile") or ""
    comp_gst = company.get("gstin") or ""
    comp_pan = company.get("pan") or ""

    # Load official PRAJAMACH logo (identical to client PDF & App Logo)
    logo_img = _load_official_logo(230)

    M = 116  # Horizontal margin (matches sample PDF clean framing)
    R = W - M

    def start_page() -> Tuple[Image.Image, ImageDraw.ImageDraw, int]:
        img = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)

        # 1. Top-left QUOTATION / TAX INVOICE label
        d.text((M + 8, 68), top_label, font=f_doc_tag, fill=BLACK)

        # 2. Circular Blue Emblem + Company Details
        img.paste(logo_img, (M - 24, 118), logo_img)
        hx = M + 250
        d.text((hx, 146), comp_name, font=f_comp, fill=BLACK)
        addr_lines = _wrap_lines(d, comp_addr, f_sub, R - hx)
        ay = 224
        for ln in addr_lines[:2]:
            d.text((hx, ay), ln, font=f_sub, fill=DARK)
            ay += 36

        info_y = max(278, ay + 10)
        d.text((hx, info_y), f"Mobile: {comp_mob}", font=f_sub, fill=DARK)
        if comp_gst:
            d.text((hx + 365, info_y), f"GSTIN: {comp_gst}", font=f_sub, fill=DARK)
        if comp_pan:
            d.text((hx + 835, info_y), f"PAN Number: {comp_pan}", font=f_sub, fill=DARK)

        # 3. Full-width thick Gold horizontal bar
        d.rectangle([0, 380, W, 396], fill=GOLD)

        # 4. Light grey metadata bar (Qtn No / Invoice No + Date)
        d.rectangle([0, 396, W, 492], fill=GREY_BG)
        d.text((M + 4, 430), doc_no_label, font=f_meta, fill=BLACK)
        date_txt = f"Date: {doc_date}"
        dw = d.textlength(date_txt, font=f_meta)
        d.text((R - dw, 430), date_txt, font=f_meta, fill=BLACK)

        # 5. BILL TO & SHIP TO columns
        col1_x = M + 4
        col2_x = W // 2 + 78
        col_w = (W // 2) - M - 40
        by = 508

        bill_label = "BILL TO" if "PURCH" not in doc_type.upper() else "SUPPLIER / VENDOR"
        d.text((col1_x, by), bill_label, font=f_sec_b, fill=BLACK)
        d.text((col2_x, by), "SHIP TO", font=f_sec_b, fill=BLACK)

        py = by + 44
        cust_name = party.get("name") or "-"
        d.text((col1_x, py), cust_name, font=f_body, fill=BLACK)
        cy1 = py + 40
        full_addr = ", ".join([x for x in [party.get("address", ""), party.get("city", "")] if x]).strip()
        for ln in _wrap_lines(d, full_addr, f_body, col_w)[:4]:
            d.text((col1_x, cy1), ln, font=f_body, fill=DARK)
            cy1 += 32
        if party.get("phone"):
            d.text((col1_x, cy1 + 4), f"Mobile: {party.get('phone')}", font=f_body, fill=DARK)
            cy1 += 36
        if party.get("gstin"):
            d.text((col1_x, cy1 + 2), f"GSTIN: {party.get('gstin')}", font=f_body, fill=DARK)
            cy1 += 34

        ship_name = (bill.get("ship_to_name") or "").strip() or cust_name
        ship_addr = (bill.get("ship_to_address") or "").strip() or full_addr
        d.text((col2_x, py), ship_name, font=f_body, fill=BLACK)
        cy2 = py + 40
        for ln in _wrap_lines(d, ship_addr, f_body, R - col2_x)[:4]:
            d.text((col2_x, cy2), ln, font=f_body, fill=DARK)
            cy2 += 32

        tbl_top = max(754, max(cy1, cy2) + 34)

        # 6. Items Table Header bounded by Gold lines
        d.rectangle([0, tbl_top, W, tbl_top + 4], fill=GOLD)
        hdr_y = tbl_top + 18
        d.text((M + 20, hdr_y), "ITEMS", font=f_tbl_h, fill=BLACK)
        d.text((926, hdr_y), "HSN", font=f_tbl_h, fill=BLACK)
        d.text((1084, hdr_y), "QTY", font=f_tbl_h, fill=BLACK)
        d.text((1250, hdr_y), "PRICE", font=f_tbl_h, fill=BLACK)
        amt_hdr_w = d.textlength("AMOUNT", font=f_tbl_h)
        d.text((R - amt_hdr_w, hdr_y), "AMOUNT", font=f_tbl_h, fill=BLACK)
        d.rectangle([0, tbl_top + 66, W, tbl_top + 70], fill=GOLD)

        return img, d, tbl_top + 70

    pages: List[Image.Image] = []
    img, d, cur_y = start_page()

    # Reserve bottom footer space starting at Y = 1540 (matches exact sample spacing)
    SUMMARY_TOP_Y = 1540
    item_list = list(items)

    # Calculate per-item base price & line base amount (pre-GST, matching sample PDF: 2 PCS x ₹80,000 = ₹1,60,000)
    computed_subtotal = 0.0
    for idx, it in enumerate(item_list):
        name_txt = str(it.get("product_name") or "-")
        wrapped_name = _wrap_lines(d, name_txt, f_tbl_r, 760) or ["-"]
        row_h = max(86, 36 + len(wrapped_name) * 34)

        if cur_y + row_h > SUMMARY_TOP_Y - 30:
            pages.append(img)
            img, d, cur_y = start_page()

        qty = float(it.get("quantity") or 0)
        unit = str(it.get("unit_name") or "PCS").strip()
        rate = float(it.get("unit_price") or 0)
        base_amt = round(qty * rate, 2)
        computed_subtotal += base_amt

        text_y = cur_y + (row_h - len(wrapped_name) * 34) // 2
        for li, ln in enumerate(wrapped_name):
            d.text((M + 8, text_y + li * 34), ln, font=f_tbl_r, fill=BLACK)

        mid_y = cur_y + (row_h - 32) // 2
        hsn_txt = str(it.get("hsn_code") or "-")
        qty_txt = f"{qty:g} {unit}".strip()
        price_txt = format_inr(rate)
        amt_txt = format_inr(base_amt)

        d.text((926, mid_y), hsn_txt, font=f_tbl_r, fill=DARK)
        d.text((1062, mid_y), qty_txt, font=f_tbl_r, fill=DARK)
        pw = d.textlength(price_txt, font=f_tbl_r)
        d.text((1330 - pw, mid_y), price_txt, font=f_tbl_r, fill=DARK)
        aw = d.textlength(amt_txt, font=f_tbl_r)
        d.text((R - aw, mid_y), amt_txt, font=f_tbl_r, fill=DARK)

        cur_y += row_h
        d.line([(0, cur_y), (W, cur_y)], fill=LINE_GREY, width=2)

    # -----------------------------------------------------------------------
    # SUMMARY, TAXES, TERMS, BANK DETAILS, PAID/DUE BOX & STAMP (EXACT LAYOUT)
    # -----------------------------------------------------------------------
    subtotal = float(bill.get("subtotal") or computed_subtotal)
    discount = float(bill.get("discount") or 0)
    taxable = float(bill.get("taxable_amount") if bill.get("taxable_amount") is not None else max(0.0, subtotal - discount))
    tax_total = float(bill.get("tax_amount") or 0)
    grand_total = float(bill.get("total_amount") or round(taxable + tax_total, 2))
    paid_amt = float(bill.get("paid_amount") or 0)
    due_amt = max(0.0, round(grand_total - paid_amt, 2))

    # Derive effective GST rate label for CGST/SGST split (e.g. 18% -> CGST @9% & SGST @9%)
    if taxable > 0 and tax_total > 0:
        eff_gst = round((tax_total / taxable) * 100.0, 2)
    else:
        rates = [float(it.get("gst_rate") or 0) for it in item_list]
        eff_gst = rates[0] if rates else 18.0
    half_rate = eff_gst / 2.0
    half_rate_str = f"{half_rate:g}%"
    cgst_amt = round(tax_total / 2.0, 2)
    sgst_amt = round(tax_total - cgst_amt, 2)

    sy = max(SUMMARY_TOP_Y, cur_y + 30)
    if sy > 1580:
        pages.append(img)
        img, d, _ = start_page()
        sy = SUMMARY_TOP_Y

    lbl_right_x = 1350

    def draw_right_pair(y_pos: int, label: str, val_str: str, bold: bool = True, val_bold: bool = True):
        fl = f_tot_b if bold else f_body
        fv = f_tot_b if val_bold else f_body
        lw = d.textlength(label, font=fl)
        vw = d.textlength(val_str, font=fv)
        d.text((lbl_right_x - lw, y_pos), label, font=fl, fill=BLACK)
        d.text((R - vw, y_pos), val_str, font=fv, fill=BLACK)

    # Row 1: Total (above Gold bar)
    draw_right_pair(sy, "Total", format_inr(subtotal), bold=True, val_bold=True)
    d.rectangle([0, sy + 44, W, sy + 48], fill=GOLD)

    # Row 2: Discount (between Gold bars)
    draw_right_pair(sy + 62, "Discount", format_inr(discount), bold=True, val_bold=True)
    d.rectangle([0, sy + 108, W, sy + 112], fill=GOLD)

    # Below 2nd Gold bar: Left = Terms & Warranty, Right = Taxable / CGST / SGST / Total / Words
    ty = sy + 130
    terms_txt = (bill.get("terms") or "").strip() or company.get("default_terms") or "1. No Exchange or Returns.\n2. All disputes are subject to Anantapur jurisdiction only"
    warranty_txt = (bill.get("warranty") or "").strip() or company.get("default_warranty") or "- 1 Year Guarantee & 5 Years Warranty"

    d.text((M + 4, ty), "TERMS AND CONDITIONS", font=f_sec_b, fill=BLACK)
    ly = ty + 40
    for ln in _wrap_lines(d, terms_txt, f_body, 830)[:5]:
        d.text((M + 4, ly), ln, font=f_body, fill=DARK)
        ly += 34

    ly += 18
    d.text((M + 4, ly), "Warranty & Guarantee", font=f_sec_b, fill=BLACK)
    ly += 40
    for ln in _wrap_lines(d, warranty_txt, f_body, 830)[:3]:
        d.text((M + 4, ly), ln, font=f_body, fill=DARK)
        ly += 34

    # Right Tax Summary
    ry = ty
    draw_right_pair(ry, "Taxable Amount", format_inr(taxable), bold=True, val_bold=False)
    ry += 40
    draw_right_pair(ry, f"CGST @{half_rate_str}", format_inr(cgst_amt), bold=True, val_bold=False)
    ry += 38
    draw_right_pair(ry, f"SGST @{half_rate_str}", format_inr(sgst_amt), bold=True, val_bold=False)
    ry += 40

    # Total Amount bounded by thin black lines
    d.line([(1060, ry), (R, ry)], fill=BLACK, width=2)
    ry += 12
    draw_right_pair(ry, "Total Amount", format_inr(grand_total), bold=True, val_bold=True)
    ry += 46
    d.line([(1060, ry), (R, ry)], fill=BLACK, width=2)

    # Total Amount (in words)
    ry += 24
    w_hdr = "Total Amount (in words)"
    d.text((R - d.textlength(w_hdr, font=f_body_b), ry), w_hdr, font=f_body_b, fill=BLACK)
    ry += 36
    words_txt = amount_to_indian_words(grand_total)
    for wln in _wrap_lines(d, words_txt, f_body, 660)[:2]:
        d.text((R - d.textlength(wln, font=f_body), ry), wln, font=f_body, fill=DARK)
        ry += 32

    # -----------------------------------------------------------------------
    # BOTTOM 3-COLUMN FOOTER: BANK DETAILS | PAID/DUE BOX | STAMP + SIGNATORY
    # -----------------------------------------------------------------------
    fy = max(1950, ly + 45)
    if fy > 2020:
        fy = 1975

    # Column 1: Bank Details
    d.text((M + 4, fy), "Bank Details:", font=f_sec_b, fill=BLACK)
    bank_lines = [
        f"Name: {company.get('bank_holder', 'Prajamach Global Private Limited')}",
        f"Acc.No: {company.get('bank_acc', '4148965634')}",
        f"IFSC: {company.get('bank_ifsc', 'KKBK0007814')}",
        f"Bank: {company.get('bank_name', 'Kotak Mahindra Bank')}",
        f"Branch: {company.get('bank_branch', 'Ramchandra Nagar, Anantapur.')}",
    ]
    by_b = fy + 38
    for bln in bank_lines:
        d.text((M + 4, by_b), bln, font=f_body, fill=DARK)
        by_b += 36

    # Column 2: Bordered Paid / Date / Due Box
    bx1, by1, bx2, by2 = 944, fy + 20, 1246, fy + 194
    d.rectangle([bx1, by1, bx2, by2], outline=BLACK, width=3)
    paid_date_str = format_date_dmy(bill.get("paid_date") or bill.get("qtn_date") or bill.get("bill_date") or "", sep="-")
    d.text((bx1 + 22, by1 + 14), f"Paid : {format_inr(paid_amt, space_after_symbol=True)}", font=f_paid, fill=BLACK)
    d.text((bx1 + 22, by1 + 54), f"Date : {paid_date_str}", font=f_paid, fill=BLACK)
    d.text((bx1 + 22, by1 + 128), f"Due : {format_inr(due_amt, space_after_symbol=True)}", font=f_paid, fill=BLACK)

    # Column 3: Blank signing area + Authorised Signatory (no printed stamp shape)
    sig_y1 = fy + 210
    s1 = "AUTHORISED SIGNATORY FOR"
    s2 = comp_name
    d.text((R - d.textlength(s1, font=f_sign), sig_y1), s1, font=f_sign, fill=BLACK)
    d.text((R - d.textlength(s2, font=f_body), sig_y1 + 32), s2, font=f_body, fill=DARK)

    pages.append(img)
    return pages


def build_official_invoice_pdf(
    doc_type: str,
    company: Dict[str, Any],
    bill: Dict[str, Any],
    party: Dict[str, Any],
    items: Sequence[Dict[str, Any]],
) -> io.BytesIO:
    """Return a crisp 200 DPI A4 PDF BytesIO in the exact PRAJAMACH Quotation/Invoice format."""
    pages = render_official_document_pages(doc_type, company, bill, party, items)
    buf = io.BytesIO()
    if len(pages) == 1:
        pages[0].save(buf, format="PDF", resolution=200.0)
    else:
        pages[0].save(buf, format="PDF", resolution=200.0, save_all=True, append_images=pages[1:])
    buf.seek(0)
    return buf
