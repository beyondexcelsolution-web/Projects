import 'dart:convert';
import 'dart:io';
import 'package:path_provider/path_provider.dart';

Future<String> fetchFirstWorkingManifest(List<String> urls) async {
  Object? lastError;
  for (final baseUrl in urls) {
    HttpClient? client;
    try {
      client = HttpClient()
        ..connectionTimeout = const Duration(seconds: 15)
        ..idleTimeout = const Duration(seconds: 20);
      final sep = baseUrl.contains('?') ? '&' : '?';
      final uri = Uri.parse(
        '$baseUrl${sep}t=${DateTime.now().millisecondsSinceEpoch}',
      );
      final req =
          await client.getUrl(uri).timeout(const Duration(seconds: 25));
      req.headers.set(
        HttpHeaders.cacheControlHeader,
        'no-cache, no-store, must-revalidate',
      );
      req.headers.set(HttpHeaders.pragmaHeader, 'no-cache');
      final resp = await req.close().timeout(const Duration(seconds: 25));
      if (resp.statusCode == HttpStatus.ok) {
        final body = await resp.transform(utf8.decoder).join();
        final trimmed = body.trim();
        if (trimmed.isNotEmpty && trimmed != 'null' && trimmed.startsWith('{')) {
          return trimmed;
        }
      } else {
        lastError = Exception('HTTP ${resp.statusCode} from $baseUrl');
      }
    } catch (e) {
      lastError = e;
    } finally {
      client?.close(force: true);
    }
  }
  throw lastError ?? Exception('Could not reach update server.');
}

Future<String> downloadUpdateApkFile(
  List<String> candidateUrls, {
  required void Function(int received, int total) onProgress,
  int fallbackTotalBytes = 0,
}) async {
  Object? lastError;
  final tempDir = await getTemporaryDirectory();
  final destFile = File('${tempDir.path}/ShriShyamPly_Update.apk');

  for (final url in candidateUrls) {
    HttpClient? client;
    try {
      if (await destFile.exists()) {
        await destFile.delete();
      }

      client = HttpClient()
        ..connectionTimeout = const Duration(seconds: 35)
        ..idleTimeout = const Duration(seconds: 60);
      final req =
          await client.getUrl(Uri.parse(url)).timeout(const Duration(seconds: 35));
      final resp = await req.close().timeout(const Duration(seconds: 45));

      if (resp.statusCode != HttpStatus.ok) {
        lastError = Exception('Download failed: HTTP ${resp.statusCode}');
        continue;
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
        lastError = Exception(
            'Downloaded file is incomplete ($len bytes). Check internet and retry.');
        continue;
      }
      final headerBytes = await destFile.openRead(0, 2).first;
      if (headerBytes.length < 2 ||
          headerBytes[0] != 0x50 ||
          headerBytes[1] != 0x4B) {
        lastError =
            Exception('Downloaded file is not a valid APK. Please try again.');
        continue;
      }

      return destFile.path;
    } catch (e) {
      lastError = e;
    } finally {
      client?.close(force: true);
    }
  }

  throw lastError ?? Exception('APK download failed. Please check internet.');
}
