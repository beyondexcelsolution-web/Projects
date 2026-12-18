import 'dart:math';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../services/costing_engine.dart';
import '../services/db_helper.dart';
import '../services/export_service.dart';
import '../services/firebase_sync_service.dart';
import '../widgets/donut_chart.dart';

class DashboardScreen extends StatefulWidget {
  final VoidCallback onDataChanged;
  final VoidCallback onRequestAddCup;
  final VoidCallback onRequestAddCarton;
  final void Function(int cupId) onRequestEditCup;

  const DashboardScreen({
    super.key,
    required this.onDataChanged,
    required this.onRequestAddCup,
    required this.onRequestAddCarton,
    required this.onRequestEditCup,
  });

  @override
  State<DashboardScreen> createState() => DashboardScreenState();
}

class DashboardScreenState extends State<DashboardScreen> {
  List<Map<String, dynamic>> allCups = [];
  int? selectedCupId;
  CupMetrics? metrics;
  Map<String, dynamic>? activeSavedObj;
  bool loading = true;
  bool showExcludedTiers = false;

  final TextEditingController _priceCtrl = TextEditingController();
  final FocusNode _priceFocus = FocusNode();

  @override
  void initState() {
    super.initState();
    reload();
  }

  @override
  void dispose() {
    _priceCtrl.dispose();
    _priceFocus.dispose();
    super.dispose();
  }

  Future<void> reload({int? selectCupId}) async {
    setState(() => loading = true);
    final cups = await DbHelper.instance.getCups();
    if (!mounted) return;

    if (activeSavedObj != null) {
      final allCartons = await DbHelper.instance.getCartons();
      final m = CostingEngine.metricsFromSavedCosting(activeSavedObj!, allCartons: allCartons);
      setState(() {
        allCups = cups;
        metrics = m;
        loading = false;
        if (!_priceFocus.hasFocus) {
          _priceCtrl.text = m.sellingRate.toStringAsFixed(3);
        }
      });
      return;
    }

    int? targetId = selectCupId ?? selectedCupId;
    if (targetId == null || !cups.any((c) => c['id'] == targetId)) {
      targetId = cups.isNotEmpty ? cups.first['id'] as int : null;
    }

    CupMetrics? loaded;
    if (targetId != null) {
      loaded = await DbHelper.instance.getCupMetrics(targetId);
    }

    if (!mounted) return;
    setState(() {
      allCups = cups;
      selectedCupId = targetId;
      metrics = loaded;
      loading = false;
      if (loaded != null && !_priceFocus.hasFocus) {
        _priceCtrl.text = loaded.sellingRate.toStringAsFixed(3);
      }
    });
  }

  Future<void> loadCupById(int cupId) async {
    activeSavedObj = null;
    await reload(selectCupId: cupId);
  }

  Future<void> openSavedCosting(Map<String, dynamic> sc) async {
    final allCartons = await DbHelper.instance.getCartons();
    final m = CostingEngine.metricsFromSavedCosting(sc, allCartons: allCartons);
    setState(() {
      activeSavedObj = sc;
      metrics = m;
      _priceCtrl.text = m.sellingRate.toStringAsFixed(3);
    });
  }

  Future<void> exitSavedMode() async {
    activeSavedObj = null;
    await reload();
  }

  void _applySellingPrice(double newRate, {bool fromTyping = false}) {
    if (metrics == null || newRate <= 0) return;
    final updated = metrics!.copyWithSellingRate(newRate);
    setState(() {
      metrics = updated;
      if (!fromTyping) {
        _priceCtrl.text = updated.sellingRate.toStringAsFixed(3);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    if (loading) {
      return const Center(child: CircularProgressIndicator());
    }

    return ListView(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 24),
      children: [
        if (activeSavedObj != null) _buildSavedModeBanner(),
        _buildTopControllerBar(),
        const SizedBox(height: 12),
        if (metrics == null)
          sectionCard(
            padding: const EdgeInsets.all(24),
            child: Column(
              children: [
                const Icon(Icons.local_cafe, size: 44, color: AppColors.primaryBlue),
                const SizedBox(height: 10),
                const Text('No Cup Profiles Available', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
                const SizedBox(height: 4),
                const Text(
                  'Add Paper Stock and Cup Profile from Masters tab to start costing.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 12, color: AppColors.textMuted),
                ),
                const SizedBox(height: 12),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(backgroundColor: AppColors.primaryBlue, foregroundColor: Colors.white),
                  onPressed: widget.onRequestAddCup,
                  icon: const Icon(Icons.add),
                  label: const Text('+ Add First Cup Profile', style: TextStyle(fontWeight: FontWeight.w800)),
                ),
              ],
            ),
          )
        else ...[
          _buildKpiGrid(metrics!),
          const SizedBox(height: 12),
          _buildBreakdownCard(metrics!),
          const SizedBox(height: 12),
          _buildSpecsCard(metrics!),
          const SizedBox(height: 12),
          _buildSimulatorCard(metrics!),
          const SizedBox(height: 12),
          _buildMatrixCard(metrics!),
        ],
      ],
    );
  }

  Widget _buildSavedModeBanner() {
    final sc = activeSavedObj!;
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFF0FDFA),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFF2DD4BF), width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.bookmark, color: Color(0xFF0F766E), size: 20),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  'Saved Costing #${sc['id']} — ${sc['cup_name']}',
                  style: const TextStyle(fontWeight: FontWeight.w900, fontSize: 13, color: Color(0xFF134E4A)),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(color: const Color(0xFFCCFBF1), borderRadius: BorderRadius.circular(10)),
                child: Text('${sc['saved_date']}', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFF115E59))),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [
              ElevatedButton.icon(
                style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF0D9488), foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6)),
                onPressed: () => _openSaveCostingDialog(isUpdate: true),
                icon: const Icon(Icons.save, size: 15),
                label: const Text('Update & Save', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
              ),
              OutlinedButton.icon(
                onPressed: () => _openSaveCostingDialog(isUpdate: false),
                icon: const Icon(Icons.copy, size: 14),
                label: const Text('Save as New', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
              ),
              OutlinedButton(
                onPressed: exitSavedMode,
                child: const Text('Exit Saved View', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildTopControllerBar() {
    final m = metrics;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        gradient: const LinearGradient(colors: [Color(0xFF1E3A8A), Color(0xFF312E81)]),
        borderRadius: BorderRadius.circular(18),
        boxShadow: const [BoxShadow(color: Color(0x221E3A8A), blurRadius: 8, offset: Offset(0, 3))],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'SELECT CUP PROFILE TO RUN FULL COSTING:',
            style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFFBFDBFE), letterSpacing: 0.6),
          ),
          const SizedBox(height: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: const Color(0xFF93C5FD), width: 1.5),
            ),
            child: DropdownButtonHideUnderline(
              child: DropdownButton<int?>(
                isExpanded: true,
                value: allCups.any((c) => c['id'] == selectedCupId) ? selectedCupId : null,
                hint: const Text('-- No Cups Available --', style: TextStyle(fontWeight: FontWeight.w800)),
                items: allCups.map((c) {
                  return DropdownMenuItem<int?>(
                    value: c['id'] as int,
                    child: Text(
                      '${c['name']} (${(c['gsm'] as num).toInt()} GSM)',
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark),
                    ),
                  );
                }).toList(),
                onChanged: (v) {
                  if (v != null) loadCupById(v);
                },
              ),
            ),
          ),
          const SizedBox(height: 8),
          // Assigned Paper box right beside/under Select Cup
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: Colors.white.withOpacity(0.14),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.white.withOpacity(0.25)),
            ),
            child: Row(
              children: [
                const Text('Assigned Paper: ', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFFBFDBFE))),
                Expanded(
                  child: Text(
                    m != null ? '${m.paperName} (${m.gsm.toInt()} GSM)' : 'None',
                    style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w900, color: Colors.white),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
          if (m != null) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF10B981),
                    foregroundColor: AppColors.textDark,
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                  onPressed: () => _openSaveCostingDialog(isUpdate: activeSavedObj != null),
                  icon: const Icon(Icons.bookmark_add, size: 16),
                  label: Text(activeSavedObj != null ? 'Update Saved' : 'Save Costing', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900)),
                ),
                if (m.id != null && activeSavedObj == null)
                  ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.primaryBlue,
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                    ),
                    onPressed: () => widget.onRequestEditCup(m.id!),
                    icon: const Icon(Icons.edit, size: 15),
                    label: const Text('Edit Cup', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                  ),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF047857),
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                  onPressed: () => ExportService.exportCostingExcel(m),
                  icon: const Icon(Icons.table_view, size: 15),
                  label: const Text('Excel', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                ),
                ElevatedButton.icon(
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFFE11D48),
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                  ),
                  onPressed: () => ExportService.exportCostingPdf(m),
                  icon: const Icon(Icons.picture_as_pdf, size: 15),
                  label: const Text('PDF', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800)),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Widget _buildKpiGrid(CupMetrics m) {
    return Column(
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // KPI 1: Active Profile
            Expanded(
              child: sectionCard(
                padding: const EdgeInsets.all(11),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('ACTIVE PROFILE', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textMuted)),
                    const SizedBox(height: 3),
                    Text(m.name, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark), maxLines: 1, overflow: TextOverflow.ellipsis),
                    const SizedBox(height: 4),
                    Text('Paper: ${m.paperName}', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.primaryBlue), maxLines: 1, overflow: TextOverflow.ellipsis),
                    Text('Blank Weight: ${m.perPieceWeightGm.toStringAsFixed(3)} gm', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textDark)),
                  ],
                ),
              ),
            ),
            const SizedBox(width: 8),
            // KPI 2: Base Cost (To Us)
            Expanded(
              child: sectionCard(
                padding: const EdgeInsets.all(11),
                color: const Color(0xFFEFF6FF),
                borderColor: const Color(0xFF93C5FD),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('BASE COST (TO US)', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.navy)),
                    const SizedBox(height: 3),
                    Text('₹${m.baseCost.toStringAsFixed(3)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: AppColors.primaryBlue)),
                    const SizedBox(height: 4),
                    Text(
                      'Blank: ₹${m.paperBlankCost.toStringAsFixed(3)} + GST: ₹${m.gstCost.toStringAsFixed(3)} + Fr: ₹${m.freightCost.toStringAsFixed(3)} + Conv: ₹${m.conversionCost.toStringAsFixed(3)}',
                      style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.textDark, height: 1.25),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            // KPI 3: Selling Rate
            Expanded(
              child: sectionCard(
                padding: const EdgeInsets.all(11),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('SELLING RATE', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textMuted)),
                    const SizedBox(height: 3),
                    Text('₹${m.sellingRate.toStringAsFixed(3)}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                    const SizedBox(height: 3),
                    Text('Margin: ₹${m.profitPerPiece.toStringAsFixed(3)}', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.emerald)),
                  ],
                ),
              ),
            ),
            const SizedBox(width: 8),
            // KPI 4: Monthly Profit
            Expanded(
              child: sectionCard(
                padding: const EdgeInsets.all(11),
                color: const Color(0xFFECFDF5),
                borderColor: const Color(0xFF6EE7B7),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('MONTHLY PROFIT', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFF065F46))),
                    const SizedBox(height: 3),
                    Text('₹${CostingEngine.formatIndianNumber(m.monthlyProfit)}', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w900, color: AppColors.emerald)),
                    const SizedBox(height: 3),
                    Text('Volume: ${(m.monthlyProduction / 100000).toStringAsFixed(1)} Lakh/mo', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textDark)),
                  ],
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        // KPI 5: Landed Paper & Monthly Investment in Blanks
        sectionCard(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('LANDED PAPER', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textMuted)),
                    Text('₹${m.totalLandedRateKg.toStringAsFixed(2)} /kg', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: AppColors.textDark)),
                    Text('Monthly Blank Required: ${CostingEngine.formatIndianNumber(m.blanksRequiredMonthKg)} kg',
                        style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textDark)),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  const Text('Monthly Investment in Blanks', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.textMuted)),
                  Text(
                    '₹${CostingEngine.formatIndianNumber(m.monthlyBlankInvestment)}',
                    style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: AppColors.indigo),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildBreakdownCard(CupMetrics m) {
    return sectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Expanded(
                child: Text('Selling Price Percentage Breakdown', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark)),
              ),
              Text('₹${m.sellingRate.toStringAsFixed(3)}', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: AppColors.primaryBlue)),
            ],
          ),
          const Divider(height: 16),
          Center(
            child: SellingBreakdownDonut(
              rawMaterialPct: m.rawMaterialPct,
              conversionPct: m.conversionPct,
              profitPct: m.profitPct,
              sellingPrice: m.sellingRate,
              size: 185,
            ),
          ),
          const SizedBox(height: 12),
          _shareBar(
            title: '1. Raw Material (Paper Blank)',
            pct: m.rawMaterialPct,
            amountText: '₹${m.blankCost.toStringAsFixed(3)} / cup',
            color: AppColors.primaryBlue,
            bg: const Color(0xFFEFF6FF),
          ),
          const SizedBox(height: 8),
          _shareBar(
            title: '2. Conversion Cost (Power, Labour)',
            pct: m.conversionPct,
            amountText: '₹${m.conversionCost.toStringAsFixed(3)} / cup',
            color: AppColors.amber,
            bg: const Color(0xFFFFFBEB),
          ),
          const SizedBox(height: 8),
          _shareBar(
            title: '3. Net Profit Margin',
            pct: m.profitPct,
            amountText: '₹${m.profitPerPiece.toStringAsFixed(3)} / cup',
            color: AppColors.emerald,
            bg: const Color(0xFFECFDF5),
          ),
        ],
      ),
    );
  }

  Widget _shareBar({
    required String title,
    required double pct,
    required String amountText,
    required Color color,
    required Color bg,
  }) {
    final norm = (pct / 100.0).clamp(0.0, 1.0);
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(12), border: Border.all(color: color.withOpacity(0.3))),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(title, style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.textDark)),
              Text('$pct%', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w900, color: color)),
            ],
          ),
          const SizedBox(height: 5),
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: LinearProgressIndicator(value: norm, minHeight: 7, backgroundColor: color.withOpacity(0.18), valueColor: AlwaysStoppedAnimation(color)),
          ),
          const SizedBox(height: 4),
          Align(alignment: Alignment.centerRight, child: Text(amountText, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: AppColors.textMuted))),
        ],
      ),
    );
  }

  Widget _buildSpecsCard(CupMetrics m) {
    return sectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Production & Material Specifications', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900, color: AppColors.textDark)),
          const Divider(height: 16),
          // 1. Paper Blank & Finished Cup Weight
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: AppColors.bg, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('1. PAPER BLANK & FINISHED CUP WEIGHT', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textDark)),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Blank Weight per Pcs:', style: TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w600)),
                          Text('${m.perPieceWeightGm.toStringAsFixed(3)} gm', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w900)),
                        ],
                      ),
                    ),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Paper Cup Weight per Pcs:', style: TextStyle(fontSize: 11, color: AppColors.textMuted, fontWeight: FontWeight.w600)),
                          Text('${m.finishedCupWeightGm.toStringAsFixed(3)} gm', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w900)),
                        ],
                      ),
                    ),
                  ],
                ),
                const Divider(height: 12),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('Bottom Gross Wt: ${CostingEngine.formatCleanDecimal(m.bottomGrossWeightGm)} gm', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.navy)),
                    Text('Rate: ₹${m.bottomRateKg.toStringAsFixed(2)}/kg', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.indigo)),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          // 2. Production & Material Need
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: AppColors.bg, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('2. PRODUCTION & MATERIAL NEED', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.textDark)),
                    Text('${m.workingDaysMonth} Days/Mo', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: AppColors.emerald)),
                  ],
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(child: Text('Daily Output:\n${CostingEngine.formatIndianInt(m.productionPerDay)} pcs', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                    Expanded(child: Text('Monthly Output:\n${(m.monthlyProduction / 100000).toStringAsFixed(1)} Lakh', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                  ],
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(child: Text('Daily Paper:\n${m.blanksRequiredDayKg.toStringAsFixed(2)} kg', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                    Expanded(child: Text('Monthly Blank Required:\n${CostingEngine.formatIndianNumber(m.blanksRequiredMonthKg)} kg', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                  ],
                ),
                const Divider(height: 12),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text('Monthly Bottom Required:', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                    Text(
                      '${CostingEngine.formatIndianNumber(m.monthlyBottomRequiredKg)} kg'
                      '${m.bottomRateKg > 0 && m.monthlyBottomRequiredKg > 0 ? " (₹${CostingEngine.formatIndianNumber(m.monthlyBottomInvestment)})" : ""}',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: AppColors.indigo),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          // 3. Box Sizes for This Cup (70 X 60 ( 4200 PCS ))
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: const Color(0xFFFFFBEB), borderRadius: BorderRadius.circular(12), border: Border.all(color: const Color(0xFFFDE68A))),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text('BOX SIZES FOR THIS CUP (${m.cupCartons.length})', style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w900, color: Color(0xFF78350F))),
                    InkWell(
                      onTap: widget.onRequestAddCarton,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(color: AppColors.amber, borderRadius: BorderRadius.circular(8)),
                        child: const Text('+ Add', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: Colors.white)),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                if (m.cupCartons.isEmpty)
                  const Text('No box sizes added for this cup yet.', style: TextStyle(fontSize: 11, color: Color(0xFF92400E)))
                else
                  Table(
                    border: TableBorder.all(color: AppColors.gridBorder, width: 0.8),
                    columnWidths: const {0: FlexColumnWidth(1.2), 1: FlexColumnWidth(1.8), 2: FlexColumnWidth(0.9)},
                    children: [
                      const TableRow(
                        decoration: BoxDecoration(color: AppColors.gridHeader),
                        children: [
                          Padding(padding: EdgeInsets.all(5), child: Text('Size (LxBxH)', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800))),
                          Padding(padding: EdgeInsets.all(5), child: Text('Box Capacity', textAlign: TextAlign.center, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800))),
                          Padding(padding: EdgeInsets.all(5), child: Text('Rate', textAlign: TextAlign.right, style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800))),
                        ],
                      ),
                      ...m.cupCartons.map((c) {
                        final cap = (c['capacity_pieces'] as num?)?.toInt() ?? 4000;
                        final pkt = (c['cups_per_packet'] as num?)?.toInt() ?? 50;
                        final slv = (c['polybag_sleeves'] as num?)?.toInt() ?? max(1, (cap / (pkt > 0 ? pkt : 50)).round());
                        return TableRow(
                          decoration: const BoxDecoration(color: Colors.white),
                          children: [
                            Padding(padding: const EdgeInsets.all(5), child: Text('${c['length']} x ${c['breadth']} x ${c['height']}"', style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                            Padding(padding: const EdgeInsets.all(5), child: Text('$slv X $pkt ( $cap PCS )', textAlign: TextAlign.center, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w900, color: Color(0xFF78350F)))),
                            Padding(padding: const EdgeInsets.all(5), child: Text('₹${((c['rate'] as num?)?.toDouble() ?? 0.0).toStringAsFixed(2)}', textAlign: TextAlign.right, style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700))),
                          ],
                        );
                      }),
                    ],
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSimulatorCard(CupMetrics m) {
    final livePct = m.sellingRate > 0 ? (m.profitPerPiece / m.sellingRate) * 100.0 : 0.0;
    return sectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Live Price & Profit Simulator', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
              TextButton.icon(
                onPressed: () => _applySellingPrice(m.minAllowedRate),
                icon: const Icon(Icons.rotate_left, size: 15),
                label: const Text('Reset', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
              ),
            ],
          ),
          TextField(
            controller: _priceCtrl,
            focusNode: _priceFocus,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: AppColors.textDark),
            decoration: const InputDecoration(
              labelText: 'Selling Price / Cup (₹)',
              prefixText: '₹ ',
              border: OutlineInputBorder(),
            ),
            onChanged: (val) {
              final parsed = double.tryParse(val);
              if (parsed != null && parsed > 0) _applySellingPrice(parsed, fromTyping: true);
            },
          ),
          const SizedBox(height: 10),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Allowed Pricing Presets:', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
              Text(
                'Cost ₹${m.baseCost.toStringAsFixed(3)} → ₹${CostingEngine.formatPresetPrice(m.roundedBaseCost)}',
                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: AppColors.navy),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: m.allowedPricePresets.map((p) {
              final isSel = (p - m.sellingRate).abs() < 0.0005;
              return ChoiceChip(
                label: Text('₹${CostingEngine.formatPresetPrice(p)}',
                    style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: isSel ? Colors.white : AppColors.textDark)),
                selected: isSel,
                selectedColor: AppColors.primaryBlue,
                backgroundColor: Colors.white,
                onSelected: (_) => _applySellingPrice(p),
              );
            }).toList(),
          ),
          const SizedBox(height: 12),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              gradient: const LinearGradient(colors: [Color(0xFF0F172A), Color(0xFF1E3A8A)]),
              borderRadius: BorderRadius.circular(14),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('PROJECTED MONTHLY NET PROFIT', style: TextStyle(fontSize: 10, fontWeight: FontWeight.w800, color: Color(0xFFBFDBFE))),
                const SizedBox(height: 2),
                Text('₹${CostingEngine.formatIndianNumber(m.monthlyProfit)}',
                    style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w900, color: Color(0xFF34D399))),
                Text('${CostingEngine.formatIndianInt(m.monthlyProduction)} cups/mo', style: const TextStyle(fontSize: 11, color: Colors.white70)),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(color: Colors.white.withOpacity(0.1), borderRadius: BorderRadius.circular(10)),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('NET MARGIN / CUP', style: TextStyle(fontSize: 9, color: Colors.white70, fontWeight: FontWeight.w700)),
                            Text('${m.profitPerPiece >= 0 ? '+' : ''}₹${m.profitPerPiece.toStringAsFixed(3)}',
                                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: Colors.white)),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Container(
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(color: const Color(0xFF10B981).withOpacity(0.2), borderRadius: BorderRadius.circular(10)),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('NET PROFIT MARGIN (%)', style: TextStyle(fontSize: 9, color: Color(0xFFA7F3D0), fontWeight: FontWeight.w700)),
                            Text('${livePct.toStringAsFixed(2)}%', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900, color: Color(0xFF6EE7B7))),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildMatrixCard(CupMetrics m) {
    final visibleTiers = m.rateTiers.where((t) => showExcludedTiers || !t.isHidden).toList();
    return sectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Profit Margin Matrix (${m.minMarginPaise}p to ${m.maxMarginPaise}p)',
              style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w900)),
          const SizedBox(height: 6),
          Row(
            children: [
              Expanded(
                child: Row(
                  children: [
                    Checkbox(
                      value: showExcludedTiers,
                      visualDensity: VisualDensity.compact,
                      onChanged: (v) => setState(() => showExcludedTiers = v ?? false),
                    ),
                    const Text('Show Excluded Tiers', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700)),
                  ],
                ),
              ),
              if (activeSavedObj == null && m.id != null)
                OutlinedButton.icon(
                  onPressed: () => widget.onRequestEditCup(m.id!),
                  icon: const Icon(Icons.visibility_off, size: 14),
                  label: const Text('Hide / Range', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
                ),
            ],
          ),
          const SizedBox(height: 6),
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Table(
              defaultColumnWidth: const IntrinsicColumnWidth(),
              border: TableBorder.all(color: AppColors.gridBorder, width: 1),
              children: [
                const TableRow(
                  decoration: BoxDecoration(color: AppColors.gridHeader),
                  children: [
                    Padding(padding: EdgeInsets.all(8), child: Text('Required Profit per Machine', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Selling Rate (₹)', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Net Profit Margin (%)', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Monthly Profit / Machine', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Action', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w900))),
                  ],
                ),
                ...visibleTiers.map((t) {
                  final isSel = (t.rate - m.sellingRate).abs() < 0.0005;
                  return TableRow(
                    decoration: BoxDecoration(color: t.isHidden ? const Color(0xFFF1F5F9) : (isSel ? const Color(0xFFDBEAFE) : Colors.white)),
                    children: [
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        child: Text(
                          '${t.paise}p - (₹${t.margin.toStringAsFixed(3)})',
                          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: t.isHidden ? Colors.grey : AppColors.navy),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        child: Text(
                          '₹${t.rate.toStringAsFixed(3)}',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w900,
                            decoration: t.isHidden ? TextDecoration.lineThrough : null,
                            color: t.isHidden ? Colors.grey : AppColors.primaryBlue,
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        child: Text(
                          '${t.profitPct.toStringAsFixed(2)}%',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 12, fontWeight: FontWeight.w900, color: t.isHidden ? Colors.grey : AppColors.indigo),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                        child: Text(
                          '₹${CostingEngine.formatIndianNumber(t.monthlyProfit)}',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 13, fontWeight: FontWeight.w900, color: t.isHidden ? Colors.grey : AppColors.emerald),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
                        child: t.isHidden
                            ? const Text('Locked', style: TextStyle(fontSize: 11, color: Colors.grey))
                            : InkWell(
                                onTap: () => _applySellingPrice(t.rate),
                                child: Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                  decoration: BoxDecoration(
                                    color: isSel ? AppColors.primaryBlue : const Color(0xFFE2E8F0),
                                    borderRadius: BorderRadius.circular(12),
                                  ),
                                  child: Text(
                                    isSel ? 'Active' : 'Apply',
                                    style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800, color: isSel ? Colors.white : AppColors.textDark),
                                  ),
                                ),
                              ),
                      ),
                    ],
                  );
                }),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _openSaveCostingDialog({required bool isUpdate}) async {
    final m = metrics;
    if (m == null) return;
    final rateCtrl = TextEditingController(text: m.sellingRate.toStringAsFixed(3));
    final dateCtrl = TextEditingController(
      text: isUpdate && activeSavedObj != null
          ? activeSavedObj!['saved_date'].toString()
          : DateFormat('dd-MMM-yyyy hh:mm a').format(DateTime.now()),
    );
    final notesCtrl = TextEditingController(text: isUpdate && activeSavedObj != null ? (activeSavedObj!['notes'] ?? '').toString() : '');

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
              Text(isUpdate ? 'Update Saved Costing' : 'Save Cup Costing', style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w900)),
              const SizedBox(height: 10),
              Text('Cup: ${m.name}  |  Base Cost: ₹${m.baseCost.toStringAsFixed(3)}', style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy)),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(child: TextField(controller: rateCtrl, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Selling Rate (₹)', border: OutlineInputBorder()))),
                  const SizedBox(width: 8),
                  Expanded(child: TextField(controller: dateCtrl, decoration: const InputDecoration(labelText: 'Saved Date', border: OutlineInputBorder()))),
                ],
              ),
              const SizedBox(height: 10),
              TextField(controller: notesCtrl, decoration: const InputDecoration(labelText: 'Notes / Client / Party Name', border: OutlineInputBorder())),
              const SizedBox(height: 14),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  style: ElevatedButton.styleFrom(backgroundColor: const Color(0xFF0D9488), foregroundColor: Colors.white, padding: const EdgeInsets.symmetric(vertical: 12)),
                  onPressed: () async {
                    final sr = double.tryParse(rateCtrl.text) ?? m.sellingRate;
                    final savedId = await DbHelper.instance.saveCostingSnapshot(
                      metrics: m,
                      sellingRate: sr,
                      savedDate: dateCtrl.text.trim(),
                      notes: notesCtrl.text.trim(),
                      editId: isUpdate && activeSavedObj != null ? activeSavedObj!['id'] as int? : null,
                    );
                    if (isUpdate) {
                      final rows = await DbHelper.instance.getSavedCostings();
                      final match = rows.where((r) => r['id'] == savedId);
                      if (match.isNotEmpty) activeSavedObj = match.first;
                    }
                    if (ctx.mounted) Navigator.pop(ctx);
                    widget.onDataChanged();
                    FirebaseSyncService.triggerBackgroundSync();
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Costing saved (#$savedId)!')));
                    }
                  },
                  child: Text(isUpdate ? 'Update Saved Costing' : 'Save Costing', style: const TextStyle(fontWeight: FontWeight.w800)),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
