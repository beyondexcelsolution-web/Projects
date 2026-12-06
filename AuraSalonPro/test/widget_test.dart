import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:aura_salon_pro/main.dart';
import 'package:aura_salon_pro/models/salon_models.dart';
import 'package:aura_salon_pro/services/app_update_service.dart';
import 'package:aura_salon_pro/services/backup_service.dart';
import 'package:aura_salon_pro/services/salon_repository.dart';

void main() {
  testWidgets('Login screen renders Owner, Technician buttons and Update check link', (WidgetTester tester) async {
    late SalonRepository repo;
    late Directory tmpDir;
    await tester.runAsync(() async {
      tmpDir = await Directory.systemTemp.createTemp('salon_ui_test_');
      BackupService.instance.configurePreUpdateDirForTesting(tmpDir.path);
      SharedPreferences.setMockInitialValues({});
      repo = SalonRepository();
      await repo.init();
    });

    await tester.pumpWidget(AuraSalonApp(repo: repo));
    await tester.pumpAndSettle();

    expect(find.text('Aura Salon Pro'), findsOneWidget);
    expect(find.text('Owner (Admin)'), findsOneWidget);
    expect(find.text('Tech (Priya)'), findsOneWidget);
    expect(find.text('Check App Updates & Release Notes'), findsOneWidget);
    await tester.runAsync(() async {
      await tmpDir.delete(recursive: true);
    });
  });

  test('Full lifecycle: Pay-Before-Service, Technician privacy lock, and Stock Reconcile', () async {
    final tmpDir = await Directory.systemTemp.createTemp('salon_life_test_');
    BackupService.instance.configurePreUpdateDirForTesting(tmpDir.path);
    SharedPreferences.setMockInitialValues({});
    final repo = SalonRepository();
    await repo.init();

    await repo.login('owner', 'owner123');
    final services = await repo.getServices();
    final cart = [
      BillCartItem(itemType: 'service', service: services[1]),
      BillCartItem(itemType: 'service', service: services[2]),
      BillCartItem(itemType: 'service', service: services[5]),
    ];

    final visit = await repo.createVisit(
      customerName: 'Neha Sharma',
      customerPhone: '9812345678',
      technicianId: 3,
      items: cart,
      discountAmount: 100,
      paymentTiming: 'before_service',
      payNow: true,
      paymentMode: 'split',
      cashPaid: 3000,
    );
    expect(visit.totalAmount, 8000);
    expect(visit.cashPaid, 3000);
    expect(visit.upiPaid, 5000);
    expect(visit.isPaid, true);

    final done = await repo.updateVisitStatus(visit.id, 'completed');
    expect(done.visitStatus, 'completed');

    final variance = await repo.reconcileInventory(5, 2, note: 'Physical count');
    expect(variance, -1);
    final logs = await repo.getInventoryLogs();
    expect(logs.first.actionType, 'reconcile');

    repo.logout();
    await repo.login('rahul', 'emp123');
    final techJobs = await repo.getBills(visitStatus: 'active');
    for (final job in techJobs) {
      expect(job.customerPhone, '');
      expect(job.customerName.startsWith('Guest (Token'), true);
    }
    await tmpDir.delete(recursive: true);
  });

  test('Pre-update backup ZIP auto-reconnects database on fresh startup + update manifest parsing', () async {
    final tmpDir = await Directory.systemTemp.createTemp('salon_backup_test_');
    try {
      BackupService.instance.configurePreUpdateDirForTesting(tmpDir.path);
      SharedPreferences.setMockInitialValues({});
      final repo1 = SalonRepository();
      await repo1.init();
      await repo1.login('owner', 'owner123');
      await repo1.updateSalonConfig(name: 'Royal Glow Studio Updated');

      final backupRes = await BackupService.instance.createPreUpdateBackupZip(
        databaseSnapshot: repo1.exportDatabaseSnapshot(),
        fromVersion: '1.0.0',
      );
      expect(backupRes.billsCount >= 7, true);

      // Simulate fresh app startup after overwrite where SharedPreferences is empty
      SharedPreferences.setMockInitialValues({});
      final repo2 = SalonRepository();
      await repo2.init();
      expect(repo2.salon.name, 'Royal Glow Studio Updated');

      final remote = AppUpdateService.parseManifest(
        {
          'version': '1.0.1',
          'version_code': 2,
          'release_date': '07-Dec-2026',
          'changes': ['Added thermal receipt print', 'Faster QR loading'],
          'download_url': 'https://example.com/Aura_Salon_Pro.apk',
          'filesize_bytes': 23000000,
        },
        const LocalAppVersion(versionName: '1.0.0', versionCode: 1),
      );
      expect(remote.hasUpdate, true);
      expect(remote.changes.length, 2);
    } finally {
      await tmpDir.delete(recursive: true);
    }
  });
}
