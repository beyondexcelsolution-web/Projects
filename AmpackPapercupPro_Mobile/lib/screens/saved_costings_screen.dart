import 'package:flutter/material.dart';
import '../services/costing_engine.dart';
import '../services/db_helper.dart';
import '../services/export_service.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/donut_chart.dart';

class SavedCostingsScreen extends StatefulWidget {
  final void Function(Map<String, dynamic> sc) onOpenSavedCosting;
  final VoidCallback onDataChanged;

  const SavedCostingsScreen({
    super.key,
    required this.onOpenSavedCosting,
    required this.onDataChanged,
  });

  @override
  State<SavedCostingsScreen> createState() => SavedCostingsScreenState();
}

class SavedCostingsScreenState extends State<SavedCostingsScreen> {
  List<Map<String, dynamic>> rows = [];
  final Set<int> selectedIds = {};
  bool loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => loading = true);
    final list = await DbHelper.instance.getSavedCostings();
    if (!mounted) return;
    setState(() {
      rows = list;
      selectedIds.clear();
      loading = false;
    });
  }

  Future<void> _deleteSelected(List<int> ids) async {
    if (ids.isEmpty) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Confirm Delete', style: TextStyle(fontWeight: FontWeight.w900)),
        content: Text('Delete ${ids.length} saved costing record(s)?'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            style: ElevatedButton.styleFrom(backgroundColor: Colors.red.shade600, foregroundColor: Colors.white),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok == true) {
      await DbHelper.instance.deleteSavedCostings(ids);
      await reload();
      widget.onDataChanged();
      FirebaseSyncService.triggerBackgroundSync();
    }
  }

  @override
  Widget build(BuildContext context) {
    if (loading) return const Center(child: CircularProgressIndicator());
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        sectionCard(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Saved Costings Register', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
              const Text('Tap any Cup Profile to open exact saved costing in Dashboard', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 6,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (rows.isNotEmpty)
                    InkWell(
                      onTap: () => setState(() {
                        if (selectedIds.length == rows.length) {
                          selectedIds.clear();
                        } else {
                          selectedIds.addAll(rows.map((r) => r['id'] as int));
                        }
                      }),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Checkbox(
                            value: rows.isNotEmpty && selectedIds.length == rows.length,
                            visualDensity: VisualDensity.compact,
                            onChanged: (v) => setState(() {
                              selectedIds.clear();
                              if (v == true) selectedIds.addAll(rows.map((r) => r['id'] as int));
                            }),
                          ),
                          const Text('Select All', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                        ],
                      ),
                    ),
                  if (selectedIds.isNotEmpty)
                    ElevatedButton.icon(
                      style: ElevatedButton.styleFrom(backgroundColor: Colors.red.shade600, foregroundColor: Colors.white),
                      onPressed: () => _deleteSelected(selectedIds.toList()),
                      icon: const Icon(Icons.delete_outline, size: 15),
                      label: Text('Delete (${selectedIds.length})', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                    ),
                  OutlinedButton.icon(
                    onPressed: () => ExportService.exportSavedCostings(asPdf: false),
                    icon: const Icon(Icons.table_view, size: 15, color: Color(0xFF047857)),
                    label: const Text('Excel', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFF047857))),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => ExportService.exportSavedCostings(asPdf: true),
                    icon: const Icon(Icons.picture_as_pdf, size: 15, color: Color(0xFFE11D48)),
                    label: const Text('PDF', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFFE11D48))),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),
        if (rows.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Saved Costings Yet.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...rows.map((sc) {
            final id = sc['id'] as int;
            final m = CostingEngine.metricsFromSavedCosting(sc);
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
                          value: selectedIds.contains(id),
                          visualDensity: VisualDensity.compact,
                          onChanged: (v) => setState(() => v == true ? selectedIds.add(id) : selectedIds.remove(id)),
                        ),
                        Expanded(
                          child: InkWell(
                            onTap: () => widget.onOpenSavedCosting(sc),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(sc['cup_name'].toString(), style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.primaryBlue)),
                                Text('${sc['paper_name'] ?? ''} (${sc['gsm']} GSM) • ${sc['saved_date']}',
                                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: AppColors.textMuted)),
                              ],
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
                        Text('Base: ₹${m.baseCost.toStringAsFixed(3)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                        Text('Sell: ₹${m.sellingRate.toStringAsFixed(3)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                        Text('Margin: +₹${m.profitPerPiece.toStringAsFixed(3)} (${m.profitPct}%)', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.emerald)),
                        Text('Monthly: ₹${CostingEngine.formatIndianNumber(m.monthlyProfit)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: Color(0xFF065F46))),
                      ],
                    ),
                    if ((sc['notes'] ?? '').toString().isNotEmpty)
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text('Note: ${sc['notes']}', style: const TextStyle(fontSize: 11, fontStyle: FontStyle.italic, color: AppColors.textMuted)),
                      ),
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        TextButton.icon(
                          onPressed: () => widget.onOpenSavedCosting(sc),
                          icon: const Icon(Icons.folder_open, size: 15, color: Color(0xFF0F766E)),
                          label: const Text('Open', style: TextStyle(color: Color(0xFF0F766E), fontWeight: FontWeight.w800)),
                        ),
                        IconButton(
                          tooltip: 'Excel',
                          onPressed: () => ExportService.exportCostingExcel(m),
                          icon: const Icon(Icons.table_view, size: 18, color: Color(0xFF047857)),
                        ),
                        IconButton(
                          tooltip: 'PDF',
                          onPressed: () => ExportService.exportCostingPdf(m),
                          icon: const Icon(Icons.picture_as_pdf, size: 18, color: Color(0xFFE11D48)),
                        ),
                        IconButton(
                          tooltip: 'Delete',
                          onPressed: () => _deleteSelected([id]),
                          icon: Icon(Icons.delete_outline, size: 18, color: Colors.red.shade600),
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
}
