import 'package:flutter/material.dart';

import '../services/app_update_service.dart';
import '../services/backup_service.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';

/// Colorful App Updates screen connected to GitHub Projects repo (AuraSalonPro):
/// 1. Fetches latest changes from repository version.json
/// 2. Automatically backs up all Salon database records BEFORE downloading APK
/// 3. Downloads signed APK & overwrites existing app in-place (preserving database!)
class AppUpdateScreen extends StatefulWidget {
  final SalonRepository repo;
  final RemoteUpdateInfo? initialInfo;

  const AppUpdateScreen({super.key, required this.repo, this.initialInfo});

  @override
  State<AppUpdateScreen> createState() => _AppUpdateScreenState();
}

class _AppUpdateScreenState extends State<AppUpdateScreen> {
  bool _isChecking = false;
  bool _isBackingUp = false;
  bool _isDownloading = false;
  bool _isInstalling = false;
  double _progress = 0.0;
  int _receivedBytes = 0;
  int _totalBytes = 0;
  String? _downloadedApkPath;
  String? _error;
  String? _backupNotice;
  RemoteUpdateInfo? _info;
  LocalAppVersion? _localVersion;
  PreUpdateBackupMeta? _latestBackupMeta;

  @override
  void initState() {
    super.initState();
    _info = widget.initialInfo;
    _loadInitial();
  }

  Future<void> _loadInitial() async {
    final local = await AppUpdateService.getInstalledVersion();
    final meta = await BackupService.instance.getLatestPreUpdateBackupMeta();
    if (mounted) {
      setState(() {
        _localVersion = local;
        _latestBackupMeta = meta;
      });
    }
    if (_info == null) {
      await _checkUpdates();
    }
  }

  Future<void> _checkUpdates() async {
    setState(() {
      _isChecking = true;
      _error = null;
    });
    try {
      final res = await AppUpdateService.checkForUpdate();
      if (!mounted) return;
      setState(() {
        _info = res;
        _localVersion = res.currentVersion;
        _isChecking = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isChecking = false;
        _error = 'Could not reach GitHub repository. Check internet connection & try again.';
      });
    }
  }

  Future<void> _backupDownloadAndUpdate() async {
    final info = _info;
    if (info == null || info.downloadUrl.isEmpty) return;

    setState(() {
      _isBackingUp = true;
      _error = null;
      _backupNotice = null;
      _progress = 0.0;
      _receivedBytes = 0;
      _totalBytes = info.filesizeBytes;
    });

    try {
      // STEP 1: Automatic Full Pre-Update Backup BEFORE downloading APK
      final currentVer = _localVersion?.versionName ?? info.currentVersion.versionName;
      final backupRes = await BackupService.instance.createPreUpdateBackupZip(
        databaseSnapshot: widget.repo.exportDatabaseSnapshot(),
        fromVersion: currentVer,
      );
      final meta = await BackupService.instance.getLatestPreUpdateBackupMeta();
      if (!mounted) return;
      setState(() {
        _isBackingUp = false;
        _isDownloading = true;
        _latestBackupMeta = meta;
        _backupNotice =
            'Auto-backup saved (${backupRes.billsCount} visits, ${backupRes.customersCount} customers, ${backupRes.inventoryCount} stock items). Downloading update...';
      });

      // STEP 2: Download Latest Signed APK from GitHub Projects/AuraSalonPro
      final apkPath = await AppUpdateService.downloadApk(
        info.downloadUrl,
        fallbackTotalBytes: info.filesizeBytes,
        onProgress: (received, total) {
          if (!mounted) return;
          setState(() {
            _receivedBytes = received;
            _totalBytes = total;
            _progress = total > 0 ? (received / total).clamp(0.0, 1.0) : 0.0;
          });
        },
      );

      if (!mounted) return;
      setState(() {
        _isDownloading = false;
        _downloadedApkPath = apkPath;
        _backupNotice =
            'Pre-update backup ready & APK downloaded. Installing over old app — your existing database will stay 100% intact!';
      });

      // STEP 3: Trigger In-Place Android PackageInstaller
      await _triggerInstall(apkPath);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isBackingUp = false;
        _isDownloading = false;
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _triggerInstall(String path) async {
    setState(() {
      _isInstalling = true;
      _error = null;
    });
    try {
      final status = await AppUpdateService.installApk(path);
      if (!mounted) return;
      setState(() => _isInstalling = false);

      if (status == 'NEEDS_PERMISSION') {
        await showDialog<void>(
          context: context,
          builder: (ctx) => AlertDialog(
            backgroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
            title: const Text('Allow App Updates', style: TextStyle(fontWeight: FontWeight.w900)),
            content: const Text(
              'Enable "Allow from this source" in Android settings, then return and tap "Install Downloaded Update".\n\nYour salon database & backups are completely safe.',
            ),
            actions: [
              ElevatedButton(onPressed: () => Navigator.pop(ctx), child: const Text('OK')),
            ],
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Installer opened — tap "Update" to overwrite app in-place without losing data!'),
            backgroundColor: AppColors.emerald,
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isInstalling = false;
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  String _formatMb(int bytes) {
    if (bytes <= 0) return '0.0 MB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }

  @override
  Widget build(BuildContext context) {
    final currentText = _localVersion != null ? 'v${_localVersion!.versionName}' : '...';
    final hasUpdate = _info?.hasUpdate == true;
    final changes = _info?.changes ?? const <String>[];
    final busy = _isChecking || _isBackingUp || _isDownloading || _isInstalling;

    return Scaffold(
      appBar: AppBar(
        title: const Text('App Updates & Backup'),
        actions: [
          IconButton(
            tooltip: 'Check Repository Now',
            onPressed: busy ? null : _checkUpdates,
            icon: const Icon(Icons.refresh_rounded, color: AppColors.primary),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Version Status Hero Banner
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              gradient: hasUpdate ? AppColors.mintGradient : AppColors.skyVioletGradient,
              borderRadius: BorderRadius.circular(24),
              boxShadow: [
                BoxShadow(
                  color: (hasUpdate ? AppColors.emerald : AppColors.primary).withOpacity(0.24),
                  blurRadius: 18,
                  offset: const Offset(0, 8),
                ),
              ],
            ),
            child: Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(13),
                  decoration: BoxDecoration(color: Colors.white.withOpacity(0.22), borderRadius: BorderRadius.circular(18)),
                  child: Icon(hasUpdate ? Icons.system_update_rounded : Icons.verified_rounded, color: Colors.white, size: 30),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _isChecking
                            ? 'Checking GitHub Repo...'
                            : (hasUpdate ? 'New Update Available: v${_info!.version}' : 'You Have Latest Version'),
                        style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w900),
                      ),
                      const SizedBox(height: 3),
                      Text(
                        hasUpdate
                            ? 'Current: $currentText  •  Size: ${_info!.filesizeMb.isNotEmpty ? _info!.filesizeMb : "APK"}'
                            : 'Installed: $currentText (Build ${_localVersion?.versionCode ?? 1})',
                        style: const TextStyle(color: Colors.white70, fontSize: 12, fontWeight: FontWeight.w600),
                      ),
                      if (_info != null && _info!.releaseDate.isNotEmpty)
                        Text('Released: ${_info!.releaseDate}', style: const TextStyle(color: Colors.white70, fontSize: 11)),
                    ],
                  ),
                ),
              ],
            ),
          ),

          const SizedBox(height: 14),

          if (_error != null)
            Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: AppColors.roseSoft, borderRadius: BorderRadius.circular(14)),
              child: Row(
                children: [
                  const Icon(Icons.error_outline_rounded, color: AppColors.rose),
                  const SizedBox(width: 8),
                  Expanded(child: Text(_error!, style: const TextStyle(color: AppColors.rose, fontSize: 12, fontWeight: FontWeight.w700))),
                ],
              ),
            ),

          if (_backupNotice != null)
            Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: AppColors.emeraldSoft, borderRadius: BorderRadius.circular(14)),
              child: Row(
                children: [
                  const Icon(Icons.backup_rounded, color: AppColors.emerald),
                  const SizedBox(width: 8),
                  Expanded(child: Text(_backupNotice!, style: const TextStyle(color: AppColors.textDark, fontSize: 12, fontWeight: FontWeight.w700))),
                ],
              ),
            ),

          // Latest Changes List from Repository
          if (changes.isNotEmpty)
            Card(
              margin: const EdgeInsets.only(bottom: 12),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const Icon(Icons.new_releases_rounded, color: AppColors.accentPink, size: 20),
                        const SizedBox(width: 8),
                        Text(
                          hasUpdate ? "What's New in v${_info!.version}" : "Release Notes (v${_info?.version ?? ''})",
                          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    ...changes.map(
                      (item) => Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.check_circle_rounded, color: AppColors.emerald, size: 17),
                            const SizedBox(width: 8),
                            Expanded(child: Text(item, style: const TextStyle(fontSize: 13, height: 1.35))),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),

          // Zero-Data-Loss Overwrite Guarantee Card
          Card(
            margin: const EdgeInsets.only(bottom: 14),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.shield_rounded, color: AppColors.primary, size: 20),
                      SizedBox(width: 8),
                      Text('Safe In-Place Update (Database Preserved)',
                          style: TextStyle(fontSize: 14, fontWeight: FontWeight.w900)),
                    ],
                  ),
                  const SizedBox(height: 10),
                  _stepRow('1', 'Before download starts, app automatically saves a full backup of all Bills, Customers, Inventory & Settings.'),
                  const SizedBox(height: 6),
                  _stepRow('2', 'Latest signed APK downloads directly from your GitHub Projects/AuraSalonPro folder.'),
                  const SizedBox(height: 6),
                  _stepRow('3', 'Android replaces only the old app (same signature) — your existing database stays connected & intact!'),
                  if (_latestBackupMeta != null) ...[
                    const Divider(height: 18),
                    Text(
                      'Last Auto-Backup: ${_latestBackupMeta!.billsCount} visits, ${_latestBackupMeta!.customersCount} customers (from v${_latestBackupMeta!.fromVersion})',
                      style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.emerald),
                    ),
                  ],
                ],
              ),
            ),
          ),

          if (_isBackingUp) ...[
            const LinearProgressIndicator(minHeight: 8),
            const SizedBox(height: 8),
            const Text('Step 1/3: Creating automatic data backup before download...',
                textAlign: TextAlign.center, style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
            const SizedBox(height: 12),
          ],

          if (_isDownloading) ...[
            LinearProgressIndicator(value: _totalBytes > 0 ? _progress : null, minHeight: 10, borderRadius: BorderRadius.circular(8)),
            const SizedBox(height: 8),
            Text(
              _totalBytes > 0
                  ? 'Step 2/3: Downloading APK... ${(_progress * 100).toStringAsFixed(0)}% (${_formatMb(_receivedBytes)} / ${_formatMb(_totalBytes)})'
                  : 'Step 2/3: Downloading APK... ${_formatMb(_receivedBytes)}',
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12),
            ),
            const SizedBox(height: 12),
          ],

          if (_downloadedApkPath != null && !_isDownloading)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, padding: const EdgeInsets.symmetric(vertical: 15)),
              onPressed: _isInstalling ? null : () => _triggerInstall(_downloadedApkPath!),
              icon: _isInstalling
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Icon(Icons.install_mobile_rounded),
              label: Text(_isInstalling ? 'Opening Installer...' : 'Install Downloaded Update (v${_info?.version ?? ''})'),
            )
          else if (hasUpdate)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, padding: const EdgeInsets.symmetric(vertical: 15)),
              onPressed: busy ? null : _backupDownloadAndUpdate,
              icon: const Icon(Icons.download_for_offline_rounded),
              label: Text('Backup Data, Download & Install (v${_info!.version})'),
            )
          else ...[
            ElevatedButton.icon(
              onPressed: busy ? null : _checkUpdates,
              icon: _isChecking
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Icon(Icons.refresh_rounded),
              label: Text(_isChecking ? 'Checking Repository...' : 'Check for Updates'),
            ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: busy
                  ? null
                  : () async {
                      final res = await BackupService.instance.createPreUpdateBackupZip(
                        databaseSnapshot: widget.repo.exportDatabaseSnapshot(),
                        fromVersion: _localVersion?.versionName ?? AppUpdateService.fallbackVersion,
                      );
                      final meta = await BackupService.instance.getLatestPreUpdateBackupMeta();
                      if (mounted) {
                        setState(() {
                          _latestBackupMeta = meta;
                          _backupNotice = 'Manual safety backup created (${res.billsCount} visits, ${res.customersCount} customers).';
                        });
                      }
                    },
              icon: const Icon(Icons.backup_rounded),
              label: const Text('Create Safety Backup Now'),
            ),
          ],
        ],
      ),
    );
  }

  Widget _stepRow(String num, String text) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CircleAvatar(
          radius: 10,
          backgroundColor: AppColors.primaryLight,
          child: Text(num, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.primary)),
        ),
        const SizedBox(width: 8),
        Expanded(child: Text(text, style: const TextStyle(fontSize: 12, color: AppColors.textMuted, height: 1.3))),
      ],
    );
  }
}
