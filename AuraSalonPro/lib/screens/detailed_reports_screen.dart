import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:intl/intl.dart';

import '../models/salon_models.dart';
import '../services/salon_repository.dart';
import '../theme/app_theme.dart';
import '../widgets/colorful_charts.dart';

class DetailedReportsScreen extends StatefulWidget {
  final SalonRepository repo;
  const DetailedReportsScreen({super.key, required this.repo});

  @override
  State<DetailedReportsScreen> createState() => _DetailedReportsScreenState();
}

class _DetailedReportsScreenState extends State<DetailedReportsScreen> with SingleTickerProviderStateMixin {
  late TabController _tabCtrl;
  String _period = '30d';
  bool _loading = true;
  DetailedReportData? _report;
  List<BillSummaryRecord> _bills = [];

  @override
  void initState() {
    super.initState();
    _tabCtrl = TabController(length: 4, vsync: this);
    _load();
  }

  @override
  void dispose() {
    _tabCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.repo.getDetailedReport(_period),
        widget.repo.getBills(),
      ]);
      if (mounted) {
        setState(() {
          _report = results[0] as DetailedReportData;
          _bills = results[1] as List<BillSummaryRecord>;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _copySummaryReport() {
    final r = _report;
    if (r == null) return;
    final text = 'Salon Report (${_period.toUpperCase()}) - ${widget.repo.salon.name}\n'
        'Total Revenue: ${formatRupee(r.totalRevenue)} (${r.billsCount} Bills)\n'
        'Avg Bill: ${formatRupee(r.averageBillValue)}\n'
        'Cash: ${formatRupee(r.cashTotal)} | UPI: ${formatRupee(r.upiTotal)}\n'
        'Inventory Value: ${formatRupee(r.inventoryValuation)}';
    Clipboard.setData(ClipboardData(text: text));
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Detailed Report summary copied for WhatsApp/Excel!'), backgroundColor: AppColors.emerald),
    );
  }

  @override
  Widget build(BuildContext context) {
    final periods = const {'today': 'Today', '7d': '7 Days', '30d': '30 Days', 'all': 'All Time'};

    return Scaffold(
      appBar: AppBar(
        title: const Text('Detailed Business Reports'),
        actions: [
          IconButton(
            tooltip: 'Copy Report Summary',
            onPressed: _report == null ? null : _copySummaryReport,
            icon: const Icon(Icons.share_rounded, color: AppColors.primary),
          ),
        ],
        bottom: TabBar(
          controller: _tabCtrl,
          isScrollable: true,
          labelColor: AppColors.primary,
          unselectedLabelColor: AppColors.textMuted,
          indicatorColor: AppColors.primary,
          labelStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13),
          tabs: const [
            Tab(text: 'Overview & Cash/UPI'),
            Tab(text: 'Top Services'),
            Tab(text: 'Staff Performance'),
            Tab(text: 'Bills & Stock'),
          ],
        ),
      ),
      body: Column(
        children: [
          // Period selector bar
          Container(
            color: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            child: Row(
              children: periods.entries.map((entry) {
                final active = _period == entry.key;
                return Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: InkWell(
                      onTap: () {
                        setState(() => _period = entry.key);
                        _load();
                      },
                      borderRadius: BorderRadius.circular(12),
                      child: Container(
                        padding: const EdgeInsets.symmetric(vertical: 8),
                        decoration: BoxDecoration(
                          color: active ? AppColors.primary : AppColors.surfaceSoft,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Text(
                          entry.value,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w800,
                            color: active ? Colors.white : AppColors.textDark,
                          ),
                        ),
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),
          ),
          Expanded(
            child: _loading || _report == null
                ? const Center(child: CircularProgressIndicator())
                : TabBarView(
                    controller: _tabCtrl,
                    children: [
                      _buildOverviewTab(_report!),
                      _buildServicesTab(_report!),
                      _buildStaffTab(_report!),
                      _buildBillsAndStockTab(_report!),
                    ],
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildOverviewTab(DetailedReportData r) {
    final maxCat = r.categoryBreakdown.isEmpty
        ? 1.0
        : r.categoryBreakdown.map((e) => (e['revenue'] as num).toDouble()).reduce((a, b) => a > b ? a : b);

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(gradient: AppColors.skyVioletGradient, borderRadius: BorderRadius.circular(24)),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Total Revenue', style: TextStyle(color: Colors.white70, fontSize: 13, fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    Text(formatRupee(r.totalRevenue),
                        style: const TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w900)),
                    const SizedBox(height: 6),
                    Text('${r.billsCount} Bills • Avg Bill ${formatRupee(r.averageBillValue)}',
                        style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700)),
                  ],
                ),
              ),
              Container(
                padding: const EdgeInsets.all(14),
                decoration: BoxDecoration(color: Colors.white.withOpacity(0.2), borderRadius: BorderRadius.circular(18)),
                child: const Icon(Icons.insights_rounded, color: Colors.white, size: 34),
              ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        PaymentSplitDonut(cashTotal: r.cashTotal, upiTotal: r.upiTotal),
        const SizedBox(height: 14),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('Category-Wise Revenue', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
                const SizedBox(height: 12),
                if (r.categoryBreakdown.isEmpty)
                  const Text('No category data for selected period.', style: TextStyle(color: AppColors.textMuted)),
                ...r.categoryBreakdown.map((c) {
                  final cat = c['category']?.toString() ?? 'Other';
                  final rev = (c['revenue'] as num).toDouble();
                  final color = AppColors.categoryColor(cat);
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(cat, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
                            Text(formatRupee(rev), style: TextStyle(fontWeight: FontWeight.w800, color: color)),
                          ],
                        ),
                        const SizedBox(height: 5),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(8),
                          child: LinearProgressIndicator(
                            value: maxCat > 0 ? (rev / maxCat).clamp(0.05, 1.0) : 0,
                            minHeight: 8,
                            backgroundColor: AppColors.surfaceSoft,
                            color: color,
                          ),
                        ),
                      ],
                    ),
                  );
                }),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceAround,
              children: [
                _MiniStat(label: 'Reminders Sent', value: '${r.reminderSummary['sent'] ?? 0}', color: AppColors.emerald),
                _MiniStat(label: 'Due Follow-ups', value: '${r.reminderSummary['pending_due'] ?? 0}', color: AppColors.amber),
                _MiniStat(label: 'Repeat Visits', value: '${r.reminderSummary['rescheduled_revisits'] ?? 0}', color: AppColors.primary),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildServicesTab(DetailedReportData r) {
    if (r.topServices.isEmpty) {
      return const Center(child: Text('No services billed in this period.', style: TextStyle(color: AppColors.textMuted)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: r.topServices.length,
      itemBuilder: (_, i) {
        final s = r.topServices[i];
        final cat = s['category']?.toString() ?? 'Hair';
        final color = AppColors.categoryColor(cat);
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: color.withOpacity(0.15),
              child: Text('#${i + 1}', style: TextStyle(fontWeight: FontWeight.w900, color: color)),
            ),
            title: Text(s['name'].toString(), style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
            subtitle: Text('$cat • Booked ${s['count']} time(s)'),
            trailing: Text(formatRupee(s['revenue'] as num),
                style: TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: color)),
          ),
        );
      },
    );
  }

  Widget _buildStaffTab(DetailedReportData r) {
    if (r.staffPerformance.isEmpty) {
      return const Center(child: Text('No staff billing data in this period.', style: TextStyle(color: AppColors.textMuted)));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: r.staffPerformance.length,
      itemBuilder: (_, i) {
        final st = r.staffPerformance[i];
        return Card(
          margin: const EdgeInsets.only(bottom: 10),
          child: ListTile(
            leading: CircleAvatar(
              backgroundColor: AppColors.accentPinkSoft,
              child: const Icon(Icons.person_rounded, color: AppColors.accentPink),
            ),
            title: Text(st['name'].toString(), style: const TextStyle(fontWeight: FontWeight.w800)),
            subtitle: Text('${st['bills_count']} bills generated'),
            trailing: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(formatRupee(st['revenue'] as num),
                    style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: AppColors.primary)),
                const Text('Total Sales', style: TextStyle(fontSize: 10, color: AppColors.textMuted)),
              ],
            ),
          ),
        );
      },
    );
  }

  Widget _buildBillsAndStockTab(DetailedReportData r) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Inventory Stock Valuation', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
                    Text(formatRupee(r.inventoryValuation),
                        style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 17, color: AppColors.emerald)),
                  ],
                ),
                if (r.lowStockItems.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: r.lowStockItems
                        .map(
                          (item) => Chip(
                            backgroundColor: AppColors.roseSoft,
                            label: Text('${item['name']} (${item['stock_qty']} ${item['unit']})',
                                style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.rose)),
                          ),
                        )
                        .toList(),
                  ),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        const Text('Recent Bills Ledger', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        ..._bills.map(
          (b) => Card(
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: AppColors.primaryLight,
                child: const Icon(Icons.receipt_long_rounded, color: AppColors.primary, size: 20),
              ),
              title: Text('${b.billNumber} • ${b.customerName}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14)),
              subtitle: Text(
                '${DateFormat('dd MMM, hh:mm a').format(b.createdAt)} • By ${b.staffName}\nCash ${formatRupee(b.cashPaid)} | UPI ${formatRupee(b.upiPaid)}',
                style: const TextStyle(fontSize: 11),
              ),
              isThreeLine: true,
              trailing: Text(formatRupee(b.totalAmount),
                  style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 15, color: AppColors.emerald)),
            ),
          ),
        ),
      ],
    );
  }
}

class _MiniStat extends StatelessWidget {
  final String label;
  final String value;
  final Color color;
  const _MiniStat({required this.label, required this.value, required this.color});

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Text(value, style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: color)),
        Text(label, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppColors.textMuted)),
      ],
    );
  }
}
