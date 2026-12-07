import 'dart:convert';
import 'package:intl/intl.dart';
import 'backup_io.dart' if (dart.library.html) 'backup_web.dart';
import 'database_service.dart';

class LocalBackupInfo {
  final String filePath;
  final String fileName;
  final DateTime createdAt;
  final int sizeBytes;
  final Map<String, int> recordCounts;

  const LocalBackupInfo({
    required this.filePath,
    required this.fileName,
    required this.createdAt,
    required this.sizeBytes,
    required this.recordCounts,
  });

  String get formattedSize {
    if (sizeBytes < 1024) return '$sizeBytes B';
    if (sizeBytes < 1024 * 1024) {
      return '${(sizeBytes / 1024).toStringAsFixed(1)} KB';
    }
    return '${(sizeBytes / (1024 * 1024)).toStringAsFixed(2)} MB';
  }
}

class BackupService {
  static final BackupService instance = BackupService._();
  BackupService._();

  Future<String> getBackupDirectoryPath() => platformGetBackupDirectoryPath();

  Future<LocalBackupInfo> createLocalBackup() async {
    final snapshot = await DatabaseService.instance.exportFullSnapshot();
    final stamp = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
    final fileName = 'plystock_backup_$stamp.json';
    final encoded = const JsonEncoder.withIndent('  ').convert(snapshot);

    final data = snapshot['data'] as Map<String, dynamic>;
    final counts = <String, int>{
      for (final entry in data.entries)
        entry.key: (entry.value as List<dynamic>).length,
    };

    final rec = await platformWriteBackupJson(fileName, encoded, counts);
    return LocalBackupInfo(
      filePath: rec.filePath,
      fileName: rec.fileName,
      createdAt: rec.createdAt,
      sizeBytes: rec.sizeBytes,
      recordCounts: rec.recordCounts,
    );
  }

  Future<List<LocalBackupInfo>> listLocalBackups() async {
    final records = await platformListBackups();
    return records
        .map((r) => LocalBackupInfo(
              filePath: r.filePath,
              fileName: r.fileName,
              createdAt: r.createdAt,
              sizeBytes: r.sizeBytes,
              recordCounts: r.recordCounts,
            ))
        .toList();
  }

  Future<void> restoreFromFilePath(String filePath) async {
    final rawText = await platformReadBackupJson(filePath);
    final raw = jsonDecode(rawText) as Map<String, dynamic>;
    await DatabaseService.instance.restoreFullSnapshot(raw);
  }

  Future<void> restoreFromJsonString(String rawText) async {
    final raw = jsonDecode(rawText) as Map<String, dynamic>;
    await DatabaseService.instance.restoreFullSnapshot(raw);
  }

  Future<void> deleteBackup(String filePath) => platformDeleteBackup(filePath);

  Future<void> shareFile(String filePath, {String? subject}) =>
      platformShareFile(filePath, subject: subject);

  Future<String> exportCsvReport({
    required String reportKey,
    required List<List<String>> rows,
  }) async {
    final buffer = StringBuffer();
    for (final row in rows) {
      final escaped = row.map((cell) {
        final safe = cell.replaceAll('"', '""');
        return '"$safe"';
      }).join(',');
      buffer.writeln(escaped);
    }
    return platformWriteCsv(reportKey, buffer.toString());
  }
}
