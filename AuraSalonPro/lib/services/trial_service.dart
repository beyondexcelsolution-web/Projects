import 'package:shared_preferences/shared_preferences.dart';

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

/// Manages the 15-day client demo trial window, clock-rollback tamper detection,
/// and instant license / extension key activation.
class TrialService {
  TrialService._();

  static const int trialDays = 15;
  static const String masterActivationKey = 'AURASALON2026';

  static const String _kActivated = 'salon_trial_activated';
  static const String _kFirstLaunch = 'salon_trial_first_launch';
  static const String _kExpiry = 'salon_trial_expiry';
  static const String _kLastActive = 'salon_trial_last_active';

  static Future<TrialStatus> getTrialStatus({DateTime? nowOverride}) async {
    final prefs = await SharedPreferences.getInstance();
    final isActivated = (prefs.getString(_kActivated) ?? 'false').toLowerCase() == 'true';
    final now = nowOverride ?? DateTime.now();

    if (isActivated) {
      return TrialStatus(
        isExpired: false,
        isActivated: true,
        daysLeft: 999,
        hoursLeft: 9999,
        expiryDate: now.add(const Duration(days: 3650)),
      );
    }

    final firstLaunchStr = prefs.getString(_kFirstLaunch) ?? '';
    final expiryStr = prefs.getString(_kExpiry) ?? '';
    final lastActiveStr = prefs.getString(_kLastActive) ?? '';

    late final DateTime expiryDate;
    if (firstLaunchStr.isEmpty || expiryStr.isEmpty) {
      expiryDate = now.add(const Duration(days: trialDays));
      await prefs.setString(_kFirstLaunch, now.toIso8601String());
      await prefs.setString(_kExpiry, expiryDate.toIso8601String());
      await prefs.setString(_kLastActive, now.toIso8601String());
    } else {
      expiryDate = DateTime.tryParse(expiryStr) ?? now.add(const Duration(days: trialDays));
      final lastActive = DateTime.tryParse(lastActiveStr);

      // Clock tamper detection: device clock turned back by > 1 hour
      if (lastActive != null && now.isBefore(lastActive.subtract(const Duration(hours: 1)))) {
        return TrialStatus(
          isExpired: true,
          isActivated: false,
          daysLeft: 0,
          hoursLeft: 0,
          expiryDate: expiryDate,
        );
      }
      await prefs.setString(_kLastActive, now.toIso8601String());
    }

    final diff = expiryDate.difference(now);
    final isExpired = diff.isNegative || diff.inSeconds <= 0;
    final daysLeft = diff.inDays.clamp(0, trialDays);
    final hoursLeft = diff.inHours.clamp(0, trialDays * 24);

    return TrialStatus(
      isExpired: isExpired,
      isActivated: false,
      daysLeft: daysLeft,
      hoursLeft: hoursLeft,
      expiryDate: expiryDate,
    );
  }

  static Future<void> resetTrialPeriod({int days = trialDays, DateTime? nowOverride}) async {
    final prefs = await SharedPreferences.getInstance();
    final now = nowOverride ?? DateTime.now();
    final expiryDate = now.add(Duration(days: days));
    await prefs.setString(_kActivated, 'false');
    await prefs.setString(_kFirstLaunch, now.toIso8601String());
    await prefs.setString(_kExpiry, expiryDate.toIso8601String());
    await prefs.setString(_kLastActive, now.toIso8601String());
  }

  static Future<KeyActivationType> activateWithKey(String enteredKey) async {
    final cleanKey = enteredKey.trim().toUpperCase();
    final prefs = await SharedPreferences.getInstance();

    if (cleanKey == masterActivationKey ||
        cleanKey == 'SALON2026' ||
        cleanKey == 'LIFETIME2026' ||
        cleanKey == 'BEYONDEXCEL2026') {
      await prefs.setString(_kActivated, 'true');
      return KeyActivationType.lifetime;
    }

    if (cleanKey == 'DEMO7' || cleanKey == 'EXTEND7') {
      await resetTrialPeriod(days: 7);
      return KeyActivationType.trialReset7Days;
    }
    if (cleanKey == 'DEMO15' || cleanKey == 'EXTEND15') {
      await resetTrialPeriod(days: 15);
      return KeyActivationType.trialReset15Days;
    }
    if (cleanKey == 'DEMO30' || cleanKey == 'EXTEND30') {
      await resetTrialPeriod(days: 30);
      return KeyActivationType.trialReset30Days;
    }

    return KeyActivationType.invalid;
  }
}
