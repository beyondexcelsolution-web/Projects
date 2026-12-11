import 'dart:io';

import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import '../data/models/employee.dart';

/// Manages portable local storage of employee photos, KYC docs, and company logo.
class AttachmentService {
  AttachmentService._();

  static final AttachmentService instance = AttachmentService._();

  String? _overrideRootDir;

  void configureForTesting(String rootDir) {
    _overrideRootDir = rootDir;
  }

  Future<Directory> getFilesRootDirectory() async {
    if (_overrideRootDir != null) {
      final dir = Directory(p.join(_overrideRootDir!, 'hr_files'));
      if (!await dir.exists()) await dir.create(recursive: true);
      return dir;
    }
    final appDocs = await getApplicationDocumentsDirectory();
    final dir = Directory(p.join(appDocs.path, 'hr_files'));
    if (!await dir.exists()) {
      await dir.create(recursive: true);
    }
    return dir;
  }

  /// Copies a picked file into portable `hr_files/attachments/<folder>/<docKey>.<ext>`.
  Future<EmployeeAttachment> saveEmployeeAttachment({
    required String folderKey,
    required String docKey,
    required String sourceFilePath,
  }) async {
    final root = await getFilesRootDirectory();
    final targetDir = Directory(p.join(root.path, 'attachments', folderKey));
    if (!await targetDir.exists()) {
      await targetDir.create(recursive: true);
    }

    final ext = p.extension(sourceFilePath).isEmpty
        ? '.jpg'
        : p.extension(sourceFilePath).toLowerCase();
    final targetName = '${docKey}_${DateTime.now().millisecondsSinceEpoch}$ext';
    final destFile = File(p.join(targetDir.path, targetName));
    await File(sourceFilePath).copy(destFile.path);

    final relativePath = p.join('attachments', folderKey, targetName);
    return EmployeeAttachment(
      employeeId: folderKey,
      docKey: docKey,
      relativePath: relativePath,
      originalName: p.basename(sourceFilePath),
      uploadedAt: DateTime.now().toIso8601String(),
    );
  }

  /// Saves company logo inside `hr_files/branding/`.
  Future<String> saveCompanyLogo(String sourceFilePath) async {
    final root = await getFilesRootDirectory();
    final brandingDir = Directory(p.join(root.path, 'branding'));
    if (!await brandingDir.exists()) {
      await brandingDir.create(recursive: true);
    }
    final ext = p.extension(sourceFilePath).isEmpty
        ? '.png'
        : p.extension(sourceFilePath).toLowerCase();
    final fileName = 'company_logo_${DateTime.now().millisecondsSinceEpoch}$ext';
    final dest = File(p.join(brandingDir.path, fileName));
    await File(sourceFilePath).copy(dest.path);
    return p.join('branding', fileName);
  }

  /// Resolves a stored relative path into a local [File] if present.
  Future<File?> resolveFile(String? relativeOrAbsolutePath) async {
    if (relativeOrAbsolutePath == null || relativeOrAbsolutePath.trim().isEmpty) {
      return null;
    }
    if (p.isAbsolute(relativeOrAbsolutePath)) {
      final f = File(relativeOrAbsolutePath);
      return await f.exists() ? f : null;
    }
    final root = await getFilesRootDirectory();
    final normalized = relativeOrAbsolutePath.replaceAll('\\', '/');
    final full = File(p.joinAll([root.path, ...normalized.split('/')]));
    if (await full.exists()) {
      return full;
    }
    return null;
  }

  /// Moves draft attachments stored under a temporary folder to the generated Employee ID folder.
  Future<Map<String, EmployeeAttachment>> finalizeDraftAttachments({
    required String employeeId,
    required Map<String, EmployeeAttachment> draftMap,
  }) async {
    final root = await getFilesRootDirectory();
    final finalMap = <String, EmployeeAttachment>{};

    for (final entry in draftMap.entries) {
      final att = entry.value;
      final existingFile = await resolveFile(att.relativePath);
      if (existingFile == null) continue;

      final targetDir = Directory(p.join(root.path, 'attachments', employeeId));
      if (!await targetDir.exists()) {
        await targetDir.create(recursive: true);
      }

      final fileName = p.basename(existingFile.path);
      final targetPath = p.join(targetDir.path, fileName);
      if (existingFile.path != targetPath) {
        await existingFile.copy(targetPath);
      }

      final rel = p.join('attachments', employeeId, fileName);
      finalMap[entry.key] = EmployeeAttachment(
        employeeId: employeeId,
        docKey: att.docKey,
        relativePath: rel,
        originalName: att.originalName,
        uploadedAt: att.uploadedAt,
      );
    }

    return finalMap;
  }
}
