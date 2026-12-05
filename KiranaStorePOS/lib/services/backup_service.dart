import 'dart:convert';
import 'dart:io';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'package:file_picker/file_picker.dart';
import '../database/db_helper.dart';

class GoogleDriveBackupResult {
  final bool success;
  final String method; // 'DRIVE_APP' or 'SHARE_FALLBACK'
  final String fileName;
  final String message;

  GoogleDriveBackupResult({
    required this.success,
    required this.method,
    required this.fileName,
    required this.message,
  });
}

class LocalBackupResult {
  final bool success;
  final String? savedPath;
  final String fileName;
  final String message;

  LocalBackupResult({
    required this.success,
    this.savedPath,
    required this.fileName,
    required this.message,
  });
}

class BackupService {
  static const MethodChannel _driveChannel = MethodChannel('com.kiranastore.pos/drive');

  /// 1. Direct Save to Google Drive:
  /// Opens Google Drive's native "Save to Drive" screen directly without requiring
  /// any OAuth ID, client keys, or complex cloud setup.
  static Future<GoogleDriveBackupResult> saveToGoogleDrive() async {
    try {
      final jsonString = await DatabaseHelper.instance.exportToJson();
      final dateStr = DateTime.now().toIso8601String().replaceAll(':', '-').substring(0, 19);
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana_Store');
      final cleanStore = storeName.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '_');
      final fileName = '${cleanStore}_Full_Backup_$dateStr.json';

      // 1. Save in temporary/cache dir so Android FileProvider can share cleanly
      final tempDir = await getTemporaryDirectory();
      final shareFile = File('${tempDir.path}/$fileName');
      await shareFile.writeAsString(jsonString);

      // 2. Also keep a persistent copy in app documents
      try {
        final docDir = await getApplicationDocumentsDirectory();
        final docFile = File('${docDir.path}/$fileName');
        await docFile.writeAsString(jsonString);
      } catch (_) {}

      // 3. Launch native Google Drive app directly
      try {
        final result = await _driveChannel.invokeMethod<bool>('launchGoogleDriveApp', {
          'filePath': shareFile.path,
          'title': fileName,
        });

        if (result == true) {
          return GoogleDriveBackupResult(
            success: true,
            method: 'DRIVE_APP',
            fileName: fileName,
            message: '🚀 Google Drive open ho gaya hai! Wahan "Save" dabakar file apne Google Drive me save karein.',
          );
        }
      } on PlatformException catch (e) {
        if (e.code == 'NOT_INSTALLED') {
          // Google Drive app is missing -> Open share sheet so user can choose Drive or other apps
          await Share.shareXFiles(
            [XFile(shareFile.path, mimeType: 'application/json')],
            text: 'Kirana Store Full Data Backup ($fileName)',
            subject: 'Kirana Store Full Backup',
          );
          return GoogleDriveBackupResult(
            success: true,
            method: 'SHARE_FALLBACK',
            fileName: fileName,
            message: 'Google Drive app install nahi mila. Share menu open kar diya gaya hai.',
          );
        }
      }

      // Fallback to share sheet if direct intent fails
      await Share.shareXFiles(
        [XFile(shareFile.path, mimeType: 'application/json')],
        text: 'Kirana Store Full Data Backup ($fileName)',
        subject: 'Kirana Store Full Backup',
      );

      return GoogleDriveBackupResult(
        success: true,
        method: 'SHARE_FALLBACK',
        fileName: fileName,
        message: 'Google Drive / Share option open kar diya gaya hai.',
      );
    } catch (e) {
      return GoogleDriveBackupResult(
        success: false,
        method: 'ERROR',
        fileName: '',
        message: 'Google Drive backup error: $e',
      );
    }
  }

  /// 2. Save Local Backup to Phone Storage / Downloads:
  /// Explicitly saves to Phone Storage / Downloads folder so user has an offline local copy.
  static Future<LocalBackupResult> saveLocalBackup() async {
    try {
      final jsonString = await DatabaseHelper.instance.exportToJson();
      final dateStr = DateTime.now().toIso8601String().replaceAll(':', '-').substring(0, 19);
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana_Store');
      final cleanStore = storeName.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '_');
      final fileName = '${cleanStore}_Full_Backup_$dateStr.json';

      // 1. Save in app internal documents
      final directory = await getApplicationDocumentsDirectory();
      final localFile = File('${directory.path}/$fileName');
      await localFile.writeAsString(jsonString);

      // 2. Try saving directly into public Download folder if accessible
      String? publicDownloadPath;
      try {
        final downloadDir = Directory('/storage/emulated/0/Download');
        if (await downloadDir.exists()) {
          final publicFile = File('${downloadDir.path}/$fileName');
          await publicFile.writeAsString(jsonString);
          publicDownloadPath = publicFile.path;
        }
      } catch (_) {}

      // 3. Open Android Document Saver so user can confirm and save to their preferred local folder
      final bytes = Uint8List.fromList(utf8.encode(jsonString));
      final savedPath = await FilePicker.platform.saveFile(
        dialogTitle: 'Save Local Backup to Phone Storage / Downloads:',
        fileName: fileName,
        type: FileType.custom,
        allowedExtensions: ['json'],
        bytes: bytes,
      );

      final finalPath = savedPath ?? publicDownloadPath ?? localFile.path;

      return LocalBackupResult(
        success: true,
        savedPath: finalPath,
        fileName: fileName,
        message: '🎉 Local Backup successfully saved!\nLocation: $finalPath',
      );
    } catch (e) {
      return LocalBackupResult(
        success: false,
        fileName: '',
        message: 'Local backup error: $e',
      );
    }
  }

  /// 3. Share Full Backup to WhatsApp / Email
  static Future<String?> exportAndShareBackup({bool isDriveTarget = false}) async {
    try {
      final jsonString = await DatabaseHelper.instance.exportToJson();
      final directory = await getApplicationDocumentsDirectory();
      final dateStr = DateTime.now().toIso8601String().replaceAll(':', '-').substring(0, 19);
      final storeName = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Kirana_Store');
      final cleanStore = storeName.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '_');
      final fileName = '${cleanStore}_Full_Backup_$dateStr.json';
      final file = File('${directory.path}/$fileName');

      await file.writeAsString(jsonString);

      // Trigger Android Share sheet specifically for WhatsApp / Email
      await Share.shareXFiles(
        [XFile(file.path, mimeType: 'application/json')],
        text: 'Kirana Store Full 100% Data Backup - $dateStr',
        subject: 'Kirana Store Full Data Backup',
      );

      return file.path;
    } catch (e) {
      return null;
    }
  }

  /// 4. Restore from Google Drive or Phone Storage
  static Future<BackupRestoreResult> pickAndRestoreBackupDetailed() async {
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['json'],
      );

      if (result != null && result.files.single.path != null) {
        final file = File(result.files.single.path!);
        final jsonString = await file.readAsString();
        return await DatabaseHelper.instance.restoreDatabaseFromJson(jsonString);
      }
      return BackupRestoreResult(
        success: false,
        message: 'No file was selected.',
      );
    } catch (e) {
      return BackupRestoreResult(
        success: false,
        message: 'Restore error: $e',
      );
    }
  }

  /// Legacy helper for boolean return
  static Future<bool> pickAndRestoreBackup() async {
    final res = await pickAndRestoreBackupDetailed();
    return res.success;
  }
}
