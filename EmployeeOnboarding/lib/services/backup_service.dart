import 'dart:convert';
import 'dart:io';

import 'package:archive/archive_io.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../data/db/app_database.dart';
import 'attachment_service.dart';

class BackupResult {
  const BackupResult({
    required this.zipFilePath,
    required this.employeeCount,
    required this.attachmentFileCount,
    required this.sizeBytes,
  });

  final String zipFilePath;
  final int employeeCount;
  final int attachmentFileCount;
  final int sizeBytes;
}

class RestoreResult {
  const RestoreResult({
    required this.restoredEmployees,
    required this.restoredFiles,
    required this.backupTimestamp,
  });

  final int restoredEmployees;
  final int restoredFiles;
  final String backupTimestamp;
}

class PreUpdateBackupMeta {
  const PreUpdateBackupMeta({
    required this.zipPath,
    required this.createdAt,
    required this.employeeCount,
    required this.fromVersion,
  });

  final String zipPath;
  final String createdAt;
  final int employeeCount;
  final String fromVersion;

  Map<String, dynamic> toJson() => {
        'zip_path': zipPath,
        'created_at': createdAt,
        'employee_count': employeeCount,
        'from_version': fromVersion,
      };

  factory PreUpdateBackupMeta.fromJson(Map<String, dynamic> map) {
    return PreUpdateBackupMeta(
      zipPath: (map['zip_path'] ?? '') as String,
      createdAt: (map['created_at'] ?? '') as String,
      employeeCount: (map['employee_count'] as num?)?.toInt() ?? 0,
      fromVersion: (map['from_version'] ?? '') as String,
    );
  }
}

/// Full portable ZIP backup & restore for SQLite DB + employee photos/documents.
class BackupService {
  BackupService._();

  static final BackupService instance = BackupService._();

  String? _overridePreUpdateDir;

  void configurePreUpdateDirForTesting(String dirPath) {
    _overridePreUpdateDir = dirPath;
  }

  Future<Directory> _getPreUpdateDirectory() async {
    if (_overridePreUpdateDir != null) {
      final dir = Directory(_overridePreUpdateDir!);
      if (!await dir.exists()) await dir.create(recursive: true);
      return dir;
    }
    final appDocs = await getApplicationDocumentsDirectory();
    final dir = Directory(p.join(appDocs.path, 'pre_update_backups'));
    if (!await dir.exists()) await dir.create(recursive: true);
    return dir;
  }

  Future<BackupResult> createFullBackupZip({String? outputDirectory}) async {
    final db = AppDatabase.instance;
    final stats = await db.getDashboardStats();
    final dbPath = await db.getDatabasePath();

    // Close DB briefly so SQLite WAL/journal flushes cleanly before archiving.
    await db.close();

    final filesRoot = await AttachmentService.instance.getFilesRootDirectory();
    final outDirPath =
        outputDirectory ?? (await getTemporaryDirectory()).path;
    final stamp = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
    final zipPath = p.join(outDirPath, 'HR_Onboarding_Backup_$stamp.zip');

    final archive = Archive();

    // 1. Add SQLite database file
    final dbFile = File(dbPath);
    if (await dbFile.exists()) {
      final dbBytes = await dbFile.readAsBytes();
      archive.addFile(
        ArchiveFile(AppDatabase.dbFileName, dbBytes.length, dbBytes),
      );
    }

    // 2. Add all files inside hr_files/ recursively
    int fileCount = 0;
    if (await filesRoot.exists()) {
      final entities = filesRoot.listSync(recursive: true);
      for (final entity in entities) {
        if (entity is File) {
          final relInsideRoot =
              p.relative(entity.path, from: filesRoot.path).replaceAll('\\', '/');
          final bytes = await entity.readAsBytes();
          archive.addFile(
            ArchiveFile('hr_files/$relInsideRoot', bytes.length, bytes),
          );
          fileCount++;
        }
      }
    }

    // 3. Add manifest metadata
    final manifest = jsonEncode({
      'app': 'PG_Corporate_HR_Onboarding',
      'schema_version': AppDatabase.dbVersion,
      'created_at': DateTime.now().toIso8601String(),
      'employee_count': stats.totalEmployees,
      'attachment_count': fileCount,
    });
    final manifestBytes = utf8.encode(manifest);
    archive.addFile(
      ArchiveFile('backup_manifest.json', manifestBytes.length, manifestBytes),
    );

    final encoded = ZipEncoder().encode(archive);
    final outFile = File(zipPath);
    await outFile.writeAsBytes(encoded, flush: true);

    // Reopen database for continued app usage
    await db.database;

    return BackupResult(
      zipFilePath: zipPath,
      employeeCount: stats.totalEmployees,
      attachmentFileCount: fileCount,
      sizeBytes: await outFile.length(),
    );
  }

  /// Creates an automatic pre-update safety backup before downloading/installing an update.
  Future<BackupResult> createPreUpdateBackupZip({
    required String fromVersion,
  }) async {
    final preDir = await _getPreUpdateDirectory();
    final result = await createFullBackupZip(outputDirectory: preDir.path);

    final meta = PreUpdateBackupMeta(
      zipPath: result.zipFilePath,
      createdAt: DateTime.now().toIso8601String(),
      employeeCount: result.employeeCount,
      fromVersion: fromVersion,
    );
    final metaFile = File(p.join(preDir.path, 'latest_pre_update.json'));
    await metaFile.writeAsString(jsonEncode(meta.toJson()), flush: true);

    // Best-effort secondary copy into Android external app directory
    try {
      final extDir = await getExternalStorageDirectory();
      if (extDir != null) {
        final extBackupDir = Directory(p.join(extDir.path, 'pre_update_backups'));
        if (!await extBackupDir.exists()) {
          await extBackupDir.create(recursive: true);
        }
        final destCopy = File(
          p.join(extBackupDir.path, p.basename(result.zipFilePath)),
        );
        await File(result.zipFilePath).copy(destCopy.path);
      }
    } catch (_) {}

    return result;
  }

  Future<PreUpdateBackupMeta?> getLatestPreUpdateBackupMeta() async {
    try {
      final preDir = await _getPreUpdateDirectory();
      final metaFile = File(p.join(preDir.path, 'latest_pre_update.json'));
      if (!await metaFile.exists()) return null;
      final decoded =
          jsonDecode(await metaFile.readAsString()) as Map<String, dynamic>;
      final meta = PreUpdateBackupMeta.fromJson(decoded);
      if (meta.zipPath.isEmpty || !await File(meta.zipPath).exists()) {
        return null;
      }
      return meta;
    } catch (_) {
      return null;
    }
  }

  /// Automatically reconnects/restores SQLite + attachments if a post-update startup
  /// finds an empty database while a pre-update safety backup exists.
  Future<RestoreResult?> autoReconnectPreUpdateBackupIfNeeded() async {
    final stats = await AppDatabase.instance.getDashboardStats();
    if (stats.totalEmployees > 0) {
      return null;
    }
    final meta = await getLatestPreUpdateBackupMeta();
    if (meta == null || meta.employeeCount <= 0) {
      return null;
    }
    return restoreFromBackupZip(meta.zipPath);
  }

  Future<RestoreResult> restoreFromBackupZip(String zipFilePath) async {
    final zipFile = File(zipFilePath);
    if (!await zipFile.exists()) {
      throw Exception('Selected backup file does not exist.');
    }

    final bytes = await zipFile.readAsBytes();
    final archive = ZipDecoder().decodeBytes(bytes);

    ArchiveFile? dbEntry;
    ArchiveFile? manifestEntry;
    final attachmentEntries = <ArchiveFile>[];

    for (final file in archive.files) {
      if (!file.isFile) continue;
      final normalized = file.name.replaceAll('\\', '/');
      if (normalized == AppDatabase.dbFileName) {
        dbEntry = file;
      } else if (normalized == 'backup_manifest.json') {
        manifestEntry = file;
      } else if (normalized.startsWith('hr_files/')) {
        attachmentEntries.add(file);
      }
    }

    if (dbEntry == null) {
      throw Exception('Invalid backup archive: ${AppDatabase.dbFileName} missing.');
    }

    String backupTime = '';
    if (manifestEntry != null) {
      final decoded = jsonDecode(utf8.decode(manifestEntry.content as List<int>))
          as Map<String, dynamic>;
      backupTime = (decoded['created_at'] ?? '') as String;
    }

    final db = AppDatabase.instance;
    final dbPath = await db.getDatabasePath();
    final filesRoot = await AttachmentService.instance.getFilesRootDirectory();

    await db.close();

    // Replace database atomically via staging file
    final dbParent = Directory(p.dirname(dbPath));
    if (!await dbParent.exists()) {
      await dbParent.create(recursive: true);
    }
    final tempDbFile = File('$dbPath.restore_tmp');
    await tempDbFile.writeAsBytes(dbEntry.content as List<int>, flush: true);

    // Clean any SQLite WAL/SHM remnants
    for (final suffix in ['-wal', '-shm', '-journal']) {
      final sidecar = File('$dbPath$suffix');
      if (await sidecar.exists()) {
        await sidecar.delete();
      }
    }
    await tempDbFile.rename(dbPath);

    // Restore attachments
    if (await filesRoot.exists()) {
      await filesRoot.delete(recursive: true);
    }
    await filesRoot.create(recursive: true);

    int restoredFiles = 0;
    for (final entry in attachmentEntries) {
      final relPath = entry.name
          .replaceAll('\\', '/')
          .substring('hr_files/'.length);
      if (relPath.isEmpty || relPath.contains('..')) continue;
      final dest = File(p.joinAll([filesRoot.path, ...relPath.split('/')]));
      await dest.parent.create(recursive: true);
      await dest.writeAsBytes(entry.content as List<int>, flush: true);
      restoredFiles++;
    }

    // Reopen & verify restored DB
    await db.database;
    final stats = await db.getDashboardStats();

    return RestoreResult(
      restoredEmployees: stats.totalEmployees,
      restoredFiles: restoredFiles,
      backupTimestamp: backupTime,
    );
  }
}
