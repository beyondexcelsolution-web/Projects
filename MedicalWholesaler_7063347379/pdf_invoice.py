"""
GST Invoice PDF Generator + Windows Clipboard PDF Attachment & WhatsApp Cloud API Sender.
Generates an exact bordered GST Invoice PDF matching `.pharma-bill` so invoices can be
attached directly to WhatsApp (auto-sent via Meta Cloud API, or copied as a real .pdf
file onto Windows Clipboard for instant Ctrl+V paste with zero folder-save popups).
"""

import base64
import io
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import quote

import qrcode
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from utils import format_date_display, format_expiry_mmyy, format_qty_num


def normalize_wa_digits(raw: str) -> str:
    digits = re.sub(r"\D", "", str(raw or ""))
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits
    return digits if len(digits) >= 11 else ""


def _build_qr_image_reader(company: dict):
    custom_qr = (company or {}).get("qr_image", "").strip()
    if custom_qr and custom_qr.startswith("data:image/") and "," in custom_qr and "svg" not in custom_qr.split(",")[0].lower():
        try:
            raw = base64.b64decode(custom_qr.split(",", 1)[1])
            pil_img = Image.open(io.BytesIO(raw)).convert("RGB")
            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            buf.seek(0)
            return ImageReader(buf)
        except Exception:
            pass
    upi = (company or {}).get("upi_id", "").strip() or "medicalwholesale@hdfcbank"
    cname = (company or {}).get("company_name", "Medical Wholesaler").strip()
    payload = f"upi://pay?pa={quote(upi)}&pn={quote(cname)}&cu=INR"
    qr = qrcode.QRCode(border=1, box_size=6)
    qr.add_data(payload)
    qr.make(fit=True)
    pil_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def build_sale_invoice_pdf_bytes(bundle: dict, company: dict, cust_fin: dict = None) -> bytes:
    """Render exact bordered GST Invoice matching `.pharma-bill` to A4 PDF bytes."""
    sale = dict(bundle["sale"])
    items = [dict(it) for it in bundle["items"]]
    gst_summary = bundle["gst_summary"]
    words = bundle.get("words", "")
    cust_fin = cust_fin or {}

    buf = io.BytesIO()
    W, H = A4  # 595.27 x 841.89 pt
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"GST Invoice {sale.get('invoice_no', '')}")

    M = 18
    BW = W - 2 * M
    BORDER_CLR = colors.HexColor("#0F172A")
    SHADE_CLR = colors.HexColor("#F8FAFC")
    HDR_CLR = colors.HexColor("#F1F5F9")

    row_h = 15
    min_rows = max(len(items), 4)
    items_block_h = 16 + min_rows * row_h + 4
    box_h = 20 + 82 + items_block_h + 108 + 34
    top_y = H - M
    bot_y = max(M + 20, top_y - box_h)

    # Outer border
    c.setStrokeColor(BORDER_CLR)
    c.setLineWidth(1.2)
    c.rect(M, bot_y, BW, top_y - bot_y)

    # 1. Top Strip
    y = top_y - 20
    c.setFillColor(SHADE_CLR)
    c.rect(M + 0.6, y, BW - 1.2, 20, stroke=0, fill=1)
    c.setFillColor(BORDER_CLR)
    c.setLineWidth(0.9)
    c.line(M, y, M + BW, y)
    c.setFont("Helvetica-Bold", 8.5)
    mode_lbl = "CASH" if (sale.get("payment_status") == "PAID" and sale.get("payment_mode") == "Cash") else "CREDIT"
    c.drawString(M + 8, y + 6.5, mode_lbl)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(W / 2, y + 6, "GST INVOICE")
    c.setFont("Helvetica-Bold", 8.5)
    c.drawRightString(M + BW - 8, y + 6.5, bundle.get("copy_label", "ORIGINAL"))

    # 2. Party & Seller Row
    party_top = y
    party_bot = y - 82
    split_x = M + BW * 0.54
    c.line(split_x, party_bot, split_x, party_top)
    c.line(M, party_bot, M + BW, party_bot)

    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(M + 7, party_top - 14, (company.get("company_name") or "MEDICAL WHOLESALER MANAGEMENT").upper()[:42])
    c.setFont("Helvetica", 7.3)
    c.drawString(M + 7, party_top - 25, (company.get("address") or "-")[:58])
    c.drawString(M + 7, party_top - 36, f"Phone : {company.get('phone') or '-'}")
    c.drawString(M + 7, party_top - 47, f"GST NO : {company.get('gstin') or '-'}    BCDA Mem: {company.get('bcda_no') or '-'}"[:62])
    c.drawString(M + 7, party_top - 58, f"D.L. No. : {company.get('dl_no') or '-'}"[:58])

    c.setFont("Helvetica-Bold", 8.2)
    c.drawString(split_x + 7, party_top - 13, f"Inv. No. : {sale.get('invoice_no', '')}")
    c.setFont("Helvetica", 7.8)
    c.drawRightString(M + BW - 7, party_top - 13, f"Date : {format_date_display(sale.get('sale_date', ''))}")
    c.setFont("Helvetica-Bold", 8.2)
    c.drawString(split_x + 7, party_top - 25, f"M/s  {sale.get('shop_name', '-')}"[:42])
    c.setFont("Helvetica", 7.3)
    addr = ", ".join(p for p in [sale.get("cust_address") or "", sale.get("cust_city") or ""] if p)
    c.drawString(split_x + 7, party_top - 36, (addr or "-")[:48])
    c.drawString(split_x + 7, party_top - 47, f"D.L. No : {sale.get('cust_dl') or '-'}     PH : {sale.get('cust_phone') or '-'}"[:50])
    c.drawString(split_x + 7, party_top - 58, f"GST No : {sale.get('cust_gstin') or '-'}")
    c.drawString(split_x + 7, party_top - 69, f"MODE : {sale.get('payment_mode') or 'Credit'}")

    # 3. 13-Column Items Grid
    it_top = party_bot
    it_bot = it_top - items_block_h
    cols = [
        ("QTY+FR", 34, "C"),
        ("UNIT", 30, "L"),
        ("HSN", 36, "L"),
        ("DESCRIPTION", 112, "L"),
        ("BATCH NO.", 48, "L"),
        ("EXP", 28, "C"),
        ("MFG", 34, "L"),
        ("MRP", 37, "R"),
        ("S.RATE", 38, "R"),
        ("DIS%", 25, "R"),
        ("AMOUNT", 44, "R"),
        ("GST%", 25, "R"),
        ("NET RATE", BW - 491, "R"),
    ]
    c.setFillColor(HDR_CLR)
    c.rect(M + 0.6, it_top - 16, BW - 1.2, 16, stroke=0, fill=1)
    c.setFillColor(BORDER_CLR)
    c.setLineWidth(0.7)
    c.line(M, it_top - 16, M + BW, it_top - 16)
    c.line(M, it_bot, M + BW, it_bot)

    cx = M
    c.setFont("Helvetica-Bold", 6.5)
    for idx, (lbl, w_col, align) in enumerate(cols):
        if idx > 0:
            c.line(cx, it_bot, cx, it_top)
        ty = it_top - 11
        if align == "R":
            c.drawRightString(cx + w_col - 3, ty, lbl)
        elif align == "C":
            c.drawCentredString(cx + w_col / 2, ty, lbl)
        else:
            c.drawString(cx + 3, ty, lbl)
        cx += w_col

    c.setFont("Helvetica", 6.8)
    for r_i, it in enumerate(items):
        ry = it_top - 16 - (r_i + 1) * row_h + 4.5
        qty_s = format_qty_num(it.get("qty", 0))
        fr_f = float(it.get("free_qty") or 0)
        qfr = f"{qty_s}+{format_qty_num(fr_f)}" if fr_f > 0 else qty_s
        vals = [
            qfr,
            str(it.get("pack_size") or "-")[:6],
            str(it.get("hsn_code") or "-")[:8],
            str(it.get("product_name") or "")[:24],
            str(it.get("batch_no") or "")[:10],
            format_expiry_mmyy(it.get("expiry_date") or ""),
            str(it.get("mfg") or it.get("manufacturer") or "-")[:6],
            f"{float(it.get('mrp') or 0):.2f}",
            f"{float(it.get('rate') if it.get('rate') is not None else (it.get('sale_rate') or 0)):.2f}",
            f"{float(it.get('discount_pct') or 0):.1f}",
            f"{float(it.get('gross_amount') or 0):.2f}",
            f"{float(it.get('gst_rate') or 0):.1f}",
            f"{float(it.get('line_total') or 0):.2f}",
        ]
        rx = M
        for (lbl, w_col, align), txt in zip(cols, vals):
            if align == "R":
                c.drawRightString(rx + w_col - 3, ry, txt)
            elif align == "C":
                c.drawCentredString(rx + w_col / 2, ry, txt)
            else:
                c.drawString(rx + 3, ry, txt)
            rx += w_col

    # 4. Bottom Grid: GST Summary + UPI QR + Words | Right Totals
    bot_sec_top = it_bot
    bot_sec_bot = bot_sec_top - 108
    tot_x = M + BW * 0.67
    qr_x = M + 195
    words_y = bot_sec_bot + 19
    c.setLineWidth(0.8)
    c.line(tot_x, bot_sec_bot, tot_x, bot_sec_top)
    c.line(qr_x, words_y, qr_x, bot_sec_top)
    c.line(M, words_y, tot_x, words_y)
    c.line(M, bot_sec_bot, M + BW, bot_sec_bot)

    c.setFillColor(SHADE_CLR)
    c.rect(M + 0.6, bot_sec_top - 15, qr_x - M - 1, 15, stroke=0, fill=1)
    c.setFillColor(BORDER_CLR)
    c.line(M, bot_sec_top - 15, qr_x, bot_sec_top - 15)
    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(M + 6, bot_sec_top - 10.5, "CLASS        TAXABLE         CGST/IGST       SGST")
    c.setFont("Helvetica", 6.9)
    for gi, (rate, g) in enumerate(gst_summary[:4]):
        gy = bot_sec_top - 27 - gi * 14
        c.drawString(M + 6, gy, f"GST {int(rate)}%")
        c.drawRightString(M + 92, gy, f"{float(g.get('taxable') or 0):.2f}")
        c.drawRightString(M + 145, gy, f"{float(g.get('total_gst') if sale.get('tax_type') == 'IGST' else g.get('cgst') or 0):.2f}")
        c.drawRightString(qr_x - 6, gy, "-" if sale.get("tax_type") == "IGST" else f"{float(g.get('sgst') or 0):.2f}")

    # Account-only UPI QR Code
    qr_reader = _build_qr_image_reader(company)
    if qr_reader:
        c.drawImage(qr_reader, qr_x + 8, bot_sec_top - 64, width=50, height=50, preserveAspectRatio=True, mask="auto")
    c.setFont("Helvetica-Bold", 7.3)
    c.drawString(qr_x + 63, bot_sec_top - 26, "SCAN & PAY (UPI)")
    c.setFont("Helvetica", 6.8)
    c.drawString(qr_x + 63, bot_sec_top - 38, (company.get("upi_id") or "GPay / PhonePe / Paytm")[:24])
    c.drawString(qr_x + 63, bot_sec_top - 50, "Partial / Full / Advance OK")

    c.setFont("Helvetica-Bold", 7.2)
    c.drawString(M + 6, bot_sec_bot + 6, f"[{words[:68]}]")

    # Right Totals
    tot_rows = [
        ("TOTAL", f"{float(sale.get('subtotal') or 0):.2f}", True),
        ("Less Discount", f"{float(sale.get('discount_total') or 0):.2f}", False),
        ("IGST PAYABLE" if sale.get("tax_type") == "IGST" else "CGST+SGST PAYABLE", f"{float(sale.get('tax_total') or 0):.2f}", False),
        ("ROUND OFF", f"{float(sale.get('round_off') or 0):+.2f}", False),
        ("CREDIT NOTE", f"{float(sale.get('credit_note') or 0):.2f}", False),
    ]
    for ti, (lbl, val_s, bold) in enumerate(tot_rows):
        ty = bot_sec_top - 13 - ti * 13.5
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 7.4)
        c.drawString(tot_x + 7, ty, lbl)
        c.drawRightString(M + BW - 7, ty, val_s)

    net_box_top = bot_sec_bot + 24
    c.setFillColor(SHADE_CLR)
    c.rect(tot_x + 0.6, bot_sec_bot + 0.6, M + BW - tot_x - 1.2, 23, stroke=0, fill=1)
    c.setFillColor(BORDER_CLR)
    c.line(tot_x, net_box_top, M + BW, net_box_top)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(tot_x + 7, bot_sec_bot + 8.5, "NET AMT")
    c.drawRightString(M + BW - 7, bot_sec_bot + 8.5, f"Rs. {float(sale.get('grand_total') or 0):.2f}")

    # 5. Footer
    c.setFont("Helvetica", 6.9)
    paid_v = float(sale.get("paid_amount") or 0)
    due_v = float(sale.get("due_amount") or 0)
    pend_v = float(cust_fin.get("pending") or 0)
    c.drawString(M + 7, bot_sec_bot - 12, f"Paid Against Bill: Rs. {paid_v:.2f}  |  Bill Due: Rs. {due_v:.2f}  |  Total Shop Pending: Rs. {pend_v:.2f}")
    c.drawString(M + 7, bot_sec_bot - 24, f"All Subject to {company.get('jurisdiction') or 'LOCAL'} Jurisdiction only. Goods sold comply with Sec. 18 Drug & Cosmetic Act.")
    c.setFont("Helvetica-Bold", 7.5)
    c.drawRightString(M + BW - 7, bot_sec_bot - 15, f"For {(company.get('company_name') or 'MEDICAL WHOLESALER').upper()[:32]}")
    c.setFont("Helvetica", 6.8)
    c.drawRightString(M + BW - 7, bot_sec_bot - 25, "E.&O.E.")

    c.showPage()
    c.save()
    return buf.getvalue()


def save_temp_invoice_pdf(invoice_no: str, pdf_bytes: bytes) -> str:
    safe_inv = re.sub(r"[^A-Za-z0-9_-]", "_", invoice_no or "Bill")
    tmp_dir = os.path.join(tempfile.gettempdir(), "medflow_wa_pdfs")
    os.makedirs(tmp_dir, exist_ok=True)
    path = os.path.join(tmp_dir, f"GST_Invoice_{safe_inv}.pdf")
    with open(path, "wb") as f:
        f.write(pdf_bytes)
    return path


def copy_file_to_windows_clipboard(file_path: str) -> bool:
    """Put a real file path (CF_HDROP) onto the Windows clipboard for instant Ctrl+V paste."""
    if sys.platform != "win32" or not file_path or not os.path.exists(file_path):
        return False
    escaped = file_path.replace("'", "''")
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-STA",
                "-Command",
                f"Set-Clipboard -LiteralPath '{escaped}'",
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=6,
            capture_output=True,
        )
        return res.returncode == 0
    except Exception:
        return False


def send_pdf_via_waba_cloud_api(
    waba_phone_id: str,
    waba_token: str,
    to_digits: str,
    pdf_bytes: bytes,
    filename: str,
    caption: str = "",
) -> tuple[bool, str]:
    """Upload PDF invoice to Meta WhatsApp Cloud API & send directly as document message."""
    import requests

    headers = {"Authorization": f"Bearer {waba_token.strip()}"}
    pid = waba_phone_id.strip()
    try:
        up = requests.post(
            f"https://graph.facebook.com/v20.0/{pid}/media",
            headers=headers,
            data={"messaging_product": "whatsapp", "type": "application/pdf"},
            files={"file": (filename, pdf_bytes, "application/pdf")},
            timeout=15,
        )
        if up.status_code >= 400:
            return False, f"Media upload error ({up.status_code}): {up.text[:200]}"
        media_id = (up.json() or {}).get("id")
        if not media_id:
            return False, "Meta Cloud API did not return media id."

        msg = requests.post(
            f"https://graph.facebook.com/v20.0/{pid}/messages",
            headers={**headers, "Content-Type": "application/json"},
            json={
                "messaging_product": "whatsapp",
                "to": to_digits,
                "type": "document",
                "document": {
                    "id": media_id,
                    "filename": filename,
                    "caption": caption[:900],
                },
            },
            timeout=15,
        )
        if msg.status_code >= 400:
            return False, f"Send error ({msg.status_code}): {msg.text[:200]}"
        return True, (msg.json() or {}).get("messages", [{}])[0].get("id", "sent")
    except Exception as e:
        return False, str(e)
