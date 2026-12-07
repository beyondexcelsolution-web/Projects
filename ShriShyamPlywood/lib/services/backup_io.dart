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

Future<Directory> _getIoBackupDir({String? subDir}) async {
  Directory? baseDir;
  try {
    if (Platform.isAndroid) {
      baseDir = await getExternalStorageDirectory();
    }
  } catch (_) {}
  baseDir ??= await getApplicationDocumentsDirectory();

  final targetPath = subDir == null
      ? p.join(baseDir.path, 'PlyStock_Backups')
      : p.join(baseDir.path, 'PlyStock_Backups', subDir);
  final backupDir = Directory(targetPath);
  if (!await backupDir.exists()) {
    await backupDir.create(recursive: true);
  }
  return backupDir;
}

Future<String> platformGetBackupDirectoryPath() async {
  final dir = await _getIoBackupDir();
  return dir.path;
}

Future<String> platformGetAutoBackupDirectoryPath() async {
  final dir = await _getIoBackupDir(subDir: 'AutoDaily');
  return dir.path;
}

Future<void> _tryWritePublicDownloadCopy(
    String fileName, String encodedJson) async {
  if (!Platform.isAndroid) return;
  try {
    final dlDir = Directory('/storage/emulated/0/Download/ShriShyam_Backups');
    if (!await dlDir.exists()) {
      await dlDir.create(recursive: true);
    }
    final publicFile = File(p.join(dlDir.path, fileName));
    await publicFile.writeAsString(encodedJson);
  } catch (_) {
    try {
      final rootDl = Directory('/storage/emulated/0/Download');
      if (await rootDl.exists()) {
        final publicFile = File(p.join(rootDl.path, fileName));
        await publicFile.writeAsString(encodedJson);
      }
    } catch (_) {}
  }
}

Future<BackupPlatformRecord> platformWriteBackupJson(
  String fileName,
  String encodedJson,
  Map<String, int> counts, {
  String? subDir,
  int? keepLatestCount,
}) async {
  final dir = await _getIoBackupDir(subDir: subDir);
  final file = File(p.join(dir.path, fileName));
  await file.writeAsString(encodedJson);
  await _tryWritePublicDownloadCopy(fileName, encodedJson);

  if (keepLatestCount != null && keepLatestCount > 0) {
    try {
      final all = dir
          .listSync()
          .whereType<File>()
          .where((f) => f.path.toLowerCase().endsWith('.json'))
          .toList()
        ..sort((a, b) =>
            b.statSync().modified.compareTo(a.statSync().modified));
      if (all.length > keepLatestCount) {
        for (final old in all.sublist(keepLatestCount)) {
          try {
            await old.delete();
          } catch (_) {}
        }
      }
    } catch (_) {}
  }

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
  final autoDir = await _getIoBackupDir(subDir: 'AutoDaily');
  final dirs = [dir, autoDir];
  final files = <File>[];
  for (final d in dirs) {
    if (await d.exists()) {
      files.addAll(
        d
            .listSync()
            .whereType<File>()
            .where((f) => f.path.toLowerCase().endsWith('.json')),
      );
    }
  }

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

Future<String> platformWriteTempBackupFile(
    String fileName, String encodedJson) async {
  final tempDir = await getTemporaryDirectory();
  final file = File(p.join(tempDir.path, fileName));
  await file.writeAsString(encodedJson);
  return file.path;
}

Future<String> platformGetTempFilePath(String fileName) async {
  final tempDir = await getTemporaryDirectory();
  return p.join(tempDir.path, fileName);
}

Future<void> platformShareFile(String filePath, {String? subject}) async {
  await Share.shareXFiles(
    [XFile(filePath, mimeType: 'application/json')],
    subject: subject ?? 'Shri Shyam Plywoods Backup',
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
