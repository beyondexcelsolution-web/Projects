import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/export_service.dart';
import '../theme/app_theme.dart';

class AdvancesScreen extends StatefulWidget {
  final VoidCallback? onDataChanged;

  const AdvancesScreen({super.key, this.onDataChanged});

  @override
  State<AdvancesScreen> createState() => AdvancesScreenState();
}

class AdvancesScreenState extends State<AdvancesScreen> {
  List<WorkerAdvanceSummary> _summaries = [];
  List<Map<String, dynamic>> _advances = [];
  List<Map<String, dynamic>> _workers = [];
  List<Map<String, dynamic>> _accounts = [];
  String? _workerFilter;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final db = DatabaseHelper.instance;
    final sums = await db.getWorkerAdvanceSummaries();
    final advs = await db.listWorkerAdvances(workerName: _workerFilter);
    final wks = await db.listPeople(typeFilter: 'Worker');
    final accs = await db.listMaster('accounts');
    if (!mounted) return;
    setState(() {
      _summaries = sums;
      _advances = advs;
      _workers = wks;
      _accounts = accs;
      _loading = false;
    });
  }

  Future<void> _openAdvanceModal({Map<String, dynamic>? existing, String? prefillWorker, String? prefillPid}) async {
    final isEdit = existing != null;
    final dateCtrl = TextEditingController(text: existing != null ? (existing['adate'] ?? todayIso()).toString() : todayIso());
    final nameCtrl = TextEditingController(text: existing != null ? (existing['worker_name'] ?? '').toString() : (prefillWorker ?? ''));
    String pid = existing != null ? (existing['person_id'] ?? '').toString() : (prefillPid ?? '');
    final amtCtrl = TextEditingController(
      text: existing != null && toNum(existing['amount']) > 0 ? toNum(existing['amount']).toStringAsFixed(0) : '',
    );
    String advType = (existing?['advance_type'] ?? kAdvanceTypes.first).toString();
    if (!kAdvanceTypes.contains(advType)) advType = kAdvanceTypes.first;

    final accNames = _accounts.map((a) => (a['name'] ?? '').toString()).where((s) => s.isNotEmpty).toList();
    if (accNames.isEmpty) accNames.addAll(['Cash', 'UPI / PhonePe', 'HDFC Current A/C']);
    String accType = (existing?['account_type'] ?? accNames.first).toString();
    if (!accNames.contains(accType)) accNames.insert(0, accType);

    final remCtrl = TextEditingController(text: (existing?['remarks'] ?? '').toString());

    if (!mounted) return;
    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(18))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModal) => Padding(
          padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 18),
          child: SingleChildScrollView(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              mainAxisSize: MainAxisSize.min,
              children: [
                Center(
                  child: Container(
                    width: 40,
                    height: 4,
                    margin: const EdgeInsets.only(bottom: 12),
                    decoration: BoxDecoration(color: AppColors.border, borderRadius: BorderRadius.circular(99)),
                  ),
                ),
                Text(
                  isEdit ? '💸 Edit Worker Advance' : '💸 Give Worker Advance',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.navy900),
                ),
                const Text(
                  'Kisko advance diya, kitna diya, kis account se — sab track hoga',
                  style: TextStyle(fontSize: 12, color: AppColors.mut),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: dateCtrl,
                  readOnly: true,
                  onTap: () async {
                    DateTime init = DateTime.now();
                    try {
                      init = DateFormat('yyyy-MM-dd').parse(dateCtrl.text);
                    } catch (_) {}
                    final p = await showDatePicker(
                      context: ctx,
                      initialDate: init,
                      firstDate: DateTime(2020),
                      lastDate: DateTime(2035),
                    );
                    if (p != null) dateCtrl.text = DateFormat('yyyy-MM-dd').format(p);
                  },
                  decoration: const InputDecoration(
                    labelText: 'Date *',
                    suffixIcon: Icon(Icons.calendar_today_rounded, size: 18, color: AppColors.navy700),
                  ),
                ),
                const SizedBox(height: 10),
                if (_workers.isNotEmpty) ...[
                  const Text('Primary List se Worker chunein:', style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
                  const SizedBox(height: 6),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _workers.map((w) {
                        final wn = (w['name'] ?? '').toString();
                        final wId = (w['person_id'] ?? '').toString();
                        final sel = nameCtrl.text == wn;
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text('$wId • $wn'),
                            selected: sel,
                            selectedColor: AppColors.navy800,
                            labelStyle: TextStyle(color: sel ? Colors.white : AppColors.navy900, fontWeight: FontWeight.w700, fontSize: 12),
                            onSelected: (_) => setModal(() {
                              nameCtrl.text = wn;
                              pid = wId;
                            }),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 8),
                ],
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Worker Name *'),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: amtCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Advance Amount ₹ *'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: advType,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Advance Type'),
                        items: kAdvanceTypes.map((t) => DropdownMenuItem(value: t, child: Text(t))).toList(),
                        onChanged: (v) => setModal(() => advType = v ?? kAdvanceTypes.first),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  value: accType,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Kis Account se diya'),
                  items: accNames.map((a) => DropdownMenuItem(value: a, child: Text(a))).toList(),
                  onChanged: (v) => setModal(() => accType = v ?? accNames.first),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: remCtrl,
                  decoration: const InputDecoration(labelText: 'Remarks'),
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Expanded(
                      child: ElevatedButton.icon(
                        onPressed: () async {
                          if (nameCtrl.text.trim().isEmpty || toNum(amtCtrl.text) <= 0) {
                            ScaffoldMessenger.of(ctx).showSnackBar(
                              const SnackBar(content: Text('Worker Name aur Advance Amount zaroori hai.')),
                            );
                            return;
                          }
                          await DatabaseHelper.instance.saveWorkerAdvance({
                            'adate': dateCtrl.text.trim(),
                            'person_id': pid,
                            'worker_name': nameCtrl.text.trim(),
                            'amount': toNum(amtCtrl.text),
                            'advance_type': advType,
                            'account_type': accType,
                            'remarks': remCtrl.text.trim(),
                          }, id: existing?['id'] as int?);
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        },
                        icon: const Icon(Icons.save_rounded, size: 18),
                        label: const Text('Save Advance'),
                      ),
                    ),
                    if (isEdit) ...[
                      const SizedBox(width: 8),
                      IconButton(
                        style: IconButton.styleFrom(backgroundColor: AppColors.roseSoft),
                        icon: const Icon(Icons.delete_rounded, color: AppColors.rose),
                        onPressed: () async {
                          await DatabaseHelper.instance.deleteWorkerAdvance(existing['id'] as int);
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        },
                      ),
                    ],
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );

    if (saved == true) {
      await reload();
      widget.onDataChanged?.call();
    }
  }

  Future<void> _export(String fmt) async {
    final headers = ['Date', 'Worker ID', 'Worker Name', 'Type', 'Amount ₹', 'Account', 'Remarks'];
    final rows = _advances
        .map((a) => [a['adate'], a['person_id'], a['worker_name'], a['advance_type'], toNum(a['amount']), a['account_type'], a['remarks']])
        .toList();
    if (fmt == 'xlsx') {
      await ExportService.exportExcel(title: 'Worker Advances', headers: headers, rows: rows);
    } else {
      await ExportService.exportPdf(title: 'Worker Advances', headers: headers, rows: rows);
    }
  }

  @override
  Widget build(BuildContext context) {
    final totalEarned = _summaries.fold<double>(0, (s, w) => s + w.earnedWages);
    final totalAdv = _summaries.fold<double>(0, (s, w) => s + w.totalAdvance);
    final totalNet = totalEarned - totalAdv;

    return Scaffold(
      backgroundColor: AppColors.bg,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openAdvanceModal(prefillWorker: _workerFilter),
        icon: const Icon(Icons.add_rounded),
        label: const Text('+ Give Advance', style: TextStyle(fontWeight: FontWeight.w700)),
      ),
      body: RefreshIndicator(
        color: AppColors.navy800,
        onRefresh: reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 92),
          children: [
            Container(
              padding: const EdgeInsets.all(15),
              decoration: BoxDecoration(
                gradient: const LinearGradient(colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700]),
                borderRadius: BorderRadius.circular(15),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Container(
                        width: 42,
                        height: 42,
                        decoration: BoxDecoration(color: Colors.white.withOpacity(0.15), borderRadius: BorderRadius.circular(11)),
                        child: const Icon(Icons.payments_rounded, color: AppColors.goldLight, size: 22),
                      ),
                      const SizedBox(width: 12),
                      const Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Worker Advance & Hisab', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                            Text('Total Wages − Total Advance = Net Payable', style: TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5)),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      _topMini('Wages', '₹${fmtNum(totalEarned)}'),
                      const SizedBox(width: 8),
                      _topMini('Advance', '₹${fmtNum(totalAdv)}'),
                      const SizedBox(width: 8),
                      _topMini('Net Baaki', '₹${fmtNum(totalNet)}'),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: [
                      _heroBtn(Icons.table_chart_rounded, 'Excel', () => _export('xlsx')),
                      _heroBtn(Icons.picture_as_pdf_rounded, 'PDF', () => _export('pdf')),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),

            // ===== PER-WORKER WAGE vs ADVANCE LEDGER =====
            const Text('👷 Worker-Wise Advance & Net Balance (Tap to filter)', style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14)),
            const SizedBox(height: 8),
            if (_loading)
              const Padding(padding: EdgeInsets.all(30), child: Center(child: CircularProgressIndicator()))
            else ...[
              if (_summaries.isEmpty)
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
                  child: const Text('Abhi koi worker data nahi hai.', textAlign: TextAlign.center, style: TextStyle(color: AppColors.mut)),
                )
              else
                ..._summaries.map((w) {
                  final selected = _workerFilter == w.workerName;
                  final neg = w.netBalance < 0;
                  return Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    decoration: BoxDecoration(
                      color: selected ? AppColors.navy50 : Colors.white,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: selected ? AppColors.navy700 : AppColors.border, width: selected ? 1.6 : 1),
                    ),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(12),
                      onTap: () {
                        setState(() => _workerFilter = selected ? null : w.workerName);
                        reload();
                      },
                      child: Padding(
                        padding: const EdgeInsets.all(12),
                        child: Row(
                          children: [
                            if (w.personId.isNotEmpty)
                              Container(
                                margin: const EdgeInsets.only(right: 9),
                                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 4),
                                decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(6)),
                                child: Text(w.personId, style: const TextStyle(color: AppColors.goldLight, fontSize: 10.5, fontWeight: FontWeight.w800)),
                              ),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(w.workerName, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5, color: AppColors.navy900)),
                                  Text(
                                    'Wages: ₹${fmtNum(w.earnedWages)} (${w.taskCount} tasks)  •  Advance: ₹${fmtNum(w.totalAdvance)}',
                                    style: const TextStyle(fontSize: 11.5, color: AppColors.tx2, fontWeight: FontWeight.w600),
                                  ),
                                ],
                              ),
                            ),
                            Column(
                              crossAxisAlignment: CrossAxisAlignment.end,
                              children: [
                                Text(
                                  '₹${fmtNum(w.netBalance)}',
                                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5, color: neg ? AppColors.rose : AppColors.emerald),
                                ),
                                Text(neg ? 'Worker par baaki' : 'Dena baaki', style: const TextStyle(fontSize: 10, color: AppColors.mut)),
                              ],
                            ),
                            const SizedBox(width: 6),
                            IconButton(
                              tooltip: 'Give Advance',
                              icon: const Icon(Icons.add_circle_rounded, color: AppColors.emerald),
                              onPressed: () => _openAdvanceModal(prefillWorker: w.workerName, prefillPid: w.personId),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                }),
              const SizedBox(height: 14),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Text(
                    _workerFilter != null ? '📜 Advance History ($_workerFilter)' : '📜 All Advance Entries (${_advances.length})',
                    style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14),
                  ),
                  if (_workerFilter != null)
                    TextButton(
                      onPressed: () {
                        setState(() => _workerFilter = null);
                        reload();
                      },
                      child: const Text('Show All'),
                    ),
                ],
              ),
              if (_advances.isEmpty)
                Container(
                  padding: const EdgeInsets.all(24),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
                  child: const Text('Abhi koi advance entry nahi hai.', textAlign: TextAlign.center, style: TextStyle(color: AppColors.mut)),
                )
              else
                ..._advances.map((a) => Container(
                      margin: const EdgeInsets.only(bottom: 8),
                      decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
                      child: ListTile(
                        onTap: () => _openAdvanceModal(existing: a),
                        title: Text(
                          '${a['worker_name']} • ₹${fmtNum(toNum(a['amount']))}',
                          style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14),
                        ),
                        subtitle: Text(
                          '${a['adate']} • ${a['advance_type']} (${a['account_type']})${(a['remarks'] ?? '').toString().isNotEmpty ? '\nRemark: ${a['remarks']}' : ''}',
                          style: const TextStyle(fontSize: 12, color: AppColors.mut),
                        ),
                        trailing: const Icon(Icons.edit_rounded, size: 18, color: AppColors.navy700),
                      ),
                    )),
            ],
          ],
        ),
      ),
    );
  }

  Widget _topMini(String lbl, String val) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
        decoration: BoxDecoration(color: Colors.white.withOpacity(0.13), borderRadius: BorderRadius.circular(9)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(lbl, style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 10.5, fontWeight: FontWeight.w600)),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(val, style: const TextStyle(color: Colors.white, fontSize: 14.5, fontWeight: FontWeight.w800)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _heroBtn(IconData icon, String label, VoidCallback onTap) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
        decoration: BoxDecoration(
          color: Colors.white.withOpacity(0.15),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: Colors.white.withOpacity(0.28)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 15, color: Colors.white),
            const SizedBox(width: 6),
            Text(label, style: const TextStyle(color: Colors.white, fontSize: 12.5, fontWeight: FontWeight.w600)),
          ],
        ),
      ),
    );
  }
}
