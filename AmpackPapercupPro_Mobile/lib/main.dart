import 'package:flutter/material.dart';
import 'screens/dashboard_screen.dart';
import 'screens/masters_screen.dart';
import 'screens/price_list_screen.dart';
import 'screens/saved_costings_screen.dart';
import 'screens/sync_backup_screen.dart';
import 'services/app_updater_service.dart';
import 'services/db_helper.dart';
import 'services/firebase_sync_service.dart';
import 'services/trial_service.dart';
import 'widgets/donut_chart.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await DbHelper.instance.database;
  runApp(const AmpackPapercupApp());
}

class AmpackPapercupApp extends StatelessWidget {
  const AmpackPapercupApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Ampack Papercup Pro',
      debugShowCheckedModeBanner: false,
      themeMode: ThemeMode.light,
      theme: ThemeData(
        brightness: Brightness.light,
        useMaterial3: true,
        scaffoldBackgroundColor: AppColors.bg,
        colorScheme: ColorScheme.fromSeed(
          seedColor: AppColors.primaryBlue,
          brightness: Brightness.light,
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Colors.white,
          foregroundColor: AppColors.textDark,
          elevation: 0.5,
          surfaceTintColor: Colors.white,
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: AppColors.bg,
          contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
        ),
      ),
      home: const HomeShell(),
    );
  }
}

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> with WidgetsBindingObserver {
  int _currentIndex = 0;
  TrialStatus? _trial;
  bool _syncingNow = false;
  int _savedCount = 0;
  bool _hasAppUpdate = false;
  String _latestUpdateVer = '';

  final _dashKey = GlobalKey<DashboardScreenState>();
  final _savedKey = GlobalKey<SavedCostingsScreenState>();
  final _priceKey = GlobalKey<PriceListScreenState>();
  final _mastersKey = GlobalKey<MastersScreenState>();
  final _syncKey = GlobalKey<SyncBackupScreenState>();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _initStartup();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    FirebaseSyncService.stopLiveWatcher();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _syncQuietlyAndRefresh();
    }
  }

  Future<void> _syncQuietlyAndRefresh() async {
    final cfg = await FirebaseSyncService.loadSettings();
    if (cfg.isConfigured && cfg.autoSync) {
      final res = await FirebaseSyncService.syncNow();
      if (res.success && (res.pulled > 0 || res.deleted > 0)) {
        await _refreshAllScreens();
      }
    }
  }

  Future<void> _initStartup() async {
    final t = await TrialService.getStatus();
    final saved = await DbHelper.instance.getSavedCostings();
    if (!mounted) return;
    setState(() {
      _trial = t;
      _savedCount = saved.length;
    });
    // Auto-pull latest Cloud changes in background on open if configured
    await _syncQuietlyAndRefresh();

    // Start persistent real-time SSE listener so Laptop edits appear instantly without manual refresh
    FirebaseSyncService.startLiveWatcher(
      onRemoteDataApplied: (res) async {
        await _refreshAllScreens();
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Synced live from Laptop!'),
            duration: Duration(seconds: 2),
          ),
        );
      },
    );

    // Check for Mobile APK updates quietly
    final upd = await AppUpdaterService.checkForUpdate();
    if (mounted && upd.updateAvailable) {
      setState(() {
        _hasAppUpdate = true;
        _latestUpdateVer = upd.latestVersion;
      });
    }
  }

  Future<void> _refreshAllScreens() async {
    final saved = await DbHelper.instance.getSavedCostings();
    if (mounted) setState(() => _savedCount = saved.length);
    _dashKey.currentState?.reload();
    _savedKey.currentState?.reload();
    _priceKey.currentState?.reload();
    _mastersKey.currentState?.reload();
    _syncKey.currentState?.reload();
  }

  Future<void> _quickSync() async {
    final cfg = await FirebaseSyncService.loadSettings();
    if (!cfg.isConfigured) {
      setState(() => _currentIndex = 4);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Cloud Sync is offline.')),
        );
      }
      return;
    }
    setState(() => _syncingNow = true);
    final res = await FirebaseSyncService.syncNow();
    await _refreshAllScreens();
    if (!mounted) return;
    setState(() => _syncingNow = false);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(res.message)));
  }

  @override
  Widget build(BuildContext context) {
    if (_trial != null && _trial!.status != 'ACTIVE') {
      return _buildTrialExpiredScreen(_trial!);
    }

    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: AppBar(
        toolbarHeight: 62,
        titleSpacing: 12,
        title: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                gradient: const LinearGradient(colors: [AppColors.primaryBlue, AppColors.indigo]),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(Icons.local_cafe, color: Colors.white, size: 20),
            ),
            const SizedBox(width: 8),
            const Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text('Ampack Papercup Pro', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                  Text('SQLite • Live Sync • ERP Suite', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w600, color: AppColors.textMuted)),
                ],
              ),
            ),
          ],
        ),
        actions: [
          if (_hasAppUpdate)
            Padding(
              padding: const EdgeInsets.only(right: 6),
              child: InkWell(
                onTap: () => setState(() => _currentIndex = 4),
                borderRadius: BorderRadius.circular(10),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: const Color(0xFF059669),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    'Update v$_latestUpdateVer',
                    style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w900, color: Colors.white),
                  ),
                ),
              ),
            ),
          if (_trial != null)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: const Color(0xFFFFFBEB),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: const Color(0xFFFCD34D)),
              ),
              child: Text(
                'Demo: ${_trial!.daysLeft}d ${_trial!.hoursLeft}h',
                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFF92400E)),
              ),
            ),
          IconButton(
            tooltip: 'Sync with Laptop',
            onPressed: _syncingNow ? null : _quickSync,
            icon: _syncingNow
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.sync, color: AppColors.primaryBlue),
          ),
        ],
      ),
      body: IndexedStack(
        index: _currentIndex,
        children: [
          DashboardScreen(
            key: _dashKey,
            onDataChanged: _refreshAllScreens,
            onRequestAddCup: () {
              setState(() => _currentIndex = 3);
              Future.delayed(const Duration(milliseconds: 120), () {
                _mastersKey.currentState?.switchSubTab(1);
                _mastersKey.currentState?.showCupModal();
              });
            },
            onRequestAddCarton: () {
              final curCupId = _dashKey.currentState?.selectedCupId;
              setState(() => _currentIndex = 3);
              Future.delayed(const Duration(milliseconds: 120), () {
                _mastersKey.currentState?.switchSubTab(3);
                _mastersKey.currentState?.showCartonModal(forceCupId: curCupId);
              });
            },
            onRequestEditCup: (cupId) async {
              final cups = await DbHelper.instance.getCups();
              final match = cups.where((c) => c['id'] == cupId);
              if (match.isNotEmpty) {
                setState(() => _currentIndex = 3);
                Future.delayed(const Duration(milliseconds: 120), () {
                  _mastersKey.currentState?.switchSubTab(1);
                  _mastersKey.currentState?.showCupModal(existing: match.first);
                });
              }
            },
          ),
          SavedCostingsScreen(
            key: _savedKey,
            onDataChanged: _refreshAllScreens,
            onOpenSavedCosting: (sc) {
              _dashKey.currentState?.openSavedCosting(sc);
              setState(() => _currentIndex = 0);
            },
          ),
          PriceListScreen(
            key: _priceKey,
            onOpenCup: (cupId) {
              _dashKey.currentState?.loadCupById(cupId);
              setState(() => _currentIndex = 0);
            },
          ),
          MastersScreen(
            key: _mastersKey,
            onDataChanged: _refreshAllScreens,
            onViewCupInDashboard: (cupId) {
              _dashKey.currentState?.loadCupById(cupId);
              setState(() => _currentIndex = 0);
            },
          ),
          SyncBackupScreen(
            key: _syncKey,
            onDataChanged: _refreshAllScreens,
            onUpdateInfoChecked: (info) {
              if (!mounted) return;
              setState(() {
                _hasAppUpdate = info.updateAvailable;
                _latestUpdateVer = info.latestVersion;
              });
            },
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        backgroundColor: Colors.white,
        indicatorColor: const Color(0xFFDBEAFE),
        selectedIndex: _currentIndex,
        onDestinationSelected: (idx) {
          setState(() => _currentIndex = idx);
          if (idx == 0) _dashKey.currentState?.reload();
          if (idx == 1) _savedKey.currentState?.reload();
          if (idx == 2) _priceKey.currentState?.reload();
          if (idx == 3) _mastersKey.currentState?.reload();
          if (idx == 4) _syncKey.currentState?.reload();
        },
        destinations: [
          const NavigationDestination(icon: Icon(Icons.pie_chart_outline), selectedIcon: Icon(Icons.pie_chart, color: AppColors.navy), label: 'Dashboard'),
          NavigationDestination(
            icon: Badge.count(count: _savedCount, isLabelVisible: _savedCount > 0, child: const Icon(Icons.bookmark_border)),
            selectedIcon: const Icon(Icons.bookmark, color: Color(0xFF0F766E)),
            label: 'Saved',
          ),
          const NavigationDestination(icon: Icon(Icons.sell_outlined), selectedIcon: Icon(Icons.sell, color: AppColors.indigo), label: 'Price List'),
          const NavigationDestination(icon: Icon(Icons.inventory_2_outlined), selectedIcon: Icon(Icons.inventory_2, color: AppColors.emerald), label: 'Masters'),
          NavigationDestination(
            icon: Badge(isLabelVisible: _hasAppUpdate, label: const Text('NEW'), child: const Icon(Icons.cloud_sync_outlined)),
            selectedIcon: const Icon(Icons.cloud_sync, color: AppColors.primaryBlue),
            label: 'Sync & Upd',
          ),
        ],
      ),
    );
  }

  Widget _buildTrialExpiredScreen(TrialStatus t) {
    return Scaffold(
      backgroundColor: AppColors.bg,
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: sectionCard(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const CircleAvatar(radius: 34, backgroundColor: Color(0xFFFEE2E2), child: Icon(Icons.lock, color: Color(0xFFDC2626), size: 32)),
                const SizedBox(height: 14),
                const Text('Ampack Papercup Pro', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900)),
                const SizedBox(height: 4),
                const Text('15-Day Demo Evaluation Expired', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: Color(0xFFDC2626))),
                const SizedBox(height: 10),
                Text('Installed: ${t.firstRunStr}\nExpired: ${t.expiryDateStr}\nAll your master & costing data is 100% preserved.',
                    textAlign: TextAlign.center, style: const TextStyle(fontSize: 12, color: AppColors.textMuted)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
