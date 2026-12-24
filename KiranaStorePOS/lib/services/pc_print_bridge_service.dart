import 'dart:async';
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
  final String bridgeVersion;
  final List<String> printers;
  final String paperMm;
  final String barcodeMode;
  final double barcodeWidthMm;
  final double barcodeHeightMm;
  final double barcodeGapMm;
  final double barcodeOffsetXMm;
  final double barcodeOffsetYMm;
  final String barcodeFontStyle;
  final bool isBillActive;
  final bool isBarcodeActive;

  const PcBridgeConfig({
    required this.ip,
    required this.port,
    required this.billPrinter,
    required this.barcodePrinter,
    this.bridgeVersion = '',
    this.printers = const <String>[],
    required this.paperMm,
    required this.barcodeMode,
    this.barcodeWidthMm = 50.0,
    this.barcodeHeightMm = 25.0,
    this.barcodeGapMm = 3.0,
    this.barcodeOffsetXMm = 0.0,
    this.barcodeOffsetYMm = 0.0,
    this.barcodeFontStyle = 'MODERN',
    required this.isBillActive,
    required this.isBarcodeActive,
  });

  bool get isConfigured => ip.isNotEmpty;

  bool get isBridgeOutdated {
    if (!isConfigured) return false;
    final parts = RegExp(r'\d+').allMatches(bridgeVersion).map((m) => int.parse(m.group(0)!)).toList();
    if (parts.isEmpty) return true;
    const minVer = [1, 4, 16];
    for (int i = 0; i < minVer.length; i++) {
      final v = i < parts.length ? parts[i] : 0;
      if (v < minVer[i]) return true;
      if (v > minVer[i]) return false;
    }
    return false;
  }

  String get barcodeSizeSummary {
    if (barcodeMode == 'ESCPOS_58') return '58mm Bill Paper';
    String fmt(double v) => (v - v.roundToDouble()).abs() < 0.05 ? '${v.round()}' : v.toStringAsFixed(1);
    return '${fmt(barcodeWidthMm)}×${fmt(barcodeHeightMm)} mm';
  }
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
  static const int discoveryPort = 9192;

  static const String keyBillPrintMode = 'print_mode_bill'; // 'PC' | 'BLUETOOTH'
  static const String keyBarcodePrintMode = 'print_mode_barcode'; // 'PC' | 'BLUETOOTH'
  static const String keyPcIp = 'pc_bridge_ip';
  static const String keyPcAllIps = 'pc_bridge_all_ips';
  static const String keyPcPort = 'pc_bridge_port';
  static const String keyPcBillPrinter = 'pc_bridge_bill_printer';
  static const String keyPcBarcodePrinter = 'pc_bridge_barcode_printer';
  static const String keyPcBridgeVersion = 'pc_bridge_version';
  static const String keyPcPrinters = 'pc_bridge_printers';
  static const String keyPcBillPaperMm = 'pc_bridge_bill_paper_mm';
  static const String keyPcBarcodeMode = 'pc_bridge_barcode_mode';
  static const String keyPcBarcodeFontStyle = 'barcode_label_font_style'; // 'MODERN' | 'STYLISH' | 'CLASSIC' | 'PRINTER'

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
    final bridgeVersion = (await db.getSetting(keyPcBridgeVersion)).trim();
    final printersRaw = (await db.getSetting(keyPcPrinters)).trim();
    final rawPaperMm = (await db.getSetting(keyPcBillPaperMm)).trim();
    final lowerBillPrinter = billPrinter.toLowerCase();
    final is80mmPrinter = lowerBillPrinter.contains('t82') ||
        lowerBillPrinter.contains('t88') ||
        lowerBillPrinter.contains('80') ||
        lowerBillPrinter.contains('pos-80') ||
        lowerBillPrinter.contains('rp80');
    final paperMm = rawPaperMm == '80' || (rawPaperMm.isEmpty && is80mmPrinter) ? '80' : '58';
    final rawBarcodeMode = (await db.getSetting(keyPcBarcodeMode, defaultValue: 'TSPL_50X25')).trim();
    final validModes = {'TSPL_50X25', 'TSPL_50X30', 'TSPL_40X25', 'TSPL_38X25', 'TSPL_CUSTOM', 'ESCPOS_58'};
    final barcodeMode = validModes.contains(rawBarcodeMode) ? rawBarcodeMode : 'TSPL_50X25';
    final rawFontStyle = (await db.getSetting(keyPcBarcodeFontStyle, defaultValue: 'MODERN')).trim().toUpperCase();
    final fontStyle = {'MODERN', 'STYLISH', 'CLASSIC', 'PRINTER'}.contains(rawFontStyle) ? rawFontStyle : 'MODERN';
    final dims = await BluetoothPrinterService.getBarcodeDimensions();
    final spec = BluetoothPrinterService.parseLabelDimensions(
      mode: barcodeMode,
      widthMm: dims.widthMm,
      heightMm: dims.heightMm,
      gapMm: dims.gapMm,
    );
    final billMode = await getBillPrintMode();
    final barMode = await getBarcodePrintMode();

    List<String> printers = const <String>[];
    if (printersRaw.isNotEmpty) {
      try {
        final decoded = jsonDecode(printersRaw);
        if (decoded is List) {
          printers = decoded.map((e) => e.toString().trim()).where((e) => e.isNotEmpty).toList();
        }
      } catch (_) {}
    }

    return PcBridgeConfig(
      ip: ip,
      port: int.tryParse(portStr) ?? defaultPort,
      billPrinter: billPrinter,
      barcodePrinter: barcodePrinter,
      bridgeVersion: bridgeVersion,
      printers: printers,
      paperMm: paperMm == '80' ? '80' : '58',
      barcodeMode: barcodeMode,
      barcodeWidthMm: spec.widthMm,
      barcodeHeightMm: spec.heightMm,
      barcodeGapMm: spec.gapMm,
      barcodeOffsetXMm: dims.offsetXMm,
      barcodeOffsetYMm: dims.offsetYMm,
      barcodeFontStyle: fontStyle,
      isBillActive: billMode == 'PC' && ip.isNotEmpty,
      isBarcodeActive: barMode == 'PC' && ip.isNotEmpty,
    );
  }

  static Future<void> saveFormatPrefs({
    String? paperMm,
    String? barcodeMode,
    double? widthMm,
    double? heightMm,
    double? gapMm,
    double? offsetXMm,
    double? offsetYMm,
    String? fontStyle,
  }) async {
    final db = DatabaseHelper.instance;
    if (paperMm != null) {
      await db.setSetting(keyPcBillPaperMm, paperMm == '80' ? '80' : '58');
    }
    if (fontStyle != null && {'MODERN', 'STYLISH', 'CLASSIC', 'PRINTER'}.contains(fontStyle.toUpperCase())) {
      await db.setSetting(keyPcBarcodeFontStyle, fontStyle.toUpperCase());
    }
    if (barcodeMode != null) {
      await db.setSetting(keyPcBarcodeMode, barcodeMode);
      await BluetoothPrinterService.saveBarcodeLabelSize(
        mode: barcodeMode,
        widthMm: widthMm,
        heightMm: heightMm,
        gapMm: gapMm,
        offsetXMm: offsetXMm,
        offsetYMm: offsetYMm,
      );
    } else if (widthMm != null || heightMm != null || gapMm != null || offsetXMm != null || offsetYMm != null) {
      final cur = await getSavedConfig();
      await BluetoothPrinterService.saveBarcodeLabelSize(
        mode: cur.barcodeMode,
        widthMm: widthMm ?? cur.barcodeWidthMm,
        heightMm: heightMm ?? cur.barcodeHeightMm,
        gapMm: gapMm ?? cur.barcodeGapMm,
        offsetXMm: offsetXMm ?? cur.barcodeOffsetXMm,
        offsetYMm: offsetYMm ?? cur.barcodeOffsetYMm,
      );
    }
  }

  static Future<void> disconnectPc() async {
    final db = DatabaseHelper.instance;
    await db.setSetting(keyPcIp, '');
    await db.setSetting(keyPcBillPrinter, '');
    await db.setSetting(keyPcBarcodePrinter, '');
    await db.setSetting(keyPcBridgeVersion, '');
    await db.setSetting(keyPcPrinters, '');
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

  static Future<({bool ok, String ip, List<String> allIps, int port, String billPrinter, String barcodePrinter, String bridgeVersion, List<String> printers, String error})>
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
          allIps: const <String>[],
          port: port,
          billPrinter: '',
          barcodePrinter: '',
          bridgeVersion: '',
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
          allIps: const <String>[],
          port: port,
          billPrinter: '',
          barcodePrinter: '',
          bridgeVersion: '',
          printers: const <String>[],
          error: 'Not Kirana Print Bridge',
        );
      }

      final allIps = <String>[ip];
      if (decoded['ips'] is List) {
        for (final x in (decoded['ips'] as List)) {
          final s = x.toString().trim();
          if (s.isNotEmpty && !allIps.contains(s)) allIps.add(s);
        }
      }
      final host = (decoded['hostname']?.toString() ?? '').trim();
      if (host.isNotEmpty && !allIps.contains(host)) {
        allIps.add(host);
      }

      return (
        ok: true,
        ip: ip,
        allIps: allIps,
        port: port,
        billPrinter: (decoded['billPrinter']?.toString() ?? '').trim(),
        barcodePrinter: (decoded['barcodePrinter']?.toString() ?? '').trim(),
        bridgeVersion: (decoded['bridgeVersion']?.toString() ?? '').trim(),
        printers: (decoded['printers'] is List)
            ? (decoded['printers'] as List).map((e) => e.toString()).toList()
            : <String>[],
        error: '',
      );
    } catch (e) {
      return (
        ok: false,
        ip: ip,
        allIps: const <String>[],
        port: port,
        billPrinter: '',
        barcodePrinter: '',
        bridgeVersion: '',
        printers: const <String>[],
        error: e.toString(),
      );
    } finally {
      client?.close(force: true);
    }
  }

  static Future<PcPingResult> _saveProbeSuccess(
    ({bool ok, String ip, List<String> allIps, int port, String billPrinter, String barcodePrinter, String bridgeVersion, List<String> printers, String error}) hit, {
    required bool activateBill,
    required bool activateBarcode,
    bool preserveModes = false,
  }) async {
    final db = DatabaseHelper.instance;
    await db.setSetting(keyPcIp, hit.ip);
    await db.setSetting(keyPcAllIps, hit.allIps.join(','));
    await db.setSetting(keyPcPort, '${hit.port}');
    await db.setSetting(keyPcBillPrinter, hit.billPrinter);
    await db.setSetting(keyPcBarcodePrinter, hit.barcodePrinter);
    await db.setSetting(keyPcBridgeVersion, hit.bridgeVersion);
    await db.setSetting(keyPcPrinters, jsonEncode(hit.printers));
    if (!preserveModes) {
      if (activateBill) {
        await db.setSetting(keyBillPrintMode, 'PC');
      }
      if (activateBarcode) {
        await db.setSetting(keyBarcodePrintMode, 'PC');
      }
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

  /// Silently syncs live Bill/Barcode printer choices & list from already connected PC Bridge.
  static Future<PcPingResult?> syncFromSavedIp({Duration timeout = const Duration(seconds: 2)}) async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) return null;

    final savedAll = (await DatabaseHelper.instance.getSetting(keyPcAllIps))
        .split(',')
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toList();
    final candidates = <String>{cfg.ip, ...savedAll}.toList();

    for (final ip in candidates) {
      final hit = await _probeSingleHost(ip, cfg.port, timeout: timeout);
      if (hit.ok) {
        return await _saveProbeSuccess(
          hit,
          activateBill: false,
          activateBarcode: false,
          preserveModes: true,
        );
      }
    }
    return null;
  }

  /// Updates Bill / Barcode printer selection on PC Bridge directly from mobile and syncs local config.
  static Future<PcPingResult> setRemotePrinters({
    String? billPrinter,
    String? barcodePrinter,
    bool refreshWindowsPrinters = false,
  }) async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const PcPingResult(
        success: false,
        ip: '',
        port: defaultPort,
        billPrinter: '',
        barcodePrinter: '',
        printers: [],
        message: 'Pehle PC connect karein.',
      );
    }

    Future<PcPingResult?> tryPost(String host, int port) async {
      HttpClient? client;
      try {
        client = HttpClient()..connectionTimeout = const Duration(seconds: 3);
        final path = refreshWindowsPrinters ? '/refresh-printers' : '/set-printers';
        final uri = Uri.parse('http://$host:$port$path');
        final req = await client.postUrl(uri).timeout(const Duration(seconds: 3));
        req.headers.contentType = ContentType.json;
        final payload = <String, dynamic>{};
        if (billPrinter != null) payload['billPrinter'] = billPrinter;
        if (barcodePrinter != null) payload['barcodePrinter'] = barcodePrinter;
        final bodyBytes = utf8.encode(jsonEncode(payload));
        req.contentLength = bodyBytes.length;
        req.add(bodyBytes);

        final resp = await req.close().timeout(const Duration(seconds: 4));
        final body = await resp.transform(utf8.decoder).join();
        final decoded = jsonDecode(body);
        if (resp.statusCode == HttpStatus.ok && decoded is Map<String, dynamic> && decoded['ok'] == true) {
          final printers = (decoded['printers'] is List)
              ? (decoded['printers'] as List).map((e) => e.toString()).toList()
              : cfg.printers;
          final billP = (decoded['billPrinter']?.toString() ?? cfg.billPrinter).trim();
          final barP = (decoded['barcodePrinter']?.toString() ?? cfg.barcodePrinter).trim();
          final db = DatabaseHelper.instance;
          await db.setSetting(keyPcBillPrinter, billP);
          await db.setSetting(keyPcBarcodePrinter, barP);
          await db.setSetting(keyPcPrinters, jsonEncode(printers));
          if (billPrinter != null) await setBillPrintMode('PC');
          if (barcodePrinter != null) await setBarcodePrintMode('PC');
          return PcPingResult(
            success: true,
            ip: host,
            port: port,
            billPrinter: billP,
            barcodePrinter: barP,
            printers: printers,
            message: refreshWindowsPrinters
                ? 'PC ke printers refresh ho gaye!'
                : 'Printer selection PC Bridge par save ho gaya!',
          );
        }
        return PcPingResult(
          success: false,
          ip: host,
          port: port,
          billPrinter: cfg.billPrinter,
          barcodePrinter: cfg.barcodePrinter,
          printers: cfg.printers,
          message: (decoded is Map<String, dynamic> ? decoded['error']?.toString() : null) ??
              'PC printer update failed (HTTP ${resp.statusCode}).',
        );
      } catch (_) {
        return null;
      } finally {
        client?.close(force: true);
      }
    }

    final direct = await tryPost(cfg.ip, cfg.port);
    if (direct != null) return direct;

    // Auto-discover if PC IP changed on Wi-Fi / Hotspot
    final found = await discoverBridgeOnLan(port: cfg.port, preserveModes: true);
    if (found.success && found.ip.isNotEmpty) {
      final retry = await tryPost(found.ip, found.port);
      if (retry != null) return retry;
    }

    return PcPingResult(
      success: false,
      ip: cfg.ip,
      port: cfg.port,
      billPrinter: cfg.billPrinter,
      barcodePrinter: cfg.barcodePrinter,
      printers: cfg.printers,
      message: 'PC (${cfg.ip}:${cfg.port}) se connect nahi ho paya. Naya KiranaPrintBridge.exe chalu karein.',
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

  /// Instant ~500ms UDP broadcast discovery across any Wi-Fi / Hotspot subnet.
  static Future<List<String>> _discoverViaUdpBroadcast() async {
    final found = <String>{};
    RawDatagramSocket? sock;
    try {
      sock = await RawDatagramSocket.bind(InternetAddress.anyIPv4, 0);
      sock.broadcastEnabled = true;

      sock.listen((event) {
        if (event != RawSocketEvent.read) return;
        final dg = sock?.receive();
        if (dg == null) return;
        found.add(dg.address.address);
        try {
          final parsed = jsonDecode(utf8.decode(dg.data));
          if (parsed is Map && parsed['ok'] == true) {
            final primary = (parsed['ip']?.toString() ?? '').trim();
            if (primary.isNotEmpty) found.add(primary);
            if (parsed['ips'] is List) {
              for (final x in (parsed['ips'] as List)) {
                final s = x.toString().trim();
                if (s.isNotEmpty) found.add(s);
              }
            }
          }
        } catch (_) {}
      });

      final targets = <InternetAddress>{InternetAddress('255.255.255.255')};
      try {
        final ifaces = await NetworkInterface.list(type: InternetAddressType.IPv4, includeLoopback: false);
        for (final iface in ifaces) {
          for (final addr in iface.addresses) {
            final parts = addr.address.split('.');
            if (parts.length == 4 && !addr.address.startsWith('127.') && !addr.address.startsWith('169.254.')) {
              targets.add(InternetAddress('${parts[0]}.${parts[1]}.${parts[2]}.255'));
            }
          }
        }
      } catch (_) {}

      final msg = utf8.encode('KIRANA_DISCOVER');
      for (final target in targets) {
        try {
          sock.send(msg, target, discoveryPort);
        } catch (_) {}
      }
      await Future.delayed(const Duration(milliseconds: 350));
      for (final target in targets) {
        try {
          sock.send(msg, target, discoveryPort);
        } catch (_) {}
      }
      await Future.delayed(const Duration(milliseconds: 350));
    } catch (_) {
    } finally {
      sock?.close();
    }
    return found.where((ip) => _isValidIpv4OrHost(ip)).toList();
  }

  /// Auto-discovers KiranaPrintBridge.exe via fast UDP Broadcast first, then HTTP /24 subnet scan.
  static Future<PcPingResult> discoverBridgeOnLan({
    int port = defaultPort,
    bool activateBill = true,
    bool activateBarcode = true,
    bool preserveModes = false,
  }) async {
    // Stage 1: Instant UDP broadcast discovery (~700ms) + previously seen alternate IPs
    final udpCandidates = await _discoverViaUdpBroadcast();
    final savedAllRaw = await DatabaseHelper.instance.getSetting(keyPcAllIps);
    final quickCandidates = <String>{
      ...udpCandidates,
      ...savedAllRaw.split(',').map((e) => e.trim()).where((e) => e.isNotEmpty),
      '192.168.137.1',
    }.toList();

    if (quickCandidates.isNotEmpty) {
      final quickProbes = await Future.wait(
        quickCandidates.map((ip) => _probeSingleHost(ip, port, timeout: const Duration(milliseconds: 1500))),
      );
      for (final hit in quickProbes) {
        if (hit.ok) {
          return await _saveProbeSuccess(
            hit,
            activateBill: activateBill,
            activateBarcode: activateBarcode,
            preserveModes: preserveModes,
          );
        }
      }
    }

    // Stage 2: HTTP /24 subnet scan on all active phone Wi-Fi / Hotspot interfaces
    final candidateIps = <String>{};
    final phoneIps = <String>[];
    try {
      final ifaces = await NetworkInterface.list(
        type: InternetAddressType.IPv4,
        includeLoopback: false,
      );
      for (final iface in ifaces) {
        for (final addr in iface.addresses) {
          final ip = addr.address;
          if (ip.startsWith('127.') || ip.startsWith('169.254.')) continue;
          phoneIps.add(ip);
          final parts = ip.split('.');
          if (parts.length == 4) {
            final prefix = '${parts[0]}.${parts[1]}.${parts[2]}';
            candidateIps.add('$prefix.1');
            for (var host = 2; host <= 254; host++) {
              final target = '$prefix.$host';
              if (target != ip) candidateIps.add(target);
            }
          }
        }
      }
    } catch (_) {}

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
            preserveModes: preserveModes,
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
          'Wi-Fi par Computer Bridge nahi mila (Phone IP: ${phoneIps.join(", ")}, Port $port).\nCheck karein:\n1) PC me naya KiranaPrintBridge.exe open hai\n2) PC me "Allow Windows Firewall" dabaya hai\n3) Phone aur PC ek hi Wi-Fi/Hotspot par hain.',
    );
  }

  static Future<({bool reachable, BtPrintResult result})> _sendSinglePost({
    required String ip,
    required int port,
    required List<int> bodyBytes,
  }) async {
    HttpClient? client;
    try {
      client = HttpClient()..connectionTimeout = const Duration(seconds: 3);
      final uri = Uri.parse('http://$ip:$port/print-raw');
      final req = await client.postUrl(uri).timeout(const Duration(seconds: 4));
      req.headers.contentType = ContentType.json;
      req.contentLength = bodyBytes.length;
      req.add(bodyBytes);

      final resp = await req.close().timeout(const Duration(seconds: 12));
      final body = await resp.transform(utf8.decoder).join();
      final decoded = jsonDecode(body);

      if (decoded is Map<String, dynamic>) {
        final remoteBill = (decoded['billPrinter']?.toString() ?? '').trim();
        final remoteBar = (decoded['barcodePrinter']?.toString() ?? '').trim();
        final remoteVer = (decoded['bridgeVersion']?.toString() ?? '').trim();
        if (remoteBill.isNotEmpty) {
          await DatabaseHelper.instance.setSetting(keyPcBillPrinter, remoteBill);
        }
        if (remoteBar.isNotEmpty) {
          await DatabaseHelper.instance.setSetting(keyPcBarcodePrinter, remoteBar);
        }
        await DatabaseHelper.instance.setSetting(keyPcBridgeVersion, remoteVer);
      }

      if (resp.statusCode == HttpStatus.ok && decoded is Map<String, dynamic> && decoded['ok'] == true) {
        final msg = decoded['message']?.toString() ?? 'Printed on Computer Printer!';
        return (reachable: true, result: BtPrintResult(success: true, message: msg));
      }

      final err = (decoded is Map<String, dynamic> ? decoded['error']?.toString() : null) ??
          'PC Print error HTTP ${resp.statusCode}';
      return (reachable: true, result: BtPrintResult(success: false, message: err));
    } catch (_) {
      return (
        reachable: false,
        result: BtPrintResult(
          success: false,
          message: 'Computer Printer ($ip:$port) reach nahi hua. Check karein ki PC aur Bridge ON hain.',
        ),
      );
    } finally {
      client?.close(force: true);
    }
  }

  static Future<BtPrintResult> _postRawToPc({
    required String ip,
    required int port,
    required String role,
    required List<int> bytes,
    required String fallbackText,
    Map<String, dynamic>? labelData,
  }) async {
    final payload = <String, dynamic>{
      'role': role,
      'data_base64': base64Encode(bytes),
      'fallback_text': fallbackText,
    };
    if (labelData != null) {
      payload['label'] = labelData;
    }
    final bodyBytes = utf8.encode(jsonEncode(payload));

    // 1. Fast direct try to saved IP
    final direct = await _sendSinglePost(ip: ip, port: port, bodyBytes: bodyBytes);
    if (direct.reachable) return direct.result;

    // 2. Self-healing: PC's DHCP/Hotspot IP may have changed -> auto-discover & retry silently!
    final rediscovered = await discoverBridgeOnLan(
      port: port,
      preserveModes: true,
    );
    if (rediscovered.success && rediscovered.ip.isNotEmpty) {
      final retry = await _sendSinglePost(ip: rediscovered.ip, port: port, bodyBytes: bodyBytes);
      if (retry.reachable) return retry.result;
    }

    return direct.result;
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

    final cleanBarcode = product.barcode.trim();
    if (cleanBarcode.isEmpty) {
      return const BtPrintResult(
        success: false,
        message: 'Product ka barcode khali hai. Pehle Auto Barcode ya barcode number daalein.',
      );
    }

    final mode = overrideMode ?? cfg.barcodeMode;
    final spec = BluetoothPrinterService.parseLabelDimensions(
      mode: mode,
      widthMm: cfg.barcodeWidthMm,
      heightMm: cfg.barcodeHeightMm,
      gapMm: cfg.barcodeGapMm,
    );
    final bytes = BluetoothPrinterService.buildBarcodeLabelBytes(
      product: product,
      storeName: storeName,
      copies: copies,
      mode: mode,
      widthMm: spec.widthMm,
      heightMm: spec.heightMm,
      gapMm: spec.gapMm,
      offsetXMm: cfg.barcodeOffsetXMm,
      offsetYMm: cfg.barcodeOffsetYMm,
    );

    final mrpText = 'MRP:${product.sellingPrice.toStringAsFixed(0)}';
    final sksVal = product.sksPrice > 0 ? product.sksPrice : product.sellingPrice;
    final sksText = 'SP\'S:Rs.${sksVal.toStringAsFixed(2)}';
    final fallback = '${storeName.toUpperCase()}\n${product.name} (${product.unit})\n'
        'Barcode: $cleanBarcode\nMRP: Rs.${product.sellingPrice.toStringAsFixed(2)} | SP\'S: Rs.${sksVal.toStringAsFixed(2)}';

    return await _postRawToPc(
      ip: cfg.ip,
      port: cfg.port,
      role: 'barcode',
      bytes: bytes,
      fallbackText: fallback,
      labelData: {
        'store': storeName.isNotEmpty ? storeName.toUpperCase() : 'KIRANA STORE',
        'name': '${product.name} (${product.unit})',
        'barcode': cleanBarcode,
        'mrp_text': mrpText,
        'sks_text': sksText,
        'copies': copies < 1 ? 1 : copies,
        'mode': mode,
        'width_mm': spec.widthMm,
        'height_mm': spec.heightMm,
        'gap_mm': spec.gapMm,
        'offset_x_mm': cfg.barcodeOffsetXMm,
        'offset_y_mm': cfg.barcodeOffsetYMm,
        'font_style': cfg.barcodeFontStyle,
      },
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

  /// Sends TSPL GAPDETECT + HOME roll-sensor calibration to the selected PC barcode printer.
  static Future<BtPrintResult> calibrateBarcodeOnPc() async {
    final cfg = await getSavedConfig();
    if (!cfg.isConfigured) {
      return const BtPrintResult(success: false, printerNotConfigured: true, message: 'Pehle PC connect karein.');
    }
    final spec = BluetoothPrinterService.parseLabelDimensions(
      mode: cfg.barcodeMode,
      widthMm: cfg.barcodeWidthMm,
      heightMm: cfg.barcodeHeightMm,
      gapMm: cfg.barcodeGapMm,
    );
    if (spec.isEscPos58) {
      return const BtPrintResult(success: false, message: '58mm Bill Paper par calibration nahi hoti.');
    }
    final bodyBytes = utf8.encode(jsonEncode({
      'width_mm': spec.widthMm,
      'height_mm': spec.heightMm,
      'gap_mm': spec.gapMm,
    }));

    Future<({bool reachable, BtPrintResult result})> tryCal(String host) async {
      HttpClient? client;
      try {
        client = HttpClient()..connectionTimeout = const Duration(seconds: 3);
        final uri = Uri.parse('http://$host:${cfg.port}/calibrate-barcode');
        final req = await client.postUrl(uri).timeout(const Duration(seconds: 3));
        req.headers.contentType = ContentType.json;
        req.contentLength = bodyBytes.length;
        req.add(bodyBytes);
        final resp = await req.close().timeout(const Duration(seconds: 8));
        final body = await resp.transform(utf8.decoder).join();
        if (resp.statusCode == HttpStatus.notFound) {
          return (
            reachable: true,
            result: const BtPrintResult(
              success: false,
              message: 'PC par purana KiranaPrintBridge.exe chalu hai. Naya v1.4.16 EXE chalayein.',
            ),
          );
        }
        final decoded = jsonDecode(body);
        if (resp.statusCode == HttpStatus.ok && decoded is Map<String, dynamic> && decoded['ok'] == true) {
          return (
            reachable: true,
            result: BtPrintResult(
              success: true,
              message: decoded['message']?.toString() ?? 'Barcode Roll calibrate ho gaya!',
            ),
          );
        }
        return (
          reachable: true,
          result: BtPrintResult(
            success: false,
            message: (decoded is Map<String, dynamic> ? decoded['error']?.toString() : null) ?? 'Calibration failed.',
          ),
        );
      } catch (_) {
        return (
          reachable: false,
          result: const BtPrintResult(success: false, message: 'PC Bridge reach nahi hua.'),
        );
      } finally {
        client?.close(force: true);
      }
    }

    final first = await tryCal(cfg.ip);
    if (first.reachable) return first.result;
    final found = await discoverBridgeOnLan(port: cfg.port, preserveModes: true);
    if (found.success && found.ip.isNotEmpty) {
      final retry = await tryCal(found.ip);
      if (retry.reachable) return retry.result;
    }
    return first.result;
  }
}
