import 'dart:convert';
import 'dart:io';
import '../database/db_helper.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../models/product.dart';
import 'bluetooth_printer_service.dart';

class PcBridgeConfig {
  final String ip;
  final int port;
  final String billPrinter;
  final String barcodePrinter;
  final String paperMm;
  final String barcodeMode;
  final bool isBillActive;
  final bool isBarcodeActive;

  const PcBridgeConfig({
    required this.ip,
    required this.port,
    required this.billPrinter,
    required this.barcodePrinter,
    required this.paperMm,
    required this.barcodeMode,
    required this.isBillActive,
    required this.isBarcodeActive,
  });

  bool get isConfigured => ip.isNotEmpty;
}

class PcPingResult {
  final bool success;
  final String ip;
  final int port;
  final String billPrinter;
  final String barcodePrinter;
  final List<String> printers;
  final String message;

  const PcPingResult({
    required this.success,
    required this.ip,
    required this.port,
    required this.billPrinter,
    required this.barcodePrinter,
    required this.printers,
    required this.message,
  });
}

class PcPrintBridgeService {
  static const int defaultPort = 9191;

  static const String keyBillPrintMode = 'print_mode_bill'; // 'PC' | 'BLUETOOTH'
  static const String keyBarcodePrintMode = 'print_mode_barcode'; // 'PC' | 'BLUETOOTH'
  static const String keyPcIp = 'pc_bridge_ip';
  static const String keyPcPort = 'pc_bridge_port';
  static const String keyPcBillPrinter = 'pc_bridge_bill_printer';
  static const String keyPcBarcodePrinter = 'pc_bridge_barcode_printer';
  static const String keyPcBillPaperMm = 'pc_bridge_bill_paper_mm';
  static const String keyPcBarcodeMode = 'pc_bridge_barcode_mode';

  static Future<String> getBillPrintMode() async {
    return await DatabaseHelper.instance.getSetting(keyBillPrintMode, defaultValue: 'BLUETOOTH');
  }

  static Future<String> getBarcodePrintMode() async {
    return await DatabaseHelper.instance.getSetting(keyBarcodePrintMode, defaultValue: 'BLUETOOTH');
  }

  static Future<void> setBillPrintMode(String mode) async {
    await DatabaseHelper.instance.setSetting(keyBillPrintMode, mode == 'PC' ? 'PC' : 'BLUETOOTH');
  }

  static Future<void> setBarcodePrintMode(String mode) async {
    await DatabaseHelper.instance.setSetting(keyBarcodePrintMode, mode == 'PC' ? 'PC' : 'BLUETOOTH');
  }

  static Future<PcBridgeConfig> getSavedConfig() async {
    final db = DatabaseHelper.instance;
    final ip = (await db.getSetting(keyPcIp)).trim();
    final portStr = (await db.getSetting(keyPcPort, defaultValue: '$defaultPort')).trim();
    final billPrinter = (await db.getSetting(keyPcBillPrinter)).trim();
    final barcodePrinter = (await db.getSetting(keyPcBarcodePrinter)).trim();
    final paperMm = (await db.getSetting(keyPcBillPaperMm, defaultValue: '58')).trim();
    final barcodeMode = (await db.getSetting(keyPcBarcodeMode, defaultValue: 'TSPL_50X30')).trim();
    final billMode = await getBillPrintMode();
    final barMode = await getBarcodePrintMode();

    return PcBridgeConfig(
      ip: ip,
      port: int.tryParse(portStr) ?? defaultPort,
      billPrinter: billPrinter,
      barcodePrinter: barcodePrinter,
      paperMm: paperMm == '80' ? '80' : '58',
      barcodeMode: (barcodeMode == 'TSPL_40X25' || barcodeMode == 'ESCPOS_58') ? barcodeMode : 'TSPL_50X30',
      isBillActive: billMode == 'PC' && ip.isNotEmpty,
      isBarcodeActive: barMode == 'PC' && ip.isNotEmpty,
    );
  }

  static Future<void> saveFormatPrefs({String? paperMm, String? barcodeMode}) async {
    final db = DatabaseHelper.instance;
    if (paperMm != null) {
      await db.setSetting(keyPcBillPaperMm, paperMm == '80' ? '80' : '58');
    }
    if (barcodeMode != null) {
      await db.setSetting(keyPcBarcodeMode, barcodeMode);
    }
  }

  static Future<void> disconnectPc() async {
    final db = DatabaseHelper.instance;
    await db.setSetting(keyPcIp, '');
    await db.setSetting(keyPcBillPrinter, '');
    await db.setSetting(keyPcBarcodePrinter, '');
    await db.setSetting(keyBillPrintMode, 'BLUETOOTH');
    await db.setSetting(keyBarcodePrintMode, 'BLUETOOTH');
  }

  /// Parses QR payload ("KIRANA_PC:192.168.1.36,192.168.137.1:9191") or manual IP ("192.168.1.36" / "192.168.1.36:9191").
  static ({List<String> ips, int port})? parseEndpoints(String raw) {
    var clean = raw.trim();
    if (clean.isEmpty) return null;
    if (clean.startsWith('KIRANA_PC:')) {
      clean = clean.substring('KIRANA_PC:'.length).trim();
    } else if (clean.startsWith('http://')) {
      clean = clean.substring('http://'.length).trim();
    } else if (clean.startsWith('https://')) {
      clean = clean.substring('https://'.length).trim();
    }
    clean = clean.split('/').first.trim();
    if (clean.isEmpty) return null;

    int port = defaultPort;
    String hostPart = clean;
    final colonIdx = clean.lastIndexOf(':');
    if (colonIdx > 0) {
      final maybePort = int.tryParse(clean.substring(colonIdx + 1).trim());
      if (maybePort != null && maybePort > 0 && maybePort <= 65535) {
        port = maybePort;
        hostPart = clean.substring(0, colonIdx).trim();
      }
    }

    final ips = hostPart
        .split(',')
        .map((e) => e.trim())
        .where((ip) => _isValidIpv4OrHost(ip))
        .toList();
    if (ips.isEmpty) return null;
    return (ips: ips, port: port);
  }

  static bool _isValidIpv4OrHost(String s) {
    if (s.isEmpty) return false;
    final ipv4 = RegExp(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$');
    final m = ipv4.firstMatch(s);
    if (m != null) {
      for (var i = 1; i <= 4; i++) {
        final oct = int.tryParse(m.group(i) ?? '') ?? -1;
        if (oct < 0 || oct > 255) return false;
      }
      return true;
    }
    // Allow hostname like DESKTOP-XYZ.local (must not end with dot or contain spaces)
    return !s.endsWith('.') && !s.contains(' ') && !s.contains('..');
  }

  /// Backward-compatible single endpoint parser.
  static ({String ip, int port})? parseEndpoint(String raw) {
    final parsed = parseEndpoints(raw);
    if (parsed == null || parsed.ips.isEmpty) return null;
    return (ip: parsed.ips.first, port: parsed.port);
  }

  static Future<({bool ok, String ip, int port, String billPrinter, String barcodePrinter, List<String> printers, String error})>
      _probeSingleHost(String ip, int port, {Duration timeout = const Duration(seconds: 4)}) async {
    HttpClient? client;
    try {
      client = HttpClient()..connectionTimeout = timeout;
      final uri = Uri.parse('http://$ip:$port/ping');
      final req = await client.getUrl(uri).timeout(timeout);
      final resp = await req.close().timeout(timeout);

      if (resp.statusCode != HttpStatus.ok) {
        return (
          ok: false,
          ip: ip,
          port: port,
          billPrinter: '',
          barcodePrinter: '',
          printers: const <String>[],
          error: 'HTTP ${resp.statusCode}',
        );
      }

      final body = await resp.transform(utf8.decoder).join();
      final decoded = jsonDecode(body);
      if (decoded is! Map<String, dynamic> || decoded['ok'] != true) {
        return (
          ok: false,
          ip: ip,
          port: port,
          billPrinter: '',
          barcodePrinter: '',
          printers: const <String>[],
          error: 'Not Kirana Print Bridge',
        );
      }

      return (
        ok: true,
        ip: ip,
        port: port,
        billPrinter: (decoded['billPrinter']?.toString() ?? '').trim(),
        barcodePrinter: (decoded['barcodePrinter']?.toString() ?? '').trim(),
        printers: (decoded['printers'] is List)
            ? (decoded['printers'] as List).map((e) => e.toString()).toList()
            : <String>[],
        error: '',
      );
    } catch (e) {
      return (
        ok: false,
        ip: ip,
        port: port,
        billPrinter: '',
        barcodePrinter: '',
        printers: const <String>[],
        error: e.toString(),
      );
    } finally {
      client?.close(force: true);
    }
  }

  static Future<PcPingResult> _saveProbeSuccess(
    ({bool ok, String ip, int port, String billPrinter, String barcodePrinter, List<String> printers, String error}) hit, {
    required bool activateBill,
    required bool activateBarcode,
  }) async {
    final db = DatabaseHelper.instance;
    await db.setSetting(keyPcIp, hit.ip);
    await db.setSetting(keyPcPort, '${hit.port}');
    await db.setSetting(keyPcBillPrinter, hit.billPrinter);
    await db.setSetting(keyPcBarcodePrinter, hit.barcodePrinter);
    if (activateBill) {
      await db.setSetting(keyBillPrintMode, 'PC');
    }
    if (activateBarcode) {
      await db.setSetting(keyBarcodePrintMode, 'PC');
    }
    return PcPingResult(
      success: true,
      ip: hit.ip,
      port: hit.port,
      billPrinter: hit.billPrinter,
      barcodePrinter: hit.barcodePrinter,
      printers: hit.printers,
      message: 'Computer (${hit.ip}:${hit.port}) successfully connected!',
    );
  }

  /// Connects to KiranaPrintBridge running on Shop Computer (tries multiple IPs if QR contains multiple).
  static Future<PcPingResult> pingAndSave(
    String rawIpOrQr, {
    int? overridePort,
    bool activateBill = true,
    bool activateBarcode = true,
  }) async {
    final parsed = parseEndpoints(rawIpOrQr);
    if (parsed == null) {
      return const PcPingResult(
        success: false,
        ip: '',
        port: defaultPort,
        billPrinter: '',
        barcodePrinter: '',
        printers: [],
        message: 'Valid Computer IP address daalein (jaise 192.168.1.36).',
      );
    }

    final port = overridePort ?? parsed.port;
    final results = await Future.wait(
      parsed.ips.map((ip) => _probeSingleHost(ip, port)),
    );
    for (final r in results) {
      if (r.ok) {
        return await _saveProbeSuccess(
          r,
          activateBill: activateBill,
          activateBarcode: activateBarcode,
        );
      }
    }

    final primaryIp = parsed.ips.first;
    final errDetail = results.first.error;
    return PcPingResult(
      success: false,
      ip: primaryIp,
      port: port,
      billPrinter: '',
      barcodePrinter: '',
      printers: const [],
      message:
          'Computer (${parsed.ips.join(", ")}:$port) connect nahi hua.\nCheck karein:\n1) PC me KiranaPrintBridge.exe chalu hai\n2) Mobile aur PC ek hi Wi-Fi / Hotspot par hain\n3) PC me "Allow Windows Firewall" dabaya hai.\n(${errDetail.length > 90 ? "${errDetail.substring(0, 90)}..." : errDetail})',
    );
  }

  /// Auto-discovers KiranaPrintBridge.exe on the phone's current Wi-Fi / Hotspot subnet!
  static Future<PcPingResult> discoverBridgeOnLan({
    int port = defaultPort,
    bool activateBill = true,
    bool activateBarcode = true,
  }) async {
    final candidateIps = <String>{};
    try {
      final ifaces = await NetworkInterface.list(
        type: InternetAddressType.IPv4,
        includeLoopback: false,
      );
      for (final iface in ifaces) {
        for (final addr in iface.addresses) {
          final ip = addr.address;
          if (ip.startsWith('127.') || ip.startsWith('169.254.')) continue;
          final parts = ip.split('.');
          if (parts.length == 4) {
            final prefix = '${parts[0]}.${parts[1]}.${parts[2]}';
            // Prioritize router / hotspot gateway .1 and full /24 range
            candidateIps.add('$prefix.1');
            for (var host = 2; host <= 254; host++) {
              final target = '$prefix.$host';
              if (target != ip) candidateIps.add(target);
            }
          }
        }
      }
    } catch (_) {}

    // Common Windows Mobile Hotspot IP fallback
    candidateIps.add('192.168.137.1');

    if (candidateIps.isEmpty) {
      return const PcPingResult(
        success: false,
        ip: '',
        port: defaultPort,
        billPrinter: '',
        barcodePrinter: '',
        printers: [],
        message: 'Phone Wi-Fi ya Hotspot se connected nahi hai. Pehle Wi-Fi / Hotspot on karein.',
      );
    }

    final list = candidateIps.toList();
    const chunkSize = 64;
    for (var i = 0; i < list.length; i += chunkSize) {
      final chunk = list.sublist(i, i + chunkSize > list.length ? list.length : i + chunkSize);
      final probes = await Future.wait(
        chunk.map((ip) => _probeSingleHost(ip, port, timeout: const Duration(milliseconds: 850))),
      );
      for (final hit in probes) {
        if (hit.ok) {
          return await _saveProbeSuccess(
            hit,
            activateBill: activateBill,
            activateBarcode: activateBarcode,
          );
        }
      }
    }

    return PcPingResult(
      success: false,
      ip: '',
      port: port,
      billPrinter: '',
      barcodePrinter: '',
      printers: const [],
      message:
          'Wi-Fi par koi Computer Bridge nahi mila (Port $port).\nCheck karein ki PC me "KiranaPrintBridge.exe" open hai aur Firewall allowed hai.',
    );
  }

  static Future<BtPrintResult> _postRawToPc({
    required String ip,
    required int port,
    required String role,
    required List<int> bytes,
    required String fallbackText,
  }) async {
    HttpClient? client;
    try {
      client = HttpClient()..connectionTimeout = const Duration(seconds: 4);
      final uri = Uri.parse('http://$ip:$port/print-raw');
      final bodyBytes = utf8.encode(jsonEncode({
        'role': role,
        'data_base64': base64Encode(bytes),
        'fallback_text': fallbackText,
      }));
      final req = await client.postUrl(uri).timeout(const Duration(seconds: 5));
      req.headers.contentType = ContentType.json;
      req.contentLength = bodyBytes.length;
      req.add(bodyBytes);

      final resp = await req.close().timeout(const Duration(seconds: 10));
      final body = await resp.transform(utf8.decoder).join();
      final decoded = jsonDecode(body);

      if (resp.statusCode == HttpStatus.ok && decoded is Map<String, dynamic> && decoded['ok'] == true) {
        final msg = decoded['message']?.toString() ?? 'Printed on Computer Printer!';
        return BtPrintResult(success: true, message: msg);
      }

      final err = (decoded is Map<String, dynamic> ? decoded['error']?.toString() : null) ??
          'PC Print error HTTP ${resp.statusCode}';
      return BtPrintResult(success: false, message: err);
    } catch (e) {
      return BtPrintResult(
        success: false,
        message: 'Computer Printer ($ip:$port) reach nahi hua. Check karein ki PC aur Bridge ON hain.',
      );
    } finally {
      client?.close(force: true);
    }
  }

  static Future<BtPrintResult> sendBillToPc({
    required Invoice invoice,
    required List<InvoiceItem> items,
    required String storeName,
    required String storePhone,
    required String storeAddress,
  }) async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Computer Printer IP set nahi hai.',
      );
    }

    final bytes = BluetoothPrinterService.buildReceiptEscPosBytes(
      invoice: invoice,
      items: items,
      storeName: storeName,
      storePhone: storePhone,
      storeAddress: storeAddress,
      paperMm: cfg.paperMm,
    );

    final mrpTotal = items.fold<double>(0.0, (s, it) => s + it.mrpSubtotal);
    final finalTotal = invoice.totalAmount;
    final youSave = (mrpTotal - finalTotal) > 0 ? (mrpTotal - finalTotal) : 0.0;

    final plain = StringBuffer()
      ..writeln(storeName.toUpperCase())
      ..writeln('--------------------------------')
      ..writeln('Bill: ${invoice.invoiceNumber}')
      ..writeln('Cust: ${invoice.customerName}')
      ..writeln('--------------------------------')
      ..writeln('Item / Qty   MRP    Sale     Amt')
      ..writeln('--------------------------------');
    for (final it in items) {
      final q = it.quantity % 1 == 0 ? '${it.quantity.toInt()}' : it.quantity.toStringAsFixed(2);
      plain.writeln(it.productName);
      plain.writeln(
        '${q.padRight(5)} ${it.effectiveMrp.toStringAsFixed(2).padLeft(7)} ${it.sellingPrice.toStringAsFixed(2).padLeft(7)} ${it.subtotal.toStringAsFixed(2).padLeft(10)}',
      );
    }
    plain
      ..writeln('--------------------------------')
      ..writeln('MRP TOTAL: Rs.${mrpTotal.toStringAsFixed(2)}');
    if (invoice.discount > 0) {
      plain.writeln('Discount : -Rs.${invoice.discount.toStringAsFixed(2)}');
    }
    plain
      ..writeln('TOTAL: Rs.${finalTotal.toStringAsFixed(2)}')
      ..writeln('YOU SAVE: Rs.${youSave.toStringAsFixed(2)}')
      ..writeln('Payment: ${invoice.paymentMode.toUpperCase()}');

    return await _postRawToPc(
      ip: cfg.ip,
      port: cfg.port,
      role: 'bill',
      bytes: bytes,
      fallbackText: plain.toString(),
    );
  }

  static Future<BtPrintResult> sendBarcodeToPc({
    required Product product,
    required String storeName,
    int copies = 1,
    String? overrideMode,
  }) async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const BtPrintResult(
        success: false,
        printerNotConfigured: true,
        message: 'Computer Printer IP set nahi hai.',
      );
    }

    final mode = overrideMode ?? cfg.barcodeMode;
    final bytes = BluetoothPrinterService.buildBarcodeLabelBytes(
      product: product,
      storeName: storeName,
      copies: copies,
      mode: mode,
    );

    final fallback = '${storeName.toUpperCase()}\n${product.name} (${product.unit})\n'
        'Barcode: ${product.barcode}\nMRP: Rs.${product.sellingPrice.toStringAsFixed(2)} | SKS: Rs.${product.sksPrice.toStringAsFixed(2)}';

    return await _postRawToPc(
      ip: cfg.ip,
      port: cfg.port,
      role: 'barcode',
      bytes: bytes,
      fallbackText: fallback,
    );
  }

  static Future<BtPrintResult> testPrintBillOnPc() async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const BtPrintResult(success: false, printerNotConfigured: true, message: 'Pehle PC connect karein.');
    }
    final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final inv = Invoice(
      invoiceNumber: 'TEST-PC-001',
      customerName: 'Test Customer',
      totalAmount: 100.0,
      totalCost: 80.0,
      totalProfit: 20.0,
      paymentMode: 'Cash',
      createdAt: DateTime.now().toIso8601String(),
    );
    final item = InvoiceItem(
      invoiceId: 0,
      productId: 0,
      productName: 'Sample Item 1kg',
      barcode: '8901234567890',
      quantity: 1,
      unit: '1kg',
      costPrice: 80.0,
      sellingPrice: 100.0,
      mrpPrice: 120.0,
    );
    return await sendBillToPc(
      invoice: inv,
      items: [item],
      storeName: storeName,
      storePhone: '',
      storeAddress: 'PC Print Bridge Test (${cfg.paperMm}mm)',
    );
  }

  static Future<BtPrintResult> testPrintBarcodeOnPc() async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const BtPrintResult(success: false, printerNotConfigured: true, message: 'Pehle PC connect karein.');
    }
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
    return await sendBarcodeToPc(product: sample, storeName: storeName, copies: 1);
  }
}
