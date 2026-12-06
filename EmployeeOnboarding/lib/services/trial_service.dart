import '../data/db/app_database.dart';

enum KeyActivationType {
  invalid,
  lifetime,
  trialReset7Days,
  trialReset15Days,
  trialReset30Days,
}

class TrialStatus {
  const TrialStatus({
    required this.isExpired,
    required this.isActivated,
    required this.daysLeft,
    required this.hoursLeft,
    required this.expiryDate,
  });

  final bool isExpired;
  final bool isActivated;
  final int daysLeft;
  final int hoursLeft;
  final DateTime expiryDate;
}

/// Manages the 15-day client demo trial window, clock-tamper checks,
/// and license/extension key activation stored in SQLite (`app_meta`).
class TrialService {
  TrialService._();

  static const int trialDays = 15;
  static const String masterActivationKey = 'PGHR2026';

  static Future<TrialStatus> getTrialStatus({DateTime? nowOverride}) async {
    final db = AppDatabase.instance;

    final isActivated =
        await db.getMeta('trial_activated', defaultValue: 'false');
    if (isActivated.toLowerCase() == 'true') {
      final now = nowOverride ?? DateTime.now();
      return TrialStatus(
        isExpired: false,
        isActivated: true,
        daysLeft: 999,
        hoursLeft: 9999,
        expiryDate: now.add(const Duration(days: 3650)),
      );
    }

    final now = nowOverride ?? DateTime.now();
    final firstLaunchStr = await db.getMeta('trial_first_launch');
    final expiryStr = await db.getMeta('trial_expiry_date');
    final lastActiveStr = await db.getMeta('trial_last_active');

    late final DateTime expiryDate;

    if (firstLaunchStr.isEmpty || expiryStr.isEmpty) {
      expiryDate = now.add(const Duration(days: trialDays));
      await db.setMeta('trial_first_launch', now.toIso8601String());
      await db.setMeta('trial_expiry_date', expiryDate.toIso8601String());
      await db.setMeta('trial_last_active', now.toIso8601String());
    } else {
      expiryDate = DateTime.tryParse(expiryStr) ??
          now.add(const Duration(days: trialDays));
      final lastActive = DateTime.tryParse(lastActiveStr);

      // Clock tamper detection: device clock turned back by > 1 hour
      if (lastActive != null &&
          now.isBefore(lastActive.subtract(const Duration(hours: 1)))) {
        return TrialStatus(
          isExpired: true,
          isActivated: false,
          daysLeft: 0,
          hoursLeft: 0,
          expiryDate: expiryDate,
        );
      }

      await db.setMeta('trial_last_active', now.toIso8601String());
    }

    final difference = expiryDate.difference(now);
    final isExpired = difference.isNegative || difference.inSeconds <= 0;
    final daysLeft = difference.inDays.clamp(0, trialDays);
    final hoursLeft = difference.inHours.clamp(0, trialDays * 24);

    return TrialStatus(
      isExpired: isExpired,
      isActivated: false,
      daysLeft: daysLeft,
      hoursLeft: hoursLeft,
      expiryDate: expiryDate,
    );
  }

  static Future<void> resetTrialPeriod({
    int days = trialDays,
    DateTime? nowOverride,
  }) async {
    final db = AppDatabase.instance;
    final now = nowOverride ?? DateTime.now();
    final expiryDate = now.add(Duration(days: days));
    await db.setMeta('trial_activated', 'false');
    await db.setMeta('trial_first_launch', now.toIso8601String());
    await db.setMeta('trial_expiry_date', expiryDate.toIso8601String());
    await db.setMeta('trial_last_active', now.toIso8601String());
  }

  static Future<KeyActivationType> activateWithKey(String enteredKey) async {
    final cleanKey = enteredKey.trim().toUpperCase();

    if (cleanKey == masterActivationKey ||
        cleanKey == 'PRO-HR-UNLOCK' ||
        cleanKey == 'LIFETIME2026' ||
        cleanKey == 'BEYONDEXCEL2026') {
      await AppDatabase.instance.setMeta('trial_activated', 'true');
      return KeyActivationType.lifetime;
    }

    if (cleanKey == 'DEMO7' ||
        cleanKey == 'RESET7' ||
        cleanKey == 'TRIAL7' ||
        cleanKey == 'EXTEND7') {
      await resetTrialPeriod(days: 7);
      return KeyActivationType.trialReset7Days;
    }

    if (cleanKey == 'DEMO15' ||
        cleanKey == 'RESET15' ||
        cleanKey == 'TRIAL15' ||
        cleanKey == 'EXTEND15') {
      await resetTrialPeriod(days: 15);
      return KeyActivationType.trialReset15Days;
    }

    if (cleanKey == 'DEMO30' ||
        cleanKey == 'RESET30' ||
        cleanKey == 'TRIAL30' ||
        cleanKey == 'EXTEND30') {
      await resetTrialPeriod(days: 30);
      return KeyActivationType.trialReset30Days;
    }

    return KeyActivationType.invalid;
  }
}
