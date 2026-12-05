# 🛒 Kirana Store POS & Smart Inventory Mobile App

A complete, 100% offline-first Mobile Point-of-Sale (POS) and Inventory Management App built with **Flutter** and **SQLite**, designed specifically for Indian Kirana & Grocery stores.

---

## 🌟 Key Features

### 1. 🏷️ Dual Barcode & Packet Sticker Workflow
- **Internal Kharid Bhav (Cost Tracking)**: When you purchase new stock (e.g. *10 Kg Aashirvaad Aata bought at ₹100*), the app records the cost price securely in the local SQLite database.
- **Customer Sticker Barcode**: Generates a professional retail sticker containing:
  - Dukan Ka Naam (*Shri Kirana Store*)
  - Product Name & Weight (*Aashirvaad Aata 10 Kg*)
  - Selling Price / MRP (*₹200*)
  - Packing Date (*PKD: DD-MM-YYYY*)
  - High-precision **Code-128** Barcode
- **Print on Demand**: Print 1 or multiple stickers directly to Bluetooth Thermal Label Printers (50x30mm or 2-inch roll) or save as PDF.

---

### 2. ⚡ Fast Counter POS Billing
- **Instant Camera Barcode Scanner**: Phone camera auto-focuses and scans packets in milliseconds with audio/haptic feedback.
- **External Barcode Scanner Gun Support**: Plug in any USB OTG or Bluetooth barcode gun and scan directly into the bill.
- **Automatic ₹200 Pricing**: When the packet is scanned, the item is instantly added to the bill at the selling rate (₹200).
- **Loose Items (Khula Saaman)**: Quick manual search for loose grocery items like Sugar, Rice, Eggs, Milk.
- **Quantity Adjustments**: 1-tap `+` / `-` quantity buttons.
- **Multi-Payment Modes**:
  - 💵 **Cash**
  - 📱 **UPI / QR Code**
  - 📒 **Udhar (Credit)** -> Auto-links to Customer Khata!

---

### 3. 🧾 Thermal Receipt & WhatsApp Digital Bill
- **Thermal Receipt**: Print standard 58mm / 80mm receipts via Bluetooth thermal printers.
- **WhatsApp Bill**: 1-tap digital receipt sent straight to customer's WhatsApp (saves paper and printer cost).

---

### 4. 📊 Profit & Loss (Munafa) Dashboard
- **Real-time Profit Calculation**:
  $$\text{Gross Profit} = \text{Selling Price (₹200)} - \text{Cost Price (₹100)} = \text{₹100}$$
- **Today's Overview**: Today's total sales, gross profit, and bill count.
- **Monthly Overview**: Month-to-date sales and net earnings.
- **Top Selling Products**: Real-time list of fastest-moving items.
- **Low Stock Alerts**: Red alert banners when any stock falls below minimum threshold.

---

### 5. 📒 Udhar Khata (Customer Credit Ledger)
- Customer name and mobile number tracking.
- Debit (`Udhar Diya`) vs Credit (`Jama Kiya`).
- Total pending market credit summary.
- 1-tap WhatsApp payment reminder with pending amount.

---

### 6. 💾 100% Offline with Mobile Backup & Restore
- No internet needed: Database resides in phone storage via SQLite (`sqflite`).
- **1-Click Mobile Backup**: Export all inventory, bills, prices, and khata into a single `.json` file.
- **Share to Google Drive / WhatsApp**: Keep your backup safe off-device.
- **Instant Restore**: Switch to a new phone and restore everything in 30 seconds.

---

## 📁 Project Structure

```
Kirana store/
├── android/                 # Android Native Config & Permissions (Camera, Bluetooth, Storage)
├── lib/
│   ├── main.dart            # App entry point with Teal Material 3 theme
│   ├── database/
│   │   └── db_helper.dart   # SQLite Database (Products, Invoices, Khata, Settings, Backup)
│   ├── models/
│   │   ├── product.dart     # Product model with cost, selling price & profit margin
│   │   ├── invoice.dart     # Bill master model
│   │   ├── invoice_item.dart# Bill item details
│   │   └── khata_entry.dart # Customer ledger entry
│   ├── screens/
│   │   ├── dashboard_screen.dart       # Store overview, quick actions, today's sales/profit
│   │   ├── pos_billing_screen.dart     # Counter barcode scanning & checkout
│   │   ├── add_edit_product_screen.dart# Product entry (Cost ₹100, Sell ₹200, Barcode gen)
│   │   ├── barcode_label_screen.dart   # Packet sticker preview & thermal print
│   │   ├── inventory_screen.dart       # Full stock view, low stock badge, search
│   │   ├── receipt_screen.dart         # Bill summary, thermal receipt print, WhatsApp bill
│   │   ├── profit_loss_screen.dart     # Detailed P&L and top selling items
│   │   ├── khata_screen.dart           # Customer Udhar ledger & reminders
│   │   ├── backup_screen.dart          # Local backup export/import & Drive share
│   │   └── settings_screen.dart        # Store name, phone, address, UPI ID
│   └── services/
│       ├── barcode_service.dart # Unique barcode & invoice sequence generator
│       ├── printer_service.dart # Bluetooth thermal sticker & receipt layout
│       └── backup_service.dart  # JSON export, file picker & share
└── pubspec.yaml             # All Flutter dependencies
```
