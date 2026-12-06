import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:intl/intl.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

class SalonBackupResult {
  const SalonBackupResult({
    required this.zipFilePath,
    required this.billsCount,
    required this.customersCount,
    required this.inventoryCount,
    required this.sizeBytes,
  });

  final String zipFilePath;
  final int billsCount;
  final int customersCount;
  final int inventoryCount;
  final int sizeBytes;
}

class PreUpdateBackupMeta {
  const PreUpdateBackupMeta({
    required this.zipPath,
    required this.createdAt,
    required this.billsCount,
    required this.customersCount,
    required this.fromVersion,
  });

  final String zipPath;
  final String createdAt;
  final int billsCount;
  final int customersCount;
  final String fromVersion;

  Map<String, dynamic> toJson() => {
        'zip_path': zipPath,
        'created_at': createdAt,
        'bills_count': billsCount,
        'customers_count': customersCount,
        'from_version': fromVersion,
      };

  factory PreUpdateBackupMeta.fromJson(Map<String, dynamic> map) => PreUpdateBackupMeta(
        zipPath: (map['zip_path'] ?? '').toString(),
        createdAt: (map['created_at'] ?? '').toString(),
        billsCount: (map['bills_count'] as num?)?.toInt() ?? 0,
        customersCount: (map['customers_count'] as num?)?.toInt() ?? 0,
        fromVersion: (map['from_version'] ?? '').toString(),
      );
}

/// Full portable ZIP backup & restore for Salon database + settings.
/// Runs automatically before downloading any APK update so zero data is ever lost.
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
    final appDocs = await getApplicationDocumentsDirectory().timeout(const Duration(seconds: 3));
    final dir = Directory(p.join(appDocs.path, 'pre_update_backups'));
    if (!await dir.exists()) await dir.create(recursive: true);
    return dir;
  }

  Future<SalonBackupResult> createPreUpdateBackupZip({
    required Map<String, dynamic> databaseSnapshot,
    required String fromVersion,
  }) async {
    final preDir = await _getPreUpdateDirectory();
    final stamp = DateFormat('yyyyMMdd_HHmmss').format(DateTime.now());
    final zipPath = p.join(preDir.path, 'AuraSalon_Backup_$stamp.zip');

    final billsCount = (databaseSnapshot['bills'] as List? ?? []).length;
    final customersCount = (databaseSnapshot['customers'] as List? ?? []).length;
    final inventoryCount = (databaseSnapshot['inventory'] as List? ?? []).length;

    final archive = Archive();
    final dbBytes = utf8.encode(jsonEncode(databaseSnapshot));
    archive.addFile(ArchiveFile('salon_database.json', dbBytes.length, dbBytes));

    final manifest = jsonEncode({
      'app': 'Aura_Salon_Pro',
      'from_version': fromVersion,
      'created_at': DateTime.now().toIso8601String(),
      'bills_count': billsCount,
      'customers_count': customersCount,
      'inventory_count': inventoryCount,
    });
    final manifestBytes = utf8.encode(manifest);
    archive.addFile(ArchiveFile('backup_manifest.json', manifestBytes.length, manifestBytes));

    final encoded = ZipEncoder().encode(archive) ?? <int>[];
    final outFile = File(zipPath);
    await outFile.writeAsBytes(encoded, flush: true);

    final meta = PreUpdateBackupMeta(
      zipPath: zipPath,
      createdAt: DateTime.now().toIso8601String(),
      billsCount: billsCount,
      customersCount: customersCount,
      fromVersion: fromVersion,
    );
    final metaFile = File(p.join(preDir.path, 'latest_pre_update.json'));
    await metaFile.writeAsString(jsonEncode(meta.toJson()), flush: true);

    // Best-effort secondary copy into Android external app directory
    try {
      final extDir = await getExternalStorageDirectory();
      if (extDir != null) {
        final extBackupDir = Directory(p.join(extDir.path, 'pre_update_backups'));
        if (!await extBackupDir.exists()) await extBackupDir.create(recursive: true);
        await outFile.copy(p.join(extBackupDir.path, p.basename(zipPath)));
      }
    } catch (_) {}

    return SalonBackupResult(
      zipFilePath: zipPath,
      billsCount: billsCount,
      customersCount: customersCount,
      inventoryCount: inventoryCount,
      sizeBytes: await outFile.length(),
    );
  }

  Future<PreUpdateBackupMeta?> getLatestPreUpdateBackupMeta() async {
    try {
      final preDir = await _getPreUpdateDirectory();
      final metaFile = File(p.join(preDir.path, 'latest_pre_update.json'));
      if (!await metaFile.exists()) return null;
      final decoded = jsonDecode(await metaFile.readAsString()) as Map<String, dynamic>;
      final meta = PreUpdateBackupMeta.fromJson(decoded);
      if (meta.zipPath.isEmpty || !await File(meta.zipPath).exists()) return null;
      return meta;
    } catch (_) {
      return null;
    }
  }

  Future<Map<String, dynamic>?> readLatestBackupSnapshot() async {
    final meta = await getLatestPreUpdateBackupMeta();
    if (meta == null) return null;
    return readSnapshotFromZip(meta.zipPath);
  }

  Future<Map<String, dynamic>?> readSnapshotFromZip(String zipFilePath) async {
    try {
      final zipFile = File(zipFilePath);
      if (!await zipFile.exists()) return null;
      final archive = ZipDecoder().decodeBytes(await zipFile.readAsBytes());
      for (final file in archive.files) {
        if (file.isFile && file.name.replaceAll('\\', '/') == 'salon_database.json') {
          final decoded = jsonDecode(utf8.decode(file.content as List<int>));
          if (decoded is Map<String, dynamic>) return decoded;
        }
      }
    } catch (_) {}
    return null;
  }
}
