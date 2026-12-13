import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import '../services/db_helper.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/donut_chart.dart';

class SyncBackupScreen extends StatefulWidget {
  final VoidCallback onDataChanged;
  const SyncBackupScreen({super.key, required this.onDataChanged});

  @override
  State<SyncBackupScreen> createState() => SyncBackupScreenState();
}

class SyncBackupScreenState extends State<SyncBackupScreen> {
  final urlCtrl = TextEditingController(text: FirebaseSyncService.defaultFirebaseUrl);
  final codeCtrl = TextEditingController(text: FirebaseSyncService.defaultSyncCode);
  final secretCtrl = TextEditingController();
  bool autoSync = true;
  String lastSyncAt = '';
  bool syncing = false;
  String statusMessage = '';

  int paperCount = 0;
  int cupCount = 0;
  int pbCount = 0;
  int ctnCount = 0;
  int savedCount = 0;

  @override
  void initState() {
    super.initState();
    reload();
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
      urlCtrl.text = cfg.firebaseUrl;
      codeCtrl.text = cfg.syncCode;
      secretCtrl.text = cfg.authSecret;
      autoSync = cfg.autoSync;
      lastSyncAt = cfg.lastSyncAt;
      paperCount = papers.length;
      cupCount = cups.length;
      pbCount = pbs.length;
      ctnCount = ctns.length;
      savedCount = saved.length;
    });
  }

  Future<void> _saveAndTest() async {
    await FirebaseSyncService.saveSettings(
      firebaseUrl: urlCtrl.text,
      syncCode: codeCtrl.text,
      authSecret: secretCtrl.text,
      autoSync: autoSync,
    );
    final res = await FirebaseSyncService.testConnection(
      firebaseUrl: urlCtrl.text,
      syncCode: codeCtrl.text,
      authSecret: secretCtrl.text,
    );
    if (!mounted) return;
    setState(() => statusMessage = res.message);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(res.message)));
  }

  Future<void> _syncNow() async {
    await FirebaseSyncService.saveSettings(
      firebaseUrl: urlCtrl.text,
      syncCode: codeCtrl.text,
      authSecret: secretCtrl.text,
      autoSync: autoSync,
    );
    setState(() {
      syncing = true;
      statusMessage = 'Syncing with Firebase & SQLite...';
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
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        // 1. FIREBASE CLOUD SYNC (Laptop <-> Mobile Live Sync)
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
                        Text('Firebase Cloud Live Sync (Laptop ↔ Mobile)', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
                        Text('Same Firebase URL & Sync Code connects Mobile & Laptop SQLite', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                      ],
                    ),
                  ),
                  if (lastSyncAt.isNotEmpty)
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                      decoration: BoxDecoration(color: const Color(0xFFD1FAE5), borderRadius: BorderRadius.circular(10)),
                      child: Text('Last: $lastSyncAt', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFF065F46))),
                    ),
                ],
              ),
              const SizedBox(height: 12),
              TextField(
                controller: urlCtrl,
                decoration: const InputDecoration(
                  labelText: 'Firebase Realtime Database URL',
                  hintText: 'https://your-project-default-rtdb.firebaseio.com',
                  border: OutlineInputBorder(),
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: codeCtrl,
                      decoration: const InputDecoration(labelText: 'Client Sync Code', border: OutlineInputBorder()),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: TextField(
                      controller: secretCtrl,
                      decoration: const InputDecoration(labelText: 'Auth Secret (Optional)', border: OutlineInputBorder()),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 6),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Auto-Sync on Changes', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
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
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: syncing ? null : _saveAndTest,
                      icon: const Icon(Icons.wifi_tethering, size: 16),
                      label: const Text('Save & Test', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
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
            ],
          ),
        ),
        const SizedBox(height: 12),
        // 2. DIRECT SQLITE DATABASE (.db) BACKUP & IMPORT FROM LAPTOP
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
