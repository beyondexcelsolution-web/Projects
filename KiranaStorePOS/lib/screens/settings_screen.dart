import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:share_plus/share_plus.dart';
import '../database/db_helper.dart';
import '../models/staff_user.dart';
import '../services/scanner_feedback_service.dart';
import '../services/auth_service.dart';
import '../services/cloud_sync_service.dart';
import '../services/device_pairing_service.dart';
import '../services/p2p_sync_service.dart';
import '../services/firebase_sync_service.dart';
import '../services/backup_service.dart';
import '../services/bluetooth_printer_service.dart';
import '../services/pc_print_bridge_service.dart';
import '../services/app_update_service.dart';
import '../widgets/bluetooth_printer_picker.dart';
import '../widgets/pc_printer_dialog.dart';
import 'backup_screen.dart';
import 'app_update_screen.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final _formKey = GlobalKey<FormState>();

  late TextEditingController _nameController;
  late TextEditingController _phoneController;
  late TextEditingController _addressController;
  late TextEditingController _upiController;
  bool _isLoading = true;

  String _googleEmail = 'kiranastore@gmail.com';
  String _lastUpload = 'Never';
  String _lastDownload = 'Never';

  String _adminUser = 'admin';
  String _adminPass = 'admin123';
  List<StaffUser> _staffList = [];

  BtPrinterDevice? _billPrinter;
  String _billPaperMm = '58';
  BtPrinterDevice? _barcodePrinter;
  String _barcodeMode = 'TSPL_50X30';
  PcBridgeConfig? _pcConfig;
  bool _isTestingPrinter = false;
  String _appVersionLabel = 'v1.4.0';

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController();
    _phoneController = TextEditingController();
    _addressController = TextEditingController();
    _upiController = TextEditingController();
    _loadSettings();
  }

  @override
  void dispose() {
    _nameController.dispose();
    _phoneController.dispose();
    _addressController.dispose();
    _upiController.dispose();
    super.dispose();
  }

  Future<void> _loadSettings() async {
    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    final phone = await DatabaseHelper.instance.getSetting('store_phone', defaultValue: '9876543210');
    final address = await DatabaseHelper.instance.getSetting('store_address', defaultValue: 'Main Market, City');
    final upi = await DatabaseHelper.instance.getSetting('upi_id', defaultValue: 'kirana@upi');
    final email = await CloudSyncService.getConnectedAccount();
    final lastUp = await CloudSyncService.getLastUploadTime();
    final lastDown = await CloudSyncService.getLastDownloadTime();
    final creds = await AuthService.getCredentialDetails();
    final staff = await DatabaseHelper.instance.getAllStaff();
    final billPrinter = await BluetoothPrinterService.getSavedBillPrinter();
    final billPaperMm = await BluetoothPrinterService.getBillPaperMm();
    final barcodePrinter = await BluetoothPrinterService.getSavedBarcodePrinter();
    final barcodeMode = await BluetoothPrinterService.getBarcodeMode();
    final pcConfig = await PcPrintBridgeService.getSavedConfig();
    final installedVer = await AppUpdateService.getInstalledVersion();

    if (mounted) {
      setState(() {
        _nameController.text = name;
        _phoneController.text = phone;
        _addressController.text = address;
        _upiController.text = upi;
        _googleEmail = email;
        _lastUpload = lastUp;
        _lastDownload = lastDown;
        _adminUser = creds['adminUser'] ?? 'admin';
        _adminPass = creds['adminPass'] ?? 'admin123';
        _staffList = staff;
        _billPrinter = billPrinter;
        _billPaperMm = billPaperMm;
        _barcodePrinter = barcodePrinter;
        _barcodeMode = barcodeMode;
        _pcConfig = pcConfig;
        _appVersionLabel = 'v${installedVer.versionName}';
        _isLoading = false;
      });
    }
  }

  void _showShareInstallAppDialog() {
    const apkUrl =
        'https://raw.githubusercontent.com/beyondexcelsolution-web/Projects/main/KiranaStorePOS/installer_output/KiranaStore_Demo.apk';
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: const Row(
          children: [
            Icon(Icons.install_mobile, color: Colors.deepPurple),
            SizedBox(width: 8),
            Expanded(
              child: Text(
                'Install on Staff / Other Phone',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
              ),
            ),
          ],
        ),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Phone-to-phone "Share App" ki jagah employee ke camera se ye QR scan karwayein ya WhatsApp link bhejein:',
                style: TextStyle(fontSize: 12, color: Colors.black87),
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 12),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: Colors.deepPurple.shade200),
                ),
                child: QrImageView(
                  data: apkUrl,
                  version: QrVersions.auto,
                  size: 170,
                ),
              ),
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.amber.shade50,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.amber.shade200),
                ),
                child: const Text(
                  'Install Steps (Employee Phone):\n'
                  '1. Purana Kirana POS app ho to pehle Uninstall karein.\n'
                  '2. Download karke Open karein -> "Allow from this source" ON karein.\n'
                  '3. Play Protect dikhe to "More details -> Install anyway" dabayein.',
                  style: TextStyle(fontSize: 11, color: Colors.black87, height: 1.35),
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Close'),
          ),
          FilledButton.icon(
            style: FilledButton.styleFrom(backgroundColor: Colors.green.shade700),
            icon: const Icon(Icons.share, size: 17),
            label: const Text('WhatsApp Link'),
            onPressed: () {
              Share.share(
                'Kirana Store POS App Download Link:\n$apkUrl\n\nInstall Steps:\n1. Agar purani app hai to uninstall karein\n2. Download karke "Allow unknown apps" ON karein\n3. Play Protect dikhe to "More details -> Install anyway" dabayein.',
                subject: 'Kirana Store POS App Download',
              );
            },
          ),
        ],
      ),
    );
  }

  void _showEditGoogleAccountDialog() {
    final emailCtrl = TextEditingController(text: _googleEmail);
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Row(
          children: [
            Icon(Icons.add_to_drive, color: Colors.green),
            SizedBox(width: 8),
            Text('Connect Google Drive', style: TextStyle(fontSize: 16)),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Enter your Gmail / Google Account to connect Google Drive for inventory backup & staff sync:',
              style: TextStyle(fontSize: 12),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: emailCtrl,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(
                labelText: 'Google Account / Gmail',
                hintText: 'e.g. kiranastore@gmail.com',
                prefixIcon: Icon(Icons.email, color: Colors.green),
                border: OutlineInputBorder(),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
            onPressed: () async {
              final newEmail = emailCtrl.text.trim();
              if (newEmail.isNotEmpty) {
                await CloudSyncService.setConnectedAccount(newEmail);
                if (!mounted || !ctx.mounted) return;
                Navigator.pop(ctx);
                _loadSettings();
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(
                    content: Text('✓ Connected to Google Drive ($newEmail)'),
                    backgroundColor: Colors.green,
                  ),
                );
              }
            },
            child: const Text('Save Account'),
          ),
        ],
      ),
    );
  }

  void _showChangeOwnerDialog() {
    final userCtrl = TextEditingController(text: _adminUser);
    final passCtrl = TextEditingController(text: _adminPass);

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Row(
          children: [
            Icon(Icons.shield, color: Colors.teal),
            SizedBox(width: 8),
            Text('Edit Owner / Admin Login', style: TextStyle(fontSize: 16)),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: userCtrl,
              decoration: const InputDecoration(labelText: 'Admin Username', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: passCtrl,
              decoration: const InputDecoration(labelText: 'Admin Password', border: OutlineInputBorder()),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.teal.shade800),
            onPressed: () async {
              final u = userCtrl.text.trim();
              final p = passCtrl.text.trim();
              if (u.isEmpty || p.isEmpty) return;

              await AuthService.updateAdminCredentials(u, p);

              if (!mounted || !ctx.mounted) return;
              Navigator.pop(ctx);
              _loadSettings();
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(
                  content: Text('Owner credentials updated successfully!'),
                  backgroundColor: Colors.green,
                ),
              );
            },
            child: const Text('Save Owner Login'),
          ),
        ],
      ),
    );
  }

  void _showAddEditStaffDialog([StaffUser? staff]) {
    final isEditing = staff != null;
    final nameCtrl = TextEditingController(text: staff?.name ?? '');
    final userCtrl = TextEditingController(text: staff?.username ?? '');
    final passCtrl = TextEditingController(text: staff?.password ?? (isEditing ? '' : '1234'));
    final phoneCtrl = TextEditingController(text: staff?.phone ?? '');
    bool isActive = staff?.isActive ?? true;
    bool canBill = staff?.canBill ?? true;
    bool canViewInventory = staff?.canViewInventory ?? false;
    bool canGiveCredit = staff?.canGiveCredit ?? false;
    bool canViewReports = staff?.canViewReports ?? false;
    bool canInwardStock = staff?.canInwardStock ?? false;
    String? dialogError;
    bool isSaving = false;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (dialogContext, setDialogState) => AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          title: Row(
            children: [
              Icon(isEditing ? Icons.edit : Icons.person_add, color: Colors.orange.shade800),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  isEditing ? 'Edit Staff Member' : 'Add New Staff / Employee',
                  style: const TextStyle(fontSize: 16),
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Staff can operate counter billing on their phone or a counter mobile without accessing your personal Google account.',
                  style: TextStyle(fontSize: 11, color: Colors.black54),
                ),
                if (dialogError != null) ...[
                  const SizedBox(height: 10),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: Colors.red.shade50,
                      borderRadius: BorderRadius.circular(8),
                      border: Border.all(color: Colors.red.shade300),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(Icons.error_outline, color: Colors.red, size: 18),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            dialogError!,
                            style: const TextStyle(fontSize: 11.5, color: Colors.red, fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Staff Name (e.g. Ramesh Kumar)', prefixIcon: Icon(Icons.badge)),
                  onChanged: (_) {
                    if (dialogError != null) setDialogState(() => dialogError = null);
                  },
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: userCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Login Username (Unique, e.g. ramesh2)',
                    helperText: 'Har staff ka alag username hona chahiye (khali chhodne par auto-banega)',
                    helperMaxLines: 2,
                    prefixIcon: Icon(Icons.person),
                  ),
                  onChanged: (_) {
                    if (dialogError != null) setDialogState(() => dialogError = null);
                  },
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: passCtrl,
                  decoration: const InputDecoration(labelText: 'Login Password (e.g. 1234)', prefixIcon: Icon(Icons.lock)),
                  onChanged: (_) {
                    if (dialogError != null) setDialogState(() => dialogError = null);
                  },
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: phoneCtrl,
                  keyboardType: TextInputType.phone,
                  decoration: const InputDecoration(labelText: 'Mobile Phone (Optional)', prefixIcon: Icon(Icons.phone)),
                ),
                const SizedBox(height: 8),
                if (isEditing)
                  SwitchListTile(
                    title: const Text('Account Active', style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold)),
                    subtitle: Text(isActive ? 'Staff can operate' : 'Access disabled', style: const TextStyle(fontSize: 11)),
                    value: isActive,
                    onChanged: (v) => setDialogState(() => isActive = v),
                    contentPadding: EdgeInsets.zero,
                  ),
                const SizedBox(height: 8),
                const Divider(),
                const Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                    'Staff Feature Permissions:',
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: Colors.blueGrey),
                  ),
                ),
                const SizedBox(height: 4),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('🛒 Counter Billing', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  subtitle: const Text('Allow scanning & issuing sales receipts', style: TextStyle(fontSize: 10)),
                  value: canBill,
                  onChanged: (v) => setDialogState(() => canBill = v ?? true),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('📦 View Stock & Inventory', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  subtitle: const Text('Allow checking product list & available quantity', style: TextStyle(fontSize: 10)),
                  value: canViewInventory,
                  onChanged: (v) => setDialogState(() => canViewInventory = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('📒 Allow Credit / Khata Bills', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  subtitle: const Text('Allow giving items on udhaar to customers', style: TextStyle(fontSize: 10)),
                  value: canGiveCredit,
                  onChanged: (v) => setDialogState(() => canGiveCredit = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('📊 View Sales Reports', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  subtitle: const Text('Allow viewing daily turnover & profit reports', style: TextStyle(fontSize: 10)),
                  value: canViewReports,
                  onChanged: (v) => setDialogState(() => canViewReports = v ?? false),
                ),
                CheckboxListTile(
                  dense: true,
                  contentPadding: EdgeInsets.zero,
                  title: const Text('📥 Inward / Restock Stock', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                  subtitle: const Text('Allow staff to add incoming supplier quantities', style: TextStyle(fontSize: 10)),
                  value: canInwardStock,
                  onChanged: (v) => setDialogState(() => canInwardStock = v ?? false),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: isSaving ? null : () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            FilledButton(
              style: FilledButton.styleFrom(backgroundColor: Colors.orange.shade800),
              onPressed: isSaving
                  ? null
                  : () async {
                      final name = nameCtrl.text.trim();
                      String username = userCtrl.text.trim();
                      String password = passCtrl.text.trim();
                      final phone = phoneCtrl.text.trim();

                      if (name.isEmpty && username.isEmpty) {
                        setDialogState(() {
                          dialogError = 'Staff Name ya Username daalna zaroori hai!';
                        });
                        return;
                      }

                      // Auto-generate unique username from Staff Name if left blank
                      if (username.isEmpty) {
                        final base = name
                            .toLowerCase()
                            .replaceAll(RegExp(r'[^a-z0-9]'), '');
                        final prefix = base.isNotEmpty ? base : 'staff';
                        String candidate = prefix;
                        int suffix = 2;
                        while (await DatabaseHelper.instance.getStaffByUsername(candidate) != null) {
                          candidate = '$prefix$suffix';
                          suffix++;
                        }
                        username = candidate;
                      }

                      if (password.isEmpty) {
                        password = '1234';
                      }

                      setDialogState(() {
                        isSaving = true;
                        dialogError = null;
                      });

                      try {
                        if (isEditing) {
                          final updated = staff.copyWith(
                            name: name.isNotEmpty ? name : username,
                            username: username,
                            password: password,
                            phone: phone,
                            isActive: isActive,
                            canBill: canBill,
                            canViewInventory: canViewInventory,
                            canGiveCredit: canGiveCredit,
                            canViewReports: canViewReports,
                            canInwardStock: canInwardStock,
                          );
                          await DatabaseHelper.instance.updateStaff(updated);
                        } else {
                          final newStaff = StaffUser(
                            name: name.isNotEmpty ? name : username,
                            username: username,
                            password: password,
                            phone: phone,
                            isActive: true,
                            canBill: canBill,
                            canViewInventory: canViewInventory,
                            canGiveCredit: canGiveCredit,
                            canViewReports: canViewReports,
                            canInwardStock: canInwardStock,
                            createdAt: DateTime.now().toIso8601String(),
                          );
                          await DatabaseHelper.instance.insertStaff(newStaff);
                        }

                        if (!mounted || !ctx.mounted) return;
                        Navigator.pop(ctx);
                        await _loadSettings();
                        if (!mounted) return;
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text(
                              isEditing
                                  ? 'Staff updated successfully!'
                                  : 'New staff "${name.isNotEmpty ? name : username}" (User: $username) added!',
                            ),
                            backgroundColor: Colors.green,
                          ),
                        );
                      } on FormatException catch (e) {
                        setDialogState(() {
                          isSaving = false;
                          dialogError = e.message;
                        });
                      } catch (e) {
                        setDialogState(() {
                          isSaving = false;
                          dialogError = 'Staff save nahi ho paya: $e';
                        });
                      }
                    },
              child: isSaving
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                    )
                  : Text(isEditing ? 'Update Staff' : 'Add Staff'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _showPairingQrDialog(StaffUser staff) async {
    try {
      final pairingPayload = await DevicePairingService.generatePairingPayload(
        staff: staff,
        storeName: _nameController.text.trim().isNotEmpty ? _nameController.text.trim() : 'Kirana Store',
        storePhone: _phoneController.text.trim(),
      );

      if (!mounted) return;

      showDialog(
        context: context,
        builder: (ctx) => AlertDialog(
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          title: Row(
            children: [
              Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(color: Colors.teal.shade100, borderRadius: BorderRadius.circular(8)),
                child: const Icon(Icons.qr_code_2, color: Color(0xFF00796B), size: 24),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Pair ${staff.name}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    const Text('1-Time Device Setup QR', style: TextStyle(fontSize: 11, color: Colors.black54)),
                  ],
                ),
              ),
            ],
          ),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: Colors.blueGrey.shade50,
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: Colors.blueGrey.shade200),
                  ),
                  child: const Row(
                    children: [
                      Icon(Icons.check_circle_outline, color: Colors.teal, size: 18),
                      SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          'Counter phone will permanently bind to this staff role. Daily login not required!',
                          style: TextStyle(fontSize: 11, color: Colors.black87),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                Center(
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(color: Colors.grey.shade300, width: 2),
                      boxShadow: [
                        BoxShadow(color: Colors.black.withOpacity(0.08), blurRadius: 10, offset: const Offset(0, 4)),
                      ],
                    ),
                    child: QrImageView(
                      data: pairingPayload,
                      version: QrVersions.auto,
                      size: 200.0,
                      errorCorrectionLevel: QrErrorCorrectLevel.M,
                      errorStateBuilder: (cxt, err) {
                        return Container(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              const Icon(Icons.error_outline, color: Colors.red, size: 32),
                              const SizedBox(height: 6),
                              Text('Could not display QR: $err', style: const TextStyle(fontSize: 11, color: Colors.red), textAlign: TextAlign.center),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                ),
              const SizedBox(height: 12),
              Wrap(
                spacing: 4,
                runSpacing: 4,
                alignment: WrapAlignment.center,
                children: [
                  if (staff.canBill)
                    Chip(
                      label: const Text('Billing', style: TextStyle(fontSize: 10, color: Colors.teal)),
                      backgroundColor: Colors.teal.shade50,
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                    ),
                  if (staff.canViewInventory)
                    Chip(
                      label: const Text('Inventory', style: TextStyle(fontSize: 10, color: Colors.indigo)),
                      backgroundColor: Colors.indigo.shade50,
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                    ),
                  if (staff.canGiveCredit)
                    Chip(
                      label: const Text('Khata', style: TextStyle(fontSize: 10, color: Colors.brown)),
                      backgroundColor: Colors.brown.shade50,
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                    ),
                  if (staff.canViewReports)
                    Chip(
                      label: const Text('Reports', style: TextStyle(fontSize: 10, color: Colors.purple)),
                      backgroundColor: Colors.purple.shade50,
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                    ),
                  if (staff.canInwardStock)
                    Chip(
                      label: const Text('Inward', style: TextStyle(fontSize: 10, color: Colors.green)),
                      backgroundColor: Colors.green.shade50,
                      visualDensity: VisualDensity.compact,
                      padding: EdgeInsets.zero,
                    ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                'Open Kirana Store App on Counter Mobile > Tap "Pair Counter Device" > Scan this code.',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 11, color: Colors.grey.shade700),
              ),
            ],
          ),
        ),
        actions: [
          TextButton.icon(
            icon: const Icon(Icons.copy, size: 16),
            label: const Text('Copy Code'),
            onPressed: () {
              Clipboard.setData(ClipboardData(text: pairingPayload));
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Pairing code copied to clipboard!'), duration: Duration(seconds: 2)),
              );
            },
          ),
          OutlinedButton.icon(
            icon: const Icon(Icons.send_to_mobile, size: 16),
            label: const Text('Send Stock File'),
            onPressed: () async {
              await P2PSyncService.exportCatalogToShareFile();
            },
          ),
          FilledButton.icon(
            style: FilledButton.styleFrom(backgroundColor: const Color(0xFF00796B)),
            icon: const Icon(Icons.share, size: 16),
            label: const Text('Share Invite'),
            onPressed: () {
              Share.share(
                '🛒 Kirana Store POS Counter Setup Invite:\n'
                'Staff: ${staff.name}\n'
                'Store: ${_nameController.text.trim()}\n\n'
                'Pairing Code:\n$pairingPayload\n\n'
                'Open Kirana Store POS App -> Pair Counter Device -> Paste this code to pair!',
                subject: 'Kirana Store Counter Pairing Setup',
              );
            },
          ),
        ],
      ),
    );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Error generating QR: $e'), backgroundColor: Colors.red),
      );
    }
  }

  void _confirmDeleteStaff(StaffUser staff) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Delete Staff: ${staff.name}?'),
        content: Text('Are you sure you want to remove "${staff.name}" (${staff.username})? They will no longer be able to log in.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () async {
              if (staff.id != null) {
                await DatabaseHelper.instance.deleteStaff(staff.id!);
              }
              if (!mounted || !ctx.mounted) return;
              Navigator.pop(ctx);
              _loadSettings();
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Staff member deleted successfully.'), backgroundColor: Colors.red),
              );
            },
            child: const Text('Delete'),
          ),
        ],
      ),
    );
  }

  Future<void> _saveSettings() async {
    if (!_formKey.currentState!.validate()) return;

    await DatabaseHelper.instance.setSetting('store_name', _nameController.text.trim());
    await DatabaseHelper.instance.setSetting('store_phone', _phoneController.text.trim());
    await DatabaseHelper.instance.setSetting('store_address', _addressController.text.trim());
    await DatabaseHelper.instance.setSetting('upi_id', _upiController.text.trim());

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Store settings saved successfully!'), backgroundColor: Colors.green),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Store Settings'),
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : Form(
              key: _formKey,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  const Text(
                    'Store details printed on customer invoices and barcode stickers:',
                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _nameController,
                    decoration: const InputDecoration(
                      labelText: 'Store Name',
                      prefixIcon: Icon(Icons.store),
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) => (v == null || v.trim().isEmpty) ? 'Store name is required' : null,
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _phoneController,
                    decoration: const InputDecoration(
                      labelText: 'Phone / Mobile No.',
                      prefixIcon: Icon(Icons.phone),
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _addressController,
                    decoration: const InputDecoration(
                      labelText: 'Store Address',
                      prefixIcon: Icon(Icons.location_on),
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    controller: _upiController,
                    decoration: const InputDecoration(
                      labelText: 'UPI ID (For Dynamic Bill QR Payment, e.g. store@upi)',
                      prefixIcon: Icon(Icons.qr_code),
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 18),

                  // BARCODE SCANNER SOUND & VIBRATION TEST CARD
                  Card(
                    elevation: 1,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.teal.shade200),
                    ),
                    color: Colors.teal.shade50.withOpacity(0.4),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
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
                                child: Icon(Icons.volume_up, color: Colors.teal.shade900, size: 20),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Barcode Scanner Sound (POS)',
                                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                    ),
                                    Text(
                                      'Supermarket 2800Hz loud sharp beep & vibration',
                                      style: TextStyle(fontSize: 11, color: Colors.black54),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 10),
                          const Text(
                            'Plays sharp audio through phone speaker so both customer and shopkeeper hear item scan confirmation clearly.',
                            style: TextStyle(fontSize: 11, color: Colors.black87),
                          ),
                          const SizedBox(height: 10),
                          SizedBox(
                            width: double.infinity,
                            child: OutlinedButton.icon(
                              style: OutlinedButton.styleFrom(
                                foregroundColor: Colors.teal.shade800,
                                side: BorderSide(color: Colors.teal.shade600),
                                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                              ),
                              icon: const Icon(Icons.play_arrow, size: 18),
                              label: const Text('Test Loud Sharp Scanner Beep', style: TextStyle(fontWeight: FontWeight.bold)),
                              onPressed: () {
                                ScannerFeedbackService.playScanSuccess();
                                ScaffoldMessenger.of(context).showSnackBar(
                                  SnackBar(
                                    content: const Text('🔊 Sharp Barcode Beep Played at Full Volume!'),
                                    backgroundColor: Colors.teal.shade800,
                                    duration: const Duration(milliseconds: 1200),
                                  ),
                                );
                              },
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 18),

                  // BLUETOOTH THERMAL & BARCODE PRINTERS CARD
                  Card(
                    elevation: 1.5,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.indigo.shade200),
                    ),
                    color: Colors.indigo.shade50.withOpacity(0.35),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                padding: const EdgeInsets.all(8),
                                decoration: BoxDecoration(
                                  color: Colors.indigo.shade100,
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: Icon(Icons.bluetooth_connected, color: Colors.indigo.shade900, size: 22),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Bluetooth Printers (Bill & Barcode)',
                                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                    ),
                                    Text(
                                      'Direct 1-click printing — koi extra app nahi chahiye!',
                                      style: TextStyle(fontSize: 11, color: Colors.black54),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const Divider(height: 20),

                          // 1. Bill Printer Row
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                color: _billPrinter != null ? Colors.green.shade300 : Colors.grey.shade300,
                              ),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Icon(
                                      Icons.receipt_long,
                                      size: 18,
                                      color: _billPrinter != null ? Colors.green.shade800 : Colors.grey.shade700,
                                    ),
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            'Thermal Bill Printer (${_billPaperMm}mm)',
                                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5),
                                          ),
                                          Text(
                                            _billPrinter != null
                                                ? '${_billPrinter!.name} (${_billPrinter!.address})'
                                                : 'Not connected — PDF print chalega',
                                            style: TextStyle(
                                              fontSize: 11,
                                              color: _billPrinter != null ? Colors.green.shade800 : Colors.black54,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 8),
                                Row(
                                  children: [
                                    Expanded(
                                      child: FilledButton.icon(
                                        style: FilledButton.styleFrom(
                                          backgroundColor: Colors.teal.shade800,
                                          visualDensity: VisualDensity.compact,
                                        ),
                                        icon: const Icon(Icons.bluetooth, size: 15),
                                        label: Text(
                                          _billPrinter == null ? 'Connect Bill Printer' : 'Change Printer',
                                          style: const TextStyle(fontSize: 11.5),
                                        ),
                                        onPressed: () async {
                                          final changed = await showBluetoothPrinterPicker(
                                            context,
                                            role: PrinterTargetRole.bill,
                                          );
                                          if (changed && mounted) {
                                            await _loadSettings();
                                          }
                                        },
                                      ),
                                    ),
                                    if (_billPrinter != null) ...[
                                      const SizedBox(width: 8),
                                      OutlinedButton.icon(
                                        style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                                        icon: const Icon(Icons.print, size: 15),
                                        label: const Text('Test Bill', style: TextStyle(fontSize: 11.5)),
                                        onPressed: _isTestingPrinter
                                            ? null
                                            : () async {
                                                setState(() => _isTestingPrinter = true);
                                                final messenger = ScaffoldMessenger.of(context);
                                                final res = await BluetoothPrinterService.testPrintBillPrinter();
                                                if (mounted) setState(() => _isTestingPrinter = false);
                                                messenger.showSnackBar(
                                                  SnackBar(
                                                    content: Text(res.message),
                                                    backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
                                                  ),
                                                );
                                              },
                                      ),
                                    ],
                                  ],
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 10),

                          // 2. Barcode Sticker Printer Row
                          Container(
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(
                                color: _barcodePrinter != null ? Colors.indigo.shade300 : Colors.grey.shade300,
                              ),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Icon(
                                      Icons.qr_code_2,
                                      size: 18,
                                      color: _barcodePrinter != null ? Colors.indigo.shade800 : Colors.grey.shade700,
                                    ),
                                    const SizedBox(width: 8),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text(
                                            'Barcode Label Printer ($_barcodeMode)',
                                            style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12.5),
                                          ),
                                          Text(
                                            _barcodePrinter != null
                                                ? '${_barcodePrinter!.name} (${_barcodePrinter!.address})'
                                                : 'Not connected — PDF label chalega',
                                            style: TextStyle(
                                              fontSize: 11,
                                              color: _barcodePrinter != null ? Colors.indigo.shade800 : Colors.black54,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 8),
                                Row(
                                  children: [
                                    Expanded(
                                      child: FilledButton.icon(
                                        style: FilledButton.styleFrom(
                                          backgroundColor: Colors.indigo.shade700,
                                          visualDensity: VisualDensity.compact,
                                        ),
                                        icon: const Icon(Icons.bluetooth, size: 15),
                                        label: Text(
                                          _barcodePrinter == null ? 'Connect Barcode Printer' : 'Change Printer',
                                          style: const TextStyle(fontSize: 11.5),
                                        ),
                                        onPressed: () async {
                                          final changed = await showBluetoothPrinterPicker(
                                            context,
                                            role: PrinterTargetRole.barcode,
                                          );
                                          if (changed && mounted) {
                                            await _loadSettings();
                                          }
                                        },
                                      ),
                                    ),
                                    if (_barcodePrinter != null) ...[
                                      const SizedBox(width: 8),
                                      OutlinedButton.icon(
                                        style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                                        icon: const Icon(Icons.print, size: 15),
                                        label: const Text('Test Label', style: TextStyle(fontSize: 11.5)),
                                        onPressed: _isTestingPrinter
                                            ? null
                                            : () async {
                                                setState(() => _isTestingPrinter = true);
                                                final messenger = ScaffoldMessenger.of(context);
                                                final res = await BluetoothPrinterService.testPrintBarcodePrinter();
                                                if (mounted) setState(() => _isTestingPrinter = false);
                                                messenger.showSnackBar(
                                                  SnackBar(
                                                    content: Text(res.message),
                                                    backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
                                                  ),
                                                );
                                              },
                                      ),
                                    ],
                                  ],
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 18),

                  // COMPUTER / PC PRINTER BRIDGE CARD (USB / Bluetooth Dongle on PC)
                  Card(
                    elevation: 1.5,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(
                        color: (_pcConfig?.isConfigured ?? false) ? Colors.teal.shade300 : Colors.blueGrey.shade200,
                      ),
                    ),
                    color: Colors.teal.shade50.withOpacity(0.35),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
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
                                child: Icon(Icons.computer, color: Colors.teal.shade900, size: 22),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Text(
                                      'Computer / PC Printers (USB / Dongle)',
                                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                    ),
                                    Text(
                                      (_pcConfig?.isConfigured ?? false)
                                          ? 'Connected: ${_pcConfig!.ip}:${_pcConfig!.port}'
                                          : 'PC se USB ya Bluetooth Dongle printers chalane ke liye',
                                      style: TextStyle(
                                        fontSize: 11,
                                        color: (_pcConfig?.isConfigured ?? false) ? Colors.teal.shade800 : Colors.black54,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const Divider(height: 20),
                          if (_pcConfig?.isConfigured ?? false) ...[
                            Container(
                              padding: const EdgeInsets.all(10),
                              decoration: BoxDecoration(
                                color: Colors.white,
                                borderRadius: BorderRadius.circular(10),
                                border: Border.all(color: Colors.teal.shade200),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Icon(Icons.receipt_long, size: 16, color: Colors.teal.shade800),
                                      const SizedBox(width: 6),
                                      Expanded(
                                        child: Text(
                                          'PC Bill: ${_pcConfig!.billPrinter.isEmpty ? "Not selected" : _pcConfig!.billPrinter} (${_pcConfig!.paperMm}mm)',
                                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                                        ),
                                      ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: _pcConfig!.isBillActive ? Colors.green.shade100 : Colors.grey.shade200,
                                          borderRadius: BorderRadius.circular(6),
                                        ),
                                        child: Text(
                                          _pcConfig!.isBillActive ? 'ACTIVE (PC)' : 'BLUETOOTH',
                                          style: TextStyle(
                                            fontSize: 9.5,
                                            fontWeight: FontWeight.bold,
                                            color: _pcConfig!.isBillActive ? Colors.green.shade900 : Colors.black54,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 6),
                                  Row(
                                    children: [
                                      Icon(Icons.qr_code_2, size: 16, color: Colors.indigo.shade800),
                                      const SizedBox(width: 6),
                                      Expanded(
                                        child: Text(
                                          'PC Barcode: ${_pcConfig!.barcodePrinter.isEmpty ? "Not selected" : _pcConfig!.barcodePrinter}',
                                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600),
                                        ),
                                      ),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                        decoration: BoxDecoration(
                                          color: _pcConfig!.isBarcodeActive ? Colors.green.shade100 : Colors.grey.shade200,
                                          borderRadius: BorderRadius.circular(6),
                                        ),
                                        child: Text(
                                          _pcConfig!.isBarcodeActive ? 'ACTIVE (PC)' : 'BLUETOOTH',
                                          style: TextStyle(
                                            fontSize: 9.5,
                                            fontWeight: FontWeight.bold,
                                            color: _pcConfig!.isBarcodeActive ? Colors.green.shade900 : Colors.black54,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                  if (_billPrinter != null || _barcodePrinter != null) ...[
                                    const SizedBox(height: 8),
                                    Row(
                                      children: [
                                        if (_billPrinter != null)
                                          Expanded(
                                            child: OutlinedButton(
                                              style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                                              onPressed: () async {
                                                await PcPrintBridgeService.setBillPrintMode(
                                                  _pcConfig!.isBillActive ? 'BLUETOOTH' : 'PC',
                                                );
                                                await _loadSettings();
                                              },
                                              child: Text(
                                                _pcConfig!.isBillActive ? 'Bill: Use Bluetooth' : 'Bill: Use PC',
                                                style: const TextStyle(fontSize: 11),
                                              ),
                                            ),
                                          ),
                                        if (_billPrinter != null && _barcodePrinter != null) const SizedBox(width: 8),
                                        if (_barcodePrinter != null)
                                          Expanded(
                                            child: OutlinedButton(
                                              style: OutlinedButton.styleFrom(visualDensity: VisualDensity.compact),
                                              onPressed: () async {
                                                await PcPrintBridgeService.setBarcodePrintMode(
                                                  _pcConfig!.isBarcodeActive ? 'BLUETOOTH' : 'PC',
                                                );
                                                await _loadSettings();
                                              },
                                              child: Text(
                                                _pcConfig!.isBarcodeActive ? 'Barcode: Use BT' : 'Barcode: Use PC',
                                                style: const TextStyle(fontSize: 11),
                                              ),
                                            ),
                                          ),
                                      ],
                                    ),
                                  ],
                                ],
                              ),
                            ),
                            const SizedBox(height: 10),
                          ],
                          SizedBox(
                            width: double.infinity,
                            child: FilledButton.icon(
                              style: FilledButton.styleFrom(
                                backgroundColor: Colors.teal.shade800,
                                visualDensity: VisualDensity.compact,
                              ),
                              icon: const Icon(Icons.qr_code_scanner, size: 17),
                              label: Text(
                                (_pcConfig?.isConfigured ?? false)
                                    ? 'Manage / Reconnect PC Printer (QR / IP)'
                                    : 'Connect PC Printer via Wi-Fi (QR / IP)',
                                style: const TextStyle(fontSize: 12),
                              ),
                              onPressed: () async {
                                final changed = await showPcPrinterSetupDialog(context);
                                if (changed && mounted) {
                                  await _loadSettings();
                                }
                              },
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 18),

                  // LOGIN ACCOUNTS & MULTI-STAFF MANAGEMENT CARD
                  Card(
                    elevation: 1,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.blueGrey.shade200),
                    ),
                    color: Colors.white,
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Container(
                                padding: const EdgeInsets.all(8),
                                decoration: BoxDecoration(
                                  color: Colors.blueGrey.shade100,
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: const Icon(Icons.manage_accounts, color: Colors.blueGrey, size: 20),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Login Credentials & Staff Accounts',
                                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                                    ),
                                    Text(
                                      'Owner (Admin) & Multi-Staff Employee Accounts',
                                      style: TextStyle(fontSize: 11, color: Colors.black54),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const Divider(height: 20),

                          // Owner Row
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const CircleAvatar(
                              backgroundColor: Color(0xFF00796B),
                              radius: 18,
                              child: Icon(Icons.shield, color: Colors.white, size: 18),
                            ),
                            title: const Text('Owner / Admin (Full Store Access)', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13)),
                            subtitle: Text('User: $_adminUser | Pass: ••••••••', style: const TextStyle(fontSize: 11)),
                            trailing: OutlinedButton(
                              onPressed: _showChangeOwnerDialog,
                              child: const Text('Change'),
                            ),
                          ),
                          const Divider(height: 16),

                          // Multi-Staff Section Header
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Active Staff / Employees (${_staffList.length})',
                                    style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.orange),
                                  ),
                                  const Text(
                                    'Staff members for billing counters',
                                    style: TextStyle(fontSize: 10, color: Colors.grey),
                                  ),
                                ],
                              ),
                              Row(
                                children: [
                                  OutlinedButton.icon(
                                    style: OutlinedButton.styleFrom(
                                      visualDensity: VisualDensity.compact,
                                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                                    ),
                                    icon: const Icon(Icons.share, size: 14),
                                    label: const Text('Share Stock', style: TextStyle(fontSize: 11)),
                                    onPressed: () => P2PSyncService.exportCatalogToShareFile(),
                                  ),
                                  const SizedBox(width: 6),
                                  FilledButton.icon(
                                    style: FilledButton.styleFrom(
                                      backgroundColor: Colors.orange.shade800,
                                      visualDensity: VisualDensity.compact,
                                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                                    ),
                                    icon: const Icon(Icons.add, size: 15),
                                    label: const Text('Add Staff', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                                    onPressed: () => _showAddEditStaffDialog(),
                                  ),
                                ],
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),

                          // Staff List
                          if (_staffList.isEmpty)
                            Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: Colors.grey.shade50,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: Colors.grey.shade200),
                              ),
                              child: const Text(
                                'No staff accounts added yet. Tap "+ Add Staff" to add cashiers.',
                                style: TextStyle(fontSize: 11, color: Colors.grey),
                              ),
                            )
                          else
                            ListView.separated(
                              shrinkWrap: true,
                              physics: const NeverScrollableScrollPhysics(),
                              itemCount: _staffList.length,
                              separatorBuilder: (_, __) => const Divider(height: 8),
                              itemBuilder: (ctx, i) {
                                final staff = _staffList[i];
                                return Container(
                                  decoration: BoxDecoration(
                                    color: staff.isActive ? Colors.orange.shade50.withOpacity(0.3) : Colors.grey.shade100,
                                    borderRadius: BorderRadius.circular(8),
                                  ),
                                  child: ListTile(
                                    contentPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
                                    leading: CircleAvatar(
                                      backgroundColor: staff.isActive ? Colors.orange.shade800 : Colors.grey,
                                      radius: 16,
                                      child: Text(
                                        staff.name.isNotEmpty ? staff.name[0].toUpperCase() : 'S',
                                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 12),
                                      ),
                                    ),
                                    title: Row(
                                      children: [
                                        Text(staff.name, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12)),
                                        if (!staff.isActive) ...[
                                          const SizedBox(width: 6),
                                          Container(
                                            padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                            decoration: BoxDecoration(color: Colors.red.shade100, borderRadius: BorderRadius.circular(4)),
                                            child: const Text('Disabled', style: TextStyle(fontSize: 9, color: Colors.red, fontWeight: FontWeight.bold)),
                                          ),
                                        ],
                                      ],
                                    ),
                                    subtitle: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          'User: ${staff.username} • Pass: •••••••• ${staff.phone.isNotEmpty ? "• Ph: ${staff.phone}" : ""}',
                                          style: const TextStyle(fontSize: 10, color: Colors.black54),
                                        ),
                                        const SizedBox(height: 2),
                                        Wrap(
                                          spacing: 3,
                                          children: [
                                            if (staff.canBill)
                                              Container(
                                                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                                decoration: BoxDecoration(color: Colors.teal.shade50, borderRadius: BorderRadius.circular(3), border: Border.all(color: Colors.teal.shade200)),
                                                child: const Text('🛒 Billing', style: TextStyle(fontSize: 9, color: Colors.teal, fontWeight: FontWeight.bold)),
                                              ),
                                            if (staff.canViewInventory)
                                              Container(
                                                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                                decoration: BoxDecoration(color: Colors.indigo.shade50, borderRadius: BorderRadius.circular(3), border: Border.all(color: Colors.indigo.shade200)),
                                                child: const Text('📦 Stock', style: TextStyle(fontSize: 9, color: Colors.indigo, fontWeight: FontWeight.bold)),
                                              ),
                                            if (staff.canGiveCredit)
                                              Container(
                                                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                                decoration: BoxDecoration(color: Colors.brown.shade50, borderRadius: BorderRadius.circular(3), border: Border.all(color: Colors.brown.shade200)),
                                                child: const Text('📒 Khata', style: TextStyle(fontSize: 9, color: Colors.brown, fontWeight: FontWeight.bold)),
                                              ),
                                            if (staff.canViewReports)
                                              Container(
                                                padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
                                                decoration: BoxDecoration(color: Colors.purple.shade50, borderRadius: BorderRadius.circular(3), border: Border.all(color: Colors.purple.shade200)),
                                                child: const Text('📊 Reports', style: TextStyle(fontSize: 9, color: Colors.purple, fontWeight: FontWeight.bold)),
                                              ),
                                          ],
                                        ),
                                      ],
                                    ),
                                    trailing: Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        IconButton(
                                          icon: const Icon(Icons.qr_code_2, size: 22, color: Color(0xFF00796B)),
                                          visualDensity: VisualDensity.compact,
                                          tooltip: 'Show Pairing QR',
                                          onPressed: () => _showPairingQrDialog(staff),
                                        ),
                                        IconButton(
                                          icon: const Icon(Icons.edit, size: 18, color: Colors.blueGrey),
                                          visualDensity: VisualDensity.compact,
                                          tooltip: 'Edit Staff',
                                          onPressed: () => _showAddEditStaffDialog(staff),
                                        ),
                                        IconButton(
                                          icon: const Icon(Icons.delete_outline, size: 18, color: Colors.red),
                                          visualDensity: VisualDensity.compact,
                                          tooltip: 'Delete Staff',
                                          onPressed: () => _confirmDeleteStaff(staff),
                                        ),
                                      ],
                                    ),
                                  ),
                                );
                              },
                            ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 18),

                  // GOOGLE DRIVE SYNC CARD (100% FREE FOREVER • ZERO TECHNICAL SETUP)
                  Card(
                    elevation: 1,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.green.shade300),
                    ),
                    color: Colors.green.shade50.withOpacity(0.4),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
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
                                child: const Icon(Icons.add_to_drive, color: Colors.green, size: 22),
                              ),
                              const SizedBox(width: 10),
                              const Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      'Google Drive Backup & Cloud Sync (100% Free)',
                                      style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Color(0xFF00796B)),
                                    ),
                                    Text(
                                      '1-Tap Save to Google Drive • 100% Data Safety • Counter Staff Sync',
                                      style: TextStyle(fontSize: 11, color: Colors.black54),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          // Connected Account Status Box
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(8),
                              border: Border.all(color: Colors.green.shade200),
                            ),
                            child: Row(
                              children: [
                                const Icon(Icons.check_circle, color: Colors.green, size: 20),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      const Text(
                                        'Connected Google Drive Account',
                                        style: TextStyle(fontSize: 10, color: Colors.black54),
                                      ),
                                      Text(
                                        _googleEmail,
                                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.black87),
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                    ],
                                  ),
                                ),
                                OutlinedButton(
                                  style: OutlinedButton.styleFrom(
                                    visualDensity: VisualDensity.compact,
                                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                  ),
                                  onPressed: _showEditGoogleAccountDialog,
                                  child: const Text('Change', style: TextStyle(fontSize: 12)),
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  'Owner Upload: $_lastUpload',
                                  style: const TextStyle(fontSize: 10, color: Colors.black54),
                                ),
                              ),
                              Expanded(
                                child: Text(
                                  'Staff Download: $_lastDownload',
                                  style: const TextStyle(fontSize: 10, color: Colors.black54),
                                  textAlign: TextAlign.end,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 12),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            children: [
                              FilledButton.icon(
                                style: FilledButton.styleFrom(
                                  backgroundColor: Colors.green.shade800,
                                  foregroundColor: Colors.white,
                                ),
                                icon: const Icon(Icons.add_to_drive, size: 16),
                                label: const Text('☁️ Save to Google Drive', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                                onPressed: () async {
                                  final messenger = ScaffoldMessenger.of(context);
                                  final res = await BackupService.saveToGoogleDrive();
                                  messenger.showSnackBar(
                                    SnackBar(
                                      content: Text(res.message),
                                      backgroundColor: res.success ? Colors.green.shade800 : Colors.red.shade800,
                                      duration: const Duration(seconds: 4),
                                    ),
                                  );
                                },
                              ),
                              OutlinedButton.icon(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: Colors.blue.shade900,
                                  side: BorderSide(color: Colors.blue.shade600),
                                ),
                                icon: const Icon(Icons.save_alt, size: 16),
                                label: const Text('💾 Save Local Backup', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                                onPressed: () async {
                                  final messenger = ScaffoldMessenger.of(context);
                                  final res = await BackupService.saveLocalBackup();
                                  messenger.showSnackBar(
                                    SnackBar(
                                      content: Text(res.message),
                                      backgroundColor: res.success ? Colors.blue.shade800 : Colors.red.shade800,
                                      duration: const Duration(seconds: 4),
                                    ),
                                  );
                                },
                              ),
                              OutlinedButton.icon(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: Colors.orange.shade900,
                                  side: BorderSide(color: Colors.orange.shade700),
                                ),
                                icon: const Icon(Icons.restore, size: 16),
                                label: const Text('📥 Restore from Google Drive', style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold)),
                                onPressed: () async {
                                  await Navigator.push(context, MaterialPageRoute(builder: (_) => const BackupScreen()));
                                  _loadSettings();
                                },
                              ),
                              OutlinedButton.icon(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: Colors.teal.shade900,
                                  side: BorderSide(color: Colors.teal.shade600),
                                ),
                                icon: const Icon(Icons.cloud_upload, size: 15),
                                label: const Text('🔥 Sync to Live Cloud (Owner)', style: TextStyle(fontSize: 11)),
                                onPressed: () async {
                                  final messenger = ScaffoldMessenger.of(context);
                                  final res = await FirebaseSyncService.uploadAllProductsToFirebase();
                                  if (!mounted) return;
                                  _loadSettings();
                                  messenger.showSnackBar(
                                    SnackBar(content: Text(res.message), backgroundColor: res.success ? Colors.teal : Colors.red),
                                  );
                                },
                              ),
                              OutlinedButton.icon(
                                style: OutlinedButton.styleFrom(
                                  foregroundColor: Colors.indigo.shade900,
                                  side: BorderSide(color: Colors.indigo.shade600),
                                ),
                                icon: const Icon(Icons.cloud_download, size: 15),
                                label: const Text('🔄 Sync from Live Cloud (Staff)', style: TextStyle(fontSize: 11)),
                                onPressed: () async {
                                  final messenger = ScaffoldMessenger.of(context);
                                  final res = await FirebaseSyncService.downloadAllProductsFromFirebase();
                                  if (!mounted) return;
                                  _loadSettings();
                                  messenger.showSnackBar(
                                    SnackBar(content: Text(res.message), backgroundColor: res.success ? Colors.teal : Colors.red),
                                  );
                                },
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 18),

                  // SHARE / INSTALL APP ON ANOTHER OR STAFF PHONE CARD
                  Card(
                    elevation: 1.5,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.deepPurple.shade200),
                    ),
                    color: Colors.deepPurple.shade50.withOpacity(0.35),
                    child: ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                      leading: CircleAvatar(
                        backgroundColor: Colors.deepPurple.shade700,
                        child: const Icon(Icons.qr_code_2, color: Colors.white),
                      ),
                      title: const Text(
                        'Install App on Staff / Another Phone',
                        style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5),
                      ),
                      subtitle: const Text(
                        'Direct QR & link se share karein (phone-to-phone "Share App" fail nahi hoga)',
                        style: TextStyle(fontSize: 11),
                      ),
                      trailing: FilledButton(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.deepPurple.shade700,
                          visualDensity: VisualDensity.compact,
                        ),
                        onPressed: _showShareInstallAppDialog,
                        child: const Text('Share App', style: TextStyle(fontSize: 11.5)),
                      ),
                      onTap: _showShareInstallAppDialog,
                    ),
                  ),

                  const SizedBox(height: 14),

                  // APP UPDATES CARD (1-CLICK CLOUD UPDATE WITHOUT DATA LOSS)
                  Card(
                    elevation: 1.5,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: BorderSide(color: Colors.teal.shade300),
                    ),
                    color: Colors.teal.shade50.withOpacity(0.35),
                    child: ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                      leading: CircleAvatar(
                        backgroundColor: Colors.teal.shade700,
                        child: const Icon(Icons.system_update_alt, color: Colors.white),
                      ),
                      title: Text(
                        'App Updates ($_appVersionLabel)',
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13.5),
                      ),
                      subtitle: const Text(
                        'Naye features aur bug fixes check & download karein (100% Data Safe)',
                        style: TextStyle(fontSize: 11),
                      ),
                      trailing: FilledButton(
                        style: FilledButton.styleFrom(
                          backgroundColor: Colors.teal.shade800,
                          visualDensity: VisualDensity.compact,
                        ),
                        onPressed: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const AppUpdateScreen()),
                          );
                        },
                        child: const Text('Check Update', style: TextStyle(fontSize: 11.5)),
                      ),
                      onTap: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(builder: (_) => const AppUpdateScreen()),
                        );
                      },
                    ),
                  ),

                  const SizedBox(height: 24),
                  FilledButton.icon(
                    icon: const Icon(Icons.save),
                    label: const Text('Save Settings'),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      backgroundColor: Colors.teal.shade700,
                    ),
                    onPressed: _saveSettings,
                  ),
                ],
              ),
            ),
    );
  }
}
