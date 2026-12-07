import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import '../models/models.dart';
import 'database_service.dart';
import 'firebase_rtdb_io.dart'
    if (dart.library.html) 'firebase_rtdb_web.dart';

class StaffJoinPayload {
  final String godownId;
  final String staffId;
  final String pin;

  const StaffJoinPayload({
    required this.godownId,
    required this.staffId,
    required this.pin,
  });

  String toQrJson() => jsonEncode({
        'app': 'shri_shyam_ply',
        'godown_id': godownId,
        'staff_id': staffId,
        'pin': pin,
      });

  static StaffJoinPayload? tryParseQr(String raw) {
    try {
      final decoded = jsonDecode(raw.trim());
      if (decoded is Map) {
        final godown = (decoded['godown_id'] ?? '').toString().trim();
        final staff = (decoded['staff_id'] ?? '').toString().trim();
        final pin = (decoded['pin'] ?? '').toString().trim();
        if (godown.isNotEmpty && staff.isNotEmpty && pin.isNotEmpty) {
          return StaffJoinPayload(
            godownId: godown,
            staffId: staff,
            pin: pin,
          );
        }
      }
    } catch (_) {}
    return null;
  }
}

class FirebaseSyncService {
  static final FirebaseSyncService instance = FirebaseSyncService._();
  FirebaseSyncService._();

  static const String rtdbUrl =
      'https://shri-shyam-plywood-default-rtdb.firebaseio.com';

  final FirebaseRtdbDriver _driver = FirebaseRtdbDriver();
  bool get isAvailable => _driver.isAvailable;

  final String _deviceTag =
      'dev_${DateTime.now().microsecondsSinceEpoch.toRadixString(36)}';

  int _lastAppliedRevision = 0;
  bool isSyncing = false;
  String? lastSyncError;
  DateTime? lastSyncedAt;

  String _cleanGodown(String godownId) =>
      godownId.trim().replaceAll(RegExp(r'[.#$\[\]/]'), '_');

  Future<bool> initializeFirebase() async {
    if (_driver.isAvailable) return true;
    try {
      await _driver.initialize(rtdbUrl);
      lastSyncError = null;
      return true;
    } catch (e) {
      lastSyncError = e.toString();
      return false;
    }
  }

  /// Pushes full local SQLite state to Firebase Realtime Database for [godownId].
  Future<void> pushLocalState(String godownId) async {
    final cleanId = _cleanGodown(godownId);
    if (!_driver.isAvailable || cleanId.isEmpty) return;

    isSyncing = true;
    try {
      final data = await DatabaseService.instance.exportCloudState();
      final rev = DateTime.now().millisecondsSinceEpoch;
      _lastAppliedRevision = rev;

      await _driver.putGodown(rtdbUrl, cleanId, {
        ...data,
        'revision': rev,
        'updated_by_device': _deviceTag,
        'updated_at': DateTime.now().toIso8601String(),
      });
      lastSyncedAt = DateTime.now();
      lastSyncError = null;
    } catch (e) {
      lastSyncError = e.toString();
    } finally {
      isSyncing = false;
    }
  }

  /// Pulls once from Firebase Realtime Database (e.g. initial connect or manual refresh).
  Future<bool> pullOnce(String godownId) async {
    final cleanId = _cleanGodown(godownId);
    if (!_driver.isAvailable || cleanId.isEmpty) return false;

    isSyncing = true;
    try {
      final raw = await _driver.getGodown(rtdbUrl, cleanId);
      if (raw == null) {
        lastSyncError = null;
        return false;
      }
      final map = _deepConvert(raw);
      if (map is Map<String, dynamic>) {
        final rev = (map['revision'] as num?)?.toInt() ?? 0;
        _lastAppliedRevision = rev;
        await DatabaseService.instance.applyCloudState(map);
        lastSyncedAt = DateTime.now();
        lastSyncError = null;
        return true;
      }
      return false;
    } catch (e) {
      lastSyncError = e.toString();
      return false;
    } finally {
      isSyncing = false;
    }
  }

  /// Connects as a Staff device using Godown ID, Staff ID, and PIN.
  /// Returns the authenticated [AppUser] if valid & active, otherwise throws.
  Future<AppUser> joinAsStaff({
    required String godownId,
    required String staffId,
    required String pin,
  }) async {
    final ok = await initializeFirebase();
    if (!ok) {
      throw Exception('Firebase connection unavailable. Check internet.');
    }

    final cleanId = _cleanGodown(godownId);
    if (cleanId.isEmpty) throw Exception('Invalid Godown ID.');

    final raw = await _driver.getGodown(rtdbUrl, cleanId);
    if (raw == null) {
      throw Exception(
          'Godown "$godownId" not found on Firebase. Ask Admin to open the app & sync first.');
    }

    final map = _deepConvert(raw);
    if (map is! Map<String, dynamic>) {
      throw Exception('Invalid Godown cloud data.');
    }

    final rawUsers = map['users'];
    final List<dynamic> userRows = rawUsers is List
        ? rawUsers
        : rawUsers is Map
            ? rawUsers.values.toList()
            : [];

    AppUser? matched;
    for (final r in userRows) {
      if (r is Map) {
        final user = AppUser.fromDb(
          Map<String, dynamic>.from(r.map((k, v) => MapEntry(k.toString(), v))),
        );
        if (user.effectiveStaffId.toLowerCase() == staffId.trim().toLowerCase() &&
            user.pin == pin.trim()) {
          matched = user;
          break;
        }
      }
    }

    if (matched == null) {
      throw Exception('Invalid Staff ID or PIN for Godown "$godownId".');
    }
    if (!matched.isActive) {
      throw Exception('This Staff ID is disabled by Admin.');
    }

    // Save local sync link & hydrate local SQLite with Godown cloud data
    await DatabaseService.instance.applyCloudState(map);
    await DatabaseService.instance.saveSetting('sync_godown_id', godownId.trim());
    await DatabaseService.instance.saveSetting('sync_device_role', 'staff');
    await DatabaseService.instance
        .saveSetting('sync_staff_id', matched.effectiveStaffId);
    _lastAppliedRevision = (map['revision'] as num?)?.toInt() ?? 0;
    lastSyncedAt = DateTime.now();
    lastSyncError = null;

    return matched;
  }

  /// Starts real-time listener on `godowns/{godownId}` so Admin & Staff sync live.
  void startListening(
    String godownId, {
    required VoidCallback onRemoteStateApplied,
  }) {
    stopListening();
    final cleanId = _cleanGodown(godownId);
    if (!_driver.isAvailable || cleanId.isEmpty) return;

    _driver.listenGodown(
      rtdbUrl,
      cleanId,
      onData: (raw) async {
        if (raw == null) return;
        final map = _deepConvert(raw);
        if (map is! Map<String, dynamic>) return;

        final device = map['updated_by_device']?.toString() ?? '';
        final rev = (map['revision'] as num?)?.toInt() ?? 0;
        if (device == _deviceTag || rev <= _lastAppliedRevision) {
          return;
        }

        _lastAppliedRevision = rev;
        await DatabaseService.instance.applyCloudState(map);
        lastSyncedAt = DateTime.now();
        lastSyncError = null;
        onRemoteStateApplied();
      },
      onError: (err) {
        lastSyncError = err.toString();
      },
    );
  }

  void stopListening() {
    _driver.stopListening();
  }

  dynamic _deepConvert(dynamic value) {
    if (value is Map) {
      return value.map<String, dynamic>(
        (k, v) => MapEntry(k.toString(), _deepConvert(v)),
      );
    }
    if (value is List) {
      return value.map(_deepConvert).toList();
    }
    return value;
  }
}
