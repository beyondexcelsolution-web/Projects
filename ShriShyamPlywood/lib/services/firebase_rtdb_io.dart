import 'dart:async';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_database/firebase_database.dart';

class FirebaseRtdbDriver {
  bool _initialized = false;
  bool get isAvailable => _initialized;
  StreamSubscription<DatabaseEvent>? _sub;

  Future<void> initialize(String rtdbUrl) async {
    if (_initialized) return;
    await Firebase.initializeApp();
    final db = FirebaseDatabase.instanceFor(
      app: Firebase.app(),
      databaseURL: rtdbUrl,
    );
    try {
      db.setPersistenceEnabled(true);
    } catch (_) {}
    _initialized = true;
  }

  DatabaseReference _ref(String rtdbUrl, String cleanGodownId) {
    return FirebaseDatabase.instanceFor(
      app: Firebase.app(),
      databaseURL: rtdbUrl,
    ).ref('godowns/$cleanGodownId');
  }

  Future<void> putGodown(
    String rtdbUrl,
    String cleanGodownId,
    Map<String, dynamic> payload,
  ) async {
    await _ref(rtdbUrl, cleanGodownId).set(payload);
  }

  Future<dynamic> getGodown(String rtdbUrl, String cleanGodownId) async {
    final snap = await _ref(rtdbUrl, cleanGodownId).get();
    if (!snap.exists || snap.value == null) return null;
    return snap.value;
  }

  void listenGodown(
    String rtdbUrl,
    String cleanGodownId, {
    required void Function(dynamic rawValue) onData,
    required void Function(Object error) onError,
  }) {
    stopListening();
    _sub = _ref(rtdbUrl, cleanGodownId).onValue.listen(
      (event) {
        onData(event.snapshot.value);
      },
      onError: onError,
    );
  }

  void stopListening() {
    _sub?.cancel();
    _sub = null;
  }
}
