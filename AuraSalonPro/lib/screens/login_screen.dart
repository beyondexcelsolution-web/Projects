import 'package:flutter/material.dart';
import '../services/salon_repository.dart';
import '../services/trial_service.dart';
import '../theme/app_theme.dart';
import 'app_update_screen.dart';

class LoginScreen extends StatefulWidget {
  final SalonRepository repo;
  const LoginScreen({super.key, required this.repo});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _userCtrl = TextEditingController(text: 'owner');
  final _passCtrl = TextEditingController(text: 'owner123');
  late final TextEditingController _urlCtrl;
  bool _loading = false;
  bool _obscure = true;
  late bool _cloudMode;

  @override
  void initState() {
    super.initState();
    _cloudMode = widget.repo.useCloudApi;
    _urlCtrl = TextEditingController(text: widget.repo.serverUrl);
  }

  @override
  void dispose() {
    _userCtrl.dispose();
    _passCtrl.dispose();
    _urlCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit({String? username, String? password}) async {
    setState(() => _loading = true);
    try {
      await widget.repo.setConnectionMode(cloud: _cloudMode, url: _urlCtrl.text);
      await widget.repo.login(username ?? _userCtrl.text, password ?? _passCtrl.text);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString().replaceFirst('Exception: ', '')), backgroundColor: AppColors.rose),
        );
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _showActivateDialog() async {
    final keyCtrl = TextEditingController();
    String? err;
    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          backgroundColor: Colors.white,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
          title: const Text('Activate Full License', style: TextStyle(fontWeight: FontWeight.w900)),
          content: TextField(
            controller: keyCtrl,
            textCapitalization: TextCapitalization.characters,
            decoration: InputDecoration(
              labelText: 'Activation Key',
              hintText: 'Enter license key',
              prefixIcon: const Icon(Icons.key_rounded, color: AppColors.primary),
              errorText: err,
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel')),
            ElevatedButton(
              onPressed: () async {
                final res = await TrialService.activateWithKey(keyCtrl.text);
                if (res == KeyActivationType.invalid) {
                  setDlg(() => err = 'Invalid activation key');
                  return;
                }
                if (!ctx.mounted) return;
                Navigator.pop(ctx);
                await widget.repo.refreshTrialStatus();
                if (mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(res == KeyActivationType.lifetime ? 'Full License Activated!' : 'Demo Extended!'),
                      backgroundColor: AppColors.emerald,
                    ),
                  );
                }
              },
              child: const Text('Activate'),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            colors: [Color(0xFFF5EEFF), Color(0xFFFFF1F7), Color(0xFFF0F9FF)],
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
          ),
        ),
        child: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SizedBox(height: 10),
                // Colorful Hero Brand Header
                Container(
                  padding: const EdgeInsets.all(24),
                  decoration: BoxDecoration(
                    gradient: AppColors.heroGradient,
                    borderRadius: BorderRadius.circular(28),
                    boxShadow: [
                      BoxShadow(
                        color: AppColors.primary.withOpacity(0.28),
                        blurRadius: 24,
                        offset: const Offset(0, 12),
                      ),
                    ],
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Container(
                            padding: const EdgeInsets.all(12),
                            decoration: BoxDecoration(
                              color: Colors.white.withOpacity(0.22),
                              borderRadius: BorderRadius.circular(16),
                            ),
                            child: const Icon(Icons.spa_rounded, color: Colors.white, size: 32),
                          ),
                          const SizedBox(width: 14),
                          const Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Aura Salon Pro',
                                  style: TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.w900),
                                ),
                                Text(
                                  'Smart Billing • Dynamic UPI QR • Auto Reminders',
                                  style: TextStyle(color: Colors.white70, fontSize: 12, fontWeight: FontWeight.w600),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          _HeroChip(icon: Icons.qr_code_2_rounded, label: 'Cash + UPI QR'),
                          _HeroChip(icon: Icons.chat_rounded, label: 'Semi-WhatsApp Ready'),
                          _HeroChip(icon: Icons.shield_rounded, label: 'Owner Privacy Lock'),
                        ],
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 16),

                // 15-Day Demo Countdown Banner
                if (widget.repo.trialStatus != null && !widget.repo.trialStatus!.isActivated) ...[
                  InkWell(
                    onTap: _showActivateDialog,
                    borderRadius: BorderRadius.circular(16),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                      decoration: BoxDecoration(
                        color: AppColors.amberSoft,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: AppColors.amber.withOpacity(0.5)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.timer_rounded, color: Color(0xFFB45309), size: 20),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              '15-Day Client Demo • ${widget.repo.trialStatus!.daysLeft} day(s) remaining (Tap to Activate Key)',
                              style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w800, color: Color(0xFF92400E)),
                            ),
                          ),
                          const Icon(Icons.key_rounded, color: Color(0xFFB45309), size: 18),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                ],

                // Quick Role Demo Switcher
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Row(
                        children: [
                          Icon(Icons.bolt_rounded, color: AppColors.amber, size: 20),
                          SizedBox(width: 6),
                          Text(
                            '1-Tap Client Demo Login',
                            style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.textDark),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      const Text(
                        'Compare full Owner control vs restricted Employee access instantly:',
                        style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: _QuickRoleButton(
                              title: 'Owner (Admin)',
                              subtitle: 'Full Reports & Control',
                              color: AppColors.primary,
                              bg: AppColors.primaryLight,
                              icon: Icons.workspace_premium_rounded,
                              onTap: _loading ? null : () => _submit(username: 'owner', password: 'owner123'),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _QuickRoleButton(
                              title: 'Tech (Priya)',
                              subtitle: 'Visits + Pay • No Cust Info',
                              color: AppColors.accentPink,
                              bg: AppColors.accentPinkSoft,
                              icon: Icons.point_of_sale_rounded,
                              onTap: _loading ? null : () => _submit(username: 'priya', password: 'emp123'),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      SizedBox(
                        width: double.infinity,
                        child: _QuickRoleButton(
                          title: 'Technician (Rahul — Strict Privacy)',
                          subtitle: 'Assigned Jobs + Daily Stock Issue • Name, Mobile & Revenue Hidden',
                          color: AppColors.sky,
                          bg: AppColors.skySoft,
                          icon: Icons.lock_person_rounded,
                          onTap: _loading ? null : () => _submit(username: 'rahul', password: 'emp123'),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 18),

                // Standard Login Form
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'Sign In With Credentials',
                        style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: AppColors.textDark),
                      ),
                      const SizedBox(height: 14),
                      TextField(
                        controller: _userCtrl,
                        decoration: const InputDecoration(
                          labelText: 'Username',
                          prefixIcon: Icon(Icons.person_outline_rounded, color: AppColors.primary),
                        ),
                      ),
                      const SizedBox(height: 12),
                      TextField(
                        controller: _passCtrl,
                        obscureText: _obscure,
                        decoration: InputDecoration(
                          labelText: 'Password',
                          prefixIcon: const Icon(Icons.lock_outline_rounded, color: AppColors.primary),
                          suffixIcon: IconButton(
                            icon: Icon(_obscure ? Icons.visibility_rounded : Icons.visibility_off_rounded),
                            onPressed: () => setState(() => _obscure = !_obscure),
                          ),
                        ),
                      ),
                      const SizedBox(height: 16),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                        decoration: BoxDecoration(
                          color: AppColors.surfaceSoft,
                          borderRadius: BorderRadius.circular(14),
                        ),
                        child: Column(
                          children: [
                            SwitchListTile(
                              contentPadding: EdgeInsets.zero,
                              dense: true,
                              title: Text(
                                _cloudMode ? 'Live Cloud API Mode' : 'Standalone On-Device Demo Mode',
                                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13),
                              ),
                              subtitle: Text(
                                _cloudMode
                                    ? 'Connects to FastAPI server for live multi-device sync'
                                    : 'Works offline on phone without laptop/server',
                                style: const TextStyle(fontSize: 11),
                              ),
                              value: _cloudMode,
                              activeColor: AppColors.primary,
                              onChanged: (v) => setState(() => _cloudMode = v),
                            ),
                            if (_cloudMode) ...[
                              const SizedBox(height: 6),
                              TextField(
                                controller: _urlCtrl,
                                decoration: const InputDecoration(
                                  labelText: 'FastAPI Server URL',
                                  hintText: 'http://192.168.1.5:8000',
                                  isDense: true,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),
                      ElevatedButton.icon(
                        onPressed: _loading ? null : () => _submit(),
                        style: ElevatedButton.styleFrom(
                          padding: const EdgeInsets.symmetric(vertical: 16),
                          backgroundColor: AppColors.primary,
                        ),
                        icon: _loading
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : const Icon(Icons.login_rounded),
                        label: Text(_loading ? 'Signing in...' : 'Login to Salon App'),
                      ),
                      const SizedBox(height: 8),
                      TextButton.icon(
                        onPressed: () => Navigator.push(
                          context,
                          MaterialPageRoute(builder: (_) => AppUpdateScreen(repo: widget.repo)),
                        ),
                        icon: const Icon(Icons.system_update_rounded, size: 18, color: AppColors.sky),
                        label: const Text('Check App Updates & Release Notes',
                            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.sky)),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _HeroChip extends StatelessWidget {
  final IconData icon;
  final String label;
  const _HeroChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white.withOpacity(0.2),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: Colors.white, size: 14),
          const SizedBox(width: 5),
          Text(label, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}

class _QuickRoleButton extends StatelessWidget {
  final String title;
  final String subtitle;
  final Color color;
  final Color bg;
  final IconData icon;
  final VoidCallback? onTap;

  const _QuickRoleButton({
    required this.title,
    required this.subtitle,
    required this.color,
    required this.bg,
    required this.icon,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Ink(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: color.withOpacity(0.25)),
        ),
        child: Row(
          children: [
            Icon(icon, color: color, size: 22),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: color)),
                  Text(
                    subtitle,
                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: AppColors.textDark),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
