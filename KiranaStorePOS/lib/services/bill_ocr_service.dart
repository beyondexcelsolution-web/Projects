import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:google_mlkit_text_recognition/google_mlkit_text_recognition.dart';
import '../models/purchase_bill.dart';
import 'barcode_service.dart';

class BillOcrResult {
  final String partyName;
  final String billNumber;
  final DateTime billDate;
  final List<PurchaseBillItem> items;
  final String rawText;
  final bool isSuccess;
  final String? errorMessage;

  BillOcrResult({
    required this.partyName,
    required this.billNumber,
    required this.billDate,
    required this.items,
    required this.rawText,
    this.isSuccess = true,
    this.errorMessage,
  });
}

class BillOcrService {
  /// Processes a bill photo/image with Google ML Kit Text Recognition
  /// Extracts Party Name, Bill No, Date, and all Product Rows (Name, Qty, Bhav)
  static Future<BillOcrResult> scanAndParseBill(String imagePath) async {
    try {
      final file = File(imagePath);
      if (!await file.exists()) {
        return BillOcrResult(
          partyName: '',
          billNumber: '',
          billDate: DateTime.now(),
          items: [],
          rawText: '',
          isSuccess: false,
          errorMessage: 'Bill image file not found at: $imagePath',
        );
      }

      final textRecognizer = TextRecognizer(script: TextRecognitionScript.latin);
      final inputImage = InputImage.fromFilePath(imagePath);
      final RecognizedText recognizedText = await textRecognizer.processImage(inputImage);
      await textRecognizer.close();

      final rawText = recognizedText.text;
      debugPrint('--- OCR RAW TEXT EXTRACTED (${rawText.length} chars) ---');

      // Parse structured text from lines and blocks
      return parseRecognizedText(recognizedText);
    } catch (e, stack) {
      debugPrint('BillOcrService error: $e\n$stack');
      return BillOcrResult(
        partyName: '',
        billNumber: '',
        billDate: DateTime.now(),
        items: [],
        rawText: '',
        isSuccess: false,
        errorMessage: 'OCR Processing Failed: $e',
      );
    }
  }

  /// Parses RecognizedText into Party Name, Bill No, and Items
  static BillOcrResult parseRecognizedText(RecognizedText recognizedText) {
    // Collect all lines with bounding boxes
    final allLines = <_LineData>[];
    for (final block in recognizedText.blocks) {
      for (final line in block.lines) {
        final text = line.text.trim();
        if (text.isNotEmpty) {
          allLines.add(_LineData(
            text: text,
            top: line.boundingBox.top,
            left: line.boundingBox.left,
            height: line.boundingBox.height,
            width: line.boundingBox.width,
          ));
        }
      }
    }

    // Sort lines vertically (top to bottom)
    allLines.sort((a, b) {
      final diff = a.top - b.top;
      if (diff.abs() < 12) {
        // If on roughly the same horizontal level, sort left to right
        return a.left.compareTo(b.left);
      }
      return diff.compareTo(0);
    });

    final stringLines = allLines.map((l) => l.text).toList();
    final rawText = stringLines.join('\n');

    // 1. EXTRACT PARTY NAME
    final partyName = _extractPartyName(stringLines);

    // 2. EXTRACT BILL / INVOICE NUMBER
    final billNumber = _extractBillNumber(stringLines);

    // 3. EXTRACT DATE
    final billDate = _extractBillDate(stringLines) ?? DateTime.now();

    // 4. EXTRACT PRODUCT ITEMS (NAME, QTY, BHAV/RATE)
    final items = _extractItems(stringLines);

    return BillOcrResult(
      partyName: partyName,
      billNumber: billNumber,
      billDate: billDate,
      items: items,
      rawText: rawText,
      isSuccess: true,
    );
  }

  /// Parses raw text string (from OCR, WhatsApp paste, or simulated scan)
  static BillOcrResult parseRawText(String text) {
    final lines = text.split('\n').map((l) => l.trim()).where((l) => l.isNotEmpty).toList();
    final partyName = _extractPartyName(lines);
    final billNumber = _extractBillNumber(lines);
    final billDate = _extractBillDate(lines) ?? DateTime.now();
    final items = _extractItems(lines);

    return BillOcrResult(
      partyName: partyName,
      billNumber: billNumber,
      billDate: billDate,
      items: items,
      rawText: text,
      isSuccess: true,
    );
  }

  // -------------------------------------------------------------
  // HELPER: PARTY NAME EXTRACTION
  // -------------------------------------------------------------
  static String _extractPartyName(List<String> lines) {
    final ignoreKeywords = [
      'tax invoice', 'invoice', 'estimate', 'bill of supply', 'cash memo',
      'challan', 'delivery note', 'original for recipient', 'duplicate',
      'triplicate', 'retail invoice', 'tax-invoice', 'gstin', 'gst no',
      'ph:', 'phone:', 'mob:', 'mobile:', 'email:', 'pan:', 'state code',
      'date:', 'dated:', 'bill no', 'inv no', 's.no', 'particulars',
      'item description', 'rate', 'qty', 'amount', 'total', 'plot no',
      'stockist', 'authorized', 'buyer', 'billed to', 'proprietor'
    ];

    final businessKeywords = [
      'wholesalers', 'wholesaler', 'wholesale', 'traders', 'trader',
      'distributor', 'distributors', 'enterprises', 'enterprise', 'agency',
      'agencies', 'mart', 'store', 'stores', 'sales', 'corporation',
      'bhandar', 'kiryana', 'kirana', 'pvt ltd', 'ltd', 'm/s', 'brothers',
      'and co', '& co', 'company', 'supplies', 'provision', 'depot'
    ];

    // Priority 1: Check first 8 lines for exact wholesale business name
    final searchLimit = lines.length < 8 ? lines.length : 8;

    for (int i = 0; i < searchLimit; i++) {
      final line = lines[i];
      final lower = line.toLowerCase();

      bool shouldIgnore = false;
      for (final ig in ignoreKeywords) {
        if (lower.contains(ig)) {
          shouldIgnore = true;
          break;
        }
      }
      if (shouldIgnore) continue;

      for (final kw in businessKeywords) {
        if (lower.contains(kw)) {
          return _cleanPartyName(line);
        }
      }
    }

    // Priority 2: First prominent non-numeric header line
    for (int i = 0; i < searchLimit; i++) {
      final line = lines[i];
      final lower = line.toLowerCase();

      bool shouldIgnore = false;
      for (final ig in ignoreKeywords) {
        if (lower.contains(ig)) {
          shouldIgnore = true;
          break;
        }
      }
      if (shouldIgnore) continue;

      if (RegExp(r'^\d+$').hasMatch(line) ||
          RegExp(r'\d{5,}').hasMatch(line) ||
          RegExp(r'^\d{1,2}[\/\-\.]\d{1,2}').hasMatch(line)) {
        continue;
      }

      if (RegExp(r'[a-zA-Z]{3,}').hasMatch(line) && line.length >= 4) {
        return _cleanPartyName(line);
      }
    }

    return 'Wholesale Supplier';
  }

  static String _cleanPartyName(String name) {
    return name
        .replaceAll(RegExp(r'^(M/s|M/S|Party|Supplier|Vendor|From|To|Name)\s*[:.\-]?\s*', caseSensitive: false), '')
        .replaceAll(RegExp(r'[\*#_]+'), '')
        .trim();
  }

  // -------------------------------------------------------------
  // HELPER: BILL / INVOICE NUMBER EXTRACTION
  // -------------------------------------------------------------
  static String _extractBillNumber(List<String> lines) {
    final billNoPattern = RegExp(
      r'(?:inv|invoice|bill|challan|cash\s*memo|memo|doc|b\.no|no)[\s.:#-]*([a-zA-Z0-9\-_/]{2,})',
      caseSensitive: false,
    );

    for (final line in lines) {
      final match = billNoPattern.firstMatch(line);
      if (match != null) {
        final candidate = match.group(1)?.trim();
        if (candidate != null &&
            candidate.length >= 2 &&
            !['of', 'to', 'for', 'date', 'gst'].contains(candidate.toLowerCase())) {
          return candidate.toUpperCase();
        }
      }
    }

    final now = DateTime.now();
    return 'BILL-${now.day}${now.month}-${now.hour}${now.minute}';
  }

  // -------------------------------------------------------------
  // HELPER: DATE EXTRACTION
  // -------------------------------------------------------------
  static DateTime? _extractBillDate(List<String> lines) {
    final datePattern = RegExp(r'\b(\d{1,2})[\/\-\.](\d{1,2})[\/\-\.](\d{2,4})\b');

    for (final line in lines) {
      final match = datePattern.firstMatch(line);
      if (match != null) {
        try {
          int d = int.parse(match.group(1)!);
          int m = int.parse(match.group(2)!);
          int y = int.parse(match.group(3)!);

          if (y < 100) y += 2000;
          if (m > 12 && d <= 12) {
            final tmp = d;
            d = m;
            m = tmp;
          }
          if (m >= 1 && m <= 12 && d >= 1 && d <= 31) {
            return DateTime(y, m, d);
          }
        } catch (_) {}
      }
    }
    return null;
  }

  // -------------------------------------------------------------
  // HELPER: PRODUCT ITEMS (NAME, QTY, BHAV/RATE)
  // -------------------------------------------------------------
  static List<PurchaseBillItem> _extractItems(List<String> lines) {
    final items = <PurchaseBillItem>[];
    bool tableStarted = false;

    // Strict non-product keywords to reject address, header, tax, and footer lines
    final nonProductKeywords = [
      'plot', 'road', 'street', 'mandi', 'yard', 'market', 'pune', 'delhi', 'mumbai',
      'pincode', 'pin -', 'pin-', 'near', 'opp', 'phase', 'sector', 'dist', 'city', 'state',
      'invoice no', 'inv no', 'bill no', 'challan no', 'date', 'dated', 'payment terms', 'payment mode',
      'dispatch vehicle', 'vehicle', 'transport', 'billed to', 'buyer', 'proprietor', 'shop no',
      'subtotal', 'total', 'cgst', 'sgst', 'igst', 'cess', 'round off', 'net amount',
      'interest', 'terms', 'conditions', 'signatory', 'signature', 'for ',
      'amount in words', 'rupees', 'phone', 'email', 'gstin', 'pan no', 'fssai', 'bank', 'ifsc', 'a/c',
      'stockist', 'authorized', 'tax invoice', 'e.&o.e', 'original for recipient'
    ];

    final tableHeaderKeywords = [
      'product description', 'particulars', 'item description', 'description of goods',
      'wholesale rate', 'rate (₹)', 'amount (₹)', 'qty', 'quantity'
    ];

    for (final rawLine in lines) {
      final line = rawLine.trim();
      if (line.isEmpty) continue;
      final lower = line.toLowerCase();

      // Check if table section has started
      if (!tableStarted) {
        for (final th in tableHeaderKeywords) {
          if (lower.contains(th)) {
            tableStarted = true;
            break;
          }
        }
        // Fallback: If line starts with a product pattern like "1 Dettol" or "1. Surf"
        if (!tableStarted && (RegExp(r'^[1-9]\s+[a-zA-Z]').hasMatch(cleanSerial(line)) ||
            (lower.contains('pcs') || lower.contains('pkt') || lower.contains('kg')) && !lower.contains('plot') && !lower.contains('invoice'))) {
          tableStarted = true;
        } else if (!tableStarted) {
          // Skip header and address lines before table
          continue;
        }
      }

      // Check if table section has ended (Subtotal, Total, Terms, etc.)
      if (lower.startsWith('subtotal') ||
          lower.startsWith('total') ||
          lower.contains('grand total') ||
          lower.contains('net amount') ||
          lower.contains('terms & conditions') ||
          lower.contains('terms and conditions')) {
        break; // Stop parsing after table ends
      }

      // Reject lines matching non-product keywords
      bool isInvalid = false;
      for (final np in nonProductKeywords) {
        if (lower.contains(np)) {
          isInvalid = true;
          break;
        }
      }
      if (isInvalid) continue;

      // Clean line: remove leading numbering like "1. ", "1) ", "1 "
      final cleanLine = cleanSerial(line);

      // Strip currency commas (e.g. "1,464.00" -> "1464.00")
      final lineNoCommas = cleanLine.replaceAll(',', '');

      // Extract all numbers
      final numberMatches = RegExp(r'\b\d+(?:\.\d+)?\b').allMatches(lineNoCommas).toList();
      if (numberMatches.isEmpty) continue;

      final numValues = numberMatches.map((m) => double.tryParse(m.group(0)!) ?? 0.0).toList();

      double parsedQty = 10.0;
      double parsedCost = 0.0;
      double parsedSell = 0.0;
      String prodName = cleanLine;

      // Standard wholesale table format: [Packaging/Unit] [Qty] [Wholesale Bhav] [Total Amount]
      // Where Quantity * Wholesale Bhav ≈ Total Amount
      if (numValues.length >= 3) {
        final n1 = numValues[numValues.length - 3];
        final n2 = numValues[numValues.length - 2];
        final n3 = numValues[numValues.length - 1];

        if ((n1 * n2 - n3).abs() < 5.0 && n1 > 0 && n2 > 0) {
          parsedQty = n1;
          parsedCost = n2;
          prodName = lineNoCommas.substring(0, numberMatches[numberMatches.length - 3].start).trim();
        } else if ((n2 * n3 - n1).abs() < 5.0 && n2 > 0 && n3 > 0) {
          parsedQty = n2;
          parsedCost = n3;
          prodName = lineNoCommas.substring(0, numberMatches[numberMatches.length - 2].start).trim();
        } else {
          // Last is Amount, second-last is Bhav/Rate, third-last is Qty
          parsedQty = n1;
          parsedCost = n2;
          prodName = lineNoCommas.substring(0, numberMatches[numberMatches.length - 3].start).trim();
        }
      } else if (numValues.length == 2) {
        parsedQty = numValues[0];
        parsedCost = numValues[1];
        prodName = lineNoCommas.substring(0, numberMatches[0].start).trim();
      } else if (numValues.length == 1) {
        parsedCost = numValues[0];
        parsedQty = 10.0;
        prodName = lineNoCommas.substring(0, numberMatches[0].start).trim();
      }

      // Kirana wholesale sanity checks:
      // Bhav must be realistic (₹1 to ₹10,000 per unit/box). Pincodes (411037) or huge numbers are rejected.
      if (parsedCost <= 0 || parsedCost > 10000) continue;
      if (parsedQty <= 0 || parsedQty > 5000) parsedQty = 1.0;

      // Clean product name
      prodName = cleanSerial(prodName)
          .replaceAll(RegExp(r'[\-\:\@\,\#\|\/\\]+$'), '')
          .replaceAll(RegExp(r'\s{2,}'), ' ')
          .trim();

      // Ensure product name is meaningful
      if (prodName.length < 3 || !RegExp(r'[a-zA-Z]').hasMatch(prodName)) continue;
      if (['date', 'credit', 'cash', 'rate', 'total', 'interest', 'plot', 'no', 'unit'].contains(prodName.toLowerCase())) continue;

      // Assign unique barcode & suggested MRP
      final String barcode = BarcodeService.generateBarcode();
      const String category = 'General Grocery';
      if (parsedSell <= parsedCost) {
        parsedSell = (parsedCost * 1.15).roundToDouble();
      }

      items.add(PurchaseBillItem(
        productName: _titleCase(prodName),
        quantity: parsedQty > 0 ? parsedQty : 1.0,
        unit: _deduceUnit(prodName),
        costPrice: parsedCost,
        sellingPrice: parsedSell,
        barcode: barcode,
        category: category,
      ));
    }

    return items;
  }

  static String cleanSerial(String line) {
    return line.replaceAll(RegExp(r'^\s*\d+[\.\)\-\:\s]+\s*'), '').trim();
  }

  static String _deduceUnit(String prodName) {
    final lower = prodName.toLowerCase();
    if (lower.contains('kg') || lower.contains('kilo')) return 'kg';
    if (lower.contains('gm') || lower.contains('g ') || lower.endsWith('g')) return 'gm';
    if (lower.contains('ltr') || lower.contains('litre') || lower.contains('1l') || lower.contains('2l') || lower.contains('5l')) return 'liter';
    if (lower.contains('ml')) return 'ml';
    if (lower.contains('pkt') || lower.contains('packet')) return 'packet';
    if (lower.contains('box') || lower.contains('carton')) return 'box';
    return 'pcs';
  }

  static String _titleCase(String text) {
    if (text.isEmpty) return text;
    return text.split(' ').map((w) {
      if (w.isEmpty) return w;
      return w[0].toUpperCase() + (w.length > 1 ? w.substring(1).toLowerCase() : '');
    }).join(' ');
  }
}

class _LineData {
  final String text;
  final double top;
  final double left;
  final double height;
  final double width;

  _LineData({
    required this.text,
    required this.top,
    required this.left,
    required this.height,
    required this.width,
  });
}
