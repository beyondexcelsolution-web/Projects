import 'dart:async';
import 'package:flutter/material.dart';
import '../database/db_helper.dart';
import '../models/product.dart';
import '../services/trial_service.dart';
import '../services/auth_service.dart';
import '../services/p2p_sync_service.dart';
import '../services/firebase_sync_service.dart';
import '../services/app_update_service.dart';
import 'trial_expired_screen.dart';
import 'pos_billing_screen.dart';
import 'inventory_screen.dart';
import 'purchase_bill_scanner_screen.dart';
import 'profit_loss_screen.dart';
import 'khata_screen.dart';
import 'backup_screen.dart';
import 'settings_screen.dart';
import 'app_update_screen.dart';
import 'login_screen.dart';

class DashboardScreen extends StatefulWidget {
  const DashboardScreen({super.key});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  String _storeName = 'Shri Kirana Store';
  Map<String, dynamic> _todayStats = {'sales': 0.0, 'profit': 0.0, 'billCount': 0};
  List<Product> _lowStockItems = [];
  TrialStatus? _trialStatus;
  RemoteUpdateInfo? _availableUpdate;
  bool _isLoading = true;
  Timer? _liveSyncTimer;

  @override
  void initState() {
    super.initState();
    _loadDashboardData(showLoading: true);
    _checkForAppUpdateSilently();
    // Silently auto-fetch live counter bills every 12 seconds
    _liveSyncTimer = Timer.periodic(const Duration(seconds: 12), (_) {
      _silentSyncFromCloud();
    });
  }

  Future<void> _checkForAppUpdateSilently() async {
    try {
      final info = await AppUpdateService.checkForUpdate();
      if (mounted && info.hasUpdate) {
        setState(() => _availableUpdate = info);
      }
    } catch (_) {}
  }

  @override
  void dispose() {
    _liveSyncTimer?.cancel();
    super.dispose();
  }

  Future<void> _silentSyncFromCloud() async {
    if (!mounted) return;
    try {
      await FirebaseSyncService.downloadAllInvoicesFromFirebase();
      final liveStats = await FirebaseSyncService.downloadLiveStatsFromFirebase();
      var today = await DatabaseHelper.instance.getTodayStats();
      if (liveStats != null) {
        final cloudSales = ((liveStats['todaySales'] ?? 0) as num).toDouble();
        final cloudProfit = ((liveStats['todayProfit'] ?? 0) as num).toDouble();
        final cloudBills = (liveStats['billCount'] ?? 0) as int;
        final localSales = (today['sales'] as num?)?.toDouble() ?? 0.0;
        final localBills = (today['billCount'] as num?)?.toInt() ?? 0;
        // Use the cloud card only when counter bills are not in this phone yet.
        // A higher cloud profit with the same bills was the old double-count.
        if (cloudBills > localBills && cloudSales > localSales) {
          today = {
            'sales': cloudSales,
            'profit': cloudProfit,
            'billCount': cloudBills,
            'cost': (today['cost'] ?? 0),
          };
        }
      }
      final lowStock = await DatabaseHelper.instance.getLowStockProducts();
      if (mounted) {
        setState(() {
          _todayStats = today;
          _lowStockItems = lowStock;
        });
      }
    } catch (_) {}
  }

  Future<void> _loadDashboardData({bool showLoading = false}) async {
    if (showLoading && _todayStats['sales'] == 0.0 && _todayStats['billCount'] == 0) {
      setState(() => _isLoading = true);
    }
    
    // Automatically start local P2P sync server so staff counter phones can fetch products
    P2PSyncService.startOwnerServer();

    // 1. FAST LOCAL LOAD FIRST (0 buffering delay, instant display!)
    final trial = await TrialService.getTrialStatus();
    if (trial.isExpired && mounted) {
      Navigator.pushReplacement(
        context,
        MaterialPageRoute(builder: (_) => const TrialExpiredScreen()),
      );
      return;
    }

    final name = await DatabaseHelper.instance.getSetting('store_name', defaultValue: 'Shri Kirana Store');
    var today = await DatabaseHelper.instance.getTodayStats();
    final lowStock = await DatabaseHelper.instance.getLowStockProducts();

    if (mounted) {
      setState(() {
        _trialStatus = trial;
        _storeName = name;
        _todayStats = today;
        _lowStockItems = lowStock;
        _isLoading = false;
      });
    }

    // 2. Background silent cloud sync (pull latest counter sales & stock without blocking UI)
    _silentSyncFromCloud();
  }

  Widget _buildQuickActionCard({
    required String title,
    required String subtitle,
    required IconData icon,
    required Color color,
    required VoidCallback onTap,
  }) {
    return Card(
      elevation: 2,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              CircleAvatar(
                backgroundColor: color.withOpacity(0.12),
                radius: 22,
                child: Icon(icon, color: color, size: 24),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                  const SizedBox(height: 2),
                  Text(subtitle, style: const TextStyle(fontSize: 11, color: Colors.grey), maxLines: 1),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _handleLogout() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Logout Admin Account?'),
        content: const Text('Are you sure you want to log out from the admin dashboard?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Yes, Logout'),
          ),
        ],
      ),
    );

    if (confirm == true) {
      await DatabaseHelper.instance.setSetting('app_device_role', 'NONE');
      await AuthService.logout();
      if (!mounted) return;
      Navigator.pushAndRemoveUntil(
        context,
        MaterialPageRoute(builder: (_) => const LoginScreen()),
        (route) => false,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final todaySales = (_todayStats['sales'] as num?)?.toDouble() ?? 0.0;
    final todayProfit = (_todayStats['profit'] as num?)?.toDouble() ?? 0.0;
    final billCount = _todayStats['billCount'] as int? ?? 0;

    return Scaffold(
      appBar: AppBar(
        title: Text(_storeName, style: const TextStyle(fontWeight: FontWeight.bold)),
        actions: [
          IconButton(
            icon: const Icon(Icons.sync, color: Colors.cyanAccent),
            tooltip: 'Live Counter Sync',
            onPressed: () async {
              final messenger = ScaffoldMessenger.of(context);
              messenger.showSnackBar(
                const SnackBar(
                  content: Text('Checking live counter sales & cloud stock...'),
                  duration: Duration(milliseconds: 900),
                ),
              );
              await _loadDashboardData();
              if (!mounted) return;
              messenger.showSnackBar(
                SnackBar(
                  content: const Text('✓ Live Counter Sales & Stock Synced!'),
                  backgroundColor: Colors.teal.shade800,
                  duration: const Duration(seconds: 2),
                ),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.cloud_upload_outlined, color: Colors.white),
            tooltip: 'Google Drive Backup & Restore',
            onPressed: () async {
              await Navigator.push(context, MaterialPageRoute(builder: (_) => const BackupScreen()));
              _loadDashboardData(showLoading: false);
            },
          ),
          IconButton(
            icon: Stack(
              clipBehavior: Clip.none,
              children: [
                const Icon(Icons.system_update_alt, color: Colors.white),
                if (_availableUpdate?.hasUpdate == true)
                  const Positioned(
                    right: -2,
                    top: -2,
                    child: CircleAvatar(radius: 5, backgroundColor: Colors.greenAccent),
                  ),
              ],
            ),
            tooltip: 'App Updates',
            onPressed: () async {
              await Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => AppUpdateScreen(initialInfo: _availableUpdate)),
              );
              _checkForAppUpdateSilently();
            },
          ),
          IconButton(
            icon: const Icon(Icons.settings_outlined),
            tooltip: 'Settings',
            onPressed: () async {
              await Navigator.push(context, MaterialPageRoute(builder: (_) => const SettingsScreen()));
              _loadDashboardData();
            },
          ),
          IconButton(
            icon: const Icon(Icons.logout, color: Colors.amberAccent),
            tooltip: 'Logout (Switch User)',
            onPressed: _handleLogout,
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _loadDashboardData,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  // Admin Role Header Badge
                  Container(
                    margin: const EdgeInsets.only(bottom: 12),
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    decoration: BoxDecoration(
                      color: Colors.teal.shade50,
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: Colors.teal.shade200),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.shield, color: Colors.teal, size: 18),
                        const SizedBox(width: 8),
                        const Text(
                          'Owner / Admin Mode (Full Access)',
                          style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold, color: Colors.teal),
                        ),
                        const Spacer(),
                        InkWell(
                          onTap: _handleLogout,
                          child: Text(
                            'Switch User',
                            style: TextStyle(
                              fontSize: 11,
                              fontWeight: FontWeight.bold,
                              color: Colors.teal.shade900,
                              decoration: TextDecoration.underline,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),

                  // 0. New App Update Banner (ONLY shown when a newer release exists on GitHub)
                  if (_availableUpdate?.hasUpdate == true)
                    Container(
                      margin: const EdgeInsets.only(bottom: 12),
                      decoration: BoxDecoration(
                        color: Colors.green.shade50,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: Colors.green.shade400),
                      ),
                      child: ListTile(
                        dense: true,
                        leading: CircleAvatar(
                          backgroundColor: Colors.green.shade700,
                          radius: 18,
                          child: const Icon(Icons.system_update, color: Colors.white, size: 18),
                        ),
                        title: Text(
                          'New Update Available: v${_availableUpdate!.version}',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.green.shade900),
                        ),
                        subtitle: const Text(
                          'Tap to view changes & download (Data 100% safe)',
                          style: TextStyle(fontSize: 11),
                        ),
                        trailing: FilledButton(
                          style: FilledButton.styleFrom(
                            backgroundColor: Colors.green.shade800,
                            visualDensity: VisualDensity.compact,
                          ),
                          onPressed: () {
                            Navigator.push(
                              context,
                              MaterialPageRoute(builder: (_) => AppUpdateScreen(initialInfo: _availableUpdate)),
                            );
                          },
                          child: const Text('Update', style: TextStyle(fontSize: 11.5)),
                        ),
                        onTap: () {
                          Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => AppUpdateScreen(initialInfo: _availableUpdate)),
                          );
                        },
                      ),
                    ),

                  // 0. Demo Trial Active Banner (if not activated)
                  if (_trialStatus != null && !_trialStatus!.isActivated)
                    Container(
                      margin: const EdgeInsets.only(bottom: 14),
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                      decoration: BoxDecoration(
                        color: Colors.amber.shade50,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: Colors.amber.shade300),
                      ),
                      child: Row(
                        children: [
                          Icon(Icons.timer_outlined, color: Colors.amber.shade900, size: 20),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              'Demo Version: ${_trialStatus!.daysLeft} days remaining',
                              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13, color: Colors.amber.shade900),
                            ),
                          ),
                          InkWell(
                            onTap: () {
                              Navigator.push(
                                context,
                                MaterialPageRoute(builder: (_) => const TrialExpiredScreen()),
                              );
                            },
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                              decoration: BoxDecoration(
                                color: Colors.amber.shade200,
                                borderRadius: BorderRadius.circular(6),
                              ),
                              child: const Text('Upgrade', style: TextStyle(fontSize: 11, fontWeight: FontWeight.bold)),
                            ),
                          ),
                        ],
                      ),
                    ),

                  // 1. Big POS Hero Banner (Primary Action for Kirana Store)
                  InkWell(
                    borderRadius: BorderRadius.circular(16),
                    onTap: () async {
                      await Navigator.push(context, MaterialPageRoute(builder: (_) => const PosBillingScreen()));
                      _loadDashboardData();
                    },
                    child: Container(
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          colors: [Colors.teal.shade800, Colors.teal.shade500],
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                        ),
                        borderRadius: BorderRadius.circular(16),
                        boxShadow: [
                          BoxShadow(color: Colors.teal.withOpacity(0.3), blurRadius: 10, offset: const Offset(0, 4)),
                        ],
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                                  decoration: BoxDecoration(
                                    color: Colors.white24,
                                    borderRadius: BorderRadius.circular(6),
                                  ),
                                  child: const Text('COUNTER BILLING', style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.bold)),
                                ),
                                const SizedBox(height: 8),
                                const Text(
                                  'Packet Barcode Scan & Bill',
                                  style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.bold),
                                ),
                                const SizedBox(height: 4),
                                const Text(
                                  'Scan packet barcode with camera or external scanner gun',
                                  style: TextStyle(color: Colors.white70, fontSize: 12),
                                ),
                              ],
                            ),
                          ),
                          const CircleAvatar(
                            backgroundColor: Colors.white,
                            radius: 26,
                            child: Icon(Icons.qr_code_scanner, color: Colors.teal, size: 28),
                          ),
                        ],
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),

                  // 2. Today's Sales & Profit Overview Cards (Live Counter + Admin)
                  Row(
                    children: [
                      // Sales Card
                      Expanded(
                        child: Card(
                          elevation: 2,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          color: Colors.blue.shade50,
                          child: InkWell(
                            borderRadius: BorderRadius.circular(12),
                            onTap: () async {
                              await Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfitLossScreen()));
                              _loadDashboardData();
                            },
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      const Text("Today's Sales", style: TextStyle(fontSize: 12, color: Colors.blueGrey)),
                                      Icon(Icons.arrow_forward_ios, size: 11, color: Colors.blue.shade700),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '₹${todaySales.toStringAsFixed(1)}',
                                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: Colors.blue.shade900),
                                  ),
                                  const SizedBox(height: 4),
                                  Text('$billCount Bills (Live)', style: const TextStyle(fontSize: 11, color: Colors.black54)),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      // Profit Card
                      Expanded(
                        child: Card(
                          elevation: 2,
                          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          color: Colors.green.shade50,
                          child: InkWell(
                            borderRadius: BorderRadius.circular(12),
                            onTap: () async {
                              await Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfitLossScreen()));
                              _loadDashboardData();
                            },
                            child: Padding(
                              padding: const EdgeInsets.all(14),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                    children: [
                                      const Text("Today's Profit", style: TextStyle(fontSize: 12, color: Colors.green)),
                                      Icon(Icons.arrow_forward_ios, size: 11, color: Colors.green.shade700),
                                    ],
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    '₹${todayProfit.toStringAsFixed(1)}',
                                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.bold, color: Colors.green.shade900),
                                  ),
                                  const SizedBox(height: 4),
                                  const Text('Tap for P&L Report', style: TextStyle(fontSize: 11, color: Colors.black54)),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),

                  // 3. Low Stock Warning (Compact mini banner)
                  if (_lowStockItems.isNotEmpty) ...[
                    InkWell(
                      onTap: () {
                        Navigator.push(context, MaterialPageRoute(builder: (_) => const InventoryScreen()));
                      },
                      borderRadius: BorderRadius.circular(8),
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                        decoration: BoxDecoration(
                          color: Colors.red.shade50,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: Colors.red.shade200),
                        ),
                        child: Row(
                          children: [
                            Icon(Icons.warning_amber_rounded, color: Colors.red.shade700, size: 16),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                'Low Stock: ${_lowStockItems.length} items (${_lowStockItems.take(2).map((e) => '${e.name} (${e.stockQuantity.toInt()} left)').join(', ')}${_lowStockItems.length > 2 ? '...' : ''})',
                                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11, color: Colors.red.shade900),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                            ),
                            const SizedBox(width: 6),
                            Text(
                              'View >',
                              style: TextStyle(color: Colors.red.shade800, fontWeight: FontWeight.bold, fontSize: 11),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                  ],

                  // 4. Quick Actions Grid
                  const Text('Quick Actions', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 15)),
                  const SizedBox(height: 10),
                  GridView.count(
                    crossAxisCount: 2,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    crossAxisSpacing: 12,
                    mainAxisSpacing: 12,
                    childAspectRatio: 1.4,
                    children: [
                      _buildQuickActionCard(
                        title: 'Purchase Entry',
                        subtitle: 'Party-wise bill entry',
                        icon: Icons.receipt_long,
                        color: Colors.indigo,
                        onTap: () async {
                          await Navigator.push(context, MaterialPageRoute(builder: (_) => const PurchaseBillScannerScreen()));
                          _loadDashboardData(showLoading: false);
                        },
                      ),
                      _buildQuickActionCard(
                        title: 'Inventory & Stock',
                        subtitle: 'Manage all items',
                        icon: Icons.inventory_2_outlined,
                        color: Colors.orange.shade800,
                        onTap: () async {
                          await Navigator.push(context, MaterialPageRoute(builder: (_) => const InventoryScreen()));
                          _loadDashboardData(showLoading: false);
                        },
                      ),
                      _buildQuickActionCard(
                        title: 'Profit & Loss',
                        subtitle: 'Daily & monthly report',
                        icon: Icons.analytics_outlined,
                        color: Colors.teal.shade700,
                        onTap: () {
                          Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfitLossScreen()));
                        },
                      ),
                      _buildQuickActionCard(
                        title: 'Khata Ledger',
                        subtitle: 'Customer credit ledger',
                        icon: Icons.menu_book_outlined,
                        color: Colors.deepPurple,
                        onTap: () {
                          Navigator.push(context, MaterialPageRoute(builder: (_) => const KhataScreen()));
                        },
                      ),
                      _buildQuickActionCard(
                        title: 'Backup & Restore',
                        subtitle: 'Save database backup',
                        icon: Icons.cloud_sync_outlined,
                        color: Colors.blue.shade700,
                        onTap: () {
                          Navigator.push(context, MaterialPageRoute(builder: (_) => const BackupScreen()));
                        },
                      ),
                      _buildQuickActionCard(
                        title: 'Store Settings',
                        subtitle: 'Name, UPI, address',
                        icon: Icons.storefront_outlined,
                        color: Colors.brown,
                        onTap: () async {
                          await Navigator.push(context, MaterialPageRoute(builder: (_) => const SettingsScreen()));
                          _loadDashboardData();
                        },
                      ),
                    ],
                  ),
                ],
              ),
            ),
    );
  }
}
