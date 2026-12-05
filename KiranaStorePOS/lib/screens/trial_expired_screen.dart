import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';
import '../services/trial_service.dart';
import '../services/backup_service.dart';
import 'dashboard_screen.dart';

class TrialExpiredScreen extends StatefulWidget {
  const TrialExpiredScreen({super.key});

  @override
  State<TrialExpiredScreen> createState() => _TrialExpiredScreenState();
}

class _TrialExpiredScreenState extends State<TrialExpiredScreen> {
  final TextEditingController _keyController = TextEditingController();
  bool _isActivating = false;
  String? _errorMessage;

  @override
  void dispose() {
    _keyController.dispose();
    super.dispose();
  }

  void _showActivationDialog() {
    _keyController.clear();
    setState(() => _errorMessage = null);

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Enter Activation Key', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Please enter the license key or demo extension code provided by the developer:',
                style: TextStyle(fontSize: 13, color: Colors.black87),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: _keyController,
                textCapitalization: TextCapitalization.characters,
                decoration: InputDecoration(
                  labelText: 'Key / Code',
                  hintText: 'e.g. KIRANA2026 or DEMO7',
                  prefixIcon: const Icon(Icons.key),
                  border: const OutlineInputBorder(),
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
            FilledButton(
              onPressed: _isActivating
                  ? null
                  : () async {
                      setDialogState(() => _isActivating = true);
                      final result = await TrialService.activateWithKey(_keyController.text);
                      setDialogState(() => _isActivating = false);

                      if (result == KeyActivationType.lifetime) {
                        if (!ctx.mounted) return;
                        Navigator.pop(ctx);
                        if (!mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('🎉 Congratulations! Full Unlimited Version Activated!'),
                            backgroundColor: Colors.green,
                          ),
                        );
                        Navigator.pushReplacement(
                          context,
                          MaterialPageRoute(builder: (_) => const DashboardScreen()),
                        );
                      } else if (result == KeyActivationType.trialReset7Days ||
                          result == KeyActivationType.trialReset15Days ||
                          result == KeyActivationType.trialReset30Days) {
                        if (!ctx.mounted) return;
                        Navigator.pop(ctx);
                        if (!mounted) return;
                        final days = result == KeyActivationType.trialReset7Days
                            ? 7
                            : (result == KeyActivationType.trialReset15Days ? 15 : 30);
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text('🎉 Demo Trial Extended for $days Days!'),
                            backgroundColor: Colors.teal,
                          ),
                        );
                        Navigator.pushReplacement(
                          context,
                          MaterialPageRoute(builder: (_) => const DashboardScreen()),
                        );
                      } else {
                        setDialogState(() {
                          _errorMessage = 'Invalid activation key. Please contact support.';
                        });
                      }
                    },
              child: const Text('Submit Key'),
            ),
          ],
        ),
      ),
    );
  }

  void _contactVendor() {
    Share.share(
      'Hello, my 7-day demo trial for Kirana Store POS has expired. I want to purchase the full unlimited version license. Please share payment details and activation key.',
      subject: 'Kirana Store POS License Activation Inquiry',
    );
  }

  Future<void> _exportBackup() async {
    final path = await BackupService.exportAndShareBackup();
    if (!mounted) return;
    if (path != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Store backup exported successfully!')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false, // Prevent back navigation
      child: Scaffold(
        backgroundColor: Colors.grey.shade50,
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 16),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Spacer(),

                // Warning Icon
                Container(
                  padding: const EdgeInsets.all(22),
                  decoration: BoxDecoration(
                    color: Colors.amber.shade50,
                    shape: BoxShape.circle,
                    border: Border.all(color: Colors.amber.shade300, width: 3),
                  ),
                  child: Icon(Icons.timer_off_outlined, size: 68, color: Colors.amber.shade800),
                ),
                const SizedBox(height: 24),

                // Title
                const Text(
                  '7-Day Demo Trial Expired',
                  style: TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.bold,
                    color: Colors.black87,
                  ),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 12),

                // Description
                Text(
                  'Your 7-day trial period has ended. All your store products, bills, and ledger entries remain safely saved.',
                  style: TextStyle(fontSize: 14, color: Colors.grey.shade700, height: 1.4),
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 28),

                // Activation Card
                Card(
                  elevation: 1.5,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                  child: Padding(
                    padding: const EdgeInsets.all(18),
                    child: Column(
                      children: [
                        const Row(
                          children: [
                            Icon(Icons.workspace_premium, color: Colors.teal),
                            SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                'Upgrade to Full Lifetime Version',
                                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        const Text(
                          'Get unlimited barcode scanning, continuous billing, offline P&L analytics, and WhatsApp receipts without any time limits.',
                          style: TextStyle(fontSize: 12, color: Colors.black54),
                        ),
                        const SizedBox(height: 16),
                        FilledButton.icon(
                          icon: const Icon(Icons.support_agent),
                          label: const Text('Contact Support / Purchase License'),
                          style: FilledButton.styleFrom(
                            minimumSize: const Size.fromHeight(44),
                            backgroundColor: Colors.teal.shade700,
                          ),
                          onPressed: _contactVendor,
                        ),
                        const SizedBox(height: 10),
                        OutlinedButton.icon(
                          icon: const Icon(Icons.key),
                          label: const Text('I Have An Activation Key'),
                          style: OutlinedButton.styleFrom(minimumSize: const Size.fromHeight(44)),
                          onPressed: _showActivationDialog,
                        ),
                      ],
                    ),
                  ),
                ),

                const Spacer(),

                // Safety backup option so user data is never lost
                TextButton.icon(
                  icon: const Icon(Icons.download, size: 18),
                  label: const Text('Export Emergency Data Backup'),
                  onPressed: _exportBackup,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
