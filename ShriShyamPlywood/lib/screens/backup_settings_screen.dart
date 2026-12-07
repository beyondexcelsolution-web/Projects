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
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _loadBackups();
  }

  Future<void> _loadBackups() async {
    setState(() => _loading = true);
    final dirPath = await BackupService.instance.getBackupDirectoryPath();
    final list = await BackupService.instance.listLocalBackups();
    if (mounted) {
      setState(() {
        _backupFolderPath = dirPath;
        _backups = list;
        _loading = false;
      });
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
