import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/salon_models.dart';
import '../theme/app_theme.dart';
import 'backup_service.dart';
import 'trial_service.dart';

class SalonRepository extends ChangeNotifier {
  static const String _storageKey = 'aura_salon_pro_state_v2';

  bool useCloudApi = false;
  String serverUrl = 'http://10.0.2.2:8000';
  String? _token;

  UserAccount? currentUser;
  late SalonConfig salon;
  TrialStatus? trialStatus;

  List<UserAccount> _users = [];
  List<ServiceItem> _services = [];
  List<CustomerRecord> _customers = [];
  List<PreBookingItem> _preBookings = [];
  List<InventoryProduct> _inventory = [];
  List<InventoryLogEntry> _inventoryLogs = [];
  List<StockRequisitionItem> _stockRequests = [];
  List<BillSummaryRecord> _bills = [];
  List<ReminderItem> _reminders = [];
  List<OfferCampaignModel> _offers = [];

  bool _initialized = false;
  bool get isInitialized => _initialized;

  Future<void> init() async {
    if (_initialized) return;
    final prefs = await SharedPreferences.getInstance();
    useCloudApi = prefs.getBool('use_cloud_api') ?? false;
    serverUrl = prefs.getString('server_url') ?? 'http://10.0.2.2:8000';
    final raw = prefs.getString(_storageKey);
    if (raw != null) {
      try {
        _loadFromMap(jsonDecode(raw));
      } catch (_) {
        _seedLocalDemoData();
        await _saveLocalState();
      }
    } else {
      // Auto-reconnect from pre-update safety backup if fresh startup finds no local state
      final backupSnapshot = await BackupService.instance.readLatestBackupSnapshot();
      if (backupSnapshot != null) {
        _loadFromMap(backupSnapshot);
        await _saveLocalState();
      } else {
        _seedLocalDemoData();
        await _saveLocalState();
      }
    }
    trialStatus = await TrialService.getTrialStatus();
    _initialized = true;
    notifyListeners();
  }

  Future<void> refreshTrialStatus() async {
    trialStatus = await TrialService.getTrialStatus();
    notifyListeners();
  }

  Map<String, dynamic> exportDatabaseSnapshot() => {
        'salon': salon.toJson(),
        'users': _users.map((e) => e.toJson()).toList(),
        'services': _services.map((e) => e.toJson()).toList(),
        'customers': _customers.map((e) => e.toJson()).toList(),
        'pre_bookings': _preBookings.map((e) => e.toJson()).toList(),
        'inventory': _inventory.map((e) => e.toJson()).toList(),
        'inventory_logs': _inventoryLogs.map((e) => e.toJson()).toList(),
        'stock_requests': _stockRequests.map((e) => e.toJson()).toList(),
        'bills': _bills.map((e) => e.toJson()).toList(),
        'reminders': _reminders.map((e) => e.toJson()).toList(),
        'offers': _offers.map((e) => e.toJson()).toList(),
      };

  Future<void> importDatabaseSnapshot(Map<String, dynamic> snapshot) async {
    _loadFromMap(snapshot);
    await _saveLocalState();
    notifyListeners();
  }

  Future<void> setConnectionMode({required bool cloud, required String url}) async {
    useCloudApi = cloud;
    serverUrl = url.trim().replaceAll(RegExp(r'/$'), '');
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('use_cloud_api', useCloudApi);
    await prefs.setString('server_url', serverUrl);
    notifyListeners();
  }

  Future<void> resetDemoData() async {
    _seedLocalDemoData();
    await _saveLocalState();
    notifyListeners();
  }

  /// Removes all sample/dummy customers, visits, pre-bookings, reminders, offers, and logs
  /// so the client can start using the app with real salon data cleanly.
  Future<void> clearDummyData({bool clearCatalogAndStaff = false}) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/admin/clear-demo-data', {'clear_catalog_and_staff': clearCatalogAndStaff});
      notifyListeners();
      return;
    }
    _customers.clear();
    _preBookings.clear();
    _bills.clear();
    _reminders.clear();
    _offers.clear();
    _inventoryLogs.clear();
    _stockRequests.clear();
    if (clearCatalogAndStaff) {
      _users.removeWhere((u) => u.role != 'owner');
      for (final item in _inventory) {
        item.stockQty = 0;
      }
    }
    await _saveLocalState();
    notifyListeners();
  }

  // ---------------- WHATSAPP & UPI HELPERS ---------------- #

  static String normalizeIndianPhone(String phone) {
    final digits = phone.replaceAll(RegExp(r'\D'), '');
    if (digits.length == 10) return '91$digits';
    return digits;
  }

  static String buildWhatsAppUrl(String phone, String message) {
    final norm = normalizeIndianPhone(phone);
    return 'https://wa.me/$norm?text=${Uri.encodeComponent(message)}';
  }

  static String buildUpiUri(SalonConfig salon, double amount, String billNo) {
    if (amount <= 0) return '';
    return 'upi://pay?pa=${Uri.encodeComponent(salon.upiId)}'
        '&pn=${Uri.encodeComponent(salon.name)}'
        '&am=${amount.toStringAsFixed(2)}'
        '&tn=${Uri.encodeComponent('Bill $billNo')}'
        '&cu=INR';
  }

  static Future<bool> openWhatsAppChat(BuildContext context, String phone, String message) async {
    final url = buildWhatsAppUrl(phone, message);
    final uri = Uri.parse(url);
    await Clipboard.setData(ClipboardData(text: message));
    try {
      final launched = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!launched && context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('WhatsApp not detected — message copied to clipboard!'),
            backgroundColor: AppColors.amber,
          ),
        );
      }
      return launched;
    } catch (_) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not open WhatsApp app. Message copied to clipboard!'),
            backgroundColor: AppColors.amber,
          ),
        );
      }
      return false;
    }
  }

  // ---------------- AUTH ---------------- #

  Future<void> login(String username, String password) async {
    if (useCloudApi) {
      final res = await _post('/auth/login', {'username': username.trim(), 'password': password}, auth: false);
      _token = res['access_token'];
      currentUser = UserAccount.fromJson(res['user']);
      salon = SalonConfig.fromJson(res['salon']);
      notifyListeners();
      return;
    }

    final uname = username.trim().toLowerCase();
    final found = _users.where((u) => u.username.toLowerCase() == uname).firstOrNull;
    if (found == null || (found.demoPassword ?? '') != password) {
      throw Exception('Invalid username or password');
    }
    if (!found.isActive) {
      throw Exception('Account has been disabled by the Owner');
    }
    currentUser = found;
    notifyListeners();
  }

  void logout() {
    currentUser = null;
    _token = null;
    notifyListeners();
  }

  // ---------------- SALON CONFIG ---------------- #

  Future<void> updateSalonConfig({
    String? name,
    String? tagline,
    String? ownerName,
    String? phone,
    String? upiId,
    String? address,
    String? gstNumber,
    String? whatsappMode,
  }) async {
    _assertOwner();
    if (useCloudApi) {
      final body = <String, dynamic>{};
      if (name != null) body['name'] = name;
      if (tagline != null) body['tagline'] = tagline;
      if (ownerName != null) body['owner_name'] = ownerName;
      if (phone != null) body['phone'] = phone;
      if (upiId != null) body['upi_id'] = upiId;
      if (address != null) body['address'] = address;
      if (gstNumber != null) body['gst_number'] = gstNumber;
      if (whatsappMode != null) body['whatsapp_mode'] = whatsappMode;
      final res = await _patch('/salon', body);
      salon = SalonConfig.fromJson(res);
      notifyListeners();
      return;
    }

    if (name != null) salon.name = name;
    if (tagline != null) salon.tagline = tagline;
    if (ownerName != null) salon.ownerName = ownerName;
    if (phone != null) salon.phone = phone;
    if (upiId != null) salon.upiId = upiId;
    if (address != null) salon.address = address;
    if (gstNumber != null) salon.gstNumber = gstNumber;
    if (whatsappMode != null) salon.whatsappMode = whatsappMode;
    await _saveLocalState();
    notifyListeners();
  }

  // ---------------- SERVICES ---------------- #

  Future<List<ServiceItem>> getServices({bool includeInactive = false}) async {
    if (useCloudApi) {
      final res = await _get('/services?include_inactive=$includeInactive');
      return (res as List).map((e) => ServiceItem.fromJson(e)).toList();
    }
    return _services.where((s) => includeInactive || s.isActive).toList();
  }

  Future<void> saveService({
    int? id,
    required String name,
    required String category,
    required double price,
    required int durationMins,
    required bool reminderEnabled,
    required int reminderDays,
    required String followUpService,
    required String reminderTemplate,
    bool isActive = true,
  }) async {
    _assertOwner();
    if (useCloudApi) {
      final body = {
        'name': name,
        'category': category,
        'price': price,
        'duration_mins': durationMins,
        'reminder_enabled': reminderEnabled,
        'reminder_days': reminderDays,
        'follow_up_service': followUpService,
        'reminder_template': reminderTemplate,
        'is_active': isActive,
      };
      if (id == null) {
        await _post('/services', body);
      } else {
        await _patch('/services/$id', body);
      }
      notifyListeners();
      return;
    }

    if (id == null) {
      final nextId = _services.isEmpty ? 1 : _services.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
      _services.add(
        ServiceItem(
          id: nextId,
          name: name,
          category: category,
          price: price,
          durationMins: durationMins,
          reminderEnabled: reminderEnabled,
          reminderDays: reminderDays,
          followUpService: followUpService.isEmpty ? name : followUpService,
          reminderTemplate: reminderTemplate,
          isActive: isActive,
        ),
      );
    } else {
      final idx = _services.indexWhere((s) => s.id == id);
      if (idx != -1) {
        final s = _services[idx];
        s.name = name;
        s.category = category;
        s.price = price;
        s.durationMins = durationMins;
        s.reminderEnabled = reminderEnabled;
        s.reminderDays = reminderDays;
        s.followUpService = followUpService.isEmpty ? name : followUpService;
        s.reminderTemplate = reminderTemplate;
        s.isActive = isActive;
      }
    }
    await _saveLocalState();
    notifyListeners();
  }

  // ---------------- CUSTOMERS & PRIVACY ---------------- #

  Future<List<CustomerRecord>> getCustomersDirectory() async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/customers');
      return (res as List).map((e) => CustomerRecord.fromJson(e)).toList();
    }
    final list = [..._customers];
    list.sort((a, b) => (b.lastVisitAt ?? DateTime(2020)).compareTo(a.lastVisitAt ?? DateTime(2020)));
    return list;
  }

  Future<CustomerRecord?> lookupCustomerByPhone(String phone) async {
    if (currentUser?.hideCustomerDetails ?? true) {
      return null;
    }
    final digits = phone.replaceAll(RegExp(r'\D'), '');
    if (digits.length < 10) return null;
    final last10 = digits.substring(digits.length - 10);

    if (useCloudApi) {
      final res = await _get('/customers/lookup?phone=$last10');
      if (res['found'] == true) return CustomerRecord.fromJson(res['customer']);
      return null;
    }
    return _customers.where((e) => e.phone.endsWith(last10)).firstOrNull;
  }

  // ---------------- WHATSAPP PRE-BOOKINGS (OWNER ONLY) ---------------- #

  Future<List<PreBookingItem>> getPreBookings() async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/pre-bookings');
      return (res as List).map((e) => PreBookingItem.fromJson(e)).toList();
    }
    return [..._preBookings];
  }

  Future<void> createPreBooking({
    required String customerName,
    required String customerPhone,
    required String scheduledAt,
    required List<ServiceItem> services,
    double advancePaid = 0,
    String notes = '',
  }) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/pre-bookings', {
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'scheduled_at': scheduledAt,
        'service_ids': services.map((e) => e.id).toList(),
        'advance_paid': advancePaid,
        'notes': notes,
      });
      notifyListeners();
      return;
    }
    final nextId = _preBookings.isEmpty ? 1 : _preBookings.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    final digits = customerPhone.replaceAll(RegExp(r'\D'), '');
    final last10 = digits.length >= 10 ? digits.substring(digits.length - 10) : digits;
    final est = services.fold<double>(0, (s, e) => s + e.price);
    final srvNames = services.map((e) => e.name).toList();
    final msg = 'Hi $customerName! Your WhatsApp pre-booking at ${salon.name} for $scheduledAt (${srvNames.join(', ')}) is CONFIRMED. See you soon!';
    _preBookings.insert(
      0,
      PreBookingItem(
        id: nextId,
        customerName: customerName.trim(),
        customerPhone: last10,
        scheduledAt: scheduledAt.trim(),
        serviceIds: services.map((e) => e.id).toList(),
        serviceNames: srvNames,
        estimatedTotal: est,
        advancePaid: advancePaid,
        status: 'confirmed',
        notes: notes.trim(),
        whatsappConfirmUrl: buildWhatsAppUrl(last10, msg),
      ),
    );
    await _saveLocalState();
    notifyListeners();
  }

  Future<BillSummaryRecord> checkInPreBooking(
    PreBookingItem pb, {
    int? technicianId,
    String paymentTiming = 'after_service',
  }) async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _post('/pre-bookings/${pb.id}/check-in', {
        'assigned_technician_id': technicianId,
        'payment_timing': paymentTiming,
      });
      notifyListeners();
      return BillSummaryRecord.fromJson(res);
    }

    final chosenServices = _services.where((s) => pb.serviceIds.contains(s.id)).toList();
    final bill = await createVisit(
      customerName: pb.customerName,
      customerPhone: pb.customerPhone,
      technicianId: technicianId,
      items: chosenServices.map((s) => BillCartItem(itemType: 'service', service: s)).toList(),
      discountAmount: 0,
      paymentTiming: paymentTiming,
      payNow: pb.advancePaid > 0,
      paymentMode: pb.advancePaid > 0 ? 'upi' : 'pending',
      cashPaid: 0,
      advanceUpi: pb.advancePaid,
    );
    pb.status = 'checked_in';
    await _saveLocalState();
    notifyListeners();
    return bill;
  }

  // ---------------- INVENTORY + LEDGER + RECONCILIATION + STAFF DAILY REQUESTS ---------------- #

  Future<List<InventoryProduct>> getInventory() async {
    _assertPerm('can_view_inventory');
    if (useCloudApi) {
      final res = await _get('/inventory');
      return (res as List).map((e) => InventoryProduct.fromJson(e)).toList();
    }
    final isOwner = currentUser?.isOwner ?? false;
    final list = _inventory
        .map(
          (i) => InventoryProduct(
            id: i.id,
            name: i.name,
            brand: i.brand,
            category: i.category,
            unit: i.unit,
            stockQty: i.stockQty,
            minStockAlert: i.minStockAlert,
            purchasePrice: isOwner ? i.purchasePrice : null,
            sellingPrice: i.sellingPrice,
            supplierName: isOwner ? i.supplierName : null,
            lastRestockedAt: isOwner ? i.lastRestockedAt : null,
            lastReconciledAt: isOwner ? i.lastReconciledAt : null,
            isRetail: i.isRetail,
          ),
        )
        .toList();
    list.sort((a, b) => a.stockQty.compareTo(b.stockQty));
    return list;
  }

  Future<void> addInventoryProduct({
    required String name,
    required String brand,
    required String category,
    required String unit,
    required double stockQty,
    required double minStockAlert,
    required double purchasePrice,
    required double sellingPrice,
    required String supplierName,
    required bool isRetail,
  }) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/inventory', {
        'name': name,
        'brand': brand,
        'category': category,
        'unit': unit,
        'stock_qty': stockQty,
        'min_stock_alert': minStockAlert,
        'purchase_price': purchasePrice,
        'selling_price': sellingPrice,
        'supplier_name': supplierName,
        'is_retail': isRetail,
      });
      notifyListeners();
      return;
    }

    final nextId = _inventory.isEmpty ? 1 : _inventory.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    final now = DateTime.now();
    final prod = InventoryProduct(
      id: nextId,
      name: name,
      brand: brand,
      category: category,
      unit: unit,
      stockQty: stockQty,
      minStockAlert: minStockAlert,
      purchasePrice: purchasePrice,
      sellingPrice: sellingPrice,
      supplierName: supplierName,
      lastRestockedAt: stockQty > 0 ? now : null,
      isRetail: isRetail,
    );
    _inventory.add(prod);
    if (stockQty > 0) {
      _addLocalLog(prod, 'stock_in', stockQty, supplierName, 'OPENING', 'Initial stock added');
    }
    await _saveLocalState();
    notifyListeners();
  }

  Future<List<InventoryLogEntry>> getInventoryLogs() async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/inventory/logs');
      return (res as List).map((e) => InventoryLogEntry.fromJson(e)).toList();
    }
    return [..._inventoryLogs];
  }

  Future<void> restockInventory(int itemId, double qty, {String supplier = '', String refNo = '', String note = ''}) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/inventory/$itemId/restock', {'qty': qty, 'supplier_name': supplier, 'reference_no': refNo, 'note': note});
      notifyListeners();
      return;
    }
    final item = _inventory.where((e) => e.id == itemId).firstOrNull;
    if (item != null) {
      item.stockQty += qty;
      item.lastRestockedAt = DateTime.now();
      if (supplier.isNotEmpty) item.supplierName = supplier;
      _addLocalLog(item, 'stock_in', qty, supplier.isNotEmpty ? supplier : (item.supplierName ?? 'Supplier'), refNo.isNotEmpty ? refNo : 'PURCHASE', note.isNotEmpty ? note : 'Stock received');
      await _saveLocalState();
      notifyListeners();
    }
  }

  Future<void> reissueInventory(int itemId, double qty, {required String issuedTo, String note = ''}) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/inventory/$itemId/reissue', {'qty': qty, 'issued_to': issuedTo, 'note': note});
      notifyListeners();
      return;
    }
    final item = _inventory.where((e) => e.id == itemId).firstOrNull;
    if (item != null) {
      if (item.stockQty < qty) throw Exception('Not enough stock to issue');
      item.stockQty -= qty;
      _addLocalLog(item, 'reissue', -qty, issuedTo, 'REISSUE', note.isNotEmpty ? note : 'Issued to $issuedTo');
      await _saveLocalState();
      notifyListeners();
    }
  }

  Future<double> reconcileInventory(int itemId, double physicalQty, {String note = 'Stock audit'}) async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _post('/inventory/$itemId/reconcile', {'physical_qty': physicalQty, 'note': note});
      notifyListeners();
      return (res['variance'] as num).toDouble();
    }
    final item = _inventory.where((e) => e.id == itemId).firstOrNull;
    if (item == null) return 0;
    final variance = physicalQty - item.stockQty;
    item.stockQty = physicalQty;
    item.lastReconciledAt = DateTime.now();
    _addLocalLog(item, 'reconcile', variance, 'Stock Audit', 'VAR ${variance >= 0 ? '+' : ''}${variance.toStringAsFixed(0)}', note);
    await _saveLocalState();
    notifyListeners();
    return variance;
  }

  void _addLocalLog(InventoryProduct item, String actionType, double change, String issuedTo, String refNo, String note) {
    final nextId = _inventoryLogs.isEmpty ? 1 : _inventoryLogs.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    _inventoryLogs.insert(
      0,
      InventoryLogEntry(
        id: nextId,
        itemId: item.id,
        itemName: item.name,
        actorName: currentUser?.name ?? 'Owner',
        actionType: actionType,
        changeQty: change,
        balanceAfter: item.stockQty,
        issuedTo: issuedTo,
        referenceNo: refNo,
        note: note,
        createdAt: DateTime.now(),
      ),
    );
  }

  Future<List<StockRequisitionItem>> getStockRequests() async {
    if (useCloudApi) {
      final res = await _get('/stock-requests');
      return (res as List).map((e) => StockRequisitionItem.fromJson(e)).toList();
    }
    if (currentUser?.isOwner ?? false) return [..._stockRequests];
    return _stockRequests.where((r) => r.requestedById == currentUser?.id).toList();
  }

  Future<String> createStockRequest({
    int? inventoryItemId,
    required String itemName,
    required double qty,
    String unit = 'pcs',
    String urgency = 'normal',
    String note = '',
  }) async {
    _assertPerm('can_request_stock');
    if (useCloudApi) {
      final res = await _post('/stock-requests', {
        'inventory_item_id': inventoryItemId,
        'item_name': itemName,
        'requested_qty': qty,
        'unit': unit,
        'urgency': urgency,
        'note': note,
      });
      notifyListeners();
      return res['admin_whatsapp_url'] ?? '';
    }
    final nextId = _stockRequests.isEmpty ? 1 : _stockRequests.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    _stockRequests.insert(
      0,
      StockRequisitionItem(
        id: nextId,
        inventoryItemId: inventoryItemId,
        itemName: itemName.trim(),
        requestedQty: qty,
        unit: unit,
        urgency: urgency,
        requestedByName: currentUser!.name,
        requestedById: currentUser!.id,
        note: note.trim(),
        status: 'pending',
        createdAt: DateTime.now(),
      ),
    );
    await _saveLocalState();
    notifyListeners();
    final msg = '[Stock Issue Alert - ${salon.name}] ${currentUser!.name} requested ${qty.toStringAsFixed(0)} $unit of $itemName (${urgency.toUpperCase()}). Note: $note';
    return buildWhatsAppUrl(salon.phone, msg);
  }

  Future<void> resolveStockRequest(int reqId, {required String action, double? restockQty}) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/stock-requests/$reqId/resolve', {'action': action, if (restockQty != null) 'restock_qty': restockQty});
      notifyListeners();
      return;
    }
    final req = _stockRequests.where((r) => r.id == reqId).firstOrNull;
    if (req == null) return;
    if (action == 'approve_restock') {
      final q = restockQty ?? req.requestedQty;
      if (req.inventoryItemId != null) {
        await restockInventory(req.inventoryItemId!, q, refNo: 'REQ-${req.id}', note: 'Approved daily request from ${req.requestedByName}');
      }
      req.status = 'approved_restocked';
    } else if (action == 'mark_ordered') {
      req.status = 'ordered';
    } else {
      req.status = 'rejected';
    }
    await _saveLocalState();
    notifyListeners();
  }

  // ---------------- COMPLETE SALON VISIT & PAYMENT LIFECYCLE ---------------- #

  Future<BillSummaryRecord> createVisit({
    int? customerId,
    required String customerName,
    required String customerPhone,
    int? technicianId,
    required List<BillCartItem> items,
    required double discountAmount,
    required String paymentTiming, // before_service | after_service
    required bool payNow,
    required String paymentMode, // pending | cash | upi | split
    required double cashPaid,
    double advanceUpi = 0,
  }) async {
    _assertPerm('can_create_visit');
    if (discountAmount > 0) _assertPerm('can_apply_discount');

    if (useCloudApi) {
      final res = await _post('/bills', {
        if (customerId != null) 'customer_id': customerId,
        'customer_name': customerName,
        'customer_phone': customerPhone,
        'assigned_technician_id': technicianId,
        'items': items
            .map((line) => {
                  'item_type': line.itemType,
                  if (line.service != null) 'service_id': line.service!.id,
                  if (line.product != null) 'inventory_item_id': line.product!.id,
                  'quantity': line.quantity,
                })
            .toList(),
        'discount_amount': discountAmount,
        'payment_timing': paymentTiming,
        'pay_now': payNow,
        'payment_mode': paymentMode,
        'cash_paid': cashPaid,
      });
      notifyListeners();
      return BillSummaryRecord.fromJson(res);
    }

    final digits = customerPhone.replaceAll(RegExp(r'\D'), '');
    final last10 = digits.length >= 10 ? digits.substring(digits.length - 10) : digits;
    CustomerRecord? cust;
    if (customerId != null) cust = _customers.where((c) => c.id == customerId).firstOrNull;
    cust ??= _customers.where((c) => c.phone.endsWith(last10)).firstOrNull;
    if (cust == null) {
      final nextCid = _customers.isEmpty ? 1 : _customers.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
      cust = CustomerRecord(
        id: nextCid,
        name: customerName.trim().isEmpty ? 'Walk-in Guest' : customerName.trim(),
        phone: last10,
        whatsappOptIn: true,
      );
      _customers.add(cust);
    }

    double subtotal = 0;
    final lineDetails = <Map<String, dynamic>>[];
    for (final line in items) {
      if (line.itemType == 'product' && line.product != null) {
        final inv = _inventory.where((i) => i.id == line.product!.id).firstOrNull;
        if (inv != null) {
          if (inv.stockQty < line.quantity) throw Exception('Insufficient stock for ${inv.name}');
          inv.stockQty -= line.quantity;
          _addLocalLog(inv, 'retail_sale', -line.quantity.toDouble(), 'Customer Retail', 'POS', 'Sold during visit');
        }
      }
      subtotal += line.lineTotal;
      lineDetails.add({
        'item_type': line.itemType,
        'service_id': line.service?.id,
        'name': line.name,
        'category': line.category,
        'quantity': line.quantity,
        'line_total': line.lineTotal,
      });
    }

    final totalAmount = (subtotal - discountAmount).clamp(0.0, double.infinity);
    double actualCash = 0;
    double actualUpi = advanceUpi;
    String pStatus = 'pending';
    String pMode = paymentMode;

    if (payNow && paymentMode != 'pending') {
      if (paymentMode == 'cash') {
        actualCash = totalAmount;
        actualUpi = 0;
      } else if (paymentMode == 'upi') {
        actualCash = 0;
        actualUpi = totalAmount;
      } else {
        actualCash = cashPaid.clamp(0.0, totalAmount);
        actualUpi = (totalAmount - actualCash).clamp(0.0, totalAmount);
      }
      pStatus = 'paid';
    } else if (actualUpi > 0) {
      pStatus = actualUpi >= totalAmount ? 'paid' : 'partial';
    }

    final nextBillId = _bills.isEmpty ? 1 : _bills.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    final billNo = 'SAL-${1000 + nextBillId}';
    final tokenLabel = 'Token #${nextBillId.toString().padLeft(2, '0')}';
    final techUser = technicianId != null ? _users.where((u) => u.id == technicianId).firstOrNull : null;

    final record = BillSummaryRecord(
      id: nextBillId,
      billNumber: billNo,
      tokenLabel: tokenLabel,
      customerId: cust.id,
      customerName: cust.name,
      customerPhone: cust.phone,
      staffId: currentUser!.id,
      staffName: currentUser!.name,
      technicianId: technicianId,
      technicianName: techUser?.name ?? 'Unassigned',
      subtotal: subtotal,
      discountAmount: discountAmount,
      totalAmount: totalAmount,
      cashPaid: actualCash,
      upiPaid: actualUpi,
      paymentMode: pMode,
      paymentStatus: pStatus,
      visitStatus: 'in_service',
      paymentTiming: paymentTiming,
      upiQrUri: buildUpiUri(salon, (totalAmount - actualCash - actualUpi).clamp(0, totalAmount), billNo),
      itemNames: items.map((e) => e.name).toList(),
      lineDetails: lineDetails,
      thankYouMessage: _buildThankYouText(cust.name, billNo, totalAmount, actualCash, actualUpi, items.map((e) => e.name).toList()),
      thankYouWhatsappUrl: buildWhatsAppUrl(cust.phone, _buildThankYouText(cust.name, billNo, totalAmount, actualCash, actualUpi, items.map((e) => e.name).toList())),
      createdAt: DateTime.now(),
    );
    _bills.insert(0, record);
    await _saveLocalState();
    notifyListeners();
    return _privacySafeBill(record);
  }

  Future<BillSummaryRecord> collectPaymentForVisit(
    int billId, {
    required String paymentMode,
    required double cashPaid,
    double? discountAmount,
  }) async {
    _assertPerm('can_collect_payment');
    if (useCloudApi) {
      final res = await _post('/bills/$billId/pay', {
        'payment_mode': paymentMode,
        'cash_paid': cashPaid,
        if (discountAmount != null) 'discount_amount': discountAmount,
      });
      notifyListeners();
      return BillSummaryRecord.fromJson(res);
    }

    final bill = _bills.where((b) => b.id == billId).firstOrNull;
    if (bill == null) throw Exception('Visit not found');
    if (discountAmount != null && discountAmount != bill.discountAmount) {
      _assertPerm('can_apply_discount');
      bill.discountAmount = discountAmount;
      bill.totalAmount = (bill.subtotal - discountAmount).clamp(0, double.infinity);
    }
    if (paymentMode == 'cash') {
      bill.cashPaid = bill.totalAmount;
      bill.upiPaid = 0;
    } else if (paymentMode == 'upi') {
      bill.cashPaid = 0;
      bill.upiPaid = bill.totalAmount;
    } else {
      bill.cashPaid = cashPaid.clamp(0, bill.totalAmount);
      bill.upiPaid = (bill.totalAmount - bill.cashPaid).clamp(0, bill.totalAmount);
    }
    bill.paymentMode = paymentMode;
    bill.paymentStatus = 'paid';
    bill.thankYouMessage = _buildThankYouText(bill.customerName, bill.billNumber, bill.totalAmount, bill.cashPaid, bill.upiPaid, bill.itemNames);
    bill.thankYouWhatsappUrl = buildWhatsAppUrl(bill.customerPhone, bill.thankYouMessage);
    await _saveLocalState();
    notifyListeners();
    return _privacySafeBill(bill);
  }

  Future<BillSummaryRecord> updateVisitStatus(int billId, String newStatus) async {
    if (useCloudApi) {
      final res = await _patch('/bills/$billId/visit-status', {'visit_status': newStatus});
      notifyListeners();
      return BillSummaryRecord.fromJson(res);
    }

    final bill = _bills.where((b) => b.id == billId).firstOrNull;
    if (bill == null) throw Exception('Visit not found');
    if (newStatus == 'completed' && !bill.isPaid) {
      throw Exception('Complete payment before closing visit');
    }
    bill.visitStatus = newStatus;
    if (newStatus == 'completed') {
      final cust = _customers.where((c) => c.id == bill.customerId).firstOrNull;
      if (cust != null) {
        cust.totalVisits += 1;
        cust.totalSpent += bill.totalAmount;
        cust.lastVisitAt = DateTime.now();
        _scheduleLocalReminders(bill, cust);
      }
    }
    await _saveLocalState();
    notifyListeners();
    return _privacySafeBill(bill);
  }

  void _scheduleLocalReminders(BillSummaryRecord bill, CustomerRecord cust) {
    final now = DateTime.now();
    final todayStr = DateFormat('yyyy-MM-dd').format(now);
    for (final ld in bill.lineDetails) {
      final sid = ld['service_id'];
      if (sid == null) continue;
      final srv = _services.where((s) => s.id == sid).firstOrNull;
      if (srv == null || !srv.reminderEnabled || srv.reminderDays <= 0) continue;
      for (final r in _reminders) {
        if (r.customerId == cust.id && r.serviceId == srv.id && r.status == 'pending') {
          r.status = 'rescheduled';
        }
      }
      final dueDate = now.add(Duration(days: srv.reminderDays));
      final follow = srv.followUpService.isEmpty ? srv.name : srv.followUpService;
      final msg = srv.reminderTemplate
          .replaceAll('{customer_name}', cust.name)
          .replaceAll('{days}', '${srv.reminderDays}')
          .replaceAll('{service_name}', srv.name)
          .replaceAll('{salon_name}', salon.name)
          .replaceAll('{follow_up_service}', follow);
      final nextRid = _reminders.isEmpty ? 1 : _reminders.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
      _reminders.add(
        ReminderItem(
          id: nextRid,
          customerId: cust.id,
          serviceId: srv.id,
          customerName: cust.name,
          customerPhone: cust.phone,
          serviceName: srv.name,
          followUpService: follow,
          reminderDays: srv.reminderDays,
          serviceDate: todayStr,
          dueDate: DateFormat('yyyy-MM-dd').format(dueDate),
          daysOverdue: -srv.reminderDays,
          messageText: msg,
          whatsappUrl: buildWhatsAppUrl(cust.phone, msg),
          status: 'pending',
        ),
      );
    }
  }

  Future<List<BillSummaryRecord>> getBills({String? visitStatus}) async {
    if (useCloudApi) {
      final q = visitStatus != null ? '?visit_status=$visitStatus' : '';
      final res = await _get('/bills$q');
      return (res as List).map((e) => BillSummaryRecord.fromJson(e)).toList();
    }

    final isOwner = currentUser?.isOwner ?? false;
    return _bills.where((b) {
      if (!isOwner && b.technicianId != currentUser!.id && b.staffId != currentUser!.id) return false;
      if (visitStatus == 'active') return b.visitStatus != 'completed';
      if (visitStatus != null) return b.visitStatus == visitStatus;
      return true;
    }).map(_privacySafeBill).toList();
  }

  BillSummaryRecord _privacySafeBill(BillSummaryRecord b) {
    final hideCust = currentUser?.hideCustomerDetails ?? true;
    return BillSummaryRecord(
      id: b.id,
      billNumber: b.billNumber,
      tokenLabel: b.tokenLabel,
      customerId: b.customerId,
      customerName: hideCust ? 'Guest (${b.tokenLabel})' : b.customerName,
      customerPhone: hideCust ? '' : b.customerPhone,
      staffId: b.staffId,
      staffName: b.staffName,
      technicianId: b.technicianId,
      technicianName: b.technicianName,
      subtotal: b.subtotal,
      discountAmount: b.discountAmount,
      totalAmount: b.totalAmount,
      cashPaid: b.cashPaid,
      upiPaid: b.upiPaid,
      paymentMode: b.paymentMode,
      paymentStatus: b.paymentStatus,
      visitStatus: b.visitStatus,
      paymentTiming: b.paymentTiming,
      upiQrUri: b.upiQrUri,
      itemNames: b.itemNames,
      lineDetails: b.lineDetails,
      thankYouMessage: hideCust ? '' : b.thankYouMessage,
      thankYouWhatsappUrl: hideCust ? '' : b.thankYouWhatsappUrl,
      createdAt: b.createdAt,
    );
  }

  String _buildThankYouText(String name, String billNo, double total, double cash, double upi, List<String> items) {
    return 'Thank you $name for visiting ${salon.name}! '
        'Bill #$billNo: Rs.${total.round()} (${items.join(', ')}). '
        'Paid Cash Rs.${cash.round()} & UPI Rs.${upi.round()}. See you again soon!';
  }

  // ---------------- REMINDERS & OFFERS ---------------- #

  Future<List<ReminderItem>> getReminders({String bucket = 'all'}) async {
    _assertPerm('can_send_reminders');
    if (useCloudApi) {
      final res = await _get('/reminders?bucket=$bucket');
      return (res as List).map((e) => ReminderItem.fromJson(e)).toList();
    }

    final today = DateTime.now();
    final todayDate = DateTime(today.year, today.month, today.day);
    final hideCust = currentUser?.hideCustomerDetails ?? true;
    final output = <ReminderItem>[];

    for (final r in _reminders) {
      if (r.status == 'rescheduled' || r.status == 'skipped') continue;
      final due = DateTime.tryParse(r.dueDate) ?? todayDate;
      final dueOnly = DateTime(due.year, due.month, due.day);
      final diffDays = todayDate.difference(dueOnly).inDays;

      if (bucket == 'due_today' && !(r.status == 'pending' && diffDays == 0)) continue;
      if (bucket == 'overdue' && !(r.status == 'pending' && diffDays > 0)) continue;
      if (bucket == 'upcoming' && !(r.status == 'pending' && diffDays < 0)) continue;
      if (bucket == 'sent' && r.status != 'sent') continue;

      final cust = _customers.where((c) => c.id == r.customerId).firstOrNull;
      final rawPhone = cust?.phone ?? r.customerPhone;
      output.add(
        ReminderItem(
          id: r.id,
          customerId: r.customerId,
          serviceId: r.serviceId,
          customerName: hideCust ? 'Guest' : r.customerName,
          customerPhone: hideCust ? '' : rawPhone,
          serviceName: r.serviceName,
          followUpService: r.followUpService,
          reminderDays: r.reminderDays,
          serviceDate: r.serviceDate,
          dueDate: r.dueDate,
          daysOverdue: diffDays,
          messageText: r.messageText,
          whatsappUrl: hideCust ? '' : buildWhatsAppUrl(rawPhone, r.messageText),
          status: r.status,
          sentAt: r.sentAt,
        ),
      );
    }
    output.sort((a, b) => a.dueDate.compareTo(b.dueDate));
    return output;
  }

  String getRawCustomerPhoneForReminder(ReminderItem r) {
    if (currentUser?.hideCustomerDetails ?? true) return '';
    final cust = _customers.where((c) => c.id == r.customerId).firstOrNull;
    return cust?.phone ?? r.customerPhone;
  }

  Future<void> markReminderSent(int reminderId) async {
    _assertPerm('can_send_reminders');
    if (useCloudApi) {
      await _post('/reminders/$reminderId/mark-sent', {});
      notifyListeners();
      return;
    }
    final r = _reminders.where((e) => e.id == reminderId).firstOrNull;
    if (r != null) {
      r.status = 'sent';
      r.sentAt = DateTime.now();
      await _saveLocalState();
      notifyListeners();
    }
  }

  Future<void> skipReminder(int reminderId) async {
    _assertPerm('can_send_reminders');
    if (useCloudApi) {
      await _post('/reminders/$reminderId/skip', {});
      notifyListeners();
      return;
    }
    final r = _reminders.where((e) => e.id == reminderId).firstOrNull;
    if (r != null) {
      r.status = 'skipped';
      await _saveLocalState();
      notifyListeners();
    }
  }

  Future<List<OfferCampaignModel>> getOffers() async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/offers');
      return (res as List).map((e) => OfferCampaignModel.fromJson(e)).toList();
    }
    return [..._offers];
  }

  Future<Map<String, dynamic>> createOffer({
    required String title,
    required String discountLabel,
    required String messageText,
    required String targetAudience,
  }) async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _post('/offers', {
        'title': title,
        'discount_label': discountLabel,
        'message_text': messageText,
        'target_audience': targetAudience,
      });
      notifyListeners();
      return {'id': res['id'], 'targets': (res['targets'] as List).map((e) => OfferTarget.fromJson(e)).toList()};
    }

    final cutoff = DateTime.now().subtract(const Duration(days: 30));
    final targets = <OfferTarget>[];
    for (final c in _customers) {
      if (!c.whatsappOptIn) continue;
      if (targetAudience == 'inactive_30d' && c.lastVisitAt != null && c.lastVisitAt!.isAfter(cutoff)) continue;
      final personalized = messageText.replaceAll('{customer_name}', c.name);
      targets.add(
        OfferTarget(
          customerId: c.id,
          customerName: c.name,
          customerPhone: c.phone,
          messageText: personalized,
          whatsappUrl: buildWhatsAppUrl(c.phone, personalized),
        ),
      );
    }

    final nextId = _offers.isEmpty ? 1 : _offers.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    _offers.insert(
      0,
      OfferCampaignModel(
        id: nextId,
        title: title,
        discountLabel: discountLabel,
        messageText: messageText,
        targetAudience: targetAudience,
        totalTargets: targets.length,
        sentCount: 0,
        createdAt: DateTime.now(),
      ),
    );
    await _saveLocalState();
    notifyListeners();
    return {'id': nextId, 'targets': targets};
  }

  Future<void> incrementOfferSent(int offerId) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/offers/$offerId/increment-sent', {});
      notifyListeners();
      return;
    }
    final o = _offers.where((e) => e.id == offerId).firstOrNull;
    if (o != null) {
      o.sentCount = (o.sentCount + 1).clamp(0, o.totalTargets);
      await _saveLocalState();
      notifyListeners();
    }
  }

  // ---------------- TECHNICIAN / STAFF MANAGEMENT ---------------- #

  Future<List<UserAccount>> getStaff() async {
    if (useCloudApi) {
      if (currentUser?.isOwner ?? false) {
        final res = await _get('/staff');
        return (res as List).map((e) => UserAccount.fromJson(e)).toList();
      }
      return [];
    }
    return _users.where((u) => u.role != 'owner').toList();
  }

  Future<void> createStaff({
    required String name,
    required String username,
    required String password,
    required String phone,
    required String designation,
    required Map<String, bool> permissions,
  }) async {
    _assertOwner();
    if (useCloudApi) {
      await _post('/staff', {
        'name': name,
        'username': username,
        'password': password,
        'phone': phone,
        'designation': designation,
        'permissions': permissions,
      });
      notifyListeners();
      return;
    }
    final uname = username.trim().toLowerCase();
    if (_users.any((u) => u.username.toLowerCase() == uname)) throw Exception('Username already exists');
    final nextId = _users.map((e) => e.id).reduce((a, b) => a > b ? a : b) + 1;
    _users.add(
      UserAccount(
        id: nextId,
        salonId: salon.id,
        name: name.trim(),
        username: uname,
        phone: phone.trim(),
        role: 'technician',
        designation: designation.trim(),
        isActive: true,
        permissions: permissions,
        demoPassword: password,
      ),
    );
    await _saveLocalState();
    notifyListeners();
  }

  Future<void> updateStaff(int staffId, {bool? isActive, Map<String, bool>? permissions}) async {
    _assertOwner();
    if (useCloudApi) {
      await _patch('/staff/$staffId', {
        if (isActive != null) 'is_active': isActive,
        if (permissions != null) 'permissions': permissions,
      });
      notifyListeners();
      return;
    }
    final emp = _users.where((u) => u.id == staffId).firstOrNull;
    if (emp != null) {
      if (isActive != null) emp.isActive = isActive;
      if (permissions != null) emp.permissions = Map<String, bool>.from(permissions);
      await _saveLocalState();
      notifyListeners();
    }
  }

  // ---------------- OWNER DASHBOARD & DETAILED REPORTS ---------------- #

  Future<DashboardStats> getDashboardStats() async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/reports/dashboard');
      return DashboardStats.fromJson(res);
    }

    final now = DateTime.now();
    final todayOnly = DateTime(now.year, now.month, now.day);
    final todayBills = _bills.where((b) => b.createdAt.year == now.year && b.createdAt.month == now.month && b.createdAt.day == now.day);
    final todayRev = todayBills.fold<double>(0, (s, b) => s + b.cashPaid + b.upiPaid);
    final todayCash = todayBills.fold<double>(0, (s, b) => s + b.cashPaid);
    final todayUpi = todayBills.fold<double>(0, (s, b) => s + b.upiPaid);

    final dueCount = _reminders.where((r) {
      if (r.status != 'pending') return false;
      final due = DateTime.tryParse(r.dueDate);
      return due != null && !DateTime(due.year, due.month, due.day).isAfter(todayOnly);
    }).length;

    final trend = <TrendPoint>[];
    for (int offset = 6; offset >= 0; offset--) {
      final d = todayOnly.subtract(Duration(days: offset));
      final dayBills = _bills.where((b) => b.createdAt.year == d.year && b.createdAt.month == d.month && b.createdAt.day == d.day);
      trend.add(
        TrendPoint(
          label: DateFormat('E').format(d),
          revenue: dayBills.fold<double>(0, (s, b) => s + b.cashPaid + b.upiPaid),
          bills: dayBills.length,
        ),
      );
    }

    return DashboardStats(
      todayRevenue: todayRev,
      todayCash: todayCash,
      todayUpi: todayUpi,
      todayBillsCount: todayBills.where((b) => b.isPaid).length,
      activeVisitsCount: _bills.where((b) => !b.isCompleted).length,
      preBookingsCount: _preBookings.where((p) => p.status == 'pending' || p.status == 'confirmed').length,
      pendingStockRequestsCount: _stockRequests.where((r) => r.status == 'pending').length,
      dueRemindersCount: dueCount,
      lowStockCount: _inventory.where((i) => i.isLowStock).length,
      totalCustomers: _customers.length,
      weeklyTrend: trend,
    );
  }

  Future<DetailedReportData> getDetailedReport(String period) async {
    _assertOwner();
    if (useCloudApi) {
      final res = await _get('/reports/detailed?period=$period');
      return DetailedReportData.fromJson(res);
    }

    final now = DateTime.now();
    final todayOnly = DateTime(now.year, now.month, now.day);
    DateTime? cutoff;
    if (period == 'today') cutoff = todayOnly;
    if (period == '7d') cutoff = todayOnly.subtract(const Duration(days: 6));
    if (period == '30d') cutoff = todayOnly.subtract(const Duration(days: 29));

    final filteredBills = _bills.where((b) => b.isPaid && (cutoff == null || !b.createdAt.isBefore(cutoff))).toList();
    final totalRev = filteredBills.fold<double>(0, (s, b) => s + b.totalAmount);
    final cashTotal = filteredBills.fold<double>(0, (s, b) => s + b.cashPaid);
    final upiTotal = filteredBills.fold<double>(0, (s, b) => s + b.upiPaid);
    final discountTotal = filteredBills.fold<double>(0, (s, b) => s + b.discountAmount);
    final avgBill = filteredBills.isEmpty ? 0.0 : totalRev / filteredBills.length;

    final serviceMap = <String, Map<String, dynamic>>{};
    final catMap = <String, double>{};
    for (final b in filteredBills) {
      for (final ld in b.lineDetails) {
        final name = ld['name']?.toString() ?? 'Service';
        final cat = ld['category']?.toString() ?? 'Other';
        final lineTot = (ld['line_total'] as num? ?? 0).toDouble();
        final qty = (ld['quantity'] as num? ?? 1).toInt();
        serviceMap.putIfAbsent(name, () => {'name': name, 'category': cat, 'count': 0, 'revenue': 0.0});
        serviceMap[name]!['count'] = (serviceMap[name]!['count'] as int) + qty;
        serviceMap[name]!['revenue'] = (serviceMap[name]!['revenue'] as double) + lineTot;
        catMap[cat] = (catMap[cat] ?? 0) + lineTot;
      }
    }

    final topServices = serviceMap.values.toList()..sort((a, b) => (b['revenue'] as double).compareTo(a['revenue'] as double));
    final categoryBreakdown = catMap.entries.map((e) => {'category': e.key, 'revenue': e.value}).toList()
      ..sort((a, b) => (b['revenue'] as double).compareTo(a['revenue'] as double));

    final staffMap = <String, Map<String, dynamic>>{};
    for (final b in filteredBills) {
      final who = b.technicianName != 'Unassigned' ? b.technicianName : b.staffName;
      staffMap.putIfAbsent(who, () => {'name': who, 'role': 'Technician', 'bills_count': 0, 'revenue': 0.0});
      staffMap[who]!['bills_count'] = (staffMap[who]!['bills_count'] as int) + 1;
      staffMap[who]!['revenue'] = (staffMap[who]!['revenue'] as double) + b.totalAmount;
    }
    final staffList = staffMap.values.toList()..sort((a, b) => (b['revenue'] as double).compareTo(a['revenue'] as double));
    final invVal = _inventory.fold<double>(0, (s, i) => s + i.stockQty * (i.purchasePrice ?? 0));
    final lowStock = _inventory.where((i) => i.isLowStock).map((i) => {'name': i.name, 'stock_qty': i.stockQty, 'unit': i.unit}).toList();

    final pendingDue = _reminders.where((r) {
      if (r.status != 'pending') return false;
      final d = DateTime.tryParse(r.dueDate);
      return d != null && !DateTime(d.year, d.month, d.day).isAfter(todayOnly);
    }).length;

    return DetailedReportData(
      period: period,
      totalRevenue: totalRev,
      billsCount: filteredBills.length,
      averageBillValue: avgBill,
      cashTotal: cashTotal,
      upiTotal: upiTotal,
      discountTotal: discountTotal,
      categoryBreakdown: categoryBreakdown,
      topServices: topServices.take(12).toList(),
      staffPerformance: staffList,
      inventoryValuation: invVal,
      lowStockItems: lowStock,
      reminderSummary: {
        'total_scheduled': _reminders.length,
        'pending_due': pendingDue,
        'sent': _reminders.where((r) => r.status == 'sent').length,
        'rescheduled_revisits': _reminders.where((r) => r.status == 'rescheduled').length,
      },
    );
  }

  // ---------------- PRIVATE HELPERS & SEED ---------------- #

  void _assertOwner() {
    if (currentUser == null || !currentUser!.isOwner) throw Exception('Owner access required');
  }

  void _assertPerm(String perm) {
    if (currentUser == null || !currentUser!.hasPerm(perm)) throw Exception('Permission denied: $perm');
  }

  Future<dynamic> _get(String path) async => _parseResponse(await http.get(Uri.parse('$serverUrl$path'), headers: _headers()));
  Future<dynamic> _post(String path, Map<String, dynamic> body, {bool auth = true}) async => _parseResponse(
      await http.post(Uri.parse('$serverUrl$path'), headers: auth ? _headers() : {'Content-Type': 'application/json'}, body: jsonEncode(body)));
  Future<dynamic> _patch(String path, Map<String, dynamic> body) async =>
      _parseResponse(await http.patch(Uri.parse('$serverUrl$path'), headers: _headers(), body: jsonEncode(body)));

  Map<String, String> _headers() => {'Content-Type': 'application/json', if (_token != null) 'Authorization': 'Bearer $_token'};

  dynamic _parseResponse(http.Response res) {
    final decoded = res.body.isNotEmpty ? jsonDecode(res.body) : {};
    if (res.statusCode >= 200 && res.statusCode < 300) return decoded;
    throw Exception(decoded is Map ? (decoded['detail'] ?? 'Request failed') : 'Server error ${res.statusCode}');
  }

  Future<void> _saveLocalState() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(
      _storageKey,
      jsonEncode({
        'salon': salon.toJson(),
        'users': _users.map((e) => e.toJson()).toList(),
        'services': _services.map((e) => e.toJson()).toList(),
        'customers': _customers.map((e) => e.toJson()).toList(),
        'pre_bookings': _preBookings.map((e) => e.toJson()).toList(),
        'inventory': _inventory.map((e) => e.toJson()).toList(),
        'inventory_logs': _inventoryLogs.map((e) => e.toJson()).toList(),
        'stock_requests': _stockRequests.map((e) => e.toJson()).toList(),
        'bills': _bills.map((e) => e.toJson()).toList(),
        'reminders': _reminders.map((e) => e.toJson()).toList(),
        'offers': _offers.map((e) => e.toJson()).toList(),
      }),
    );
  }

  void _loadFromMap(Map<String, dynamic> m) {
    salon = SalonConfig.fromJson(m['salon'] ?? {});
    _users = (m['users'] as List? ?? []).map((e) => UserAccount.fromJson(e)).toList();
    _services = (m['services'] as List? ?? []).map((e) => ServiceItem.fromJson(e)).toList();
    _customers = (m['customers'] as List? ?? []).map((e) => CustomerRecord.fromJson(e)).toList();
    _preBookings = (m['pre_bookings'] as List? ?? []).map((e) => PreBookingItem.fromJson(e)).toList();
    _inventory = (m['inventory'] as List? ?? []).map((e) => InventoryProduct.fromJson(e)).toList();
    _inventoryLogs = (m['inventory_logs'] as List? ?? []).map((e) => InventoryLogEntry.fromJson(e)).toList();
    _stockRequests = (m['stock_requests'] as List? ?? []).map((e) => StockRequisitionItem.fromJson(e)).toList();
    _bills = (m['bills'] as List? ?? []).map((e) => BillSummaryRecord.fromJson(e)).toList();
    _reminders = (m['reminders'] as List? ?? []).map((e) => ReminderItem.fromJson(e)).toList();
    _offers = (m['offers'] as List? ?? []).map((e) => OfferCampaignModel.fromJson(e)).toList();
    if (_users.isEmpty || _services.isEmpty) _seedLocalDemoData();
  }

  void _seedLocalDemoData() {
    salon = SalonConfig(
      id: 1,
      name: 'Aura Luxe Salon & Spa',
      tagline: 'Glow, Glam & Relax • Premium Studio',
      ownerName: 'Vikram Mehta',
      phone: '9000000000',
      upiId: 'auraluxesalon@okicici',
      address: 'Shop 14, Sapphire Arcade, MG Road, Pune',
      gstNumber: '27AABCA1234F1Z5',
      whatsappMode: 'semi_auto',
    );

    _users = [
      UserAccount(
        id: 1,
        salonId: 1,
        name: 'Vikram Mehta (Owner)',
        username: 'owner',
        phone: '9000000001',
        role: 'owner',
        designation: 'Salon Owner',
        isActive: true,
        demoPassword: 'owner123',
        permissions: {
          'hide_customer_details': false,
          'can_create_visit': true,
          'can_collect_payment': true,
          'can_apply_discount': true,
          'can_view_inventory': true,
          'can_request_stock': true,
          'can_view_own_jobs': true,
          'can_send_reminders': true,
        },
      ),
      UserAccount(
        id: 2,
        salonId: 1,
        name: 'Priya Sharma',
        username: 'priya',
        phone: '9000000002',
        role: 'technician',
        designation: 'Senior Hair & Skin Technician',
        isActive: true,
        demoPassword: 'emp123',
        permissions: {
          'hide_customer_details': true,
          'can_create_visit': true,
          'can_collect_payment': true,
          'can_apply_discount': false,
          'can_view_inventory': true,
          'can_request_stock': true,
          'can_view_own_jobs': true,
          'can_send_reminders': false,
        },
      ),
      UserAccount(
        id: 3,
        salonId: 1,
        name: 'Rahul Verma',
        username: 'rahul',
        phone: '9000000003',
        role: 'technician',
        designation: 'Spa & Hair Technician',
        isActive: true,
        demoPassword: 'emp123',
        permissions: {
          'hide_customer_details': true,
          'can_create_visit': false,
          'can_collect_payment': false,
          'can_apply_discount': false,
          'can_view_inventory': true,
          'can_request_stock': true,
          'can_view_own_jobs': true,
          'can_send_reminders': false,
        },
      ),
    ];

    final rawServices = [
      ['Signature Haircut & Styling', 'Hair', 600.0, 40, true, 30, 'Signature Haircut & Styling'],
      ['Keratin Smooth Treatment', 'Hair', 3500.0, 120, true, 60, 'Keratin Touch-up & Hair Spa'],
      ["Global Hair Color (L'Oreal)", 'Hair', 2800.0, 90, true, 45, 'Root Touch-up & Gloss'],
      ['Balayage Highlights', 'Hair', 4500.0, 150, true, 60, 'Color Protect Spa'],
      ['Beard Trim & Hot Towel Shave', 'Grooming', 350.0, 25, true, 15, 'Beard Grooming & Charcoal Mask'],
      ['Royal Thai Aroma Spa', 'Spa', 1800.0, 60, true, 20, 'Royal Thai Aroma Spa'],
      ['Moroccan Oil Deep Hair Spa', 'Spa', 1200.0, 45, true, 20, 'Moroccan Oil Deep Hair Spa'],
      ['De-Stress Head & Shoulder Spa', 'Spa', 900.0, 35, true, 20, 'De-Stress Aroma Spa'],
      ['Swedish Full Body Spa', 'Spa', 2400.0, 75, true, 20, 'Swedish Full Body Spa'],
      ['Hydra Glow Medi-Facial', 'Facial', 2200.0, 60, true, 25, 'Hydra Glow Medi-Facial'],
      ['O3+ Bridal Radiance Facial', 'Facial', 2600.0, 70, true, 30, 'O3+ Radiance Maintenance'],
      ['Vitamin-C Brightening Cleanup', 'Facial', 950.0, 40, true, 20, 'Vitamin-C Brightening Cleanup'],
      ['De-Tan Pack (Face & Neck)', 'Facial', 550.0, 25, true, 20, 'De-Tan & Glow Cleanup'],
      ['Gel Nail Extensions', 'Nails', 1600.0, 75, true, 21, 'Gel Nail Refill & Polish'],
      ['Luxury Spa Pedicure', 'Nails', 1100.0, 50, true, 25, 'Luxury Spa Pedicure'],
      ['Classic French Manicure', 'Nails', 750.0, 40, true, 20, 'Classic French Manicure'],
      ['Party Makeup & Hairdo', 'Makeup', 3200.0, 90, false, 0, ''],
      ['Bridal HD Makeup Package', 'Makeup', 12000.0, 180, false, 0, ''],
      ['Eyebrow & Upper Lip Threading', 'Grooming', 180.0, 15, true, 15, 'Eyebrow Shaping'],
      ['Full Arms & Legs Rica Wax', 'Grooming', 1400.0, 50, true, 28, 'Rica Smooth Waxing'],
    ];

    _services = List.generate(rawServices.length, (i) {
      final r = rawServices[i];
      return ServiceItem(
        id: i + 1,
        name: r[0] as String,
        category: r[1] as String,
        price: r[2] as double,
        durationMins: r[3] as int,
        reminderEnabled: r[4] as bool,
        reminderDays: r[5] as int,
        followUpService: r[6] as String,
        reminderTemplate:
            "Hi {customer_name}! It's been {days} days since your {service_name} at {salon_name}. Ready for a fresh {follow_up_service}? Reply to book your VIP slot!",
      );
    });

    final now = DateTime.now();
    _inventory = [
      InventoryProduct(id: 1, name: "L'Oreal Mythic Oil Serum", brand: "L'Oreal", category: 'Hair Care', unit: 'bottles', stockQty: 14, minStockAlert: 5, purchasePrice: 650, sellingPrice: 1250, supplierName: "L'Oreal Pro Pune", lastRestockedAt: now.subtract(const Duration(days: 6)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: true),
      InventoryProduct(id: 2, name: 'Moroccan Argan Hair Mask', brand: 'Moroccanoil', category: 'Spa Care', unit: 'jars', stockQty: 4, minStockAlert: 5, purchasePrice: 1100, sellingPrice: 2100, supplierName: 'Beauty Hub Dist.', lastRestockedAt: now.subtract(const Duration(days: 8)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: true),
      InventoryProduct(id: 3, name: 'O3+ Bridal Facial Kit', brand: 'O3+', category: 'Skin Care', unit: 'kits', stockQty: 9, minStockAlert: 4, purchasePrice: 850, sellingPrice: 0, supplierName: 'O3+ Official', lastRestockedAt: now.subtract(const Duration(days: 5)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: false),
      InventoryProduct(id: 4, name: 'Keratin Repair Shampoo 500ml', brand: 'Schwarzkopf', category: 'Hair Care', unit: 'bottles', stockQty: 18, minStockAlert: 6, purchasePrice: 480, sellingPrice: 950, supplierName: 'Schwarzkopf West', lastRestockedAt: now.subtract(const Duration(days: 10)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: true),
      InventoryProduct(id: 5, name: 'Thai Lemongrass Spa Oil', brand: 'Kama', category: 'Spa Care', unit: 'bottles', stockQty: 3, minStockAlert: 5, purchasePrice: 720, sellingPrice: 0, supplierName: 'Aroma India', lastRestockedAt: now.subtract(const Duration(days: 12)), lastReconciledAt: now.subtract(const Duration(days: 1)), isRetail: false),
      InventoryProduct(id: 6, name: 'Rica White Chocolate Wax', brand: 'Rica', category: 'Grooming', unit: 'tins', stockQty: 11, minStockAlert: 4, purchasePrice: 550, sellingPrice: 0, supplierName: 'SalonMart Pune', lastRestockedAt: now.subtract(const Duration(days: 4)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: false),
      InventoryProduct(id: 7, name: 'UV Gel Top Coat', brand: 'OPI', category: 'Nails', unit: 'bottles', stockQty: 7, minStockAlert: 3, purchasePrice: 390, sellingPrice: 850, supplierName: 'NailArt Supply', lastRestockedAt: now.subtract(const Duration(days: 7)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: true),
      InventoryProduct(id: 8, name: 'Vitamin-C Glow Serum', brand: 'Minimalist', category: 'Skin Care', unit: 'bottles', stockQty: 12, minStockAlert: 4, purchasePrice: 340, sellingPrice: 699, supplierName: 'SkinCare Co.', lastRestockedAt: now.subtract(const Duration(days: 3)), lastReconciledAt: now.subtract(const Duration(days: 12)), isRetail: true),
    ];

    _inventoryLogs = [
      InventoryLogEntry(id: 1, itemId: 5, itemName: 'Thai Lemongrass Spa Oil', actorName: 'Vikram Mehta (Owner)', actionType: 'reconcile', changeQty: -3, balanceAfter: 3, issuedTo: 'Stock Audit', referenceNo: 'VAR -3', note: 'Physical count: 3 bottles in cabin', createdAt: now.subtract(const Duration(days: 1))),
      InventoryLogEntry(id: 2, itemId: 2, itemName: 'Moroccan Argan Hair Mask', actorName: 'Vikram Mehta (Owner)', actionType: 'reissue', changeQty: -2, balanceAfter: 4, issuedTo: 'Priya Sharma', referenceNo: 'CHAIR-1', note: 'Issued for hair spa station', createdAt: now.subtract(const Duration(days: 2))),
      InventoryLogEntry(id: 3, itemId: 5, itemName: 'Thai Lemongrass Spa Oil', actorName: 'Vikram Mehta (Owner)', actionType: 'reissue', changeQty: -4, balanceAfter: 6, issuedTo: 'Rahul Verma', referenceNo: 'CABIN-2', note: 'Issued to Spa Cabin 2', createdAt: now.subtract(const Duration(days: 5))),
      InventoryLogEntry(id: 4, itemId: 5, itemName: 'Thai Lemongrass Spa Oil', actorName: 'Vikram Mehta (Owner)', actionType: 'stock_in', changeQty: 10, balanceAfter: 10, issuedTo: 'Aroma India', referenceNo: 'INV-8841', note: 'Monthly spa oil purchase', createdAt: now.subtract(const Duration(days: 12))),
    ];

    _stockRequests = [
      StockRequisitionItem(id: 1, inventoryItemId: 5, itemName: 'Thai Lemongrass Spa Oil', requestedQty: 6, unit: 'bottles', urgency: 'urgent', requestedByName: 'Rahul Verma', requestedById: 3, note: 'Only 3 bottles left in Spa Cabin, weekend rush ahead!', status: 'pending', createdAt: now.subtract(const Duration(hours: 2))),
      StockRequisitionItem(id: 2, inventoryItemId: 2, itemName: 'Moroccan Argan Hair Mask', requestedQty: 4, unit: 'jars', urgency: 'normal', requestedByName: 'Priya Sharma', requestedById: 2, note: 'Running low for Hair Spa bookings', status: 'pending', createdAt: now.subtract(const Duration(hours: 4))),
    ];

    _customers = [
      CustomerRecord(id: 1, name: 'Ananya Deshmukh', phone: '9000000011', gender: 'Female', totalVisits: 4, totalSpent: 11800, lastVisitAt: now.subtract(const Duration(days: 20))),
      CustomerRecord(id: 2, name: 'Rohan Kulkarni', phone: '9000000012', gender: 'Male', totalVisits: 3, totalSpent: 5400, lastVisitAt: now.subtract(const Duration(days: 20))),
      CustomerRecord(id: 3, name: 'Sneha Joshi', phone: '9000000013', gender: 'Female', totalVisits: 6, totalSpent: 18900, lastVisitAt: now.subtract(const Duration(days: 22))),
      CustomerRecord(id: 4, name: 'Karan Malhotra', phone: '9000000014', gender: 'Male', totalVisits: 2, totalSpent: 3100, lastVisitAt: now.subtract(const Duration(days: 2))),
      CustomerRecord(id: 5, name: 'Meera Nair', phone: '9000000015', gender: 'Female', totalVisits: 5, totalSpent: 14200, lastVisitAt: now.subtract(const Duration(days: 5))),
      CustomerRecord(id: 6, name: 'Pooja Patil', phone: '9000000016', gender: 'Female', totalVisits: 2, totalSpent: 8000, lastVisitAt: now),
    ];

    _preBookings = [
      PreBookingItem(
        id: 1,
        customerName: 'Riya Kapoor',
        customerPhone: '9000000021',
        scheduledAt: 'Today, 5:30 PM',
        serviceIds: [6, 10],
        serviceNames: ['Royal Thai Aroma Spa', 'Hydra Glow Medi-Facial'],
        estimatedTotal: 4000,
        advancePaid: 1000,
        status: 'confirmed',
        notes: 'Requested quiet aroma cabin on WhatsApp',
        whatsappConfirmUrl: buildWhatsAppUrl('9000000021', 'Hi Riya Kapoor! Your WhatsApp pre-booking at Aura Luxe Salon & Spa for Today, 5:30 PM is CONFIRMED!'),
      ),
      PreBookingItem(
        id: 2,
        customerName: 'Siddharth Rao',
        customerPhone: '9000000022',
        scheduledAt: 'Tomorrow, 11:00 AM',
        serviceIds: [1, 5],
        serviceNames: ['Signature Haircut & Styling', 'Beard Trim & Hot Towel Shave'],
        estimatedTotal: 950,
        advancePaid: 0,
        status: 'pending',
        notes: 'Messaged on WhatsApp for morning grooming slot',
        whatsappConfirmUrl: buildWhatsAppUrl('9000000022', 'Hi Siddharth Rao! Your WhatsApp pre-booking at Aura Luxe Salon & Spa for Tomorrow, 11:00 AM is CONFIRMED!'),
      ),
    ];

    _bills = [];
    _reminders = [];
    int rSeq = 1;
    void addSeedVisit(int id, String no, String token, CustomerRecord cust, UserAccount tech, List<int> srvIdx, double cash, double upi, int daysAgo, {String visitStatus = 'completed', String timing = 'after_service'}) {
      final dt = now.subtract(Duration(days: daysAgo));
      final chosen = srvIdx.map((i) => _services[i]).toList();
      final subtotal = chosen.fold<double>(0, (s, e) => s + e.price);
      final paid = cash + upi;
      final pStatus = paid >= subtotal ? 'paid' : (paid > 0 ? 'partial' : 'pending');
      final tyMsg = _buildThankYouText(cust.name, no, subtotal, cash, upi, chosen.map((s) => s.name).toList());

      _bills.add(
        BillSummaryRecord(
          id: id,
          billNumber: no,
          tokenLabel: token,
          customerId: cust.id,
          customerName: cust.name,
          customerPhone: cust.phone,
          staffId: 1,
          staffName: 'Vikram Mehta (Owner)',
          technicianId: tech.id,
          technicianName: tech.name,
          subtotal: subtotal,
          discountAmount: 0,
          totalAmount: subtotal,
          cashPaid: cash,
          upiPaid: upi,
          paymentMode: cash > 0 && upi > 0 ? 'split' : (cash > 0 ? 'cash' : (upi > 0 ? 'upi' : 'pending')),
          paymentStatus: pStatus,
          visitStatus: visitStatus,
          paymentTiming: timing,
          upiQrUri: buildUpiUri(salon, (subtotal - paid).clamp(0, subtotal), no),
          itemNames: chosen.map((s) => s.name).toList(),
          lineDetails: chosen.map((s) => {'item_type': 'service', 'service_id': s.id, 'name': s.name, 'category': s.category, 'quantity': 1, 'line_total': s.price}).toList(),
          thankYouMessage: tyMsg,
          thankYouWhatsappUrl: buildWhatsAppUrl(cust.phone, tyMsg),
          createdAt: dt,
        ),
      );
      if (visitStatus == 'completed') {
        for (final s in chosen) {
          if (s.reminderEnabled && s.reminderDays > 0) {
            final dueDt = dt.add(Duration(days: s.reminderDays));
            final follow = s.followUpService.isEmpty ? s.name : s.followUpService;
            final msg = s.reminderTemplate
                .replaceAll('{customer_name}', cust.name)
                .replaceAll('{days}', '${s.reminderDays}')
                .replaceAll('{service_name}', s.name)
                .replaceAll('{salon_name}', salon.name)
                .replaceAll('{follow_up_service}', follow);
            _reminders.add(
              ReminderItem(
                id: rSeq++,
                customerId: cust.id,
                serviceId: s.id,
                customerName: cust.name,
                customerPhone: cust.phone,
                serviceName: s.name,
                followUpService: follow,
                reminderDays: s.reminderDays,
                serviceDate: DateFormat('yyyy-MM-dd').format(dt),
                dueDate: DateFormat('yyyy-MM-dd').format(dueDt),
                daysOverdue: now.difference(dueDt).inDays,
                messageText: msg,
                whatsappUrl: buildWhatsAppUrl(cust.phone, msg),
                status: 'pending',
              ),
            );
          }
        }
      }
    }

    // Active Visits (shows Pay-Before-Service AND Pay-After-Service immediately!)
    addSeedVisit(7, 'SAL-1007', 'Token #07', _customers[3], _users[2], [5, 4], 0, 0, 0, visitStatus: 'in_service', timing: 'after_service');
    addSeedVisit(6, 'SAL-1006', 'Token #06', _customers[5], _users[1], [0, 2, 5, 9, 14, 18], 3000, 4730, 0, visitStatus: 'in_service', timing: 'before_service');
    addSeedVisit(5, 'SAL-1005', 'Token #05', _customers[4], _users[1], [1, 13], 2100, 3000, 1);
    addSeedVisit(4, 'SAL-1004', 'Token #04', _customers[3], _users[2], [0, 4], 950, 0, 2);
    addSeedVisit(3, 'SAL-1003', 'Token #03', _customers[2], _users[1], [8, 11], 1000, 2350, 22);
    addSeedVisit(2, 'SAL-1002', 'Token #02', _customers[1], _users[2], [6], 1200, 0, 20);
    addSeedVisit(1, 'SAL-1001', 'Token #01', _customers[0], _users[1], [5], 0, 1800, 20);

    _offers = [
      OfferCampaignModel(
        id: 1,
        title: 'Weekend Spa & Glow Bonanza',
        discountLabel: '20% OFF',
        messageText: 'Hi {customer_name}! Treat yourself this week at Aura Luxe Salon & Spa — get 20% OFF on all Aroma Spa & Hydra Facials till Sunday! Reply YES to reserve.',
        targetAudience: 'all',
        totalTargets: 6,
        sentCount: 4,
        createdAt: now.subtract(const Duration(days: 3)),
      ),
    ];
  }
}
