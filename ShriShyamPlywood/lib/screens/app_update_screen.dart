import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/app_provider.dart';
import '../services/app_update_service.dart';
import '../services/backup_service.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';

class AppUpdateScreen extends StatefulWidget {
  final RemoteUpdateInfo? initialInfo;
  const AppUpdateScreen({super.key, this.initialInfo});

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
  String? _savedBackupName;
  String? _downloadedApkPath;
  String? _error;
  RemoteUpdateInfo? _info;
  LocalAppVersion? _localVersion;

  @override
  void initState() {
    super.initState();
    _info = widget.initialInfo;
    _loadAndCheck();
  }

  Future<void> _loadAndCheck() async {
    final local = await AppUpdateService.getInstalledVersion();
    if (mounted) setState(() => _localVersion = local);
    await _checkUpdates();
  }

  Future<void> _checkUpdates() async {
    setState(() {
      _isChecking = true;
      _error = null;
    });

    try {
      final res = await AppUpdateService.checkForUpdate();
      if (!mounted) return;
      context.read<AppProvider>().setAvailableUpdate(res);
      setState(() {
        _info = res;
        _localVersion = res.currentVersion;
        _isChecking = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isChecking = false;
        _error =
            'Update check failed: ${e.toString().replaceFirst('Exception: ', '')}';
      });
    }
  }

  Future<void> _backupDownloadAndInstall() async {
    final info = _info;
    if (info == null || info.downloadUrl.isEmpty) return;

    final provider = context.read<AppProvider>();

    // Step 1: Always save a full local data backup BEFORE downloading or updating
    setState(() {
      _isBackingUp = true;
      _error = null;
      _progress = 0.0;
      _receivedBytes = 0;
      _totalBytes = info.filesizeBytes;
    });

    try {
      final backupInfo = await BackupService.instance.createLocalBackup();
      if (provider.enableCloudSync && provider.isCloudConnected) {
        await provider.syncNow();
      }
      if (!mounted) return;
      setState(() {
        _isBackingUp = false;
        _isDownloading = true;
        _savedBackupName = backupInfo.fileName;
      });

      // Step 2: Download updated APK from GitHub repository
      final path = await AppUpdateService.downloadApk(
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
        _downloadedApkPath = path;
      });

      // Step 3: Launch Android PackageInstaller to overwrite existing app in-place
      await _triggerInstall(path);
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
        showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Allow App Update Permission'),
            content: const Text(
              'Turn ON "Allow from this source" in Android Settings, then come back and tap "Install Downloaded Update".\n\nThis overwrites the existing app and keeps 100% of your database intact.',
            ),
            actions: [
              ElevatedButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      } else {
        showAppSnack(
          context,
          'Installer opened! Tap "Update" to overwrite the app and keep all existing data.',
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
    final currentText =
        _localVersion != null ? 'v${_localVersion!.versionName}' : '...';
    final hasUpdate = _info?.hasUpdate == true;
    final changes = _info?.changes ?? const <String>[];
    final busy = _isChecking || _isBackingUp || _isDownloading || _isInstalling;

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('App Updates'),
        actions: [
          IconButton(
            tooltip: 'Check for Update',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: busy ? null : _checkUpdates,
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
        children: [
          // Version Status Card
          ClickableCard(
            color: hasUpdate ? AppColors.emeraldSoft : AppColors.surface,
            borderColor: hasUpdate ? AppColors.emerald : AppColors.border,
            child: Row(
              children: [
                CircleAvatar(
                  radius: 26,
                  backgroundColor:
                      hasUpdate ? AppColors.emerald : AppColors.primary,
                  child: Icon(
                    hasUpdate
                        ? Icons.system_update_rounded
                        : Icons.verified_rounded,
                    color: Colors.white,
                    size: 28,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _isChecking
                            ? 'Checking for Updates...'
                            : (hasUpdate
                                ? 'New Update Available: v${_info!.version}'
                                : 'You Are on the Latest Version'),
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: hasUpdate
                              ? AppColors.emerald
                              : AppColors.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        hasUpdate
                            ? 'Installed: $currentText  •  Size: ${_info!.filesizeMb.isNotEmpty ? _info!.filesizeMb : "APK"}'
                            : 'Installed Version: $currentText (Build ${_localVersion?.versionCode ?? '-'})',
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.textSecondary,
                        ),
                      ),
                      if (_info != null && _info!.releaseDate.isNotEmpty)
                        Text(
                          'Published: ${_info!.releaseDate}',
                          style: const TextStyle(
                            fontSize: 11.5,
                            color: AppColors.textSecondary,
                          ),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          if (_error != null)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.redSoft,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.red.withOpacity(0.35)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline_rounded,
                      color: AppColors.red, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _error!,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppColors.red,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          if (_savedBackupName != null)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.emeraldSoft,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.emerald.withOpacity(0.4)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.backup_rounded,
                      color: AppColors.emerald, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Full database backup saved before update:\n$_savedBackupName',
                      style: const TextStyle(
                        fontSize: 12,
                        color: AppColors.emerald,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // Changes List Card
          if (changes.isNotEmpty) ...[
            ClickableCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Icon(Icons.list_alt_rounded,
                          color: AppColors.primary, size: 20),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          hasUpdate
                              ? 'Changes in v${_info!.version}:'
                              : 'Latest Version (v${_info?.version ?? ''}) Changes:',
                          style: const TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 14.5,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const Divider(height: 18),
                  ...changes.map(
                    (change) => Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Icon(Icons.check_circle_rounded,
                              size: 18, color: AppColors.emerald),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              change,
                              style: const TextStyle(
                                fontSize: 13.5,
                                height: 1.35,
                                color: AppColors.textPrimary,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),
          ],

          // Safe Overwrite + Database Preservation Notice
          Container(
            padding: const EdgeInsets.all(13),
            decoration: BoxDecoration(
              color: AppColors.blueSoft,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.blue.withOpacity(0.3)),
            ),
            child: const Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.verified_user_rounded,
                    color: AppColors.blue, size: 20),
                SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'Auto-Backup & Safe In-Place Update:\n1. Your entire database is automatically backed up first.\n2. The update overwrites this same app (no duplicate app created).\n3. All products, categories, brands, sales, stock logs & settings stay 100% intact.',
                    style: TextStyle(
                      fontSize: 12.5,
                      height: 1.4,
                      color: AppColors.textPrimary,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),

          if (_isBackingUp) ...[
            const LinearProgressIndicator(minHeight: 8),
            const SizedBox(height: 8),
            const Text(
              'Step 1/2: Creating automatic backup of your database...',
              textAlign: TextAlign.center,
              style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
            ),
            const SizedBox(height: 14),
          ],

          if (_isDownloading) ...[
            LinearProgressIndicator(
              value: _totalBytes > 0 ? _progress : null,
              minHeight: 10,
              borderRadius: BorderRadius.circular(6),
            ),
            const SizedBox(height: 8),
            Text(
              _totalBytes > 0
                  ? 'Step 2/2: Downloading update... ${(_progress * 100).toStringAsFixed(0)}% (${_formatMb(_receivedBytes)} / ${_formatMb(_totalBytes)})'
                  : 'Step 2/2: Downloading update... ${_formatMb(_receivedBytes)}',
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
            ),
            const SizedBox(height: 14),
          ],

          if (_downloadedApkPath != null && !_isDownloading)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.emerald,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              icon: _isInstalling
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                          color: Colors.white, strokeWidth: 2),
                    )
                  : const Icon(Icons.install_mobile_rounded),
              label: Text(
                _isInstalling
                    ? 'Opening Installer...'
                    : 'Install Downloaded Update (v${_info?.version ?? ''})',
              ),
              onPressed: _isInstalling
                  ? null
                  : () => _triggerInstall(_downloadedApkPath!),
            )
          else if (hasUpdate)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.emerald,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              icon: (_isBackingUp || _isDownloading)
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                          color: Colors.white, strokeWidth: 2),
                    )
                  : const Icon(Icons.download_rounded),
              label: Text(
                _isBackingUp
                    ? 'Backing Up Data...'
                    : _isDownloading
                        ? 'Downloading Update...'
                        : 'Backup Data, Download & Update (v${_info!.version})',
              ),
              onPressed: busy ? null : _backupDownloadAndInstall,
            )
          else
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              icon: _isChecking
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                          color: Colors.white, strokeWidth: 2),
                    )
                  : const Icon(Icons.refresh_rounded),
              label: Text(_isChecking ? 'Checking...' : 'Check for Updates'),
              onPressed: busy ? null : _checkUpdates,
            ),
        ],
      ),
    );
  }
}
