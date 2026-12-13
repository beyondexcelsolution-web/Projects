import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';

class TrialStatus {
  final String status; // ACTIVE or EXPIRED
  final int daysLeft;
  final int hoursLeft;
  final String firstRunStr;
  final String expiryDateStr;

  TrialStatus({
    required this.status,
    required this.daysLeft,
    required this.hoursLeft,
    required this.firstRunStr,
    required this.expiryDateStr,
  });
}

class TrialService {
  static const int trialDays = 15;
  static const String _keyStart = 'ampack_trial_v2_start_ms';

  static Future<TrialStatus> getStatus() async {
    final prefs = await SharedPreferences.getInstance();
    var startMs = prefs.getInt(_keyStart);
    final now = DateTime.now();
    if (startMs == null) {
      startMs = now.millisecondsSinceEpoch;
      await prefs.setInt(_keyStart, startMs);
    }

    final firstRun = DateTime.fromMillisecondsSinceEpoch(startMs);
    final expiry = firstRun.add(const Duration(days: trialDays));
    final diff = expiry.difference(now);
    final fmt = DateFormat('dd-MMM-yyyy hh:mm a');

    if (diff.isNegative) {
      return TrialStatus(
        status: 'EXPIRED',
        daysLeft: 0,
        hoursLeft: 0,
        firstRunStr: fmt.format(firstRun),
        expiryDateStr: fmt.format(expiry),
      );
    }

    final daysLeft = diff.inDays;
    final hoursLeft = diff.inHours % 24;
    return TrialStatus(
      status: 'ACTIVE',
      daysLeft: daysLeft,
      hoursLeft: hoursLeft,
      firstRunStr: fmt.format(firstRun),
      expiryDateStr: fmt.format(expiry),
    );
  }
}
