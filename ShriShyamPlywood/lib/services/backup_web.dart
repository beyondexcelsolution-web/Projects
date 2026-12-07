import 'dart:convert';
import 'package:share_plus/share_plus.dart';
import 'package:web/web.dart' as web;

class BackupPlatformRecord {
  final String filePath;
  final String fileName;
  final DateTime createdAt;
  final int sizeBytes;
  final Map<String, int> recordCounts;

  const BackupPlatformRecord({
    required this.filePath,
    required this.fileName,
    required this.createdAt,
    required this.sizeBytes,
    required this.recordCounts,
  });
}

const _webBackupsKey = 'plystock_web_backups';

Map<String, String> _readStore() {
  try {
    final raw = web.window.localStorage.getItem(_webBackupsKey);
    if (raw == null || raw.isEmpty) return {};
    return Map<String, String>.from(jsonDecode(raw) as Map);
  } catch (_) {
    return {};
  }
}

void _writeStore(Map<String, String> store) {
  try {
    web.window.localStorage.setItem(_webBackupsKey, jsonEncode(store));
  } catch (_) {}
}

Future<String> platformGetBackupDirectoryPath() async {
  return 'Browser Storage (Simulator)';
}

Future<String> platformGetAutoBackupDirectoryPath() async {
  return 'Browser Storage / AutoDaily (Simulator)';
}

Future<BackupPlatformRecord> platformWriteBackupJson(
  String fileName,
  String encodedJson,
  Map<String, int> counts, {
  String? subDir,
  int? keepLatestCount,
}) async {
  final store = _readStore();
  store[fileName] = encodedJson;
  _writeStore(store);
  return BackupPlatformRecord(
    filePath: fileName,
    fileName: fileName,
    createdAt: DateTime.now(),
    sizeBytes: utf8.encode(encodedJson).length,
    recordCounts: counts,
  );
}

Future<List<BackupPlatformRecord>> platformListBackups() async {
  final store = _readStore();
  final list = <BackupPlatformRecord>[];
  for (final entry in store.entries) {
    final counts = <String, int>{};
    DateTime createdAt = DateTime.now();
    try {
      final raw = jsonDecode(entry.value) as Map<String, dynamic>;
      createdAt =
          DateTime.tryParse(raw['exported_at'] as String? ?? '') ?? DateTime.now();
      final data = raw['data'] as Map<String, dynamic>? ?? {};
      for (final d in data.entries) {
        counts[d.key] = (d.value as List<dynamic>).length;
      }
    } catch (_) {}
    list.add(BackupPlatformRecord(
      filePath: entry.key,
      fileName: entry.key,
      createdAt: createdAt,
      sizeBytes: utf8.encode(entry.value).length,
      recordCounts: counts,
    ));
  }
  list.sort((a, b) => b.createdAt.compareTo(a.createdAt));
  return list;
}

Future<String> platformReadBackupJson(String filePath) async {
  final store = _readStore();
  final val = store[filePath];
  if (val == null) throw Exception('Backup not found in browser storage.');
  return val;
}

Future<void> platformDeleteBackup(String filePath) async {
  final store = _readStore();
  store.remove(filePath);
  _writeStore(store);
}

Future<String> platformWriteTempBackupFile(
    String fileName, String encodedJson) async {
  return fileName;
}

Future<String> platformGetTempFilePath(String fileName) async {
  return fileName;
}

Future<void> platformShareFile(String filePath, {String? subject}) async {
  final store = _readStore();
  final content = store[filePath] ?? filePath;
  await Share.share(content, subject: subject ?? 'Shri Shyam Plywoods Export');
}

Future<String> platformWriteCsv(String reportKey, String csvContent) async {
  final key = '${reportKey}_${DateTime.now().millisecondsSinceEpoch}.csv';
  final store = _readStore();
  store[key] = csvContent;
  _writeStore(store);
  return key;
}
