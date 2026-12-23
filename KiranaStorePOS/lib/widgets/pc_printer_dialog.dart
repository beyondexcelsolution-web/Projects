import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import '../services/pc_print_bridge_service.dart';
import 'barcode_size_selector.dart';

/// Opens the Computer Print Bridge setup dialog/sheet (QR scan or IP entry + Test Print).
/// Returns `true` if PC printer config was updated/connected.
Future<bool> showPcPrinterSetupDialog(BuildContext context) async {
  final res = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (ctx) => const _PcPrinterSetupSheet(),
  );
  return res == true;
}

class _PcPrinterSetupSheet extends StatefulWidget {
  const _PcPrinterSetupSheet();

  @override
  State<_PcPrinterSetupSheet> createState() => _PcPrinterSetupSheetState();
}

class _PcPrinterSetupSheetState extends State<_PcPrinterSetupSheet> {
  final TextEditingController _ipCtrl = TextEditingController();
  final TextEditingController _portCtrl = TextEditingController(text: '9191');
  MobileScannerController? _qrController;
  bool _isConnecting = false;
  bool _isDiscovering = false;
  bool _isTesting = false;
  bool _showScanner = false;
  String? _statusMsg;
  bool _statusIsError = false;
  PcBridgeConfig? _config;

  @override
  void initState() {
    super.initState();
    _loadCurrent();
  }

  @override
  void dispose() {
    _qrController?.dispose();
    _ipCtrl.dispose();
    _portCtrl.dispose();
    super.dispose();
  }

  void _openScanner() {
    _qrController?.dispose();
    _qrController = MobileScannerController(
      detectionSpeed: DetectionSpeed.noDuplicates,
      formats: const [BarcodeFormat.qrCode],
    );
    setState(() {
      _showScanner = true;
      _statusMsg = null;
      _statusIsError = false;
    });
  }

  void _closeScanner() {
    _qrController?.dispose();
    _qrController = null;
    if (mounted) {
      setState(() => _showScanner = false);
    }
  }

  Future<void> _loadCurrent({bool syncLive = true}) async {
    final cfg = await PcPrintBridgeService.getSavedConfig();
    if (!mounted) return;
    setState(() {
      _config = cfg;
      if (cfg.ip.isNotEmpty) _ipCtrl.text = cfg.ip;
      _portCtrl.text = '${cfg.port}';
    });
    if (syncLive && cfg.isConfigured) {
      final synced = await PcPrintBridgeService.syncFromSavedIp();
      if (synced != null && synced.success && mounted) {
        final refreshed = await PcPrintBridgeService.getSavedConfig();
        if (!mounted) return;
        setState(() {
          _config = refreshed;
        });
      }
    }
  }

  Future<void> _syncOrRefreshRemote({bool refreshWindowsPrinters = false}) async {
    if (_isConnecting || _isDiscovering || _isTesting) return;
    setState(() {
      _isTesting = true;
      _statusMsg = refreshWindowsPrinters ? 'PC ke printers refresh ho rahe hain...' : 'PC Bridge se sync ho raha hai...';
      _statusIsError = false;
    });
    final res = refreshWindowsPrinters
        ? await PcPrintBridgeService.setRemotePrinters(refreshWindowsPrinters: true)
        : (await PcPrintBridgeService.syncFromSavedIp(timeout: const Duration(seconds: 3))) ??
            const PcPingResult(
              success: false,
              ip: '',
              port: PcPrintBridgeService.defaultPort,
              billPrinter: '',
              barcodePrinter: '',
              printers: [],
              message: 'PC Bridge respond nahi kar raha. Check karein ki PC aur Bridge ON hain.',
            );
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;
    setState(() {
      _isTesting = false;
      _statusMsg = res.success
          ? 'Synced -> Bill: ${res.billPrinter} | Barcode: ${res.barcodePrinter}'
          : res.message;
      _statusIsError = !res.success;
    });
  }

  Future<void> _updateRemotePrinter({String? billPrinter, String? barcodePrinter}) async {
    setState(() {
      _isTesting = true;
      _statusMsg = 'PC Bridge par printer save ho raha hai...';
      _statusIsError = false;
    });
    final res = await PcPrintBridgeService.setRemotePrinters(
      billPrinter: billPrinter,
      barcodePrinter: barcodePrinter,
    );
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;
    setState(() {
      _isTesting = false;
      _statusMsg = res.message;
      _statusIsError = !res.success;
    });
  }

  Future<void> _connect(String rawInput, {int? overridePort}) async {
    if (_isConnecting) return;
    final parsed = PcPrintBridgeService.parseEndpoints(rawInput);
    if (parsed != null && parsed.ips.isNotEmpty) {
      _ipCtrl.text = parsed.ips.first;
      _portCtrl.text = '${overridePort ?? parsed.port}';
    }
    _qrController?.dispose();
    _qrController = null;

    setState(() {
      _isConnecting = true;
      _statusMsg = 'Connecting to ${parsed?.ips.join(", ") ?? rawInput}...';
      _statusIsError = false;
      _showScanner = false;
    });

    final res = await PcPrintBridgeService.pingAndSave(
      rawInput,
      overridePort: overridePort,
    );
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;

    setState(() {
      _isConnecting = false;
      _statusMsg = res.message;
      _statusIsError = !res.success;
      if (res.ip.isNotEmpty) _ipCtrl.text = res.ip;
    });
  }

  Future<void> _autoDiscover() async {
    if (_isConnecting || _isDiscovering) return;
    _closeScanner();
    final port = int.tryParse(_portCtrl.text.trim()) ?? PcPrintBridgeService.defaultPort;
    setState(() {
      _isDiscovering = true;
      _statusMsg = 'Wi-Fi / Hotspot par Computer search ho raha hai (2-3 sec)...';
      _statusIsError = false;
    });

    final res = await PcPrintBridgeService.discoverBridgeOnLan(port: port);
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;

    setState(() {
      _isDiscovering = false;
      _statusMsg = res.message;
      _statusIsError = !res.success;
      if (res.ip.isNotEmpty) _ipCtrl.text = res.ip;
    });
  }

  Future<void> _testPrint(bool isBarcode) async {
    setState(() {
      _isTesting = true;
      _statusMsg = null;
    });
    await PcPrintBridgeService.syncFromSavedIp(timeout: const Duration(milliseconds: 1200));
    final res = isBarcode
        ? await PcPrintBridgeService.testPrintBarcodeOnPc()
        : await PcPrintBridgeService.testPrintBillOnPc();
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;
    setState(() {
      _isTesting = false;
      _statusMsg = res.message;
      _statusIsError = !res.success;
    });
  }

  Future<void> _calibrateBarcode() async {
    setState(() {
      _isTesting = true;
      _statusMsg = 'TSC Barcode Roll calibrate ho raha hai...';
      _statusIsError = false;
    });
    final res = await PcPrintBridgeService.calibrateBarcodeOnPc();
    if (!mounted) return;
    await _loadCurrent(syncLive: false);
    if (!mounted) return;
    setState(() {
      _isTesting = false;
      _statusMsg = res.message;
      _statusIsError = !res.success;
    });
  }

  @override
  Widget build(BuildContext context) {
    final cfg = _config;

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.only(
          left: 16,
          right: 16,
          top: 14,
          bottom: MediaQuery.of(context).viewInsets.bottom + 16,
        ),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // Header
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: Colors.deepPurple.shade50,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(Icons.computer, color: Colors.deepPurple.shade700),
                  ),
                  const SizedBox(width: 10),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Computer Printer (USB / Dongle)',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        Text(
                          'Mobile ➔ Wi-Fi / Hotspot ➔ Shop PC ➔ Printers',
                          style: TextStyle(fontSize: 11, color: Colors.black54),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.pop(context, cfg?.isConfigured == true),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              // Quick Instructions
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.amber.shade50,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: Colors.amber.shade200),
                ),
                child: const Text(
                  '1. Computer me "KiranaPrintBridge.exe" open karein aur printers select karein.\n'
                  '2. Phone aur Computer ko ek hi Wi-Fi (ya Phone Hotspot) se jodein.\n'
                  '3. Neeche "Scan PC QR" ya "Auto-Find PC" dabayein (ya IP daal kar Connect karein).',
                  style: TextStyle(fontSize: 11, color: Colors.black87, height: 1.35),
                ),
              ),
              const SizedBox(height: 12),

              // QR Scanner Toggle + Auto-Find on Wi-Fi
              if (_showScanner && _qrController != null) ...[
                ClipRRect(
                  borderRadius: BorderRadius.circular(12),
                  child: SizedBox(
                    height: 220,
                    width: double.infinity,
                    child: Stack(
                      children: [
                        MobileScanner(
                          controller: _qrController,
                          onDetect: (capture) {
                            if (_isConnecting || !_showScanner) return;
                            for (final b in capture.barcodes) {
                              final raw = (b.rawValue ?? '').trim();
                              if (raw.startsWith('KIRANA_PC:') ||
                                  raw.startsWith('http://') ||
                                  RegExp(r'^\d+\.\d+\.\d+\.\d+').hasMatch(raw)) {
                                _connect(raw);
                                break;
                              }
                            }
                          },
                        ),
                        Positioned(
                          right: 8,
                          top: 8,
                          child: IconButton.filled(
                            icon: const Icon(Icons.close),
                            onPressed: _closeScanner,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 10),
              ] else ...[
                Row(
                  children: [
                    Expanded(
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.deepPurple.shade700,
                          padding: const EdgeInsets.symmetric(vertical: 12),
                        ),
                        icon: const Icon(Icons.qr_code_scanner, size: 18),
                        label: const Text(
                          'Scan PC QR',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                        ),
                        onPressed: (_isConnecting || _isDiscovering) ? null : _openScanner,
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.teal.shade700,
                          padding: const EdgeInsets.symmetric(vertical: 12),
                        ),
                        icon: _isDiscovering
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                              )
                            : const Icon(Icons.wifi_find, size: 18),
                        label: Text(
                          _isDiscovering ? 'Searching...' : 'Auto-Find PC',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                        ),
                        onPressed: (_isConnecting || _isDiscovering) ? null : _autoDiscover,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
              ],

              // Manual IP + Port (Port has fixed 76px width so 9191 never clips!)
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _ipCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(
                        labelText: 'Computer IP',
                        hintText: 'e.g. 192.168.1.36',
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  SizedBox(
                    width: 74,
                    child: TextField(
                      controller: _portCtrl,
                      keyboardType: TextInputType.number,
                      textAlign: TextAlign.center,
                      decoration: const InputDecoration(
                        labelText: 'Port',
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
                    onPressed: (_isConnecting || _isDiscovering)
                        ? null
                        : () => _connect(
                              _ipCtrl.text.trim(),
                              overridePort: int.tryParse(_portCtrl.text.trim()) ?? 9191,
                            ),
                    child: _isConnecting
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                          )
                        : const Text('Connect'),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              if (_statusMsg != null)
                Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: _statusIsError ? Colors.red.shade50 : Colors.green.shade50,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: _statusIsError ? Colors.red.shade200 : Colors.green.shade300),
                  ),
                  child: Text(
                    _statusMsg!,
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w600,
                      color: _statusIsError ? Colors.red.shade900 : Colors.green.shade900,
                    ),
                  ),
                ),

              // Connected PC Printer Details + Format + Tests
              if (cfg != null && cfg.isConfigured) ...[
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Colors.teal.shade50.withOpacity(0.5),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: Colors.teal.shade200),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Connected PC: ${cfg.ip}:${cfg.port}',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5, color: Colors.teal.shade900),
                                ),
                                Text(
                                  cfg.bridgeVersion.isNotEmpty
                                      ? 'PC Bridge v${cfg.bridgeVersion}'
                                      : 'PC Bridge: Purana version (v1.4.14 chalu karein)',
                                  style: TextStyle(
                                    fontSize: 10.5,
                                    fontWeight: FontWeight.w700,
                                    color: cfg.isBridgeOutdated ? Colors.red.shade800 : Colors.teal.shade700,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          InkWell(
                            onTap: _isTesting ? null : () => _syncOrRefreshRemote(refreshWindowsPrinters: true),
                            borderRadius: BorderRadius.circular(8),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(Icons.sync, size: 14, color: Colors.teal.shade800),
                                  const SizedBox(width: 3),
                                  Text(
                                    'Sync PC',
                                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal.shade800),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                      if (cfg.isBridgeOutdated) ...[
                        Container(
                          margin: const EdgeInsets.only(top: 6, bottom: 2),
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                          decoration: BoxDecoration(
                            color: Colors.red.shade50,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: Colors.red.shade300),
                          ),
                          child: Text(
                            '⚠️ PC par purana KiranaPrintBridge.exe chalu hai! Naya v1.4.14 EXE ek baar run karein (uske baad PC khud auto-update hoga).',
                            style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Colors.red.shade900),
                          ),
                        ),
                      ],
                      const SizedBox(height: 6),
                      if (cfg.printers.isNotEmpty) ...[
                        DropdownButtonFormField<String>(
                          value: cfg.billPrinter.isNotEmpty
                              ? cfg.billPrinter
                              : cfg.printers.first,
                          isExpanded: true,
                          decoration: const InputDecoration(
                            labelText: 'Bill Printer (Thermal)',
                            isDense: true,
                            contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            border: OutlineInputBorder(),
                          ),
                          items: {
                            if (cfg.billPrinter.isNotEmpty) cfg.billPrinter,
                            ...cfg.printers,
                          }
                              .map((p) => DropdownMenuItem<String>(
                                    value: p,
                                    child: Text(p, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12)),
                                  ))
                              .toList(),
                          onChanged: _isTesting
                              ? null
                              : (val) {
                                  if (val != null && val.isNotEmpty) {
                                    _updateRemotePrinter(billPrinter: val);
                                  }
                                },
                        ),
                        const SizedBox(height: 8),
                        DropdownButtonFormField<String>(
                          value: cfg.barcodePrinter.isNotEmpty
                              ? cfg.barcodePrinter
                              : cfg.printers.first,
                          isExpanded: true,
                          decoration: const InputDecoration(
                            labelText: 'Barcode Sticker Printer',
                            isDense: true,
                            contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                            border: OutlineInputBorder(),
                          ),
                          items: {
                            if (cfg.barcodePrinter.isNotEmpty) cfg.barcodePrinter,
                            ...cfg.printers,
                          }
                              .map((p) => DropdownMenuItem<String>(
                                    value: p,
                                    child: Text(p, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12)),
                                  ))
                              .toList(),
                          onChanged: _isTesting
                              ? null
                              : (val) {
                                  if (val != null && val.isNotEmpty) {
                                    _updateRemotePrinter(barcodePrinter: val);
                                  }
                                },
                        ),
                      ] else ...[
                        Text(
                          'Bill Printer: ${cfg.billPrinter.isNotEmpty ? cfg.billPrinter : "PC Default"}',
                          style: const TextStyle(fontSize: 11.5),
                        ),
                        Text(
                          'Barcode Printer: ${cfg.barcodePrinter.isNotEmpty ? cfg.barcodePrinter : "PC Default"}',
                          style: const TextStyle(fontSize: 11.5),
                        ),
                      ],
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          const Text('Bill Size:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold)),
                          const SizedBox(width: 8),
                          ChoiceChip(
                            label: const Text('58mm', style: TextStyle(fontSize: 11)),
                            selected: cfg.paperMm == '58',
                            onSelected: (s) async {
                              if (!s) return;
                              await PcPrintBridgeService.saveFormatPrefs(paperMm: '58');
                              await _loadCurrent(syncLive: false);
                            },
                          ),
                          const SizedBox(width: 6),
                          ChoiceChip(
                            label: const Text('80mm', style: TextStyle(fontSize: 11)),
                            selected: cfg.paperMm == '80',
                            onSelected: (s) async {
                              if (!s) return;
                              await PcPrintBridgeService.saveFormatPrefs(paperMm: '80');
                              await _loadCurrent(syncLive: false);
                            },
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      BarcodeSizeSelector(
                        compact: true,
                        selectedMode: cfg.barcodeMode,
                        widthMm: cfg.barcodeWidthMm,
                        heightMm: cfg.barcodeHeightMm,
                        gapMm: cfg.barcodeGapMm,
                        offsetXMm: cfg.barcodeOffsetXMm,
                        offsetYMm: cfg.barcodeOffsetYMm,
                        fontStyle: cfg.barcodeFontStyle,
                        onChanged: (mode, w, h, g) async {
                          await _loadCurrent(syncLive: false);
                        },
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: OutlinedButton.icon(
                              icon: const Icon(Icons.receipt_long, size: 16),
                              label: const Text('Test Bill', style: TextStyle(fontSize: 12)),
                              onPressed: _isTesting ? null : () => _testPrint(false),
                            ),
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: OutlinedButton.icon(
                              icon: const Icon(Icons.qr_code_2, size: 16),
                              label: const Text('Test Barcode', style: TextStyle(fontSize: 12)),
                              onPressed: _isTesting ? null : () => _testPrint(true),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      SizedBox(
                        width: double.infinity,
                        child: OutlinedButton.icon(
                          icon: const Icon(Icons.tune, size: 16),
                          label: const Text('Calibrate Barcode Roll (Fix Cut / Blank Skip)', style: TextStyle(fontSize: 11.5)),
                          style: OutlinedButton.styleFrom(
                            foregroundColor: Colors.indigo.shade800,
                            side: BorderSide(color: Colors.indigo.shade200),
                          ),
                          onPressed: _isTesting ? null : _calibrateBarcode,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 8),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    TextButton.icon(
                      icon: const Icon(Icons.link_off, size: 16, color: Colors.red),
                      label: const Text('Disconnect PC', style: TextStyle(color: Colors.red, fontSize: 12)),
                      onPressed: () async {
                        await PcPrintBridgeService.disconnectPc();
                        if (!context.mounted) return;
                        Navigator.pop(context, true);
                      },
                    ),
                    FilledButton(
                      style: FilledButton.styleFrom(backgroundColor: Colors.green.shade800),
                      onPressed: () => Navigator.pop(context, true),
                      child: const Text('Done ✓'),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
