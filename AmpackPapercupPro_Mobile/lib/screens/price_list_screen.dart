import 'dart:math';
import 'package:flutter/material.dart';
import '../services/costing_engine.dart';
import '../services/db_helper.dart';
import '../services/export_service.dart';
import '../widgets/donut_chart.dart';

class PriceListScreen extends StatefulWidget {
  final void Function(int cupId) onOpenCup;
  const PriceListScreen({super.key, required this.onOpenCup});

  @override
  State<PriceListScreen> createState() => PriceListScreenState();
}

class PriceListScreenState extends State<PriceListScreen> {
  List<CupMetrics> items = [];
  bool loading = true;

  int? overrideMinP;
  int? overrideMaxP;
  int overrideStepP = 1;

  final TextEditingController minCtrl = TextEditingController();
  final TextEditingController maxCtrl = TextEditingController();
  final TextEditingController stepCtrl = TextEditingController(text: '1');

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => loading = true);
    final cups = await DbHelper.instance.getCups();
    final loaded = <CupMetrics>[];
    for (final c in cups) {
      final m = await DbHelper.instance.getCupMetrics(c['id'] as int);
      if (m != null) loaded.add(m);
    }
    if (!mounted) return;
    setState(() {
      items = loaded;
      loading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (loading) return const Center(child: CircularProgressIndicator());

    // Group items by margin range
    final groups = <String, List<CupMetrics>>{};
    final groupTiers = <String, List<RateTier>>{};
    for (final m in items) {
      final minP = overrideMinP ?? m.minMarginPaise;
      final maxP = overrideMaxP ?? m.maxMarginPaise;
      final stepP = overrideMinP != null ? overrideStepP : m.marginStepPaise;
      final rk = '$minP-$maxP-$stepP';
      final tiers = overrideMinP != null && overrideMaxP != null
          ? CostingEngine.buildRateTiers(
              baseCost: m.baseCost,
              monthlyProduction: m.monthlyProduction,
              minP: minP,
              maxP: max(minP, maxP),
              stepP: max(1, stepP),
              minSellingMargin: CostingEngine.roundTo(minP * 0.010, 3),
            )
          : m.rateTiers;
      groups.putIfAbsent(rk, () => []).add(m.copyWithSellingRate(m.sellingRate));
      groupTiers[rk] = tiers;
    }

    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        sectionCard(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('All Items Price List', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
                        Text('One-page matrix grouped by margin ranges', style: TextStyle(fontSize: 11, color: AppColors.textMuted)),
                      ],
                    ),
                  ),
                  Row(
                    children: [
                      OutlinedButton.icon(
                        onPressed: () => ExportService.exportPriceList(
                          asPdf: false,
                          overrideMinP: overrideMinP,
                          overrideMaxP: overrideMaxP,
                          overrideStepP: overrideStepP,
                        ),
                        icon: const Icon(Icons.table_view, size: 15, color: Color(0xFF047857)),
                        label: const Text('Excel', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFF047857))),
                      ),
                      const SizedBox(width: 6),
                      OutlinedButton.icon(
                        onPressed: () => ExportService.exportPriceList(
                          asPdf: true,
                          overrideMinP: overrideMinP,
                          overrideMaxP: overrideMaxP,
                          overrideStepP: overrideStepP,
                        ),
                        icon: const Icon(Icons.picture_as_pdf, size: 15, color: Color(0xFFE11D48)),
                        label: const Text('PDF', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Color(0xFFE11D48))),
                      ),
                    ],
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: TextField(controller: minCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Min (p)', isDense: true, border: OutlineInputBorder()))),
                  const SizedBox(width: 6),
                  Expanded(child: TextField(controller: maxCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Max (p)', isDense: true, border: OutlineInputBorder()))),
                  const SizedBox(width: 6),
                  Expanded(child: TextField(controller: stepCtrl, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Step', isDense: true, border: OutlineInputBorder()))),
                  const SizedBox(width: 6),
                  ElevatedButton(
                    style: ElevatedButton.styleFrom(backgroundColor: AppColors.indigo, foregroundColor: Colors.white),
                    onPressed: () {
                      final lo = int.tryParse(minCtrl.text);
                      final hi = int.tryParse(maxCtrl.text);
                      final st = max(1, int.tryParse(stepCtrl.text) ?? 1);
                      if (lo != null && hi != null && lo >= 1 && hi >= lo) {
                        setState(() {
                          overrideMinP = lo;
                          overrideMaxP = hi;
                          overrideStepP = st;
                        });
                      }
                    },
                    child: const Text('Apply', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                children: [
                  ActionChip(
                    label: const Text('1p-9p', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                    onPressed: () => setState(() {
                      overrideMinP = 1;
                      overrideMaxP = 9;
                      overrideStepP = 1;
                      minCtrl.text = '1';
                      maxCtrl.text = '9';
                    }),
                  ),
                  ActionChip(
                    label: const Text('5p-15p', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                    onPressed: () => setState(() {
                      overrideMinP = 5;
                      overrideMaxP = 15;
                      overrideStepP = 1;
                      minCtrl.text = '5';
                      maxCtrl.text = '15';
                    }),
                  ),
                  ActionChip(
                    label: const Text('10p-20p', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                    onPressed: () => setState(() {
                      overrideMinP = 10;
                      overrideMaxP = 20;
                      overrideStepP = 1;
                      minCtrl.text = '10';
                      maxCtrl.text = '20';
                    }),
                  ),
                  ActionChip(
                    label: const Text('Item Master Ranges', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                    onPressed: () => setState(() {
                      overrideMinP = null;
                      overrideMaxP = null;
                      minCtrl.clear();
                      maxCtrl.clear();
                    }),
                  ),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        if (items.isEmpty)
          const Padding(
            padding: EdgeInsets.all(24),
            child: Center(child: Text('No Cup Items Found in Cup Master.', style: TextStyle(color: AppColors.textMuted, fontWeight: FontWeight.w700))),
          )
        else
          ...groups.entries.map((entry) {
            final rk = entry.key;
            final grpItems = entry.value;
            final sampleTiers = groupTiers[rk] ?? [];
            final pCols = sampleTiers.map((t) => t.paise).toList();
            return Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: sectionCard(
                padding: const EdgeInsets.all(10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Profit Range: ${rk.replaceAll('-', 'p to ')} (${grpItems.length} items)',
                        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.navy)),
                    const SizedBox(height: 8),
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      child: Table(
                        defaultColumnWidth: const IntrinsicColumnWidth(),
                        border: TableBorder.all(color: AppColors.gridBorder, width: 0.9),
                        children: [
                          TableRow(
                            decoration: const BoxDecoration(color: Color(0xFF1E293B)),
                            children: [
                              const Padding(padding: EdgeInsets.all(7), child: Text('Cup Item', style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800))),
                              const Padding(padding: EdgeInsets.all(7), child: Text('Base Cost', style: TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800))),
                              ...pCols.map((p) => Padding(
                                    padding: const EdgeInsets.all(7),
                                    child: Text('+${p}p', textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 11, fontWeight: FontWeight.w800)),
                                  )),
                            ],
                          ),
                          ...grpItems.map((it) {
                            final tList = overrideMinP != null && overrideMaxP != null
                                ? CostingEngine.buildRateTiers(
                                    baseCost: it.baseCost,
                                    monthlyProduction: it.monthlyProduction,
                                    minP: overrideMinP!,
                                    maxP: max(overrideMinP!, overrideMaxP!),
                                    stepP: max(1, overrideStepP),
                                    minSellingMargin: CostingEngine.roundTo(overrideMinP! * 0.010, 3),
                                  )
                                : it.rateTiers;
                            final tMap = {for (final t in tList) t.paise: t};
                            return TableRow(
                              decoration: const BoxDecoration(color: Colors.white),
                              children: [
                                InkWell(
                                  onTap: () {
                                    if (it.id != null) widget.onOpenCup(it.id!);
                                  },
                                  child: Padding(
                                    padding: const EdgeInsets.all(7),
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(it.name, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.primaryBlue)),
                                        Text('${it.paperName} (${it.gsm.toInt()}G)', style: const TextStyle(fontSize: 10, color: AppColors.textMuted)),
                                      ],
                                    ),
                                  ),
                                ),
                                Padding(
                                  padding: const EdgeInsets.all(7),
                                  child: Text('₹${it.baseCost.toStringAsFixed(3)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.navy)),
                                ),
                                ...pCols.map((p) {
                                  final t = tMap[p];
                                  if (t == null || t.isHidden) {
                                    return const Padding(padding: EdgeInsets.all(7), child: Text('-', textAlign: TextAlign.center, style: TextStyle(color: Colors.grey)));
                                  }
                                  return Padding(
                                    padding: const EdgeInsets.all(7),
                                    child: Text('₹${t.rate.toStringAsFixed(3)}', textAlign: TextAlign.center, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                                  );
                                }),
                              ],
                            );
                          }),
                        ],
                      ),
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
