import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';
import 'daily_sheet_editor.dart';

class DashboardScreen extends StatefulWidget {
  final VoidCallback onOpenDailyEntry;
  final VoidCallback onOpenMasters;
  final VoidCallback onOpenPrimaryList;
  final VoidCallback onOpenAdvances;
  final VoidCallback onOpenInventory;
  final VoidCallback onOpenSections;
  final void Function({String? cat, String? filterVal, String? start, String? end}) onOpenReport;

  const DashboardScreen({
    super.key,
    required this.onOpenDailyEntry,
    required this.onOpenMasters,
    required this.onOpenPrimaryList,
    required this.onOpenAdvances,
    required this.onOpenInventory,
    required this.onOpenSections,
    required this.onOpenReport,
  });

  @override
  State<DashboardScreen> createState() => DashboardScreenState();
}

class DashboardScreenState extends State<DashboardScreen> {
  String _month = currentMonthIso();
  DashboardStats? _stats;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final s = await DatabaseHelper.instance.getDashboardStats(_month);
    if (!mounted) return;
    setState(() {
      _stats = s;
      _loading = false;
    });
  }

  Future<void> _pickMonth() async {
    final parts = _month.split('-');
    int year = int.tryParse(parts[0]) ?? DateTime.now().year;
    int month = int.tryParse(parts.length > 1 ? parts[1] : '1') ?? DateTime.now().month;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

    final picked = await showDialog<String>(
      context: context,
      builder: (ctx) {
        int selYear = year;
        return StatefulBuilder(
          builder: (ctx, setDlg) => AlertDialog(
            title: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                IconButton(icon: const Icon(Icons.chevron_left_rounded), onPressed: () => setDlg(() => selYear--)),
                Text('$selYear', style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
                IconButton(icon: const Icon(Icons.chevron_right_rounded), onPressed: () => setDlg(() => selYear++)),
              ],
            ),
            content: SizedBox(
              width: 280,
              child: GridView.builder(
                shrinkWrap: true,
                itemCount: 12,
                gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: 3,
                  mainAxisSpacing: 8,
                  crossAxisSpacing: 8,
                  childAspectRatio: 2.1,
                ),
                itemBuilder: (_, idx) {
                  final m = idx + 1;
                  final active = m == month && selYear == year;
                  return InkWell(
                    borderRadius: BorderRadius.circular(8),
                    onTap: () => Navigator.pop(ctx, '$selYear-${m.toString().padLeft(2, '0')}'),
                    child: Container(
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: active ? AppColors.navy800 : AppColors.navy50,
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(color: active ? AppColors.navy900 : AppColors.border),
                      ),
                      child: Text(
                        months[idx],
                        style: TextStyle(fontWeight: FontWeight.w700, color: active ? Colors.white : AppColors.navy900),
                      ),
                    ),
                  );
                },
              ),
            ),
            actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancel'))],
          ),
        );
      },
    );

    if (picked != null && picked != _month) {
      _month = picked;
      await reload();
    }
  }

  Future<void> _startNewDailyEntry() async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => DailySheetEditor(initialDate: todayIso())),
    );
    if (changed == true) await reload();
  }

  String _prettyMonth(String ym) {
    try {
      return DateFormat('MMMM yyyy').format(DateFormat('yyyy-MM').parse(ym));
    } catch (_) {
      return ym;
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _stats == null) {
      return const Center(child: CircularProgressIndicator());
    }
    final st = _stats!;
    final isProfit = st.netProfit >= 0;

    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: reload,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 28),
        children: [
          // ===== HERO BANNER =====
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              gradient: const LinearGradient(
                begin: Alignment.topLeft,
                end: Alignment.bottomRight,
                colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
              ),
              borderRadius: BorderRadius.circular(16),
              boxShadow: [
                BoxShadow(
                  color: AppColors.navy900.withOpacity(0.24),
                  blurRadius: 16,
                  offset: const Offset(0, 6),
                ),
              ],
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      width: 42,
                      height: 42,
                      decoration: BoxDecoration(
                        color: Colors.white.withOpacity(0.14),
                        borderRadius: BorderRadius.circular(11),
                        border: Border.all(color: Colors.white.withOpacity(0.24)),
                      ),
                      child: const Icon(Icons.dashboard_rounded, color: AppColors.goldLight, size: 22),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            'Executive Dashboard',
                            style: TextStyle(color: Colors.white, fontSize: 19, fontWeight: FontWeight.w800),
                          ),
                          Text(
                            '${st.totalSheets} Daily Sheets • Date-wise Operations & P&L',
                            style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: _pickMonth,
                        borderRadius: BorderRadius.circular(10),
                        child: Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
                          decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(10)),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Row(
                                children: [
                                  const Icon(Icons.calendar_month_rounded, size: 18, color: AppColors.navy800),
                                  const SizedBox(width: 8),
                                  Text(
                                    _prettyMonth(_month),
                                    style: const TextStyle(color: AppColors.navy900, fontWeight: FontWeight.w700, fontSize: 13.5),
                                  ),
                                ],
                              ),
                              const Icon(Icons.arrow_drop_down_rounded, color: AppColors.navy800),
                            ],
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    ElevatedButton.icon(
                      onPressed: _startNewDailyEntry,
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.emerald,
                        foregroundColor: Colors.white,
                        padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 10),
                      ),
                      icon: const Icon(Icons.add_rounded, size: 18),
                      label: const Text('Daily Entry'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // ===== KPI GRID =====
          GridView.count(
            crossAxisCount: MediaQuery.of(context).size.width > 720 ? 4 : 2,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 11,
            crossAxisSpacing: 11,
            childAspectRatio: MediaQuery.of(context).size.width > 720 ? 1.55 : 1.32,
            children: [
              _kpiCard(
                label: 'AGRI WASTE (QTL)',
                value: fmtNum(st.agriWasteQty),
                footerLeft: 'Pre-Proc: ${fmtNum(st.preProcessQty)}',
                footerRight: 'Report →',
                accent: AppColors.navy700,
                iconBg: AppColors.navy100,
                icon: Icons.agriculture_rounded,
                onTap: () => widget.onOpenReport(cat: 'Work Type', filterVal: WorkTypes.agriWaste, start: '$_month-01', end: '$_month-31'),
              ),
              _kpiCard(
                label: 'SALES REVENUE',
                value: '₹${fmtNum(st.salesRevenue)}',
                footerLeft: 'Month sales',
                footerRight: 'Report →',
                accent: AppColors.emerald,
                iconBg: AppColors.emeraldSoft,
                icon: Icons.local_shipping_rounded,
                onTap: () => widget.onOpenReport(cat: 'Work Type', filterVal: WorkTypes.sale, start: '$_month-01', end: '$_month-31'),
              ),
              _kpiCard(
                label: 'WORKER WAGES',
                value: '₹${fmtNum(st.totalWages)}',
                footerLeft: 'All dynamic roles',
                footerRight: 'Workers →',
                accent: AppColors.navy600,
                iconBg: const Color(0xFFDBEAFE),
                icon: Icons.engineering_rounded,
                onTap: () => widget.onOpenReport(cat: 'Worker (All Labels)', filterVal: 'All Workers', start: '$_month-01', end: '$_month-31'),
              ),
              _kpiCard(
                label: 'DENA / LENA BAAKI',
                value: '₹${fmtNum(st.totalPendingPayment)}',
                footerLeft: 'Lena: ₹${fmtNum(st.totalReceivable)}',
                footerRight: 'Entries →',
                accent: AppColors.amber,
                iconBg: AppColors.amberSoft,
                icon: Icons.receipt_long_rounded,
                onTap: widget.onOpenDailyEntry,
              ),
            ],
          ),
          const SizedBox(height: 11),

          // ===== TRUE NET PROFIT CARD =====
          Container(
            padding: const EdgeInsets.all(15),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
              boxShadow: [
                BoxShadow(color: AppColors.navy900.withOpacity(0.08), blurRadius: 10, offset: const Offset(0, 3)),
              ],
            ),
            child: Row(
              children: [
                Container(
                  width: 46,
                  height: 46,
                  decoration: BoxDecoration(
                    color: isProfit ? AppColors.emeraldSoft : AppColors.roseSoft,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Icon(
                    isProfit ? Icons.trending_up_rounded : Icons.trending_down_rounded,
                    color: isProfit ? AppColors.emerald : AppColors.rose,
                    size: 26,
                  ),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text(
                        'NET PROFIT / LOSS',
                        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: 0.5, color: AppColors.mut),
                      ),
                      Text(
                        '₹${fmtNum(st.netProfit)}',
                        style: TextStyle(
                          fontSize: 23,
                          fontWeight: FontWeight.w800,
                          color: isProfit ? AppColors.emerald : AppColors.rose,
                        ),
                      ),
                    ],
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  decoration: BoxDecoration(
                    color: isProfit ? AppColors.emeraldSoft : AppColors.roseSoft,
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: Text(
                    isProfit ? 'PROFIT' : 'LOSS',
                    style: TextStyle(
                      fontSize: 11.5,
                      fontWeight: FontWeight.w800,
                      color: isProfit ? AppColors.emeraldDark : AppColors.roseDark,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          // ===== QUICK ACTIONS =====
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                _dashActionChip(Icons.badge_rounded, 'Primary List', widget.onOpenPrimaryList),
                _dashActionChip(Icons.calendar_today_rounded, 'Daily Entry', widget.onOpenDailyEntry),
                _dashActionChip(Icons.payments_rounded, 'Advances (₹${fmtNum(st.totalAdvances)})', widget.onOpenAdvances),
                _dashActionChip(Icons.warehouse_rounded, 'Inventory', widget.onOpenInventory),
                _dashActionChip(Icons.view_carousel_rounded, 'Role Sections', widget.onOpenSections),
                _dashActionChip(Icons.folder_special_rounded, 'Masters', widget.onOpenMasters),
              ],
            ),
          ),
          const SizedBox(height: 16),

          // ===== WORK TYPE SUMMARY (ALL 6 BRANCHES) =====
          _panelCard(
            title: '🌾 Work Type Summary (All 6 Categories)',
            child: Column(
              children: WorkTypes.all.asMap().entries.map((entry) {
                final i = entry.key;
                final wt = entry.value;
                final rec = st.byWorkType[wt] ?? (count: 0, qty: 0.0, amount: 0.0, paid: 0.0);
                return InkWell(
                  onTap: () => widget.onOpenReport(
                    cat: 'Work Type',
                    filterVal: wt,
                    start: '$_month-01',
                    end: '$_month-31',
                  ),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                    decoration: BoxDecoration(
                      color: i.isOdd ? AppColors.navy50 : Colors.white,
                      border: const Border(top: BorderSide(color: AppColors.borderSoft)),
                    ),
                    child: Row(
                      children: [
                        Icon(WorkTypes.iconFor(wt), size: 20, color: AppColors.navy700),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(wt, style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy900, fontSize: 13.5)),
                              Text(
                                '${rec.count} entries  •  Qty: ${fmtNum(rec.qty)}',
                                style: const TextStyle(fontSize: 11.5, color: AppColors.mut),
                              ),
                            ],
                          ),
                        ),
                        Text(
                          '₹${fmtNum(rec.amount)}',
                          style: TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 13.5,
                            color: wt == WorkTypes.sale ? AppColors.emerald : AppColors.navy900,
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              }).toList(),
            ),
          ),
          const SizedBox(height: 16),

          // ===== ITEM INVENTORY (PRODUCT-WISE SUBTOTALS) =====
          if (st.inventory.isNotEmpty) ...[
            _panelCard(
              title: '📦 Inventory — Product-Wise Subtotals',
              child: Column(
                children: [
                  ...st.inventory.asMap().entries.map((entry) {
                    final i = entry.key;
                    final item = entry.value;
                    final neg = item.closing < 0;
                    return InkWell(
                      onTap: widget.onOpenInventory,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10.5),
                        decoration: BoxDecoration(
                          color: i.isOdd ? AppColors.navy50 : Colors.white,
                          border: const Border(top: BorderSide(color: AppColors.borderSoft)),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    '${item.name} (${item.unit})',
                                    style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 13.5),
                                  ),
                                  Text(
                                    'Open: ${fmtNum(item.opening)}  •  In: ${fmtNum(item.purchasedQty)}  •  Out: ${fmtNum(item.soldQty)}',
                                    style: const TextStyle(fontSize: 11.5, color: AppColors.mut),
                                  ),
                                ],
                              ),
                            ),
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                              decoration: BoxDecoration(
                                color: neg ? AppColors.roseSoft : AppColors.emeraldSoft,
                                borderRadius: BorderRadius.circular(999),
                              ),
                              child: Text(
                                'Subtotal: ${fmtNum(item.closing)} ${item.unit}',
                                style: TextStyle(
                                  fontWeight: FontWeight.w800,
                                  fontSize: 12,
                                  color: neg ? AppColors.roseDark : AppColors.emeraldDark,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }),
                ],
              ),
            ),
            const SizedBox(height: 16),
          ],

          // ===== TEAM PERFORMANCE =====
          if (st.byTeam.isNotEmpty) ...[
            _panelCard(
              title: '👥 Team Activity Breakdown',
              child: Column(
                children: st.byTeam.asMap().entries.map((entry) {
                  final i = entry.key;
                  final t = entry.value;
                  return InkWell(
                    onTap: () => widget.onOpenReport(
                      cat: 'Team',
                      filterVal: t.teamName,
                      start: '$_month-01',
                      end: '$_month-31',
                    ),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
                      decoration: BoxDecoration(
                        color: i.isOdd ? AppColors.navy50 : Colors.white,
                        border: const Border(top: BorderSide(color: AppColors.borderSoft)),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(t.teamName, style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
                                Text(
                                  '${t.sheets} sheets • ${t.workerTasks} worker roles • Wages ₹${fmtNum(t.wages)}',
                                  style: const TextStyle(fontSize: 11.5, color: AppColors.mut),
                                ),
                              ],
                            ),
                          ),
                          Column(
                            crossAxisAlignment: CrossAxisAlignment.end,
                            children: [
                              Text('₹${fmtNum(t.workAmount)}', style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900)),
                              Text('Equip ₹${fmtNum(t.equipCost)}', style: const TextStyle(fontSize: 11, color: AppColors.mut)),
                            ],
                          ),
                        ],
                      ),
                    ),
                  );
                }).toList(),
              ),
            ),
            const SizedBox(height: 16),
          ],

          // ===== PROFIT & LOSS STATEMENT =====
          _panelCard(
            title: '💰 Profit & Loss Statement ($_month)',
            child: Column(
              children: [
                _plRow('+ Sales Revenue', st.salesRevenue, isRev: true),
                _plRow('− Agri Waste Cost', st.totalAgriCost),
                _plRow('− Pre-Processing Cost', st.totalPreProcCost),
                _plRow('− Worker Wages (All Labels)', st.totalWages),
                _plRow('− Equipment Cost (Din/Hr)', st.totalEquipmentCost),
                _plRow('− Rent / Service Cost', st.totalRentCost),
                _plRow('− Loader & Transport', st.totalLoaderCost),
                _plRow('− Binder Cost', st.totalBinderCost),
                Container(
                  color: AppColors.navy900,
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      const Text('True Net Profit / Loss', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w800)),
                      Text(
                        '₹${fmtNum(st.netProfit)}',
                        style: TextStyle(
                          color: isProfit ? const Color(0xFF6EE7B7) : const Color(0xFFFCA5A5),
                          fontWeight: FontWeight.w800,
                          fontSize: 15,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _kpiCard({
    required String label,
    required String value,
    required String footerLeft,
    required String footerRight,
    required Color accent,
    required Color iconBg,
    required IconData icon,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(14),
      child: Container(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.border),
          boxShadow: [
            BoxShadow(color: AppColors.navy900.withOpacity(0.07), blurRadius: 10, offset: const Offset(0, 3)),
          ],
        ),
        child: ClipRRect(
          borderRadius: BorderRadius.circular(13),
          child: Column(
            children: [
              Container(height: 4, color: accent),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(12, 10, 12, 9),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(
                            child: Text(
                              label,
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: AppColors.mut),
                            ),
                          ),
                          Container(
                            width: 30,
                            height: 30,
                            decoration: BoxDecoration(color: iconBg, borderRadius: BorderRadius.circular(8)),
                            child: Icon(icon, size: 17, color: accent),
                          ),
                        ],
                      ),
                      FittedBox(
                        fit: BoxFit.scaleDown,
                        alignment: Alignment.centerLeft,
                        child: Text(value, style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w800, color: AppColors.navy950)),
                      ),
                      Container(
                        padding: const EdgeInsets.only(top: 6),
                        decoration: const BoxDecoration(border: Border(top: BorderSide(color: AppColors.borderSoft))),
                        child: Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Flexible(child: Text(footerLeft, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 10.5, color: AppColors.mut))),
                            Text(footerRight, style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: AppColors.navy700)),
                          ],
                        ),
                      ),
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

  Widget _panelCard({required String title, required Widget child}) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
        boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.08), blurRadius: 12, offset: const Offset(0, 4))],
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(13),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              decoration: const BoxDecoration(gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800])),
              child: Text(title, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 14.5)),
            ),
            child,
          ],
        ),
      ),
    );
  }

  Widget _dashActionChip(IconData icon, String label, VoidCallback onTap) {
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(10),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppColors.border),
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 17, color: AppColors.navy800),
              const SizedBox(width: 6),
              Text(label, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.navy900)),
            ],
          ),
        ),
      ),
    );
  }

  Widget _plRow(String label, double amount, {bool isRev = false}) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10.5),
      decoration: const BoxDecoration(border: Border(top: BorderSide(color: AppColors.borderSoft))),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(label, style: TextStyle(fontSize: 13.5, fontWeight: isRev ? FontWeight.w700 : FontWeight.w500, color: isRev ? AppColors.emerald : AppColors.tx)),
          Text('₹${fmtNum(amount)}', style: TextStyle(fontSize: 13.5, fontWeight: isRev ? FontWeight.w800 : FontWeight.w600, color: isRev ? AppColors.emerald : AppColors.navy900)),
        ],
      ),
    );
  }
}
