import 'database_service.dart';
import 'trial_marker_io.dart'
    if (dart.library.html) 'trial_marker_web.dart';

class DemoTrialStatus {
  final DateTime firstLaunchAt;
  final DateTime expiryAt;
  final DateTime checkedAt;
  final int daysRemaining;
  final int hoursRemaining;
  final bool isExpired;
  final bool clockTampered;

  const DemoTrialStatus({
    required this.firstLaunchAt,
    required this.expiryAt,
    required this.checkedAt,
    required this.daysRemaining,
    required this.hoursRemaining,
    required this.isExpired,
    this.clockTampered = false,
  });

  String get badgeText {
    if (isExpired) return 'Demo Expired';
    if (daysRemaining <= 1) {
      return hoursRemaining <= 1
          ? 'Demo: <1 hr left'
          : 'Demo: $hoursRemaining hrs left';
    }
    return '7-Day Demo: $daysRemaining days left';
  }
}

class DemoTrialService {
  static const int demoDays = 7;
  static const String _keyFirstLaunch = 'demo_first_launch_at';
  static const String _keyLastSeen = 'demo_last_seen_at';

  static String? customMarkerDir;

  static DemoTrialStatus evaluate({
    required DateTime firstLaunchAt,
    required DateTime lastSeenAt,
    required DateTime now,
  }) {
    final expiryAt = firstLaunchAt.add(const Duration(days: demoDays));
    final clockTampered =
        now.isBefore(lastSeenAt.subtract(const Duration(hours: 2)));
    final isExpired = clockTampered || !now.isBefore(expiryAt);

    final diff = expiryAt.difference(now);
    final totalHours = diff.inHours.clamp(0, demoDays * 24);
    final daysRemaining =
        isExpired ? 0 : (diff.inSeconds / Duration.secondsPerDay).ceil().clamp(1, demoDays);

    return DemoTrialStatus(
      firstLaunchAt: firstLaunchAt,
      expiryAt: expiryAt,
      checkedAt: now,
      daysRemaining: daysRemaining,
      hoursRemaining: isExpired ? 0 : totalHours,
      isExpired: isExpired,
      clockTampered: clockTampered,
    );
  }

  static Future<DemoTrialStatus> checkAndUpdate({DateTime? nowOverride}) async {
    final now = nowOverride ?? DateTime.now();
    final db = DatabaseService.instance;
    final settings = await db.getSettings();

    DateTime? dbFirst = DateTime.tryParse(settings[_keyFirstLaunch] ?? '');
    DateTime? dbLast = DateTime.tryParse(settings[_keyLastSeen] ?? '');

    DateTime? fileFirst;
    DateTime? fileLast;
    final marker = await readTrialMarkerFile(customMarkerDir);
    if (marker != null) {
      fileFirst = DateTime.tryParse(marker['first'] ?? '');
      fileLast = DateTime.tryParse(marker['last'] ?? '');
    }

    // Use earliest known firstLaunch and latest known lastSeen so backup restores cannot reset the demo.
    DateTime firstLaunch;
    if (dbFirst != null && fileFirst != null) {
      firstLaunch = dbFirst.isBefore(fileFirst) ? dbFirst : fileFirst;
    } else {
      firstLaunch = dbFirst ?? fileFirst ?? now;
    }

    DateTime lastSeen;
    if (dbLast != null && fileLast != null) {
      lastSeen = dbLast.isAfter(fileLast) ? dbLast : fileLast;
    } else {
      lastSeen = dbLast ?? fileLast ?? firstLaunch;
    }

    final status = evaluate(
      firstLaunchAt: firstLaunch,
      lastSeenAt: lastSeen,
      now: now,
    );

    final updatedLastSeen =
        now.isAfter(lastSeen) && !status.clockTampered ? now : lastSeen;

    await db.saveSetting(_keyFirstLaunch, firstLaunch.toIso8601String());
    await db.saveSetting(_keyLastSeen, updatedLastSeen.toIso8601String());
    await writeTrialMarkerFile(
      customMarkerDir,
      firstLaunch.toIso8601String(),
      updatedLastSeen.toIso8601String(),
    );

    return status;
  }
}
