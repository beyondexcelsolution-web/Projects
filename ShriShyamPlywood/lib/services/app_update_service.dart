import 'dart:convert';
import 'package:flutter/services.dart';
import 'app_update_io.dart' if (dart.library.html) 'app_update_web.dart';

class LocalAppVersion {
  final String versionName;
  final int versionCode;

  const LocalAppVersion({
    required this.versionName,
    required this.versionCode,
  });
}

class RemoteUpdateInfo {
  final String version;
  final int versionCode;
  final String releaseDate;
  final List<String> changes;
  final String downloadUrl;
  final int filesizeBytes;
  final String filesizeMb;
  final bool hasUpdate;
  final LocalAppVersion currentVersion;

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
}

class AppUpdateService {
  static const MethodChannel _channel =
      MethodChannel('com.plystock.plystock_app/updater');

  static const String firebaseVersionUrl =
      'https://shri-shyam-plywood-default-rtdb.firebaseio.com/godowns/_app_update.json';
  static const String jsDelivrVersionUrl =
      'https://cdn.jsdelivr.net/gh/beyondexcelsolution-web/Projects@main/ShriShyamPlywood/version.json';
  static const String versionJsonUrl =
      'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/ShriShyamPlywood/version.json';
  static const String fallbackApkUrl =
      'https://github.com/beyondexcelsolution-web/Projects/raw/main/ShriShyamPlywood/installer_output/ShriShyamPly.apk';

  static const String fallbackVersion = '1.3.2';
  static const int fallbackVersionCode = 7;

  /// Reads installed APK versionName & versionCode from Android PackageManager.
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

  /// Launches Android PackageInstaller for the downloaded APK file.
  /// Returns "STARTED" or "NEEDS_PERMISSION".
  static Future<String> installApk(String filePath) async {
    final res = await _channel.invokeMethod<String>(
      'installApk',
      {'filePath': filePath},
    );
    return res ?? 'STARTED';
  }

  /// Parses manifest JSON and compares against [current].
  static RemoteUpdateInfo parseManifest(
    String rawBody, {
    required LocalAppVersion current,
  }) {
    final decoded = jsonDecode(rawBody);
    if (decoded is! Map<String, dynamic>) {
      throw Exception('Invalid update manifest format.');
    }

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

  /// Fetches live update manifest from Firebase RTDB (<0.5s), jsDelivr CDN, or GitHub Raw.
  static Future<RemoteUpdateInfo> checkForUpdate() async {
    final current = await getInstalledVersion();
    final body = await fetchFirstWorkingManifest(const [
      firebaseVersionUrl,
      jsDelivrVersionUrl,
      versionJsonUrl,
    ]);
    return parseManifest(body, current: current);
  }

  /// Downloads the latest APK file with fallback mirror URL and live progress.
  static Future<String> downloadApk(
    String url, {
    required void Function(int received, int total) onProgress,
    int fallbackTotalBytes = 0,
  }) {
    final urls = <String>[
      url,
      if (url != fallbackApkUrl) fallbackApkUrl,
    ];
    return downloadUpdateApkFile(
      urls,
      onProgress: onProgress,
      fallbackTotalBytes: fallbackTotalBytes,
    );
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
