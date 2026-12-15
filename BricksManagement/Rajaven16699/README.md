# Bricks Plant Manager (ईंट प्लान्ट हिसाब)

A clean, warm compact light-theme **Python Flask + Local SQLite** application built strictly around the client's 4 core business accounts:

1. **① ईंट प्लान्ट का हिसाब (`/plant`)**
   - ईंट पथा (Bricks Made), ईंट पाथने का लेवर चार्ज, भस्सी/राखड़, ईंट बिका (Bricks Sold), सिमेंट बोरी उपयोग, अन्य खर्चा, और **ईंट बिकने के बाद शेष स्टाक (Auto Remaining Stock)** + 1-click **PDF & Excel** export.
2. **② लेबर का हिसाब (`/labour`)**
   - नाम, पद (e.g. मैनेजर, ऑपरेटर, पाथने वाला), एडवांस, **A / P / H (हाजरी)**, दैनिक वेतन, और बाकी हिसाब — **40+ workers** ke liye optimized (1-click `All Present`, inline Advance, `+ Bulk Add (40+)`, Individual Worker Ledger & Pay Slip PDF).
3. **③ डेली खर्चा हिसाब (`/daily-expense`)**
   - तारीख, रकम, विवरण (उदा. डिजल, चाय-नाश्ता, मरम्मत) + Date filter + **PDF & Excel** export.
4. **④ वाहन एवं गाडी ट्रांसपोर्ट हिसाब (`/transport`)**
   - गाडी (पिकअप, ट्रैक्टर आदि), डिजल/खर्च, भाडा, और ऑटो-कैलकुलेटेड बचत (भाडा − डिजल) + Vehicle-wise Summary + **PDF & Excel** export.
5. **Dashboard, Detailed Reports & Local SQLite Backup**
   - Complete 5-sheet Excel export, combined Summary PDF (with Hindi font support), automatic daily local SQLite backups (`backups/`), download `.db` & safe restore.

## How to Run
- **1-Click Windows Launcher**: Double-click **`run.bat`** (opens `http://127.0.0.1:5000` automatically).
- **Or via Python**: `python run.py`
