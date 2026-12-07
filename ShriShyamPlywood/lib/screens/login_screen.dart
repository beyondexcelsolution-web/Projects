import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'qr_scanner_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  AppUser? _selectedUser;
  final TextEditingController _pinController = TextEditingController();
  bool _obscureLoginSecret = true;
  String? _errorMsg;
  bool _joiningCloud = false;

  // First-time Admin setup controllers
  final TextEditingController _otpAdminIdCtrl = TextEditingController();
  final TextEditingController _otpPassCtrl = TextEditingController();
  bool _obscureOtp = true;
  bool _otpVerified = false;
  String? _otpError;

  final _setupFormKey = GlobalKey<FormState>();
  final TextEditingController _newAdminNameCtrl =
      TextEditingController(text: 'Owner (Admin)');
  final TextEditingController _newAdminIdCtrl = TextEditingController();
  final TextEditingController _newAdminPassCtrl = TextEditingController();
  final TextEditingController _confirmAdminPassCtrl = TextEditingController();
  bool _obscureNewPass = true;
  bool _savingSetup = false;

  @override
  void dispose() {
    _pinController.dispose();
    _otpAdminIdCtrl.dispose();
    _otpPassCtrl.dispose();
    _newAdminNameCtrl.dispose();
    _newAdminIdCtrl.dispose();
    _newAdminPassCtrl.dispose();
    _confirmAdminPassCtrl.dispose();
    super.dispose();
  }

  void _attemptLogin(AppProvider provider) {
    if (_selectedUser == null) return;
    final ok = provider.loginWithPin(_selectedUser!, _pinController.text.trim());
    if (!ok) {
      setState(() {
        _errorMsg = _selectedUser!.isAdmin
            ? 'Incorrect Admin password. Please try again.'
            : 'Incorrect PIN. Please try again.';
      });
    }
  }

  void _verifyOneTimeAdmin(AppProvider provider) {
    final ok = provider.verifyInitialAdminOtp(
      _otpAdminIdCtrl.text,
      _otpPassCtrl.text,
    );
    if (!ok) {
      setState(() {
        _otpError = 'Invalid Admin ID or one-time password.';
      });
      return;
    }
    setState(() {
      _otpError = null;
      _otpVerified = true;
    });
  }

  Future<void> _saveCustomAdminCredentials(AppProvider provider) async {
    if (!_setupFormKey.currentState!.validate()) return;
    setState(() => _savingSetup = true);
    try {
      await provider.completeAdminInitialSetup(
        adminName: _newAdminNameCtrl.text.trim(),
        newAdminId: _newAdminIdCtrl.text.trim(),
        newPassword: _newAdminPassCtrl.text.trim(),
      );
      if (mounted) {
        showAppSnack(context, 'Admin ID & Password created successfully!');
      }
    } catch (e) {
      if (mounted) {
        showAppSnack(context, e.toString().replaceFirst('Exception: ', ''),
            isError: true);
      }
    } finally {
      if (mounted) setState(() => _savingSetup = false);
    }
  }

  Future<void> _scanAdminQr(AppProvider provider) async {
    final raw = await Navigator.push<String>(
      context,
      MaterialPageRoute(builder: (_) => const QrScannerScreen()),
    );
    if (raw == null || raw.isEmpty || !mounted) return;
    setState(() => _joiningCloud = true);
    try {
      await provider.joinViaQr(raw);
      if (mounted) {
        showAppSnack(context, 'Connected to Godown ${provider.syncGodownId}!');
      }
    } catch (e) {
      if (mounted) {
        showAppSnack(context, e.toString().replaceFirst('Exception: ', ''),
            isError: true);
      }
    } finally {
      if (mounted) setState(() => _joiningCloud = false);
    }
  }

  void _showManualStaffJoinDialog(AppProvider provider) {
    final godownCtrl = TextEditingController(text: provider.syncGodownId);
    final staffIdCtrl = TextEditingController();
    final pinCtrl = TextEditingController();
    final formKey = GlobalKey<FormState>();

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
        title: const Text('Join via Staff ID',
            style: TextStyle(fontWeight: FontWeight.w800)),
        content: Form(
          key: formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextFormField(
                controller: godownCtrl,
                decoration: const InputDecoration(
                  labelText: 'Godown ID *',
                  hintText: 'e.g. SHYAM-01',
                ),
                validator: (v) =>
                    v == null || v.trim().isEmpty ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: staffIdCtrl,
                decoration: const InputDecoration(
                  labelText: 'Staff ID *',
                  hintText: 'e.g. EMP-01',
                ),
                validator: (v) =>
                    v == null || v.trim().isEmpty ? 'Required' : null,
              ),
              const SizedBox(height: 10),
              TextFormField(
                controller: pinCtrl,
                obscureText: true,
                decoration: const InputDecoration(
                  labelText: 'Staff PIN *',
                ),
                validator: (v) =>
                    v == null || v.trim().isEmpty ? 'Required' : null,
              ),
            ],
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () async {
              if (!formKey.currentState!.validate()) return;
              Navigator.pop(ctx);
              setState(() => _joiningCloud = true);
              try {
                await provider.joinViaStaffCredentials(
                  godownId: godownCtrl.text.trim(),
                  staffId: staffIdCtrl.text.trim(),
                  pin: pinCtrl.text.trim(),
                );
                if (mounted) {
                  showAppSnack(context,
                      'Staff linked & synced with ${provider.syncGodownId}!');
                }
              } catch (e) {
                if (mounted) {
                  showAppSnack(
                      context, e.toString().replaceFirst('Exception: ', ''),
                      isError: true);
                }
              } finally {
                if (mounted) setState(() => _joiningCloud = false);
              }
            },
            child: const Text('Connect'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final isStaffDevice = provider.isStaffLinkedDevice;
    final needsSetup = provider.needsAdminInitialSetup;

    final activeUsers = provider.users.where((u) {
      if (!u.isActive) return false;
      if (isStaffDevice) {
        return u.effectiveStaffId.toLowerCase() ==
            provider.linkedStaffId.toLowerCase();
      }
      return true;
    }).toList();

    if ((_selectedUser == null ||
            !activeUsers.any((u) => u.id == _selectedUser?.id)) &&
        activeUsers.isNotEmpty) {
      _selectedUser = activeUsers.first;
    }

    return Scaffold(
      backgroundColor: AppColors.background,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Container(
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [Color(0xFF8B5E34), Color(0xFFA87444)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(22),
                      boxShadow: [
                        BoxShadow(
                          color: AppColors.primary.withOpacity(0.22),
                          blurRadius: 18,
                          offset: const Offset(0, 8),
                        ),
                      ],
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(
                          children: [
                            ShriShyamLogoAvatar(size: 58, borderRadius: 16),
                            SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    'Shri Shyam',
                                    style: TextStyle(
                                      color: Colors.white,
                                      fontSize: 22,
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                  Text(
                                    'Plywoods & Tools • Godown Manager',
                                    style: TextStyle(
                                      color: Color(0xFFF6EBDD),
                                      fontSize: 12.5,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 14),
                        Container(
                          padding: const EdgeInsets.symmetric(
                              horizontal: 12, vertical: 8),
                          decoration: BoxDecoration(
                            color: Colors.white.withOpacity(0.15),
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.warehouse_rounded,
                                  color: Colors.white, size: 16),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  provider.businessName,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontWeight: FontWeight.w600,
                                    fontSize: 13,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  // Staff QR / Staff ID Remote Connect Card
                  ClickableCard(
                    color: AppColors.emeraldSoft,
                    borderColor: AppColors.emerald.withOpacity(0.35),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.qr_code_scanner_rounded,
                                color: AppColors.emerald),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                isStaffDevice
                                    ? 'Linked Staff Device (${provider.linkedStaffId})'
                                    : 'Employee Phone? Connect to Main App',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w800,
                                  fontSize: 14,
                                  color: AppColors.emerald,
                                ),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(
                          isStaffDevice
                              ? 'Godown ID: ${provider.syncGodownId} • Real-time sync enabled'
                              : 'Scan Admin Access QR or enter Staff ID & PIN to sync live with Admin.',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(height: 10),
                        if (_joiningCloud)
                          const Center(
                            child: Padding(
                              padding: EdgeInsets.all(8),
                              child: CircularProgressIndicator(
                                  color: AppColors.emerald),
                            ),
                          )
                        else
                          Row(
                            children: [
                              Expanded(
                                child: ElevatedButton.icon(
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: AppColors.emerald,
                                    padding: const EdgeInsets.symmetric(
                                        vertical: 10),
                                  ),
                                  onPressed: () => _scanAdminQr(provider),
                                  icon: const Icon(
                                      Icons.qr_code_scanner_rounded,
                                      size: 18),
                                  label: const Text('Scan QR'),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: OutlinedButton.icon(
                                  style: OutlinedButton.styleFrom(
                                    foregroundColor: AppColors.emerald,
                                    side: const BorderSide(
                                        color: AppColors.emerald),
                                    padding: const EdgeInsets.symmetric(
                                        vertical: 10),
                                  ),
                                  onPressed: () =>
                                      _showManualStaffJoinDialog(provider),
                                  icon:
                                      const Icon(Icons.badge_outlined, size: 18),
                                  label: const Text('Staff ID'),
                                ),
                              ),
                            ],
                          ),
                        if (isStaffDevice)
                          Align(
                            alignment: Alignment.centerRight,
                            child: TextButton(
                              onPressed: provider.unlinkStaffDevice,
                              child: const Text('Unlink Staff Device'),
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 18),
                  if (needsSetup)
                    _buildFirstTimeAdminSetup(context, provider)
                  else ...[
                    Text(
                      isStaffDevice ? 'Staff Account' : 'Select Account',
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w700,
                        color: AppColors.textPrimary,
                      ),
                    ),
                    const SizedBox(height: 10),
                    ...activeUsers.map((user) {
                      final isSelected = _selectedUser?.id == user.id;
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: ClickableCard(
                          onTap: () {
                            setState(() {
                              _selectedUser = user;
                              _errorMsg = null;
                              _pinController.clear();
                            });
                          },
                          color: isSelected
                              ? AppColors.primarySoft
                              : AppColors.surface,
                          borderColor:
                              isSelected ? AppColors.primary : AppColors.border,
                          child: Row(
                            children: [
                              CircleAvatar(
                                radius: 21,
                                backgroundColor: user.isAdmin
                                    ? AppColors.primary
                                    : AppColors.emerald,
                                child: Icon(
                                  user.isAdmin
                                      ? Icons.admin_panel_settings_rounded
                                      : Icons.person_rounded,
                                  color: Colors.white,
                                  size: 22,
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      user.name,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 14.5,
                                        color: AppColors.textPrimary,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      '${user.effectiveStaffId} • ${user.designation}',
                                      style: const TextStyle(
                                        fontSize: 12,
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              StatusBadge(
                                label: user.isAdmin ? 'ADMIN' : 'STAFF',
                                color: user.isAdmin
                                    ? AppColors.primary
                                    : AppColors.emerald,
                                bgColor: user.isAdmin
                                    ? Colors.white
                                    : AppColors.emeraldSoft,
                              ),
                            ],
                          ),
                        ),
                      );
                    }),
                    const SizedBox(height: 10),
                    if (_selectedUser != null) ...[
                      TextField(
                        controller: _pinController,
                        keyboardType: _selectedUser!.isAdmin
                            ? TextInputType.text
                            : TextInputType.number,
                        obscureText: _obscureLoginSecret,
                        onSubmitted: (_) => _attemptLogin(provider),
                        decoration: InputDecoration(
                          labelText: _selectedUser!.isAdmin
                              ? 'Enter Admin Password for ${_selectedUser!.effectiveStaffId}'
                              : 'Enter PIN for ${_selectedUser!.name}',
                          hintText: _selectedUser!.isAdmin
                              ? 'Enter your Admin password'
                              : 'Enter your staff PIN',
                          prefixIcon: const Icon(Icons.lock_outline_rounded),
                          suffixIcon: IconButton(
                            icon: Icon(
                              _obscureLoginSecret
                                  ? Icons.visibility_outlined
                                  : Icons.visibility_off_outlined,
                            ),
                            onPressed: () => setState(() =>
                                _obscureLoginSecret = !_obscureLoginSecret),
                          ),
                          errorText: _errorMsg,
                        ),
                      ),
                      const SizedBox(height: 12),
                      ElevatedButton.icon(
                        onPressed: () => _attemptLogin(provider),
                        icon: const Icon(Icons.login_rounded),
                        label: const Text('Unlock Godown Workspace'),
                        style: ElevatedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(vertical: 15),
                        ),
                      ),
                    ],
                  ],
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildFirstTimeAdminSetup(BuildContext context, AppProvider provider) {
    if (!_otpVerified) {
      return ClickableCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Row(
              children: [
                CircleAvatar(
                  radius: 18,
                  backgroundColor: AppColors.primarySoft,
                  child: Icon(Icons.admin_panel_settings_rounded,
                      color: AppColors.primary, size: 20),
                ),
                SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Admin First-Time Login',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          color: AppColors.textPrimary,
                        ),
                      ),
                      Text(
                        'Enter one-time Admin ID & password to create your own account.',
                        style: TextStyle(
                          fontSize: 12,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            TextField(
              controller: _otpAdminIdCtrl,
              textInputAction: TextInputAction.next,
              decoration: const InputDecoration(
                labelText: 'Admin ID *',
                hintText: 'Enter initial Admin ID',
                prefixIcon: Icon(Icons.person_outline_rounded),
              ),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _otpPassCtrl,
              obscureText: _obscureOtp,
              onSubmitted: (_) => _verifyOneTimeAdmin(provider),
              decoration: InputDecoration(
                labelText: 'One-Time Password *',
                hintText: 'Enter one-time password',
                prefixIcon: const Icon(Icons.lock_outline_rounded),
                suffixIcon: IconButton(
                  icon: Icon(_obscureOtp
                      ? Icons.visibility_outlined
                      : Icons.visibility_off_outlined),
                  onPressed: () => setState(() => _obscureOtp = !_obscureOtp),
                ),
                errorText: _otpError,
              ),
            ),
            const SizedBox(height: 14),
            ElevatedButton.icon(
              onPressed: () => _verifyOneTimeAdmin(provider),
              icon: const Icon(Icons.verified_user_rounded),
              label: const Text('Verify & Create My Admin ID'),
              style: ElevatedButton.styleFrom(
                padding: const EdgeInsets.symmetric(vertical: 14),
              ),
            ),
          ],
        ),
      );
    }

    return ClickableCard(
      child: Form(
        key: _setupFormKey,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Row(
              children: [
                CircleAvatar(
                  radius: 18,
                  backgroundColor: AppColors.emeraldSoft,
                  child: Icon(Icons.check_circle_rounded,
                      color: AppColors.emerald, size: 20),
                ),
                SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Create Your Permanent Admin Account',
                        style: TextStyle(
                          fontSize: 15.5,
                          fontWeight: FontWeight.w800,
                          color: AppColors.emerald,
                        ),
                      ),
                      Text(
                        'Set your own Admin ID and private Admin password.',
                        style: TextStyle(
                          fontSize: 12,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            TextFormField(
              controller: _newAdminNameCtrl,
              decoration: const InputDecoration(
                labelText: 'Owner / Admin Name *',
                prefixIcon: Icon(Icons.badge_outlined),
              ),
              validator: (v) =>
                  v == null || v.trim().isEmpty ? 'Enter name' : null,
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _newAdminIdCtrl,
              decoration: const InputDecoration(
                labelText: 'Create Your Admin ID *',
                hintText: 'e.g. shyam_owner',
                prefixIcon: Icon(Icons.account_circle_outlined),
              ),
              validator: (v) {
                final clean = v?.trim() ?? '';
                if (clean.length < 3) return 'Min 3 characters';
                return null;
              },
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _newAdminPassCtrl,
              obscureText: _obscureNewPass,
              decoration: InputDecoration(
                labelText: 'Create Admin Password *',
                hintText: 'Minimum 4 characters',
                prefixIcon: const Icon(Icons.lock_reset_rounded),
                suffixIcon: IconButton(
                  icon: Icon(_obscureNewPass
                      ? Icons.visibility_outlined
                      : Icons.visibility_off_outlined),
                  onPressed: () =>
                      setState(() => _obscureNewPass = !_obscureNewPass),
                ),
              ),
              validator: (v) {
                final clean = v?.trim() ?? '';
                if (clean.length < 4) return 'Min 4 characters';
                if (clean == 'admin@1234') {
                  return 'Please choose your own personal password';
                }
                return null;
              },
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _confirmAdminPassCtrl,
              obscureText: _obscureNewPass,
              decoration: const InputDecoration(
                labelText: 'Confirm Admin Password *',
                prefixIcon: Icon(Icons.lock_outline_rounded),
              ),
              validator: (v) => v?.trim() != _newAdminPassCtrl.text.trim()
                  ? 'Passwords do not match'
                  : null,
            ),
            const SizedBox(height: 14),
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.emerald,
                padding: const EdgeInsets.symmetric(vertical: 14),
              ),
              onPressed: _savingSetup
                  ? null
                  : () => _saveCustomAdminCredentials(provider),
              icon: _savingSetup
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(
                          color: Colors.white, strokeWidth: 2),
                    )
                  : const Icon(Icons.save_rounded),
              label: Text(
                _savingSetup ? 'Saving...' : 'Save & Unlock Workspace',
              ),
            ),
          ],
        ),
      ),
    );
  }
}
