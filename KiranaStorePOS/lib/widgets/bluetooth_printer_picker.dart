import 'package:flutter/material.dart';
import '../services/bluetooth_printer_service.dart';
import '../services/pc_print_bridge_service.dart';

enum PrinterTargetRole { bill, barcode }

/// Shows a bottom sheet to pair, connect, and save a Bluetooth Thermal Bill Printer
/// or Bluetooth Barcode Sticker Printer. Returns `true` if a printer was connected & saved.
Future<bool> showBluetoothPrinterPicker(
  BuildContext context, {
  required PrinterTargetRole role,
}) async {
  final result = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
    ),
    builder: (ctx) => _BluetoothPrinterPickerSheet(role: role),
  );
  return result == true;
}

class _BluetoothPrinterPickerSheet extends StatefulWidget {
  final PrinterTargetRole role;
  const _BluetoothPrinterPickerSheet({required this.role});

  @override
  State<_BluetoothPrinterPickerSheet> createState() => _BluetoothPrinterPickerSheetState();
}

class _BluetoothPrinterPickerSheetState extends State<_BluetoothPrinterPickerSheet> {
  bool _isLoading = true;
  bool _isConnecting = false;
  String? _connectingAddress;
  String? _error;
  List<BtPrinterDevice> _devices = [];
  String? _savedAddress;

  // Format preferences
  String _billPaperMm = '58';
  String _barcodeMode = 'TSPL_50X30';

  @override
  void initState() {
    super.initState();
    _initLoad();
  }

  Future<void> _initLoad() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      if (widget.role == PrinterTargetRole.bill) {
        final saved = await BluetoothPrinterService.getSavedBillPrinter();
        _savedAddress = saved?.address;
        _billPaperMm = await BluetoothPrinterService.getBillPaperMm();
      } else {
        final saved = await BluetoothPrinterService.getSavedBarcodePrinter();
        _savedAddress = saved?.address;
        _barcodeMode = await BluetoothPrinterService.getBarcodeMode();
      }

      final devices = await BluetoothPrinterService.getPairedDevices();
      if (!mounted) return;
      setState(() {
        _devices = devices;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _isLoading = false;
      });
    }
  }

  Future<void> _selectAndConnect(BtPrinterDevice device) async {
    setState(() {
      _isConnecting = true;
      _connectingAddress = device.address;
      _error = null;
    });

    try {
      await BluetoothPrinterService.connect(device.address);
      if (widget.role == PrinterTargetRole.bill) {
        await BluetoothPrinterService.saveBillPrinter(device, paperMm: _billPaperMm);
        await PcPrintBridgeService.setBillPrintMode('BLUETOOTH');
      } else {
        await BluetoothPrinterService.saveBarcodePrinter(device, mode: _barcodeMode);
        await PcPrintBridgeService.setBarcodePrintMode('BLUETOOTH');
      }
      if (!mounted) return;
      Navigator.pop(context, true);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isConnecting = false;
        _connectingAddress = null;
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _saveFormatOnly() async {
    if (widget.role == PrinterTargetRole.bill) {
      final saved = await BluetoothPrinterService.getSavedBillPrinter();
      await BluetoothPrinterService.saveBillPrinter(saved, paperMm: _billPaperMm);
    } else {
      final saved = await BluetoothPrinterService.getSavedBarcodePrinter();
      await BluetoothPrinterService.saveBarcodePrinter(saved, mode: _barcodeMode);
    }
  }

  Future<void> _clearPrinter() async {
    if (widget.role == PrinterTargetRole.bill) {
      await BluetoothPrinterService.saveBillPrinter(null);
    } else {
      await BluetoothPrinterService.saveBarcodePrinter(null);
    }
    await BluetoothPrinterService.disconnect();
    if (!mounted) return;
    setState(() => _savedAddress = null);
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    final isBill = widget.role == PrinterTargetRole.bill;

    return SafeArea(
      child: Padding(
        padding: EdgeInsets.only(
          left: 16,
          right: 16,
          top: 14,
          bottom: MediaQuery.of(context).viewInsets.bottom + 16,
        ),
        child: ConstrainedBox(
          constraints: BoxConstraints(
            maxHeight: MediaQuery.of(context).size.height * 0.82,
          ),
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
                      color: isBill ? Colors.teal.shade50 : Colors.indigo.shade50,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(
                      isBill ? Icons.receipt_long : Icons.qr_code_2,
                      color: isBill ? Colors.teal.shade800 : Colors.indigo.shade800,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          isBill ? 'Connect Bluetooth Bill Printer' : 'Connect Bluetooth Barcode Printer',
                          style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                        ),
                        Text(
                          isBill
                              ? '58mm / 80mm ESC/POS Thermal Machine'
                              : 'TSPL Label Printer (50x30mm) or 58mm Thermal',
                          style: const TextStyle(fontSize: 11, color: Colors.black54),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close),
                    onPressed: () => Navigator.pop(context, false),
                  ),
                ],
              ),
              const SizedBox(height: 10),

              // Size / Mode Selector
              if (isBill)
                Row(
                  children: [
                    const Text('Paper Size:', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    const SizedBox(width: 10),
                    ChoiceChip(
                      label: const Text('58mm (2 inch)'),
                      selected: _billPaperMm == '58',
                      onSelected: (sel) async {
                        if (!sel) return;
                        setState(() => _billPaperMm = '58');
                        await _saveFormatOnly();
                      },
                    ),
                    const SizedBox(width: 8),
                    ChoiceChip(
                      label: const Text('80mm (3 inch)'),
                      selected: _billPaperMm == '80',
                      onSelected: (sel) async {
                        if (!sel) return;
                        setState(() => _billPaperMm = '80');
                        await _saveFormatOnly();
                      },
                    ),
                  ],
                )
              else
                Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    const Text('Sticker Type:', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                    ChoiceChip(
                      label: const Text('50x30mm TSPL', style: TextStyle(fontSize: 11)),
                      selected: _barcodeMode == 'TSPL_50X30',
                      onSelected: (sel) async {
                        if (!sel) return;
                        setState(() => _barcodeMode = 'TSPL_50X30');
                        await _saveFormatOnly();
                      },
                    ),
                    ChoiceChip(
                      label: const Text('40x25mm TSPL', style: TextStyle(fontSize: 11)),
                      selected: _barcodeMode == 'TSPL_40X25',
                      onSelected: (sel) async {
                        if (!sel) return;
                        setState(() => _barcodeMode = 'TSPL_40X25');
                        await _saveFormatOnly();
                      },
                    ),
                    ChoiceChip(
                      label: const Text('58mm Thermal', style: TextStyle(fontSize: 11)),
                      selected: _barcodeMode == 'ESCPOS_58',
                      onSelected: (sel) async {
                        if (!sel) return;
                        setState(() => _barcodeMode = 'ESCPOS_58');
                        await _saveFormatOnly();
                      },
                    ),
                  ],
                ),

              const SizedBox(height: 10),

              // Action bar: Pair New + Refresh
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.bluetooth_searching, size: 16),
                      label: const Text('Pair New Printer', style: TextStyle(fontSize: 12)),
                      onPressed: () async {
                        await BluetoothPrinterService.openBluetoothSettings();
                      },
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton.tonalIcon(
                    icon: const Icon(Icons.refresh, size: 16),
                    label: const Text('Refresh List', style: TextStyle(fontSize: 12)),
                    onPressed: _isLoading || _isConnecting ? null : _initLoad,
                  ),
                ],
              ),
              const SizedBox(height: 8),

              const Text(
                'Tip: Agar naya printer list me nahi dikh raha, to "Pair New Printer" dabakar phone ke Bluetooth me printer ko pair karein (PIN usually 0000 ya 1234), phir Refresh dabayein.',
                style: TextStyle(fontSize: 10.5, color: Colors.black54),
              ),
              const SizedBox(height: 10),

              if (_error != null)
                Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Colors.red.shade50,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: Colors.red.shade200),
                  ),
                  child: Text(
                    _error!,
                    style: const TextStyle(color: Colors.red, fontSize: 12, fontWeight: FontWeight.w600),
                  ),
                ),

              // Device List
              Flexible(
                child: _isLoading
                    ? const Padding(
                        padding: EdgeInsets.all(28),
                        child: Center(child: CircularProgressIndicator()),
                      )
                    : _devices.isEmpty
                        ? Padding(
                            padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 12),
                            child: Center(
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(Icons.print_disabled, size: 42, color: Colors.grey.shade400),
                                  const SizedBox(height: 8),
                                  const Text(
                                    'Koi Paired Bluetooth Printer nahi mila',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                  ),
                                  const SizedBox(height: 4),
                                  const Text(
                                    'Printer ON karke "Pair New Printer" dabakar Bluetooth me connect karein.',
                                    textAlign: TextAlign.center,
                                    style: TextStyle(fontSize: 12, color: Colors.black54),
                                  ),
                                ],
                              ),
                            ),
                          )
                        : ListView.separated(
                            shrinkWrap: true,
                            itemCount: _devices.length,
                            separatorBuilder: (_, __) => const Divider(height: 6),
                            itemBuilder: (ctx, i) {
                              final dev = _devices[i];
                              final isSaved = _savedAddress == dev.address;
                              final isThisConnecting = _isConnecting && _connectingAddress == dev.address;

                              return ListTile(
                                dense: true,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(10),
                                  side: BorderSide(
                                    color: isSaved ? Colors.teal : Colors.grey.shade200,
                                    width: isSaved ? 1.5 : 1,
                                  ),
                                ),
                                tileColor: isSaved ? Colors.teal.shade50.withOpacity(0.5) : Colors.grey.shade50,
                                leading: CircleAvatar(
                                  backgroundColor: isSaved ? Colors.teal : Colors.blueGrey.shade100,
                                  child: Icon(
                                    Icons.print,
                                    size: 18,
                                    color: isSaved ? Colors.white : Colors.blueGrey.shade800,
                                  ),
                                ),
                                title: Text(
                                  dev.name,
                                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                ),
                                subtitle: Text(dev.address, style: const TextStyle(fontSize: 11)),
                                trailing: isThisConnecting
                                    ? const SizedBox(
                                        width: 22,
                                        height: 22,
                                        child: CircularProgressIndicator(strokeWidth: 2),
                                      )
                                    : FilledButton(
                                        style: FilledButton.styleFrom(
                                          backgroundColor: isSaved ? Colors.green.shade700 : Colors.teal.shade800,
                                          visualDensity: VisualDensity.compact,
                                        ),
                                        onPressed: _isConnecting ? null : () => _selectAndConnect(dev),
                                        child: Text(isSaved ? 'Connected ✓' : 'Connect'),
                                      ),
                              );
                            },
                          ),
              ),

              if (_savedAddress != null) ...[
                const SizedBox(height: 8),
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    icon: const Icon(Icons.link_off, size: 16, color: Colors.red),
                    label: const Text('Remove Saved Printer', style: TextStyle(color: Colors.red, fontSize: 12)),
                    onPressed: _isConnecting ? null : _clearPrinter,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
