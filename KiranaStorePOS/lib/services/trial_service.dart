import '../database/db_helper.dart';

enum KeyActivationType {
  invalid,
  lifetime,
  trialReset7Days,
  trialReset15Days,
  trialReset30Days,
}

class TrialStatus {
  final bool isExpired;
  final bool isActivated;
  final int daysLeft;
  final int hoursLeft;
  final DateTime expiryDate;

  TrialStatus({
    required this.isExpired,
    required this.isActivated,
    required this.daysLeft,
    required this.hoursLeft,
    required this.expiryDate,
  });
}

class TrialService {
  static const int trialDays = 7;
  static const String masterActivationKey = 'KIRANA2026';

  /// Evaluates trial validity and returns current status
  static Future<TrialStatus> getTrialStatus() async {
    final db = DatabaseHelper.instance;

    // 1. Check if user activated the full version
    final isActivated = await db.getSetting('trial_activated', defaultValue: 'false');
    if (isActivated.toLowerCase() == 'true') {
      return TrialStatus(
        isExpired: false,
        isActivated: true,
        daysLeft: 999,
        hoursLeft: 9999,
        expiryDate: DateTime.now().add(const Duration(days: 3650)),
      );
    }

    final now = DateTime.now();

    // 2. Read first launch date
    String firstLaunchStr = await db.getSetting('trial_first_launch');
    String expiryStr = await db.getSetting('trial_expiry_date');
    String lastActiveStr = await db.getSetting('trial_last_active');

    DateTime expiryDate;

    if (firstLaunchStr.isEmpty || expiryStr.isEmpty) {
      // First ever launch: initialize 7-day trial timer
      expiryDate = now.add(const Duration(days: trialDays));
      await db.setSetting('trial_first_launch', now.toIso8601String());
      await db.setSetting('trial_expiry_date', expiryDate.toIso8601String());
      await db.setSetting('trial_last_active', now.toIso8601String());
    } else {
      expiryDate = DateTime.tryParse(expiryStr) ?? now.add(const Duration(days: trialDays));
      final lastActive = DateTime.tryParse(lastActiveStr);

      // Tamper detection: if device clock was turned backwards by more than 1 day
      if (lastActive != null && now.isBefore(lastActive.subtract(const Duration(hours: 1)))) {
        return TrialStatus(
          isExpired: true,
          isActivated: false,
          daysLeft: 0,
          hoursLeft: 0,
          expiryDate: expiryDate,
        );
      }

      await db.setSetting('trial_last_active', now.toIso8601String());
    }

    // 3. Calculate remaining duration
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

  /// Reset trial period for testing or demo extensions
  static Future<void> resetTrialPeriod({int days = 7}) async {
    final db = DatabaseHelper.instance;
    final now = DateTime.now();
    final expiryDate = now.add(Duration(days: days));
    await db.setSetting('trial_activated', 'false');
    await db.setSetting('trial_first_launch', now.toIso8601String());
    await db.setSetting('trial_expiry_date', expiryDate.toIso8601String());
    await db.setSetting('trial_last_active', now.toIso8601String());
  }

  /// Unlock full lifetime version or extend demo trial with valid key
  static Future<KeyActivationType> activateWithKey(String enteredKey) async {
    final cleanKey = enteredKey.trim().toUpperCase();

    // 1. Full Lifetime Unlock Keys
    if (cleanKey == masterActivationKey ||
        cleanKey == 'PRO-KIRANA-UNLOCK' ||
        cleanKey == 'LIFETIME2026' ||
        cleanKey == 'KIRANAPRO') {
      await DatabaseHelper.instance.setSetting('trial_activated', 'true');
      return KeyActivationType.lifetime;
    }

    // 2. 7-Day Demo Extension Keys
    if (cleanKey == 'DEMO7' ||
        cleanKey == 'RESET7' ||
        cleanKey == 'TRIAL7' ||
        cleanKey == 'EXTEND7') {
      await resetTrialPeriod(days: 7);
      return KeyActivationType.trialReset7Days;
    }

    // 3. 15-Day Demo Extension Keys
    if (cleanKey == 'DEMO15' ||
        cleanKey == 'RESET15' ||
        cleanKey == 'TRIAL15' ||
        cleanKey == 'EXTEND15') {
      await resetTrialPeriod(days: 15);
      return KeyActivationType.trialReset15Days;
    }

    // 4. 30-Day Demo Extension Keys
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
