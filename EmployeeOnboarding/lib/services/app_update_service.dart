import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

class LocalAppVersion {
  const LocalAppVersion({
    required this.versionName,
    required this.versionCode,
  });

  final String versionName;
  final int versionCode;
}

class RemoteUpdateInfo {
  const RemoteUpdateInfo({
    required this.version,
    required this.versionCode,
    required this.releaseDate,
    required this.changes,
    required this.downloadUrl,
    required this.filesizeBytes,
    required this.filesizeMb,
    required this.hasUpdate,
    required this.currentVersion,
  });

  final String version;
  final int versionCode;
  final String releaseDate;
  final List<String> changes;
  final String downloadUrl;
  final int filesizeBytes;
  final String filesizeMb;
  final bool hasUpdate;
  final LocalAppVersion currentVersion;
}

/// Checks GitHub Projects repository for new app updates, downloads signed APK,
/// and triggers in-place Android PackageInstaller (zero duplicate apps, data preserved).
class AppUpdateService {
  AppUpdateService._();

  static const MethodChannel _channel =
      MethodChannel('com.corporate.hr.employee_onboarding/updater');

  static const String versionJsonUrl =
      'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/EmployeeOnboarding/version.json';

  static const String fallbackVersion = '1.0.0';
  static const int fallbackVersionCode = 1;

  static Future<LocalAppVersion> getInstalledVersion() async {
    try {
      final info =
          await _channel.invokeMapMethod<String, dynamic>('getAppVersionInfo');
      if (info != null) {
        final vName = (info['versionName']?.toString() ?? '').trim();
        final vCode =
            (info['versionCode'] as num?)?.toInt() ?? fallbackVersionCode;
        return LocalAppVersion(
          versionName: vName.isNotEmpty ? vName : fallbackVersion,
          versionCode: vCode,
        );
      }
    } catch (_) {}
    return const LocalAppVersion(
      versionName: fallbackVersion,
      versionCode: fallbackVersionCode,
    );
  }

  static Future<bool> canRequestPackageInstalls() async {
    try {
      return await _channel.invokeMethod<bool>('canRequestPackageInstalls') ??
          true;
    } catch (_) {
      return true;
    }
  }

  static Future<void> openInstallPermissionSettings() async {
    try {
      await _channel.invokeMethod('openInstallPermissionSettings');
    } catch (_) {}
  }

  /// Launches Android PackageInstaller for the downloaded APK (`STARTED` or `NEEDS_PERMISSION`).
  static Future<String> installApk(String filePath) async {
    final res = await _channel.invokeMethod<String>(
      'installApk',
      {'filePath': filePath},
    );
    return res ?? 'STARTED';
  }

  static RemoteUpdateInfo parseManifest(
    Map<String, dynamic> decoded,
    LocalAppVersion current,
  ) {
    final remoteVersion =
        (decoded['version']?.toString() ?? current.versionName).trim();
    final remoteCode = (decoded['version_code'] as num?)?.toInt() ?? 0;
    final releaseDate = (decoded['release_date']?.toString() ?? '').trim();
    final downloadUrl = (decoded['download_url']?.toString() ?? '').trim();
    final filesizeBytes = (decoded['filesize_bytes'] as num?)?.toInt() ?? 0;
    final filesizeMb = (decoded['filesize_mb']?.toString() ?? '').trim();

    final changes = <String>[];
    if (decoded['changes'] is List) {
      for (final item in (decoded['changes'] as List)) {
        final text = item.toString().trim();
        if (text.isNotEmpty) changes.add(text);
      }
    }

    final isNewer = remoteCode > current.versionCode ||
        (remoteCode == current.versionCode &&
            compareSemver(remoteVersion, current.versionName) > 0);

    return RemoteUpdateInfo(
      version: remoteVersion,
      versionCode: remoteCode,
      releaseDate: releaseDate,
      changes: changes,
      downloadUrl: downloadUrl,
      filesizeBytes: filesizeBytes,
      filesizeMb: filesizeMb.isNotEmpty
          ? filesizeMb
          : (filesizeBytes > 0
              ? '${(filesizeBytes / (1024 * 1024)).toStringAsFixed(1)} MB'
              : ''),
      hasUpdate: isNewer && downloadUrl.isNotEmpty,
      currentVersion: current,
    );
  }

  static Future<RemoteUpdateInfo> checkForUpdate() async {
    final current = await getInstalledVersion();

    HttpClient? client;
    try {
      client = HttpClient()..connectionTimeout = const Duration(seconds: 10);
      final uri = Uri.parse(
        '$versionJsonUrl?t=${DateTime.now().millisecondsSinceEpoch}',
      );
      final req =
          await client.getUrl(uri).timeout(const Duration(seconds: 10));
      req.headers.set(
          HttpHeaders.cacheControlHeader, 'no-cache, no-store, must-revalidate');
      req.headers.set(HttpHeaders.pragmaHeader, 'no-cache');
      final resp = await req.close().timeout(const Duration(seconds: 12));

      if (resp.statusCode != HttpStatus.ok) {
        throw Exception('Repository returned HTTP ${resp.statusCode}');
      }

      final body = await resp.transform(utf8.decoder).join();
      final decoded = jsonDecode(body);
      if (decoded is! Map<String, dynamic>) {
        throw Exception('Invalid update manifest format.');
      }
      return parseManifest(decoded, current);
    } finally {
      client?.close(force: true);
    }
  }

  static Future<String> downloadApk(
    String url, {
    required void Function(int received, int total) onProgress,
    int fallbackTotalBytes = 0,
  }) async {
    HttpClient? client;
    try {
      final tempDir = await getTemporaryDirectory();
      final destFile = File('${tempDir.path}/Corporate_HR_Onboarding_Update.apk');
      if (await destFile.exists()) {
        await destFile.delete();
      }

      client = HttpClient()..connectionTimeout = const Duration(seconds: 20);
      final req =
          await client.getUrl(Uri.parse(url)).timeout(const Duration(seconds: 20));
      final resp = await req.close().timeout(const Duration(seconds: 30));

      if (resp.statusCode != HttpStatus.ok) {
        throw Exception('Download failed: HTTP ${resp.statusCode}');
      }

      final headerTotal = resp.contentLength;
      final total = headerTotal > 0 ? headerTotal : fallbackTotalBytes;
      int received = 0;

      final sink = destFile.openWrite();
      try {
        await for (final chunk in resp) {
          sink.add(chunk);
          received += chunk.length;
          onProgress(received, total);
        }
        await sink.flush();
      } finally {
        await sink.close();
      }

      final len = await destFile.length();
      if (len < 1024 * 1024) {
        throw Exception(
          'Downloaded APK incomplete ($len bytes). Please check internet and retry.',
        );
      }
      final headerBytes = await destFile.openRead(0, 2).first;
      if (headerBytes.length < 2 ||
          headerBytes[0] != 0x50 ||
          headerBytes[1] != 0x4B) {
        throw Exception('Downloaded file is not a valid APK package.');
      }

      return destFile.path;
    } finally {
      client?.close(force: true);
    }
  }

  static int compareSemver(String a, String b) {
    final pa = a
        .split('.')
        .map((e) => int.tryParse(e.replaceAll(RegExp(r'[^0-9]'), '')) ?? 0)
        .toList();
    final pb = b
        .split('.')
        .map((e) => int.tryParse(e.replaceAll(RegExp(r'[^0-9]'), '')) ?? 0)
        .toList();
    final maxLen = pa.length > pb.length ? pa.length : pb.length;
    for (int i = 0; i < maxLen; i++) {
      final va = i < pa.length ? pa[i] : 0;
      final vb = i < pb.length ? pb[i] : 0;
      if (va != vb) return va.compareTo(vb);
    }
    return 0;
  }
}
