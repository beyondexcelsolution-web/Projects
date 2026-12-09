import 'package:flutter/material.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:share_plus/share_plus.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../database/db_helper.dart';
import '../services/printer_service.dart';
import '../services/bluetooth_printer_service.dart';
import '../services/pc_print_bridge_service.dart';
import '../widgets/bluetooth_printer_picker.dart';
import '../widgets/pc_printer_dialog.dart';
import 'edit_bill_screen.dart';
import 'pos_billing_screen.dart';

class ReceiptScreen extends StatefulWidget {
  final Invoice invoice;
  final List<InvoiceItem> items;
  final bool autoPrint;

  const ReceiptScreen({
    super.key,
    required this.invoice,
    required this.items,
    this.autoPrint = false,
  });

  @override
  State<ReceiptScreen> createState() => _ReceiptScreenState();
}

class _ReceiptScreenState extends State<ReceiptScreen> {
  String _storeName = 'Shri Kirana Store';
  String _storePhone = '';
  String _storeAddress = '';
  String _upiId = 'kirana@upi';
  bool _isPrinting = false;
  bool _isSharing = false;
  BtPrinterDevice? _billPrinter;
  String _billPaperMm = '58';
  PcBridgeConfig? _pcConfig;
  late Invoice _invoice;
  late List<InvoiceItem> _items;

  @override
  void initState() {
    super.initState();
    _invoice = widget.invoice;
    _items = List<InvoiceItem>.from(widget.items);
    _loadStoreSettings().then((_) {
      if (widget.autoPrint && mounted) {
        Future.delayed(const Duration(milliseconds: 300), () {
          if (mounted) _printReceipt();
        });
      }
    });
  }

  Future<void> _loadStoreSettings() async {
    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final phone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '9876543210');
    final address = await DatabaseHelper.instance.getSetting('store_address', defaultValue: 'Main Market');
    final upi = await DatabaseHelper.instance.getSetting('upi_id', defaultValue: 'kirana@upi');
    final billPrinter = await BluetoothPrinterService.getSavedBillPrinter();
    final paperMm = await BluetoothPrinterService.getBillPaperMm();
    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    if (mounted) {
      setState(() {
        _storeName = name;
        _storePhone = phone;
        _storeAddress = address;
        _upiId = upi;
        _billPrinter = billPrinter;
        _billPaperMm = paperMm;
        _pcConfig = pcConfig;
      });
    }
  }

  Future<void> _openEditBill() async {
    final result = await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => EditBillScreen(invoice: _invoice, items: _items),
      ),
    );
    if (!mounted || result == null) return;
    if (result == 'deleted') {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Bill cancel ho gaya. Stock inventory me wapas add ho gaya.'),
          backgroundColor: Colors.teal,
        ),
      );
      Navigator.pop(context);
      return;
    }
    if (result is Invoice) {
      setState(() {
        _invoice = result;
        _items = List<InvoiceItem>.from(result.items);
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Bill update ho gaya. Naya total ₹${result.totalAmount.toStringAsFixed(2)}. Hataya hua product stock me wapas aa gaya.'),
          backgroundColor: Colors.teal.shade800,
        ),
      );
    }
  }

  String get _upiPaymentUrl {
    final inv = _invoice;
    final encodedName = Uri.encodeComponent(_storeName);
    final encodedNote = Uri.encodeComponent('Bill ${inv.invoiceNumber}');
    final amount = inv.totalAmount.toStringAsFixed(2);
    return 'upi://pay?pa=$_upiId&pn=$encodedName&am=$amount&cu=INR&tn=$encodedNote';
  }

  Future<void> _printReceipt({bool forcePdf = false}) async {
    if (forcePdf) {
      setState(() => _isPrinting = true);
      try {
        await PrinterService.printReceiptPdf(
          invoice: _invoice,
          items: _items,
          storeName: _storeName,
          storePhone: _storePhone,
          storeAddress: _storeAddress,
        );
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('PDF Print Error: $e'), backgroundColor: Colors.red),
          );
        }
      } finally {
        if (mounted) setState(() => _isPrinting = false);
      }
      return;
    }

    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    final savedPrinter = await BluetoothPrinterService.getSavedBillPrinter();
    if (!pcConfig.isBillActive && savedPrinter == null) {
      if (!mounted) return;
      final choice = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          title: const Row(
            children: [
              Icon(Icons.print, color: Colors.teal),
              SizedBox(width: 8),
              Expanded(child: Text('Select Print Method', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold))),
            ],
          ),
          content: const Text(
            'Abhi koi PC ya Bluetooth Thermal Printer connect nahi hai.\n\nAap Computer se USB/Dongle printer connect kar sakte hain, Bluetooth Printer jod sakte hain, ya PDF Print kar sakte hain.',
            style: TextStyle(fontSize: 13),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, 'pdf'),
              child: const Text('PDF / Wi-Fi Print'),
            ),
            OutlinedButton.icon(
              icon: const Icon(Icons.bluetooth_connected, size: 17),
              label: const Text('Bluetooth Printer'),
              onPressed: () => Navigator.pop(ctx, 'bt'),
            ),
            FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
              icon: const Icon(Icons.computer, size: 17),
              label: const Text('Computer Printer (Wi-Fi)'),
              onPressed: () => Navigator.pop(ctx, 'pc'),
            ),
          ],
        ),
      );

      if (!mounted || choice == null) return;
      if (choice == 'pdf') {
        await _printReceipt(forcePdf: true);
        return;
      }
      if (choice == 'pc') {
        final connected = await showPcPrinterSetupDialog(context);
        if (!connected || !mounted) return;
        await _loadStoreSettings();
        final refreshedPc = await PcPrintBridgeService.getSavedConfig();
        if (!refreshedPc.isBillActive) return;
      } else {
        final connected = await showBluetoothPrinterPicker(context, role: PrinterTargetRole.bill);
        if (!connected || !mounted) return;
        await _loadStoreSettings();
      }
    }

    setState(() => _isPrinting = true);
    try {
      final res = await PrinterService.printReceipt(
        invoice: _invoice,
        items: _items,
        storeName: _storeName,
        storePhone: _storePhone,
        storeAddress: _storeAddress,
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
      if (mounted) setState(() => _isPrinting = false);
    }
  }

  /// Sends invoice PDF along with Thank You message to WhatsApp
  Future<void> _shareWhatsAppBillWithPdf() async {
    setState(() => _isSharing = true);
    try {
      final inv = _invoice;

      // 1. Generate and save the PDF file
      final pdfFile = await PrinterService.saveReceiptPdfFile(
        invoice: inv,
        items: _items,
        storeName: _storeName,
        storePhone: _storePhone,
        storeAddress: _storeAddress,
      );

      // 2. Prepare Thank You message
      final thankYouMsg = StringBuffer();
      thankYouMsg.writeln('🧾 *$_storeName*');
      if (_storeAddress.isNotEmpty) thankYouMsg.writeln(_storeAddress);
      if (_storePhone.isNotEmpty) thankYouMsg.writeln('Contact: $_storePhone');
      thankYouMsg.writeln('--------------------------------');
      thankYouMsg.writeln('Dear ${inv.customerName},');
      thankYouMsg.writeln('Thank you for shopping with us! 🙏');
      thankYouMsg.writeln('Your bill invoice is attached below.');
      thankYouMsg.writeln('--------------------------------');
      thankYouMsg.writeln('Invoice No: *${inv.invoiceNumber}*');
      thankYouMsg.writeln('Date: ${inv.createdAt.substring(0, 10)}');
      thankYouMsg.writeln('Grand Total: *₹${inv.totalAmount.toStringAsFixed(2)}*');
      thankYouMsg.writeln('Payment Status: ${inv.paymentMode.toUpperCase()}');
      thankYouMsg.writeln('--------------------------------');
      thankYouMsg.writeln('We look forward to serving you again!');

      // 3. Share PDF file with Thank You message (WhatsApp auto-attaches file + text)
      await Share.shareXFiles(
        [XFile(pdfFile.path)],
        text: thankYouMsg.toString(),
        subject: 'Invoice ${inv.invoiceNumber} from $_storeName',
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Share Error: $e'), backgroundColor: Colors.red),
        );
      }
    } finally {
      if (mounted) setState(() => _isSharing = false);
    }
  }

  void _showDynamicQrModal() {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Dynamic UPI QR Code', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              'Amount to Pay: ₹${_invoice.totalAmount.toStringAsFixed(2)}',
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 18, color: Colors.teal),
            ),
            const SizedBox(height: 6),
            const Text(
              'Scan with Google Pay, PhonePe, Paytm or BHIM',
              style: TextStyle(fontSize: 12, color: Colors.grey),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.teal.shade200, width: 2),
              ),
              child: QrImageView(
                data: _upiPaymentUrl,
                version: QrVersions.auto,
                size: 200.0,
              ),
            ),
            const SizedBox(height: 10),
            Text(
              'UPI ID: $_upiId',
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Colors.black87),
            ),
          ],
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final inv = _invoice;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Invoice Receipt'),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: 'New Bill / Back to POS',
          onPressed: () {
            Navigator.pushReplacement(
              context,
              MaterialPageRoute(builder: (_) => const PosBillingScreen()),
            );
          },
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Success banner
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.green.shade50,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.green.shade300),
            ),
            child: Row(
              children: [
                const Icon(Icons.check_circle, color: Colors.green, size: 28),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Bill Generated Successfully!', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                      Text('Invoice: ${inv.invoiceNumber}', style: const TextStyle(fontSize: 12, color: Colors.black54)),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),

          // Dynamic UPI QR Code Card for Instant Payment
          Card(
            color: Colors.teal.shade50,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: Colors.teal.shade200)),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Dynamic UPI Payment QR', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.teal)),
                          Text('Exact amount embedded', style: TextStyle(fontSize: 11, color: Colors.black54)),
                        ],
                      ),
                      FilledButton.tonalIcon(
                        icon: const Icon(Icons.qr_code, size: 18),
                        label: const Text('Show QR', style: TextStyle(fontSize: 12)),
                        onPressed: _showDynamicQrModal,
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Center(
                    child: Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: QrImageView(
                        data: _upiPaymentUrl,
                        version: QrVersions.auto,
                        size: 150.0,
                      ),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'Exact Amount: ₹${inv.totalAmount.toStringAsFixed(2)}',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.teal),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Receipt Slip View
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Builder(
                builder: (context) {
                  final mrpTotal = _items.fold<double>(0.0, (sum, item) => sum + item.mrpSubtotal);
                  final youSave = (mrpTotal - inv.totalAmount) > 0 ? (mrpTotal - inv.totalAmount) : 0.0;
                  return Column(
                    children: [
                      Text(
                        _storeName.toUpperCase(),
                        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, letterSpacing: 0.5),
                        textAlign: TextAlign.center,
                      ),
                      if (_storeAddress.isNotEmpty) Text(_storeAddress, style: const TextStyle(fontSize: 12, color: Colors.grey)),
                      if (_storePhone.isNotEmpty) Text('Phone: $_storePhone', style: const TextStyle(fontSize: 12, color: Colors.grey)),
                      const Divider(thickness: 1, height: 24),

                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('Customer: ${inv.customerName}', style: const TextStyle(fontWeight: FontWeight.w600)),
                          Text(inv.paymentMode.toUpperCase(), style: const TextStyle(fontWeight: FontWeight.bold, color: Colors.teal)),
                        ],
                      ),
                      const SizedBox(height: 8),

                      const Row(
                        children: [
                          Expanded(flex: 3, child: Text('Item', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5))),
                          Expanded(flex: 1, child: Text('Qty', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5), textAlign: TextAlign.center)),
                          Expanded(flex: 2, child: Text('MRP', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5), textAlign: TextAlign.right)),
                          Expanded(flex: 2, child: Text('Sale', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5), textAlign: TextAlign.right)),
                          Expanded(flex: 2, child: Text('Amt', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11.5), textAlign: TextAlign.right)),
                        ],
                      ),
                      const Divider(thickness: 0.5),

                      ..._items.map((item) {
                        return Padding(
                          padding: const EdgeInsets.symmetric(vertical: 4),
                          child: Row(
                            children: [
                              Expanded(flex: 3, child: Text(item.productName, style: const TextStyle(fontSize: 11.5))),
                              Expanded(
                                flex: 1,
                                child: Text(
                                  '${item.quantity % 1 == 0 ? item.quantity.toInt() : item.quantity}',
                                  style: const TextStyle(fontSize: 11.5),
                                  textAlign: TextAlign.center,
                                ),
                              ),
                              Expanded(
                                flex: 2,
                                child: Text(
                                  item.effectiveMrp.toStringAsFixed(2),
                                  style: TextStyle(
                                    fontSize: 11.5,
                                    color: Colors.grey.shade700,
                                    decoration: item.effectiveMrp > item.sellingPrice ? TextDecoration.lineThrough : null,
                                  ),
                                  textAlign: TextAlign.right,
                                ),
                              ),
                              Expanded(
                                flex: 2,
                                child: Text(
                                  item.sellingPrice.toStringAsFixed(2),
                                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
                                  textAlign: TextAlign.right,
                                ),
                              ),
                              Expanded(
                                flex: 2,
                                child: Text(
                                  '₹${item.subtotal.toStringAsFixed(2)}',
                                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.bold),
                                  textAlign: TextAlign.right,
                                ),
                              ),
                            ],
                          ),
                        );
                      }),

                      const Divider(thickness: 1, height: 20),

                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const Text('MRP TOTAL:', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.black54)),
                          Text('₹${mrpTotal.toStringAsFixed(2)}', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: Colors.black87)),
                        ],
                      ),
                      if (inv.discount > 0) ...[
                        const SizedBox(height: 3),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text('Discount:', style: TextStyle(fontSize: 12.5, color: Colors.orange)),
                            Text('-₹${inv.discount.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12.5, color: Colors.orange)),
                          ],
                        ),
                      ],
                      const SizedBox(height: 4),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          const Text('GRAND TOTAL:', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                          Text('₹${inv.totalAmount.toStringAsFixed(2)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.green)),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                        decoration: BoxDecoration(
                          color: Colors.green.shade50,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: Colors.green.shade300),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              '🎉 YOU SAVE:',
                              style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: Colors.green.shade900),
                            ),
                            Text(
                              '₹${youSave.toStringAsFixed(2)}',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: Colors.green.shade900),
                            ),
                          ],
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
          const SizedBox(height: 20),

          FilledButton.icon(
            icon: const Icon(Icons.edit_note, size: 22),
            label: const Text('Edit Bill (Remove Product & Reprint)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 14),
              backgroundColor: Colors.orange.shade800,
            ),
            onPressed: _invoice.id == null ? null : _openEditBill,
          ),
          const SizedBox(height: 10),

          // Connected Printer Status Strip (PC Bridge or Bluetooth)
          Builder(
            builder: (context) {
              final pcBill = (_pcConfig?.isBillActive ?? false);
              final hasAny = pcBill || _billPrinter != null;
              return Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: hasAny ? Colors.teal.shade50 : Colors.grey.shade100,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: hasAny ? Colors.teal.shade300 : Colors.grey.shade300,
                  ),
                ),
                child: Row(
                  children: [
                    Icon(
                      pcBill
                          ? Icons.computer
                          : (_billPrinter != null ? Icons.bluetooth_connected : Icons.print_disabled),
                      size: 18,
                      color: hasAny ? Colors.teal.shade800 : Colors.grey.shade700,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        pcBill
                            ? 'PC Printer: ${_pcConfig!.billPrinter} (${_pcConfig!.ip})'
                            : (_billPrinter != null
                                ? 'Bluetooth: ${_billPrinter!.name} (${_billPaperMm}mm)'
                                : 'PC / Bluetooth Bill Printer not connected'),
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: hasAny ? Colors.teal.shade900 : Colors.black87,
                        ),
                      ),
                    ),
                    TextButton(
                      style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                      onPressed: () async {
                        if (pcBill) {
                          final changed = await showPcPrinterSetupDialog(context);
                          if (changed && mounted) await _loadStoreSettings();
                        } else {
                          final changed = await showBluetoothPrinterPicker(context, role: PrinterTargetRole.bill);
                          if (changed && mounted) await _loadStoreSettings();
                        }
                      },
                      child: Text(hasAny ? 'Change' : 'Connect BT'),
                    ),
                    if (!pcBill)
                      TextButton(
                        style: TextButton.styleFrom(visualDensity: VisualDensity.compact),
                        onPressed: () async {
                          final changed = await showPcPrinterSetupDialog(context);
                          if (changed && mounted) await _loadStoreSettings();
                        },
                        child: const Text('PC Setup'),
                      ),
                  ],
                ),
              );
            },
          ),
          const SizedBox(height: 10),

          // Action Buttons: Print First, Next Customer Second, WhatsApp Optional Third
          FilledButton.icon(
            icon: _isPrinting
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                : const Icon(Icons.print, size: 20),
            label: Text(
              _isPrinting
                  ? 'Sending to Printer...'
                  : ((_pcConfig?.isBillActive ?? false)
                      ? '🖥️ Print on PC (${_pcConfig!.billPrinter})'
                      : (_billPrinter != null
                          ? '🖨️ Print on ${_billPrinter!.name}'
                          : '🖨️ Print Thermal Receipt (PC / BT / PDF)')),
            ),
            style: FilledButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 14),
              backgroundColor: Colors.teal.shade800,
              textStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
            ),
            onPressed: _isPrinting ? null : () => _printReceipt(),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            icon: const Icon(Icons.picture_as_pdf, size: 18),
            label: const Text('📄 Save PDF / Wi-Fi Print'),
            style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 11)),
            onPressed: _isPrinting ? null : () => _printReceipt(forcePdf: true),
          ),
          const SizedBox(height: 10),

          ElevatedButton.icon(
            icon: const Icon(Icons.add_shopping_cart, size: 20),
            label: const Text('➕ Next Customer (New Bill)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
            style: ElevatedButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 14),
              backgroundColor: Colors.green.shade800,
              foregroundColor: Colors.white,
            ),
            onPressed: () {
              Navigator.pushReplacement(
                context,
                MaterialPageRoute(builder: (_) => const PosBillingScreen()),
              );
            },
          ),
          const SizedBox(height: 14),

          // OPTIONAL EXTRA: WHATSAPP BILL
          OutlinedButton.icon(
            icon: _isSharing
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.share, color: Color(0xFF25D366)),
            label: Text(
              _isSharing ? 'Generating PDF...' : '📱 Send WhatsApp Bill (Extra / Optional)',
              style: const TextStyle(fontWeight: FontWeight.bold, color: Color(0xFF1E7E34)),
            ),
            style: OutlinedButton.styleFrom(
              padding: const EdgeInsets.symmetric(vertical: 12),
              side: const BorderSide(color: Color(0xFF25D366)),
            ),
            onPressed: _isSharing ? null : _shareWhatsAppBillWithPdf,
          ),
        ],
      ),
    );
  }
}
