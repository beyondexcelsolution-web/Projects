import 'dart:convert';
import 'dart:io';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

Future<Map<String, String>?> readTrialMarkerFile(String? customDir) async {
  try {
    final dirPath = customDir ?? (await getApplicationSupportDirectory()).path;
    final file = File(p.join(dirPath, '.plystock_trial.json'));
    if (!await file.exists()) return null;
    final raw = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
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
    final dirPath = customDir ?? (await getApplicationSupportDirectory()).path;
    final file = File(p.join(dirPath, '.plystock_trial.json'));
    if (!await file.parent.exists()) {
      await file.parent.create(recursive: true);
    }
    await file.writeAsString(jsonEncode({
      'first': firstIso,
      'last': lastIso,
    }));
  } catch (_) {}
}
