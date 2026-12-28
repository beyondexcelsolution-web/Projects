import 'package:flutter/material.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/export_service.dart';
import '../theme/app_theme.dart';
import 'entity_form_screen.dart';

class EntityListScreen extends StatefulWidget {
  final String entityKey;
  final VoidCallback? onDataChanged;

  const EntityListScreen({
    super.key,
    required this.entityKey,
    this.onDataChanged,
  });

  @override
  State<EntityListScreen> createState() => _EntityListScreenState();
}

class _EntityListScreenState extends State<EntityListScreen> {
  final _searchCtrl = TextEditingController();
  List<Map<String, dynamic>> _rows = [];
  bool _loading = true;
  bool _tableMode = false;
  String _query = '';

  EntityDef get _ent => kMasters[widget.entityKey]!;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant EntityListScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.entityKey != widget.entityKey) {
      _searchCtrl.clear();
      _query = '';
      _load();
    }
  }

  @override
  void dispose() {
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final rows = await DatabaseHelper.instance.listMaster(widget.entityKey);
    if (!mounted) return;
    setState(() {
      _rows = rows;
      _loading = false;
    });
  }

  List<Map<String, dynamic>> get _filtered {
    if (_query.isEmpty) return _rows;
    final q = _query.toLowerCase();
    return _rows.where((r) {
      for (final c in _ent.allCols) {
        if ((r[c] ?? '').toString().toLowerCase().contains(q)) return true;
      }
      return false;
    }).toList();
  }

  Future<void> _openForm([int? id]) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => EntityFormScreen(entityKey: widget.entityKey, rowId: id),
      ),
    );
    if (changed == true) {
      await _load();
      widget.onDataChanged?.call();
    }
  }

  Future<void> _export(String fmt) async {
    try {
      final data = _filtered.map((r) => _ent.allCols.map((c) => r[c]).toList()).toList();
      if (fmt == 'xlsx') {
        await ExportService.exportExcel(title: _ent.title, headers: _ent.allHeaders, rows: data);
      } else {
        await ExportService.exportPdf(title: _ent.title, headers: _ent.allHeaders, rows: data);
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Export error: $e'), backgroundColor: AppColors.rose),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final list = _filtered;

    return Scaffold(
      backgroundColor: AppColors.bg,
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openForm(),
        icon: const Icon(Icons.add_rounded),
        label: const Text('Naya Add Karein', style: TextStyle(fontWeight: FontWeight.w700)),
      ),
      body: RefreshIndicator(
        color: AppColors.navy800,
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 90),
          children: [
            Container(
              padding: const EdgeInsets.all(15),
              decoration: BoxDecoration(
                gradient: const LinearGradient(
                  colors: [AppColors.navy950, AppColors.navy800, AppColors.navy700],
                ),
                borderRadius: BorderRadius.circular(15),
                boxShadow: [
                  BoxShadow(
                    color: AppColors.navy900.withOpacity(0.22),
                    blurRadius: 14,
                    offset: const Offset(0, 5),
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
                          color: Colors.white.withOpacity(0.15),
                          borderRadius: BorderRadius.circular(11),
                        ),
                        child: Icon(_ent.icon, color: AppColors.goldLight, size: 22),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              _ent.title,
                              style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800),
                            ),
                            Text(
                              '${_rows.length} Records • ${_ent.subtitle}',
                              style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5),
                            ),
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
                      _heroBtn(
                        _tableMode ? Icons.view_agenda_rounded : Icons.grid_on_rounded,
                        _tableMode ? 'Card View' : 'Table View',
                        () => setState(() => _tableMode = !_tableMode),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.border),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _searchCtrl,
                      onChanged: (v) => setState(() => _query = v.trim()),
                      decoration: InputDecoration(
                        hintText: 'Search in ${_ent.title}...',
                        prefixIcon: const Icon(Icons.search_rounded, color: AppColors.navy700),
                        suffixIcon: _query.isNotEmpty
                            ? IconButton(
                                icon: const Icon(Icons.clear_rounded, size: 18),
                                onPressed: () {
                                  _searchCtrl.clear();
                                  setState(() => _query = '');
                                },
                              )
                            : null,
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                    decoration: BoxDecoration(color: AppColors.navy100, borderRadius: BorderRadius.circular(999)),
                    child: Text(
                      '${list.length}/${_rows.length}',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: AppColors.navy800),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
            if (_loading)
              const Padding(padding: EdgeInsets.all(40), child: Center(child: CircularProgressIndicator()))
            else if (list.isEmpty)
              Container(
                padding: const EdgeInsets.symmetric(vertical: 40, horizontal: 20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: AppColors.border),
                ),
                child: Column(
                  children: [
                    Icon(_ent.icon, size: 42, color: AppColors.navy700.withOpacity(0.55)),
                    const SizedBox(height: 10),
                    const Text('Abhi koi entry nahi.', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: AppColors.navy900)),
                    const SizedBox(height: 12),
                    ElevatedButton.icon(
                      onPressed: () => _openForm(),
                      style: ElevatedButton.styleFrom(backgroundColor: AppColors.emerald),
                      icon: const Icon(Icons.add_rounded),
                      label: const Text('Pehli Entry Add Karein'),
                    ),
                  ],
                ),
              )
            else if (_tableMode)
              _buildTableView(list)
            else
              ...list.map(_buildCardItem),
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

  Widget _buildCardItem(Map<String, dynamic> r) {
    final cols = _ent.allCols;
    final titleCol = cols.contains('name') ? 'name' : cols.first;

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(13),
        border: Border.all(color: AppColors.border),
        boxShadow: [
          BoxShadow(color: AppColors.navy900.withOpacity(0.06), blurRadius: 8, offset: const Offset(0, 2)),
        ],
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(13),
        onTap: () => _openForm(r['id'] as int),
        child: Padding(
          padding: const EdgeInsets.all(13),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _disp(r[titleCol]),
                      style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15.5, color: AppColors.navy900),
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded, color: AppColors.mut),
                ],
              ),
              const Divider(height: 14),
              Wrap(
                spacing: 14,
                runSpacing: 7,
                children: cols
                    .where((c) => c != titleCol && _disp(r[c]).isNotEmpty)
                    .map((c) => SizedBox(
                          width: 145,
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(_ent.labelFor(c), style: const TextStyle(fontSize: 10.5, color: AppColors.mut, fontWeight: FontWeight.w600)),
                              Text(
                                _disp(r[c]),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: AppColors.tx),
                              ),
                            ],
                          ),
                        ))
                    .toList(),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildTableView(List<Map<String, dynamic>> list) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(13),
        border: Border.all(color: AppColors.border),
      ),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: DataTable(
            headingRowColor: WidgetStateProperty.all(AppColors.navy800),
            headingTextStyle: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12),
            columnSpacing: 18,
            columns: _ent.allHeaders.map((h) => DataColumn(label: Text(h))).toList(),
            rows: List.generate(list.length, (i) {
              final r = list[i];
              return DataRow(
                color: WidgetStateProperty.all(i.isOdd ? AppColors.navy50 : Colors.white),
                onSelectChanged: (_) => _openForm(r['id'] as int),
                cells: _ent.allCols.map((c) => DataCell(Text(_disp(r[c])))).toList(),
              );
            }),
          ),
        ),
      ),
    );
  }

  String _disp(dynamic v) {
    if (v == null) return '';
    if (v is num) return fmtNum(v);
    return v.toString();
  }
}
