import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/trial_service.dart';
import '../theme/app_theme.dart';
import 'advances_screen.dart';
import 'backup_screen.dart';
import 'daily_entry_screen.dart';
import 'daily_sheet_editor.dart';
import 'dashboard_screen.dart';
import 'entity_list_screen.dart';
import 'expired_screen.dart';
import 'inventory_screen.dart';
import 'masters_hub_screen.dart';
import 'primary_list_screen.dart';
import 'report_screen.dart';
import 'sections_screen.dart';
import 'update_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with WidgetsBindingObserver {
  // routes: 'dashboard', 'people', 'daily', 'advances', 'inventory', 'sections',
  //         'masters', 'report', 'backup', 'update', or any key in kMasters
  String _route = 'dashboard';
  final List<String> _history = ['dashboard'];
  final _scaffoldKey = GlobalKey<ScaffoldState>();
  DateTime? _lastBackAt;

  final _dashKey = GlobalKey<DashboardScreenState>();
  final _peopleKey = GlobalKey<PrimaryListScreenState>();
  final _dailyKey = GlobalKey<DailyEntryScreenState>();
  final _advancesKey = GlobalKey<AdvancesScreenState>();
  final _inventoryKey = GlobalKey<InventoryScreenState>();
  final _sectionsKey = GlobalKey<SectionsScreenState>();
  final _mastersKey = GlobalKey<MastersHubScreenState>();
  final _reportKey = GlobalKey<ReportScreenState>();

  String? _repCat;
  String? _repFilter;
  String? _repStart;
  String? _repEnd;

  TrialInfo? _trial;
  bool _checkingTrial = kDemoMode;
  Timer? _trialTimer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    if (kDemoMode) {
      _initDemo();
      _trialTimer = Timer.periodic(const Duration(minutes: 5), (_) => _recheckTrial());
    }
  }

  @override
  void dispose() {
    _trialTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (kDemoMode && state == AppLifecycleState.resumed) {
      _recheckTrial();
    }
  }

  Future<void> _initDemo() async {
    final info = await TrialService.checkTrial();
    if (!info.expired) {
      await DatabaseHelper.instance.ensureDemoSeeded();
    }
    if (!mounted) return;
    setState(() {
      _trial = info;
      _checkingTrial = false;
    });
    if (!info.expired) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _reloadCurrent());
    }
  }

  Future<void> _recheckTrial() async {
    final info = await TrialService.checkTrial();
    if (!mounted) return;
    setState(() => _trial = info);
  }

  void _reloadCurrent([String? r]) {
    final route = r ?? _route;
    if (route == 'dashboard') _dashKey.currentState?.reload();
    if (route == 'people') _peopleKey.currentState?.reload();
    if (route == 'daily') _dailyKey.currentState?.reload();
    if (route == 'advances') _advancesKey.currentState?.reload();
    if (route == 'inventory') _inventoryKey.currentState?.reload();
    if (route == 'sections') _sectionsKey.currentState?.reload();
    if (route == 'masters') _mastersKey.currentState?.reload();
  }

  String get _pageTitle {
    switch (_route) {
      case 'dashboard':
        return 'Mahala Enterprises';
      case 'people':
        return 'Primary List';
      case 'daily':
        return 'Daily Entry (Date-Wise)';
      case 'advances':
        return 'Worker Advances';
      case 'inventory':
        return 'Owner Inventory';
      case 'sections':
        return 'Role & Farmer Sections';
      case 'masters':
        return 'Master Setup';
      case 'report':
        return 'Reports & Export';
      case 'backup':
        return 'Local Backup & Restore';
      case 'update':
        return 'App Updates';
      default:
        return kMasters[_route]?.title ?? 'Mahala Enterprises';
    }
  }

  int get _bottomIndex {
    switch (_route) {
      case 'dashboard':
        return 0;
      case 'people':
        return 1;
      case 'daily':
        return 2;
      case 'inventory':
        return 3;
      case 'sections':
        return 4;
      default:
        return 0;
    }
  }

  void _go(String route, {bool recordHistory = true}) {
    if (recordHistory && (_history.isEmpty || _history.last != route)) {
      _history.add(route);
      if (_history.length > 30) _history.removeAt(0);
    }
    setState(() => _route = route);
    WidgetsBinding.instance.addPostFrameCallback((_) => _reloadCurrent(route));
  }

  void _goBack() {
    if (_scaffoldKey.currentState?.isDrawerOpen == true) {
      Navigator.of(context).pop();
      return;
    }
    if (_history.length > 1) {
      _history.removeLast();
      _go(_history.last, recordHistory: false);
      return;
    }
    if (_route != 'dashboard') {
      _history
        ..clear()
        ..add('dashboard');
      _go('dashboard', recordHistory: false);
      return;
    }
    final now = DateTime.now();
    if (_lastBackAt != null && now.difference(_lastBackAt!).inSeconds < 2) {
      SystemNavigator.pop();
      return;
    }
    _lastBackAt = now;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        const SnackBar(
          content: Text('App band karne ke liye Back ek baar aur dabayein'),
          duration: Duration(seconds: 2),
          backgroundColor: AppColors.navy900,
        ),
      );
  }

  void _openReportWithFilter({String? cat, String? filterVal, String? start, String? end}) {
    _repCat = cat;
    _repFilter = filterVal;
    _repStart = start;
    _repEnd = end;
    _go('report');
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _reportKey.currentState?.applyFilter(cat: cat, filterVal: filterVal, start: start, end: end);
    });
  }

  Future<void> _quickNewSheet() async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => DailySheetEditor(initialDate: todayIso())),
    );
    if (changed == true) {
      _reloadCurrent();
    }
  }

  Widget _buildBody() {
    switch (_route) {
      case 'dashboard':
        return DashboardScreen(
          key: _dashKey,
          onOpenDailyEntry: () => _go('daily'),
          onOpenMasters: () => _go('masters'),
          onOpenPrimaryList: () => _go('people'),
          onOpenAdvances: () => _go('advances'),
          onOpenInventory: () => _go('inventory'),
          onOpenSections: () => _go('sections'),
          onOpenReport: _openReportWithFilter,
        );
      case 'people':
        return PrimaryListScreen(
          key: _peopleKey,
          onDataChanged: () => _dashKey.currentState?.reload(),
        );
      case 'daily':
        return DailyEntryScreen(
          key: _dailyKey,
          onDataChanged: () => _dashKey.currentState?.reload(),
        );
      case 'advances':
        return AdvancesScreen(
          key: _advancesKey,
          onDataChanged: () => _dashKey.currentState?.reload(),
        );
      case 'inventory':
        return InventoryScreen(
          key: _inventoryKey,
          onDataChanged: () => _dashKey.currentState?.reload(),
        );
      case 'sections':
        return SectionsScreen(key: _sectionsKey);
      case 'masters':
        return MastersHubScreen(
          key: _mastersKey,
          onOpenMaster: _go,
        );
      case 'report':
        return ReportScreen(
          key: _reportKey,
          initialCat: _repCat,
          initialFilter: _repFilter,
          initialStart: _repStart,
          initialEnd: _repEnd,
        );
      case 'backup':
        return BackupScreen(
          onDatabaseRestored: () => _reloadCurrent('dashboard'),
        );
      case 'update':
        return const UpdateScreen();
      default:
        if (kMasters.containsKey(_route)) {
          return EntityListScreen(
            key: ValueKey(_route),
            entityKey: _route,
            onDataChanged: () => _mastersKey.currentState?.reload(),
          );
        }
        return const SizedBox.shrink();
    }
  }

  @override
  Widget build(BuildContext context) {
    if (kDemoMode) {
      if (_checkingTrial) {
        return const Scaffold(
          backgroundColor: AppColors.navy900,
          body: Center(child: CircularProgressIndicator(color: AppColors.goldLight)),
        );
      }
      if (_trial != null && _trial!.expired) {
        return ExpiredScreen(info: _trial!);
      }
    }

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _goBack();
      },
      child: Scaffold(
        key: _scaffoldKey,
        appBar: AppBar(
          leading: _route != 'dashboard'
              ? IconButton(
                  tooltip: 'Back',
                  icon: const Icon(Icons.arrow_back_rounded),
                  onPressed: _goBack,
                )
              : null,
          title: Text(_pageTitle),
          actions: [
            if (_route == 'dashboard')
              Padding(
                padding: const EdgeInsets.only(right: 4),
                child: TextButton.icon(
                  onPressed: _quickNewSheet,
                  style: TextButton.styleFrom(
                    backgroundColor: AppColors.emerald,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                  ),
                  icon: const Icon(Icons.add_rounded, size: 17),
                  label: const Text('Entry', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                ),
              ),
            if (kMasters.containsKey(_route) && _route != 'people')
              IconButton(
                tooltip: 'All Masters',
                icon: const Icon(Icons.grid_view_rounded),
                onPressed: () => _go('masters'),
              ),
            if (_route != 'dashboard')
              IconButton(
                tooltip: 'Menu',
                icon: const Icon(Icons.menu_rounded),
                onPressed: () => _scaffoldKey.currentState?.openDrawer(),
              ),
            IconButton(
              tooltip: 'App Updates',
              icon: const Icon(Icons.system_update_rounded),
              onPressed: () => _go('update'),
            ),
          ],
        ),
        drawer: _buildDrawer(),
        body: Column(
          children: [
            if (kDemoMode && _trial != null && !_trial!.expired)
              Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                decoration: const BoxDecoration(
                  color: AppColors.amberSoft,
                  border: Border(bottom: BorderSide(color: Color(0xFFFDE68A))),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(Icons.hourglass_top_rounded, size: 15, color: AppColors.amberDark),
                    const SizedBox(width: 6),
                    Flexible(
                      child: Text(
                        'DEMO VERSION • ${_trial!.daysLeft} Day${_trial!.daysLeft == 1 ? '' : 's'} Left (till ${_trial!.expiryDate})',
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.amberDark),
                      ),
                    ),
                  ],
                ),
              ),
            Expanded(child: _buildBody()),
          ],
        ),
        bottomNavigationBar: NavigationBar(
          selectedIndex: _bottomIndex,
          onDestinationSelected: (i) {
            const map = ['dashboard', 'people', 'daily', 'inventory', 'sections'];
            _go(map[i]);
          },
          destinations: const [
            NavigationDestination(
              icon: Icon(Icons.dashboard_outlined),
              selectedIcon: Icon(Icons.dashboard_rounded),
              label: 'Dashboard',
            ),
            NavigationDestination(
              icon: Icon(Icons.badge_outlined),
              selectedIcon: Icon(Icons.badge_rounded),
              label: 'Primary',
            ),
            NavigationDestination(
              icon: Icon(Icons.calendar_month_outlined),
              selectedIcon: Icon(Icons.calendar_month_rounded),
              label: 'Entry',
            ),
            NavigationDestination(
              icon: Icon(Icons.warehouse_outlined),
              selectedIcon: Icon(Icons.warehouse_rounded),
              label: 'Inventory',
            ),
            NavigationDestination(
              icon: Icon(Icons.view_carousel_outlined),
              selectedIcon: Icon(Icons.view_carousel_rounded),
              label: 'Sections',
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildDrawer() {
    return Drawer(
      backgroundColor: AppColors.navy900,
      child: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [AppColors.navy950, AppColors.navy900, AppColors.navy800],
          ),
        ),
        child: SafeArea(
          child: Column(
            children: [
              Container(
                padding: const EdgeInsets.fromLTRB(16, 18, 16, 16),
                decoration: BoxDecoration(
                  color: Colors.white.withOpacity(0.04),
                  border: Border(bottom: BorderSide(color: Colors.white.withOpacity(0.12))),
                ),
                child: Row(
                  children: [
                    Container(
                      width: 44,
                      height: 44,
                      decoration: BoxDecoration(
                        gradient: const LinearGradient(colors: [AppColors.navy600, AppColors.navy700]),
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.goldLight.withOpacity(0.6), width: 1.4),
                      ),
                      alignment: Alignment.center,
                      child: const Text('M', style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.w900)),
                    ),
                    const SizedBox(width: 12),
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Mahala Enterprises', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 16)),
                          SizedBox(height: 2),
                          Text('ENTERPRISE ERP', style: TextStyle(color: Color(0xFF93B4E0), fontSize: 10.5, letterSpacing: 1.2, fontWeight: FontWeight.w700)),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: ListView(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10),
                  children: [
                    _secHeader('OPERATIONS & PEOPLE'),
                    _navItem('dashboard', 'Dashboard', Icons.dashboard_rounded),
                    _navItem('people', 'Primary List', Icons.badge_rounded),
                    _navItem('daily', 'Daily Entry (Date-Wise)', Icons.calendar_month_rounded),
                    _navItem('advances', 'Worker Advances', Icons.payments_rounded),
                    _navItem('inventory', 'Owner Inventory (In/Out)', Icons.warehouse_rounded),
                    _navItem('sections', 'Role & Farmer Sections', Icons.view_carousel_rounded),
                    _secHeader('MASTERS (SETUP)'),
                    _navItem('masters', 'All Masters Hub', Icons.folder_special_rounded),
                    ...kMasters.values.where((m) => m.key != 'people').map((m) => _navItem(m.key, m.title, m.icon)),
                    _secHeader('REPORTS & SYSTEM'),
                    _navItem('report', 'Reports & Export', Icons.print_rounded),
                    _navItem('backup', 'Local Backup & Restore', Icons.backup_rounded),
                    _navItem('update', 'App Updates', Icons.system_update_rounded),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0x55071428),
                  border: Border(top: BorderSide(color: Colors.white.withOpacity(0.1))),
                ),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.08),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: Colors.white.withOpacity(0.12)),
                  ),
                  child: const Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.circle, color: Color(0xFF10B981), size: 9),
                          SizedBox(width: 8),
                          Text(
                            kDemoMode ? 'Demo Mode (15D)' : 'SQLite Local DB',
                            style: TextStyle(color: Color(0xFFC9DCF5), fontSize: 12, fontWeight: FontWeight.w600),
                          ),
                        ],
                      ),
                      Text('Android v3.0', style: TextStyle(color: Color(0xFF8DB1E0), fontSize: 11.5, fontWeight: FontWeight.w700)),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _secHeader(String title) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 5),
      child: Text(title, style: const TextStyle(color: Color(0xFF86A8D6), fontSize: 10.5, fontWeight: FontWeight.w800, letterSpacing: 1.1)),
    );
  }

  Widget _navItem(String key, String title, IconData icon) {
    final active = _route == key;
    return Container(
      margin: const EdgeInsets.only(bottom: 3),
      decoration: BoxDecoration(
        color: active ? Colors.white.withOpacity(0.15) : Colors.transparent,
        borderRadius: BorderRadius.circular(10),
        border: Border(left: BorderSide(color: active ? AppColors.goldLight : Colors.transparent, width: 3.5)),
      ),
      child: ListTile(
        dense: true,
        visualDensity: const VisualDensity(vertical: -1),
        leading: Icon(icon, color: active ? AppColors.goldLight : const Color(0xFFD7E5F8), size: 20),
        title: Text(
          title,
          style: TextStyle(
            color: active ? Colors.white : const Color(0xFFD7E5F8),
            fontWeight: active ? FontWeight.w700 : FontWeight.w500,
            fontSize: 13.5,
          ),
        ),
        onTap: () {
          Navigator.pop(context);
          _go(key);
        },
      ),
    );
  }
}
