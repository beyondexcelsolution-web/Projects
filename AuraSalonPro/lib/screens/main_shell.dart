import 'package:flutter/material.dart';

import '../services/salon_repository.dart';
import '../theme/app_theme.dart';
import 'detailed_reports_screen.dart';
import 'inventory_screen.dart';
import 'owner_dashboard_screen.dart';
import 'reminders_screen.dart';
import 'visits_flow_screen.dart';

class MainShell extends StatefulWidget {
  final SalonRepository repo;
  const MainShell({super.key, required this.repo});

  @override
  State<MainShell> createState() => _MainShellState();
}

class _MainShellState extends State<MainShell> {
  int _index = 0;
  int _visitsTab = 0;
  int _inventoryTab = 0;
  int _refreshNonce = 0;

  void _navigateOwner(int tab, {int subTab = 0}) {
    setState(() {
      _index = tab;
      if (tab == 1) _visitsTab = subTab;
      if (tab == 2) _inventoryTab = subTab;
      _refreshNonce++;
    });
  }

  @override
  Widget build(BuildContext context) {
    final user = widget.repo.currentUser!;
    if (user.isOwner) {
      final pages = [
        OwnerDashboardScreen(key: ValueKey('dash_$_refreshNonce'), repo: widget.repo, onNavigate: _navigateOwner),
        VisitsFlowScreen(key: ValueKey('visits_${_visitsTab}_$_refreshNonce'), repo: widget.repo, initialTab: _visitsTab, onDataChanged: () => setState(() => _refreshNonce++)),
        InventoryScreen(key: ValueKey('inv_${_inventoryTab}_$_refreshNonce'), repo: widget.repo, initialTab: _inventoryTab, onDataChanged: () => setState(() => _refreshNonce++)),
        RemindersScreen(key: ValueKey('rem_$_refreshNonce'), repo: widget.repo),
        DetailedReportsScreen(key: ValueKey('rep_$_refreshNonce'), repo: widget.repo),
      ];

      return Scaffold(
        body: pages[_index.clamp(0, pages.length - 1)],
        bottomNavigationBar: NavigationBar(
          selectedIndex: _index.clamp(0, pages.length - 1),
          backgroundColor: Colors.white,
          indicatorColor: AppColors.primaryLight,
          onDestinationSelected: (i) => setState(() => _index = i),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.dashboard_rounded), label: 'Home'),
            NavigationDestination(icon: Icon(Icons.spa_rounded), label: 'Visits'),
            NavigationDestination(icon: Icon(Icons.inventory_2_rounded), label: 'Inventory'),
            NavigationDestination(icon: Icon(Icons.chat_rounded), label: 'WhatsApp'),
            NavigationDestination(icon: Icon(Icons.bar_chart_rounded), label: 'Reports'),
          ],
        ),
      );
    }

    // Technician / Staff Role: Strictly privacy-locked (NO dashboard, NO reports, NO pre-bookings, NO customer directory!)
    final empPages = <Widget>[];
    final empNav = <NavigationDestination>[];

    empPages.add(VisitsFlowScreen(key: ValueKey('tech_jobs_$_refreshNonce'), repo: widget.repo, onDataChanged: () => setState(() => _refreshNonce++)));
    empNav.add(const NavigationDestination(icon: Icon(Icons.spa_rounded), label: 'My Jobs'));

    if (user.hasPerm('can_request_stock') || user.hasPerm('can_view_inventory')) {
      empPages.add(InventoryScreen(key: ValueKey('tech_stock_$_refreshNonce'), repo: widget.repo, onDataChanged: () => setState(() => _refreshNonce++)));
      empNav.add(const NavigationDestination(icon: Icon(Icons.inventory_2_rounded), label: 'Stock Issue'));
    }

    if (user.hasPerm('can_send_reminders')) {
      empPages.add(RemindersScreen(repo: widget.repo));
      empNav.add(const NavigationDestination(icon: Icon(Icons.chat_rounded), label: 'Reminders'));
    }

    empPages.add(_TechnicianProfileTab(repo: widget.repo));
    empNav.add(const NavigationDestination(icon: Icon(Icons.person_rounded), label: 'Access'));

    final safeIdx = _index.clamp(0, empPages.length - 1);
    return Scaffold(
      body: empPages[safeIdx],
      bottomNavigationBar: NavigationBar(
        selectedIndex: safeIdx,
        backgroundColor: Colors.white,
        indicatorColor: AppColors.accentPinkSoft,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: empNav,
      ),
    );
  }
}

class _TechnicianProfileTab extends StatelessWidget {
  final SalonRepository repo;
  const _TechnicianProfileTab({required this.repo});

  @override
  Widget build(BuildContext context) {
    final user = repo.currentUser!;
    return Scaffold(
      appBar: AppBar(title: const Text('My Access & Privacy Lock')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Container(
            padding: const EdgeInsets.all(18),
            decoration: BoxDecoration(gradient: AppColors.skyVioletGradient, borderRadius: BorderRadius.circular(22)),
            child: Row(
              children: [
                const CircleAvatar(radius: 26, backgroundColor: Colors.white, child: Icon(Icons.person_rounded, color: AppColors.primary, size: 30)),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(user.name, style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w900)),
                      Text('${user.designation} • @${user.username}', style: const TextStyle(color: Colors.white70, fontSize: 12)),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('Permissions Assigned by Owner', style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15)),
                  const SizedBox(height: 8),
                  _PermRow(label: 'Customer Name & Mobile Hidden', allowed: user.hideCustomerDetails, invertColor: true),
                  _PermRow(label: 'Create Walk-In Visits', allowed: user.hasPerm('can_create_visit')),
                  _PermRow(label: 'Collect Cash / UPI Payments', allowed: user.hasPerm('can_collect_payment')),
                  _PermRow(label: 'Raise Daily Stock Issue Alert', allowed: user.hasPerm('can_request_stock')),
                  _PermRow(label: 'View Stock Quantity', allowed: user.hasPerm('can_view_inventory')),
                  const Divider(),
                  const _PermRow(label: 'View Business Revenue & Reports', allowed: false),
                  const _PermRow(label: 'View WhatsApp Pre-Bookings', allowed: false),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(backgroundColor: AppColors.rose),
            onPressed: repo.logout,
            icon: const Icon(Icons.logout_rounded),
            label: const Text('Logout / Switch Role'),
          ),
        ],
      ),
    );
  }
}

class _PermRow extends StatelessWidget {
  final String label;
  final bool allowed;
  final bool invertColor;
  const _PermRow({required this.label, required this.allowed, this.invertColor = false});

  @override
  Widget build(BuildContext context) {
    final good = invertColor ? allowed : allowed;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Icon(invertColor ? Icons.shield_rounded : (good ? Icons.check_circle_rounded : Icons.lock_rounded),
              color: good ? AppColors.emerald : AppColors.rose, size: 18),
          const SizedBox(width: 8),
          Text(label, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}
