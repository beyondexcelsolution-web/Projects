import 'package:flutter/material.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../theme/app_theme.dart';

/// Separate section panes for:
/// - Farmers (all farmers + their qty/amount/balance)
/// - Buyers / Parties
/// - Every Worker Role separately (multi-role workers appear in EVERY role section they performed!)
class SectionsScreen extends StatefulWidget {
  const SectionsScreen({super.key});

  @override
  State<SectionsScreen> createState() => SectionsScreenState();
}

class SectionsScreenState extends State<SectionsScreen> {
  SectionsData? _data;
  bool _loading = true;
  String _selectedPane = 'Farmers';

  @override
  void initState() {
    super.initState();
    reload();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final data = await DatabaseHelper.instance.getSectionsData();
    if (!mounted) return;
    final panes = _allPanesFor(data);
    if (!panes.contains(_selectedPane) && panes.isNotEmpty) {
      _selectedPane = panes.first;
    }
    setState(() {
      _data = data;
      _loading = false;
    });
  }

  List<String> _allPanesFor(SectionsData d) {
    return [
      'Farmers',
      'Buyers / Parties',
      ...d.roleSections.keys,
    ];
  }

  @override
  Widget build(BuildContext context) {
    if (_loading && _data == null) {
      return const Center(child: CircularProgressIndicator());
    }
    final data = _data!;
    final panes = _allPanesFor(data);

    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: reload,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 28),
        children: [
          // ===== HERO =====
          Container(
            padding: const EdgeInsets.all(15),
            decoration: BoxDecoration(
              gradient: const LinearGradient(colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700]),
              borderRadius: BorderRadius.circular(15),
            ),
            child: Row(
              children: [
                Container(
                  width: 42,
                  height: 42,
                  decoration: BoxDecoration(color: Colors.white.withOpacity(0.15), borderRadius: BorderRadius.circular(11)),
                  child: const Icon(Icons.view_carousel_rounded, color: AppColors.goldLight, size: 22),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Role & Party Sections', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                      Text(
                        '${data.farmers.length} Farmers • ${data.roleSections.length} Worker Role Sections',
                        style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),

          // ===== SEPARATE SECTION PANES =====
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(13), border: Border.all(color: AppColors.border)),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Section Chunein (Alag-Alag Pane):',
                  style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut),
                ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 7,
                  runSpacing: 7,
                  children: panes.map((pane) {
                    final active = _selectedPane == pane;
                    int count = 0;
                    if (pane == 'Farmers') {
                      count = data.farmers.length;
                    } else if (pane == 'Buyers / Parties') {
                      count = data.buyersAndParties.length;
                    } else {
                      count = data.roleSections[pane]?.length ?? 0;
                    }
                    return ChoiceChip(
                      label: Text('$pane ($count)'),
                      selected: active,
                      selectedColor: AppColors.navy800,
                      backgroundColor: AppColors.navy50,
                      labelStyle: TextStyle(
                        color: active ? Colors.white : AppColors.navy900,
                        fontWeight: FontWeight.w700,
                        fontSize: 12,
                      ),
                      onSelected: (_) => setState(() => _selectedPane = pane),
                    );
                  }).toList(),
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),

          if (_selectedPane == 'Farmers')
            _buildPartyPane('🧑‍🌾 Farmers Section', data.farmers, isBuyer: false)
          else if (_selectedPane == 'Buyers / Parties')
            _buildPartyPane('🚚 Buyers & Rent Parties Section', data.buyersAndParties, isBuyer: true)
          else
            _buildRolePane(_selectedPane, data.roleSections[_selectedPane] ?? const []),
        ],
      ),
    );
  }

  Widget _buildPartyPane(String title, List<PartySectionEntry> list, {required bool isBuyer}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: AppColors.navy900)),
        const SizedBox(height: 8),
        if (list.isEmpty)
          Container(
            padding: const EdgeInsets.all(26),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(13), border: Border.all(color: AppColors.border)),
            child: const Text('Is section mein abhi koi entry nahi hai.', textAlign: TextAlign.center, style: TextStyle(color: AppColors.mut)),
          )
        else
          ...list.map((p) => Container(
                margin: const EdgeInsets.only(bottom: 10),
                padding: const EdgeInsets.all(13),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(13),
                  border: Border.all(color: AppColors.border),
                  boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.06), blurRadius: 8, offset: const Offset(0, 2))],
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                          decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(7)),
                          child: Text(p.personId, style: const TextStyle(color: AppColors.goldLight, fontSize: 11, fontWeight: FontWeight.w800)),
                        ),
                        const SizedBox(width: 9),
                        Expanded(
                          child: Text(p.name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppColors.navy900)),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(color: AppColors.navy100, borderRadius: BorderRadius.circular(999)),
                          child: Text(p.personType, style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: AppColors.navy800)),
                        ),
                      ],
                    ),
                    if (p.village.isNotEmpty || p.phone.isNotEmpty) ...[
                      const SizedBox(height: 5),
                      Text('${p.village}${p.village.isNotEmpty && p.phone.isNotEmpty ? ' • ' : ''}${p.phone}', style: const TextStyle(fontSize: 12, color: AppColors.mut)),
                    ],
                    const Divider(height: 16),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        _kv('Works', '${p.workCount} (${fmtNum(p.totalQty)} Qty)'),
                        _kv('Total ₹', '₹${fmtNum(p.totalAmount)}'),
                        _kv(isBuyer ? 'Received' : 'Paid', '₹${fmtNum(p.paidOrReceived)}', color: AppColors.emerald),
                        _kv('Balance', '₹${fmtNum(p.balance)}', color: p.balance > 0 ? AppColors.rose : AppColors.navy900),
                      ],
                    ),
                    if (p.remarks.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text('Remark: ${p.remarks}', style: const TextStyle(fontSize: 11.5, color: AppColors.mut, fontStyle: FontStyle.italic)),
                    ],
                  ],
                ),
              )),
      ],
    );
  }

  Widget _buildRolePane(String roleName, List<RoleWorkerEntry> entries) {
    final totalRoleWage = entries.fold<double>(0, (s, e) => s + e.totalWages);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Expanded(
              child: Text('🏷️ $roleName Section', style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w800, color: AppColors.navy900)),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(999)),
              child: Text('Total: ₹${fmtNum(totalRoleWage)}', style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800, fontSize: 12)),
            ),
          ],
        ),
        const SizedBox(height: 8),
        if (entries.isEmpty)
          Container(
            padding: const EdgeInsets.all(26),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(13), border: Border.all(color: AppColors.border)),
            child: Text('"$roleName" role ke liye abhi koi worker entry nahi hai.', textAlign: TextAlign.center, style: const TextStyle(color: AppColors.mut)),
          )
        else
          ...entries.map((e) => Container(
                margin: const EdgeInsets.only(bottom: 10),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(13),
                  border: Border.all(color: AppColors.border),
                  boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.06), blurRadius: 8, offset: const Offset(0, 2))],
                ),
                child: ExpansionTile(
                  tilePadding: const EdgeInsets.symmetric(horizontal: 13, vertical: 4),
                  leading: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
                    decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(7)),
                    child: Text(
                      e.personId.isNotEmpty ? e.personId : 'WK',
                      style: const TextStyle(color: AppColors.goldLight, fontSize: 11, fontWeight: FontWeight.w800),
                    ),
                  ),
                  title: Text(e.workerName, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14.5, color: AppColors.navy900)),
                  subtitle: Text(
                    'Role: $roleName  •  ${e.taskCount} task${e.taskCount == 1 ? '' : 's'}  •  Wages: ₹${fmtNum(e.totalWages)}',
                    style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.emerald),
                  ),
                  children: e.tasks.isEmpty
                      ? [
                          const Padding(
                            padding: EdgeInsets.fromLTRB(14, 0, 14, 12),
                            child: Text('Default assigned role (abhi daily entry nahi hui).', style: TextStyle(fontSize: 12, color: AppColors.mut)),
                          )
                        ]
                      : e.tasks
                          .map((t) => Container(
                                width: double.infinity,
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                                decoration: const BoxDecoration(
                                  color: AppColors.navy50,
                                  border: Border(top: BorderSide(color: AppColors.borderSoft)),
                                ),
                                child: Row(
                                  children: [
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Text('${t.date} • ${t.team}', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 12.5, color: AppColors.navy900)),
                                          if (t.remarks.isNotEmpty)
                                            Text('Remark: ${t.remarks}', style: const TextStyle(fontSize: 11.5, color: AppColors.mut)),
                                        ],
                                      ),
                                    ),
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.end,
                                      children: [
                                        Text('₹${fmtNum(t.wage)}', style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 13, color: AppColors.emerald)),
                                        Text(t.status, style: const TextStyle(fontSize: 10.5, color: AppColors.mut)),
                                      ],
                                    ),
                                  ],
                                ),
                              ))
                          .toList(),
                ),
              )),
      ],
    );
  }

  Widget _kv(String k, String v, {Color color = AppColors.navy900}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(k, style: const TextStyle(fontSize: 10, color: AppColors.mut, fontWeight: FontWeight.w600)),
        Text(v, style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800, color: color)),
      ],
    );
  }
}
