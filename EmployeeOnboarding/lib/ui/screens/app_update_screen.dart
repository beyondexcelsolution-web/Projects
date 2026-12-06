import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../services/app_update_service.dart';
import '../../services/backup_service.dart';
import '../../state/app_session.dart';
import '../widgets/common_widgets.dart';

/// Corporate App Updates page: checks GitHub Projects repo, lists latest changes,
/// runs automatic pre-update full backup, downloads signed APK, and upgrades in-place.
class AppUpdateScreen extends StatefulWidget {
  const AppUpdateScreen({
    super.key,
    required this.session,
    this.initialInfo,
  });

  final AppSession session;
  final RemoteUpdateInfo? initialInfo;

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
        _error =
            'Could not check repository updates. Please verify internet connection.';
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
        fromVersion: currentVer,
      );
      final meta = await BackupService.instance.getLatestPreUpdateBackupMeta();
      if (!mounted) return;
      setState(() {
        _isBackingUp = false;
        _isDownloading = true;
        _latestBackupMeta = meta;
        _backupNotice =
            'Auto-backup created (${backupRes.employeeCount} employees, ${backupRes.attachmentFileCount} files). Downloading update...';
      });

      // STEP 2: Download Latest Signed APK from Repository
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
            'Pre-update backup saved & APK ready. Installing in-place (existing data stays 100% safe).';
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
            title: const Text('Allow App Updates'),
            content: const Text(
              'Enable "Allow from this source" in phone settings, then return and tap "Install Downloaded Update".\n\nYour SQLite database and documents are already backed up and preserved.',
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
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Installer opened — tap "Update" to replace the app without losing data.',
            ),
            backgroundColor: AppTheme.successGreen,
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
    final currentText =
        _localVersion != null ? 'v${_localVersion!.versionName}' : '...';
    final hasUpdate = _info?.hasUpdate == true;
    final changes = _info?.changes ?? const <String>[];
    final busy = _isChecking || _isBackingUp || _isDownloading || _isInstalling;

    return Scaffold(
      appBar: AppBar(
        title: const Text('App Updates'),
        actions: [
          IconButton(
            tooltip: 'Refresh from Repository',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: busy ? null : _checkUpdates,
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Version Status Banner
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(
              color: hasUpdate ? AppTheme.successBg : AppTheme.surfaceWhite,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: hasUpdate
                    ? const Color(0xFF86EFAC)
                    : AppTheme.borderSlate,
                width: hasUpdate ? 1.5 : 1,
              ),
            ),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 26,
                  backgroundColor: hasUpdate
                      ? AppTheme.successGreen
                      : AppTheme.primaryNavy,
                  child: Icon(
                    hasUpdate
                        ? Icons.system_update_rounded
                        : Icons.verified_rounded,
                    color: Colors.white,
                    size: 27,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        _isChecking
                            ? 'Checking Repository Updates...'
                            : (hasUpdate
                                ? 'New Update Available: v${_info!.version}'
                                : 'App is Up to Date'),
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                          color: hasUpdate
                              ? AppTheme.successGreen
                              : AppTheme.textPrimary,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        hasUpdate
                            ? 'Installed: $currentText | Size: ${_info!.filesizeMb.isNotEmpty ? _info!.filesizeMb : "APK"}'
                            : 'Installed Version: $currentText (Code ${_localVersion?.versionCode ?? 1})',
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppTheme.textSecondary,
                        ),
                      ),
                      if (_info != null && _info!.releaseDate.isNotEmpty)
                        Text(
                          'Release Date: ${_info!.releaseDate}',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppTheme.textMuted,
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
                color: AppTheme.dangerBg,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFFCA5A5)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline,
                      color: AppTheme.dangerRed, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _error!,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppTheme.dangerRed,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          if (_backupNotice != null)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppTheme.surfaceTint,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFBFDBFE)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.backup_rounded,
                      color: AppTheme.primaryNavy, size: 20),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      _backupNotice!,
                      style: const TextStyle(
                        fontSize: 12.5,
                        color: AppTheme.primaryNavy,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),

          // Latest Changes List from Repository
          if (changes.isNotEmpty)
            SectionCard(
              title: hasUpdate
                  ? 'Latest Changes in v${_info!.version}'
                  : 'Current Release Notes (v${_info?.version ?? ''})',
              icon: Icons.new_releases_outlined,
              child: Column(
                children: changes
                    .map(
                      (item) => Padding(
                        padding: const EdgeInsets.only(bottom: 9),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.check_circle_rounded,
                                size: 17, color: AppTheme.successGreen),
                            const SizedBox(width: 9),
                            Expanded(
                              child: Text(
                                item,
                                style: const TextStyle(
                                  fontSize: 13.5,
                                  color: AppTheme.textPrimary,
                                  height: 1.35,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    )
                    .toList(),
              ),
            ),

          // Zero-Data-Loss In-Place Upgrade Guarantee Card
          SectionCard(
            title: 'Zero Data Loss Update Process',
            icon: Icons.shield_outlined,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _stepLine('1',
                    'Automatic Full Backup of SQLite database & documents runs first.'),
                const SizedBox(height: 6),
                _stepLine('2',
                    'Latest signed APK downloads from your GitHub repository.'),
                const SizedBox(height: 6),
                _stepLine('3',
                    'Android replaces the old app in-place (no duplicate app) and keeps/reconnects all your employee data.'),
                if (_latestBackupMeta != null) ...[
                  const Divider(height: 20),
                  Text(
                    'Last Safety Backup: ${_latestBackupMeta!.employeeCount} employees (from v${_latestBackupMeta!.fromVersion})',
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppTheme.accentTeal,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ],
            ),
          ),

          if (_isBackingUp) ...[
            const LinearProgressIndicator(minHeight: 8),
            const SizedBox(height: 8),
            const Text(
              'Step 1/3: Creating automatic full data backup before download...',
              textAlign: TextAlign.center,
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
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
                  ? 'Step 2/3: Downloading... ${(_progress * 100).toStringAsFixed(0)}% (${_formatMb(_receivedBytes)} / ${_formatMb(_totalBytes)})'
                  : 'Step 2/3: Downloading... ${_formatMb(_receivedBytes)}',
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
            ),
            const SizedBox(height: 14),
          ],

          if (_downloadedApkPath != null && !_isDownloading)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppTheme.successGreen,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              onPressed: _isInstalling
                  ? null
                  : () => _triggerInstall(_downloadedApkPath!),
              icon: _isInstalling
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                        color: Colors.white,
                        strokeWidth: 2,
                      ),
                    )
                  : const Icon(Icons.install_mobile_rounded),
              label: Text(
                _isInstalling
                    ? 'Opening Installer...'
                    : 'Install Downloaded Update (v${_info?.version ?? ''})',
              ),
            )
          else if (hasUpdate)
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppTheme.successGreen,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              onPressed: busy ? null : _backupDownloadAndUpdate,
              icon: const Icon(Icons.download_for_offline_outlined),
              label: Text(
                'Backup Data, Download & Update (v${_info!.version})',
              ),
            )
          else
            ElevatedButton.icon(
              onPressed: busy ? null : _checkUpdates,
              icon: _isChecking
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                        color: Colors.white,
                        strokeWidth: 2,
                      ),
                    )
                  : const Icon(Icons.refresh_rounded),
              label: Text(
                _isChecking ? 'Checking...' : 'Check for Updates',
              ),
            ),
        ],
      ),
    );
  }

  Widget _stepLine(String num, String text) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        CircleAvatar(
          radius: 10,
          backgroundColor: AppTheme.surfaceTint,
          child: Text(
            num,
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w700,
              color: AppTheme.primaryNavy,
            ),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(
              fontSize: 12.5,
              color: AppTheme.textSecondary,
            ),
          ),
        ),
      ],
    );
  }
}
