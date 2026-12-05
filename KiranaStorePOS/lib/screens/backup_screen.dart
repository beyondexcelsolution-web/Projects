import 'package:flutter/material.dart';
import '../services/backup_service.dart';
import '../services/csv_export_service.dart';

class BackupScreen extends StatefulWidget {
  const BackupScreen({super.key});

  @override
  State<BackupScreen> createState() => _BackupScreenState();
}

class _BackupScreenState extends State<BackupScreen> {
  bool _isLoading = false;
  String? _statusMessage;

  Future<void> _handleGoogleDriveBackup() async {
    setState(() {
      _isLoading = true;
      _statusMessage = 'Opening Google Drive app...';
    });

    final res = await BackupService.saveToGoogleDrive();

    if (mounted) {
      setState(() {
        _isLoading = false;
        _statusMessage = res.message;
      });

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message),
          backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
          duration: const Duration(seconds: 4),
        ),
      );
    }
  }

  Future<void> _handleLocalBackup() async {
    setState(() {
      _isLoading = true;
      _statusMessage = 'Saving backup to phone storage...';
    });

    final res = await BackupService.saveLocalBackup();

    if (mounted) {
      setState(() {
        _isLoading = false;
        _statusMessage = res.message;
      });

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.success ? '🎉 Local Backup successfully saved to phone!' : res.message),
          backgroundColor: res.success ? Colors.blue.shade800 : Colors.red.shade800,
          duration: const Duration(seconds: 4),
        ),
      );
    }
  }

  Future<void> _handleExport() async {
    setState(() {
      _isLoading = true;
      _statusMessage = 'Creating backup file...';
    });

    final path = await BackupService.exportAndShareBackup();

    if (mounted) {
      setState(() {
        _isLoading = false;
        if (path != null) {
          _statusMessage = 'Backup generated and saved successfully!\nFile: $path';
        } else {
          _statusMessage = 'Failed to create backup.';
        }
      });
    }
  }

  Future<void> _handleExcelExport() async {
    setState(() {
      _isLoading = true;
      _statusMessage = 'Exporting data to Excel / CSV sheets...';
    });

    final res = await CsvExportService.exportAllToExcelCsv();

    if (mounted) {
      setState(() {
        _isLoading = false;
        _statusMessage = res.message;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(res.message),
          backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
        ),
      );
    }
  }

  Future<void> _handleRestore() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Row(
          children: [
            Icon(Icons.warning_amber_rounded, color: Colors.orange),
            SizedBox(width: 8),
            Text('Restore Backup Database?'),
          ],
        ),
        content: const Text(
          'Restoring a backup will restore all your saved store products, bills, khata ledger, and wholesale records.\n\nAre you sure you want to proceed?',
          style: TextStyle(fontSize: 13, height: 1.4),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.orange.shade800),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Yes, Select File'),
          ),
        ],
      ),
    );

    if (confirm != true) return;

    setState(() {
      _isLoading = true;
      _statusMessage = 'Opening file picker (select file from Google Drive or device)...';
    });

    final res = await BackupService.pickAndRestoreBackupDetailed();

    if (mounted) {
      setState(() {
        _isLoading = false;
        _statusMessage = res.message;
      });

      if (res.success) {
        showDialog(
          context: context,
          builder: (ctx) => AlertDialog(
            icon: const Icon(Icons.check_circle, color: Colors.green, size: 48),
            title: const Text('🎉 Backup Restored Successfully!', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('All your store business data has been 100% restored accurately:', style: TextStyle(fontSize: 13)),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: Colors.green.shade50,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: Colors.green.shade200),
                  ),
                  child: Column(
                    children: [
                      _buildSummaryRow(Icons.inventory_2, 'Products Restored:', '${res.productsCount} items'),
                      const Divider(height: 12),
                      _buildSummaryRow(Icons.receipt_long, 'Customer Bills:', '${res.invoicesCount} bills'),
                      const Divider(height: 12),
                      _buildSummaryRow(Icons.menu_book, 'Khata Entries:', '${res.khataCount} entries'),
                      if (res.partiesCount > 0) ...[
                        const Divider(height: 12),
                        _buildSummaryRow(Icons.local_shipping, 'Wholesale Parties:', '${res.partiesCount} parties'),
                      ],
                    ],
                  ),
                ),
              ],
            ),
            actions: [
              FilledButton(
                style: FilledButton.styleFrom(backgroundColor: Colors.green.shade800),
                onPressed: () => Navigator.pop(ctx),
                child: const Text('OK, Got It!'),
              ),
            ],
          ),
        );
      } else if (res.message != 'No file was selected.') {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(res.message),
            backgroundColor: Colors.red.shade800,
          ),
        );
      }
    }
  }

  Widget _buildSummaryRow(IconData icon, String label, String value) {
    return Row(
      children: [
        Icon(icon, size: 18, color: Colors.teal.shade800),
        const SizedBox(width: 8),
        Expanded(child: Text(label, style: const TextStyle(fontSize: 12))),
        Text(value, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Colors.black87)),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Database Backup & Restore'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Security Info
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Colors.blue.shade50,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: Colors.blue.shade200),
            ),
            child: const Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.security, color: Colors.blue, size: 28),
                SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('100% Offline & Private Data', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                      SizedBox(height: 4),
                      Text(
                        'All product details, rates, barcodes, and ledger entries are stored securely on this phone. We recommend regular backups to Google Drive or WhatsApp.',
                        style: TextStyle(fontSize: 13, color: Colors.black87),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 24),

          // Universal Excel / CSV Data Freedom Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: Colors.teal.shade300)),
            color: Colors.teal.shade50.withOpacity(0.6),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.teal.shade100,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Icon(Icons.table_chart, color: Colors.teal.shade900, size: 22),
                      ),
                      const SizedBox(width: 10),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Export All Data to Excel (CSV)',
                              style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: Color(0xFF004D40)),
                            ),
                            Text(
                              'Zero Vendor Lock-in • 100% Data Ownership',
                              style: TextStyle(fontSize: 11, color: Colors.black54),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  const Text(
                    'Instantly download 3 universal Excel sheets: (1) Products & Stock with MRP/Cost, (2) Customer Khata Ledger, and (3) Complete Sales History. Easily open in MS Excel, Google Sheets, or import into Tally, Marg ERP, or Vyapar anytime!',
                    style: TextStyle(fontSize: 12, height: 1.3),
                  ),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                      icon: const Icon(Icons.file_download, size: 18),
                      label: const Text('Export 3 Excel Sheets (CSV)', style: TextStyle(fontWeight: FontWeight.bold)),
                      style: FilledButton.styleFrom(
                        backgroundColor: Colors.teal.shade800,
                        padding: const EdgeInsets.symmetric(vertical: 12),
                      ),
                      onPressed: _isLoading ? null : _handleExcelExport,
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Google Drive Cloud Backup Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            color: Colors.green.shade50.withOpacity(0.5),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.green.shade100,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: const Icon(Icons.add_to_drive, color: Colors.green, size: 24),
                      ),
                      const SizedBox(width: 10),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Save Full Backup to Google Drive',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Colors.green),
                            ),
                            Text(
                              'Direct Google Drive App • Zero Auth ID • 100% Free',
                              style: TextStyle(fontSize: 11, color: Colors.black54),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'Ye button dabate hi aapka Google Drive app open ho jayega. Wahan apna Google Account (Gmail) aur folder select karke "Save" dabayein. Aapka pura 1,500+ records ka database safe ho jayega.',
                    style: TextStyle(fontSize: 12, height: 1.3),
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          icon: const Icon(Icons.cloud_upload, size: 18),
                          label: const Text('🚀 Open Google Drive App & Save', style: TextStyle(fontWeight: FontWeight.bold)),
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.green.shade800,
                            padding: const EdgeInsets.symmetric(vertical: 12),
                          ),
                          onPressed: _isLoading ? null : _handleGoogleDriveBackup,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Local Phone Storage Backup Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            color: Colors.blue.shade50.withOpacity(0.5),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: Colors.blue.shade100,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: const Icon(Icons.folder_copy, color: Colors.blue, size: 24),
                      ),
                      const SizedBox(width: 10),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Save Local Backup (Phone Storage)',
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold, color: Colors.blue),
                            ),
                            Text(
                              '100% Offline • Saved in Phone Downloads Folder',
                              style: TextStyle(fontSize: 11, color: Colors.black54),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  const Text(
                    'Ye backup bina internet ke direct aapke phone ki internal memory (Downloads folder) me save hota hai. Kabhi bhi offline restore karne ke liye use karein.',
                    style: TextStyle(fontSize: 12, height: 1.3),
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(
                        child: FilledButton.icon(
                          icon: const Icon(Icons.save_alt, size: 18),
                          label: const Text('💾 Save to Phone Downloads / Storage', style: TextStyle(fontWeight: FontWeight.bold)),
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.blue.shade800,
                            padding: const EdgeInsets.symmetric(vertical: 12),
                          ),
                          onPressed: _isLoading ? null : _handleLocalBackup,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Export Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.share, color: Colors.teal),
                      SizedBox(width: 8),
                      Text('Send Backup via WhatsApp / Email', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text('Send the backup file directly to your WhatsApp chat, computer, or email.'),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    icon: const Icon(Icons.share_outlined),
                    label: const Text('Share to WhatsApp / Email'),
                    style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade700),
                    onPressed: _isLoading ? null : _handleExport,
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),

          // Restore Card
          Card(
            elevation: 2,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Row(
                    children: [
                      Icon(Icons.restore, color: Colors.orange),
                      SizedBox(width: 8),
                      Text('Restore from Google Drive / Storage', style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const Text('Pick your backup file from Google Drive (select Drive in sidebar drawer) or phone storage to restore all items, bills, and khata.'),
                  const SizedBox(height: 14),
                  FilledButton.tonalIcon(
                    icon: const Icon(Icons.file_open),
                    label: const Text('Select File from Google Drive / Device'),
                    onPressed: _isLoading ? null : _handleRestore,
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),

          // Status message
          if (_isLoading)
            const Center(child: CircularProgressIndicator())
          else if (_statusMessage != null)
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.grey.shade100,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                _statusMessage!,
                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                textAlign: TextAlign.center,
              ),
            ),
        ],
      ),
    );
  }
}
