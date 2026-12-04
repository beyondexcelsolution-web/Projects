# 🖨️ PRINTER FLEX ERP

> **Dedicated High-Speed ERP & Job Card Management System for Printing Businesses**  
> Built with **Python Flask** & **SQLite Database** with a modern, responsive UI designed for Indian Printing Units, Flex Printing Workshops, Digital Offset Presses, and Signage Makers.

---

## 🌟 Features Implemented (Matching E flexo & Enhanced)

### 1. 4-in-1 Unified Job Card Engine
* **Section 1: Flex & Large Format Printing (Area-Based)**
  * Input dimensions in **Feet (ft)**, **Inches (in)**, or **Centimeters (cm)**.
  * **Auto Sq.Ft Conversion Engine**: E.g., `100 inch × 90 inch` automatically converts to `62.50 Sq.Ft` (matches YouTube video demonstration).
  * Media selector: Star Flex, Normal Flex, Vinyl, Backlit, Canvas, Sunboard.
  * Add extra finishing charges: Design charges, Riveting/Eyelets, Framing, and Pasting.
* **Section 2: Digital Print (Slab-Rates & Machine Counter)**
  * Paper selection: 108 GSM Maplitho, 130 GSM, 250 GSM, 300 GSM Heavy Card, Sticker sheet.
  * Single Side vs Both Sides selection: Automatically calculates machine clicks (Single = 1x, Double = 2x clicks).
  * **Dynamic Slab-Rate Engine**: Automatically drops per-unit rate as quantity crosses slab tiers (e.g. 1-25 qty @ ₹25, 26-50 qty @ ₹20, 51-100 qty @ ₹18, 100+ qty @ ₹15).
* **Section 3: Offset Bulk Printing**
  * Leaflets, Pamphlets, Brochures, Letterheads, Visiting Cards.
  * Bulk quantity tier pricing (1,000, 2,000, 4,000, 10,000 pcs).
* **Section 4: Customized & Other Merchandise**
  * Trophies, Custom Mugs, Rollup Standees, Neon Signs, Acrylic Boards.
  * Full free-form itemization with custom quantity and unit price.

### 2. Customer & Dynamic Pricing Engine
* **Customer Selection & Live Search**: Fast autocomplete by Mobile Number or Name.
* **Instant Quick-Add Modal (+)**: Register new customer without leaving the Job Card form.
* **Customer Balance & GSTIN Display**: Displays live outstanding balance and GSTIN.
* **Customer-wise & Group-wise Rates**: Auto-applies custom rates per client (e.g. *Bharat Industries* @ ₹10/sq.ft, *Famous Furniture* @ ₹12/sq.ft). Spot rate override is also supported.

### 3. Unified Billing & Payment Management
* Merges all 4 sections into a **single consolidated invoice / job card**.
* Automatic GST computation (0%, 5%, 12%, 18%) with SGST/CGST breakdown.
* **Accept Full Payment** 1-click shortcut or custom advance payment.
* Payment Modes: Cash, UPI (PhonePe, GPay, Paytm), Bank Transfer (NEFT/RTGS), Cheque.
* Live status tracking: **Paid**, **Partially Paid**, **Unpaid**.

### 4. Machine Meter & Daily Wastage Module
* Log Morning Starting Reading and Evening Ending Reading.
* Pulls total digital billed impressions from the day's orders.
* Computes: `Wastage Sheets = (End Reading - Start Reading) - Billed Impressions`.

### 5. Multi-format Printing & WhatsApp Share
* **A4 Tax Invoice**: GST compliant customer invoice with Terms & QR/UPI info.
* **Workshop Production Challan**: Production job card for machine operators with cut dimensions, finishing checkboxes (Eyelets, Lamination, Framing, QC).
* **Direct WhatsApp Integration**: 1-click pre-filled WhatsApp billing message to customer.

---

## 🚀 How to Run the Application

### 1. Requirements
Ensure Python is installed on your machine.
```bash
pip install -r requirements.txt
```

### 2. Run the App
```bash
python app.py
```
Open your browser and navigate to:
```
http://127.0.0.1:5000
```

---

## 📂 Project Architecture
```
Printer flex/
├── app.py                      # Flask Application Routes & Business Logic
├── models.py                   # SQLAlchemy SQLite Database Schema
├── database.py                 # DB Seeder with demo printing media & customers
├── requirements.txt            # Python Dependencies
├── static/
│   └── js/
│       └── order_calculator.js # Dynamic Calculation Engine (Sq.ft, Slabs, Sums)
└── templates/
    ├── base.html               # Responsive Master Layout
    ├── dashboard.html          # Stats, Metrics, Recent Orders
    ├── orders/
    │   ├── create.html         # 4-in-1 Job Card Creation Form
    │   ├── list.html           # Orders List with Status Filters (Paid/Partial/Unpaid)
    │   ├── view.html           # Job Card Details & Payment Collection
    │   ├── invoice_print.html  # Clean A4 Tax Invoice
    │   └── jobcard_print.html  # Workshop Production Challan
    ├── customers/
    │   ├── list.html           # Customer Directory & Balances
    │   └── form.html           # Add/Edit Customer Form
    ├── machine/
    │   └── counter.html        # Machine Meter & Wastage Tracker
    └── settings/
        └── settings.html       # Company Profile & Master Rates
```
