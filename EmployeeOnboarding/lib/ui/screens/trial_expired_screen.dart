import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../../core/theme/app_theme.dart';
import '../../services/backup_service.dart';
import '../../services/trial_service.dart';
import '../../state/app_session.dart';

/// Shown when the 15-day client demo trial expires (light corporate theme).
/// Preserves all employee SQLite data and allows instant key activation or backup export.
class TrialExpiredScreen extends StatefulWidget {
  const TrialExpiredScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<TrialExpiredScreen> createState() => _TrialExpiredScreenState();
}

class _TrialExpiredScreenState extends State<TrialExpiredScreen> {
  final _keyController = TextEditingController();
  bool _isActivating = false;
  bool _isExporting = false;
  String? _errorMessage;

  @override
  void dispose() {
    _keyController.dispose();
    super.dispose();
  }

  void _showActivationDialog() {
    _keyController.clear();
    setState(() => _errorMessage = null);

    showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text(
            'Enter Activation Key',
            style: TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
          ),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Enter the license key or trial extension code provided by Beyond Excel Solution:',
                style: TextStyle(fontSize: 13, color: AppTheme.textSecondary),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: _keyController,
                textCapitalization: TextCapitalization.characters,
                decoration: InputDecoration(
                  labelText: 'Activation Key',
                  hintText: 'e.g. PGHR2026',
                  prefixIcon: const Icon(Icons.key_outlined),
                  errorText: _errorMessage,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: _isActivating
                  ? null
                  : () async {
                      setDialogState(() => _isActivating = true);
                      final result = await TrialService.activateWithKey(
                        _keyController.text,
                      );
                      setDialogState(() => _isActivating = false);

                      if (result == KeyActivationType.invalid) {
                        setDialogState(() {
                          _errorMessage =
                              'Invalid key. Please verify with support.';
                        });
                        return;
                      }

                      if (!ctx.mounted) return;
                      Navigator.pop(ctx);
                      await widget.session.refreshTrialStatus();
                      if (!mounted) return;
                      ScaffoldMessenger.of(this.context).showSnackBar(
                        SnackBar(
                          content: Text(
                            result == KeyActivationType.lifetime
                                ? 'Full Unlimited Corporate License Activated!'
                                : 'Demo Trial Extended!',
                          ),
                          backgroundColor: AppTheme.successGreen,
                        ),
                      );
                    },
              child: Text(_isActivating ? 'Checking...' : 'Activate'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _contactSupport() async {
    await Share.share(
      'Hello Beyond Excel Solution, our 15-day demo trial for Corporate HR Onboarding App has expired. Please share license activation details.',
      subject: 'Corporate HR Onboarding App - License Activation',
    );
  }

  Future<void> _exportBackup() async {
    setState(() => _isExporting = true);
    try {
      final result = await BackupService.instance.createFullBackupZip();
      await Share.shareXFiles(
        [XFile(result.zipFilePath)],
        subject: 'Corporate HR Onboarding Backup',
        text: 'Emergency Full Backup (${result.employeeCount} employees)',
      );
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Backup failed: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _isExporting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      child: Scaffold(
        backgroundColor: AppTheme.canvasBg,
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(22),
                      decoration: BoxDecoration(
                        color: AppTheme.warningBg,
                        shape: BoxShape.circle,
                        border: Border.all(
                          color: const Color(0xFFFCD34D),
                          width: 2.5,
                        ),
                      ),
                      child: const Icon(
                        Icons.timer_off_outlined,
                        size: 62,
                        color: AppTheme.warningAmber,
                      ),
                    ),
                    const SizedBox(height: 22),
                    const Text(
                      '15-Day Demo Trial Expired',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w800,
                        color: AppTheme.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 10),
                    const Text(
                      'Your 15-day evaluation period has ended. All your employee bio-data, Aadhar/KYC attachments, and user records are safely preserved.',
                      textAlign: TextAlign.center,
                      style: TextStyle(
                        fontSize: 13.5,
                        color: AppTheme.textSecondary,
                        height: 1.45,
                      ),
                    ),
                    const SizedBox(height: 24),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(18),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            const Row(
                              children: [
                                Icon(Icons.workspace_premium_outlined,
                                    color: AppTheme.primaryNavy),
                                SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    'Activate Full Corporate Version',
                                    style: TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                      color: AppTheme.textPrimary,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            const Text(
                              'Unlock unlimited usage with zero data loss using your activation key.',
                              style: TextStyle(
                                fontSize: 12.5,
                                color: AppTheme.textSecondary,
                              ),
                            ),
                            const SizedBox(height: 16),
                            ElevatedButton.icon(
                              onPressed: _showActivationDialog,
                              icon: const Icon(Icons.key_rounded, size: 18),
                              label: const Text('Enter Activation Key'),
                            ),
                            const SizedBox(height: 10),
                            OutlinedButton.icon(
                              onPressed: _contactSupport,
                              icon: const Icon(Icons.support_agent_outlined,
                                  size: 18),
                              label: const Text('Contact Beyond Excel Solution'),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    TextButton.icon(
                      onPressed: _isExporting ? null : _exportBackup,
                      icon: const Icon(Icons.archive_outlined, size: 18),
                      label: Text(_isExporting
                          ? 'Preparing Backup...'
                          : 'Export Full Data Backup (.zip)'),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
