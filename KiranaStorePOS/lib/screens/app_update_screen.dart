import 'dart:io';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../services/app_update_service.dart';

class AppUpdateScreen extends StatefulWidget {
  final RemoteUpdateInfo? initialInfo;
  const AppUpdateScreen({super.key, this.initialInfo});

  @override
  State<AppUpdateScreen> createState() => _AppUpdateScreenState();
}

class _AppUpdateScreenState extends State<AppUpdateScreen> {
  bool _isChecking = false;
  bool _isDownloading = false;
  bool _isInstalling = false;
  double _progress = 0.0;
  int _receivedBytes = 0;
  int _totalBytes = 0;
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
        _error = 'Update check nahi ho paya. Internet connection check karein.';
      });
    }
  }

  Future<void> _downloadAndInstall() async {
    final info = _info;
    if (info == null || info.downloadUrl.isEmpty) return;

    setState(() {
      _isDownloading = true;
      _error = null;
      _progress = 0.0;
      _receivedBytes = 0;
      _totalBytes = info.filesizeBytes;
    });

    try {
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

      await _triggerInstall(path);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isDownloading = false;
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _triggerInstall(String path) async {
    final apkFile = File(path);
    if (!await apkFile.exists() || await apkFile.length() < 1024 * 1024) {
      if (!mounted) return;
      setState(() {
        _isInstalling = false;
        _downloadedApkPath = null;
        _error = 'Downloaded APK file phone memory se hat gayi hai. Kripya dubara Download & Update par tap karein.';
      });
      return;
    }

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
            title: const Text('1-Time Install Permission'),
            content: const Text(
              'Phone settings me "Allow from this source" ON karein, phir wapas aakar "Install Downloaded Update" par tap karein.\n\nAapka poora data safe rahega.',
            ),
            actions: [
              FilledButton(
                onPressed: () => Navigator.pop(ctx),
                child: const Text('OK'),
              ),
            ],
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Update installer open ho gaya hai! "Update" par tap karein.'),
            backgroundColor: Colors.teal,
          ),
        );
      }
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _isInstalling = false;
        if (e.code == 'APK_NOT_FOUND') {
          _downloadedApkPath = null;
        }
        _error = e.message ?? e.code;
      });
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

    return Scaffold(
      appBar: AppBar(
        title: const Text('App Updates'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Check for Update',
            onPressed: (_isChecking || _isDownloading) ? null : _checkUpdates,
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Version Status Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
              side: BorderSide(
                color: hasUpdate ? Colors.green.shade400 : Colors.teal.shade200,
                width: hasUpdate ? 1.5 : 1,
              ),
            ),
            color: hasUpdate ? Colors.green.shade50 : Colors.teal.shade50.withOpacity(0.5),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 26,
                    backgroundColor: hasUpdate ? Colors.green.shade700 : Colors.teal.shade700,
                    child: Icon(
                      hasUpdate ? Icons.system_update : Icons.verified,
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
                                  ? 'New Update Ready: v${_info!.version}'
                                  : 'App Latest Version Par Hai'),
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                            color: hasUpdate ? Colors.green.shade900 : Colors.teal.shade900,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          hasUpdate
                              ? 'Current: $currentText  •  Size: ${_info!.filesizeMb.isNotEmpty ? _info!.filesizeMb : "APK"}'
                              : 'Installed Version: $currentText',
                          style: const TextStyle(fontSize: 12, color: Colors.black54),
                        ),
                        if (_info != null && _info!.releaseDate.isNotEmpty)
                          Text(
                            'Date: ${_info!.releaseDate}',
                            style: const TextStyle(fontSize: 11, color: Colors.black54),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),

          if (_error != null)
            Container(
              margin: const EdgeInsets.only(bottom: 14),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.red.shade50,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: Colors.red.shade200),
              ),
              child: Row(
                children: [
                  const Icon(Icons.error_outline, color: Colors.red, size: 20),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      _error!,
                      style: const TextStyle(fontSize: 12, color: Colors.red, fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
            ),

          // STRICTLY: List of Changes in This Update
          if (changes.isNotEmpty)
            Card(
              elevation: 1.5,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(Icons.list_alt, color: Colors.teal.shade800, size: 20),
                        const SizedBox(width: 8),
                        Text(
                          hasUpdate
                              ? 'Is Update Me Kya Changes Hue Hain:'
                              : 'Latest Version (v${_info?.version ?? ''}) Changes:',
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14.5),
                        ),
                      ],
                    ),
                    const Divider(height: 20),
                    ...changes.map(
                      (change) => Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(Icons.check_circle, size: 18, color: Colors.green.shade700),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                change,
                                style: const TextStyle(fontSize: 13.5, height: 1.35, color: Colors.black87),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 14),

          // Data Safety Notice
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.blue.shade50,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.blue.shade200),
            ),
            child: const Row(
              children: [
                Icon(Icons.lock_outline, color: Colors.blue, size: 20),
                SizedBox(width: 10),
                Expanded(
                  child: Text(
                    '100% Data Safe: Update karne par aapke products, bills, khata, staff aur printer settings bilkul safe rahenge.',
                    style: TextStyle(fontSize: 12, color: Colors.black87),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 18),

          // Download Progress Bar
          if (_isDownloading) ...[
            LinearProgressIndicator(
              value: _totalBytes > 0 ? _progress : null,
              minHeight: 10,
              borderRadius: BorderRadius.circular(6),
            ),
            const SizedBox(height: 8),
            Text(
              _totalBytes > 0
                  ? 'Downloading... ${(_progress * 100).toStringAsFixed(0)}% (${_formatMb(_receivedBytes)} / ${_formatMb(_totalBytes)})'
                  : 'Downloading... ${_formatMb(_receivedBytes)}',
              textAlign: TextAlign.center,
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
            ),
            const SizedBox(height: 14),
          ],

          // Primary Download / Install / Check Button
          if (_downloadedApkPath != null && !_isDownloading)
            FilledButton.icon(
              icon: _isInstalling
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Icon(Icons.install_mobile),
              label: Text(
                _isInstalling ? 'Opening Installer...' : 'Install Downloaded Update (v${_info?.version ?? ''})',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
              ),
              style: FilledButton.styleFrom(
                backgroundColor: Colors.green.shade800,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              onPressed: _isInstalling ? null : () => _triggerInstall(_downloadedApkPath!),
            )
          else if (hasUpdate)
            FilledButton.icon(
              icon: _isDownloading
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Icon(Icons.download),
              label: Text(
                _isDownloading
                    ? 'Downloading Update...'
                    : 'Download & Update App (v${_info!.version})',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
              ),
              style: FilledButton.styleFrom(
                backgroundColor: Colors.green.shade800,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              onPressed: (_isDownloading || _isChecking) ? null : _downloadAndInstall,
            )
          else
            FilledButton.icon(
              icon: _isChecking
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2))
                  : const Icon(Icons.refresh),
              label: Text(
                _isChecking ? 'Checking...' : 'Check for New Update',
                style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
              ),
              style: FilledButton.styleFrom(
                backgroundColor: Colors.teal.shade800,
                padding: const EdgeInsets.symmetric(vertical: 15),
              ),
              onPressed: _isChecking ? null : _checkUpdates,
            ),
        ],
      ),
    );
  }
}
