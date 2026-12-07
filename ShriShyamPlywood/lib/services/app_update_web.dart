import 'package:http/http.dart' as http;

Future<String> fetchFirstWorkingManifest(List<String> urls) async {
  Object? lastError;
  for (final baseUrl in urls) {
    try {
      final sep = baseUrl.contains('?') ? '&' : '?';
      final uri = Uri.parse(
        '$baseUrl${sep}t=${DateTime.now().millisecondsSinceEpoch}',
      );
      final resp = await http.get(uri).timeout(const Duration(seconds: 20));
      final body = resp.body.trim();
      if (resp.statusCode == 200 && body.isNotEmpty && body != 'null' && body.startsWith('{')) {
        return body;
      }
      lastError = Exception('HTTP ${resp.statusCode}');
    } catch (e) {
      lastError = e;
    }
  }
  throw lastError ?? Exception('Could not reach update server.');
}

Future<String> downloadUpdateApkFile(
  List<String> candidateUrls, {
  required void Function(int received, int total) onProgress,
  int fallbackTotalBytes = 0,
}) async {
  throw Exception('APK self-install is supported on Android devices.');
}
