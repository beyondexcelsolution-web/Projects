import 'dart:convert';
import 'dart:io';
import 'package:path_provider/path_provider.dart';

Future<String> fetchUpdateManifestJson(String versionJsonUrl) async {
  HttpClient? client;
  try {
    client = HttpClient()..connectionTimeout = const Duration(seconds: 10);
    final uri =
        Uri.parse('$versionJsonUrl?t=${DateTime.now().millisecondsSinceEpoch}');
    final req = await client.getUrl(uri).timeout(const Duration(seconds: 10));
    req.headers.set(
      HttpHeaders.cacheControlHeader,
      'no-cache, no-store, must-revalidate',
    );
    req.headers.set(HttpHeaders.pragmaHeader, 'no-cache');
    final resp = await req.close().timeout(const Duration(seconds: 12));
    if (resp.statusCode != HttpStatus.ok) {
      throw Exception('Server returned HTTP ${resp.statusCode}');
    }
    return resp.transform(utf8.decoder).join();
  } finally {
    client?.close(force: true);
  }
}

Future<String> downloadUpdateApkFile(
  String url, {
  required void Function(int received, int total) onProgress,
  int fallbackTotalBytes = 0,
}) async {
  HttpClient? client;
  try {
    final tempDir = await getTemporaryDirectory();
    final destFile = File('${tempDir.path}/ShriShyamPly_Update.apk');
    if (await destFile.exists()) {
      await destFile.delete();
    }

    client = HttpClient()..connectionTimeout = const Duration(seconds: 20);
    final req = await client.getUrl(Uri.parse(url)).timeout(const Duration(seconds: 20));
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
          'Downloaded file is incomplete ($len bytes). Check internet and retry.');
    }
    final headerBytes = await destFile.openRead(0, 2).first;
    if (headerBytes.length < 2 || headerBytes[0] != 0x50 || headerBytes[1] != 0x4B) {
      throw Exception('Downloaded file is not a valid APK. Please try again.');
    }

    return destFile.path;
  } finally {
    client?.close(force: true);
  }
}
