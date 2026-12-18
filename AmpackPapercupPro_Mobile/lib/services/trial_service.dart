class TrialStatus {
  final String status;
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
  static Future<TrialStatus> getStatus() async {
    return TrialStatus(
      status: 'LICENSED',
      daysLeft: 99999,
      hoursLeft: 0,
      firstRunStr: 'Production',
      expiryDateStr: 'Unlimited',
    );
  }
}
