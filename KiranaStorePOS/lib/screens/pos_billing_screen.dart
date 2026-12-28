import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:qr_flutter/qr_flutter.dart';
import '../models/product.dart';
import '../models/invoice.dart';
import '../models/invoice_item.dart';
import '../models/khata_entry.dart';
import '../database/db_helper.dart';
import '../services/scanner_feedback_service.dart';
import '../services/printer_service.dart';
import '../widgets/bluetooth_printer_picker.dart';
import '../widgets/pc_printer_dialog.dart';
import '../widgets/hold_to_scan_button.dart';
import 'receipt_screen.dart';
import 'app_update_screen.dart';
import 'login_screen.dart';
import 'inventory_screen.dart';
import 'profit_loss_screen.dart';
import 'purchase_bill_scanner_screen.dart';
import '../services/device_pairing_service.dart';
import '../services/p2p_sync_service.dart';
import '../services/firebase_sync_service.dart';

class PosBillingScreen extends StatefulWidget {
  final bool isStaffMode;
  const PosBillingScreen({super.key, this.isStaffMode = false});

  @override
  State<PosBillingScreen> createState() => _PosBillingScreenState();
}

class _PosBillingScreenState extends State<PosBillingScreen> {
  final MobileScannerController _scannerController = MobileScannerController(
    detectionSpeed: DetectionSpeed.normal,
    facing: CameraFacing.back,
  );

  final TextEditingController _barcodeInputController = TextEditingController();
  final FocusNode _barcodeFocusNode = FocusNode();

  // Manual Product Name Search (For Torn Packets / Missing Barcodes)
  final TextEditingController _nameSearchController = TextEditingController();
  final FocusNode _nameSearchFocusNode = FocusNode();
  List<Product> _nameSearchResults = [];
  bool _isSearchingName = false;

  // Active Input Mode: 'barcode' (for rubbed/scratched barcode) or 'name' (for torn packet/missing barcode)
  String _inputMode = 'barcode';

  final List<InvoiceItem> _cartItems = [];
  bool _isCameraActive = true;
  bool _isScanHeld = false; // Trigger button state: only scans while pressed by thumb
  bool _isTorchOn = false;
  DateTime _lastScannedTime = DateTime.fromMillisecondsSinceEpoch(0);
  bool _isScanLocked = false;

  String _storeName = 'Shri Kirana Store';
  String _storePhone = '9876543210';
  String _storeAddress = 'Main Market';
  String _upiId = 'kirana@upi';

  bool _isPaired = false;
  String _staffDisplayName = 'Staff';
  bool _canViewInventory = false;
  bool _canGiveCredit = true;
  bool _canViewReports = false;
  bool _canInwardStock = false;
  Timer? _cloudAutoSyncTimer;

  @override
  void initState() {
    super.initState();
    _loadStoreSettings();
    _loadPermissions();

    // 1. Initial live sync when billing screen opens
    FirebaseSyncService.downloadAllProductsFromFirebase();

    // 2. Real-time background sync every 15 seconds to keep products/stock fresh
    _cloudAutoSyncTimer = Timer.periodic(const Duration(seconds: 15), (_) {
      FirebaseSyncService.downloadAllProductsFromFirebase();
    });
  }

  Future<void> _loadPermissions() async {
    if (widget.isStaffMode) {
      final paired = await DevicePairingService.isDevicePaired();
      if (paired) {
        final info = await DevicePairingService.getPairedStaffInfo();
        if (mounted) {
          setState(() {
            _isPaired = true;
            _staffDisplayName = info['name'] ?? 'Staff';
            _canViewInventory = info['canInventory'] ?? false;
            _canGiveCredit = info['canCredit'] ?? false;
            _canViewReports = info['canReports'] ?? false;
            _canInwardStock = info['canInward'] ?? false;
          });
        }
      } else {
        if (mounted) {
          setState(() {
            _isPaired = false;
            _staffDisplayName = 'Staff';
            _canViewInventory = false;
            _canGiveCredit = false;
            _canViewReports = false;
            _canInwardStock = false;
          });
        }
      }
    } else {
      if (mounted) {
        setState(() {
          _isPaired = false;
          _staffDisplayName = 'Owner';
          _canViewInventory = true;
          _canGiveCredit = true;
          _canViewReports = true;
          _canInwardStock = true;
        });
      }
    }
  }

  Future<void> _handleUnpairDevice() async {
    final passwordCtrl = TextEditingController();
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Unpair Counter Device?'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Only Store Owner can unpair this counter phone. Enter Owner Admin Password to confirm:',
              style: TextStyle(fontSize: 13),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: passwordCtrl,
              obscureText: true,
              decoration: const InputDecoration(
                labelText: 'Owner Password',
                border: OutlineInputBorder(),
                isDense: true,
              ),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () {
              if (passwordCtrl.text.trim() == 'admin123') {
                Navigator.pop(ctx, true);
              } else {
                ScaffoldMessenger.of(ctx).showSnackBar(
                  const SnackBar(content: Text('❌ Incorrect Owner Password! Access denied.'), backgroundColor: Colors.red),
                );
              }
            },
            child: const Text('Confirm Unpair'),
          ),
        ],
      ),
    );

    if (confirm == true) {
      await DevicePairingService.unpairDevice();
      if (!mounted) return;
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (_) => const LoginScreen()),
        (route) => false,
      );
    }
  }

  Future<void> _loadStoreSettings() async {
    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final phone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '9876543210');
    final address = await DatabaseHelper.instance.getSetting('store_address', defaultValue: 'Main Market');
    final upi = await DatabaseHelper.instance.getSetting('upi_id', defaultValue: 'kirana@upi');
    if (mounted) {
      setState(() {
        _storeName = name;
        _storePhone = phone;
        _storeAddress = address;
        _upiId = upi;
      });
    }
  }

  @override
  void dispose() {
    _cloudAutoSyncTimer?.cancel();
    _scannerController.dispose();
    _barcodeInputController.dispose();
    _barcodeFocusNode.dispose();
    _nameSearchController.dispose();
    _nameSearchFocusNode.dispose();
    super.dispose();
  }

  // Handle manual product name search (Scenario 2: Torn packet / Barcode missing)
  void _onNameSearchChanged(String query) async {
    final q = query.trim();
    if (q.isEmpty) {
      setState(() {
        _nameSearchResults = [];
        _isSearchingName = false;
      });
      return;
    }
    setState(() => _isSearchingName = true);
    final results = await DatabaseHelper.instance.searchProducts(q);
    if (mounted) {
      setState(() {
        _nameSearchResults = results.take(6).toList();
        _isSearchingName = false;
      });
    }
  }

  // Handle manual typed barcode (Scenario 1: Barcode ghas gaya / camera cannot read)
  Future<void> _handleManualBarcode(String rawBarcode) async {
    final barcode = rawBarcode.trim();
    if (barcode.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Please enter a barcode number!'),
          backgroundColor: Colors.orange,
          behavior: SnackBarBehavior.floating,
        ),
      );
      return;
    }

    // 2-second silent scan pause/lockout (no notification)
    final now = DateTime.now();
    if (_isScanLocked || now.difference(_lastScannedTime).inMilliseconds < 2000) {
      return;
    }
    _lastScannedTime = now;
    _isScanLocked = true;
    Future.delayed(const Duration(milliseconds: 2000), () {
      _isScanLocked = false;
    });

    HapticFeedback.mediumImpact();

    var product = await DatabaseHelper.instance.getProductByBarcode(barcode);

    // Live Cloud Fallback & Live Refresh:
    // If product is missing locally OR if product does not have an SKS discounted rate yet,
    // fetch the latest live product from Firebase Cloud!
    if (product == null || product.sksPrice <= 0 || product.sksPrice == product.sellingPrice) {
      final cloudProduct = await FirebaseSyncService.fetchSingleProductFromFirebase(barcode);
      if (cloudProduct != null) {
        final newId = await DatabaseHelper.instance.insertProduct(cloudProduct);
        product = cloudProduct.copyWith(id: newId);
      }
    }

    if (product != null) {
      if (product.sellingPrice > 0) {
        _addProductToCart(product);
        _barcodeInputController.clear();
        _barcodeFocusNode.requestFocus();
      } else {
        if (mounted) {
          _promptSetPriceAndAddToCart(product);
        }
      }
    } else {
      // Check partial match in database
      final matches = await DatabaseHelper.instance.searchProducts(barcode);
      if (matches.isNotEmpty && matches.length == 1) {
        _addProductToCart(matches.first);
        _barcodeInputController.clear();
        _barcodeFocusNode.requestFocus();
      } else if (matches.isNotEmpty) {
        // Switch to name search with matches
        setState(() {
          _inputMode = 'name';
          _nameSearchController.text = barcode;
          _nameSearchResults = matches.take(6).toList();
        });
      } else if (mounted) {
        _promptQuickAddNewProduct(barcode);
      }
    }
  }

  // Handle scanned barcode (from Camera or External Barcode Gun Machine)
  Future<void> _handleBarcode(String rawBarcode) async {
    final barcode = rawBarcode.trim();
    if (barcode.isEmpty) return;

    // 2-second silent lockout pause after scanning any item (no notification)
    final now = DateTime.now();
    if (_isScanLocked || now.difference(_lastScannedTime).inMilliseconds < 2000) {
      return; // Silently ignore all duplicate/rapid scans for 2 full seconds
    }
    _lastScannedTime = now;
    _isScanLocked = true;
    Future.delayed(const Duration(milliseconds: 2000), () {
      _isScanLocked = false;
    });

    HapticFeedback.mediumImpact();

    var product = await DatabaseHelper.instance.getProductByBarcode(barcode);

    // Live Cloud Fallback & Live Refresh:
    // If product is missing locally OR if product does not have an SKS discounted rate yet,
    // fetch the latest live product from Firebase Cloud!
    if (product == null || product.sksPrice <= 0 || product.sksPrice == product.sellingPrice) {
      final cloudProduct = await FirebaseSyncService.fetchSingleProductFromFirebase(barcode);
      if (cloudProduct != null) {
        final newId = await DatabaseHelper.instance.insertProduct(cloudProduct);
        product = cloudProduct.copyWith(id: newId);
      }
    }

    if (product != null) {
      if (product.sellingPrice > 0) {
        _addProductToCart(product);
        if (mounted) {
          ScaffoldMessenger.of(context).hideCurrentSnackBar();
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Row(
                children: [
                  const Icon(Icons.check_circle, color: Colors.white, size: 18),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${product.name} • ₹${product.effectiveSellingPrice.toStringAsFixed(0)}',
                      style: const TextStyle(fontWeight: FontWeight.bold),
                    ),
                  ),
                ],
              ),
              backgroundColor: Colors.teal.shade800,
              duration: const Duration(milliseconds: 1400),
            ),
          );
        }
      } else {
        // Price not set yet for this discovered product
        if (mounted) {
          _promptSetPriceAndAddToCart(product);
        }
      }
    } else {
      // Unrecognized barcode - prompt quick add
      if (mounted) {
        _promptQuickAddNewProduct(barcode);
      }
    }
  }

  Future<void> _promptQuickAddNewProduct(String barcode) async {
    final nameController = TextEditingController();
    final priceController = TextEditingController();
    final formKey = GlobalKey<FormState>();

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 20,
          ),
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: Colors.teal.shade50,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: const Icon(Icons.qr_code_scanner, color: Colors.teal),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'New Product Scanned!',
                            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                          ),
                          Text(
                            'Barcode: $barcode',
                            style: TextStyle(fontSize: 12, color: Colors.grey.shade600, fontFamily: 'monospace'),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => Navigator.pop(ctx),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: nameController,
                  autofocus: true,
                  decoration: const InputDecoration(
                    labelText: 'Product Name / Item Name *',
                    hintText: 'e.g. Dove Soap 100g, Detergent, Chips...',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  validator: (v) => (v == null || v.trim().isEmpty) ? 'Please enter product name' : null,
                ),
                const SizedBox(height: 12),
                TextFormField(
                  controller: priceController,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(
                    labelText: 'MRP (₹) *',
                    hintText: 'e.g. 25',
                    prefixText: '₹ ',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  validator: (v) {
                    final p = double.tryParse(v ?? '');
                    if (p == null || p <= 0) return 'Please enter valid price';
                    return null;
                  },
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.teal.shade700,
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                    onPressed: () async {
                      if (!formKey.currentState!.validate()) return;
                      final name = nameController.text.trim();
                      final price = double.parse(priceController.text.trim());
                      final newProduct = Product(
                        name: name,
                        barcode: barcode,
                        costPrice: (price * 0.85).roundToDouble(),
                        sellingPrice: price,
                        stockQuantity: 50.0,
                        unit: 'Packet',
                        category: 'General',
                      );
                      final id = await DatabaseHelper.instance.insertProduct(newProduct);
                      final savedProduct = newProduct.copyWith(id: id);
                      // Live cloud sync so Owner and other counters see it immediately!
                      await FirebaseSyncService.syncSingleProduct(savedProduct);
                      if (!ctx.mounted) return;
                      Navigator.pop(ctx);
                      _addProductToCart(savedProduct);
                      if (mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text('✓ Saved & Added: $name (₹$price)'),
                            backgroundColor: Colors.teal.shade800,
                          ),
                        );
                      }
                    },
                    child: const Text('Add to Bill & Save Product', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  Future<void> _promptSetPriceAndAddToCart(Product product) async {
    final priceController = TextEditingController();
    final formKey = GlobalKey<FormState>();

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 20,
          ),
          child: Form(
            key: formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(8),
                      decoration: BoxDecoration(
                        color: Colors.teal.shade50,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: const Icon(Icons.shopping_bag, color: Colors.teal),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            product.name,
                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                          ),
                          Text(
                            'Barcode: ${product.barcode}',
                            style: TextStyle(fontSize: 11, color: Colors.grey.shade600, fontFamily: 'monospace'),
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      icon: const Icon(Icons.close),
                      onPressed: () => Navigator.pop(ctx),
                    ),
                  ],
                ),
                const SizedBox(height: 16),
                TextFormField(
                  controller: priceController,
                  autofocus: true,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: const InputDecoration(
                    labelText: 'Enter MRP (₹) *',
                    hintText: 'e.g. 35',
                    prefixText: '₹ ',
                    border: OutlineInputBorder(),
                    isDense: true,
                  ),
                  validator: (v) {
                    final p = double.tryParse(v ?? '');
                    if (p == null || p <= 0) return 'Please enter valid price';
                    return null;
                  },
                ),
                const SizedBox(height: 16),
                SizedBox(
                  width: double.infinity,
                  height: 48,
                  child: ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: Colors.teal.shade700,
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                    onPressed: () async {
                      if (!formKey.currentState!.validate()) return;
                      final price = double.parse(priceController.text.trim());
                      final updated = product.copyWith(
                        sellingPrice: price,
                        costPrice: (price * 0.85).roundToDouble(),
                      );
                      await DatabaseHelper.instance.updateProduct(updated);
                      if (!ctx.mounted) return;
                      Navigator.pop(ctx);
                      _addProductToCart(updated);
                    },
                    child: const Text('Confirm Price & Add to Bill', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }

  void _addProductToCart(Product product) {
    // Instant POS Scanner Loud BEEP Sound and Phone Vibration Feedback
    ScannerFeedbackService.playScanSuccess();

    setState(() {
      final existingIndex = _cartItems.indexWhere((item) => item.productId == product.id);

      if (existingIndex != -1) {
        // Increment quantity
        final oldItem = _cartItems[existingIndex];
        _cartItems[existingIndex] = InvoiceItem(
          productId: oldItem.productId,
          productName: oldItem.productName,
          barcode: oldItem.barcode,
          quantity: oldItem.quantity + 1,
          unit: oldItem.unit,
          costPrice: oldItem.costPrice,
          sellingPrice: oldItem.sellingPrice,
          mrpPrice: oldItem.mrpPrice,
        );
      } else {
        // Add new item to cart at Product's chosen billing rate (SKS Rate or MRP based on user's selection)
        final effectiveRate = product.effectiveSellingPrice;
        _cartItems.add(
          InvoiceItem(
            productId: product.id ?? 0,
            productName: product.name,
            barcode: product.barcode,
            quantity: 1,
            unit: product.unit,
            costPrice: product.costPrice,
            sellingPrice: effectiveRate,
            mrpPrice: product.sellingPrice,
          ),
        );
      }
    });

    final effectiveRate = product.effectiveSellingPrice;
    final rateLabel = product.billingRateType == 'MRP' ? 'MRP' : 'SP\'S Rate';
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Row(
          children: [
            const Icon(Icons.check_circle, color: Colors.white, size: 18),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                '${product.name} • $rateLabel: ₹${effectiveRate.toStringAsFixed(2)}',
                style: const TextStyle(fontWeight: FontWeight.bold),
              ),
            ),
            if (product.billingRateType == 'SKS' && product.sellingPrice > product.sksPrice) ...[
              const SizedBox(width: 6),
              Text(
                'MRP: ₹${product.sellingPrice.toStringAsFixed(0)}',
                style: const TextStyle(color: Colors.white70, fontSize: 11, decoration: TextDecoration.lineThrough),
              ),
            ],
          ],
        ),
        duration: const Duration(milliseconds: 1400),
        backgroundColor: Colors.teal.shade800,
      ),
    );
  }

  void _updateQuantity(int index, double newQty) {
    setState(() {
      if (newQty <= 0) {
        _cartItems.removeAt(index);
      } else {
        final item = _cartItems[index];
        _cartItems[index] = InvoiceItem(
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

  /// Overrides the selling price of a single cart item for THIS bill only,
  /// leaving the saved product catalog rate untouched.
  void _updateItemPrice(int index, double newPrice) {
    if (index < 0 || index >= _cartItems.length || newPrice < 0) return;
    setState(() {
      final item = _cartItems[index];
      final preservedMrp = item.mrpPrice > 0 ? item.mrpPrice : item.sellingPrice;
      _cartItems[index] = InvoiceItem(
        productId: item.productId,
        productName: item.productName,
        barcode: item.barcode,
        quantity: item.quantity,
        unit: item.unit,
        costPrice: item.costPrice,
        sellingPrice: newPrice,
        mrpPrice: preservedMrp,
      );
    });
  }

  Future<void> _showEditCartItemPriceDialog(int index) async {
    if (index < 0 || index >= _cartItems.length) return;
    final item = _cartItems[index];
    final originalMrp = item.mrpPrice > 0 ? item.mrpPrice : item.sellingPrice;
    final initialText = item.sellingPrice % 1 == 0
        ? item.sellingPrice.toInt().toString()
        : item.sellingPrice.toStringAsFixed(2);
    final controller = TextEditingController(text: initialText);
    controller.selection = TextSelection(baseOffset: 0, extentOffset: initialText.length);

    final double? updatedPrice = await showDialog<double>(
      context: context,
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setDialogState) {
            final parsed = double.tryParse(controller.text.trim());
            final valid = parsed != null && parsed >= 0;
            final previewRate = valid ? parsed : item.sellingPrice;
            final previewTotal = previewRate * item.quantity;
            final diffPerUnit = originalMrp - previewRate;

            return AlertDialog(
              title: Row(
                children: [
                  const Icon(Icons.edit_note, color: Colors.teal),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      item.productName,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                  ),
                ],
              ),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Only for THIS bill • Original MRP/Rate: ₹${originalMrp.toStringAsFixed(2)}',
                    style: TextStyle(fontSize: 12, color: Colors.grey.shade700),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: controller,
                    autofocus: true,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    decoration: InputDecoration(
                      labelText: 'New Rate for this bill (₹ / ${item.unit})',
                      prefixText: '₹ ',
                      border: const OutlineInputBorder(),
                      errorText: controller.text.trim().isEmpty || valid ? null : 'Enter valid amount',
                    ),
                    onChanged: (_) => setDialogState(() {}),
                    onSubmitted: (_) {
                      final val = double.tryParse(controller.text.trim());
                      if (val != null && val >= 0) Navigator.pop(ctx, val);
                    },
                  ),
                  const SizedBox(height: 10),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    decoration: BoxDecoration(
                      color: Colors.teal.shade50,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Qty ${item.quantity % 1 == 0 ? item.quantity.toInt() : item.quantity} × ₹${previewRate.toStringAsFixed(2)} = ₹${previewTotal.toStringAsFixed(2)}',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.teal.shade900),
                        ),
                        if (diffPerUnit > 0.001)
                          Text(
                            'Customer Save: ₹${(diffPerUnit * item.quantity).toStringAsFixed(2)} on this bill',
                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Colors.green.shade800),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
              actions: [
                if ((item.sellingPrice - originalMrp).abs() > 0.001)
                  TextButton(
                    onPressed: () => Navigator.pop(ctx, originalMrp),
                    child: Text('Reset (₹${originalMrp.toStringAsFixed(0)})'),
                  ),
                TextButton(
                  onPressed: () => Navigator.pop(ctx),
                  child: const Text('Cancel'),
                ),
                ElevatedButton(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.teal,
                    foregroundColor: Colors.white,
                  ),
                  onPressed: valid ? () => Navigator.pop(ctx, parsed) : null,
                  child: const Text('Set Rate'),
                ),
              ],
            );
          },
        );
      },
    );

    controller.dispose();
    if (updatedPrice != null) {
      _updateItemPrice(index, updatedPrice);
    }
  }

  double get _totalAmount => _cartItems.fold(0.0, (sum, item) => sum + item.subtotal);
  double get _totalCost => _cartItems.fold(0.0, (sum, item) => sum + item.totalCost);
  double get _totalProfit => _totalAmount - _totalCost;

  String get _dynamicUpiUrl {
    final encodedName = Uri.encodeComponent(_storeName);
    final amount = _totalAmount.toStringAsFixed(2);
    final encodedNote = Uri.encodeComponent('Kirana Counter Bill');
    return 'upi://pay?pa=$_upiId&pn=$encodedName&am=$amount&cu=INR&tn=$encodedNote';
  }

  // Manual Product Search & Add Dialog for Loose Items
  Future<void> _showManualSearchDialog() async {
    final allProducts = await DatabaseHelper.instance.getAllProducts();
    if (!mounted) return;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (ctx) {
        String searchQuery = '';
        return StatefulBuilder(
          builder: (context, setModalState) {
            final filtered = allProducts.where((p) =>
              p.name.toLowerCase().contains(searchQuery.toLowerCase()) ||
              p.barcode.toLowerCase().contains(searchQuery.toLowerCase())
            ).toList();

            return Container(
              padding: const EdgeInsets.all(16),
              height: MediaQuery.of(context).size.height * 0.75,
              child: Column(
                children: [
                  TextField(
                    autofocus: true,
                    decoration: const InputDecoration(
                      labelText: 'Search Product Name or Barcode',
                      prefixIcon: Icon(Icons.search),
                      border: OutlineInputBorder(),
                    ),
                    onChanged: (val) {
                      setModalState(() => searchQuery = val);
                    },
                  ),
                  const SizedBox(height: 12),
                  Expanded(
                    child: filtered.isEmpty
                        ? const Center(child: Text('No matching items found'))
                        : ListView.separated(
                            itemCount: filtered.length,
                            separatorBuilder: (_, __) => const Divider(height: 1),
                            itemBuilder: (_, i) {
                              final p = filtered[i];
                              return ListTile(
                                title: Text(p.name, style: const TextStyle(fontWeight: FontWeight.bold)),
                                subtitle: Text('Stock: ${p.stockQuantity} ${p.unit} | Barcode: ${p.barcode}'),
                                trailing: Text(
                                  '₹${p.effectiveSellingPrice.toStringAsFixed(2)}',
                                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16, color: Colors.green),
                                ),
                                onTap: () {
                                  _addProductToCart(p);
                                  Navigator.pop(ctx);
                                },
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

  // Checkout Dialog (Cash / Dynamic UPI QR / Credit)
  Future<void> _showCheckoutDialog() async {
    if (_cartItems.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Please scan or add items to cart first!')),
      );
      return;
    }

    final existingKhataCustomers = await DatabaseHelper.instance.getKhataCustomerSummaries();
    if (!mounted) return;

    final nameController = TextEditingController(text: 'Cash Customer');
    final phoneController = TextEditingController();
    String paymentMode = 'CASH';
    bool showOptionalCustomer = false;
    KhataCustomerSummary? selectedCustomer;
    String customerSearchQuery = '';

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (context, setModalState) {
            // Find if current typed name/phone matches an existing customer
            final matchedCust = selectedCustomer ?? existingKhataCustomers.where((c) {
              final n = nameController.text.trim().toLowerCase();
              final p = phoneController.text.trim();
              if (n.isNotEmpty && n != 'cash customer' && c.customerName.toLowerCase() == n) return true;
              if (p.isNotEmpty && c.customerPhone.isNotEmpty && c.customerPhone == p) return true;
              return false;
            }).firstOrNull;

            final matchingList = customerSearchQuery.trim().isEmpty
                ? <KhataCustomerSummary>[]
                : existingKhataCustomers.where((c) {
                    final q = customerSearchQuery.trim().toLowerCase();
                    return c.customerName.toLowerCase().contains(q) || c.customerPhone.contains(q);
                  }).take(4).toList();

            return Padding(
              padding: EdgeInsets.only(
                left: 18,
                right: 18,
                top: 18,
                bottom: MediaQuery.of(ctx).viewInsets.bottom + 18,
              ),
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    // Title Bar
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Checkout & Payment',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
                        ),
                        IconButton(
                          icon: const Icon(Icons.close),
                          onPressed: () => Navigator.pop(ctx),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),

                    // Total Bill Amount Hero Card
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      decoration: BoxDecoration(
                        color: Colors.teal.shade50,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: Colors.teal.shade300),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Total Bill Amount:', style: TextStyle(fontSize: 12, color: Colors.teal)),
                              Text(
                                '₹${_totalAmount.toStringAsFixed(2)}',
                                style: TextStyle(fontSize: 26, fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                              ),
                            ],
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            decoration: BoxDecoration(
                              color: Colors.teal.shade100,
                              borderRadius: BorderRadius.circular(20),
                            ),
                            child: Text(
                              '${_cartItems.length} Products • ${_cartItems.fold<int>(0, (sum, itm) => sum + itm.quantity.toInt())} Units',
                              style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.teal.shade900),
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 16),

                    // Payment Method Selection
                    const Align(
                      alignment: Alignment.centerLeft,
                      child: Text('Payment Method:', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                    ),
                    const SizedBox(height: 8),
                    SegmentedButton<String>(
                      segments: [
                        const ButtonSegment(value: 'CASH', label: Text('💵 Cash', style: TextStyle(fontWeight: FontWeight.bold))),
                        const ButtonSegment(value: 'UPI', label: Text('📱 UPI / QR', style: TextStyle(fontWeight: FontWeight.bold))),
                        if (_canGiveCredit)
                          const ButtonSegment(value: 'UDHAR', label: Text('📒 Credit', style: TextStyle(fontWeight: FontWeight.bold))),
                      ],
                      selected: {paymentMode == 'UDHAR' && !_canGiveCredit ? 'CASH' : paymentMode},
                      onSelectionChanged: (val) {
                        setModalState(() {
                          paymentMode = val.first;
                          if (paymentMode == 'UDHAR') {
                            if (nameController.text == 'Cash Customer') {
                              nameController.text = '';
                            }
                          } else {
                            if (nameController.text.trim().isEmpty) {
                              nameController.text = 'Cash Customer';
                            }
                          }
                        });
                      },
                    ),

                    // If UPI Selected: Live Dynamic QR Code
                    if (paymentMode == 'UPI') ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: Colors.teal.shade300, width: 2),
                        ),
                        child: Column(
                          children: [
                            const Text('Customer Scan to Pay Exact Amount', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.teal)),
                            const SizedBox(height: 6),
                            QrImageView(
                              data: _dynamicUpiUrl,
                              version: QrVersions.auto,
                              size: 140.0,
                            ),
                            Text('Amount: ₹${_totalAmount.toStringAsFixed(2)}', style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.teal)),
                          ],
                        ),
                      ),
                    ],

                    // If UDHAR / CREDIT: Mandatory Customer & Khata Balance Lookup
                    if (paymentMode == 'UDHAR') ...[
                      const SizedBox(height: 14),
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: Colors.amber.shade50,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: Colors.amber.shade400, width: 1.5),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                const Icon(Icons.menu_book, color: Colors.amber, size: 20),
                                const SizedBox(width: 8),
                                const Expanded(
                                  child: Text(
                                    'Customer Details (Compulsory for Credit)',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.brown),
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                  decoration: BoxDecoration(color: Colors.red.shade100, borderRadius: BorderRadius.circular(6)),
                                  child: Text('Required *', style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Colors.red.shade900)),
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),

                            // Customer Name Field with Autocomplete
                            TextField(
                              controller: nameController,
                              decoration: InputDecoration(
                                labelText: 'Customer Name *',
                                hintText: 'Type customer name (e.g. Ramesh Kumar)...',
                                prefixIcon: const Icon(Icons.person, size: 20),
                                border: const OutlineInputBorder(),
                                isDense: true,
                                suffixIcon: customerSearchQuery.isNotEmpty
                                    ? IconButton(
                                        icon: const Icon(Icons.clear, size: 18),
                                        onPressed: () {
                                          setModalState(() {
                                            customerSearchQuery = '';
                                          });
                                        },
                                      )
                                    : null,
                              ),
                              onChanged: (val) {
                                setModalState(() {
                                  customerSearchQuery = val;
                                  selectedCustomer = null;
                                });
                              },
                            ),

                            // Autocomplete Dropdown suggestions for existing Khata customers
                            if (matchingList.isNotEmpty) ...[
                              const SizedBox(height: 6),
                              Container(
                                decoration: BoxDecoration(
                                  color: Colors.white,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(color: Colors.amber.shade300),
                                  boxShadow: [
                                    BoxShadow(color: Colors.black.withOpacity(0.05), blurRadius: 4, offset: const Offset(0, 2)),
                                  ],
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Padding(
                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                                      child: Text(
                                        'Existing Khata Customers:',
                                        style: TextStyle(fontSize: 10, fontWeight: FontWeight.bold, color: Colors.grey.shade600),
                                      ),
                                    ),
                                    ...matchingList.map((cust) {
                                      return ListTile(
                                        dense: true,
                                        visualDensity: VisualDensity.compact,
                                        leading: CircleAvatar(
                                          radius: 14,
                                          backgroundColor: cust.balance > 0 ? Colors.red.shade100 : Colors.green.shade100,
                                          child: Text(
                                            cust.customerName.isNotEmpty ? cust.customerName[0].toUpperCase() : '?',
                                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: cust.balance > 0 ? Colors.red.shade900 : Colors.green.shade900),
                                          ),
                                        ),
                                        title: Text(cust.customerName, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                                        subtitle: Text(cust.customerPhone.isNotEmpty ? cust.customerPhone : 'No Phone', style: const TextStyle(fontSize: 11)),
                                        trailing: Column(
                                          mainAxisAlignment: MainAxisAlignment.center,
                                          crossAxisAlignment: CrossAxisAlignment.end,
                                          children: [
                                            Text(
                                              '₹${cust.balance.toStringAsFixed(2)}',
                                              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: cust.balance > 0 ? Colors.red.shade800 : Colors.green.shade800),
                                            ),
                                            Text(cust.balance > 0 ? 'Pending' : 'Clear', style: TextStyle(fontSize: 9, color: cust.balance > 0 ? Colors.red : Colors.green)),
                                          ],
                                        ),
                                        onTap: () {
                                          setModalState(() {
                                            nameController.text = cust.customerName;
                                            phoneController.text = cust.customerPhone;
                                            selectedCustomer = cust;
                                            customerSearchQuery = '';
                                          });
                                        },
                                      );
                                    }),
                                  ],
                                ),
                              ),
                            ],

                            const SizedBox(height: 8),

                            // Customer Mobile Number Field
                            TextField(
                              controller: phoneController,
                              keyboardType: TextInputType.phone,
                              decoration: const InputDecoration(
                                labelText: 'Customer Mobile No. *',
                                hintText: '10-digit mobile number (e.g. 9876543210)',
                                prefixIcon: Icon(Icons.phone, size: 20),
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                              onChanged: (val) {
                                setModalState(() {
                                  selectedCustomer = null;
                                });
                              },
                            ),

                            // If matched existing customer, show their balance summary!
                            if (matchedCust != null) ...[
                              const SizedBox(height: 10),
                              Container(
                                padding: const EdgeInsets.all(10),
                                decoration: BoxDecoration(
                                  color: Colors.white,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(color: Colors.red.shade300),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        Text('Existing Khata Found:', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: Colors.grey.shade700)),
                                        Text('👤 ${matchedCust.customerName}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                                      ],
                                    ),
                                    const Divider(height: 8),
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        const Text('Previous Outstanding Due:', style: TextStyle(fontSize: 11, color: Colors.black87)),
                                        Text('₹${matchedCust.balance.toStringAsFixed(2)}', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.red.shade800)),
                                      ],
                                    ),
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        const Text('+ This Bill Amount:', style: TextStyle(fontSize: 11, color: Colors.teal)),
                                        Text('+₹${_totalAmount.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.teal)),
                                      ],
                                    ),
                                    const Divider(height: 8),
                                    Row(
                                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                      children: [
                                        const Text('= New Total Outstanding Due:', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.black)),
                                        Text(
                                          '₹${(matchedCust.balance + _totalAmount).toStringAsFixed(2)}',
                                          style: TextStyle(fontSize: 14, fontWeight: FontWeight.bold, color: Colors.red.shade900),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],

                    const SizedBox(height: 18),

                    // MAIN CORE WORKFLOW: DONE & PRINT BILL (PRIMARY BUTTON)
                    SizedBox(
                      width: double.infinity,
                      height: 50,
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.teal.shade800,
                          foregroundColor: Colors.white,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          elevation: 2,
                        ),
                        icon: const Icon(Icons.print, size: 22),
                        label: const Text(
                          '✓ DONE & PRINT BILL',
                          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, letterSpacing: 0.5),
                        ),
                        onPressed: () async {
                          final cName = nameController.text.trim();
                          final cPhone = phoneController.text.trim();

                          if (paymentMode == 'UDHAR') {
                            if (cName.isEmpty || cName.toLowerCase() == 'cash customer') {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('⚠️ Customer Name is COMPULSORY for Credit / Udhar bill!'),
                                  backgroundColor: Colors.red,
                                ),
                              );
                              return;
                            }
                            if (cPhone.isEmpty) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('⚠️ Customer Mobile Number is COMPULSORY for Credit / Udhar bill!'),
                                  backgroundColor: Colors.red,
                                ),
                              );
                              return;
                            }
                          }

                          Navigator.pop(ctx);
                          await _completeCheckout(
                            customerName: cName.isEmpty ? 'Cash Customer' : cName,
                            customerPhone: cPhone,
                            paymentMode: paymentMode,
                            autoPrint: true,
                          );
                        },
                      ),
                    ),
                    const SizedBox(height: 8),

                    // SECONDARY: DONE (SAVE ONLY, NO PRINT)
                    SizedBox(
                      width: double.infinity,
                      height: 44,
                      child: OutlinedButton.icon(
                        style: OutlinedButton.styleFrom(
                          foregroundColor: Colors.teal.shade900,
                          side: BorderSide(color: Colors.teal.shade400),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                        ),
                        icon: const Icon(Icons.check, size: 18),
                        label: const Text('Done (Save Only, No Print)', style: TextStyle(fontWeight: FontWeight.bold)),
                        onPressed: () async {
                          final cName = nameController.text.trim();
                          final cPhone = phoneController.text.trim();

                          if (paymentMode == 'UDHAR') {
                            if (cName.isEmpty || cName.toLowerCase() == 'cash customer') {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('⚠️ Customer Name is COMPULSORY for Credit / Udhar bill!'),
                                  backgroundColor: Colors.red,
                                ),
                              );
                              return;
                            }
                            if (cPhone.isEmpty) {
                              ScaffoldMessenger.of(context).showSnackBar(
                                const SnackBar(
                                  content: Text('⚠️ Customer Mobile Number is COMPULSORY for Credit / Udhar bill!'),
                                  backgroundColor: Colors.red,
                                ),
                              );
                              return;
                            }
                          }

                          Navigator.pop(ctx);
                          await _completeCheckout(
                            customerName: cName.isEmpty ? 'Cash Customer' : cName,
                            customerPhone: cPhone,
                            paymentMode: paymentMode,
                            autoPrint: false,
                          );
                        },
                      ),
                    ),

                    // Optional customer section for Cash & UPI modes
                    if (paymentMode != 'UDHAR') ...[
                      const SizedBox(height: 16),
                      const Divider(height: 1),
                      const SizedBox(height: 8),

                      InkWell(
                        onTap: () {
                          setModalState(() => showOptionalCustomer = !showOptionalCustomer);
                        },
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(
                                showOptionalCustomer ? Icons.arrow_drop_up : Icons.arrow_drop_down,
                                color: Colors.blueGrey,
                              ),
                              Text(
                                showOptionalCustomer ? 'Hide Customer & WhatsApp Details' : '+ Add Customer Name / WhatsApp Bill (Optional)',
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.blueGrey),
                              ),
                            ],
                          ),
                        ),
                      ),

                      if (showOptionalCustomer) ...[
                        const SizedBox(height: 10),
                        TextField(
                          controller: nameController,
                          decoration: const InputDecoration(
                            labelText: 'Customer Name (Optional)',
                            prefixIcon: Icon(Icons.person, size: 18),
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                        ),
                        const SizedBox(height: 8),
                        TextField(
                          controller: phoneController,
                          keyboardType: TextInputType.phone,
                          decoration: const InputDecoration(
                            labelText: 'Customer Mobile No. (For WhatsApp Bill)',
                            prefixIcon: Icon(Icons.phone, size: 18),
                            border: OutlineInputBorder(),
                            isDense: true,
                          ),
                        ),
                      ],
                    ],
                  ],
                ),
              ),
            );
          },
        );
      },
    );
  }

  Future<void> _completeCheckout({
    required String customerName,
    required String customerPhone,
    required String paymentMode,
    bool autoPrint = true,
  }) async {
    try {
      final invoiceNumber = await DatabaseHelper.instance.generateNextInvoiceNumber(
        prefix: widget.isStaffMode ? 'CTR' : 'OWN',
      );

      final invoice = Invoice(
        invoiceNumber: invoiceNumber,
        customerName: customerName.isEmpty ? 'Cash Customer' : customerName,
        customerPhone: customerPhone,
        totalAmount: _totalAmount,
        totalCost: _totalCost,
        totalProfit: _totalProfit,
        paymentMode: paymentMode,
        items: List.from(_cartItems),
      );

      final invoiceId = await DatabaseHelper.instance.createInvoice(
        invoice: invoice,
        items: _cartItems,
      );

      final savedInvoice = Invoice(
        id: invoiceId,
        invoiceNumber: invoice.invoiceNumber,
        customerName: invoice.customerName,
        customerPhone: invoice.customerPhone,
        totalAmount: invoice.totalAmount,
        totalCost: invoice.totalCost,
        totalProfit: invoice.totalProfit,
        paymentMode: invoice.paymentMode,
        createdAt: invoice.createdAt,
        items: List.from(_cartItems),
      );

      // LIVE TWO-WAY FIREBASE CLOUD SYNC:
      // Auto-uploads invoice & immediately deducts sold stock from Firebase Cloud!
      FirebaseSyncService.syncSaleInvoiceAndDeductStock(
        invoice: savedInvoice,
        items: List.from(_cartItems),
      );

      // If customer specifically requested a WhatsApp digital bill, open ReceiptScreen for sharing
      if (customerPhone.trim().isNotEmpty) {
        if (!mounted) return;
        Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => ReceiptScreen(
              invoice: savedInvoice,
              items: savedInvoice.items,
              autoPrint: autoPrint,
            ),
          ),
        ).then((_) {
          // When returned from receipt screen, ensure fresh screen for next customer
          if (mounted) {
            setState(() {
              _cartItems.clear();
              _barcodeInputController.clear();
              _nameSearchController.clear();
              _nameSearchResults = [];
            });
          }
        });
        return;
      }

      // -------------------------------------------------------------
      // CORE ULTRA-FAST WORKFLOW: DONE & PRINT ➔ AUTOMATIC NEXT CUSTOMER!
      // No extra buttons to click; screen is instantly ready for next buyer
      // -------------------------------------------------------------
      if (autoPrint) {
        // Send receipt to configured Bluetooth thermal printer (or PDF fallback)
        PrinterService.printReceipt(
          invoice: savedInvoice,
          items: savedInvoice.items,
          storeName: _storeName,
          storePhone: _storePhone,
          storeAddress: _storeAddress,
        ).then((res) {
          if (!mounted) return;
          if (!res.success && !res.printerNotConfigured) {
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(
                content: Text('Printer Alert: ${res.message}'),
                backgroundColor: Colors.orange.shade900,
                duration: const Duration(seconds: 4),
                action: SnackBarAction(
                  label: 'RECEIPT',
                  textColor: Colors.white,
                  onPressed: () {
                    Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => ReceiptScreen(
                          invoice: savedInvoice,
                          items: savedInvoice.items,
                          autoPrint: false,
                        ),
                      ),
                    );
                  },
                ),
              ),
            );
          }
        }).catchError((err) {
          debugPrint('Thermal printer background print: $err');
        });
      }

      // Sound + Haptic feedback for bill complete
      ScannerFeedbackService.playScanSuccess();
      HapticFeedback.heavyImpact();

      // Clear cart & reset UI immediately for Next Customer
      setState(() {
        _cartItems.clear();
        _barcodeInputController.clear();
        _nameSearchController.clear();
        _nameSearchResults = [];
      });

      if (!mounted) return;

      // Prominent floating success notification with optional "VIEW / WA" button
      ScaffoldMessenger.of(context).hideCurrentSnackBar();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          duration: const Duration(seconds: 4),
          backgroundColor: Colors.teal.shade900,
          behavior: SnackBarBehavior.floating,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          content: Row(
            children: [
              const Icon(Icons.check_circle, color: Colors.greenAccent, size: 28),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      autoPrint
                          ? '✓ Bill Printed! ₹${savedInvoice.totalAmount.toStringAsFixed(2)}'
                          : '✓ Bill Saved! ₹${savedInvoice.totalAmount.toStringAsFixed(2)}',
                      style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14, color: Colors.white),
                    ),
                    Text(
                      '${savedInvoice.invoiceNumber} • Ready for Next Customer!',
                      style: const TextStyle(fontSize: 11, color: Colors.white70),
                    ),
                  ],
                ),
              ),
            ],
          ),
          action: SnackBarAction(
            label: 'VIEW / WA',
            textColor: Colors.amberAccent,
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(
                  builder: (_) => ReceiptScreen(
                    invoice: savedInvoice,
                    items: savedInvoice.items,
                    autoPrint: false,
                  ),
                ),
              );
            },
          ),
        ),
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Error saving bill: $e'),
            backgroundColor: Colors.red.shade800,
            duration: const Duration(seconds: 4),
          ),
        );
      }
    }
  }

  bool _isSyncing = false;

  Future<void> _handleCloudSync() async {
    setState(() => _isSyncing = true);

    // 1. Live Google Firebase Cloud Sync!
    final fbRes = await FirebaseSyncService.downloadAllProductsFromFirebase();
    if (fbRes.success && fbRes.count > 0) {
      if (!mounted) return;
      setState(() => _isSyncing = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Row(
            children: [
              const Icon(Icons.cloud_done, color: Colors.cyanAccent),
              const SizedBox(width: 8),
              Expanded(child: Text(fbRes.message)),
            ],
          ),
          backgroundColor: Colors.teal.shade800,
          duration: const Duration(seconds: 4),
        ),
      );
      return;
    }

    // 2. Try Local Wi-Fi Sync from Owner Phone
    final p2pRes = await P2PSyncService.syncFromOwner();
    if (p2pRes.success) {
      if (!mounted) return;
      setState(() => _isSyncing = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Row(
            children: [
              const Icon(Icons.wifi, color: Colors.white),
              const SizedBox(width: 8),
              Expanded(child: Text(p2pRes.message)),
            ],
          ),
          backgroundColor: Colors.teal.shade800,
          duration: const Duration(seconds: 4),
        ),
      );
      return;
    }

    if (!mounted) return;
    setState(() => _isSyncing = false);

    // 2. If Wi-Fi sync could not connect, show options sheet
    showModalBottomSheet(
      context: context,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(color: Colors.orange.shade100, borderRadius: BorderRadius.circular(10)),
                  child: const Icon(Icons.sync_problem, color: Colors.orange, size: 24),
                ),
                const SizedBox(width: 12),
                const Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Sync Stock Catalog', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                      Text('Owner phone not reachable over local Wi-Fi', style: TextStyle(fontSize: 11, color: Colors.black54)),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            const Text(
              'Select an option to update products on this counter:',
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            ListTile(
              leading: const CircleAvatar(backgroundColor: Color(0xFF25D366), child: Icon(Icons.chat, color: Colors.white, size: 20)),
              title: const Text('📥 Import File from WhatsApp / Drive', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
              subtitle: const Text('Owner can tap "Share Stock" from Settings > Staff', style: TextStyle(fontSize: 11)),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: Colors.grey.shade300)),
              onTap: () async {
                Navigator.pop(ctx);
                final res = await P2PSyncService.importCatalogFromFile();
                if (!mounted) return;
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(res.message),
                    backgroundColor: res.success ? Colors.green : Colors.red,
                    duration: const Duration(seconds: 4),
                  ),
                );
              },
            ),
            const SizedBox(height: 8),
            ListTile(
              leading: CircleAvatar(backgroundColor: Colors.teal.shade800, child: const Icon(Icons.wifi, color: Colors.white, size: 20)),
              title: const Text('🌐 Connect via Shop Wi-Fi / Hotspot', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
              subtitle: const Text('Connect both phones to same Wi-Fi or turn on Owner Hotspot', style: TextStyle(fontSize: 11)),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: Colors.grey.shade300)),
              onTap: () async {
                Navigator.pop(ctx);
                _promptEnterOwnerIp();
              },
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _promptEnterOwnerIp() async {
    final currentIp = await DatabaseHelper.instance.getSetting('owner_sync_ip');
    final ipCtrl = TextEditingController(text: currentIp);

    if (!mounted) return;
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Owner Device Wi-Fi IP'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Enter Owner IP address shown on Owner App > Settings > Staff QR Code:', style: TextStyle(fontSize: 12)),
            const SizedBox(height: 12),
            TextField(
              controller: ipCtrl,
              decoration: const InputDecoration(labelText: 'Owner IP (e.g. 192.168.1.15)', border: OutlineInputBorder()),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            onPressed: () async {
              final ip = ipCtrl.text.trim();
              Navigator.pop(ctx);
              if (ip.isNotEmpty) {
                await DatabaseHelper.instance.setSetting('owner_sync_ip', ip);
                setState(() => _isSyncing = true);
                final res = await P2PSyncService.syncFromOwner(overrideIp: ip);
                if (!mounted) return;
                setState(() => _isSyncing = false);
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text(res.message),
                    backgroundColor: res.success ? Colors.green : Colors.red,
                    duration: const Duration(seconds: 4),
                  ),
                );
              }
            },
            child: const Text('Sync Now'),
          ),
        ],
      ),
    );
  }

  Future<void> _openTodayBills() async {
    final today = DateTime.now().toIso8601String().substring(0, 10);
    final bills = await DatabaseHelper.instance.getPeriodInvoices(startDate: today, endDate: today);
    if (!mounted) return;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (ctx) {
        return SafeArea(
          child: SizedBox(
            height: MediaQuery.of(context).size.height * 0.62,
            child: Column(
              children: [
                const Padding(
                  padding: EdgeInsets.fromLTRB(16, 14, 16, 6),
                  child: Row(
                    children: [
                      Icon(Icons.receipt_long, color: Colors.teal),
                      SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          "Aaj ke Bills — tap karke edit / reprint",
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                        ),
                      ),
                    ],
                  ),
                ),
                const Divider(height: 1),
                Expanded(
                  child: bills.isEmpty
                      ? const Center(child: Text('Aaj abhi koi bill nahi bana', style: TextStyle(color: Colors.grey)))
                      : ListView.separated(
                          itemCount: bills.length,
                          separatorBuilder: (_, __) => const Divider(height: 1),
                          itemBuilder: (_, i) {
                            final inv = bills[i];
                            final timeStr = inv.createdAt.length >= 16 ? inv.createdAt.substring(11, 16) : '';
                            return ListTile(
                              title: Text(inv.invoiceNumber, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                              subtitle: Text('$timeStr • ${inv.paymentMode} • ${inv.customerName}'),
                              trailing: Text(
                                '₹${inv.totalAmount.toStringAsFixed(2)}',
                                style: const TextStyle(fontWeight: FontWeight.bold, color: Colors.teal),
                              ),
                              onTap: () async {
                                Navigator.pop(ctx);
                                if (inv.id == null) return;
                                final items = await DatabaseHelper.instance.getInvoiceItems(inv.id!);
                                if (!mounted) return;
                                await Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => ReceiptScreen(
                                      invoice: inv,
                                      items: items,
                                    ),
                                  ),
                                );
                              },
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
  }

  Future<void> _handleExitApp(BuildContext ctx) async {
    final confirm = await showDialog<bool>(
      context: ctx,
      builder: (dialogCtx) => AlertDialog(
        title: const Text('Exit Kirana Store POS?'),
        content: const Text(
          'Dukan band karein aur app close karein?\n\n(Kal subah jab app kholenge to seedha barcode scanner aur billing screen khulega. Wapas login ya QR scan nahi karna padega).',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogCtx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: const Color(0xFF00796B)),
            onPressed: () => Navigator.pop(dialogCtx, true),
            child: const Text('Close App'),
          ),
        ],
      ),
    );

    if (confirm == true) {
      SystemNavigator.pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: !widget.isStaffMode,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && widget.isStaffMode) {
          _handleExitApp(context);
        }
      },
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: !widget.isStaffMode,
          title: Text(widget.isStaffMode ? '$_staffDisplayName Counter' : 'Counter POS Billing'),
          actions: [
            if (widget.isStaffMode && _canViewInventory)
              IconButton(
                icon: const Icon(Icons.inventory_2_outlined, color: Colors.amberAccent),
                tooltip: 'Stock / Inventory',
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const InventoryScreen(isStaffReadOnly: true)),
                ),
              ),
            if (widget.isStaffMode && _canViewReports)
              IconButton(
                icon: const Icon(Icons.bar_chart, color: Colors.lightGreenAccent),
                tooltip: 'Daily Reports',
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const ProfitLossScreen()),
                ),
              ),
            if (widget.isStaffMode && _canInwardStock)
              IconButton(
                icon: const Icon(Icons.add_shopping_cart, color: Colors.orangeAccent),
                tooltip: 'Inward / Restock',
                onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const PurchaseBillScannerScreen()),
                ),
              ),
            IconButton(
              icon: const Icon(Icons.receipt_long, color: Colors.amberAccent),
              tooltip: 'Today\'s Bills — Edit / Reprint',
              onPressed: _openTodayBills,
            ),
            IconButton(
              icon: _isSyncing
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                    )
                  : const Icon(Icons.cloud_sync, color: Colors.cyanAccent),
              tooltip: 'Sync Latest Stock from Owner Drive',
              onPressed: _isSyncing ? null : _handleCloudSync,
            ),
            PopupMenuButton<String>(
              icon: const Icon(Icons.more_vert, color: Colors.white),
              onSelected: (val) async {
                if (val == 'printer') {
                  final messenger = ScaffoldMessenger.of(context);
                  final changed = await showBluetoothPrinterPicker(context, role: PrinterTargetRole.bill);
                  if (changed && mounted) {
                    messenger.showSnackBar(
                      const SnackBar(
                        content: Text('✅ Bluetooth Bill Printer connected & saved!'),
                        backgroundColor: Colors.green,
                      ),
                    );
                  }
                } else if (val == 'pc_printer') {
                  final messenger = ScaffoldMessenger.of(context);
                  try {
                    await _scannerController.stop();
                  } catch (_) {}
                  bool changed = false;
                  try {
                    if (!context.mounted) return;
                    changed = await showPcPrinterSetupDialog(context);
                  } finally {
                    if (mounted && _isCameraActive) {
                      try {
                        await _scannerController.start();
                      } catch (_) {}
                    }
                  }
                  if (changed && mounted) {
                    messenger.showSnackBar(
                      const SnackBar(
                        content: Text('✅ PC / Computer Printer connected & saved!'),
                        backgroundColor: Colors.green,
                      ),
                    );
                  }
                } else if (val == 'updates') {
                  Navigator.push(
                    context,
                    MaterialPageRoute(builder: (_) => const AppUpdateScreen()),
                  );
                } else if (val == 'exit') {
                  _handleExitApp(context);
                } else if (val == 'sync') {
                  _handleCloudSync();
                } else if (val == 'unpair') {
                  _handleUnpairDevice();
                }
              },
              itemBuilder: (ctx) => [
                const PopupMenuItem(
                  value: 'printer',
                  child: Row(
                    children: [
                      Icon(Icons.print, size: 18, color: Colors.teal),
                      SizedBox(width: 8),
                      Text('Bluetooth Bill Printer'),
                    ],
                  ),
                ),
                const PopupMenuItem(
                  value: 'pc_printer',
                  child: Row(
                    children: [
                      Icon(Icons.computer, size: 18, color: Colors.indigo),
                      SizedBox(width: 8),
                      Text('Computer / PC Printer (Wi-Fi)'),
                    ],
                  ),
                ),
                const PopupMenuItem(
                  value: 'updates',
                  child: Row(
                    children: [
                      Icon(Icons.system_update_alt, size: 18, color: Colors.green),
                      SizedBox(width: 8),
                      Text('App Updates'),
                    ],
                  ),
                ),
                if (widget.isStaffMode)
                  const PopupMenuItem(
                    value: 'exit',
                    child: Row(
                      children: [
                        Icon(Icons.power_settings_new, size: 18, color: Color(0xFF00796B)),
                        SizedBox(width: 8),
                        Text('Close App (Dukan Band)'),
                      ],
                    ),
                  ),
                if (widget.isStaffMode)
                  const PopupMenuItem(
                    value: 'sync',
                    child: Row(
                      children: [
                        Icon(Icons.cloud_sync, size: 18, color: Colors.blue),
                        SizedBox(width: 8),
                        Text('Sync Stock from Cloud'),
                      ],
                    ),
                  ),
                if (widget.isStaffMode && _isPaired)
                  const PopupMenuItem(
                    value: 'unpair',
                    child: Row(
                      children: [
                        Icon(Icons.phonelink_erase, size: 18, color: Colors.red),
                        SizedBox(width: 8),
                        Text('Unpair Device (Owner Only)', style: TextStyle(color: Colors.red)),
                      ],
                    ),
                  ),
              ],
            ),
            IconButton(
              icon: Icon(_isTorchOn ? Icons.flash_on : Icons.flash_off),
              tooltip: 'Flashlight Toggle',
              onPressed: () {
                setState(() => _isTorchOn = !_isTorchOn);
                _scannerController.toggleTorch();
              },
            ),
          IconButton(
            icon: Icon(_isCameraActive ? Icons.videocam : Icons.videocam_off),
            tooltip: 'Camera Toggle',
            onPressed: () {
              setState(() => _isCameraActive = !_isCameraActive);
            },
          ),
          IconButton(
            icon: const Icon(Icons.search),
            tooltip: 'Search Loose Items',
            onPressed: _showManualSearchDialog,
          ),
          IconButton(
            icon: const Icon(Icons.sync),
            tooltip: 'Live Cloud Sync (Prices & Inventory)',
            onPressed: () async {
              final scaffold = ScaffoldMessenger.of(context);
              scaffold.hideCurrentSnackBar();
              scaffold.showSnackBar(
                const SnackBar(
                  content: Text('Syncing latest prices & products from Cloud...'),
                  duration: Duration(milliseconds: 900),
                ),
              );
              final res = await FirebaseSyncService.downloadAllProductsFromFirebase();
              if (!mounted) return;
              scaffold.hideCurrentSnackBar();
              scaffold.showSnackBar(
                SnackBar(
                  content: Text(res.message),
                  backgroundColor: res.success ? Colors.teal.shade800 : Colors.red.shade800,
                  duration: const Duration(seconds: 2),
                ),
              );
            },
          ),
        ],
      ),
      body: Column(
        children: [
          // 1. Camera Barcode Scanner Viewport (Only scans while bottom thumb Scan button is held)
          if (_isCameraActive)
            SizedBox(
              height: 165,
              child: LayoutBuilder(
                builder: (boxCtx, constraints) {
                  const boxW = 220.0;
                  const boxH = 95.0;
                  final scanRect = Rect.fromCenter(
                    center: Offset(constraints.maxWidth / 2, constraints.maxHeight / 2),
                    width: boxW,
                    height: boxH,
                  );
                  return Stack(
                    children: [
                      MobileScanner(
                        controller: _scannerController,
                        scanWindow: scanRect,
                        errorBuilder: (context, error, child) {
                          return Container(
                            color: Colors.black87,
                            alignment: Alignment.center,
                            padding: const EdgeInsets.all(12),
                            child: const Column(
                              mainAxisAlignment: MainAxisAlignment.center,
                              children: [
                                Icon(Icons.videocam_off, color: Colors.amber, size: 28),
                                SizedBox(height: 6),
                                Text(
                                  'Camera permission required for scanner',
                                  style: TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.bold),
                                ),
                                SizedBox(height: 4),
                                Text(
                                  'Please grant Camera permission in Settings, or use manual barcode / product search below.',
                                  style: TextStyle(color: Colors.white70, fontSize: 11),
                                  textAlign: TextAlign.center,
                                ),
                              ],
                            ),
                          );
                        },
                        onDetect: (capture) {
                          if (!_isScanHeld ||
                              _isScanLocked ||
                              DateTime.now().difference(_lastScannedTime).inMilliseconds < 1200) {
                            return; // Scans strictly while user presses bottom Scan button
                          }
                          final barcodes = capture.barcodes;
                          for (final b in barcodes) {
                            if (b.rawValue != null && b.rawValue!.trim().isNotEmpty) {
                              _handleBarcode(b.rawValue!);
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
                              color: _isScanHeld ? Colors.greenAccent : Colors.redAccent,
                              width: 2.5,
                            ),
                            borderRadius: BorderRadius.circular(8),
                          ),
                        ),
                      ),
                      Positioned(
                        bottom: 4,
                        left: 0,
                        right: 0,
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 2),
                          color: Colors.black54,
                          child: Text(
                            _isScanHeld
                                ? 'Scanning inside red frame...'
                                : 'Aim red frame & hold bottom Scan button',
                            style: const TextStyle(color: Colors.white, fontSize: 11),
                            textAlign: TextAlign.center,
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),

          // 2. DUAL FAST INPUT: (1) TYPE BARCODE (GHASA BARCODE) | (2) SEARCH PRODUCT NAME (FATA PACKET)
          Container(
            padding: const EdgeInsets.fromLTRB(12, 6, 12, 6),
            color: Colors.grey.shade50,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Mode Switch Buttons
                Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: () {
                          setState(() {
                            _inputMode = 'barcode';
                            _barcodeFocusNode.requestFocus();
                          });
                        },
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          decoration: BoxDecoration(
                            color: _inputMode == 'barcode' ? Colors.teal.shade800 : Colors.white,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: _inputMode == 'barcode' ? Colors.teal.shade800 : Colors.grey.shade300),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(Icons.qr_code_2, size: 16, color: _inputMode == 'barcode' ? Colors.white : Colors.black87),
                              const SizedBox(width: 4),
                              Flexible(
                                child: Text(
                                  'Barcode (Ghasa)',
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.bold,
                                    color: _inputMode == 'barcode' ? Colors.white : Colors.black87,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: InkWell(
                        onTap: () {
                          setState(() {
                            _inputMode = 'name';
                            _nameSearchFocusNode.requestFocus();
                          });
                        },
                        child: Container(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          decoration: BoxDecoration(
                            color: _inputMode == 'name' ? Colors.teal.shade800 : Colors.white,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: _inputMode == 'name' ? Colors.teal.shade800 : Colors.grey.shade300),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              Icon(Icons.search, size: 16, color: _inputMode == 'name' ? Colors.white : Colors.black87),
                              const SizedBox(width: 4),
                              Flexible(
                                child: Text(
                                  'Search (Fata Packet)',
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    fontSize: 11,
                                    fontWeight: FontWeight.bold,
                                    color: _inputMode == 'name' ? Colors.white : Colors.black87,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),

                // MODE 1: TYPE BARCODE (GHASA HUA BARCODE SCENARIO)
                if (_inputMode == 'barcode') ...[
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _barcodeInputController,
                          focusNode: _barcodeFocusNode,
                          keyboardType: TextInputType.text,
                          decoration: InputDecoration(
                            hintText: 'Enter barcode digits (e.g. 8901058852399)...',
                            prefixIcon: const Icon(Icons.barcode_reader, size: 18),
                            isDense: true,
                            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                          ),
                          onSubmitted: (value) {
                            _handleManualBarcode(value);
                          },
                        ),
                      ),
                      const SizedBox(width: 8),
                      ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                          backgroundColor: Colors.teal.shade700,
                          foregroundColor: Colors.white,
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                        ),
                        icon: const Icon(Icons.add, size: 16),
                        label: const Text('Add', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                        onPressed: () {
                          _handleManualBarcode(_barcodeInputController.text);
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 3),
                  const Text(
                    '💡 Ghasa hua barcode? Type the printed numbers below the barcode.',
                    style: TextStyle(fontSize: 10, color: Colors.blueGrey),
                  ),
                ],

                // MODE 2: SEARCH PRODUCT NAME (FATA PACKET / MISSING BARCODE SCENARIO)
                if (_inputMode == 'name') ...[
                  TextField(
                    controller: _nameSearchController,
                    focusNode: _nameSearchFocusNode,
                    decoration: InputDecoration(
                      hintText: 'Type product name (e.g. Sugar, Atta, Rice, Oil)...',
                      prefixIcon: const Icon(Icons.search, size: 18),
                      suffixIcon: _isSearchingName
                          ? const Padding(
                              padding: EdgeInsets.all(10),
                              child: SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2)),
                            )
                          : (_nameSearchController.text.isNotEmpty
                              ? IconButton(
                                  icon: const Icon(Icons.clear, size: 16),
                                  onPressed: () {
                                    _nameSearchController.clear();
                                    _onNameSearchChanged('');
                                  },
                                )
                              : null),
                      isDense: true,
                      contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                      border: OutlineInputBorder(borderRadius: BorderRadius.circular(8)),
                    ),
                    onChanged: _onNameSearchChanged,
                  ),
                  const SizedBox(height: 3),
                  const Text(
                    '💡 Fata packet / missing barcode? Type item name to pick from store inventory.',
                    style: TextStyle(fontSize: 10, color: Colors.blueGrey),
                  ),

                  // Live Search Results Dropdown/Card
                  if (_nameSearchResults.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Container(
                      constraints: const BoxConstraints(maxHeight: 180),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: Colors.teal.shade300),
                        boxShadow: [
                          BoxShadow(color: Colors.black.withOpacity(0.06), blurRadius: 4, offset: const Offset(0, 2)),
                        ],
                      ),
                      child: ListView.separated(
                        shrinkWrap: true,
                        itemCount: _nameSearchResults.length,
                        separatorBuilder: (_, __) => const Divider(height: 1),
                        itemBuilder: (ctx, i) {
                          final prod = _nameSearchResults[i];
                          return ListTile(
                            dense: true,
                            contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 0),
                            title: Text(
                              prod.name,
                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                            subtitle: Text(
                              'Stock: ${prod.stockQuantity.toInt()} ${prod.unit} • ₹${prod.effectiveSellingPrice.toStringAsFixed(2)}',
                              style: TextStyle(fontSize: 11, color: Colors.teal.shade800, fontWeight: FontWeight.bold),
                            ),
                            trailing: ElevatedButton(
                              style: ElevatedButton.styleFrom(
                                backgroundColor: Colors.teal.shade700,
                                foregroundColor: Colors.white,
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                visualDensity: VisualDensity.compact,
                              ),
                              child: const Text('+ Add', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11)),
                              onPressed: () {
                                _addProductToCart(prod);
                                HapticFeedback.selectionClick();
                              },
                            ),
                            onTap: () {
                              _addProductToCart(prod);
                              HapticFeedback.selectionClick();
                            },
                          );
                        },
                      ),
                    ),
                  ],
                ],
              ],
            ),
          ),

          const Divider(height: 1),

          // 3. Cart Items Header
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(
                  'Cart Items (${_cartItems.length})',
                  style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                ),
                if (_cartItems.isNotEmpty)
                  InkWell(
                    onTap: () => setState(() => _cartItems.clear()),
                    child: const Text('Clear All', style: TextStyle(color: Colors.red, fontSize: 13, fontWeight: FontWeight.bold)),
                  ),
              ],
            ),
          ),

          // 4. Cart Items List
          Expanded(
            child: _cartItems.isEmpty
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(Icons.qr_code_scanner, size: 60, color: Colors.grey.shade400),
                        const SizedBox(height: 10),
                        const Text('Scan product sticker or use barcode machine', style: TextStyle(color: Colors.grey)),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          icon: const Icon(Icons.search),
                          label: const Text('Add Loose Items (Sugar, Rice, Dal)'),
                          onPressed: _showManualSearchDialog,
                        ),
                      ],
                    ),
                  )
                : ListView.separated(
                    itemCount: _cartItems.length,
                    separatorBuilder: (_, __) => const Divider(height: 1),
                    itemBuilder: (ctx, index) {
                      final item = _cartItems[index];
                      final hasCustomDiscount = item.mrpPrice > 0 && item.sellingPrice < item.mrpPrice - 0.001;
                      return ListTile(
                        dense: true,
                        onTap: () => _showEditCartItemPriceDialog(index),
                        title: Text(item.productName, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                        subtitle: Padding(
                          padding: const EdgeInsets.only(top: 2),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(
                                  color: hasCustomDiscount ? Colors.orange.shade50 : Colors.teal.shade50,
                                  borderRadius: BorderRadius.circular(5),
                                  border: Border.all(
                                    color: hasCustomDiscount ? Colors.orange.shade300 : Colors.teal.shade200,
                                  ),
                                ),
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text(
                                      'Rate: ₹${item.sellingPrice.toStringAsFixed(2)} / ${item.unit}',
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.bold,
                                        color: hasCustomDiscount ? Colors.deepOrange.shade900 : Colors.teal.shade900,
                                      ),
                                    ),
                                    const SizedBox(width: 4),
                                    Icon(
                                      Icons.edit,
                                      size: 12,
                                      color: hasCustomDiscount ? Colors.deepOrange.shade700 : Colors.teal.shade700,
                                    ),
                                  ],
                                ),
                              ),
                              if (hasCustomDiscount) ...[
                                const SizedBox(width: 6),
                                Text(
                                  '₹${item.mrpPrice.toStringAsFixed(0)}',
                                  style: TextStyle(
                                    fontSize: 11,
                                    color: Colors.grey.shade600,
                                    decoration: TextDecoration.lineThrough,
                                  ),
                                ),
                              ],
                            ],
                          ),
                        ),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            IconButton(
                              icon: const Icon(Icons.remove_circle_outline, color: Colors.red, size: 20),
                              onPressed: () => _updateQuantity(index, item.quantity - 1),
                            ),
                            Text(
                              '${item.quantity % 1 == 0 ? item.quantity.toInt() : item.quantity}',
                              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                            ),
                            IconButton(
                              icon: const Icon(Icons.add_circle_outline, color: Colors.green, size: 20),
                              onPressed: () => _updateQuantity(index, item.quantity + 1),
                            ),
                            const SizedBox(width: 8),
                            SizedBox(
                              width: 70,
                              child: Text(
                                '₹${item.subtotal.toStringAsFixed(1)}',
                                style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                                textAlign: TextAlign.right,
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),

          // 5. Bottom Total, Thumb Scan Trigger & Checkout Bar
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: Colors.white,
              boxShadow: [
                BoxShadow(color: Colors.black.withOpacity(0.08), blurRadius: 10, offset: const Offset(0, -3)),
              ],
            ),
            child: SafeArea(
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        const Text('Total Bill:', style: TextStyle(fontSize: 11, color: Colors.grey)),
                        FittedBox(
                          fit: BoxFit.scaleDown,
                          alignment: Alignment.centerLeft,
                          child: Text(
                            '₹${_totalAmount.toStringAsFixed(2)}',
                            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: Colors.black),
                          ),
                        ),
                      ],
                    ),
                  ),
                  if (_isCameraActive) ...[
                    const SizedBox(width: 8),
                    HoldToScanButton(
                      isPressed: _isScanHeld,
                      onPressedChanged: (pressed) => setState(() => _isScanHeld = pressed),
                      idleLabel: 'Scan',
                      activeLabel: 'Scanning',
                    ),
                  ],
                  const SizedBox(width: 8),
                  FilledButton.icon(
                    icon: const Icon(Icons.check_circle_outline, size: 18),
                    label: const Text('DONE', style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.bold)),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                      backgroundColor: Colors.teal.shade800,
                    ),
                    onPressed: _cartItems.isEmpty ? null : _showCheckoutDialog,
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    ),
  );
}
}
