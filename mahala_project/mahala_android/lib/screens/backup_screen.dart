import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:share_plus/share_plus.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';

class BackupScreen extends StatefulWidget {
  final VoidCallback? onDatabaseRestored;

  const BackupScreen({super.key, this.onDatabaseRestored});

  @override
  State<BackupScreen> createState() => _BackupScreenState();
}

class _BackupScreenState extends State<BackupScreen> {
  List<BackupInfo> _backups = [];
  Map<String, int> _counts = {};
  bool _loading = true;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final db = DatabaseHelper.instance;
    final backups = await db.listBackups();
    final counts = await db.getSummaryCounts();
    if (!mounted) return;
    setState(() {
      _backups = backups;
      _counts = counts;
      _loading = false;
    });
  }

  String _fmtSize(int bytes) {
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(2)} MB';
  }

  Future<void> _createBackup() async {
    setState(() => _busy = true);
    try {
      final info = await DatabaseHelper.instance.createBackup();
      await _load();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Backup ban gaya: ${info.name}'),
          backgroundColor: AppColors.emerald,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Backup error: $e'), backgroundColor: AppColors.rose),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _restoreFromFilePicker() async {
    try {
      final res = await FilePicker.platform.pickFiles(type: FileType.any);
      if (res == null || res.files.isEmpty || res.files.single.path == null) return;
      final path = res.files.single.path!;
      final name = res.files.single.name;
      await _confirmAndRestore(path, name);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('File pick error: $e'), backgroundColor: AppColors.rose),
      );
    }
  }

  Future<void> _confirmAndRestore(String path, String name) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Backup Restore Karein?', style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
        content: Text(
          'File "$name" se poora database restore ho jayega.\n\n'
          'Safety ke liye aapke current data ka ek auto-backup pehle save ho jayega.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.navy800),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Restore Karein'),
          ),
        ],
      ),
    );
    if (ok != true) return;

    setState(() => _busy = true);
    try {
      await DatabaseHelper.instance.restoreBackup(path);
      await _load();
      widget.onDatabaseRestored?.call();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Restore complete: $name ✔'),
          backgroundColor: AppColors.emerald,
        ),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Restore failed: $e'), backgroundColor: AppColors.rose),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _shareBackup(BackupInfo b) async {
    await Share.shareXFiles(
      [XFile(b.path)],
      subject: 'Mahala Enterprises SQLite Backup — ${b.name}',
    );
  }

  Future<void> _deleteBackup(BackupInfo b) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Backup Delete Karein?'),
        content: Text('${b.name} permanently delete ho jayegi.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.rose),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    await DatabaseHelper.instance.deleteBackup(b.path);
    await _load();
  }

  Future<void> _loadSampleData() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Sample Dummy Data Load Karein?'),
        content: const Text(
          'Isse demo testing ke liye sample Farmers, Workers, Equipment, Collections, Attendance, Operations, Sales, Stock aur CapEx entries add ho jayengi.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Load Data'),
          ),
        ],
      ),
    );
    if (ok != true) return;

    setState(() => _busy = true);
    try {
      await DatabaseHelper.instance.loadDummyData();
      await _load();
      widget.onDatabaseRestored?.call();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Sample dummy data add ho gaya ✔'),
          backgroundColor: AppColors.emerald,
        ),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final totalRecords = _counts.values.fold<int>(0, (a, b) => a + b);

    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 30),
        children: [
          // ===== HERO =====
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
              ),
              borderRadius: BorderRadius.circular(15),
              boxShadow: [
                BoxShadow(
                  color: AppColors.navy900.withOpacity(0.22),
                  blurRadius: 14,
                  offset: const Offset(0, 5),
                ),
              ],
            ),
            child: Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.15),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Icon(Icons.backup_rounded, color: AppColors.goldLight, size: 24),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'Local Backup & Restore',
                        style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800),
                      ),
                      const SizedBox(height: 2),
                      Text(
                        'SQLite Database • $totalRecords Records • ${_backups.length} Saved Backups',
                        style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // ===== ACTION BUTTONS CARD =====
          Container(
            padding: const EdgeInsets.all(15),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Text(
                  'Database Actions',
                  style: TextStyle(fontSize: 14.5, fontWeight: FontWeight.w800, color: AppColors.navy900),
                ),
                const SizedBox(height: 12),
                ElevatedButton.icon(
                  onPressed: _busy ? null : _createBackup,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: AppColors.navy800,
                    padding: const EdgeInsets.symmetric(vertical: 13),
                  ),
                  icon: const Icon(Icons.save_alt_rounded),
                  label: const Text('Create Local Backup Now (.db)'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _restoreFromFilePicker,
                  style: OutlinedButton.styleFrom(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                  ),
                  icon: const Icon(Icons.folder_open_rounded, color: AppColors.navy800),
                  label: const Text('Restore from Phone Storage (.db file)'),
                ),
                const SizedBox(height: 10),
                OutlinedButton.icon(
                  onPressed: _busy ? null : _loadSampleData,
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.emerald,
                    side: const BorderSide(color: Color(0xFFA7F3D0), width: 1.3),
                    padding: const EdgeInsets.symmetric(vertical: 11),
                  ),
                  icon: const Icon(Icons.dataset_rounded),
                  label: const Text('Load Sample Dummy Data (Testing)'),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // ===== DATABASE SUMMARY =====
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Current SQLite Database Summary',
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: AppColors.navy900),
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _countChip('📅 Daily Sheets', _counts['daily_sheets'] ?? 0),
                    _countChip('🪪 Primary People', _counts['people'] ?? 0),
                    _countChip('👷 Worker Tasks', _counts['sheet_workers'] ?? 0),
                    _countChip('💸 Advances', _counts['worker_advances'] ?? 0),
                    _countChip('🚜 Equipment Logs', _counts['sheet_equipment'] ?? 0),
                    _countChip('🌾 Work Entries', _counts['sheet_works'] ?? 0),
                    _countChip('📦 Stock Moves', _counts['stock_movements'] ?? 0),
                    ...kMasters.values.where((e) => e.key != 'people').map((e) => _countChip('${e.emoji} ${e.title}', _counts[e.key] ?? 0)),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),

          // ===== SAVED BACKUPS LIST =====
          Container(
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                    decoration: const BoxDecoration(
                      gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800]),
                    ),
                    child: Text(
                      '💾 Saved Local Backups (${_backups.length})',
                      style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 14.5),
                    ),
                  ),
                  if (_loading)
                    const Padding(
                      padding: EdgeInsets.all(28),
                      child: Center(child: CircularProgressIndicator()),
                    )
                  else if (_backups.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 30, horizontal: 16),
                      child: Text(
                        'Abhi koi local backup saved nahi hai.\nUpar "Create Local Backup Now" button dabayein.',
                        textAlign: TextAlign.center,
                        style: TextStyle(color: AppColors.mut, fontSize: 13.5),
                      ),
                    )
                  else
                    ...List.generate(_backups.length, (i) {
                      final b = _backups[i];
                      final dtStr = DateFormat('dd-MM-yyyy hh:mm a').format(b.modified);
                      return Container(
                        padding: const EdgeInsets.all(13),
                        decoration: BoxDecoration(
                          color: i.isOdd ? AppColors.navy50 : Colors.white,
                          border: const Border(top: BorderSide(color: AppColors.borderSoft)),
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                const Icon(Icons.storage_rounded, color: AppColors.navy700, size: 20),
                                const SizedBox(width: 9),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        b.name,
                                        style: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                          fontSize: 13.5,
                                          color: AppColors.navy900,
                                        ),
                                      ),
                                      Text(
                                        '$dtStr  •  ${_fmtSize(b.sizeBytes)}',
                                        style: const TextStyle(fontSize: 11.5, color: AppColors.mut),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            Row(
                              children: [
                                Expanded(
                                  child: ElevatedButton.icon(
                                    onPressed: _busy ? null : () => _confirmAndRestore(b.path, b.name),
                                    style: ElevatedButton.styleFrom(
                                      backgroundColor: AppColors.emerald,
                                      padding: const EdgeInsets.symmetric(vertical: 8),
                                    ),
                                    icon: const Icon(Icons.restore_rounded, size: 16),
                                    label: const Text('Restore', style: TextStyle(fontSize: 12.5)),
                                  ),
                                ),
                                const SizedBox(width: 8),
                                OutlinedButton.icon(
                                  onPressed: () => _shareBackup(b),
                                  style: OutlinedButton.styleFrom(
                                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                                  ),
                                  icon: const Icon(Icons.share_rounded, size: 16),
                                  label: const Text('Share', style: TextStyle(fontSize: 12.5)),
                                ),
                                const SizedBox(width: 6),
                                IconButton(
                                  tooltip: 'Delete',
                                  onPressed: () => _deleteBackup(b),
                                  icon: const Icon(Icons.delete_outline_rounded, color: AppColors.rose),
                                ),
                              ],
                            ),
                          ],
                        ),
                      );
                    }),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _countChip(String label, int count) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: AppColors.navy50,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppColors.border),
      ),
      child: Text(
        '$label: $count',
        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.navy900),
      ),
    );
  }
}
