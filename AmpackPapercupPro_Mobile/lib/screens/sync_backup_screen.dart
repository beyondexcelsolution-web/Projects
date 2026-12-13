import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import '../services/app_updater_service.dart';
import '../services/db_helper.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/donut_chart.dart';

class SyncBackupScreen extends StatefulWidget {
  final VoidCallback onDataChanged;
  final void Function(MobileUpdateInfo info)? onUpdateInfoChecked;
  const SyncBackupScreen({
    super.key,
    required this.onDataChanged,
    this.onUpdateInfoChecked,
  });

  @override
  State<SyncBackupScreen> createState() => SyncBackupScreenState();
}

class SyncBackupScreenState extends State<SyncBackupScreen> {
  bool autoSync = true;
  bool configured = true;
  String lastSyncAt = '';
  bool syncing = false;
  String statusMessage = '';

  MobileUpdateInfo? updateInfo;
  bool checkingUpdate = false;
  bool downloadingUpdate = false;
  double downloadProgress = 0.0;
  String updateProgressMsg = '';

  int paperCount = 0;
  int cupCount = 0;
  int pbCount = 0;
  int ctnCount = 0;
  int savedCount = 0;

  @override
  void initState() {
    super.initState();
    reload();
    checkUpdates(silent: true);
  }

  Future<void> reload() async {
    final cfg = await FirebaseSyncService.loadSettings();
    final papers = await DbHelper.instance.getPapers();
    final cups = await DbHelper.instance.getCups();
    final pbs = await DbHelper.instance.getPolybags();
    final ctns = await DbHelper.instance.getCartons();
    final saved = await DbHelper.instance.getSavedCostings();
    if (!mounted) return;
    setState(() {
      configured = cfg.isConfigured;
      autoSync = cfg.autoSync;
      lastSyncAt = cfg.lastSyncAt;
      paperCount = papers.length;
      cupCount = cups.length;
      pbCount = pbs.length;
      ctnCount = ctns.length;
      savedCount = saved.length;
    });
  }

  Future<void> checkUpdates({bool silent = false}) async {
    if (checkingUpdate) return;
    setState(() => checkingUpdate = true);
    final info = await AppUpdaterService.checkForUpdate();
    if (!mounted) return;
    setState(() {
      checkingUpdate = false;
      updateInfo = info;
    });
    widget.onUpdateInfoChecked?.call(info);
    if (!silent) {
      final msg = info.updateAvailable
          ? 'New Mobile Update v${info.latestVersion} available!'
          : (info.success ? 'App is up to date (v${info.currentVersion}).' : info.errorMessage);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
    }
  }

  Future<void> _startApkUpdate() async {
    final info = updateInfo;
    if (info == null || !info.updateAvailable || info.apkDownloadUrl.isEmpty) {
      await checkUpdates(silent: false);
      return;
    }
    setState(() {
      downloadingUpdate = true;
      downloadProgress = 0.02;
      updateProgressMsg = 'Starting safe update...';
    });
    final (ok, msg) = await AppUpdaterService.downloadAndInstallUpdate(
      info,
      (prog, status) {
        if (!mounted) return;
        setState(() {
          downloadProgress = prog;
          updateProgressMsg = status;
        });
      },
    );
    if (!mounted) return;
    setState(() {
      downloadingUpdate = false;
      updateProgressMsg = msg;
    });
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(msg)));
  }

  Future<void> _syncNow() async {
    setState(() {
      syncing = true;
      statusMessage = 'Syncing with Cloud & SQLite...';
    });
    final res = await FirebaseSyncService.syncNow();
    await reload();
    widget.onDataChanged();
    if (!mounted) return;
    setState(() {
      syncing = false;
      statusMessage = res.message;
    });
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(res.message)));
  }

  Future<void> _exportDbFile() async {
    final dir = await getTemporaryDirectory();
    final outPath = p.join(dir.path, 'Ampack_Papercup_Mobile_Backup.db');
    await DbHelper.instance.exportDbCopy(outPath);
    await Share.shareXFiles([XFile(outPath)], subject: 'Ampack Papercup Pro — SQLite Database Backup');
  }

  Future<void> _importDbFile() async {
    final result = await FilePicker.platform.pickFiles(type: FileType.any);
    if (result == null || result.files.single.path == null) return;
    final path = result.files.single.path!;
    final ok = await DbHelper.instance.importDbFile(path);
    if (!mounted) return;
    if (ok) {
      await reload();
      if (!mounted) return;
      widget.onDataChanged();
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('SQLite Database restored! All laptop data loaded.')));
    } else {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Invalid SQLite (.db) file selected.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasUpd = updateInfo?.updateAvailable ?? false;
    final latestVer = updateInfo?.latestVersion ?? kMobileAppVersion;
    final history = updateInfo?.releaseHistory ?? const [];

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        // 1. APP UPDATES CARD (Mirrors Desktop In-App Updates!)
        sectionCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.system_update, color: AppColors.primaryBlue, size: 22),
                      SizedBox(width: 8),
                      Text('App Updates', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
                    ],
                  ),
                  Wrap(
                    spacing: 6,
                    children: [
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(color: const Color(0xFFDBEAFE), borderRadius: BorderRadius.circular(10)),
                        child: const Text('Current: v$kMobileAppVersion', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.navy)),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: hasUpd ? const Color(0xFF059669) : const Color(0xFFF1F5F9),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          hasUpd ? 'New: v$latestVer' : 'Up to Date',
                          style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: hasUpd ? Colors.white : AppColors.textMuted),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                hasUpd
                    ? 'Version v$latestVer is ready (${updateInfo!.apkSizeMb} MB). Tap Update to auto-backup your SQLite DB & install new features.'
                    : 'Your Mobile App automatically checks for new features pushed with Laptop updates.',
                style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
              ),
              if (downloadingUpdate || updateProgressMsg.isNotEmpty) ...[
                const SizedBox(height: 10),
                if (downloadingUpdate) LinearProgressIndicator(value: downloadProgress, minHeight: 7, borderRadius: BorderRadius.circular(6)),
                const SizedBox(height: 6),
                Text(updateProgressMsg, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.navy)),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: (checkingUpdate || downloadingUpdate) ? null : () => checkUpdates(silent: false),
                      icon: checkingUpdate
                          ? const SizedBox(width: 14, height: 14, child: CircularProgressIndicator(strokeWidth: 2))
                          : const Icon(Icons.refresh, size: 17),
                      label: Text(checkingUpdate ? 'Checking...' : 'Check Updates', style: const TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                  if (hasUpd) ...[
                    const SizedBox(width: 8),
                    Expanded(
                      child: ElevatedButton.icon(
                        style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                        onPressed: downloadingUpdate ? null : _startApkUpdate,
                        icon: const Icon(Icons.download_for_offline, size: 18),
                        label: Text('Update v$latestVer', style: const TextStyle(fontWeight: FontWeight.w900)),
                      ),
                    ),
                  ],
                ],
              ),
              if (history.isNotEmpty) ...[
                const SizedBox(height: 12),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: AppColors.bg, borderRadius: BorderRadius.circular(10), border: Border.all(color: AppColors.border)),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text("WHAT'S NEW / UPDATE CHANGES", style: TextStyle(fontSize: 10, fontWeight: FontWeight.w900, color: AppColors.textMuted)),
                      const SizedBox(height: 6),
                      for (final rel in history.take(2)) ...[
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text('v${rel.version}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.navy)),
                            Text(rel.publishedAt, style: const TextStyle(fontSize: 10, color: AppColors.textMuted)),
                          ],
                        ),
                        const SizedBox(height: 2),
                        for (final c in rel.changes.take(4))
                          Padding(
                            padding: const EdgeInsets.only(bottom: 2),
                            child: Text('• $c', style: const TextStyle(fontSize: 11, color: AppColors.textDark)),
                          ),
                        const SizedBox(height: 6),
                      ],
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 12),

        // 2. CLOUD LIVE SYNC CARD (Credentials completely hidden from User)
        sectionCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Cloud Live Sync (Laptop ↔ Mobile)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
                        Text('Automatic encrypted sync between Mobile & Desktop', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                      ],
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: configured ? const Color(0xFFD1FAE5) : const Color(0xFFF1F5F9),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      configured ? 'Connected' : 'Offline',
                      style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: configured ? const Color(0xFF065F46) : AppColors.textMuted),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Auto-Sync on Startup & Edits', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
                subtitle: Text(
                  lastSyncAt.isNotEmpty ? 'Last synced: $lastSyncAt' : 'Ready to sync automatically',
                  style: const TextStyle(fontSize: 11, color: AppColors.textMuted),
                ),
                value: autoSync,
                onChanged: (v) async {
                  setState(() => autoSync = v);
                  await FirebaseSyncService.saveSettings(autoSync: v);
                },
              ),
              if (statusMessage.isNotEmpty)
                Container(
                  width: double.infinity,
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(color: const Color(0xFFEFF6FF), borderRadius: BorderRadius.circular(10), border: Border.all(color: const Color(0xFF93C5FD))),
                  child: Text(statusMessage, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.navy)),
                ),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryBlue, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                  onPressed: syncing ? null : _syncNow,
                  icon: syncing
                      ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                      : const Icon(Icons.sync, size: 18),
                  label: Text(syncing ? 'Syncing...' : 'Sync Now', style: const TextStyle(fontWeight: FontWeight.w800)),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),

        // 3. DIRECT SQLITE DATABASE (.db) BACKUP & IMPORT FROM LAPTOP
        sectionCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('SQLite Database (.db) Backup & Restore', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
              const Text('Offline SQLite DB on device • Export or import Laptop papercup.db anytime', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
              const SizedBox(height: 10),
              Wrap(
                spacing: 10,
                runSpacing: 6,
                children: [
                  _statChip('Papers', paperCount),
                  _statChip('Cups', cupCount),
                  _statChip('Polybags', pbCount),
                  _statChip('Cartons', ctnCount),
                  _statChip('Saved', savedCount),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                      onPressed: _exportDbFile,
                      icon: const Icon(Icons.download, size: 17),
                      label: const Text('Export .db', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton.icon(
                      style: OutlinedButton.styleFrom(padding: const EdgeInsets.symmetric(vertical: 12)),
                      onPressed: _importDbFile,
                      icon: const Icon(Icons.upload_file, size: 17),
                      label: const Text('Import Laptop .db', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _statChip(String label, int count) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: AppColors.bg, borderRadius: BorderRadius.circular(10), border: Border.all(color: AppColors.border)),
      child: Text('$label: $count', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.textDark)),
    );
  }
}
