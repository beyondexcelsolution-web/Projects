import 'dart:io';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../../data/db/app_database.dart';
import '../../services/app_update_service.dart';
import '../../services/attachment_service.dart';
import '../../services/trial_service.dart';
import '../../state/app_session.dart';
import 'admin_settings_screen.dart';
import 'app_update_screen.dart';
import 'approval_queue_screen.dart';
import 'backup_restore_screen.dart';
import 'client_site_screen.dart';
import 'employee_form_screen.dart';
import 'employee_search_screen.dart';
import 'left_employee_screen.dart';
import 'reports_screen.dart';
import 'user_management_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key, required this.session});

  final AppSession session;

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  final _db = AppDatabase.instance;
  List<AuditLogEntry> _recentLogs = [];
  File? _logoFile;
  RemoteUpdateInfo? _remoteUpdate;

  @override
  void initState() {
    super.initState();
    _loadExtras();
  }

  Future<void> _loadExtras() async {
    final logs = await _db.getRecentAuditLogs(limit: 6);
    final logo = await AttachmentService.instance
        .resolveFile(widget.session.settings.logoPath);
    if (mounted) {
      setState(() {
        _recentLogs = logs;
        _logoFile = logo;
      });
    }
    try {
      final update = await AppUpdateService.checkForUpdate();
      if (mounted) {
        setState(() => _remoteUpdate = update);
      }
    } catch (_) {}
  }

  Future<void> _refreshAll() async {
    await widget.session.refresh();
    await _loadExtras();
  }

  Future<void> _navigate(Widget page) async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => page),
    );
    await _refreshAll();
  }

  Future<void> _showActivateDialog() async {
    final keyCtrl = TextEditingController();
    String? errText;
    await showDialog<void>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setDlgState) => AlertDialog(
          title: const Text('Demo Trial Activation'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Enter your license key to unlock the full unlimited version, or enter a demo extension code:',
                style: TextStyle(fontSize: 13, color: AppTheme.textSecondary),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: keyCtrl,
                textCapitalization: TextCapitalization.characters,
                decoration: InputDecoration(
                  labelText: 'Activation Key',
                  prefixIcon: const Icon(Icons.key_outlined),
                  errorText: errText,
                ),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Close'),
            ),
            ElevatedButton(
              onPressed: () async {
                final res = await TrialService.activateWithKey(keyCtrl.text);
                if (res == KeyActivationType.invalid) {
                  setDlgState(() => errText = 'Invalid activation key.');
                  return;
                }
                if (!ctx.mounted) return;
                Navigator.pop(ctx);
                await widget.session.refreshTrialStatus();
                if (!mounted) return;
                ScaffoldMessenger.of(this.context).showSnackBar(
                  SnackBar(
                    content: Text(
                      res == KeyActivationType.lifetime
                          ? 'Full Unlimited Version Activated!'
                          : 'Demo Trial Extended!',
                    ),
                    backgroundColor: AppTheme.successGreen,
                  ),
                );
              },
              child: const Text('Activate'),
            ),
          ],
        ),
      ),
    );
    keyCtrl.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.session.currentUser!;
    final settings = widget.session.settings;
    final stats = widget.session.stats;

    final modules = <_ModuleItem>[
      if (user.canEntryNew)
        _ModuleItem(
          title: 'Entry New Employee',
          subtitle: 'Bio-data, Client/Site & KYC -> Submit for Approval',
          icon: Icons.person_add_alt_1_rounded,
          color: AppTheme.primaryNavy,
          bg: const Color(0xFFDBEAFE),
          onTap: () => _navigate(EmployeeFormScreen(session: widget.session)),
        ),
      if (user.canApproveEmployees)
        _ModuleItem(
          title: 'Employee Approvals',
          subtitle: stats.pendingApprovals > 0
              ? '${stats.pendingApprovals} pending review • Duplicate check & ID gen'
              : 'Review submissions, check duplicates & approve',
          icon: Icons.fact_check_outlined,
          color: stats.pendingApprovals > 0
              ? AppTheme.warningAmber
              : AppTheme.primaryNavy,
          bg: stats.pendingApprovals > 0
              ? AppTheme.warningBg
              : const Color(0xFFDBEAFE),
          onTap: () => _navigate(ApprovalQueueScreen(session: widget.session)),
        )
      else if (user.canEntryNew)
        _ModuleItem(
          title: 'My Submissions & IDs',
          subtitle: 'Track Admin approval status & generated IDs',
          icon: Icons.assignment_turned_in_outlined,
          color: AppTheme.primaryBlue,
          bg: const Color(0xFFE0E7FF),
          onTap: () => _navigate(
            ApprovalQueueScreen(
              session: widget.session,
              mySubmissionsOnly: true,
            ),
          ),
        ),
      if (user.canManageClients)
        _ModuleItem(
          title: 'Add / Edit Client & Site',
          subtitle: 'Company-wise Clients, Banks & Client-wise Sites',
          icon: Icons.domain_add_outlined,
          color: const Color(0xFF0F766E),
          bg: const Color(0xFFCCFBF1),
          onTap: () => _navigate(ClientSiteScreen(session: widget.session)),
        ),
      if (user.canUpdateEmployee)
        _ModuleItem(
          title: 'Update Employee Details',
          subtitle: 'Search by ID, view profile & edit records',
          icon: Icons.manage_accounts_outlined,
          color: AppTheme.primaryBlue,
          bg: const Color(0xFFE0E7FF),
          onTap: () => _navigate(EmployeeSearchScreen(session: widget.session)),
        ),
      if (user.canViewReports)
        _ModuleItem(
          title: 'Reports & Downloads',
          subtitle: 'ID Card, A4 Bio-Data & F&F Settlement PDFs',
          icon: Icons.assessment_outlined,
          color: AppTheme.accentTeal,
          bg: const Color(0xFFCCFBF1),
          onTap: () => _navigate(ReportsScreen(session: widget.session)),
        ),
      if (user.canUpdateLeft)
        _ModuleItem(
          title: 'Update Left Employee',
          subtitle: 'Exit date, leaving reason & F&F clearance',
          icon: Icons.person_remove_outlined,
          color: AppTheme.warningAmber,
          bg: AppTheme.warningBg,
          onTap: () => _navigate(LeftEmployeeScreen(session: widget.session)),
        ),
      if (user.canManageUsers)
        _ModuleItem(
          title: 'User Access Control',
          subtitle: 'Add staff logins & assign module permissions',
          icon: Icons.admin_panel_settings_outlined,
          color: const Color(0xFF6D28D9),
          bg: const Color(0xFFEDE9FE),
          onTap: () =>
              _navigate(UserManagementScreen(session: widget.session)),
        ),
      if (user.canAdminSettings)
        _ModuleItem(
          title: 'Admin Settings',
          subtitle: 'Company profile, ID prefix & master dropdowns',
          icon: Icons.tune_rounded,
          color: const Color(0xFF0369A1),
          bg: const Color(0xFFE0F2FE),
          onTap: () => _navigate(AdminSettingsScreen(session: widget.session)),
        ),
      if (user.canBackupRestore)
        _ModuleItem(
          title: 'Backup & Restore',
          subtitle: 'Full ZIP export/import (SQLite DB + attachments)',
          icon: Icons.cloud_done_outlined,
          color: AppTheme.successGreen,
          bg: AppTheme.successBg,
          onTap: () => _navigate(BackupRestoreScreen(session: widget.session)),
        ),
      _ModuleItem(
        title: 'App Updates',
        subtitle: _remoteUpdate?.hasUpdate == true
            ? 'New v${_remoteUpdate!.version} ready — Auto-backup & update'
            : 'Check latest changes & update safely',
        icon: Icons.system_update_alt_rounded,
        color: _remoteUpdate?.hasUpdate == true
            ? AppTheme.successGreen
            : AppTheme.primaryNavy,
        bg: _remoteUpdate?.hasUpdate == true
            ? AppTheme.successBg
            : AppTheme.surfaceTint,
        onTap: () => _navigate(
          AppUpdateScreen(
            session: widget.session,
            initialInfo: _remoteUpdate,
          ),
        ),
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        titleSpacing: 16,
        title: Row(
          children: [
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                color: AppTheme.surfaceTint,
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: AppTheme.borderSlate),
              ),
              clipBehavior: Clip.antiAlias,
              child: _logoFile != null
                  ? Image.file(_logoFile!, fit: BoxFit.cover)
                  : const Icon(Icons.apartment_rounded,
                      size: 20, color: AppTheme.primaryNavy),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    settings.companyName,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 15.5,
                      fontWeight: FontWeight.w700,
                      color: AppTheme.textPrimary,
                    ),
                  ),
                  Text(
                    '${user.fullName} • ${user.role.toUpperCase()}',
                    style: const TextStyle(
                      fontSize: 11.5,
                      color: AppTheme.textSecondary,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'App Updates',
            icon: Icon(
              Icons.system_update_rounded,
              color: _remoteUpdate?.hasUpdate == true
                  ? AppTheme.successGreen
                  : AppTheme.primaryNavy,
            ),
            onPressed: () => _navigate(
              AppUpdateScreen(
                session: widget.session,
                initialInfo: _remoteUpdate,
              ),
            ),
          ),
          IconButton(
            tooltip: 'Refresh',
            icon: const Icon(Icons.refresh_rounded),
            onPressed: _refreshAll,
          ),
          IconButton(
            tooltip: 'Logout',
            icon: const Icon(Icons.logout_rounded),
            onPressed: widget.session.logout,
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _refreshAll,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (widget.session.trialStatus != null &&
                !widget.session.trialStatus!.isActivated) ...[
              InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: _showActivateDialog,
                child: Container(
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.symmetric(
                      horizontal: 12, vertical: 10),
                  decoration: BoxDecoration(
                    color: AppTheme.warningBg,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: const Color(0xFFFCD34D)),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.timer_outlined,
                          color: AppTheme.warningAmber, size: 19),
                      const SizedBox(width: 9),
                      Expanded(
                        child: Text(
                          '15-Day Client Demo • ${widget.session.trialStatus!.daysLeft} days (${widget.session.trialStatus!.hoursLeft}h) left — Tap to Activate',
                          style: const TextStyle(
                            color: AppTheme.warningAmber,
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      const Icon(Icons.key_outlined,
                          color: AppTheme.warningAmber, size: 18),
                    ],
                  ),
                ),
              ),
            ],
            if (_remoteUpdate?.hasUpdate == true) ...[
              InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: () => _navigate(
                  AppUpdateScreen(
                    session: widget.session,
                    initialInfo: _remoteUpdate,
                  ),
                ),
                child: Container(
                  margin: const EdgeInsets.only(bottom: 12),
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppTheme.successBg,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: const Color(0xFF86EFAC)),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.system_update_rounded,
                          color: AppTheme.successGreen),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'New Update v${_remoteUpdate!.version} Available! Tap to view changes, auto-backup & update.',
                          style: const TextStyle(
                            color: AppTheme.successGreen,
                            fontSize: 12.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      const Icon(Icons.chevron_right_rounded,
                          color: AppTheme.successGreen),
                    ],
                  ),
                ),
              ),
            ],
            // Executive KPI Banner
            Container(
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  colors: [AppTheme.primaryNavy, Color(0xFF285192)],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text(
                        'Workforce Overview',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 9, vertical: 4),
                        decoration: BoxDecoration(
                          color: Colors.white.withOpacity(0.16),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Text(
                          'Prefix: ${settings.idPrefix}',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      _heroStat('Total Staff', '${stats.totalEmployees}'),
                      _heroStat('Active', '${stats.activeEmployees}'),
                      _heroStat('Left', '${stats.leftEmployees}'),
                      _heroStat('This Month', '${stats.joinedThisMonth}'),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),

            // Secondary Compliance & Operational KPIs
            Row(
              children: [
                Expanded(
                  child: _MiniKpiCard(
                    label: 'Pending Approval',
                    value: '${stats.pendingApprovals}',
                    icon: Icons.hourglass_top_rounded,
                    color: stats.pendingApprovals > 0
                        ? AppTheme.warningAmber
                        : AppTheme.successGreen,
                    bg: stats.pendingApprovals > 0
                        ? AppTheme.warningBg
                        : AppTheme.successBg,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _MiniKpiCard(
                    label: 'Pending F&F',
                    value: '${stats.pendingFnf}',
                    icon: Icons.pending_actions_rounded,
                    color: stats.pendingFnf > 0
                        ? AppTheme.dangerRed
                        : AppTheme.accentTeal,
                    bg: stats.pendingFnf > 0
                        ? AppTheme.dangerBg
                        : const Color(0xFFCCFBF1),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _MiniKpiCard(
                    label: 'App Users',
                    value: '${stats.activeUsers}',
                    icon: Icons.group_outlined,
                    color: AppTheme.primaryNavy,
                    bg: const Color(0xFFDBEAFE),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 20),

            const Text(
              'HR Modules',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: AppTheme.textPrimary,
              ),
            ),
            const SizedBox(height: 10),

            if (modules.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(18),
                  child: Text(
                    'No modules assigned to your account. Please contact Administrator.',
                    style: TextStyle(color: AppTheme.textSecondary),
                  ),
                ),
              )
            else
              GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: modules.length,
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 2,
                  crossAxisSpacing: 12,
                  mainAxisSpacing: 12,
                  childAspectRatio: 1.12,
                ),
                itemBuilder: (_, idx) {
                  final m = modules[idx];
                  return Card(
                    child: InkWell(
                      borderRadius: BorderRadius.circular(14),
                      onTap: m.onTap,
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Container(
                              padding: const EdgeInsets.all(9),
                              decoration: BoxDecoration(
                                color: m.bg,
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: Icon(m.icon, color: m.color, size: 22),
                            ),
                            const Spacer(),
                            Text(
                              m.title,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                                color: AppTheme.textPrimary,
                              ),
                            ),
                            const SizedBox(height: 3),
                            Text(
                              m.subtitle,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                fontSize: 11.5,
                                color: AppTheme.textSecondary,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              ),

            if (user.isAdmin && _recentLogs.isNotEmpty) ...[
              const SizedBox(height: 22),
              const Text(
                'Recent Activity Log',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: AppTheme.textPrimary,
                ),
              ),
              const SizedBox(height: 10),
              Card(
                child: Column(
                  children: _recentLogs.map((log) {
                    return ListTile(
                      dense: true,
                      leading: const Icon(Icons.history_rounded,
                          size: 18, color: AppTheme.primaryNavy),
                      title: Text(
                        log.details,
                        style: const TextStyle(
                          fontSize: 13,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      subtitle: Text(
                        'By ${log.performedBy} • ${log.createdAt.split('T').first}',
                        style: const TextStyle(fontSize: 11.5),
                      ),
                    );
                  }).toList(),
                ),
              ),
            ],
            const SizedBox(height: 20),
          ],
        ),
      ),
    );
  }

  Widget _heroStat(String label, String value) {
    return Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            value,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 22,
              fontWeight: FontWeight.w800,
            ),
          ),
          Text(
            label,
            style: const TextStyle(
              color: Color(0xFFDBEAFE),
              fontSize: 11.5,
              fontWeight: FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }
}

class _MiniKpiCard extends StatelessWidget {
  const _MiniKpiCard({
    required this.label,
    required this.value,
    required this.icon,
    required this.color,
    required this.bg,
  });

  final String label;
  final String value;
  final IconData icon;
  final Color color;
  final Color bg;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(11),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                color: bg,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Icon(icon, size: 16, color: color),
            ),
            const SizedBox(height: 8),
            Text(
              value,
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w800,
                color: AppTheme.textPrimary,
              ),
            ),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 11,
                color: AppTheme.textSecondary,
                fontWeight: FontWeight.w500,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ModuleItem {
  const _ModuleItem({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.color,
    required this.bg,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final Color color;
  final Color bg;
  final VoidCallback onTap;
}
