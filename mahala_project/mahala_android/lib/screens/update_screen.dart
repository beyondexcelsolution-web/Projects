import 'package:flutter/material.dart';

import '../services/update_service.dart';
import '../theme/app_theme.dart';

/// Clean, clutter-free App Update Page:
/// - Lists pushed changes
/// - Download & Overwrite-Install button (100% preserves existing SQLite data & backups)
class UpdateScreen extends StatefulWidget {
  const UpdateScreen({super.key});

  @override
  State<UpdateScreen> createState() => UpdateScreenState();
}

class UpdateScreenState extends State<UpdateScreen> {
  String _currentVersionName = '3.0.0';
  int _currentVersionCode = 4;
  String _manifestUrl = kDefaultUpdateUrl;
  UpdateManifest? _manifest;
  String? _error;

  bool _checking = true;
  bool _downloading = false;
  double _progress = 0;
  String _downloadStatus = '';

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    final ver = await UpdateService.getInstalledVersion();
    final url = await UpdateService.getManifestUrl();
    if (!mounted) return;
    setState(() {
      _currentVersionName = ver.versionName;
      _currentVersionCode = ver.versionCode;
      _manifestUrl = url;
    });
    await _checkNow();
  }

  Future<void> _checkNow() async {
    setState(() {
      _checking = true;
      _error = null;
    });
    try {
      final m = await UpdateService.fetchManifest(overrideUrl: _manifestUrl);
      if (!mounted) return;
      setState(() {
        _manifest = m;
        _checking = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _checking = false;
      });
    }
  }

  Future<void> _downloadAndInstall() async {
    final m = _manifest;
    if (m == null || m.apkUrl.isEmpty) return;

    setState(() {
      _downloading = true;
      _progress = 0;
      _downloadStatus = 'Downloading v${m.versionName}...';
      _error = null;
    });

    try {
      final filePath = await UpdateService.downloadApk(
        m.apkUrl,
        onProgress: (prog, rec, tot) {
          if (!mounted) return;
          final mbRec = (rec / (1024 * 1024)).toStringAsFixed(1);
          final mbTot = tot > 0 ? (tot / (1024 * 1024)).toStringAsFixed(1) : '?';
          setState(() {
            _progress = prog;
            _downloadStatus = 'Downloading: $mbRec MB / $mbTot MB';
          });
        },
      );

      if (!mounted) return;
      setState(() => _downloadStatus = 'Installing update...');
      final res = await UpdateService.installApk(filePath);
      if (!mounted) return;

      if (res == 'NEED_PERMISSION') {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Settings mein "Allow from this source" ON karke wapas Update button dabayein.'),
            backgroundColor: AppColors.amber,
            duration: Duration(seconds: 5),
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => _downloading = false);
    }
  }

  Future<void> _editRepoUrl() async {
    final ctrl = TextEditingController(text: _manifestUrl);
    final updated = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Update Source URL', style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
        content: TextField(
          controller: ctrl,
          maxLines: 3,
          decoration: const InputDecoration(labelText: 'update.json Raw URL'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, ctrl.text.trim()),
            child: const Text('Save & Check'),
          ),
        ],
      ),
    );
    if (updated != null && updated.isNotEmpty) {
      await UpdateService.setManifestUrl(updated);
      setState(() => _manifestUrl = updated);
      await _checkNow();
    }
  }

  @override
  Widget build(BuildContext context) {
    final m = _manifest;
    final hasUpdate = m != null && m.versionCode > _currentVersionCode;

    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: _checkNow,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 30),
        children: [
          // ===== COMPACT VERSION HEADER =====
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700]),
              borderRadius: BorderRadius.circular(15),
            ),
            child: Row(
              children: [
                Container(
                  width: 44,
                  height: 44,
                  decoration: BoxDecoration(color: Colors.white.withOpacity(0.15), borderRadius: BorderRadius.circular(11)),
                  child: const Icon(Icons.system_update_rounded, color: AppColors.goldLight, size: 24),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('App Updates', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                      Text(
                        'Installed Version: v$_currentVersionName',
                        style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 12.5, fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
                IconButton(
                  tooltip: 'Configure Repo URL',
                  onPressed: _editRepoUrl,
                  icon: const Icon(Icons.settings_rounded, color: Colors.white70),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          if (_checking)
            Container(
              padding: const EdgeInsets.all(28),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
              child: const Column(
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 12),
                  Text('Checking for latest changes...', style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy900)),
                ],
              ),
            )
          else if (_error != null)
            Container(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
              child: Column(
                children: [
                  const Icon(Icons.cloud_off_rounded, size: 38, color: AppColors.amber),
                  const SizedBox(height: 8),
                  Text(_error!, textAlign: TextAlign.center, style: const TextStyle(color: AppColors.tx2, fontSize: 13)),
                  const SizedBox(height: 14),
                  ElevatedButton.icon(
                    onPressed: _checkNow,
                    icon: const Icon(Icons.refresh_rounded, size: 18),
                    label: const Text('Retry'),
                  ),
                ],
              ),
            )
          else if (m != null)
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
                      padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 12),
                      color: AppColors.navy50,
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(
                            'Latest: v${m.versionName}${m.releasedAt.isNotEmpty ? ' • ${m.releasedAt}' : ''}',
                            style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                            decoration: BoxDecoration(
                              color: hasUpdate ? AppColors.emeraldSoft : AppColors.navy100,
                              borderRadius: BorderRadius.circular(999),
                            ),
                            child: Text(
                              hasUpdate ? 'NEW UPDATE' : 'UP TO DATE',
                              style: TextStyle(
                                fontSize: 10.5,
                                fontWeight: FontWeight.w800,
                                color: hasUpdate ? AppColors.emeraldDark : AppColors.navy800,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.all(15),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'Changes in this update:',
                            style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 13.5),
                          ),
                          const SizedBox(height: 8),
                          if (m.changes.isEmpty)
                            const Text('• Latest improvements & bug fixes', style: TextStyle(fontSize: 13, color: AppColors.tx2))
                          else
                            ...m.changes.map((c) => Padding(
                                  padding: const EdgeInsets.only(bottom: 6),
                                  child: Row(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      const Text('•  ', style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy700)),
                                      Expanded(child: Text(c, style: const TextStyle(fontSize: 13.5, color: AppColors.tx))),
                                    ],
                                  ),
                                )),
                          const SizedBox(height: 14),
                          if (_downloading) ...[
                            LinearProgressIndicator(
                              value: _progress > 0 ? _progress : null,
                              minHeight: 8,
                              borderRadius: BorderRadius.circular(99),
                              backgroundColor: AppColors.navy100,
                              valueColor: const AlwaysStoppedAnimation(AppColors.emerald),
                            ),
                            const SizedBox(height: 8),
                            Text(_downloadStatus, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.navy800)),
                          ] else ...[
                            SizedBox(
                              width: double.infinity,
                              child: ElevatedButton.icon(
                                onPressed: m.apkUrl.isEmpty ? null : _downloadAndInstall,
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: hasUpdate ? AppColors.emerald : AppColors.navy800,
                                  padding: const EdgeInsets.symmetric(vertical: 13),
                                ),
                                icon: const Icon(Icons.download_rounded),
                                label: Text(hasUpdate ? 'Download & Install Update' : 'Re-download v${m.versionName}'),
                              ),
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'Note: Sirf app update hoga — aapka saara purana SQLite data aur backup safe rahega.',
                              textAlign: TextAlign.center,
                              style: TextStyle(fontSize: 11.5, color: AppColors.mut),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
