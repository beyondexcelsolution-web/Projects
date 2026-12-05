import os
from PIL import Image, ImageDraw, ImageFont

def generate_purchase_invoice():
    # A4 Dimensions at 150 DPI for crystal clear rendering
    width = 1240
    height = 1754
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts
    try:
        font_title = ImageFont.truetype("arialbd.ttf", 32)
        font_sub = ImageFont.truetype("arial.ttf", 16)
        font_bold = ImageFont.truetype("arialbd.ttf", 18)
        font_regular = ImageFont.truetype("arial.ttf", 17)
        font_small = ImageFont.truetype("arial.ttf", 14)
        font_small_bold = ImageFont.truetype("arialbd.ttf", 14)
        font_table_hdr = ImageFont.truetype("arialbd.ttf", 16)
        font_table = ImageFont.truetype("arial.ttf", 16)
        font_table_bold = ImageFont.truetype("arialbd.ttf", 16)
    except:
        font_title = font_sub = font_bold = font_regular = font_small = font_small_bold = font_table_hdr = font_table = font_table_bold = ImageFont.load_default()

    # Outer Document Border
    draw.rectangle([(40, 40), (width - 40, height - 40)], outline=(30, 41, 59), width=2)
    draw.rectangle([(44, 44), (width - 44, height - 44)], outline=(203, 213, 225), width=1)

    # Top Header Banner
    draw.rectangle([(44, 44), (width - 44, 180)], fill=(241, 245, 249))
    draw.line([(44, 180), (width - 44, 180)], fill=(30, 41, 59), width=2)

    # Company Header Title
    draw.text((width // 2, 60), "M/S SHREE GANESH FMCG WHOLESALERS", fill=(15, 23, 42), font=font_title, anchor="mt")
    draw.text((width // 2, 102), "Authorized Wholesale Distributor & Stockist | FMCG, Food & Groceries", fill=(71, 85, 105), font=font_sub, anchor="mt")
    draw.text((width // 2, 126), "Plot No. 42-B, Wholesale Mandi Yard, APMC Market, Ring Road, Pune - 411037", fill=(100, 116, 139), font=font_small, anchor="mt")
    draw.text((width // 2, 150), "GSTIN: 27AABCS1429K1Z5  |  Phone: +91 98220 12345  |  Email: sales@ganeshfmcg.com", fill=(30, 41, 59), font=font_small_bold, anchor="mt")

    # Document Type Pill
    draw.rectangle([(width // 2 - 160, 192), (width // 2 + 160, 226)], fill=(15, 118, 110), outline=(13, 148, 136), width=1)
    draw.text((width // 2, 209), "WHOLESALE PURCHASE TAX INVOICE", fill=(255, 255, 255), font=font_table_hdr, anchor="mm")

    # Invoice Details Two-Column Box
    y_box_top = 240
    y_box_bot = 370
    draw.rectangle([(60, y_box_top), (width - 60, y_box_bot)], outline=(203, 213, 225), width=1, fill=(248, 250, 252))
    draw.line([(width // 2, y_box_top), (width // 2, y_box_bot)], fill=(203, 213, 225), width=1)

    # Left Column: Buyer (Billed To)
    draw.text((80, 252), "BUYER / BILLED TO:", fill=(15, 118, 110), font=font_bold)
    draw.text((80, 280), "M/s SHRI KIRANA & GENERAL STORE", fill=(15, 23, 42), font=font_bold)
    draw.text((80, 308), "Proprietor: Ramesh Sharma", fill=(51, 65, 85), font=font_regular)
    draw.text((80, 332), "Address: Shop No. 4, Main Market, City", fill=(100, 116, 139), font=font_regular)

    # Right Column: Invoice Meta
    draw.text((width // 2 + 25, 252), "INVOICE DETAILS:", fill=(15, 118, 110), font=font_bold)
    draw.text((width // 2 + 25, 280), "Invoice No:  INV-SG-2026/8492", fill=(15, 23, 42), font=font_bold)
    draw.text((width // 2 + 25, 308), "Date: 14-Nov-2026", fill=(51, 65, 85), font=font_regular)
    draw.text((width // 2 + 25, 332), "Payment Mode: Credit (Wholesale 7 Days)", fill=(51, 65, 85), font=font_regular)

    # Items Table
    y_table = 390
    col_x = [60, 120, 680, 800, 960, width - 60]
    
    # Table Header Row
    draw.rectangle([(60, y_table), (width - 60, y_table + 38)], fill=(15, 23, 42))
    draw.text((90, y_table + 19), "S.No", fill=(255, 255, 255), font=font_table_hdr, anchor="mm")
    draw.text((140, y_table + 19), "Product Description", fill=(255, 255, 255), font=font_table_hdr, anchor="lm")
    draw.text((740, y_table + 19), "Quantity", fill=(255, 255, 255), font=font_table_hdr, anchor="mm")
    draw.text((880, y_table + 19), "Purchase Rate", fill=(255, 255, 255), font=font_table_hdr, anchor="mm")
    draw.text((width - 90, y_table + 19), "Total (₹)", fill=(255, 255, 255), font=font_table_hdr, anchor="mm")

    items = [
        ("1", "Dettol Original Germ Protection Soap 75g", "24 pcs", "34.00", "816.00"),
        ("2", "Surf Excel Easy Wash Detergent Powder 1kg", "12 pcs", "122.00", "1,464.00"),
        ("3", "Fortune Sunlite Refined Sunflower Oil 1L", "15 pcs", "132.00", "1,980.00"),
        ("4", "Colgate Strong Teeth Dental Cream 100g", "20 pcs", "54.00", "1,080.00"),
        ("5", "Parle-G Glucose Biscuits 65g (Carton)", "50 pcs", "8.50", "425.00"),
        ("6", "Tata Salt Vacuum Evaporated 1kg", "30 pcs", "22.00", "660.00"),
        ("7", "Maggi 2-Minute Masala Noodles 70g (Case 48)", "48 pcs", "12.00", "576.00"),
        ("8", "Coca-Cola Refreshing Carbonated Drink 750ml", "24 pcs", "34.00", "816.00"),
    ]

    cur_y = y_table + 38
    row_height = 48

    for idx, (sno, name, qty, rate, amt) in enumerate(items):
        bg = (248, 250, 252) if idx % 2 == 1 else (255, 255, 255)
        draw.rectangle([(60, cur_y), (width - 60, cur_y + row_height)], fill=bg, outline=(226, 232, 240), width=1)
        
        # S.No
        draw.text((90, cur_y + row_height // 2), sno, fill=(71, 85, 105), font=font_table, anchor="mm")
        # Name
        draw.text((140, cur_y + row_height // 2), name, fill=(15, 23, 42), font=font_table_bold, anchor="lm")
        # Qty
        draw.text((740, cur_y + row_height // 2), qty, fill=(15, 118, 110), font=font_table_bold, anchor="mm")
        # Rate
        draw.text((880, cur_y + row_height // 2), f"₹{rate}", fill=(30, 41, 59), font=font_table, anchor="mm")
        # Total
        draw.text((width - 90, cur_y + row_height // 2), f"₹{amt}", fill=(15, 23, 42), font=font_table_bold, anchor="mm")
        
        cur_y += row_height

    # Vertical Column Grid Lines
    for x in col_x:
        draw.line([(x, y_table), (x, cur_y)], fill=(203, 213, 225), width=1)

    # Subtotals & Summary
    summary_top = cur_y + 15
    draw.rectangle([(60, summary_top), (width - 60, summary_top + 160)], outline=(203, 213, 225), width=1, fill=(248, 250, 252))

    # Left: Amount in Words & Notes
    draw.text((80, summary_top + 20), "Amount Chargeable (in words):", fill=(100, 116, 139), font=font_small_bold)
    draw.text((80, summary_top + 45), "INR Seven Thousand Eight Hundred Seventeen Only", fill=(15, 23, 42), font=font_bold)
    draw.text((80, summary_top + 85), "• Goods once dispatched cannot be returned without original unbroken carton.", fill=(100, 116, 139), font=font_small)
    draw.text((80, summary_top + 110), "• Interest @ 18% p.a. will be charged if bill is not settled within 7 days.", fill=(100, 116, 139), font=font_small)

    # Right: Totals Breakdown
    right_x_lbl = width - 360
    right_x_val = width - 80

    draw.text((right_x_lbl, summary_top + 20), "Total Quantity:", fill=(71, 85, 105), font=font_regular)
    draw.text((right_x_val, summary_top + 20), "223 Packets", fill=(15, 23, 42), font=font_bold, anchor="rm")

    draw.text((right_x_lbl, summary_top + 55), "Sub Total:", fill=(71, 85, 105), font=font_regular)
    draw.text((right_x_val, summary_top + 55), "₹7,817.00", fill=(15, 23, 42), font=font_bold, anchor="rm")

    draw.line([(right_x_lbl - 15, summary_top + 85), (width - 60, summary_top + 85)], fill=(203, 213, 225), width=1)

    # Grand Total Highlighted
    draw.rectangle([(right_x_lbl - 20, summary_top + 95), (width - 65, summary_top + 145)], fill=(15, 118, 110))
    draw.text((right_x_lbl - 5, summary_top + 120), "GRAND TOTAL:", fill=(255, 255, 255), font=font_bold, anchor="lm")
    draw.text((right_x_val - 15, summary_top + 120), "₹7,817.00", fill=(255, 255, 255), font=font_title, anchor="rm")

    # Signatures Bottom Section
    y_sig = summary_top + 200
    draw.line([(60, y_sig), (width - 60, y_sig)], fill=(226, 232, 240), width=1)

    # Buyer Confirmation
    draw.text((100, y_sig + 30), "Received Goods in Good Condition:", fill=(100, 116, 139), font=font_small)
    draw.line([(100, y_sig + 90), (320, y_sig + 90)], fill=(148, 163, 184), width=1)
    draw.text((100, y_sig + 98), "Customer / Receiver's Signature", fill=(71, 85, 105), font=font_small)

    # Authorized Signatory
    draw.text((width - 340, y_sig + 25), "For SHREE GANESH FMCG WHOLESALERS", fill=(15, 23, 42), font=font_bold)
    
    # Realistic Stamp Simulation
    draw.ellipse([(width - 290, y_sig + 50), (width - 150, y_sig + 110)], outline=(59, 130, 246), width=2)
    draw.text((width - 220, y_sig + 70), "SHREE GANESH", fill=(59, 130, 246), font=font_small_bold, anchor="mm")
    draw.text((width - 220, y_sig + 88), "WHOLESALERS", fill=(59, 130, 246), font=font_small, anchor="mm")
    
    draw.line([(width - 340, y_sig + 125), (width - 100, y_sig + 125)], fill=(148, 163, 184), width=1)
    draw.text((width - 220, y_sig + 135), "Authorised Signatory", fill=(71, 85, 105), font=font_small, anchor="mt")

    # Save outputs
    out_dir_1 = r"c:\Users\pramo\PycharmProjects\Kirana store"
    out_dir_2 = r"C:\Users\pramo\.gemini\antigravity\brain\1e69878a-d140-4336-ab48-1997d02fd5db"

    p1_jpg = os.path.join(out_dir_1, "sample_purchase_bill.jpg")
    p1_png = os.path.join(out_dir_1, "sample_purchase_bill.png")
    p2_jpg = os.path.join(out_dir_2, "sample_purchase_bill.jpg")
    p2_png = os.path.join(out_dir_2, "sample_purchase_bill.png")

    img.save(p1_jpg, "JPEG", quality=95)
    img.save(p1_png, "PNG")
    img.save(p2_jpg, "JPEG", quality=95)
    img.save(p2_png, "PNG")

    print(f"Generated: {p1_jpg}")

if __name__ == "__main__":
    generate_purchase_invoice()
