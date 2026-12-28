import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/export_service.dart';
import '../theme/app_theme.dart';

class PrimaryListScreen extends StatefulWidget {
  final VoidCallback? onDataChanged;

  const PrimaryListScreen({super.key, this.onDataChanged});

  @override
  State<PrimaryListScreen> createState() => PrimaryListScreenState();
}

class PrimaryListScreenState extends State<PrimaryListScreen> {
  final _searchCtrl = TextEditingController();
  List<Map<String, dynamic>> _people = [];
  List<Map<String, dynamic>> _roles = [];
  bool _loading = true;
  String _query = '';
  String _typeFilter = 'All';

  static const _filters = ['All', 'Farmer', 'Worker', 'Farmer + Worker', 'Buyer / Plant', 'Rent Party'];

  @override
  void initState() {
    super.initState();
    reload();
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> reload() async {
    setState(() => _loading = true);
    final db = DatabaseHelper.instance;
    final list = await db.listPeople();
    final roles = await db.listMaster('roles');
    if (!mounted) return;
    setState(() {
      _people = list;
      _roles = roles;
      _loading = false;
    });
  }

  List<Map<String, dynamic>> get _filtered {
    return _people.where((p) {
      if (_typeFilter != 'All') {
        final pt = (p['person_type'] ?? '').toString();
        if (_typeFilter == 'Farmer') {
          if (pt != 'Farmer' && pt != 'Farmer + Worker') return false;
        } else if (_typeFilter == 'Worker') {
          if (pt != 'Worker' && pt != 'Farmer + Worker') return false;
        } else if (pt != _typeFilter) {
          return false;
        }
      }
      if (_query.isEmpty) return true;
      final q = _query.toLowerCase();
      return (p['name'] ?? '').toString().toLowerCase().contains(q) ||
          (p['person_id'] ?? '').toString().toLowerCase().contains(q) ||
          (p['phone'] ?? '').toString().toLowerCase().contains(q) ||
          (p['village'] ?? '').toString().toLowerCase().contains(q) ||
          (p['default_role'] ?? '').toString().toLowerCase().contains(q) ||
          (p['person_type'] ?? '').toString().toLowerCase().contains(q);
    }).toList();
  }

  bool get _hasExactMatch {
    if (_query.trim().isEmpty) return true;
    final q = _query.trim().toLowerCase();
    return _people.any(
      (p) =>
          (p['name'] ?? '').toString().trim().toLowerCase() == q ||
          (p['person_id'] ?? '').toString().trim().toLowerCase() == q,
    );
  }

  Future<void> openPersonModal({Map<String, dynamic>? existing, String? prefillName}) async {
    final isEdit = existing != null;
    String pType = (existing?['person_type'] ?? (_typeFilter != 'All' ? _typeFilter : 'Farmer')).toString();
    if (!kPersonTypes.contains(pType)) pType = 'Farmer';

    final defaultId = isEdit
        ? (existing['person_id'] ?? '').toString()
        : await DatabaseHelper.instance.nextPersonId(pType);

    final idCtrl = TextEditingController(text: defaultId);
    final nameCtrl = TextEditingController(text: existing != null ? (existing['name'] ?? '').toString() : (prefillName ?? ''));
    final roleCtrl = TextEditingController(text: (existing?['default_role'] ?? '').toString());
    final rateCtrl = TextEditingController(
      text: existing != null && toNum(existing['default_rate']) > 0 ? _cleanNum(existing['default_rate']) : '',
    );
    final villageCtrl = TextEditingController(text: (existing?['village'] ?? '').toString());
    final phoneCtrl = TextEditingController(text: (existing?['phone'] ?? '').toString());
    final remCtrl = TextEditingController(text: (existing?['remarks'] ?? '').toString());
    bool idTouched = isEdit;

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
                  isEdit ? '🪪 Edit Member (Primary List)' : '🪪 Add New Member (Primary List)',
                  style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.navy900),
                ),
                const Text(
                  'Custom ID set karein aur Category chunein',
                  style: TextStyle(fontSize: 12, color: AppColors.mut),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      flex: 2,
                      child: TextField(
                        controller: idCtrl,
                        onChanged: (_) => idTouched = true,
                        decoration: const InputDecoration(
                          labelText: 'Custom ID *',
                          hintText: 'P-001 / WK-01',
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      flex: 3,
                      child: DropdownButtonFormField<String>(
                        value: pType,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Category *'),
                        items: kPersonTypes.map((t) => DropdownMenuItem(value: t, child: Text(t))).toList(),
                        onChanged: (v) async {
                          if (v == null) return;
                          pType = v;
                          if (!idTouched && !isEdit) {
                            idCtrl.text = await DatabaseHelper.instance.nextPersonId(pType);
                          }
                          setModal(() {});
                        },
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: nameCtrl,
                  decoration: const InputDecoration(labelText: 'Full Name *'),
                ),
                if (pType.contains('Worker')) ...[
                  const SizedBox(height: 12),
                  if (_roles.isNotEmpty) ...[
                    const Text(
                      'Default Role / Tag:',
                      style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: AppColors.mut),
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: _roles.map((r) {
                        final rn = (r['name'] ?? '').toString();
                        final sel = roleCtrl.text == rn;
                        return ChoiceChip(
                          label: Text(rn),
                          selected: sel,
                          selectedColor: AppColors.navy800,
                          labelStyle: TextStyle(
                            color: sel ? Colors.white : AppColors.navy900,
                            fontSize: 11.5,
                            fontWeight: FontWeight.w700,
                          ),
                          onSelected: (_) => setModal(() {
                            roleCtrl.text = rn;
                            final dr = toNum(r['default_rate']);
                            if (dr > 0 && rateCtrl.text.isEmpty) rateCtrl.text = _cleanNum(dr);
                          }),
                        );
                      }).toList(),
                    ),
                    const SizedBox(height: 8),
                  ],
                  Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: TextField(
                          controller: roleCtrl,
                          decoration: const InputDecoration(labelText: 'Default Role / Tag'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      Expanded(
                        flex: 2,
                        child: TextField(
                          controller: rateCtrl,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(labelText: 'Default Wage ₹'),
                        ),
                      ),
                    ],
                  ),
                ],
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: villageCtrl,
                        decoration: const InputDecoration(labelText: 'Gaon / Address'),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        controller: phoneCtrl,
                        keyboardType: TextInputType.phone,
                        decoration: const InputDecoration(labelText: 'Phone'),
                      ),
                    ),
                  ],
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
                          if (nameCtrl.text.trim().isEmpty || idCtrl.text.trim().isEmpty) {
                            ScaffoldMessenger.of(ctx).showSnackBar(
                              const SnackBar(content: Text('ID aur Naam dono zaroori hain.')),
                            );
                            return;
                          }
                          try {
                            await DatabaseHelper.instance.savePerson({
                              'person_id': idCtrl.text.trim(),
                              'name': nameCtrl.text.trim(),
                              'person_type': pType,
                              'default_role': roleCtrl.text.trim(),
                              'default_rate': toNum(rateCtrl.text),
                              'village': villageCtrl.text.trim(),
                              'phone': phoneCtrl.text.trim(),
                              'remarks': remCtrl.text.trim(),
                            }, id: existing?['id'] as int?);
                            if (ctx.mounted) Navigator.pop(ctx, true);
                          } on DatabaseException catch (e) {
                            final msg = e.isUniqueConstraintError()
                                ? 'Yeh ID "${idCtrl.text.trim()}" pehle se kisi aur ki hai.'
                                : 'Error: $e';
                            if (ctx.mounted) {
                              ScaffoldMessenger.of(ctx).showSnackBar(
                                SnackBar(content: Text(msg), backgroundColor: AppColors.rose),
                              );
                            }
                          }
                        },
                        icon: const Icon(Icons.save_rounded, size: 18),
                        label: const Text('Save'),
                      ),
                    ),
                    if (isEdit) ...[
                      const SizedBox(width: 8),
                      IconButton(
                        style: IconButton.styleFrom(backgroundColor: AppColors.roseSoft),
                        icon: const Icon(Icons.delete_rounded, color: AppColors.rose),
                        onPressed: () async {
                          await DatabaseHelper.instance.deleteMaster('people', existing['id'] as int);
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
    final headers = ['ID', 'Name', 'Category', 'Default Role', 'Default Rate', 'Gaon', 'Phone', 'Remarks'];
    final rows = _filtered
        .map((p) => [
              p['person_id'],
              p['name'],
              p['person_type'],
              p['default_role'],
              toNum(p['default_rate']),
              p['village'],
              p['phone'],
              p['remarks'],
            ])
        .toList();
    if (fmt == 'xlsx') {
      await ExportService.exportExcel(title: 'Primary List', headers: headers, rows: rows);
    } else {
      await ExportService.exportPdf(title: 'Primary List', headers: headers, rows: rows);
    }
  }

  String _cleanNum(dynamic v) {
    final n = toNum(v);
    if (n == 0) return '';
    return n == n.roundToDouble() ? n.toInt().toString() : n.toString();
  }

  @override
  Widget build(BuildContext context) {
    final list = _filtered;
    final showQuickAdd = _query.trim().isNotEmpty && !_hasExactMatch;

    return Scaffold(
      backgroundColor: AppColors.bg,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => openPersonModal(),
        icon: const Icon(Icons.person_add_alt_1_rounded),
        label: const Text('+ Add New', style: TextStyle(fontWeight: FontWeight.w700)),
      ),
      body: RefreshIndicator(
        color: AppColors.navy800,
        onRefresh: reload,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 92),
          children: [
            // ===== HERO =====
            Container(
              padding: const EdgeInsets.all(15),
              decoration: BoxDecoration(
                gradient: const LinearGradient(colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700]),
                borderRadius: BorderRadius.circular(15),
                boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.22), blurRadius: 14, offset: const Offset(0, 5))],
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
                        child: const Icon(Icons.badge_rounded, color: AppColors.goldLight, size: 22),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('Primary List (Directory)', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                            Text('${_people.length} Total Records • Search by Name or Custom ID', style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5)),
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
                      _heroBtn(Icons.table_chart_rounded, 'Excel', () => _export('xlsx')),
                      _heroBtn(Icons.picture_as_pdf_rounded, 'PDF', () => _export('pdf')),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),

            // ===== SEARCH + STATUS =====
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(13), border: Border.all(color: AppColors.border)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TextField(
                    controller: _searchCtrl,
                    onChanged: (v) => setState(() => _query = v),
                    decoration: InputDecoration(
                      hintText: 'Naam ya ID search karein (e.g. Ramesh ya WK-01)...',
                      prefixIcon: const Icon(Icons.search_rounded, color: AppColors.navy700),
                      suffixIcon: _query.isNotEmpty
                          ? IconButton(
                              icon: const Icon(Icons.clear_rounded),
                              onPressed: () {
                                _searchCtrl.clear();
                                setState(() => _query = '');
                              },
                            )
                          : null,
                      isDense: true,
                    ),
                  ),
                  const SizedBox(height: 10),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _filters.map((f) {
                        final sel = _typeFilter == f;
                        return Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text(f),
                            selected: sel,
                            selectedColor: AppColors.navy800,
                            labelStyle: TextStyle(
                              color: sel ? Colors.white : AppColors.navy900,
                              fontWeight: FontWeight.w700,
                              fontSize: 12,
                            ),
                            onSelected: (_) => setState(() => _typeFilter = f),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  if (_query.trim().isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                      decoration: BoxDecoration(
                        color: list.isNotEmpty ? AppColors.emeraldSoft : AppColors.amberSoft,
                        borderRadius: BorderRadius.circular(9),
                      ),
                      child: Row(
                        children: [
                          Icon(
                            list.isNotEmpty ? Icons.check_circle_rounded : Icons.info_outline_rounded,
                            size: 16,
                            color: list.isNotEmpty ? AppColors.emeraldDark : AppColors.amberDark,
                          ),
                          const SizedBox(width: 7),
                          Expanded(
                            child: Text(
                              list.isNotEmpty
                                  ? '"${_query.trim()}" ke liye ${list.length} match list mein mile.'
                                  : '"${_query.trim()}" aapki Primary List mein nahi hai.',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: list.isNotEmpty ? AppColors.emeraldDark : AppColors.amberDark,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ],
              ),
            ),

            // ===== INSTANT QUICK-ADD WHEN SEARCHED NAME IS NOT IN LIST =====
            if (showQuickAdd) ...[
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(13),
                decoration: BoxDecoration(
                  color: AppColors.navy50,
                  borderRadius: BorderRadius.circular(13),
                  border: Border.all(color: AppColors.navy600, width: 1.4),
                ),
                child: Row(
                  children: [
                    const Icon(Icons.person_add_rounded, color: AppColors.navy800, size: 24),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '"${_query.trim()}" list mein add karein?',
                            style: const TextStyle(fontWeight: FontWeight.w800, color: AppColors.navy900, fontSize: 13.5),
                          ),
                          const Text(
                            'ID set karke Farmer, Worker ya Party turant save karein',
                            style: TextStyle(fontSize: 11.5, color: AppColors.mut),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    ElevatedButton(
                      onPressed: () => openPersonModal(prefillName: _query.trim()),
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                      child: const Text('+ Add'),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 12),

            if (_loading)
              const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
            else if (list.isEmpty)
              Container(
                padding: const EdgeInsets.symmetric(vertical: 38, horizontal: 20),
                decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
                child: Column(
                  children: [
                    const Icon(Icons.people_outline_rounded, size: 46, color: AppColors.navy700),
                    const SizedBox(height: 8),
                    Text(
                      _query.trim().isNotEmpty
                          ? '"${_query.trim()}" list mein nahi hai.'
                          : 'Primary List abhi khali hai.',
                      style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppColors.navy900),
                    ),
                    const SizedBox(height: 12),
                    ElevatedButton.icon(
                      onPressed: () => openPersonModal(prefillName: _query.trim().isNotEmpty ? _query.trim() : null),
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                      icon: const Icon(Icons.add_rounded),
                      label: Text(_query.trim().isNotEmpty ? '+ Add "${_query.trim()}"' : '+ Pehla Record Add Karein'),
                    ),
                  ],
                ),
              )
            else
              ...list.map(_personCard),
          ],
        ),
      ),
    );
  }

  Widget _personCard(Map<String, dynamic> p) {
    final pid = (p['person_id'] ?? '').toString();
    final name = (p['name'] ?? '').toString();
    final pt = (p['person_type'] ?? 'Farmer').toString();
    final role = (p['default_role'] ?? '').toString();
    final rate = toNum(p['default_rate']);
    final village = (p['village'] ?? '').toString();
    final phone = (p['phone'] ?? '').toString();
    final rem = (p['remarks'] ?? '').toString();

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(13),
        border: Border.all(color: AppColors.border),
        boxShadow: [BoxShadow(color: AppColors.navy900.withOpacity(0.06), blurRadius: 8, offset: const Offset(0, 2))],
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(13),
        onTap: () => openPersonModal(existing: p),
        child: Padding(
          padding: const EdgeInsets.all(13),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
                decoration: BoxDecoration(color: AppColors.navy800, borderRadius: BorderRadius.circular(8)),
                child: Text(pid, style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800, fontSize: 11.5)),
              ),
              const SizedBox(width: 11),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(name, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: AppColors.navy900)),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: pt.contains('Worker') ? AppColors.navy100 : AppColors.emeraldSoft,
                            borderRadius: BorderRadius.circular(999),
                          ),
                          child: Text(
                            pt,
                            style: TextStyle(
                              fontSize: 10.5,
                              fontWeight: FontWeight.w800,
                              color: pt.contains('Worker') ? AppColors.navy800 : AppColors.emeraldDark,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    if (role.isNotEmpty || rate > 0)
                      Text(
                        '${role.isNotEmpty ? role : 'Default'}${rate > 0 ? ' • ₹${fmtNum(rate)}/tag' : ''}',
                        style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: AppColors.navy700),
                      ),
                    if (village.isNotEmpty || phone.isNotEmpty)
                      Text(
                        '${village.isNotEmpty ? village : ''}${village.isNotEmpty && phone.isNotEmpty ? ' • ' : ''}$phone',
                        style: const TextStyle(fontSize: 12, color: AppColors.mut),
                      ),
                    if (rem.isNotEmpty)
                      Text('Remark: $rem', style: const TextStyle(fontSize: 11.5, color: AppColors.mut, fontStyle: FontStyle.italic)),
                  ],
                ),
              ),
              const Icon(Icons.edit_rounded, size: 18, color: AppColors.mut),
            ],
          ),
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
