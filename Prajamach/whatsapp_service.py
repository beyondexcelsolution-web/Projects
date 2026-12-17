"""
WhatsApp Cloud API & Company SIM Invoice Dispatcher for Prajamach Global Solution.
Supports:
  1. Direct Meta WhatsApp Business Cloud API (automatic spot invoice push from company official number)
  2. Instant WhatsApp Web / App deep-link (wa.me) & Company SIM SMS deep-link (sms:) fallback
"""

import re
from typing import Dict, Any, Sequence, Tuple
from urllib.parse import quote
import requests


def clean_phone(phone: str) -> str:
    digits = re.sub(r"\D+", "", str(phone or ""))
    if len(digits) == 10:
        return "91" + digits
    return digits


def format_spot_invoice_message(
    company_name: str,
    branch_name: str,
    bill: Dict[str, Any],
    customer: Dict[str, Any],
    items: Sequence[Dict[str, Any]],
    sales_exec: str = "",
    company_sim: str = "",
) -> str:
    lines = [
        f"*{company_name}*",
        f"_{branch_name}_",
        "------------------------",
        f"*TAX INVOICE / SPOT BILL*",
        f"Bill No: *{bill.get('bill_no')}*",
        f"Date: {bill.get('bill_date')}",
        f"Customer: *{customer.get('name')}*",
    ]
    if customer.get("address"):
        lines.append(f"Address: {customer.get('address')}")
    lines.append("------------------------")
    for idx, it in enumerate(items, start=1):
        lines.append(
            f"{idx}. {it.get('product_name')} — {float(it.get('quantity', 0)):g} {it.get('unit_name', 'PCS')} x Rs.{float(it.get('unit_price', 0)):,.2f} = Rs.{float(it.get('line_total', 0)):,.2f}"
        )
    lines.append("------------------------")
    lines.append(f"Subtotal: Rs.{float(bill.get('subtotal', 0)):,.2f}")
    if float(bill.get("tax_amount", 0)) > 0:
        lines.append(f"GST Tax: Rs.{float(bill.get('tax_amount', 0)):,.2f}")
    if float(bill.get("discount", 0)) > 0:
        lines.append(f"Discount: -Rs.{float(bill.get('discount', 0)):,.2f}")
    lines.append(f"*Grand Total: Rs.{float(bill.get('total_amount', 0)):,.2f}*")
    lines.append(f"Paid: Rs.{float(bill.get('paid_amount', 0)):,.2f} ({bill.get('payment_mode', 'Cash')}) | Status: *{bill.get('payment_status')}*")
    if sales_exec:
        lines.append(f"Sales Executive: {sales_exec}")
    if company_sim:
        lines.append(f"Official Support: +{clean_phone(company_sim)}")
    lines.append("Thank you for your business!")
    return "\n".join(lines)


def build_dispatch_links(customer_phone: str, message_text: str) -> Dict[str, str]:
    num = clean_phone(customer_phone)
    encoded = quote(message_text)
    return {
        "whatsapp_url": f"https://wa.me/{num}?text={encoded}" if num else "",
        "sms_url": f"sms:+{num}?body={encoded}" if num else "",
        "clean_phone": num,
    }


def send_via_whatsapp_cloud_api(
    phone_number_id: str,
    access_token: str,
    customer_phone: str,
    message_text: str,
) -> Tuple[bool, str]:
    """Send invoice via official Meta WhatsApp Cloud API if credentials are configured."""
    if not phone_number_id or not access_token:
        return False, "WhatsApp Cloud API not configured (ready for Company SIM / WhatsApp direct send)."
    num = clean_phone(customer_phone)
    if not num:
        return False, "Customer phone number is missing."
    url = f"https://graph.facebook.com/v20.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": num,
        "type": "text",
        "text": {"body": message_text},
    }
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        if resp.status_code in (200, 201):
            return True, f"Sent via WhatsApp Cloud API to +{num}"
        return False, f"WhatsApp API error ({resp.status_code}): {resp.text[:160]}"
    except Exception as exc:
        return False, f"WhatsApp API request failed: {exc}"
