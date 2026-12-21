import 'dart:convert';
import 'package:flutter/services.dart';
import '../database/db_helper.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../models/product.dart';

class BtPrinterDevice {
  final String name;
  final String address;

  const BtPrinterDevice({
    required this.name,
    required this.address,
  });

  factory BtPrinterDevice.fromMap(Map<dynamic, dynamic> map) {
    return BtPrinterDevice(
      name: (map['name']?.toString() ?? '').trim().isNotEmpty
          ? map['name'].toString().trim()
          : 'Bluetooth Printer',
      address: map['address']?.toString().trim() ?? '',
    );
  }
}

class BtPrintResult {
  final bool success;
  final String message;
  final bool printerNotConfigured;
  final bool bluetoothOff;

  const BtPrintResult({
    required this.success,
    required this.message,
    this.printerNotConfigured = false,
    this.bluetoothOff = false,
  });
}

class BluetoothPrinterService {
  static const MethodChannel _channel = MethodChannel('com.kiranastore.pos/bluetooth');

  // Database setting keys
  static const String keyBillPrinterName = 'bt_bill_printer_name';
  static const String keyBillPrinterAddress = 'bt_bill_printer_address';
  static const String keyBillPaperMm = 'bt_bill_paper_mm'; // '58' or '80'

  static const String keyBarcodePrinterName = 'bt_barcode_printer_name';
  static const String keyBarcodePrinterAddress = 'bt_barcode_printer_address';
  static const String keyBarcodeMode = 'bt_barcode_mode'; // 'TSPL_50X25', 'TSPL_50X30', 'TSPL_40X25', 'TSPL_38X25', 'TSPL_CUSTOM', 'ESCPOS_58'
  static const String keyBarcodeWidthMm = 'barcode_label_width_mm';
  static const String keyBarcodeHeightMm = 'barcode_label_height_mm';
  static const String keyBarcodeGapMm = 'barcode_label_gap_mm';
  static const String keyBarcodeOffsetXMm = 'barcode_label_offset_x_mm';
  static const String keyBarcodeOffsetYMm = 'barcode_label_offset_y_mm';

  static const String keyAutoPrintBill = 'bt_auto_print_bill'; // 'true' or 'false'

  // ==================== DEVICE & PERMISSION METHODS ====================

  static Future<bool> isBluetoothSupported() async {
    try {
      return await _channel.invokeMethod<bool>('isBluetoothSupported') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> isBluetoothEnabled() async {
    try {
      return await _channel.invokeMethod<bool>('isBluetoothEnabled') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> hasPermissions() async {
    try {
      return await _channel.invokeMethod<bool>('hasPermissions') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> requestPermissions() async {
    try {
      return await _channel.invokeMethod<bool>('requestPermissions') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<bool> requestEnableBluetooth() async {
    try {
      return await _channel.invokeMethod<bool>('requestEnableBluetooth') ?? false;
    } catch (_) {
      return false;
    }
  }

  static Future<void> openBluetoothSettings() async {
    try {
      await _channel.invokeMethod('openBluetoothSettings');
    } catch (_) {}
  }

  static Future<List<BtPrinterDevice>> getPairedDevices() async {
    final hasPerm = await hasPermissions();
    if (!hasPerm) {
      final granted = await requestPermissions();
      if (!granted) {
        throw Exception('Bluetooth permission grant karein tabhi printer dikhenge.');
      }
    }

    final enabled = await isBluetoothEnabled();
    if (!enabled) {
      final turnedOn = await requestEnableBluetooth();
      if (!turnedOn) {
        throw Exception('Bluetooth band hai. Kripya phone ka Bluetooth ON karein.');
      }
    }

    final raw = await _channel.invokeMethod<List<dynamic>>('getPairedDevices') ?? [];
    return raw
        .map((e) => BtPrinterDevice.fromMap(e as Map<dynamic, dynamic>))
        .where((d) => d.address.isNotEmpty)
        .toList();
  }

  static Future<bool> connect(String address) async {
    final hasPerm = await hasPermissions();
    if (!hasPerm) {
      final granted = await requestPermissions();
      if (!granted) {
        throw Exception('Bluetooth permission nahi mili.');
      }
    }
    final enabled = await isBluetoothEnabled();
    if (!enabled) {
      final turnedOn = await requestEnableBluetooth();
      if (!turnedOn) {
        throw Exception('Phone ka Bluetooth ON karein.');
      }
    }
    final ok = await _channel.invokeMethod<bool>('connect', {'address': address});
    return ok == true;
  }

  static Future<void> disconnect() async {
    try {
      await _channel.invokeMethod('disconnect');
    } catch (_) {}
  }

  static Future<String?> getConnectedAddress() async {
    try {
      return await _channel.invokeMethod<String>('getConnectedAddress');
    } catch (_) {
      return null;
    }
  }

  static Future<void> printRawBytes(String address, Uint8List bytes) async {
    final hasPerm = await hasPermissions();
    if (!hasPerm) {
      final granted = await requestPermissions();
      if (!granted) {
        throw Exception('Bluetooth permission nahi mili.');
      }
    }
    final enabled = await isBluetoothEnabled();
    if (!enabled) {
      throw Exception('Phone ka Bluetooth band hai. Bluetooth ON karein.');
    }
    await _channel.invokeMethod('printBytes', {
      'address': address,
      'bytes': bytes,
    });
  }

  // ==================== SAVED CONFIG HELPERS ====================

  static Future<BtPrinterDevice?> getSavedBillPrinter() async {
    final db = DatabaseHelper.instance;
    final addr = (await db.getSetting(keyBillPrinterAddress)).trim();
    if (addr.isEmpty) return null;
    final name = (await db.getSetting(keyBillPrinterName, defaultValue: 'Thermal Bill Printer')).trim();
    return BtPrinterDevice(name: name.isEmpty ? 'Thermal Bill Printer' : name, address: addr);
  }

  static Future<String> getBillPaperMm() async {
    final val = await DatabaseHelper.instance.getSetting(keyBillPaperMm, defaultValue: '58');
    return val == '80' ? '80' : '58';
  }

  static Future<void> saveBillPrinter(BtPrinterDevice? device, {String? paperMm}) async {
    final db = DatabaseHelper.instance;
    if (device == null) {
      await db.setSetting(keyBillPrinterAddress, '');
      await db.setSetting(keyBillPrinterName, '');
    } else {
      await db.setSetting(keyBillPrinterAddress, device.address.trim());
      await db.setSetting(keyBillPrinterName, device.name.trim());
    }
    if (paperMm != null) {
      await db.setSetting(keyBillPaperMm, paperMm == '80' ? '80' : '58');
    }
  }

  static Future<BtPrinterDevice?> getSavedBarcodePrinter() async {
    final db = DatabaseHelper.instance;
    final addr = (await db.getSetting(keyBarcodePrinterAddress)).trim();
    if (addr.isEmpty) return null;
    final name = (await db.getSetting(keyBarcodePrinterName, defaultValue: 'Barcode Printer')).trim();
    return BtPrinterDevice(name: name.isEmpty ? 'Barcode Printer' : name, address: addr);
  }

  static ({double widthMm, double heightMm, double gapMm, bool isEscPos58}) parseLabelDimensions({
    required String mode,
    double? widthMm,
    double? heightMm,
    double? gapMm,
  }) {
    if (mode == 'ESCPOS_58') {
      return (widthMm: 58.0, heightMm: 30.0, gapMm: 0.0, isEscPos58: true);
    }
    double w = widthMm ?? 50.0;
    double h = heightMm ?? 25.0;
    if (mode == 'TSPL_50X25') {
      w = 50.0;
      h = 25.0;
    } else if (mode == 'TSPL_50X30') {
      w = 50.0;
      h = 30.0;
    } else if (mode == 'TSPL_40X25') {
      w = 40.0;
      h = 25.0;
    } else if (mode == 'TSPL_38X25') {
      w = 38.0;
      h = 25.0;
    }
    final safeW = w.clamp(20.0, 120.0).toDouble();
    final safeH = h.clamp(12.0, 120.0).toDouble();
    final safeG = (gapMm ?? 2.0).clamp(0.0, 10.0).toDouble();
    return (widthMm: safeW, heightMm: safeH, gapMm: safeG, isEscPos58: false);
  }

  static Future<String> getBarcodeMode() async {
    final val = (await DatabaseHelper.instance.getSetting(keyBarcodeMode, defaultValue: 'TSPL_50X25')).trim();
    if (val == 'TSPL_50X25' ||
        val == 'TSPL_50X30' ||
        val == 'TSPL_40X25' ||
        val == 'TSPL_38X25' ||
        val == 'TSPL_CUSTOM' ||
        val == 'ESCPOS_58') {
      return val;
    }
    return 'TSPL_50X25';
  }

  static Future<({double widthMm, double heightMm, double gapMm, double offsetXMm, double offsetYMm})> getBarcodeDimensions() async {
    final db = DatabaseHelper.instance;
    final w = double.tryParse((await db.getSetting(keyBarcodeWidthMm, defaultValue: '50')).trim()) ?? 50.0;
    final h = double.tryParse((await db.getSetting(keyBarcodeHeightMm, defaultValue: '25')).trim()) ?? 25.0;
    final g = double.tryParse((await db.getSetting(keyBarcodeGapMm, defaultValue: '2')).trim()) ?? 2.0;
    final ox = double.tryParse((await db.getSetting(keyBarcodeOffsetXMm, defaultValue: '0')).trim()) ?? 0.0;
    final oy = double.tryParse((await db.getSetting(keyBarcodeOffsetYMm, defaultValue: '0')).trim()) ?? 0.0;
    return (
      widthMm: w.clamp(20.0, 120.0).toDouble(),
      heightMm: h.clamp(12.0, 120.0).toDouble(),
      gapMm: g.clamp(0.0, 10.0).toDouble(),
      offsetXMm: ox.clamp(-8.0, 8.0).toDouble(),
      offsetYMm: oy.clamp(-8.0, 8.0).toDouble(),
    );
  }

  static Future<void> saveBarcodeLabelSize({
    required String mode,
    double? widthMm,
    double? heightMm,
    double? gapMm,
    double? offsetXMm,
    double? offsetYMm,
  }) async {
    final db = DatabaseHelper.instance;
    final spec = parseLabelDimensions(
      mode: mode,
      widthMm: widthMm,
      heightMm: heightMm,
      gapMm: gapMm,
    );
    await db.setSetting(keyBarcodeMode, mode);
    if (!spec.isEscPos58) {
      await db.setSetting(keyBarcodeWidthMm, _fmtMm(spec.widthMm));
      await db.setSetting(keyBarcodeHeightMm, _fmtMm(spec.heightMm));
      await db.setSetting(keyBarcodeGapMm, _fmtMm(spec.gapMm));
    }
    if (offsetXMm != null) {
      await db.setSetting(keyBarcodeOffsetXMm, _fmtMm(offsetXMm.clamp(-8.0, 8.0).toDouble()));
    }
    if (offsetYMm != null) {
      await db.setSetting(keyBarcodeOffsetYMm, _fmtMm(offsetYMm.clamp(-8.0, 8.0).toDouble()));
    }
  }

  static String _fmtMm(double v) {
    if ((v - v.roundToDouble()).abs() < 0.05) {
      return '${v.round()}';
    }
    return v.toStringAsFixed(1);
  }

  static Future<void> saveBarcodePrinter(BtPrinterDevice? device, {String? mode}) async {
    final db = DatabaseHelper.instance;
    if (device == null) {
      await db.setSetting(keyBarcodePrinterAddress, '');
      await db.setSetting(keyBarcodePrinterName, '');
    } else {
      await db.setSetting(keyBarcodePrinterAddress, device.address.trim());
      await db.setSetting(keyBarcodePrinterName, device.name.trim());
    }
    if (mode != null) {
      await db.setSetting(keyBarcodeMode, mode);
    }
  }

  static Future<bool> isAutoPrintEnabled() async {
    final val = await DatabaseHelper.instance.getSetting(keyAutoPrintBill, defaultValue: 'true');
    return val != 'false';
  }

  static Future<void> setAutoPrintEnabled(bool enabled) async {
    await DatabaseHelper.instance.setSetting(keyAutoPrintBill, enabled ? 'true' : 'false');
  }

  // ==================== HIGH-LEVEL PRINT ACTIONS ====================

  static Future<BtPrintResult> printReceiptViaBluetooth({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) async {
    final printer = await getSavedBillPrinter();
    if (printer == null) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Koi Bluetooth Bill Printer set nahi hai.',
      );
    }

    final enabled = await isBluetoothEnabled();
    if (!enabled) {
      return const BtPrintResult(
        success: false,
        bluetoothOff: true,
        message: 'Phone ka Bluetooth band hai. Printer print ke liye Bluetooth ON karein.',
      );
    }

    try {
      final paperMm = await getBillPaperMm();
      final bytes = buildReceiptEscPosBytes(
        invoice: invoice,
        items: items,
        storeName: storeName,
        storePhone: storePhone,
        storeAddress: storeAddress,
        paperMm: paperMm,
      );
      await printRawBytes(printer.address, bytes);
      return BtPrintResult(
        success: true,
        message: 'Bill "${printer.name}" par print ho gaya!',
      );
    } on PlatformException catch (e) {
      return BtPrintResult(
        success: false,
        message: e.message ?? 'Printer connect ya print nahi hua. Check karein ki printer ON hai.',
      );
    } catch (e) {
      return BtPrintResult(
        success: false,
        message: e.toString().replaceFirst('Exception: ', ''),
      );
    }
  }

  static Future<BtPrintResult> printBarcodeLabelViaBluetooth({
    required Product product,
    required String storeName,
    int copies = 1,
    String? overrideMode,
  }) async {
    final printer = await getSavedBarcodePrinter();
    if (printer == null) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Koi Bluetooth Barcode Printer set nahi hai.',
      );
    }

    final enabled = await isBluetoothEnabled();
    if (!enabled) {
      return const BtPrintResult(
        success: false,
        bluetoothOff: true,
        message: 'Phone ka Bluetooth band hai. Label print ke liye Bluetooth ON karein.',
      );
    }

    try {
      final mode = overrideMode ?? await getBarcodeMode();
      final dims = await getBarcodeDimensions();
      final bytes = buildBarcodeLabelBytes(
        product: product,
        storeName: storeName,
        copies: copies < 1 ? 1 : copies,
        mode: mode,
        widthMm: dims.widthMm,
        heightMm: dims.heightMm,
        gapMm: dims.gapMm,
        offsetXMm: dims.offsetXMm,
        offsetYMm: dims.offsetYMm,
      );
      await printRawBytes(printer.address, bytes);
      return BtPrintResult(
        success: true,
        message: '$copies Barcode label "${printer.name}" par print ho gaya!',
      );
    } on PlatformException catch (e) {
      return BtPrintResult(
        success: false,
        message: e.message ?? 'Barcode printer connect nahi hua. Check karein ki printer ON hai.',
      );
    } catch (e) {
      return BtPrintResult(
        success: false,
        message: e.toString().replaceFirst('Exception: ', ''),
      );
    }
  }

  static Future<BtPrintResult> testPrintBillPrinter({String? overridePaperMm}) async {
    final printer = await getSavedBillPrinter();
    if (printer == null) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Pehle Bluetooth Bill Printer select karein.',
      );
    }
    try {
      final db = DatabaseHelper.instance;
      final storeName = await db.getSetting('store_name', defaultValue: 'Shri Kirana Store');
      final paperMm = overridePaperMm ?? await getBillPaperMm();
      final cols = paperMm == '80' ? 48 : 32;
      final out = <int>[];

      void addText(String text) => out.addAll(latin1.encode('${_ascii(text)}\n'));

      out.addAll([0x1B, 0x40]); // ESC @ Reset
      out.addAll([0x1B, 0x61, 0x01]); // Center
      out.addAll([0x1B, 0x45, 0x01]); // Bold
      out.addAll([0x1D, 0x21, 0x11]); // 2x Width & Height
      addText(storeName.toUpperCase());
      out.addAll([0x1D, 0x21, 0x00]); // Normal
      out.addAll([0x1B, 0x45, 0x00]); // Unbold
      addText('TEST PRINT - ${paperMm}MM THERMAL');
      addText('-' * cols);
      out.addAll([0x1B, 0x61, 0x00]); // Left
      addText('Printer : ${printer.name}');
      addText('Address : ${printer.address}');
      addText('Status  : CONNECTED OK');
      addText('Sample  : Rs. 100.00');
      addText('-' * cols);
      out.addAll([0x1B, 0x61, 0x01]); // Center
      addText('Kirana POS Ready!');
      out.addAll([0x1B, 0x64, 0x04]); // Feed 4 lines
      out.addAll([0x1D, 0x56, 0x42, 0x00]); // Partial cut

      await printRawBytes(printer.address, Uint8List.fromList(out));
      return BtPrintResult(
        success: true,
        message: 'Test slip "${printer.name}" par print ho gayi!',
      );
    } on PlatformException catch (e) {
      return BtPrintResult(success: false, message: e.message ?? 'Test print fail hua.');
    } catch (e) {
      return BtPrintResult(success: false, message: e.toString().replaceFirst('Exception: ', ''));
    }
  }

  static Future<BtPrintResult> testPrintBarcodePrinter({String? overrideMode}) async {
    final printer = await getSavedBarcodePrinter();
    if (printer == null) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Pehle Bluetooth Barcode Printer select karein.',
      );
    }
    try {
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
      final sample = Product(
        name: 'Test Item 1kg',
        barcode: '8901234567890',
        costPrice: 40,
        sellingPrice: 50,
        sksPrice: 45,
        stockQuantity: 10,
        unit: '1kg',
      );
      final mode = overrideMode ?? await getBarcodeMode();
      final dims = await getBarcodeDimensions();
      final bytes = buildBarcodeLabelBytes(
        product: sample,
        storeName: storeName,
        copies: 1,
        mode: mode,
        widthMm: dims.widthMm,
        heightMm: dims.heightMm,
        gapMm: dims.gapMm,
        offsetXMm: dims.offsetXMm,
        offsetYMm: dims.offsetYMm,
      );
      await printRawBytes(printer.address, bytes);
      return BtPrintResult(
        success: true,
        message: 'Test barcode sticker "${printer.name}" par print ho gaya!',
      );
    } on PlatformException catch (e) {
      return BtPrintResult(success: false, message: e.message ?? 'Test barcode print fail hua.');
    } catch (e) {
      return BtPrintResult(success: false, message: e.toString().replaceFirst('Exception: ', ''));
    }
  }

  // ==================== ESC/POS RECEIPT BUILDER ====================

  static Uint8List buildReceiptEscPosBytes({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
    String paperMm = '58',
  }) {
    final cols = paperMm == '80' ? 48 : 32;
    final out = <int>[];

    void cmd(List<int> bytes) => out.addAll(bytes);
    void line(String text) => out.addAll(latin1.encode('${_ascii(text)}\n'));

    // Initialize printer
    cmd([0x1B, 0x40]);

    // Store Header (Centered, Extra-Bold + Double Size)
    cmd([0x1B, 0x61, 0x01]);
    cmd([0x1B, 0x45, 0x01]); // Bold ON
    cmd([0x1B, 0x47, 0x01]); // Double-strike ON for darker bold
    cmd([0x1D, 0x21, 0x11]); // 2x Width & Height
    final cleanStore = _ascii(storeName).trim().toUpperCase();
    final storeTitle = cleanStore.isNotEmpty ? cleanStore : 'KIRANA STORE';
    for (final sLine in _wrapText(storeTitle, cols ~/ 2)) {
      line(sLine);
    }
    cmd([0x1D, 0x21, 0x00]);
    cmd([0x1B, 0x47, 0x00]);
    cmd([0x1B, 0x45, 0x00]);

    if (_ascii(storeAddress).trim().isNotEmpty) {
      for (final wrapped in _wrapText(_ascii(storeAddress).trim(), cols)) {
        line(wrapped);
      }
    }
    if (_ascii(storePhone).trim().isNotEmpty) {
      line('Ph: ${_ascii(storePhone).trim()}');
    }

    cmd([0x1B, 0x61, 0x00]); // Left align
    line('-' * cols);

    final datePart = invoice.createdAt.length >= 16
        ? invoice.createdAt.substring(0, 16).replaceFirst('T', ' ')
        : (invoice.createdAt.length >= 10 ? invoice.createdAt.substring(0, 10) : invoice.createdAt);
    line('Bill: ${_ascii(invoice.invoiceNumber)}');
    line('Date: $datePart');
    if (_ascii(invoice.customerName).trim().isNotEmpty) {
      line('Cust: ${_ascii(invoice.customerName).trim()}');
    }
    line('-' * cols);

    // Table Header with Qty, MRP, Sale Price, and Amount
    cmd([0x1B, 0x45, 0x01]);
    if (paperMm == '80') {
      // 80mm (48 cols): Item(17) Qty(4) MRP(7) Sale(7) Amt(9) = 17+1+4+1+7+1+7+1+9 = 48
      line('${'Item'.padRight(17)} ${'Qty'.padLeft(4)} ${'MRP'.padLeft(7)} ${'Sale'.padLeft(7)} ${'Amt'.padLeft(9)}');
    } else {
      // 58mm (32 cols): Line 1 = Item Name, Line 2 = Qty(5) MRP(7) Sale(7) Amount(10) = 32
      line('Item Description');
      line('${'Qty'.padRight(5)} ${'MRP'.padLeft(7)} ${'Sale'.padLeft(7)} ${'Amt'.padLeft(10)}');
    }
    cmd([0x1B, 0x45, 0x00]);
    line('-' * cols);

    double totalQty = 0;
    double totalMrp = 0;
    for (final item in items) {
      totalQty += item.quantity;
      totalMrp += item.mrpSubtotal;
      final qtyStr = item.quantity % 1 == 0
          ? item.quantity.toInt().toString()
          : item.quantity.toStringAsFixed(2);
      final mrpStr = item.effectiveMrp.toStringAsFixed(2);
      final saleStr = item.sellingPrice.toStringAsFixed(2);
      final amtStr = item.subtotal.toStringAsFixed(2);
      final nameClean = _ascii(item.productName).trim();

      if (paperMm == '80') {
        const itemCol = 17;
        final nameWrapped = _wrapText(nameClean, itemCol);
        final first = nameWrapped.isEmpty ? 'Item' : nameWrapped.first;
        line('${first.padRight(itemCol)} ${qtyStr.padLeft(4)} ${mrpStr.padLeft(7)} ${saleStr.padLeft(7)} ${amtStr.padLeft(9)}');
        for (int i = 1; i < nameWrapped.length; i++) {
          line(nameWrapped[i]);
        }
      } else {
        final nameWrapped = _wrapText(nameClean, cols);
        if (nameWrapped.isEmpty) {
          line('Item');
        } else {
          for (final nl in nameWrapped) {
            line(nl);
          }
        }
        line('${qtyStr.padRight(5)} ${mrpStr.padLeft(7)} ${saleStr.padLeft(7)} ${amtStr.padLeft(10)}');
      }
    }

    line('-' * cols);

    final finalTotal = invoice.totalAmount;
    final youSave = (totalMrp - finalTotal) > 0 ? (totalMrp - finalTotal) : 0.0;

    final itemsCountLabel = totalQty % 1 == 0 ? '${totalQty.toInt()}' : totalQty.toStringAsFixed(2);
    line(_leftRight('Items: ${items.length}', 'Qty: $itemsCountLabel', cols));
    line(_leftRight('MRP TOTAL:', 'Rs.${totalMrp.toStringAsFixed(2)}', cols));
    if (invoice.discount > 0) {
      line(_leftRight('Discount:', '-Rs.${invoice.discount.toStringAsFixed(2)}', cols));
    }

    // GRAND TOTAL (Bold + Double Height) & YOU SAVE (Bold)
    cmd([0x1B, 0x45, 0x01]);
    cmd([0x1B, 0x47, 0x01]);
    cmd([0x1D, 0x21, 0x01]); // Double height
    line(_leftRight('TOTAL:', 'Rs.${finalTotal.toStringAsFixed(2)}', cols));
    cmd([0x1D, 0x21, 0x00]);
    line(_leftRight('YOU SAVE:', 'Rs.${youSave.toStringAsFixed(2)}', cols));
    cmd([0x1B, 0x47, 0x00]);
    cmd([0x1B, 0x45, 0x00]);

    line(_leftRight('Payment:', _ascii(invoice.paymentMode).toUpperCase(), cols));
    line('-' * cols);

    // Footer
    cmd([0x1B, 0x61, 0x01]);
    line('Thank you! Visit again.');
    cmd([0x1B, 0x64, 0x04]); // Feed 4 lines
    cmd([0x1D, 0x56, 0x42, 0x00]); // Partial cut

    return Uint8List.fromList(out);
  }

  // ==================== BARCODE LABEL BUILDER (TSPL & ESC/POS) ====================

  static Uint8List buildBarcodeLabelBytes({
    required Product product,
    required String storeName,
    int copies = 1,
    String mode = 'TSPL_50X25',
    double? widthMm,
    double? heightMm,
    double? gapMm,
    double offsetXMm = 0.0,
    double offsetYMm = 0.0,
  }) {
    final safeStore = _tsplSafe(storeName.isNotEmpty ? storeName.toUpperCase() : 'KIRANA STORE');
    final safeName = _tsplSafe('${product.name} (${product.unit})');
    final cleanedBarcode = _tsplSafe(product.barcode);
    final safeBarcode = cleanedBarcode.isNotEmpty ? cleanedBarcode : '000000';
    final mrpText = 'MRP:${product.sellingPrice.toStringAsFixed(0)}';
    final sksVal = product.sksPrice > 0 ? product.sksPrice : product.sellingPrice;
    final sksText = 'SP\'S:Rs.${sksVal.toStringAsFixed(2)}';
    final safeCopies = copies < 1 ? 1 : copies;

    final spec = parseLabelDimensions(
      mode: mode,
      widthMm: widthMm,
      heightMm: heightMm,
      gapMm: gapMm,
    );

    if (spec.isEscPos58) {
      // Standard 58mm ESC/POS printer fallback mode for barcode stickers
      final out = <int>[];
      void cmd(List<int> b) => out.addAll(b);
      void line(String t) => out.addAll(latin1.encode('${_ascii(t)}\n'));

      for (int c = 0; c < safeCopies; c++) {
        cmd([0x1B, 0x40]); // Reset
        cmd([0x1B, 0x61, 0x01]); // Center
        cmd([0x1B, 0x45, 0x01]);
        line(_truncate(safeStore, 32));
        cmd([0x1B, 0x45, 0x00]);
        line(_truncate(safeName, 32));

        // Code 128 Barcode (GS k 73)
        final barcodeBytes = latin1.encode(safeBarcode);
        final payload = <int>[0x7B, 0x42, ...barcodeBytes]; // {B subset
        final barWidth = safeBarcode.length > 12 ? 1 : 2;
        cmd([0x1D, 0x68, 48]); // Medium scan-friendly height
        cmd([0x1D, 0x77, barWidth]); // Module width
        cmd([0x1D, 0x48, 2]); // HRI below barcode
        cmd([0x1D, 0x6B, 73, payload.length, ...payload]);
        line('');

        cmd([0x1B, 0x45, 0x01]);
        line('$mrpText   $sksText');
        cmd([0x1B, 0x45, 0x00]);
        cmd([0x1B, 0x64, 0x03]);
      }
      cmd([0x1D, 0x56, 0x42, 0x00]);
      return Uint8List.fromList(out);
    }

    // Dynamic TSPL layout @ 203 DPI (8 dots/mm) with balanced top/bottom safe padding + medium centered barcode
    final wMm = spec.widthMm;
    final hMm = spec.heightMm;
    final gMm = spec.gapMm;
    final dotsW = (wMm * 8.0).round();
    final dotsH = (hMm * 8.0).round();
    final shiftX = (offsetXMm * 8.0).round().clamp(-64, 64);
    final shiftY = (offsetYMm * 8.0).round().clamp(-64, 64);
    final padX = (dotsW * 0.04).round().clamp(12, 26);
    final availW = (dotsW - (padX * 2)).clamp(80, dotsW);
    final padTop = (dotsH * 0.075).round().clamp(10, 24);
    final padBot = (dotsH * 0.08).round().clamp(12, 26);

    int clampX(int x) => (x + shiftX).clamp(2, dotsW - 12);
    int clampY(int y) => (y + shiftY).clamp(2, dotsH - 12);

    ({String font, int charW, int charH, String text, int x}) fitCenteredLine(
      String raw, {
      required bool preferLarge,
    }) {
      String font = '1';
      int charW = 8;
      int charH = 12;
      if (dotsH >= 320 && dotsW >= 520 && preferLarge) {
        if (raw.length * 16 <= availW) {
          font = '3';
          charW = 16;
          charH = 24;
        } else if (raw.length * 12 <= availW) {
          font = '2';
          charW = 12;
          charH = 20;
        }
      } else if (preferLarge && dotsH >= 180) {
        if (raw.length * 12 <= availW) {
          font = '2';
          charW = 12;
          charH = 20;
        }
      }
      final maxChars = (availW ~/ charW).clamp(8, 64);
      final txt = _truncate(raw, maxChars);
      final textW = txt.length * charW;
      final x = clampX(((dotsW - textW) ~/ 2).clamp(padX, dotsW - padX));
      return (font: font, charW: charW, charH: charH, text: txt, x: x);
    }

    // 1) Top Row: Store Name safely buffered inside top edge
    final storeLine = fitCenteredLine(safeStore, preferLarge: dotsH >= 235);
    final storeY = clampY(padTop);

    // 2) Second Row: Product Name balanced below Store Name
    final nameLine = fitCenteredLine(safeName, preferLarge: dotsH >= 180);
    final nameY = clampY(padTop + storeLine.charH + (dotsH >= 220 ? 5 : 4));
    final topContentEnd = padTop + storeLine.charH + (dotsH >= 220 ? 5 : 4) + nameLine.charH;

    // 3) Bottom Row: MRP & SKS safely buffered inside bottom edge
    final fullPrice = '$mrpText  $sksText';
    final priceLine = fitCenteredLine(fullPrice, preferLarge: dotsH >= 180);
    final rawPriceY = (dotsH - padBot - priceLine.charH).clamp(topContentEnd + 46, dotsH - padBot - priceLine.charH);
    final priceY = clampY(rawPriceY);

    // 4) Medium-size Code 128 Barcode + HRI centered symmetrically between Name and Price
    final zoneTop = topContentEnd + 4;
    final zoneBot = rawPriceY - 4;
    final zoneH = (zoneBot - zoneTop).clamp(32, dotsH);
    final hriH = dotsH >= 170 ? 22 : 16;
    final maxMediumBarH = (dotsH * 0.27).round().clamp(34, 96);
    final barH = (zoneH - hriH - 6).clamp(24, maxMediumBarH);
    final totalBarBlockH = barH + hriH;
    final rawBarY = zoneTop + (((zoneH - totalBarBlockH) ~/ 2).clamp(0, 32));
    final barY = clampY(rawBarY);

    final allDigits = RegExp(r'^\d+$').hasMatch(safeBarcode);
    final estModules = allDigits
        ? (11 * ((safeBarcode.length + 1) ~/ 2) + 46)
        : (11 * safeBarcode.length + 35);
    int narrow = 1;
    if (estModules * 3 <= availW * 0.80 && dotsW >= 580) {
      narrow = 3;
    } else if (estModules * 2 <= availW * 0.86) {
      narrow = 2;
    }
    final estBarW = estModules * narrow;
    final barX = clampX(((dotsW - estBarW) ~/ 2).clamp(padX, (dotsW - padX - 40).clamp(padX, dotsW)));

    final tspl = StringBuffer()
      ..write('SIZE ${_fmtMm(wMm)} mm,${_fmtMm(hMm)} mm\r\n')
      ..write('GAP ${_fmtMm(gMm)} mm,0 mm\r\n')
      ..write('SPEED 4\r\n')
      ..write('DENSITY 10\r\n')
      ..write('DIRECTION 1\r\n')
      ..write('REFERENCE 0,0\r\n')
      ..write('CLS\r\n')
      ..write('TEXT ${storeLine.x},$storeY,"${storeLine.font}",0,1,1,"${storeLine.text}"\r\n')
      ..write('TEXT ${nameLine.x},$nameY,"${nameLine.font}",0,1,1,"${nameLine.text}"\r\n')
      ..write('BARCODE $barX,$barY,"128",$barH,1,0,$narrow,$narrow,"$safeBarcode"\r\n')
      ..write('TEXT ${priceLine.x},$priceY,"${priceLine.font}",0,1,1,"${priceLine.text}"\r\n')
      ..write('PRINT $safeCopies,1\r\n');
    return Uint8List.fromList(latin1.encode(tspl.toString()));
  }

  // ==================== TEXT HELPERS ====================

  static String _ascii(String input) {
    final cleaned = input
        .replaceAll('₹', 'Rs.')
        .replaceAll('–', '-')
        .replaceAll('—', '-')
        .replaceAll('’', "'")
        .replaceAll('‘', "'")
        .replaceAll('“', '"')
        .replaceAll('”', '"');
    final buf = StringBuffer();
    for (final code in cleaned.runes) {
      if (code >= 32 && code <= 126) {
        buf.writeCharCode(code);
      } else if (code == 10 || code == 13) {
        buf.writeCharCode(code);
      } else {
        buf.write(' ');
      }
    }
    return buf.toString();
  }

  static String _tsplSafe(String input) {
    return _ascii(input).replaceAll('"', "'").replaceAll('\n', ' ').replaceAll('\r', ' ').trim();
  }

  static String _truncate(String s, int maxLen) {
    if (s.length <= maxLen) return s;
    return '${s.substring(0, maxLen - 2)}..';
  }

  static String _leftRight(String left, String right, int totalWidth) {
    if (right.isEmpty) return left.length > totalWidth ? left.substring(0, totalWidth) : left;
    final space = totalWidth - left.length - right.length;
    if (space >= 1) {
      return '$left${' ' * space}$right';
    }
    final maxLeft = (totalWidth - right.length - 1).clamp(1, totalWidth);
    return '${left.substring(0, maxLeft)} $right';
  }

  static List<String> _wrapText(String text, int maxWidth) {
    if (text.isEmpty) return [];
    final words = text.split(RegExp(r'\s+'));
    final lines = <String>[];
    var current = '';
    for (final w in words) {
      if (w.isEmpty) continue;
      if (current.isEmpty) {
        if (w.length <= maxWidth) {
          current = w;
        } else {
          lines.add(w.substring(0, maxWidth));
          var rest = w.substring(maxWidth);
          while (rest.length > maxWidth) {
            lines.add(rest.substring(0, maxWidth));
            rest = rest.substring(maxWidth);
          }
          current = rest;
        }
      } else if (current.length + 1 + w.length <= maxWidth) {
        current = '$current $w';
      } else {
        lines.add(current);
        if (w.length <= maxWidth) {
          current = w;
        } else {
          lines.add(w.substring(0, maxWidth));
          current = w.substring(maxWidth);
          if (current.length > maxWidth) {
            current = current.substring(0, maxWidth);
          }
        }
      }
    }
    if (current.isNotEmpty) lines.add(current);
    return lines;
  }
}
