import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'app_update_screen.dart';
import 'backup_settings_screen.dart';
import 'brand_master_screen.dart';
import 'inventory_screen.dart';
import 'reports_screen.dart';
import 'sales_screen.dart';
import 'stock_movement_screen.dart';
import 'team_access_screen.dart';

class DashboardScreen extends StatefulWidget {
  final VoidCallback onOpenInventoryLowStock;
  final ValueChanged<AppModule> onOpenModule;
  const DashboardScreen({
    super.key,
    required this.onOpenInventoryLowStock,
    required this.onOpenModule,
  });

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  TimePeriod _period = TimePeriod.monthly;

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    if (!provider.canView(AppModule.dashboard)) {
      return const Scaffold(
        body: SafeArea(child: PermissionDeniedView(moduleName: 'Dashboard')),
      );
    }

    final salesForPeriod = provider.salesForPeriod(_period);
    final revenue = provider.salesRevenueForPeriod(_period);
    final profit = provider.salesProfitForPeriod(_period);
    final inSheets = provider.stockInSheetsForPeriod(_period);
    final outSheets = provider.stockOutSheetsForPeriod(_period);
    final lowStock = provider.lowStockProducts;

    return Scaffold(
      backgroundColor: AppColors.background,
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: provider.refreshAll,
          color: AppColors.primary,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 28),
            children: [
              _buildHeader(context, provider),
              const SizedBox(height: 10),
              _buildCloudSyncBar(context, provider),
              if (provider.hasAppUpdate) ...[
                const SizedBox(height: 10),
                _buildUpdateAlertBanner(context, provider),
              ],
              const SizedBox(height: 12),
              PeriodFilterBar(
                selected: _period,
                onChanged: (p) => setState(() => _period = p),
              ),
              const SizedBox(height: 14),
              _buildKpiGrid(
                context,
                provider,
                revenue: revenue,
                profit: profit,
                saleCount: salesForPeriod.length,
                inSheets: inSheets,
                outSheets: outSheets,
                lowStockCount: lowStock.length,
              ),
              const SizedBox(height: 18),
              const SectionHeader(title: 'Quick Actions'),
              const SizedBox(height: 10),
              _buildQuickActions(context, provider),
              const SizedBox(height: 20),
              _buildStockChartCard(provider),
              if (lowStock.isNotEmpty) ...[
                const SizedBox(height: 20),
                SectionHeader(
                  title: 'Low Stock Alerts (${lowStock.length})',
                  actionLabel: 'View All',
                  onAction: widget.onOpenInventoryLowStock,
                ),
                const SizedBox(height: 10),
                ...lowStock.take(4).map((p) => Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: ClickableCard(
                        onTap: () => showProductDetailSheet(context, p),
                        borderColor: AppColors.amber.withOpacity(0.5),
                        color: const Color(0xFFFFFBF2),
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.all(9),
                              decoration: BoxDecoration(
                                color: AppColors.amberSoft,
                                borderRadius: BorderRadius.circular(10),
                              ),
                              child: const Icon(
                                Icons.warning_amber_rounded,
                                color: AppColors.amber,
                                size: 20,
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    p.name,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w700,
                                      fontSize: 13.5,
                                    ),
                                  ),
                                  Text(
                                    '${p.thickness} • ${p.sheetSize} • ${p.godownLocation}',
                                    style: const TextStyle(
                                      fontSize: 11.5,
                                      color: AppColors.textSecondary,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Text(
                                  '${p.stockQty} sheets',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    color: AppColors.red,
                                    fontSize: 13.5,
                                  ),
                                ),
                                Text(
                                  'Min: ${p.minStockAlert}',
                                  style: const TextStyle(
                                    fontSize: 11,
                                    color: AppColors.textSecondary,
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                    )),
              ],
              const SizedBox(height: 20),
              SectionHeader(
                title: 'Recent Stock Movements',
                actionLabel: provider.canView(AppModule.stock) ? 'See All' : null,
                onAction: provider.canView(AppModule.stock)
                    ? () => widget.onOpenModule(AppModule.stock)
                    : null,
              ),
              const SizedBox(height: 10),
              if (provider.movements.isEmpty)
                const ClickableCard(
                  child: Text(
                    'No stock movements recorded yet.',
                    style: TextStyle(color: AppColors.textSecondary),
                  ),
                )
              else
                ...provider.movements.take(5).map(
                      (m) => Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: ClickableCard(
                          onTap: () => showMovementDetailDialog(context, m),
                          child: Row(
                            children: [
                              StatusBadge.movement(m.type),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      m.productName,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.w700,
                                        fontSize: 13.5,
                                      ),
                                    ),
                                    Text(
                                      '${m.partyName.isNotEmpty ? m.partyName : m.godownLocation} • ${AppFormatters.shortDate(m.createdAt)}',
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        fontSize: 11.5,
                                        color: AppColors.textSecondary,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 8),
                              Text(
                                '${m.type == 'IN' ? '+' : '-'}${m.quantity}',
                                style: TextStyle(
                                  fontWeight: FontWeight.w800,
                                  fontSize: 15,
                                  color: m.type == 'IN'
                                      ? AppColors.emerald
                                      : AppColors.red,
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
      ),
    );
  }

  Widget _buildHeader(BuildContext context, AppProvider provider) {
    final user = provider.currentUser!;
    return Row(
      children: [
        const ShriShyamLogoAvatar(size: 44, borderRadius: 14),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                provider.businessName,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.w800,
                  color: AppColors.textPrimary,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                'Welcome, ${user.name}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 12.5,
                  color: AppColors.textSecondary,
                ),
              ),
            ],
          ),
        ),
        InkWell(
          onTap: () => _showAccountMenu(context, provider),
          borderRadius: BorderRadius.circular(24),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
            decoration: BoxDecoration(
              color: user.isAdmin ? AppColors.primarySoft : AppColors.emeraldSoft,
              borderRadius: BorderRadius.circular(24),
              border: Border.all(
                color: user.isAdmin
                    ? AppColors.primary.withOpacity(0.35)
                    : AppColors.emerald.withOpacity(0.35),
              ),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  user.isAdmin
                      ? Icons.admin_panel_settings_rounded
                      : Icons.badge_rounded,
                  size: 16,
                  color: user.isAdmin ? AppColors.primary : AppColors.emerald,
                ),
                const SizedBox(width: 5),
                Text(
                  user.isAdmin ? 'Admin' : 'Staff',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: user.isAdmin ? AppColors.primary : AppColors.emerald,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildCloudSyncBar(BuildContext context, AppProvider provider) {
    final connected = provider.isCloudConnected;
    final syncedAt = provider.lastSyncedAt;
    final statusText = connected
        ? (syncedAt != null
            ? 'Live Sync (${provider.syncGodownId}) • ${DateFormat('hh:mm a').format(syncedAt)}'
            : 'Live Sync Active • ${provider.syncGodownId}')
        : 'Cloud Sync (${provider.syncGodownId}) • Tap to sync';
    final tint = connected ? AppColors.emerald : AppColors.amber;
    final bg = connected ? AppColors.emeraldSoft : AppColors.amberSoft;

    return InkWell(
      onTap: () async {
        await provider.syncNow();
        if (!context.mounted) return;
        final err = provider.lastSyncError;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              err == null || err.isEmpty
                  ? 'Synced with cloud (${provider.syncGodownId})'
                  : 'Sync issue: $err',
            ),
          ),
        );
      },
      borderRadius: BorderRadius.circular(12),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: tint.withOpacity(0.3)),
        ),
        child: Row(
          children: [
            Icon(
              connected ? Icons.cloud_done_rounded : Icons.cloud_sync_rounded,
              size: 17,
              color: tint,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                statusText,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: tint,
                ),
              ),
            ),
            Text(
              'Sync Now',
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w800,
                color: tint,
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildUpdateAlertBanner(BuildContext context, AppProvider provider) {
    final info = provider.availableUpdate;
    if (info == null || !info.hasUpdate) return const SizedBox.shrink();
    final firstChange = info.changes.isNotEmpty
        ? info.changes.first
        : 'New improvements & fixes available';

    return InkWell(
      onTap: () => Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => AppUpdateScreen(initialInfo: info),
        ),
      ),
      borderRadius: BorderRadius.circular(12),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: AppColors.primarySoft,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: AppColors.primary.withOpacity(0.45)),
        ),
        child: Row(
          children: [
            const CircleAvatar(
              radius: 16,
              backgroundColor: AppColors.primary,
              child: Icon(Icons.system_update_rounded,
                  size: 18, color: Colors.white),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'App Update Available: v${info.version}',
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w800,
                      color: AppColors.primary,
                    ),
                  ),
                  Text(
                    firstChange,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 11.5,
                      color: AppColors.textPrimary,
                    ),
                  ),
                ],
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
              decoration: BoxDecoration(
                color: AppColors.emerald,
                borderRadius: BorderRadius.circular(20),
              ),
              child: const Text(
                'Update',
                style: TextStyle(
                  color: Colors.white,
                  fontSize: 11.5,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _showAccountMenu(BuildContext context, AppProvider provider) {
    final user = provider.currentUser!;
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                CircleAvatar(
                  radius: 24,
                  backgroundColor:
                      user.isAdmin ? AppColors.primary : AppColors.emerald,
                  child: Icon(
                    user.isAdmin
                        ? Icons.admin_panel_settings_rounded
                        : Icons.person_rounded,
                    color: Colors.white,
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
                          fontSize: 16,
                        ),
                      ),
                      Text(
                        '${user.designation} • ${user.isAdmin ? "Full Control" : "Permission Controlled"}',
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: AppColors.textSecondary,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (user.isAdmin)
              ListTile(
                leading: const Icon(Icons.manage_accounts_rounded,
                    color: AppColors.primary),
                title: const Text('Team & Access Permissions'),
                subtitle:
                    const Text('Control View / Create / Edit / Delete access'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (_) => const TeamAccessScreen()),
                  );
                },
              ),
            if (provider.canView(AppModule.backup))
              ListTile(
                leading: const Icon(Icons.backup_rounded,
                    color: AppColors.emerald),
                title: const Text('Local Backup & Godown Settings'),
                subtitle: const Text('Save JSON backup or restore data'),
                trailing: const Icon(Icons.chevron_right_rounded),
                onTap: () {
                  Navigator.pop(ctx);
                  Navigator.push(
                    context,
                    MaterialPageRoute(
                        builder: (_) => const BackupSettingsScreen()),
                  );
                },
              ),
            const Divider(height: 20),
            ListTile(
              leading:
                  const Icon(Icons.swap_horiz_rounded, color: AppColors.blue),
              title: const Text('Switch User / Lock App'),
              subtitle: const Text('Sign in as Admin or another Employee'),
              onTap: () {
                Navigator.pop(ctx);
                provider.logout();
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildKpiGrid(
    BuildContext context,
    AppProvider provider, {
    required double revenue,
    required double profit,
    required int saleCount,
    required int inSheets,
    required int outSheets,
    required int lowStockCount,
  }) {
    return GridView.builder(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        mainAxisSpacing: 10,
        crossAxisSpacing: 10,
        mainAxisExtent: 142,
      ),
      itemCount: 4,
      itemBuilder: (_, index) {
        final cards = [
          KpiMetricCard(
            title: '${_period.label} Sales',
            value: AppFormatters.currency(revenue),
            subtitle: provider.canViewProfit
                ? 'Est. Profit: ${AppFormatters.currency(profit)}'
                : '$saleCount Invoices',
            icon: Icons.point_of_sale_rounded,
            accentColor: AppColors.emerald,
            softBgColor: AppColors.emeraldSoft,
            onTap: provider.canView(AppModule.sales)
                ? () => widget.onOpenModule(AppModule.sales)
                : null,
          ),
          KpiMetricCard(
            title: 'Total Stock',
            value: '${AppFormatters.number(provider.totalSheetsInStock)} sheets',
            subtitle: provider.canViewProfit
                ? 'Val: ${AppFormatters.currency(provider.totalInventoryCostValue)}'
                : AppFormatters.sqFt(provider.totalSqFtInStock),
            icon: Icons.inventory_2_rounded,
            accentColor: AppColors.primary,
            softBgColor: AppColors.primarySoft,
            onTap: provider.canView(AppModule.inventory)
                ? () => widget.onOpenModule(AppModule.inventory)
                : null,
          ),
          KpiMetricCard(
            title: '${_period.label} Stock Flow',
            value: '+$inSheets / -$outSheets',
            subtitle: 'Inward vs Outward sheets',
            icon: Icons.swap_vert_rounded,
            accentColor: AppColors.blue,
            softBgColor: AppColors.blueSoft,
            onTap: provider.canView(AppModule.stock)
                ? () => widget.onOpenModule(AppModule.stock)
                : null,
          ),
          KpiMetricCard(
            title: 'Low Stock Alerts',
            value: '$lowStockCount items',
            subtitle: lowStockCount > 0 ? 'Tap to review reorder' : 'All stocked',
            icon: Icons.notifications_active_rounded,
            accentColor: lowStockCount > 0 ? AppColors.amber : AppColors.emerald,
            softBgColor:
                lowStockCount > 0 ? AppColors.amberSoft : AppColors.emeraldSoft,
            onTap: provider.canView(AppModule.inventory)
                ? widget.onOpenInventoryLowStock
                : null,
          ),
        ];
        return cards[index];
      },
    );
  }

  Widget _buildQuickActions(BuildContext context, AppProvider provider) {
    final actions = <_QuickActionItem>[
      if (provider.canCreate(AppModule.sales))
        _QuickActionItem(
          label: 'New Sale',
          icon: Icons.receipt_long_rounded,
          color: AppColors.emerald,
          bg: AppColors.emeraldSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const NewSaleScreen()),
          ),
        ),
      if (provider.canCreate(AppModule.stock))
        _QuickActionItem(
          label: 'Stock In',
          icon: Icons.add_box_rounded,
          color: AppColors.blue,
          bg: AppColors.blueSoft,
          onTap: () => showStockEntrySheet(context, initialType: 'IN'),
        ),
      if (provider.canCreate(AppModule.stock))
        _QuickActionItem(
          label: 'Stock Out',
          icon: Icons.indeterminate_check_box_rounded,
          color: AppColors.amber,
          bg: AppColors.amberSoft,
          onTap: () => showStockEntrySheet(context, initialType: 'OUT'),
        ),
      if (provider.canCreate(AppModule.inventory))
        _QuickActionItem(
          label: 'Add Item',
          icon: Icons.layers_rounded,
          color: const Color(0xFF7C3AED),
          bg: const Color(0xFFF3E8FF),
          onTap: () => showProductFormSheet(context),
        ),
      if (provider.canView(AppModule.inventory))
        _QuickActionItem(
          label: 'Category Pages',
          icon: Icons.category_rounded,
          color: AppColors.primary,
          bg: AppColors.primarySoft,
          onTap: () => widget.onOpenModule(AppModule.inventory),
        ),
      if (provider.canView(AppModule.inventory))
        _QuickActionItem(
          label: 'Brands',
          icon: Icons.verified_outlined,
          color: AppColors.emerald,
          bg: AppColors.emeraldSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const BrandMasterScreen()),
          ),
        ),
      if (provider.canView(AppModule.reports))
        _QuickActionItem(
          label: 'Reports',
          icon: Icons.bar_chart_rounded,
          color: AppColors.blue,
          bg: AppColors.blueSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const ReportsScreen()),
          ),
        ),
      if (provider.isAdmin)
        _QuickActionItem(
          label: 'Team Access',
          icon: Icons.admin_panel_settings_rounded,
          color: AppColors.red,
          bg: AppColors.redSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const TeamAccessScreen()),
          ),
        ),
      if (provider.canView(AppModule.backup))
        _QuickActionItem(
          label: 'Local Backup',
          icon: Icons.cloud_done_rounded,
          color: AppColors.emerald,
          bg: AppColors.emeraldSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const BackupSettingsScreen()),
          ),
        ),
    ];

    return Wrap(
      spacing: 10,
      runSpacing: 10,
      children: actions.map((item) {
        final width = (MediaQuery.of(context).size.width - 32 - 30) / 4;
        return SizedBox(
          width: width.clamp(74.0, 120.0),
          child: ClickableCard(
            onTap: item.onTap,
            padding: const EdgeInsets.symmetric(vertical: 11, horizontal: 6),
            child: Column(
              children: [
                Container(
                  padding: const EdgeInsets.all(9),
                  decoration: BoxDecoration(
                    color: item.bg,
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: Icon(item.icon, size: 20, color: item.color),
                ),
                const SizedBox(height: 6),
                Text(
                  item.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                    color: AppColors.textPrimary,
                  ),
                ),
              ],
            ),
          ),
        );
      }).toList(),
    );
  }

  Widget _buildStockChartCard(AppProvider provider) {
    final now = DateTime.now();
    final List<ChartBarDatum> bars = [];
    for (int i = 6; i >= 0; i--) {
      final day = DateTime(now.year, now.month, now.day)
          .subtract(Duration(days: i));
      final next = day.add(const Duration(days: 1));
      final dayMoves = provider.movements.where(
        (m) => !m.createdAt.isBefore(day) && m.createdAt.isBefore(next),
      );
      final inQty = dayMoves
          .where((m) => m.type == 'IN')
          .fold<double>(0, (s, m) => s + m.quantity);
      final outQty = dayMoves
          .where((m) => m.type == 'OUT' || m.type == 'DAMAGE')
          .fold<double>(0, (s, m) => s + m.quantity);

      bars.add(ChartBarDatum(
        label: DateFormat('E').format(day),
        primaryValue: inQty,
        secondaryValue: outQty,
      ));
    }

    return ClickableCard(
      onTap: provider.canView(AppModule.stock)
          ? () => widget.onOpenModule(AppModule.stock)
          : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                '7-Day Stock In vs Out',
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w700,
                  color: AppColors.textPrimary,
                ),
              ),
              Text(
                'Tap bars',
                style: TextStyle(
                  fontSize: 11.5,
                  color: AppColors.textMuted,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          DualMiniBarChart(
            data: bars,
            primaryLabel: 'Stock In',
            secondaryLabel: 'Stock Out',
            unitSuffix: ' sh',
          ),
        ],
      ),
    );
  }
}

class _QuickActionItem {
  final String label;
  final IconData icon;
  final Color color;
  final Color bg;
  final VoidCallback onTap;

  _QuickActionItem({
    required this.label,
    required this.icon,
    required this.color,
    required this.bg,
    required this.onTap,
  });
}
