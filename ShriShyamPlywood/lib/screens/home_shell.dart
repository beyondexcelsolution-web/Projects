import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../models/models.dart';
import '../providers/app_provider.dart';
import '../theme/app_theme.dart';
import '../widgets/common_widgets.dart';
import 'app_update_screen.dart';
import 'backup_settings_screen.dart';
import 'brand_master_screen.dart';
import 'category_master_screen.dart';
import 'dashboard_screen.dart';
import 'inventory_screen.dart';
import 'reports_screen.dart';
import 'sales_screen.dart';
import 'stock_movement_screen.dart';
import 'team_access_screen.dart';

class _HomeTab {
  final String key;
  final Widget page;
  final BottomNavigationBarItem item;
  const _HomeTab({
    required this.key,
    required this.page,
    required this.item,
  });
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  bool _inventoryLowStockFilter = false;

  void _openModule(
    AppProvider provider,
    List<_HomeTab> tabs,
    AppModule module, {
    bool lowStockOnly = false,
  }) {
    final targetKey = switch (module) {
      AppModule.dashboard => 'dashboard',
      AppModule.inventory => 'inventory',
      AppModule.stock => 'stock',
      AppModule.sales => 'sales',
      _ => 'more',
    };
    final targetIdx = tabs.indexWhere((t) => t.key == targetKey);
    if (targetIdx == -1) return;
    setState(() => _inventoryLowStockFilter = lowStockOnly);
    provider.setTab(targetIdx);
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    late final List<_HomeTab> tabs;
    tabs = [
      if (provider.canView(AppModule.dashboard))
        _HomeTab(
          key: 'dashboard',
          page: DashboardScreen(
            onOpenInventoryLowStock: () => _openModule(
              provider,
              tabs,
              AppModule.inventory,
              lowStockOnly: true,
            ),
            onOpenModule: (m) => _openModule(provider, tabs, m),
          ),
          item: const BottomNavigationBarItem(
            icon: Icon(Icons.dashboard_outlined),
            activeIcon: Icon(Icons.dashboard_rounded),
            label: 'Dashboard',
          ),
        ),
      if (provider.canView(AppModule.inventory))
        _HomeTab(
          key: 'inventory',
          page: InventoryScreen(initialLowStockOnly: _inventoryLowStockFilter),
          item: const BottomNavigationBarItem(
            icon: Icon(Icons.layers_outlined),
            activeIcon: Icon(Icons.layers_rounded),
            label: 'Categories',
          ),
        ),
      if (provider.canView(AppModule.stock))
        const _HomeTab(
          key: 'stock',
          page: StockMovementScreen(),
          item: BottomNavigationBarItem(
            icon: Icon(Icons.swap_vert_rounded),
            activeIcon: Icon(Icons.swap_vertical_circle_rounded),
            label: 'Stock In/Out',
          ),
        ),
      if (provider.canView(AppModule.sales))
        const _HomeTab(
          key: 'sales',
          page: SalesScreen(),
          item: BottomNavigationBarItem(
            icon: Icon(Icons.receipt_long_outlined),
            activeIcon: Icon(Icons.receipt_long_rounded),
            label: 'Sales',
          ),
        ),
      _HomeTab(
        key: 'more',
        page: const _MoreHubScreen(),
        item: BottomNavigationBarItem(
          icon: Badge(
            isLabelVisible: provider.hasAppUpdate,
            label: const Text('1'),
            child: const Icon(Icons.grid_view_outlined),
          ),
          activeIcon: Badge(
            isLabelVisible: provider.hasAppUpdate,
            label: const Text('1'),
            child: const Icon(Icons.grid_view_rounded),
          ),
          label: 'More',
        ),
      ),
    ];

    final currentIdx = provider.selectedTabIndex.clamp(0, tabs.length - 1);

    return Scaffold(
      body: IndexedStack(
        index: currentIdx,
        children: tabs.map((t) => t.page).toList(),
      ),
      bottomNavigationBar: tabs.length < 2
          ? null
          : Container(
              decoration: const BoxDecoration(
                border: Border(top: BorderSide(color: AppColors.border)),
              ),
              child: BottomNavigationBar(
                currentIndex: currentIdx,
                onTap: (i) {
                  if (tabs[i].key != 'inventory' && _inventoryLowStockFilter) {
                    setState(() => _inventoryLowStockFilter = false);
                  }
                  provider.setTab(i);
                },
                items: tabs.map((t) => t.item).toList(),
              ),
            ),
    );
  }
}

class _MoreHubScreen extends StatelessWidget {
  const _MoreHubScreen();

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final user = provider.currentUser!;

    final items = <_HubTile>[
      if (provider.canView(AppModule.reports))
        _HubTile(
          title: 'Multiple Reports & CSV',
          subtitle: 'Sales, Stock Flow, Valuation, Reorder, Profit',
          icon: Icons.bar_chart_rounded,
          color: AppColors.blue,
          bg: AppColors.blueSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const ReportsScreen()),
          ),
        ),
      if (provider.canView(AppModule.inventory))
        _HubTile(
          title: 'Category Master',
          subtitle: 'Add, edit & delete item categories',
          icon: Icons.category_rounded,
          color: AppColors.primary,
          bg: AppColors.primarySoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const CategoryMasterScreen()),
          ),
        ),
      if (provider.canView(AppModule.inventory))
        _HubTile(
          title: 'Brand Master',
          subtitle: 'Add, edit & delete your plywood & hardware brands',
          icon: Icons.verified_outlined,
          color: AppColors.emerald,
          bg: AppColors.emeraldSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const BrandMasterScreen()),
          ),
        ),
      if (provider.isAdmin)
        _HubTile(
          title: 'Team & Access Control',
          subtitle: 'Manage employee PINs & View/Edit/Delete rights',
          icon: Icons.admin_panel_settings_rounded,
          color: AppColors.red,
          bg: AppColors.redSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const TeamAccessScreen()),
          ),
        ),
      if (provider.canView(AppModule.backup))
        _HubTile(
          title: 'Local Backup & Settings',
          subtitle: 'Export JSON backup, restore & godown profile',
          icon: Icons.backup_rounded,
          color: AppColors.emerald,
          bg: AppColors.emeraldSoft,
          onTap: () => Navigator.push(
            context,
            MaterialPageRoute(builder: (_) => const BackupSettingsScreen()),
          ),
        ),
      _HubTile(
        title: 'App Updates',
        subtitle: provider.hasAppUpdate
            ? 'New v${provider.availableUpdate!.version} ready • Auto-backup & update'
            : 'Check new updates, view changes & install safely',
        icon: Icons.system_update_rounded,
        color: provider.hasAppUpdate ? AppColors.emerald : AppColors.blue,
        bg: provider.hasAppUpdate ? AppColors.emeraldSoft : AppColors.blueSoft,
        badgeText: provider.hasAppUpdate ? 'NEW' : null,
        onTap: () => Navigator.push(
          context,
          MaterialPageRoute(
            builder: (_) => AppUpdateScreen(initialInfo: provider.availableUpdate),
          ),
        ),
      ),
    ];

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(title: const Text('Godown Modules')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
        children: [
          ClickableCard(
            onTap: provider.logout,
            color: AppColors.surfaceAlt,
            child: Row(
              children: [
                CircleAvatar(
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
                            fontWeight: FontWeight.w700, fontSize: 15),
                      ),
                      Text(
                        '${user.designation} • Tap to switch account',
                        style: const TextStyle(
                            fontSize: 12, color: AppColors.textSecondary),
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.logout_rounded, color: AppColors.primary),
              ],
            ),
          ),
          const SizedBox(height: 16),
          if (provider.demoTrialStatus != null) ...[
            Container(
              margin: const EdgeInsets.only(bottom: 12),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
              decoration: BoxDecoration(
                color: AppColors.amberSoft,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.amber.withOpacity(0.35)),
              ),
              child: Row(
                children: [
                  const Icon(Icons.timer_outlined,
                      size: 18, color: AppColors.amber),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '${provider.demoTrialStatus!.badgeText} (Expires ${AppFormatters.date(provider.demoTrialStatus!.expiryAt)})',
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: AppColors.amber,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
          ...items.map((item) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: ClickableCard(
                  onTap: item.onTap,
                  child: Row(
                    children: [
                      Container(
                        padding: const EdgeInsets.all(11),
                        decoration: BoxDecoration(
                          color: item.bg,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Icon(item.icon, color: item.color, size: 24),
                      ),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Flexible(
                                  child: Text(item.title,
                                      style: const TextStyle(
                                          fontWeight: FontWeight.w700,
                                          fontSize: 15)),
                                ),
                                if (item.badgeText != null) ...[
                                  const SizedBox(width: 8),
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                        horizontal: 7, vertical: 2),
                                    decoration: BoxDecoration(
                                      color: AppColors.emerald,
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      item.badgeText!,
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 10,
                                        fontWeight: FontWeight.w800,
                                      ),
                                    ),
                                  ),
                                ],
                              ],
                            ),
                            const SizedBox(height: 2),
                            Text(item.subtitle,
                                style: const TextStyle(
                                    fontSize: 12.5,
                                    color: AppColors.textSecondary)),
                          ],
                        ),
                      ),
                      const Icon(Icons.chevron_right_rounded,
                          color: AppColors.textMuted),
                    ],
                  ),
                ),
              )),
        ],
      ),
    );
  }
}

class _HubTile {
  final String title;
  final String subtitle;
  final IconData icon;
  final Color color;
  final Color bg;
  final String? badgeText;
  final VoidCallback onTap;

  const _HubTile({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.color,
    required this.bg,
    this.badgeText,
    required this.onTap,
  });
}
