import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;
import 'package:intl/intl.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:sqflite/sqflite.dart';
import 'db_helper.dart';

class FirebaseSyncSettings {
  final String firebaseUrl;
  final String syncCode;
  final String authSecret;
  final bool autoSync;
  final String lastSyncAt;

  FirebaseSyncSettings({
    required this.firebaseUrl,
    required this.syncCode,
    required this.authSecret,
    required this.autoSync,
    required this.lastSyncAt,
  });

  bool get isConfigured => firebaseUrl.trim().startsWith('https://');
}

class SyncResult {
  final bool success;
  final String message;
  final int pulled;
  final int pushed;
  final int deleted;

  SyncResult({
    required this.success,
    required this.message,
    this.pulled = 0,
    this.pushed = 0,
    this.deleted = 0,
  });
}

class FirebaseSyncService {
  static const defaultFirebaseUrl =
      'https://ampacpapercuppro-f8efd-default-rtdb.asia-southeast1.firebasedatabase.app';
  static const defaultSyncCode = 'ampack_pro_2026_94x';

  static const _kUrl = 'fb_sync_url';
  static const _kCode = 'fb_sync_code';
  static const _kSecret = 'fb_sync_secret';
  static const _kAuto = 'fb_sync_auto';
  static const _kLast = 'fb_sync_last';

  static bool _syncing = false;
  static bool _pendingRerun = false;
  static int _lastKnownRemoteRev = 0;
  static int _clockOffsetMs = 0;
  static bool _watcherRunning = false;
  static http.Client? _sseClient;

  static int serverNowMs() => DateTime.now().millisecondsSinceEpoch + _clockOffsetMs;

  static void _updateClockOffset(http.Response res) {
    try {
      final dateHdr = res.headers['date'];
      if (dateHdr != null && dateHdr.isNotEmpty) {
        final srvMs = HttpDate.parse(dateHdr).millisecondsSinceEpoch;
        final locMs = DateTime.now().millisecondsSinceEpoch;
        _clockOffsetMs = srvMs - locMs;
      }
    } catch (_) {}
  }

  static Future<FirebaseSyncSettings> loadSettings() async {
    final p = await SharedPreferences.getInstance();
    final savedUrl = (p.getString(_kUrl) ?? '').trim();
    final savedCode = (p.getString(_kCode) ?? '').trim();
    return FirebaseSyncSettings(
      firebaseUrl: savedUrl.isNotEmpty ? savedUrl : defaultFirebaseUrl,
      syncCode: (savedCode.isNotEmpty && savedCode != 'ampack_main') ? savedCode : defaultSyncCode,
      authSecret: p.getString(_kSecret) ?? '',
      autoSync: p.getBool(_kAuto) ?? true,
      lastSyncAt: p.getString(_kLast) ?? '',
    );
  }

  static Future<void> saveSettings({
    String? firebaseUrl,
    String? syncCode,
    String? authSecret,
    bool? autoSync,
    String? lastSyncAt,
  }) async {
    final p = await SharedPreferences.getInstance();
    if (firebaseUrl != null) {
      var u = firebaseUrl.trim();
      while (u.endsWith('/')) {
        u = u.substring(0, u.length - 1);
      }
      if (u.endsWith('.json')) u = u.substring(0, u.length - 5);
      await p.setString(_kUrl, u);
    }
    if (syncCode != null) {
      final clean = syncCode.trim().replaceAll(RegExp(r'[^a-zA-Z0-9_-]'), '');
      await p.setString(_kCode, clean.isNotEmpty ? clean : defaultSyncCode);
    }
    if (authSecret != null) await p.setString(_kSecret, authSecret.trim());
    if (autoSync != null) await p.setBool(_kAuto, autoSync);
    if (lastSyncAt != null) await p.setString(_kLast, lastSyncAt);
  }

  static Uri _endpoint(FirebaseSyncSettings cfg, [String subPath = '']) {
    final base = cfg.firebaseUrl.trim();
    final code = cfg.syncCode.trim().isEmpty ? defaultSyncCode : cfg.syncCode.trim();
    var path = '$base/clients/$code';
    if (subPath.isNotEmpty) path += '/$subPath';
    path += '.json';
    if (cfg.authSecret.trim().isNotEmpty) {
      path += '?auth=${Uri.encodeComponent(cfg.authSecret.trim())}';
    }
    return Uri.parse(path);
  }

  static Future<SyncResult> testConnection({
    required String firebaseUrl,
    required String syncCode,
    required String authSecret,
  }) async {
    final cleanUrl = firebaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    if (!cleanUrl.startsWith('https://')) {
      return SyncResult(success: false, message: 'Enter valid Firebase RTDB URL (https://...firebaseio.com)');
    }
    final cfg = FirebaseSyncSettings(
      firebaseUrl: cleanUrl,
      syncCode: syncCode.trim().isEmpty ? 'ampack_main' : syncCode.trim(),
      authSecret: authSecret.trim(),
      autoSync: true,
      lastSyncAt: '',
    );
    try {
      final res = await http.get(_endpoint(cfg, '_ping')).timeout(const Duration(seconds: 10));
      if (res.statusCode == 200) {
        return SyncResult(success: true, message: 'Connected to Firebase Realtime Database!');
      }
      return SyncResult(success: false, message: 'Firebase error HTTP ${res.statusCode}');
    } catch (e) {
      return SyncResult(success: false, message: 'Connection error: $e');
    }
  }

  static Future<SyncResult> syncNow() async {
    final cfg = await loadSettings();
    if (!cfg.isConfigured) {
      return SyncResult(success: false, message: 'Firebase Database URL is not set.');
    }
    if (_syncing) {
      _pendingRerun = true;
      return SyncResult(success: false, message: 'Sync already running.');
    }
    _syncing = true;
    try {
      final db = await DbHelper.instance.database;
      final res = await http.get(_endpoint(cfg)).timeout(const Duration(seconds: 15));
      if (res.statusCode != 200) {
        return SyncResult(success: false, message: 'Firebase GET failed (${res.statusCode})');
      }
      _updateClockOffset(res);

      final decoded = jsonDecode(res.body);
      final Map<String, dynamic> remote = decoded is Map<String, dynamic> ? decoded : {};
      final remoteRev = _i(remote['_last_sync_ms'], 0);
      if (remoteRev > 0) _lastKnownRemoteRev = remoteRev;
      final Map<String, dynamic> remoteDeleted =
          remote['deleted'] is Map<String, dynamic> ? remote['deleted'] as Map<String, dynamic> : {};

      final tombRows = await db.rawQuery(
          'SELECT table_name, sync_uuid, MAX(deleted_at_ms) as dms FROM sync_tombstones GROUP BY table_name, sync_uuid');
      final Map<String, Map<String, dynamic>> localDeleted = {};
      for (final r in tombRows) {
        localDeleted[r['sync_uuid'].toString()] = {
          'table': r['table_name'].toString(),
          'deleted_at_ms': (r['dms'] as num?)?.toInt() ?? 0,
        };
      }

      final patchPayload = <String, dynamic>{};
      int pulled = 0;
      int pushed = 0;
      int deleted = 0;

      const allTables = ['paper_masters', 'cup_sizes', 'polybag_masters', 'carton_masters', 'saved_costings'];
      for (final entry in remoteDeleted.entries) {
        final su = entry.key;
        final info = entry.value;
        if (info is! Map) continue;
        final tbl = info['table']?.toString() ?? '';
        final dms = (info['deleted_at_ms'] as num?)?.toInt() ?? 0;
        if (allTables.contains(tbl)) {
          final loc = await db.query(tbl, columns: ['id', 'updated_at_ms'], where: 'sync_uuid = ?', whereArgs: [su]);
          if (loc.isNotEmpty && ((loc.first['updated_at_ms'] as num?)?.toInt() ?? 0) <= dms) {
            await db.delete(tbl, where: 'id = ?', whereArgs: [loc.first['id']]);
            deleted++;
          }
        }
      }

      for (final entry in localDeleted.entries) {
        final su = entry.key;
        final info = entry.value;
        final remD = remoteDeleted[su];
        final remMs = remD is Map ? ((remD['deleted_at_ms'] as num?)?.toInt() ?? -1) : -1;
        if (remMs < (info['deleted_at_ms'] as int)) {
          patchPayload['deleted/$su'] = info;
        }
      }

      Future<Map<String, int>> uuidIdMap(String tbl) async {
        final rows = await db.query(tbl, columns: ['id', 'sync_uuid'], where: 'sync_uuid IS NOT NULL');
        return {for (final r in rows) r['sync_uuid'].toString(): (r['id'] as int)};
      }

      // 1. Paper Masters
      final rPapers = await _syncTable(
        db: db,
        table: 'paper_masters',
        remoteNode: remote['paper_masters'],
        localDeleted: localDeleted,
        remoteDeleted: remoteDeleted,
        patchPayload: patchPayload,
        exportRow: (r) => {
          'name': r['name'],
          'gsm': _d(r['gsm'], 150.0),
          'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
          'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
          'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
          'sync_uuid': r['sync_uuid'],
          'updated_at_ms': _i(r['updated_at_ms'], 0),
        },
        upsertRow: (r, locId) async {
          final vals = {
            'name': r['name'] ?? '',
            'gsm': _d(r['gsm'], 150.0),
            'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
            'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
            'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
            'sync_uuid': r['sync_uuid'],
            'updated_at_ms': _i(r['updated_at_ms'], 0),
          };
          if (locId != null) {
            await db.update('paper_masters', vals, where: 'id = ?', whereArgs: [locId]);
          } else {
            await db.insert('paper_masters', vals);
          }
        },
      );
      pulled += rPapers['pulled']!;
      pushed += rPapers['pushed']!;

      final paperMap = await uuidIdMap('paper_masters');
      final paperRev = {for (final e in paperMap.entries) e.value: e.key};
      final pbPreRev = {for (final e in (await uuidIdMap('polybag_masters')).entries) e.value: e.key};
      final ctnPreRev = {for (final e in (await uuidIdMap('carton_masters')).entries) e.value: e.key};

      // 2. Cup Sizes
      final rCups = await _syncTable(
        db: db,
        table: 'cup_sizes',
        remoteNode: remote['cup_sizes'],
        localDeleted: localDeleted,
        remoteDeleted: remoteDeleted,
        patchPayload: patchPayload,
        exportRow: (r) => {
          'name': r['name'],
          'gsm': _d(r['gsm'], 150.0),
          'sample_pcs': _i(r['sample_pcs'], 50),
          'sample_weight_kg': _d(r['sample_weight_kg'], 0.077),
          'production_per_day': _i(r['production_per_day'], 90000),
          'working_days_month': _i(r['working_days_month'], 25),
          'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
          'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
          'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
          'conversion_cost': _d(r['conversion_cost'], 0.120),
          'selected_selling_rate': _d(r['selected_selling_rate'], 0.320),
          'finished_cup_weight_gm': _d(r['finished_cup_weight_gm'], 1.850),
          'bottom_gross_weight_gm': _d(r['bottom_gross_weight_gm'], 0.0),
          'bottom_rate_kg': _d(r['bottom_rate_kg'], 0.0),
          'min_selling_margin': _d(r['min_selling_margin'], 0.010),
          'max_selling_margin': _d(r['max_selling_margin'], 0.090),
          'min_margin_paise': _i(r['min_margin_paise'], 1),
          'max_margin_paise': _i(r['max_margin_paise'], 9),
          'margin_step_paise': _i(r['margin_step_paise'], 1),
          'hidden_rate_tiers': r['hidden_rate_tiers'] ?? '',
          'paper_sync_uuid': paperRev[r['paper_id']] ?? '',
          'polybag_sync_uuid': pbPreRev[r['polybag_id']] ?? '',
          'carton_sync_uuid': ctnPreRev[r['carton_id']] ?? '',
          'sync_uuid': r['sync_uuid'],
          'updated_at_ms': _i(r['updated_at_ms'], 0),
        },
        upsertRow: (r, locId) async {
          final vals = {
            'name': r['name'] ?? '',
            'gsm': _d(r['gsm'], 150.0),
            'sample_pcs': _i(r['sample_pcs'], 50),
            'sample_weight_kg': _d(r['sample_weight_kg'], 0.077),
            'production_per_day': _i(r['production_per_day'], 90000),
            'working_days_month': _i(r['working_days_month'], 25),
            'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
            'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
            'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
            'conversion_cost': _d(r['conversion_cost'], 0.120),
            'selected_selling_rate': _d(r['selected_selling_rate'], 0.320),
            'finished_cup_weight_gm': _d(r['finished_cup_weight_gm'], 1.850),
            'bottom_gross_weight_gm': _d(r['bottom_gross_weight_gm'], 0.0),
            'bottom_rate_kg': _d(r['bottom_rate_kg'], 0.0),
            'paper_id': paperMap[r['paper_sync_uuid']?.toString() ?? ''],
            'min_selling_margin': _d(r['min_selling_margin'], 0.010),
            'max_selling_margin': _d(r['max_selling_margin'], 0.090),
            'min_margin_paise': _i(r['min_margin_paise'], 1),
            'max_margin_paise': _i(r['max_margin_paise'], 9),
            'margin_step_paise': _i(r['margin_step_paise'], 1),
            'hidden_rate_tiers': r['hidden_rate_tiers'] ?? '',
            'sync_uuid': r['sync_uuid'],
            'updated_at_ms': _i(r['updated_at_ms'], 0),
          };
          if (locId != null) {
            await db.update('cup_sizes', vals, where: 'id = ?', whereArgs: [locId]);
          } else {
            await db.insert('cup_sizes', vals);
          }
        },
      );
      pulled += rCups['pulled']!;
      pushed += rCups['pushed']!;

      final cupMap = await uuidIdMap('cup_sizes');
      final cupRev = {for (final e in cupMap.entries) e.value: e.key};

      // 3. Polybag Masters
      final rPb = await _syncTable(
        db: db,
        table: 'polybag_masters',
        remoteNode: remote['polybag_masters'],
        localDeleted: localDeleted,
        remoteDeleted: remoteDeleted,
        patchPayload: patchPayload,
        exportRow: (r) => {
          'name': r['name'],
          'length': _d(r['length'], 6.0),
          'width': _d(r['width'], 18.0),
          'line_type': r['line_type'] ?? 'Single Line',
          'packing_qty': _i(r['packing_qty'], 50),
          'packet_qty': _i(r['packet_qty'], 100),
          'cup_sync_uuid': cupRev[r['cup_id']] ?? '',
          'sync_uuid': r['sync_uuid'],
          'updated_at_ms': _i(r['updated_at_ms'], 0),
        },
        upsertRow: (r, locId) async {
          final vals = {
            'name': r['name'] ?? '',
            'length': _d(r['length'], 6.0),
            'width': _d(r['width'], 18.0),
            'line_type': r['line_type'] ?? 'Single Line',
            'packing_qty': _i(r['packing_qty'], 50),
            'packet_qty': _i(r['packet_qty'], 100),
            'cup_id': cupMap[r['cup_sync_uuid']?.toString() ?? ''],
            'sync_uuid': r['sync_uuid'],
            'updated_at_ms': _i(r['updated_at_ms'], 0),
          };
          if (locId != null) {
            await db.update('polybag_masters', vals, where: 'id = ?', whereArgs: [locId]);
          } else {
            await db.insert('polybag_masters', vals);
          }
        },
      );
      pulled += rPb['pulled']!;
      pushed += rPb['pushed']!;

      // 4. Carton Masters
      final rCtn = await _syncTable(
        db: db,
        table: 'carton_masters',
        remoteNode: remote['carton_masters'],
        localDeleted: localDeleted,
        remoteDeleted: remoteDeleted,
        patchPayload: patchPayload,
        exportRow: (r) => {
          'name': r['name'],
          'length': _d(r['length'], 15.0),
          'breadth': _d(r['breadth'], 16.0),
          'height': _d(r['height'], 23.0),
          'polybag_sleeves': _i(r['polybag_sleeves'], 80),
          'cups_per_packet': _i(r['cups_per_packet'], 50),
          'packing_qty': _i(r['packing_qty'], 4000),
          'capacity_pieces': _i(r['capacity_pieces'], 4000),
          'rate': _d(r['rate'], 25.0),
          'extra_space_note': r['extra_space_note'] ?? '',
          'cup_sync_uuid': cupRev[r['cup_id']] ?? '',
          'sync_uuid': r['sync_uuid'],
          'updated_at_ms': _i(r['updated_at_ms'], 0),
        },
        upsertRow: (r, locId) async {
          final vals = {
            'name': r['name'] ?? '',
            'length': _d(r['length'], 15.0),
            'breadth': _d(r['breadth'], 16.0),
            'height': _d(r['height'], 23.0),
            'polybag_sleeves': _i(r['polybag_sleeves'], 80),
            'cups_per_packet': _i(r['cups_per_packet'], 50),
            'packing_qty': _i(r['packing_qty'], 4000),
            'capacity_pieces': _i(r['capacity_pieces'], 4000),
            'rate': _d(r['rate'], 25.0),
            'extra_space_note': r['extra_space_note'] ?? '',
            'cup_id': cupMap[r['cup_sync_uuid']?.toString() ?? ''],
            'sync_uuid': r['sync_uuid'],
            'updated_at_ms': _i(r['updated_at_ms'], 0),
          };
          if (locId != null) {
            await db.update('carton_masters', vals, where: 'id = ?', whereArgs: [locId]);
          } else {
            await db.insert('carton_masters', vals);
          }
        },
      );
      pulled += rCtn['pulled']!;
      pushed += rCtn['pushed']!;

      // Re-resolve cup_sizes.polybag_id and carton_id
      final pbMap = await uuidIdMap('polybag_masters');
      final ctnMap = await uuidIdMap('carton_masters');
      if (remote['cup_sizes'] is Map) {
        final remCups = remote['cup_sizes'] as Map;
        for (final entry in remCups.entries) {
          final su = entry.key.toString();
          final rd = entry.value;
          if (rd is! Map || !cupMap.containsKey(su)) continue;
          final pbId = pbMap[rd['polybag_sync_uuid']?.toString() ?? ''];
          final ctId = ctnMap[rd['carton_sync_uuid']?.toString() ?? ''];
          if (pbId != null || ctId != null) {
            await db.rawUpdate(
              'UPDATE cup_sizes SET polybag_id = COALESCE(?, polybag_id), carton_id = COALESCE(?, carton_id) WHERE id = ?',
              [pbId, ctId, cupMap[su]],
            );
          }
        }
      }

      // 5. Saved Costings
      final rSc = await _syncTable(
        db: db,
        table: 'saved_costings',
        remoteNode: remote['saved_costings'],
        localDeleted: localDeleted,
        remoteDeleted: remoteDeleted,
        patchPayload: patchPayload,
        exportRow: (r) => {
          'cup_sync_uuid': cupRev[r['cup_id']] ?? '',
          'cup_name': r['cup_name'],
          'paper_name': r['paper_name'] ?? '',
          'gsm': _d(r['gsm'], 150.0),
          'blank_pcs': _i(r['blank_pcs'], 50),
          'blank_weight_kg': _d(r['blank_weight_kg'], 0.077),
          'per_piece_weight_gm': _d(r['per_piece_weight_gm'], 1.540),
          'finished_cup_weight_gm': _d(r['finished_cup_weight_gm'], 1.850),
          'bottom_gross_weight_gm': _d(r['bottom_gross_weight_gm'], 0.0),
          'bottom_rate_kg': _d(r['bottom_rate_kg'], 0.0),
          'production_per_day': _i(r['production_per_day'], 90000),
          'working_days_month': _i(r['working_days_month'], 25),
          'monthly_production': _i(r['monthly_production'], 2250000),
          'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
          'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
          'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
          'total_landed_rate_kg': _d(r['total_landed_rate_kg'], 116.0),
          'blank_cost': _d(r['blank_cost'], 0.0),
          'conversion_cost': _d(r['conversion_cost'], 0.120),
          'base_cost': _d(r['base_cost'], 0.0),
          'selling_rate': _d(r['selling_rate'], 0.0),
          'profit_per_piece': _d(r['profit_per_piece'], 0.0),
          'monthly_profit': _d(r['monthly_profit'], 0.0),
          'min_selling_margin': _d(r['min_selling_margin'], 0.010),
          'max_selling_margin': _d(r['max_selling_margin'], 0.090),
          'min_margin_paise': _i(r['min_margin_paise'], 1),
          'max_margin_paise': _i(r['max_margin_paise'], 9),
          'margin_step_paise': _i(r['margin_step_paise'], 1),
          'hidden_rate_tiers': r['hidden_rate_tiers'] ?? '',
          'raw_material_pct': _d(r['raw_material_pct'], 0.0),
          'conversion_pct': _d(r['conversion_pct'], 0.0),
          'profit_pct': _d(r['profit_pct'], 0.0),
          'polybag_name': r['polybag_name'] ?? '',
          'carton_name': r['carton_name'] ?? '',
          'notes': r['notes'] ?? '',
          'saved_date': r['saved_date'] ?? '',
          'updated_at': r['updated_at'] ?? '',
          'sync_uuid': r['sync_uuid'],
          'updated_at_ms': _i(r['updated_at_ms'], 0),
        },
        upsertRow: (r, locId) async {
          final vals = {
            'cup_id': cupMap[r['cup_sync_uuid']?.toString() ?? ''],
            'cup_name': r['cup_name'] ?? '',
            'paper_name': r['paper_name'] ?? '',
            'gsm': _d(r['gsm'], 150.0),
            'blank_pcs': _i(r['blank_pcs'], 50),
            'blank_weight_kg': _d(r['blank_weight_kg'], 0.077),
            'per_piece_weight_gm': _d(r['per_piece_weight_gm'], 1.540),
            'finished_cup_weight_gm': _d(r['finished_cup_weight_gm'], 1.850),
            'bottom_gross_weight_gm': _d(r['bottom_gross_weight_gm'], 0.0),
            'bottom_rate_kg': _d(r['bottom_rate_kg'], 0.0),
            'production_per_day': _i(r['production_per_day'], 90000),
            'working_days_month': _i(r['working_days_month'], 25),
            'monthly_production': _i(r['monthly_production'], 2250000),
            'paper_rate_kg': _d(r['paper_rate_kg'], 104.0),
            'gst_rate_kg': _d(r['gst_rate_kg'], 10.0),
            'freight_rate_kg': _d(r['freight_rate_kg'], 2.0),
            'total_landed_rate_kg': _d(r['total_landed_rate_kg'], 116.0),
            'blank_cost': _d(r['blank_cost'], 0.0),
            'conversion_cost': _d(r['conversion_cost'], 0.120),
            'base_cost': _d(r['base_cost'], 0.0),
            'selling_rate': _d(r['selling_rate'], 0.0),
            'profit_per_piece': _d(r['profit_per_piece'], 0.0),
            'monthly_profit': _d(r['monthly_profit'], 0.0),
            'min_selling_margin': _d(r['min_selling_margin'], 0.010),
            'max_selling_margin': _d(r['max_selling_margin'], 0.090),
            'min_margin_paise': _i(r['min_margin_paise'], 1),
            'max_margin_paise': _i(r['max_margin_paise'], 9),
            'margin_step_paise': _i(r['margin_step_paise'], 1),
            'hidden_rate_tiers': r['hidden_rate_tiers'] ?? '',
            'raw_material_pct': _d(r['raw_material_pct'], 0.0),
            'conversion_pct': _d(r['conversion_pct'], 0.0),
            'profit_pct': _d(r['profit_pct'], 0.0),
            'polybag_name': r['polybag_name'] ?? '',
            'carton_name': r['carton_name'] ?? '',
            'notes': r['notes'] ?? '',
            'saved_date': r['saved_date'] ?? '',
            'updated_at': r['updated_at'] ?? '',
            'sync_uuid': r['sync_uuid'],
            'updated_at_ms': _i(r['updated_at_ms'], 0),
          };
          if (locId != null) {
            await db.update('saved_costings', vals, where: 'id = ?', whereArgs: [locId]);
          } else {
            await db.insert('saved_costings', vals);
          }
        },
      );
      pulled += rSc['pulled']!;
      pushed += rSc['pushed']!;

      for (final entry in localDeleted.entries) {
        final su = entry.key;
        final tbl = entry.value['table'].toString();
        if (remote[tbl] is Map && (remote[tbl] as Map).containsKey(su)) {
          patchPayload['$tbl/$su'] = null;
        }
      }

      if (patchPayload.isNotEmpty) {
        final newRevMs = serverNowMs();
        patchPayload['_last_sync_ms'] = newRevMs;
        final pRes = await http
            .patch(
              _endpoint(cfg),
              headers: {'Content-Type': 'application/json'},
              body: jsonEncode(patchPayload),
            )
            .timeout(const Duration(seconds: 15));
        if (pRes.statusCode != 200 && pRes.statusCode != 204) {
          return SyncResult(success: false, message: 'Firebase PATCH failed (${pRes.statusCode})');
        }
        _lastKnownRemoteRev = newRevMs;
      }

      final nowStr = DateFormat('dd-MMM-yyyy hh:mm a').format(DateTime.now());
      await saveSettings(lastSyncAt: nowStr);
      return SyncResult(
        success: true,
        message: 'Synced! Pulled: $pulled, Pushed: $pushed, Removed: $deleted',
        pulled: pulled,
        pushed: pushed,
        deleted: deleted,
      );
    } catch (e) {
      return SyncResult(success: false, message: 'Sync error: $e');
    } finally {
      _syncing = false;
      if (_pendingRerun) {
        _pendingRerun = false;
        Future.delayed(const Duration(milliseconds: 150), () => syncNow());
      }
    }
  }

  static Future<Map<String, int>> _syncTable({
    required Database db,
    required String table,
    required dynamic remoteNode,
    required Map<String, Map<String, dynamic>> localDeleted,
    required Map<String, dynamic> remoteDeleted,
    required Map<String, dynamic> patchPayload,
    required Map<String, dynamic> Function(Map<String, dynamic>) exportRow,
    required Future<void> Function(Map<String, dynamic>, int?) upsertRow,
  }) async {
    final remDict = remoteNode is Map ? Map<String, dynamic>.from(remoteNode) : <String, dynamic>{};
    final localRows = await db.query(table);
    final localByUuid = <String, Map<String, dynamic>>{};
    for (final r in localRows) {
      final su = r['sync_uuid']?.toString();
      if (su != null && su.isNotEmpty) localByUuid[su] = r;
    }
    int pulled = 0;
    int pushed = 0;

    for (final entry in localByUuid.entries) {
      final su = entry.key;
      final lrow = entry.value;
      final rd = remoteDeleted[su];
      if (rd is Map && _i(rd['deleted_at_ms'], 0) >= _i(lrow['updated_at_ms'], 0)) continue;
      final rrow = remDict[su];
      final lTs = _i(lrow['updated_at_ms'], 0);
      final rTs = rrow is Map ? _i(rrow['updated_at_ms'], 0) : -1;
      if (rrow == null || lTs > rTs) {
        patchPayload['$table/$su'] = exportRow(lrow);
        pushed++;
      }
    }

    for (final entry in remDict.entries) {
      final su = entry.key;
      final rrowRaw = entry.value;
      if (rrowRaw is! Map) continue;
      final rrow = Map<String, dynamic>.from(rrowRaw);
      final rd = remoteDeleted[su];
      if (rd is Map && _i(rd['deleted_at_ms'], 0) >= _i(rrow['updated_at_ms'], 0)) continue;
      if (localDeleted.containsKey(su) && (localDeleted[su]!['deleted_at_ms'] as int) >= _i(rrow['updated_at_ms'], 0)) {
        continue;
      }
      final lrow = localByUuid[su];
      final rTs = _i(rrow['updated_at_ms'], 0);
      final lTs = lrow != null ? _i(lrow['updated_at_ms'], 0) : -1;
      if (lrow == null || rTs > lTs) {
        await upsertRow(rrow, lrow?['id'] as int?);
        pulled++;
      }
    }

    return {'pulled': pulled, 'pushed': pushed};
  }

  static Future<void> triggerBackgroundSync() async {
    final cfg = await loadSettings();
    if (cfg.isConfigured && cfg.autoSync) {
      if (_syncing) {
        _pendingRerun = true;
      } else {
        syncNow();
      }
    }
  }

  static void startLiveWatcher({
    required void Function(SyncResult res) onRemoteDataApplied,
  }) {
    if (_watcherRunning) return;
    _watcherRunning = true;
    _runLiveWatcherLoop(onRemoteDataApplied);
  }

  static void stopLiveWatcher() {
    _watcherRunning = false;
    _sseClient?.close();
    _sseClient = null;
  }

  static Future<void> _runLiveWatcherLoop(
    void Function(SyncResult res) onRemoteDataApplied,
  ) async {
    while (_watcherRunning) {
      try {
        final cfg = await loadSettings();
        if (!cfg.isConfigured || !cfg.autoSync) {
          await Future.delayed(const Duration(seconds: 5));
          continue;
        }
        final client = http.Client();
        _sseClient = client;
        try {
          final req = http.Request('GET', _endpoint(cfg, '_last_sync_ms'));
          req.headers['Accept'] = 'text/event-stream';
          final resp = await client.send(req).timeout(const Duration(seconds: 15));
          if (resp.statusCode != 200) {
            await Future.delayed(const Duration(seconds: 5));
            continue;
          }
          var eventName = '';
          await for (final line in resp.stream
              .transform(utf8.decoder)
              .transform(const LineSplitter())
              .timeout(const Duration(seconds: 45))) {
            if (!_watcherRunning) break;
            final s = line.trim();
            if (s.isEmpty) continue;
            if (s.startsWith('event:')) {
              eventName = s.substring(6).trim();
            } else if (s.startsWith('data:') && (eventName == 'put' || eventName == 'patch')) {
              final raw = s.substring(5).trim();
              if (raw == 'null') continue;
              int remRev = 0;
              try {
                final decoded = jsonDecode(raw);
                if (decoded is Map && decoded['data'] != null) {
                  remRev = _i(decoded['data'], 0);
                }
              } catch (_) {}
              final curCfg = await loadSettings();
              if (remRev > 0 && curCfg.autoSync && remRev != _lastKnownRemoteRev) {
                await Future.delayed(const Duration(milliseconds: 200));
                final syncRes = await syncNow();
                if (syncRes.success && (syncRes.pulled > 0 || syncRes.deleted > 0)) {
                  onRemoteDataApplied(syncRes);
                }
              }
            }
          }
        } finally {
          client.close();
          if (_sseClient == client) _sseClient = null;
        }
      } catch (_) {
        await Future.delayed(const Duration(seconds: 3));
      }
    }
  }

  static double _d(dynamic v, double def) {
    if (v == null) return def;
    if (v is num) return v.toDouble();
    return double.tryParse(v.toString()) ?? def;
  }

  static int _i(dynamic v, int def) {
    if (v == null) return def;
    if (v is int) return v;
    if (v is num) return v.toInt();
    return int.tryParse(v.toString()) ?? def;
  }
}
