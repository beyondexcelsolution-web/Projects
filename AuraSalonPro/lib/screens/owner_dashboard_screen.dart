import 'package:flutter/material.dart';

import '../models/salon_models.dart';
import '../services/app_update_service.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';
import '../widgets/colorful_charts.dart';
import 'app_update_screen.dart';
import 'owner_management_screens.dart';

class OwnerDashboardScreen extends StatefulWidget {
  final SalonRepository repo;
  final void Function(int tab, {int subTab}) onNavigate;

  const OwnerDashboardScreen({super.key, required this.repo, required this.onNavigate});

  @override
  State<OwnerDashboardScreen> createState() => _OwnerDashboardScreenState();
}

class _OwnerDashboardScreenState extends State<OwnerDashboardScreen> {
  DashboardStats? _stats;
  RemoteUpdateInfo? _updateInfo;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
    _quietCheckUpdate();
  }

  Future<void> _quietCheckUpdate() async {
    try {
      final info = await AppUpdateService.checkForUpdate();
      if (mounted && info.hasUpdate) {
        setState(() => _updateInfo = info);
      }
    } catch (_) {}
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final stats = await widget.repo.getDashboardStats();
      if (mounted) {
        setState(() {
          _stats = stats;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final salon = widget.repo.salon;
    final s = _stats;

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(salon.name, style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900)),
            Text(
              'Owner Command Center • ${widget.repo.useCloudApi ? 'Cloud Live' : 'Demo Mode'}',
              style: const TextStyle(fontSize: 11, color: AppColors.primary, fontWeight: FontWeight.w700),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'App Updates',
            onPressed: () => Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => AppUpdateScreen(repo: widget.repo, initialInfo: _updateInfo)),
            ),
            icon: Icon(
              _updateInfo?.hasUpdate == true ? Icons.system_update_rounded : Icons.system_update_alt_rounded,
              color: _updateInfo?.hasUpdate == true ? AppColors.emerald : AppColors.sky,
            ),
          ),
          IconButton(
            tooltip: 'Settings',
            onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SalonSettingsScreen(repo: widget.repo))).then((_) => _load()),
            icon: const Icon(Icons.settings_rounded, color: AppColors.primary),
          ),
          IconButton(
            tooltip: 'Logout',
            onPressed: widget.repo.logout,
            icon: const Icon(Icons.logout_rounded, color: AppColors.rose),
          ),
        ],
      ),
      body: _loading || s == null
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(14, 4, 14, 20),
                children: [
                  // 1. Compact Hero Card (Clickable -> Reports)
                  InkWell(
                    onTap: () => widget.onNavigate(4),
                    borderRadius: BorderRadius.circular(24),
                    child: Ink(
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        gradient: AppColors.heroGradient,
                        borderRadius: BorderRadius.circular(24),
                        boxShadow: [BoxShadow(color: AppColors.primary.withOpacity(0.25), blurRadius: 16, offset: const Offset(0, 8))],
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              const Text("Today's Collection", style: TextStyle(color: Colors.white70, fontSize: 12, fontWeight: FontWeight.w600)),
                              const Spacer(),
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
                                decoration: BoxDecoration(color: Colors.white.withOpacity(0.22), borderRadius: BorderRadius.circular(20)),
                                child: Text('${s.todayBillsCount} Paid Bills >', style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800)),
                              ),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(formatRupee(s.todayRevenue), style: const TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w900)),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              _SplitChip(label: 'Cash', value: formatRupee(s.todayCash), icon: Icons.payments_rounded),
                              const SizedBox(width: 8),
                              _SplitChip(label: 'UPI QR', value: formatRupee(s.todayUpi), icon: Icons.qr_code_2_rounded),
                              const SizedBox(width: 8),
                              _SplitChip(label: 'In Salon', value: '${s.activeVisitsCount} Active', icon: Icons.spa_rounded),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),

                  const SizedBox(height: 12),

                  if (widget.repo.trialStatus != null && !widget.repo.trialStatus!.isActivated) ...[
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                      decoration: BoxDecoration(
                        color: AppColors.amberSoft,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: AppColors.amber.withOpacity(0.45)),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.timer_rounded, color: Color(0xFFB45309), size: 18),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              '15-Day Client Demo • ${widget.repo.trialStatus!.daysLeft} day(s) left',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: Color(0xFF92400E)),
                            ),
                          ),
                          InkWell(
                            onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => SalonSettingsScreen(repo: widget.repo))).then((_) => _load()),
                            child: const Text('Activate >', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: AppColors.primary)),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 10),
                  ],

                  if (_updateInfo?.hasUpdate == true) ...[
                    InkWell(
                      onTap: () => Navigator.push(
                        context,
                        MaterialPageRoute(builder: (_) => AppUpdateScreen(repo: widget.repo, initialInfo: _updateInfo)),
                      ),
                      borderRadius: BorderRadius.circular(18),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                        decoration: BoxDecoration(
                          color: AppColors.emeraldSoft,
                          borderRadius: BorderRadius.circular(18),
                          border: Border.all(color: AppColors.emerald.withOpacity(0.4)),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.system_update_rounded, color: AppColors.emerald),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                'New Update v${_updateInfo!.version} Available! Tap to Backup & Update',
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.emerald),
                              ),
                            ),
                            const Icon(Icons.chevron_right_rounded, color: AppColors.emerald),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],

                  // 2. Staff Daily Stock Request Alert Banner (if pending!)
                  if (s.pendingStockRequestsCount > 0) ...[
                    InkWell(
                      onTap: () => widget.onNavigate(2, subTab: 1),
                      borderRadius: BorderRadius.circular(18),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                        decoration: BoxDecoration(
                          color: AppColors.roseSoft,
                          borderRadius: BorderRadius.circular(18),
                          border: Border.all(color: AppColors.rose.withOpacity(0.35)),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.notification_important_rounded, color: AppColors.rose),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                '${s.pendingStockRequestsCount} Daily Stock Issue(s) from Staff — Tap to Approve & Restock',
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.rose),
                              ),
                            ),
                            const Icon(Icons.chevron_right_rounded, color: AppColors.rose),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],

                  // 3. 2x2 Compact Clickable Live Status Cards (Low Scroll!)
                  GridView.count(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    crossAxisCount: 2,
                    mainAxisSpacing: 8,
                    crossAxisSpacing: 8,
                    childAspectRatio: 2.15,
                    children: [
                      _CompactAlertTile(
                        title: 'Active Visits',
                        value: '${s.activeVisitsCount}',
                        color: AppColors.primary,
                        bg: AppColors.primaryLight,
                        icon: Icons.chair_rounded,
                        onTap: () => widget.onNavigate(1, subTab: 0),
                      ),
                      _CompactAlertTile(
                        title: 'WA Pre-Bookings',
                        value: '${s.preBookingsCount}',
                        color: AppColors.whatsapp,
                        bg: AppColors.emeraldSoft,
                        icon: Icons.event_available_rounded,
                        onTap: () => widget.onNavigate(1, subTab: 1),
                      ),
                      _CompactAlertTile(
                        title: 'Due Reminders',
                        value: '${s.dueRemindersCount}',
                        color: AppColors.amber,
                        bg: AppColors.amberSoft,
                        icon: Icons.notifications_active_rounded,
                        onTap: () => widget.onNavigate(3),
                      ),
                      _CompactAlertTile(
                        title: 'Low Stock Alerts',
                        value: '${s.lowStockCount}',
                        color: s.lowStockCount > 0 ? AppColors.rose : AppColors.sky,
                        bg: s.lowStockCount > 0 ? AppColors.roseSoft : AppColors.skySoft,
                        icon: Icons.inventory_2_rounded,
                        onTap: () => widget.onNavigate(2, subTab: 0),
                      ),
                    ],
                  ),

                  const SizedBox(height: 12),

                  // 4. Quick Management Shortcuts (3x2 compact grid)
                  GridView.count(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    crossAxisCount: 3,
                    mainAxisSpacing: 8,
                    crossAxisSpacing: 8,
                    childAspectRatio: 1.35,
                    children: [
                      _MiniShortcut(
                        label: 'Walk-In Visit',
                        icon: Icons.add_circle_rounded,
                        color: AppColors.primary,
                        bg: AppColors.primaryLight,
                        onTap: () => widget.onNavigate(1, subTab: 0),
                      ),
                      _MiniShortcut(
                        label: 'Stock Ledger',
                        icon: Icons.receipt_long_rounded,
                        color: AppColors.sky,
                        bg: AppColors.skySoft,
                        onTap: () => widget.onNavigate(2, subTab: 2),
                      ),
                      _MiniShortcut(
                        label: 'Reconcile Stock',
                        icon: Icons.fact_check_rounded,
                        color: AppColors.emerald,
                        bg: AppColors.emeraldSoft,
                        onTap: () => widget.onNavigate(2, subTab: 3),
                      ),
                      _MiniShortcut(
                        label: 'Techs & Access',
                        icon: Icons.admin_panel_settings_rounded,
                        color: AppColors.coral,
                        bg: AppColors.coralSoft,
                        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => StaffAccessScreen(repo: widget.repo))),
                      ),
                      _MiniShortcut(
                        label: 'Services & Days',
                        icon: Icons.spa_rounded,
                        color: AppColors.accentPink,
                        bg: AppColors.accentPinkSoft,
                        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => ServicesConfigScreen(repo: widget.repo))).then((_) => _load()),
                      ),
                      _MiniShortcut(
                        label: 'VIP Customers',
                        icon: Icons.people_alt_rounded,
                        color: const Color(0xFF9333EA),
                        bg: const Color(0xFFF3E8FF),
                        onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => CustomersDirectoryScreen(repo: widget.repo))),
                      ),
                    ],
                  ),

                  const SizedBox(height: 12),
                  WeeklyRevenueBarChart(points: s.weeklyTrend),
                ],
              ),
            ),
    );
  }
}

class _SplitChip extends StatelessWidget {
  final String label;
  final String value;
  final IconData icon;
  const _SplitChip({required this.label, required this.value, required this.icon});

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
        decoration: BoxDecoration(color: Colors.white.withOpacity(0.18), borderRadius: BorderRadius.circular(12)),
        child: Row(
          children: [
            Icon(icon, color: Colors.white, size: 14),
            const SizedBox(width: 5),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label, style: const TextStyle(color: Colors.white70, fontSize: 9, fontWeight: FontWeight.w600)),
                  Text(value, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w900)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _CompactAlertTile extends StatelessWidget {
  final String title;
  final String value;
  final Color color;
  final Color bg;
  final IconData icon;
  final VoidCallback onTap;

  const _CompactAlertTile({required this.title, required this.value, required this.color, required this.bg, required this.icon, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Ink(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(16), border: Border.all(color: color.withOpacity(0.25))),
        child: Row(
          children: [
            Icon(icon, color: color, size: 24),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(value, style: TextStyle(fontSize: 19, fontWeight: FontWeight.w900, color: color, height: 1.0)),
                  const SizedBox(height: 2),
                  Text(title, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.textDark)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _MiniShortcut extends StatelessWidget {
  final String label;
  final IconData icon;
  final Color color;
  final Color bg;
  final VoidCallback onTap;

  const _MiniShortcut({required this.label, required this.icon, required this.color, required this.bg, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Ink(
        padding: const EdgeInsets.all(8),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(16), border: Border.all(color: AppColors.border)),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              padding: const EdgeInsets.all(7),
              decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(10)),
              child: Icon(icon, color: color, size: 20),
            ),
            const SizedBox(height: 5),
            Text(label, textAlign: TextAlign.center, style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textDark)),
          ],
        ),
      ),
    );
  }
}
