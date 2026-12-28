import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../db/database_helper.dart';

const bool kDemoMode = bool.fromEnvironment('DEMO_MODE', defaultValue: true);
const int kDemoDays = 15;

class TrialInfo {
  final bool expired;
  final String reason; // 'ok', 'expired', 'clock_tampered'
  final int daysLeft;
  final int demoDays;
  final String startDate;
  final String expiryDate;

  const TrialInfo({
    required this.expired,
    required this.reason,
    required this.daysLeft,
    required this.demoDays,
    required this.startDate,
    required this.expiryDate,
  });
}

class TrialService {
  static const _secret = 'Mahala-Android-ERP-Demo-15D-v1#7c9e2b41';
  static const _clockToleranceMs = 3600 * 1000; // 1 hour tolerance
  static const _dayMs = 86400 * 1000;

  static String signPayload(int startMs, int lastMs) {
    final payload = jsonEncode({'s': startMs, 'l': lastMs});
    final payloadB64 = base64Url.encode(utf8.encode(payload));
    final mac = Hmac(sha256, utf8.encode(_secret)).convert(utf8.encode(payload));
    final sigB64 = base64Url.encode(mac.bytes);
    return '$payloadB64.$sigB64';
  }

  static ({int s, int l})? verifyToken(String? token) {
    if (token == null || !token.contains('.')) return null;
    try {
      final parts = token.trim().split('.');
      if (parts.length != 2) return null;
      final payloadBytes = base64Url.decode(parts[0]);
      final sigBytes = base64Url.decode(parts[1]);
      final expected = Hmac(sha256, utf8.encode(_secret)).convert(payloadBytes).bytes;
      if (sigBytes.length != expected.length) return null;
      int diff = 0;
      for (int i = 0; i < expected.length; i++) {
        diff |= sigBytes[i] ^ expected[i];
      }
      if (diff != 0) return null;
      final map = jsonDecode(utf8.decode(payloadBytes));
      if (map is Map && map['s'] is num && map['l'] is num) {
        return (s: (map['s'] as num).toInt(), l: (map['l'] as num).toInt());
      }
    } catch (_) {}
    return null;
  }

  static TrialInfo evaluateRecords(List<({int s, int l})> records, int nowMs) {
    final startMs = records.isEmpty
        ? nowMs
        : records.map((r) => r.s).reduce((a, b) => a < b ? a : b);
    final lastMs = records.isEmpty
        ? nowMs
        : records.map((r) => r.l).reduce((a, b) => a > b ? a : b);

    final expiryMs = startMs + (kDemoDays * _dayMs);
    final clockTampered = nowMs < (lastMs - _clockToleranceMs);
    final remainingMs = expiryMs - nowMs;
    final expired = clockTampered || remainingMs <= 0;
    final daysLeft = expired ? 0 : ((remainingMs / _dayMs).ceil()).clamp(1, kDemoDays);

    final fmt = DateFormat('dd-MM-yyyy');
    return TrialInfo(
      expired: expired,
      reason: clockTampered ? 'clock_tampered' : (expired ? 'expired' : 'ok'),
      daysLeft: daysLeft,
      demoDays: kDemoDays,
      startDate: fmt.format(DateTime.fromMillisecondsSinceEpoch(startMs)),
      expiryDate: fmt.format(DateTime.fromMillisecondsSinceEpoch(expiryMs)),
    );
  }

  static Future<String?> _readFile(String path) async {
    try {
      final f = File(path);
      if (await f.exists()) return await f.readAsString();
    } catch (_) {}
    return null;
  }

  static Future<void> _writeFile(String path, String content) async {
    try {
      final f = File(path);
      await f.parent.create(recursive: true);
      await f.writeAsString(content, flush: true);
    } catch (_) {}
  }

  static Future<({String? sup, String? doc})> _tokenPaths() async {
    String? sup;
    String? doc;
    try {
      final d = await getApplicationSupportDirectory();
      sup = p.join(d.path, '.mahala_t_sup');
    } catch (_) {}
    try {
      final d = await getApplicationDocumentsDirectory();
      doc = p.join(d.path, '.mahala_t_doc');
    } catch (_) {}
    return (sup: sup, doc: doc);
  }

  static Future<TrialInfo> checkTrial({DateTime? nowOverride}) async {
    final nowMs = (nowOverride ?? DateTime.now()).millisecondsSinceEpoch;
    final paths = await _tokenPaths();
    final db = DatabaseHelper.instance;

    final rawTokens = <String?>[
      if (paths.sup != null) await _readFile(paths.sup!),
      if (paths.doc != null) await _readFile(paths.doc!),
      await db.getMeta('trial_state'),
    ];

    final valid = <({int s, int l})>[];
    for (final t in rawTokens) {
      final v = verifyToken(t);
      if (v != null) valid.add(v);
    }

    final startMs = valid.isEmpty
        ? nowMs
        : valid.map((r) => r.s).reduce((a, b) => a < b ? a : b);
    final lastMs = valid.isEmpty
        ? nowMs
        : valid.map((r) => r.l).reduce((a, b) => a > b ? a : b);

    final info = evaluateRecords(valid, nowMs);
    final newLastMs = nowMs > lastMs ? nowMs : lastMs;
    final token = signPayload(startMs, newLastMs);

    if (paths.sup != null) await _writeFile(paths.sup!, token);
    if (paths.doc != null) await _writeFile(paths.doc!, token);
    await db.setMeta('trial_state', token);

    return info;
  }
}
