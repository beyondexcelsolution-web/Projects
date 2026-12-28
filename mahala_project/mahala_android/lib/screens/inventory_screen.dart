import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/export_service.dart';
import '../theme/app_theme.dart';

class InventoryScreen extends StatefulWidget {
  final VoidCallback? onDataChanged;

  const InventoryScreen({super.key, this.onDataChanged});

  @override
  State<InventoryScreen> createState() => InventoryScreenState();
}

class InventoryScreenState extends State<InventoryScreen> {
  List<ItemStockStat> _inventory = [];
  List<Map<String, dynamic>> _movements = [];
  List<Map<String, dynamic>> _itemsMaster = [];
  String? _itemFilter;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final db = DatabaseHelper.instance;
    final inv = await db.getItemInventory();
    final mvs = await db.listStockMovements(itemFilter: _itemFilter);
    final mst = await db.listMaster('items');
    if (!mounted) return;
    setState(() {
      _inventory = inv;
      _movements = mvs;
      _itemsMaster = mst;
      _loading = false;
    });
  }

  Future<void> _openMoveModal({String initialType = 'Stock In', Map<String, dynamic>? existing, String? prefillItem}) async {
    final isEdit = existing != null;
    final dateCtrl = TextEditingController(text: existing != null ? (existing['mdate'] ?? todayIso()).toString() : todayIso());
    final itemCtrl = TextEditingController(text: existing != null ? (existing['item_name'] ?? '').toString() : (prefillItem ?? ''));
    String unit = (existing?['unit'] ?? 'Qtl').toString();
    if (!kItemUnits.contains(unit)) unit = 'Qtl';
    String moveType = (existing?['move_type'] ?? initialType).toString();
    if (!kStockMoveTypes.contains(moveType)) moveType = 'Stock In';
    final qtyCtrl = TextEditingController(text: existing != null && toNum(existing['qty']) > 0 ? _cleanNum(existing['qty']) : '');
    final rateCtrl = TextEditingController(text: existing != null && toNum(existing['rate']) > 0 ? _cleanNum(existing['rate']) : '');
    final partyCtrl = TextEditingController(text: (existing?['party_or_source'] ?? '').toString());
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
                  isEdit ? '📦 Edit Stock Movement' : '📦 Owner Inventory — $moveType',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.navy900),
                ),
                const Text(
                  'Maal Stock In, Stock Out ya Drying Loss (Nami) record karein',
                  style: TextStyle(fontSize: 12, color: AppColors.mut),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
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
                          suffixIcon: Icon(Icons.calendar_today_rounded, size: 17, color: AppColors.navy700),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: DropdownButtonFormField<String>(
                        value: moveType,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Movement Type'),
                        items: kStockMoveTypes.map((t) => DropdownMenuItem(value: t, child: Text(t))).toList(),
                        onChanged: (v) => setModal(() => moveType = v ?? 'Stock In'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                if (_itemsMaster.isNotEmpty) ...[
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _itemsMaster.map((it) {
                        final iname = (it['name'] ?? '').toString();
                        final sel = itemCtrl.text.toLowerCase() == iname.toLowerCase();
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text('$iname (${it['unit'] ?? 'Qtl'})'),
                            selected: sel,
                            selectedColor: AppColors.navy800,
                            labelStyle: TextStyle(color: sel ? Colors.white : AppColors.navy900, fontWeight: FontWeight.w700, fontSize: 11.5),
                            onSelected: (_) => setModal(() {
                              itemCtrl.text = iname;
                              final u = (it['unit'] ?? 'Qtl').toString();
                              if (kItemUnits.contains(u)) unit = u;
                              final dr = toNum(it['default_rate']);
                              if (dr > 0 && rateCtrl.text.isEmpty) rateCtrl.text = _cleanNum(dr);
                            }),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 8),
                ],
                Row(
                  children: [
                    Expanded(
                      flex: 3,
                      child: TextField(
                        controller: itemCtrl,
                        decoration: const InputDecoration(labelText: 'Product / Item Name *', hintText: 'e.g. Kuti, Moti'),
                      ),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      flex: 2,
                      child: DropdownButtonFormField<String>(
                        value: unit,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Unit'),
                        items: kItemUnits.map((u) => DropdownMenuItem(value: u, child: Text(u))).toList(),
                        onChanged: (v) => setModal(() => unit = v ?? 'Qtl'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: qtyCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: InputDecoration(labelText: 'Qty ($unit) *'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: rateCtrl,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        decoration: const InputDecoration(labelText: 'Rate ₹ (Optional)'),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: partyCtrl,
                  decoration: InputDecoration(
                    labelText: moveType == 'Stock In' ? 'Kahan se aaya (Source / Yard)' : 'Kisko gaya / Purpose',
                  ),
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
                          if (itemCtrl.text.trim().isEmpty || toNum(qtyCtrl.text) <= 0) {
                            ScaffoldMessenger.of(ctx).showSnackBar(
                              const SnackBar(content: Text('Item Name aur Qty zaroori hai.')),
                            );
                            return;
                          }
                          await DatabaseHelper.instance.saveStockMovement({
                            'mdate': dateCtrl.text.trim(),
                            'item_name': itemCtrl.text.trim(),
                            'unit': unit,
                            'move_type': moveType,
                            'qty': toNum(qtyCtrl.text),
                            'rate': toNum(rateCtrl.text),
                            'party_or_source': partyCtrl.text.trim(),
                            'remarks': remCtrl.text.trim(),
                          }, id: existing?['id'] as int?);
                          if (ctx.mounted) Navigator.pop(ctx, true);
                        },
                        icon: const Icon(Icons.save_rounded, size: 18),
                        label: const Text('Save Stock Entry'),
                      ),
                    ),
                    if (isEdit) ...[
                      const SizedBox(width: 8),
                      IconButton(
                        style: IconButton.styleFrom(backgroundColor: AppColors.roseSoft),
                        icon: const Icon(Icons.delete_rounded, color: AppColors.rose),
                        onPressed: () async {
                          await DatabaseHelper.instance.deleteStockMovement(existing['id'] as int);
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
    final headers = ['Product', 'Unit', 'Opening', 'Stock In', 'Stock Out', 'Drying Loss', 'Product Subtotal'];
    final rows = _inventory
        .map((it) => [
              it.name,
              it.unit,
              it.opening,
              it.purchasedQty,
              it.soldQty,
              it.dryingLoss,
              it.closing,
            ])
        .toList();
    if (fmt == 'xlsx') {
      await ExportService.exportExcel(title: 'Inventory Product Subtotals', headers: headers, rows: rows);
    } else {
      await ExportService.exportPdf(title: 'Inventory Product Subtotals', headers: headers, rows: rows);
    }
  }

  String _cleanNum(dynamic v) {
    final n = toNum(v);
    if (n == 0) return '';
    return n == n.roundToDouble() ? n.toInt().toString() : n.toString();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bg,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openMoveModal(initialType: 'Stock In', prefillItem: _itemFilter),
        icon: const Icon(Icons.add_rounded),
        label: const Text('+ Stock In / Out', style: TextStyle(fontWeight: FontWeight.w700)),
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
                        child: const Icon(Icons.warehouse_rounded, color: AppColors.goldLight, size: 22),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Owner Inventory (Stock)', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                            Text('${_inventory.length} Products • Product-Wise Subtotals & In/Out', style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5)),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      _heroBtn(Icons.arrow_downward_rounded, '+ Stock In', () => _openMoveModal(initialType: 'Stock In'), bg: AppColors.emerald),
                      _heroBtn(Icons.arrow_upward_rounded, '− Stock Out', () => _openMoveModal(initialType: 'Stock Out')),
                      _heroBtn(Icons.water_drop_outlined, 'Nami / Loss', () => _openMoveModal(initialType: 'Drying Loss')),
                      _heroBtn(Icons.table_chart_rounded, 'Excel', () => _export('xlsx')),
                      _heroBtn(Icons.picture_as_pdf_rounded, 'PDF', () => _export('pdf')),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),

            // ===== PRODUCT-WISE SUBTOTALS =====
            const Text(
              '📦 Product-Wise Stock Subtotals (Alag-Alag Product Hisab)',
              style: TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14),
            ),
            const SizedBox(height: 4),
            const Text(
              'Har item (jaise Kuti, Moti) ka apna Stock In, Stock Out aur Subtotal alag dikhta hai.',
              style: TextStyle(fontSize: 11.5, color: AppColors.mut),
            ),
            const SizedBox(height: 10),
            if (_loading)
              const Padding(padding: EdgeInsets.all(36), child: Center(child: CircularProgressIndicator()))
            else ...[
              if (_inventory.isEmpty)
                Container(
                  padding: const EdgeInsets.all(24),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(13), border: Border.all(color: AppColors.border)),
                  child: const Text('Abhi koi inventory item nahi hai. "+ Stock In" dabakar pehla item add karein.', textAlign: TextAlign.center, style: TextStyle(color: AppColors.mut)),
                )
              else
                ..._inventory.map((it) {
                  final selected = _itemFilter == it.name;
                  final neg = it.closing < 0;
                  return Container(
                    margin: const EdgeInsets.only(bottom: 10),
                    decoration: BoxDecoration(
                      color: selected ? AppColors.navy50 : Colors.white,
                      borderRadius: BorderRadius.circular(13),
                      border: Border.all(color: selected ? AppColors.navy700 : AppColors.border, width: selected ? 1.6 : 1),
                      boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.06), blurRadius: 8, offset: const Offset(0, 2))],
                    ),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(13),
                      onTap: () {
                        setState(() => _itemFilter = selected ? null : it.name);
                        reload();
                      },
                      child: Padding(
                        padding: const EdgeInsets.all(13),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Expanded(
                                  child: Text(
                                    '${it.name} (${it.unit})',
                                    style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5, color: AppColors.navy900),
                                  ),
                                ),
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 4.5),
                                  decoration: BoxDecoration(
                                    color: neg ? AppColors.roseSoft : AppColors.emeraldSoft,
                                    borderRadius: BorderRadius.circular(999),
                                  ),
                                  child: Text(
                                    'Subtotal: ${fmtNum(it.closing)} ${it.unit}',
                                    style: TextStyle(
                                      fontWeight: FontWeight.w800,
                                      fontSize: 12.5,
                                      color: neg ? AppColors.roseDark : AppColors.emeraldDark,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            Row(
                              children: [
                                _statPill('Opening', '${fmtNum(it.opening)} ${it.unit}'),
                                const SizedBox(width: 6),
                                _statPill('Stock In (+)', '${fmtNum(it.purchasedQty)} ${it.unit}', color: AppColors.emerald),
                                const SizedBox(width: 6),
                                _statPill('Stock Out (−)', '${fmtNum(it.soldQty)} ${it.unit}', color: AppColors.navy700),
                                if (it.dryingLoss > 0) ...[
                                  const SizedBox(width: 6),
                                  _statPill('Loss', '${fmtNum(it.dryingLoss)} ${it.unit}', color: AppColors.rose),
                                ],
                              ],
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
                    _itemFilter != null ? '📜 Stock In/Out Log ($_itemFilter)' : '📜 Manual Stock In / Out Log (${_movements.length})',
                    style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 14),
                  ),
                  if (_itemFilter != null)
                    TextButton(
                      onPressed: () {
                        setState(() => _itemFilter = null);
                        reload();
                      },
                      child: const Text('Show All'),
                    ),
                ],
              ),
              if (_movements.isEmpty)
                Container(
                  padding: const EdgeInsets.all(22),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
                  child: const Text(
                    'Manual Stock In / Out entries yahan dikhengi (Daily Agri Waste / Sale entries automatically upar subtotal mein judti hain).',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 12.5, color: AppColors.mut),
                  ),
                )
              else
                ..._movements.map((mv) {
                  final mt = (mv['move_type'] ?? 'Stock In').toString();
                  final isIn = mt == 'Stock In';
                  return Container(
                    margin: const EdgeInsets.only(bottom: 8),
                    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12), border: Border.all(color: AppColors.border)),
                    child: ListTile(
                      onTap: () => _openMoveModal(existing: mv),
                      leading: Container(
                        width: 38,
                        height: 38,
                        decoration: BoxDecoration(
                          color: isIn ? AppColors.emeraldSoft : AppColors.amberSoft,
                          borderRadius: BorderRadius.circular(9),
                        ),
                        child: Icon(
                          isIn ? Icons.arrow_downward_rounded : Icons.arrow_upward_rounded,
                          color: isIn ? AppColors.emeraldDark : AppColors.amberDark,
                          size: 20,
                        ),
                      ),
                      title: Text(
                        '${mv['item_name']} • ${isIn ? '+' : '−'}${fmtNum(toNum(mv['qty']))} ${mv['unit']} ($mt)',
                        style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13.5, color: AppColors.navy900),
                      ),
                      subtitle: Text(
                        '${mv['mdate']}${(mv['party_or_source'] ?? '').toString().isNotEmpty ? ' • ${mv['party_or_source']}' : ''}'
                        '${(mv['remarks'] ?? '').toString().isNotEmpty ? '\nRemark: ${mv['remarks']}' : ''}',
                        style: const TextStyle(fontSize: 12, color: AppColors.mut),
                      ),
                      trailing: const Icon(Icons.edit_rounded, size: 18, color: AppColors.navy700),
                    ),
                  );
                }),
            ],
          ],
        ),
      ),
    );
  }

  Widget _statPill(String lbl, String val, {Color color = AppColors.navy900}) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 6),
        decoration: BoxDecoration(color: AppColors.navy50, borderRadius: BorderRadius.circular(8), border: Border.all(color: AppColors.borderSoft)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(lbl, style: const TextStyle(fontSize: 9.5, fontWeight: FontWeight.w700, color: AppColors.mut)),
            FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(val, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: color)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _heroBtn(IconData icon, String label, VoidCallback onTap, {Color? bg}) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 7),
        decoration: BoxDecoration(
          color: bg ?? Colors.white.withOpacity(0.15),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: Colors.white.withOpacity(0.28)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 15, color: Colors.white),
            const SizedBox(width: 5),
            Text(label, style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700)),
          ],
        ),
      ),
    );
  }
}
