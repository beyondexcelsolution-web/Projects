import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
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

class GoogleDriveBackupResult {
  final bool success;
  final String fileName;
  final String message;

  const GoogleDriveBackupResult({
    required this.success,
    required this.fileName,
    required this.message,
  });
}

class BackupService {
  static final BackupService instance = BackupService._();
  BackupService._();

  static const MethodChannel _driveChannel =
      MethodChannel('com.plystock.plystock_app/drive');

  Future<String> getBackupDirectoryPath() => platformGetBackupDirectoryPath();
  Future<String> getAutoBackupDirectoryPath() =>
      platformGetAutoBackupDirectoryPath();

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

  /// Daily automatic backup to phone local folder (`PlyStock_Backups/AutoDaily/`).
  /// Runs once per calendar day when `auto_backup_enabled` is `'1'` (default).
  Future<LocalBackupInfo?> runDailyAutoBackupIfDue({bool force = false}) async {
    try {
      final db = DatabaseService.instance;
      final settings = await db.getSettings();
      final enabled = (settings['auto_backup_enabled'] ?? '1') == '1';
      if (!force && !enabled) return null;

      final todayKey = DateFormat('yyyy-MM-dd').format(DateTime.now());
      final lastDate = settings['auto_backup_last_date'] ?? '';
      if (!force && lastDate == todayKey) return null;

      final snapshot = await db.exportFullSnapshot();
      final stamp = DateFormat('yyyyMMdd').format(DateTime.now());
      final fileName = 'plystock_auto_$stamp.json';
      final encoded = const JsonEncoder.withIndent('  ').convert(snapshot);

      final data = snapshot['data'] as Map<String, dynamic>;
      final counts = <String, int>{
        for (final entry in data.entries)
          entry.key: (entry.value as List<dynamic>).length,
      };

      final rec = await platformWriteBackupJson(
        fileName,
        encoded,
        counts,
        subDir: 'AutoDaily',
        keepLatestCount: 30,
      );

      await db.saveSetting('auto_backup_last_date', todayKey);
      await db.saveSetting(
          'auto_backup_last_at', DateTime.now().toIso8601String());

      return LocalBackupInfo(
        filePath: rec.filePath,
        fileName: rec.fileName,
        createdAt: rec.createdAt,
        sizeBytes: rec.sizeBytes,
        recordCounts: rec.recordCounts,
      );
    } catch (_) {
      return null;
    }
  }

  Future<String?> getDriveFolderName() async {
    if (kIsWeb) return null;
    try {
      return await _driveChannel.invokeMethod<String>('folderName');
    } catch (_) {
      return null;
    }
  }

  Future<String?> pickDriveFolder() async {
    if (kIsWeb) return null;
    return _driveChannel.invokeMethod<String>('pickFolder');
  }

  /// Saves backup JSON and opens Google Drive directly into user's folder/account.
  Future<GoogleDriveBackupResult> saveToGoogleDrive({
    String gmailId = '',
  }) async {
    try {
      final cleanGmail = gmailId.trim();
      if (cleanGmail.isNotEmpty) {
        await DatabaseService.instance.saveSetting('drive_gmail_id', cleanGmail);
      }

      final snapshot = await DatabaseService.instance.exportFullSnapshot();
      final stamp = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
      final fileName = 'ShriShyam_Drive_Backup_$stamp.json';
      final encoded = const JsonEncoder.withIndent('  ').convert(snapshot);

      final data = snapshot['data'] as Map<String, dynamic>;
      final counts = <String, int>{
        for (final entry in data.entries)
          entry.key: (entry.value as List<dynamic>).length,
      };
      await platformWriteBackupJson(fileName, encoded, counts);
      final tempPath = await platformWriteTempBackupFile(fileName, encoded);

      if (kIsWeb) {
        await platformShareFile(tempPath, subject: fileName);
        return GoogleDriveBackupResult(
          success: true,
          fileName: fileName,
          message: 'Backup created ($fileName).',
        );
      }

      // 1. If a persistent Drive folder was linked via SAF, also save directly inside it
      String? linkedFolder;
      try {
        final hasFolder =
            await _driveChannel.invokeMethod<bool>('hasFolder') ?? false;
        if (hasFolder) {
          linkedFolder = await _driveChannel.invokeMethod<String>('saveFile', {
            'path': tempPath,
            'fileName': fileName,
          });
          // Also save latest stable file name so 1-tap Drive restore finds it immediately
          await _driveChannel.invokeMethod<String>('saveFile', {
            'path': tempPath,
            'fileName': 'ShriShyam_Latest_Backup.json',
          });
        }
      } catch (_) {}

      // 2. Open Google Drive app directly with the backup file & Gmail hint
      try {
        final opened =
            await _driveChannel.invokeMethod<bool>('launchGoogleDriveApp', {
                  'filePath': tempPath,
                  'title': fileName,
                  'gmail': cleanGmail,
                }) ??
                false;
        if (opened) {
          await DatabaseService.instance.saveSetting(
            'drive_last_backup_at',
            DateTime.now().toIso8601String(),
          );
          final folderNote = linkedFolder != null
              ? 'Saved in "$linkedFolder" and opened Google Drive'
              : 'Google Drive opened — select your folder and tap Save';
          return GoogleDriveBackupResult(
            success: true,
            fileName: fileName,
            message: '$folderNote ($fileName).',
          );
        }
      } on PlatformException catch (_) {
        await platformShareFile(
          tempPath,
          subject: 'Shri Shyam Backup ($cleanGmail)',
        );
        return GoogleDriveBackupResult(
          success: true,
          fileName: fileName,
          message: 'Share sheet opened — choose Google Drive to save $fileName.',
        );
      }

      return GoogleDriveBackupResult(
        success: true,
        fileName: fileName,
        message: 'Backup saved locally ($fileName).',
      );
    } catch (e) {
      return GoogleDriveBackupResult(
        success: false,
        fileName: '',
        message: 'Google Drive backup failed: $e',
      );
    }
  }

  Future<bool> restoreFromDriveFolder() async {
    if (kIsWeb) return false;
    final hasFolder =
        await _driveChannel.invokeMethod<bool>('hasFolder') ?? false;
    if (!hasFolder) {
      throw Exception('Please link your Google Drive folder first.');
    }
    final tempDest =
        await platformGetTempFilePath('shri_shyam_drive_restore.json');
    final found = await _driveChannel.invokeMethod<bool>('readFile', {
          'fileName': 'ShriShyam_Latest_Backup.json',
          'destPath': tempDest,
        }) ??
        false;
    if (!found) {
      throw Exception(
          'No ShriShyam_Latest_Backup.json found in linked folder. Use "Import JSON" to pick any backup file from Google Drive.');
    }
    await restoreFromFilePath(tempDest);
    return true;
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
