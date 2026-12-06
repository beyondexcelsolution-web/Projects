import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:aura_salon_pro/main.dart';
import 'package:aura_salon_pro/models/salon_models.dart';
import 'package:aura_salon_pro/services/app_update_service.dart';
import 'package:aura_salon_pro/services/backup_service.dart';
import 'package:aura_salon_pro/services/salon_repository.dart';
import 'package:aura_salon_pro/services/trial_service.dart';
import 'package:aura_salon_pro/screens/trial_expired_screen.dart';

void main() {
  testWidgets('Login screen renders Owner, Technician buttons, Demo banner and Update check link', (WidgetTester tester) async {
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
    expect(find.textContaining('15-Day Client Demo'), findsOneWidget);
    expect(find.text('Check App Updates & Release Notes'), findsOneWidget);
    await tester.runAsync(() async {
      await tmpDir.delete(recursive: true);
    });
  });

  test('Full lifecycle, clear dummy data, and 15-day demo trial lock + activation', () async {
    final tmpDir = await Directory.systemTemp.createTemp('salon_life_test_');
    BackupService.instance.configurePreUpdateDirForTesting(tmpDir.path);
    SharedPreferences.setMockInitialValues({});
    final repo = SalonRepository();
    await repo.init();

    // 1. Check 15-day trial starts active, expires after 16 days, and unlocks with key
    final initialTrial = await TrialService.getTrialStatus();
    expect(initialTrial.isExpired, false);
    expect(initialTrial.daysLeft, 15);

    final expiredTrial = await TrialService.getTrialStatus(
      nowOverride: DateTime.now().add(const Duration(days: 16)),
    );
    expect(expiredTrial.isExpired, true);

    final actType = await TrialService.activateWithKey('AURASALON2026');
    expect(actType, KeyActivationType.lifetime);
    final unlockedTrial = await TrialService.getTrialStatus(
      nowOverride: DateTime.now().add(const Duration(days: 90)),
    );
    expect(unlockedTrial.isActivated, true);
    expect(unlockedTrial.isExpired, false);

    // 2. Owner creates split visit & completes it
    await repo.login('owner', 'owner123');
    final services = await repo.getServices();
    final cart = [
      BillCartItem(itemType: 'service', service: services[1]),
      BillCartItem(itemType: 'service', service: services[2]),
      BillCartItem(itemType: 'service', service: services[5]),
    ];

    final visit = await repo.createVisit(
      customerName: 'Neha Sharma',
      customerPhone: '9000000099',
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

    // 3. Clear all dummy data leaves customers & bills empty while keeping services
    await repo.clearDummyData(clearCatalogAndStaff: false);
    expect((await repo.getCustomersDirectory()).isEmpty, true);
    expect((await repo.getBills()).isEmpty, true);
    expect((await repo.getServices()).length, 20);

    await tmpDir.delete(recursive: true);
  });

  testWidgets('Expired trial locks app with TrialExpiredScreen', (WidgetTester tester) async {
    late SalonRepository repo;
    late Directory tmpDir;
    await tester.runAsync(() async {
      tmpDir = await Directory.systemTemp.createTemp('salon_exp_test_');
      BackupService.instance.configurePreUpdateDirForTesting(tmpDir.path);
      SharedPreferences.setMockInitialValues({
        'salon_trial_activated': 'false',
        'salon_trial_first_launch': DateTime.now().subtract(const Duration(days: 20)).toIso8601String(),
        'salon_trial_expiry': DateTime.now().subtract(const Duration(days: 5)).toIso8601String(),
        'salon_trial_last_active': DateTime.now().subtract(const Duration(days: 5)).toIso8601String(),
      });
      repo = SalonRepository();
      await repo.init();
    });

    await tester.pumpWidget(AuraSalonApp(repo: repo));
    await tester.pumpAndSettle();

    expect(find.byType(TrialExpiredScreen), findsOneWidget);
    expect(find.text('15-Day Demo Trial Expired'), findsOneWidget);
    await tester.runAsync(() async {
      await tmpDir.delete(recursive: true);
    });
  });

  test('Pre-update backup ZIP auto-reconnects database + update manifest parsing', () async {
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
        fromVersion: '1.0.1',
      );
      expect(backupRes.billsCount >= 7, true);

      SharedPreferences.setMockInitialValues({});
      final repo2 = SalonRepository();
      await repo2.init();
      expect(repo2.salon.name, 'Royal Glow Studio Updated');

      final remote = AppUpdateService.parseManifest(
        {
          'version': '1.0.2',
          'version_code': 3,
          'release_date': '07-Dec-2026',
          'changes': ['Added thermal receipt print'],
          'download_url': 'https://example.com/Aura_Salon_Pro.apk',
          'filesize_bytes': 23000000,
        },
        const LocalAppVersion(versionName: '1.0.1', versionCode: 2),
      );
      expect(remote.hasUpdate, true);
    } finally {
      await tmpDir.delete(recursive: true);
    }
  });
}
