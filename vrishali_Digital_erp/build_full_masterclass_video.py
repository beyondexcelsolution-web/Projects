import os
import sys
import asyncio
import subprocess
import edge_tts
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
VOICE = "hi-IN-MadhurNeural"

# Fonts
FONT_HINDI = r"C:\Windows\Fonts\Nirmala.ttf"
FONT_BOLD = r"C:\Windows\Fonts\NirmalaB.ttf" if os.path.exists(r"C:\Windows\Fonts\NirmalaB.ttf") else FONT_HINDI
FONT_ARIAL_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
FONT_ARIAL = r"C:\Windows\Fonts\arial.ttf"

def get_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except:
        return ImageFont.load_default()

CHAPTERS = [
    {
        "id": 1,
        "badge": "CHAPTER 01 / 16",
        "title": "ERP Overview & Live Dashboard Tour",
        "title_hi": "सॉफ्टवेयर ओवरव्यू एवं लाइव डैशबोर्ड की पूरी जानकारी",
        "subtitle": "डैशबोर्ड से लाइव सेल्स, पेंडिंग जॉब्स, प्रिंटेड स्क्वायर फीट और पेंडिंग उधारी का रियल-टाइम ब्योरा",
        "screenshot": "detailed_video_assets/01_dashboard.png",
        "focus_box": [(260, 160), (1600, 360)],
        "focus_label": "LIVE BUSINESS METRICS (SALES, JOBS, SQ.FT, UDHAR)",
        "voice": (
            "नमस्ते दोस्तों! PRINTER FLEX ERP के इन-डेप्थ मास्टर ट्रेनिंग वीडियो में आपका स्वागत है। "
            "अगर आप एक फ्लेक्स बैनर, डिजिटल प्रिंटिंग या ऑफसेट प्रेस चलाते हैं, तो यह सॉफ्टवेयर आपके पूरे बिज़नेस ऑपरेशन्स को "
            "ऑटोमेट करने के लिए डिज़ाइन किया गया है। "
            "लॉगिन करते ही आपके सामने आता है यह लाइव डैशबोर्ड। ऊपर मेनू बार में सारे प्रमुख मॉड्यूल्स हैं — डैशबोर्ड, नया जॉब कार्ड बनाना, "
            "ऑर्डर्स लिस्ट, कस्टमर डायरेक्टरी, मशीन मीटर काउंटर और रेट्स सेटिंग्स। "
            "डैशबोर्ड के टॉप पर 4 मुख्य बिज़नेस कार्ड्स हैं: पहला 'Today's Total Sales' — यानी आज कुल कितने रुपयों के ऑर्डर्स बुक हुए। "
            "दूसरा 'Pending Jobs' — यानी वर्कशॉप में अभी कितने प्रिंटिंग जॉब्स बाकी हैं। "
            "तीसरा 'Printed Sq.Ft' — आज कुल कितने स्क्वायर फीट फ्लेक्स व विनाइल प्रिंट हुआ। "
            "और चौथा 'Balance Due' — यानी मार्केट में आज तक का कुल कितना उधार बाकी है। "
            "नीचे रीसेंट ऑर्डर्स टेबल में आपको हर आर्डर का जॉब नंबर, कस्टमर का नाम, डिलीवरी डेट, अमाउंट, और लाइव स्टेटस जैसे 'PAID', 'PARTIAL' या 'UNPAID' साफ़ दिखता है।"
        )
    },
    {
        "id": 2,
        "badge": "CHAPTER 02 / 16",
        "title": "Customer Directory & Multi-Tier Groups",
        "title_hi": "कस्टमर डायरेक्टरी एवं ग्रुप आधारित रेट्स (रिटेल, होलसेल व कॉर्पोरेट)",
        "subtitle": "कस्टमर्स को कैटेगरी में बांटें — रिटेल ग्राहकों के अलग रेट और रेगुलर होलसेल एजेंसियों के अलग रेट",
        "screenshot": "detailed_video_assets/02_customers.png",
        "focus_box": [(120, 230), (1740, 580)],
        "focus_label": "CUSTOMER GROUPS & LIVE BALANCE LEDGER",
        "voice": (
            "प्रिंटिंग प्रेस में सबसे बड़ी परेशानी होती है अलग-अलग कस्टमर्स के लिए अलग-अलग रेट्स याद रखना। "
            "PRINTER FLEX ERP में इस परेशानी को हल करने के लिए कस्टमर ग्रुप्स का इनबिल्ट फीचर दिया गया है। "
            "कस्टमर्स पेज पर आप देख सकते हैं कि हर ग्राहक को उसकी कैटेगरी के अनुसार बांटा गया है — जैसे 'Retail Customers', "
            "'Wholesale Flex Agencies', और 'Corporate Clients'। "
            "अगर कोई वॉक-इन रिटेल ग्राहक आता है, तो सिस्टम उस पर स्टैंडर्ड रिटेल रेट लगाता है। लेकिन अगर आपकी रेगुलर फ्लेक्स एजेंसी आर्डर देती है, "
            "तो सिस्टम ऑटोमेटिकली होलसेल डिस्काउंटेड रेट अप्लाई कर देता है। "
            "हर कस्टमर के नाम के साथ उसका डमी फोन नंबर जैसे 9999900000, ईमेल, और उसका टोटल बकाया बैलेंस साफ़ दिखता है। "
            "यहाँ से आप कस्टमर की पुरानी ऑर्डर हिस्ट्री और लेजर भी एक क्लिक में चेक कर सकते हैं।"
        )
    },
    {
        "id": 3,
        "badge": "CHAPTER 03 / 16",
        "title": "Adding a New Customer & Credit Terms",
        "title_hi": "नया ग्राहक जोड़ना, GSTIN व क्रेडिट लिमिट सेट करना",
        "subtitle": "ग्राहकों का कम्पलीट डेटाबेस — नाम, फोन, जीएसटी नंबर और उधारी की समय सीमा",
        "screenshot": "detailed_video_assets/03_customer_new.png",
        "focus_box": [(350, 190), (1500, 750)],
        "focus_label": "NEW CUSTOMER REGISTRATION FORM",
        "voice": (
            "जब कोई नया ग्राहक आपके प्रेस पर पहली बार आता है, तो 'Add New Customer' बटन पर क्लिक करके आप उसका रिकॉर्ड बना सकते हैं। "
            "यहाँ ग्राहक का नाम, उसका मोबाइल नंबर जैसे डमी नंबर 9999900000 और बिलिंग एड्रेस भरें। "
            "अगर कस्टमर के पास GST नंबर है, तो उसका 15 अंकों का GSTIN यहाँ दर्ज करें। "
            "इसके बाद 'Customer Group' ड्रापडाउन में से चुनें कि यह ग्राहक रिटेल है, होलसेल है, या कॉर्पोरेट। "
            "अगर आप कॉर्पोरेट क्लाइंट्स को उधारी या क्रेडिट सुविधा देना चाहते हैं, तो उसकी क्रेडिट लिमिट और क्रेडिट डेज यहाँ सेट कर सकते हैं। "
            "'Save Customer' पर क्लिक करते ही ग्राहक सुरक्षित सेव हो जाता है, और जब भी आप नया आर्डर बनाएंगे, ग्राहक का नाम टाइप करते ही उसकी सारी डिटेल्स अपने-आप लोड हो जाएंगी।"
        )
    },
    {
        "id": 4,
        "badge": "CHAPTER 04 / 16",
        "title": "Job Card Creation: Customer & Priority Deadline",
        "title_hi": "जॉब कार्ड बनाना: ग्राहक चयन, डिलीवरी समय व डिज़ाइनर मैपिंग",
        "subtitle": "ऑटो-जनरेटेड जॉब नंबर, प्रॉमिस डिलीवरी डेट/टाइम और इन-हाउस डिज़ाइनर कमीशन ट्रैकिंग",
        "screenshot": "detailed_video_assets/04_order_blank.png",
        "focus_box": [(200, 180), (1650, 420)],
        "focus_label": "STEP 1: JOB METADATA & DELIVERY DEADLINE",
        "voice": (
            "अब आते हैं इस ERP के सबसे पावरफुल हिस्से पर — 'Create New Job Card'। "
            "जब भी कोई ग्राहक प्रिंटिंग के लिए आर्डर देने आता है, तो यहाँ एक क्लिक में जॉब कार्ड बनता है। "
            "सबसे ऊपर सिस्टम ऑटोमेटिकली एक यूनिक जॉब नंबर जनरेट करता है — जैसे 'JOB-2026-0003'। यह नंबर पूरे वर्कशॉप में उस जॉब की पहचान बन जाता है। "
            "'Select Customer' ड्रापडाउन से ग्राहक को चुनें। अगर नया ग्राहक है, तो आपको पेज छोड़ने की जरूरत नहीं है — बगल में दिए '+ Quick Add' बटन से तुरंत नया ग्राहक जोड़ सकते हैं। "
            "इसके बाद 'Promised Delivery Date and Time' सेट करें। प्रिंटिंग बिज़नेस में टाइम पर डिलीवरी देना सबसे अहम होता है, इसलिए डिलीवरी टाइम सेट करने से वर्कशॉप ऑपरेटर को पता रहता है कि कौन सा प्रिंट पहले निकालना है। "
            "इसके नीचे आप अपने इन-हाउस डिज़ाइनर को असाइन कर सकते हैं, जिससे डिज़ाइनर के काम और कमीशन का पूरा हिसाब ऑटोमेटिक ट्रैक होता रहे।"
        )
    },
    {
        "id": 5,
        "badge": "CHAPTER 05 / 16",
        "title": "Live Square Feet Calculator (Inch/CM to Sq.Ft)",
        "title_hi": "लाइव स्क्वायर फीट कैलकुलेटर: इंच/सेमी से स्क्वायर फीट ऑटो-कैलकुलेशन",
        "subtitle": "साइज डालते ही नैनो-सेकंड में ऑटोमेटिक स्क्वायर फीट व टोटल एरिया कैलकुलेशन",
        "screenshot": "detailed_video_assets/05_order_calc.png",
        "focus_box": [(120, 360), (1740, 620)],
        "focus_label": "STEP 2: REAL-TIME INCH TO SQ.FT CONVERSION ENGINE",
        "voice": (
            "अब आते हैं सबसे जादुई फीचर पर — 'Real-Time Square Feet Calculator'। "
            "अक्सर ग्राहक दुकान पर आकर साइज इंच में बताता है — जैसे 120 इंच चौड़ाई और 60 इंच ऊंचाई। पहले आपको केलकुलेटर उठाकर 120 को 12 से डिवाइड करना पड़ता था और फिर गुणा करना पड़ता था, जिसमें गलती होने का बहुत बड़ा चांस रहता था। "
            "PRINTER FLEX ERP में आपको कुछ भी गुणा-भाग करने की जरूरत नहीं है! "
            "बस 'Media Type' में मटेरियल चुनें — जैसे 'Normal Frontlit Flex', 'Star Flex', या 'Backlit'। "
            "'Unit' में फीट, इंच या सेंटीमीटर चुनें। जैसे ही आप Width और Height डालेंगे, सिस्टम रियल-टाइम में नैनो-सेकंड में उसका टोटल स्क्वायर फीट स्क्रीन पर निकाल कर दिखा देता है! "
            "जैसे 10 फीट गुणा 5 फीट डालते ही सिस्टम ने दिखा दिया 50 स्क्वायर फीट। और अगर ग्राहक को ऐसे 2 बोर्ड चाहिए, तो Quantity में 2 डालते ही कुल 100 स्क्वायर फीट ऑटोमेटिक कैलकुलेट हो जाता है।"
        )
    },
    {
        "id": 6,
        "badge": "CHAPTER 06 / 16",
        "title": "Dynamic Slab-Based Rate Drop Engine",
        "title_hi": "डायनामिक स्लैब प्राइसिंग: एरिया बढ़ने पर ऑटोमेटिक रेट डिस्काउंट",
        "subtitle": "1 से 50 Sq.Ft पर ₹12/Sq.Ft, 50 से 200 Sq.Ft पर तुरंत ₹10/Sq.Ft रेट ऑटो-अप्लाई",
        "screenshot": "detailed_video_assets/05b_order_calc_focus.png",
        "focus_box": [(850, 420), (1450, 680)],
        "focus_label": "STEP 3: AUTOMATED VOLUME SLAB PRICING ENGINE",
        "voice": (
            "फ्लेक्स प्रिंटिंग में रेट कभी भी फिक्स नहीं होता — छोटे आर्डर का रेट ज्यादा होता है और बड़े आर्डर का रेट कम होता है। "
            "PRINTER FLEX ERP में डायनामिक स्लैब प्राइसिंग इंजन इनबिल्ट है। "
            "जब कस्टमर का आर्डर 1 से 50 स्क्वायर फीट के बीच होता है, तो सिस्टम ऑटोमेटिकली स्टैंडर्ड रेट जैसे ₹12 प्रति स्क्वायर फीट लगाता है। "
            "लेकिन जैसे ही क्वांटिटी बढ़कर 50 से 200 स्क्वायर फीट होती है, सिस्टम बिना किसी मैन्युअल कैलकुलेशन के रेट को तुरंत घटाकर ₹10 प्रति स्क्वायर फीट कर देता है! "
            "और अगर कोई बड़ा कॉर्पोरेट आर्डर 200 स्क्वायर फीट से ऊपर का है, तो रेट और कम होकर ₹8.50 हो जाता है। "
            "इससे आपके काउंटर पर बैठा कोई भी नया स्टाफ बिना किसी गलती के, कंपनी के फिक्स नियमों के अनुसार सही रेट में बिलिंग कर सकता है। अगर फिर भी आप किसी खास कस्टमर के लिए रेट मैन्युअली बदलना चाहें, तो रेट बॉक्स में सीधे टाइप भी कर सकते हैं।"
        )
    },
    {
        "id": 7,
        "badge": "CHAPTER 07 / 16",
        "title": "Finishing & Value-Added Services (Hemming, Eyelets)",
        "title_hi": "फिनिशिंग व फैब्रिकेशन चार्ज: हेमिंग, आईलेट्स, लेमिनेशन व फ्रेमिंग",
        "subtitle": "बैनर फिनिशिंग के सारे ऑप्शंस एक क्लिक में — कोई भी चार्ज जोड़ना नहीं छूटेगा",
        "screenshot": "detailed_video_assets/06_order_finishing.png",
        "focus_box": [(140, 470), (1700, 720)],
        "focus_label": "STEP 4: FABRICATION & FINISHING ADD-ONS",
        "voice": (
            "बैनर प्रिंट होने के बाद उस पर जो फिनिशिंग और फैब्रिकेशन काम होता है, उसका पैसा जोड़ना अक्सर प्रिंटर्स भूल जाते हैं जिससे बहुत बड़ा नुकसान होता है। "
            "PRINTER FLEX ERP में फिनिशिंग के सारे ऑप्शंस एक क्लिक में उपलब्ध हैं। "
            "अगर बैनर के चारों तरफ मोड़कर पेस्टिंग करनी है, तो 'Hemming' चेकबॉक्स टिक करें — सिस्टम ऑटोमेटिकली रनिंग फीट के हिसाब से हेमिंग का चार्ज जोड़ देता है। "
            "अगर बैनर में छल्ले यानी 'Eyelets' लगाने हैं, तो 'Eyelets' चेकबॉक्स टिक करें — सिस्टम तय रेट, जैसे ₹2 प्रति आईलेट के हिसाब से चार्ज जोड़ देता है। "
            "अगर विनाइल पर ग्लॉस या मैट लेमिनेशन होना है, तो 'Lamination' टिक करें। "
            "इसके अलावा अगर बैनर को लोहे के फ्रेम पर फिट करना है या साइट पर जाकर पेस्टिंग करनी है, तो 'Framing and Installation' चार्ज भी इसी लाइन आइटम में जुड़ जाता है।"
        )
    },
    {
        "id": 8,
        "badge": "CHAPTER 08 / 16",
        "title": "Offset Bulk Printing (Visiting Cards, Flyers & Slabs)",
        "title_hi": "ऑफसेट बल्क प्रिंटिंग: विजिटिंग कार्ड्स व ब्रोशर्स के 1000/2000 लॉट स्लैब",
        "subtitle": "ऑफसेट लॉट रेट्स — सिंगल/डबल साइड और 1000, 2000, 5000 पीस के बल्क टियर",
        "screenshot": "detailed_video_assets/06b_offset_focus.png",
        "focus_box": [(120, 260), (1740, 680)],
        "focus_label": "STEP 5: BULK OFFSET & PACKAGING TIERS",
        "voice": (
            "फ्लेक्स के साथ-साथ अगर आपकी प्रेस में विजिटिंग कार्ड्स, पैम्फलेट्स, ब्रोशर्स या पैकेजिंग बॉक्स छपते हैं, तो उसके लिए डेडिकेटेड 'Offset Bulk Printing' सेक्शन दिया गया है। "
            "ऑफसेट प्रिंटिंग स्क्वायर फीट में नहीं, बल्कि लॉट यानी बल्क क्वांटिटी में चलती है। "
            "यहाँ आप आइटम का नाम चुनते हैं — जैसे '350 GSM Matte Visiting Cards'। "
            "इसके बाद 'Side' चुनें — सिंगल साइड प्रिंटिंग या डबल साइड। "
            "और क्वांटिटी स्लैब चुनें — 1000 पीस, 2000 पीस या 5000 पीस। "
            "सिस्टम प्री-कॉन्फिगर्ड ऑफसेट मास्टर से तुरंत सही लॉट प्राइस निकाल कर बिल में जोड़ देता है। एक ही आर्डर के अंदर आप फ्लेक्स बैनर, विनाइल स्टिकर और विजिटिंग कार्ड्स सब कुछ एक साथ बिल कर सकते हैं!"
        )
    },
    {
        "id": 9,
        "badge": "CHAPTER 09 / 16",
        "title": "Commercial Summary, Taxes (GST) & Discounts",
        "title_hi": "कमर्शियल समरी: सबटोटल, डिस्काउंट, 18% GST व ग्रांड टोटल",
        "subtitle": "कच्चा या पक्का बिल — GST 0% या 18% (CGST 9% + SGST 9%) का ऑटोमेटिक सेपरेशन",
        "screenshot": "detailed_video_assets/07b_totals_focus.png",
        "focus_box": [(400, 240), (1450, 720)],
        "focus_label": "STEP 6: TAXES & FINANCIAL SUMMARY",
        "voice": (
            "सभी आइटम्स और फिनिशिंग सर्विस जोड़ने के बाद नीचे कमर्शियल समरी टेबल लोड होती है। "
            "यहाँ 'Subtotal' में फ्लेक्स, डिजिटल, ऑफसेट और फैब्रिकेशन का कुल जोड़ दिखता है। "
            "अगर आप ग्राहक को कोई फ्लैट डिस्काउंट या परसेंटेज डिस्काउंट देना चाहते हैं, तो 'Discount' फील्ड में भर सकते हैं। "
            "इसके बाद आता है GST का विकल्प: अगर कच्चा बिल या नॉन-जीएसटी बिल बनाना है, तो GST 0% रखें। और अगर पक्का जीएसटी बिल बनाना है, तो 18% GST सेलेक्ट करें। "
            "सिस्टम ऑटोमेटिकली टैक्सेबल वैल्यू पर 9% CGST और 9% SGST कैलकुलेट कर देता है। "
            "और अंत में 'Grand Total' यानी कुल देय राशि बड़े और साफ़ अक्षरों में आ जाती है।"
        )
    },
    {
        "id": 10,
        "badge": "CHAPTER 10 / 16",
        "title": "Advance Payment & Real-Time Status Assignment",
        "title_hi": "एडवांस पेमेंट कलेक्शन व स्टेटस ऑटो-असाइनमेंट (PAID / PARTIAL / UNPAID)",
        "subtitle": "कैश, यूपीआई, चेक स्प्लिट — एडवांस दर्ज करते ही बकाया बैलेंस और स्टेटस अपने-आप अपडेट",
        "screenshot": "detailed_video_assets/07_order_payment.png",
        "focus_box": [(200, 480), (1650, 840)],
        "focus_label": "STEP 7: ADVANCE PAYMENT & LIVE STATUS ASSIGNMENT",
        "voice": (
            "प्रिंटिंग इंडस्ट्री में बिना एडवांस लिए काम शुरू करने पर पेमेंट फंसने का बहुत बड़ा रिस्क रहता है। "
            "PRINTER FLEX ERP में पेमेंट कलेक्शन का पूरा कंट्रोल आपके हाथ में है। "
            "'Advance Paid' में ग्राहक द्वारा दिया गया एडवांस अमाउंट दर्ज करें — जैसे कुल ₹11,593 में से ग्राहक ने ₹5,000 एडवांस दिया। "
            "'Payment Mode' में चुनें कि पैसा कैसे मिला — Cash, UPI, या Bank Cheque। अगर UPI या बैंक से मिला है, तो उसका ट्रांजैक्शन UTR नंबर यहाँ दर्ज कर सकते हैं। "
            "जैसे ही आप एडवांस अमाउंट भरते हैं, सिस्टम तुरंत 'Remaining Balance' ₹6,593 ऑटोमेटिक कैलकुलेट कर देता है! "
            "और सबसे बढ़िया बात — सिस्टम आर्डर का स्टेटस अपने-आप सेट कर देता है: अगर पूरा पैसा आ गया तो 'PAID', अगर एडवांस मिला तो 'PARTIALLY PAID', और अगर कोई एडवांस नहीं मिला तो 'UNPAID'। "
            "'Generate Job Card' बटन पर क्लिक करते ही आर्डर सिस्टम में लॉक हो जाता है।"
        )
    },
    {
        "id": 11,
        "badge": "CHAPTER 11 / 16",
        "title": "Workshop Pipeline & Collecting Balance Payments",
        "title_hi": "वर्कशॉप पाइपलाइन ट्रैकिंग एवं डिलीवरी पर बकाया बैलेंस कलेक्शन",
        "subtitle": "जॉब स्टेज अपडेट करें (Pending -> Printing -> Ready) और 1-क्लिक में बाकी पेमेंट जमा करें",
        "screenshot": "detailed_video_assets/08b_payment_modal.png",
        "focus_box": [(450, 250), (1400, 780)],
        "focus_label": "STEP 8: ORDER VIEW & ADD PAYMENT MODAL",
        "voice": (
            "आर्डर सेव होने के बाद आपके सामने खुलता है यह 'Order Details' पेज। "
            "यहाँ आर्डर की ए टू जेड जानकारी एक नजर में मिलती है — ग्राहक का नाम, डिलीवरी का समय, डिज़ाइनर, हर आइटम की डिटेल्स, और पेमेंट लेजर। "
            "ऊपर 'Job Status' पाइपलाइन से आप जॉब की प्रोग्रेस को अपडेट कर सकते हैं — जैसे 'Pending' से 'Designing', फिर 'In Printing', फिर 'Finishing', और अंत में 'Ready for Delivery'। "
            "जब कस्टमर अपना प्रिंटेड माल लेने दुकान पर आता है और बाकी का बैलेंस पेमेंट करता है, तो आपको बस ऊपर दिए गए '+ Add Payment' बटन पर क्लिक करना है। "
            "स्क्रीन पर एक आसान पॉप-अप खुलेगा — वहाँ बकाया राशि दर्ज करें, पेमेंट मोड जैसे 'UPI' सेलेक्ट करें और 'Submit' कर दें। "
            "सबमिट करते ही आर्डर का बैलेंस ₹0 हो जाता है और स्टेटस तुरंत हरे रंग में 'PAID' में बदल जाता है!"
        )
    },
    {
        "id": 12,
        "badge": "CHAPTER 12 / 16",
        "title": "Workshop Job Card Token (Financial Privacy Mode)",
        "title_hi": "वर्कशॉप जॉब कार्ड टोकन: ऑपरेटर कॉपी (रेट व प्रॉफिट मार्जिन 100% हिडन)",
        "subtitle": "वर्कशॉप के लिए स्पेशल टोकन — साइज, मटेरियल, फिनिशिंग चेकलिस्ट रहेगी, लेकिन रेट्स नहीं दिखेंगे",
        "screenshot": "detailed_video_assets/09_jobcard.png",
        "focus_box": [(350, 150), (1500, 850)],
        "focus_label": "STEP 9: PRODUCTION TOKEN (RATE & FINANCIAL PRIVACY)",
        "voice": (
            "अब बात करते हैं इस ERP के सबसे क्रांतिकारी फीचर की — 'Workshop Job Card Token'। "
            "पारंपरिक बिलिंग सॉफ्टवेयर में जब आप बिल का प्रिंट निकालते हैं, तो उसमें ग्राहक के रेट, आपका प्रॉफिट मार्जिन और टोटल पैसे लिखे होते हैं। अगर वही पर्ची आप मशीन ऑपरेटर या वर्कशॉप के लड़कों को देंगे, तो आपके बिज़नेस के सीक्रेट रेट्स और मार्जिन लीक हो जाते हैं। "
            "PRINTER FLEX ERP इस समस्या को जड़ से खत्म करता है! "
            "'Print Job Card' पर क्लिक करते ही केवल वर्कशॉप के लिए एक स्पेशल प्रोडक्शन टोकन निकलता है। "
            "इस टोकन में जॉब नंबर, डिलीवरी डेट, कस्टमर का नाम, मटेरियल, चौड़ाई, ऊंचाई, कुल स्क्वायर फीट, और फिनिशिंग चेकलिस्ट — जैसे हेमिंग, आईलेट्स और लेमिनेशन साफ़-साफ़ छपा होता है। "
            "लेकिन इसके अंदर रेट, टोटल अमाउंट, डिस्काउंट और पेमेंट का कोई भी कॉलम नहीं होता! "
            "वर्कशॉप ऑपरेटर को सिर्फ टेक्निकल जानकारी मिलती है जिससे वह बिना किसी गलती के सही साइज और सही फिनिशिंग का प्रिंट निकाल सकता है, और आपके बिज़नेस की प्राइवेसी 100% सुरक्षित रहती है।"
        )
    },
    {
        "id": 13,
        "badge": "CHAPTER 13 / 16",
        "title": "Commercial GST Invoice & Dynamic UPI QR Code",
        "title_hi": "कमर्शियल GST टैक्स इनवॉइस, डायनामिक UPI QR एवं 1-क्लिक WhatsApp शेयर",
        "subtitle": "कस्टमर के लिए फुल GST बिल, Google Pay/PhonePe से पेमेंट के लिए QR कोड और सीधा व्हाट्सएप",
        "screenshot": "detailed_video_assets/10_invoice.png",
        "focus_box": [(350, 150), (1500, 850)],
        "focus_label": "STEP 10: GST INVOICE, UPI QR & 1-CLICK WHATSAPP BILLING",
        "voice": (
            "वर्कशॉप जॉब कार्ड के अलावा, ग्राहक को देने के लिए सिस्टम जनरेट करता है एक शानदार 'Commercial Tax Invoice'। "
            "'Print Invoice' पर क्लिक करते ही फुल GST कम्प्लायंट टैक्स इनवॉइस स्क्रीन पर आ जाता है। "
            "ऊपर आपकी प्रेस का नाम, पता, GSTIN, स्टेट कोड और लोगो लगा होता है। "
            "नीचे आइटम वाइज टेबल में HSN कोड, मटेरियल, साइज, स्क्वायर फीट, रेट, टैक्सेबल वैल्यू, और CGST व SGST का पूरा सेपरेशन रहता है। "
            "इनवॉइस के नीचे आपके बैंक अकाउंट की डिटेल्स और एक डायनामिक UPI QR Code ऑटोमेटिक प्रिंट होता है — ग्राहक अपने मोबाइल से Google Pay या PhonePe से इस QR कोड को स्कैन करके सीधे अपनी बकाया रकम आपके बैंक खाते में भेज सकता है! "
            "और सबसे खास बात — ऊपर हरे रंग का 'Share on WhatsApp' बटन दिया गया है। इस पर क्लिक करते ही ग्राहक के व्हाट्सएप पर रेडीमेड मैसेज और इनवॉइस का लिंक तुरंत चला जाता है, जिससे प्रिंटर का पेपर और समय दोनों बचते हैं!"
        )
    },
    {
        "id": 14,
        "badge": "CHAPTER 14 / 16",
        "title": "Machine Counter Logs & Daily Wastage Audit",
        "title_hi": "मशीन काउंटर लॉग्स: ओपनिंग/क्लोजिंग मीटर से ऑपरेटर वेस्टेज व चोरी पर रोक",
        "subtitle": "मशीन द्वारा चली कुल स्क्वायर फीट बनाम सॉफ्टवेयर में कटे बिल — वेस्टेज का तुरंत ऑडिट",
        "screenshot": "detailed_video_assets/11_machine_counter.png",
        "focus_box": [(120, 220), (1740, 680)],
        "focus_label": "STEP 11: MACHINE METER AUDIT & OPERATOR ACCOUNTABILITY",
        "voice": (
            "हर प्रिंटिंग प्रेस के मालिक की सबसे बड़ी शिकायत होती है कि 'मशीन पर रोल तो बहुत लगा, लेकिन बिलिंग में उतना पैसा नहीं आया!' ऑपरेटर गलत प्रिंट निकाल कर फेंक देते हैं या चोरी-छिपे आर्डर प्रिंट कर देते हैं। "
            "PRINTER FLEX ERP का 'Machine Counter Log' इस चोरी और बर्बादी को पूरी तरह रोकता है। "
            "यहाँ आप अपनी हर मशीन — जैसे Roland Soljet, Konica 512i या Eco-Solvent मशीन का डेली मीटर लॉग दर्ज करते हैं। "
            "शिफ्ट शुरू होने पर 'Opening Meter Reading' डालें, और शिफ्ट खत्म होने पर 'Closing Meter Reading' डालें। "
            "सिस्टम मशीन द्वारा चली कुल स्क्वायर फीट निकालता है। "
            "फिर सिस्टम उस दिन सॉफ्टवेयर में कटे कुल ऑर्डर्स के स्क्वायर फीट से उसकी तुलना करता है! "
            "अगर मशीन 1,500 स्क्वायर फीट चली और सॉफ्टवेयर में सिर्फ 1,200 स्क्वायर फीट के बिल बने हैं, तो सिस्टम तुरंत 300 स्क्वायर फीट (20%) का वेस्टेज डिफ़रेंस लाल रंग में फ्लैग कर देता है! "
            "इससे आपका ऑपरेटर जवाबदेह बन जाता है और आपकी प्रेस की हर इंच की बर्बादी रुक जाती है।"
        )
    },
    {
        "id": 15,
        "badge": "CHAPTER 15 / 16",
        "title": "Master Settings, Slab Pricing & Profile Setup",
        "title_hi": "मास्टर सेटिंग्स: मटेरियल रेट्स, स्लैब ब्रैकेट व कंपनी प्रोफाइल सेटअप",
        "subtitle": "नए मटेरियल्स जोड़ें, स्लैब डिस्काउंट कस्टमाइज करें और अपनी प्रेस का बैंक व UPI QR सेट करें",
        "screenshot": "detailed_video_assets/12b_settings_slabs.png",
        "focus_box": [(120, 180), (1740, 720)],
        "focus_label": "STEP 12: SLAB CONFIGURATION & BUSINESS PROFILE",
        "voice": (
            "सॉफ्टवेयर का आखिरी मुख्य भाग है 'Settings'। "
            "यहाँ से आप अपनी प्रेस के अनुसार पूरे सॉफ्टवेयर को कस्टमाइज कर सकते हैं। "
            "'Media Master' में आप नए मटेरियल्स जोड़ सकते हैं — जैसे कैनवास, फैब्रिक लाइटबॉक्स, या फ्रॉस्टेड विनाइल। "
            "'Slab Rates' में आप अपनी मर्जी से क्वांटिटी ब्रैकेट और डिस्काउंट रेट्स सेट कर सकते हैं। "
            "'Finishing Rates' में हेमिंग का प्रति रनिंग फीट रेट और आईलेट्स का प्रति पीस रेट अपनी मार्केट के अनुसार बदल सकते हैं। "
            "और 'Company Profile' में जाकर अपनी प्रेस का नाम, पता, फोन नंबर, GSTIN, बैंक डिटेल्स और UPI ID अपडेट कर सकते हैं, जो आपके हर इनवॉइस और जॉब कार्ड पर लाइव दिखाई देंगे।"
        )
    },
    {
        "id": 16,
        "badge": "CHAPTER 16 / 16",
        "title": "Master Summary: Complete Control of Your Press",
        "title_hi": "मास्टर सारांश: प्रिंटिंग प्रेस का सम्पूर्ण ऑटोमेशन व फाइनल रिव्यू",
        "subtitle": "जीरो गणितीय गड़बड़ी, सीक्रेट रेट्स की प्राइवेसी, व्हाट्सएप बिलिंग और 100% वेस्टेज कंट्रोल",
        "screenshot": "detailed_video_assets/01_dashboard.png",
        "focus_box": [(260, 160), (1600, 520)],
        "focus_label": "PRINTER FLEX ERP: 100% READY FOR PRODUCTION DEPLOYMENT",
        "voice": (
            "तो दोस्तों, यह था PRINTER FLEX ERP का कम्पलीट इन-डेप्थ ट्रेनिंग वॉकथ्रू। "
            "यह सॉफ्टवेयर आपके प्रिंटिंग बिज़नेस को देता है: "
            "पहला: नैनो-सेकंड में सटीक स्क्वायर फीट और स्लैब रेट कैलकुलेशन। "
            "दूसरा: वर्कशॉप ऑपरेटर के लिए प्राइवेसी-प्रोटेक्टेड जॉब कार्ड्स। "
            "तीसरा: 1-क्लिक में GST टैक्स इनवॉइस और व्हाट्सएप बिलिंग। "
            "चौथा: मशीन मीटर काउंटर जिससे रोल और स्याही की वेस्टेज पर 100% लगाम। "
            "और पांचवां: ग्राहक उधारी और पेमेंट लेजर का कम्पलीट हिसाब-किताब। "
            "यह सॉफ्टवेयर पूरी तरह रेडी-टू-यूज़ है, बहुत लाइटवेट है और आपके कंप्यूटर पर तुरंत शुरू हो सकता है। आज ही PRINTER FLEX ERP अपनाएं और अपने प्रिंटिंग बिज़नेस को स्मार्ट, प्रॉफिटेबल और एरर-फ्री बनाएं। धन्यवाद!"
        )
    }
]

def render_masterclass_frame(chapter):
    width, height = 1920, 1080
    img = Image.new("RGB", (width, height), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    f_hindi_bold = get_font(FONT_BOLD, 22)
    f_hindi_sub = get_font(FONT_HINDI, 18)
    f_eng_bold = get_font(FONT_ARIAL_BOLD, 20)
    f_badge = get_font(FONT_ARIAL_BOLD, 15)
    f_focus = get_font(FONT_ARIAL_BOLD, 16)

    # 1. Top Header Bar (Height 70)
    draw.rectangle([(0, 0), (width, 70)], fill=(20, 30, 50))
    draw.line([(0, 70), (width, 70)], fill=(51, 65, 85), width=2)

    # Left Badge
    draw.rounded_rectangle([(30, 18), (220, 52)], radius=6, fill=(219, 39, 119))
    draw.text((45, 24), "PRINTER FLEX ERP", fill=(255, 255, 255), font=f_badge)

    # Chapter Pill
    draw.rounded_rectangle([(235, 18), (395, 52)], radius=6, fill=(99, 102, 241))
    draw.text((250, 24), chapter["badge"], fill=(255, 255, 255), font=f_badge)

    # Title in Hindi / English
    title_text = f"{chapter['title']}  •  {chapter['title_hi']}"
    draw.text((420, 22), title_text, fill=(255, 255, 255), font=f_hindi_bold)

    # Right Live Tag
    draw.rounded_rectangle([(1690, 18), (1890, 52)], radius=6, fill=(16, 185, 129))
    draw.text((1710, 24), "● LIVE DEMO & TRAINING", fill=(255, 255, 255), font=f_badge)

    # 2. Center Screenshot (y: 80 to 970) -> 1860 x 890
    sc_rel_path = chapter["screenshot"]
    if os.path.exists(sc_rel_path):
        sc_img = Image.open(sc_rel_path).convert("RGB")
        sc_resized = sc_img.resize((1860, 890), Image.Resampling.LANCZOS)
        img.paste(sc_resized, (30, 80))

        # Outer border around screenshot
        draw.rounded_rectangle([(28, 78), (1892, 972)], radius=8, outline=(79, 70, 229), width=3)

        # Draw glowing focus box if defined
        if "focus_box" in chapter and chapter["focus_box"]:
            (fx1, fy1), (fx2, fy2) = chapter["focus_box"]
            # Map coordinates from original 1920x1080 to screenshot area (1860x890 at x=30, y=80)
            rx1 = int(30 + (fx1 / 1920.0) * 1860)
            ry1 = int(80 + (fy1 / 1080.0) * 890)
            rx2 = int(30 + (fx2 / 1920.0) * 1860)
            ry2 = int(80 + (fy2 / 1080.0) * 890)

            # Glowing amber border
            draw.rounded_rectangle([(rx1, ry1), (rx2, ry2)], radius=8, outline=(245, 158, 11), width=4)

            # Focus label tag
            if "focus_label" in chapter:
                label_txt = f"  ▶  {chapter['focus_label']}  "
                draw.rectangle([(rx1, max(82, ry1 - 32)), (min(1885, rx1 + 550), max(82, ry1))], fill=(245, 158, 11))
                draw.text((rx1 + 10, max(84, ry1 - 28)), label_txt, fill=(15, 23, 42), font=f_focus)

    # 3. Bottom Subtitle Bar (y: 980 to 1080)
    draw.rectangle([(0, 980), (width, 1080)], fill=(15, 23, 42))
    draw.line([(0, 980), (width, 980)], fill=(51, 65, 85), width=2)

    # Subtitle icon / badge
    draw.rounded_rectangle([(30, 995), (140, 1065)], radius=6, fill=(30, 41, 59), outline=(99, 102, 241), width=2)
    draw.text((50, 1018), "HINDI", fill=(245, 158, 11), font=f_badge)

    # Subtitle Text
    draw.text((160, 1005), chapter["subtitle"], fill=(255, 255, 255), font=f_hindi_bold)
    draw.text((160, 1040), f"Key Feature: {chapter['focus_label']}", fill=(148, 163, 184), font=f_hindi_sub)

    return img

async def generate_chapter_audio(chapter, output_dir):
    audio_path = os.path.join(output_dir, f"audio_{chapter['id']}.mp3")
    if os.path.exists(audio_path) and os.path.getsize(audio_path) > 1000:
        return audio_path

    communicate = edge_tts.Communicate(chapter["voice"], VOICE)
    await communicate.save(audio_path)
    return audio_path

def get_audio_duration(audio_path):
    cmd = [
        FFMPEG_EXE, "-i", audio_path
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    import re
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", p.stderr)
    if m:
        hours, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return hours * 3600 + mins * 60 + secs
    return 30.0

def build_chapter_video(image_path, audio_path, duration, output_path):
    cmd = [
        FFMPEG_EXE, "-y",
        "-loop", "1",
        "-i", image_path,
        "-i", audio_path,
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-t", str(duration),
        "-shortest",
        output_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

async def main():
    print("==================================================================")
    print("Starting PRINTER FLEX ERP Full Masterclass Training Video Build...")
    print("==================================================================")

    output_dir = os.path.abspath("masterclass_assets")
    os.makedirs(output_dir, exist_ok=True)

    clip_paths = []

    for chapter in CHAPTERS:
        cid = chapter["id"]
        print(f"\n[Chapter {cid}/{len(CHAPTERS)}] Rendering '{chapter['title']}'...")

        # 1. Voiceover
        audio_path = await generate_chapter_audio(chapter, output_dir)
        duration = get_audio_duration(audio_path)
        print(f" -> Voice duration: {duration:.2f}s ({int(duration)} sec)")

        # 2. Render High-Res Frame
        frame_img = render_masterclass_frame(chapter)
        image_path = os.path.join(output_dir, f"frame_{cid}.png")
        frame_img.save(image_path, quality=95)

        # 3. Create MP4 clip
        clip_path = os.path.join(output_dir, f"clip_{cid}.mp4")
        build_chapter_video(image_path, audio_path, duration, clip_path)
        clip_paths.append(clip_path)
        print(f" -> Rendered chapter clip: {clip_path}")

    # 4. Concatenate all clips
    print("\n[Final Assembly] Merging all 16 chapter clips into master training video...")
    concat_list_path = os.path.join(output_dir, "concat_list.txt")
    with open(concat_list_path, "w", encoding="utf-8") as f:
        for p in clip_paths:
            escaped_p = p.replace("\\", "/")
            f.write(f"file '{escaped_p}'\n")

    final_video_path = os.path.abspath("PRINTER_FLEX_ERP_DETAILED_MASTERCLASS_TRAINING_VIDEO.mp4")
    cmd = [
        FFMPEG_EXE, "-y",
        "-f", "concat", "-safe", "0",
        "-i", concat_list_path,
        "-c", "copy",
        final_video_path
    ]
    subprocess.run(cmd, check=True)

    file_size_mb = os.path.getsize(final_video_path) / (1024 * 1024)
    total_dur = sum(get_audio_duration(os.path.join(output_dir, f"audio_{c['id']}.mp3")) for c in CHAPTERS)

    print("\n==================================================================")
    print("🎉 SUCCESS! Detailed Masterclass Training Video Generated Successfully!")
    print(f"Output File: {final_video_path}")
    print(f"File Size: {file_size_mb:.2f} MB")
    print(f"Total Duration: {int(total_dur // 60)} minutes {int(total_dur % 60)} seconds")
    print(f"Total Chapters Covered: {len(CHAPTERS)} In-Depth Chapters")
    print("==================================================================")

if __name__ == "__main__":
    asyncio.run(main())
