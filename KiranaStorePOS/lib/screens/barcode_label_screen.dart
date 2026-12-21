import 'package:flutter/material.dart';
import 'package:barcode_widget/barcode_widget.dart';
import '../models/product.dart';
import '../database/db_helper.dart';
import '../services/printer_service.dart';
import '../services/bluetooth_printer_service.dart';
import '../services/pc_print_bridge_service.dart';
import '../widgets/barcode_size_selector.dart';
import '../widgets/bluetooth_printer_picker.dart';
import '../widgets/pc_printer_dialog.dart';

class BarcodeLabelScreen extends StatefulWidget {
  final Product product;

  const BarcodeLabelScreen({super.key, required this.product});

  @override
  State<BarcodeLabelScreen> createState() => _BarcodeLabelScreenState();
}

class _BarcodeLabelScreenState extends State<BarcodeLabelScreen> {
  int _copies = 1;
  String _storeName = 'Shri Kirana Store';
  bool _isLoading = false;
  BtPrinterDevice? _barcodePrinter;
  String _barcodeMode = 'TSPL_50X25';
  double _labelWidthMm = 50.0;
  double _labelHeightMm = 25.0;
  double _labelGapMm = 2.0;
  double _labelOffsetXMm = 0.0;
  double _labelOffsetYMm = 0.0;
  PcBridgeConfig? _pcConfig;

  @override
  void initState() {
    super.initState();
    _loadStoreName();
    _copies = widget.product.stockQuantity > 0 ? widget.product.stockQuantity.toInt() : 1;
  }

  Future<void> _loadStoreName({bool syncLive = true}) async {
    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final printer = await BluetoothPrinterService.getSavedBarcodePrinter();
    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    final activeMode = pcConfig.isBarcodeActive ? pcConfig.barcodeMode : await BluetoothPrinterService.getBarcodeMode();
    final dims = await BluetoothPrinterService.getBarcodeDimensions();
    final spec = BluetoothPrinterService.parseLabelDimensions(
      mode: activeMode,
      widthMm: dims.widthMm,
      heightMm: dims.heightMm,
      gapMm: dims.gapMm,
    );
    if (mounted) {
      setState(() {
        _storeName = name;
        _barcodePrinter = printer;
        _barcodeMode = activeMode;
        _labelWidthMm = spec.widthMm;
        _labelHeightMm = spec.heightMm;
        _labelGapMm = spec.gapMm;
        _labelOffsetXMm = dims.offsetXMm;
        _labelOffsetYMm = dims.offsetYMm;
        _pcConfig = pcConfig;
      });
    }
    if (syncLive && pcConfig.isConfigured) {
      final synced = await PcPrintBridgeService.syncFromSavedIp(timeout: const Duration(milliseconds: 1500));
      if (synced != null && synced.success && mounted) {
        final refreshed = await PcPrintBridgeService.getSavedConfig();
        if (mounted) {
          setState(() => _pcConfig = refreshed);
        }
      }
    }
  }

  Future<void> _printStickers({bool forcePdf = false}) async {
    if (forcePdf) {
      setState(() => _isLoading = true);
      try {
        await PrinterService.printProductLabelPdf(
          product: widget.product,
          storeName: _storeName,
          labelCopies: _copies,
          widthMm: _labelWidthMm,
          heightMm: _labelHeightMm,
        );
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('PDF Print Error: $e'), backgroundColor: Colors.red),
          );
        }
      } finally {
        if (mounted) setState(() => _isLoading = false);
      }
      return;
    }

    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    final savedPrinter = await BluetoothPrinterService.getSavedBarcodePrinter();
    if (!pcConfig.isBarcodeActive && savedPrinter == null) {
      if (!mounted) return;
      final choice = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          title: const Row(
            children: [
              Icon(Icons.qr_code_2, color: Colors.indigo),
              SizedBox(width: 8),
              Expanded(child: Text('Select Barcode Printer', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold))),
            ],
          ),
          content: const Text(
            'Abhi koi PC ya Bluetooth Barcode Printer connect nahi hai.\n\nAap Computer se USB/Dongle barcode printer connect kar sakte hain, Bluetooth Printer jod sakte hain, ya PDF Print kar sakte hain.',
            style: TextStyle(fontSize: 13),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, 'pdf'),
              child: const Text('PDF / Wi-Fi Print'),
            ),
            OutlinedButton.icon(
              icon: const Icon(Icons.bluetooth_connected, size: 17),
              label: const Text('Bluetooth'),
              onPressed: () => Navigator.pop(ctx, 'bt'),
            ),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
              icon: const Icon(Icons.computer, size: 17),
              label: const Text('Computer Printer'),
              onPressed: () => Navigator.pop(ctx, 'pc'),
            ),
          ],
        ),
      );

      if (!mounted || choice == null) return;
      if (choice == 'pdf') {
        await _printStickers(forcePdf: true);
        return;
      }
      if (choice == 'pc') {
        final connected = await showPcPrinterSetupDialog(context);
        if (!connected || !mounted) return;
        await _loadStoreName();
        final refreshedPc = await PcPrintBridgeService.getSavedConfig();
        if (!refreshedPc.isBarcodeActive) return;
      } else {
        final connected = await showBluetoothPrinterPicker(context, role: PrinterTargetRole.barcode);
        if (!connected || !mounted) return;
        await _loadStoreName();
      }
    }

    setState(() => _isLoading = true);
    try {
      final latestPc = await PcPrintBridgeService.getSavedConfig();
      final res = await PrinterService.printProductLabel(
        product: widget.product,
        storeName: _storeName,
        labelCopies: _copies,
        overrideMode: latestPc.isBarcodeActive ? null : _barcodeMode,
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message),
          backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
          duration: const Duration(seconds: 3),
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Print Error: $e'), backgroundColor: Colors.red),
        );
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.product;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Packet Barcode Labels'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Info banner
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.blue.shade50,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.blue.shade200),
            ),
            child: const Row(
              children: [
                Icon(Icons.info_outline, color: Colors.blue),
                SizedBox(width: 12),
                Expanded(
                  child: Text(
                    'Stick this barcode label on product packets. It displays the retail MRP and standard barcode for counter scanner guns & camera.',
                    style: TextStyle(fontSize: 13),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),

          // Label Preview
          Center(
            child: Container(
              width: 280,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(8),
                boxShadow: const [
                  BoxShadow(color: Colors.black12, blurRadius: 10, offset: Offset(0, 4)),
                ],
                border: Border.all(color: Colors.grey.shade400, width: 1),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    _storeName.toUpperCase(),
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, letterSpacing: 0.5),
                    textAlign: TextAlign.center,
                  ),
                  const Divider(thickness: 0.8),
                  Text(
                    '${p.name} (${p.unit})',
                    style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 8),
                  BarcodeWidget(
                    barcode: Barcode.code128(),
                    data: p.barcode,
                    width: 190,
                    height: 46,
                    drawText: true,
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 8),
                  const Divider(thickness: 0.8),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('MRP:', style: TextStyle(fontSize: 10, color: Colors.black54, fontWeight: FontWeight.bold)),
                          Text(
                            '₹${p.sellingPrice.toStringAsFixed(2)}',
                            style: const TextStyle(
                              fontSize: 13,
                              fontWeight: FontWeight.bold,
                              color: Colors.black54,
                              decoration: TextDecoration.lineThrough,
                            ),
                          ),
                        ],
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: Colors.green.shade50,
                          borderRadius: BorderRadius.circular(6),
                          border: Border.all(color: Colors.green.shade600, width: 1.2),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            const Text('SP\'S RATE', style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Colors.green)),
                            Text(
                              '₹${p.sksPrice.toStringAsFixed(2)}',
                              style: TextStyle(
                                fontSize: 16,
                                fontWeight: FontWeight.bold,
                                color: Colors.green.shade900,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 24),

          // Internal Tracking Card (Shopkeeper Confidential)
          Card(
            color: Colors.amber.shade50,
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.lock_outline, size: 18, color: Colors.brown),
                      SizedBox(width: 8),
                      Text('Shopkeeper Internal View (Confidential)', style: TextStyle(fontWeight: FontWeight.bold, color: Colors.brown)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text('• Wholesale Cost: ₹${p.costPrice.toStringAsFixed(2)}'),
                  Text('• Printed MRP: ₹${p.sellingPrice.toStringAsFixed(2)}'),
                  Text('• SP\'S Rate (Store Selling Price): ₹${p.sksPrice.toStringAsFixed(2)}',
                      style: const TextStyle(fontWeight: FontWeight.bold, color: Colors.teal)),
                  Text('• Active Billing Rate: ${p.billingRateType == "MRP" ? "MRP" : "SP'S Rate"} (₹${p.effectiveSellingPrice.toStringAsFixed(2)})',
                      style: TextStyle(fontWeight: FontWeight.bold, color: p.billingRateType == "MRP" ? Colors.brown.shade800 : Colors.teal.shade800)),
                  Text('• Gross Profit Margin: ₹${p.profitPerUnit.toStringAsFixed(2)} (${p.profitMarginPercent.toStringAsFixed(1)}%)',
                      style: const TextStyle(fontWeight: FontWeight.bold, color: Colors.green)),
                  Text('• Barcode ID: ${p.barcode}'),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),

          // Number of Copies
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Number of Label Copies:', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 15)),
              Row(
                children: [
                  IconButton.filledTonal(
                    icon: const Icon(Icons.remove),
                    onPressed: () {
                      if (_copies > 1) setState(() => _copies--);
                    },
                  ),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 14),
                    child: Text('$_copies', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                  ),
                  IconButton.filledTonal(
                    icon: const Icon(Icons.add),
                    onPressed: () => setState(() => _copies++),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 18),

          // Connected Barcode Printer Card (PC Bridge or Bluetooth)
          Builder(
            builder: (context) {
              final pcBarcode = (_pcConfig?.isBarcodeActive ?? false);
              final hasAny = pcBarcode || _barcodePrinter != null;
              return Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                decoration: BoxDecoration(
                  color: hasAny ? Colors.indigo.shade50 : Colors.grey.shade100,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: hasAny ? Colors.indigo.shade300 : Colors.grey.shade300,
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      pcBarcode
                          ? Icons.computer
                          : (_barcodePrinter != null ? Icons.bluetooth_connected : Icons.qr_code_2),
                      size: 18,
                      color: hasAny ? Colors.indigo.shade800 : Colors.grey.shade700,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            pcBarcode
                                ? 'PC Barcode: ${_pcConfig!.barcodePrinter} (${_pcConfig!.barcodeSizeSummary})'
                                : (_barcodePrinter != null
                                    ? '${_barcodePrinter!.name} ($_barcodeMode)'
                                    : 'PC / Bluetooth Barcode Printer not connected'),
                            style: TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: hasAny ? Colors.indigo.shade900 : Colors.black87,
                            ),
                          ),
                          if (pcBarcode)
                            Text(
                              'PC IP: ${_pcConfig!.ip}:${_pcConfig!.port}',
                              style: const TextStyle(fontSize: 10, color: Colors.black54),
                            )
                          else if (_barcodePrinter != null)
                            Text(
                              _barcodePrinter!.address,
                              style: const TextStyle(fontSize: 10, color: Colors.black54),
                            ),
                        ],
                      ),
                    ),
                    TextButton(
                      style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                      onPressed: () async {
                        if (pcBarcode) {
                          final changed = await showPcPrinterSetupDialog(context);
                          if (changed && mounted) await _loadStoreName();
                        } else {
                          final changed = await showBluetoothPrinterPicker(context, role: PrinterTargetRole.barcode);
                          if (changed && mounted) await _loadStoreName();
                        }
                      },
                      child: Text(hasAny ? 'Change' : 'Connect BT'),
                    ),
                    if (!pcBarcode)
                      TextButton(
                        style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                        onPressed: () async {
                          if (_pcConfig?.isConfigured ?? false) {
                            await PcPrintBridgeService.setBarcodePrintMode('PC');
                            if (mounted) await _loadStoreName();
                          } else {
                            final changed = await showPcPrinterSetupDialog(context);
                            if (changed && mounted) await _loadStoreName();
                          }
                        },
                        child: Text((_pcConfig?.isConfigured ?? false) ? 'Use PC' : 'PC Setup'),
                      ),
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 10),
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(
              color: Colors.grey.shade50,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.grey.shade300),
            ),
            child: BarcodeSizeSelector(
              selectedMode: (_pcConfig?.isBarcodeActive ?? false) ? (_pcConfig?.barcodeMode ?? _barcodeMode) : _barcodeMode,
              widthMm: _labelWidthMm,
              heightMm: _labelHeightMm,
              gapMm: _labelGapMm,
              offsetXMm: _labelOffsetXMm,
              offsetYMm: _labelOffsetYMm,
              fontStyle: _pcConfig?.barcodeFontStyle ?? 'MODERN',
              onChanged: (mode, w, h, g) async {
                await _loadStoreName(syncLive: false);
              },
            ),
          ),
          const SizedBox(height: 14),

          // Print Button
          FilledButton.icon(
            icon: _isLoading
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                : const Icon(Icons.print),
            label: Text(
              _isLoading
                  ? 'Sending to Printer...'
                  : ((_pcConfig?.isBarcodeActive ?? false)
                      ? 'Print $_copies Stickers on PC (${_pcConfig!.barcodePrinter})'
                      : (_barcodePrinter != null
                          ? 'Print $_copies Stickers on ${_barcodePrinter!.name}'
                          : 'Print $_copies Labels (PC / BT / PDF)')),
              style: const TextStyle(fontSize: 15),
            ),
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 16),
              backgroundColor: Colors.teal.shade700,
            ),
            onPressed: _isLoading ? null : () => _printStickers(),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            icon: const Icon(Icons.picture_as_pdf, size: 18),
            label: const Text('📄 Save PDF / Wi-Fi Print'),
            style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 12)),
            onPressed: _isLoading ? null : () => _printStickers(forcePdf: true),
          ),
        ],
      ),
    );
  }
}
