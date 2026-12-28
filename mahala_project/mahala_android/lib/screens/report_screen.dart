import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../db/database_helper.dart';
import '../models/entities.dart';
import '../services/export_service.dart';
import '../theme/app_theme.dart';

/// Pure helper so selected column indices cleanly slice headers, rows, and totals.
({List<String> heads, List<List<dynamic>> rows, List<dynamic> sums}) filterReportByColumns(
  ReportResult rep,
  List<int> selectedIndices,
) {
  final valid = selectedIndices.where((i) => i >= 0 && i < rep.heads.length).toList()..sort();
  final indices = valid.isNotEmpty ? valid : List<int>.generate(rep.heads.length, (i) => i);

  final heads = [for (final i in indices) rep.heads[i]];
  final rows = [
    for (final r in rep.rows) [for (final i in indices) (i < r.length ? r[i] : '')],
  ];
  final sums = [
    for (final i in indices) (i < rep.sums.length ? rep.sums[i] : ''),
  ];
  if (sums.isNotEmpty && (sums.first == null || sums.first.toString().isEmpty)) {
    sums[0] = 'Total';
  }
  return (heads: heads, rows: rows, sums: sums);
}

class ReportScreen extends StatefulWidget {
  final String? initialCat;
  final String? initialFilter;
  final String? initialStart;
  final String? initialEnd;

  const ReportScreen({
    super.key,
    this.initialCat,
    this.initialFilter,
    this.initialStart,
    this.initialEnd,
  });

  @override
  State<ReportScreen> createState() => ReportScreenState();
}

class ReportScreenState extends State<ReportScreen> {
  static const _cats = [
    'Work Type',
    'Worker (All Labels)',
    'Worker Advances',
    'Team',
    'Farmer / Party',
    'Equipment',
  ];

  String _cat = 'Work Type';
  String _selectedVal = 'All Work Types';
  late String _start;
  late String _end;

  Map<String, List<String>> _optsMap = {};
  ReportResult? _report;
  Set<int> _selectedCols = {};
  bool _loading = true;
  bool _hasRun = false;

  @override
  void initState() {
    super.initState();
    final now = DateTime.now();
    _start = widget.initialStart ?? DateFormat('yyyy-MM-01').format(now);
    _end = widget.initialEnd ?? DateFormat('yyyy-MM-dd').format(now);
    if (widget.initialCat != null && _cats.contains(widget.initialCat)) _cat = widget.initialCat!;
    if (widget.initialFilter != null) _selectedVal = widget.initialFilter!;
    _loadFilters(autoRun: widget.initialFilter != null);
  }

  Future<void> applyFilter({String? cat, String? filterVal, String? start, String? end}) async {
    if (cat != null && _cats.contains(cat)) _cat = cat;
    if (filterVal != null) _selectedVal = filterVal;
    if (start != null) _start = start;
    if (end != null) _end = end;
    await _loadFilters(autoRun: true);
  }

  void _resetColsFor(ReportResult? rep) {
    if (rep == null) {
      _selectedCols = {};
    } else {
      _selectedCols = Set<int>.from(List<int>.generate(rep.heads.length, (i) => i));
    }
  }

  Future<void> _loadFilters({bool autoRun = false}) async {
    setState(() => _loading = true);
    final map = await DatabaseHelper.instance.getReportOptions();
    final opts = map[_cat] ?? const <String>[];
    if (!opts.contains(_selectedVal)) {
      _selectedVal = opts.isNotEmpty ? opts.first : '';
    }
    ReportResult? rep;
    bool ran = _hasRun;
    if (autoRun) {
      rep = await DatabaseHelper.instance.getReport(
        category: _cat,
        filterVal: _selectedVal,
        start: _start,
        end: _end,
      );
      ran = true;
    }
    if (!mounted) return;
    setState(() {
      _optsMap = map;
      _report = rep;
      if (rep != null) _resetColsFor(rep);
      _hasRun = ran;
      _loading = false;
    });
  }

  Future<void> _runReport() async {
    setState(() => _loading = true);
    final rep = await DatabaseHelper.instance.getReport(
      category: _cat,
      filterVal: _selectedVal,
      start: _start,
      end: _end,
    );
    if (!mounted) return;
    setState(() {
      _report = rep;
      _resetColsFor(rep);
      _hasRun = true;
      _loading = false;
    });
  }

  Future<void> _pickDate(bool isStart) async {
    DateTime init = DateTime.now();
    try {
      init = DateFormat('yyyy-MM-dd').parse(isStart ? _start : _end);
    } catch (_) {}
    final picked = await showDatePicker(
      context: context,
      initialDate: init,
      firstDate: DateTime(2020),
      lastDate: DateTime(2035),
      builder: (ctx, child) => Theme(data: AppTheme.light, child: child!),
    );
    if (picked != null) {
      final s = DateFormat('yyyy-MM-dd').format(picked);
      setState(() {
        if (isStart) {
          _start = s;
        } else {
          _end = s;
        }
      });
    }
  }

  /// Opens the interactive Column Checklist modal.
  /// If [actionLabel] is provided (e.g. "Export PDF"), confirming runs export immediately.
  Future<bool> _openColumnChecklist({String? actionLabel}) async {
    final rep = _report;
    if (rep == null) return false;

    final temp = Set<int>.from(_selectedCols.isEmpty ? List.generate(rep.heads.length, (i) => i) : _selectedCols);

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDlg) => AlertDialog(
          title: const Text(
            'Select Columns for Report / PDF',
            style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16.5, color: AppColors.navy900),
          ),
          contentPadding: const EdgeInsets.fromLTRB(16, 10, 16, 8),
          content: SizedBox(
            width: 340,
            height: 390,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      '${temp.length} / ${rep.heads.length} selected',
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.navy700),
                    ),
                    Row(
                      children: [
                        TextButton(
                          onPressed: () => setDlg(() => temp.addAll(List.generate(rep.heads.length, (i) => i))),
                          child: const Text('Select All', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                        ),
                        TextButton(
                          onPressed: () => setDlg(() {
                            temp
                              ..clear()
                              ..add(0);
                          }),
                          child: const Text('Minimal', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                        ),
                      ],
                    ),
                  ],
                ),
                const Divider(height: 1),
                Expanded(
                  child: ListView.builder(
                    itemCount: rep.heads.length,
                    itemBuilder: (_, idx) {
                      final checked = temp.contains(idx);
                      return CheckboxListTile(
                        dense: true,
                        contentPadding: EdgeInsets.zero,
                        controlAffinity: ListTileControlAffinity.leading,
                        activeColor: AppColors.navy800,
                        value: checked,
                        title: Text(
                          rep.heads[idx],
                          style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: checked ? FontWeight.w700 : FontWeight.w500,
                            color: AppColors.navy900,
                          ),
                        ),
                        onChanged: (v) {
                          setDlg(() {
                            if (v == true) {
                              temp.add(idx);
                            } else if (temp.length > 1) {
                              temp.remove(idx);
                            } else {
                              ScaffoldMessenger.of(ctx).showSnackBar(
                                const SnackBar(content: Text('Kam se kam 1 column select hona zaroori hai.')),
                              );
                            }
                          });
                        },
                      );
                    },
                  ),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: actionLabel != null ? AppColors.emerald : AppColors.navy800,
              ),
              onPressed: () => Navigator.pop(ctx, true),
              icon: Icon(actionLabel != null ? Icons.picture_as_pdf_rounded : Icons.check_rounded, size: 17),
              label: Text(actionLabel ?? 'Apply Columns'),
            ),
          ],
        ),
      ),
    );

    if (confirmed == true && temp.isNotEmpty) {
      setState(() => _selectedCols = temp);
      return true;
    }
    return false;
  }

  Future<void> _export(String mode) async {
    final rep = _report;
    if (rep == null || rep.rows.isEmpty) return;

    // Ask/confirm checked columns right before PDF / Print (and allow Excel too if user wants)
    if (mode == 'pdf' || mode == 'print') {
      final ok = await _openColumnChecklist(
        actionLabel: mode == 'print' ? 'Print A4 (${_selectedCols.length} Cols)' : 'Generate PDF',
      );
      if (!ok) return;
    }

    final filtered = filterReportByColumns(rep, _selectedCols.toList());
    try {
      if (mode == 'xlsx') {
        await ExportService.exportExcel(
          title: rep.title,
          headers: filtered.heads,
          rows: [...filtered.rows, filtered.sums],
        );
      } else {
        await ExportService.exportPdf(
          title: rep.title,
          headers: filtered.heads,
          rows: filtered.rows,
          totalsRow: filtered.sums,
          printA4: mode == 'print',
        );
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Export error: $e'), backgroundColor: AppColors.rose));
    }
  }

  @override
  Widget build(BuildContext context) {
    final opts = _optsMap[_cat] ?? const <String>[];
    final rep = _report;
    final view = rep != null ? filterReportByColumns(rep, _selectedCols.toList()) : null;

    return RefreshIndicator(
      color: AppColors.navy800,
      onRefresh: () => _loadFilters(autoRun: _hasRun),
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 30),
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
                      child: const Icon(Icons.print_rounded, color: AppColors.goldLight, size: 22),
                    ),
                    const SizedBox(width: 12),
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Reports & Export', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800)),
                          Text('Select Columns for PDF • Excel / PDF / A4 Print', style: TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5)),
                        ],
                      ),
                    ),
                  ],
                ),
                if (rep != null && rep.rows.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      _heroBtn(
                        Icons.checklist_rounded,
                        'Columns (${_selectedCols.length}/${rep.heads.length})',
                        () => _openColumnChecklist(),
                      ),
                      _heroBtn(Icons.table_chart_rounded, 'Excel', () => _export('xlsx')),
                      _heroBtn(Icons.picture_as_pdf_rounded, 'PDF', () => _export('pdf')),
                      _heroBtn(Icons.print_rounded, 'Print A4', () => _export('print'), green: true),
                    ],
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: 14),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
            child: Column(
              children: [
                DropdownButtonFormField<String>(
                  value: _cat,
                  isExpanded: true,
                  decoration: const InputDecoration(labelText: 'Report Category'),
                  items: _cats.map((c) => DropdownMenuItem(value: c, child: Text(c))).toList(),
                  onChanged: (v) {
                    if (v == null) return;
                    final next = _optsMap[v] ?? const <String>[];
                    setState(() {
                      _cat = v;
                      _selectedVal = next.isNotEmpty ? next.first : '';
                    });
                  },
                ),
                const SizedBox(height: 12),
                if (opts.isNotEmpty)
                  DropdownButtonFormField<String>(
                    value: opts.contains(_selectedVal) ? _selectedVal : opts.first,
                    isExpanded: true,
                    decoration: InputDecoration(labelText: 'Select $_cat'),
                    items: opts.map((o) => DropdownMenuItem(value: o, child: Text(o))).toList(),
                    onChanged: (v) => setState(() => _selectedVal = v ?? ''),
                  ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: InkWell(
                        onTap: () => _pickDate(true),
                        child: InputDecorator(
                          decoration: const InputDecoration(labelText: 'Start Date', suffixIcon: Icon(Icons.calendar_today_rounded, size: 17)),
                          child: Text(_start, style: const TextStyle(fontWeight: FontWeight.w600)),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: InkWell(
                        onTap: () => _pickDate(false),
                        child: InputDecorator(
                          decoration: const InputDecoration(labelText: 'End Date', suffixIcon: Icon(Icons.calendar_today_rounded, size: 17)),
                          child: Text(_end, style: const TextStyle(fontWeight: FontWeight.w600)),
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                SizedBox(
                  width: double.infinity,
                  child: ElevatedButton.icon(
                    onPressed: _loading ? null : _runReport,
                    icon: const Icon(Icons.analytics_rounded, size: 18),
                    label: const Text('Show Report'),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          if (_loading)
            const Padding(padding: EdgeInsets.all(36), child: Center(child: CircularProgressIndicator()))
          else if (!_hasRun || rep == null || view == null)
            Container(
              padding: const EdgeInsets.symmetric(vertical: 38, horizontal: 20),
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
              child: const Column(
                children: [
                  Icon(Icons.description_outlined, size: 42, color: AppColors.navy700),
                  SizedBox(height: 8),
                  Text('Filter select karke "Show Report" dabayein', style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.navy900)),
                ],
              ),
            )
          else
            Container(
              decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(14), border: Border.all(color: AppColors.border)),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(13),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Container(
                      padding: const EdgeInsets.all(14),
                      decoration: const BoxDecoration(
                        gradient: LinearGradient(colors: [AppColors.navy900, AppColors.navy800]),
                        border: Border(bottom: BorderSide(color: AppColors.goldLight, width: 3)),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(rep.title, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w800, fontSize: 14)),
                                Text(
                                  '${rep.rows.length} Rows • ${view.heads.length}/${rep.heads.length} Columns • ${todayIso()}',
                                  style: const TextStyle(color: Color(0xFFC5DAF6), fontSize: 11.5),
                                ),
                              ],
                            ),
                          ),
                          if (rep.rows.isNotEmpty)
                            TextButton.icon(
                              onPressed: () => _openColumnChecklist(),
                              style: TextButton.styleFrom(
                                foregroundColor: AppColors.goldLight,
                                backgroundColor: Colors.white.withOpacity(0.12),
                              ),
                              icon: const Icon(Icons.checklist_rounded, size: 16),
                              label: const Text('Cols', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700)),
                            ),
                        ],
                      ),
                    ),
                    if (rep.badges.isNotEmpty)
                      Container(
                        padding: const EdgeInsets.all(12),
                        color: AppColors.navy50,
                        child: Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: rep.badges.map((b) {
                            final bg = b.isPositive
                                ? AppColors.emeraldSoft
                                : (b.isNegative ? AppColors.roseSoft : Colors.white);
                            final fg = b.isPositive
                                ? AppColors.emeraldDark
                                : (b.isNegative ? AppColors.roseDark : AppColors.navy900);
                            return Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                              decoration: BoxDecoration(
                                color: bg,
                                borderRadius: BorderRadius.circular(9),
                                border: Border.all(color: AppColors.border),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(b.label, style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: AppColors.mut)),
                                  Text(b.value, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w800, color: fg)),
                                ],
                              ),
                            );
                          }).toList(),
                        ),
                      ),
                    if (rep.rows.isEmpty)
                      const Padding(
                        padding: EdgeInsets.all(32),
                        child: Text('Is period mein koi data nahi.', textAlign: TextAlign.center, style: TextStyle(color: AppColors.mut)),
                      )
                    else
                      SingleChildScrollView(
                        scrollDirection: Axis.horizontal,
                        child: DataTable(
                          headingRowColor: WidgetStateProperty.all(AppColors.navy800),
                          headingTextStyle: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 12),
                          columnSpacing: 16,
                          columns: view.heads.map((h) => DataColumn(label: Text(h))).toList(),
                          rows: [
                            ...List.generate(view.rows.length, (i) {
                              final r = view.rows[i];
                              return DataRow(
                                color: WidgetStateProperty.all(i.isOdd ? AppColors.navy50 : Colors.white),
                                cells: r
                                    .map((x) => DataCell(Text(x == null ? '' : (x is num ? fmtNum(x) : x.toString()), style: const TextStyle(fontSize: 12.5))))
                                    .toList(),
                              );
                            }),
                            DataRow(
                              color: WidgetStateProperty.all(AppColors.navy900),
                              cells: view.sums
                                  .map((x) => DataCell(Text(
                                        x == null || x == '' ? '' : (x is num ? fmtNum(x) : x.toString()),
                                        style: const TextStyle(color: AppColors.goldLight, fontWeight: FontWeight.w800),
                                      )))
                                  .toList(),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }

  Widget _heroBtn(IconData icon, String label, VoidCallback onTap, {bool green = false}) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
        decoration: BoxDecoration(
          color: green ? AppColors.emerald : Colors.white.withOpacity(0.16),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: green ? const Color(0xFF34D399) : Colors.white.withOpacity(0.28)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 15, color: Colors.white),
            const SizedBox(width: 6),
            Text(label, style: const TextStyle(color: Colors.white, fontSize: 12.5, fontWeight: FontWeight.w700)),
          ],
        ),
      ),
    );
  }
}
