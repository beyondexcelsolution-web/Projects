import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart' hide Barcode;
import '../database/db_helper.dart';
import '../models/purchase_bill.dart';
import '../models/product.dart';
import '../services/barcode_service.dart';
import '../services/scanner_feedback_service.dart';
import '../services/firebase_sync_service.dart';
import 'inventory_screen.dart';
import 'barcode_label_screen.dart';
import 'backup_screen.dart';

class PurchaseBillScannerScreen extends StatefulWidget {
  final PurchaseBill? billToEdit;
  const PurchaseBillScannerScreen({super.key, this.billToEdit});

  @override
  State<PurchaseBillScannerScreen> createState() => _PurchaseBillScannerScreenState();
}

class _PurchaseBillScannerScreenState extends State<PurchaseBillScannerScreen> {
  // Party Selection & Management
  List<String> _partyList = [];
  String? _selectedParty;
  final _newPartyController = TextEditingController();
  final _partyController = TextEditingController();

  // Edit Mode & Saved Bills
  int? _editingBillId;
  List<PurchaseBill> _allSavedBills = [];

  // Bill Meta
  final _billNumberController = TextEditingController();
  DateTime _billDate = DateTime.now();

  // Products in Bill (Starts 100% BLANK - no dummy items)
  final List<PurchaseBillItem> _items = [];

  // Existing Products for Autocomplete
  List<Product> _existingProducts = [];

  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadInitialData();
  }

  @override
  void dispose() {
    _newPartyController.dispose();
    _partyController.dispose();
    _billNumberController.dispose();
    super.dispose();
  }

  Future<void> _loadInitialData() async {
    setState(() => _isLoading = true);
    final parties = await DatabaseHelper.instance.getAllPartyNames();
    final prods = await DatabaseHelper.instance.getAllProducts();
    final savedBills = await DatabaseHelper.instance.getAllPurchaseBills();

    if (mounted) {
      setState(() {
        _partyList = parties;
        _allSavedBills = savedBills;
        if (_partyList.isNotEmpty && _selectedParty == null) {
          _selectedParty = _partyList.first;
          _partyController.text = _selectedParty!;
        }
        _existingProducts = prods;
        _isLoading = false;
      });

      if (widget.billToEdit != null) {
        await _loadBillForEditing(widget.billToEdit!);
      }
    }
  }

  // -------------------------------------------------------------
  // LOAD SAVED BILL FOR EDITING (ADD REMAINING ITEMS / UPDATE)
  // -------------------------------------------------------------
  Future<void> _loadBillForEditing(PurchaseBill bill) async {
    setState(() => _isLoading = true);
    final fullBill = await DatabaseHelper.instance.getPurchaseBillWithItems(bill.id ?? 0);

    if (mounted) {
      setState(() {
        _editingBillId = bill.id;
        _selectedParty = bill.partyName;
        _partyController.text = bill.partyName;
        _billNumberController.text = bill.billNumber;
        _billDate = DateTime.tryParse(bill.billDate) ?? DateTime.now();
        _items.clear();
        if (fullBill != null && fullBill.items.isNotEmpty) {
          _items.addAll(fullBill.items);
        } else if (bill.items.isNotEmpty) {
          _items.addAll(bill.items);
        }
        _isLoading = false;
      });

      ScaffoldMessenger.of(context).hideCurrentSnackBar();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('✏️ Loaded Bill #${bill.billNumber} (${bill.partyName}). You can now add remaining items or edit existing items!'),
          backgroundColor: Colors.teal.shade800,
          duration: const Duration(seconds: 4),
        ),
      );
    }
  }

  void _resetToNewBill() {
    setState(() {
      _editingBillId = null;
      _items.clear();
      _billNumberController.clear();
      _billDate = DateTime.now();
      if (_partyList.isNotEmpty) {
        _selectedParty = _partyList.first;
        _partyController.text = _partyList.first;
      }
    });

    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Switched to New Purchase Bill entry'),
        duration: Duration(seconds: 2),
      ),
    );
  }

  // -------------------------------------------------------------
  // MODAL: VIEW SAVED PURCHASE BILLS & CHOOSE ONE TO EDIT
  // -------------------------------------------------------------
  void _openSavedBillsModal() {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (modalCtx) {
        return StatefulBuilder(
          builder: (ctx, setModalState) {
            return Container(
              height: MediaQuery.of(context).size.height * 0.75,
              padding: const EdgeInsets.fromLTRB(16, 16, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.history, color: Colors.teal.shade800, size: 24),
                          const SizedBox(width: 8),
                          Text(
                            'Saved Purchase Bills (${_allSavedBills.length})',
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                          ),
                        ],
                      ),
                      IconButton(
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.pop(modalCtx),
                      ),
                    ],
                  ),
                  const Text(
                    'Select a bill to edit, add remaining items, or update wholesale rates',
                    style: TextStyle(fontSize: 11, color: Colors.grey),
                  ),
                  const Divider(height: 20),
                  Expanded(
                    child: _allSavedBills.isEmpty
                        ? const Center(
                            child: Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Icon(Icons.receipt_long, size: 48, color: Colors.grey),
                                SizedBox(height: 10),
                                Text(
                                  'No Saved Purchase Bills Found',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.black54),
                                ),
                                SizedBox(height: 4),
                                Text(
                                  'Save a wholesale bill to view and edit it here later.',
                                  style: TextStyle(fontSize: 11, color: Colors.grey),
                                ),
                              ],
                            ),
                          )
                        : ListView.separated(
                            itemCount: _allSavedBills.length,
                            separatorBuilder: (_, __) => const SizedBox(height: 8),
                            itemBuilder: (context, idx) {
                              final bill = _allSavedBills[idx];
                              final isCurrent = _editingBillId == bill.id;

                              return Card(
                                elevation: isCurrent ? 2.5 : 1,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12),
                                  side: BorderSide(
                                    color: isCurrent ? Colors.teal : Colors.grey.shade300,
                                    width: isCurrent ? 2 : 1,
                                  ),
                                ),
                                child: Padding(
                                  padding: const EdgeInsets.all(12),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                        children: [
                                          Expanded(
                                            child: Text(
                                              bill.partyName,
                                              style: TextStyle(
                                                fontWeight: FontWeight.bold,
                                                fontSize: 14,
                                                color: Colors.teal.shade900,
                                              ),
                                              overflow: TextOverflow.ellipsis,
                                            ),
                                          ),
                                          Container(
                                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                            decoration: BoxDecoration(
                                              color: Colors.teal.shade50,
                                              borderRadius: BorderRadius.circular(6),
                                              border: Border.all(color: Colors.teal.shade200),
                                            ),
                                            child: Text(
                                              'Bill: ${bill.billNumber}',
                                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal.shade800),
                                            ),
                                          ),
                                        ],
                                      ),
                                      const SizedBox(height: 6),
                                      Row(
                                        children: [
                                          Icon(Icons.calendar_today, size: 12, color: Colors.grey.shade600),
                                          const SizedBox(width: 4),
                                          Text(
                                            bill.billDate,
                                            style: TextStyle(fontSize: 11, color: Colors.grey.shade700),
                                          ),
                                          const SizedBox(width: 12),
                                          Icon(Icons.inventory_2, size: 12, color: Colors.grey.shade600),
                                          const SizedBox(width: 4),
                                          Text(
                                            '${bill.totalItems} Items',
                                            style: TextStyle(fontSize: 11, color: Colors.grey.shade700),
                                          ),
                                          const Spacer(),
                                          Text(
                                            '₹${bill.totalAmount.toStringAsFixed(2)}',
                                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.black87),
                                          ),
                                        ],
                                      ),
                                      const Divider(height: 16),
                                      Row(
                                        mainAxisAlignment: MainAxisAlignment.end,
                                        children: [
                                          IconButton(
                                            icon: const Icon(Icons.delete_outline, color: Colors.red, size: 20),
                                            tooltip: 'Delete Bill',
                                            onPressed: () async {
                                              final confirm = await showDialog<bool>(
                                                context: context,
                                                builder: (dlgCtx) => AlertDialog(
                                                  title: const Text('Delete Purchase Bill?'),
                                                  content: Text('Are you sure you want to delete Bill #${bill.billNumber}? Stock added by this bill will be deducted from inventory.'),
                                                  actions: [
                                                    TextButton(onPressed: () => Navigator.pop(dlgCtx, false), child: const Text('Cancel')),
                                                    ElevatedButton(
                                                      style: ElevatedButton.styleFrom(backgroundColor: Colors.red, foregroundColor: Colors.white),
                                                      onPressed: () => Navigator.pop(dlgCtx, true),
                                                      child: const Text('Delete'),
                                                    ),
                                                  ],
                                                ),
                                              );

                                              if (confirm == true && bill.id != null) {
                                                await DatabaseHelper.instance.deletePurchaseBill(bill.id!);
                                                final updatedBills = await DatabaseHelper.instance.getAllPurchaseBills();
                                                setState(() {
                                                  _allSavedBills = updatedBills;
                                                  if (_editingBillId == bill.id) {
                                                    _resetToNewBill();
                                                  }
                                                });
                                                setModalState(() {});
                                              }
                                            },
                                          ),
                                          const SizedBox(width: 6),
                                          ElevatedButton.icon(
                                            style: ElevatedButton.styleFrom(
                                              backgroundColor: Colors.teal.shade800,
                                              foregroundColor: Colors.white,
                                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                            ),
                                            icon: const Icon(Icons.edit, size: 16),
                                            label: Text(
                                              isCurrent ? 'Currently Editing' : '✏️ Edit / Update Bill',
                                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                                            ),
                                            onPressed: () {
                                              Navigator.pop(modalCtx);
                                              _loadBillForEditing(bill);
                                            },
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                              );
                            },
                          ),
                  ),
                ],
              ),
            );
          },
        );
      },
    );
  }

  // -------------------------------------------------------------
  // SAVE NEW PARTY PERMANENTLY IN DATABASE
  // -------------------------------------------------------------
  Future<void> _saveNewParty(String name) async {
    final clean = name.trim();
    if (clean.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please enter a party name to save!'), backgroundColor: Colors.orange),
      );
      return;
    }

    await DatabaseHelper.instance.insertParty(clean);
    final updatedList = await DatabaseHelper.instance.getAllPartyNames();

    if (mounted) {
      setState(() {
        _partyList = updatedList;
        _selectedParty = clean;
        _partyController.text = clean;
        _newPartyController.clear();
      });

      FocusScope.of(context).unfocus();

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('✓ Party "$clean" saved permanently for future bills!'),
          backgroundColor: Colors.green.shade800,
          duration: const Duration(seconds: 3),
        ),
      );
    }
  }

  // -------------------------------------------------------------
  // DIALOG: ADD / EDIT PRODUCT FROM PURCHASE BILL
  // -------------------------------------------------------------
  void _openAddOrEditProductModal({PurchaseBillItem? existingItem, int? editIndex}) {
    final isEditing = existingItem != null && editIndex != null;

    final nameController = TextEditingController(text: existingItem?.productName ?? '');
    final qtyController = TextEditingController(text: existingItem != null ? existingItem.quantity.toInt().toString() : '');
    final costController = TextEditingController(text: existingItem != null && existingItem.costPrice > 0 ? existingItem.costPrice.toStringAsFixed(2) : '');
    final sellController = TextEditingController(text: existingItem != null && existingItem.sellingPrice > 0 ? existingItem.sellingPrice.toStringAsFixed(2) : '');
    final sksController = TextEditingController(
      text: existingItem != null && existingItem.sksPrice > 0
          ? existingItem.sksPrice.toStringAsFixed(2)
          : (existingItem != null && existingItem.sellingPrice > 0 ? existingItem.sellingPrice.toStringAsFixed(2) : ''),
    );
    String modalBillingRateType = existingItem?.billingRateType ?? 'SKS';
    final barcodeController = TextEditingController(text: existingItem?.barcode ?? '');
    String selectedUnit = existingItem?.unit ?? 'Packet';
    String selectedCategory = existingItem?.category ?? 'General';

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (modalContext, setModalState) {
            final cost = double.tryParse(costController.text.trim()) ?? 0.0;
            final sell = double.tryParse(sellController.text.trim()) ?? 0.0;
            final sks = double.tryParse(sksController.text.trim()) ?? (sell > 0 ? sell : 0.0);
            final effectiveSell = (modalBillingRateType == 'MRP') ? sell : (sks > 0 ? sks : sell);
            final profit = effectiveSell - cost;
            final marginPct = cost > 0 ? ((profit / cost) * 100).toStringAsFixed(1) : '0';

            Future<void> lookupAndFill(String code) async {
              final clean = code.trim().replaceAll(' ', '');
              if (clean.isEmpty) return;

              Product? prod = await DatabaseHelper.instance.getProductByBarcode(clean);
              prod ??= await FirebaseSyncService.fetchSingleProductFromFirebase(clean);
              prod ??= _existingProducts.cast<Product?>().firstWhere(
                (p) => p?.barcode == clean || p?.barcode.replaceAll(' ', '') == clean,
                orElse: () => null,
              );

              if (prod != null) {
                setModalState(() {
                  nameController.text = prod!.name;
                  if (prod.costPrice > 0) costController.text = prod.costPrice.toStringAsFixed(2);
                  if (prod.sellingPrice > 0) sellController.text = prod.sellingPrice.toStringAsFixed(2);
                  if (prod.sksPrice > 0) {
                    sksController.text = prod.sksPrice.toStringAsFixed(2);
                  } else if (prod.sellingPrice > 0) {
                    sksController.text = prod.sellingPrice.toStringAsFixed(2);
                  }
                  modalBillingRateType = prod.billingRateType;
                  selectedCategory = prod.category;
                  selectedUnit = prod.unit;
                });
              }
            }

            return Padding(
              padding: EdgeInsets.only(
                left: 18,
                right: 18,
                top: 18,
                bottom: MediaQuery.of(modalContext).viewInsets.bottom + 18,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Modal Header
                    Row(
                      children: [
                        CircleAvatar(
                          backgroundColor: Colors.teal.shade50,
                          radius: 20,
                          child: Icon(isEditing ? Icons.edit : Icons.add_shopping_cart, color: Colors.teal.shade800, size: 22),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                isEditing ? 'Edit Product from Bill' : 'Add Product from Purchase Bill',
                                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                              ),
                              const Text(
                                'Enter item name, wholesale cost, MRP & scan barcode',
                                style: TextStyle(fontSize: 11, color: Colors.black54),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.pop(modalContext),
                        ),
                      ],
                    ),
                    const Divider(height: 24),

                    // 1. COMPANY PACKET BARCODE (TOP-MOST FIELD AS REQUESTED)
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: Colors.teal.shade50,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: Colors.teal.shade400, width: 1.5),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Row(
                                children: [
                                  Icon(Icons.qr_code_scanner, color: Colors.teal.shade900, size: 20),
                                  const SizedBox(width: 6),
                                  const Text(
                                    '1. Packet Barcode *',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal),
                                  ),
                                ],
                              ),
                              if (barcodeController.text.trim().isNotEmpty)
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                                  decoration: BoxDecoration(
                                    color: Colors.green.shade100,
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: const Text('Barcode Set ✓', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.green)),
                                ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          TextField(
                            controller: barcodeController,
                            autofocus: !isEditing,
                            style: const TextStyle(fontFamily: 'monospace', fontSize: 14, fontWeight: FontWeight.bold),
                            decoration: InputDecoration(
                              hintText: 'Scan, generate or type barcode...',
                              prefixIcon: const Icon(Icons.qr_code_2, size: 20, color: Colors.teal),
                              fillColor: Colors.white,
                              filled: true,
                              border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                              isDense: true,
                              suffixIcon: barcodeController.text.trim().isNotEmpty
                                  ? Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        IconButton(
                                          icon: const Icon(Icons.clear, size: 18, color: Colors.grey),
                                          onPressed: () {
                                            setModalState(() {
                                              barcodeController.clear();
                                            });
                                          },
                                        ),
                                        const Icon(Icons.check_circle, color: Colors.green, size: 18),
                                        const SizedBox(width: 8),
                                      ],
                                    )
                                  : null,
                            ),
                            onChanged: (val) {
                              setModalState(() {});
                              lookupAndFill(val);
                            },
                          ),
                          const SizedBox(height: 10),
                          // Prominent Action Buttons: Scan Barcode + Auto-Generate (Side by Side) + Print Barcode
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: [
                              // 1. Scan Barcode Button
                              ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: Colors.teal.shade800,
                                  foregroundColor: Colors.white,
                                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                  elevation: 2,
                                ),
                                icon: const Icon(Icons.camera_alt, size: 16),
                                label: const Text('Scan 📷', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                                onPressed: () {
                                  _openBarcodeScannerModal((scannedCode) {
                                    setModalState(() {
                                      barcodeController.text = scannedCode;
                                    });
                                    lookupAndFill(scannedCode);
                                  });
                                },
                              ),

                              // 2. Auto-Generate Barcode Button (Right next to Scan button as requested)
                              ElevatedButton.icon(
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: Colors.amber.shade800,
                                  foregroundColor: Colors.white,
                                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                  elevation: 2,
                                ),
                                icon: const Icon(Icons.bolt, size: 16),
                                label: const Text('⚡ Auto Barcode', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                                onPressed: () {
                                  setModalState(() {
                                    barcodeController.text = BarcodeService.generateBarcode();
                                  });
                                },
                              ),

                              // 3. Print Barcode Button (Print Barcode option as requested)
                              if (barcodeController.text.trim().isNotEmpty)
                                ElevatedButton.icon(
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: Colors.indigo.shade700,
                                    foregroundColor: Colors.white,
                                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                                    elevation: 2,
                                  ),
                                  icon: const Icon(Icons.print, size: 16),
                                  label: const Text('🖨️ Print Label', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                                  onPressed: () {
                                    final tempProduct = Product(
                                      name: nameController.text.trim().isEmpty ? 'Loose Product' : nameController.text.trim(),
                                      barcode: barcodeController.text.trim(),
                                      costPrice: double.tryParse(costController.text.trim()) ?? 0.0,
                                      sellingPrice: double.tryParse(sellController.text.trim()) ?? 0.0,
                                      sksPrice: double.tryParse(sksController.text.trim()) ?? (double.tryParse(sellController.text.trim()) ?? 0.0),
                                      billingRateType: modalBillingRateType,
                                      stockQuantity: double.tryParse(qtyController.text.trim()) ?? 1.0,
                                      unit: selectedUnit,
                                      category: selectedCategory,
                                    );
                                    Navigator.push(
                                      context,
                                      MaterialPageRoute(builder: (_) => BarcodeLabelScreen(product: tempProduct)),
                                    );
                                  },
                                ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          const Text(
                            'Scan 1 packet barcode or tap ⚡ Auto Barcode for loose items. Tap 🖨️ Print Label to print barcode stickers.',
                            style: TextStyle(fontSize: 10, color: Colors.blueGrey, height: 1.2),
                          ),
                        ],
                      ),
                    ),
                    if (nameController.text.trim().isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                        decoration: BoxDecoration(
                          color: Colors.green.shade50,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: Colors.green.shade300),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.check_circle, size: 16, color: Colors.green),
                            const SizedBox(width: 6),
                            Expanded(
                              child: Text(
                                '✓ Master Product details loaded! Enter received Quantity below.',
                                style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.green.shade900),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 14),

                    // 2. PRODUCT NAME (CLEAN AUTOCOMPLETE FROM USER'S OWN PRODUCTS)
                    const Text('2. Product Name *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    const SizedBox(height: 6),
                    Autocomplete<String>(
                      initialValue: TextEditingValue(text: nameController.text),
                      optionsBuilder: (TextEditingValue textEditingValue) {
                        final q = textEditingValue.text.trim().toLowerCase();
                        if (q.isEmpty) return const Iterable<String>.empty();

                        final Set<String> matches = {};
                        // Suggest only from existing store products added by user
                        for (final prod in _existingProducts) {
                          if (prod.name.toLowerCase().contains(q)) {
                            matches.add(prod.name);
                          }
                        }
                        return matches.take(8);
                      },
                      onSelected: (String selection) {
                        nameController.text = selection;
                        final existing = _existingProducts.cast<Product?>().firstWhere(
                          (p) => p?.name.toLowerCase() == selection.toLowerCase(),
                          orElse: () => null,
                        );
                        if (existing != null) {
                          setModalState(() {
                            if (barcodeController.text.trim().isEmpty) {
                              barcodeController.text = existing.barcode;
                            }
                            if (sellController.text.trim().isEmpty && existing.sellingPrice > 0) {
                              sellController.text = existing.sellingPrice.toStringAsFixed(2);
                            }
                            if (sksController.text.trim().isEmpty && existing.sksPrice > 0) {
                              sksController.text = existing.sksPrice.toStringAsFixed(2);
                            }
                            if (costController.text.trim().isEmpty && existing.costPrice > 0) {
                              costController.text = existing.costPrice.toStringAsFixed(2);
                            }
                            selectedCategory = existing.category;
                            selectedUnit = existing.unit;
                          });
                        }
                      },
                      fieldViewBuilder: (context, controller, focusNode, onFieldSubmitted) {
                        if (nameController.text.isNotEmpty && controller.text.isEmpty) {
                          controller.text = nameController.text;
                        }
                        return TextField(
                          controller: controller,
                          focusNode: focusNode,
                          decoration: InputDecoration(
                            hintText: 'e.g. Atta 10kg, Basmati Rice, Mustard Oil 1L...',
                            prefixIcon: const Icon(Icons.shopping_bag_outlined, size: 20),
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                            isDense: true,
                          ),
                          onChanged: (val) {
                            nameController.text = val;
                          },
                        );
                      },
                    ),
                    const SizedBox(height: 14),

                    // 3. QUANTITY & UNIT
                    Row(
                      children: [
                        Expanded(
                          flex: 3,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('3. Quantity (Qty) *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                              const SizedBox(height: 6),
                              TextField(
                                controller: qtyController,
                                keyboardType: TextInputType.number,
                                decoration: InputDecoration(
                                  hintText: 'Qty',
                                  prefixIcon: const Icon(Icons.format_list_numbered, size: 20),
                                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                  isDense: true,
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          flex: 2,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Unit', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                              const SizedBox(height: 6),
                              DropdownButtonFormField<String>(
                                value: selectedUnit,
                                decoration: InputDecoration(
                                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                  isDense: true,
                                  contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
                                ),
                                items: const [
                                  DropdownMenuItem(value: 'Packet', child: Text('Packet')),
                                  DropdownMenuItem(value: 'Pcs', child: Text('Pcs')),
                                  DropdownMenuItem(value: 'Box', child: Text('Box')),
                                  DropdownMenuItem(value: 'Kg', child: Text('Kg')),
                                  DropdownMenuItem(value: 'Liter', child: Text('Liter')),
                                  DropdownMenuItem(value: 'Bottle', child: Text('Bottle')),
                                ],
                                onChanged: (val) {
                                  if (val != null) setModalState(() => selectedUnit = val);
                                },
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),

                    // 4. PURCHASE COST, MRP & SKS RATE
                    Row(
                      children: [
                        // Kharid Bhav
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('4. Purchase Cost (₹) *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                              const SizedBox(height: 2),
                              const Text('Bill Cost / Unit', style: TextStyle(fontSize: 10, color: Colors.grey)),
                              const SizedBox(height: 4),
                              TextField(
                                controller: costController,
                                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                decoration: InputDecoration(
                                  hintText: '0.00',
                                  prefixText: '₹ ',
                                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                  isDense: true,
                                ),
                                onChanged: (_) => setModalState(() {}),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 10),
                        // MRP
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Printed MRP (₹) *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.blueGrey)),
                              const SizedBox(height: 2),
                              const Text('Printed Packet MRP', style: TextStyle(fontSize: 10, color: Colors.blueGrey)),
                              const SizedBox(height: 4),
                              TextField(
                                controller: sellController,
                                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                decoration: InputDecoration(
                                  hintText: '0.00',
                                  prefixText: '₹ ',
                                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                                  isDense: true,
                                ),
                                onChanged: (v) {
                                  if (sksController.text.trim().isEmpty) {
                                    sksController.text = v;
                                  }
                                  setModalState(() {});
                                },
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),

                    // SKS Rate Field
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('SKS Rate / Selling Rate (₹) *', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal)),
                        const SizedBox(height: 2),
                        const Text('Discounted Customer Rate at Shri Kirana Store (defaults to MRP)', style: TextStyle(fontSize: 10, color: Colors.teal)),
                        const SizedBox(height: 4),
                        TextField(
                          controller: sksController,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          style: TextStyle(fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                          decoration: InputDecoration(
                            hintText: '0.00',
                            prefixText: '₹ ',
                            prefixIcon: const Icon(Icons.sell_outlined, color: Colors.teal, size: 20),
                            border: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(10),
                              borderSide: BorderSide(color: Colors.teal.shade700, width: 2),
                            ),
                            enabledBorder: OutlineInputBorder(
                              borderRadius: BorderRadius.circular(10),
                              borderSide: BorderSide(color: Colors.teal.shade600, width: 1.5),
                            ),
                            isDense: true,
                            filled: true,
                            fillColor: Colors.teal.shade50.withOpacity(0.35),
                          ),
                          onChanged: (_) => setModalState(() {}),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),

                    // Billing Rate Mode: SKS Rate vs MRP (2 Checkboxes)
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: Colors.teal.shade300, width: 1.2),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Row(
                            children: [
                              Icon(Icons.check_box_outlined, size: 16, color: Colors.teal),
                              SizedBox(width: 6),
                              Text(
                                'Counter Billing Rate Selection:',
                                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Colors.teal),
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          // Checkbox 1: SKS Rate
                          InkWell(
                            onTap: () => setModalState(() => modalBillingRateType = 'SKS'),
                            borderRadius: BorderRadius.circular(6),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                              margin: const EdgeInsets.only(bottom: 6),
                              decoration: BoxDecoration(
                                color: modalBillingRateType == 'SKS' ? Colors.teal.shade50 : Colors.grey.shade50,
                                borderRadius: BorderRadius.circular(6),
                                border: Border.all(
                                  color: modalBillingRateType == 'SKS' ? Colors.teal.shade700 : Colors.grey.shade300,
                                  width: modalBillingRateType == 'SKS' ? 1.5 : 1.0,
                                ),
                              ),
                              child: Row(
                                children: [
                                  Checkbox(
                                    value: modalBillingRateType == 'SKS',
                                    activeColor: Colors.teal.shade800,
                                    onChanged: (val) => setModalState(() => modalBillingRateType = 'SKS'),
                                  ),
                                  Expanded(
                                    child: Text(
                                      'Sell at SKS Rate (₹${sks > 0 ? sks.toStringAsFixed(2) : sell.toStringAsFixed(2)})',
                                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                                    ),
                                  ),
                                  if (modalBillingRateType == 'SKS')
                                    const Icon(Icons.check_circle, color: Colors.teal, size: 18),
                                ],
                              ),
                            ),
                          ),
                          // Checkbox 2: MRP
                          InkWell(
                            onTap: () => setModalState(() => modalBillingRateType = 'MRP'),
                            borderRadius: BorderRadius.circular(6),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                              decoration: BoxDecoration(
                                color: modalBillingRateType == 'MRP' ? Colors.amber.shade50 : Colors.grey.shade50,
                                borderRadius: BorderRadius.circular(6),
                                border: Border.all(
                                  color: modalBillingRateType == 'MRP' ? Colors.amber.shade800 : Colors.grey.shade300,
                                  width: modalBillingRateType == 'MRP' ? 1.5 : 1.0,
                                ),
                              ),
                              child: Row(
                                children: [
                                  Checkbox(
                                    value: modalBillingRateType == 'MRP',
                                    activeColor: Colors.amber.shade900,
                                    onChanged: (val) => setModalState(() => modalBillingRateType = 'MRP'),
                                  ),
                                  Expanded(
                                    child: Text(
                                      'Sell at Printed MRP (₹${sell.toStringAsFixed(2)})',
                                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                                    ),
                                  ),
                                  if (modalBillingRateType == 'MRP')
                                    Icon(Icons.check_circle, color: Colors.amber.shade900, size: 18),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),

                    // Live Profit Calculation Banner
                    if (cost > 0 && effectiveSell > 0) ...[
                      const SizedBox(height: 8),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                        decoration: BoxDecoration(
                          color: profit >= 0 ? Colors.green.shade50 : Colors.red.shade50,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: profit >= 0 ? Colors.green.shade200 : Colors.red.shade200),
                        ),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              profit >= 0
                                  ? '✓ Profit: ₹${profit.toStringAsFixed(2)} / unit ($marginPct% Margin)'
                                  : '⚠️ Loss: -₹${profit.abs().toStringAsFixed(2)} / unit',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.bold,
                                color: profit >= 0 ? Colors.green.shade900 : Colors.red.shade900,
                              ),
                            ),
                            Text(
                              'Total: ₹${(profit * (double.tryParse(qtyController.text) ?? 1)).toStringAsFixed(2)}',
                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.grey.shade700),
                            ),
                          ],
                        ),
                      ),
                    ],
                    const SizedBox(height: 20),

                    // SUBMIT BUTTON
                    SizedBox(
                      width: double.infinity,
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.teal.shade800,
                          foregroundColor: Colors.white,
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                        ),
                        icon: Icon(isEditing ? Icons.check : Icons.add, size: 20),
                        label: Text(
                          isEditing ? 'Update Product in Bill' : '+ Add Product to Bill',
                          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
                        ),
                        onPressed: () {
                          final name = nameController.text.trim();
                          final qty = double.tryParse(qtyController.text.trim()) ?? 0.0;
                          final costPrice = double.tryParse(costController.text.trim()) ?? 0.0;
                          final sellPrice = double.tryParse(sellController.text.trim()) ?? 0.0;
                          final rawSks = double.tryParse(sksController.text.trim()) ?? sellPrice;
                          final sksPrice = rawSks > 0 ? rawSks : sellPrice;
                          var barcode = barcodeController.text.trim();

                          if (name.isEmpty) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Please enter Product Name!'), backgroundColor: Colors.red),
                            );
                            return;
                          }
                          if (qty <= 0) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Please enter a valid Quantity (> 0)!'), backgroundColor: Colors.red),
                            );
                            return;
                          }
                          if (costPrice <= 0) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Please enter Purchase Cost (Kharid Bhav)!'), backgroundColor: Colors.red),
                            );
                            return;
                          }
                          if (sellPrice <= 0) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              const SnackBar(content: Text('Please enter MRP!'), backgroundColor: Colors.red),
                            );
                            return;
                          }

                          if (barcode.isEmpty) {
                            barcode = BarcodeService.generateBarcode();
                          }

                          final newItem = PurchaseBillItem(
                            productName: name,
                            quantity: qty,
                            costPrice: costPrice,
                            sellingPrice: sellPrice,
                            sksPrice: sksPrice,
                            billingRateType: modalBillingRateType,
                            barcode: barcode,
                            unit: selectedUnit,
                            category: selectedCategory,
                          );

                          setState(() {
                            if (isEditing) {
                              _items[editIndex] = newItem;
                            } else {
                              _items.add(newItem);
                            }
                          });

                          Navigator.pop(modalContext);

                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text('✓ Added "$name" (${qty.toInt()} $selectedUnit) to bill!'),
                              backgroundColor: Colors.teal.shade800,
                              duration: const Duration(milliseconds: 1500),
                            ),
                          );
                        },
                      ),
                    ),
                  ],
                ),
              ),
            );
          },
        );
      },
    );
  }

  // -------------------------------------------------------------
  // CAMERA BARCODE SCANNER MODAL (FOR 1 PACKET PACKAGING BARCODE)
  // -------------------------------------------------------------
  void _openBarcodeScannerModal(Function(String) onBarcodeScanned) {
    final scannerCtrl = MobileScannerController(
      detectionSpeed: DetectionSpeed.normal,
    );
    bool isLocked = true; // Safe mode: User aligns red frame on exact packet, then taps Unlock to scan

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(16))),
      builder: (ctx) => StatefulBuilder(
        builder: (modalCtx, setScannerState) => SizedBox(
          height: 440,
          child: Column(
            children: [
              AppBar(
                title: const Text('Scan Packet Barcode', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                automaticallyImplyLeading: false,
                actions: [
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 8),
                    child: FilledButton.icon(
                      style: FilledButton.styleFrom(
                        backgroundColor: isLocked ? Colors.orange.shade800 : Colors.green.shade700,
                        padding: const EdgeInsets.symmetric(horizontal: 10),
                      ),
                      icon: Icon(isLocked ? Icons.lock : Icons.lock_open, size: 15),
                      label: Text(
                        isLocked ? 'Locked' : 'Scanning',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                      ),
                      onPressed: () => setScannerState(() => isLocked = !isLocked),
                    ),
                  ),
                  IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.pop(ctx)),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                color: isLocked ? Colors.amber.shade50 : Colors.green.shade50,
                child: Row(
                  children: [
                    Icon(
                      isLocked ? Icons.lock_outline : Icons.qr_code_scanner,
                      size: 18,
                      color: isLocked ? Colors.orange.shade900 : Colors.green.shade800,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        isLocked
                            ? 'Safe Mode: Packet red box me set karke neeche UNLOCK dabayein (aas-paas ke packets scan nahi honge).'
                            : 'Scanner Unlocked! Sirf red box ke andar wala barcode scan hoga.',
                        style: TextStyle(
                          fontSize: 11.5,
                          color: isLocked ? Colors.orange.shade900 : Colors.green.shade900,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: LayoutBuilder(
                  builder: (boxCtx, constraints) {
                    const boxW = 240.0;
                    const boxH = 120.0;
                    final scanRect = Rect.fromCenter(
                      center: Offset(constraints.maxWidth / 2, constraints.maxHeight / 2),
                      width: boxW,
                      height: boxH,
                    );
                    return Stack(
                      children: [
                        MobileScanner(
                          controller: scannerCtrl,
                          scanWindow: scanRect,
                          errorBuilder: (context, error, child) {
                            return Container(
                              color: Colors.black87,
                              alignment: Alignment.center,
                              padding: const EdgeInsets.all(16),
                              child: const Column(
                                mainAxisAlignment: MainAxisAlignment.center,
                                children: [
                                  Icon(Icons.videocam_off, color: Colors.amber, size: 32),
                                  SizedBox(height: 8),
                                  Text(
                                    'Camera permission required',
                                    style: TextStyle(color: Colors.white, fontSize: 13, fontWeight: FontWeight.bold),
                                  ),
                                  SizedBox(height: 4),
                                  Text(
                                    'Please enable Camera permission in Settings, or type the barcode numbers manually.',
                                    style: TextStyle(color: Colors.white70, fontSize: 11),
                                    textAlign: TextAlign.center,
                                  ),
                                ],
                              ),
                            );
                          },
                          onDetect: (capture) {
                            if (isLocked) return;
                            final barcodes = capture.barcodes;
                            for (final b in barcodes) {
                              if (b.rawValue != null && b.rawValue!.isNotEmpty) {
                                final code = b.rawValue!.trim();
                                ScannerFeedbackService.playScanSuccess();
                                Navigator.pop(ctx);
                                onBarcodeScanned(code);
                                break;
                              }
                            }
                          },
                        ),
                        Center(
                          child: Container(
                            width: boxW,
                            height: boxH,
                            decoration: BoxDecoration(
                              border: Border.all(
                                color: isLocked ? Colors.amber : Colors.greenAccent,
                                width: 2.5,
                              ),
                              borderRadius: BorderRadius.circular(8),
                            ),
                          ),
                        ),
                        if (isLocked)
                          Center(
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                              decoration: BoxDecoration(
                                color: Colors.black.withOpacity(0.65),
                                borderRadius: BorderRadius.circular(20),
                              ),
                              child: const Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Icon(Icons.lock, color: Colors.amber, size: 16),
                                  SizedBox(width: 6),
                                  Text(
                                    'LOCKED • Aim Box First',
                                    style: TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.bold),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    );
                  },
                ),
              ),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 14),
                color: Colors.white,
                child: FilledButton.icon(
                  style: FilledButton.styleFrom(
                    backgroundColor: isLocked ? Colors.green.shade700 : Colors.orange.shade800,
                    padding: const EdgeInsets.symmetric(vertical: 13),
                  ),
                  icon: Icon(isLocked ? Icons.lock_open : Icons.lock),
                  label: Text(
                    isLocked ? '🔓 Unlock Scanner & Scan Now' : '🔒 Lock Scanner (Stop Scanning)',
                    style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold),
                  ),
                  onPressed: () => setScannerState(() => isLocked = !isLocked),
                ),
              ),
            ],
          ),
        ),
      ),
    ).whenComplete(() {
      scannerCtrl.dispose();
    });
  }

  // -------------------------------------------------------------
  // SAVE COMPLETE PURCHASE BILL & UPDATE INVENTORY
  // -------------------------------------------------------------
  Future<void> _saveAndMoveToInventory() async {
    final party = _selectedParty?.trim() ?? _partyController.text.trim();
    if (party.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please select or enter a Wholesaler Party!'), backgroundColor: Colors.red),
      );
      return;
    }

    if (_items.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please add at least 1 product from the bill!'), backgroundColor: Colors.red),
      );
      return;
    }

    // Auto-save party if not already in list
    if (!_partyList.contains(party)) {
      await DatabaseHelper.instance.insertParty(party);
    }

    double totalCost = 0.0;
    int totalPackets = 0;
    for (final itm in _items) {
      totalCost += (itm.quantity * itm.costPrice);
      totalPackets += itm.quantity.toInt();
      if (itm.barcode.trim().isEmpty) {
        itm.barcode = BarcodeService.generateBarcode();
      }
      if (itm.sellingPrice <= 0) {
        itm.sellingPrice = (itm.costPrice * 1.15).roundToDouble();
      }
    }

    final billNum = _billNumberController.text.trim().isNotEmpty
        ? _billNumberController.text.trim()
        : (_editingBillId != null ? 'BILL-$_editingBillId' : 'BILL-${DateTime.now().millisecondsSinceEpoch}');

    final bill = PurchaseBill(
      id: _editingBillId,
      partyName: party,
      billNumber: billNum,
      billDate: _billDate.toIso8601String().substring(0, 10),
      totalAmount: totalCost,
      totalItems: _items.length,
      items: _items,
    );

    final isUpdate = _editingBillId != null;

    if (isUpdate) {
      await DatabaseHelper.instance.updatePurchaseBill(bill);
    } else {
      await DatabaseHelper.instance.insertPurchaseBill(bill);
    }

    final savedItemCount = _items.length;
    final updatedSavedBills = await DatabaseHelper.instance.getAllPurchaseBills();

    setState(() {
      _editingBillId = null;
      _items.clear();
      _billNumberController.clear();
      _billDate = DateTime.now();
      _allSavedBills = updatedSavedBills;
    });

    if (!mounted) return;

    // Show Clean Floating Notification (No confusing popup dialog)
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Row(
          children: [
            const Icon(Icons.check_circle, color: Colors.white, size: 22),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    isUpdate ? '✓ Purchase Bill #$billNum Updated Successfully!' : '✓ Purchase Bill Saved Successfully!',
                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                  ),
                  Text(
                    isUpdate
                        ? '$savedItemCount products updated & stock synced in inventory for "$party"'
                        : '$savedItemCount products ($totalPackets units) moved to inventory for "$party"',
                    style: const TextStyle(fontSize: 11, color: Colors.white70),
                  ),
                ],
              ),
            ),
          ],
        ),
        backgroundColor: isUpdate ? Colors.teal.shade800 : Colors.green.shade800,
        behavior: SnackBarBehavior.floating,
        duration: const Duration(seconds: 4),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    );

    // Auto sync to cloud in background so Employee app stays updated
    FirebaseSyncService.uploadAllProductsToFirebase();
  }

  Future<void> _openBackupScreen() async {
    await Navigator.push(context, MaterialPageRoute(builder: (_) => const BackupScreen()));
  }

  // -------------------------------------------------------------
  // BUILD SCREEN UI
  // -------------------------------------------------------------
  @override
  Widget build(BuildContext context) {
    double totalBillCost = 0.0;
    double totalSellValue = 0.0;
    int totalUnits = 0;
    for (final itm in _items) {
      totalBillCost += (itm.quantity * itm.costPrice);
      totalSellValue += (itm.quantity * itm.sellingPrice);
      totalUnits += itm.quantity.toInt();
    }
    final totalProfit = totalSellValue - totalBillCost;

    return Scaffold(
      appBar: AppBar(
        title: Text(
          _editingBillId != null ? 'Edit Purchase Bill (#${_billNumberController.text})' : 'Party-wise Purchase Entry',
          style: const TextStyle(fontWeight: FontWeight.bold),
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.cloud_upload_outlined, color: Colors.amberAccent),
            tooltip: 'Google Drive Backup & Restore',
            onPressed: _openBackupScreen,
          ),
          IconButton(
            icon: const Icon(Icons.history),
            tooltip: 'Saved Bills & Edit',
            onPressed: _openSavedBillsModal,
          ),
          if (_editingBillId != null)
            IconButton(
              icon: const Icon(Icons.close),
              tooltip: 'Cancel Edit',
              onPressed: _resetToNewBill,
            ),
          IconButton(
            icon: const Icon(Icons.inventory_2_outlined),
            tooltip: 'View Inventory',
            onPressed: () {
              Navigator.push(context, MaterialPageRoute(builder: (_) => const InventoryScreen()));
            },
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Expanded(
                  child: ListView(
                    padding: const EdgeInsets.all(12),
                    children: [
                      // If Editing, show Prominent Edit Mode Banner, else Guide Banner + Saved Bills shortcut
                      if (_editingBillId != null) ...[
                        _buildEditingModeBanner(),
                        const SizedBox(height: 12),
                      ] else ...[
                        _buildHeaderGuideBanner(),
                        const SizedBox(height: 10),
                        _buildSavedBillsQuickShortcut(),
                        const SizedBox(height: 12),
                      ],

                      // 1. PARTY SELECTION & PERMANENT SAVE SECTION
                      _buildPartySelectionCard(),
                      const SizedBox(height: 12),

                      // 2. PRODUCTS HEADER & ADD BUTTON
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            'Bill Products (${_items.length} Items):',
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.black87),
                          ),
                          ElevatedButton.icon(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Colors.teal.shade700,
                              foregroundColor: Colors.white,
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                            ),
                            icon: const Icon(Icons.add, size: 18),
                            label: const Text('Add Product', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                            onPressed: () => _openAddOrEditProductModal(),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),

                      // 3. PRODUCTS LIST
                      if (_items.isEmpty)
                        _buildEmptyStateCard()
                      else
                        ...List.generate(_items.length, (index) => _buildProductCard(index)),

                      if (_items.isNotEmpty) ...[
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: () => _openAddOrEditProductModal(),
                          icon: const Icon(Icons.add_circle_outline),
                          label: const Text('+ Add Another Product from Bill', style: TextStyle(fontWeight: FontWeight.bold)),
                          style: OutlinedButton.styleFrom(
                            padding: const EdgeInsets.symmetric(vertical: 12),
                            side: BorderSide(color: Colors.teal.shade600),
                            foregroundColor: Colors.teal.shade800,
                          ),
                        ),
                      ],
                      const SizedBox(height: 24),
                    ],
                  ),
                ),

                // Sticky Bottom Bar
                if (_items.isNotEmpty)
                  _buildBottomActionBar(totalBillCost, totalSellValue, totalProfit, totalUnits),
              ],
            ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: EDITING MODE BANNER (WHEN UPDATING A PREVIOUS BILL)
  // -------------------------------------------------------------
  Widget _buildEditingModeBanner() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.amber.shade50,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.amber.shade600, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(color: Colors.amber.shade200, borderRadius: BorderRadius.circular(8)),
                child: const Icon(Icons.edit_note, color: Colors.brown, size: 22),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '✏️ EDITING BILL: #${_billNumberController.text}',
                      style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 14, color: Colors.brown),
                    ),
                    Text(
                      'Party: $_selectedParty • ${_items.length} items loaded',
                      style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                    ),
                  ],
                ),
              ),
              TextButton.icon(
                onPressed: _resetToNewBill,
                icon: const Icon(Icons.close, size: 16, color: Colors.red),
                label: const Text('Cancel Edit', style: TextStyle(color: Colors.red, fontWeight: FontWeight.bold, fontSize: 11)),
              ),
            ],
          ),
          const SizedBox(height: 6),
          const Text(
            'You can add remaining items to this bill, modify prices/MRP, or delete items. Clicking "Update Bill" will sync your inventory stock automatically.',
            style: TextStyle(fontSize: 11, color: Colors.black87),
          ),
        ],
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: QUICK SHORTCUT TO SAVED BILLS
  // -------------------------------------------------------------
  Widget _buildSavedBillsQuickShortcut() {
    if (_allSavedBills.isEmpty) return const SizedBox.shrink();

    return InkWell(
      onTap: _openSavedBillsModal,
      borderRadius: BorderRadius.circular(10),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: Colors.teal.shade50,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: Colors.teal.shade300),
        ),
        child: Row(
          children: [
            Icon(Icons.edit_note, color: Colors.teal.shade800, size: 20),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                '📋 Saved Wholesale Bills (${_allSavedBills.length}) • Tap to Edit Past Bills',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Colors.teal.shade900),
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
              decoration: BoxDecoration(
                color: Colors.teal.shade700,
                borderRadius: BorderRadius.circular(6),
              ),
              child: const Text(
                'Edit Bills ➔',
                style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // -------------------------------------------------------------
  // HEADER GUIDE BANNER
  // -------------------------------------------------------------
  Widget _buildHeaderGuideBanner() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: [Colors.teal.shade800, Colors.teal.shade600],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(12),
      ),
      child: const Row(
        children: [
          CircleAvatar(
            backgroundColor: Colors.white24,
            radius: 18,
            child: Icon(Icons.receipt_long, color: Colors.white, size: 20),
          ),
          SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Manual Wholesale Bill Inward',
                  style: TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13),
                ),
                SizedBox(height: 2),
                Text(
                  '1. Select Party ➔ 2. Enter items & prices ➔ 3. Scan 1 packet barcode',
                  style: TextStyle(color: Colors.white70, fontSize: 11),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: 1. PARTY SELECTION & PERMANENT SAVE CARD
  // -------------------------------------------------------------
  Widget _buildPartySelectionCard() {
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.business_outlined, color: Colors.teal.shade800, size: 20),
                const SizedBox(width: 8),
                const Text(
                  '1. Wholesaler / Distributor Party',
                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                ),
              ],
            ),
            const SizedBox(height: 10),

            // Dropdown to pick existing party
            if (_partyList.isNotEmpty) ...[
              DropdownButtonFormField<String>(
                value: _partyList.contains(_selectedParty) ? _selectedParty : null,
                decoration: InputDecoration(
                  labelText: 'Select Party from List',
                  border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                  isDense: true,
                  prefixIcon: const Icon(Icons.store, size: 20),
                ),
                isExpanded: true,
                items: _partyList.map((p) {
                  return DropdownMenuItem<String>(
                    value: p,
                    child: Text(p, overflow: TextOverflow.ellipsis),
                  );
                }).toList(),
                onChanged: (val) {
                  if (val != null) {
                    setState(() {
                      _selectedParty = val;
                      _partyController.text = val;
                    });
                  }
                },
              ),
              const SizedBox(height: 10),
            ],

            // Add New Party Field + Green [ + Save Party ] Button
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _newPartyController,
                    decoration: InputDecoration(
                      labelText: 'Or Type New Party Name',
                      hintText: 'e.g. Balaji FMCG Traders',
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                      isDense: true,
                      prefixIcon: const Icon(Icons.add_business, size: 20),
                      contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.green.shade700,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                  icon: const Icon(Icons.person_add, size: 18),
                  label: const Text('Save Party', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                  onPressed: () {
                    _saveNewParty(_newPartyController.text);
                  },
                ),
              ],
            ),
            const SizedBox(height: 10),

            // Bill / Challan No. & Date
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _billNumberController,
                    decoration: InputDecoration(
                      labelText: 'Bill / Challan No.',
                      hintText: 'e.g. INV-1042',
                      prefixIcon: const Icon(Icons.tag, size: 18),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                      isDense: true,
                      contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: InkWell(
                    onTap: () async {
                      final picked = await showDatePicker(
                        context: context,
                        initialDate: _billDate,
                        firstDate: DateTime(2025),
                        lastDate: DateTime(2030),
                      );
                      if (picked != null) setState(() => _billDate = picked);
                    },
                    child: InputDecorator(
                      decoration: InputDecoration(
                        labelText: 'Bill Date',
                        prefixIcon: const Icon(Icons.calendar_today, size: 18),
                        border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
                        isDense: true,
                        contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                      ),
                      child: Text(
                        '${_billDate.day}/${_billDate.month}/${_billDate.year}',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: EMPTY STATE (WHEN NO ITEMS LOADED)
  // -------------------------------------------------------------
  Widget _buildEmptyStateCard() {
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 36, horizontal: 20),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.grey.shade300),
      ),
      child: Column(
        children: [
          Icon(Icons.add_shopping_cart, size: 52, color: Colors.teal.shade300),
          const SizedBox(height: 12),
          const Text(
            'No Products Added in this Bill',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Colors.black87),
          ),
          const SizedBox(height: 6),
          const Text(
            'Click below to add your wholesale items. Enter name, quantity, purchase cost, MRP, and scan the company barcode.',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 12, color: Colors.grey),
          ),
          const SizedBox(height: 16),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: Colors.teal.shade700,
              foregroundColor: Colors.white,
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
            ),
            onPressed: () => _openAddOrEditProductModal(),
            icon: const Icon(Icons.add, size: 20),
            label: const Text('+ Add Product from Bill', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
          ),
        ],
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: PRODUCT CARD ON BILL LIST
  // -------------------------------------------------------------
  Widget _buildProductCard(int index) {
    final itm = _items[index];
    final profitPerUnit = itm.sellingPrice - itm.costPrice;
    final marginPercent = itm.costPrice > 0 ? ((profitPerUnit / itm.costPrice) * 100).toStringAsFixed(1) : '0';

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: Colors.teal.shade100),
      ),
      elevation: 1,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Row 1: Barcode Badge at Top + Number & Edit/Delete Actions
            Row(
              children: [
                CircleAvatar(
                  radius: 12,
                  backgroundColor: Colors.teal.shade100,
                  child: Text('${index + 1}', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal.shade900)),
                ),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: Colors.grey.shade100,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: Colors.grey.shade300),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.qr_code_2, size: 15, color: Colors.black87),
                      const SizedBox(width: 4),
                      Text(
                        itm.barcode,
                        style: const TextStyle(fontFamily: 'monospace', fontSize: 12, fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                ),
                const Spacer(),
                IconButton(
                  icon: const Icon(Icons.edit, size: 18, color: Colors.teal),
                  tooltip: 'Edit Item',
                  onPressed: () {
                    _openAddOrEditProductModal(existingItem: itm, editIndex: index);
                  },
                ),
                IconButton(
                  icon: const Icon(Icons.delete_outline, size: 20, color: Colors.red),
                  tooltip: 'Remove Item',
                  onPressed: () {
                    setState(() {
                      _items.removeAt(index);
                    });
                  },
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              itm.productName,
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
            ),
            const Divider(height: 12),

            // Row 2: Quantities & Rates
            Row(
              children: [
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(color: Colors.grey.shade50, borderRadius: BorderRadius.circular(8)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Quantity', style: TextStyle(fontSize: 10, color: Colors.grey)),
                        Text('${itm.quantity.toInt()} ${itm.unit}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(color: Colors.blue.shade50, borderRadius: BorderRadius.circular(8)),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('Wholesale Cost', style: TextStyle(fontSize: 10, color: Colors.blueGrey)),
                        Text('₹${itm.costPrice.toStringAsFixed(2)}', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.blue.shade900)),
                      ],
                    ),
                  ),
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: Colors.teal.shade50,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: Colors.teal.shade300),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text('MRP', style: TextStyle(fontSize: 10, color: Colors.teal)),
                        Text('₹${itm.sellingPrice.toStringAsFixed(2)}', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal.shade900)),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),

            // Row 3: Barcode Badge & Rescan
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.grey.shade100,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                children: [
                  const Icon(Icons.qr_code_2, size: 18, color: Colors.black87),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      'Barcode: ${itm.barcode}',
                      style: const TextStyle(fontFamily: 'monospace', fontSize: 12, fontWeight: FontWeight.bold),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  InkWell(
                    onTap: () {
                      _openBarcodeScannerModal((code) {
                        setState(() {
                          itm.barcode = code;
                        });
                      });
                    },
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(
                        color: Colors.blue.shade700,
                        borderRadius: BorderRadius.circular(6),
                      ),
                      child: const Row(
                        children: [
                          Icon(Icons.camera_alt, color: Colors.white, size: 12),
                          SizedBox(width: 4),
                          Text('Re-Scan', style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold)),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 6),

            // Profit Row
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Profit: ₹${profitPerUnit.toStringAsFixed(2)} / ${itm.unit} ($marginPercent%)',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                    color: profitPerUnit >= 0 ? Colors.green.shade800 : Colors.red.shade800,
                  ),
                ),
                Text(
                  'Total Cost: ₹${(itm.costPrice * itm.quantity).toStringAsFixed(2)}',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.black87),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  // -------------------------------------------------------------
  // WIDGET: STICKY BOTTOM ACTION BAR (SAVE TO INVENTORY)
  // -------------------------------------------------------------
  Widget _buildBottomActionBar(double totalBillCost, double totalSellValue, double totalProfit, int totalUnits) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        boxShadow: [
          BoxShadow(color: Colors.black.withOpacity(0.08), blurRadius: 8, offset: const Offset(0, -3)),
        ],
      ),
      child: SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Wholesale: ₹${totalBillCost.toStringAsFixed(2)}',
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.black87),
                    ),
                    Text(
                      '${_items.length} Products • $totalUnits Units',
                      style: const TextStyle(fontSize: 11, color: Colors.grey),
                    ),
                  ],
                ),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      'Est. Sales: ₹${totalSellValue.toStringAsFixed(2)}',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal.shade800),
                    ),
                    Text(
                      'Profit: ₹${totalProfit.toStringAsFixed(2)}',
                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.green.shade800),
                    ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 10),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton.icon(
                style: ElevatedButton.styleFrom(
                  backgroundColor: Colors.teal.shade800,
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
                icon: Icon(_editingBillId != null ? Icons.sync : Icons.check_circle, size: 20),
                label: Text(
                  _editingBillId != null ? 'Update Bill & Sync Inventory Stock' : 'Save to Inventory & Move to Stock',
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.bold),
                ),
                onPressed: _saveAndMoveToInventory,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
