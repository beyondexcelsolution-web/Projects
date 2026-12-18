import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;
import 'package:intl/intl.dart';
import 'package:open_filex/open_filex.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'db_helper.dart';

const String kMobileAppVersion = '1.1.11';
const String kGithubReleasesApi =
    'https://api.github.com/repos/beyondexcelsolution-web/Projects/releases?per_page=15';

class MobileReleaseEntry {
  final String version;
  final String tag;
  final String title;
  final String publishedAt;
  final List<String> changes;
  final String apkUrl;
  final double apkSizeMb;

  MobileReleaseEntry({
    required this.version,
    required this.tag,
    required this.title,
    required this.publishedAt,
    required this.changes,
    required this.apkUrl,
    required this.apkSizeMb,
  });
}

class MobileUpdateInfo {
  final bool success;
  final String currentVersion;
  final String latestVersion;
  final bool updateAvailable;
  final String apkDownloadUrl;
  final double apkSizeMb;
  final String errorMessage;
  final List<MobileReleaseEntry> releaseHistory;

  MobileUpdateInfo({
    required this.success,
    required this.currentVersion,
    required this.latestVersion,
    required this.updateAvailable,
    this.apkDownloadUrl = '',
    this.apkSizeMb = 0.0,
    this.errorMessage = '',
    this.releaseHistory = const [],
  });
}

class AppUpdaterService {
  static List<int> _parseVer(String v) {
    final cleaned = v
        .trim()
        .toLowerCase()
        .replaceAll('ampack-mobile-v', '')
        .replaceAll('ampack-v', '')
        .replaceAll(RegExp(r'^v'), '')
        .split('+')
        .first
        .split('-')
        .first;
    final parts = <int>[];
    for (final s in cleaned.split('.')) {
      parts.add(int.tryParse(s.trim()) ?? 0);
    }
    while (parts.length < 3) {
      parts.add(0);
    }
    return parts.take(3).toList();
  }

  static bool isNewerVersion(String latest, String current) {
    final a = _parseVer(latest);
    final b = _parseVer(current);
    for (var i = 0; i < 3; i++) {
      if (a[i] > b[i]) return true;
      if (a[i] < b[i]) return false;
    }
    return false;
  }

  static List<String> _extractNotes(String body) {
    final lines = <String>[];
    for (final raw in body.split('\n')) {
      final line = raw.trim();
      if (line.isEmpty || line.startsWith('#') || line.startsWith('---')) continue;
      if (line.startsWith('- ') || line.startsWith('* ')) {
        lines.add(line.substring(2).trim());
      } else if (line.length > 4) {
        lines.add(line);
      }
    }
    if (lines.isEmpty) {
      return ['Bug fixes & performance improvements for Mobile & Desktop sync.'];
    }
    return lines.take(8).toList();
  }

  static Future<MobileUpdateInfo> checkForUpdate() async {
    try {
      final res = await http
          .get(
            Uri.parse(kGithubReleasesApi),
            headers: {
              'Accept': 'application/vnd.github+json',
              'User-Agent': 'AmpackPapercupPro-Mobile/$kMobileAppVersion',
            },
          )
          .timeout(const Duration(seconds: 12));

      if (res.statusCode != 200) {
        return MobileUpdateInfo(
          success: false,
          currentVersion: kMobileAppVersion,
          latestVersion: kMobileAppVersion,
          updateAvailable: false,
          errorMessage: 'Unable to check updates (HTTP ${res.statusCode}).',
        );
      }

      final decoded = jsonDecode(res.body);
      if (decoded is! List) {
        return MobileUpdateInfo(
          success: false,
          currentVersion: kMobileAppVersion,
          latestVersion: kMobileAppVersion,
          updateAvailable: false,
          errorMessage: 'Unexpected update response.',
        );
      }

      final entries = <MobileReleaseEntry>[];
      for (final item in decoded) {
        if (item is! Map) continue;
        if (item['draft'] == true) continue;
        final tag = (item['tag_name'] ?? '').toString().trim();
        if (!tag.toLowerCase().startsWith('ampack-v') &&
            !tag.toLowerCase().startsWith('ampack-mobile-v')) {
          continue;
        }
        final assets = (item['assets'] is List) ? (item['assets'] as List) : const [];
        String apkUrl = '';
        double apkMb = 0.0;
        for (final asset in assets) {
          if (asset is! Map) continue;
          final name = (asset['name'] ?? '').toString().toLowerCase();
          if (name.endsWith('.apk')) {
            apkUrl = (asset['browser_download_url'] ?? '').toString();
            final sizeBytes = (asset['size'] is num) ? (asset['size'] as num).toDouble() : 0.0;
            apkMb = double.parse((sizeBytes / (1024 * 1024)).toStringAsFixed(2));
            if (name.contains('ampack')) break;
          }
        }
        if (apkUrl.isEmpty) continue;

        final ver = _parseVer(tag).join('.');
        final pub = (item['published_at'] ?? '').toString();
        final dateStr = pub.length >= 10 ? pub.substring(0, 10) : '';
        entries.add(MobileReleaseEntry(
          version: ver,
          tag: tag,
          title: (item['name'] ?? tag).toString(),
          publishedAt: dateStr,
          changes: _extractNotes((item['body'] ?? '').toString()),
          apkUrl: apkUrl,
          apkSizeMb: apkMb,
        ));
      }

      if (entries.isEmpty) {
        return MobileUpdateInfo(
          success: true,
          currentVersion: kMobileAppVersion,
          latestVersion: kMobileAppVersion,
          updateAvailable: false,
        );
      }

      entries.sort((a, b) {
        if (isNewerVersion(b.version, a.version)) return 1;
        if (isNewerVersion(a.version, b.version)) return -1;
        return 0;
      });
      final best = entries.first;
      final hasUpdate = isNewerVersion(best.version, kMobileAppVersion);

      return MobileUpdateInfo(
        success: true,
        currentVersion: kMobileAppVersion,
        latestVersion: best.version,
        updateAvailable: hasUpdate,
        apkDownloadUrl: best.apkUrl,
        apkSizeMb: best.apkSizeMb,
        releaseHistory: entries.take(5).toList(),
      );
    } catch (e) {
      return MobileUpdateInfo(
        success: false,
        currentVersion: kMobileAppVersion,
        latestVersion: kMobileAppVersion,
        updateAvailable: false,
        errorMessage: 'Offline or unable to reach update server.',
      );
    }
  }

  static Future<(bool, String)> downloadAndInstallUpdate(
    MobileUpdateInfo info,
    void Function(double progress, String status) onProgress,
  ) async {
    if (info.apkDownloadUrl.isEmpty) {
      return (false, 'No APK download URL found for this release.');
    }

    try {
      // 1. Mandatory pre-update SQLite backup inside app documents
      onProgress(0.04, 'Auto-backing up local SQLite database...');
      final docs = await getApplicationDocumentsDirectory();
      final backupDir = Directory(p.join(docs.path, 'auto_backups'));
      if (!await backupDir.exists()) {
        await backupDir.create(recursive: true);
      }
      final ts = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
      final backupPath = p.join(backupDir.path, 'pre_update_v${info.currentVersion}_$ts.db');
      await DbHelper.instance.exportDbCopy(backupPath);

      // 2. Download APK to temporary directory with live progress
      onProgress(0.10, 'Downloading Ampack Papercup Pro v${info.latestVersion}...');
      final client = http.Client();
      try {
        final req = http.Request('GET', Uri.parse(info.apkDownloadUrl));
        final streamed = await client.send(req).timeout(const Duration(minutes: 5));
        if (streamed.statusCode != 200) {
          return (false, 'Download failed (HTTP ${streamed.statusCode}).');
        }
        final totalBytes = streamed.contentLength ?? 0;
        final tmpDir = await getTemporaryDirectory();
        final apkPath = p.join(tmpDir.path, 'Ampack_Papercup_Pro_v${info.latestVersion}.apk');
        final file = File(apkPath);
        final sink = file.openWrite();
        var received = 0;

        await for (final chunk in streamed.stream) {
          sink.add(chunk);
          received += chunk.length;
          if (totalBytes > 0) {
            final pct = 0.10 + (received / totalBytes) * 0.85;
            final mbDone = (received / (1024 * 1024)).toStringAsFixed(1);
            final mbAll = (totalBytes / (1024 * 1024)).toStringAsFixed(1);
            onProgress(pct.clamp(0.10, 0.95), 'Downloading APK... $mbDone / $mbAll MB');
          } else {
            final mbDone = (received / (1024 * 1024)).toStringAsFixed(1);
            onProgress(0.55, 'Downloading APK... $mbDone MB');
          }
        }
        await sink.close();

        onProgress(0.98, 'Launching Android installer (your data is 100% safe)...');
        final openRes = await OpenFilex.open(
          apkPath,
          type: 'application/vnd.android.package-archive',
        );
        if (openRes.type != ResultType.done) {
          return (
            false,
            'APK downloaded to device (${openRes.message}). Allow "Install unknown apps" if prompted.',
          );
        }
        return (true, 'Installer opened! Tap "Update" to upgrade without losing data.');
      } finally {
        client.close();
      }
    } catch (e) {
      return (false, 'Update failed: $e');
    }
  }
}
