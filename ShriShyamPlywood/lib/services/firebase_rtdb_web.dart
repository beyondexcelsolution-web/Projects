import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;

class FirebaseRtdbDriver {
  bool _initialized = false;
  bool get isAvailable => _initialized;
  Timer? _pollTimer;

  Future<void> initialize(String rtdbUrl) async {
    _initialized = true;
  }

  Uri _uri(String rtdbUrl, String cleanGodownId) {
    final base = rtdbUrl.endsWith('/')
        ? rtdbUrl.substring(0, rtdbUrl.length - 1)
        : rtdbUrl;
    return Uri.parse('$base/godowns/$cleanGodownId.json');
  }

  Future<void> putGodown(
    String rtdbUrl,
    String cleanGodownId,
    Map<String, dynamic> payload,
  ) async {
    final resp = await http.put(
      _uri(rtdbUrl, cleanGodownId),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    if (resp.statusCode >= 400) {
      throw Exception('Firebase HTTP ${resp.statusCode}: ${resp.body}');
    }
  }

  Future<dynamic> getGodown(String rtdbUrl, String cleanGodownId) async {
    final resp = await http.get(_uri(rtdbUrl, cleanGodownId));
    if (resp.statusCode >= 400) {
      throw Exception('Firebase HTTP ${resp.statusCode}: ${resp.body}');
    }
    if (resp.body.trim().isEmpty || resp.body.trim() == 'null') return null;
    return jsonDecode(resp.body);
  }

  void listenGodown(
    String rtdbUrl,
    String cleanGodownId, {
    required void Function(dynamic rawValue) onData,
    required void Function(Object error) onError,
  }) {
    stopListening();
    _pollTimer = Timer.periodic(const Duration(seconds: 3), (_) async {
      try {
        final data = await getGodown(rtdbUrl, cleanGodownId);
        if (data != null) {
          onData(data);
        }
      } catch (e) {
        onError(e);
      }
    });
  }

  void stopListening() {
    _pollTimer?.cancel();
    _pollTimer = null;
  }
}
