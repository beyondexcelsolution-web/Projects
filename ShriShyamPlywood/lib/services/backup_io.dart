import 'dart:convert';
import 'dart:io';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';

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

Future<Directory> _getIoBackupDir() async {
  Directory? baseDir;
  try {
    if (Platform.isAndroid) {
      baseDir = await getExternalStorageDirectory();
    }
  } catch (_) {}
  baseDir ??= await getApplicationDocumentsDirectory();

  final backupDir = Directory(p.join(baseDir.path, 'PlyStock_Backups'));
  if (!await backupDir.exists()) {
    await backupDir.create(recursive: true);
  }
  return backupDir;
}

Future<String> platformGetBackupDirectoryPath() async {
  final dir = await _getIoBackupDir();
  return dir.path;
}

Future<BackupPlatformRecord> platformWriteBackupJson(
  String fileName,
  String encodedJson,
  Map<String, int> counts,
) async {
  final dir = await _getIoBackupDir();
  final file = File(p.join(dir.path, fileName));
  await file.writeAsString(encodedJson);
  return BackupPlatformRecord(
    filePath: file.path,
    fileName: fileName,
    createdAt: DateTime.now(),
    sizeBytes: await file.length(),
    recordCounts: counts,
  );
}

Future<List<BackupPlatformRecord>> platformListBackups() async {
  final dir = await _getIoBackupDir();
  if (!await dir.exists()) return [];

  final files = dir
      .listSync()
      .whereType<File>()
      .where((f) => f.path.toLowerCase().endsWith('.json'))
      .toList();

  files.sort((a, b) => b.statSync().modified.compareTo(a.statSync().modified));

  final result = <BackupPlatformRecord>[];
  for (final f in files) {
    final stat = await f.stat();
    final counts = <String, int>{};
    DateTime createdAt = stat.modified;
    try {
      final raw = jsonDecode(await f.readAsString()) as Map<String, dynamic>;
      createdAt =
          DateTime.tryParse(raw['exported_at'] as String? ?? '') ?? stat.modified;
      final data = raw['data'] as Map<String, dynamic>? ?? {};
      for (final entry in data.entries) {
        counts[entry.key] = (entry.value as List<dynamic>).length;
      }
    } catch (_) {}

    result.add(BackupPlatformRecord(
      filePath: f.path,
      fileName: p.basename(f.path),
      createdAt: createdAt,
      sizeBytes: stat.size,
      recordCounts: counts,
    ));
  }
  return result;
}

Future<String> platformReadBackupJson(String filePath) async {
  final file = File(filePath);
  if (!await file.exists()) {
    throw Exception('Backup file not found.');
  }
  return file.readAsString();
}

Future<void> platformDeleteBackup(String filePath) async {
  final file = File(filePath);
  if (await file.exists()) {
    await file.delete();
  }
}

Future<void> platformShareFile(String filePath, {String? subject}) async {
  await Share.shareXFiles(
    [XFile(filePath)],
    subject: subject ?? 'PlyStock Pro Export',
  );
}

Future<String> platformWriteCsv(String reportKey, String csvContent) async {
  final dir = await _getIoBackupDir();
  final reportsDir = Directory(p.join(dir.path, 'Reports'));
  if (!await reportsDir.exists()) {
    await reportsDir.create(recursive: true);
  }
  final stamp = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
  final file = File(p.join(reportsDir.path, '${reportKey}_$stamp.csv'));
  await file.writeAsString(csvContent);
  return file.path;
}
