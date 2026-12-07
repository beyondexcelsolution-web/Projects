import 'dart:convert';
import 'package:web/web.dart' as web;

const _webMarkerKey = 'plystock_trial_marker';

Future<Map<String, String>?> readTrialMarkerFile(String? customDir) async {
  try {
    final rawStr = web.window.localStorage.getItem(_webMarkerKey);
    if (rawStr == null || rawStr.isEmpty) return null;
    final raw = jsonDecode(rawStr) as Map<String, dynamic>;
    return {
      if (raw['first'] != null) 'first': raw['first'].toString(),
      if (raw['last'] != null) 'last': raw['last'].toString(),
    };
  } catch (_) {
    return null;
  }
}

Future<void> writeTrialMarkerFile(
  String? customDir,
  String firstIso,
  String lastIso,
) async {
  try {
    web.window.localStorage.setItem(
      _webMarkerKey,
      jsonEncode({'first': firstIso, 'last': lastIso}),
    );
  } catch (_) {}
}
