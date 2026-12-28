import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../db/database_helper.dart';

/// Default GitHub Raw URL pointing to the `mahala_project/app_updates/update.json` subfolder inside `Projects`.
/// Can be configured at build time via `--dart-define=UPDATE_URL=...` or updated in-app.
const String kDefaultUpdateUrl = String.fromEnvironment(
  'UPDATE_URL',
  defaultValue: 'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/mahala_project/app_updates/update.json',
);

class UpdateManifest {
  final String versionName;
  final int versionCode;
  final String apkUrl;
  final String releasedAt;
  final List<String> changes;

  const UpdateManifest({
    required this.versionName,
    required this.versionCode,
    required this.apkUrl,
    required this.releasedAt,
    required this.changes,
  });

  factory UpdateManifest.fromJson(Map<String, dynamic> j) {
    final rawChanges = j['changes'];
    final list = rawChanges is List
        ? rawChanges.map((e) => e.toString().trim()).where((s) => s.isNotEmpty).toList()
        : <String>[];
    return UpdateManifest(
      versionName: (j['version_name'] ?? j['versionName'] ?? '1.0.0').toString().trim(),
      versionCode: (j['version_code'] ?? j['versionCode'] ?? 1) is num
          ? ((j['version_code'] ?? j['versionCode'] ?? 1) as num).toInt()
          : (int.tryParse((j['version_code'] ?? j['versionCode'] ?? '1').toString()) ?? 1),
      apkUrl: (j['apk_url'] ?? j['apkUrl'] ?? '').toString().trim(),
      releasedAt: (j['released_at'] ?? j['releasedAt'] ?? '').toString().trim(),
      changes: list,
    );
  }
}

class UpdateService {
  static const _channel = MethodChannel('com.mahala.mahala_enterprises/updater');
  static const _metaUrlKey = 'ota_manifest_url';
  static const _legacyPlaceholderUrl =
      'https://raw.githubusercontent.com/beyondexcelsolution-web/mahala_project/main/app_updates/update.json';

  static Future<String> getManifestUrl() async {
    final saved = await DatabaseHelper.instance.getMeta(_metaUrlKey);
    final trimmed = saved?.trim() ?? '';
    if (trimmed.isNotEmpty && trimmed != _legacyPlaceholderUrl) return trimmed;
    return kDefaultUpdateUrl;
  }

  static Future<void> setManifestUrl(String url) async {
    await DatabaseHelper.instance.setMeta(_metaUrlKey, url.trim());
  }

  static Future<({String versionName, int versionCode})> getInstalledVersion() async {
    try {
      final res = await _channel.invokeMapMethod<String, dynamic>('getAppVersion');
      if (res != null) {
        return (
          versionName: (res['versionName'] ?? '3.0.0').toString(),
          versionCode: (res['versionCode'] as num?)?.toInt() ?? 4,
        );
      }
    } catch (_) {}
    return (versionName: '3.0.0', versionCode: 4);
  }

  static Future<UpdateManifest> fetchManifest({String? overrideUrl}) async {
    final baseUrl = (overrideUrl != null && overrideUrl.trim().isNotEmpty) ? overrideUrl.trim() : await getManifestUrl();
    // Bust GitHub raw CDN cache cleanly
    final sep = baseUrl.contains('?') ? '&' : '?';
    final uri = Uri.parse('$baseUrl${sep}t=${DateTime.now().millisecondsSinceEpoch}');

    final client = HttpClient()..connectionTimeout = const Duration(seconds: 15);
    try {
      final req = await client.getUrl(uri);
      req.headers.set(HttpHeaders.cacheControlHeader, 'no-cache');
      final resp = await req.close();
      if (resp.statusCode != 200) {
        throw Exception('Update check failed (HTTP ${resp.statusCode}). Repo URL check karein.');
      }
      final body = await utf8.decodeStream(resp);
      final jsonMap = jsonDecode(body);
      if (jsonMap is! Map<String, dynamic>) {
        throw Exception('Invalid update.json format.');
      }
      return UpdateManifest.fromJson(jsonMap);
    } finally {
      client.close();
    }
  }

  static Future<String> downloadApk(
    String apkUrl, {
    required void Function(double progress, int receivedBytes, int totalBytes) onProgress,
  }) async {
    final uri = Uri.parse(apkUrl);
    final client = HttpClient()..connectionTimeout = const Duration(seconds: 25);
    try {
      final req = await client.getUrl(uri);
      final resp = await req.close();
      if (resp.statusCode != 200) {
        throw Exception('APK download failed (HTTP ${resp.statusCode}).');
      }

      final cacheDir = await getTemporaryDirectory();
      final outPath = p.join(cacheDir.path, 'mahala_update.apk');
      final outFile = File(outPath);
      if (await outFile.exists()) await outFile.delete();

      final sink = outFile.openWrite();
      final total = resp.contentLength;
      int received = 0;

      await for (final chunk in resp) {
        sink.add(chunk);
        received += chunk.length;
        final prog = total > 0 ? (received / total).clamp(0.0, 1.0) : -1.0;
        onProgress(prog, received, total);
      }
      await sink.flush();
      await sink.close();

      if (received < 1024 * 1024) {
        throw Exception('Downloaded APK invalid/incomplete hai ($received bytes).');
      }
      return outPath;
    } finally {
      client.close();
    }
  }

  /// Launches Android Package Installer to overwrite-install the app in-place.
  /// SQLite DB & backups remain 100% intact.
  static Future<String> installApk(String filePath) async {
    final res = await _channel.invokeMethod<String>('installApk', {'path': filePath});
    return res ?? 'STARTED';
  }
}
