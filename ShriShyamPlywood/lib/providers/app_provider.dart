import 'dart:convert';
import 'dart:math';
import 'package:flutter/foundation.dart';
import '../models/models.dart';
import '../services/app_update_service.dart';
import '../services/backup_service.dart';
import '../services/database_service.dart';
import '../services/firebase_sync_service.dart';

enum TimePeriod { daily, weekly, monthly, all }

extension TimePeriodExt on TimePeriod {
  String get label {
    switch (this) {
      case TimePeriod.daily:
        return 'Daily';
      case TimePeriod.weekly:
        return 'Weekly';
      case TimePeriod.monthly:
        return 'Monthly';
      case TimePeriod.all:
        return 'All Time';
    }
  }

  DateTime? get startDate {
    final now = DateTime.now();
    switch (this) {
      case TimePeriod.daily:
        return DateTime(now.year, now.month, now.day);
      case TimePeriod.weekly:
        final today = DateTime(now.year, now.month, now.day);
        return today.subtract(const Duration(days: 6));
      case TimePeriod.monthly:
        return DateTime(now.year, now.month, 1);
      case TimePeriod.all:
        return null;
    }
  }
}

class AppProvider extends ChangeNotifier {
  final DatabaseService _db = DatabaseService.instance;

  bool enableCloudSync = true;
  bool enableUpdateCheck = true;
  bool enableAutoBackup = true;
  bool isLoading = true;
  AppUser? currentUser;
  RemoteUpdateInfo? availableUpdate;
  bool get hasAppUpdate => availableUpdate?.hasUpdate == true;

  String get syncGodownId => settings['sync_godown_id'] ?? 'SHYAM-01';
  String get syncDeviceRole => settings['sync_device_role'] ?? 'admin';
  String get linkedStaffId => settings['sync_staff_id'] ?? '';
  bool get isStaffLinkedDevice => syncDeviceRole == 'staff' && linkedStaffId.isNotEmpty;
  bool get isCloudConnected => FirebaseSyncService.instance.isAvailable;
  DateTime? get lastSyncedAt => FirebaseSyncService.instance.lastSyncedAt;
  String? get lastSyncError => FirebaseSyncService.instance.lastSyncError;

  List<AppUser> users = [];
  List<ProductCategory> categories = [];
  List<BrandItem> brands = [];
  List<PlywoodProduct> products = [];
  List<StockMovement> movements = [];
  List<ClientParty> clients = [];
  List<VendorParty> vendors = [];
  List<SaleOrder> sales = [];
  List<PurchaseOrder> purchases = [];
  Map<String, String> settings = {};

  int selectedTabIndex = 0;

  List<String> get categoryNames {
    final names = categories.map((c) => c.name).toList();
    for (final p in products) {
      if (!names.contains(p.category)) {
        names.add(p.category);
      }
    }
    if (names.isEmpty) return PlywoodConstants.categories;
    return names;
  }

  List<String> get brandNames {
    final names = brands.map((b) => b.name).toList();
    for (final p in products) {
      if (p.brand.isNotEmpty && !names.contains(p.brand)) {
        names.add(p.brand);
      }
    }
    if (names.isEmpty) return PlywoodConstants.brands;
    return names;
  }

  Future<void> initialize() async {
    isLoading = true;
    notifyListeners();
    await refreshAll();
    if (enableCloudSync) {
      await _initCloudSync();
    }
    if (enableUpdateCheck) {
      checkAppUpdatesSilently();
    }
    if (enableAutoBackup) {
      _runDailyAutoBackup();
    }
    isLoading = false;
    notifyListeners();
  }

  Future<void> _runDailyAutoBackup() async {
    final created = await BackupService.instance.runDailyAutoBackupIfDue();
    if (created != null) {
      settings = await _db.getSettings();
      notifyListeners();
    }
  }

  Future<void> saveBackupPreference(String key, String value) async {
    await _db.saveSetting(key, value);
    settings = await _db.getSettings();
    notifyListeners();
  }

  void setAvailableUpdate(RemoteUpdateInfo info) {
    availableUpdate = info;
    notifyListeners();
  }

  Future<void> checkAppUpdatesSilently() async {
    try {
      final info = await AppUpdateService.checkForUpdate();
      availableUpdate = info;
      notifyListeners();
    } catch (_) {}
  }

  Future<void> _initCloudSync() async {
    // Never pull someone else's cloud Godown on an unconfigured fresh install.
    if (needsAdminInitialSetup) return;

    final ready = await FirebaseSyncService.instance.initializeFirebase();
    if (!ready) return;

    final godownId = syncGodownId;
    if (isStaffLinkedDevice) {
      await FirebaseSyncService.instance.pullOnce(godownId);
      await refreshAll();
      final matched = users.where(
        (u) => u.effectiveStaffId.toLowerCase() == linkedStaffId.toLowerCase(),
      );
      if (matched.isNotEmpty && matched.first.isActive) {
        currentUser = matched.first;
      } else {
        currentUser = null;
      }
    } else {
      final hasCloud = await FirebaseSyncService.instance.pullOnce(godownId);
      if (hasCloud) {
        await refreshAll();
      } else {
        await FirebaseSyncService.instance.pushLocalState(godownId);
      }
    }

    FirebaseSyncService.instance.startListening(
      godownId,
      onRemoteStateApplied: () {
        refreshAll();
      },
    );
  }

  Future<void> syncNow() async {
    if (!enableCloudSync) return;
    final ready = await FirebaseSyncService.instance.initializeFirebase();
    if (!ready) return;
    if (isStaffLinkedDevice) {
      await FirebaseSyncService.instance.pullOnce(syncGodownId);
      await refreshAll();
    } else {
      await FirebaseSyncService.instance.pushLocalState(syncGodownId);
      notifyListeners();
    }
  }

  Future<void> _pushCloudIfReady() async {
    if (!enableCloudSync || !FirebaseSyncService.instance.isAvailable) return;
    await FirebaseSyncService.instance.pushLocalState(syncGodownId);
    notifyListeners();
  }

  Future<void> joinViaQr(String qrRaw) async {
    final payload = StaffJoinPayload.tryParseQr(qrRaw);
    if (payload == null) {
      throw Exception('Invalid Access QR Code.');
    }
    await joinViaStaffCredentials(
      godownId: payload.godownId,
      staffId: payload.staffId,
      pin: payload.pin,
    );
  }

  Future<void> joinViaStaffCredentials({
    required String godownId,
    required String staffId,
    required String pin,
  }) async {
    final user = await FirebaseSyncService.instance.joinAsStaff(
      godownId: godownId,
      staffId: staffId,
      pin: pin,
    );
    await refreshAll();
    currentUser = users.firstWhere(
      (u) => u.effectiveStaffId.toLowerCase() == user.effectiveStaffId.toLowerCase(),
      orElse: () => user,
    );
    selectedTabIndex = 0;
    FirebaseSyncService.instance.startListening(
      syncGodownId,
      onRemoteStateApplied: () {
        refreshAll();
      },
    );
    notifyListeners();
  }

  Future<void> unlinkStaffDevice() async {
    FirebaseSyncService.instance.stopListening();
    await _db.saveSetting('sync_device_role', 'admin');
    await _db.saveSetting('sync_staff_id', '');
    currentUser = null;
    await refreshAll();
  }

  Future<void> updateGodownSyncId(String newGodownId) async {
    final clean = newGodownId.trim();
    if (clean.isEmpty) return;
    await _db.saveSetting('sync_godown_id', clean);
    await refreshAll();
    if (enableCloudSync && await FirebaseSyncService.instance.initializeFirebase()) {
      await FirebaseSyncService.instance.pushLocalState(clean);
      FirebaseSyncService.instance.startListening(
        clean,
        onRemoteStateApplied: () {
          refreshAll();
        },
      );
    }
    notifyListeners();
  }

  Future<void> refreshAll() async {
    users = await _db.getUsers();
    categories = await _db.getCategories();
    brands = await _db.getBrands();
    products = await _db.getProducts();
    movements = await _db.getStockMovements();
    clients = await _db.getClients();
    vendors = await _db.getVendors();
    sales = await _db.getSales();
    purchases = await _db.getPurchases();
    settings = await _db.getSettings();

    if (currentUser != null) {
      final matched = users.where((u) =>
          u.id == currentUser!.id ||
          u.effectiveStaffId.toLowerCase() ==
              currentUser!.effectiveStaffId.toLowerCase());
      if (matched.isNotEmpty && matched.first.isActive) {
        currentUser = matched.first;
      } else {
        currentUser = null;
      }
    }
    notifyListeners();
  }

  // ===================== AUTH & RBAC =====================
  bool get needsAdminInitialSetup =>
      !isStaffLinkedDevice && (settings['admin_setup_done'] ?? '0') != '1';

  bool verifyInitialAdminOtp(String enteredId, String enteredOtp) {
    final adminMatches = users.where((u) => u.isAdmin);
    final admin =
        adminMatches.isNotEmpty ? adminMatches.first : AppUser.adminDefault();
    final idClean = enteredId.trim().toLowerCase();
    final otpClean = enteredOtp.trim();
    final idValid = idClean == 'admin' ||
        idClean == admin.effectiveStaffId.trim().toLowerCase();
    final otpValid = otpClean == admin.pin || otpClean == 'admin@1234';
    return idValid && otpValid;
  }

  String _generateUniqueGodownId() {
    const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    final rng = Random.secure();
    final suffix =
        List.generate(6, (_) => chars[rng.nextInt(chars.length)]).join();
    return 'SHYAM-$suffix';
  }

  Future<void> completeAdminInitialSetup({
    required String adminName,
    required String newAdminId,
    required String newPassword,
  }) async {
    final adminMatches = users.where((u) => u.isAdmin);
    final base =
        adminMatches.isNotEmpty ? adminMatches.first : AppUser.adminDefault();
    final updated = base.copyWith(
      name: adminName.trim().isEmpty ? base.name : adminName.trim(),
      staffId: newAdminId.trim(),
      pin: newPassword.trim(),
    );
    await _db.saveUser(updated);
    await _db.saveSetting('admin_setup_done', '1');
    // Assign a private Godown Sync ID so this client's data never collides with any other phone.
    final currentSyncId = settings['sync_godown_id'] ?? 'SHYAM-01';
    if (currentSyncId.isEmpty || currentSyncId == 'SHYAM-01') {
      await _db.saveSetting('sync_godown_id', _generateUniqueGodownId());
    }
    await refreshAll();
    currentUser = users.firstWhere(
      (u) => u.isAdmin,
      orElse: () => updated,
    );
    selectedTabIndex = 0;
    if (enableCloudSync &&
        await FirebaseSyncService.instance.initializeFirebase()) {
      await FirebaseSyncService.instance.pushLocalState(syncGodownId);
      FirebaseSyncService.instance.startListening(
        syncGodownId,
        onRemoteStateApplied: () {
          refreshAll();
        },
      );
    }
    notifyListeners();
  }

  bool loginWithPin(AppUser user, String pin) {
    if (!user.isActive) return false;
    if (user.pin == pin) {
      currentUser = user;
      selectedTabIndex = 0;
      notifyListeners();
      return true;
    }
    return false;
  }

  void logout() {
    currentUser = null;
    selectedTabIndex = 0;
    notifyListeners();
  }

  bool get isAdmin => currentUser?.isAdmin ?? false;
  bool get canViewProfit =>
      isAdmin || (currentUser?.canViewCostAndProfit ?? false);

  bool canView(AppModule module) =>
      currentUser?.permissionFor(module).view ?? false;

  bool canCreate(AppModule module) =>
      currentUser?.permissionFor(module).create ?? false;

  bool canEdit(AppModule module) =>
      currentUser?.permissionFor(module).edit ?? false;

  bool canDelete(AppModule module) =>
      currentUser?.permissionFor(module).delete ?? false;

  void setTab(int index) {
    selectedTabIndex = index;
    notifyListeners();
  }

  // ===================== SETTINGS =====================
  String get businessName =>
      settings['business_name'] ?? 'PlyStock Plywood Godown';
  String get businessPhone => settings['business_phone'] ?? '';
  String get businessAddress => settings['business_address'] ?? '';

  List<String> get godownLocations {
    try {
      final list = jsonDecode(settings['godowns_json'] ?? '[]') as List<dynamic>;
      if (list.isNotEmpty) {
        return list.map((e) => e.toString()).toList();
      }
    } catch (_) {}
    return PlywoodConstants.godowns;
  }

  Future<void> updateSettings({
    required String name,
    required String phone,
    required String address,
    required List<String> godowns,
  }) async {
    await _db.saveSetting('business_name', name);
    await _db.saveSetting('business_phone', phone);
    await _db.saveSetting('business_address', address);
    await _db.saveSetting('godowns_json', jsonEncode(godowns));
    await refreshAll();
    await _pushCloudIfReady();
  }

  // ===================== DASHBOARD & ANALYTICS =====================
  int get totalSheetsInStock =>
      products.fold(0, (sum, p) => sum + p.stockQty);

  double get totalSqFtInStock =>
      products.fold(0.0, (sum, p) => sum + p.totalSqFt);

  double get totalInventoryCostValue =>
      products.fold(0.0, (sum, p) => sum + p.stockCostValue);

  double get totalInventoryRetailValue =>
      products.fold(0.0, (sum, p) => sum + p.stockRetailValue);

  List<PlywoodProduct> get lowStockProducts =>
      products.where((p) => p.isLowStock).toList();

  double get totalClientReceivables =>
      clients.fold(0.0, (sum, c) => sum + c.outstandingBalance);

  double get totalVendorPayables =>
      vendors.fold(0.0, (sum, v) => sum + v.payableBalance);

  List<SaleOrder> salesForPeriod(TimePeriod period) {
    final start = period.startDate;
    if (start == null) return sales;
    return sales.where((s) => !s.saleDate.isBefore(start)).toList();
  }

  List<PurchaseOrder> purchasesForPeriod(TimePeriod period) {
    final start = period.startDate;
    if (start == null) return purchases;
    return purchases.where((p) => !p.purchaseDate.isBefore(start)).toList();
  }

  List<StockMovement> movementsForPeriod(TimePeriod period) {
    final start = period.startDate;
    if (start == null) return movements;
    return movements.where((m) => !m.createdAt.isBefore(start)).toList();
  }

  double salesRevenueForPeriod(TimePeriod period) =>
      salesForPeriod(period).fold(0.0, (s, e) => s + e.totalAmount);

  double salesProfitForPeriod(TimePeriod period) =>
      salesForPeriod(period).fold(0.0, (s, e) => s + e.estimatedProfit);

  int stockInSheetsForPeriod(TimePeriod period) => movementsForPeriod(period)
      .where((m) => m.type == 'IN')
      .fold(0, (s, e) => s + e.quantity);

  int stockOutSheetsForPeriod(TimePeriod period) => movementsForPeriod(period)
      .where((m) => m.type == 'OUT' || m.type == 'DAMAGE')
      .fold(0, (s, e) => s + e.quantity);

  double stockInSqFtForPeriod(TimePeriod period) => movementsForPeriod(period)
      .where((m) => m.type == 'IN')
      .fold(0.0, (s, e) => s + e.sqFtTotal);

  double stockOutSqFtForPeriod(TimePeriod period) => movementsForPeriod(period)
      .where((m) => m.type == 'OUT' || m.type == 'DAMAGE')
      .fold(0.0, (s, e) => s + e.sqFtTotal);

  // ===================== CRUD OPERATIONS =====================
  Future<void> saveProduct(PlywoodProduct product) async {
    await _db.saveProduct(product);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteProduct(int id) async {
    await _db.deleteProduct(id);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> recordStockMovement({
    required PlywoodProduct product,
    required String type,
    required int quantity,
    required String godownLocation,
    required String partyName,
    required String notes,
    String? targetGodown,
  }) async {
    await _db.recordManualStockMovement(
      product: product,
      type: type,
      quantity: quantity,
      godownLocation: godownLocation,
      partyName: partyName,
      notes: notes,
      createdBy: currentUser?.name ?? 'Admin',
      targetGodownForTransfer: targetGodown,
    );
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> updateStockMovement(
      StockMovement oldMove, StockMovement updatedMove) async {
    await _db.updateStockMovement(oldMove, updatedMove);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteStockMovement(StockMovement move) async {
    await _db.deleteStockMovement(move);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> saveClient(ClientParty client) async {
    await _db.saveClient(client);
    await refreshAll();
  }

  Future<void> deleteClient(int id) async {
    await _db.deleteClient(id);
    await refreshAll();
  }

  Future<void> collectClientPayment(int clientId, double amount) async {
    await _db.recordClientPayment(clientId, amount);
    await refreshAll();
  }

  Future<void> saveVendor(VendorParty vendor) async {
    await _db.saveVendor(vendor);
    await refreshAll();
  }

  Future<void> deleteVendor(int id) async {
    await _db.deleteVendor(id);
    await refreshAll();
  }

  Future<void> payVendorBalance(int vendorId, double amount) async {
    await _db.recordVendorPayment(vendorId, amount);
    await refreshAll();
  }

  Future<void> createSale(SaleOrder order) async {
    await _db.createSaleOrder(order);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> updateSale(SaleOrder oldOrder, SaleOrder newOrder) async {
    await _db.updateSaleOrder(oldOrder, newOrder);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> collectSalePayment(SaleOrder order, double amount) async {
    await _db.collectSalePayment(order, amount);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteSale(SaleOrder order) async {
    await _db.deleteSaleOrder(order);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> createPurchase(PurchaseOrder order) async {
    await _db.createPurchaseOrder(order);
    await refreshAll();
  }

  Future<void> updatePurchase(
      PurchaseOrder oldOrder, PurchaseOrder newOrder) async {
    await _db.updatePurchaseOrder(oldOrder, newOrder);
    await refreshAll();
  }

  Future<void> payPurchase(PurchaseOrder order, double amount) async {
    await _db.payPurchaseOrder(order, amount);
    await refreshAll();
  }

  Future<void> deletePurchase(PurchaseOrder order) async {
    await _db.deletePurchaseOrder(order);
    await refreshAll();
  }

  Future<void> saveUser(AppUser user) async {
    await _db.saveUser(user);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteUser(int id) async {
    await _db.deleteUser(id);
    await refreshAll();
    await _pushCloudIfReady();
  }

  ProductCategory? categoryByName(String name) {
    final matches =
        categories.where((c) => c.name.toLowerCase() == name.toLowerCase());
    return matches.isNotEmpty ? matches.first : null;
  }

  Future<void> saveCategory(ProductCategory category,
      {String? previousName}) async {
    await _db.saveCategory(category, previousName: previousName);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteCategory(int id, {String? reassignCategoryName}) async {
    await _db.deleteCategory(id, reassignCategoryName: reassignCategoryName);
    await refreshAll();
    await _pushCloudIfReady();
  }

  BrandItem? brandByName(String name) {
    final matches =
        brands.where((b) => b.name.toLowerCase() == name.toLowerCase());
    return matches.isNotEmpty ? matches.first : null;
  }

  Future<void> saveBrand(BrandItem brand, {String? previousName}) async {
    await _db.saveBrand(brand, previousName: previousName);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> deleteBrand(int id, {String? reassignBrandName}) async {
    await _db.deleteBrand(id, reassignBrandName: reassignBrandName);
    await refreshAll();
    await _pushCloudIfReady();
  }

  Future<void> clearBusinessData() async {
    await _db.clearBusinessDataKeepUsers();
    await refreshAll();
    await _pushCloudIfReady();
  }

  String generateInvoiceNo() {
    final nextNum = 101 + sales.length;
    return 'INV-${DateTime.now().year}-$nextNum';
  }

  String generatePurchaseBillNo() {
    final nextNum = 8801 + purchases.length;
    return 'PUR-$nextNum';
  }
}
