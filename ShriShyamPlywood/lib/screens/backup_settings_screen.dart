import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../services/backup_service.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class BackupSettingsScreen extends StatefulWidget {
  const BackupSettingsScreen({super.key});

  @override
  State<BackupSettingsScreen> createState() => _BackupSettingsScreenState();
}

class _BackupSettingsScreenState extends State<BackupSettingsScreen> {
  List<LocalBackupInfo> _backups = [];
  String _backupFolderPath = '';
  String _autoBackupFolderPath = '';
  String? _driveFolderName;
  late TextEditingController _gmailCtrl;
  bool _loading = true;
  bool _driveBusy = false;
  bool _autoBusy = false;

  @override
  void initState() {
    super.initState();
    final provider = context.read<AppProvider>();
    _gmailCtrl =
        TextEditingController(text: provider.settings['drive_gmail_id'] ?? '');
    _loadBackups();
  }

  @override
  void dispose() {
    _gmailCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadBackups() async {
    setState(() => _loading = true);
    final dirPath = await BackupService.instance.getBackupDirectoryPath();
    final autoPath = await BackupService.instance.getAutoBackupDirectoryPath();
    final driveFolder = await BackupService.instance.getDriveFolderName();
    final list = await BackupService.instance.listLocalBackups();
    if (mounted) {
      setState(() {
        _backupFolderPath = dirPath;
        _autoBackupFolderPath = autoPath;
        _driveFolderName = driveFolder;
        _backups = list;
        _loading = false;
      });
    }
  }

  Future<void> _backupToGoogleDrive(AppProvider provider) async {
    final gmail = _gmailCtrl.text.trim();
    if (gmail.isEmpty || !gmail.contains('@')) {
      showAppSnack(
        context,
        'Please enter your logged-in Gmail ID (e.g. name@gmail.com).',
        isError: true,
      );
      return;
    }
    setState(() => _driveBusy = true);
    try {
      await provider.saveBackupPreference('drive_gmail_id', gmail);
      final res =
          await BackupService.instance.saveToGoogleDrive(gmailId: gmail);
      await provider.refreshAll();
      await _loadBackups();
      if (mounted) {
        showAppSnack(context, res.message, isError: !res.success);
      }
    } finally {
      if (mounted) setState(() => _driveBusy = false);
    }
  }

  Future<void> _linkDriveFolder() async {
    setState(() => _driveBusy = true);
    try {
      final folder = await BackupService.instance.pickDriveFolder();
      await _loadBackups();
      if (mounted && folder != null) {
        showAppSnack(context, 'Google Drive folder linked: $folder');
      }
    } catch (e) {
      if (mounted) {
        showAppSnack(context, e.toString().replaceFirst('Exception: ', ''),
            isError: true);
      }
    } finally {
      if (mounted) setState(() => _driveBusy = false);
    }
  }

  Future<void> _restoreFromDriveFolder(AppProvider provider) async {
    final ok = await showConfirmDialog(
      context,
      title: 'Restore from Google Drive Folder',
      message:
          'Restore database from ShriShyam_Latest_Backup.json in your linked Drive folder?',
      confirmLabel: 'Restore',
    );
    if (!ok) return;
    setState(() => _driveBusy = true);
    try {
      await BackupService.instance.restoreFromDriveFolder();
      await provider.refreshAll();
      if (mounted) showAppSnack(context, 'Restored from Google Drive!');
    } catch (e) {
      if (mounted) {
        showAppSnack(context, e.toString().replaceFirst('Exception: ', ''),
            isError: true);
      }
    } finally {
      if (mounted) setState(() => _driveBusy = false);
    }
  }

  Future<void> _runAutoBackupNow(AppProvider provider) async {
    setState(() => _autoBusy = true);
    try {
      final info =
          await BackupService.instance.runDailyAutoBackupIfDue(force: true);
      await provider.refreshAll();
      await _loadBackups();
      if (mounted) {
        showAppSnack(
          context,
          info != null
              ? 'Daily auto-backup saved: ${info.fileName}'
              : 'Auto-backup completed.',
        );
      }
    } finally {
      if (mounted) setState(() => _autoBusy = false);
    }
  }

  Future<void> _createBackup() async {
    try {
      final info = await BackupService.instance.createLocalBackup();
      await _loadBackups();
      if (mounted) {
        showAppSnack(context, 'Local backup created: ${info.fileName}');
      }
    } catch (e) {
      if (mounted) showAppSnack(context, e.toString(), isError: true);
    }
  }

  Future<void> _importBackupFile(AppProvider provider) async {
    try {
      final res = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['json'],
        withData: true,
      );
      if (res == null) return;
      final picked = res.files.single;
      if (picked.path == null && picked.bytes == null) return;
      if (!mounted) return;
      final confirm = await showConfirmDialog(
        context,
        title: 'Restore Backup from File',
        message:
            'Restoring from this file will replace current godown records with the backup snapshot. Continue?',
        confirmLabel: 'Restore Now',
      );
      if (!confirm) return;
      if (picked.bytes != null) {
        await BackupService.instance
            .restoreFromJsonString(String.fromCharCodes(picked.bytes!));
      } else {
        await BackupService.instance.restoreFromFilePath(picked.path!);
      }
      await provider.refreshAll();
      if (mounted) {
        showAppSnack(context, 'Database restored successfully!');
      }
    } catch (e) {
      if (mounted) showAppSnack(context, e.toString(), isError: true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.backup)) {
      return Scaffold(
        appBar: AppBar(title: const Text('Local Backup & Settings')),
        body: const PermissionDeniedView(moduleName: 'Backup & Settings'),
      );
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Local Backup & Settings')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 30),
        children: [
          // 1. Google Drive Backup Card (Gmail ID + Open Google Drive Folder)
          ClickableCard(
            color: AppColors.blueSoft,
            borderColor: AppColors.blue.withOpacity(0.35),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Row(
                  children: [
                    Icon(Icons.add_to_drive_rounded, color: AppColors.blue),
                    SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Google Drive Cloud Backup',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                          color: AppColors.blue,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                const Text(
                  'Enter your logged-in Gmail ID and tap Backup to open Google Drive and save your full database inside a Drive folder.',
                  style: TextStyle(
                    fontSize: 12,
                    color: AppColors.textPrimary,
                    height: 1.35,
                  ),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: _gmailCtrl,
                  keyboardType: TextInputType.emailAddress,
                  decoration: const InputDecoration(
                    labelText: 'Logged-in Gmail ID *',
                    hintText: 'e.g. yourname@gmail.com',
                    prefixIcon: Icon(Icons.email_outlined),
                    fillColor: Colors.white,
                  ),
                ),
                if (_driveFolderName != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    'Linked Drive Folder: $_driveFolderName',
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      color: AppColors.emerald,
                    ),
                  ),
                ],
                const SizedBox(height: 10),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.blue,
                    padding: const EdgeInsets.symmetric(vertical: 13),
                  ),
                  onPressed: _driveBusy
                      ? null
                      : () => _backupToGoogleDrive(provider),
                  icon: _driveBusy
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(
                              color: Colors.white, strokeWidth: 2),
                        )
                      : const Icon(Icons.cloud_upload_rounded, size: 18),
                  label: Text(
                    _driveBusy
                        ? 'Opening Google Drive...'
                        : 'Backup & Open Google Drive',
                  ),
                ),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _driveBusy ? null : _linkDriveFolder,
                        icon: const Icon(Icons.create_new_folder_outlined,
                            size: 17),
                        label: const Text('Link Folder'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: _driveBusy
                            ? null
                            : () => _restoreFromDriveFolder(provider),
                        icon: const Icon(Icons.cloud_download_outlined,
                            size: 17),
                        label: const Text('Restore Drive'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          // 2. Daily Automatic Local Backup Card
          ClickableCard(
            color: AppColors.primarySoft,
            borderColor: AppColors.primary.withOpacity(0.35),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  value: (provider.settings['auto_backup_enabled'] ?? '1') == '1',
                  activeColor: AppColors.emerald,
                  title: const Text(
                    'Daily Automatic Local Backup',
                    style: TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: 15,
                      color: AppColors.primary,
                    ),
                  ),
                  subtitle: Text(
                    'Saves an automatic daily copy to phone local folder.\nFolder: $_autoBackupFolderPath',
                    style: const TextStyle(
                        fontSize: 11.5, color: AppColors.textPrimary),
                  ),
                  onChanged: (v) => provider.saveBackupPreference(
                      'auto_backup_enabled', v ? '1' : '0'),
                ),
                if ((provider.settings['auto_backup_last_at'] ?? '')
                    .isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text(
                      'Last Auto-Backup: ${AppFormatters.dateTime(DateTime.tryParse(provider.settings['auto_backup_last_at'] ?? '') ?? DateTime.now())}',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: AppColors.emerald,
                      ),
                    ),
                  ),
                OutlinedButton.icon(
                  onPressed: _autoBusy
                      ? null
                      : () => _runAutoBackupNow(provider),
                  icon: _autoBusy
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.autorenew_rounded, size: 18),
                  label: Text(_autoBusy
                      ? 'Saving Auto Backup...'
                      : 'Run Daily Auto-Backup Now'),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          // 3. Offline Local Backup Card
          ClickableCard(
            color: AppColors.emeraldSoft,
            borderColor: AppColors.emerald.withOpacity(0.3),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Row(
                  children: [
                    Icon(Icons.save_alt_rounded, color: AppColors.emerald),
                    SizedBox(width: 8),
                    Text(
                      'Offline Local Backup',
                      style: TextStyle(
                        fontWeight: FontWeight.w800,
                        fontSize: 16,
                        color: AppColors.emerald,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  'Saves a complete JSON copy of Items, Categories, Brands, Stock In/Out, Sales, and Staff Permissions directly on your device.\nFolder: $_backupFolderPath',
                  style: const TextStyle(
                    fontSize: 12,
                    color: AppColors.textPrimary,
                    height: 1.4,
                  ),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(
                            backgroundColor: AppColors.emerald),
                        onPressed: _createBackup,
                        icon: const Icon(Icons.backup_rounded, size: 18),
                        label: const Text('Backup Now'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _importBackupFile(provider),
                        icon: const Icon(Icons.folder_open_rounded, size: 18),
                        label: const Text('Import JSON'),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),
          SectionHeader(
            title: 'Saved Local Backups (${_backups.length})',
            actionLabel: 'Refresh',
            onAction: _loadBackups,
          ),
          const SizedBox(height: 10),
          if (_loading)
            const Center(
                child: Padding(
                    padding: EdgeInsets.all(20),
                    child: CircularProgressIndicator()))
          else if (_backups.isEmpty)
            const ClickableCard(
              child: Text(
                'No local backup files yet. Tap "Backup Now" above to create your first snapshot.',
                style: TextStyle(color: AppColors.textSecondary, fontSize: 13),
              ),
            )
          else
            ..._backups.map((b) => Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: ClickableCard(
                    onTap: () => _showBackupOptions(context, provider, b),
                    child: Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: AppColors.primarySoft,
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: const Icon(Icons.description_outlined,
                              color: AppColors.primary),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                b.fileName,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    fontSize: 13.5),
                              ),
                              Text(
                                '${AppFormatters.dateTime(b.createdAt)} • ${b.formattedSize}',
                                style: const TextStyle(
                                    fontSize: 11.5,
                                    color: AppColors.textSecondary),
                              ),
                              if (b.recordCounts.isNotEmpty)
                                Text(
                                  'Products: ${b.recordCounts['products'] ?? 0} • Sales: ${b.recordCounts['sales'] ?? 0} • Clients: ${b.recordCounts['clients'] ?? 0}',
                                  style: const TextStyle(
                                      fontSize: 11, color: AppColors.textMuted),
                                ),
                            ],
                          ),
                        ),
                        const Icon(Icons.more_vert_rounded,
                            color: AppColors.textMuted),
                      ],
                    ),
                  ),
                )),
          const SizedBox(height: 20),
          const SectionHeader(title: 'Godown & Business Profile'),
          const SizedBox(height: 10),
          ClickableCard(
            onTap: () => _editBusinessSettings(context, provider),
            child: Row(
              children: [
                const Icon(Icons.warehouse_rounded, color: AppColors.primary),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(provider.businessName,
                          style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text(
                        'Godowns: ${provider.godownLocations.join(', ')}',
                        style: const TextStyle(
                            fontSize: 12, color: AppColors.textSecondary),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.edit_outlined, color: AppColors.primary),
              ],
            ),
          ),
          if (provider.isAdmin) ...[
            const SizedBox(height: 18),
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                foregroundColor: AppColors.red,
                side: const BorderSide(color: AppColors.red),
              ),
              onPressed: () async {
                final ok = await showConfirmDialog(
                  context,
                  title: 'Clear Demo / Business Data',
                  message:
                      'This clears all Products, Stock History, Sales, Purchases, Clients, and Vendors (keeping your Admin & Staff logins) so you can start completely fresh. Take a backup first if needed!',
                  confirmLabel: 'Clear Data',
                  isDestructive: true,
                );
                if (ok && context.mounted) {
                  await provider.clearBusinessData();
                  if (context.mounted) {
                    showAppSnack(context, 'Business records cleared.');
                  }
                }
              },
              icon: const Icon(Icons.cleaning_services_rounded, size: 18),
              label: const Text('Start Fresh (Clear Sample Business Data)'),
            ),
          ],
        ],
      ),
    );
  }

  void _showBackupOptions(
      BuildContext context, AppProvider provider, LocalBackupInfo info) {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(info.fileName,
                style:
                    const TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
            Text(
                '${AppFormatters.dateTime(info.createdAt)} • ${info.formattedSize}',
                style: const TextStyle(
                    fontSize: 12.5, color: AppColors.textSecondary)),
            const SizedBox(height: 12),
            ListTile(
              leading:
                  const Icon(Icons.restore_rounded, color: AppColors.emerald),
              title: const Text('Restore From This Backup'),
              onTap: () async {
                Navigator.pop(ctx);
                final ok = await showConfirmDialog(
                  context,
                  title: 'Confirm Restore',
                  message:
                      'Replace current data with snapshot ${info.fileName}?',
                  confirmLabel: 'Restore',
                );
                if (!ok) return;
                await BackupService.instance.restoreFromFilePath(info.filePath);
                await provider.refreshAll();
                if (context.mounted) {
                  showAppSnack(context, 'Restored successfully!');
                }
              },
            ),
            ListTile(
              leading: const Icon(Icons.share_rounded, color: AppColors.blue),
              title: const Text('Share / Save Copy'),
              subtitle: const Text('Send to WhatsApp, Drive, or Files'),
              onTap: () async {
                Navigator.pop(ctx);
                await BackupService.instance.shareFile(
                  info.filePath,
                  subject: 'PlyStock Pro Backup',
                );
              },
            ),
            ListTile(
              leading:
                  const Icon(Icons.delete_outline_rounded, color: AppColors.red),
              title: const Text('Delete Backup File'),
              onTap: () async {
                Navigator.pop(ctx);
                await BackupService.instance.deleteBackup(info.filePath);
                await _loadBackups();
                if (context.mounted) {
                  showAppSnack(context, 'Backup file deleted.');
                }
              },
            ),
          ],
        ),
      ),
    );
  }

  void _editBusinessSettings(BuildContext context, AppProvider provider) {
    final nameCtrl = TextEditingController(text: provider.businessName);
    final phoneCtrl = TextEditingController(text: provider.businessPhone);
    final addrCtrl = TextEditingController(text: provider.businessAddress);
    final godownsCtrl =
        TextEditingController(text: provider.godownLocations.join(', '));

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        title: const Text('Godown & Business Profile'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: nameCtrl,
                decoration: const InputDecoration(labelText: 'Business Name'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: phoneCtrl,
                decoration: const InputDecoration(labelText: 'Phone'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: addrCtrl,
                decoration: const InputDecoration(labelText: 'Address'),
              ),
              const SizedBox(height: 10),
              TextField(
                controller: godownsCtrl,
                decoration: const InputDecoration(
                  labelText: 'Godowns (comma-separated)',
                  hintText: 'Main Godown, Shed B, Yard Annex',
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              final godowns = godownsCtrl.text
                  .split(',')
                  .map((e) => e.trim())
                  .where((e) => e.isNotEmpty)
                  .toList();
              await provider.updateSettings(
                name: nameCtrl.text.trim(),
                phone: phoneCtrl.text.trim(),
                address: addrCtrl.text.trim(),
                godowns:
                    godowns.isEmpty ? PlywoodConstants.godowns : godowns,
              );
              if (ctx.mounted) {
                Navigator.pop(ctx);
                showAppSnack(context, 'Settings saved!');
              }
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }
}
