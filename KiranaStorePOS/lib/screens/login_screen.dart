import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import '../services/auth_service.dart';
import '../services/device_pairing_service.dart';
import 'dashboard_screen.dart';
import 'pos_billing_screen.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _usernameController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _obscurePassword = true;
  bool _isLoading = false;
  String? _errorMessage;
  int _selectedRoleIndex = 0; // 0 = Owner, 1 = Employee

  @override
  void dispose() {
    _usernameController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  void _onRoleSelected(int index) {
    setState(() {
      _selectedRoleIndex = index;
      _errorMessage = null;
      _usernameController.clear();
      _passwordController.clear();
    });
  }

  Future<void> _handleLogin() async {
    final username = _usernameController.text.trim();
    final password = _passwordController.text.trim();

    if (username.isEmpty || password.isEmpty) {
      setState(() => _errorMessage = 'Please enter both Username and Password.');
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final role = await AuthService.login(username, password);

    if (!mounted) return;

    if (role == null) {
      setState(() {
        _isLoading = false;
        _errorMessage = 'Invalid Username or Password. Please try again.';
      });
      return;
    }

    setState(() => _isLoading = false);

    if (role == UserRole.admin) {
      // Owner / Admin -> Full Dashboard Access
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => const DashboardScreen()),
      );
    } else {
      // Employee / Staff -> Scanning & Billing Screen Only
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => const PosBillingScreen(isStaffMode: true)),
      );
    }
  }

  Future<void> _handlePairingCode(String code, BuildContext dialogContext) async {
    final trimmed = code.trim();
    if (trimmed.isEmpty) return;

    final messenger = ScaffoldMessenger.of(context);
    final nav = Navigator.of(context);

    if (dialogContext.mounted) {
      Navigator.pop(dialogContext);
    }

    setState(() => _isLoading = true);
    final success = await DevicePairingService.applyPairingPayload(trimmed);
    if (!mounted) return;
    setState(() => _isLoading = false);

    if (success) {
      messenger.showSnackBar(
        const SnackBar(
          content: Text('✅ Device paired successfully! Direct counter billing enabled.'),
          backgroundColor: Colors.green,
          duration: Duration(seconds: 4),
        ),
      );
      nav.pushReplacement(
        MaterialPageRoute(builder: (_) => const PosBillingScreen(isStaffMode: true)),
      );
    } else {
      messenger.showSnackBar(
        const SnackBar(
          content: Text('❌ Invalid pairing code/QR. Ask Owner to open Settings > Staff > Show Pairing QR.'),
          backgroundColor: Colors.red,
          duration: Duration(seconds: 4),
        ),
      );
    }
  }

  void _showPairingDialog() {
    final codeCtrl = TextEditingController();
    bool isProcessing = false;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(
        builder: (modalContext, setModalState) {
          return Padding(
            padding: EdgeInsets.only(bottom: MediaQuery.of(modalContext).viewInsets.bottom),
            child: SizedBox(
              height: 480,
              child: Column(
                children: [
                  AppBar(
                    title: const Text('📱 1-Time Counter Pairing', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
                    automaticallyImplyLeading: false,
                    actions: [
                      IconButton(icon: const Icon(Icons.close), onPressed: () => Navigator.pop(modalContext)),
                    ],
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    color: Colors.amber.shade50,
                    child: const Row(
                      children: [
                        Icon(Icons.info_outline, size: 16, color: Colors.orange),
                        SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            'Scan QR from Owner app (Settings > Staff). After 1 scan, this phone opens billing directly every morning!',
                            style: TextStyle(fontSize: 11, color: Colors.brown),
                          ),
                        ),
                      ],
                    ),
                  ),
                  Expanded(
                    child: Stack(
                      children: [
                        MobileScanner(
                          onDetect: (capture) {
                            if (isProcessing) return;
                            final barcodes = capture.barcodes;
                            for (final b in barcodes) {
                              if (b.rawValue != null && b.rawValue!.isNotEmpty) {
                                isProcessing = true;
                                _handlePairingCode(b.rawValue!, modalContext);
                                break;
                              }
                            }
                          },
                        ),
                        Center(
                          child: Container(
                            width: 220,
                            height: 220,
                            decoration: BoxDecoration(
                              border: Border.all(color: Colors.tealAccent, width: 2.5),
                              borderRadius: BorderRadius.circular(16),
                            ),
                            child: const Align(
                              alignment: Alignment.bottomCenter,
                              child: Padding(
                                padding: EdgeInsets.all(8.0),
                                child: Text('Point camera at Owner QR', style: TextStyle(color: Colors.white, fontSize: 11, backgroundColor: Colors.black54)),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                  // Alternative Manual Code Input
                  Padding(
                    padding: const EdgeInsets.all(12),
                    child: Row(
                      children: [
                        Expanded(
                          child: TextField(
                            controller: codeCtrl,
                            decoration: const InputDecoration(
                              hintText: 'Or paste pairing code here...',
                              isDense: true,
                              contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                              border: OutlineInputBorder(),
                            ),
                            style: const TextStyle(fontSize: 12),
                          ),
                        ),
                        const SizedBox(width: 8),
                        ElevatedButton(
                          style: ElevatedButton.styleFrom(
                            backgroundColor: const Color(0xFF00796B),
                            foregroundColor: Colors.white,
                          ),
                          onPressed: () {
                            if (codeCtrl.text.trim().isNotEmpty) {
                              _handlePairingCode(codeCtrl.text.trim(), modalContext);
                            }
                          },
                          child: const Text('Pair'),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF4F6F8),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Card(
                elevation: 4,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 28),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      // App Icon / Logo
                      Container(
                        width: 72,
                        height: 72,
                        decoration: BoxDecoration(
                          color: const Color(0xFF00796B),
                          borderRadius: BorderRadius.circular(20),
                          boxShadow: [
                            BoxShadow(
                              color: const Color(0xFF00796B).withOpacity(0.3),
                              blurRadius: 12,
                              offset: const Offset(0, 4),
                            ),
                          ],
                        ),
                        child: const Icon(Icons.storefront, color: Colors.white, size: 40),
                      ),
                      const SizedBox(height: 16),

                      // Store Title
                      const Text(
                        'Kirana Store POS',
                        style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Color(0xFF1E293B)),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        'Smart Counter Billing & Inventory',
                        style: TextStyle(fontSize: 13, color: Colors.grey.shade600),
                      ),
                      const SizedBox(height: 24),

                      // Role Switcher Chips
                      Container(
                        padding: const EdgeInsets.all(4),
                        decoration: BoxDecoration(
                          color: Colors.grey.shade100,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: Colors.grey.shade300),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: InkWell(
                                onTap: () => _onRoleSelected(0),
                                borderRadius: BorderRadius.circular(10),
                                child: Container(
                                  padding: const EdgeInsets.symmetric(vertical: 10),
                                  decoration: BoxDecoration(
                                    color: _selectedRoleIndex == 0 ? const Color(0xFF00796B) : Colors.transparent,
                                    borderRadius: BorderRadius.circular(10),
                                    boxShadow: _selectedRoleIndex == 0
                                        ? [BoxShadow(color: Colors.teal.withOpacity(0.25), blurRadius: 4, offset: const Offset(0, 2))]
                                        : null,
                                  ),
                                  child: Row(
                                    mainAxisAlignment: MainAxisAlignment.center,
                                    children: [
                                      Icon(
                                        Icons.shield_outlined,
                                        size: 16,
                                        color: _selectedRoleIndex == 0 ? Colors.white : Colors.grey.shade700,
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        'Owner / Admin',
                                        style: TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                          color: _selectedRoleIndex == 0 ? Colors.white : Colors.grey.shade700,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ),
                            Expanded(
                              child: InkWell(
                                onTap: () => _onRoleSelected(1),
                                borderRadius: BorderRadius.circular(10),
                                child: Container(
                                  padding: const EdgeInsets.symmetric(vertical: 10),
                                  decoration: BoxDecoration(
                                    color: _selectedRoleIndex == 1 ? Colors.orange.shade800 : Colors.transparent,
                                    borderRadius: BorderRadius.circular(10),
                                    boxShadow: _selectedRoleIndex == 1
                                        ? [BoxShadow(color: Colors.orange.withOpacity(0.25), blurRadius: 4, offset: const Offset(0, 2))]
                                        : null,
                                  ),
                                  child: Row(
                                    mainAxisAlignment: MainAxisAlignment.center,
                                    children: [
                                      Icon(
                                        Icons.person_outline,
                                        size: 16,
                                        color: _selectedRoleIndex == 1 ? Colors.white : Colors.grey.shade700,
                                      ),
                                      const SizedBox(width: 6),
                                      Text(
                                        'Staff / Employee',
                                        style: TextStyle(
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                          color: _selectedRoleIndex == 1 ? Colors.white : Colors.grey.shade700,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 20),

                      // Error message banner
                      if (_errorMessage != null)
                        Container(
                          margin: const EdgeInsets.only(bottom: 16),
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                          decoration: BoxDecoration(
                            color: Colors.red.shade50,
                            borderRadius: BorderRadius.circular(8),
                            border: Border.all(color: Colors.red.shade200),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.error_outline, color: Colors.red, size: 18),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  _errorMessage!,
                                  style: const TextStyle(color: Colors.red, fontSize: 12, fontWeight: FontWeight.w600),
                                ),
                              ),
                            ],
                          ),
                        ),

                      // Conditional content based on Role selected
                      if (_selectedRoleIndex == 1) ...[
                        // STAFF TAB: ONLY 1-TIME QR SCANNING, NO OWNER CREDENTIALS
                        Container(
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: Colors.orange.shade50,
                            borderRadius: BorderRadius.circular(16),
                            border: Border.all(color: Colors.orange.shade200),
                          ),
                          child: Column(
                            children: [
                              CircleAvatar(
                                radius: 32,
                                backgroundColor: Colors.orange.shade100,
                                child: Icon(Icons.qr_code_scanner, size: 36, color: Colors.orange.shade900),
                              ),
                              const SizedBox(height: 12),
                              const Text(
                                'Pair Counter Billing Device',
                                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
                              ),
                              const SizedBox(height: 6),
                              const Text(
                                'Owner ke phone me Settings > Staff Management me jaakar QR code generate karein aur is button par tap karke scan karein.\n\nEk baar pair hone ke baad agle din ya jab bhi app kholenge, seedha billing counter khulega.',
                                textAlign: TextAlign.center,
                                style: TextStyle(fontSize: 12, color: Colors.black87),
                              ),
                              const SizedBox(height: 18),
                              SizedBox(
                                width: double.infinity,
                                height: 50,
                                child: ElevatedButton.icon(
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: Colors.orange.shade800,
                                    foregroundColor: Colors.white,
                                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                                    elevation: 2,
                                  ),
                                  icon: const Icon(Icons.camera_alt),
                                  label: const Text(
                                    '📷 Scan Owner QR Code Now',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 14),
                                  ),
                                  onPressed: _showPairingDialog,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ] else ...[
                        // OWNER TAB: CREDENTIAL LOGIN FOR ADMIN
                        TextField(
                          controller: _usernameController,
                          decoration: InputDecoration(
                            labelText: 'Owner Username',
                            prefixIcon: const Icon(Icons.person_outline, color: Color(0xFF00796B)),
                            filled: true,
                            fillColor: Colors.grey.shade50,
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                        const SizedBox(height: 14),

                        TextField(
                          controller: _passwordController,
                          obscureText: _obscurePassword,
                          decoration: InputDecoration(
                            labelText: 'Password',
                            prefixIcon: const Icon(Icons.lock_outline, color: Color(0xFF00796B)),
                            suffixIcon: IconButton(
                              icon: Icon(_obscurePassword ? Icons.visibility_off : Icons.visibility, color: Colors.grey),
                              onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                            ),
                            filled: true,
                            fillColor: Colors.grey.shade50,
                            border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                          onSubmitted: (_) => _handleLogin(),
                        ),
                        const SizedBox(height: 22),

                        SizedBox(
                          width: double.infinity,
                          height: 48,
                          child: ElevatedButton(
                            style: ElevatedButton.styleFrom(
                              backgroundColor: const Color(0xFF00796B),
                              foregroundColor: Colors.white,
                              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                              elevation: 2,
                            ),
                            onPressed: _isLoading ? null : _handleLogin,
                            child: _isLoading
                                ? const SizedBox(
                                    width: 20,
                                    height: 20,
                                    child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                                  )
                                : const Text(
                                    'Login as Owner (Full Access)',
                                    style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15),
                                  ),
                          ),
                        ),
                        const SizedBox(height: 14),
                        Center(
                          child: Text(
                            'Owner Default: admin / admin123',
                            style: TextStyle(fontSize: 11, color: Colors.grey.shade600, fontStyle: FontStyle.italic),
                          ),
                        ),
                      ],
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
