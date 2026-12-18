import 'dart:math';
import 'package:flutter/material.dart';
import '../services/costing_engine.dart';
import '../services/db_helper.dart';
import '../services/export_service.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/donut_chart.dart';

class MastersScreen extends StatefulWidget {
  final VoidCallback onDataChanged;
  final void Function(int cupId) onViewCupInDashboard;
  final int initialSubTab;

  const MastersScreen({
    super.key,
    required this.onDataChanged,
    required this.onViewCupInDashboard,
    this.initialSubTab = 0,
  });

  @override
  State<MastersScreen> createState() => MastersScreenState();
}

class MastersScreenState extends State<MastersScreen> with SingleTickerProviderStateMixin {
  late TabController _tabController;
  List<Map<String, dynamic>> papers = [];
  List<Map<String, dynamic>> cups = [];
  List<Map<String, dynamic>> polybags = [];
  List<Map<String, dynamic>> cartons = [];
  bool loading = true;

  final Set<int> selPapers = {};
  final Set<int> selCups = {};
  final Set<int> selPolybags = {};
  final Set<int> selCartons = {};

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 4, vsync: this, initialIndex: widget.initialSubTab);
    reload();
  }

  void switchSubTab(int index) {
    if (index >= 0 && index < 4) {
      _tabController.animateTo(index);
    }
  }

  Future<void> reload() async {
    setState(() => loading = true);
    final p = await DbHelper.instance.getPapers();
    final c = await DbHelper.instance.getCups();
    final pb = await DbHelper.instance.getPolybags();
    final ct = await DbHelper.instance.getCartons();
    if (!mounted) return;
    setState(() {
      papers = p;
      cups = c;
      polybags = pb;
      cartons = ct;
      selPapers.clear();
      selCups.clear();
      selPolybags.clear();
      selCartons.clear();
      loading = false;
    });
  }

  void _notifyParentAndSync() {
    widget.onDataChanged();
    FirebaseSyncService.triggerBackgroundSync();
  }

  Future<void> _confirmBulkDelete(String label, List<int> ids, Future<void> Function() action) async {
    if (ids.isEmpty) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Are you sure?', style: TextStyle(fontWeight: FontWeight.w900)),
        content: Text('Delete ${ids.length} selected $label? This cannot be undone.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: Colors.red.shade600, foregroundColor: Colors.white),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Yes, Delete'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await action();
      await reload();
      _notifyParentAndSync();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Container(
          color: Colors.white,
          child: TabBar(
            controller: _tabController,
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            labelColor: AppColors.navy,
            unselectedLabelColor: AppColors.textMuted,
            indicatorColor: AppColors.navy,
            labelStyle: const TextStyle(fontWeight: FontWeight.w800, fontSize: 12),
            tabs: const [
              Tab(text: 'Paper Master'),
              Tab(text: 'Cup Master'),
              Tab(text: 'Polybag Master'),
              Tab(text: 'Carton Master'),
            ],
          ),
        ),
        Expanded(
          child: loading
              ? const Center(child: CircularProgressIndicator())
              : TabBarView(
                  controller: _tabController,
                  children: [
                    _buildPaperTab(),
                    _buildCupTab(),
                    _buildPolybagTab(),
                    _buildCartonTab(),
                  ],
                ),
        ),
      ],
    );
  }

  Widget _actionHeader({
    required String title,
    required String subtitle,
    required Color accent,
    required String addLabel,
    required VoidCallback onAdd,
    required VoidCallback onExcel,
    required VoidCallback onPdf,
    required bool allSelected,
    required int selectedCount,
    required bool hasRows,
    required ValueChanged<bool> onSelectAll,
    required VoidCallback onBulkDelete,
  }) {
    return sectionCard(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                    Text(subtitle, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppColors.textMuted)),
                  ],
                ),
              ),
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(
                  backgroundColor: accent,
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                ),
                onPressed: onAdd,
                icon: const Icon(Icons.add, size: 16),
                label: Text(addLabel, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (hasRows)
                InkWell(
                  onTap: () => onSelectAll(!allSelected),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Checkbox(value: allSelected, onChanged: (v) => onSelectAll(v ?? false), visualDensity: VisualDensity.compact),
                      const Text('Select All', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                    ],
                  ),
                ),
              if (selectedCount > 0)
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: Colors.red.shade600,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                  ),
                  onPressed: onBulkDelete,
                  icon: const Icon(Icons.delete_outline, size: 15),
                  label: Text('Delete ($selectedCount)', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                ),
              OutlinedButton.icon(
                onPressed: onExcel,
                icon: const Icon(Icons.table_view, size: 15, color: Color(0xFF047857)),
                label: const Text('Excel', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFF047857))),
              ),
              OutlinedButton.icon(
                onPressed: onPdf,
                icon: const Icon(Icons.picture_as_pdf, size: 15, color: Color(0xFFE11D48)),
                label: const Text('PDF', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFFE11D48))),
              ),
            ],
          ),
        ],
      ),
    );
  }

  // ----------------- 1. PAPER MASTER -----------------
  Widget _buildPaperTab() {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        _actionHeader(
          title: 'Paper Stock Master',
          subtitle: 'Basic rate, GST, freight & landed rate (₹/kg) • Ascending order',
          accent: AppColors.primaryBlue,
          addLabel: 'Add Paper',
          onAdd: () => showPaperModal(),
          onExcel: () => ExportService.exportPapers(asPdf: false),
          onPdf: () => ExportService.exportPapers(asPdf: true),
          hasRows: papers.isNotEmpty,
          allSelected: papers.isNotEmpty && selPapers.length == papers.length,
          selectedCount: selPapers.length,
          onSelectAll: (v) => setState(() {
            selPapers.clear();
            if (v) selPapers.addAll(papers.map((e) => e['id'] as int));
          }),
          onBulkDelete: () => _confirmBulkDelete('Paper(s)', selPapers.toList(), () => DbHelper.instance.deletePapers(selPapers.toList())),
        ),
        const SizedBox(height: 10),
        if (papers.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Paper Stock Added Yet.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...papers.map((p) {
            final id = p['id'] as int;
            final basic = (p['paper_rate_kg'] as num).toDouble();
            final gst = (p['gst_rate_kg'] as num).toDouble();
            final freight = (p['freight_rate_kg'] as num).toDouble();
            final landed = basic + gst + freight;
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: sectionCard(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Checkbox(
                          value: selPapers.contains(id),
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => v == true ? selPapers.add(id) : selPapers.remove(id)),
                        ),
                        Expanded(
                          child: Text(
                            p['name'].toString(),
                            style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w900, color: AppColors.textDark),
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(color: const Color(0xFFDBEAFE), borderRadius: BorderRadius.circular(12)),
                          child: Text('${(p['gsm'] as num).toInt()} GSM', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.navy)),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 12,
                      runSpacing: 4,
                      children: [
                        Text('Basic: ₹${basic.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        Text('GST: ₹${gst.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        Text('Freight: ₹${freight.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        Text('Landed: ₹${landed.toStringAsFixed(2)}/kg', style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w900, color: AppColors.navy)),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton.icon(onPressed: () => showPaperModal(existing: p), icon: const Icon(Icons.edit, size: 15), label: const Text('Edit')),
                        TextButton.icon(
                          onPressed: () => _confirmBulkDelete('Paper "${p['name']}"', [id], () => DbHelper.instance.deletePapers([id])),
                          icon: Icon(Icons.delete_outline, size: 15, color: Colors.red.shade600),
                          label: Text('Delete', style: TextStyle(color: Colors.red.shade600)),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
      ],
    );
  }

  Future<void> showPaperModal({Map<String, dynamic>? existing}) async {
    final nameCtrl = TextEditingController(text: existing?['name']?.toString() ?? '');
    final gsmCtrl = TextEditingController(text: (existing?['gsm'] ?? 175).toString());
    final basicCtrl = TextEditingController(text: existing != null ? (existing['paper_rate_kg'] as num).toStringAsFixed(2) : '108.00');
    final gstCtrl = TextEditingController(text: existing != null ? (existing['gst_rate_kg'] as num).toStringAsFixed(2) : '10.00');
    final frCtrl = TextEditingController(text: existing != null ? (existing['freight_rate_kg'] as num).toStringAsFixed(2) : '2.50');

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(existing == null ? 'Add Paper Stock' : 'Edit Paper Stock', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
              const SizedBox(height: 12),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Paper Reel / Stock Name', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              TextField(controller: gsmCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Paper GSM', border: OutlineInputBorder())),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: TextField(controller: basicCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Basic (₹/kg)', border: OutlineInputBorder()))),
                  const SizedBox(width: 8),
                  Expanded(child: TextField(controller: gstCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'GST (₹/kg)', border: OutlineInputBorder()))),
                  const SizedBox(width: 8),
                  Expanded(child: TextField(controller: frCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Freight (₹/kg)', border: OutlineInputBorder()))),
                ],
              ),
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryBlue, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                  onPressed: () async {
                    if (nameCtrl.text.trim().isEmpty) return;
                    await DbHelper.instance.savePaper({
                      'name': nameCtrl.text.trim(),
                      'gsm': double.tryParse(gsmCtrl.text) ?? 175.0,
                      'paper_rate_kg': double.tryParse(basicCtrl.text) ?? 108.0,
                      'gst_rate_kg': double.tryParse(gstCtrl.text) ?? 10.0,
                      'freight_rate_kg': double.tryParse(frCtrl.text) ?? 2.0,
                    }, id: existing?['id'] as int?);
                    if (ctx.mounted) Navigator.pop(ctx);
                    await reload();
                    _notifyParentAndSync();
                  },
                  child: const Text('Save Paper Master', style: TextStyle(fontWeight: FontWeight.w800)),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  // ----------------- 2. CUP MASTER -----------------
  Widget _buildCupTab() {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        _actionHeader(
          title: 'Cup Master (Product Profiles)',
          subtitle: 'Blank weight, bottom gross weight/rate, packaging & margin rules',
          accent: AppColors.emerald,
          addLabel: 'Add Cup',
          onAdd: () => showCupModal(),
          onExcel: () => ExportService.exportCups(asPdf: false),
          onPdf: () => ExportService.exportCups(asPdf: true),
          hasRows: cups.isNotEmpty,
          allSelected: cups.isNotEmpty && selCups.length == cups.length,
          selectedCount: selCups.length,
          onSelectAll: (v) => setState(() {
            selCups.clear();
            if (v) selCups.addAll(cups.map((e) => e['id'] as int));
          }),
          onBulkDelete: () => _confirmBulkDelete('Cup(s)', selCups.toList(), () => DbHelper.instance.deleteCups(selCups.toList())),
        ),
        const SizedBox(height: 10),
        if (cups.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Cup Profiles Added Yet.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...cups.map((c) {
            final id = c['id'] as int;
            final sPcs = (c['sample_pcs'] as num?)?.toInt() ?? 50;
            final sWt = (c['sample_weight_kg'] as num?)?.toDouble() ?? 0.088;
            final perPc = (sWt / (sPcs > 0 ? sPcs : 50)) * 1000.0;
            final finWt = (c['finished_cup_weight_gm'] as num?)?.toDouble() ?? 1.85;
            final btmWt = (c['bottom_gross_weight_gm'] as num?)?.toDouble() ?? 0.0;
            final btmRt = (c['bottom_rate_kg'] as num?)?.toDouble() ?? 0.0;
            final minP = (c['min_margin_paise'] as num?)?.toInt() ?? 1;
            final maxP = (c['max_margin_paise'] as num?)?.toInt() ?? 9;
            final hasPb = c['polybag_id'] != null;
            final hasCtn = c['carton_id'] != null;
            final pkgLabel = (hasPb && hasCtn)
                ? 'Attached'
                : (!hasPb && !hasCtn)
                    ? 'Packaging Missing'
                    : (!hasPb ? 'Polybag Missing' : 'Carton Missing');

            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: sectionCard(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Checkbox(
                          value: selCups.contains(id),
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => v == true ? selCups.add(id) : selCups.remove(id)),
                        ),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(c['name'].toString(), style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w900)),
                              Text('${c['paper_name'] ?? 'Assigned'} (${(c['gsm'] as num).toInt()} GSM)',
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.emerald)),
                            ],
                          ),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: (hasPb && hasCtn) ? const Color(0xFFD1FAE5) : const Color(0xFFFEF3C7),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            pkgLabel,
                            style: TextStyle(
                              fontSize: 10,
                              fontWeight: FontWeight.w800,
                              color: (hasPb && hasCtn) ? const Color(0xFF065F46) : const Color(0xFF92400E),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 12,
                      runSpacing: 4,
                      children: [
                        Text('Blank: ${perPc.toStringAsFixed(3)} gm', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                        Text('Cup Wt: ${finWt.toStringAsFixed(3)} gm', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                        Text('Bottom: ${CostingEngine.formatCleanDecimal(btmWt)} gm (₹${btmRt.toStringAsFixed(2)}/kg)', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.indigo)),
                        Text('Conv: ₹${(c['conversion_cost'] as num).toDouble().toStringAsFixed(3)}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                        Text('Margin: ${minP}p - ${maxP}p', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: AppColors.navy)),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton.icon(
                          onPressed: () => widget.onViewCupInDashboard(id),
                          icon: const Icon(Icons.pie_chart, size: 15, color: AppColors.emerald),
                          label: const Text('View', style: TextStyle(color: AppColors.emerald, fontWeight: FontWeight.w800)),
                        ),
                        TextButton.icon(onPressed: () => showCupModal(existing: c), icon: const Icon(Icons.edit, size: 15), label: const Text('Edit')),
                        TextButton.icon(
                          onPressed: () => _confirmBulkDelete('Cup "${c['name']}"', [id], () => DbHelper.instance.deleteCups([id])),
                          icon: Icon(Icons.delete_outline, size: 15, color: Colors.red.shade600),
                          label: Text('Delete', style: TextStyle(color: Colors.red.shade600)),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
      ],
    );
  }

  Future<void> showCupModal({Map<String, dynamic>? existing}) async {
    final nameCtrl = TextEditingController(text: existing?['name']?.toString() ?? '');
    int? selPaperId = existing?['paper_id'] as int? ?? (papers.isNotEmpty ? papers.first['id'] as int : null);
    final gsmCtrl = TextEditingController(text: (existing?['gsm'] ?? (papers.isNotEmpty ? papers.first['gsm'] : 175)).toString());
    final pcsCtrl = TextEditingController(text: (existing?['sample_pcs'] ?? 50).toString());
    final wtCtrl = TextEditingController(text: existing != null ? (existing['sample_weight_kg'] as num).toStringAsFixed(3) : '0.088');
    final finWtCtrl = TextEditingController(text: existing != null ? (existing['finished_cup_weight_gm'] as num).toStringAsFixed(3) : '2.100');
    final convCtrl = TextEditingController(text: existing != null ? (existing['conversion_cost'] as num).toStringAsFixed(3) : '0.120');
    final btmWtCtrl = TextEditingController(text: existing != null ? CostingEngine.formatCleanDecimal((existing['bottom_gross_weight_gm'] as num?)?.toDouble() ?? 0.0) : '0');
    final btmRtCtrl = TextEditingController(text: existing != null ? ((existing['bottom_rate_kg'] as num?)?.toDouble() ?? 0.0).toStringAsFixed(2) : '0.00');
    final dailyCtrl = TextEditingController(text: (existing?['production_per_day'] ?? 90000).toString());
    final daysCtrl = TextEditingController(text: (existing?['working_days_month'] ?? 25).toString());
    int? selPbId = existing?['polybag_id'] as int?;
    int? selCtnId = existing?['carton_id'] as int?;

    final minPCtrl = TextEditingController(text: (existing?['min_margin_paise'] ?? 1).toString());
    final maxPCtrl = TextEditingController(text: (existing?['max_margin_paise'] ?? 9).toString());
    final stepPCtrl = TextEditingController(text: (existing?['margin_step_paise'] ?? 1).toString());
    final hiddenSet = (existing?['hidden_rate_tiers'] ?? '')
        .toString()
        .split(',')
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toSet();

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) {
          final minP = max(1, int.tryParse(minPCtrl.text) ?? 1);
          final maxP = max(minP, int.tryParse(maxPCtrl.text) ?? 9);
          final stepP = max(1, int.tryParse(stepPCtrl.text) ?? 1);
          final allP = <int>[];
          for (var p = minP; p <= maxP && allP.length < 30; p += stepP) {
            allP.add(p);
          }

          return Padding(
            padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(existing == null ? 'Add New Cup Profile' : 'Edit Cup Profile: ${existing['name']}',
                      style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 12),
                  TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Cup Profile Name (e.g. 150 ML)', border: OutlineInputBorder())),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<int?>(
                    value: papers.any((p) => p['id'] == selPaperId) ? selPaperId : null,
                    decoration: const InputDecoration(labelText: 'Assigned Paper Stock', border: OutlineInputBorder()),
                    items: [
                      const DropdownMenuItem(value: null, child: Text('-- None --')),
                      ...papers.map((p) => DropdownMenuItem(value: p['id'] as int, child: Text('${p['name']} (${p['gsm']} GSM)'))),
                    ],
                    onChanged: (v) {
                      setModalState(() {
                        selPaperId = v;
                        final found = papers.where((p) => p['id'] == v);
                        if (found.isNotEmpty) gsmCtrl.text = found.first['gsm'].toString();
                      });
                    },
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: gsmCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Paper GSM', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: pcsCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Sample Blank Pcs', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: wtCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Sample Wt (kg)', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: finWtCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Ready Cup Wt (gm)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: convCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Conversion (₹)', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(color: const Color(0xFFEEF2FF), borderRadius: BorderRadius.circular(12), border: Border.all(color: const Color(0xFFC7D2FE))),
                    child: Row(
                      children: [
                        Expanded(child: TextField(controller: btmWtCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Bottom Gross Wt (gm/pc)', border: OutlineInputBorder(), fillColor: Colors.white, filled: true))),
                        const SizedBox(width: 8),
                        Expanded(child: TextField(controller: btmRtCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Bottom Rate (₹/kg)', border: OutlineInputBorder(), fillColor: Colors.white, filled: true))),
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: dailyCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Daily Output (pcs)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: daysCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Working Days/Mo', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: DropdownButtonFormField<int?>(
                          value: polybags.any((p) => p['id'] == selPbId) ? selPbId : null,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Polybag (Optional)', border: OutlineInputBorder()),
                          items: [
                            const DropdownMenuItem(value: null, child: Text('None')),
                            ...polybags.map((p) => DropdownMenuItem(value: p['id'] as int, child: Text(p['name'].toString(), overflow: TextOverflow.ellipsis))),
                          ],
                          onChanged: (v) => setModalState(() => selPbId = v),
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: DropdownButtonFormField<int?>(
                          value: cartons.any((c) => c['id'] == selCtnId) ? selCtnId : null,
                          isExpanded: true,
                          decoration: const InputDecoration(labelText: 'Carton (Optional)', border: OutlineInputBorder()),
                          items: [
                            const DropdownMenuItem(value: null, child: Text('None')),
                            ...cartons.map((c) => DropdownMenuItem(value: c['id'] as int, child: Text(c['name'].toString(), overflow: TextOverflow.ellipsis))),
                          ],
                          onChanged: (v) => setModalState(() => selCtnId = v),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  const Text('Profit Margin Range (Paise):', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: minPCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Min (p)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: maxPCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Max (p)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: stepPCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Step (p)', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: allP.map((p) {
                      final checked = !hiddenSet.contains(p.toString());
                      return FilterChip(
                        label: Text('${p}p', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                        selected: checked,
                        onSelected: (v) => setModalState(() {
                          if (v) {
                            hiddenSet.remove(p.toString());
                          } else {
                            hiddenSet.add(p.toString());
                          }
                        }),
                      );
                    }).toList(),
                  ),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton(
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                      onPressed: () async {
                        if (nameCtrl.text.trim().isEmpty) return;
                        final lo = max(1, int.tryParse(minPCtrl.text) ?? 1);
                        final hi = max(lo, int.tryParse(maxPCtrl.text) ?? 9);
                        final st = max(1, int.tryParse(stepPCtrl.text) ?? 1);
                        final allowed = allP.where((p) => !hiddenSet.contains(p.toString())).toList();
                        final minTier = allowed.isNotEmpty ? (allowed..sort()).first : lo;

                        await DbHelper.instance.saveCup({
                          'name': nameCtrl.text.trim(),
                          'paper_id': selPaperId,
                          'gsm': double.tryParse(gsmCtrl.text) ?? 175.0,
                          'sample_pcs': int.tryParse(pcsCtrl.text) ?? 50,
                          'sample_weight_kg': double.tryParse(wtCtrl.text) ?? 0.088,
                          'finished_cup_weight_gm': double.tryParse(finWtCtrl.text) ?? 2.100,
                          'bottom_gross_weight_gm': double.tryParse(btmWtCtrl.text) ?? 0.0,
                          'bottom_rate_kg': double.tryParse(btmRtCtrl.text) ?? 0.0,
                          'conversion_cost': double.tryParse(convCtrl.text) ?? 0.120,
                          'production_per_day': int.tryParse(dailyCtrl.text) ?? 90000,
                          'working_days_month': int.tryParse(daysCtrl.text) ?? 25,
                          'polybag_id': selPbId,
                          'carton_id': selCtnId,
                          'min_margin_paise': lo,
                          'max_margin_paise': hi,
                          'margin_step_paise': st,
                          'min_selling_margin': minTier * 0.010,
                          'hidden_rate_tiers': hiddenSet.join(','),
                        }, id: existing?['id'] as int?);
                        if (ctx.mounted) Navigator.pop(ctx);
                        await reload();
                        _notifyParentAndSync();
                      },
                      child: const Text('Save Cup Profile', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  // ----------------- 3. POLYBAG MASTER -----------------
  Widget _buildPolybagTab() {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        _actionHeader(
          title: 'Polybag Master',
          subtitle: 'Two-field Packing Count: 50 X 100 ( 5000 PCS )',
          accent: AppColors.purple,
          addLabel: 'Add Polybag',
          onAdd: () => showPolybagModal(),
          onExcel: () => ExportService.exportPolybags(asPdf: false),
          onPdf: () => ExportService.exportPolybags(asPdf: true),
          hasRows: polybags.isNotEmpty,
          allSelected: polybags.isNotEmpty && selPolybags.length == polybags.length,
          selectedCount: selPolybags.length,
          onSelectAll: (v) => setState(() {
            selPolybags.clear();
            if (v) selPolybags.addAll(polybags.map((e) => e['id'] as int));
          }),
          onBulkDelete: () => _confirmBulkDelete('Polybag(s)', selPolybags.toList(), () => DbHelper.instance.deletePolybags(selPolybags.toList())),
        ),
        const SizedBox(height: 10),
        if (polybags.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Polybags Added Yet.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...polybags.map((pb) {
            final id = pb['id'] as int;
            final pcs = (pb['packing_qty'] as num?)?.toInt() ?? 50;
            final pkt = (pb['packet_qty'] as num?)?.toInt() ?? 100;
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: sectionCard(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Checkbox(
                          value: selPolybags.contains(id),
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => v == true ? selPolybags.add(id) : selPolybags.remove(id)),
                        ),
                        Expanded(child: Text(pb['name'].toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w900))),
                      ],
                    ),
                    Wrap(
                      spacing: 12,
                      runSpacing: 4,
                      children: [
                        Text('Cup: ${pb['cup_name'] ?? 'All Cups / General'}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.purple)),
                        Text('Size: ${pb['length']} x ${pb['width']} in (${pb['line_type'] ?? 'Single Line'})', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        Text('Count: $pcs X $pkt ( ${pcs * pkt} PCS )', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                      ],
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton.icon(onPressed: () => showPolybagModal(existing: pb), icon: const Icon(Icons.edit, size: 15), label: const Text('Edit')),
                        TextButton.icon(
                          onPressed: () => _confirmBulkDelete('Polybag', [id], () => DbHelper.instance.deletePolybags([id])),
                          icon: Icon(Icons.delete_outline, size: 15, color: Colors.red.shade600),
                          label: Text('Delete', style: TextStyle(color: Colors.red.shade600)),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
      ],
    );
  }

  Future<void> showPolybagModal({Map<String, dynamic>? existing}) async {
    int? selCupId = existing?['cup_id'] as int? ?? (cups.isNotEmpty ? cups.first['id'] as int : null);
    final lenCtrl = TextEditingController(text: existing?['length']?.toString() ?? '8');
    final widCtrl = TextEditingController(text: existing?['width']?.toString() ?? '10');
    var lineType = (existing?['line_type'] ?? 'Single Line').toString();
    final pcsCtrl = TextEditingController(text: (existing?['packing_qty'] ?? 50).toString());
    final pktCtrl = TextEditingController(text: (existing?['packet_qty'] ?? 100).toString());

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) {
          final pcs = max(1, int.tryParse(pcsCtrl.text) ?? 50);
          final pkt = max(1, int.tryParse(pktCtrl.text) ?? 100);
          return Padding(
            padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(existing == null ? 'Add Polybag Master' : 'Edit Polybag Master', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<int?>(
                    value: cups.any((c) => c['id'] == selCupId) ? selCupId : null,
                    decoration: const InputDecoration(labelText: 'Applicable Cup Profile (Optional)', border: OutlineInputBorder()),
                    items: [
                      const DropdownMenuItem(value: null, child: Text('-- General / Link Later --')),
                      ...cups.map((c) => DropdownMenuItem(value: c['id'] as int, child: Text('${c['name']} (${(c['gsm'] as num).toInt()} GSM)'))),
                    ],
                    onChanged: (v) => setModalState(() => selCupId = v),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: lenCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Length (inch)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: widCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Width (inch)', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(
                        child: RadioListTile<String>(
                          title: const Text('Single Line', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                          value: 'Single Line',
                          groupValue: lineType,
                          contentPadding: EdgeInsets.zero,
                          onChanged: (v) => setModalState(() => lineType = v ?? 'Single Line'),
                        ),
                      ),
                      Expanded(
                        child: RadioListTile<String>(
                          title: const Text('Double Line', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                          value: 'Double Line',
                          groupValue: lineType,
                          contentPadding: EdgeInsets.zero,
                          onChanged: (v) => setModalState(() => lineType = v ?? 'Double Line'),
                        ),
                      ),
                    ],
                  ),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(color: const Color(0xFFFAF5FF), borderRadius: BorderRadius.circular(12), border: Border.all(color: const Color(0xFFE9D5FF))),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text('Packing Count', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                            Text('$pcs X $pkt ( ${pcs * pkt} PCS )', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 11, color: AppColors.purple)),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(child: TextField(controller: pcsCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Pcs / Sleeve', border: OutlineInputBorder(), filled: true, fillColor: Colors.white))),
                            const SizedBox(width: 8),
                            Expanded(child: TextField(controller: pktCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Packet / Bag Count', border: OutlineInputBorder(), filled: true, fillColor: Colors.white))),
                          ],
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton(
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.purple, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                      onPressed: () async {
                        await DbHelper.instance.savePolybag({
                          'cup_id': selCupId,
                          'length': double.tryParse(lenCtrl.text) ?? 8.0,
                          'width': double.tryParse(widCtrl.text) ?? 10.0,
                          'line_type': lineType,
                          'packing_qty': max(1, int.tryParse(pcsCtrl.text) ?? 50),
                          'packet_qty': max(1, int.tryParse(pktCtrl.text) ?? 100),
                        }, id: existing?['id'] as int?);
                        if (ctx.mounted) Navigator.pop(ctx);
                        await reload();
                        _notifyParentAndSync();
                      },
                      child: const Text('Save Polybag', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  // ----------------- 4. CARTON MASTER -----------------
  Widget _buildCartonTab() {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        _actionHeader(
          title: 'Master Carton Master',
          subtitle: 'Box capacity: 70 X 60 ( 4200 PCS ) & dimensions',
          accent: AppColors.amber,
          addLabel: 'Add Carton',
          onAdd: () => showCartonModal(),
          onExcel: () => ExportService.exportCartons(asPdf: false),
          onPdf: () => ExportService.exportCartons(asPdf: true),
          hasRows: cartons.isNotEmpty,
          allSelected: cartons.isNotEmpty && selCartons.length == cartons.length,
          selectedCount: selCartons.length,
          onSelectAll: (v) => setState(() {
            selCartons.clear();
            if (v) selCartons.addAll(cartons.map((e) => e['id'] as int));
          }),
          onBulkDelete: () => _confirmBulkDelete('Carton(s)', selCartons.toList(), () => DbHelper.instance.deleteCartons(selCartons.toList())),
        ),
        const SizedBox(height: 10),
        if (cartons.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Cartons Added Yet.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...cartons.map((c) {
            final id = c['id'] as int;
            final l = (c['length'] as num).toDouble();
            final b = (c['breadth'] as num).toDouble();
            final h = (c['height'] as num).toDouble();
            final cap = (c['capacity_pieces'] as num?)?.toInt() ?? 4000;
            final pkt = (c['cups_per_packet'] as num?)?.toInt() ?? 50;
            final slv = (c['polybag_sleeves'] as num?)?.toInt() ?? max(1, (cap / (pkt > 0 ? pkt : 50)).round());
            final rate = (c['rate'] as num).toDouble();
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: sectionCard(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Checkbox(
                          value: selCartons.contains(id),
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => v == true ? selCartons.add(id) : selCartons.remove(id)),
                        ),
                        Expanded(child: Text(c['name'].toString(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w900))),
                      ],
                    ),
                    Wrap(
                      spacing: 12,
                      runSpacing: 4,
                      children: [
                        Text('Cup: ${c['cup_name'] ?? 'All Cups / General'}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.amber)),
                        Text('Size: $l x $b x $h in (${(l * b * h).toStringAsFixed(1)} cu.in)', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        Text('Capacity: $slv X $pkt ( $cap PCS )', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: Color(0xFF92400E))),
                        Text('Rate: ₹${rate.toStringAsFixed(2)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                      ],
                    ),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton.icon(onPressed: () => showCartonModal(existing: c), icon: const Icon(Icons.edit, size: 15), label: const Text('Edit')),
                        TextButton.icon(
                          onPressed: () => _confirmBulkDelete('Carton', [id], () => DbHelper.instance.deleteCartons([id])),
                          icon: Icon(Icons.delete_outline, size: 15, color: Colors.red.shade600),
                          label: Text('Delete', style: TextStyle(color: Colors.red.shade600)),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            );
          }),
      ],
    );
  }

  Future<void> showCartonModal({Map<String, dynamic>? existing, int? forceCupId}) async {
    int? selCupId = forceCupId ?? (existing?['cup_id'] as int?) ?? (cups.isNotEmpty ? cups.first['id'] as int : null);
    final lCtrl = TextEditingController(text: existing?['length']?.toString() ?? '15');
    final bCtrl = TextEditingController(text: existing?['breadth']?.toString() ?? '16');
    final hCtrl = TextEditingController(text: existing?['height']?.toString() ?? '23');
    final slvCtrl = TextEditingController(text: (existing?['polybag_sleeves'] ?? 80).toString());
    final pktCtrl = TextEditingController(text: (existing?['cups_per_packet'] ?? 50).toString());
    final rateCtrl = TextEditingController(text: existing != null ? (existing['rate'] as num).toStringAsFixed(2) : '25.00');
    final noteCtrl = TextEditingController(text: existing?['extra_space_note']?.toString() ?? '');

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) {
          final slv = max(0, int.tryParse(slvCtrl.text) ?? 0);
          final pkt = max(0, int.tryParse(pktCtrl.text) ?? 0);
          final cap = slv * pkt;
          return Padding(
            padding: EdgeInsets.fromLTRB(16, 16, 16, MediaQuery.of(ctx).viewInsets.bottom + 16),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(existing == null ? 'Add Master Carton' : 'Edit Master Carton', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
                  const SizedBox(height: 12),
                  DropdownButtonFormField<int?>(
                    value: cups.any((c) => c['id'] == selCupId) ? selCupId : null,
                    decoration: const InputDecoration(labelText: 'Applicable Cup Profile', border: OutlineInputBorder()),
                    items: [
                      const DropdownMenuItem(value: null, child: Text('-- General / Link Later --')),
                      ...cups.map((c) => DropdownMenuItem(value: c['id'] as int, child: Text('${c['name']} (${(c['gsm'] as num).toInt()} GSM)'))),
                    ],
                    onChanged: (v) {
                      setModalState(() {
                        selCupId = v;
                        if (v != null && existing == null) {
                          final cup = cups.where((c) => c['id'] == v);
                          if (cup.isNotEmpty) {
                            final pbMatch = polybags.where((p) => p['id'] == cup.first['polybag_id'] || p['cup_id'] == v);
                            if (pbMatch.isNotEmpty) {
                              pktCtrl.text = (pbMatch.first['packing_qty'] ?? 50).toString();
                            }
                          }
                        }
                      });
                    },
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      Expanded(child: TextField(controller: lCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Length (L)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: bCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Breadth (B)', border: OutlineInputBorder()))),
                      const SizedBox(width: 8),
                      Expanded(child: TextField(controller: hCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Height (H)', border: OutlineInputBorder()))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(12), border: Border.all(color: const Color(0xFFFDE68A))),
                    child: Column(
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            const Text('Box Capacity', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 12)),
                            Text('$slv X $pkt ( $cap PCS )', style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 12, color: Color(0xFF92400E))),
                          ],
                        ),
                        const SizedBox(height: 8),
                        Row(
                          children: [
                            Expanded(child: TextField(controller: slvCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Polybag Sleeves', border: OutlineInputBorder(), filled: true, fillColor: Colors.white))),
                            const SizedBox(width: 8),
                            Expanded(child: TextField(controller: pktCtrl, keyboardType: TextInputType.number, onChanged: (_) => setModalState(() {}), decoration: const InputDecoration(labelText: 'Cups / Packet', border: OutlineInputBorder(), filled: true, fillColor: Colors.white))),
                          ],
                        ),
                        const SizedBox(height: 8),
                        TextField(controller: rateCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Box Purchase Rate (₹)', border: OutlineInputBorder(), filled: true, fillColor: Colors.white)),
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  TextField(controller: noteCtrl, decoration: const InputDecoration(labelText: 'Note (Optional)', border: OutlineInputBorder())),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    child: ElevatedButton(
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.amber, foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                      onPressed: () async {
                        await DbHelper.instance.saveCarton({
                          'cup_id': selCupId,
                          'length': double.tryParse(lCtrl.text) ?? 15.0,
                          'breadth': double.tryParse(bCtrl.text) ?? 16.0,
                          'height': double.tryParse(hCtrl.text) ?? 23.0,
                          'polybag_sleeves': max(1, int.tryParse(slvCtrl.text) ?? 80),
                          'cups_per_packet': max(1, int.tryParse(pktCtrl.text) ?? 50),
                          'rate': double.tryParse(rateCtrl.text) ?? 25.0,
                          'extra_space_note': noteCtrl.text.trim(),
                        }, id: existing?['id'] as int?);
                        if (ctx.mounted) Navigator.pop(ctx);
                        await reload();
                        _notifyParentAndSync();
                      },
                      child: const Text('Save Carton', style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
