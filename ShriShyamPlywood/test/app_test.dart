import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:plystock_app/models/models.dart';
import 'package:plystock_app/providers/app_provider.dart';
import 'package:plystock_app/services/app_update_service.dart';
import 'package:plystock_app/services/database_service.dart';
import 'package:plystock_app/services/firebase_sync_service.dart';
import 'package:plystock_app/theme/app_theme.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  sqfliteFfiInit();
  databaseFactory = databaseFactoryFfi;

  late Directory tempDir;

  setUp(() async {
    tempDir = await Directory.systemTemp.createTemp('plystock_test_');
    await DatabaseService.instance.close();
    DatabaseService.instance.customDbPath = '${tempDir.path}/test.db';
  });

  tearDown(() async {
    await DatabaseService.instance.close();
    if (await tempDir.exists()) {
      await tempDir.delete(recursive: true);
    }
  });

  test('Database seeds Shri Shyam categories, brands, products & RBAC', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();

    expect(provider.businessName, 'Shri Shyam Plywoods & Tools');
    expect(provider.categoryNames, containsAll([
      'HDHMR',
      'PLY WOOD',
      'LAMINATE',
      'MOLDING',
      'LAUBER',
      'ACP',
      'HPL',
      'Hardware',
    ]));

    final hardware = provider.categoryByName('Hardware');
    expect(hardware, isNotNull);
    expect(hardware!.subCategories,
        containsAll(['Intech', '3D Kabja', 'Channel', 'Quadro']));
    expect(provider.categoryByName('HDHMR')!.fieldKeys,
        containsAll(['brand', 'colour', 'hsn', 'thickness', 'size', 'godown', 'rack', 'pRate', 'sRate', 'grade']));
    expect(provider.categoryByName('MOLDING')!.fieldKeys,
        containsAll(['brand', 'materialName', 'size', 'design', 'hsn', 'pRate', 'sRate']));

    expect(provider.brands.length, greaterThanOrEqualTo(5));
    expect(provider.products, isEmpty);
    expect(provider.sales, isEmpty);
    expect(provider.movements, isEmpty);
    expect(provider.users.length, 1);
    expect(provider.users.first.isAdmin, isTrue);
  });

  test('Category Master supports add, rename with propagation, and delete', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();

    await provider.saveProduct(PlywoodProduct(
      name: 'CenturyPly • PLY WOOD (18mm)',
      category: 'PLY WOOD',
      brand: 'CenturyPly',
      thickness: '18mm',
      sheetSize: '8x4 ft',
      godownLocation: 'Main Godown',
      stockQty: 10,
      purchaseRate: 2000,
      sellingRate: 2500,
      updatedAt: DateTime.now(),
    ));

    await provider.saveCategory(ProductCategory(
      name: 'WPC Board',
      defaultGstPercent: 18,
      createdAt: DateTime.now(),
    ));

    final wpc = provider.categoryByName('WPC Board');
    expect(wpc, isNotNull);

    final ply = provider.categoryByName('PLY WOOD')!;
    await provider.saveCategory(
      ply.copyWith(name: 'PLYWOOD PRO'),
      previousName: 'PLY WOOD',
    );
    expect(provider.products.any((p) => p.category == 'PLYWOOD PRO'), isTrue);

    await provider.deleteCategory(wpc!.id!);
    expect(provider.categoryByName('WPC Board'), isNull);
  });

  test('Brand Master supports add, rename with product propagation, and delete', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();

    await provider.saveProduct(PlywoodProduct(
      name: 'CenturyPly • PLY WOOD',
      category: 'PLY WOOD',
      brand: 'CenturyPly',
      godownLocation: 'Main Godown',
      stockQty: 10,
      purchaseRate: 2000,
      sellingRate: 2500,
      updatedAt: DateTime.now(),
    ));

    await provider.saveBrand(BrandItem(
      name: 'Shyam Gold Ply',
      createdAt: DateTime.now(),
    ));
    final added = provider.brandByName('Shyam Gold Ply');
    expect(added, isNotNull);

    final century = provider.brandByName('CenturyPly')!;
    await provider.saveBrand(
      century.copyWith(name: 'Century Pro'),
      previousName: 'CenturyPly',
    );
    expect(provider.products.any((p) => p.brand == 'Century Pro'), isTrue);

    await provider.deleteBrand(added!.id!);
    expect(provider.brandByName('Shyam Gold Ply'), isNull);
  });

  test('Products auto-build display title and support manual custom fields', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();

    final autoName = PlywoodProduct.buildDisplayName(
      category: 'MOLDING',
      brand: 'CustomBrand',
      thickness: '12mm',
      sheetSize: '10 ft',
      code: 'MLD-99',
    );
    await provider.saveProduct(PlywoodProduct(
      name: autoName,
      sku: 'MLD-99',
      category: 'MOLDING',
      brand: 'CustomBrand',
      thickness: '12mm',
      sheetSize: '10 ft',
      godownLocation: 'Showroom Front',
      rackBay: 'R-9',
      unitLabel: 'Lengths',
      stockQty: 50,
      purchaseRate: 120,
      sellingRate: 180,
      customFields: const {'Finish': 'Matte Gold'},
      updatedAt: DateTime.now(),
    ));

    final saved = provider.products.firstWhere((p) => p.sku == 'MLD-99');
    expect(saved.name, contains('CustomBrand • MOLDING'));
    expect(saved.customFields['Finish'], 'Matte Gold');
  });

  test('Sale edit and delete atomically adjust stock', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();
    final admin = provider.users.firstWhere((u) => u.isAdmin);
    provider.loginWithPin(admin, admin.pin);

    await provider.saveProduct(PlywoodProduct(
      name: 'Greenply • PLY WOOD (18mm)',
      category: 'PLY WOOD',
      brand: 'Greenply',
      thickness: '18mm',
      sheetSize: '8x4 ft',
      lengthFt: 8,
      widthFt: 4,
      godownLocation: 'Main Godown',
      stockQty: 50,
      purchaseRate: 1600,
      sellingRate: 2000,
      updatedAt: DateTime.now(),
    ));

    final product = provider.products.first;
    final initialQty = product.stockQty;

    final saleOrder = SaleOrder(
      invoiceNo: 'INV-TEST-1',
      clientName: 'Walk-in Customer',
      saleDate: DateTime.now(),
      subtotal: 10000,
      totalAmount: 10000,
      paidAmount: 4000,
      paymentStatus: 'Partial',
      createdBy: admin.name,
      items: [
        OrderLineItem(
          productId: product.id!,
          productName: product.name,
          thickness: product.thickness,
          sheetSize: product.sheetSize,
          quantity: 5,
          sqFtPerSheet: product.sqFtPerSheet,
          unitRate: 2000,
          costRate: product.purchaseRate,
        ),
      ],
    );
    await provider.createSale(saleOrder);

    final createdSale = provider.sales.firstWhere((s) => s.invoiceNo == 'INV-TEST-1');
    expect(provider.products.firstWhere((p) => p.id == product.id).stockQty,
        initialQty - 5);

    final editedSale = SaleOrder(
      id: createdSale.id,
      invoiceNo: createdSale.invoiceNo,
      clientName: createdSale.clientName,
      saleDate: createdSale.saleDate,
      subtotal: 16000,
      totalAmount: 16000,
      paidAmount: 16000,
      paymentStatus: 'Paid',
      createdBy: createdSale.createdBy,
      items: [
        OrderLineItem(
          productId: product.id!,
          productName: product.name,
          thickness: product.thickness,
          sheetSize: product.sheetSize,
          quantity: 8,
          sqFtPerSheet: product.sqFtPerSheet,
          unitRate: 2000,
          costRate: product.purchaseRate,
        ),
      ],
    );
    await provider.updateSale(createdSale, editedSale);
    expect(provider.products.firstWhere((p) => p.id == product.id).stockQty,
        initialQty - 8);

    final updatedSale = provider.sales.firstWhere((s) => s.id == createdSale.id);
    await provider.deleteSale(updatedSale);
    expect(provider.products.firstWhere((p) => p.id == product.id).stockQty,
        initialQty);
  });

  test('Full snapshot backup export and restore round-trip', () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();
    await provider.saveProduct(PlywoodProduct(
      name: 'Backup Test Plywood',
      category: 'PLY WOOD',
      brand: 'CenturyPly',
      godownLocation: 'Main Godown',
      stockQty: 25,
      purchaseRate: 1500,
      sellingRate: 1900,
      updatedAt: DateTime.now(),
    ));
    final snapshot = await DatabaseService.instance.exportFullSnapshot();
    final expectedProducts = provider.products.length;

    await provider.clearBusinessData();
    expect(provider.products, isEmpty);

    await DatabaseService.instance.restoreFullSnapshot(snapshot);
    await provider.refreshAll();
    expect(provider.products.length, expectedProducts);
  });

  test('AppTheme uses light brightness (no black/dark theme)', () {
    expect(AppTheme.lightTheme.brightness, Brightness.light);
    expect(AppColors.background, const Color(0xFFFAF7F2));
  });

  test('StaffJoinPayload QR encode/decode & effectiveStaffId work cleanly', () {
    const payload = StaffJoinPayload(
      godownId: 'SHYAM-01',
      staffId: 'EMP-01',
      pin: '2222',
    );
    final parsed = StaffJoinPayload.tryParseQr(payload.toQrJson());
    expect(parsed, isNotNull);
    expect(parsed!.godownId, 'SHYAM-01');
    expect(parsed.staffId, 'EMP-01');
    expect(parsed.pin, '2222');

    expect(StaffJoinPayload.tryParseQr('{"app":"other"}'), isNull);
    expect(StaffJoinPayload.tryParseQr('not json'), isNull);

    final fallbackUser = AppUser(
      id: 7,
      name: 'Ramesh',
      pin: '1111',
      role: 'Staff',
      permissions: const {},
      createdAt: DateTime(2026, 11, 28),
    );
    expect(fallbackUser.effectiveStaffId, 'EMP-07');
  });

  test('Cloud state export and apply round-trip syncs products, brands & users',
      () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();
    await provider.saveProduct(PlywoodProduct(
      name: 'Cloud Test HDHMR',
      category: 'HDHMR',
      brand: 'Action Tesa',
      godownLocation: 'Main Godown',
      stockQty: 12,
      purchaseRate: 1700,
      sellingRate: 2100,
      updatedAt: DateTime.now(),
    ));
    final initialCount = provider.products.length;

    await provider.saveBrand(BrandItem(
      name: 'CloudTestBrand',
      createdAt: DateTime.now(),
    ));
    final cloudState = await DatabaseService.instance.exportCloudState();

    await provider.clearBusinessData();
    expect(provider.products, isEmpty);

    await DatabaseService.instance.applyCloudState(cloudState);
    await provider.refreshAll();
    expect(provider.products.length, initialCount);
    expect(provider.brandByName('CloudTestBrand'), isNotNull);
    expect(provider.users.any((u) => u.isAdmin), isTrue);
  });

  test('AppUpdateService parses manifest and detects newer versions cleanly', () {
    const rawManifest = '''
    {
      "version": "1.2.0",
      "version_code": 3,
      "release_date": "07-Dec-2026",
      "changes": ["Fast rate editor", "Auto-backup before update"],
      "download_url": "https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/ShriShyamPlywood/installer_output/ShriShyamPly.apk",
      "filesize_bytes": 68000000
    }
    ''';

    final newer = AppUpdateService.parseManifest(
      rawManifest,
      current: const LocalAppVersion(versionName: '1.1.0', versionCode: 2),
    );
    expect(newer.hasUpdate, isTrue);
    expect(newer.version, '1.2.0');
    expect(newer.changes, ['Fast rate editor', 'Auto-backup before update']);

    final same = AppUpdateService.parseManifest(
      rawManifest,
      current: const LocalAppVersion(versionName: '1.2.0', versionCode: 3),
    );
    expect(same.hasUpdate, isFalse);
    expect(AppUpdateService.compareSemver('1.10.0', '1.2.0'), greaterThan(0));
  });

  test('First-time admin setup accepts admin/admin@1234 and saves custom ID & password',
      () async {
    final provider = AppProvider()
      ..enableCloudSync = false
      ..enableUpdateCheck = false
      ..enableAutoBackup = false;
    await provider.initialize();

    expect(provider.needsAdminInitialSetup, isTrue);
    expect(provider.verifyInitialAdminOtp('admin', 'wrong'), isFalse);
    expect(provider.verifyInitialAdminOtp('other', 'admin@1234'), isFalse);
    expect(provider.verifyInitialAdminOtp('admin', 'admin@1234'), isTrue);

    await provider.completeAdminInitialSetup(
      adminName: 'Ramesh Owner',
      newAdminId: 'shyam_owner',
      newPassword: 'Shyam@9090',
    );

    expect(provider.needsAdminInitialSetup, isFalse);
    expect(provider.syncGodownId, startsWith('SHYAM-'));
    expect(provider.syncGodownId, isNot('SHYAM-01'));
    expect(provider.currentUser, isNotNull);
    expect(provider.currentUser!.effectiveStaffId, 'shyam_owner');
    expect(provider.currentUser!.pin, 'Shyam@9090');

    provider.logout();
    final updatedAdmin = provider.users.firstWhere((u) => u.isAdmin);
    expect(provider.loginWithPin(updatedAdmin, 'admin@1234'), isFalse);
    expect(provider.loginWithPin(updatedAdmin, 'Shyam@9090'), isTrue);

    await provider.saveBackupPreference('drive_gmail_id', 'client@gmail.com');
    await provider.saveBackupPreference('auto_backup_enabled', '1');
    expect(provider.settings['drive_gmail_id'], 'client@gmail.com');
    expect(provider.settings['auto_backup_enabled'], '1');
  });
}
