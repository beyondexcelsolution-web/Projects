import 'package:flutter/material.dart';
import 'package:barcode_widget/barcode_widget.dart';
import 'package:mobile_scanner/mobile_scanner.dart' hide Barcode;
import '../models/product.dart';
import '../database/db_helper.dart';
import '../services/barcode_service.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/hold_to_scan_button.dart';
import 'barcode_label_screen.dart';

class AddEditProductScreen extends StatefulWidget {
  final Product? product;

  const AddEditProductScreen({super.key, this.product});

  @override
  State<AddEditProductScreen> createState() => _AddEditProductScreenState();
}

class _AddEditProductScreenState extends State<AddEditProductScreen> {
  final _formKey = GlobalKey<FormState>();

  late TextEditingController _nameController;
  late TextEditingController _barcodeController;
  late TextEditingController _costPriceController;
  late TextEditingController _sellingPriceController;
  late TextEditingController _sksPriceController;
  late TextEditingController _stockController;
  late TextEditingController _minStockController;

  String _selectedUnit = 'Packet';
  String _selectedCategory = 'Grocery & Staples';
  String _billingRateType = 'SKS'; // 'SKS' or 'MRP'

  final List<String> _units = ['Packet', 'Kg', 'Gm', 'Pcs', 'Liter', 'Bag / Sack'];
  final List<String> _categories = [
    'Grocery & Staples',
    'Flour, Rice & Pulses',
    'Oil & Spices',
    'Biscuits & Snacks',
    'Dairy & Bakery',
    'Personal Care & Soaps',
    'Beverages & Cold Drinks',
    'General',
  ];

  @override
  void initState() {
    super.initState();
    final p = widget.product;
    _nameController = TextEditingController(text: p?.name ?? '');
    _barcodeController = TextEditingController(text: p?.barcode ?? BarcodeService.generateBarcode());
    _costPriceController = TextEditingController(text: p != null ? p.costPrice.toStringAsFixed(2) : '');
    _sellingPriceController = TextEditingController(text: p != null ? p.sellingPrice.toStringAsFixed(2) : '');
    _sksPriceController = TextEditingController(text: p != null ? p.sksPrice.toStringAsFixed(2) : '');
    _stockController = TextEditingController(text: p != null ? p.stockQuantity.toStringAsFixed(0) : '0');
    _minStockController = TextEditingController(text: p != null ? p.minStockAlert.toStringAsFixed(0) : '5');
    if (p != null) {
      _selectedUnit = p.unit;
      _selectedCategory = p.category;
      _billingRateType = p.billingRateType;
    }
  }

  @override
  void dispose() {
    _nameController.dispose();
    _barcodeController.dispose();
    _costPriceController.dispose();
    _sellingPriceController.dispose();
    _sksPriceController.dispose();
    _stockController.dispose();
    _minStockController.dispose();
    super.dispose();
  }

  String? _autoFillMessage;
  Product? _existingProduct;

  void _generateNewBarcode() {
    setState(() {
      _barcodeController.text = BarcodeService.generateBarcode();
      _autoFillMessage = null;
      _existingProduct = null;
    });
  }

  Future<void> _lookupBarcodeAndAutofill(String barcode) async {
    final clean = barcode.trim().replaceAll(' ', '');
    final existing = await DatabaseHelper.instance.getProductByBarcode(clean);
    if (!mounted) return;
    if (existing != null) {
      setState(() {
        _existingProduct = existing;
        _nameController.text = existing.name;
        _costPriceController.text = existing.costPrice.toStringAsFixed(2);
        _sellingPriceController.text = existing.sellingPrice.toStringAsFixed(2);
        _sksPriceController.text = existing.sksPrice.toStringAsFixed(2);
        _billingRateType = existing.billingRateType;
        _selectedCategory = existing.category;
        _selectedUnit = existing.unit;
        _autoFillMessage = '✨ Found existing product: ${existing.name}';
      });
    } else {
      setState(() {
        _existingProduct = null;
        _autoFillMessage = '📷 Barcode captured ($clean). Please enter product name, MRP & SP\'S Rate.';
      });
    }
  }

  void _openBarcodeScannerModal() {
    final scannerCtrl = MobileScannerController(detectionSpeed: DetectionSpeed.normal);
    bool isScanHeld = false;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(16))),
      builder: (ctx) => StatefulBuilder(
        builder: (modalCtx, setScannerState) => SizedBox(
          height: 390,
          child: Column(
            children: [
              AppBar(
                title: const Text('Scan Packet Barcode', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                automaticallyImplyLeading: false,
                actions: [
                  IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.pop(ctx)),
                ],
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
                          onDetect: (capture) {
                            if (!isScanHeld) return;
                            final barcodes = capture.barcodes;
                            for (final b in barcodes) {
                              if (b.rawValue != null && b.rawValue!.isNotEmpty) {
                                final code = b.rawValue!.trim();
                                Navigator.pop(ctx);
                                _barcodeController.text = code;
                                _lookupBarcodeAndAutofill(code);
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
                                color: isScanHeld ? Colors.greenAccent : Colors.redAccent,
                                width: 2.5,
                              ),
                              borderRadius: BorderRadius.circular(8),
                            ),
                          ),
                        ),
                        Positioned(
                          bottom: 8,
                          left: 16,
                          right: 16,
                          child: Center(
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                              decoration: BoxDecoration(
                                color: Colors.black.withOpacity(0.6),
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Text(
                                isScanHeld
                                    ? 'Scanning red box...'
                                    : 'Red box me barcode set karke neeche button dabaye rakhein',
                                style: const TextStyle(color: Colors.white, fontSize: 11),
                                textAlign: TextAlign.center,
                              ),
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
                child: SafeArea(
                  top: false,
                  child: Align(
                    alignment: Alignment.centerRight,
                    child: HoldToScanButton(
                      isPressed: isScanHeld,
                      onPressedChanged: (pressed) => setScannerState(() => isScanHeld = pressed),
                      idleLabel: 'Hold to Scan',
                      activeLabel: 'Scanning...',
                    ),
                  ),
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

  double get _costPrice => double.tryParse(_costPriceController.text) ?? 0.0;
  double get _sellingPrice => double.tryParse(_sellingPriceController.text) ?? 0.0;
  double get _sksPrice => double.tryParse(_sksPriceController.text) ?? (_sellingPrice > 0 ? _sellingPrice : 0.0);
  double get _effectiveSell => (_billingRateType == 'MRP') ? _sellingPrice : (_sksPrice > 0 ? _sksPrice : _sellingPrice);
  double get _profitPerUnit => _effectiveSell - _costPrice;
  double get _profitPercent => _costPrice > 0 ? (_profitPerUnit / _costPrice) * 100 : 0.0;

  Future<void> _saveProduct({bool printStickerAfterSave = false}) async {
    if (!_formKey.currentState!.validate()) return;

    final targetId = widget.product?.id ?? _existingProduct?.id;
    final stock = widget.product != null
        ? (double.tryParse(_stockController.text) ?? widget.product!.stockQuantity)
        : (_existingProduct != null ? _existingProduct!.stockQuantity : 0.0);

    final product = Product(
      id: targetId,
      name: _nameController.text.trim(),
      barcode: _barcodeController.text.trim(),
      costPrice: _costPrice,
      sellingPrice: _sellingPrice,
      sksPrice: _sksPrice,
      billingRateType: _billingRateType,
      stockQuantity: stock,
      unit: _selectedUnit,
      category: _selectedCategory,
      minStockAlert: double.tryParse(_minStockController.text) ?? 5.0,
    );

    Product savedProduct = product;
    if (targetId == null) {
      final id = await DatabaseHelper.instance.insertProduct(product);
      savedProduct = product.copyWith(id: id);
    } else {
      await DatabaseHelper.instance.updateProduct(product);
    }

    // Real-time Cloud Sync to Firebase so Staff phone sees updated SKS/MRP rates immediately!
    await FirebaseSyncService.syncSingleProduct(savedProduct);
    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(targetId == null ? 'Product added to inventory successfully!' : 'Product updated successfully!'),
        backgroundColor: Colors.green,
      ),
    );

    if (printStickerAfterSave) {
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => BarcodeLabelScreen(product: savedProduct)),
      );
    } else {
      Navigator.pop(context, true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isEditing = widget.product != null;

    return Scaffold(
      appBar: AppBar(
        title: Text(isEditing ? 'Edit Product Master' : 'Add Product (Master Catalog)'),
        actions: [
          IconButton(
            icon: const Icon(Icons.check),
            tooltip: 'Save',
            onPressed: () => _saveProduct(),
          ),
        ],
      ),
      body: Form(
        key: _formKey,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            // Quick FMCG Packaged Goods Barcode Auto-Fill Banner
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.teal.shade50,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.teal.shade200),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Scan Any Company Packaging Barcode (Any Brand / Product):',
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Colors.teal),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.tonalIcon(
                          icon: const Icon(Icons.qr_code_scanner, size: 16),
                          label: const Text('Scan Packet Barcode (Camera)', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                          style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 10)),
                          onPressed: _openBarcodeScannerModal,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),

            // Auto-fill success notification (if detected)
            if (_autoFillMessage != null) ...[
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: Colors.green.shade50,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.green.shade300),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.check_circle, color: Colors.green, size: 18),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        _autoFillMessage!,
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.green.shade900),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
            ],

            // Product Name
            TextFormField(
              controller: _nameController,
              decoration: const InputDecoration(
                labelText: 'Product Name (e.g. Atta 10 Kg, Basmati Rice, Mustard Oil)',
                prefixIcon: Icon(Icons.shopping_bag_outlined),
                border: OutlineInputBorder(),
              ),
              validator: (v) => (v == null || v.trim().isEmpty) ? 'Please enter product name' : null,
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: 16),

            // Barcode Field with Scan, Auto Barcode, & Print Label Buttons
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                TextFormField(
                  controller: _barcodeController,
                  decoration: InputDecoration(
                    labelText: 'Barcode (Company EAN or Custom)',
                    prefixIcon: const Icon(Icons.qr_code, color: Colors.teal),
                    border: const OutlineInputBorder(),
                    suffixIcon: _barcodeController.text.trim().isNotEmpty
                        ? const Icon(Icons.check_circle, color: Colors.green)
                        : null,
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? 'Barcode is required' : null,
                  onChanged: (v) {
                    _lookupBarcodeAndAutofill(v);
                    setState(() {});
                  },
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: Colors.teal.shade800,
                        foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                      ),
                      icon: const Icon(Icons.camera_alt, size: 16),
                      label: const Text('Scan 📷', style: TextStyle(fontWeight: FontWeight.bold)),
                      onPressed: _openBarcodeScannerModal,
                    ),
                    ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: Colors.amber.shade800,
                        foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                      ),
                      icon: const Icon(Icons.bolt, size: 16),
                      label: const Text('⚡ Auto Barcode', style: TextStyle(fontWeight: FontWeight.bold)),
                      onPressed: _generateNewBarcode,
                    ),
                    if (_barcodeController.text.trim().isNotEmpty)
                      ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.indigo.shade700,
                          foregroundColor: Colors.white,
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                        ),
                        icon: const Icon(Icons.print, size: 16),
                        label: const Text('🖨️ Print Label', style: TextStyle(fontWeight: FontWeight.bold)),
                        onPressed: () {
                          final p = Product(
                            id: widget.product?.id,
                            name: _nameController.text.trim().isEmpty ? 'Product' : _nameController.text.trim(),
                            barcode: _barcodeController.text.trim(),
                            costPrice: _costPrice,
                            sellingPrice: _sellingPrice,
                            sksPrice: _sksPrice,
                            billingRateType: _billingRateType,
                            stockQuantity: double.tryParse(_stockController.text) ?? 1.0,
                            unit: _selectedUnit,
                            category: _selectedCategory,
                          );
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => BarcodeLabelScreen(product: p)),
                          );
                        },
                      ),
                  ],
                ),
              ],
            ),
            const SizedBox(height: 12),

            // Live Barcode Preview Card
            if (_barcodeController.text.isNotEmpty)
              Card(
                color: Colors.grey.shade100,
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      const Text(
                        'Packet Sticker Preview (Code-128)',
                        style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.grey),
                      ),
                      const SizedBox(height: 8),
                      BarcodeWidget(
                        barcode: Barcode.code128(),
                        data: _barcodeController.text,
                        width: 200,
                        height: 55,
                        drawText: true,
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold),
                      ),
                    ],
                  ),
                ),
              ),
            const SizedBox(height: 16),

            // Price Section: Wholesale Cost, MRP, and SKS Rate
            Row(
              children: [
                Expanded(
                  child: TextFormField(
                    controller: _costPriceController,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(
                      labelText: 'Cost Price (₹) *',
                      hintText: '0.00',
                      prefixText: '₹ ',
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return 'Enter cost price';
                      if (double.tryParse(v) == null) return 'Enter valid number';
                      return null;
                    },
                    onChanged: (_) => setState(() {}),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextFormField(
                    controller: _sellingPriceController,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(
                      labelText: 'Printed MRP (₹) *',
                      hintText: '0.00',
                      prefixText: '₹ ',
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) {
                      if (v == null || v.trim().isEmpty) return 'Enter MRP';
                      if (double.tryParse(v) == null) return 'Enter valid number';
                      return null;
                    },
                    onChanged: (val) {
                      // If SKS Rate is empty, auto-fill it with MRP as default
                      if (_sksPriceController.text.trim().isEmpty) {
                        _sksPriceController.text = val;
                      }
                      setState(() {});
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),

            // SP'S Rate (Store Selling Price for Customer)
            TextFormField(
              controller: _sksPriceController,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: InputDecoration(
                labelText: 'SP\'S Rate (Store Selling Rate) *',
                hintText: 'Discounted rate offered to customer (e.g. 45.00)',
                prefixText: '₹ ',
                prefixIcon: const Icon(Icons.sell_outlined, color: Colors.teal),
                helperText: 'Billing rate used at counter for customers (defaults to MRP if empty)',
                border: const OutlineInputBorder(),
                filled: true,
                fillColor: Colors.teal.shade50.withOpacity(0.35),
              ),
              onChanged: (_) => setState(() {}),
            ),
            const SizedBox(height: 12),

            // Billing Rate Mode: SKS Rate vs MRP (2 Checkboxes)
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.teal.shade300, width: 1.2),
                boxShadow: [
                  BoxShadow(color: Colors.teal.withOpacity(0.05), blurRadius: 4, offset: const Offset(0, 2)),
                ],
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.check_box_outlined, size: 18, color: Colors.teal),
                      SizedBox(width: 8),
                      Text(
                        'Counter Billing Rate Selection:',
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  const Text(
                    'Tick which rate should be applied when scanning this item at counter:',
                    style: TextStyle(fontSize: 11, color: Colors.black54),
                  ),
                  const SizedBox(height: 10),
                  // Checkbox 1: SKS Rate
                  InkWell(
                    onTap: () {
                      setState(() => _billingRateType = 'SKS');
                    },
                    borderRadius: BorderRadius.circular(8),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      margin: const EdgeInsets.only(bottom: 8),
                      decoration: BoxDecoration(
                        color: _billingRateType == 'SKS' ? Colors.teal.shade50 : Colors.grey.shade50,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(
                          color: _billingRateType == 'SKS' ? Colors.teal.shade700 : Colors.grey.shade300,
                          width: _billingRateType == 'SKS' ? 1.5 : 1.0,
                        ),
                      ),
                      child: Row(
                        children: [
                          Checkbox(
                            value: _billingRateType == 'SKS',
                            activeColor: Colors.teal.shade800,
                            onChanged: (val) {
                              setState(() => _billingRateType = 'SKS');
                            },
                          ),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  'Sell at SP\'S Rate (Store Discounted Price)',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                ),
                                Text(
                                  'Counter billing will sell at: ₹${_sksPrice > 0 ? _sksPrice.toStringAsFixed(2) : _sellingPrice.toStringAsFixed(2)}',
                                  style: TextStyle(fontSize: 11, color: Colors.teal.shade900, fontWeight: FontWeight.w600),
                                ),
                                if (_sksPrice > 0 && _sellingPrice > 0 && _sksPrice >= _sellingPrice)
                                  Text(
                                    '💡 Tip: Enter a lower price in SP\'S Rate box if offering discount to customer.',
                                    style: TextStyle(fontSize: 10, color: Colors.amber.shade900, fontStyle: FontStyle.italic),
                                  ),
                              ],
                            ),
                          ),
                          if (_billingRateType == 'SKS')
                            const Icon(Icons.check_circle, color: Colors.teal, size: 20),
                        ],
                      ),
                    ),
                  ),
                  // Checkbox 2: MRP
                  InkWell(
                    onTap: () {
                      setState(() => _billingRateType = 'MRP');
                    },
                    borderRadius: BorderRadius.circular(8),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      decoration: BoxDecoration(
                        color: _billingRateType == 'MRP' ? Colors.amber.shade50 : Colors.grey.shade50,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(
                          color: _billingRateType == 'MRP' ? Colors.amber.shade800 : Colors.grey.shade300,
                          width: _billingRateType == 'MRP' ? 1.5 : 1.0,
                        ),
                      ),
                      child: Row(
                        children: [
                          Checkbox(
                            value: _billingRateType == 'MRP',
                            activeColor: Colors.amber.shade900,
                            onChanged: (val) {
                              setState(() => _billingRateType = 'MRP');
                            },
                          ),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                const Text(
                                  'Sell at Printed MRP (Full Rate)',
                                  style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                ),
                                Text(
                                  'Counter billing will sell at: ₹${_sellingPrice.toStringAsFixed(2)}',
                                  style: TextStyle(fontSize: 11, color: Colors.brown.shade800, fontWeight: FontWeight.w600),
                                ),
                              ],
                            ),
                          ),
                          if (_billingRateType == 'MRP')
                            Icon(Icons.check_circle, color: Colors.amber.shade900, size: 20),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),

            // Live Profit Calculator Card
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: _profitPerUnit >= 0 ? Colors.green.shade50 : Colors.red.shade50,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(
                  color: _profitPerUnit >= 0 ? Colors.green.shade300 : Colors.red.shade300,
                ),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Gross Profit (based on ${_billingRateType == "MRP" ? "MRP" : "SP'S Rate"}):', style: const TextStyle(fontSize: 12)),
                      Text(
                        '₹${_profitPerUnit.toStringAsFixed(2)} / $_selectedUnit',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                          color: _profitPerUnit >= 0 ? Colors.green.shade800 : Colors.red.shade800,
                        ),
                      ),
                    ],
                  ),
                  Chip(
                    label: Text(
                      '${_profitPercent.toStringAsFixed(1)}% Margin',
                      style: TextStyle(
                        fontWeight: FontWeight.bold,
                        color: _profitPerUnit >= 0 ? Colors.green.shade900 : Colors.red.shade900,
                      ),
                    ),
                    backgroundColor: _profitPerUnit >= 0 ? Colors.green.shade100 : Colors.red.shade100,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            // Unit of Measure & Stock (Stock only visible when editing existing product)
            if (isEditing) ...[
              Row(
                children: [
                  Expanded(
                    child: TextFormField(
                      controller: _stockController,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: const InputDecoration(
                        labelText: 'Current Stock Quantity',
                        hintText: 'Qty',
                        border: OutlineInputBorder(),
                      ),
                      validator: (v) => (v == null || v.trim().isEmpty) ? 'Enter quantity' : null,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      value: _selectedUnit,
                      decoration: const InputDecoration(
                        labelText: 'Unit of Measure',
                        border: OutlineInputBorder(),
                      ),
                      items: _units.map((u) => DropdownMenuItem(value: u, child: Text(u))).toList(),
                      onChanged: (val) {
                        if (val != null) setState(() => _selectedUnit = val);
                      },
                    ),
                  ),
                ],
              ),
            ] else ...[
              // In Add Product mode: No quantity input as stock is added via Purchase Entry
              Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<String>(
                      value: _selectedUnit,
                      decoration: const InputDecoration(
                        labelText: 'Unit of Measure *',
                        border: OutlineInputBorder(),
                      ),
                      items: _units.map((u) => DropdownMenuItem(value: u, child: Text(u))).toList(),
                      onChanged: (val) {
                        if (val != null) setState(() => _selectedUnit = val);
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                decoration: BoxDecoration(
                  color: Colors.blue.shade50,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.blue.shade200),
                ),
                child: const Row(
                  children: [
                    Icon(Icons.inventory_2_outlined, size: 18, color: Colors.blue),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Stock Quantity will be added in "Purchase Entry" when receiving goods from party.',
                        style: TextStyle(fontSize: 11, color: Colors.blueGrey, fontWeight: FontWeight.w600),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 16),

            // Category & Low Stock Alert
            Row(
              children: [
                Expanded(
                  child: DropdownButtonFormField<String>(
                    value: _selectedCategory,
                    decoration: const InputDecoration(
                      labelText: 'Category',
                      border: OutlineInputBorder(),
                    ),
                    items: _categories.map((c) => DropdownMenuItem(value: c, child: Text(c, maxLines: 1))).toList(),
                    onChanged: (val) {
                      if (val != null) setState(() => _selectedCategory = val);
                    },
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: TextFormField(
                    controller: _minStockController,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Low Stock Alert Threshold',
                      hintText: '5',
                      border: OutlineInputBorder(),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),

            // Action Buttons
            FilledButton.icon(
              icon: const Icon(Icons.print),
              label: const Text('Save & Print Barcode Labels', style: TextStyle(fontSize: 15)),
              style: FilledButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 14),
                backgroundColor: Colors.teal.shade700,
              ),
              onPressed: () => _saveProduct(printStickerAfterSave: true),
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              icon: const Icon(Icons.save),
              label: const Text('Save Only (Print Later)'),
              style: OutlinedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 14),
              ),
              onPressed: () => _saveProduct(printStickerAfterSave: false),
            ),
          ],
        ),
      ),
    );
  }
}
