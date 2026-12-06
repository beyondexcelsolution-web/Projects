import 'package:flutter/material.dart';

import '../services/app_update_service.dart';
import '../services/backup_service.dart';
import '../services/salon_repository.dart';
import '../services/trial_service.dart';
import '../theme/app_theme.dart';

/// Shown when the 15-day client demo trial expires (bright daylight theme).
/// Preserves all Salon data and allows instant Activation Key unlock or safety backup.
class TrialExpiredScreen extends StatefulWidget {
  final SalonRepository repo;
  const TrialExpiredScreen({super.key, required this.repo});

  @override
  State<TrialExpiredScreen> createState() => _TrialExpiredScreenState();
}

class _TrialExpiredScreenState extends State<TrialExpiredScreen> {
  final _keyCtrl = TextEditingController();
  bool _activating = false;
  bool _backingUp = false;
  String? _errorMsg;

  @override
  void dispose() {
    _keyCtrl.dispose();
    super.dispose();
  }

  void _showKeyDialog() {
    _keyCtrl.clear();
    setState(() => _errorMsg = null);
    showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
          title: const Text('Enter Activation Key', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 17)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Enter the license key or trial extension code provided by Beyond Excel Solution:',
                style: TextStyle(fontSize: 12.5, color: AppColors.textMuted),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _keyCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: InputDecoration(
                  labelText: 'Activation Key',
                  hintText: 'e.g. AURASALON2026',
                  prefixIcon: const Icon(Icons.key_rounded, color: AppColors.primary),
                  errorText: _errorMsg,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: _activating
                  ? null
                  : () async {
                      setDlg(() => _activating = true);
                      final res = await TrialService.activateWithKey(_keyCtrl.text);
                      setDlg(() => _activating = false);
                      if (res == KeyActivationType.invalid) {
                        setDlg(() => _errorMsg = 'Invalid key. Please verify with support.');
                        return;
                      }
                      if (!ctx.mounted) return;
                      Navigator.pop(ctx);
                      await widget.repo.refreshTrialStatus();
                      if (!mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            res == KeyActivationType.lifetime
                                ? 'Full Unlimited License Activated!'
                                : 'Demo Trial Extended!',
                          ),
                          backgroundColor: AppColors.emerald,
                        ),
                      );
                    },
              child: Text(_activating ? 'Checking...' : 'Activate'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _saveBackup() async {
    setState(() => _backingUp = true);
    try {
      final res = await BackupService.instance.createPreUpdateBackupZip(
        databaseSnapshot: widget.repo.exportDatabaseSnapshot(),
        fromVersion: AppUpdateService.fallbackVersion,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text('Backup saved (${res.billsCount} visits, ${res.customersCount} customers)!'),
            backgroundColor: AppColors.emerald,
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _backingUp = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      child: Scaffold(
        body: Container(
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              colors: [Color(0xFFF5EEFF), Color(0xFFFFF1F7), Color(0xFFF0F9FF)],
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),
          ),
          child: SafeArea(
            child: Center(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 420),
                  child: Column(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(22),
                        decoration: BoxDecoration(
                          color: AppColors.amberSoft,
                          shape: BoxShape.circle,
                          border: Border.all(color: AppColors.amber, width: 2.5),
                        ),
                        child: const Icon(Icons.timer_off_rounded, size: 60, color: AppColors.amber),
                      ),
                      const SizedBox(height: 20),
                      const Text(
                        '15-Day Demo Trial Expired',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 23, fontWeight: FontWeight.w900, color: AppColors.textDark),
                      ),
                      const SizedBox(height: 10),
                      const Text(
                        'Your 15-day client demo period has ended. All your salon bills, customer data, inventory, and reminders are safely preserved.',
                        textAlign: TextAlign.center,
                        style: TextStyle(fontSize: 13.5, color: AppColors.textMuted, height: 1.45),
                      ),
                      const SizedBox(height: 22),
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(18),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              const Row(
                                children: [
                                  Icon(Icons.workspace_premium_rounded, color: AppColors.primary),
                                  SizedBox(width: 8),
                                  Expanded(
                                    child: Text('Unlock Full Salon Pro Version',
                                        style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 8),
                              const Text('Enter your Activation Key to unlock unlimited usage with zero data loss.',
                                  style: TextStyle(fontSize: 12, color: AppColors.textMuted)),
                              const SizedBox(height: 16),
                              ElevatedButton.icon(
                                onPressed: _showKeyDialog,
                                icon: const Icon(Icons.key_rounded),
                                label: const Text('Enter Activation Key'),
                              ),
                              const SizedBox(height: 10),
                              OutlinedButton.icon(
                                style: OutlinedButton.styleFrom(foregroundColor: AppColors.whatsapp, side: const BorderSide(color: AppColors.whatsapp)),
                                onPressed: () => SalonRepository.openWhatsAppChat(
                                  context,
                                  widget.repo.salon.phone,
                                  'Hello Beyond Excel Solution, our 15-day Aura Salon Pro demo trial has expired. Please share the Activation Key.',
                                ),
                                icon: const Icon(Icons.chat_rounded),
                                label: const Text('Request Key on WhatsApp'),
                              ),
                            ],
                          ),
                        ),
                      ),
                      const SizedBox(height: 14),
                      TextButton.icon(
                        onPressed: _backingUp ? null : _saveBackup,
                        icon: const Icon(Icons.backup_rounded),
                        label: Text(_backingUp ? 'Saving Safety Backup...' : 'Save Full Data Backup (.zip)'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
