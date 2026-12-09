import 'package:flutter/material.dart';
import '../database/db_helper.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../services/firebase_sync_service.dart';
import '../services/printer_service.dart';

/// Edit a bill that is already saved and printed.
/// Quantity removed here is added back to inventory on save.
class EditBillScreen extends StatefulWidget {
  final Invoice invoice;
  final List<InvoiceItem> items;

  const EditBillScreen({
    super.key,
    required this.invoice,
    required this.items,
  });

  @override
  State<EditBillScreen> createState() => _EditBillScreenState();
}

class _EditBillScreenState extends State<EditBillScreen> {
  late List<InvoiceItem> _items;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _items = widget.items
        .map((item) => InvoiceItem(
              id: item.id,
              invoiceId: item.invoiceId,
              productId: item.productId,
              productName: item.productName,
              barcode: item.barcode,
              quantity: item.quantity,
              unit: item.unit,
              costPrice: item.costPrice,
              sellingPrice: item.sellingPrice,
              mrpPrice: item.mrpPrice,
            ))
        .toList();
  }

  double get _totalAmount => _items.fold(0.0, (sum, item) => sum + item.subtotal);

  void _setQuantity(int index, double newQty) {
    setState(() {
      if (newQty <= 0) {
        _items.removeAt(index);
      } else {
        final item = _items[index];
        _items[index] = InvoiceItem(
          productId: item.productId,
          productName: item.productName,
          barcode: item.barcode,
          quantity: newQty,
          unit: item.unit,
          costPrice: item.costPrice,
          sellingPrice: item.sellingPrice,
          mrpPrice: item.mrpPrice,
        );
      }
    });
  }

  Future<void> _save({required bool printAfter}) async {
    final invoiceId = widget.invoice.id;
    if (invoiceId == null || _saving) return;

    if (_items.isEmpty) {
      final cancel = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Cancel this bill?'),
          content: const Text(
            'Bill se saare products hat gaye hain. Bill cancel ho jayega aur saara stock inventory me wapas add ho jayega.',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Back')),
            FilledButton(
              style: FilledButton.styleFrom(backgroundColor: Colors.red.shade700),
              onPressed: () => Navigator.pop(ctx, true),
              child: const Text('Cancel Bill'),
            ),
          ],
        ),
      );
      if (cancel != true || !mounted) return;
    }

    setState(() => _saving = true);
    try {
      final previousItems = List<InvoiceItem>.from(widget.items);
      if (_items.isEmpty) {
        final deleted = await DatabaseHelper.instance.deleteSavedInvoice(invoiceId);
        if (!deleted) {
          if (!mounted) return;
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('Bill nahi mili. Dobara try karein.'), backgroundColor: Colors.red),
          );
          return;
        }
        FirebaseSyncService.syncUpdatedInvoice(
          previous: widget.invoice,
          updated: widget.invoice,
          previousItems: previousItems,
          updatedItems: const [],
        );
        if (!mounted) return;
        Navigator.pop(context, 'deleted');
        return;
      }

      final saved = await DatabaseHelper.instance.updateSavedInvoice(
        invoiceId: invoiceId,
        items: _items,
      );
      if (!saved) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Bill update nahi ho paya.'), backgroundColor: Colors.red),
        );
        return;
      }

      final fresh = await DatabaseHelper.instance.getInvoiceById(invoiceId);
      if (fresh == null) return;

      FirebaseSyncService.syncUpdatedInvoice(
        previous: widget.invoice,
        updated: fresh,
        previousItems: previousItems,
        updatedItems: fresh.items,
      );

      if (printAfter) {
        final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
        final storePhone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '');
        final storeAddress = await DatabaseHelper.instance.getSetting('store_address', defaultValue: '');
        await PrinterService.printReceipt(
          invoice: fresh,
          items: fresh.items,
          storeName: storeName,
          storePhone: storePhone,
          storeAddress: storeAddress,
        );
      }

      if (!mounted) return;
      Navigator.pop(context, fresh);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Save error: $e'), backgroundColor: Colors.red),
      );
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final oldTotal = widget.invoice.totalAmount;
    return Scaffold(
      appBar: AppBar(
        title: Text('Edit ${widget.invoice.invoiceNumber}'),
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            margin: const EdgeInsets.fromLTRB(12, 12, 12, 4),
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.orange.shade50,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.orange.shade200),
            ),
            child: const Text(
              'Jo product hataoge ya quantity kam karoge, Save par wo stock inventory me wapas add ho jayega. Phir naya bill print kar sakte ho.',
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
            ),
          ),
          Expanded(
            child: _items.isEmpty
                ? const Center(
                    child: Text(
                      'Bill me koi product nahi bacha.\nCancel Bill dabane par stock wapas aa jayega.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: Colors.black54),
                    ),
                  )
                : ListView.separated(
                    itemCount: _items.length,
                    separatorBuilder: (_, __) => const Divider(height: 1),
                    itemBuilder: (ctx, index) {
                      final item = _items[index];
                      final qtyLabel = item.quantity % 1 == 0 ? item.quantity.toInt().toString() : item.quantity.toString();
                      return ListTile(
                        title: Text(item.productName, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                        subtitle: Text('₹${item.sellingPrice.toStringAsFixed(2)} / ${item.unit}'),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              icon: const Icon(Icons.remove_circle_outline, color: Colors.red),
                              onPressed: _saving ? null : () => _setQuantity(index, item.quantity - 1),
                            ),
                            Text(qtyLabel, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                            IconButton(
                              icon: const Icon(Icons.add_circle_outline, color: Colors.green),
                              onPressed: _saving ? null : () => _setQuantity(index, item.quantity + 1),
                            ),
                            SizedBox(
                              width: 64,
                              child: Text(
                                '₹${item.subtotal.toStringAsFixed(0)}',
                                textAlign: TextAlign.right,
                                style: const TextStyle(fontWeight: FontWeight.bold),
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
          Container(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
            decoration: BoxDecoration(
              color: Colors.white,
              boxShadow: [
                BoxShadow(color: Colors.black.withOpacity(0.08), blurRadius: 10, offset: const Offset(0, -3)),
              ],
            ),
            child: SafeArea(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        'Pehle: ₹${oldTotal.toStringAsFixed(2)}',
                        style: const TextStyle(color: Colors.black54, decoration: TextDecoration.lineThrough),
                      ),
                      Text(
                        'Naya Total: ₹${_totalAmount.toStringAsFixed(2)}',
                        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Colors.teal),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                      icon: _saving
                          ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                          : Icon(_items.isEmpty ? Icons.delete_outline : Icons.print),
                      label: Text(
                        _items.isEmpty ? 'Cancel Bill & Return Stock' : 'Save & Print New Bill',
                        style: const TextStyle(fontWeight: FontWeight.bold),
                      ),
                      style: FilledButton.styleFrom(
                        backgroundColor: _items.isEmpty ? Colors.red.shade700 : Colors.teal.shade800,
                        padding: const EdgeInsets.symmetric(vertical: 14),
                      ),
                      onPressed: _saving ? null : () => _save(printAfter: _items.isNotEmpty),
                    ),
                  ),
                  if (_items.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton(
                        onPressed: _saving ? null : () => _save(printAfter: false),
                        child: const Text('Save Only'),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
