import 'package:http/http.dart' as http;

Future<String> fetchUpdateManifestJson(String versionJsonUrl) async {
  final uri =
      Uri.parse('$versionJsonUrl?t=${DateTime.now().millisecondsSinceEpoch}');
  final resp = await http.get(uri).timeout(const Duration(seconds: 12));
  if (resp.statusCode != 200) {
    throw Exception('Server returned HTTP ${resp.statusCode}');
  }
  return resp.body;
}

Future<String> downloadUpdateApkFile(
  String url, {
  required void Function(int received, int total) onProgress,
  int fallbackTotalBytes = 0,
}) async {
  throw Exception('APK self-install is supported on Android devices.');
}
