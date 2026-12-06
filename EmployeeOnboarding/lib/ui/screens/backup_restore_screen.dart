import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/theme/app_theme.dart';
import '../../services/backup_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Full ZIP Backup (SQLite DB + attachments) & Restore UI.
class BackupRestoreScreen extends StatefulWidget {
  const BackupRestoreScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<BackupRestoreScreen> createState() => _BackupRestoreScreenState();
}

class _BackupRestoreScreenState extends State<BackupRestoreScreen> {
  bool _busy = false;
  String? _statusMessage;

  Future<void> _exportBackup() async {
    setState(() {
      _busy = true;
      _statusMessage = null;
    });
    try {
      final result = await BackupService.instance.createFullBackupZip();
      final sizeKb = (result.sizeBytes / 1024).toStringAsFixed(1);
      if (mounted) {
        setState(() {
          _statusMessage =
              'Backup ready: ${result.employeeCount} employees, ${result.attachmentFileCount} files ($sizeKb KB).';
        });
      }
      await Share.shareXFiles(
        [XFile(result.zipFilePath)],
        subject: 'Corporate HR Onboarding Backup',
        text:
            'Full SQLite & Documents Backup (${result.employeeCount} employees)',
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Backup failed: $e'),
            backgroundColor: AppTheme.dangerRed,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _restoreBackup() async {
    final picked = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['zip'],
    );
    final path = picked?.files.single.path;
    if (path == null) return;

    if (!mounted) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Confirm Restore'),
        content: const Text(
          'Restoring will replace current employee records, user accounts, and attachments with the contents of this backup ZIP. Continue?',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Restore Now'),
          ),
        ],
      ),
    );
    if (confirmed != true) return;

    setState(() {
      _busy = true;
      _statusMessage = null;
    });
    try {
      final res = await BackupService.instance.restoreFromBackupZip(path);
      await widget.session.refresh();
      if (mounted) {
        setState(() {
          _statusMessage =
              'Restored ${res.restoredEmployees} employees and ${res.restoredFiles} attachment files successfully.';
        });
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Backup restored successfully.'),
            backgroundColor: AppTheme.successGreen,
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Restore failed: $e'),
            backgroundColor: AppTheme.dangerRed,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final stats = widget.session.stats;

    return Scaffold(
      appBar: AppBar(title: const Text('Backup & Restore')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          children: [
            SectionCard(
              title: 'Current Database Summary',
              icon: Icons.storage_rounded,
              child: Row(
                children: [
                  _summaryPill('Employees', '${stats.totalEmployees}'),
                  const SizedBox(width: 10),
                  _summaryPill('Active', '${stats.activeEmployees}'),
                  const SizedBox(width: 10),
                  _summaryPill('App Users', '${stats.activeUsers}'),
                ],
              ),
            ),
            SectionCard(
              title: 'Full ZIP Backup (Recommended)',
              subtitle:
                  'Exports SQLite database + all employee photos, Aadhar, Medical, BGV & KYC documents into one portable .zip file.',
              icon: Icons.cloud_upload_outlined,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  ElevatedButton.icon(
                    onPressed: _busy ? null : _exportBackup,
                    icon: const Icon(Icons.archive_outlined),
                    label: Text(_busy
                        ? 'Processing...'
                        : 'Create & Share Full ZIP Backup'),
                  ),
                ],
              ),
            ),
            SectionCard(
              title: 'Restore from Backup ZIP',
              subtitle:
                  'Select a previously exported HR_Onboarding_Backup_*.zip file to restore on this or a new device.',
              icon: Icons.settings_backup_restore_rounded,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  OutlinedButton.icon(
                    onPressed: _busy ? null : _restoreBackup,
                    icon: const Icon(Icons.folder_open_outlined),
                    label: const Text('Select Backup ZIP & Restore'),
                  ),
                ],
              ),
            ),
            if (_statusMessage != null)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(
                  color: AppTheme.successBg,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: const Color(0xFF86EFAC)),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.check_circle_outline,
                        color: AppTheme.successGreen),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        _statusMessage!,
                        style: const TextStyle(
                          color: AppTheme.successGreen,
                          fontWeight: FontWeight.w600,
                          fontSize: 13,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _summaryPill(String label, String value) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 12),
        decoration: BoxDecoration(
          color: AppTheme.surfaceTint,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: AppTheme.borderSlate),
        ),
        child: Column(
          children: [
            Text(
              value,
              style: const TextStyle(
                fontSize: 19,
                fontWeight: FontWeight.w800,
                color: AppTheme.primaryNavy,
              ),
            ),
            Text(
              label,
              style: const TextStyle(
                fontSize: 12,
                color: AppTheme.textSecondary,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
